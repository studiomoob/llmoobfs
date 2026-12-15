#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Builds the guest kernel of the agent-tool trials (journal 0344): the 7.3.4 release pinned in
# .github/workflows/kasan.yml, with virtme-ng's minimal config and guest.config, no sanitizer.
# Usage, from the repository root: sh bench/agent-trials/kernel-build.sh KCACHE
set -eu
KCACHE=$1
V=$(sed -n 's/^ *KERNEL734_VERSION: *//p' .github/workflows/kasan.yml)
SUM=$(sed -n 's/^ *KERNEL734_SHA256: *//p' .github/workflows/kasan.yml)
KDIR=$KCACHE/linux-$V
R=$(pwd)
if [ ! -d "$KDIR" ]; then
    mkdir -p "$KCACHE"
    curl -fsSL -o "$KCACHE/linux.tar.xz" "https://cdn.kernel.org/pub/linux/kernel/v${V%%.*}.x/linux-$V.tar.xz"
    echo "$SUM  $KCACHE/linux.tar.xz" | sha256sum -c -
    mkdir -p "$KDIR.tmp"
    tar -xJf "$KCACHE/linux.tar.xz" -C "$KDIR.tmp" --strip-components=1
    mv "$KDIR.tmp" "$KDIR"
    rm -f "$KCACHE/linux.tar.xz"
fi
cd "$KDIR"
vng --kconfig --config "$R/bench/agent-trials/guest.config"
for o in SECURITY_LANDLOCK USER_NS SECCOMP_FILTER EXT4_FS MODULES; do
    grep -q "^CONFIG_$o=y" .config || { echo "kernel-build: CONFIG_$o not set" >&2; exit 1; }
done
if grep -q '^CONFIG_KASAN=y' .config; then echo "kernel-build: KASAN is on" >&2; exit 1; fi
vng --build
echo "KERNEL_BUILD_PASS: $KDIR"
