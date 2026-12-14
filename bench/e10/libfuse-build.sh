#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# E10 (docs/e10-fuse-comparison-plan.md): builds the pinned libfuse used by every FUSE contender
# of the comparison into BUILD_DIR/prefix (default build/e10/libfuse/prefix), never into the
# system. One library for all of them, so the FUSE configurations differ only in what they are
# meant to differ in (transport, passthrough, authorization). libfuse 3.18 is the first with the
# io_uring transport; Debian 13 ships 3.17. Needs: meson ninja-build pkg-config liburing-dev
# libnuma-dev and a C compiler. Fails unless the build found liburing and libnuma, since
# libfuse turns io_uring off silently without them.
#
#   sh bench/e10/libfuse-build.sh [BUILD_DIR]
#   then: LIBFUSE_PREFIX=BUILD_DIR/prefix sh bench/e10/build.sh
set -eu
VERSION=${LIBFUSE_VERSION:-3.18.3}
SHA256=${LIBFUSE_SHA256:-bcd19582c5e30f7fe45dd86a5540e998590aa01903afc7ebcbeea6c8ac5421ee}
here=$(cd "$(dirname "$0")/../.." && pwd)
build=${1:-$here/build/e10/libfuse}
mkdir -p "$build"
cd "$build"
tarball=fuse-$VERSION.tar.gz
[ -f "$tarball" ] || curl -fsSL -o "$tarball" "https://github.com/libfuse/libfuse/releases/download/fuse-$VERSION/$tarball"
echo "$SHA256  $tarball" | sha256sum -c -
[ -d "fuse-$VERSION" ] || tar -xzf "$tarball"
cd "fuse-$VERSION"
[ -d build ] || meson setup build --prefix="$build/prefix" --libdir=lib -Dexamples=false -Dutils=false \
    -Dtests=false -Duseroot=false -Dinitscriptdir= -Denable-io-uring=true
ninja -C build
grep -q '#define HAVE_URING' build/fuse_config.h ||
    { echo "libfuse-build: this libfuse has no io_uring (liburing-dev and libnuma-dev with SQE128 support needed)" >&2; exit 1; }
ninja -C build install
echo "E10_LIBFUSE_OK version=$VERSION io_uring=yes prefix=$build/prefix"
