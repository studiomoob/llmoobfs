#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs as root inside the disposable Debian 13 guest of `make package-test` (roadmap item C6,
# ADR-0028), booted with UEFI Secure Boot. Follows docs/operations.md, "Packages", and prints
# markers.
#   phase 0: packages installed; DKMS builds and signs the module for the listed kernel, refuses
#            an unlisted one; the module is refused while its key is not enrolled
#   (the host then powers the guest off and enrols DKMS's certificate in the MokList)
#   phase 1: key enrolled; an unsigned build is refused, the signed module loads; two users;
#            upgrade and roll back against the oracle; backup and restore with rsync onto ext4,
#            XFS and btrfs, each restored copy mounted and checked; purge; make install copy
#            refused; then the package and the layer's data again, and a kernel upgrade by apt:
#            DKMS builds and signs for the new listed kernel by itself and skips an unlisted one
#   phase 2: rebooted into the new kernel under Secure Boot; the module DKMS built loads, and the
#            data equals the oracle (stage 3, journal 0323 item 5; journal 0325)
#   phase p: on an image other than Debian 13's (MOOB_DISTRO), installs the listed kernel the test
#            starts from; the host reboots into it before phase 0 (journal 0323 item 6)
set -eu
cd /home/tester
# KVER is the listed kernel the test starts from, KVER2 the listed one apt upgrades to (both in
# scripts/supported-kernels, the packages vm/Dockerfile installs), NEWEST the metapackages of the
# distribution's newest kernel.
DISTRO=${MOOB_DISTRO:-debian13}
case $DISTRO in
debian13)
	KVER=6.12.113+deb13-amd64   # the kernel of the 2026-10-21 cloud image (journal 0206)
	KPKG=
	KVER2=6.12.115+deb13.1-amd64 KPKG2=6.12.115-2
	NEWEST="linux-image-amd64 linux-headers-amd64"
	;;
sid)
	KVER=7.3.3+deb14-amd64 KPKG=7.3.3-1
	KVER2=7.3.4+deb14-amd64 KPKG2=7.3.4-1
	NEWEST="linux-image-amd64 linux-headers-amd64"
	;;
ubuntu2604)
	KVER=7.0.0-43-generic KPKG=7.0.0-43.43   # the build of the CI job (journal 0281)
	KVER2=7.0.0-44-generic KPKG2=7.0.0-44.44  # the image's own, release 20261129
	NEWEST="linux-image-generic linux-headers-generic"
	;;
*) echo "MOOBFS_PACKAGE_FAIL: MOOB_DISTRO=$DISTRO"; exit 1 ;;
esac
V1=0.5.0~c6test1
V2=0.5.0~c6test2
mark() { echo "$*"; }
# ADR-0058, amendment of 2026-12-19: the library and the file-manager packages, installed,
# upgraded, rolled back and purged with the other two
FM_PKGS="python3-moobfs moobfs-file-manager nautilus-moobfs nemo-moobfs dolphin-moobfs"
fm_debs() {   # fm_debs <v1|v2> <version>: their files, one word each
	for p in $FM_PKGS; do printf './debs/%s/%s_%s_all.deb ' "$1" "$p" "$2"; done
}
# DKMS's signing certificate: the one framework.conf names, if any; else Ubuntu's, made by
# shim-signed's update-secureboot-policy (/var/lib/shim-signed/mok/MOK.der); else the one
# Debian's dkms makes, /var/lib/dkms/mok.pub. The signer modinfo shows is its common name.
mok_cert() {
	c=$(sed -n 's/^[[:space:]]*mok_certificate=["]*\([^"]*\)["]*[[:space:]]*$/\1/p' \
		/etc/dkms/framework.conf /etc/dkms/framework.conf.d/*.conf 2>/dev/null | tail -n 1)
	if [ -n "$c" ]; then echo "$c"
	elif [ -f /var/lib/shim-signed/mok/MOK.der ]; then echo /var/lib/shim-signed/mok/MOK.der
	else echo /var/lib/dkms/mok.pub
	fi
}
signer_cn() {
	openssl x509 -inform DER -in "$(mok_cert)" -noout -subject -nameopt multiline |
		sed -n 's/^[[:space:]]*commonName[[:space:]]*= //p'
}
fail() { echo "MOOBFS_PACKAGE_FAIL: $*"; exit 1; }
as() { u=$1; shift; runuser -u "$u" -- "$@"; }
export DEBIAN_FRONTEND=noninteractive

secure_boot() {
	mokutil --sb-state 2>/dev/null | grep -q 'SecureBoot enabled' || fail "Secure Boot is not enabled"
	grep -q '\[integrity\]\|\[confidentiality\]' /sys/kernel/security/lockdown || fail "lockdown is off"
	mark "SECURE_BOOT: $(mokutil --sb-state | head -n 1); lockdown $(cat /sys/kernel/security/lockdown)"
}

# The one installed version, and the module file DKMS put in place for it.
installed() {   # installed <version>
	st=$(dkms status moobfs)
	echo "$st" | grep -q "^moobfs/$1, $KVER, x86_64: installed" || fail "dkms status: $st"
	# DKMS also builds for any other listed kernel whose headers are installed (on Ubuntu the
	# package's Recommends bring linux-headers-generic): each such build must be $1's, signed
	for k in $(echo "$st" | grep -v "^moobfs/$1, $KVER, " | sed -n 's/^moobfs\/[^,]*, \([^,]*\),.*/\1/p'); do
		built_for "$1" "$k"
	done
	[ "$(echo "$st" | grep -vc "^moobfs/$1, ")" -eq 0 ] || fail "dkms status: $st"
	[ "$(dpkg-query -W -f '${Version}' moobfs-dkms)" = "$1" ] || fail "moobfs-dkms is not $1"
	[ "$(dpkg-query -W -f '${Version}' moobfs-tools)" = "$1" ] || fail "moobfs-tools is not $1"
	for p in $FM_PKGS; do
		[ "$(dpkg-query -W -f '${Version}' "$p" 2>/dev/null)" = "$1" ] || fail "$p is not $1"
	done
	# DKMS may compress the module as the kernel's own are (moobfs_layer.ko.xz)
	ko=$(modinfo -k "$KVER" -F filename moobfs_layer)
	case $ko in
	"/lib/modules/$KVER/updates/dkms/moobfs_layer.ko"*) ;;
	*) ls -lR "/lib/modules/$KVER/updates" "/var/lib/dkms/moobfs" >&2; fail "modinfo finds $ko, not the DKMS module" ;;
	esac
	cmp -s "$ko" "/var/lib/dkms/moobfs/$1/$KVER/x86_64/module/$(basename "$ko")" ||
		fail "$ko is not the $1 build"
	[ "$(modinfo -F signer "$ko")" = "$(signer_cn)" ] || fail "$ko is signed by '$(modinfo -F signer "$ko")', not DKMS's key '$(signer_cn)'"
}

# The DKMS build of <version> for <kernel>, installed and signed, besides the one for $KVER.
built_for() {   # built_for <version> <kernel>
	dkms status moobfs | grep -q "^moobfs/$1, $2, x86_64: installed" || fail "dkms status: $(dkms status moobfs)"
	ko=$(modinfo -k "$2" -F filename moobfs_layer) || fail "no moobfs_layer for $2"
	case $ko in
	"/lib/modules/$2/updates/dkms/moobfs_layer.ko"*) ;;
	*) fail "modinfo -k $2 finds $ko, not the DKMS module" ;;
	esac
	cmp -s "$ko" "/var/lib/dkms/moobfs/$1/$2/x86_64/module/$(basename "$ko")" || fail "$ko is not the $1 build"
	[ "$(modinfo -F signer "$ko")" = "$(signer_cn)" ] || fail "$ko is signed by '$(modinfo -F signer "$ko")', not DKMS's key '$(signer_cn)'"
	[ "$(modinfo -F vermagic "$ko" | cut -d ' ' -f 1)" = "$2" ] || fail "$ko was built for $(modinfo -F vermagic "$ko")"
}

# GRUB's saved default set to <kernel>'s entry, whatever the distribution names its menu.
boot_default() {   # boot_default <kernel>
	mkdir -p /etc/default/grub.d
	echo GRUB_DEFAULT=saved >/etc/default/grub.d/99-moobfs-test.cfg
	sed -i 's/^GRUB_DEFAULT=.*/GRUB_DEFAULT=saved/' /etc/default/grub
	update-grub >update-grub.log 2>&1 || { tail -n 20 update-grub.log; fail "update-grub"; }
	sub=$(sed -n "s/^submenu '\([^']*\)'.*/\1/p" /boot/grub/grub.cfg | head -n 1)
	ent=$(sed -n "s/^[[:space:]]*menuentry '\([^']*with Linux $1\)'.*/\1/p" /boot/grub/grub.cfg | head -n 1)
	[ -n "$ent" ] || fail "no GRUB entry for $1"
	grub-set-default "${sub:+$sub>}$ent" || fail "grub-set-default $1"
}

# The cloud images install the distribution's new kernels by themselves (unattended-upgrades): on
# 2026-11-08 the Debian 13 guest booted 6.12.115+deb13.1, which the matrix did not list then, at
# the next reboot (journal 0273). The test chooses its kernels: automatic upgrades off.
no_auto_upgrades() {
	systemctl disable --now unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer \
		>/dev/null 2>&1 || true
}

mount_layer() {   # mount_layer [lower]
	modprobe moobfs_layer
	mount -t moobfs_layer -o "lower=${1:-/srv/moobfs/lower},nolinks" none /srv/memory
}

unmount_layer() {
	umount /srv/memory
	rmmod moobfs_layer
}

# The oracle is what the test wrote: every third note of alice's is a decision.
oracle() {
	i=1
	while [ "$i" -le 60 ]; do
		[ $((i % 3)) -ne 0 ] || echo "note-$i.md"
		i=$((i + 1))
	done | sort
}

verify() {   # verify <label>
	as alice moobfs query /srv/memory/alice kind eq string decision | sort >"query-$1.txt"
	cmp -s query-oracle.txt "query-$1.txt" || fail "$1: alice's query differs from the oracle"
	rc=0
	as bob moobfs query /srv/memory/alice kind eq string decision >/dev/null 2>&1 || rc=$?
	[ "$rc" -eq 77 ] || fail "$1: bob's query on alice's domain exited $rc, not 77"
	if as bob cat /srv/memory/alice/note-3.md 2>/dev/null; then fail "$1: bob read alice's note"; fi
	moobfs-check /srv/memory >"check-$1.json" || fail "$1: moobfs-check exit $?"
	cmp -s check-installed.json "check-$1.json" || fail "$1: moobfs-check report changed"
	mark "VERIFIED: $1; $(wc -l <"query-$1.txt") decisions equal to the oracle, bob refused, moobfs-check unchanged"
}

# What a backup must keep, listed from inside <dir>: every name with its type, owner, group and
# mode; the user, system (POSIX ACLs) and security attributes of every name in getfattr's dump
# form; and the files' contents, compared by the caller with cmp. trusted.* is left out: XFS
# shows root its ACLs a second time as trusted.SGI_ACL_FILE and trusted.SGI_ACL_DEFAULT, which
# ext4 and btrfs do not have (journal 0273).
tree_meta() {   # tree_meta <dir>
	# names sorted: readdir order differs from one filesystem to another
	(cd "$1" && find . -printf '%p %y %U %G %m\n' | sort &&
		find . | sort | while IFS= read -r p; do getfattr -h -d -m '^(user|system|security)\.' -e hex "$p" 2>/dev/null; done)
}

# Stage 2 acceptance step 3 (docs/distribution-strategy.md §8): back up the lower with the
# command of docs/operations.md, restore it onto each lower filesystem, compare, and mount the
# layer on the restored copy.
backup_restore() {
	# access and default ACLs on the way, besides user.moob.*; the entry grants nothing
	setfacl -m u:nobody:--- /srv/moobfs/lower/bob
	setfacl -d -m u:nobody:--- /srv/moobfs/lower/bob
	install -d -m 0700 /srv/backup
	rsync -aHAX --numeric-ids /srv/moobfs/lower/ /srv/backup/lower/ || fail "rsync backup"
	tree_meta /srv/moobfs/lower >meta-source.txt
	grep -q 'user.moob.kind=' meta-source.txt || fail "no user.moob.kind in the source listing"
	grep -q 'system.posix_acl_access=' meta-source.txt || fail "no ACL in the source listing"
	for fs in ext4 xfs btrfs; do
		img=/srv/restore-$fs.img
		truncate -s 1G "$img"
		case $fs in
		ext4) mkfs.ext4 -q -F "$img" ;;
		xfs) mkfs.xfs -q -f "$img" ;;
		btrfs) mkfs.btrfs -q -f "$img" >/dev/null ;;
		esac
		mnt=/srv/restore-$fs
		install -d -m 0700 "$mnt"
		mount -o loop "$img" "$mnt" || fail "mount $fs"
		rsync -aHAX --numeric-ids /srv/backup/lower/ "$mnt/lower/" || fail "rsync restore onto $fs"
		tree_meta "$mnt/lower" >"meta-$fs.txt"
		cmp -s meta-source.txt "meta-$fs.txt" || {
			diff meta-source.txt "meta-$fs.txt" | head -n 20
			fail "$fs: owners, modes, attributes or ACLs differ after restore"
		}
		n=0
		for f in $(cd /srv/moobfs/lower && find . -type f | sort); do
			cmp -s "/srv/moobfs/lower/$f" "$mnt/lower/$f" || fail "$fs: $f differs after restore"
			n=$((n + 1))
		done
		mount_layer "$mnt/lower"
		verify "restored-$fs"
		unmount_layer
		umount "$mnt"
		rm -f "$img"
		mark "BACKUP_RESTORED: $fs; $(wc -l <"meta-$fs.txt") lines of names and attributes and $n files equal to the source"
	done
	setfacl -b /srv/moobfs/lower/bob
	setfacl -k /srv/moobfs/lower/bob
	rm -r /srv/backup
}

phase0() {
	[ "$(uname -r)" = "$KVER" ] || fail "the image booted $(uname -r), not $KVER"
	# GRUB told to boot $KVER whatever else gets installed
	no_auto_upgrades
	boot_default "$KVER"
	# A host on $KVER alone: the image's other kernels go (sid's and Ubuntu's images ship a newer
	# one), so that phase 1's kernel upgrade installs a kernel the host did not have.
	others=$(dpkg-query -W -f '${Package} ${db:Status-Status}\n' 'linux-image-[0-9]*' 2>/dev/null |
		awk -v k="linux-image-$KVER" '$2 == "installed" && $1 != k { print $1 }')
	if [ -n "$others" ]; then
		# shellcheck disable=SC2086   # one package name per word
		apt-get purge -y -q $others >purge-kernels.log 2>&1 || { tail -n 30 purge-kernels.log; fail "purge $others"; }
		apt-get autoremove --purge -y -q >>purge-kernels.log 2>&1 || { tail -n 30 purge-kernels.log; fail "autoremove"; }
		mark "OTHER_KERNELS_REMOVED: $(echo "$others" | tr "\n" " ")"
	fi
	# Debian's mirrors dropped 6.12.113 and 6.12.115 on 2026-12-22; trixie-security's snapshot of
	# 2026-12-15 has both, for these headers and for phase 1's upgrade to $KVER2 (journal 0366)
	if [ "$DISTRO" = debian13 ]; then
		echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261215T000000Z/ trixie-security main' >/etc/apt/sources.list.d/moob-snapshot.list
	fi
	apt-get update -q >/dev/null
	apt-get install -y -q mokutil openssl attr acl rsync xfsprogs btrfs-progs "linux-headers-$KVER" >/dev/null
	secure_boot
	tar -xf debs.tar
	# section "Packages": apt resolves dkms and the compiler
	# shellcheck disable=SC2046   # fm_debs prints one file name per word
	apt-get install -y -q ./debs/v1/moobfs-dkms_${V1}_all.deb ./debs/v1/moobfs-tools_${V1}_amd64.deb \
		$(fm_debs v1 "$V1") \
		>install-v1.log 2>&1 || { tail -n 30 install-v1.log; fail "apt-get install $V1"; }
	installed "$V1"
	mark "INSTALLED: moobfs-dkms, moobfs-tools and $FM_PKGS $V1; dkms built and signed $(modinfo -k "$KVER" -F filename moobfs_layer)"
	rc=0
	dkms build "moobfs/$V1" -k 6.12.999+deb13-amd64 >unlisted.log 2>&1 || rc=$?
	[ "$rc" -eq 77 ] || fail "dkms build for an unlisted kernel exited $rc, not 77"
	grep -q BUILD_EXCLUSIVE unlisted.log || fail "unlisted kernel: unexpected message"
	mark "UNLISTED_KERNEL_REFUSED: dkms exit 77 for 6.12.999+deb13-amd64"
	mokutil --test-key "$(mok_cert)" 2>&1 | grep -q 'is not enrolled' || fail "the DKMS key is already enrolled"
	if modprobe moobfs_layer 2>modprobe.err; then fail "the module loaded with its key not enrolled"; fi
	grep -q 'Key was rejected by service' modprobe.err || fail "refusal: $(cat modprobe.err)"
	mark "NOT_ENROLLED_REFUSED: $(cat modprobe.err)"
	# what `mokutil --import` would be given; the host enrols it while the guest is off
	install -m 0644 "$(mok_cert)" /home/tester/mok.der
	mark "PHASE_DONE: 0"
}

# ADR-0058, amendment of 2026-12-19: the library and the file-manager integrations from their
# packages. A smoke test; the full one is make fm-vm-test. apt installs the Recommends (the
# bindings and kdialog) as for a user, so each must exist in the distribution. The extension
# loads under the distribution's real Nautilus 4.0 typelib with a stub file object, as
# vm/fm-test/checks.py does.
fm_smoke() {
	for f in /usr/lib/python3/dist-packages/moobfs/desktop.py /usr/bin/moobfs-fm \
		/usr/share/nautilus-python/extensions/moobfs_extension.py \
		/usr/share/nemo-python/extensions/moobfs_extension.py /usr/share/moobfs/thunar/uca-moobfs.xml; do
		[ -f "$f" ] || fail "$f not installed"
	done
	# KF6 runs a service menu only when its file is executable
	for f in moobfs-attributes moobfs-find; do
		[ -x "/usr/share/kio/servicemenus/$f.desktop" ] || fail "service menu $f is not executable"
	done
	# dh_python3 rewrites the shebang to "#! /usr/bin/python3"
	[ "$(head -n 1 /usr/bin/moobfs-fm | tr -d ' ')" = '#!/usr/bin/python3' ] ||
		fail "moobfs-fm: $(head -n 1 /usr/bin/moobfs-fm)"
	v=$(as alice python3 -c 'import importlib.metadata as m, moobfs.desktop as d; print(m.version("moobfs"), d.__file__)') ||
		fail "import moobfs.desktop"
	[ "$v" = "0.1.0 /usr/lib/python3/dist-packages/moobfs/desktop.py" ] || fail "python3-moobfs: $v"
	out=$(as alice moobfs-fm --ui text show /srv/memory/alice/note-3.md 2>&1) || fail "moobfs-fm show: $out"
	echo "$out" | grep -q 'kind (string) = decision' || fail "moobfs-fm show: $out"
	out=$(as alice moobfs-fm --ui text find /srv/memory/alice 'kind = decision' 2>&1 </dev/null) ||
		fail "moobfs-fm find: $out"
	{ echo "$out" | grep -q '20 files match' && echo "$out" | grep -q 'answered by the kernel'; } ||
		fail "moobfs-fm find: $out"
	rc=0
	out=$(as bob moobfs-fm --ui text find /srv/memory/alice 'kind = decision' 2>&1 </dev/null) || rc=$?
	{ [ "$rc" -eq 1 ] && echo "$out" | grep -q 'Permission denied'; } || fail "bob's find exited $rc: $out"
	# apt installed each package's Recommends, as it does for a user
	for p in python3-nautilus nemo-python kdialog; do
		[ "$(dpkg-query -W -f '${db:Status-Status}' "$p" 2>/dev/null)" = installed ] ||
			fail "$p, recommended, was not installed"
	done
	# in /srv, not the tester's home (0700): alice runs it
	cat >/srv/ext-probe.py <<'PROBE'
import importlib.util, json, os, sys, types
import gi
gi.require_version("Nautilus", "4.0")
from gi.repository import Nautilus  # noqa: F401
spec = importlib.util.spec_from_file_location(
    "moobfs_extension", "/usr/share/nautilus-python/extensions/moobfs_extension.py")
ext = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ext)
class F:
    def __init__(s, p): s.p, s.a = p, {}
    def get_uri_scheme(s): return "file"
    def get_location(s): return types.SimpleNamespace(get_path=lambda: s.p)
    def add_string_attribute(s, k, v): s.a[k] = v
f = F(sys.argv[1])
ext.MoobfsColumns().update_file_info(f)
items = ext.MoobfsMenu().get_background_items(F(os.path.dirname(sys.argv[1])))
print(json.dumps({"host": ext.HOST, "library": ext.desktop.__file__, "values": f.a,
                  "background": [i.props.label for it in items for i in it.props.menu.get_items()]}))
PROBE
	chmod 0644 /srv/ext-probe.py
	out=$(as alice python3 /srv/ext-probe.py /srv/memory/alice/note-3.md 2>&1) || fail "extension probe: $out"
	echo "$out" | grep -q '"host": "Nautilus"' && echo "$out" | grep -q '"library": "/usr/lib/python3/dist-packages/moobfs/desktop.py"' &&
		echo "$out" | grep -q '"moobfs_summary": "kind=decision"' && echo "$out" | grep -q 'Find files here' ||
		fail "extension probe: $out"
	mark "FM_PACKAGES: $FM_PKGS $(dpkg-query -W -f '${Version}' moobfs-file-manager); moobfs-fm showed and found alice's decisions through the kernel, refused bob; the extension loaded under Nautilus $(dpkg-query -W -f '${Version}' python3-nautilus) with the packaged library"
}

phase1() {
	[ "$(uname -r)" = "$KVER" ] || fail "booted $(uname -r), not $KVER"
	secure_boot
	mokutil --test-key "$(mok_cert)" 2>&1 | grep -q 'is already enrolled' || fail "the DKMS key is not enrolled"
	mark "ENROLLED: $(mokutil --test-key "$(mok_cert)" 2>&1)"
	# an unsigned build of the same sources is refused under lockdown
	rm -rf unsigned && cp -R "/usr/src/moobfs-$V1" unsigned
	make -C "/lib/modules/$KVER/build" M="$PWD/unsigned/layer" modules >unsigned.log 2>&1 ||
		{ tail -n 20 unsigned.log; fail "unsigned build"; }
	[ -z "$(modinfo -F signer unsigned/layer/moobfs_layer.ko)" ] || fail "the hand build is signed"
	if insmod unsigned/layer/moobfs_layer.ko 2>insmod.err; then fail "an unsigned module loaded"; fi
	grep -q 'Key was rejected by service' insmod.err || fail "unsigned refusal: $(cat insmod.err)"
	mark "UNSIGNED_REFUSED: $(cat insmod.err)"
	installed "$V1"
	install -d -m 0700 /srv/moobfs
	install -d -m 0755 /srv/moobfs/lower /srv/memory
	mount_layer
	mark "SIGNED_LOADED: $(grep '^moobfs_layer ' /proc/modules | cut -d ' ' -f 1,6)"
	useradd -m alice
	useradd -m bob
	install -d -o alice -g alice -m 0700 /srv/memory/alice
	install -d -o bob -g bob -m 0700 /srv/memory/bob
	i=1
	while [ "$i" -le 60 ]; do
		kind=note
		[ $((i % 3)) -ne 0 ] || kind=decision
		as alice sh -c "echo 'note $i' >/srv/memory/alice/note-$i.md"
		as alice moobfs-attr set "/srv/memory/alice/note-$i.md" kind string "$kind"
		as bob sh -c "echo 'bob $i' >/srv/memory/bob/b-$i.md"
		as bob moobfs-attr set "/srv/memory/bob/b-$i.md" kind string decision
		i=$((i + 1))
	done
	oracle >query-oracle.txt
	moobfs-check /srv/memory >check-installed.json || fail "moobfs-check exit $?"
	verify installed
	fm_smoke
	# upgrade: the guide unmounts and unloads first, so the new build is the one loaded
	unmount_layer
	# shellcheck disable=SC2046   # fm_debs prints one file name per word
	apt-get install -y -q ./debs/v2/moobfs-dkms_${V2}_all.deb ./debs/v2/moobfs-tools_${V2}_amd64.deb \
		$(fm_debs v2 "$V2") \
		>install-v2.log 2>&1 || { tail -n 30 install-v2.log; fail "upgrade to $V2"; }
	installed "$V2"
	mount_layer
	verify upgraded
	unmount_layer
	# shellcheck disable=SC2046   # fm_debs prints one file name per word
	apt-get install -y -q --allow-downgrades ./debs/v1/moobfs-dkms_${V1}_all.deb \
		./debs/v1/moobfs-tools_${V1}_amd64.deb $(fm_debs v1 "$V1") \
		 >rollback.log 2>&1 || { tail -n 30 rollback.log; fail "roll back to $V1"; }
	installed "$V1"
	mount_layer
	verify "rolled-back"
	unmount_layer
	backup_restore
	# shellcheck disable=SC2086   # one package name per word
	apt-get purge -y -q moobfs-dkms moobfs-tools $FM_PKGS >purge.log 2>&1 ||
		{ tail -n 30 purge.log; fail "purge"; }
	if modinfo -k "$KVER" moobfs_layer >/dev/null 2>&1; then fail "module still installed after purge"; fi
	[ -z "$(dkms status moobfs)" ] || fail "dkms still lists moobfs"
	[ ! -e /usr/bin/moobfs ] || fail "tools still installed"
	for f in /usr/bin/moobfs-fm /usr/lib/python3/dist-packages/moobfs \
		/usr/share/nautilus-python/extensions/moobfs_extension.py /usr/share/kio/servicemenus/moobfs-find.desktop; do
		[ ! -e "$f" ] || fail "$f still installed after purge"
	done
	getfattr -n user.moob.kind /srv/moobfs/lower/alice/note-3.md | grep -q '^user.moob.kind=' ||
		fail "attribute not on the lower"
	grep -q 'note 3' /srv/moobfs/lower/alice/note-3.md || fail "content not on the lower"
	mark "PURGED: module and tools removed; content and user.moob.kind readable on the lower"
	# a copy from `make install` must be removed before the package goes in
	mkdir -p "/lib/modules/$KVER/updates/moobfs"
	: >"/lib/modules/$KVER/updates/moobfs/moobfs_layer.ko"
	if apt-get install -y -q "./debs/v1/moobfs-dkms_${V1}_all.deb" >conflict.log 2>&1; then
		fail "moobfs-dkms installed next to a make install copy"
	fi
	grep -q 'was installed by make install' conflict.log || fail "conflict: unexpected message"
	rm -r "/lib/modules/$KVER/updates/moobfs"
	mark "MAKE_INSTALL_COPY_REFUSED"
	kernel_upgrade
	mark "PHASE_DONE: 1"
}

# docs/operations.md, "Kernel upgrades": the package installed and the layer's data in place, a
# kernel upgrade is an ordinary apt upgrade; DKMS's kernel hook builds and signs the module for
# a listed kernel, and skips any other without failing the upgrade.
kernel_upgrade() {
	# shellcheck disable=SC2046   # fm_debs prints one file name per word
	apt-get install -y -q ./debs/v1/moobfs-dkms_${V1}_all.deb ./debs/v1/moobfs-tools_${V1}_amd64.deb \
		$(fm_debs v1 "$V1") \
		>reinstall.log 2>&1 || { tail -n 30 reinstall.log; fail "install $V1 again"; }
	installed "$V1"
	mount_layer
	verify reinstalled
	unmount_layer
	# If the archive's newest headers are $KVER2's, the install above already built for it; remove
	# that build, so that only DKMS's kernel hook can make the one checked below (journal 0325).
	prebuilt=no
	if dkms status moobfs | grep -q "^moobfs/$V1, $KVER2, "; then
		prebuilt=yes
		dkms remove "moobfs/$V1" -k "$KVER2" >prebuilt-remove.log 2>&1 ||
			{ tail -n 30 prebuilt-remove.log; fail "dkms remove the build for $KVER2 made at install"; }
		if dkms status moobfs | grep -q "^moobfs/$V1, $KVER2, "; then fail "the build for $KVER2 is still listed"; fi
	fi
	apt-get install -y -q "linux-image-$KVER2=$KPKG2" "linux-headers-$KVER2=$KPKG2" \
		>kernel-upgrade.log 2>&1 || { tail -n 30 kernel-upgrade.log; fail "apt-get install kernel $KVER2"; }
	built_for "$V1" "$KVER2"
	mark "KERNEL_UPGRADE_BUILT: $KVER2 installed by apt; dkms built and signed $(modinfo -k "$KVER2" -F filename moobfs_layer) (an earlier build for it, made at install from its headers, removed first: $prebuilt)"
	# Debian's newest kernel at the time of the run: listed or not, the upgrade must succeed
	# shellcheck disable=SC2086   # $NEWEST is two package names
	apt-get install -y -q $NEWEST >kernel-newest.log 2>&1 ||
		{ tail -n 30 kernel-newest.log; fail "apt-get install $NEWEST"; }
	newest=$(find /lib/modules -mindepth 1 -maxdepth 1 -type d -printf "%f\n" | sort -V | tail -n 1)
	[ -f "/boot/vmlinuz-$newest" ] || fail "the newest kernel, $newest, has no /boot/vmlinuz"
	listed=$(sed -n 's/^BUILD_EXCLUSIVE_KERNEL="\(.*\)"$/\1/p' "/usr/src/moobfs-$V1/dkms.conf")
	[ -n "$listed" ] || fail "no BUILD_EXCLUSIVE_KERNEL in dkms.conf"
	if echo "$newest" | grep -Eq "$listed"; then
		built_for "$V1" "$newest"
		mark "KERNEL_NEWEST_LISTED: $newest; dkms built and signed it too, nothing unlisted to skip on this run"
	else
		if dkms status moobfs | grep -q ", $newest, "; then fail "dkms built for the unlisted $newest"; fi
		if modinfo -k "$newest" moobfs_layer >/dev/null 2>&1; then fail "moobfs_layer installed for the unlisted $newest"; fi
		mark "KERNEL_UNLISTED_SKIPPED: $newest installed by apt, exit 0; no module built for it"
	fi
	boot_default "$KVER2"
}

# The listed kernel the test starts from, on an image that ships another (sid's 7.3 packages
# come from snapshot.debian.org at the times vm/Dockerfile uses).
phasep() {
	no_auto_upgrades
	if [ "$DISTRO" = sid ]; then
		for t in 20261110T000000Z 20261112T000000Z; do
			echo "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/$t/ sid main"
		done >/etc/apt/sources.list.d/moob-snapshot.list
	fi
	apt-get update -q >/dev/null
	apt-get install -y -q "linux-image-$KVER=$KPKG" "linux-headers-$KVER=$KPKG" >kernel-start.log 2>&1 ||
		{ tail -n 30 kernel-start.log; fail "apt-get install kernel $KVER"; }
	boot_default "$KVER"
	mark "KERNEL_START: $KVER installed; the image shipped $(uname -r)"
	mark "PHASE_DONE: p"
}

phase2() {
	[ "$(uname -r)" = "$KVER2" ] || fail "booted $(uname -r), not $KVER2"
	secure_boot
	built_for "$V1" "$KVER2"
	installed_v=$(dpkg-query -W -f '${Version}' moobfs-dkms)
	[ "$installed_v" = "$V1" ] || fail "moobfs-dkms is $installed_v, not $V1"
	mount_layer
	mark "SIGNED_LOADED: $(uname -r); $(grep '^moobfs_layer ' /proc/modules | cut -d ' ' -f 1,6)"
	verify kernel-upgraded
	unmount_layer
	mark "KERNEL_UPGRADED: $KVER to $KVER2 by apt; the module DKMS built loaded under Secure Boot, data equal to the oracle"
	mark "PHASE_DONE: 2"
}

case ${1:-} in
0) phase0 ;;
1) phase1 ;;
2) phase2 ;;
p) phasep ;;
*) fail "usage: guest.sh 0|1|2|p" ;;
esac
