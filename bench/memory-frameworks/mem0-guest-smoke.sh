#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Inside the virtme-ng guest of mem0-host-smoke.sh, as root (ADR-0064 phase 4, journal 0401).
# Usage: sh mem0-guest-smoke.sh SRC OUT SERIES... For each series, three runs, each on a fresh
# Qdrant server (MEM0FW_QDRANT, the binary of the pinned image) on 127.0.0.1 with a fresh API
# key: the app back end, then the hybrid MoobFS back end with read paths post and pre, each on
# a fresh lower on one ext4 disk mounted with domain_depth=1. MEM0FW_PY is a Python with the
# pinned mem0 requirements; MEM0FW_ARGS passes options to mem0_run.py. MEM0FW_SYSTEMS replaces
# the list of runs (default "app post pre"; "post check pre" for ADR-0067 step 1, journal 0413).
set -u
SRC=$1 OUT=$2; shift 2
export PATH=/usr/sbin:/sbin:/usr/bin:/bin MEM0_TELEMETRY=false MEM0_DIR=/tmp/mem0dir
[ -n "${GLOG:-}" ] && exec > "$GLOG" 2>&1
echo "MEM0FW_GUEST: kernel $(uname -r), $(nproc) CPUs"
ip link set lo up 2>/dev/null
DISK=$(for d in /sys/block/vd*; do [ "$(cat "$d/serial" 2>/dev/null)" = moob-memfw ] && echo "/dev/${d##*/}"; done)
[ -b "$DISK" ] || { echo "MEM0FW_FAIL: no disk"; exit 1; }
mkfs.ext4 -q -F "$DISK" || exit 1
mkdir -p /tmp/f/disk && mount -t ext4 "$DISK" /tmp/f/disk && chmod 755 /tmp/f /tmp/f/disk || exit 1
insmod "$OUT/moobfs_layer.ko" || { echo "MEM0FW_FAIL: insmod"; exit 1; }
"$MEM0FW_QDRANT" --version
n=0
qdrant_start() {
    n=$((n + 1))
    Q=/tmp/qd-$n; mkdir -p "$Q"; chmod 700 "$Q"
    MEM0FW_QDRANT_KEY=$(od -An -tx1 -N32 /dev/urandom | tr -d ' \n')
    export MEM0FW_QDRANT_KEY
    (cd "$Q" && env -i PATH=/usr/bin:/bin RUN_MODE=production TZ=Etc/UTC \
        QDRANT__SERVICE__HOST=127.0.0.1 QDRANT__SERVICE__HTTP_PORT=6333 \
        QDRANT__SERVICE__GRPC_PORT=6334 QDRANT__SERVICE__API_KEY="$MEM0FW_QDRANT_KEY" \
        QDRANT__SERVICE__ENABLE_STATIC_CONTENT=false QDRANT__TELEMETRY_DISABLED=true \
        QDRANT__STORAGE__STORAGE_PATH="$Q/storage" QDRANT__STORAGE__SNAPSHOTS_PATH="$Q/snap" \
        "$MEM0FW_QDRANT" > "$Q/qdrant.log" 2>&1 &
     echo $! > "$Q/pid")
    "$MEM0FW_PY" -I -c 'import time, urllib.request
for i in range(300):
    try:
        urllib.request.urlopen("http://127.0.0.1:6333/readyz", timeout=1); break
    except Exception: time.sleep(0.1)
else: raise SystemExit("qdrant not ready")' || { echo "MEM0FW_FAIL: qdrant"; cat "$Q/qdrant.log"; exit 1; }
}
qdrant_stop() { kill "$(cat "$Q/pid")"; sleep 1; }
for series in "$@"; do
    for sys in ${MEM0FW_SYSTEMS:-app post pre}; do
        qdrant_start
        echo "MEM0FW_STEP $series $sys start $(date -u +%T)"
        if [ "$sys" = app ]; then
            # shellcheck disable=SC2086
            PYTHONPATH="$SRC/python/src" timeout "${MEM0FW_TIMEOUT:-900}" "$MEM0FW_PY" \
                "$SRC/bench/memory-frameworks/mem0_run.py" --backend app --series "$series" \
                ${MEM0FW_ARGS:-} "$OUT/run-$series-app"
        else
            L=/tmp/f/disk/$series-$sys-lower M=/tmp/f/m-$series-$sys
            mkdir -p "$L" "$M" && chmod 755 "$L" "$M"
            mount -t moobfs_layer -o "lower=$L,domain_depth=1" none "$M" || { echo "MEM0FW_FAIL: mount"; exit 1; }
            # shellcheck disable=SC2086
            PYTHONPATH="$SRC/python/src" timeout "${MEM0FW_TIMEOUT:-900}" "$MEM0FW_PY" \
                "$SRC/bench/memory-frameworks/mem0_run.py" --backend moobfs --hybrid "$sys" \
                --series "$series" --root "$M" --lower "$L" --histdir "/tmp/hist-$series-$sys" \
                ${MEM0FW_ARGS:-} "$OUT/run-$series-$sys"
            rc=$?
            umount "$M"
        fi
        echo "MEM0FW_STEP $series $sys rc=${rc:-$?} end $(date -u +%T)"
        unset rc
        qdrant_stop
    done
done
dmesg | grep -E 'BUG:|WARNING:|Oops|moobfs' | head -20
echo "MEM0FW_GUEST_DONE"
