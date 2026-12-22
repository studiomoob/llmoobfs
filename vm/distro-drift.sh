#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Inside the distribution's own container (.github/workflows/distro-drift.yml, ADR-0060):
#
#   sh vm/distro-drift.sh arch|fedora45|tumbleweed
#
# installs the headers of the newest kernel that distribution ships today (Arch's linux from the
# live mirrors, Fedora 45's kernel-devel with updates, Tumbleweed's kernel-default-devel), checks
# that scripts/supported-kernels still names that release, and builds the layer module against
# it. A release outside the list, such as the first 7.4 kernel, fails the job: the row covers only
# the 7.3 series, so DKMS and make install already refuse that kernel, and the job says so a week
# at most after the distribution moves. A copy of the tree is built, so the source can be mounted
# read-only. Prints "newest DISTRO kernel: RELEASE" and ends in DISTRO_DRIFT_PASS; any failure
# exits non-zero. It runs no suite: a release that builds is not thereby tested.
set -eu
D=${1:?usage: sh vm/distro-drift.sh arch|fedora45|tumbleweed}
case $D in
arch)
	# shellcheck disable=SC2016   # pacman expands $repo and $arch
	echo 'Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch' >/etc/pacman.d/mirrorlist
	pacman -Syyu --noconfirm --needed linux-headers pahole kmod >/tmp/repo.log 2>&1 || { tail -n 20 /tmp/repo.log; exit 1; }
	pacman -Q linux-headers
	;;
fedora45)
	dnf -y -q --setopt=install_weak_deps=False install kernel-devel gcc make gawk kmod elfutils-libelf dwarves \
		>/tmp/repo.log 2>&1 || { tail -n 20 /tmp/repo.log; exit 1; }
	rpm -q kernel-devel
	;;
tumbleweed)
	{ zypper -q --gpg-auto-import-keys refresh &&
		zypper -q -n install --no-recommends kernel-default-devel gcc make gawk kmod libelf1 dwarves; } \
		>/tmp/repo.log 2>&1 || { tail -n 20 /tmp/repo.log; exit 1; }
	rpm -q kernel-default-devel
	;;
*) echo "distro-drift: unknown distribution $D" >&2; exit 1 ;;
esac
# the newest release whose headers are installed; its kernel.release is the uname -r of the kernel
kver=$(for f in /usr/src/kernels/*/include/config/kernel.release \
	/usr/lib/modules/*/build/include/config/kernel.release \
	/usr/src/linux-*-obj/x86_64/default/include/config/kernel.release; do
	[ -f "$f" ] && cat "$f"
done | sort -V | tail -n 1)
[ -n "$kver" ] || { echo "distro-drift: no kernel headers installed" >&2; exit 1; }
echo "newest $D kernel: $kver"
kdir=
for k in "/usr/src/kernels/$kver" "/usr/lib/modules/$kver/build" /usr/src/linux-*-obj/x86_64/default; do
	[ -f "$k/include/config/kernel.release" ] && [ "$(cat "$k/include/config/kernel.release")" = "$kver" ] && { kdir=$k; break; }
done
[ -n "$kdir" ] || { echo "distro-drift: no headers tree for $kver" >&2; exit 1; }
rm -rf /tmp/w
cp -r "$(dirname "$0")/.." /tmp/w
cd /tmp/w
# the same matching as make install (scripts/install.sh)
eval "$(sed -n '/^kernel_matches() {/,/^}/p; /^supported() {/,/^}/p' scripts/install.sh)"
# shellcheck disable=SC2034  # read by supported()
KVER=$kver
supported || { echo "distro-drift: $kver is outside scripts/supported-kernels (the $D row covers the 7.3 series only)" >&2; exit 1; }
make layer KDIR="$kdir"
modinfo -F vermagic layer/moobfs_layer.ko
echo "DISTRO_DRIFT_PASS: layer built against $D's $kver"
