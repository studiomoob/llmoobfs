#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Step e5repro of vm/suite.sh, sourced by it; only when named in MOOB_ONLY. It runs the
# reproducers of the E5 candidates P1 and P2 too, so it was kept off the public branches until
# the coordinated disclosure of journal 0334, and published with it.
# The reproducers of the E5 pilot (journal 0332): each candidate's operation runs on the lower
# directly (the control) and through the layer, and the step prints one line per candidate and
# lower:
#   E5_<ID>_REPRODUCED: ...       the layer differs from the lower as the candidate predicts
#   E5_<ID>_NOT_REPRODUCED: ...   they agree (or differ otherwise; the line says so)
# with the errnos and values observed. V2 prints E5_V2_MEASURED instead when the measure cannot
# give a verdict. A REPRODUCED line does not fail the step (it is a diagnostic); a setup error
# does. Ends with E5REPRO_DONE.
#   V1  copy_file_range and FICLONE after F_SETFL cleared O_APPEND (tests/setfl-copy.c)
#   V3  a name longer than a page: named after a build, unnamed after a write through the layer
#       (tests/longpath.c)
#   P1, P2  private candidates (tests/e5-private.c)
#   V2  domain_drop() over one name with many entries (tests/walklatency.c plantname): once, on
#       the scratch disk, formatted for MOOB_E5V2 files; last, as it formats that disk
# Uses BIN, TOOLS, LOWER, LAYER, DEV_EXT4, DEV_BTRFS, DEV_XFS, DEV_SCRATCH and fail() of
# vm/suite.sh.
e5_field() { sed -n "s/.*$1=\([0-9-]*\).*/\1/p" | head -1; }

# rm of busybox, and cd of its shell, use the full path, which V3's tree makes longer than
# PATH_MAX: peel the tree one level at a time, moving each level's subdirectory up to the top
e5_rmdeep() {
    mkdir "$1.peel" && mv "$1" "$1.peel/x" || return 1
    while sub=$(find "$1.peel/x" -mindepth 1 -maxdepth 1 -type d | head -1) && [ -n "$sub" ]; do
        mv "$sub" "$1.peel/y" && rm -rf "$1.peel/x" && mv "$1.peel/y" "$1.peel/x" || return 1
    done
    rm -rf "$1.peel"
}

# V1: the control and the layer each exit 0 (no EBADF), 1 (EBADF) or 2 (setup error)
e5_v1() {
    mkdir "$LOWER/e5/v1-lower" "$LOWER/e5/v1-layer" || fail "e5-v1-mkdir-$e5fs"
    "$BIN/setfl-copy" "$LOWER/e5/v1-lower" > /tmp/e5-v1-lower.txt; v1l=$?
    "$BIN/setfl-copy" "$LAYER/v1-layer" > /tmp/e5-v1-layer.txt; v1y=$?
    [ "$v1l" -le 1 ] && [ "$v1y" -le 1 ] || fail "e5-v1-setup-$e5fs (lower rc $v1l, layer rc $v1y)"
    v1v="lower: cfr=$(e5_field copy_file_range < /tmp/e5-v1-lower.txt) clone=$(e5_field clone < /tmp/e5-v1-lower.txt);"
    v1v="$v1v layer: cfr=$(e5_field copy_file_range < /tmp/e5-v1-layer.txt) clone=$(e5_field clone < /tmp/e5-v1-layer.txt)"
    if [ "$v1l" -eq 0 ] && [ "$v1y" -eq 1 ]; then
        echo "E5_V1_REPRODUCED: $e5fs $v1v (EBADF=9 through the layer only)"
    elif [ "$v1l" -eq "$v1y" ]; then
        echo "E5_V1_NOT_REPRODUCED: $e5fs $v1v (agree)"
    else
        echo "E5_V1_NOT_REPRODUCED: $e5fs $v1v (differ, not as predicted: lower EBADF, layer not)"
    fi
    rm -rf "$LOWER/e5/v1-lower" "$LOWER/e5/v1-layer"
}

# P1: a program executed from the lower; truncate(2) and open(O_RDONLY | O_TRUNC) as uid 1001
e5_p1() {
    mkdir "$LOWER/e5/p1" || fail "e5-p1-mkdir-$e5fs"
    for p in prog1 prog2; do
        cp "$BIN/e5-private" "$LOWER/e5/p1/$p" && chown 1001:1001 "$LOWER/e5/p1/$p" &&
            chmod 0755 "$LOWER/e5/p1/$p" || fail "e5-p1-copy-$e5fs"
    done
    rm -f /tmp/e5-p1.r1 /tmp/e5-p1.r2
    "$LOWER/e5/p1/prog1" hold /tmp/e5-p1.r1 & p1a=$!
    "$LOWER/e5/p1/prog2" hold /tmp/e5-p1.r2 & p1b=$!
    p1n=0
    while [ ! -e /tmp/e5-p1.r1 ] || [ ! -e /tmp/e5-p1.r2 ]; do
        p1n=$((p1n + 1)); [ "$p1n" -le 30 ] || fail "e5-p1-hold-$e5fs (the programs did not start)"
        sleep 1
    done
    p1lt=$("$BIN/asuid" 1001 "$BIN/e5-private" truncate "$LOWER/e5/p1/prog1" | e5_field truncate)
    p1yt=$("$BIN/asuid" 1001 "$BIN/e5-private" truncate "$LAYER/p1/prog1" | e5_field truncate)
    p1lo=$("$BIN/asuid" 1001 "$BIN/e5-private" otrunc "$LOWER/e5/p1/prog2" | e5_field otrunc)
    p1yo=$("$BIN/asuid" 1001 "$BIN/e5-private" otrunc "$LAYER/p1/prog2" | e5_field otrunc)
    p1s1=$(stat -c %s "$LOWER/e5/p1/prog1"); p1s2=$(stat -c %s "$LOWER/e5/p1/prog2")
    kill -9 "$p1a" "$p1b" 2>/dev/null; wait "$p1a" "$p1b" 2>/dev/null
    [ -n "$p1lt" ] && [ -n "$p1yt" ] && [ -n "$p1lo" ] && [ -n "$p1yo" ] || fail "e5-p1-run-$e5fs"
    p1v="truncate lower=$p1lt layer=$p1yt; O_RDONLY|O_TRUNC lower=$p1lo layer=$p1yo; lower sizes after: $p1s1 $p1s2"
    if { [ "$p1lt" = 26 ] && [ "$p1yt" = 0 ]; } || { [ "$p1lo" = 26 ] && [ "$p1yo" = 0 ]; }; then
        echo "E5_P1_REPRODUCED: $e5fs $p1v (ETXTBSY=26 on the lower only)"
    elif [ "$p1lt" = "$p1yt" ] && [ "$p1lo" = "$p1yo" ]; then
        echo "E5_P1_NOT_REPRODUCED: $e5fs $p1v (agree)"
    else
        echo "E5_P1_NOT_REPRODUCED: $e5fs $p1v (differ, not as predicted)"
    fi
    rm -rf "$LOWER/e5/p1" /tmp/e5-p1.r1 /tmp/e5-p1.r2
}

# P2: the layer inode cached, FS_APPEND_FL set on the lower behind it, then the owner's opens
e5_p2() {
    mkdir "$LOWER/e5/p2" && head -c 4096 /dev/zero > "$LOWER/e5/p2/f" &&
        chown 1001:1001 "$LOWER/e5/p2/f" && chmod 0644 "$LOWER/e5/p2/f" || fail "e5-p2-setup-$e5fs"
    stat "$LAYER/p2/f" > /dev/null && "$BIN/asuid" 1001 "$BIN/e5-private" appendcheck "$LAYER/p2/f" > /dev/null ||
        fail "e5-p2-cache-$e5fs"
    "$BIN/e5-private" setappend "$LOWER/e5/p2/f" 1 || fail "e5-p2-chattr-$e5fs"
    p2y=$("$BIN/asuid" 1001 "$BIN/e5-private" appendcheck "$LAYER/p2/f") || fail "e5-p2-layer-$e5fs"
    p2l=$("$BIN/asuid" 1001 "$BIN/e5-private" appendcheck "$LOWER/e5/p2/f") || fail "e5-p2-lower-$e5fs"
    "$BIN/e5-private" setappend "$LOWER/e5/p2/f" 0 || fail "e5-p2-unchattr-$e5fs"
    p2lw=$(echo "$p2l" | e5_field wronly); p2lm=$(echo "$p2l" | e5_field mmap)
    p2yw=$(echo "$p2y" | e5_field wronly); p2ym=$(echo "$p2y" | e5_field mmap)
    p2v="O_WRONLY lower=$p2lw layer=$p2yw; shared writable mmap of O_RDWR|O_APPEND lower=$p2lm layer=$p2ym"
    if { [ "$p2lw" != 0 ] && [ "$p2yw" = 0 ]; } || { [ "$p2lm" != 0 ] && [ "$p2ym" = 0 ]; }; then
        echo "E5_P2_REPRODUCED: $e5fs $p2v (refused on the lower only; EPERM=1, EACCES=13)"
    elif [ "$p2lw" = "$p2yw" ] && [ "$p2lm" = "$p2ym" ]; then
        echo "E5_P2_NOT_REPRODUCED: $e5fs $p2v (agree)"
    else
        echo "E5_P2_NOT_REPRODUCED: $e5fs $p2v (differ, not as predicted)"
    fi
    rm -rf "$LOWER/e5/p2"
}

# V3: the build names the file; a write through the layer leaves it unnamed (q2 prints the path
# with a "?" when the result's path is unknown)
e5_v3() {
    mkdir -p "$LOWER/e5v3/d" || fail "e5-v3-mkdir-$e5fs"
    "$BIN/longpath" "$LOWER/e5v3/d" 20 250 || fail "e5-v3-plant-$e5fs"
    mount -t moobfs_layer -o lower="$LOWER/e5v3",domain_depth=1 none "$LAYER" || fail "e5-v3-mount-$e5fs"
    "$BIN/query" "$LAYER/d" q2 kind eq string v > /tmp/e5-v3-build.txt || fail "e5-v3-query-build-$e5fs"
    "$BIN/longpath" "$LAYER/d" 20 250 w || fail "e5-v3-write-$e5fs"
    "$BIN/query" "$LAYER/d" q2 kind eq string w > /tmp/e5-v3-write.txt || fail "e5-v3-query-write-$e5fs"
    umount "$LAYER" || fail "e5-v3-umount-$e5fs"
    v3b=$(wc -l < /tmp/e5-v3-build.txt); v3w=$(wc -l < /tmp/e5-v3-write.txt)
    [ "$v3b" -eq 1 ] && [ "$v3w" -eq 1 ] ||
        { cat /tmp/e5-v3-build.txt /tmp/e5-v3-write.txt; fail "e5-v3-results-$e5fs (build $v3b, write $v3w lines)"; }
    v3bn=$(cut -f2- /tmp/e5-v3-build.txt); v3wn=$(cut -f2- /tmp/e5-v3-write.txt)
    v3bl=$(printf '%s' "${v3bn%\?}" | wc -c); v3wl=$(printf '%s' "${v3wn%\?}" | wc -c)
    v3bu=no; [ "${v3bn%\?}" != "$v3bn" ] && v3bu=yes
    v3wu=no; [ "${v3wn%\?}" != "$v3wn" ] && v3wu=yes
    v3v="after the build: name length $v3bl, unknown $v3bu; after a write through the layer: name length $v3wl, unknown $v3wu"
    if [ "$v3bl" -gt 0 ] && [ "$v3wl" -eq 0 ]; then
        echo "E5_V3_REPRODUCED: $e5fs $v3v"
    elif [ "$v3bl" -eq "$v3wl" ] && [ "$v3bu" = "$v3wu" ]; then
        echo "E5_V3_NOT_REPRODUCED: $e5fs $v3v (agree)"
    else
        echo "E5_V3_NOT_REPRODUCED: $e5fs $v3v (differ, not as predicted)"
    fi
    e5_rmdeep "$LOWER/e5v3" || fail "e5-v3-cleanup-$e5fs"
}

e5_lower() {
    e5fs=$1
    mount -t "$e5fs" "$2" "$LOWER" || fail "e5-lower-mount-$e5fs"
    rm -rf "$LOWER/e5" "$LOWER/e5v3" && mkdir -m 755 "$LOWER/e5" || fail "e5-mkdir-$e5fs"
    mount -t moobfs_layer -o lower="$LOWER/e5" none "$LAYER" || fail "e5-mount-$e5fs"
    e5_v1
    e5_p1
    e5_p2
    umount "$LAYER" || fail "e5-umount-$e5fs"
    e5_v3
    rm -rf "$LOWER/e5" && umount "$LOWER" || fail "e5-cleanup-$e5fs"
}
e5_lower ext4 "$DEV_EXT4"
e5_lower btrfs "$DEV_BTRFS"
e5_lower xfs "$DEV_XFS"

# V2. MOOB_E5V2=FILES,LIMIT_MS,MIN_MS,IDLE_S (default 300000,50,100,30). 300,000 files is the
# journal's guess (0332); LIMIT_MS and MIN_MS are the defaults of the walklatency step. The files
# are planted through the layer into a built domain, 5,000 at a time, each batch followed by a
# query that keeps the domain from the shrinker (index_idle=IDLE_S); a first drop_caches while
# the domain is in use measures the other shrinkers (the control), a second one after IDLE_S
# releases the domain through domain_drop(). ext4 with 128-byte inodes on the 64 MiB scratch
# disk, as the mountscale step formats its disk; identical attribute blocks are shared.
e5_cfg=${MOOB_E5V2:-300000,50,100,30}
IFS=, read -r v2_files v2_limit v2_min v2_idle <<EOF_E5
$e5_cfg
EOF_E5
v2_info() { "$BIN/query" "$LAYER" info | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
v2_touch() { "$BIN/query" "$LAYER/d" q2 kind exists - - > /dev/null; }
[ -r /sys/kernel/debug/sched/preempt ] || mount -t debugfs none /sys/kernel/debug 2>/dev/null
v2_preempt=$(cat /sys/kernel/debug/sched/preempt 2>/dev/null || echo unknown)
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -I 128 -N $((v2_files + 10000)) "$DEV_SCRATCH" || fail e5-v2-mkfs
mount -t ext4 "$DEV_SCRATCH" "$LOWER" && mkdir -p "$LOWER/e5v2/d" || fail e5-v2-lower
mount -t moobfs_layer -o "lower=$LOWER/e5v2,domain_depth=1,index_budget=1073741824,index_idle=$v2_idle" none "$LAYER" ||
    fail e5-v2-mount
v2_touch && [ "$(v2_info domains_built)" -eq 1 ] || fail e5-v2-build
v2_left=$v2_files; v2_k=0
while [ "$v2_left" -gt 0 ]; do
    v2_n=5000; [ "$v2_left" -lt 5000 ] && v2_n=$v2_left
    mkdir "$LAYER/d/c$v2_k" && "$BIN/walklatency" plantname "$LAYER/d/c$v2_k" "$v2_n" one > /dev/null ||
        fail "e5-v2-plant (batch $v2_k; df -i: $(df -i "$LOWER" | tail -1))"
    v2_touch || fail "e5-v2-touch"
    v2_left=$((v2_left - v2_n)); v2_k=$((v2_k + 1))
done
df -i "$LOWER" | tail -1
v2_entries=$(v2_info entries)
echo "e5 V2: $v2_files files planted through the layer, domains_built=$(v2_info domains_built) entries=$v2_entries used=$(v2_info used)"
[ "$(v2_info domains_built)" -eq 1 ] && [ "$v2_entries" -ge "$v2_files" ] ||
    fail "e5-v2-domain-released-while-planting (MOOB_E5V2: a larger IDLE_S)"
sync
v2_touch || fail e5-v2-touch
# the control: the domain was just used, so the moobfs shrinker leaves it
"$BIN/walklatency" probe "$v2_limit" 0 write /proc/sys/vm/drop_caches 2 > /tmp/e5-v2-control.txt; v2_crc=$?
cat /tmp/e5-v2-control.txt
[ "$v2_crc" -le 1 ] || fail "e5-v2-control-probe (rc $v2_crc)"
[ "$(v2_info domains_built)" -eq 1 ] || fail "e5-v2-control-released-the-domain (MOOB_E5V2: a larger IDLE_S)"
sleep $((v2_idle + 2))
[ "$(v2_info domains_built)" -eq 1 ] || fail "e5-v2-released-before-the-probe (memory pressure; MOOB_VM_MEM)"
"$BIN/walklatency" probe "$v2_limit" "$v2_min" write /proc/sys/vm/drop_caches 2 > /tmp/e5-v2-drop.txt; v2_rc=$?
cat /tmp/e5-v2-drop.txt
[ "$v2_rc" -ne 2 ] || fail "e5-v2-drop-probe"
[ "$(v2_info domains_built)" -eq 0 ] || fail e5-v2-shrinker-released-nothing
v2_cmax=$(sed -n 's/.*max_latency_ms=\([0-9.]*\).*/\1/p' /tmp/e5-v2-control.txt)
v2_max=$(sed -n 's/.*max_latency_ms=\([0-9.]*\).*/\1/p' /tmp/e5-v2-drop.txt)
v2_ms=$(sed -n 's/.*action_ms=\([0-9]*\).*/\1/p' /tmp/e5-v2-drop.txt)
v2v="ext4-scratch $v2_files entries of one name: max latency ${v2_max} ms during the release (action ${v2_ms} ms), ${v2_cmax} ms in the control; limit $v2_limit ms; preempt: $v2_preempt; $(uname -v)"
case "$v2_preempt" in
    *'(full)'*|*'(lazy)'*|*'(rt)'*) echo "E5_V2_MEASURED: $v2v (forced preemption: no verdict)" ;;
    *)
        case "$v2_rc:$v2_crc" in
            1:0) echo "E5_V2_REPRODUCED: $v2v" ;;
            0:*) echo "E5_V2_NOT_REPRODUCED: $v2v" ;;
            1:*) echo "E5_V2_MEASURED: $v2v (the control is over the limit too: no verdict)" ;;
            *) echo "E5_V2_MEASURED: $v2v (the release took under $v2_min ms: no verdict; MOOB_E5V2: more files)" ;;
        esac ;;
esac
umount "$LAYER" && umount "$LOWER" || fail e5-v2-cleanup
echo "E5REPRO_DONE"
