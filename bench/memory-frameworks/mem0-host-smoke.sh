#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Host side of the mem0 smoke (ADR-0064 phase 4, journal 0401), as host-smoke.sh. From the
# repository root, on a Linux host with KVM, virtme-ng and a guest kernel tree:
#   MEM0FW_PY=/path/to/venv/bin/python MEM0FW_QDRANT=/path/to/qdrant \
#       sh bench/memory-frameworks/mem0-host-smoke.sh KDIR OUT [SERIES...]
# MEM0FW_PY: a venv made from requirements-mem0.txt (the guest shares the host's root).
# MEM0FW_QDRANT: the server binary of the pinned Qdrant image (config-mem0.md). Builds the
# layer for KDIR, boots one guest (4 vCPUs, 6 GB, a fresh 2 GB ext4 disk) and runs
# mem0-guest-smoke.sh for each series (default: contract realistic). MEM0FW_SYSTEMS: the runs
# of each series (mem0-guest-smoke.sh; default "app post pre").
set -eu
K=$1 OUT=$2; shift 2
[ $# -gt 0 ] || set -- contract realistic
[ ! -e "$OUT" ] || { echo "mem0-host-smoke.sh: $OUT exists" >&2; exit 1; }
SRC=$(pwd)
mkdir -p "$OUT"
make layer KDIR="$K" > "$OUT/build.log" 2>&1
cp layer/moobfs_layer.ko "$OUT/"
truncate -s 2G "$OUT/disk.img"
ln -sfn "$OUT/disk.img" "$OUT/moob-memfw"
cd "$OUT" && vng --run "$K/arch/x86/boot/bzImage" --user root --cpus 4 --memory 6G --verbose --rwdir "$OUT" --disk moob-memfw \
    --exec "GLOG=$OUT/guest.log MEM0FW_PY='${MEM0FW_PY:-python3}' MEM0FW_QDRANT='${MEM0FW_QDRANT:-qdrant}' MEM0FW_ARGS='${MEM0FW_ARGS:-}' MEM0FW_SYSTEMS='${MEM0FW_SYSTEMS:-app post pre}' sh $SRC/bench/memory-frameworks/mem0-guest-smoke.sh $SRC $OUT $*" \
    > "$OUT/console.log" 2>&1 || true
rm -f "$OUT/disk.img" "$OUT/moob-memfw"
grep -a -E '^MEM0FW' "$OUT/guest.log" | tail -40
