#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Host side of the agent-tool trials (journal 0344). From the repository root, on a Linux host
# with KVM, virtme-ng, the guest kernel of kernel-build.sh, /opt/e13 prepared as README.md says:
#   sh bench/agent-trials/host-run.sh KDIR OUT TAG STEP...
set -eu
K=$1 OUT=$2 TAG=$3; shift 3
mkdir -p "$OUT"
make layer KDIR="$K" > "$OUT/build-$TAG.log" 2>&1
cp layer/moobfs_layer.ko "$OUT/"
# the scripts where every test user can read them
rm -rf /opt/e13/trial && mkdir -p /opt/e13/trial && cp bench/agent-trials/*.py bench/agent-trials/guest.sh /opt/e13/trial/
chmod -R a+rX /opt/e13/trial
rm -f "$OUT/disk-$TAG.img"; truncate -s 3G "$OUT/disk-$TAG.img"
ln -sfn "$OUT/disk-$TAG.img" "$K/moob-ext4"
case "$(uname -m)" in s390x) INIT=--no-virtme-ng-init ;; *) INIT= ;; esac
cd "$K" && vng --user root --cpus 2 --memory 3G --verbose $INIT --rwdir "$OUT" --disk moob-ext4 \
    --exec "REPS=${REPS:-60} REPS_BIG=${REPS_BIG:-30} LREPS=${LREPS:-20} sh /opt/e13/trial/guest.sh $OUT $*" > "$OUT/console-$TAG.log" 2>&1 || true
grep -a -E '^(TRIAL|  )' "$OUT/console-$TAG.log" | tail -150
