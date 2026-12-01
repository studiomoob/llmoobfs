#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# M4-B (ADR-0045): mount time and the first QUERY2's build time of one domain, cold and warm, at
# one scale on one lower. The dataset is created once (bench/gen, then W1 through the layer, so
# the namespaces ns0..ns7 are the domains). Each repetition measures both conditions after a
# fresh insmod, alternating their order: cold drops the page cache before the mount (W6), warm
# reads the domain once before the measured mount (W7). The build itself comes from the
# moobfs_domain_build tracepoint (errno, tries, released domains, bytes, nanoseconds).
#
#   sh bench/m4-build.sh --src DIR --ko FILE --lower DIR --layer MOUNT --out DIR --scale N
#                        [--profile 8] [--domain ns3] [--uid 1001] [--reps 30] [--seed 1]
#                        [--procs 4]
#
# Run as root on the host whose kernel the module was built for, with nothing else running.
# --lower is a directory on the lower filesystem under test: empty, or holding a dataset this
# script created with the same scale, profile and seed (recorded in <lower>/.m4-dataset).
# Layout of --out: runs.txt (one line per condition and repetition), environment.txt,
# dataset.txt, summary.txt.
set -eu
SRC=""; KO=""; LOWER=""; LAYER=""; OUT=""; SCALE=""; PROFILE=8; DOM=ns3; UID_Q=1001; REPS=30
SEED=1; PROCS=4
while [ $# -gt 0 ]; do
    case $1 in
        --src) SRC=$2; shift 2 ;;
        --ko) KO=$2; shift 2 ;;
        --lower) LOWER=$2; shift 2 ;;
        --layer) LAYER=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --scale) SCALE=$2; shift 2 ;;
        --profile) PROFILE=$2; shift 2 ;;
        --domain) DOM=$2; shift 2 ;;
        --uid) UID_Q=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --seed) SEED=$2; shift 2 ;;
        --procs) PROCS=$2; shift 2 ;;
        *) echo "m4-build.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$KO" ] && [ -n "$LOWER" ] && [ -n "$LAYER" ] && [ -n "$OUT" ] && [ -n "$SCALE" ] ||
    { echo "usage: see the header of bench/m4-build.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "m4-build.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "m4-build.sh: $OUT exists" >&2; exit 1; }
[ -d "$LOWER" ] || { echo "m4-build.sh: $LOWER is not a directory" >&2; exit 1; }
BIN=$SRC/build/host
T=/sys/kernel/tracing
TAG="scale=$SCALE profile=$PROFILE seed=$SEED"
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
    echo "lower: $LOWER on $(df -T "$LOWER" | awk 'NR == 2 { print $1 " " $2 }')"
    echo "loadavg before: $(cat /proc/loadavg)"
    echo "$TAG domain: $DOM uid: $UID_Q reps: $REPS"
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

# the dataset, once per lower directory
if [ -z "$(ls -A "$LOWER" | grep -v '^lost+found$' || true)" ]; then
    log "creating the dataset ($TAG) in $LOWER"
    "$BIN/bench-gen" --seed "$SEED" --inodes "$SCALE" --profile "$PROFILE" --out "$LOWER.manifest"
    insmod "$KO"
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    t0=$(date +%s)
    mkdir -p "$OUT/w1"
    "$BIN/bench-load" --manifest "$LOWER.manifest" --target "$LAYER" --workload W1 --procs "$PROCS" --out "$OUT/w1/w1"
    echo "W1 $(( $(date +%s) - t0 )) s" >> "$OUT/dataset.txt"
    umount "$LAYER"; rmmod moobfs_layer
    chmod 0755 "$LOWER"
    echo "$TAG" > "$LOWER/.m4-dataset"
    sync
fi
[ "$(cat "$LOWER/.m4-dataset" 2>/dev/null)" = "$TAG" ] ||
    { echo "m4-build.sh: $LOWER holds another dataset: $(cat "$LOWER/.m4-dataset" 2>/dev/null || echo unknown)" >&2; exit 1; }
[ -d "$LOWER/$DOM" ] || { echo "m4-build.sh: no domain $DOM in $LOWER" >&2; exit 1; }
echo "dataset: $TAG files in $DOM: $(find "$LOWER/$DOM" -type f | wc -l) total: $(find "$LOWER" -type f -name '*.md' | wc -l)" >> "$OUT/dataset.txt"

fix_out=$(sh "$SRC/bench/cpu-freq.sh" fix 2>&1) || fix_out="FIX FAILED: $fix_out"
echo "cpu-freq fix printed: $fix_out" >> "$OUT/environment.txt"

one() { # condition rep
    c=$1; r=$2
    if [ "$c" = cold ]; then
        sync; echo 3 > /proc/sys/vm/drop_caches
    else
        find "$LOWER/$DOM" -type f -exec cat {} + > /dev/null
        getfattr -R -d -m - "$LOWER/$DOM" > /dev/null 2>&1 || true
    fi
    insmod "$KO"
    t0=$(date +%s%N)
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    mount_us=$(( ($(date +%s%N) - t0) / 1000 ))
    echo > "$T/trace"; echo 1 > "$T/events/moobfs/moobfs_domain_build/enable"
    t0=$(date +%s%N)
    rc=0; "$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 kind eq string note > /dev/null 2>&1 || rc=$?
    first_us=$(( ($(date +%s%N) - t0) / 1000 ))
    echo 0 > "$T/events/moobfs/moobfs_domain_build/enable"
    ev=$(grep moobfs_domain_build "$T/trace" | sed 's/.*moobfs_domain_build: //' | tr '\n' ' ')
    echo "rep=$r cond=$c mount_us=$mount_us first_rc=$rc first_us=$first_us build=[$ev] cpufreq=[$(sh "$SRC/bench/cpu-freq.sh" show)] loadavg=[$(cut -d' ' -f1-3 /proc/loadavg)] info=[$("$BIN/query" "$LAYER" info | tr '\n' ' ')]" >> "$OUT/runs.txt"
    umount "$LAYER"; rmmod moobfs_layer
}

for r in $(seq "$REPS"); do
    if [ $((r % 2)) = 1 ]; then conds="cold warm"; else conds="warm cold"; fi
    for c in $conds; do one "$c" "$r"; done
    log "rep $r done ($conds)"
done

unload_all
rest=$(sh "$SRC/bench/cpu-freq.sh" restore 2>&1) || rest="RESTORE FAILED: $rest"
echo "cpu-freq restore printed: $rest" >> "$OUT/environment.txt"
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
python3 - "$OUT/runs.txt" <<'EOF' | tee "$OUT/summary.txt"
import re, statistics, sys
rows = {}
for line in open(sys.argv[1]):
    c = re.search(r"cond=(\w+)", line).group(1)
    rc = int(re.search(r"first_rc=(\d+)", line).group(1))
    m = re.search(r" ns=(\d+)", line)
    rows.setdefault(c, []).append((int(re.search(r"mount_us=(\d+)", line).group(1)),
                                   int(re.search(r"first_us=(\d+)", line).group(1)), rc,
                                   int(m.group(1)) if m else None))
def q(v, p):
    v = sorted(v); return v[min(len(v) - 1, int(round(p * (len(v) - 1))))]
for c, v in sorted(rows.items()):
    ok = [x for x in v if x[2] == 0]
    fails = len(v) - len(ok)
    builds = [x[3] / 1e6 for x in ok if x[3] is not None]
    print(f"{c}: n={len(v)} refused={fails} mount p50 {q([x[0] for x in v], .5) / 1000:.1f} ms"
          f" first QUERY2 p50 {q([x[1] for x in ok], .5) / 1000:.1f} ms p95 {q([x[1] for x in ok], .95) / 1000:.1f} ms"
          + (f" build p50 {q(builds, .5):.1f} ms p95 {q(builds, .95):.1f} ms" if builds else ""))
EOF
log "M4B_DONE: $OUT/summary.txt"
