#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Prints every pinned version the builds and tests depend on, checks that the copies of a pin
# agree with each other, and verifies the upstream kernel tarball's SHA-256 against kernel.org's
# published list (issue #14). Run from the repository root; needs curl for the last check
# (--offline skips it). How to update the pins together: docs/development.md, "Pinned versions".
set -eu
offline=0
[ "${1:-}" = "--offline" ] && offline=1
fail=0
bad() { echo "PIN MISMATCH: $*"; fail=1; }
yaml() { sed -n "s/^ *$1: *//p" "$2"; }

kver=$(yaml KERNEL_VERSION .github/workflows/kasan.yml)
ksum=$(yaml KERNEL_SHA256 .github/workflows/kasan.yml)
echo "upstream kernel (KASAN workflow):  linux-$kver  sha256 $ksum"
# the 7.3 leg of the KASAN workflow (journal 0277); it has no copies elsewhere
k73ver=$(yaml KERNEL73_VERSION .github/workflows/kasan.yml)
k73sum=$(yaml KERNEL73_SHA256 .github/workflows/kasan.yml)
echo "upstream kernel (KASAN, 7.3 leg):   linux-$k73ver  sha256 $k73sum"
case "$k73ver" in 7.3.*) ;; *) bad "kasan.yml KERNEL73_VERSION ($k73ver) is not a 7.3 release" ;; esac
# the 7.3.4 leg (journal 0287)
k734ver=$(yaml KERNEL734_VERSION .github/workflows/kasan.yml)
k734sum=$(yaml KERNEL734_SHA256 .github/workflows/kasan.yml)
echo "upstream kernel (KASAN, 7.3.4 leg): linux-$k734ver  sha256 $k734sum"
case "$k734ver" in 7.3.*) ;; *) bad "kasan.yml KERNEL734_VERSION ($k734ver) is not a 7.3 release" ;; esac
# the 7.0 leg (journal 0281), the upstream base of Ubuntu 26.04's kernel
k70ver=$(yaml KERNEL70_VERSION .github/workflows/kasan.yml)
k70sum=$(yaml KERNEL70_SHA256 .github/workflows/kasan.yml)
echo "upstream kernel (KASAN, 7.0 leg):   linux-$k70ver  sha256 $k70sum"
case "$k70ver" in 7.0.*) ;; *) bad "kasan.yml KERNEL70_VERSION ($k70ver) is not a 7.0 release" ;; esac

# copies of the upstream kernel pin
[ "$(yaml KERNEL_VERSION .github/workflows/kasan-arm64.yml)" = "$kver" ] || bad "kasan-arm64.yml KERNEL_VERSION differs from kasan.yml"
[ "$(yaml KERNEL_SHA256 .github/workflows/kasan-arm64.yml)" = "$ksum" ] || bad "kasan-arm64.yml KERNEL_SHA256 differs from kasan.yml"
[ "$(yaml KERNEL_VERSION .github/workflows/kcsan.yml)" = "$kver" ] || bad "kcsan.yml KERNEL_VERSION differs from kasan.yml"
[ "$(yaml KERNEL_SHA256 .github/workflows/kcsan.yml)" = "$ksum" ] || bad "kcsan.yml KERNEL_SHA256 differs from kasan.yml"
[ "$(yaml KERNEL_VERSION .github/workflows/interop.yml)" = "$kver" ] || bad "interop.yml KERNEL_VERSION differs from kasan.yml"
[ "$(yaml KERNEL_SHA256 .github/workflows/interop.yml)" = "$ksum" ] || bad "interop.yml KERNEL_SHA256 differs from kasan.yml"
[ "$(yaml KERNEL_VERSION .github/workflows/coverage.yml)" = "$kver" ] || bad "coverage.yml KERNEL_VERSION differs from kasan.yml"
[ "$(yaml KERNEL_SHA256 .github/workflows/coverage.yml)" = "$ksum" ] || bad "coverage.yml KERNEL_SHA256 differs from kasan.yml"
dver=$(sed -n 's/^KERNEL_VERSION=//p' docs/development.md | head -n 1)
dsum=$(sed -n 's/^KERNEL_SHA256=//p' docs/development.md | head -n 1)
[ "$dver" = "$kver" ] || bad "docs/development.md KERNEL_VERSION ($dver) differs from kasan.yml ($kver)"
[ "$dsum" = "$ksum" ] || bad "docs/development.md KERNEL_SHA256 differs from kasan.yml"
ctag=$(sed -n 's/^TAG=//p' scripts/checkpatch.sh)
echo "checkpatch.pl (scripts/checkpatch.sh): $ctag"
[ "$ctag" = "v$kver" ] || bad "scripts/checkpatch.sh TAG ($ctag) differs from the KASAN kernel (v$kver)"

# the Debian image and kernel package of make vm-test
# vm/Dockerfile takes its base from vm/run.sh (MOOB_BASE: trixie for 6.12, sid for 7.3.3 and 7.3.4,
# journals 0275 and 0287); its ARG default is the trixie image
vbase=$(sed -n 's/^ARG MOOB_BASE=//p' vm/Dockerfile | head -n 1)
rtrixie=$(sed -n 's/^ *\*) MOOB_BASE=\(debian:trixie[^ ;]*\) *;;.*/\1/p' vm/run.sh)
rsid=$(sed -n 's/^ *7\.3\.3|7\.3\.4) MOOB_BASE=\(debian:sid[^ ;]*\) *;;.*/\1/p' vm/run.sh)
echo "Debian image (vm/Dockerfile):       $vbase"
echo "Debian image for 7.3 (vm/run.sh):   $rsid"
[ -n "$rsid" ] || bad "vm/run.sh has no sid base image for 7.3.3 and 7.3.4"
[ "$rtrixie" = "$vbase" ] || bad "vm/run.sh trixie base ($rtrixie) differs from vm/Dockerfile's default ($vbase)"
# the Ubuntu 26.04 image and kernel packages of MOOB_UBUNTU_KERNEL (journal 0281)
rubuntu=$(sed -n 's/^ *7\.0\.0-43) MOOB_BASE=\(ubuntu:26\.04@sha256:[0-9a-f]\{64\}\) *;;.*/\1/p' vm/run.sh)
echo "Ubuntu image for 7.0.0-43 (vm/run.sh): $rubuntu"
[ -n "$rubuntu" ] || bad "vm/run.sh has no ubuntu:26.04 base pinned by digest for 7.0.0-43"
for u in linux-image-7.0.0-43-generic linux-modules-7.0.0-43-generic linux-headers-7.0.0-43-generic; do
	grep -q "$u=7\.0\.0-43\.43 " vm/Dockerfile || bad "vm/Dockerfile does not pin $u=7.0.0-43.43"
done
grep -q '7\.0\.0-43) KERNEL=' vm/in-container.sh || bad "vm/in-container.sh does not know Ubuntu's 7.0.0-43"
echo "Debian kernel package:              $(grep -o 'linux-image-[^ ]*' vm/Dockerfile | head -n 1)"
img=$(grep -o 'linux-image-[0-9.]*+deb13-amd64=[0-9.-]*' vm/Dockerfile | head -n 1)
hdr=$(grep -o 'linux-headers-[0-9.]*+deb13-amd64=[0-9.-]*' vm/Dockerfile | head -n 1)
[ "${img#linux-image-}" = "${hdr#linux-headers-}" ] || bad "vm/Dockerfile kernel image ($img) and headers ($hdr) differ"

# the image of make static (journal 0242): same upstream kernel, base image and Debian kernel
sarg() { sed -n "s/^ARG $1=//p" tests/static/Dockerfile; }
[ "$(sarg KERNEL_VERSION)" = "$kver" ] || bad "tests/static/Dockerfile KERNEL_VERSION differs from kasan.yml"
[ "$(sarg KERNEL_SHA256)" = "$ksum" ] || bad "tests/static/Dockerfile KERNEL_SHA256 differs from kasan.yml"
[ "$(sed -n 's/^FROM //p' tests/static/Dockerfile)" = "$vbase" ] ||
	bad "tests/static/Dockerfile and vm/Dockerfile use different base images"
grep -q "linux-headers-$(sarg DEBIAN_KERNEL)+deb13-amd64=" vm/Dockerfile ||
	bad "tests/static/Dockerfile DEBIAN_KERNEL ($(sarg DEBIAN_KERNEL)) is not a kernel of vm/Dockerfile"
echo "static analysis (tests/static/Dockerfile): Debian headers $(sarg DEBIAN_KERNEL), smatch $(sarg SMATCH_COMMIT)"
echo "  $(grep -o 'sparse=[^ ]*' tests/static/Dockerfile) $(grep -o 'coccinelle=[^ ]*' tests/static/Dockerfile)"

# the images and the Tumbleweed snapshot of the RPM builds (ADR-0056, journal 0355)
for v in FEDORA_IMAGE TW_IMAGE; do
	img=$(sed -n "s/^$v=//p" scripts/build-rpms.sh)
	echo "RPM build image ($v, scripts/build-rpms.sh): $img"
	echo "$img" | grep -Eq '^[a-z0-9./:_-]+@sha256:[0-9a-f]{64}$' || bad "scripts/build-rpms.sh $v is not pinned by digest"
done
echo "Tumbleweed snapshot (scripts/build-rpms.sh): $(sed -n 's/^TW_SNAPSHOT=//p' scripts/build-rpms.sh)"

# virtme-ng for the KASAN harness
echo "virtme-ng (vm/kasan-requirements.txt): $(sed -n 's/^virtme-ng==\([^ ]*\).*/\1/p' vm/kasan-requirements.txt)"

# the tools of the interoperability test (journal 0140)
for p in FSELECT_VERSION CSHATAG_VERSION RECOLL_DEB KFMD_DEB; do
	echo "interop.yml $p: $(yaml "$p" .github/workflows/interop.yml)"
done

# the Arch packages (ADR-0057, journal 0356): the build container, the Archive day the container
# and the test guest read, the cloud image, and the release tarball the PKGBUILD pins
aimg=$(sed -n 's/^IMAGE=//p' scripts/build-arch.sh)
aday=$(sed -n 's/^ARCHIVE_DAY=//p' scripts/build-arch.sh)
gday=$(sed -n 's/^ARCHIVE_DAY=\([0-9/]*\).*/\1/p' vm/arch-test/guest.sh)
echo "Arch build container (scripts/build-arch.sh): $aimg"
echo "Arch Linux Archive day: $aday"
[ "$gday" = "$aday" ] || bad "vm/arch-test/guest.sh ARCHIVE_DAY ($gday) differs from scripts/build-arch.sh ($aday)"
echo "Arch cloud image (vm/arch-test/in-container.sh): $(sed -n 's/^IMG=//p' vm/arch-test/in-container.sh)  sha256 $(sed -n 's/^SUM=//p' vm/arch-test/in-container.sh)"
asum=$(sed -n "s/^sha256sums=('\([0-9a-f]*\)')$/\1/p" packaging/arch/PKGBUILD)
echo "Arch PKGBUILD: pkgver $(sed -n 's/^pkgver=//p' packaging/arch/PKGBUILD)  sha256 $asum"
grep -q "sha256sums = $asum\$" packaging/arch/.SRCINFO || bad "packaging/arch/.SRCINFO does not carry the PKGBUILD's sha256sums"

# the kernels of the rolling distributions' rows (ADR-0060, journal 0360): vm/distro-kernel.sh
# pins each image by digest, the release and every package by SHA-256; the native CI job names
# the same release (its cache key), the drift job reads the image from the script, and the image
# is the one the distribution's packages are built in
dk=vm/distro-kernel.sh
dpart() { sed -n "/^$1)\$/,/;;/p" "$dk"; }
for d in arch fedora45 tumbleweed; do
	dimg=$(dpart "$d" | sed -n 's/^[[:space:]]*IMAGE=//p')
	drel=$(dpart "$d" | sed -n 's/^[[:space:]]*KREL=//p')
	echo "$d kernel (vm/distro-kernel.sh): $drel  image $dimg"
	echo "$dimg" | grep -Eq '^[a-z0-9./:_-]+@sha256:[0-9a-f]{64}$' || bad "$dk: the $d image is not pinned by digest"
	# every line of PKGS is NAME=SHA256
	dpkgs=$(dpart "$d" | sed -n '/^[[:space:]]*PKGS="/,/"$/p' | sed 's/^[[:space:]]*PKGS="//; s/"$//')
	[ -n "$dpkgs" ] || bad "$dk: no PKGS for $d"
	if printf '%s\n' "$dpkgs" | grep -Evq '^[a-z][a-z0-9._+-]*=[0-9a-f]{64}$'; then
		bad "$dk: a $d package without a SHA-256"
	fi
	grep -q "release: $drel\$" .github/workflows/ci.yml || bad "ci.yml's native_distro_73 does not name $d's release $drel"
	echo "  $(printf '%s\n' "$dpkgs" | grep -c .) packages pinned by SHA-256"
done
[ "$(dpart arch | sed -n 's/^[[:space:]]*IMAGE=//p')" = "$(sed -n 's/^IMAGE=//p' scripts/build-arch.sh)" ] ||
	bad "$dk's arch image differs from scripts/build-arch.sh's"
[ "$(dpart fedora45 | sed -n 's/^[[:space:]]*IMAGE=//p')" = "$(sed -n 's/^FEDORA_IMAGE=//p' scripts/build-rpms.sh)" ] ||
	bad "$dk's fedora45 image differs from scripts/build-rpms.sh's"
[ "$(dpart tumbleweed | sed -n 's/^[[:space:]]*IMAGE=//p')" = "$(sed -n 's/^TW_IMAGE=//p' scripts/build-rpms.sh)" ] ||
	bad "$dk's tumbleweed image differs from scripts/build-rpms.sh's"

# Fedora's start kernel of make rpm-test is the native job's release, from Koji (journal 0367):
# the files both scripts pin carry the same SHA-256
frel=$(dpart fedora45 | sed -n 's/^[[:space:]]*KREL=//p')
grep -q "^	KVER=$frel\$" vm/rpm-test/guest.sh || bad "vm/rpm-test/guest.sh's Fedora start kernel is not $dk's $frel"
fpins=$(sed -n "/^[[:space:]]*KPKGS=\"/,/\"\$/p" vm/rpm-test/guest.sh | sed 's/^[[:space:]]*KPKGS="//; s/"$//' | grep "^kernel.*-$frel\.rpm=" || true)
[ -n "$fpins" ] || bad "vm/rpm-test/guest.sh pins no package of $frel"
while read -r p; do
	[ -n "$p" ] || continue
	q=$(dpart fedora45 | sed 's/^[[:space:]]*PKGS="//; s/"$//' | grep "^${p%%=*}=" || true)
	[ -z "$q" ] || [ "$q" = "$p" ] || bad "${p%%=*}: vm/rpm-test/guest.sh and $dk pin different SHA-256"
done <<EOF
$fpins
EOF
echo "Fedora start kernel of make rpm-test (vm/rpm-test/guest.sh): $frel from Koji"

# every action and reusable workflow of .github/workflows/ is pinned by a full commit SHA with a
# version comment; since ADR-0062 (journal 0384) there is no exception, the release provenance
# included (actions/attest)
unpinned=$(grep -Hn -E '^[[:space:]]*(-[[:space:]]*)?uses:' .github/workflows/*.yml |
	grep -v -E 'uses:[[:space:]]*\./' | grep -v -E 'uses:[[:space:]]*[^[:space:]]+@[0-9a-f]{40}[[:space:]]+#[[:space:]]*v[0-9]' || true)
[ -z "$unpinned" ] || bad "actions not pinned by a full commit SHA with a version comment:
$unpinned"
echo "GitHub Actions: $(grep -h -o -E 'uses:[[:space:]]*[^[:space:]./][^[:space:]]*@[0-9a-f]{40}' .github/workflows/*.yml | sort -u | wc -l | tr -d ' ') distinct pins by commit SHA"
echo "release provenance (release.yml): $(grep -o -E 'actions/attest@[0-9a-f]{40} # v[0-9.]+' .github/workflows/release.yml)"
grep -q -E 'actions/attest@[0-9a-f]{40} # v' .github/workflows/release.yml || bad "release.yml does not attest provenance with actions/attest pinned by SHA (ADR-0062)"
# Tumbleweed's upgrade target of make rpm-test is the native job's release, from the same history
# snapshot, and the files both scripts pin carry the same SHA-256 (journal 0383)
trel=$(dpart tumbleweed | sed -n 's/^[[:space:]]*KREL=//p')
tsnap=$(dpart tumbleweed | sed -n 's/^[[:space:]]*SNAPSHOT=//p')
grep -q "^	KVER2=$trel\$" vm/rpm-test/guest.sh || bad "vm/rpm-test/guest.sh's Tumbleweed upgrade target is not $dk's $trel"
grep -q "^	KBASE2=https://download.opensuse.org/history/$tsnap/tumbleweed/repo/oss\$" vm/rpm-test/guest.sh ||
	bad "vm/rpm-test/guest.sh's Tumbleweed upgrade does not come from $dk's snapshot $tsnap"
[ "$(sed -n 's/^TW_SNAPSHOT=//p' scripts/build-rpms.sh)" = "$tsnap" ] ||
	bad "scripts/build-rpms.sh's TW_SNAPSHOT differs from $dk's Tumbleweed snapshot $tsnap"
tpins=$(sed -n "/^[[:space:]]*KPKGS2=\"x86_64/,/\"\$/p" vm/rpm-test/guest.sh | sed 's/^[[:space:]]*KPKGS2="//; s/"$//' || true)
n=0
while read -r p; do
	[ -n "$p" ] || continue
	f=$(basename "$p")
	q=$(dpart tumbleweed | sed 's/^[[:space:]]*PKGS="//; s/"$//' | grep "^${f%%=*}=" || true)
	[ -n "$q" ] || bad "${f%%=*}: pinned by vm/rpm-test/guest.sh, not by $dk"
	[ -z "$q" ] || [ "$q" = "$f" ] || bad "${f%%=*}: vm/rpm-test/guest.sh and $dk pin different SHA-256"
	n=$((n + 1))
done <<EOF
$tpins
EOF
[ "$n" -gt 0 ] || bad "vm/rpm-test/guest.sh pins no Tumbleweed upgrade package"
echo "Tumbleweed upgrade target of make rpm-test (vm/rpm-test/guest.sh): $trel from snapshot $tsnap"

# the tarballs against kernel.org's signed lists of sums (the signature itself is not checked here)
if [ "$offline" -eq 0 ]; then
	for pin in "$kver $ksum" "$k73ver $k73sum" "$k734ver $k734sum" "$k70ver $k70sum"; do
		v=${pin% *}
		sum=${pin#* }
		major=${v%%.*}
		list=$(curl -fsSL "https://cdn.kernel.org/pub/linux/kernel/v$major.x/sha256sums.asc") || { echo "cannot fetch kernel.org sha256sums.asc"; exit 2; }
		up=$(printf '%s\n' "$list" | sed -n "s/^\([0-9a-f]\{64\}\)  linux-$v\.tar\.xz$/\1/p")
		if [ -z "$up" ]; then
			bad "linux-$v.tar.xz is not in kernel.org's sha256sums.asc"
		elif [ "$up" != "$sum" ]; then
			bad "kernel.org lists $up for linux-$v.tar.xz, the workflows pin $sum"
		else
			echo "kernel.org sha256sums.asc agrees with the pinned SHA-256 of linux-$v"
		fi
	done
fi
[ "$fail" -eq 0 ] && echo "PINS_OK"
exit "$fail"
