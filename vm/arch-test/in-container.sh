#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs inside the moobfs-install-test container (vm/arch-test/run.sh). Boots the Arch Linux cloud
# image under QEMU with a throwaway overlay, configures it through cloud-init NoCloud over HTTP,
# copies the packages of build/arch-test/pkgs, vm/arch-test/guest.sh and scripts/supported-kernels
# in, runs phase 0 (install and the kernel upgrade), reboots the guest into the upgraded kernel and
# runs phase 1 (journal 0360).
set -eu
cd /work
OUT=build/arch-test
CACHE=build/arch-test/cache
mkdir -p "$CACHE"
LOG=$OUT/log.txt
: >"$LOG"
log() { echo "$*" | tee -a "$LOG"; }
if [ -w /dev/kvm ]; then
	ACCEL="-accel kvm -cpu host" ACCEL_NAME=KVM
else
	ACCEL="-accel tcg,thread=multi -cpu max" ACCEL_NAME="TCG emulation"
fi
# The official image of 2026-12-15; SHA-256 from its .SHA256 file, read on 2026-12-18. The
# directory is removed from the mirrors after some months, so the cache keeps the image.
IMG=Arch-Linux-x86_64-cloudimg-20261215.640028.qcow2
URL=https://geo.mirror.pkgbuild.com/images/v20261215.640028/$IMG
SUM=3de1de012f79d1a1f7b06be245563f37074f02502361016419e3dcb35e64cb29
if [ ! -f "$CACHE/$IMG" ]; then
	curl -fsSL -o "$CACHE/$IMG.part" "$URL"
	mv "$CACHE/$IMG.part" "$CACHE/$IMG"
fi
echo "$SUM  $CACHE/$IMG" | sha256sum -c - >/dev/null || { log "MOOBFS_ARCH_FAIL: image checksum"; exit 1; }
ls "$OUT"/pkgs/moobfs-dkms-*.pkg.tar.zst "$OUT"/pkgs/moobfs-tools-*.pkg.tar.zst >/dev/null ||
	{ log "MOOBFS_ARCH_FAIL: no packages in $OUT/pkgs"; exit 1; }
tar -C "$OUT" -cf "$OUT/pkgs.tar" pkgs
rm -f "$OUT/disk.qcow2" "$OUT/console.log"
qemu-img create -q -f qcow2 -F qcow2 -b "$(pwd)/$CACHE/$IMG" "$OUT/disk.qcow2" 16G

SEED=$(mktemp -d)
KEY=$SEED/key
ssh-keygen -q -t ed25519 -N '' -f "$KEY"
QPID=
HPID=
cleanup() {
	[ -z "$QPID" ] || kill "$QPID" 2>/dev/null || true
	[ -z "$HPID" ] || kill "$HPID" 2>/dev/null || true
	rm -rf "$SEED"
}
trap cleanup EXIT
printf 'instance-id: moobfs-arch-test\nlocal-hostname: moobfs-arch\n' >"$SEED/meta-data"
cat >"$SEED/user-data" <<UD
#cloud-config
users:
  - name: tester
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    ssh_authorized_keys:
      - $(cat "$KEY.pub")
package_update: false
package_upgrade: false
UD
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$SEED" >/dev/null 2>&1 &
HPID=$!
# shellcheck disable=SC2086   # $ACCEL holds several options
qemu-system-x86_64 $ACCEL -smp "${MOOB_VM_CPUS:-2}" -m "${MOOB_VM_MEM:-3072}" \
	-drive file="$OUT/disk.qcow2",if=virtio,format=qcow2 \
	-smbios 'type=1,serial=ds=nocloud;s=http://10.0.2.2:8000/' \
	-nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2222-:22 \
	-display none -serial "file:$OUT/console.log" &
QPID=$!
SSH="ssh -q -i $KEY -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=10 tester@127.0.0.1"
START=$(date +%s)
i=0
while ! $SSH true 2>/dev/null; do
	i=$((i + 1))
	[ "$i" -lt 120 ] || { log "MOOBFS_ARCH_FAIL: no ssh after boot"; exit 1; }
	sleep 10
done
log "BOOTED: after about $((i * 10)) s under $ACCEL_NAME"
scp -q -i "$KEY" -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
	"$OUT/pkgs.tar" vm/arch-test/guest.sh scripts/supported-kernels tester@127.0.0.1:
$SSH "sudo sh guest.sh 0" 2>&1 | tee -a "$LOG" || true
grep -q "PHASE_DONE: 0" "$LOG" || { log "MOOBFS_ARCH_FAIL: phase 0"; exit 1; }
# the guest reboots itself into the upgraded kernel; QEMU keeps running across a guest reboot
$SSH 'sudo systemctl reboot' || true
sleep 30
i=0
while ! $SSH true 2>/dev/null; do
	i=$((i + 1))
	[ "$i" -lt 120 ] || { log "MOOBFS_ARCH_FAIL: no ssh after the reboot"; exit 1; }
	sleep 10
done
log "REBOOTED: after about $((30 + i * 10)) s"
$SSH "sudo sh guest.sh 1" 2>&1 | tee -a "$LOG" || true
grep -q "PHASE_DONE: 1" "$LOG" || { log "MOOBFS_ARCH_FAIL: phase 1"; exit 1; }
log "ELAPSED: $(($(date +%s) - START)) s under $ACCEL_NAME"
log "MOOBFS_ARCH_PASS: moobfs-dkms and moobfs-tools on Arch Linux (cloud image 20261215); pacman installed both; the dkms hook built the module for the guest kernel when the package's list has the Arch row (ARCH_LISTED_BUILT_BY_HOOK), or skipped it and, with the Arch row of this revision's list added to dkms.conf for the test only, DKMS built it (ARCH_UNLISTED_SKIPPED, TEST_OVERRIDE, a tag before the row); it loaded, a layer over ext4 mounted and a typed attribute set through it reached the lower; pacman upgraded linux to $(sed -n 's/^KERNEL_UPGRADED: [^ ]* to \([^ ]*\) .*/\1/p' "$LOG" | head -n 1) and the dkms hook built the module for it in that transaction (KERNEL_UPGRADE_BUILT), installed linux-zen, which the list does not name, with its headers and built nothing for it (KERNEL_UNLISTED_SKIPPED), and after the reboot the module loaded on the new kernel and the query found the file (KERNEL_UPGRADED); pacman removed both, the dkms hook removed the module, the lower stayed readable"
