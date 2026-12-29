#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Host side of the memory-framework smoke (ADR-0064, journal 0386), modelled on
# bench/compare-mcp/host-smoke.sh. From the repository root, on a Linux host with KVM,
# virtme-ng and a guest kernel tree (bench/agent-trials/kernel-build.sh):
#   MEMFW_PY=/path/to/venv/bin/python sh bench/memory-frameworks/host-smoke.sh KDIR OUT [SERIES...]
# MEMFW_PY is a Python with langgraph installed (the guest shares the host's root, so a venv
# on the host works there). Builds the layer for KDIR, boots one guest (4 vCPUs, 6 GB, a fresh
# 2 GB ext4 disk) and runs guest-smoke.sh for each series (default: contract realistic).
# MEMFW_ARGS passes extra options to memfw.py run.
set -eu
K=$1 OUT=$2; shift 2
[ $# -gt 0 ] || set -- contract realistic
[ ! -e "$OUT" ] || { echo "host-smoke.sh: $OUT exists" >&2; exit 1; }
SRC=$(pwd)
mkdir -p "$OUT"
make layer KDIR="$K" > "$OUT/build.log" 2>&1
cp layer/moobfs_layer.ko "$OUT/"
truncate -s 2G "$OUT/disk.img"
ln -sfn "$OUT/disk.img" "$OUT/moob-memfw"
cd "$OUT" && vng --run "$K/arch/x86/boot/bzImage" --user root --cpus 4 --memory 6G --verbose --rwdir "$OUT" --disk moob-memfw \
    --exec "GLOG=$OUT/guest.log MEMFW_PY='${MEMFW_PY:-python3}' MEMFW_ARGS='${MEMFW_ARGS:-}' sh $SRC/bench/memory-frameworks/guest-smoke.sh $SRC $OUT $*" \
    > "$OUT/console.log" 2>&1 || true
rm -f "$OUT/disk.img" "$OUT/moob-memfw"
grep -a -E '^MEMFW' "$OUT/guest.log" | tail -40
