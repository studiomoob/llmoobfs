#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# E10 (docs/e10-fuse-comparison-plan.md): builds the FUSE opponent e10fs, its query client
# e10-query and the property oracle e10-oracle into BUILD_DIR (default build/e10), with the
# project's warnings. Linux only; needs a C compiler, pkg-config and libfuse3's development files.
# LIBFUSE_PREFIX=DIR builds against a libfuse installed there by bench/e10/libfuse-build.sh (the
# io_uring transport needs libfuse >= 3.18) and records it in the binary's run path.
#
#   sh bench/e10/build.sh [BUILD_DIR]
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:-$here/build/e10}
CC=${CC:-cc}
CFLAGS=${CFLAGS:--O2 -g}
WARN="-std=c11 -Wall -Wextra -Werror -Wconversion -Wshadow"
rpath=""
mkdir -p "$out"
if [ -n "${LIBFUSE_PREFIX:-}" ]; then
    pc=$(find "$LIBFUSE_PREFIX" -name fuse3.pc | head -n 1)
    [ -n "$pc" ] || { echo "e10 build: no fuse3.pc under $LIBFUSE_PREFIX" >&2; exit 1; }
    PKG_CONFIG_PATH=$(dirname "$pc")
    export PKG_CONFIG_PATH
    rpath="-Wl,-rpath,$(pkg-config --variable=libdir fuse3)"
fi
pkg-config --exists fuse3 ||
    { echo "e10 build: libfuse3 development files not found (apt install libfuse3-dev pkg-config, or LIBFUSE_PREFIX)" >&2; exit 1; }
# libfuse's headers are not ours to hold to -Wconversion
fcflags=$(pkg-config --cflags fuse3 | sed 's/-I/-isystem /g')
flibs=$(pkg-config --libs fuse3)
# shellcheck disable=SC2086
$CC $CFLAGS $WARN $fcflags -I"$here/include" -I"$here/tools" -I"$here/bench/e10" \
    "$here/bench/e10/e10fs.c" "$here/common/attr.c" $flibs $rpath -lpthread -o "$out/e10fs"
# shellcheck disable=SC2086
$CC $CFLAGS $WARN -I"$here/include" -I"$here/tools" -I"$here/bench" -I"$here/bench/e10" \
    "$here/bench/e10/e10-query.c" "$here/common/attr.c" -lm -o "$out/e10-query"
# shellcheck disable=SC2086
$CC $CFLAGS $WARN "$here/bench/e10/e10-oracle.c" -o "$out/e10-oracle"
echo "E10_BUILD_OK libfuse=$(pkg-config --modversion fuse3) out=$out"
