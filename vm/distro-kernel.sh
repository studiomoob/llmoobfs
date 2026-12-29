#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The kernel of a rolling distribution's matrix row (ADR-0060, journal 0360), ready for the native
# suite (vm/run.sh, MOOB_DISTRO_KERNEL) and for fstests (vm/fstests-ubuntu.sh, MOOB_DISTRO_KERNEL):
#
#   sh vm/distro-kernel.sh DISTRO        DISTRO: arch, fedora45 or tumbleweed
#
# In that distribution's own container, pinned by digest, it installs the pinned kernel packages
# (each checked against its SHA-256 below), runs depmod, and builds the layer module against the
# kernel's headers with the distribution's compiler, as DKMS does on a user's host (the MAKE line
# of packaging/debian/moobfs-dkms.dkms.in). Output, build/vm/distro/DISTRO/: release (uname -r),
# vmlinuz, config, modules/ (the /lib/modules tree without build/ and source/), moobfs_layer.ko
# and packages.txt. Downloads are kept in build/vm/distro-cache/DISTRO; CI caches that directory
# (.github/workflows/ci.yml), which matters for Tumbleweed, whose history snapshots stay on
# download.opensuse.org for about three weeks. Needs Docker and network; installs nothing on the
# host. scripts/check-pins.sh prints the pins. MOOB_DISTRO_REUSE=1 keeps an earlier result for the
# same release (the layer module is then not rebuilt: use it only when layer/ did not change).
set -eu
cd "$(dirname "$0")/.."
die() { echo "distro-kernel: $*" >&2; exit 1; }

# ---- inside the distribution's container ------------------------------------------------------
if [ "${1:-}" = --in ]; then
	D=$2 OUT=/work/build/vm/distro/$2 CACHE=/work/build/vm/distro-cache/$2
	mkdir -p "$OUT" "$CACHE"
	# fetch NAME URL SHA256: from the cache when its hash is right, else from URL, then checked
	fetch() {
		if [ -f "$CACHE/$1" ] && echo "$3  $CACHE/$1" | sha256sum -c --status -; then return 0; fi
		curl -fsSL --retry 3 -o "$CACHE/$1.part" "$2/$1" || die "cannot download $2/$1"
		echo "$3  $CACHE/$1.part" | sha256sum -c --status - || die "$1: SHA-256 differs from the pin"
		mv "$CACHE/$1.part" "$CACHE/$1"
	}
	case $D in
	arch)
		echo "Server = https://archive.archlinux.org/repos/$ARCHIVE_DAY/\$repo/os/\$arch" >/etc/pacman.d/mirrorlist
		pacman -Syyu --noconfirm --needed pahole kmod zstd >/tmp/repo.log 2>&1 || { tail -n 20 /tmp/repo.log; exit 1; }
		for p in $PKGS; do
			n=$(echo "${p%%=*}" | sed 's/-[0-9].*//')   # linux, linux-headers: the Archive's directory
			fetch "${p%%=*}" "$BASE/l/$n" "${p#*=}"
			tar --zstd -xf "$CACHE/${p%%=*}" -C / usr
		done
		toolchain=$(pacman -Q gcc binutils pahole | tr '\n' ' ')
		;;
	fedora45)
		dnf -y -q --disablerepo='*' --enablerepo=fedora --setopt=install_weak_deps=False install \
			gcc make gawk kmod elfutils-libelf dwarves zstd xz findutils curl >/tmp/repo.log 2>&1 ||
			{ tail -n 20 /tmp/repo.log; exit 1; }
		for p in $PKGS; do fetch "${p%%=*}" "$BASE" "${p#*=}"; done
		# Koji's copies are unsigned, and Fedora's rpm 6 refuses unsigned packages by default: the
		# SHA-256 pins above stand for the signature, and rpm still checks each package's digests
		# shellcheck disable=SC2046   # one word per package file name
		(cd "$CACHE" && rpm -i --define '_pkgverify_level digest' --nodeps --noscripts --notriggers \
			$(for p in $PKGS; do echo "${p%%=*}"; done))
		# Fedora compresses modules with xz, which virtme-ng (vm/fstests-ubuntu.sh) does not
		# unpack; plain modules serve vm/stage-modules.py as well
		find "/lib/modules/$KREL" -name '*.ko.xz' -exec xz -d {} +
		toolchain=$(rpm -q gcc binutils dwarves | tr '\n' ' ')
		;;
	tumbleweed)
		rm -f /etc/zypp/repos.d/*.repo
		# the snapshot's own toolchain while download.opensuse.org keeps it; after that, today's
		# Tumbleweed (the kernel packages come from the cache then), said in packages.txt
		repo=https://download.opensuse.org/history/$SNAPSHOT/tumbleweed/repo/oss/
		if ! curl -fsI "${repo}repodata/repomd.xml" >/dev/null 2>&1; then
			repo=https://download.opensuse.org/tumbleweed/repo/oss/
			echo "distro-kernel: snapshot $SNAPSHOT is gone; toolchain from today's Tumbleweed" >&2
		fi
		zypper -q ar -f "$repo" oss
		{ zypper -q --gpg-auto-import-keys refresh &&
			zypper -q -n install --no-recommends gcc make gawk kmod libelf1 dwarves zstd gzip findutils curl; } \
			>/tmp/repo.log 2>&1 || { tail -n 20 /tmp/repo.log; exit 1; }
		for p in $PKGS; do fetch "${p%%=*}" "$BASE/$(case ${p%%=*} in *.noarch.rpm) echo noarch ;; *) echo x86_64 ;; esac)" "${p#*=}"; done
		# shellcheck disable=SC2046   # one word per package file name
		(cd "$CACHE" && rpm -i --nodeps --noscripts --notriggers $(for p in $PKGS; do echo "${p%%=*}"; done))
		toolchain="$(rpm -q gcc binutils dwarves | tr '\n' ' ')repository $repo"
		;;
	*) die "unknown distribution $D" ;;
	esac
	M=/lib/modules/$KREL
	[ -d "$M/kernel" ] && [ -e "$M/build/Makefile" ] || die "$KREL: modules or headers missing after install"
	depmod -a "$KREL"
	for f in "$M/vmlinuz" "/boot/vmlinuz-$KREL"; do [ -f "$f" ] && { cp "$f" "$OUT/vmlinuz"; break; }; done
	for f in "$M/config" "/boot/config-$KREL" "$M/build/.config"; do [ -f "$f" ] && { cp "$f" "$OUT/config"; break; }; done
	[ -f "$OUT/vmlinuz" ] && [ -f "$OUT/config" ] || die "$KREL: no kernel image or config"
	rm -rf "$OUT/modules"
	mkdir -p "$OUT/modules"
	tar -C "$M" --exclude=./build --exclude=./source -cf - . | tar -C "$OUT/modules" -xf -
	# the module, built as DKMS builds it (packaging/debian/moobfs-dkms.dkms.in, MAKE)
	b=/tmp/moobfs-src
	mkdir -p "$b"
	cp -R /work/layer /work/include /work/common "$b/"
	make -C "$M/build" M="$b/layer" clean >/dev/null 2>&1 || true
	make -C "$M/build" M="$b/layer" KCFLAGS="-ffile-prefix-map=$b/=" modules >"$OUT/layer-build.log" 2>&1 ||
		{ tail -n 40 "$OUT/layer-build.log" >&2; die "the layer does not build against $KREL"; }
	cp "$b/layer/moobfs_layer.ko" "$OUT/moobfs_layer.ko"
	printf '%s\n' "$KREL" >"$OUT/release"
	{
		echo "Distribution kernel ($D): $KREL"
		for p in $PKGS; do echo "package ${p%%=*} sha256 ${p#*=}"; done
		echo "toolchain: $toolchain"
		echo "compiler of the kernel: $(sed -n 's/^CONFIG_CC_VERSION_TEXT=//p' "$OUT/config")"
		sha256sum "$OUT/vmlinuz" "$OUT/moobfs_layer.ko" | sed "s|$OUT/||"
	} >"$OUT/packages.txt"
	cat "$OUT/packages.txt"
	echo "DISTRO_KERNEL_READY: $D $KREL"
	exit 0
fi

# ---- on the host ------------------------------------------------------------------------------
D=${1:?usage: sh vm/distro-kernel.sh arch|fedora45|tumbleweed}
command -v docker >/dev/null 2>&1 || die "docker not found"
# Pins (scripts/check-pins.sh prints them). Each package is NAME=SHA256; the images are those of
# scripts/build-arch.sh and scripts/build-rpms.sh.
case $D in
arch)
	# Arch's linux 7.3.9.arch1-1 (core, 2026-12-14); the Arch Linux Archive keeps every package
	IMAGE=archlinux:base-devel@sha256:77c25013573c376b92eb96021aa0e2920d7430c0cb81c44dcfe98838d4b05b4a
	KREL=7.3.9-arch1-1
	ARCHIVE_DAY=2026/12/18
	BASE=https://archive.archlinux.org/packages
	PKGS="linux-7.3.9.arch1-1-x86_64.pkg.tar.zst=368a7a8b2128e02acb16350aa2b68f4c359f31a94dbe062a8cdcc08908f7afbd
linux-headers-7.3.9.arch1-1-x86_64.pkg.tar.zst=4b775148026c6d463104119876a2c12a02eac440e93f03f91fb84ec35f459e83"
	;;
fedora45)
	# Fedora 45's kernel 7.3.9-300.fc45 (updates, stable on 2026-12-16), from Koji, which keeps it
	IMAGE=fedora:45@sha256:a7d72ba2745b100a3351087472e5ee7b2450af7cf331e7673007e3817612839c
	KREL=7.3.9-300.fc45.x86_64
	BASE=https://kojipkgs.fedoraproject.org/packages/kernel/7.3.9/300.fc45/x86_64
	PKGS="kernel-core-7.3.9-300.fc45.x86_64.rpm=01fcd2c623787eefe1f7c66869216397bd281341b6997c3f56e6ff5b7a845752
kernel-modules-core-7.3.9-300.fc45.x86_64.rpm=02d20051984ec5569d675458e22bbdd70fc3481bf294ebd8ba064b74368b300f
kernel-modules-7.3.9-300.fc45.x86_64.rpm=369ba622a6fe10e86be1b417896a24ccd3c1089bb6ddc498c01ec4172f9ba255
kernel-modules-extra-7.3.9-300.fc45.x86_64.rpm=48434841f6008354dee5cbeadbcda648febe4505d6b5feaff1b24e7a7a4882b7
kernel-modules-internal-7.3.9-300.fc45.x86_64.rpm=0717829112eace07ed7757eef47ad987a2079690d5c225ec5a51ed2cb951644c
kernel-devel-7.3.9-300.fc45.x86_64.rpm=2832f64ca40a0db253d104e57db3bf6631662b9c7e17b20a8a93463e34460520"
	;;
tumbleweed)
	# Tumbleweed's kernel-default 7.3.10-1.1, every module in one package (snapshot 20261226, the
	# toolchain snapshot of scripts/build-rpms.sh and the upgrade target of make rpm-test; journal
	# 0383)
	IMAGE=opensuse/tumbleweed@sha256:f04b7aa6ef81516cac9a784e53073131d8b56fa2b374fd773ce34f3e567b2cae
	KREL=7.3.10-1-default
	SNAPSHOT=20261226
	BASE=https://download.opensuse.org/history/$SNAPSHOT/tumbleweed/repo/oss
	PKGS="kernel-default-7.3.10-1.1.x86_64.rpm=20fd50d551b4dc5be8bf9f78b2fa2e8a7f979c1c92fcffb8196c01f7751a20c0
kernel-default-devel-7.3.10-1.1.x86_64.rpm=28d7e3b00c689f379d0b64992802cc80e3c86c0892a47db2c7eca104aa1eb4c6
kernel-devel-7.3.10-1.1.noarch.rpm=a8ad12ff68c753ce7b7eacfd86cfdd6d5e7d9cfb1ebfff5100d766906cb776fc"
	;;
*) die "unknown distribution $D (arch, fedora45, tumbleweed)" ;;
esac
# MOOB_DISTRO_REUSE=1 keeps a kernel this script already made, for runs that follow each other
if [ "${MOOB_DISTRO_REUSE:-}" = 1 ] && [ "$(cat "build/vm/distro/$D/release" 2>/dev/null)" = "$KREL" ] &&
	[ -f "build/vm/distro/$D/moobfs_layer.ko" ]; then
	echo "distro-kernel: reusing build/vm/distro/$D ($KREL)"
	exit 0
fi
mkdir -p "build/vm/distro/$D" "build/vm/distro-cache/$D"
docker run --rm --platform linux/amd64 -e PKGS="$PKGS" -e KREL="$KREL" -e BASE="$BASE" \
	-e ARCHIVE_DAY="${ARCHIVE_DAY:-}" -e SNAPSHOT="${SNAPSHOT:-}" -v "$PWD:/work" "$IMAGE" \
	sh /work/vm/distro-kernel.sh --in "$D" || rc=$?
# hand what the container made back to the caller, as vm/run.sh does
docker run --rm --platform linux/amd64 -v "$PWD/build/vm:/v" "$IMAGE" chown -R "$(id -u):$(id -g)" /v/distro /v/distro-cache
exit "${rc:-0}"
