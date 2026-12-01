#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# M4-Q (ADR-0045): QUERY2 against SQLite on the same data, on one lower filesystem, one profile.
# Systems, all answering the same shapes on domain ns3:
#   layer      QUERY2 through the layer, as an ordinary uid (one fresh insmod per repetition)
#   sql-def    SQLite with the composite indexes of bench/sqlbase.sh, default page cache
#   sql-cache  the same, PRAGMA cache_size=-262144 (256 MiB)
#   sql-mmap   the same, PRAGMA mmap_size=268435456 (256 MiB memory map)
#   udx        the user-space per-domain index of bench/userspace (journal 0094), its SQLite file
# The data set is created once per filesystem and profile: bench/gen, W1 through the layer into
# <fsdir>/m4q-p<profile>-lower, W1 into <fsdir>/m4q-p<profile>-plain with udx-watch running, and
# a sqlbase database of the plain copy at <fsdir>/m4q-p<profile>.db. Each repetition alternates
# the order of the systems (rotated by one).
#
#   sh bench/m4-query.sh --src DIR --ko FILE --fsdir DIR --layer MOUNT --out DIR --profile 6|8|16
#                        [--scale 60000] [--uid 1001] [--reps 30] [--repeat 50] [--seed 1]
#
# Run as root on the host whose kernel the module was built for, with nothing else running.
# Layout of --out: <system>/rep<r>/{v2-dom,v2-recent}/w3.0.rec (bench/compare.py), equivalence.txt,
# runs.txt, environment.txt.
set -eu
SRC=""; KO=""; FSDIR=""; LAYER=""; OUT=""; PROFILE=""; SCALE=60000; UID_Q=1001; REPS=30
REPEAT=50; SEED=1; DOM=ns3
while [ $# -gt 0 ]; do
    case $1 in
        --src) SRC=$2; shift 2 ;;
        --ko) KO=$2; shift 2 ;;
        --fsdir) FSDIR=$2; shift 2 ;;
        --layer) LAYER=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --profile) PROFILE=$2; shift 2 ;;
        --scale) SCALE=$2; shift 2 ;;
        --uid) UID_Q=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --repeat) REPEAT=$2; shift 2 ;;
        --seed) SEED=$2; shift 2 ;;
        *) echo "m4-query.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$SRC" ] && [ -n "$KO" ] && [ -n "$FSDIR" ] && [ -n "$LAYER" ] && [ -n "$OUT" ] && [ -n "$PROFILE" ] ||
    { echo "usage: see the header of bench/m4-query.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "m4-query.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "m4-query.sh: $OUT exists" >&2; exit 1; }
BIN=$SRC/build/host
LOWER=$FSDIR/m4q-p$PROFILE-lower; PLAIN=$FSDIR/m4q-p$PROFILE-plain; DB=$FSDIR/m4q-p$PROFILE.db
TAG="scale=$SCALE profile=$PROFILE seed=$SEED"
SYSTEMS="layer sql-def sql-cache sql-mmap udx"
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
    echo "fs: $FSDIR on $(df -T "$FSDIR" | awk 'NR == 2 { print $1 " " $2 }')"
    echo "sqlite: $(sqlite3 --version | cut -d' ' -f1)"
    echo "loadavg before: $(cat /proc/loadavg)"
    echo "$TAG domain: $DOM uid: $UID_Q reps: $REPS repeat: $REPEAT"
    echo "cpu-freq show (before fix): $(sh "$SRC/bench/cpu-freq.sh" show)"
} > "$OUT/environment.txt"

WPID=""
cleanup() {
    rc=$?
    [ -z "$WPID" ] || kill "$WPID" 2>/dev/null || true
    if [ $rc != 0 ]; then
        log "FAILED rc=$rc; cleaning up"
        unload_all || true
        [ -e /run/moob-cpufreq.state ] && echo "cpu-freq restore (after failure): $(sh "$SRC/bench/cpu-freq.sh" restore 2>&1)" >> "$OUT/environment.txt"
    fi
}
trap cleanup EXIT
unload_all

# the data set, once per filesystem and profile
if [ ! -e "$LOWER/.m4-dataset" ]; then
    for d in "$LOWER" "$PLAIN"; do
        mkdir -p "$d"
        [ -z "$(ls -A "$d")" ] || { echo "m4-query.sh: $d is not empty and holds no data set tag" >&2; exit 1; }
    done
    [ ! -e "$DB" ] || { echo "m4-query.sh: $DB exists" >&2; exit 1; }
    log "creating the data set ($TAG) under $FSDIR"
    "$BIN/bench-gen" --seed "$SEED" --inodes "$SCALE" --profile "$PROFILE" --out "$FSDIR/m4q-p$PROFILE.manifest"
    "$BIN/udx-watch" "$PLAIN" 1 > "$OUT/watch.out" 2> "$OUT/watch.err" &
    WPID=$!
    i=0; until grep -q UDX_WATCH_READY "$OUT/watch.out" "$OUT/watch.err" 2>/dev/null; do sleep 1; i=$((i + 1)); [ $i -lt 60 ] || break; done
    mkdir -p "$OUT/w1"
    "$BIN/bench-load" --manifest "$FSDIR/m4q-p$PROFILE.manifest" --target "$PLAIN" --workload W1 --procs 4 --out "$OUT/w1/plain"
    prev=""; while :; do cur=$("$BIN/udx-query" --status "$PLAIN/$DOM" 2>&1 || true); [ "$cur" = "$prev" ] && echo "$cur" | grep -q "state=synced" && break; prev=$cur; sleep 1; done
    kill "$WPID"; wait "$WPID" 2>/dev/null || true; WPID=""
    insmod "$KO"
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    "$BIN/bench-load" --manifest "$FSDIR/m4q-p$PROFILE.manifest" --target "$LAYER" --workload W1 --procs 4 --out "$OUT/w1/layer"
    umount "$LAYER"; rmmod moobfs_layer
    chmod 0755 "$LOWER" "$PLAIN"
    sh "$SRC/bench/sqlbase.sh" init "$DB"
    sh "$SRC/bench/sqlbase.sh" load "$DB" "$FSDIR/m4q-p$PROFILE.manifest" "$PLAIN"
    echo "$TAG" > "$LOWER/.m4-dataset"
    sync
fi
[ "$(cat "$LOWER/.m4-dataset")" = "$TAG" ] || { echo "m4-query.sh: $LOWER holds another data set" >&2; exit 1; }

# the shapes: QUERY2 on the domain; the SQL equivalents name the namespace explicitly
printf '%s\n' "namespace eq string $DOM agent eq string a07" "agent eq string a07" "kind eq string note" > "$OUT/q-dom.txt"
printf '%s\n' "kind eq string note" "agent eq string a07" > "$OUT/q-recent.txt"
: > "$OUT/sql-dom.sql"
for q in "namespace eq string $DOM agent eq string a07" "namespace eq string $DOM agent eq string a07" "namespace eq string $DOM kind eq string note"; do
    # shellcheck disable=SC2086
    sh "$SRC/bench/sqlbase.sh" sql $q >> "$OUT/sql-dom.sql"
done
# Q2 of v2-dom is "agent a07" inside the domain, the same set as Q1 here: the SQL side has no
# domain, so it names the namespace for both (recorded in the journal of the campaign).
printf '%s\n' "SELECT ino, path FROM memories WHERE namespace='$DOM' AND kind='note' ORDER BY created DESC LIMIT 20;" \
    "SELECT ino, path FROM memories WHERE namespace='$DOM' AND agent='a07' ORDER BY created DESC LIMIT 20;" > "$OUT/sql-recent.sql"
while read -r q; do "$BIN/udx-query" --sql "$PLAIN/$DOM" $q; done < "$OUT/q-dom.txt" > "$OUT/udx-dom.sql"
while read -r q; do "$BIN/udx-query" --sql --order created time desc --limit 20 "$PLAIN/$DOM" $q; done < "$OUT/q-recent.txt" > "$OUT/udx-recent.sql"

# equal answers: counts of every shape, and the paths of QUERY2 and udx
insmod "$KO"; mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
n=0; bad=0
while read -r q; do
    n=$((n + 1))
    # shellcheck disable=SC2086
    l=$("$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 $q | cut -f2 | sed "s|^$DOM/||" | sort | tee "$OUT/eq.layer" | wc -l)
    # shellcheck disable=SC2086
    u=$("$BIN/udx-query" "$PLAIN/$DOM" $q | cut -f2 | sed "s|^$DOM/||; s|^$PLAIN/$DOM/||" | sort | tee "$OUT/eq.udx" | wc -l)
    s=$(sed -n "${n}p" "$OUT/sql-dom.sql" | sqlite3 "$DB" | wc -l)
    same=no; cmp -s "$OUT/eq.layer" "$OUT/eq.udx" && same=yes
    [ "$l" = "$u" ] && [ "$l" = "$s" ] && [ "$same" = yes ] || bad=$((bad + 1))
    echo "shape $n: layer=$l udx=$u sqlbase=$s same_paths_layer_udx=$same" >> "$OUT/equivalence.txt"
done < "$OUT/q-dom.txt"
umount "$LAYER"; rmmod moobfs_layer
echo "EQUAL: shapes=$n different=$bad" | tee -a "$OUT/equivalence.txt"
[ "$bad" = 0 ] || { log "M4Q_FAIL: answers differ"; exit 1; }

fix_out=$(sh "$SRC/bench/cpu-freq.sh" fix 2>&1) || fix_out="FIX FAILED: $fix_out"
echo "cpu-freq fix printed: $fix_out" >> "$OUT/environment.txt"

sysrun() { # system dir
    s=$1; d=$2; mkdir -p "$d/v2-dom" "$d/v2-recent"
    case $s in
        layer)
            "$BIN/bench-load" --workload W3 --target "$LAYER/$DOM" --root "$LAYER/$DOM" --query2 1 --uid "$UID_Q" --queries "$OUT/q-dom.txt" --repeat "$REPEAT" --out "$d/v2-dom/w3"
            "$BIN/bench-load" --workload W3 --target "$LAYER/$DOM" --root "$LAYER/$DOM" --query2 1 --uid "$UID_Q" --order created:time:desc --limit 20 --queries "$OUT/q-recent.txt" --repeat "$REPEAT" --out "$d/v2-recent/w3" ;;
        udx)
            "$BIN/bench-sqlclient" --db "$PLAIN/$DOM/.udx.db" --sql "$OUT/udx-dom.sql" --out "$d/v2-dom/w3" --repeat "$REPEAT"
            "$BIN/bench-sqlclient" --db "$PLAIN/$DOM/.udx.db" --sql "$OUT/udx-recent.sql" --out "$d/v2-recent/w3" --repeat "$REPEAT" ;;
        sql-*)
            case $s in sql-def) p="PRAGMA query_only=1" ;; sql-cache) p="PRAGMA cache_size=-262144" ;; sql-mmap) p="PRAGMA mmap_size=268435456" ;; esac
            "$BIN/bench-sqlclient" --db "$DB" --pragma "$p" --sql "$OUT/sql-dom.sql" --out "$d/v2-dom/w3" --repeat "$REPEAT"
            "$BIN/bench-sqlclient" --db "$DB" --pragma "$p" --sql "$OUT/sql-recent.sql" --out "$d/v2-recent/w3" --repeat "$REPEAT" ;;
    esac
}

n=$(echo $SYSTEMS | wc -w)
for r in $(seq "$REPS"); do
    insmod "$KO"
    mount -t moobfs_layer -o "lower=$LOWER" none "$LAYER"
    "$BIN/query" --uid "$UID_Q" "$LAYER/$DOM" q2 kind eq string note > /dev/null
    k=$(( r % n )); order=$(echo $SYSTEMS | awk -v k=$k '{for(i=1;i<=NF;i++){j=(i+k-1)%NF+1; printf "%s ", $j}}')
    for s in $order; do
        sysrun "$s" "$OUT/warmup/$s/rep$r"
        sysrun "$s" "$OUT/$s/rep$r"
    done
    echo "rep=$r order=[$order] cpufreq=[$(sh "$SRC/bench/cpu-freq.sh" show)] loadavg=[$(cut -d' ' -f1-3 /proc/loadavg)]" >> "$OUT/runs.txt"
    umount "$LAYER"; rmmod moobfs_layer
    log "rep $r done ($order)"
done

unload_all
rest=$(sh "$SRC/bench/cpu-freq.sh" restore 2>&1) || rest="RESTORE FAILED: $rest"
echo "cpu-freq restore printed: $rest" >> "$OUT/environment.txt"
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
log "M4Q_DONE: compare with bench/compare.py --a layer ... --b <system> ... per v2-dom and v2-recent"
