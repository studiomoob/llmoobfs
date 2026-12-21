#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs as root inside the disposable Arch Linux guest of `make arch-test` (ADR-0057, accepted).
# Phase 0: pacman reads the Arch Linux Archive of the image's day; the headers of the running
# kernel and dkms are installed; pacman installs moobfs-dkms and moobfs-tools. If the package's
# scripts/supported-kernels has the Arch row (ADR-0060, from the first tag after it), the dkms
# hook must have built the module for the running kernel. The PKGBUILD's tag,
# v0.7.0-experimental, predates the row: then the hook skips the kernel, and for the test only the
# Arch row of this revision's scripts/supported-kernels (copied in by in-container.sh) is added to
# the installed dkms.conf (TEST_OVERRIDE), as the next tag's package will carry it, and DKMS
# builds the module. It loads, a layer mounts over an ext4 directory, a typed attribute set
# through it reaches the lower and a query finds it. Then the kernel upgrade of ADR-0049 item 4
# (journal 0360): pacman upgrades linux to a newer listed 7.3 and installs linux-zen, which the
# list does not name, each with its headers, from pinned packages of the Arch Linux Archive; the
# dkms hook must build the module for the first and nothing for the second.
# (the host reboots the guest; GRUB's entry boots /boot/vmlinuz-linux, now the upgraded kernel)
# Phase 1: on the upgraded kernel the module the hook built loads and the query finds the file;
# pacman removes both packages and the dkms hook removes the module.
set -eu
ARCHIVE_DAY=2026/12/15	# the cloud image's day; scripts/build-arch.sh reads the same one
mark() { echo "$*"; }
fail() { echo "MOOBFS_ARCH_FAIL: $*"; exit 1; }
# The kernel upgrade (journal 0360): Arch's linux 7.3.9.arch1-1 (vm/distro-kernel.sh's pin) and
# linux-zen 7.3.9.zen1-1, with their headers, from the Arch Linux Archive, which keeps every package
A=https://archive.archlinux.org/packages
K2=7.3.9-arch1-1
UPGRADE="l/linux/linux-7.3.9.arch1-1-x86_64.pkg.tar.zst=368a7a8b2128e02acb16350aa2b68f4c359f31a94dbe062a8cdcc08908f7afbd
l/linux-headers/linux-headers-7.3.9.arch1-1-x86_64.pkg.tar.zst=4b775148026c6d463104119876a2c12a02eac440e93f03f91fb84ec35f459e83"
KUNL=7.3.9-zen1-1-zen
UNLISTED="l/linux-zen/linux-zen-7.3.9.zen1-1-x86_64.pkg.tar.zst=db36b26f553237ec15e2fdb186ac0bb3037da0fe7a0a3b9d8453ecf783ccf081
l/linux-zen-headers/linux-zen-headers-7.3.9.zen1-1-x86_64.pkg.tar.zst=c0e329653b6f25a20c02a53f9518c89f653f1e8ad09355a0fc0528b8c0da6006"
# fetch_pinned <PATH=SHA256 list>: into /root/kpkgs, each checked against its pin; prints the files
fetch_pinned() {
	mkdir -p /root/kpkgs
	for p in $1; do
		n=/root/kpkgs/$(basename "${p%%=*}")
		[ -f "$n" ] || curl -fsSL --retry 3 -o "$n" "$A/${p%%=*}" || return 1
		echo "${p#*=}  $n" | sha256sum -c --status - || { echo "$n: SHA-256 differs from the pin" >&2; return 1; }
		echo "$n"
	done
}
# built_for <version> <kernel>: DKMS's build installed for <kernel>, equal to DKMS's copy
built_for() {
	dkms status moobfs | grep -q "^moobfs/$1, $2, x86_64: installed" || fail "dkms status for $2: $(dkms status moobfs | tr '\n' ' ')"
	ko=$(modinfo -k "$2" -F filename moobfs_layer) || fail "modinfo -k $2 finds no moobfs_layer"
	case $ko in
	# /lib is a link to /usr/lib on Arch; modinfo names either
	"/lib/modules/$2/updates/dkms/moobfs_layer.ko"* | "/usr/lib/modules/$2/updates/dkms/moobfs_layer.ko"*) ;;
	*) fail "modinfo -k $2 finds $ko, not the DKMS module" ;;
	esac
	cmp -s "$ko" "/var/lib/dkms/moobfs/$1/$2/x86_64/module/$(basename "$ko")" || fail "$ko is not DKMS's build"
	[ "$(modinfo -F vermagic "$ko" | cut -d ' ' -f 1)" = "$2" ] || fail "$ko was built for $(modinfo -F vermagic "$ko")"
}
# ADR-0049 item 4, as `make package-test` does it on Debian (journal 0325): with the packages
# installed and the layer's data in place, a kernel upgrade is an ordinary pacman transaction, and
# Arch's dkms hook (70-dkms-install.hook) builds for every kernel whose headers the transaction
# installs, skipping those outside BUILD_EXCLUSIVE_KERNEL. Arch's hook does not read AUTOINSTALL.
kernel_upgrade() {
	re=$(sed -n 's/^BUILD_EXCLUSIVE_KERNEL="\(.*\)"$/\1/p' "$conf")
	printf '%s\n' "$K2" | grep -Eq "$re" || fail "$K2 is not listed in the installed dkms.conf"
	if printf '%s\n' "$KUNL" | grep -Eq "$re"; then fail "$KUNL is listed in the installed dkms.conf"; fi
	if dkms status moobfs | grep -q ", $K2, "; then fail "a build for $K2 exists before the upgrade"; fi
	files=$(fetch_pinned "$UPGRADE") || fail "the packages of $K2"
	# shellcheck disable=SC2086   # one file name per word
	pacman -U --noconfirm $files >/tmp/u.log 2>&1 || { tail -n 30 /tmp/u.log; fail "pacman -U linux $K2"; }
	grep -E '^==> |dkms' /tmp/u.log | sed 's/^/  pacman: /'
	grep -q "dkms install --no-depmod moobfs/$pver -k $K2\$" /tmp/u.log || fail "the dkms hook did not run dkms install for $K2"
	built_for "$pver" "$K2"
	mark "KERNEL_UPGRADE_BUILT: pacman upgraded linux $kpkg to $(pacman -Q linux | cut -d' ' -f2); the dkms hook built $ko for $K2 in that transaction; dkms status '$(dkms status moobfs | tr '\n' ' ')'"
	files=$(fetch_pinned "$UNLISTED") || fail "the packages of $KUNL"
	# shellcheck disable=SC2086   # one file name per word
	pacman -U --noconfirm $files >/tmp/z.log 2>&1 || { tail -n 30 /tmp/z.log; fail "pacman -U linux-zen $KUNL"; }
	grep -E '^==> |dkms' /tmp/z.log | sed 's/^/  pacman: /'
	[ -d "/usr/lib/modules/$KUNL/build/include" ] || fail "no headers for $KUNL after its install"
	if dkms status moobfs | grep -q ", $KUNL, "; then fail "dkms built for the unlisted $KUNL"; fi
	if modinfo -k "$KUNL" moobfs_layer >/dev/null 2>&1; then fail "moobfs_layer installed for the unlisted $KUNL"; fi
	mark "KERNEL_UNLISTED_SKIPPED: $KUNL installed by pacman with its headers, exit 0; the dkms hook built nothing for it"
	grep -Eq 'vmlinuz-linux([[:space:]]|$)' /boot/grub/grub.cfg || fail "GRUB does not boot /boot/vmlinuz-linux"
}

phase1() {
	pver=$(pacman -Q moobfs-dkms | cut -d' ' -f2)
	pver=${pver%-*}
	[ "$K" = "$K2" ] || fail "booted $K, not the upgraded $K2"
	built_for "$pver" "$K"
	modprobe moobfs_layer || fail "modprobe on $K"
	mark "ARCH_UPGRADED_LOADED: $K; moobfs_layer $(modinfo -F version moobfs_layer) from $(modinfo -n moobfs_layer)"
	mkdir -p /lower /mnt/layer
	mount -o loop /root/lower.img /lower
	mount -t moobfs_layer -o lower=/lower none /mnt/layer || fail "mount on $K"
	q=$(moobfs query /mnt/layer/ns kind eq string decision 2>&1) || fail "moobfs query on $K: $q"
	echo "$q" | grep -q 'a.md' || fail "the query on $K did not find a.md: $q"
	umount /mnt/layer
	rmmod moobfs_layer
	mark "KERNEL_UPGRADED: $(cat /root/kstart) to $K by pacman; the module the dkms hook built loaded and the query found the file written before the upgrade"
	pacman -R --noconfirm moobfs-dkms moobfs-tools >/tmp/r.log 2>&1 || { tail -n 20 /tmp/r.log; fail "pacman -R"; }
	cat /tmp/r.log
	[ -z "$(dkms status moobfs)" ] || fail "dkms still lists moobfs: $(dkms status moobfs)"
	left=$(find /usr/lib/modules/ -name 'moobfs_layer.ko*' 2>/dev/null | head -n 1)
	[ -z "$left" ] || fail "$left is left"
	[ ! -e "/usr/src/moobfs-$pver" ] || fail "/usr/src/moobfs-$pver is left"
	getfattr -d -m '^user\.moob\.' /lower/ns/a.md | grep -q '^user.moob.kind=' || fail "the lower lost the attribute"
	umount /lower
	mark "ARCH_REMOVED: pacman removed both packages, the dkms hook removed the module for every kernel, the lower is readable with its attribute"
	mark "PHASE_DONE: 1"
}
case ${1:-} in 0 | 1) ;; *) fail "unknown phase ${1:-}" ;; esac
K=$(uname -r)
kpkg=$(pacman -Q linux | cut -d' ' -f2)
# 7.3.8.arch1-1 is uname 7.3.8-arch1-1
[ "$(echo "$kpkg" | sed "s/\.arch/-arch/")" = "$K" ] || fail "running $K, but the linux package is $kpkg"
if [ "$1" = 1 ]; then phase1; exit 0; fi
mark "ARCH_KERNEL: $K (linux $kpkg)"
echo "$K" >/root/kstart
echo "Server = https://archive.archlinux.org/repos/$ARCHIVE_DAY/\$repo/os/\$arch" >/etc/pacman.d/mirrorlist
pacman -Sy --noconfirm >/dev/null 2>&1 || fail "pacman -Sy against the archive of $ARCHIVE_DAY"
pacman -U --noconfirm --needed \
	"https://archive.archlinux.org/packages/l/linux-headers/linux-headers-$kpkg-x86_64.pkg.tar.zst" >/tmp/h.log 2>&1 ||
	{ tail -n 20 /tmp/h.log; fail "linux-headers $kpkg"; }
pacman -S --noconfirm --needed dkms e2fsprogs >/tmp/d.log 2>&1 || { tail -n 20 /tmp/d.log; fail "dkms"; }
mark "ARCH_DEPS: linux-headers $kpkg, $(pacman -Q dkms) from the archive of $ARCHIVE_DAY"

tar -xf pkgs.tar
pacman -U --noconfirm pkgs/moobfs-dkms-*.pkg.tar.zst pkgs/moobfs-tools-*.pkg.tar.zst >/tmp/i.log 2>&1 ||
	{ tail -n 30 /tmp/i.log; fail "pacman -U"; }
cat /tmp/i.log
ver=$(pacman -Q moobfs-dkms | cut -d' ' -f2)
pver=${ver%-*}
mark "ARCH_INSTALL: $(pacman -Q moobfs-dkms moobfs-tools | tr '\n' ' ')"
conf=/usr/src/moobfs-$pver/dkms.conf
re=$(sed -n 's/^BUILD_EXCLUSIVE_KERNEL="\(.*\)"$/\1/p' "$conf")
[ -n "$re" ] || fail "no BUILD_EXCLUSIVE_KERNEL in $conf"
if printf '%s\n' "$K" | grep -Eq "$re"; then
	# the package's list has the Arch row: the hook built the module, nothing overridden
	dkms status moobfs | grep -q "^moobfs/$pver, $K, x86_64: installed" ||
		fail "listed $K, but dkms status: $(dkms status moobfs)"
	mark "ARCH_LISTED_BUILT_BY_HOOK: $K is in BUILD_EXCLUSIVE_KERNEL; the dkms hook built and installed the module"
else
	# the package's tag predates the Arch row: the hook must have built nothing
	ls /usr/lib/modules/"$K"/updates/dkms/moobfs_layer.ko* >/dev/null 2>&1 && fail "the hook built the module for unlisted $K"
	dkms status moobfs | grep -q installed && fail "dkms status: $(dkms status moobfs)"
	mark "ARCH_UNLISTED_SKIPPED: $K is not in this package's BUILD_EXCLUSIVE_KERNEL; the dkms hook built nothing; dkms status lists '$(dkms status moobfs | tr '\n' ' ')'"
	# TEST_OVERRIDE, for the test only: the Arch row of this revision's scripts/supported-kernels,
	# with the PKGBUILD's transformation, added to the installed dkms.conf; the package itself is
	# unchanged. The row, not the release alone, so that the kernel upgrade below meets the list
	# the next tag's package will carry.
	row=$(grep -v '^#' supported-kernels | grep -- '-arch1-' | sed 's/[.+]/\\&/g; s/\*/[0-9]+/g')
	[ -n "$row" ] && [ "$(echo "$row" | wc -l)" = 1 ] || fail "no single Arch row in supported-kernels"
	# awk with substr, not a substitution: a replacement text would lose the row's backslashes
	E=$row awk '/^BUILD_EXCLUSIVE_KERNEL="\^\(.*\)\$"$/ { $0 = substr($0, 1, length($0) - 3) "|" ENVIRON["E"] ")$\"" } { print }' \
		"$conf" >/tmp/dkms.conf && cat /tmp/dkms.conf >"$conf"
	grep -qF "|$row)" "$conf" || fail "could not add the Arch row to $conf"
	re=$(sed -n 's/^BUILD_EXCLUSIVE_KERNEL="\(.*\)"$/\1/p' "$conf")
	printf '%s\n' "$K" | grep -Eq "$re" || fail "$K is not listed after the override"
	mark "TEST_OVERRIDE: the Arch row '$row' of this revision's supported-kernels added to the installed dkms.conf"
	# Arch's hook skips an excluded kernel before `dkms add`, so the module is not added yet
	[ -n "$(dkms status moobfs)" ] || dkms add "moobfs/$pver" >/dev/null || fail "dkms add"
	dkms install "moobfs/$pver" -k "$K" >/tmp/b.log 2>&1 || { tail -n 40 /tmp/b.log; tail -n 40 /var/lib/dkms/moobfs/"$pver"/build/make.log 2>/dev/null || true; fail "dkms install"; }
	dkms status moobfs | grep -q "^moobfs/$pver, $K, x86_64: installed" || fail "dkms status: $(dkms status moobfs)"
fi
modprobe moobfs_layer || fail "modprobe"
mver=$(modinfo -F version moobfs_layer)
[ "$mver" = "$pver" ] || fail "module version $mver, package $pver"
mark "ARCH_MODULE: DKMS built moobfs_layer $mver for $K ($(modinfo -n moobfs_layer)); it loads; signer '$(modinfo -F signer moobfs_layer)'; taint $(cat /proc/sys/kernel/tainted)"

truncate -s 256M /root/lower.img
mkfs.ext4 -q /root/lower.img
mkdir -p /lower /mnt/layer
mount -o loop /root/lower.img /lower
# a domain directory: with the default domain_depth=1 the root itself is not one
mkdir /lower/ns
echo note >/lower/ns/a.md
mount -t moobfs_layer -o lower=/lower none /mnt/layer || fail "mount"
moobfs-attr set /mnt/layer/ns/a.md kind string decision || fail "moobfs-attr set through the layer"
getfattr -d -m '^user\.moob\.' /lower/ns/a.md | grep -q '^user.moob.kind=' || fail "the attribute did not reach the lower"
rc=0
q=$(moobfs query /mnt/layer/ns kind eq string decision 2>&1) || rc=$?
[ "$rc" = 0 ] || fail "moobfs query exit $rc: $q"
echo "$q" | grep -q 'a.md' || fail "the query did not find a.md: $q"
umount /mnt/layer
rmmod moobfs_layer
umount /lower
mark "ARCH_MOUNT: a layer over ext4 mounted; user.moob.kind set through it is on the lower; the query found a.md"
kernel_upgrade
mark "PHASE_DONE: 0"
