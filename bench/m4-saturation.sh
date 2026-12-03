#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# M4-S (ADR-0045): the index near and at its budget. Every top-level domain of the lower is
# built once with the default budget to learn how many bytes the whole index takes (GET_INFO
# index_used). Then, for each step, the layer is mounted again with index_budget set so that the
# whole index takes that share of it; the other domains are built first, as the same uid, and
# the measured domain last, and the script records: that last build (time, errno, tries and
# released domains, from the moobfs_domain_build tracepoint), the index counters (bytes,
# entries, inodes, builds, releases), and the steady W3 latency on the measured domain as an
# ordinary uid. A step above 100 % records what the budget does then (release another domain or
# refuse). The order of the steps is rotated each repetition.
#
#   sh bench/m4-saturation.sh --src DIR --ko FILE --lower DIR --layer MOUNT --out DIR
#                             [--domain ns3] [--uid 1001] [--reps 30] [--repeat 50]
#                             [--steps "50 70 85 95 100 110"] [--mount-opts OPTS]
#   --mount-opts  extra layer options for every mount, e.g. index_idle=0 to let the budget release
#                 the other domains at once (default: none, so index_idle=60 keeps them)
#
# Run as root on the host whose kernel the module was built for, with nothing else running,
# tracefs mounted at /sys/kernel/tracing. Nothing is written to the lower. Layout of --out:
# s<step>/rep<r>/{v2-dom,v2-recent}/w3.* (bench/report.py), steps.txt (one line per step and
# repetition), environment.txt.
set -eu
SRC=""; KO=""; LOWER=""; LAYER=""; OUT=""; DOM=ns3; UID_Q=1001; REPS=30; REPEAT=50
STEPS="50 70 85 95 100 110"; MOPTS=""
while [ $# -gt 0 ]; do
    case $1 in
        --src) SRC=$2; shift 2 ;;
        --ko) KO=$2; shift 2 ;;
        --lower) LOWER=$2; shift 2 ;;
        --layer) LAYER=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --domain) DOM=$2; shift 2 ;;
        --uid) UID_Q=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --repeat) REPEAT=$2; shift 2 ;;
        --steps) STEPS=$2; shift 2 ;;
        --mount-opts) MOPTS=",$2"; shift 2 ;;
        *) echo "m4-saturation.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$KO" ] && [ -n "$LOWER" ] && [ -n "$LAYER" ] && [ -n "$OUT" ] ||
    { echo "usage: see the header of bench/m4-saturation.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "m4-saturation.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "m4-saturation.sh: $OUT exists" >&2; exit 1; }
[ -d "$LOWER/$DOM" ] || { echo "m4-saturation.sh: $LOWER/$DOM is not a directory" >&2; exit 1; }
T=/sys/kernel/tracing
[ -d "$T/events/moobfs/moobfs_domain_build" ] || { echo "m4-saturation.sh: no moobfs tracepoints under $T (load the module once, mount tracefs)" >&2; }
BIN=$SRC/build/host
mkdir -p "$OUT"
log() { echo "$(date -Is) $*" | tee -a "$OUT/driver.log"; }

unload_all() {
    awk '$3 == "moobfs_layer" { print $2 }' /proc/mounts | while read -r mp; do umount "$mp"; done
    if grep -q '^moobfs_layer ' /proc/modules; then rmmod moobfs_layer; fi
}
info() { "$BIN/query" "$LAYER" info | tr '\n' ' '; }
used() { "$BIN/query" "$LAYER" info | sed -n 's/.* used=\([0-9]*\).*/\1/p'; }
trace_on() { echo > "$T/trace"; echo 1 > "$T/events/moobfs/moobfs_domain_build/enable"; }
trace_off() { echo 0 > "$T/events/moobfs/moobfs_domain_build/enable"; grep moobfs_domain_build "$T/trace" | sed 's/.*moobfs_domain_build: //' | tr '\n' ' '; }

{
    echo "date: $(date -Is)"
    echo "uname: $(uname -a)"
    echo "commit: $(git -C "$SRC" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "module: $KO sha256 $(sha256sum "$KO" | cut -c1-16)"
    echo "cpu: $(grep -m1 'model name' /proc/cpuinfo)"
    echo "loadavg before: $(cat /proc/loadavg)"
    echo "domain: $DOM uid: $UID_Q reps: $REPS repeat: $REPEAT steps: $STEPS mount options: ${MOPTS#,}"
    echo "cpu-freq show (before fix): $(sh "$SRC/bench/cpu-freq.sh" show)"
} > "$OUT/environment.txt"

cleanup() {
    rc=$?
    if [ $rc != 0 ]; then
        log "FAILED rc=$rc; cleaning up"
        echo 0 > "$T/events/moobfs/moobfs_domain_build/enable" 2>/dev/null || true
        unload_all || true
        [ -e /run/moob-cpufreq.state ] && echo "cpu-freq restore (after failure): $(sh "$SRC/bench/cpu-freq.sh" restore 2>&1)" >> "$OUT/environment.txt"
    fi
}
trap cleanup EXIT
unload_all
fix_out=$(sh "$SRC/bench/cpu-freq.sh" fix 2>&1) || fix_out="FIX FAILED: $fix_out"
echo "cpu-freq fix printed: $fix_out" >> "$OUT/environment.txt"

printf '%s\n' "namespace eq string $DOM agent eq string a07" "agent eq string a07" "kind eq string note" > "$OUT/q-dom.txt"
printf '%s\n' "kind eq string note" "agent eq string a07" > "$OUT/q-recent.txt"

# the other domains: every top-level directory of the lower but lost+found and the measured one
OTHERS=$(find "$LOWER" -mindepth 1 -maxdepth 1 -type d ! -name lost+found ! -name "$DOM" -printf '%f\n' | sort | tr '\n' ' ')
build_others() { for o in $OTHERS; do "$BIN/query" --uid "$UID_Q" "$LAYER/$o" q2 kind eq string note > /dev/null 2>&1 || echo "$o:$?"; done; }
# the whole index's size with the default budget
insmod "$KO"
mount -t moobfs_layer -o "lower=$LOWER$MOPTS" none "$LAYER"
bo=$(build_others)
"$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 kind eq string note > /dev/null
U=$(used)
echo "other domains: $OTHERS (failed builds: ${bo:-none})" >> "$OUT/environment.txt"
echo "whole index with the default budget: $(info)" >> "$OUT/environment.txt"
umount "$LAYER"; rmmod moobfs_layer
[ -z "$bo" ] || { echo "m4-saturation.sh: building the other domains failed with the default budget: $bo" >&2; exit 1; }
[ -n "$U" ] && [ "$U" -gt 0 ] || { echo "m4-saturation.sh: index_used not read (run as root?)" >&2; exit 1; }
log "whole index_used=$U bytes ($OTHERS$DOM)"

one() { # step rep
    s=$1; r=$2; d=$OUT/s$s/rep$r; w=$OUT/warmup/s$s/rep$r
    b=$(( (U * 100 + s - 1) / s ))
    [ "$b" -ge 1048576 ] || b=1048576
    insmod "$KO"
    mount -t moobfs_layer -o "lower=$LOWER,index_budget=$b$MOPTS" none "$LAYER"
    bo=$(build_others)
    pre=$(info)
    trace_on
    t0=$(date +%s%N)
    rc=0; "$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 kind eq string note > /dev/null 2> "$OUT/first.s$s.rep$r.err" || rc=$?
    first_ms=$(( ($(date +%s%N) - t0) / 1000000 ))
    ev=$(trace_off)
    if [ "$rc" = 0 ]; then
        mkdir -p "$w/v2-dom" "$w/v2-recent" "$d/v2-dom" "$d/v2-recent"
        for x in "$w" "$d"; do
            "$BIN/bench-load" --workload W3 --target "$LAYER/$DOM" --root "$LAYER/$DOM" --query2 1 --uid "$UID_Q" --queries "$OUT/q-dom.txt" --repeat "$REPEAT" --out "$x/v2-dom/w3"
            "$BIN/bench-load" --workload W3 --target "$LAYER/$DOM" --root "$LAYER/$DOM" --query2 1 --uid "$UID_Q" --order created:time:desc --limit 20 --queries "$OUT/q-recent.txt" --repeat "$REPEAT" --out "$x/v2-recent/w3"
        done
    fi
    echo "rep=$r step=$s budget=$b others_failed=[${bo:-none}] first_rc=$rc first_ms=$first_ms build=[$ev] before=[$pre] cpufreq=[$(sh "$SRC/bench/cpu-freq.sh" show)] loadavg=[$(cut -d' ' -f1-3 /proc/loadavg)] info=[$(info)]" >> "$OUT/steps.txt"
    umount "$LAYER"; rmmod moobfs_layer
}

n=$(echo $STEPS | wc -w)
for r in $(seq "$REPS"); do
    k=$(( r % n )); order=$(echo $STEPS | awk -v k=$k '{for(i=1;i<=NF;i++){j=(i+k-1)%NF+1; printf "%s ", $j}}')
    for s in $order; do one "$s" "$r"; done
    log "rep $r done ($order)"
done

unload_all
rest=$(sh "$SRC/bench/cpu-freq.sh" restore 2>&1) || rest="RESTORE FAILED: $rest"
echo "cpu-freq restore printed: $rest" >> "$OUT/environment.txt"
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
log "M4S_DONE: steps.txt and s<step>/rep<r> under $OUT"
