#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# ADR-0056 (accepted 2026-12-19): builds the moobfs-dkms and moobfs-tools RPM packages of a tag, and the
# source package COPR or OBS would take, in pinned containers, so that the same tag gives the
# same packages on any host. Needs Docker and git with the tag. Nothing is installed on the host
# and nothing is published.
#
#   sh scripts/build-rpms.sh TAG OUTDIR [TARGET...]
#
# TARGET is fedora45 or tumbleweed (default: both). The sources are `git archive TAG`; the spec
# is packaging/rpm/moobfs.spec of the working tree, as COPR and OBS take a spec and a tarball.
# SOURCE_DATE_EPOCH is the tag's commit time; the build time, the files' times and the build
# host recorded in the packages come from it, not from the clock or the machine.
# Repositories, so that a later build installs the same toolchain:
#   fedora45    the image's `fedora` repository only (the release, which never changes after it
#               ships); `updates` is off
#   tumbleweed  one dated snapshot of download.opensuse.org/history/; the history keeps about
#               one month, so a Tumbleweed build cannot be repeated after its snapshot is gone
# OUTDIR must not exist (AGENTS.md); it gets one directory per target with the packages,
# packages.txt (the build's toolchain) and the logs. Prints MOOBFS_RPM: <sha256> <target>/<file>.
set -eu
FEDORA_IMAGE=fedora:45@sha256:a7d72ba2745b100a3351087472e5ee7b2450af7cf331e7673007e3817612839c
TW_IMAGE=opensuse/tumbleweed@sha256:f04b7aa6ef81516cac9a784e53073131d8b56fa2b374fd773ce34f3e567b2cae
TW_SNAPSHOT=20261216

if [ "${1:-}" = --in-container ]; then
	# /src.tar is the tag's tree (read-only), /moobfs.spec the spec, /out this target's output
	case $MOOB_TARGET in
	fedora45)
		dnf -y -q --disablerepo='*' --enablerepo=fedora --setopt=install_weak_deps=False \
			install rpm-build gcc make gzip findutils >/out/repo.log 2>&1 || { tail -n 20 /out/repo.log; exit 1; }
		;;
	tumbleweed)
		rm -f /etc/zypp/repos.d/*.repo
		zypper -q ar -f "https://download.opensuse.org/history/$MOOB_SNAPSHOT/tumbleweed/repo/oss/" snapshot-oss
		{ zypper -q --gpg-auto-import-keys refresh &&
			zypper -q -n install --no-recommends rpm-build gcc make gzip findutils; } \
			>/out/repo.log 2>&1 || { tail -n 20 /out/repo.log; exit 1; }
		;;
	*) echo "unknown target $MOOB_TARGET"; exit 64 ;;
	esac
	rpm -qa --qf '%{NAME} %{EPOCH}:%{VERSION}-%{RELEASE}.%{ARCH}\n' | sed 's/ (none):/ /' | sort >/out/packages.txt
	top=/build/rpmbuild
	mkdir -p $top/SOURCES $top/SPECS
	# the tarball compressed here, by the pinned image's gzip, without name or time
	gzip -n -9 </src.tar >"$top/SOURCES/moobfs-$MOOB_VERSION.tar.gz"
	cp /moobfs.spec $top/SPECS/moobfs.spec
	useradd -u 4242 -m builder >/dev/null 2>&1 || true
	chown -R 4242:4242 /build /out
	setpriv --reuid=4242 --regid=4242 --clear-groups -- env HOME=/tmp SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" \
		rpmbuild -ba --define "_topdir $top" \
		--define '_buildhost moobfs-rpm-build' \
		--define 'use_source_date_epoch_as_buildtime 1' \
		--define 'clamp_mtime_to_source_date_epoch 1' \
		--define 'source_date_epoch_from_changelog 0' \
		$top/SPECS/moobfs.spec >/out/rpmbuild.log 2>&1 || { tail -n 40 /out/rpmbuild.log; exit 1; }
	find $top/RPMS $top/SRPMS -name '*.rpm' -exec cp {} /out/ \;
	exit 0
fi

cd "$(dirname "$0")/.."
die() { echo "MOOBFS_RPM_FAIL: $*" >&2; exit 1; }
[ $# -ge 2 ] || die "usage: sh scripts/build-rpms.sh TAG OUTDIR [fedora45|tumbleweed]..."
TAG=$1 OUT=$2
shift 2
TARGETS=${*:-fedora45 tumbleweed}
command -v docker >/dev/null 2>&1 || die "docker not found"
commit=$(git rev-parse --verify -q "$TAG^{commit}") || die "no tag $TAG"
if [ -e "$OUT" ] || [ -L "$OUT" ]; then die "$OUT exists"; fi
epoch=$(git log -1 --format=%ct "$commit")
short=$(git rev-parse --short=12 "$commit")
version=$(git show "$commit:layer/main.c" | sed -n 's/^MODULE_VERSION("\(.*\)");$/\1/p')
[ -n "$version" ] || die "no MODULE_VERSION in $TAG"
specver=$(sed -n 's/^Version: *//p' packaging/rpm/moobfs.spec)
[ "$specver" = "$version" ] || die "packaging/rpm/moobfs.spec is version $specver, $TAG is $version"
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
git archive --format=tar --prefix="moobfs-$version/" -o "$OUT/src.tar" "$commit"
echo "build-rpms: $TAG ($short), version $version, SOURCE_DATE_EPOCH $epoch"
for t in $TARGETS; do
	case $t in
	fedora45) image=$FEDORA_IMAGE ;;
	tumbleweed) image=$TW_IMAGE ;;
	*) die "unknown target $t" ;;
	esac
	mkdir "$OUT/$t"
	docker run --rm --platform linux/amd64 \
		-e SOURCE_DATE_EPOCH="$epoch" -e MOOB_VERSION="$version" -e MOOB_TARGET="$t" \
		-e MOOB_SNAPSHOT="$TW_SNAPSHOT" \
		-v "$OUT/src.tar:/src.tar:ro" -v "$PWD/packaging/rpm/moobfs.spec:/moobfs.spec:ro" \
		-v "$OUT/$t:/out" -v "$PWD/scripts/build-rpms.sh:/build-rpms.sh:ro" \
		"$image" sh /build-rpms.sh --in-container || die "$t build failed; logs in $OUT/$t"
	docker run --rm -v "$OUT/$t:/o" "$image" chown -R "$(id -u):$(id -g)" /o
done
rm -f "$OUT/src.tar"
for t in $TARGETS; do
	for rpm in "$OUT/$t"/*.rpm; do
		[ -e "$rpm" ] || die "no package built for $t"
		echo "MOOBFS_RPM: $(sha256sum "$rpm" | cut -d' ' -f1) $t/$(basename "$rpm")"
	done
done
