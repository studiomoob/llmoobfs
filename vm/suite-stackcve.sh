# SPDX-License-Identifier: GPL-2.0-only
# shellcheck shell=sh
# Steps stackcve and stackcverm of vm/suite.sh (roadmap E3, journal 0330), sourced by it from
# $BIN, where vm/build-tests.sh copies this file. They use the suite's BIN, LOWER, LAYER, DEV_*,
# fail and want.
#
# stackcve: regression tests for the CVE classes of stacked filesystems, each judged by ADR-0011
# promise 2 (the layer never lets the caller do on the lower what the lower would refuse to the
# same caller directly) and R-LOWER-3 of docs/research-stacked-fs-kernel-rules.md (stacking
# depth). tests/stackcve.c runs, on ext4, btrfs and XFS:
#   privx   privileged attribute namespaces from uid 1001 (CVE-2021-3493, GameOver(lay));
#   stale   permission and ownership changed behind the layer, then open, reopen, fchmod to
#           set-user-ID, an ACL, FS_IOC_SETFLAGS and creation through the layer (CVE-2020-16120,
#           the metadata half of CVE-2023-0386, CVE-2015-1328);
#   userns  file capabilities from the root of a user namespace mapped to 1001, on a file whose
#           owner became 1002 behind the layer and on its own file (CVE-2023-0386 shape).
# Then, once: /proc as the lower is refused (procfs sets the maximum stacking depth, the fix of
# CVE-2016-1583), and where the kernel has overlayfs, an overlay over a layer as the lower of
# another layer (depth 3) is refused while an overlay over ext4 (depth 2) is accepted.
#
# stackcverm: tests/stackcve.c caprm, the finding predicted by journal 0330 and confirmed in a VM
# (the removal of security.capability with the mounter's credentials after a check against a
# stale owner), the regression test of its fix (journal 0334). It failed without the fix and
# passes with it (journals 0330, 0334, 0402), so since 2026-12-30 it runs as part of stackcve
# (the maintainer's decision, journal 0402); naming stackcverm alone still runs only it.
if want stackcve; then
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "sc-lower-mount-$fs"
    rm -rf "$LOWER/sc" && mkdir -m 755 "$LOWER/sc" || fail "sc-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/sc" none "$LAYER" || fail "sc-mount-$fs"
    for mode in privx stale userns; do
        echo "stackcve $mode on $fs:"
        "$BIN/stackcve" "$mode" "$LAYER" "$LOWER/sc" || fail "sc-$mode-$fs"
    done
    umount "$LAYER" && rm -rf "$LOWER/sc" && umount "$LOWER" || fail "sc-cleanup-$fs"
done
# Stacking depth. noindex keeps the mount scan away from a lower that is accepted by mistake.
sc_refused() {   # $1 label, $2 lower: the mount fails and says why
    echo "moobfs-suite: stackcve $1" > /dev/kmsg
    if mount -t moobfs_layer -o lower="$2",noindex none "$LAYER" 2> /tmp/sc.err; then
        umount "$LAYER"
        fail "sc-$1-accepted"
    fi
    # the new mount API hands the message to mount(8); mount(2) logs it in the kernel log
    { cat /tmp/sc.err; dmesg | sed -n "/moobfs-suite: stackcve $1/,\$p"; } |
        grep -q 'maximum filesystem stacking depth exceeded' || { cat /tmp/sc.err; fail "sc-$1-no-depth-message"; }
}
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail sc-depth-lower-mount
rm -rf "$LOWER/sc" && mkdir -p "$LOWER/sc/a" "$LOWER/sc/b" && echo x > "$LOWER/sc/a/f" || fail sc-depth-mkdir
sc_refused proc /proc
if grep -qw overlay /proc/filesystems; then
    mkdir -p /tmp/sc-ov /tmp/sc-l1
    # the control: an overlay over ext4 has depth 1, so a layer over it has depth 2, accepted
    mount -t overlay -o lowerdir="$LOWER/sc/a:$LOWER/sc/b" none /tmp/sc-ov || fail sc-ov-mount
    mount -t moobfs_layer -o lower=/tmp/sc-ov,noindex none "$LAYER" || fail "sc-depth2-refused (a lower of depth 1 must be accepted)"
    umount "$LAYER" && umount /tmp/sc-ov || fail sc-ov-umount
    # an overlay over a layer has depth 2: a layer over it would have depth 3. The same-type
    # check of moobl_fill_super does not see the layer below the overlay; the depth check does.
    mount -t moobfs_layer -o lower="$LOWER/sc/a",noindex none /tmp/sc-l1 || fail sc-l1-mount
    if mount -t overlay -o lowerdir="/tmp/sc-l1:$LOWER/sc/b" none /tmp/sc-ov 2> /tmp/sc.err; then
        sc_refused overlay-over-layer /tmp/sc-ov
        umount /tmp/sc-ov || fail sc-ov2-umount
        sc_ov="an overlay over a layer (depth 3) refused, an overlay over ext4 (depth 2) accepted"
    else
        sc_ov="an overlay over a layer could not be mounted here ($(head -n 1 /tmp/sc.err)); an overlay over ext4 (depth 2) accepted"
    fi
    umount /tmp/sc-l1 || fail sc-l1-umount
else
    sc_ov="not tested (no overlay in this kernel)"
fi
rm -rf "$LOWER/sc" && umount "$LOWER" || fail sc-depth-cleanup
echo "STACKCVE_DEPTH_PASS: /proc as the lower refused for its stacking depth; overlay: $sc_ov"
fi
if want stackcve || { [ -n "${MOOB_ONLY:-}" ] && want stackcverm; }; then
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail scrm-lower-mount
rm -rf "$LOWER/sc" && mkdir -m 755 "$LOWER/sc" || fail scrm-mkdir
mount -t moobfs_layer -o lower="$LOWER/sc" none "$LAYER" || fail scrm-mount
"$BIN/stackcve" caprm "$LAYER" "$LOWER/sc" || fail "scrm-caprm (journals 0330, 0334)"
umount "$LAYER" && rm -rf "$LOWER/sc" && umount "$LOWER" || fail scrm-cleanup
fi
