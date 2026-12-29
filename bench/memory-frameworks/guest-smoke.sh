#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Inside the virtme-ng guest of bench/memory-frameworks/host-smoke.sh, as root (journal 0386).
# Usage: sh guest-smoke.sh SRC OUT SERIES... Each series gets a fresh lower on one ext4 disk,
# the layer mounted with domain_depth=1, and memfw.py's LangGraph run on MoobStore.
set -u
SRC=$1 OUT=$2; shift 2
export PATH=/usr/sbin:/sbin:/usr/bin:/bin
[ -n "${GLOG:-}" ] && exec > "$GLOG" 2>&1
echo "MEMFW_GUEST: kernel $(uname -r), $(nproc) CPUs"
DISK=$(for d in /sys/block/vd*; do [ "$(cat "$d/serial" 2>/dev/null)" = moob-memfw ] && echo "/dev/${d##*/}"; done)
[ -b "$DISK" ] || { echo "MEMFW_FAIL: no disk"; exit 1; }
mkfs.ext4 -q -F "$DISK" || exit 1
mkdir -p /tmp/f/disk && mount -t ext4 "$DISK" /tmp/f/disk && chmod 755 /tmp/f /tmp/f/disk || exit 1
insmod "$OUT/moobfs_layer.ko" || { echo "MEMFW_FAIL: insmod"; exit 1; }
for series in "$@"; do
    L=/tmp/f/disk/$series-lower M=/tmp/f/m-$series
    mkdir -p "$L" "$M" && chmod 755 "$L" "$M"
    mount -t moobfs_layer -o "lower=$L,domain_depth=1" none "$M" || { echo "MEMFW_FAIL: mount"; exit 1; }
    echo "MEMFW_STEP $series start $(date -u +%T)"
    # shellcheck disable=SC2086
    PYTHONPATH="$SRC/python/src" timeout "${MEMFW_TIMEOUT:-900}" "$MEMFW_PY" \
        "$SRC/bench/memory-frameworks/memfw.py" run --backend moobfs --series "$series" \
        --root "$M" --lower "$L" ${MEMFW_ARGS:-} "$OUT/run-$series"
    echo "MEMFW_STEP $series rc=$? end $(date -u +%T)"
    umount "$M"
done
dmesg | grep -E 'BUG:|WARNING:|Oops|moobfs' | head -20
echo "MEMFW_GUEST_DONE"
