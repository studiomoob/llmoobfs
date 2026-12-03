#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# M4-A (ADR-0045): the cost of per-candidate authorization. The same domain is queried with
# QUERY2 as an ordinary uid in its two modes: homogeneous (the partition answers without a check
# per result) and fallback (spec-query-v2 section 3, Q2a: after a permission change of a
# directory inside the domain, every result gets its own permission check until the next mount).
# Same data, same shapes, same module; the two modes alternate in order each repetition, and the
# answers of the two modes must be the same inodes.
#
#   sh bench/m4-authz.sh --src DIR --ko FILE --lower DIR --layer MOUNT --out DIR
#                        [--domain ns3] [--uid 1001] [--reps 30] [--repeat 50]
#
# Run as root on the host whose kernel the module was built for, with nothing else running.
# The lower must hold a bench/gen dataset whose top-level directories are the domains (the
# dataset of journals 0098 and 0313). The script creates one empty directory, <domain>/m4a-fb,
# in the lower (it holds no file, so the answers do not change) and toggles its mode to switch
# the domain to fallback. Layout of --out: <mode>/rep<r>/{v2-dom,v2-recent}/w3.* (bench/report.py),
# runs.txt (one line per mode and repetition), environment.txt, equivalence.txt.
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
        *) echo "m4-authz.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$KO" ] && [ -n "$LOWER" ] && [ -n "$LAYER" ] && [ -n "$OUT" ] ||
    { echo "usage: see the header of bench/m4-authz.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "m4-authz.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "m4-authz.sh: $OUT exists" >&2; exit 1; }
[ -d "$LOWER/$DOM" ] || { echo "m4-authz.sh: $LOWER/$DOM is not a directory" >&2; exit 1; }
BIN=$SRC/build/host
FB=m4a-fb
mkdir -p "$OUT"
log() { echo "$(date -Is) $*" | tee -a "$OUT/driver.log"; }

unload_all() {
    awk '$3 == "moobfs_layer" { print $2 }' /proc/mounts | while read -r mp; do umount "$mp"; done
    if grep -q '^moobfs_layer ' /proc/modules; then rmmod moobfs_layer; fi
}
info() { "$BIN/query" "$LAYER" info | tr '\n' ' '; }
fallbacks() { "$BIN/query" "$LAYER" info | sed -n 's/.*fallback_domains=\([0-9]*\).*/\1/p'; }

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
[ -d "$LOWER/$DOM/$FB" ] || mkdir -m 0755 "$LOWER/$DOM/$FB"
[ -z "$(ls -A "$LOWER/$DOM/$FB")" ] || { echo "m4-authz.sh: $LOWER/$DOM/$FB is not empty" >&2; exit 1; }
fix_out=$(sh "$SRC/bench/cpu-freq.sh" fix 2>&1) || fix_out="FIX FAILED: $fix_out"
echo "cpu-freq fix printed: $fix_out" >> "$OUT/environment.txt"

printf '%s\n' "namespace eq string $DOM agent eq string a07" "agent eq string a07" "kind eq string note" > "$OUT/q-dom.txt"
printf '%s\n' "kind eq string note" "agent eq string a07" > "$OUT/q-recent.txt"

mount_layer() {
    t0=$(date +%s%N)
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    MT=$(( ($(date +%s%N) - t0) / 1000000 ))
}
to_fallback() {
    chmod 0750 "$LAYER/$DOM/$FB"; chmod 0755 "$LAYER/$DOM/$FB"
    [ "$(fallbacks)" = 1 ] || { echo "m4-authz.sh: the domain did not switch to fallback: $(info)" >&2; exit 1; }
}
answers() { # mode rep: the inodes of the first shape, as the uid
    "$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 namespace eq string "$DOM" agent eq string a07 | cut -f1 | sort -n > "$OUT/answers.$1.$2.txt"
}
measure() { # mode rep
    mode=$1; r=$2; d=$OUT/$mode/rep$r; w=$OUT/warmup/$mode/rep$r
    case $mode in
        homogeneous) [ "$(fallbacks)" = 0 ] || { echo "m4-authz.sh: fallback set where it should not be" >&2; exit 1; } ;;
        fallback) [ "$(fallbacks)" = 1 ] || { echo "m4-authz.sh: fallback not set" >&2; exit 1; } ;;
    esac
    mkdir -p "$w/v2-dom" "$w/v2-recent" "$d/v2-dom" "$d/v2-recent"
    for x in "$w" "$d"; do
        "$BIN/bench-load" --workload W3 --target "$LAYER/$DOM" --root "$LAYER/$DOM" --query2 1 --uid "$UID_Q" --queries "$OUT/q-dom.txt" --repeat "$REPEAT" --out "$x/v2-dom/w3"
        "$BIN/bench-load" --workload W3 --target "$LAYER/$DOM" --root "$LAYER/$DOM" --query2 1 --uid "$UID_Q" --order created:time:desc --limit 20 --queries "$OUT/q-recent.txt" --repeat "$REPEAT" --out "$x/v2-recent/w3"
    done
    answers "$mode" "$r"
    echo "rep=$r mode=$mode mount_ms=$MT cpufreq=[$(sh "$SRC/bench/cpu-freq.sh" show)] loadavg=[$(cut -d' ' -f1-3 /proc/loadavg)] info=[$(info)]" >> "$OUT/runs.txt"
}

for r in $(seq "$REPS"); do
    insmod "$KO"
    mount_layer
    # build the domain as the uid, discarded
    "$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 kind eq string note > /dev/null
    if [ $((r % 2)) = 1 ]; then
        measure homogeneous "$r"
        to_fallback
        measure fallback "$r"
    else
        to_fallback
        measure fallback "$r"
        umount "$LAYER"; mount_layer
        "$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 kind eq string note > /dev/null
        measure homogeneous "$r"
    fi
    umount "$LAYER"; rmmod moobfs_layer
    if cmp -s "$OUT/answers.homogeneous.$r.txt" "$OUT/answers.fallback.$r.txt"; then
        echo "rep $r: SAME $(wc -l < "$OUT/answers.homogeneous.$r.txt") inodes" >> "$OUT/equivalence.txt"
    else
        echo "rep $r: MISMATCH" >> "$OUT/equivalence.txt"
    fi
    log "rep $r done"
done

unload_all
rest=$(sh "$SRC/bench/cpu-freq.sh" restore 2>&1) || rest="RESTORE FAILED: $rest"
echo "cpu-freq restore printed: $rest" >> "$OUT/environment.txt"
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
rmdir "$LOWER/$DOM/$FB"
if grep -q MISMATCH "$OUT/equivalence.txt"; then log "M4A_FAIL: answers differ between the modes"; exit 1; fi
log "M4A_DONE: python3 $SRC/bench/compare.py ... over $OUT/homogeneous and $OUT/fallback"
