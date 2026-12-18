# SPDX-License-Identifier: GPL-2.0-only
# shellcheck shell=sh
# Regression tests of the fixes of journal 0334, sourced by vm/suite.sh from $BIN, where
# vm/build-tests.sh copies this file. Kept off the public branches until the coordinated
# disclosure of journal 0334, and published with it. Each step runs on ext4, btrfs and XFS, the operation on the lower directly (the
# control) and the same operation through the layer, and passes when they agree.
#   e5p1  truncate(2) and open(O_RDONLY | O_TRUNC) of a file a running program was executed
#         from refused with ETXTBSY, as on the lower (tests/e5-private.c)
#   e5p2  a file made append-only on the lower behind a cached layer inode: open(O_WRONLY)
#         without O_APPEND, a shared writable mapping of an O_RDWR | O_APPEND open, truncate(2)
#         and open(O_RDONLY | O_TRUNC) refused as on the lower; on an O_RDWR | O_APPEND
#         open, a Linux AIO write and a pwritev2() with RWF_NOAPPEND at offset 0 and
#         ftruncate(2) refused as on the lower, the content unchanged; a file made immutable
#         on the lower behind a cached layer inode: open(O_WRONLY) refused as on the lower
#         (tests/e5-private.c)
# Uses the suite's BIN, LOWER, LAYER, DEV_EXT4, DEV_BTRFS, DEV_XFS, fail and want.
e5f_field() { sed -n "s/.*$1=\([0-9-]*\).*/\1/p" | head -1; }

e5f_lower() {   # $1 filesystem: mounts its lower and a layer over $LOWER/e5f
    case $1 in ext4) e5f_dev=$DEV_EXT4 ;; btrfs) e5f_dev=$DEV_BTRFS ;; xfs) e5f_dev=$DEV_XFS ;; esac
    mount -t "$1" "$e5f_dev" "$LOWER" || fail "e5f-lower-mount-$1"
    rm -rf "$LOWER/e5f" && mkdir -m 755 "$LOWER/e5f" || fail "e5f-mkdir-$1"
    mount -t moobfs_layer -o lower="$LOWER/e5f" none "$LAYER" || fail "e5f-mount-$1"
}

e5f_done() {   # $1 filesystem
    umount "$LAYER" && rm -rf "$LOWER/e5f" && umount "$LOWER" || fail "e5f-cleanup-$1"
}

if want e5p1; then
for fs in ext4 btrfs xfs; do
    e5f_lower "$fs"
    mkdir "$LOWER/e5f/p1" || fail "e5p1-mkdir-$fs"
    for p in prog1 prog2; do
        cp "$BIN/e5-private" "$LOWER/e5f/p1/$p" && chown 1001:1001 "$LOWER/e5f/p1/$p" &&
            chmod 0755 "$LOWER/e5f/p1/$p" || fail "e5p1-copy-$fs"
    done
    p1size=$(stat -c %s "$LOWER/e5f/p1/prog1")
    rm -f /tmp/e5p1.r1 /tmp/e5p1.r2
    "$LOWER/e5f/p1/prog1" hold /tmp/e5p1.r1 & p1a=$!
    "$LOWER/e5f/p1/prog2" hold /tmp/e5p1.r2 & p1b=$!
    p1n=0
    while [ ! -e /tmp/e5p1.r1 ] || [ ! -e /tmp/e5p1.r2 ]; do
        p1n=$((p1n + 1)); [ "$p1n" -le 30 ] || fail "e5p1-hold-$fs (the programs did not start)"
        sleep 1
    done
    p1lt=$("$BIN/asuid" 1001 "$BIN/e5-private" truncate "$LOWER/e5f/p1/prog1" | e5f_field truncate)
    p1yt=$("$BIN/asuid" 1001 "$BIN/e5-private" truncate "$LAYER/p1/prog1" | e5f_field truncate)
    p1lo=$("$BIN/asuid" 1001 "$BIN/e5-private" otrunc "$LOWER/e5f/p1/prog2" | e5f_field otrunc)
    p1yo=$("$BIN/asuid" 1001 "$BIN/e5-private" otrunc "$LAYER/p1/prog2" | e5f_field otrunc)
    p1s1=$(stat -c %s "$LOWER/e5f/p1/prog1"); p1s2=$(stat -c %s "$LOWER/e5f/p1/prog2")
    kill -9 "$p1a" "$p1b" 2>/dev/null; wait "$p1a" "$p1b" 2>/dev/null
    rm -f /tmp/e5p1.r1 /tmp/e5p1.r2
    echo "e5p1 $fs: truncate lower=$p1lt layer=$p1yt; O_RDONLY|O_TRUNC lower=$p1lo layer=$p1yo; sizes after: $p1s1 $p1s2 (of $p1size)"
    [ "$p1lt" = 26 ] && [ "$p1lo" = 26 ] || fail "e5p1-control-$fs (the lower did not refuse with ETXTBSY)"
    [ "$p1yt" = 26 ] || fail "e5p1-truncate-$fs (the layer answered $p1yt where the lower refuses with ETXTBSY=26)"
    [ "$p1yo" = 26 ] || fail "e5p1-otrunc-$fs (the layer answered $p1yo where the lower refuses with ETXTBSY=26)"
    [ "$p1s1" = "$p1size" ] && [ "$p1s2" = "$p1size" ] || fail "e5p1-size-$fs (a running program's file changed size)"
    # the programs are gone: the same calls through the layer now succeed
    p1yt=$("$BIN/asuid" 1001 "$BIN/e5-private" truncate "$LAYER/p1/prog1" | e5f_field truncate)
    p1yo=$("$BIN/asuid" 1001 "$BIN/e5-private" otrunc "$LAYER/p1/prog2" | e5f_field otrunc)
    [ "$p1yt" = 0 ] && [ "$p1yo" = 0 ] &&
        [ "$(stat -c %s "$LOWER/e5f/p1/prog1")" = 0 ] && [ "$(stat -c %s "$LOWER/e5f/p1/prog2")" = 0 ] ||
        fail "e5p1-after-$fs (truncate $p1yt, O_TRUNC $p1yo once the programs exited)"
    e5f_done "$fs"
done
echo "E5FIX_P1_PASS: truncate(2) and open(O_RDONLY|O_TRUNC) through the layer of a file a running program was executed from refused with ETXTBSY as on the lower, and accepted once it exited (ext4, btrfs, XFS)"
fi

if want e5p2; then
for fs in ext4 btrfs xfs; do
    e5f_lower "$fs"
    mkdir "$LOWER/e5f/p2" && head -c 4096 /dev/zero > "$LOWER/e5f/p2/f" &&
        chown 1001:1001 "$LOWER/e5f/p2/f" && chmod 0644 "$LOWER/e5f/p2/f" || fail "e5p2-setup-$fs"
    # the layer inode is cached (and its flags copied) before the lower changes behind it
    stat "$LAYER/p2/f" > /dev/null && "$BIN/asuid" 1001 "$BIN/e5-private" appendcheck "$LAYER/p2/f" > /dev/null ||
        fail "e5p2-cache-$fs"
    "$BIN/e5-private" setappend "$LOWER/e5f/p2/f" 1 || fail "e5p2-chattr-$fs"
    p2y=$("$BIN/asuid" 1001 "$BIN/e5-private" appendcheck "$LAYER/p2/f") || fail "e5p2-layer-$fs"
    p2yt=$("$BIN/asuid" 1001 "$BIN/e5-private" truncate "$LAYER/p2/f" | e5f_field truncate)
    p2yo=$("$BIN/asuid" 1001 "$BIN/e5-private" otrunc "$LAYER/p2/f" | e5f_field otrunc)
    p2yi=$("$BIN/asuid" 1001 "$BIN/e5-private" appendio "$LAYER/p2/f") || fail "e5p2-appendio-layer-$fs"
    p2l=$("$BIN/asuid" 1001 "$BIN/e5-private" appendcheck "$LOWER/e5f/p2/f") || fail "e5p2-lower-$fs"
    p2lt=$("$BIN/asuid" 1001 "$BIN/e5-private" truncate "$LOWER/e5f/p2/f" | e5f_field truncate)
    p2lo=$("$BIN/asuid" 1001 "$BIN/e5-private" otrunc "$LOWER/e5f/p2/f" | e5f_field otrunc)
    p2li=$("$BIN/asuid" 1001 "$BIN/e5-private" appendio "$LOWER/e5f/p2/f") || fail "e5p2-appendio-lower-$fs"
    p2size=$(stat -c %s "$LOWER/e5f/p2/f")
    "$BIN/e5-private" setappend "$LOWER/e5f/p2/f" 0 || fail "e5p2-unchattr-$fs"
    p2lw=$(echo "$p2l" | e5f_field wronly); p2lm=$(echo "$p2l" | e5f_field mmap)
    p2yw=$(echo "$p2y" | e5f_field wronly); p2ym=$(echo "$p2y" | e5f_field mmap)
    echo "e5p2 $fs: O_WRONLY lower=$p2lw layer=$p2yw; shared writable mmap lower=$p2lm layer=$p2ym; truncate lower=$p2lt layer=$p2yt; O_RDONLY|O_TRUNC lower=$p2lo layer=$p2yo; size after: $p2size"
    [ "$p2lw" = 1 ] && [ "$p2lm" = 13 ] && [ "$p2lt" = 1 ] && [ "$p2lo" = 1 ] ||
        fail "e5p2-control-$fs (the lower did not refuse as expected: EPERM=1, EACCES=13)"
    [ "$p2yw" = "$p2lw" ] || fail "e5p2-wronly-$fs (the layer answered $p2yw, the lower $p2lw)"
    [ "$p2ym" = "$p2lm" ] || fail "e5p2-mmap-$fs (the layer answered $p2ym, the lower $p2lm)"
    [ "$p2yt" = "$p2lt" ] || fail "e5p2-truncate-$fs (the layer answered $p2yt, the lower $p2lt)"
    [ "$p2yo" = "$p2lo" ] || fail "e5p2-otrunc-$fs (the layer answered $p2yo, the lower $p2lo)"
    [ "$p2size" = 4096 ] || fail "e5p2-size-$fs (the append-only file changed size: $p2size)"
    # RWF_NOAPPEND (asynchronous first: nothing has refreshed the layer inode's flags yet),
    # then ftruncate(2) of an O_APPEND open; the lower refuses all three with EPERM
    echo "e5p2 $fs: O_RDWR|O_APPEND lower: $p2li; layer: $p2yi"
    p2la=$(echo "$p2li" | e5f_field aio); p2ls=$(echo "$p2li" | e5f_field sync)
    p2lf=$(echo "$p2li" | e5f_field ftruncate)
    p2ya=$(echo "$p2yi" | e5f_field aio); p2ys=$(echo "$p2yi" | e5f_field sync)
    p2yf=$(echo "$p2yi" | e5f_field ftruncate)
    [ "$p2la" = 1 ] && [ "$p2ls" = 1 ] && [ "$p2lf" = 1 ] ||
        fail "e5p2-control-io-$fs (the lower did not refuse with EPERM=1: $p2li)"
    [ "$p2ya" = "$p2la" ] || fail "e5p2-noappend-aio-$fs (the layer answered $p2ya, the lower $p2la)"
    [ "$p2ys" = "$p2ls" ] || fail "e5p2-noappend-sync-$fs (the layer answered $p2ys, the lower $p2ls)"
    [ "$p2yf" = "$p2lf" ] || fail "e5p2-ftruncate-$fs (the layer answered $p2yf, the lower $p2lf)"
    [ "$(echo "$p2yi" | e5f_field intact)" = 1 ] && [ "$(echo "$p2li" | e5f_field intact)" = 1 ] ||
        fail "e5p2-content-$fs (the append-only file no longer holds its 4096 zero bytes)"
    # append-only cleared on the lower: the same calls through the layer are accepted again,
    # after a stat that refreshes the layer inode's flags (a stale S_APPEND left on it would
    # refuse more than the lower, the other direction, known since journal 0079)
    stat "$LAYER/p2/f" > /dev/null || fail "e5p2-restat-$fs"
    p2y=$("$BIN/asuid" 1001 "$BIN/e5-private" appendcheck "$LAYER/p2/f") || fail "e5p2-after-$fs"
    [ "$(echo "$p2y" | e5f_field wronly)" = 0 ] && [ "$(echo "$p2y" | e5f_field mmap)" = 0 ] ||
        fail "e5p2-after-$fs (refused once append-only was cleared: $p2y)"
    # immutable on the lower behind a cached layer inode: the open for writing is decided on
    # the lower inode (moobl_permission()), as backing_file_open() decides it upstream
    head -c 4096 /dev/zero > "$LOWER/e5f/p2/g" && chown 1001:1001 "$LOWER/e5f/p2/g" &&
        chmod 0644 "$LOWER/e5f/p2/g" || fail "e5p2-setup-immutable-$fs"
    stat "$LAYER/p2/g" > /dev/null && [ "$("$BIN/asuid" 1001 "$BIN/e5-private" wopen "$LAYER/p2/g" |
        e5f_field wopen)" = 0 ] || fail "e5p2-cache-immutable-$fs"
    "$BIN/e5-private" setimmutable "$LOWER/e5f/p2/g" 1 || fail "e5p2-chattr-immutable-$fs"
    p2yv=$("$BIN/asuid" 1001 "$BIN/e5-private" wopen "$LAYER/p2/g" | e5f_field wopen)
    p2lv=$("$BIN/asuid" 1001 "$BIN/e5-private" wopen "$LOWER/e5f/p2/g" | e5f_field wopen)
    "$BIN/e5-private" setimmutable "$LOWER/e5f/p2/g" 0 || fail "e5p2-unchattr-immutable-$fs"
    echo "e5p2 $fs: immutable, O_WRONLY lower=$p2lv layer=$p2yv"
    [ "$p2lv" = 1 ] || fail "e5p2-control-immutable-$fs (the lower answered $p2lv, not EPERM=1)"
    [ "$p2yv" = "$p2lv" ] || fail "e5p2-immutable-$fs (the layer answered $p2yv, the lower $p2lv)"
    e5f_done "$fs"
done
echo "E5FIX_P2_PASS: a file made append-only on the lower behind a cached layer inode: O_WRONLY, a shared writable mapping, truncate(2) and O_TRUNC, an RWF_NOAPPEND write (Linux AIO and pwritev2) and ftruncate(2) of an O_APPEND open refused through the layer as on the lower, the content unchanged, accepted again once cleared; a file made immutable behind a cached layer inode: O_WRONLY refused as on the lower (ext4, btrfs, XFS)"
fi
