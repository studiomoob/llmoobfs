#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Host side of the comparison harness's smoke (journal 0379). From the repository root, on a
# Linux host with KVM, virtme-ng and a guest kernel tree (bench/agent-trials/kernel-build.sh):
#   sh bench/compare-mcp/host-smoke.sh KDIR OUT [SYSTEM...]       (default: floor moobfs)
# Builds the layer for KDIR and bench/gen, boots one guest (4 vCPUs, 6 GB, a fresh 2 GB ext4
# disk) and runs guest-smoke.sh. CMCP_ARGS passes extra options to harness.py run.
# For fuse-kernel and fuse-user (journal 0389): E10FS=PATH names the opponent built by
# bench/e10/build.sh and LIBFUSE_LIB=DIR the libfuse it links (bench/e10/libfuse-build.sh's
# prefix/lib); both are copied into OUT/e10 for the guest.
# CMCP_QDRANT names the Qdrant server's binary for the qdrant system (journal 0391) and the
# mem0-* systems (journal 0407).
# CMCP_PY names the guest's Python for langgraph-moobfs, one with LangGraph (journal 0397), or
# for mem0-*, one with mem0 (journal 0407).
# CMCP_AIM names ai-memory's binary for the aimemory-* systems, CMCP_MCP_SITE the site-packages
# of a venv with bench/memory-frameworks/requirements-mcp.txt for aimemory-moobfs (journal 0409).
# CMCP_MEM sets the guest's memory (default 6G). mem0's ranking runs (--mem0-rank) use 12G,
# the maintainer's decision of 2026-12-31 (journal 0407): every process loads the models; the
# other runs keep 6G.
set -eu
K=$1 OUT=$2; shift 2
[ $# -gt 0 ] || set -- floor moobfs
[ ! -e "$OUT" ] || { echo "host-smoke.sh: $OUT exists" >&2; exit 1; }
SRC=$(pwd)
mkdir -p "$OUT"
make layer KDIR="$K" > "$OUT/build.log" 2>&1
cp layer/moobfs_layer.ko "$OUT/"
gcc -O2 -Wall -o "$OUT/gen" bench/gen.c -lm
if [ -n "${E10FS:-}" ]; then
    mkdir -p "$OUT/e10"
    cp "$E10FS" "$OUT/e10/e10fs"
    [ -z "${LIBFUSE_LIB:-}" ] || cp -a "$LIBFUSE_LIB"/libfuse3.so* "$OUT/e10/"
fi
truncate -s 2G "$OUT/disk.img"
ln -sfn "$OUT/disk.img" "$OUT/moob-cmcp"
cd "$OUT" && vng --run "$K/arch/x86/boot/bzImage" --user root --cpus 4 --memory "${CMCP_MEM:-6G}" --verbose --rwdir "$OUT" --disk moob-cmcp \
    --exec "GLOG=$OUT/guest.log CMCP_ARGS='${CMCP_ARGS:-}' CMCP_QDRANT='${CMCP_QDRANT:-}' CMCP_PY='${CMCP_PY:-python3}' CMCP_AIM='${CMCP_AIM:-}' CMCP_MCP_SITE='${CMCP_MCP_SITE:-}' sh $SRC/bench/compare-mcp/guest-smoke.sh $SRC $OUT $*" \
    > "$OUT/console.log" 2>&1 || true
rm -f "$OUT/disk.img" "$OUT/moob-cmcp"
grep -a -E '^(COMPARE_MCP|[0-9]+ )' "$OUT/guest.log" | tail -60
