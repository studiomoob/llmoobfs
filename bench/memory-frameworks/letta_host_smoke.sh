#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Host side of the Letta Code smoke (ADR-0064 phase 2, journal 0399), as host-smoke.sh does it
# for LangGraph. From the repository root, on a Linux host with KVM, virtme-ng and a guest kernel
# tree (bench/agent-trials/kernel-build.sh):
#   sh bench/memory-frameworks/letta_host_smoke.sh KDIR OUT [SERIES...]
# Builds the layer for KDIR, boots one guest (4 vCPUs, 6 GB, a fresh 2 GB ext4 disk) and runs
# letta_guest_smoke.sh: both back ends (plain ext4, then MoobFS) for each series (default:
# contract realistic). Standard library Python only (the host's python3, shared by the guest).
# LETTA_ARGS passes extra options to letta_run.py run.
set -eu
K=$1 OUT=$2; shift 2
[ $# -gt 0 ] || set -- contract realistic
[ ! -e "$OUT" ] || { echo "letta_host_smoke.sh: $OUT exists" >&2; exit 1; }
SRC=$(pwd)
mkdir -p "$OUT"
make layer KDIR="$K" > "$OUT/build.log" 2>&1
cp layer/moobfs_layer.ko "$OUT/"
truncate -s 2G "$OUT/disk.img"
ln -sfn "$OUT/disk.img" "$OUT/moob-letta"
cd "$OUT" && vng --run "$K/arch/x86/boot/bzImage" --user root --cpus 4 --memory 6G --verbose --rwdir "$OUT" --disk moob-letta \
    --exec "GLOG=$OUT/guest.log LETTA_ARGS='${LETTA_ARGS:-}' sh $SRC/bench/memory-frameworks/letta_guest_smoke.sh $SRC $OUT $*" \
    > "$OUT/console.log" 2>&1 || true
rm -f "$OUT/disk.img" "$OUT/moob-letta"
grep -a -E '^LETTA' "$OUT/guest.log" | tail -40
