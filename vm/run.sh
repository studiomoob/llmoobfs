#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
cd "$(dirname "$0")/.."
MOOB_DEBIAN_KERNEL=${MOOB_DEBIAN_KERNEL:-6.12.111}
# Debian's 7.3 builds are in sid only (forky has 7.2.15 on 2026-11-08): their headers need sid's
# compiler. 7.3.3 (journal 0275) and 7.3.4 (journal 0287) share the base.
case "$MOOB_DEBIAN_KERNEL" in
    7.3.3|7.3.4) MOOB_BASE=debian:sid-slim@sha256:07a3205e8583fdff12d2b05bd030f50437e9fd340ee616df0c05dc77af75767b ;;
    *) MOOB_BASE=debian:trixie-slim@sha256:a29215f6a35e51e22adffa17f89e9d2ef06214e64a2bad10d765c46aea49f11f ;;
esac
# MOOB_UBUNTU_KERNEL=7.0.0-43 runs the suite on Ubuntu 26.04's 7.0.0-43-generic instead of a Debian
# kernel (journal 0281), in an Ubuntu 26.04 image pinned by digest: its headers need Ubuntu's gcc.
MOOB_UBUNTU_KERNEL=${MOOB_UBUNTU_KERNEL:-}
case "$MOOB_UBUNTU_KERNEL" in
    '') ;;
    7.0.0-43) MOOB_BASE=ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c ;;
    *) echo "Unsupported Ubuntu VM kernel: $MOOB_UBUNTU_KERNEL" >&2; exit 1 ;;
esac
# MOOB_DISTRO_KERNEL=arch|fedora45|tumbleweed runs the suite on that distribution's pinned 7.3
# kernel instead (ADR-0060, journal 0360): vm/distro-kernel.sh installs it and builds the layer in
# the distribution's own container, and the guest is staged in the Ubuntu 26.04 image, whose
# Python unpacks zstd modules; no Ubuntu kernel is installed there.
MOOB_DISTRO_KERNEL=${MOOB_DISTRO_KERNEL:-}
case "$MOOB_DISTRO_KERNEL" in
    '') ;;
    arch|fedora45|tumbleweed)
        [ -z "$MOOB_UBUNTU_KERNEL" ] || { echo "MOOB_DISTRO_KERNEL and MOOB_UBUNTU_KERNEL exclude each other" >&2; exit 1; }
        sh vm/distro-kernel.sh "$MOOB_DISTRO_KERNEL"
        MOOB_BASE=ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c ;;
    *) echo "Unsupported distribution VM kernel: $MOOB_DISTRO_KERNEL" >&2; exit 1 ;;
esac
# MOOB_ARCH=s390x runs the suite in a big-endian s390x guest on an s390x host; exploratory, not
# a supported kernel (docs/compatibility.md, journal 0280). The default, amd64, is unchanged.
MOOB_ARCH=${MOOB_ARCH:-amd64}
case "$MOOB_ARCH" in
    amd64) TAG=moobfs-m1-test ;;
    s390x) TAG=moobfs-m1-test-s390x ;;
    *) echo "Unsupported MOOB_ARCH: $MOOB_ARCH" >&2; exit 1 ;;
esac
# its own image tag, so that an Ubuntu run and a Debian run can share a host
[ -z "$MOOB_UBUNTU_KERNEL" ] || TAG=$TAG-ubuntu
[ -z "$MOOB_DISTRO_KERNEL" ] || TAG=$TAG-distro
docker build --platform "linux/$MOOB_ARCH" --build-arg "MOOB_ARCH=$MOOB_ARCH" --build-arg "MOOB_BASE=$MOOB_BASE" --build-arg "MOOB_DEBIAN_KERNEL=$MOOB_DEBIAN_KERNEL" --build-arg "MOOB_UBUNTU_KERNEL=$MOOB_UBUNTU_KERNEL" --build-arg "MOOB_DISTRO_KERNEL=${MOOB_DISTRO_KERNEL:+none}" -t "$TAG" -f vm/Dockerfile .
# MOOB_ONLY="btrfs powerloss" make vm-test runs only those suite steps (vm/suite.sh)
# MOOB_PERMCHURN=SEEDS,STEPS[,FIRST] lengthens the permchurn step (vm/suite.sh, journal 0250)
# MOOB_SELFCHECK=1 runs the suite with the index self-check on (S16, journal 0271)
# MOOB_WALKLAT=FILES,ATTRS,LIMIT_MS,MIN_MS sizes the optional walklatency step (journal 0289)
# MOOB_CROSS=DIR with MOOB_ONLY=crossmachine reads what vm/cross-machine.sh wrote elsewhere (0280)
# MOOB_VM_KVM=1 gives the container /dev/kvm and the guest runs under KVM instead of TCG
set --
if [ "${MOOB_VM_KVM:-}" = 1 ]; then
    [ -w /dev/kvm ] || { echo "MOOB_VM_KVM=1 needs a writable /dev/kvm" >&2; exit 1; }
    set -- --device /dev/kvm
fi
docker run --rm --platform "linux/$MOOB_ARCH" "$@" -e MOOB_ARCH="$MOOB_ARCH" -e MOOB_DEBIAN_KERNEL="$MOOB_DEBIAN_KERNEL" -e MOOB_UBUNTU_KERNEL="$MOOB_UBUNTU_KERNEL" -e MOOB_DISTRO_KERNEL="$MOOB_DISTRO_KERNEL" -e MOOB_ONLY="${MOOB_ONLY:-}" -e MOOB_PERMCHURN="${MOOB_PERMCHURN:-}" -e MOOB_SELFCHECK="${MOOB_SELFCHECK:-}" -e MOOB_WALKLAT="${MOOB_WALKLAT:-}" -e MOOB_E5V2="${MOOB_E5V2:-}" -e MOOB_VM_KVM="${MOOB_VM_KVM:-}" -e MOOB_VM_MEM="${MOOB_VM_MEM:-}" -e MOOB_CROSS="${MOOB_CROSS:-}" -v "$PWD:/work" "$TAG" sh vm/in-container.sh || rc=$?
# The container runs as root on the bind-mounted checkout; hand what it made back to the caller, or
# a later step as that user (vm/kasan-local.sh, vm/fstests-local.sh: make layer) fails on a
# root-owned build product (issue #195, finding 2; journal 0306).
docker run --rm --platform "linux/$MOOB_ARCH" -v "$PWD:/work" "$TAG" find /work -user 0 -exec chown "$(id -u):$(id -g)" {} +
exit "${rc:-0}"
