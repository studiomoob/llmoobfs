#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# ADR-0057 (accepted 2026-12-19): builds the Arch packages moobfs-dkms and moobfs-tools from
# packaging/arch/PKGBUILD, that is from the release tarball of TAG pinned there by SHA-256, in an
# archlinux container pinned by digest whose pacman reads the Arch Linux Archive of one fixed
# day. Needs Docker and git; nothing is installed on the host. Writes to OUTDIR:
#   *.pkg.tar.zst   the packages
#   SHA256SUMS      their hashes
#   .SRCINFO        `makepkg --printsrcinfo`; the build fails if it differs from packaging/arch/.SRCINFO
#   namcap.txt      namcap on the PKGBUILD and on each package
#   probe.txt       with MOOB_ARCH_PROBE=1: the DKMS tree compiled against the archive day's
#                   linux-headers and linux-lts-headers with dkms.conf's MAKE line
#
#   sh scripts/build-arch.sh TAG OUTDIR
#
# TAG must be the PKGBUILD's tag (update pkgver and sha256sums first, ADR-0057 decision 5).
# SOURCE_DATE_EPOCH is the tag's commit time, so two builds give the same bytes. Existing files
# in OUTDIR are not replaced without FORCE=1 (AGENTS.md).
set -eu
cd "$(dirname "$0")/.."
die() { echo "build-arch: $*" >&2; exit 1; }
[ $# -eq 2 ] || die "usage: sh scripts/build-arch.sh TAG OUTDIR"
TAG=$1 OUT=$2
# pins; scripts/check-pins.sh prints them
IMAGE=archlinux:base-devel@sha256:77c25013573c376b92eb96021aa0e2920d7430c0cb81c44dcfe98838d4b05b4a
ARCHIVE_DAY=2026/12/15
want=$(sed -n 's/^pkgver=//p' packaging/arch/PKGBUILD)
[ "$TAG" = "v$want-experimental" ] || die "TAG $TAG is not the PKGBUILD's (v$want-experimental)"
command -v docker >/dev/null 2>&1 || die "docker not found"
epoch=$(git log -1 --format=%ct "$TAG" 2>/dev/null) || die "tag $TAG not in this repository (git fetch --tags)"
mkdir -p "$OUT"
if [ "${FORCE:-}" != 1 ] && [ -n "$(ls -A "$OUT" 2>/dev/null)" ]; then
	die "$OUT is not empty; FORCE=1 to replace what is there"
fi
rm -f "$OUT"/*.pkg.tar.zst "$OUT/SHA256SUMS" "$OUT/.SRCINFO" "$OUT/namcap.txt" "$OUT/probe.txt"
OUT=$(cd "$OUT" && pwd)
docker run --rm --platform linux/amd64 -e SOURCE_DATE_EPOCH="$epoch" -e ARCHIVE_DAY="$ARCHIVE_DAY" \
	-e PROBE="${MOOB_ARCH_PROBE:-0}" -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
	-v "$PWD/packaging/arch:/in:ro" -v "$OUT:/out" "$IMAGE" bash -euo pipefail -c '
trap "chown -R \$HOST_UID:\$HOST_GID /out" EXIT
echo "Server = https://archive.archlinux.org/repos/$ARCHIVE_DAY/\$repo/os/\$arch" >/etc/pacman.d/mirrorlist
pacman -Syyu --noconfirm --needed namcap dkms >/dev/null
useradd -m builder
install -d -o builder /build
cp /in/PKGBUILD /in/moobfs-dkms.install /build/
chown builder /build/*
cd /build
# makepkg as a user; the same path, user and environment in every run
su builder -c "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH makepkg --noconfirm --cleanbuild" >/out/makepkg.log 2>&1 ||
	{ tail -n 40 /out/makepkg.log >&2; exit 1; }
su builder -c "makepkg --printsrcinfo" >/out/.SRCINFO
if ! cmp -s /out/.SRCINFO /in/.SRCINFO; then
	diff -u /in/.SRCINFO /out/.SRCINFO >&2 || true
	echo "build-arch: packaging/arch/.SRCINFO is stale; copy $(basename /out)/.SRCINFO over it" >&2
	stale=1
fi
cp ./*.pkg.tar.zst /out/
{ echo "== namcap PKGBUILD"; namcap PKGBUILD; for p in ./*.pkg.tar.zst; do echo "== namcap ${p#./}"; namcap "$p"; done; } >/out/namcap.txt 2>&1
(cd /out && sha256sum ./*.pkg.tar.zst | sed "s|  \./|  |" >SHA256SUMS)
if [ "$PROBE" = 1 ]; then
	pacman -S --noconfirm --needed linux-headers linux-lts-headers >/dev/null
	tree=$(mktemp -d)
	bsdtar -xf /out/moobfs-dkms-*.pkg.tar.zst -C "$tree" usr/src
	src=$(echo "$tree"/usr/src/moobfs-*)
	for k in /usr/lib/modules/*/build; do
		r=$(basename "$(dirname "$k")")
		b=$(mktemp -d); cp -R "$src"/. "$b"
		if make -C "$k" M="$b/layer" KCFLAGS=-ffile-prefix-map="$b/=" modules >"$b/log" 2>&1; then
			echo "PROBE $r: built $(sha256sum "$b/layer/moobfs_layer.ko" | cut -c1-64)"
		else
			echo "PROBE $r: failed: $(grep -m1 -E "error" "$b/log")"
		fi
		bx=$(sed -n "s/^BUILD_EXCLUSIVE_KERNEL=\"\(.*\)\"$/\1/p" "$src/dkms.conf")
		[[ $r =~ $bx ]] && echo "PROBE $r: listed in BUILD_EXCLUSIVE_KERNEL" || echo "PROBE $r: not listed in BUILD_EXCLUSIVE_KERNEL; the dkms hook skips it"
	done >/out/probe.txt
fi
exit "${stale:-0}"
'
cat "$OUT/SHA256SUMS"
echo "build-arch: packages, .SRCINFO and namcap.txt in $OUT"
