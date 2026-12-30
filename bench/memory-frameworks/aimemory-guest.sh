#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Inside the virtme-ng guest of aimemory-host.sh, as root (ADR-0064 phase 3, journal 0398).
# Usage: sh aimemory-guest.sh SRC OUT AIM RUN...
# AIM is ai-memory's binary (the pinned release, config-aimemory.md). Each RUN is
# <backend>-<series>, backend one of:
#   app  ai-memory alone, its data directory on the guest's ext4 (the default back end);
#   a    the same with the wiki on a MoobFS mount (option A, a transparency check);
#   c    the wiki on a MoobFS mount, the grant sidecar, reads through moobfs.mcp (option C).
# Each run gets a fresh data directory and a fresh server, run unchanged as uid 2900 with no
# LLM and embeddings off; the driver is aimemory_run.py. AIMEM_ARGS passes extra options to it.
set -u
SRC=$1 OUT=$2 AIM=$3; shift 3
export PATH=/usr/sbin:/sbin:/usr/bin:/bin
[ -n "${GLOG:-}" ] && exec > "$GLOG" 2>&1
HERE=$SRC/bench/memory-frameworks
AUID=2900
echo "AIMEM_GUEST: kernel $(uname -r), $(nproc) CPUs, $("$AIM" --version)"
DISK=$(for d in /sys/block/vd*; do [ "$(cat "$d/serial" 2>/dev/null)" = moob-aimem ] && echo "/dev/${d##*/}"; done)
[ -b "$DISK" ] || { echo "AIMEM_FAIL: no disk"; exit 1; }
mkfs.ext4 -q -F "$DISK" || exit 1
mkdir -p /tmp/f/disk && mount -t ext4 "$DISK" /tmp/f/disk && chmod 755 /tmp/f /tmp/f/disk || exit 1
insmod "$OUT/moobfs_layer.ko" || { echo "AIMEM_FAIL: insmod"; exit 1; }
# the server's user cannot reach the host's home directory, where the binary is
mkdir -p /tmp/f/bin && cp "$AIM" /tmp/f/bin/ai-memory && chmod 755 /tmp/f/bin /tmp/f/bin/ai-memory
AIM=/tmp/f/bin/ai-memory
for run in "$@"; do
    backend=${run%%-*} series=${run#*-}
    R=/tmp/f/disk/$run
    mkdir -p "$R/data/wiki" "$R/home"
    if [ "$backend" != app ]; then
        mkdir -p "$R/lower"
        chown "$AUID:$AUID" "$R/lower"
        mount -t moobfs_layer -o "lower=$R/lower,domain_depth=2" none "$R/data/wiki" ||
            { echo "AIMEM_FAIL: mount"; exit 1; }
    fi
    chown -R "$AUID:$AUID" "$R/data" "$R/home"
    chmod 711 "$R" "$R/data"
    AS="setpriv --reuid=$AUID --regid=$AUID --clear-groups env HOME=$R/home AI_MEMORY_DATA_DIR=$R/data"
    $AS "$AIM" init --data-dir "$R/data" > "$OUT/$run-init.log" 2>&1 || { echo "AIMEM_FAIL: init $run"; exit 1; }
    printf '\n[maintenance]\nenabled = false\n' >> "$R/data/config.toml"
    BIND=$(sed -n 's/^bind = "\(.*\)"/\1/p' "$R/data/config.toml")
    (umask 027; exec $AS AI_MEMORY_EMBEDDING_PROVIDER=none AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED=true \
        "$AIM" serve --transport http --data-dir "$R/data") > "$OUT/$run-serve.log" 2>&1 &
    SRV=$!
    i=0; until curl -s -o /dev/null "http://$BIND/"; do i=$((i+1)); [ $i -lt 60 ] || break; sleep 1; done
    echo "AIMEM_STEP $run start $(date -u +%T)"
    case $backend in
        app) opts="--backend app" ;;
        a) opts="--backend app --wiki-on-mount" ;;
        c) opts="--backend moobfs --lower $R/lower" ;;
    esac
    # shellcheck disable=SC2086
    PYTHONPATH="$SRC/python/src" timeout "${AIMEM_TIMEOUT:-900}" python3 -s -B "$HERE/aimemory_run.py" run \
        $opts --series "$series" --data-dir "$R/data" --cli "$AS $AIM" ${AIMEM_ARGS:-} "$OUT/run-$run"
    echo "AIMEM_STEP $run rc=$? end $(date -u +%T)"
    find "$R/data/wiki" -maxdepth 1 -printf "%M %u %g %p\n" > "$OUT/$run-wiki.txt"
    find "$R/data/wiki" -path '*/notes/*' -name '*.md' | head -3 | xargs -r stat -c '%a %u:%g %n' >> "$OUT/$run-wiki.txt"
    kill "$SRV"; wait "$SRV" 2>/dev/null
    [ "$backend" = app ] || umount "$R/data/wiki"
done
dmesg | grep -E 'BUG:|WARNING:|Oops|moobfs' | head -20
echo "AIMEM_GUEST_DONE"
