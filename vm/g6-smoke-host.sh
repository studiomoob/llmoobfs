#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Non-gating G6 smoke on the Debian x86-64 host with pinned G5 assets.
# Run only after a dedicated QEMU window is agreed. Usage: sh vm/g6-smoke-host.sh RUN_ID SOURCE_COMMIT
set -eu
PATH="$HOME/.venv-vng/bin:/usr/sbin:/sbin:$PATH"
export PATH

[ "$#" -eq 2 ] || { echo 'usage: g6-smoke-host.sh RUN_ID SOURCE_COMMIT' >&2; exit 64; }
run_id=$1 source_commit=$2
case "$run_id" in ''|*[!a-zA-Z0-9_-]*) echo 'invalid run id' >&2; exit 64 ;; esac
case "$source_commit" in *[!0-9a-f]*|'') echo 'invalid source commit' >&2; exit 64 ;; esac
[ "${#source_commit}" -ge 7 ] || { echo 'short source commit' >&2; exit 64; }
command -v vng >/dev/null || { echo 'vng unavailable' >&2; exit 1; }
command -v qemu-system-x86_64 >/dev/null || { echo 'QEMU unavailable' >&2; exit 1; }
if pgrep -f '[q]emu-system' >/dev/null; then
    echo 'another QEMU VM is active; G6 smoke not started' >&2
    exit 1
fi

repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
actual_commit=$(git -C "$repo" rev-parse HEAD)
case "$actual_commit" in
    "$source_commit"*) ;;
    *) echo 'source checkout does not match SOURCE_COMMIT' >&2; exit 1 ;;
esac
if ! git -C "$repo" diff --quiet -- || ! git -C "$repo" diff --cached --quiet --; then
    echo 'source checkout has uncommitted tracked changes' >&2
    exit 1
fi
kernel=$(uname -r)
if [ ! -d "/lib/modules/$kernel/build" ] ||
    [ ! -f /opt/g5-0197/data/longmemeval_s_cleaned.json ] ||
    [ ! -d /opt/g5-0197/model ] ||
    [ ! -x /opt/g5-0197/venv/bin/python ]; then
    echo 'kernel headers or pinned G5 assets unavailable' >&2
    exit 1
fi
out="$repo/build/g6-smoke/$run_id"
mkdir -p "$repo/build/g6-smoke"
mkdir "$out" || { echo 'run output already exists' >&2; exit 1; }

make -C "$repo" layer KDIR="/lib/modules/$kernel/build" > "$out/build.log" 2>&1 || {
    echo 'module build failed; see build.log' >&2
    exit 1
}
cp "$repo/layer/moobfs_layer.ko" "$out/moobfs_layer.ko"
disk="$out/lower.img"
( set -C; : > "$disk" ) || { echo 'disk path already exists' >&2; exit 1; }
truncate -s 8G "$disk"
mke2fs -q -F -t ext4 -L moobg6smoke "$disk"
{
    printf 'source_commit=%s\nkernel=%s\n' "$source_commit" "$kernel"
    /opt/g5-0197/venv/bin/python --version
    sha256sum "$out/moobfs_layer.ko" /opt/g5-0197/data/longmemeval_s_cleaned.json \
        /opt/g5-0197/model/model.safetensors
} > "$out/environment.txt"

rc=0
vng -r --user root --cpus 4 --memory 8G --disk "$disk" --rwdir "$out" \
    --exec "sh $repo/vm/g6-smoke-guest.sh $out" > "$out/console.log" 2>&1 || rc=$?
[ "$rc" -eq 0 ] || { echo 'G6 smoke guest failed; see console.log' >&2; exit 1; }
grep -q '^G6_SMOKE_EPISODE_COMPLETE ' "$out/console.log" || {
    echo 'G6 smoke completion marker absent; see console.log' >&2
    exit 1
}
printf 'G6_SMOKE_HOST_DONE: %s (exploratory, not a G6 gate result)\n' "$out"
