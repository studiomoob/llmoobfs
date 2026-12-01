#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# M4-Q, QUERY2_BATCH (ADR-0045 decision rule): the same QUERY2 requests sent one by one and in
# one QUERY2_BATCH, on one domain, as an ordinary uid, after a fresh insmod per repetition; the
# two forms alternate in order each repetition. bench/m4-batch-summary.py then compares, per
# repetition, the batch's median with the sum of the requests' medians.
#
#   sh bench/m4-batch.sh --src DIR --ko FILE --lower DIR --layer MOUNT --out DIR
#                        [--domain ns3] [--uid 1001] [--reps 30] [--repeat 50]
#
# Run as root on the host whose kernel the module was built for, with nothing else running.
# Nothing is written to the lower. Layout of --out: <form>/rep<r>/v2-dom/w3.0.rec (bench/report.py),
# runs.txt, environment.txt, equivalence.txt (the batch's total count must equal the sum).
set -eu
SRC=""; KO=""; LOWER=""; LAYER=""; OUT=""; DOM=ns3; UID_Q=1001; REPS=30; REPEAT=50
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
        *) echo "m4-batch.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$KO" ] && [ -n "$LOWER" ] && [ -n "$LAYER" ] && [ -n "$OUT" ] ||
    { echo "usage: see the header of bench/m4-batch.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "m4-batch.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "m4-batch.sh: $OUT exists" >&2; exit 1; }
[ -d "$LOWER/$DOM" ] || { echo "m4-batch.sh: $LOWER/$DOM is not a directory" >&2; exit 1; }
BIN=$SRC/build/host
mkdir -p "$OUT"
log() { echo "$(date -Is) $*" | tee -a "$OUT/driver.log"; }

unload_all() {
    awk '$3 == "moobfs_layer" { print $2 }' /proc/mounts | while read -r mp; do umount "$mp"; done
    if grep -q '^moobfs_layer ' /proc/modules; then rmmod moobfs_layer; fi
}

{
    echo "date: $(date -Is)"
    echo "uname: $(uname -a)"
    echo "commit: $(git -C "$SRC" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "module: $KO sha256 $(sha256sum "$KO" | cut -c1-16)"
    echo "cpu: $(grep -m1 'model name' /proc/cpuinfo)"
    echo "loadavg before: $(cat /proc/loadavg)"
    echo "domain: $DOM uid: $UID_Q reps: $REPS repeat: $REPEAT"
    echo "cpu-freq show (before fix): $(sh "$SRC/bench/cpu-freq.sh" show)"
} > "$OUT/environment.txt"

cleanup() {
    rc=$?
    if [ $rc != 0 ]; then
        log "FAILED rc=$rc; cleaning up"
        unload_all || true
        [ -e /run/moob-cpufreq.state ] && echo "cpu-freq restore (after failure): $(sh "$SRC/bench/cpu-freq.sh" restore 2>&1)" >> "$OUT/environment.txt"
    fi
}
trap cleanup EXIT
unload_all
fix_out=$(sh "$SRC/bench/cpu-freq.sh" fix 2>&1) || fix_out="FIX FAILED: $fix_out"
echo "cpu-freq fix printed: $fix_out" >> "$OUT/environment.txt"

printf '%s\n' "namespace eq string $DOM agent eq string a07" "agent eq string a07" "kind eq string note" > "$OUT/q-dom.txt"

w3() { # form out
    if [ "$1" = batch ]; then b="--batch 1"; else b=""; fi
    # shellcheck disable=SC2086
    "$BIN/bench-load" --workload W3 --target "$LAYER/$DOM" --root "$LAYER/$DOM" --query2 1 --uid "$UID_Q" $b --queries "$OUT/q-dom.txt" --repeat "$REPEAT" --out "$2"
}

for r in $(seq "$REPS"); do
    insmod "$KO"
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    "$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 kind eq string note > /dev/null
    if [ $((r % 2)) = 1 ]; then forms="one batch"; else forms="batch one"; fi
    for f in $forms; do
        mkdir -p "$OUT/warmup/$f/rep$r/v2-dom" "$OUT/$f/rep$r/v2-dom"
        w3 "$f" "$OUT/warmup/$f/rep$r/v2-dom/w3"
        w3 "$f" "$OUT/$f/rep$r/v2-dom/w3"
    done
    echo "rep=$r order=[$forms] cpufreq=[$(sh "$SRC/bench/cpu-freq.sh" show)] loadavg=[$(cut -d' ' -f1-3 /proc/loadavg)] info=[$("$BIN/query" "$LAYER" info | tr '\n' ' ')]" >> "$OUT/runs.txt"
    umount "$LAYER"; rmmod moobfs_layer
    log "rep $r done ($forms)"
done

unload_all
rest=$(sh "$SRC/bench/cpu-freq.sh" restore 2>&1) || rest="RESTORE FAILED: $rest"
echo "cpu-freq restore printed: $rest" >> "$OUT/environment.txt"
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
python3 "$SRC/bench/m4-batch-summary.py" "$OUT" | tee "$OUT/summary.txt"
grep -q '^EQUIV_FAIL' "$OUT/summary.txt" && { log "M4Q_BATCH_FAIL: counts differ"; exit 1; }
log "M4Q_BATCH_DONE: $OUT/summary.txt"
