#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Roadmap item C2: follow docs/operations.md in a disposable Debian 13 VM (the official
# generic cloud image, which boots the distribution's amd64 kernel). Needs only Docker.
# The tracked and new (not ignored) files of the working tree are copied into the guest;
# nothing on the host is installed or loaded. Log: build/install-test/log.txt; final marker MOOBFS_INSTALL_PASS.
set -eu
cd "$(dirname "$0")/../.."
# MOOB_TEST=container runs the container recipe instead (roadmap C3, build/container-test/)
out=build/install-test
[ "${MOOB_TEST:-install}" = container ] && out=build/container-test
[ "${MOOB_TEST:-install}" = package ] && out=build/package-test
# MOOB_TEST=apt installs from a signed apt repository (ADR-0041, build/apt-test/)
[ "${MOOB_TEST:-install}" = apt ] && out=build/apt-test
[ "${MOOB_TEST:-install}" = apt-live ] && out=build/apt-live-test
# MOOB_TEST=bench runs bench/ondemand.sh on a lower of MOOB_BENCH_FS (journal 0238, build/bench-test/)
[ "${MOOB_TEST:-install}" = bench ] && out=build/bench-test
# MOOB_TEST=workspace runs the moobfs mount, workspace and status commands (ADR-0035, build/workspace-test/)
[ "${MOOB_TEST:-install}" = workspace ] && out=build/workspace-test
# MOOB_TEST=fm: the file-manager integrations (ADR-0058, journal 0357, build/fm-test/)
[ "${MOOB_TEST:-install}" = fm ] && out=build/fm-test
mkdir -p "$out"
# MOOB_TEST=rpm installs the RPM packages on Fedora 45 or openSUSE Tumbleweed (MOOB_DISTRO, ADR-0056,
# build/rpm-test/). They are built here first, in their own pinned containers, from the commit
# MOOB_RPM_REV (default HEAD; committed files only) with the working tree's spec; the output
# directory is new every run (scripts/build-rpms.sh refuses an existing one).
if [ "${MOOB_TEST:-install}" = rpm ]; then
	out=build/rpm-test
	mkdir -p "$out"
	rpms=$out/rpms-$(date +%Y%m%d%H%M%S)
	sh scripts/build-rpms.sh "${MOOB_RPM_REV:-HEAD}" "$rpms" "${MOOB_DISTRO:-fedora45}" >"$out/build.log" 2>&1 ||
		{ cat "$out/build.log"; echo "MOOBFS_RPM_FAIL: build-rpms"; exit 1; }
	cat "$out/build.log"
	ln -sfn "$(basename "$rpms")" "$out/rpms"
fi
# --no-xattrs: macOS tar would otherwise store its provenance attribute in every entry
git ls-files -z --cached --others --exclude-standard |
	COPYFILE_DISABLE=1 tar --no-xattrs --null -T - -cf "$out/src.tar"
# MOOB_HOST_QEMU=1: run QEMU on this Linux host (KVM when /dev/kvm is writable) instead of in the
# container; needs qemu-system-x86, qemu-utils, openssh-client, python3 and curl. Nothing of
# MoobFS is installed or loaded on the host either way.
if [ "${MOOB_HOST_QEMU:-}" = 1 ]; then
	MOOB_WORK=$PWD MOOB_TEST="${MOOB_TEST:-install}" MOOB_BENCH_FS="${MOOB_BENCH_FS:-ext4}" MOOB_BENCH_CACHE="${MOOB_BENCH_CACHE:-host}" exec sh vm/install-test/in-container.sh
fi
docker build --platform linux/amd64 -t moobfs-install-test -f vm/install-test/Dockerfile vm/install-test
# KVM inside the container when the host has it (the dedicated Linux host); TCG otherwise
KVM=
[ ! -w /dev/kvm ] || KVM=--device=/dev/kvm
# shellcheck disable=SC2086   # $KVM is empty or one option
docker run --rm --platform linux/amd64 $KVM -e MOOB_COMMIT="${MOOB_COMMIT:-$(git rev-parse --short HEAD)}" -e MOOB_TEST="${MOOB_TEST:-install}" -e MOOB_SMP="${MOOB_SMP:-4}" -e MOOB_MEM="${MOOB_MEM:-4096}" -e MOOB_DISTRO="${MOOB_DISTRO:-debian13}" -e MOOB_BENCH_FS="${MOOB_BENCH_FS:-ext4}" -e MOOB_BENCH_CACHE="${MOOB_BENCH_CACHE:-host}" -v "$PWD:/work" moobfs-install-test sh vm/install-test/in-container.sh || rc=$?
docker run --rm --platform linux/amd64 $KVM -e MOOB_COMMIT="${MOOB_COMMIT:-$(git rev-parse --short HEAD)}" -e MOOB_TEST="${MOOB_TEST:-install}" -e MOOB_DISTRO="${MOOB_DISTRO:-debian13}" -e MOOB_VM_CPUS="${MOOB_VM_CPUS:-4}" -e MOOB_VM_MEM="${MOOB_VM_MEM:-4096}" -e MOOB_BENCH_FS="${MOOB_BENCH_FS:-ext4}" -e MOOB_BENCH_CACHE="${MOOB_BENCH_CACHE:-host}" -v "$PWD:/work" moobfs-install-test sh vm/install-test/in-container.sh || rc=$?
# The container runs as root on the bind-mounted checkout; hand what it made back to the caller, or
# a later step as that user (vm/kasan-local.sh, vm/fstests-local.sh: make layer) fails on a
# root-owned build product (issue #195, finding 2; journal 0306).
docker run --rm --platform linux/amd64 -v "$PWD:/work" moobfs-install-test find /work -user 0 -exec chown "$(id -u):$(id -g)" {} +
exit "${rc:-0}"
