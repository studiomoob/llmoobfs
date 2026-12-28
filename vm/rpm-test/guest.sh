#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs as root inside the disposable guest of `make rpm-test` (ADR-0056, accepted; journal 0355):
# the moobfs-dkms and moobfs-tools RPM packages on Fedora 45 or openSUSE Tumbleweed
# (MOOB_DISTRO), booted with UEFI Secure Boot and SELinux enforcing. Prints markers.
#   phase p: the kernel the test runs on (Fedora: the image's 7.2 is in the #error window of
#            layer/moobl_compat.h, so a 7.3 build pinned from Koji; Tumbleweed: the image's own,
#            with the headers from the image's dated snapshot); the host reboots into it
#   phase 0: packages installed; the guest's kernel is in scripts/supported-kernels (the 7.3 rows
#            of ADR-0060), so the package's own %post has DKMS build, sign and install the
#            module, with nothing overridden; Secure Boot refuses it while its key is not
#            enrolled. The packages must come from a revision whose list has those rows
#            (MOOB_RPM_REV, default HEAD; v0.7.0-experimental has not).
#   (the host powers the guest off and enrols DKMS's certificate in the firmware's MokList)
#   phase 1: the signed module loads; a layer mounts over an ext4 directory, first under the
#            distribution's policy as shipped, then with the rule of vm/selinux/moobfs_layer.cil;
#            a typed attribute set through it reaches the lower; the AVC records of each step
#            are printed. Then the kernel upgrade of ADR-0049 item 4 (journal 0360): a newer
#            listed kernel of the same series, then a kernel the list does not name, both from
#            pinned packages, installed by the package manager; DKMS must build and sign the
#            module for the first and build nothing for the second; GRUB's default goes to the
#            first
#   (the host reboots the guest)
#   phase 2: booted into the upgraded kernel under Secure Boot: the module DKMS built loads, the
#            layer mounts with the rule and passes a typed attribute; the rule and the packages
#            are removed
# A failure under SELinux is printed with its records, not hidden: such a finding stops at a
# marker, and the coordinator decides; this script changes nothing of the module.
# MOOB_RPM_SOURCE=channel (`make rpm-live-test`, journal 0368): the packages come from the
# published channel instead of rpms.tar, COPR `studiomoob/moobfs` on Fedora 45 (`dnf copr
# enable`) or OBS `home:studiomoob:moobfs` on Tumbleweed (`zypper ar`), whose key is imported only
# after its fingerprint equals MOOB_RPM_KEY_FPR; nothing is installed unsigned. Phase p takes
# Fedora's newest kernel from `updates` (not the Koji pin of KPKGS, which serves `make rpm-test`);
# phase 0 checks the origin, the signature's key, and the file digests of moobfs-dkms against
# expected-digests.txt when the host gave one; phase 1 ends, without the kernel upgrade, with the
# administrator's dkms.service step on Tumbleweed, the removal and the repository's removal.
set -eu
cd /home/tester
export LC_ALL=C
DISTRO=${MOOB_DISTRO:-fedora45}
V=0.8.0
SOURCE=${MOOB_RPM_SOURCE:-local}
FAILTAG=MOOBFS_RPM_FAIL
case $SOURCE in
local) ;;
channel)
	FAILTAG=MOOBFS_RPMLIVE_FAIL
	KEY_FPR=$(echo "${MOOB_RPM_KEY_FPR:-}" | tr -d ' ' | tr 'a-f' 'A-F')
	echo "$KEY_FPR" | grep -Eqx '[0-9A-F]{40}' ||
		{ echo "$FAILTAG: MOOB_RPM_KEY_FPR '${MOOB_RPM_KEY_FPR:-}' is not a 40-hex fingerprint"; exit 1; }
	# the long key ID, the last 16 hex digits, as rpm prints it in a package's signature
	KEY_ID=$(echo "$KEY_FPR" | cut -c 25-40 | tr 'A-F' 'a-f')
	COPR=studiomoob/moobfs
	COPR_KEY_URL=https://download.copr.fedorainfracloud.org/results/$COPR/pubkey.gpg
	OBS_URL=https://download.opensuse.org/repositories/home:/studiomoob:/moobfs/openSUSE_Tumbleweed
	# scripts/supported-kernels' Fedora 45 row (ADR-0060) as a regular expression
	FC45_LISTED='^7\.3\.[^-]+-[^-]+\.fc45\.x86_64$'
	;;
*) echo "$FAILTAG: MOOB_RPM_SOURCE=$SOURCE, not local or channel"; exit 1 ;;
esac
case $DISTRO in
fedora45)
	# The start kernel: 7.3.9-300.fc45, in `updates` from 2026-12-16 until 7.3.10 replaced it there
	# (gone by 2026-12-22, journal 0367); the image ships 7.2.11-300.fc45. From Koji, as the upgrade
	# below and vm/distro-kernel.sh (the same SHA-256 for the four files both pin) take it
	KVER=7.3.9-300.fc45.x86_64
	KBASE=https://kojipkgs.fedoraproject.org/packages/kernel/7.3.9/300.fc45/x86_64
	# kernel-devel-matched too: Fedora's dkms requires it, and left unpinned dnf takes the newest
	# one from updates, which pulls that kernel in and boots it (journal 0367)
	KPKGS="kernel-7.3.9-300.fc45.x86_64.rpm=0d4d02c8fcae394235d4b3895ad96e88aa7c3acd6e643a12d2c3d262561c5c44
kernel-core-7.3.9-300.fc45.x86_64.rpm=01fcd2c623787eefe1f7c66869216397bd281341b6997c3f56e6ff5b7a845752
kernel-modules-7.3.9-300.fc45.x86_64.rpm=369ba622a6fe10e86be1b417896a24ccd3c1089bb6ddc498c01ec4172f9ba255
kernel-modules-core-7.3.9-300.fc45.x86_64.rpm=02d20051984ec5569d675458e22bbdd70fc3481bf294ebd8ba064b74368b300f
kernel-devel-7.3.9-300.fc45.x86_64.rpm=2832f64ca40a0db253d104e57db3bf6631662b9c7e17b20a8a93463e34460520
kernel-devel-matched-7.3.9-300.fc45.x86_64.rpm=fcf4e2f827d66863426bfad3e5c958a1f5e167e718f2750e7a698faf7037f099"
	# The kernel upgrade (journal 0360): Koji's 7.3.10-300.fc45, the build after 7.3.9
	# (Koji keeps every build; its copies are unsigned, so these SHA-256 pins stand for the
	# signature), and its +debug flavour, which the list does not name
	KVER2=7.3.10-300.fc45.x86_64
	KBASE2=https://kojipkgs.fedoraproject.org/packages/kernel/7.3.10/300.fc45/x86_64
	KPKGS2="kernel-7.3.10-300.fc45.x86_64.rpm=1abf30ba63f4f59e31daafad61e0f69e8bb8538d66adad7bcad6dd2bd08f2f63
kernel-core-7.3.10-300.fc45.x86_64.rpm=1b2930b27e5396f96fa45822491218ab26d1ecf4168860d364311db0986cdf43
kernel-modules-7.3.10-300.fc45.x86_64.rpm=e9ad0cf6f3c58f1be7076d6991159d3c0cb775d0b2020142c4de67a96a00893f
kernel-modules-core-7.3.10-300.fc45.x86_64.rpm=f84db35c4e273618748f20d6bffb9fa68ac6b16ef35ca51b0822be27286be75d
kernel-devel-7.3.10-300.fc45.x86_64.rpm=33e0ef9f7bed8684f53922f08bbb32310cdd1e9abd80b6f4b40d14a117deef6b"
	KUNL=7.3.10-300.fc45.x86_64+debug
	KUNLPKGS="kernel-debug-core-7.3.10-300.fc45.x86_64.rpm=a63d511f6841b37497c395cead737f17ae1b6111a88442224cbf6e73adb30676
kernel-debug-modules-core-7.3.10-300.fc45.x86_64.rpm=e6e1c5904cfa584f8aaf3f93e13ab1ba25223e58fb2f5f208ab8809c39f56396
kernel-debug-devel-7.3.10-300.fc45.x86_64.rpm=8e45385a0f692f1ab67a8ac97ce2acde6c453676e396872cbcd78474368be51f"
	;;
tumbleweed)
	KVER=   # the image's own kernel, read in phase p (7.3.9-1-default in Snapshot20261221)
	SNAP=20261221   # the image's snapshot (openSUSE-Tumbleweed-Minimal-VM ... Snapshot20261221)
	# The kernel upgrade (journal 0360): kernel-default 7.3.10-1.1, Tumbleweed's kernel after the
	# image's 7.3.9 (first in snapshot 20261222), from snapshot 20261226, the snapshot of
	# vm/distro-kernel.sh, with the same SHA-256 for the three files both pin (journal 0383); and
	# the kvmsmall flavour of the same build, which the list does not name
	KVER2=7.3.10-1-default
	KBASE2=https://download.opensuse.org/history/20261226/tumbleweed/repo/oss
	KPKGS2="x86_64/kernel-default-7.3.10-1.1.x86_64.rpm=20fd50d551b4dc5be8bf9f78b2fa2e8a7f979c1c92fcffb8196c01f7751a20c0
x86_64/kernel-default-devel-7.3.10-1.1.x86_64.rpm=28d7e3b00c689f379d0b64992802cc80e3c86c0892a47db2c7eca104aa1eb4c6
noarch/kernel-devel-7.3.10-1.1.noarch.rpm=a8ad12ff68c753ce7b7eacfd86cfdd6d5e7d9cfb1ebfff5100d766906cb776fc"
	KUNL=7.3.10-1-kvmsmall
	KUNLPKGS="x86_64/kernel-kvmsmall-7.3.10-1.1.x86_64.rpm=701f6ae5a0731d66e7248bedadadc5d9173ce2705ec7e764e0ea2b01ae1c34cd
x86_64/kernel-kvmsmall-devel-7.3.10-1.1.x86_64.rpm=ab37ec9c48d739f5b34dc33eaf77ca62d993d90944e72be2d5f63470324e741f"
	;;
*) echo "$FAILTAG: MOOB_DISTRO=$DISTRO"; exit 1 ;;
esac
# channel mode: the kernel is the one phase p installed, read from the file it wrote
[ "$SOURCE" != channel ] || KVER=
mark() { echo "$*"; }
fail() { echo "$FAILTAG: $*"; exit 1; }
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
# built_for <kernel>: DKMS's build of moobfs $V for <kernel>, installed under that kernel's tree
# (Debian's dkms installs under updates/dkms/, openSUSE's under updates/ and Fedora's under
# extra/, journal 0355; each compresses as the kernel's own modules are, .ko.xz or .ko.zst),
# equal to DKMS's own copy, signed by DKMS's key and built for <kernel>. Sets $ko.
built_for() {
	st=$(dkms status moobfs)
	echo "$st" | grep -q "^moobfs/$V, $1, x86_64: installed" || fail "dkms status for $1: $(echo "$st" | tr '\n' ' ')"
	ko=$(modinfo -k "$1" -F filename moobfs_layer) || fail "modinfo -k $1 finds no moobfs_layer"
	case $ko in
	"/lib/modules/$1/"*moobfs_layer.ko* | "/usr/lib/modules/$1/"*moobfs_layer.ko*) ;;
	*) fail "modinfo finds $ko, not a module of $1" ;;
	esac
	cmp -s "$ko" "/var/lib/dkms/moobfs/$V/$1/x86_64/module/$(basename "$ko")" || fail "$ko is not DKMS's build"
	[ "$(modinfo -F signer "$ko")" = "$(signer_cn)" ] || fail "$ko is signed by '$(modinfo -F signer "$ko")', not DKMS's key '$(signer_cn)'"
	[ "$(modinfo -F vermagic "$ko" | cut -d ' ' -f 1)" = "$1" ] || fail "$ko was built for $(modinfo -F vermagic "$ko")"
}
# fetch_pinned <base URL> <PATH=SHA256 list>: into kpkgs/, each checked against its pin
fetch_pinned() {
	mkdir -p kpkgs
	for p in $2; do
		n=$(basename "${p%%=*}")
		[ -f "kpkgs/$n" ] || curl -fsSL --retry 3 -o "kpkgs/$n" "$1/${p%%=*}" || fail "download $1/${p%%=*}"
		echo "${p#*=}  kpkgs/$n" | sha256sum -c --status - || fail "$n: SHA-256 differs from the pin"
	done
}
pinned_files() { for p in $1; do echo "kpkgs/$(basename "${p%%=*}")"; done; }
# GRUB's saved default set to <kernel>
boot_default() {
	case $DISTRO in
	fedora45) grubby --set-default "/boot/vmlinuz-$1" >/dev/null || fail "grubby --set-default $1" ;;
	tumbleweed)
		if grep -q '^GRUB_DEFAULT=' /etc/default/grub; then
			sed -i 's/^GRUB_DEFAULT=.*/GRUB_DEFAULT=saved/' /etc/default/grub
		else
			echo GRUB_DEFAULT=saved >>/etc/default/grub
		fi
		grub2-mkconfig -o /boot/grub2/grub.cfg >grub.log 2>&1 || { tail -n 20 grub.log; fail "grub2-mkconfig"; }
		sub=$(sed -n "s/^submenu '\([^']*\)'.*/\1/p" /boot/grub2/grub.cfg | head -n 1)
		ent=$(sed -n "s/^[[:space:]]*menuentry '\([^']*with Linux $1\)'.*/\1/p" /boot/grub2/grub.cfg | head -n 1)
		[ -n "$ent" ] || fail "no GRUB entry for $1"
		grub2-set-default "${sub:+$sub>}$ent" || fail "grub2-set-default $1"
		;;
	esac
}

secure_boot() {
	mokutil --sb-state 2>/dev/null | grep -q 'SecureBoot enabled' || fail "Secure Boot is not enabled"
	mark "SECURE_BOOT: $(mokutil --sb-state | head -n 1); lockdown $(cat /sys/kernel/security/lockdown 2>/dev/null || echo absent)"
}
selinux_on() {
	[ "$(getenforce)" = Enforcing ] || fail "SELinux is $(getenforce), not Enforcing"
	mark "SELINUX: $(getenforce), policy $(sestatus | sed -n 's/^Loaded policy name: *//p'), $(rpm -qf "/etc/selinux/$(sestatus | sed -n 's/^Loaded policy name: *//p')" 2>/dev/null | head -n 1)"
}

# The packages of rpms.tar, built by run.sh (`make rpm-test`)
local_install() {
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
}

# Channel mode, Fedora's phase p: the newest kernel of `updates`, as a user's host has it, with
# its headers; it must be a release the tag lists, or the test stops with that result.
channel_kernel_fedora() {
	dnf -y -q --refresh upgrade kernel kernel-core kernel-modules >>kernel.log 2>&1 ||
		{ tail -n 30 kernel.log; fail "dnf upgrade kernel"; }
	KVER=$(rpm -q --qf '%{VERSION}-%{RELEASE}.%{ARCH}\n' kernel-core | sort -V | tail -n 1)
	echo "$KVER" | grep -Eq "$FC45_LISTED" ||
		fail "KERNEL_NOT_LISTED: Fedora 45's newest kernel is $KVER, not a release of scripts/supported-kernels (7.3.*-*.fc45.x86_64)"
	dnf -y -q install "kernel-devel-$KVER" mokutil openssl audit policycoreutils attr diffutils e2fsprogs \
		gnupg2 curl >>kernel.log 2>&1 || { tail -n 30 kernel.log; fail "dnf install kernel-devel-$KVER"; }
	# `dnf copr` is a plugin of dnf5-plugins, installed if the image lacks it
	dnf copr --help >/dev/null 2>&1 || dnf -y -q install dnf5-plugins >>kernel.log 2>&1 ||
		{ tail -n 30 kernel.log; fail "dnf install dnf5-plugins"; }
	dnf copr --help >/dev/null 2>&1 || fail "no dnf copr command"
}

# Channel mode, phase 0: the repository added as docs/operations.md will say, its key imported
# only once its fingerprint is MOOB_RPM_KEY_FPR, both packages installed by the package manager
# with its signature checks on; then where they came from, which key signed them, and the file
# digests of moobfs-dkms (ADR-0056, note of 2026-12-22).
channel_install() {
	case $DISTRO in
	fedora45)
		chan="COPR $COPR"
		url=$COPR_KEY_URL
		dnf -y -q copr enable "$COPR" >install.log 2>&1 ||
			{ tail -n 20 install.log; fail "CHANNEL_MISSING: dnf copr enable $COPR failed; the COPR project is created after the tag v0.8.0-experimental"; }
		repo=$(grep -l "studiomoob" /etc/yum.repos.d/*.repo 2>/dev/null | head -n 1)
		[ -n "$repo" ] || fail "dnf copr enable wrote no .repo file for $COPR"
		grep -q '^gpgcheck=1' "$repo" || fail "$repo does not set gpgcheck=1"
		mark "CHANNEL_REPO: $repo, $(grep -E '^(baseurl|gpgcheck|repo_gpgcheck|gpgkey)=' "$repo" | tr '\n' ' ')"
		;;
	tumbleweed)
		chan="OBS home:studiomoob:moobfs"
		url=$OBS_URL/repodata/repomd.xml.key
		;;
	esac
	curl -fsSL --retry 3 -o channel.key "$url" ||
		fail "CHANNEL_MISSING: no key at $url; the $chan repository is created after the tag v0.8.0-experimental"
	got=$(gpg --show-keys --with-colons channel.key 2>/dev/null | awk -F: '/^fpr/ { print $10; exit }')
	[ "$got" = "$KEY_FPR" ] || fail "the $chan key's fingerprint is '$got', not the expected $KEY_FPR; not imported"
	rpm --import channel.key || fail "rpm --import $url"
	rpm -q gpg-pubkey | sort >keys.txt
	mark "CHANNEL_KEY: $chan, $url, fingerprint $got, imported after it matched"
	case $DISTRO in
	fedora45)
		dnf -y -q install moobfs-dkms moobfs-tools >>install.log 2>&1 ||
			{ tail -n 30 install.log; fail "dnf install moobfs-dkms moobfs-tools from $chan"; }
		;;
	tumbleweed)
		zypper -n -q ar "$OBS_URL/" moobfs >install.log 2>&1 || { tail -n 20 install.log; fail "zypper ar $OBS_URL/"; }
		# non-interactive: a metadata signature by a key rpm does not trust is refused, not imported
		zypper -n refresh moobfs >>install.log 2>&1 ||
			{ tail -n 20 install.log; fail "zypper refresh moobfs: missing repository, or metadata not signed by the imported key"; }
		zypper -n -q install --no-recommends moobfs-dkms moobfs-tools >>install.log 2>&1 ||
			{ tail -n 30 install.log; fail "zypper install moobfs-dkms moobfs-tools from $chan"; }
		;;
	esac
	rpm -q gpg-pubkey | sort | cmp -s - keys.txt || fail "the package manager imported another key: $(rpm -q gpg-pubkey | sort | comm -13 keys.txt - | tr '\n' ' ')"
	[ "$(rpm -q --qf '%{VERSION}' moobfs-dkms)" = "$V" ] || fail "moobfs-dkms $(rpm -q moobfs-dkms) from $chan, not version $V"
	[ "$(rpm -q --qf '%{VERSION}' moobfs-tools)" = "$V" ] || fail "moobfs-tools $(rpm -q moobfs-tools) from $chan, not version $V"
	# where the package manager says they came from
	case $DISTRO in
	fedora45)
		dnf -q repoquery --installed --qf '%{name} %{from_repo}\n' moobfs-dkms moobfs-tools >origin.txt 2>&1 || true
		want='studiomoob:moobfs$'
		;;
	tumbleweed)
		zypper -n -q se -s -i --match-exact -t package moobfs-dkms moobfs-tools 2>&1 |
			awk -F'|' '{ gsub(/ /, "", $2); gsub(/ /, "", $6); if ($2 ~ /^moobfs-/) print $2, $6 }' >origin.txt || true
		want='^moobfs$'
		;;
	esac
	for p in moobfs-dkms moobfs-tools; do
		awk -v p="$p" '$1 == p { print $2 }' origin.txt | grep -Eq "$want" ||
			fail "$p was not installed from $chan: $(tr '\n' ' ' <origin.txt)"
	done
	mark "CHANNEL_ORIGIN: $(tr '\n' ' ' <origin.txt)"
	# the signature in each installed header, and rpm -K on a fresh download of each package
	for p in moobfs-dkms moobfs-tools; do
		sig=$(rpm -qi "$p" | sed -n 's/^Signature *: *//p' | head -n 1)
		echo "$sig" | grep -qi "$KEY_ID" || fail "$p signature '$sig' is not by key $KEY_ID"
		mark "CHANNEL_SIGNATURE: $(rpm -q "$p"): $sig"
	done
	rm -rf dl
	mkdir dl
	case $DISTRO in
	fedora45) dnf -q download --destdir dl moobfs-dkms moobfs-tools >>install.log 2>&1 || fail "dnf download" ;;
	tumbleweed)
		zypper -n -q --pkg-cache-dir "$PWD/dl" download moobfs-dkms moobfs-tools >>install.log 2>&1 || fail "zypper download"
		;;
	esac
	find dl -name 'moobfs-*.rpm' >dl.txt
	n=0
	while read -r f; do
		k=$(rpm -K "$f" 2>&1)
		echo "$k" | grep -q 'signatures OK' || fail "rpm -K $f: $k"
		mark "CHANNEL_SIGNED: $k"
		n=$((n + 1))
	done <dl.txt
	[ "$n" = 2 ] || fail "$n packages downloaded from $chan, not 2"
	# ADR-0056, note of 2026-12-22: the files of the served moobfs-dkms have the digests of the
	# local reproducible build of the tag; the host passes that list (MOOB_RPM_EXPECTED_DIGESTS)
	if [ -f expected-digests.txt ]; then
		rpm -q --dump moobfs-dkms | awk '{ print $4 "  " $1 }' | sort >served-digests.txt
		sort expected-digests.txt | diff - served-digests.txt >digests.diff ||
			{ sed 's/^/  digests: /' digests.diff | head -n 40; fail "the file digests of moobfs-dkms from $chan differ from the expected list"; }
		mark "CHANNEL_DIGESTS: the $(wc -l <served-digests.txt) files of moobfs-dkms have the expected digests"
	else
		mark "CHANNEL_DIGESTS: SKIPPED (no MOOB_RPM_EXPECTED_DIGESTS given)"
	fi
	mark "CHANNEL_INSTALL: moobfs-dkms and moobfs-tools $(rpm -q --qf '%{VERSION}-%{RELEASE}' moobfs-dkms) from $chan, key $KEY_FPR"
}

# Channel mode, end of phase 1, without the kernel upgrade (`make rpm-test` covers it with pinned
# kernels): on Tumbleweed the administrator's dkms.service step, then the packages, the rule and
# the repository removed.
channel_finish() {
	[ "$DISTRO" != tumbleweed ] || admin_step
	mount -o loop /root/lower.img /lower
	remove_all
	case $DISTRO in
	fedora45)
		dnf -y -q copr remove "$COPR" >>remove.log 2>&1 || { tail -n 20 remove.log; fail "dnf copr remove $COPR"; }
		! grep -l studiomoob /etc/yum.repos.d/*.repo >/dev/null 2>&1 || fail "a .repo file for $COPR is still there"
		mark "CHANNEL_REMOVED: dnf copr remove $COPR"
		;;
	tumbleweed)
		zypper -n -q rr moobfs >>remove.log 2>&1 || { tail -n 20 remove.log; fail "zypper rr moobfs"; }
		mark "CHANNEL_REMOVED: zypper rr moobfs ($OBS_URL)"
		;;
	esac
}

phasep() {
	case $DISTRO in
	fedora45)
		# the image's own updates off, so the test chooses its kernel
		systemctl disable --now dnf-makecache.timer >/dev/null 2>&1 || true
		# The kernel pulls libzstd 1.6.0 from `updates`; the image's zstd 1.5.7 then refuses it and
		# dracut makes no initramfs (journal 0355): the tool and its library move together first
		dnf -y -q upgrade zstd libzstd >kernel.log 2>&1 || { tail -n 30 kernel.log; fail "dnf upgrade zstd"; }
		if [ "$SOURCE" = channel ]; then
			channel_kernel_fedora
		else
			fetch_pinned "$KBASE" "$KPKGS"
			# shellcheck disable=SC2046   # one file name per word
			dnf -y -q install $(pinned_files "$KPKGS") \
				mokutil openssl audit policycoreutils attr diffutils e2fsprogs >>kernel.log 2>&1 ||
				{ tail -n 30 kernel.log; fail "dnf install kernel $KVER"; }
		fi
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
		# download.opensuse.org/history/ keeps about 25 days of snapshots (journal 0367)
		zypper -q --gpg-auto-import-keys refresh >/dev/null ||
			fail "zypper refresh of history snapshot $SNAP: gone from download.opensuse.org/history/?"
		KVER=$(uname -r)
		v=${KVER%-default}
		pm_install kernel.log "kernel-default-devel=$v" "kernel-devel=$v" mokutil openssl audit \
			policycoreutils attr diffutils e2fsprogs curl || { tail -n 30 kernel.log; fail "zypper kernel-default-devel $v"; }
		if [ "$SOURCE" = channel ]; then
			# gpg reads the channel key's fingerprint before it is imported (phase 0)
			pm_install kernel.log gpg2 || { tail -n 30 kernel.log; fail "zypper gpg2"; }
		fi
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
	if [ "$SOURCE" = channel ]; then
		channel_install
	else
		local_install
	fi
	sed 's/^/  install: /' install.log | tail -n 15
	mark "INSTALLED: $(rpm -q moobfs-dkms moobfs-tools | tr '\n' ' ')"
	# The guest's kernel is listed (ADR-0060): %post built and installed the module for it, through
	# BUILD_EXCLUSIVE_KERNEL as the package wrote it, with no override (journal 0360).
	grep -q '^BUILD_EXCLUSIVE_KERNEL=' "/usr/src/moobfs-$V/dkms.conf" || fail "no BUILD_EXCLUSIVE_KERNEL in dkms.conf"
	st=$(dkms status moobfs)
	echo "$st" | grep -q "^moobfs/$V, $KVER, x86_64: installed" ||
		{ sed 's/^/  install: /' install.log | tail -n 30; fail "dkms status after install: $st"; }
	mark "LISTED_KERNEL_BUILT_AT_INSTALL: dkms status '$st'"
	built_for "$KVER"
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
	rmmod moobfs_layer
	umount /lower
	# the shipped policy's outcome is a finding either way (journal 0104 found the rule needed);
	# the test passes when the layer works with the rule
	[ "$rule" = ok ] || fail "SELinux: with moobfs_layer.cil the layer failed (see the AVC records above)"
	if [ "$SOURCE" = channel ]; then
		channel_finish
	else
		kernel_upgrade
	fi
	mark "PHASE_DONE: 1"
}

# The administrator's step of docs/operations.md, "Kernel upgrades", on openSUSE with GRUB
# (decided 2026-12-21, journal 0360): neither the package nor openSUSE's presets enable
# dkms.service, and nothing else builds the module for a new kernel there. The test does what the
# guide tells the administrator to do; the package does not do it.
admin_step() {
	was=$(systemctl is-enabled dkms.service 2>&1 || true)
	systemctl enable dkms.service >/dev/null 2>&1 || fail "systemctl enable dkms.service"
	mark "ADMIN_STEP: systemctl enable dkms.service, the documented administrator step on openSUSE (docs/operations.md), not done by the package; it was '$was'"
}

# ADR-0049 item 4 (journal 0360), as `make package-test` does it on Debian (journal 0325): with the
# packages installed and the layer's data in place, a kernel upgrade is an ordinary install by the
# package manager. Fedora's dkms has a kernel-install plugin, run by the kernel's scriptlets, which
# builds at install. openSUSE's dkms has the same plugin, but openSUSE's kernel scriptlets on a
# GRUB system do not call kernel-install; there dkms.service builds for the running kernel at
# boot, once the administrator has enabled it (ADMIN_STEP). The test records which of the two
# built the module, and requires the build, the signature and the load on the new kernel in
# phase 2.
kernel_upgrade() {
	listed=$(sed -n 's/^BUILD_EXCLUSIVE_KERNEL="\(.*\)"$/\1/p' "/usr/src/moobfs-$V/dkms.conf")
	[ -n "$listed" ] || fail "no BUILD_EXCLUSIVE_KERNEL in dkms.conf"
	echo "$KVER2" | grep -Eq "$listed" || fail "$KVER2 is not listed in dkms.conf"
	if echo "$KUNL" | grep -Eq "$listed"; then fail "$KUNL is listed in dkms.conf"; fi
	if dkms status moobfs | grep -q ", $KVER2, "; then fail "a build for $KVER2 exists before the upgrade"; fi
	[ "$DISTRO" != tumbleweed ] || admin_step
	fetch_pinned "$KBASE2" "$KPKGS2"
	# shellcheck disable=SC2046   # one file name per word
	pm_install kernel-upgrade.log $(pinned_files "$KPKGS2") ||
		{ tail -n 30 kernel-upgrade.log; fail "install kernel $KVER2"; }
	[ -d "/lib/modules/$KVER2/build/include" ] || fail "no headers for $KVER2 after its install"
	mark "KERNEL_UPGRADE_INSTALLED: $KVER2, $(rpm -qf "/lib/modules/$KVER2/vmlinuz" 2>/dev/null | head -n 1); dkms.service $(systemctl is-enabled dkms.service 2>&1)"
	if dkms status moobfs | grep -q "^moobfs/$V, $KVER2, x86_64: installed"; then
		built_for "$KVER2"
		echo install >upgrade-built
		mark "KERNEL_UPGRADE_BUILT: $KVER2 installed by the package manager; dkms built and signed $ko during that install (the kernel-install plugin)"
	else
		[ "$DISTRO" = tumbleweed ] || fail "no build for $KVER2 after its install: $(dkms status moobfs | tr '\n' ' ')"
		echo boot >upgrade-built
		mark "KERNEL_UPGRADE_NOT_BUILT_AT_INSTALL: $KVER2; dkms status '$(dkms status moobfs | tr '\n' ' ')'; the build is checked after the reboot"
	fi
	# a kernel the list does not name, with its headers: its install must succeed and build nothing
	fetch_pinned "$KBASE2" "$KUNLPKGS"
	# shellcheck disable=SC2046   # one file name per word
	pm_install kernel-unlisted.log $(pinned_files "$KUNLPKGS") ||
		{ tail -n 30 kernel-unlisted.log; fail "install kernel $KUNL"; }
	[ -d "/lib/modules/$KUNL/build/include" ] || fail "no headers for $KUNL after its install"
	how="its install ran the kernel-install plugin"
	if [ "$DISTRO" = tumbleweed ]; then
		# what dkms.service would run at the first boot of that kernel
		rc=0
		dkms autoinstall --kernelver "$KUNL" >unlisted-autoinstall.log 2>&1 || rc=$?
		how="dkms autoinstall --kernelver $KUNL, dkms.service's command, exit $rc"
	fi
	if dkms status moobfs | grep -q ", $KUNL, "; then fail "dkms built for the unlisted $KUNL"; fi
	if modinfo -k "$KUNL" moobfs_layer >/dev/null 2>&1; then fail "moobfs_layer installed for the unlisted $KUNL"; fi
	mark "KERNEL_UNLISTED_SKIPPED: $KUNL installed with its headers, exit 0; $how; no module built for it"
	boot_default "$KVER2"
}

phase2() {
	kver
	[ "$(uname -r)" = "$KVER2" ] || fail "booted $(uname -r), not $KVER2"
	secure_boot
	selinux_on
	mokutil --test-key "$(mok_cert)" 2>&1 | grep -q 'is already enrolled' || fail "the DKMS key is not enrolled"
	built_for "$KVER2"
	if [ "$(cat upgrade-built)" = boot ]; then
		journalctl -b -u dkms.service --no-pager >dkms-service.log 2>&1 || true
		grep -q "moobfs" dkms-service.log || { tail -n 20 dkms-service.log; fail "dkms.service did not build moobfs at boot"; }
		mark "KERNEL_UPGRADE_BUILT: $KVER2; dkms.service built and signed $ko at the first boot of $KVER2"
		sed 's/^/  dkms.service: /' dkms-service.log | grep -i 'moobfs\|sign' | head -n 10
	fi
	checkpoint t3
	modprobe moobfs_layer || fail "modprobe on $KVER2"
	mark "SIGNED_LOADED: $(uname -r); $(grep '^moobfs_layer ' /proc/modules | cut -d ' ' -f 1,6), version $(cat /sys/module/moobfs_layer/version 2>/dev/null)"
	mount -o loop /root/lower.img /lower
	layer_try upgraded || fail "the layer on $KVER2 with moobfs_layer.cil"
	avc_since upgraded t3
	mark "KERNEL_UPGRADED: $KVER to $KVER2 by the package manager; the module DKMS built loaded under Secure Boot and the layer passed a typed attribute to the lower"
	rmmod moobfs_layer
	remove_all
	mark "PHASE_DONE: 2"
}

# the rule and the packages removed: nothing of MoobFS left for any kernel, the lower readable
remove_all() {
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
	mark "REMOVED: packages, DKMS tree, module (every kernel) and rule gone; the lower is readable with its attribute"
	umount /lower
}

case ${1:-} in
p) phasep ;;
0) phase0 ;;
1) phase1 ;;
2) phase2 ;;
*) fail "usage: guest.sh p|0|1|2" ;;
esac
