#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs as root inside the disposable guest of `make rpm-test` (ADR-0056, proposed; journal 0355):
# the moobfs-dkms and moobfs-tools RPM packages on Fedora 45 or openSUSE Tumbleweed
# (MOOB_DISTRO), booted with UEFI Secure Boot and SELinux enforcing. Prints markers.
#   phase p: the kernel the test runs on (Fedora: the image's 7.2 is in the #error window of
#            layer/moobl_compat.h, so the 7.3 build of `updates`; Tumbleweed: the image's own,
#            with the headers from the image's dated snapshot); the host reboots into it
#   phase 0: packages installed; DKMS leaves the module unbuilt, because no Fedora or openSUSE
#            kernel is in scripts/supported-kernels; with that list overridden for this guest
#            only (TEST_OVERRIDE), DKMS builds and signs the module, which Secure Boot refuses
#            while its key is not enrolled
#   (the host powers the guest off and enrols DKMS's certificate in the firmware's MokList)
#   phase 1: the signed module loads; a layer mounts over an ext4 directory, first under the
#            distribution's policy as shipped, then with the rule of vm/selinux/moobfs_layer.cil;
#            a typed attribute set through it reaches the lower; the AVC records of each step
#            are printed; the rule and the packages are removed
# A failure under SELinux is printed with its records, not hidden: such a finding stops at a
# marker, and the coordinator decides; this script changes nothing of the module.
set -eu
cd /home/tester
export LC_ALL=C
DISTRO=${MOOB_DISTRO:-fedora45}
V=0.7.0
case $DISTRO in
fedora45)
	KVER=7.3.9-300.fc45.x86_64   # Fedora 45 `updates` on 2026-12-18; the image ships 7.2.11-300.fc45
	KNEVRA=7.3.9-300.fc45
	;;
tumbleweed)
	KVER=   # the image's own kernel, read in phase p
	SNAP=20261216   # the image's snapshot (openSUSE-Tumbleweed-Minimal-VM ... Snapshot20261216)
	;;
*) echo "MOOBFS_RPM_FAIL: MOOB_DISTRO=$DISTRO"; exit 1 ;;
esac
mark() { echo "$*"; }
fail() { echo "MOOBFS_RPM_FAIL: $*"; exit 1; }
avc_since() {   # avc_since <label> <checkpoint file>
	read -r d t <"$2"
	ausearch -m AVC,USER_AVC,SELINUX_ERR -i -ts "$d" "$t" >"avc-$1.txt" 2>/dev/null || true
	n=$(grep -c '^type=AVC\|^type=USER_AVC\|^type=SELINUX_ERR' "avc-$1.txt" || true)
	mark "AVC_$1: $n records"
	grep '^type=AVC\|^type=USER_AVC\|^type=SELINUX_ERR' "avc-$1.txt" | sed 's/^/  avc: /' | head -n 40
}
checkpoint() { date '+%m/%d/%Y %H:%M:%S' >"$1"; sleep 1; }
mok_cert() {
	c=$(sed -n 's/^[[:space:]]*mok_certificate=["]*\([^"]*\)["]*[[:space:]]*$/\1/p' \
		/etc/dkms/framework.conf /etc/dkms/framework.conf.d/*.conf 2>/dev/null | tail -n 1)
	echo "${c:-/var/lib/dkms/mok.pub}"
}
signer_cn() {
	openssl x509 -inform DER -in "$(mok_cert)" -noout -subject -nameopt multiline |
		sed -n 's/^[[:space:]]*commonName[[:space:]]*= //p'
}
pm_install() {   # pm_install <log> <package or file>...
	l=$1; shift
	case $DISTRO in
	fedora45) dnf -y -q install "$@" >"$l" 2>&1 ;;
	tumbleweed) zypper -n -q install --allow-unsigned-rpm --no-recommends "$@" >"$l" 2>&1 ;;
	esac
}
kver() { [ -n "$KVER" ] || KVER=$(cat kver); }

secure_boot() {
	mokutil --sb-state 2>/dev/null | grep -q 'SecureBoot enabled' || fail "Secure Boot is not enabled"
	mark "SECURE_BOOT: $(mokutil --sb-state | head -n 1); lockdown $(cat /sys/kernel/security/lockdown 2>/dev/null || echo absent)"
}
selinux_on() {
	[ "$(getenforce)" = Enforcing ] || fail "SELinux is $(getenforce), not Enforcing"
	mark "SELINUX: $(getenforce), policy $(sestatus | sed -n 's/^Loaded policy name: *//p'), $(rpm -qf "/etc/selinux/$(sestatus | sed -n 's/^Loaded policy name: *//p')" 2>/dev/null | head -n 1)"
}

phasep() {
	case $DISTRO in
	fedora45)
		# the image's own updates off, so the test chooses its kernel
		systemctl disable --now dnf-makecache.timer >/dev/null 2>&1 || true
		# The kernel pulls libzstd 1.6.0 from `updates`; the image's zstd 1.5.7 then refuses it and
		# dracut makes no initramfs (journal 0355): the tool and its library move together first
		dnf -y -q upgrade zstd libzstd >kernel.log 2>&1 || { tail -n 30 kernel.log; fail "dnf upgrade zstd"; }
		dnf -y -q install "kernel-$KNEVRA" "kernel-core-$KNEVRA" "kernel-modules-$KNEVRA" \
			"kernel-devel-$KNEVRA" mokutil openssl audit policycoreutils attr diffutils e2fsprogs >>kernel.log 2>&1 ||
			{ tail -n 30 kernel.log; fail "dnf install kernel $KNEVRA"; }
		# a kernel without an initramfs does not boot (GRUB stops): make one if kernel-install did not
		if [ ! -s "/boot/initramfs-$KVER.img" ]; then
			mark "NO_INITRAMFS: kernel-install made none for $KVER; dracut $(rpm -q dracut 2>/dev/null || echo absent)"
			dnf -y -q install dracut >>kernel.log 2>&1 || { tail -n 30 kernel.log; fail "dnf install dracut"; }
			dracut -f "/boot/initramfs-$KVER.img" "$KVER" >>kernel.log 2>&1 || { tail -n 30 kernel.log; fail "dracut $KVER"; }
		fi
		[ -s "/boot/initramfs-$KVER.img" ] || fail "no initramfs for $KVER"
		grubby --set-default "/boot/vmlinuz-$KVER" >/dev/null || fail "grubby --set-default $KVER"
		;;
	tumbleweed)
		# the image's snapshot, so the headers match the image's kernel whatever Tumbleweed is today
		rm -f /etc/zypp/repos.d/*.repo
		zypper -q ar "https://download.opensuse.org/history/$SNAP/tumbleweed/repo/oss/" snapshot-oss
		zypper -q --gpg-auto-import-keys refresh >/dev/null
		KVER=$(uname -r)
		v=${KVER%-default}
		pm_install kernel.log "kernel-default-devel=$v" "kernel-devel=$v" mokutil openssl audit \
			policycoreutils attr diffutils e2fsprogs || { tail -n 30 kernel.log; fail "zypper kernel-default-devel $v"; }
		;;
	esac
	echo "$KVER" >kver
	systemctl enable --now auditd >/dev/null 2>&1 || true
	mark "KERNEL_START: $KVER; the image booted $(uname -r)"
	mark "PHASE_DONE: p"
}

phase0() {
	kver
	[ "$(uname -r)" = "$KVER" ] || fail "booted $(uname -r), not $KVER"
	secure_boot
	selinux_on
	tar -xf rpms.tar
	set -- rpms/moobfs-dkms-$V-*.noarch.rpm rpms/moobfs-tools-$V-*.x86_64.rpm
	[ -f "$1" ] && [ -f "$2" ] || fail "no packages in rpms.tar"
	# The packages are not signed (nothing is published). Fedora 45's rpm 6 verifies signatures
	# by default (%_pkgverify_level all): record whether the package manager takes them as they are.
	if pm_install install.log "$@"; then
		mark "UNSIGNED_INSTALL: accepted as they are"
	else
		mark "UNSIGNED_INSTALL: refused as they are: $(grep -i 'sign\|key\|digest' install.log | head -n 3 | tr '\n' ' ')"
		case $DISTRO in
		fedora45) dnf -y -q install --nogpgcheck "$@" >install.log 2>&1 || { tail -n 30 install.log; fail "dnf install --nogpgcheck"; } ;;
		*) tail -n 30 install.log; fail "zypper install" ;;
		esac
		mark "UNSIGNED_INSTALL: installed with --nogpgcheck"
	fi
	sed 's/^/  install: /' install.log | tail -n 15
	mark "INSTALLED: $(rpm -q moobfs-dkms moobfs-tools | tr '\n' ' ')"
	# scripts/supported-kernels lists Debian and Ubuntu kernels only: DKMS must not build here
	st=$(dkms status moobfs)
	echo "$st" | grep -q "^moobfs/$V: added" || fail "dkms status after install: $st"
	[ -z "$(find "/lib/modules/$KVER/" -name 'moobfs_layer.ko*' 2>/dev/null)" ] ||
		fail "a module was installed for the unlisted $KVER"
	rc=0
	dkms build "moobfs/$V" -k "$KVER" >unlisted.log 2>&1 || rc=$?
	[ "$rc" -eq 77 ] || { cat unlisted.log; fail "dkms build for $KVER exited $rc, not 77"; }
	grep -q BUILD_EXCLUSIVE unlisted.log || fail "unlisted kernel: unexpected message"
	mark "UNLISTED_KERNEL_NOT_BUILT: dkms status '$st'; dkms build exit 77 for $KVER"
	# TEST_OVERRIDE: this guest's kernel added to BUILD_EXCLUSIVE_KERNEL of the installed dkms.conf.
	# Not a support claim: the kernel is not in the matrix (docs/compatibility.md rule 3).
	k=$(echo "$KVER" | sed 's/[.+]/\\\\&/g')
	sed -i "s/^BUILD_EXCLUSIVE_KERNEL=\"^(/BUILD_EXCLUSIVE_KERNEL=\"^($k|/" "/usr/src/moobfs-$V/dkms.conf"
	mark "TEST_OVERRIDE: $(grep ^BUILD_EXCLUSIVE_KERNEL "/usr/src/moobfs-$V/dkms.conf")"
	dkms install "moobfs/$V" -k "$KVER" >build.log 2>&1 || { tail -n 40 build.log; tail -n 40 "/var/lib/dkms/moobfs/$V/build/make.log" 2>/dev/null; fail "dkms install for $KVER"; }
	dkms status moobfs | grep -q "^moobfs/$V, $KVER, x86_64: installed" || fail "dkms status: $(dkms status moobfs)"
	ko=$(modinfo -k "$KVER" -F filename moobfs_layer)
	# Debian's dkms installs under updates/dkms/, openSUSE's under updates/ and Fedora's under extra/
	# (journal 0355); each compresses as the kernel's own modules are (.ko.xz, .ko.zst)
	case $ko in
	"/lib/modules/$KVER/"*moobfs_layer.ko* | "/usr/lib/modules/$KVER/"*moobfs_layer.ko*) ;;
	*) fail "modinfo finds $ko, not a module of $KVER" ;;
	esac
	cmp -s "$ko" "/var/lib/dkms/moobfs/$V/$KVER/x86_64/module/$(basename "$ko")" || fail "$ko is not DKMS's build"
	[ "$(modinfo -F signer "$ko")" = "$(signer_cn)" ] || fail "$ko is signed by '$(modinfo -F signer "$ko")', not DKMS's key '$(signer_cn)'"
	mark "BUILT: DKMS built and signed $ko for $KVER; signer $(signer_cn)"
	mokutil --test-key "$(mok_cert)" 2>&1 | grep -q 'is not enrolled' || fail "the DKMS key is already enrolled"
	if modprobe moobfs_layer 2>modprobe.err; then fail "the module loaded with its key not enrolled"; fi
	mark "NOT_ENROLLED_REFUSED: $(cat modprobe.err)"
	install -m 0644 "$(mok_cert)" /home/tester/mok.der
	mark "PHASE_DONE: 0"
}

layer_try() {   # layer_try <label>: mount, read, set and read back one typed attribute; unmount
	r=ok
	if ! mount -t moobfs_layer -o lower=/lower none /mnt/layer 2>"mount-$1.err"; then
		mark "MOUNT_$1: refused: $(cat "mount-$1.err")"
		dmesg | grep -i 'selinux\|moobfs' | tail -n 5 | sed 's/^/  dmesg: /'
		return 1
	fi
	mark "MOUNT_$1: mounted; $(grep ' /mnt/layer ' /proc/mounts | cut -d ' ' -f 3,4)"
	mark "LABELS_$1: lower '$(stat -c %C /lower/a.md)' layer '$(stat -c %C /mnt/layer/a.md 2>&1)'"
	cat /mnt/layer/a.md >/dev/null 2>"read-$1.err" || { r=fail; mark "READ_$1: $(cat "read-$1.err")"; }
	if moobfs-attr set /mnt/layer/a.md kind string "decision-$1" 2>"attr-$1.err" &&
		moobfs-attr list /lower/a.md | grep -q "decision-$1"; then
		mark "ATTR_$1: a typed attribute set through the layer is on the lower"
	else
		r=fail
		mark "ATTR_$1: failed: $(cat "attr-$1.err")"
	fi
	umount /mnt/layer
	[ "$r" = ok ]
}

phase1() {
	kver
	[ "$(uname -r)" = "$KVER" ] || fail "booted $(uname -r), not $KVER"
	secure_boot
	selinux_on
	mokutil --test-key "$(mok_cert)" 2>&1 | grep -q 'is already enrolled' || fail "the DKMS key is not enrolled"
	checkpoint t0
	modprobe moobfs_layer || fail "modprobe after enrolment"
	mark "SIGNED_LOADED: $(grep '^moobfs_layer ' /proc/modules | cut -d ' ' -f 1,6), version $(cat /sys/module/moobfs_layer/version 2>/dev/null)"
	# a lower on ext4, labelled by the policy
	truncate -s 256M /root/lower.img
	mkfs.ext4 -q /root/lower.img
	mkdir -p /lower /mnt/layer
	mount -o loop /root/lower.img /lower
	restorecon -R /lower 2>/dev/null || true
	echo note >/lower/a.md
	mark "LOWER: ext4, $(stat -c %C /lower)"
	avc_since load t0
	# 1. the distribution's policy as shipped: no rule names moobfs_layer
	checkpoint t1
	shipped=ok
	layer_try shipped || shipped=fail
	avc_since shipped t1
	# 2. with the rule of journal 0104 (fs_use_xattr, as the reference policy has for overlay)
	semodule -i moobfs_layer.cil || fail "semodule -i moobfs_layer.cil"
	mark "RULE_LOADED: $(semodule -l | grep -x moobfs_layer)"
	checkpoint t2
	rule=ok
	layer_try rule || rule=fail
	avc_since rule t2
	mark "SELINUX_RESULT: shipped policy $shipped, with moobfs_layer.cil $rule"
	# removal
	rmmod moobfs_layer
	semodule -r moobfs_layer >/dev/null || fail "semodule -r"
	case $DISTRO in
	fedora45) dnf -y -q remove moobfs-dkms moobfs-tools >remove.log 2>&1 || { tail -n 20 remove.log; fail "dnf remove"; } ;;
	tumbleweed) zypper -n -q remove moobfs-dkms moobfs-tools >remove.log 2>&1 || { tail -n 20 remove.log; fail "zypper remove"; } ;;
	esac
	# dnf removes dkms too when nothing else needs it (clean_requirements_on_remove): then the
	# tree DKMS kept is checked directly
	if command -v dkms >/dev/null 2>&1 && [ -x "$(command -v dkms)" ]; then
		[ -z "$(dkms status moobfs)" ] || fail "dkms still lists moobfs: $(dkms status moobfs)"
	fi
	[ ! -e /var/lib/dkms/moobfs ] || fail "/var/lib/dkms/moobfs is still there"
	mark "DKMS_PACKAGE: $(rpm -q dkms 2>&1 | head -n 1)"
	[ ! -e "/usr/src/moobfs-$V" ] || fail "/usr/src/moobfs-$V is still there"
	left=$(find /lib/modules/ -name 'moobfs_layer.ko*' 2>/dev/null | head -n 1)
	[ -z "$left" ] || fail "$left is still there"
	# not `command -v`: the shell remembers where it found moobfs-attr before
	! rpm -q moobfs-dkms moobfs-tools >/dev/null 2>&1 || fail "rpm still lists $(rpm -q moobfs-dkms moobfs-tools | tr '\n' ' ')"
	[ ! -e /usr/bin/moobfs-attr ] || fail "/usr/bin/moobfs-attr is still installed"
	getfattr -d -m user.moob /lower/a.md 2>/dev/null | grep -q 'user.moob.kind' || fail "the lower lost its attribute"
	mark "REMOVED: packages, DKMS tree, module and rule gone; the lower is readable with its attribute"
	umount /lower
	# the shipped policy's outcome is a finding either way (journal 0104 found the rule needed);
	# the test passes when the layer works with the rule
	[ "$rule" = ok ] || fail "SELinux: with moobfs_layer.cil the layer failed (see the AVC records above)"
	mark "PHASE_DONE: 1"
}

case ${1:-} in
p) phasep ;;
0) phase0 ;;
1) phase1 ;;
*) fail "usage: guest.sh p|0|1" ;;
esac
