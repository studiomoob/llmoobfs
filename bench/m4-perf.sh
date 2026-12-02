#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# M4-P, M4-W and M4-C (ADR-0045) on one lower filesystem: the per-operation cost of W1, W2 and W4
# through the layer against the bare lower (M4-P), the bytes written to the device during W1 and
# W4 (M4-W, from /proc/diskstats), and W8's mixed load at several process counts (M4-C).
#
#   sh bench/m4-perf.sh --src DIR --ko FILE --fsdir DIR --layer MOUNT --out DIR
#                       [--scale 10000] [--profile 8] [--reps 30] [--procs 4] [--conc "1 10 100"]
#                       [--seed 1] [--w8-queries 1]
#
# Run as root on the host whose kernel the module was built for, with nothing else running.
# --fsdir is a directory on the filesystem under test; the script uses <fsdir>/m4p-lower (the
# layer's lower) and <fsdir>/m4p-plain (the bare lower), both empty or absent at the start.
# Each repetition loads the module afresh, mounts the layer with its default options, and runs
# both systems in an order that alternates between repetitions; each system writes the whole
# data set (W1), reads it (W2), rewrites attributes (W4), runs W8 at every --conc process count,
# and removes its tree. Repetition 0 is a warm-up kept under warmup/ and not analysed.
# W8 issues v1 QUERY on the layer (as root, which domains allow) with bench/queries-w3.txt;
# --w8-queries 0 runs the layer's W8 without them, as on the bare lower (to separate the queries'
# share of the contention from the processes' share of the CPU).
# Layout of --out: rep<r>/{layer,plain}/{w1,w2,w4}.<proc>.rec and diskstats.*,
# rep<r>/{layer,plain}-c<n>/w8.<proc>.rec (bench/compare.py), runs.txt, environment.txt.
set -eu
SRC=""; KO=""; FSDIR=""; LAYER=""; OUT=""; SCALE=10000; PROFILE=8; REPS=30; PROCS=4
CONC="1 10 100"; SEED=1; W8Q=1
while [ $# -gt 0 ]; do
    case $1 in
        --src) SRC=$2; shift 2 ;;
        --ko) KO=$2; shift 2 ;;
        --fsdir) FSDIR=$2; shift 2 ;;
        --layer) LAYER=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --scale) SCALE=$2; shift 2 ;;
        --profile) PROFILE=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --procs) PROCS=$2; shift 2 ;;
        --conc) CONC=$2; shift 2 ;;
        --seed) SEED=$2; shift 2 ;;
        --w8-queries) W8Q=$2; shift 2 ;;
        *) echo "m4-perf.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$KO" ] && [ -n "$FSDIR" ] && [ -n "$LAYER" ] && [ -n "$OUT" ] ||
    { echo "usage: see the header of bench/m4-perf.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "m4-perf.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "m4-perf.sh: $OUT exists" >&2; exit 1; }
BIN=$SRC/build/host
LOWER=$FSDIR/m4p-lower; PLAIN=$FSDIR/m4p-plain
for d in "$LOWER" "$PLAIN"; do
    mkdir -p "$d"
    [ -z "$(ls -A "$d")" ] || { echo "m4-perf.sh: $d is not empty" >&2; exit 1; }
done
DEV=$(basename "$(df "$FSDIR" | awk 'NR == 2 { print $1 }')")
grep -q " $DEV " /proc/diskstats || { echo "m4-perf.sh: no /proc/diskstats line for $DEV" >&2; exit 1; }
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
    echo "fs: $FSDIR on $(df -T "$FSDIR" | awk 'NR == 2 { print $1 " " $2 }') device $DEV"
    echo "loadavg before: $(cat /proc/loadavg)"
    echo "scale=$SCALE profile=$PROFILE seed=$SEED reps=$REPS procs=$PROCS conc=[$CONC] w8-queries=$W8Q"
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

"$BIN/bench-gen" --seed "$SEED" --inodes "$SCALE" --profile "$PROFILE" --out "$OUT/manifest.txt"
grep -v '^#' "$SRC/bench/queries-w3.txt" > "$OUT/queries.txt"
fix_out=$(sh "$SRC/bench/cpu-freq.sh" fix 2>&1) || fix_out="FIX FAILED: $fix_out"
echo "cpu-freq fix printed: $fix_out" >> "$OUT/environment.txt"

disk() { sync; grep " $DEV " /proc/diskstats > "$1"; }

system() { # rep-dir name target query-root
    d=$1/$2; t=$3; qr=$4; mkdir -p "$d"
    rm -rf "$t"; mkdir -p "$t"
    disk "$d/diskstats.before-w1"
    "$BIN/bench-load" --manifest "$OUT/manifest.txt" --target "$t" --workload W1 --procs "$PROCS" --out "$d/w1"
    disk "$d/diskstats.after-w1"
    "$BIN/bench-load" --manifest "$OUT/manifest.txt" --target "$t" --workload W2 --procs "$PROCS" --out "$d/w2"
    disk "$d/diskstats.before-w4"
    "$BIN/bench-load" --manifest "$OUT/manifest.txt" --target "$t" --workload W4 --procs "$PROCS" --out "$d/w4"
    disk "$d/diskstats.after-w4"
    for c in $CONC; do
        mkdir -p "$1/$2-c$c"
        if [ -n "$qr" ] && [ "$W8Q" = 1 ]; then
            "$BIN/bench-load" --manifest "$OUT/manifest.txt" --target "$t" --root "$qr" --queries "$OUT/queries.txt" --workload W8 --procs "$c" --out "$1/$2-c$c/w8"
        else
            "$BIN/bench-load" --manifest "$OUT/manifest.txt" --target "$t" --workload W8 --procs "$c" --out "$1/$2-c$c/w8"
        fi
    done
    rm -rf "$t"
}

for r in $(seq 0 "$REPS"); do
    if [ "$r" = 0 ]; then rd=$OUT/warmup/rep0; else rd=$OUT/rep$r; fi
    mkdir -p "$rd"
    insmod "$KO"
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    if [ $((r % 2)) = 1 ]; then order="plain layer"; else order="layer plain"; fi
    for s in $order; do
        if [ "$s" = layer ]; then system "$rd" layer "$LAYER/bench" "$LAYER"
        else system "$rd" plain "$PLAIN/bench" ""; fi
    done
    echo "rep=$r order=[$order] cpufreq=[$(sh "$SRC/bench/cpu-freq.sh" show)] loadavg=[$(cut -d' ' -f1-3 /proc/loadavg)] info=[$("$BIN/query" "$LAYER" info | tr '\n' ' ')]" >> "$OUT/runs.txt"
    umount "$LAYER"; rmmod moobfs_layer
    log "rep $r done ($order)"
done

unload_all
rest=$(sh "$SRC/bench/cpu-freq.sh" restore 2>&1) || rest="RESTORE FAILED: $rest"
echo "cpu-freq restore printed: $rest" >> "$OUT/environment.txt"
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
python3 "$SRC/bench/m4-perf-summary.py" "$OUT" | tee "$OUT/writes.txt"
log "M4P_DONE: compare.py --a plain rep* --b layer rep* (and plain-c<n> against layer-c<n>); writes.txt"
