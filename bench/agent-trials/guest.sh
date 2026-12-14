#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Inside the virtme-ng guest of the agent-tool trials (journal 0344), as root. The host's root is
# the guest's (read only); OUT is writable. Usage: sh guest.sh OUT STEP...
# Steps: mcp100 mcp1000 cve letta200 letta2000 sandbox
set -u
OUT=$1; shift
T=/opt/e13/trial
PY=/opt/e13/venv/bin/python
export PATH=/usr/sbin:/sbin:/usr/bin:/bin
# the guest's stdout and the kernel's console share the host's log file at separate offsets, so
# the trial's own lines go to a file of their own
[ -n "${GLOG:-}" ] && exec > "$GLOG" 2>&1
echo "TRIAL_GUEST: kernel $(uname -r), $(nproc) CPUs, lsm $(cat /sys/kernel/security/lsm 2>/dev/null)"
DISK=$(for d in /sys/block/vd*; do [ "$(cat "$d/serial" 2>/dev/null)" = moob-ext4 ] && echo "/dev/${d##*/}"; done)
[ -b "$DISK" ] || { echo "TRIAL_GUEST_FAIL: no disk"; exit 1; }
mkfs.ext4 -q -F "$DISK" || exit 1
mkdir -p /tmp/t/lower && chmod 755 /tmp/t && mount -t ext4 "$DISK" /tmp/t/lower && chmod 755 /tmp/t/lower || exit 1
insmod "$OUT/moobfs_layer.ko" || { echo "TRIAL_GUEST_FAIL: insmod"; exit 1; }
# Python imports the MCP SDK from some hundred files, each read through the guest's virtiofs
# root: 10 to 12 s per server start (journal 0344). A copy of the venv in the guest's tmpfs
# makes a start cost what it costs on a host; node's single binary does not need it.
mkdir -p /tmp/e13rt && chmod 755 /tmp/e13rt && cp -a /opt/e13/venv /tmp/e13rt/venv || exit 1
PY=/tmp/e13rt/venv/bin/python
export TRIAL_PY=$PY TRIAL_RT=/tmp/e13rt
for step in "$@"; do
    echo "TRIAL_STEP $step start $(date -u +%T)"
    case $step in
    mcp*)
        n=${step#mcp}; L=/tmp/t/lower/s$n; M=/tmp/t/m$n
        mkdir -p "$L/mem" "$L/plain" "$M" && chmod 755 "$L" "$L/mem" "$L/plain"
        mount -t moobfs_layer -o lower="$L/mem",domain_depth=1 none "$M" || { echo "TRIAL_GUEST_FAIL: mount"; continue; }
        reps=${REPS:-60}; [ "$n" -ge 1000 ] && reps=${REPS_BIG:-30}
        $PY $T/mcp_trial.py "$M" "$L" "$L/plain" "$OUT/mcp-$n.json" --per-domain "$n" --reps "$reps"
        umount "$M" ;;
    cve)
        mkdir -p /tmp/t/lower/cve && $PY $T/cve_trial.py /tmp/t/lower/cve /tmp/t/mcve "$OUT/cve.json" ;;
    letta*)
        n=${step#letta}; mkdir -p "/tmp/t/lower/letta$n"
        $PY $T/letta_trial.py "/tmp/t/lower/letta$n" "/tmp/t/ml$n" "$OUT/letta-$n.json" --external "$n" --reps "${LREPS:-20}" ;;
    startup)
        # cost of starting each server once, in this guest (its root is virtiofs)
        for _ in 1 2 3; do
            /usr/bin/time -f "TRIAL_STARTUP python-import-mcp-virtiofs %e s" /opt/e13/venv/bin/python -c "import mcp.server, moobfs.mcp"
            /usr/bin/time -f "TRIAL_STARTUP python-import-mcp-tmpfs %e s" $PY -c "import mcp.server, moobfs.mcp"
            /usr/bin/time -f "TRIAL_STARTUP node-version %e s" /opt/e13/node24/bin/node --version > /dev/null
        done
        mkdir -p /tmp/t/lower/st/a && $PY $T/startup.py /tmp/t/lower/st ;;
    sandbox)
        mkdir -p /tmp/t/lower/sbx && $PY $T/sandbox_trial.py /tmp/t/lower/sbx /tmp/t/msbx "$OUT/sandbox.json" ;;
    esac
    echo "TRIAL_STEP $step end $(date -u +%T)"
done
dmesg | grep -E 'BUG:|WARNING:|Oops|moobfs' | head -20
echo "TRIAL_GUEST_DONE"
