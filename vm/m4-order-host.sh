#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The ordering check of ADR-0045 decision 4: the W3 series of M4-Q (bench/m4-query.sh) at a few
# repetitions on a distribution kernel other than the reference host's, in a KVM guest on the
# same host. The guest boots the distribution's own kernel under virtme-ng, with the userland of
# the vm/Dockerfile image that carries that kernel, its headers and its compiler as the guest's
# root (exported to a directory; the host's own root and /lib/modules are not touched). The
# lower is an ext4 file attached as a disk. Exploratory: numbers from a guest are compared with
# each other (the order of the systems), not with the reference host's.
#
#   sh vm/m4-order-host.sh --kernel debian-7.3.4|ubuntu-7.0.0-43 --out DIR [--reps 7]
#                          [--profile 8] [--scale 60000] [--cpus 4] [--memory 8G]
#
# Run on the test host as a user with docker. The image is unpacked as that user (files owned by
# it, /dev left out: the guest mounts its own); the guest writes only to overlays and to --out.
set -eu
KSEL=""; OUT=""; REPS=7; PROFILE=8; SCALE=60000; CPUS=4; MEM=8G
while [ $# -gt 0 ]; do
    case $1 in
        --kernel) KSEL=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --profile) PROFILE=$2; shift 2 ;;
        --scale) SCALE=$2; shift 2 ;;
        --cpus) CPUS=$2; shift 2 ;;
        --memory) MEM=$2; shift 2 ;;
        *) echo "m4-order-host.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$KSEL" ] && [ -n "$OUT" ] || { echo "usage: see the header of vm/m4-order-host.sh" >&2; exit 64; }
[ ! -e "$OUT" ] || { echo "m4-order-host.sh: $OUT exists" >&2; exit 1; }
PATH="$HOME/.venv-vng/bin:/usr/sbin:/sbin:$PATH"
command -v vng > /dev/null || { echo "m4-order-host.sh: vng unavailable" >&2; exit 1; }
repo=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
case $KSEL in
    debian-7.3.4)
        KREL=7.3.4+deb14-amd64; TAG=moobfs-m4order-734
        BASE=$(grep -o 'debian:sid-slim@sha256:[0-9a-f]*' "$repo/vm/run.sh" | head -1)
        set -- --build-arg MOOB_DEBIAN_KERNEL=7.3.4 --build-arg MOOB_UBUNTU_KERNEL= ;;
    ubuntu-7.0.0-43)
        KREL=7.0.0-43-generic; TAG=moobfs-m4order-ubuntu70
        BASE=$(grep -o 'ubuntu:26.04@sha256:[0-9a-f]*' "$repo/vm/run.sh" | head -1)
        set -- --build-arg MOOB_UBUNTU_KERNEL=7.0.0-43 ;;
    *) echo "m4-order-host.sh: --kernel debian-7.3.4 or ubuntu-7.0.0-43" >&2; exit 64 ;;
esac
mkdir -p "$OUT"
log() { echo "$(date -Is) $*" | tee -a "$OUT/host.log"; }

docker image inspect "$TAG" > /dev/null 2>&1 ||
    docker build --platform linux/amd64 --build-arg MOOB_ARCH=amd64 --build-arg "MOOB_BASE=$BASE" "$@" \
        -t "$TAG" -f "$repo/vm/Dockerfile" "$repo" > "$OUT/docker-build.log" 2>&1
log "image $TAG $(docker image inspect -f '{{.Id}}' "$TAG")"

root=$OUT/root
mkdir "$root"
cid=$(docker create "$TAG" true)
docker export "$cid" | tar -x --no-same-owner --exclude=dev/* -C "$root" 2> "$OUT/export.log" || true
docker rm "$cid" > /dev/null
# the headers' link may be absolute (Ubuntu's is): resolve it inside the unpacked root
hdr=$(readlink "$root/lib/modules/$KREL/build" || true)
case $hdr in /*) hdr=$root$hdr ;; '') hdr=$root/lib/modules/$KREL/build ;; *) hdr=$root/lib/modules/$KREL/$hdr ;; esac
[ -e "$root/boot/vmlinuz-$KREL" ] && [ -d "$hdr" ] ||
    { echo "m4-order-host.sh: $TAG has no kernel $KREL with headers" >&2; exit 1; }
mkdir -p "$root/opt/src" "$root/srv/m4" "$root/out"   # mount points of the overlays and --rwdir
git -C "$repo" archive HEAD | tar -x -C "$root/opt/src"
commit=$(git -C "$repo" rev-parse HEAD)

disk=$OUT/lower.img
( set -C; : > "$disk" )
truncate -s 8G "$disk"
mkfs.ext4 -q -F -L moobm4order "$disk"
mkdir "$OUT/guest"
{
    echo "kernel: $KSEL ($KREL) image: $TAG commit: $commit"
    echo "host: $(uname -r) cpu: $(grep -m1 'model name' /proc/cpuinfo)"
    echo "guest: cpus $CPUS memory $MEM; lower: ext4 on a sparse file attached by virtio-scsi"
    echo "vng: $(vng --version 2>&1 | head -1)"
    echo "loadavg before: $(cat /proc/loadavg)"
} > "$OUT/environment.txt"
log "booting $KREL"
rc=0
vng -r "$root/boot/vmlinuz-$KREL" --root "$root" --user root --cpus "$CPUS" \
    --memory "$MEM" --disk "$disk" --rwdir "/out=$OUT/guest" --overlay-rwdir /opt/src \
    --overlay-rwdir /srv/m4 \
    --exec "sh /opt/src/vm/m4-order-guest.sh $KREL /out $REPS $PROFILE $SCALE $commit" \
    > "$OUT/console.log" 2>&1 || rc=$?
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
# the final line is on the console and, in case the console is lost, in the guest's status file
final=$(cat "$OUT/console.log" "$OUT/guest/status" 2> /dev/null | grep -E '^M4ORDER_(DONE|FAIL)' | tail -1 || true)
log "guest exited rc=$rc; $final"
chmod -R u+w "$root" 2> /dev/null || true
rm -rf "$root"
rm -f "$disk"
case $final in M4ORDER_DONE*) ;; *) exit 1 ;; esac
