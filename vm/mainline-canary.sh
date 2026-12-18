#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Build canary (journal 0326): builds the layer module against the newest mainline tag (a release
# or an -rc) of torvalds/linux, from a shallow clone configured with x86_64_defconfig and
# modules_prepare. It runs nothing: a kernel the module builds against is not thereby supported
# or tested (docs/compatibility.md, scripts/supported-kernels). The point is to learn that a
# coming release breaks the build before a distribution ships it, as happened to bcachefs once
# it was outside the tree. Usage: sh vm/mainline-canary.sh [WORKDIR]; prints MAINLINE_CANARY_PASS.
set -eu
REPO=$(cd "$(dirname "$0")/.." && pwd)
W=${1:-$REPO/build/canary}
URL=https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git
tag=$(git ls-remote --tags --refs "$URL" 'v[0-9]*' | sed 's|.*refs/tags/||' |
    sed 's/$/-zz/; s/-rc/~rc/' | sort -V | tail -n 1 | sed 's/~rc/-rc/; s/-zz$//')
[ -n "$tag" ] || { echo "mainline-canary: no tag found" >&2; exit 1; }
echo "newest mainline tag: $tag"
rm -rf "$W"; mkdir -p "$W"
git -c advice.detachedHead=false clone -q --depth 1 --branch "$tag" "$URL" "$W/linux"
make -s -C "$W/linux" x86_64_defconfig
make -s -C "$W/linux" -j"$(nproc)" modules_prepare
mkdir "$W/src"
git -c safe.directory="$REPO" -C "$REPO" archive HEAD | tar -x -C "$W/src"   # the committed tree, without build/
make -C "$W/src" layer KDIR="$W/linux" 2>&1 | tee "$W/build.log"
[ -f "$W/src/layer/moobfs_layer.ko" ] || { echo "MAINLINE_CANARY_FAIL: no module for $tag"; exit 1; }
if grep -q 'warning:' "$W/build.log"; then echo "mainline-canary: the build printed warnings (above)"; fi
echo "MAINLINE_CANARY_PASS: layer built against $tag"
