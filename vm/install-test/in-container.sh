#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs inside the moobfs-install-test container (vm/install-test/run.sh). Boots a generic cloud
# image under QEMU (Debian 13; for the package test also Debian sid or Ubuntu 26.04) with a throwaway overlay, configures it through cloud-init
# NoCloud over HTTP, and drives a guest script over SSH, rebooting between its phases.
#   MOOB_TEST=install (default)  vm/install-test/guest.sh, phases 0 1 2 (roadmap C2)
#   MOOB_TEST=container          vm/container-test/guest.sh, phases 0 1 (roadmap C3)
#   MOOB_TEST=package            vm/package-test/guest.sh, phases 0 1 2 (roadmap C6, ADR-0028):
#     builds the .deb packages first, boots with UEFI Secure Boot, between phases 0 and 1
#     powers the guest off and enrols the guest's DKMS key in the firmware's MokList, and
#     reboots into the upgraded kernel for phase 2 (journal 0325)
#   MOOB_TEST=apt                vm/apt-test/guest.sh, phase 0 (ADR-0041): two versions of the
#     packages in a local apt repository signed with throwaway keys, served to the guest over
#     HTTP; install, upgrade and roll back with apt, and three copies apt must refuse
#   MOOB_TEST=apt-live           vm/apt-test/live.sh, phase 0 (ADR-0041, journal 0303): the published
#     repository with the project's key, as docs/operations.md says; the module built and mounted
#   MOOB_TEST=bench              vm/bench-test/guest.sh, phase 0 (journal 0238): bench/ondemand.sh
#     on a lower of MOOB_BENCH_FS (ext4, btrfs or xfs, default ext4) made on a second virtual
#     disk; KVM is required (emulated timings mean nothing) and the results are copied out to
#     build/bench-test/results/
#   MOOB_TEST=workspace          vm/workspace-test/guest.sh, phase 0 (ADR-0035, journal 0273):
#     make install, then moobfs mount, workspace create, grant, revoke and list, and status
#   MOOB_TEST=fm                 vm/fm-test/guest.sh, phase 0 (ADR-0058, journal 0357): the
#     file-manager integrations with Nautilus, Nemo and Dolphin against a mounted layer; the
#     screenshots are copied out to build/fm-test/screens/
#   MOOB_TEST=rpm                vm/rpm-test/guest.sh, phases p 0 1 2 (ADR-0056, journal 0355): the
#     RPM packages run.sh built (build/rpm-test/rpms) on Fedora 45 or openSUSE Tumbleweed
#     (MOOB_DISTRO=fedora45|tumbleweed) under Secure Boot and SELinux enforcing; the MOK is enrolled
#     between phases 0 and 1 as for the package test, and phase 2 runs on the upgraded kernel
#     (journal 0360)
#   MOOB_TEST=rpm-live           vm/rpm-test/guest.sh with MOOB_RPM_SOURCE=channel, phases p 0 1
#     (journal 0368): the packages from the published channel, COPR on Fedora 45 or OBS on
#     Tumbleweed, with the key fingerprint run.sh checked (build/rpm-live-test/key-fpr) and the
#     optional expected digests of moobfs-dkms; Secure Boot, MOK and SELinux as for rpm, without
#     the kernel upgrade
# MOOB_VM_CPUS and MOOB_VM_MEM (MiB) size the guest, 4 and 4096 by default, for a host shared with
# other runs; MOOB_SMP and MOOB_MEM are the same knobs under their earlier names (journal 0357).
# With /dev/kvm writable the guest runs under KVM, otherwise under TCG emulation. MOOB_WORK is the
# repository root (default /work, the container's bind mount; run.sh sets it for MOOB_HOST_QEMU=1).
set -eu
cd "${MOOB_WORK:-/work}"
if [ -w /dev/kvm ]; then
	ACCEL="-accel kvm -cpu host" ACCEL_NAME=KVM
else
	ACCEL="-accel tcg,thread=multi -cpu max" ACCEL_NAME="TCG emulation"
fi
case ${MOOB_TEST:-install} in
install) OUT=build/install-test GUEST=vm/install-test/guest.sh PHASES="0 1 2" NAME=INSTALL ;;
container) OUT=build/container-test GUEST=vm/container-test/guest.sh PHASES="0 1" NAME=CONTAINER ;;
package) OUT=build/package-test GUEST=vm/package-test/guest.sh PHASES="0 1 2" NAME=PACKAGE ;;
apt) OUT=build/apt-test GUEST=vm/apt-test/guest.sh PHASES=0 NAME=APT ;;
apt-live) OUT=build/apt-live-test GUEST=vm/apt-test/live.sh PHASES=0 NAME=APTLIVE ;;
bench) OUT=build/bench-test GUEST=vm/bench-test/guest.sh PHASES=0 NAME=BENCH ;;
workspace) OUT=build/workspace-test GUEST=vm/workspace-test/guest.sh PHASES=0 NAME=WORKSPACE ;;
fm) OUT=build/fm-test GUEST=vm/fm-test/guest.sh PHASES=0 NAME=FM ;;
rpm) OUT=build/rpm-test GUEST=vm/rpm-test/guest.sh PHASES="0 1 2" NAME=RPM ;;
rpm-live) OUT=build/rpm-live-test GUEST=vm/rpm-test/guest.sh PHASES="0 1" NAME=RPMLIVE ;;
*) echo "unknown MOOB_TEST ${MOOB_TEST}" >&2; exit 64 ;;
esac
CACHE=build/install-test	# the base image is shared by both tests
mkdir -p "$OUT" "$CACHE"
# MOOB_DISTRO picks the guest's cloud image (journal 0325, item 6 of journal 0323); only the
# package test runs on the others. Their kernel is not the image's: phase p installs the listed
# one and the host reboots into it before phase 0.
DISTRO=${MOOB_DISTRO:-debian13}
case $DISTRO in
debian13)
	DISTRO_NAME="Debian 13"
	IMG_DATE=20261021-2638
	IMG=debian-13-generic-amd64-$IMG_DATE.qcow2
	URL=https://cloud.debian.org/images/cloud/trixie/$IMG_DATE/$IMG
	# SHA-512 from that directory's SHA512SUMS, read on 2026-10-25
	SUM=70ef6adc1c16155f8d575731b37d0f976d1c60b6144ac3f57914a3f4b30b202b69584d5d143aa39da0f0fe81df9e5b698909c0d94c7d91c6f6c4bb6581ead5f0
	SUMCMD=sha512sum
	;;
sid)
	# Debian 14's row: sid, whose 7.3.3 and 7.3.4 the matrix lists; a daily image, removed from
	# cloud.debian.org after some days, so the cache keeps it. SHA512SUMS read on 2026-12-12.
	DISTRO_NAME="Debian sid (Debian 14's row)"
	IMG=debian-sid-generic-amd64-daily-20261212-2690.qcow2
	URL=https://cloud.debian.org/images/cloud/sid/daily/20261212-2690/$IMG
	SUM=207d67d54bd2a1fff6c59e2b64fe90e608b0ed9e6fb9ebc899146582e068a88fc9abca6f188d93992e7e55e2f6deb6ca46b24424c048245f33f8a37c4cb2e8e1
	SUMCMD=sha512sum
	;;
ubuntu2604)
	DISTRO_NAME="Ubuntu 26.04"
	IMG=ubuntu-26.04-server-cloudimg-amd64-release-20261129.img
	URL=https://cloud-images.ubuntu.com/releases/26.04/release-20261129/ubuntu-26.04-server-cloudimg-amd64.img
	# SHA-256 from that directory's SHA256SUMS, read on 2026-12-12
	SUM=28e6cfe70a195c262710462f8047639f7948b48adcb4a3f1417fe1a53850ab6d
	SUMCMD=sha256sum
	;;
fedora45)
	# ADR-0056: the image ships 7.2.11-300.fc45, which layer/moobl_compat.h refuses; phase p
	# installs a 7.3 build pinned from Koji (journal 0367). SHA-256 from that directory's CHECKSUM,
	# read on 2026-12-18; once Fedora 45 reaches its end of life the release moves to
	# archives.fedoraproject.org/pub/archive/fedora/linux/releases/45/
	DISTRO_NAME="Fedora 45"
	IMG=Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2
	URL=https://dl.fedoraproject.org/pub/fedora/linux/releases/45/Cloud/x86_64/images/$IMG
	SUM=50bdc5e70f6a24f540932d15411c1c6ae9fcfa40fb990d876d83c5cc823b2ad0
	SUMCMD=sha256sum
	;;
tumbleweed)
	# a dated snapshot of the rolling image, removed from the mirrors when the next one ships, so
	# the cache keeps it; download.opensuse.org/history/ keeps repositories, not images (journal
	# 0367): a host without it in its cache cannot run this case. Snapshot20261221 carries
	# kernel-default 7.3.9-1.1, the start kernel of the upgrade to 7.3.10 (journal 0383); SHA-256
	# from its .sha256 file, read on 2026-12-23, gone from the mirrors by 2026-12-28
	DISTRO_NAME="openSUSE Tumbleweed"
	IMG=openSUSE-Tumbleweed-Minimal-VM.x86_64-1.0.0-Cloud-Snapshot20261221.qcow2
	URL=https://download.opensuse.org/tumbleweed/appliances/$IMG
	SUM=79fcb851cb84e67f644559b48cede7806fa35de3ca29bda75f800080d3a51d5c
	SUMCMD=sha256sum
	;;
*) echo "unknown MOOB_DISTRO $DISTRO" >&2; exit 64 ;;
esac
case $DISTRO in
fedora45 | tumbleweed)
	[ "$NAME" = RPM ] || [ "$NAME" = RPMLIVE ] || { echo "MOOB_DISTRO=$DISTRO: only MOOB_TEST=rpm or rpm-live" >&2; exit 64; }
	PHASES="p $PHASES"
	;;
*)
	[ "$NAME" != RPM ] || { echo "MOOB_TEST=rpm: MOOB_DISTRO=fedora45 or tumbleweed" >&2; exit 64; }
	[ "$NAME" != RPMLIVE ] || { echo "MOOB_TEST=rpm-live: MOOB_DISTRO=fedora45 or tumbleweed" >&2; exit 64; }
	if [ "$DISTRO" != debian13 ]; then
		[ "$NAME" = PACKAGE ] || { echo "MOOB_DISTRO=$DISTRO: only MOOB_TEST=package" >&2; exit 64; }
		PHASES="p $PHASES"
	fi
	;;
esac
LOG=$OUT/log.txt
: >"$LOG"
log() { echo "$*" | tee -a "$LOG"; }
GUEST_ENV="MOOB_DISTRO=$DISTRO"
DISKS=
if [ "$NAME" = BENCH ]; then
	BENCH_FS=${MOOB_BENCH_FS:-ext4}
	case $BENCH_FS in ext4 | btrfs | xfs) ;; *) log "MOOBFS_BENCH_FAIL: MOOB_BENCH_FS=$BENCH_FS, not ext4, btrfs or xfs"; exit 64 ;; esac
	[ "$ACCEL_NAME" = KVM ] || { log "MOOBFS_BENCH_FAIL: no writable /dev/kvm; timings under emulation mean nothing"; exit 1; }
	GUEST_ENV="MOOB_BENCH_FS=$BENCH_FS MOOB_COMMIT=${MOOB_COMMIT:-unknown}"
	# The lower gets a disk of its own, a sparse raw file; the guest's flushes are ignored (W1
	# fsyncs 120 000 times and the disk is thrown away). By default the host's page cache stays
	# in front of it (cache=unsafe), so a cold cache in the guest is warm on the host: with
	# O_DIRECT (MOOB_BENCH_CACHE=direct) the cold first QUERY2 of ns3 exceeded the ten-second
	# build deadline of ADR-0019 on the test host and was refused with ETIMEDOUT (journal 0238).
	rm -rf "$OUT/lower.img" "$OUT/results" "$OUT/results.tar"
	truncate -s 8G "$OUT/lower.img"
	case ${MOOB_BENCH_CACHE:-host} in
	host) LOWER_CACHE=cache=unsafe ;;
	direct) LOWER_CACHE=cache.direct=on,cache.no-flush=on ;;
	*) log "MOOBFS_BENCH_FAIL: MOOB_BENCH_CACHE=$MOOB_BENCH_CACHE, not host or direct"; exit 64 ;;
	esac
	GUEST_ENV="$GUEST_ENV MOOB_BENCH_CACHE=${MOOB_BENCH_CACHE:-host}"
	DISKS="-drive file=$OUT/lower.img,if=virtio,format=raw,$LOWER_CACHE"
fi

if [ ! -f "$CACHE/$IMG" ]; then
	curl -fsSL -o "$CACHE/$IMG.part" "$URL" || { log "MOOBFS_${NAME}_FAIL: $IMG is not in $CACHE and $URL cannot be downloaded"; exit 1; }
	mv "$CACHE/$IMG.part" "$CACHE/$IMG"
fi
echo "$SUM  $CACHE/$IMG" | $SUMCMD -c - >/dev/null || { log "MOOBFS_${NAME}_FAIL: image checksum"; exit 1; }

# A fresh overlay every run: the base image is never written.
rm -f "$OUT/disk.qcow2" "$OUT"/console-*.log
UEFI=
if [ "$NAME" = RPM ]; then
	# run.sh built the packages on the host (Docker; scripts/build-rpms.sh); the guest gets them and
	# the SELinux rule of journal 0104
	ls "$OUT/rpms/$DISTRO"/moobfs-dkms-*.noarch.rpm >/dev/null 2>&1 || { log "MOOBFS_RPM_FAIL: no packages in $OUT/rpms/$DISTRO"; exit 1; }
	rm -rf "$OUT/stage"
	mkdir -p "$OUT/stage/rpms"
	cp "$OUT/rpms/$DISTRO"/moobfs-dkms-*.rpm "$OUT/rpms/$DISTRO"/moobfs-tools-*.rpm "$OUT/stage/rpms/"
	cp vm/selinux/moobfs_layer.cil "$OUT/stage/"
	tar -C "$OUT/stage" -cf "$OUT/rpms.tar" rpms moobfs_layer.cil
fi
if [ "$NAME" = RPMLIVE ]; then
	# The packages come from the channel; the guest gets the rule of journal 0104 and, when run.sh
	# copied one, the expected file digests of moobfs-dkms. run.sh checked the fingerprint.
	FPR=$(cat "$OUT/key-fpr" 2>/dev/null || true)
	echo "$FPR" | grep -Eqx '[0-9A-F]{40}' || { log "MOOBFS_RPMLIVE_FAIL: no key fingerprint in $OUT/key-fpr (run through make rpm-live-test)"; exit 1; }
	GUEST_ENV="$GUEST_ENV MOOB_RPM_SOURCE=channel MOOB_RPM_KEY_FPR=$FPR"
	rm -rf "$OUT/stage"
	mkdir -p "$OUT/stage"
	cp vm/selinux/moobfs_layer.cil "$OUT/stage/"
	set -- moobfs_layer.cil
	if [ -f "$OUT/expected-digests.txt" ]; then
		cp "$OUT/expected-digests.txt" "$OUT/stage/"
		set -- "$@" expected-digests.txt
	fi
	tar -C "$OUT/stage" -cf "$OUT/rpms.tar" "$@"
fi
if [ "$NAME" = PACKAGE ] || [ "$NAME" = RPM ] || [ "$NAME" = RPMLIVE ]; then
	# Secure Boot: the firmware's own code with the Microsoft keys enrolled, which accept the
	# image's signed shim; a fresh copy of the variable store every run.
	cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$OUT/vars.fd"
	UEFI="-machine q35,smm=on -global driver=cfi.pflash01,property=secure,value=on
		-drive if=pflash,format=raw,unit=0,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd
		-drive if=pflash,format=raw,unit=1,file=$OUT/vars.fd"
fi
if [ "$NAME" = PACKAGE ]; then
	# Two versions of each package, so the guest can upgrade and roll back. Built from a copy
	# of the tree; a fresh directory every run.
	rm -rf "$OUT/debs"
	sh scripts/build-debs.sh 0.5.0~c6test1 "$OUT/debs/v1" >>"$LOG"
	sh scripts/build-debs.sh 0.5.0~c6test2 "$OUT/debs/v2" >>"$LOG"
	tar -C "$OUT" -cf "$OUT/debs.tar" debs
fi
APID=	# the apt repository server of MOOB_TEST=apt
if [ "$NAME" = APT ]; then
	# Two versions, one index each way the guest needs, two throwaway keys (A trusted, B not).
	rm -rf "$OUT/debs" "$OUT/www" "$OUT/gnupg"
	sh scripts/build-debs.sh 0.5.0~apttest1 "$OUT/debs/v1" >>"$LOG"
	sh scripts/build-debs.sh 0.5.0~apttest2 "$OUT/debs/v2" >>"$LOG"
	mkdir -p "$OUT/gnupg" "$OUT/www"
	chmod 700 "$OUT/gnupg"
	export GNUPGHOME="$OUT/gnupg"
	for k in A B; do
		gpg --batch --quiet --passphrase '' --quick-gen-key "MoobFS apt-test throwaway $k" ed25519 sign 1d
	done
	fpr() { gpg --list-keys --with-colons "MoobFS apt-test throwaway $1" | awk -F: '/^fpr/ { print $10; exit }'; }
	gpg --export "$(fpr A)" >"$OUT/www/key-a.pgp"
	sha256sum "$OUT"/debs/v1/*.deb "$OUT"/debs/v2/*.deb | sed 's|  .*/| |' >"$OUT/expected"
	SOURCE_DATE_EPOCH=$(date +%s) sh scripts/apt-index.sh "$OUT/debs/v1" "$OUT/www/good1" >>"$LOG"
	cp "$OUT"/debs/v2/*.deb "$OUT/debs/v1/"
	SOURCE_DATE_EPOCH=$(date +%s) sh scripts/apt-index.sh "$OUT/debs/v1" "$OUT/www/good2" >>"$LOG"
	cp -R "$OUT/www/good2" "$OUT/www/otherkey"
	cp -R "$OUT/www/good2" "$OUT/www/tampered"
	for r in good1 good2 tampered; do
		sh scripts/apt-sign.sh "$OUT/www/$r/dists/experimental" "$(fpr A)" "$OUT/expected" >>"$LOG"
	done
	sh scripts/apt-sign.sh "$OUT/www/otherkey/dists/experimental" "$(fpr B)" "$OUT/expected" >>"$LOG"
	# one byte of moobfs-tools V2 changed after signing, same size
	t=$(ls "$OUT"/www/tampered/pool/main/m/moobfs/moobfs-tools_0.5.0~apttest2_*.deb)
	python3 -c 'import sys; p=sys.argv[1]; b=bytearray(open(p,"rb").read()); b[-1]^=1; open(p,"wb").write(b)' "$t"
	log "APT_REPOS: good1 good2 otherkey tampered; key A $(fpr A), key B $(fpr B)"
	python3 -m http.server 8001 --bind 127.0.0.1 --directory "$OUT/www" >/dev/null 2>&1 &
	APID=$!
fi
qemu-img create -q -f qcow2 -F qcow2 -b "$(pwd)/$CACHE/$IMG" "$OUT/disk.qcow2" 16G

# The key stays in the container: a bind mount from macOS may not keep mode 0600.
SEED=$(mktemp -d)
KEY=$SEED/key
ssh-keygen -q -t ed25519 -N '' -f "$KEY"
QPID=
HPID=
cleanup() {
	[ -z "$QPID" ] || kill "$QPID" 2>/dev/null || true
	[ -z "$APID" ] || kill "$APID" 2>/dev/null || true
	[ -z "$HPID" ] || kill "$HPID" 2>/dev/null || true
	rm -rf "$SEED"
	[ "$NAME" != BENCH ] || rm -f "$OUT/lower.img"
}
trap cleanup EXIT
printf 'instance-id: moobfs-install-test\nlocal-hostname: moobfs-test\n' >"$SEED/meta-data"
cat >"$SEED/user-data" <<EOF
#cloud-config
users:
  - name: tester
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    ssh_authorized_keys:
      - $(cat "$KEY.pub")
package_update: false
package_upgrade: false
EOF
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$SEED" >/dev/null 2>&1 &
HPID=$!

boot() {
	# shellcheck disable=SC2086   # $ACCEL, $UEFI and $DISKS hold several options or none
	qemu-system-x86_64 $ACCEL $UEFI -smp "${MOOB_VM_CPUS:-${MOOB_SMP:-4}}" -m "${MOOB_VM_MEM:-${MOOB_MEM:-4096}}" \
		-drive file="$OUT/disk.qcow2",if=virtio,format=qcow2 $DISKS \
		-smbios 'type=1,serial=ds=nocloud;s=http://10.0.2.2:8000/' \
		-nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2222-:22 \
		-display none -serial "file:$OUT/console-$1.log" &
	QPID=$!
}

SSH="ssh -q -i $KEY -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=10 tester@127.0.0.1"
wait_ssh() {
	i=0
	while ! $SSH true 2>/dev/null; do
		i=$((i + 1))
		[ "$i" -lt 180 ] || { log "MOOBFS_${NAME}_FAIL: no ssh after boot $1"; exit 1; }
		sleep 10
	done
	log "BOOTED: $1 after about $((i * 10)) s"
}
# The guest reboots itself; QEMU keeps running across a guest reboot.
reboot_guest() {
	$SSH 'sudo systemctl reboot' || true
	sleep 30
	wait_ssh "$1"
}
# MokManager would ask at the console to confirm `mokutil --import`; the test writes the same
# certificate into the firmware's MokList with virt-fw-vars while the guest is off, with the
# owner GUID shim gives enrolled keys (SHIM_LOCK_GUID).
enrol_mok() {
	scp -q -i "$KEY" -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
		tester@127.0.0.1:mok.der "$SEED/mok.der" || { log "MOOBFS_${NAME}_FAIL: no mok.der"; exit 1; }
	$SSH 'sudo systemctl poweroff' || true
	wait "$QPID" || true
	QPID=
	openssl x509 -inform DER -in "$SEED/mok.der" -out "$SEED/mok.pem"
	virt-fw-vars --input "$OUT/vars.fd" --output "$OUT/vars-mok.fd" \
		--add-mok 605dab50-e046-4300-abb6-3dd810dd8b23 "$SEED/mok.pem" >>"$LOG" 2>&1
	mv "$OUT/vars-mok.fd" "$OUT/vars.fd"
	log "MOK_ENROLLED: $(openssl x509 -in "$SEED/mok.pem" -noout -subject -fingerprint -sha256 | tr '\n' ' ')"
	boot "$1"
	wait_ssh "$1"
}
# bench: the guest's results.tar into $OUT/results/, after a failed phase too (what there is);
# fm: its screens.tar into $OUT/screens/
fetch_results() {
	if [ "$NAME" = FM ]; then
		rm -rf "$OUT/screens"
		scp -q -i "$KEY" -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
			tester@127.0.0.1:screens.tar "$OUT/screens.tar" 2>/dev/null || return 1
		tar -xf "$OUT/screens.tar" -C "$OUT"	# build/fm-test/screens/
		return 0
	fi
	[ "$NAME" = BENCH ] || return 0
	scp -q -i "$KEY" -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
		tester@127.0.0.1:results.tar "$OUT/results.tar" 2>/dev/null || return 1
	tar -xf "$OUT/results.tar" -C "$OUT"	# build/bench-test/results/
}
phase() {
	$SSH "sudo $GUEST_ENV sh guest.sh $1" 2>&1 | tee -a "$LOG" || true
	grep -q "PHASE_DONE: $1" "$LOG" || { fetch_results; log "MOOBFS_${NAME}_FAIL: phase $1"; exit 1; }
}

START=$(date +%s)
boot 1
wait_ssh 1
cp "$GUEST" "$SEED/guest.sh"
FILES="$OUT/src.tar"
[ "$NAME" != PACKAGE ] || FILES="$OUT/debs.tar"
[ "$NAME" != RPM ] || FILES="$OUT/rpms.tar"
[ "$NAME" != RPMLIVE ] || FILES="$OUT/rpms.tar"
# shellcheck disable=SC2086   # $FILES is one or two paths without spaces
scp -q -i "$KEY" -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
	$FILES "$SEED/guest.sh" tester@127.0.0.1:
n=1
for p in $PHASES; do
	if [ "$p" = 1 ] && { [ "$NAME" = PACKAGE ] || [ "$NAME" = RPM ] || [ "$NAME" = RPMLIVE ]; }; then
		enrol_mok "$n"
	elif [ "$n" -gt 1 ]; then
		reboot_guest "$n"
	fi
	phase "$p"
	n=$((n + 1))
done
log "ELAPSED: $(($(date +%s) - START)) s under $ACCEL_NAME"
if [ "$NAME" = BENCH ]; then
	fetch_results || { log "MOOBFS_BENCH_FAIL: no results.tar"; exit 1; }
fi
if [ "$NAME" = FM ]; then
	fetch_results || log "FM_NOTE: no screens.tar"
fi
case $NAME in
INSTALL) log "MOOBFS_INSTALL_PASS: docs/operations.md followed on Debian 13; refused an unlisted kernel release, installed on the image's 6.12.113, mounted by hand, by fstab at boot and by a mount unit, two users isolated, MemoryMax= set on their slices by the drop-in and read by moobfs diagnose, uninstalled with the lower readable" ;;
APTLIVE) log "MOOBFS_APTLIVE_PASS: docs/operations.md followed on Debian 13 against the published apt repository; the key's fingerprint is SECURITY.md's, both packages installed by apt, DKMS built the module for 6.12.113, a layer mounted and passed a typed attribute to the lower, purged" ;;
APT) log "MOOBFS_APT_PASS: moobfs-dkms and moobfs-tools from a signed apt repository on Debian 13 (ADR-0041); installed from a deb822 source with Signed-By, upgraded and rolled back by apt; an index signed by another key, a package changed after signing and a source without Signed-By refused; purged" ;;
PACKAGE) log "MOOBFS_PACKAGE_PASS: moobfs-dkms and moobfs-tools on $DISTRO_NAME under Secure Boot, with python3-moobfs, moobfs-file-manager, nautilus-moobfs, nemo-moobfs and dolphin-moobfs installed, upgraded, rolled back and purged alongside (moobfs-fm and the Nautilus extension ran from the packages, FM_PACKAGES); DKMS refused an unlisted kernel, the module was refused before its key was enrolled and loaded after, an unsigned build was refused, two users isolated, upgrade and roll back with the query and moobfs-check equal to the oracle, purge left the lower readable; after a kernel upgrade by apt, DKMS had built and signed the module for the new listed kernel by its hook, built for Debian's newest kernel if listed or skipped it if not (KERNEL_NEWEST_LISTED or KERNEL_UNLISTED_SKIPPED), and the layer loaded on the new kernel with the data equal to the oracle" ;;
BENCH) log "MOOBFS_BENCH_PASS: bench/ondemand.sh on a $BENCH_FS lower, Debian 13, kernel 6.12.113, under KVM; results in $OUT/results" ;;
WORKSPACE) log "MOOBFS_WORKSPACE_PASS: moobfs mount, workspace and status on Debian 13, kernel 6.12.113, after make install; an open lower, an unlisted kernel, a layer as lower and a depth-1 mount refused; create with --create-users made the ADR-0035 layout and default ACL; agents isolated, shared files written through the group; ro and rw grants given and revoked; list counted per area as the caller; status matched /sys/module" ;;
FM) log "MOOBFS_FM_PASS: file-manager integrations on Debian 13, kernel 6.12.113: make fm-install refused to overwrite; the core, moobfs-fm and the extension under the real Nautilus 4.0 and Nemo 3.0 typelibs showed alice's typed and xdg attributes, searched her domain through the kernel (below the domain, five terms, missing_ok), refused bob's domain, edited through the layer (an untyped value refused with EINVAL); a plain directory and the module unloaded gave plain attributes and no search" ;;
RPM) log "MOOBFS_RPM_PASS: moobfs-dkms and moobfs-tools RPM packages on $DISTRO_NAME, kernel $(sed -n 's/^KERNEL_START: \([^;]*\);.*/\1/p' "$LOG" | head -n 1), under Secure Boot and SELinux enforcing; installed; the kernel is listed (ADR-0060), so the package's own install had DKMS build and sign the module, with nothing overridden; it was refused before its key was enrolled and loaded after; a layer over ext4 mounted with the rule of vm/selinux/moobfs_layer.cil and passed a typed attribute to the lower (the outcome under the shipped policy and the AVC records are in the log); after a kernel upgrade by the package manager to $(sed -n 's/^KERNEL_UPGRADE_INSTALLED: \([^,]*\),.*/\1/p' "$LOG" | head -n 1), DKMS had built and signed the module for it (KERNEL_UPGRADE_BUILT; on Tumbleweed by dkms.service at the first boot, after the documented administrator step ADMIN_STEP), built nothing for an unlisted kernel installed with its headers (KERNEL_UNLISTED_SKIPPED), and the layer loaded on the new kernel under Secure Boot and passed a typed attribute (KERNEL_UPGRADED); removed with the lower readable" ;;
RPMLIVE) log "MOOBFS_RPMLIVE_PASS: moobfs-dkms and moobfs-tools from the published channel on $DISTRO_NAME ($(sed -n 's/^CHANNEL_INSTALL: //p' "$LOG" | head -n 1)), kernel $(sed -n 's/^KERNEL_START: \([^;]*\);.*/\1/p' "$LOG" | head -n 1), under Secure Boot and SELinux enforcing; the key was imported only after its fingerprint matched, nothing installed unsigned, both packages came from the channel signed by that key (CHANNEL_ORIGIN, CHANNEL_SIGNATURE, CHANNEL_SIGNED); $(sed -n 's/^CHANNEL_DIGESTS: //p' "$LOG" | head -n 1); the package's install had DKMS build and sign the module for the listed kernel; refused before its key was enrolled and loaded after; a layer over ext4 passed a typed attribute with vm/selinux/moobfs_layer.cil; on Tumbleweed after the administrator step ADMIN_STEP; removed with the repository" ;;
CONTAINER) log "MOOBFS_CONTAINER_PASS: docs/container-integration.md followed on Debian 13 with Docker and Podman" ;;
esac
