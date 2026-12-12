# SPDX-License-Identifier: GPL-2.0-only
# shellcheck shell=sh
# Regression tests of the fixes of journal 0334, sourced by vm/suite.sh from $BIN, where
# vm/build-tests.sh copies this file. PRIVATE BRANCH ONLY until the disclosure of journal 0334:
# never push it. Each step runs on ext4, btrfs and XFS, the operation on the lower directly (the
# control) and the same operation through the layer, and passes when they agree.
#   e5p1  truncate(2) and open(O_RDONLY | O_TRUNC) of a file a running program was executed
#         from refused with ETXTBSY, as on the lower (tests/e5-private.c)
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
