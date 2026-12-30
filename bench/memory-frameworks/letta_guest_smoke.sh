#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Inside the virtme-ng guest of letta_host_smoke.sh, as root (ADR-0064 phase 2, journal 0399).
# Usage: sh letta_guest_smoke.sh SRC OUT SERIES... For each series: the plain back end on a
# fresh directory of the ext4 disk, then the MoobFS back end on a fresh lower with the layer
# mounted (domain_depth=1), after a probe of whether inotify sees writes on the mount.
set -u
SRC=$1 OUT=$2; shift 2
export PATH=/usr/sbin:/sbin:/usr/bin:/bin
[ -n "${GLOG:-}" ] && exec > "$GLOG" 2>&1
echo "LETTA_GUEST: kernel $(uname -r), $(nproc) CPUs, $(python3 -V)"
DISK=$(for d in /sys/block/vd*; do [ "$(cat "$d/serial" 2>/dev/null)" = moob-letta ] && echo "/dev/${d##*/}"; done)
[ -b "$DISK" ] || { echo "LETTA_FAIL: no disk"; exit 1; }
mkfs.ext4 -q -F "$DISK" || exit 1
mkdir -p /tmp/f/disk && mount -t ext4 "$DISK" /tmp/f/disk && chmod 755 /tmp/f /tmp/f/disk || exit 1
insmod "$OUT/moobfs_layer.ko" || { echo "LETTA_FAIL: insmod"; exit 1; }
R="$SRC/bench/memory-frameworks/letta_run.py"
for series in "$@"; do
    P=/tmp/f/disk/plain-$series
    mkdir -p "$P" && chmod 755 "$P"
    echo "LETTA_STEP plain $series start $(date -u +%T)"
    # shellcheck disable=SC2086
    timeout "${LETTA_TIMEOUT:-900}" python3 "$R" run --backend plain --series "$series" \
        --root "$P" ${LETTA_ARGS:-} "$OUT/run-plain-$series"
    echo "LETTA_STEP plain $series rc=$? end $(date -u +%T)"
    L=/tmp/f/disk/$series-lower M=/tmp/f/m-$series
    mkdir -p "$L" "$M" && chmod 755 "$L" "$M"
    mount -t moobfs_layer -o "lower=$L,domain_depth=1" none "$M" || { echo "LETTA_FAIL: mount"; exit 1; }
    echo "LETTA_PROBE mount $(python3 "$SRC/bench/memory-frameworks/letta_watch.py" probe "$M")"
    echo "LETTA_STEP moobfs $series start $(date -u +%T)"
    # shellcheck disable=SC2086
    PYTHONPATH="$SRC/python/src" timeout "${LETTA_TIMEOUT:-900}" python3 "$R" run \
        --backend moobfs --series "$series" --root "$M" --lower "$L" ${LETTA_ARGS:-} \
        "$OUT/run-moobfs-$series"
    echo "LETTA_STEP moobfs $series rc=$? end $(date -u +%T)"
    umount "$M"
done
dmesg | grep -E 'BUG:|WARNING:|Oops|moobfs' | head -20
echo "LETTA_GUEST_DONE"
