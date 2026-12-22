#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# `make arch-test` (ADR-0057, accepted 2026-12-19): builds the Arch packages with scripts/build-arch.sh from
# the PKGBUILD's tag, then installs them in a disposable Arch Linux VM (the official cloud image,
# pinned by SHA-256, booting Arch's own kernel). Needs Docker and git; nothing is installed or
# loaded on the host. Log: build/arch-test/log.txt; final marker MOOBFS_ARCH_PASS.
# MOOB_VM_CPUS and MOOB_VM_MEM (MiB) size the guest; default 2 and 3072.
set -eu
cd "$(dirname "$0")/../.."
out=build/arch-test
mkdir -p "$out"
tag=v$(sed -n 's/^pkgver=//p' packaging/arch/PKGBUILD)-experimental
rm -rf "$out/pkgs"
sh scripts/build-arch.sh "$tag" "$out/pkgs"
docker build --platform linux/amd64 -t moobfs-install-test -f vm/install-test/Dockerfile vm/install-test
KVM=
[ ! -w /dev/kvm ] || KVM=--device=/dev/kvm
# shellcheck disable=SC2086   # $KVM is empty or one option
docker run --rm --platform linux/amd64 $KVM -e MOOB_VM_CPUS="${MOOB_VM_CPUS:-2}" -e MOOB_VM_MEM="${MOOB_VM_MEM:-3072}" \
	-v "$PWD:/work" moobfs-install-test sh vm/arch-test/in-container.sh || rc=$?
docker run --rm --platform linux/amd64 -v "$PWD:/work" moobfs-install-test find /work -user 0 -exec chown "$(id -u):$(id -g)" {} +
exit "${rc:-0}"
