#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Guest half of vm/m4-order-host.sh (ADR-0045 decision 4): builds the module and the tools for the
# running kernel, mounts the attached ext4 disk as the lower, and runs bench/m4-query.sh.
#   sh vm/m4-order-guest.sh KREL OUT REPS PROFILE SCALE COMMIT
set -eu
KREL=$1; OUT=$2; REPS=$3; PROFILE=$4; SCALE=$5; COMMIT=$6
fail() { echo "M4ORDER_FAIL: $*" | tee "$OUT/status"; exit 1; }
[ "$(uname -r)" = "$KREL" ] || fail "booted $(uname -r), not $KREL"
SRC=/opt/src
cd "$SRC"
make layer KDIR="/lib/modules/$KREL/build" > "$OUT/build-layer.log" 2>&1 || { tail -20 "$OUT/build-layer.log"; fail "make layer"; }
make bench-tools userspace-tools > "$OUT/build-tools.log" 2>&1 || { tail -20 "$OUT/build-tools.log"; fail "make tools"; }
dev=""
for d in /dev/sda /dev/vda; do
    [ -b "$d" ] && [ "$(blkid -o value -s LABEL "$d" 2>/dev/null)" = moobm4order ] && dev=$d
done
[ -n "$dev" ] || fail "no disk labelled moobm4order"
mkdir -p /srv/m4/ext4 /srv/m4/layer
mount "$dev" /srv/m4/ext4
echo "guest: $(uname -a); commit $COMMIT; $(nproc) cpus; $(grep MemTotal /proc/meminfo)" > "$OUT/guest.txt"
rc=0
sh bench/m4-query.sh --src "$SRC" --ko "$SRC/layer/moobfs_layer.ko" --fsdir /srv/m4/ext4 \
    --layer /srv/m4/layer --out "$OUT/m4q" --profile "$PROFILE" --scale "$SCALE" --reps "$REPS" \
    > "$OUT/m4q.log" 2>&1 || rc=$?
tail -5 "$OUT/m4q.log"
umount /srv/m4/ext4
[ "$rc" = 0 ] || fail "m4-query.sh rc=$rc"
echo "M4ORDER_DONE: $OUT/m4q" | tee "$OUT/status"
