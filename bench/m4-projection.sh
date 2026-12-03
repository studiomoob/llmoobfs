#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# M4-Q, the projection rule of ADR-0045: at profile 8, on the "namespace AND agent" shape, does
# reading the results' attributes take at least as long as the query that returned them?
# Uses the profile-8 data set bench/m4-query.sh created under --fsdir. Each repetition loads the
# module afresh, mounts the layer, and runs bench/readcost as an ordinary uid with the shape's
# terms and the answer's exact count; readcost times, per round, the QUERY2 call, the attributes
# read by path (pattrs, what a client without projection does), the same on open descriptors
# (attrs) and the rest of its list. Repetition 0 is a warm-up kept under warmup/.
# With --proj NAMES (up to four, comma-separated; journal 0318), readcost also times the same
# query as QUERY3 with those values (qproj) and getxattr by path of the same names (pnames), and
# the summary compares the query with values against the query plus those reads (ADR-0046,
# decision 2).
#
#   sh bench/m4-projection.sh --src DIR --ko FILE --fsdir DIR --layer MOUNT --out DIR
#                             [--uid 1001] [--reps 30] [--repeat 50] [--domain ns3] [--agent a07]
#                             [--proj NAME,...]
#
# Run as root on the host whose kernel the module was built for, with nothing else running.
# Layout of --out: rep<r>.txt (readcost's output), environment.txt, runs.txt, summary.txt.
set -eu
SRC=""; KO=""; FSDIR=""; LAYER=""; OUT=""; UID_Q=1001; REPS=30; REPEAT=50; DOM=ns3; AGENT=a07; PROJ=
while [ $# -gt 0 ]; do
    case $1 in
        --src) SRC=$2; shift 2 ;;
        --ko) KO=$2; shift 2 ;;
        --fsdir) FSDIR=$2; shift 2 ;;
        --layer) LAYER=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --uid) UID_Q=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --repeat) REPEAT=$2; shift 2 ;;
        --domain) DOM=$2; shift 2 ;;
        --agent) AGENT=$2; shift 2 ;;
        --proj) PROJ=$2; shift 2 ;;
        *) echo "m4-projection.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$KO" ] && [ -n "$FSDIR" ] && [ -n "$LAYER" ] && [ -n "$OUT" ] ||
    { echo "usage: see the header of bench/m4-projection.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "m4-projection.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "m4-projection.sh: $OUT exists" >&2; exit 1; }
BIN=$SRC/build/host
LOWER=$FSDIR/m4q-p8-lower
grep -q '^scale=.* profile=8 ' "$LOWER/.m4-dataset" 2>/dev/null ||
    { echo "m4-projection.sh: no profile-8 data set of bench/m4-query.sh in $LOWER" >&2; exit 1; }
mkdir -p "$OUT/warmup"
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
    echo "fs: $FSDIR on $(df -T "$FSDIR" | awk 'NR == 2 { print $1 " " $2 }')"
    echo "data set: $(cat "$LOWER/.m4-dataset") domain: $DOM agent: $AGENT uid: $UID_Q reps: $REPS repeat: $REPEAT proj: ${PROJ:-none}"
    echo "loadavg before: $(cat /proc/loadavg)"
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

for r in $(seq 0 "$REPS"); do
    insmod "$KO"
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    n=$("$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 namespace eq string "$DOM" agent eq string "$AGENT" | wc -l)
    if [ "$r" = 0 ]; then f=$OUT/warmup/rep0.txt; else f=$OUT/rep$r.txt; fi
    setpriv --reuid "$UID_Q" --regid "$UID_Q" --clear-groups "$BIN/bench-readcost" --dir "$LAYER/$DOM" \
        --lower "$LOWER/$DOM" --attr namespace --term "namespace=$DOM" --term "agent=$AGENT" \
        --n "$n" --repeat "$REPEAT" ${PROJ:+--proj "$PROJ"} > "$f"
    echo "rep=$r results=$n cpufreq=[$(sh "$SRC/bench/cpu-freq.sh" show)] loadavg=[$(cut -d' ' -f1-3 /proc/loadavg)]" >> "$OUT/runs.txt"
    umount "$LAYER"; rmmod moobfs_layer
    log "rep $r done ($n results)"
done

unload_all
rest=$(sh "$SRC/bench/cpu-freq.sh" restore 2>&1) || rest="RESTORE FAILED: $rest"
echo "cpu-freq restore printed: $rest" >> "$OUT/environment.txt"
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
python3 - "$OUT" <<'EOF' | tee "$OUT/summary.txt"
import glob, random, statistics, sys
rows = []
for f in sorted(glob.glob(sys.argv[1] + "/rep*.txt")):
    v = {}
    for line in open(f):
        p = line.rstrip("\n").split("\t")
        if len(p) == 3 and p[0] in ("query", "attrs", "pattrs", "read", "qproj", "pnames"):
            v[p[0]] = float(p[1])
    rows.append(v)
proj = all("qproj" in r for r in rows)
print(f"repetitions: {len(rows)}; round medians in us, median over repetitions:")
for k in ("query", "pattrs", "attrs", "read") + (("qproj", "pnames") if proj else ()):
    print(f"  {k}: {statistics.median(r[k] for r in rows):.1f}")
rng = random.Random(1)
def interval(ratio):
    boots = sorted(statistics.median(rng.choice(ratio) for _ in ratio) for _ in range(10000))
    return statistics.median(ratio), boots[249], boots[9749]
if proj:
    # ADR-0046 decision 2: the query with values against the query plus the same values read
    m, lo, hi = interval([r["qproj"] / r["query"] for r in rows])
    print(f"qproj / query: median {m:.2f} (95 % interval {lo:.2f} .. {hi:.2f})")
    m, lo, hi = interval([(r["query"] + r["pnames"]) / r["qproj"] for r in rows])
    print(f"(query + pnames) / qproj: median {m:.2f} (95 % interval {lo:.2f} .. {hi:.2f})")
for k in ("pattrs", "attrs"):
    ratio = [r[k] / r["query"] for r in rows]
    boots = sorted(statistics.median(rng.choice(ratio) for _ in ratio) for _ in range(10000))
    lo, hi = boots[249], boots[9749]
    print(f"{k} / query: median {statistics.median(ratio):.2f} (95 % interval {lo:.2f} .. {hi:.2f})"
          f" -> {'at least as long as the query' if lo >= 1 else 'not shown to be at least as long'}")
if len(rows) < 30:
    print("note: fewer than 30 repetitions; the method asks for 30")
EOF
log "M4PROJ_DONE: $OUT/summary.txt"
