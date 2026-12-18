#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs as root inside the disposable Arch Linux guest of `make arch-test` (ADR-0057, proposed).
# Phase 0: pacman reads the Arch Linux Archive of the image's day; the headers of the running
# kernel and dkms are installed; pacman installs moobfs-dkms and moobfs-tools and the dkms hook
# skips the kernel, which is not in scripts/supported-kernels; for the test only, the release is
# added to the installed dkms.conf and DKMS builds the module; it loads, a layer mounts over an
# ext4 directory, a typed attribute set through it reaches the lower and a query finds it;
# pacman removes both packages and the dkms hook removes the module. Prints markers.
set -eu
ARCHIVE_DAY=2026/12/15	# the cloud image's day; scripts/build-arch.sh reads the same one
mark() { echo "$*"; }
fail() { echo "MOOBFS_ARCH_FAIL: $*"; exit 1; }
[ "${1:-}" = 0 ] || fail "unknown phase ${1:-}"
K=$(uname -r)
kpkg=$(pacman -Q linux | cut -d' ' -f2)
# 7.3.8.arch1-1 is uname 7.3.8-arch1-1
[ "$(echo "$kpkg" | sed "s/\.arch/-arch/")" = "$K" ] || fail "running $K, but the linux package is $kpkg"
mark "ARCH_KERNEL: $K (linux $kpkg)"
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
# the kernel is outside scripts/supported-kernels: the hook must have built nothing
ls /usr/lib/modules/"$K"/updates/dkms/moobfs_layer.ko* >/dev/null 2>&1 && fail "the hook built the module for unlisted $K"
dkms status moobfs | grep -q installed && fail "dkms status: $(dkms status moobfs)"
mark "ARCH_UNLISTED_SKIPPED: $K is not in BUILD_EXCLUSIVE_KERNEL; the dkms hook built nothing; dkms status lists '$(dkms status moobfs | tr '\n' ' ')'"

# For the test only: the release added to the installed dkms.conf (ADR-0057, decision 3); the
# package itself is unchanged.
conf=/usr/src/moobfs-$pver/dkms.conf
esc=$(printf '%s' "$K" | sed 's/[.+]/\\&/g')
# awk with substr, not a substitution: a replacement text would lose the release's backslashes
E=$esc awk '/^BUILD_EXCLUSIVE_KERNEL="\^\(.*\)\$"$/ { $0 = substr($0, 1, length($0) - 3) "|" ENVIRON["E"] ")$\"" } { print }' \
	"$conf" >/tmp/dkms.conf && cat /tmp/dkms.conf >"$conf"
grep -qF "|$esc)" "$conf" || fail "could not add $K to $conf"
# Arch's hook skips an excluded kernel before `dkms add`, so the module is not added yet
[ -n "$(dkms status moobfs)" ] || dkms add "moobfs/$pver" >/dev/null || fail "dkms add"
dkms install "moobfs/$pver" -k "$K" >/tmp/b.log 2>&1 || { tail -n 40 /tmp/b.log; cat /var/lib/dkms/moobfs/"$pver"/build/make.log 2>/dev/null | tail -n 40; fail "dkms install"; }
dkms status moobfs | grep -q "^moobfs/$pver, $K, x86_64: installed" || fail "dkms status: $(dkms status moobfs)"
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
mark "ARCH_MOUNT: a layer over ext4 mounted; user.moob.kind set through it is on the lower; the query found a.md"

pacman -R --noconfirm moobfs-dkms moobfs-tools >/tmp/r.log 2>&1 || { tail -n 20 /tmp/r.log; fail "pacman -R"; }
cat /tmp/r.log
[ -z "$(dkms status moobfs)" ] || fail "dkms still lists moobfs: $(dkms status moobfs)"
ls /usr/lib/modules/"$K"/updates/dkms/moobfs_layer.ko* >/dev/null 2>&1 && fail "the module file is left"
[ ! -e "/usr/src/moobfs-$pver" ] || fail "/usr/src/moobfs-$pver is left"
getfattr -d -m '^user\.moob\.' /lower/ns/a.md | grep -q '^user.moob.kind=' || fail "the lower lost the attribute"
umount /lower
mark "ARCH_REMOVED: pacman removed both packages, the dkms hook removed the module, the lower is readable with its attribute"
mark "PHASE_DONE: 0"
