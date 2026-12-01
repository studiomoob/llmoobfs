#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Host half of a G6 gate run under virtme-ng on the test host (ADR-0044).
# Refuses unless the host is free of other VMs and jobs, builds the module of SOURCE_COMMIT,
# creates a new disposable disk and runs the guest preflight (vm/g6-gate-guest.py).
# Usage: sh vm/g6-gate-host.sh RUN_ID SOURCE_COMMIT [calibrate|trial|gate]
#        (SOURCE_COMMIT: 40 hex digits; without a mode, the preflight only)
set -eu
PATH="$HOME/.venv-vng/bin:/usr/sbin:/sbin:$PATH"
export PATH

refuse() { echo "G6_GATE_REFUSED: $*" >&2; exit 1; }

[ "$#" -eq 2 ] || [ "$#" -eq 3 ] ||
    { echo 'usage: g6-gate-host.sh RUN_ID SOURCE_COMMIT [calibrate|trial|gate]' >&2; exit 64; }
run_id=$1 source_commit=$2 mode=${3:-preflight}
case "$mode" in preflight) guest_flag='' ;; calibrate|trial|gate) guest_flag=" --$mode" ;;
    *) echo 'mode must be calibrate, trial or gate' >&2; exit 64 ;; esac
case "$run_id" in ''|*[!a-zA-Z0-9_-]*) echo 'invalid run id' >&2; exit 64 ;; esac
case "$source_commit" in *[!0-9a-f]*|'') echo 'invalid source commit' >&2; exit 64 ;; esac
[ "${#source_commit}" -eq 40 ] || { echo 'source commit must have 40 hex digits' >&2; exit 64; }
command -v vng >/dev/null || refuse 'vng unavailable'
command -v qemu-system-x86_64 >/dev/null || refuse 'QEMU unavailable'

# Exclusive host (ADR-0044 decision 3). Match process names exactly, never command lines.
for name in qemu-system-x86 vng syz-manager fio; do
    if pgrep -x "$name" >/dev/null; then
        refuse "another job is running on the host ($name)"
    fi
done
load_before=$(cut -d' ' -f1-3 /proc/loadavg)
load1=${load_before%% *}
awk -v l="$load1" 'BEGIN { exit !(l < 1.0) }' || refuse "host load average $load1 is not below 1.0"

repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
[ "$(git -C "$repo" rev-parse HEAD)" = "$source_commit" ] ||
    refuse 'source checkout does not match SOURCE_COMMIT'
if ! git -C "$repo" diff --quiet -- || ! git -C "$repo" diff --cached --quiet --; then
    refuse 'source checkout has uncommitted tracked changes'
fi
kernel=$(uname -r)
[ -d "/lib/modules/$kernel/build" ] || refuse 'kernel headers unavailable'

out="$repo/build/g6-gate/$run_id"
mkdir -p "$repo/build/g6-gate"
mkdir "$out" || refuse 'run directory already exists'

make -C "$repo" layer KDIR="/lib/modules/$kernel/build" > "$out/build.log" 2>&1 ||
    refuse 'module build failed; see build.log'
cp "$repo/layer/moobfs_layer.ko" "$out/moobfs_layer.ko"
disk="$out/disk.img"
( set -C; : > "$disk" ) || refuse 'disk path already exists'
truncate -s 16G "$disk"
mke2fs -q -F -t ext4 -L moobg6gate "$disk"

started=$(date -u +%Y-%m-%dT%H:%M:%SZ)
rc=0
vng -r --user root --cpus 4 --memory 8G --disk "$disk" --rwdir "$out" \
    --exec "python3 $repo/vm/g6-gate-guest.py $run_id $source_commit $out$guest_flag" \
    > "$out/console.log" 2>&1 || rc=$?
ended=$(date -u +%Y-%m-%dT%H:%M:%SZ)
load_after=$(cut -d' ' -f1-3 /proc/loadavg)
{
    printf 'source_commit=%s\nrun_id=%s\nhost_kernel=%s\n' "$source_commit" "$run_id" "$kernel"
    printf 'started_utc=%s\nended_utc=%s\n' "$started" "$ended"
    printf 'load_before=%s\nload_after=%s\n' "$load_before" "$load_after"
    printf 'vng=%s\n' "$(vng --version 2>&1 | head -1)"
    printf 'qemu=%s\n' "$(qemu-system-x86_64 --version | head -1)"
    printf 'guest_rc=%s\n' "$rc"
} > "$out/host.txt"
# Another job that started while the guest ran voids the run (ADR-0044 decision 3).
for name in qemu-system-x86 syz-manager fio; do
    if pgrep -x "$name" >/dev/null; then
        echo 'G6_GATE_VOID: another job ran during the run' >> "$out/host.txt"
        refuse "another job started during the run ($name); the run is void"
    fi
done
[ "$rc" -eq 0 ] || refuse 'guest failed; see console.log'
grep -q '^G6_GATE_PREFLIGHT_OK ' "$out/console.log" || refuse 'preflight marker absent; see console.log'
if [ "$mode" = calibrate ]; then
    grep -q '^G6_CALIBRATION_PASS' "$out/console.log" || refuse 'calibration did not pass; see calibration.json'
fi
if [ "$mode" = trial ] || [ "$mode" = gate ]; then
    grep -q '^G6_GATE_EPISODE_COMPLETE' "$out/console.log" || refuse 'episode incomplete; see console.log'
    grep -E '^G6_CHECK_(PASS|FAIL)' "$out/console.log" | tail -1
fi
printf 'G6_GATE_HOST_PREFLIGHT_DONE: %s\n' "$out"
