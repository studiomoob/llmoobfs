#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Step multimode of vm/suite.sh, sourced by it (roadmap E4, journal 0331). In the manner of
# unionmount-testsuite (docs/references.md section 78): the fixed operation script of
# tests/multimode.c runs on ext4, btrfs and XFS in four modes,
#   plain     on the lower directory itself
#   layer     through the layer, default options (domain_depth=1)
#   plainro   on a read-only bind mount of a lower directory that phase a built
#   layerro   through the layer over that read-only bind mount
# and the results are compared: plain with layer (pair rw), plainro with layerro (pair ro). Each
# difference must be one tests/multimode.c lists with the document that states it; any other
# fails the step. The layer's view must also equal the lower's after the layer is unmounted, and
# the read-only fixtures must be unchanged. The layer stacked on itself, unionmount-testsuite's
# --ovov, is refused at mount (R-LOWER-3, suite line layer-stack-on-itself), so it is no mode.
# Uses BIN, LOWER, LAYER, DEV_EXT4, DEV_BTRFS, DEV_XFS and fail() of vm/suite.sh.
mm_expected=0
mm_lower() {
    mfs=$1; mdev=$2
    mount -t "$mfs" "$mdev" "$LOWER" || fail "mm-lower-mount-$mfs"
    rm -rf "$LOWER/mm" && mkdir -m 755 "$LOWER/mm" "$LOWER/mm/plain" "$LOWER/mm/layer" \
        "$LOWER/mm/plainro" "$LOWER/mm/layerro" || fail "mm-mkdir-$mfs"
    # rw pair
    "$BIN/multimode" run ab "$LOWER/mm/plain" > /tmp/mm-plain.txt || fail "mm-run-plain-$mfs"
    mount -t moobfs_layer -o lower="$LOWER/mm/layer" none "$LAYER" || fail "mm-layer-mount-$mfs"
    "$BIN/multimode" run ab "$LAYER" > /tmp/mm-layer.txt || fail "mm-run-layer-$mfs"
    "$BIN/multimode" dump "$LAYER" > /tmp/mm-layer-view.txt || fail "mm-dump-layer-$mfs"
    umount "$LAYER" || fail "mm-layer-umount-$mfs"
    "$BIN/multimode" dump "$LOWER/mm/layer" > /tmp/mm-layer-lower.txt || fail "mm-dump-lower-$mfs"
    "$BIN/multimode" compare same /tmp/mm-layer-view.txt /tmp/mm-layer-lower.txt ||
        fail "mm-layer-view-differs-from-lower-$mfs"
    "$BIN/multimode" compare rw /tmp/mm-plain.txt /tmp/mm-layer.txt > /tmp/mm-cmp.txt; mrc=$?
    sed "s/^/$mfs rw: /" /tmp/mm-cmp.txt
    [ "$mrc" -eq 0 ] || fail "mm-rw-unexpected-difference-$mfs"
    mm_expected=$((mm_expected + $(grep -c '^MULTIMODE_EXPECTED' /tmp/mm-cmp.txt)))
    # ro pair: phase a builds the same tree in both fixtures on the writable lower
    mkdir -p /tmp/mm-ro
    for m in plainro layerro; do
        "$BIN/multimode" run a "$LOWER/mm/$m" > "/tmp/mm-prep-$m.txt" || fail "mm-prep-$m-$mfs"
        if grep '^op ' "/tmp/mm-prep-$m.txt" | grep -v ': ok$'; then fail "mm-prep-$m-not-ok-$mfs"; fi
        "$BIN/multimode" dump "$LOWER/mm/$m" > "/tmp/mm-before-$m.txt" || fail "mm-dump-before-$m-$mfs"
    done
    "$BIN/multimode" compare same /tmp/mm-before-plainro.txt /tmp/mm-before-layerro.txt ||
        fail "mm-ro-fixtures-differ-$mfs"
    mount --bind "$LOWER/mm/plainro" /tmp/mm-ro && mount -o remount,bind,ro /tmp/mm-ro ||
        fail "mm-ro-bind-plainro-$mfs"
    touch /tmp/mm-ro/x 2>/dev/null && fail "mm-ro-bind-is-writable-$mfs (the test would prove nothing)"
    "$BIN/multimode" run b /tmp/mm-ro > /tmp/mm-plainro.txt || fail "mm-run-plainro-$mfs"
    umount /tmp/mm-ro || fail "mm-ro-umount-plainro-$mfs"
    mount --bind "$LOWER/mm/layerro" /tmp/mm-ro && mount -o remount,bind,ro /tmp/mm-ro ||
        fail "mm-ro-bind-layerro-$mfs"
    mount -t moobfs_layer -o lower=/tmp/mm-ro none "$LAYER" || fail "mm-layerro-mount-$mfs"
    "$BIN/multimode" run b "$LAYER" > /tmp/mm-layerro.txt || fail "mm-run-layerro-$mfs"
    umount "$LAYER" && umount /tmp/mm-ro || fail "mm-layerro-umount-$mfs"
    for m in plainro layerro; do
        "$BIN/multimode" dump "$LOWER/mm/$m" > "/tmp/mm-after-$m.txt" || fail "mm-dump-after-$m-$mfs"
        "$BIN/multimode" compare same "/tmp/mm-before-$m.txt" "/tmp/mm-after-$m.txt" ||
            fail "mm-ro-lower-changed-$m-$mfs"
    done
    "$BIN/multimode" compare ro /tmp/mm-plainro.txt /tmp/mm-layerro.txt > /tmp/mm-cmp.txt; mrc=$?
    sed "s/^/$mfs ro: /" /tmp/mm-cmp.txt
    [ "$mrc" -eq 0 ] || fail "mm-ro-unexpected-difference-$mfs"
    mm_expected=$((mm_expected + $(grep -c '^MULTIMODE_EXPECTED' /tmp/mm-cmp.txt)))
    rm -rf "$LOWER/mm" && umount "$LOWER" || fail "mm-cleanup-$mfs"
}
mm_lower ext4 "$DEV_EXT4"
mm_lower btrfs "$DEV_BTRFS"
mm_lower xfs "$DEV_XFS"
echo "MULTIMODE_PASS: plain, layer, read-only plain and layer over read-only on ext4, btrfs and xfs; $mm_expected differences, each listed with its source; the layer's view equal to the lower's, read-only fixtures unchanged"
