#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Guest half of g6-smoke-host.sh. Refuse any unexpected disk or reused path.
set -eu
PATH=/usr/sbin:/sbin:/usr/bin:/bin
export PATH

[ "$#" -eq 1 ] || exit 64
out=$1
repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
disk=/dev/vda
base=/tmp/moobg6-disk
mnt=/tmp/moobg6-layer
cg=/tmp/moobg6-cgroup
if [ ! -b "$disk" ] || [ "$(blkid -s LABEL -o value "$disk")" != moobg6smoke ]; then
    echo 'G6_SMOKE_REFUSED: disposable disk missing or wrong label' >&2
    exit 1
fi
if [ ! -f "$out/moobfs_layer.ko" ] || [ -e "$base" ] || [ -e "$mnt" ] ||
    [ -e "$cg" ] || [ -e "$out/run" ]; then
    echo 'G6_SMOKE_REFUSED: input missing or output path already exists' >&2
    exit 1
fi
mkdir "$base"
mount -t ext4 "$disk" "$base"
cleanup() {
    umount "$base" 2>/dev/null || true
}
trap cleanup EXIT

/opt/g5-0197/venv/bin/python "$repo/bench/client/g6_smoke.py" \
    --ko "$out/moobfs_layer.ko" \
    --data /opt/g5-0197/data/longmemeval_s_cleaned.json \
    --model /opt/g5-0197/model \
    --python /opt/g5-0197/venv/bin/python \
    --lower "$base/lower" --plain "$base/plain" --mnt "$mnt" \
    --cache-base "$base/cache" --bin "$base/bin" --work "$base/work" \
    --out-dir "$out/run" --restore-lower "$base/restore-lower" \
    --restore-plain "$base/restore-plain" --restore-cache "$base/restore-cache" \
    --cgroup-mount "$cg"
