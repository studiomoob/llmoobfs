#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Host side of the ai-memory smoke (ADR-0064 phase 3, journal 0398), modelled on host-smoke.sh.
# From the repository root, on a Linux host with KVM, virtme-ng and a guest kernel tree
# (bench/agent-trials/kernel-build.sh):
#   sh bench/memory-frameworks/aimemory-host.sh KDIR AIM OUT [RUN...]
# AIM is ai-memory's binary from the pinned release (config-aimemory.md gives its checksum).
# Builds the layer for KDIR, boots one guest (4 vCPUs, 6 GB, a fresh 2 GB ext4 disk) and runs
# aimemory-guest.sh; RUN defaults to app-contract app-realistic c-contract c-realistic
# a-contract. Do not use a shared host's VM lock or CPUs without that host's rules.
set -eu
K=$1 AIM=$2 OUT=$3; shift 3
[ $# -gt 0 ] || set -- app-contract app-realistic c-contract c-realistic a-contract
[ ! -e "$OUT" ] || { echo "aimemory-host.sh: $OUT exists" >&2; exit 1; }
SRC=$(pwd)
mkdir -p "$OUT"
make layer KDIR="$K" > "$OUT/build.log" 2>&1
cp layer/moobfs_layer.ko "$OUT/"
sha256sum "$AIM" > "$OUT/ai-memory.sha256"
truncate -s 2G "$OUT/disk.img"
ln -sfn "$OUT/disk.img" "$OUT/moob-aimem"
cd "$OUT" && vng --run "$K/arch/x86/boot/bzImage" --user root --cpus 4 --memory 6G --verbose --rwdir "$OUT" --disk moob-aimem \
    --exec "GLOG=$OUT/guest.log AIMEM_ARGS='${AIMEM_ARGS:-}' sh $SRC/bench/memory-frameworks/aimemory-guest.sh $SRC $OUT $AIM $*" \
    > "$OUT/console.log" 2>&1 || true
rm -f "$OUT/disk.img" "$OUT/moob-aimem"
grep -a -E '^AIMEM' "$OUT/guest.log" | tail -40
