#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Inside the virtme-ng guest of bench/compare-mcp/host-smoke.sh, as root (journals 0379, 0388).
# The host's root is the guest's; OUT is writable. Usage: sh guest-smoke.sh SRC OUT SYSTEM...
# Each system gets a fresh directory on one ext4 disk, the harness's run and its judgement. The
# SQL back ends keep their indexes in /tmp/c/state-SYSTEM, off the ext4 disk (the root
# follower's fanotify mark covers that whole filesystem).
# qdrant (journal 0391) keeps its state in /tmp/c/state-qdrant, off the ext4 disk (the sync
# agent's fanotify mark covers that whole filesystem), and runs the server CMCP_QDRANT.
# langgraph-moobfs (journal 0397) needs LangGraph: CMCP_PY names a Python whose environment has
# bench/memory-frameworks/requirements-langgraph.txt (default python3).
# langgraph-sqlite (journal 0412) keeps its store's file in /tmp/c/disk/state-SYSTEM, on the ext4
# disk; langgraph-postgres needs MEMFW_PG and runs on the host.
# aimemory-* (journal 0409) run ai-memory's server CMCP_AIM with its data in
# /tmp/c/disk/state-SYSTEM, on the ext4 disk; aimemory-moobfs copies CMCP_MCP_SITE (the pinned
# mcp SDK) where the test users can read it.
# mem0-* (journal 0407) start their own Qdrant server, CMCP_QDRANT, with its storage in
# /tmp/c/state-SYSTEM; CMCP_PY names a Python with bench/memory-frameworks/requirements-mem0.txt.
set -u
SRC=$1 OUT=$2; shift 2
export PATH=/usr/sbin:/sbin:/usr/bin:/bin
[ -n "${GLOG:-}" ] && exec > "$GLOG" 2>&1
echo "COMPARE_MCP_GUEST: kernel $(uname -r), $(nproc) CPUs, $(awk '/MemTotal/ {print $2}' /proc/meminfo) kB, /tmp on $(stat -f -c %T /tmp)"
DISK=$(for d in /sys/block/vd*; do [ "$(cat "$d/serial" 2>/dev/null)" = moob-cmcp ] && echo "/dev/${d##*/}"; done)
[ -b "$DISK" ] || { echo "COMPARE_MCP_FAIL: no disk"; exit 1; }
mkfs.ext4 -q -F "$DISK" || exit 1
mkdir -p /tmp/c/disk && mount -t ext4 "$DISK" /tmp/c/disk && chmod 755 /tmp/c /tmp/c/disk || exit 1
ip link set lo up 2>/dev/null || true
insmod "$OUT/moobfs_layer.ko" || { echo "COMPARE_MCP_FAIL: insmod"; exit 1; }
# E10's opponent (journal 0389): copied where every test user can run it (the checkout and
# OUT are in a home directory they cannot read), and FUSE over io_uring turned on
E10ARGS=""
if [ -x "$OUT/e10/e10fs" ]; then
    mkdir -p /tmp/c/e10 && cp -a "$OUT/e10/." /tmp/c/e10/ && chmod -R a+rX /tmp/c/e10
    echo 1 > /sys/module/fuse/parameters/enable_uring 2>/dev/null
    echo "COMPARE_MCP_FUSE: enable_uring=$(cat /sys/module/fuse/parameters/enable_uring 2>/dev/null || echo absent) io_uring_disabled=$(cat /proc/sys/kernel/io_uring_disabled 2>/dev/null || echo absent)"
    E10ARGS="--e10fs /tmp/c/e10/e10fs"
fi
for sys in "$@"; do
    L=/tmp/c/disk/$sys-lower M=/tmp/c/m-$sys ST=
    mkdir -p "$L" "$M"
    case $sys in sql-*) ST="--state /tmp/c/state-$sys" ;;
        qdrant) ST="--state /tmp/c/state-$sys --qdrant ${CMCP_QDRANT:-}" ;;
        aimemory-*) ST="--state /tmp/c/disk/state-$sys --aim ${CMCP_AIM:-} --mcp-site ${CMCP_MCP_SITE:-/nonexistent}" ;;
        mem0-*) ST="--state /tmp/c/state-$sys --qdrant ${CMCP_QDRANT:-}" ;;
        langgraph-sqlite|langgraph-standin) ST="--state /tmp/c/disk/state-$sys" ;; esac
    case $sys in fuse-*) XA=$E10ARGS ;; *) XA="" ;; esac
    echo "COMPARE_MCP_STEP $sys start $(date -u +%T)"
    # shellcheck disable=SC2086
    # a hung run must not keep the guest, and the host's shared VM lock, forever
    timeout "${CMCP_TIMEOUT:-1800}" "${CMCP_PY:-python3}" -I "$SRC/bench/compare-mcp/harness.py" run --system "$sys" --scale S1 \
        --gen "$OUT/gen" --lower "$L" --mount "$M" --out "$OUT/run-$sys" $ST $XA ${CMCP_ARGS:-}
    echo "COMPARE_MCP_STEP $sys rc=$? end $(date -u +%T)"
done
dmesg | grep -E 'BUG:|WARNING:|Oops|moobfs|fuse' | head -20
echo "COMPARE_MCP_GUEST_DONE"
