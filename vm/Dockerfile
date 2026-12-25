# vm/run.sh passes MOOB_BASE: Debian 13 for the 6.12 kernels, sid for 7.3.3 and 7.3.4 (journals
# 0275 and 0287). sid dropped 7.3.3 for 7.3.4 on 2026-11-12, so the packages of both come from
# snapshot.debian.org at a fixed time, still checked against the image's Debian keyring (journals
# 0284 and 0287): sid moving on does not break either build. The 6.12 packages came from
# trixie-security until Debian's mirrors dropped them (seen on 2026-12-22); they come from that
# suite's snapshot of 2026-12-15, which lists all three (journal 0366). 6.12.122, what trixie-security
# ships since 2026-12-16, comes from its snapshot of 2026-12-22, 12:00 UTC (journal 0369).
ARG MOOB_BASE=debian:trixie-slim@sha256:a29215f6a35e51e22adffa17f89e9d2ef06214e64a2bad10d765c46aea49f11f
# Braced so that OpenSSF Scorecard, which substitutes only ${NAME}, sees the digest (journal 0375).
FROM ${MOOB_BASE}
ARG MOOB_DEBIAN_KERNEL=6.12.111
# MOOB_ARCH=s390x: Debian's s390x build of 6.12.111 and QEMU's s390x system emulator, for the
# exploratory big-endian run of journal 0280. The amd64 default installs what it always did.
ARG MOOB_ARCH=amd64
# MOOB_UBUNTU_KERNEL=7.0.0-43: Ubuntu 26.04's generic kernel, its modules (btrfs, XFS and dm-* are
# in linux-modules, not -extra) and headers, on the ubuntu:26.04 base that vm/run.sh passes
# (journal 0281). Python 3.14 there unpacks the zstd modules.
ARG MOOB_UBUNTU_KERNEL=
# MOOB_DISTRO_KERNEL=none: no kernel package at all; vm/in-container.sh takes the kernel and the
# module that vm/distro-kernel.sh made in build/vm/distro (ADR-0060, journal 0360).
ARG MOOB_DISTRO_KERNEL=
# apt with retries and, on Ubuntu, a fallback mirror under another domain (journal 0285)
COPY vm/apt-install.sh /tmp/apt-install.sh
RUN QEMU=qemu-system-x86 && \
    if [ "$MOOB_ARCH" = s390x ]; then MOOB_DEBIAN_KERNEL="s390x:$MOOB_DEBIAN_KERNEL" QEMU=qemu-system-s390x; fi && \
    if [ -n "$MOOB_UBUNTU_KERNEL" ]; then MOOB_DEBIAN_KERNEL="ubuntu:$MOOB_UBUNTU_KERNEL"; fi && \
    if [ -n "$MOOB_DISTRO_KERNEL" ]; then MOOB_DEBIAN_KERNEL="distro:$MOOB_DISTRO_KERNEL"; fi && \
    case "$MOOB_DEBIAN_KERNEL" in \
      6.12.111) set -- linux-image-6.12.111+deb13-amd64=6.12.111-1 \
        linux-headers-6.12.111+deb13-amd64=6.12.111-1 && \
        echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261215T000000Z/ trixie-security main' \
          > /etc/apt/sources.list.d/moob-snapshot.list ;; \
      6.12.113) set -- linux-image-6.12.113+deb13-amd64=6.12.113-1 \
        linux-headers-6.12.113+deb13-amd64=6.12.113-1 && \
        echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261215T000000Z/ trixie-security main' \
          > /etc/apt/sources.list.d/moob-snapshot.list ;; \
      6.12.115) set -- linux-image-6.12.115+deb13.1-amd64=6.12.115-2 \
        linux-headers-6.12.115+deb13.1-amd64=6.12.115-2 && \
        echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261215T000000Z/ trixie-security main' \
          > /etc/apt/sources.list.d/moob-snapshot.list ;; \
      6.12.122) set -- linux-image-6.12.122+deb13-amd64=6.12.122-1 \
        linux-headers-6.12.122+deb13-amd64=6.12.122-1 && \
        echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261222T120000Z/ trixie-security main' \
          > /etc/apt/sources.list.d/moob-snapshot.list ;; \
      7.3.3) set -- linux-image-7.3.3+deb14-amd64=7.3.3-1 \
        linux-headers-7.3.3+deb14-amd64=7.3.3-1 && \
        echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/20261110T000000Z/ sid main' \
          > /etc/apt/sources.list.d/moob-snapshot.list ;; \
      7.3.4) set -- linux-image-7.3.4+deb14-amd64=7.3.4-1 \
        linux-headers-7.3.4+deb14-amd64=7.3.4-1 && \
        echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/20261112T000000Z/ sid main' \
          > /etc/apt/sources.list.d/moob-snapshot.list ;; \
      ubuntu:7.0.0-43) set -- linux-image-7.0.0-43-generic=7.0.0-43.43 \
        linux-modules-7.0.0-43-generic=7.0.0-43.43 \
        linux-headers-7.0.0-43-generic=7.0.0-43.43 linux-headers-7.0.0-43=7.0.0-43.43 ;; \
      distro:none) set -- ;; \
      s390x:6.12.111) set -- linux-image-6.12.111+deb13-s390x=6.12.111-1 \
        linux-headers-6.12.111+deb13-s390x=6.12.111-1 && \
        echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261215T000000Z/ trixie-security main' \
          > /etc/apt/sources.list.d/moob-snapshot.list ;; \
      *) echo "Unsupported Debian VM kernel: $MOOB_DEBIAN_KERNEL" >&2; exit 1 ;; \
    esac && \
    sh /tmp/apt-install.sh \
    "$@" gcc make libc6-dev \
    busybox-static cpio kmod "$QEMU" python3 ca-certificates e2fsprogs btrfs-progs xfsprogs git sqlite3 libsqlite3-dev dmsetup acl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
