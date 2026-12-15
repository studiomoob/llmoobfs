#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# E10 driver (docs/e10-fuse-comparison-plan.md): the layer against the FUSE opponent bench/e10/e10fs
# on the same lower, the same data, the same kernel and the same queries. Series:
#   property  bench/e10/property.sh: leaks and misses per system and caller (functional gate)
#   query     W3 as M4-Q: the five shapes of journal 0317 on domain ns3, as uid 1001
#   authz     W3 as M4-A: the same shapes with the domain homogeneous and in fallback
#   perf      W1, W2, W4 as M4-P: create, read, attribute set and remove, against the bare lower
# Systems (names are parsed): layer; bare; f<dev|uring>-<kernel|emul|none>[-nopt], the root daemon
# with allow_other over /dev/fuse or io_uring, passthrough unless -nopt; fuser-<dev|uring>, the
# per-user daemon of --uid (no passthrough: it needs CAP_SYS_ADMIN); null-<dev|uring>, the floor of
# the channel (e10-query --null on an f<dev|uring>-kernel daemon). A final -x on any FUSE name
# asks through the one-trip channel (e10-query --channel xattr, bench/e10/e10.h) instead of the
# two-trip one: furing-kernel-x, fuser-uring-x, null-uring-x.
#
#   sh bench/e10/run.sh (--dry-run | --smoke | --measure) --src DIR --bin DIR --lower DIR --out DIR
#        [--ko FILE] [--series "property query authz perf"] [--reps 30] [--repeat 50]
#        [--scale-q 60000] [--scale-p 10000] [--profile 8] [--uid 1001] [--domain ns3]
#        [--client-cpu 1] [--sys-query LIST] [--sys-authz LIST] [--sys-perf LIST]
#
# --dry-run needs nothing but the arguments: it writes the ordered plan of every step to
#   OUT/plan.txt and prints E10_DRYRUN_OK. Nothing is mounted, built or measured.
# --smoke runs every step at a tiny scale (300 files, 2 repetitions, 2 calls per shape) to show
#   that the harness and the opponent work: answers equal to the oracle, records written. It
#   prints E10_SMOKE_PASS. Its times are not results and are not to be quoted.
# --measure is the campaign; run it only on the benchmark host, alone, after the plan was
#   committed (pre-registration), with the CPU frequency held by bench/cpu-freq.sh.
# --src is a checkout with build/host built (make bench-tools attr-tools); --bin the output of
# bench/e10/build.sh; --lower a directory on the lower filesystem under test.
set -eu
MODE=""; SRC=""; BIN=""; LOWER=""; OUT=""; KO=""; SERIES="property query authz perf"
REPS=30; REPEAT=50; SCALE_Q=60000; SCALE_P=10000; PROFILE=8; UID_Q=1001; DOM=ns3; CPU=1; SEED=1
SYS_Q="layer fdev-kernel furing-kernel furing-kernel-x furing-emul furing-none fuser-uring null-uring null-uring-x"
SYS_A="layer furing-kernel furing-emul"
SYS_P="bare layer fdev-kernel furing-kernel furing-kernel-nopt"
while [ $# -gt 0 ]; do
    case $1 in
        --dry-run) MODE=dry; shift ;;
        --smoke) MODE=smoke; shift ;;
        --measure) MODE=measure; shift ;;
        --src) SRC=$2; shift 2 ;;
        --bin) BIN=$2; shift 2 ;;
        --lower) LOWER=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --ko) KO=$2; shift 2 ;;
        --series) SERIES=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --repeat) REPEAT=$2; shift 2 ;;
        --scale-q) SCALE_Q=$2; shift 2 ;;
        --scale-p) SCALE_P=$2; shift 2 ;;
        --profile) PROFILE=$2; shift 2 ;;
        --uid) UID_Q=$2; shift 2 ;;
        --domain) DOM=$2; shift 2 ;;
        --client-cpu) CPU=$2; shift 2 ;;
        --sys-query) SYS_Q=$2; shift 2 ;;
        --sys-authz) SYS_A=$2; shift 2 ;;
        --sys-perf) SYS_P=$2; shift 2 ;;
        *) echo "run.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$MODE" ] && [ -n "$SRC" ] && [ -n "$BIN" ] && [ -n "$LOWER" ] && [ -n "$OUT" ] ||
    { echo "usage: see the header of bench/e10/run.sh" >&2; exit 64; }
[ ! -e "$OUT" ] || { echo "run.sh: $OUT exists" >&2; exit 1; }
if [ "$MODE" = smoke ]; then
    REPS=2; REPEAT=2; SCALE_Q=300; SCALE_P=300
fi
if [ -z "$KO" ]; then
    [ "$MODE" != measure ] || { echo "run.sh: --measure needs --ko: the layer is the object of the comparison" >&2; exit 64; }
    strip() { echo " $1 " | sed 's/ layer / /g; s/^ *//; s/ *$//'; }
    SYS_Q=$(strip "$SYS_Q"); SYS_A=$(strip "$SYS_A"); SYS_P=$(strip "$SYS_P")
fi
[ "$MODE" = dry ] || [ "$(id -u)" = 0 ] || { echo "run.sh: run as root" >&2; exit 1; }
mkdir -p "$OUT"
H=$SRC/build/host
FMNT=$OUT/mnt-fuse; LMNT=$OUT/mnt-layer; UMNT=$OUT/mnt-user
QL=$LOWER/e10q-p$PROFILE
N=0; DPID=""
log() { echo "$(date '+%Y-%m-%dT%H:%M:%S%z') $*" | tee -a "$OUT/driver.log"; }
fail() { log "E10_FAIL: $*"; exit 1; }
# x: one step. In --dry-run it is only written to the plan.
x() {
    N=$((N + 1))
    if [ "$MODE" = dry ]; then echo "$N: $*" >> "$OUT/plan.txt"; return 0; fi
    eval "$*"
}
PIN=""
[ "$MODE" = measure ] && command -v taskset > /dev/null && PIN="taskset -c $CPU"

# ---- systems ------------------------------------------------------------------------------
transport() { case $1 in *uring*) echo --uring ;; *) echo "" ;; esac; }
authz_of() { case $1 in *-emul*) echo emul ;; *-none*) echo none ;; *) echo kernel ;; esac; }
pt_of() { case $1 in *-nopt|*-nopt-x) echo "" ;; *) echo --passthrough ;; esac; }
chan() { case $1 in *-x) echo "--channel xattr" ;; *) echo "" ;; esac; }
target() { # system -> directory the workloads use
    case $1 in layer) echo "$LMNT" ;; bare) echo "$2" ;; fuser-*) echo "$UMNT" ;; *) echo "$FMNT" ;; esac
}
start() { # system lower
    case $1 in
        bare) ;;
        layer)
            x "insmod '$KO'"
            x "mkdir -p '$LMNT' && mount -t moobfs_layer -o 'lower=$2' none '$LMNT'" ;;
        fuser-*)
            x "mkdir -p '$UMNT' && chown $UID_Q:$UID_Q '$UMNT'"
            x "setpriv --reuid=$UID_Q --regid=$UID_Q --clear-groups '$BIN/e10fs' --authz self $(transport "$1") '$2' '$UMNT' > '$OUT/daemon.log' 2>&1 & DPID=\$!"
            x "waitready" ;;
        null*|f*)
            s=$1
            case $s in null-uring*) s=furing-kernel ;; null*) s=fdev-kernel ;; esac
            x "mkdir -p '$FMNT'"
            x "'$BIN/e10fs' --authz $(authz_of "$s") $(pt_of "$s") $(transport "$s") '$2' '$FMNT' > '$OUT/daemon.log' 2>&1 & DPID=\$!"
            x "waitready" ;;
    esac
}
waitready() {
    i=0; until grep -q E10FS_READY "$OUT/daemon.log" 2>/dev/null; do
        i=$((i + 1)); [ $i -lt 100 ] || fail "daemon did not mount: $(cat "$OUT/daemon.log")"; sleep 0.1
    done
    cat "$OUT/daemon.log" >> "$OUT/daemons.txt"
    # io_uring: libfuse starts one queue thread per CPU, each pinned to its CPU
    echo "threads=$(find /proc/"$DPID"/task -mindepth 1 -maxdepth 1 | wc -l) cpus=$(getconf _NPROCESSORS_ONLN)" >> "$OUT/daemons.txt"
}
stop() { # system
    case $1 in
        bare) ;;
        layer) x "umount '$LMNT' && rmmod moobfs_layer" ;;
        fuser-*) x "fusermount3 -u '$UMNT' || umount -l '$UMNT'; wait \$DPID || true; DPID=''" ;;
        *) x "fusermount3 -u '$FMNT' || umount -l '$FMNT'; wait \$DPID || true; DPID=''" ;;
    esac
}
daemon_cpu() { # -> utime+stime ticks of the daemon, 0 without one
    if [ -n "$DPID" ] && [ -r "/proc/$DPID/stat" ]; then
        awk '{ print $14 + $15 }' "/proc/$DPID/stat"
    else
        echo 0
    fi
}
w3() { # system dir lower-dir-of-domain extra...: the M4-Q shapes, recorded into dir; for FUSE,
    # each shape's channel.txt keeps e10-query's stderr (errors, and the fallbacks of -x systems)
    s=$1; d=$2
    x "mkdir -p '$d/v2-dom' '$d/v2-recent'"
    case $s in
        layer)
            x "$PIN '$H/bench-load' --workload W3 --target '$LMNT/$DOM' --root '$LMNT/$DOM' --query2 1 --uid $UID_Q --queries '$OUT/q-dom.txt' --repeat $REPEAT --out '$d/v2-dom/w3'"
            x "$PIN '$H/bench-load' --workload W3 --target '$LMNT/$DOM' --root '$LMNT/$DOM' --query2 1 --uid $UID_Q --order created:time:desc --limit 20 --queries '$OUT/q-recent.txt' --repeat $REPEAT --out '$d/v2-recent/w3'" ;;
        null*)
            x "$PIN '$BIN/e10-query' $(chan "$s") --mnt '$FMNT' --domain $DOM --uid $UID_Q --null --repeat $REPEAT --out '$d/v2-dom/w3' 2>> '$d/v2-dom/channel.txt'" ;;
        fuser-*)
            # --uid: the record file is opened as root, then the client becomes the user, the only
            # one this daemon's mount lets in
            x "$PIN '$BIN/e10-query' $(chan "$s") --mnt '$UMNT' --domain $DOM --uid $UID_Q --queries '$OUT/q-dom.txt' --repeat $REPEAT --out '$d/v2-dom/w3' 2>> '$d/v2-dom/channel.txt'"
            x "$PIN '$BIN/e10-query' $(chan "$s") --mnt '$UMNT' --domain $DOM --uid $UID_Q --order created:time:desc --limit 20 --queries '$OUT/q-recent.txt' --repeat $REPEAT --out '$d/v2-recent/w3' 2>> '$d/v2-recent/channel.txt'" ;;
        *)
            x "$PIN '$BIN/e10-query' $(chan "$s") --mnt '$FMNT' --domain $DOM --uid $UID_Q --queries '$OUT/q-dom.txt' --repeat $REPEAT --out '$d/v2-dom/w3' 2>> '$d/v2-dom/channel.txt'"
            x "$PIN '$BIN/e10-query' $(chan "$s") --mnt '$FMNT' --domain $DOM --uid $UID_Q --order created:time:desc --limit 20 --queries '$OUT/q-recent.txt' --repeat $REPEAT --out '$d/v2-recent/w3' 2>> '$d/v2-recent/channel.txt'" ;;
    esac
}
first_query() { # system: the first query builds the domain; not recorded
    case $1 in
        layer) x "'$H/query' --uid $UID_Q '$LMNT/$DOM' q2 kind eq string note > /dev/null" ;;
        fuser-*) x "setpriv --reuid=$UID_Q --regid=$UID_Q --clear-groups '$BIN/e10-query' $(chan "$1") --mnt '$UMNT' --domain $DOM kind eq string note > /dev/null" ;;
        *) x "'$BIN/e10-query' $(chan "$1") --mnt '$FMNT' --domain $DOM --uid $UID_Q kind eq string note > /dev/null" ;;
    esac
}
norm() { sed -e "s|^$QL/||" -e 's|^/||' -e 's|^\./||' -e "s|^$DOM/||"; }
answers() { # system shape-terms... -> sorted paths of the domain-relative answer
    s=$1; shift
    # shellcheck disable=SC2046  # chan gives zero or two words
    case $s in
        layer) "$H/query" --uid "$UID_Q" "$LMNT/$DOM" q2 "$@" | cut -f2 | norm | sort ;;
        fuser-*) setpriv --reuid="$UID_Q" --regid="$UID_Q" --clear-groups "$BIN/e10-query" $(chan "$s") --mnt "$UMNT" --domain "$DOM" --print "$@" | cut -f2 | norm | sort ;;
        *) "$BIN/e10-query" $(chan "$s") --mnt "$FMNT" --domain "$DOM" --uid "$UID_Q" --print "$@" | cut -f2 | norm | sort ;;
    esac
}
equal() { # system: every unordered shape equals the oracle, as the uid
    [ "$MODE" = dry ] && { x "equal $1 (answers of q-dom.txt against moobfs-index --uid $UID_Q --domain)"; return 0; }
    bad=0
    while read -r q; do
        # shellcheck disable=SC2086
        "$H/moobfs-index" --uid "$UID_Q" --domain "$QL/$DOM" $q | cut -f2 | norm | sort > "$OUT/eq.oracle"
        # shellcheck disable=SC2086
        answers "$1" $q > "$OUT/eq.sys"
        if cmp -s "$OUT/eq.oracle" "$OUT/eq.sys"; then r=SAME; else r=DIFFERENT; bad=1; fi
        echo "system=$1 shape=[$q] oracle=$(wc -l < "$OUT/eq.oracle") system=$(wc -l < "$OUT/eq.sys") $r" >> "$OUT/equivalence.txt"
    done < "$OUT/q-dom.txt"
    [ $bad = 0 ] || fail "answers of $1 differ from the oracle (equivalence.txt)"
}
rotate() { # k list -> list rotated by k
    echo "$2" | awk -v k="$1" '{ for (i = 1; i <= NF; i++) { j = (i + k - 1) % NF + 1; printf "%s ", $j } }'
}

# ---- environment -------------------------------------------------------------------------
if [ "$MODE" != dry ]; then
    {
        echo "date: $(date -Is)"
        echo "mode: $MODE"
        echo "uname: $(uname -a)"
        echo "commit: $(git -C "$SRC" rev-parse HEAD 2>/dev/null || echo unknown)"
        [ -z "$KO" ] || echo "module: $KO sha256 $(sha256sum "$KO" | cut -c1-16)"
        echo "e10fs: sha256 $(sha256sum "$BIN/e10fs" | cut -c1-16)"
        echo "cpu: $(grep -m1 'model name' /proc/cpuinfo || uname -m)"
        echo "fs: $LOWER on $(df -T "$LOWER" | awk 'NR == 2 { print $1 " " $2 }')"
        echo "loadavg before: $(cat /proc/loadavg)"
        echo "series: $SERIES reps: $REPS repeat: $REPEAT scale_q: $SCALE_Q scale_p: $SCALE_P profile: $PROFILE uid: $UID_Q domain: $DOM client_cpu: ${PIN:-unpinned}"
        echo "systems: query=[$SYS_Q] authz=[$SYS_A] perf=[$SYS_P]"
    } > "$OUT/environment.txt"
    sh "$SRC/bench/e10/preflight.sh" "$BIN" > "$OUT/preflight.txt"
    for c in io_uring passthrough; do
        if grep -q "E10_CONTENDER name=$c ok=no" "$OUT/preflight.txt"; then
            case " $SYS_Q $SYS_A $SYS_P " in
                *uring*) [ $c = io_uring ] && fail "io_uring contenders asked for, not available: $(grep "name=$c" "$OUT/preflight.txt")" ;;
            esac
            log "note: $(grep "name=$c" "$OUT/preflight.txt")"
        fi
    done
fi
cleanup() {
    rc=$?
    [ "$MODE" = dry ] && return
    # /proc/mounts, not mountpoint(1): root may not stat a FUSE mount without allow_other
    for m in "$FMNT" "$UMNT"; do grep -q " $m fuse" /proc/mounts && { fusermount3 -u "$m" 2>/dev/null || umount -l "$m"; }; done
    [ -z "$DPID" ] || kill "$DPID" 2>/dev/null || true
    grep -q " $LMNT " /proc/mounts && umount "$LMNT"
    grep -q '^moobfs_layer ' /proc/modules && rmmod moobfs_layer
    if [ "$MODE" = measure ] && [ -e /run/moob-cpufreq.state ]; then
        echo "cpu-freq restore: $(sh "$SRC/bench/cpu-freq.sh" restore 2>&1)" >> "$OUT/environment.txt"
    fi
    [ $rc = 0 ] || log "FAILED rc=$rc"
}
trap cleanup EXIT

printf '%s\n' "namespace eq string $DOM agent eq string a07" "agent eq string a07" "kind eq string note" > "$OUT/q-dom.txt"
printf '%s\n' "kind eq string note" "agent eq string a07" > "$OUT/q-recent.txt"

# ---- property ----------------------------------------------------------------------------
case " $SERIES " in *" property "*)
    psys="fuse-none fuse-emul fuse-kernel fuse-user"; kopt=""
    [ -z "$KO" ] || { psys="$psys layer"; kopt="--ko '$KO' --query '$H/query'"; }
    x "mkdir -p '$LOWER/e10-prop' '$OUT/mnt-prop'"
    x "sh '$SRC/bench/e10/property.sh' --bin '$BIN' --lower '$LOWER/e10-prop' --mnt '$OUT/mnt-prop' --out '$OUT/property' --systems '$psys' $kopt"
    x "rm -rf '$LOWER/e10-prop'"
    log "property done" ;;
esac

# ---- the query data set, once ------------------------------------------------------------
case " $SERIES " in *" query "*|*" authz "*)
    TAG="scale=$SCALE_Q profile=$PROFILE seed=$SEED"
    if [ "$MODE" = dry ] || [ ! -e "$QL/.e10-dataset" ]; then
        x "mkdir -p '$QL' && [ -z \"\$(ls -A '$QL')\" ]"
        x "'$H/bench-gen' --seed $SEED --inodes $SCALE_Q --profile $PROFILE --out '$LOWER/e10q-p$PROFILE.manifest'"
        x "'$H/bench-load' --manifest '$LOWER/e10q-p$PROFILE.manifest' --target '$QL' --workload W1 --procs 4 --out '$OUT/w1-dataset'"
        x "chmod 0755 '$QL' && echo '$TAG' > '$QL/.e10-dataset' && sync"
    fi
    x "[ \"\$(cat '$QL/.e10-dataset')\" = '$TAG' ]" ;;
esac

# ---- query: W3, rotated order, fresh start of every system each repetition -----------------
case " $SERIES " in *" query "*)
    for s in $SYS_Q; do
        case $s in null*) continue ;; esac
        start "$s" "$QL"; first_query "$s"; equal "$s"; stop "$s"
    done
    [ "$MODE" != measure ] || x "echo \"cpu-freq fix: \$(sh '$SRC/bench/cpu-freq.sh' fix 2>&1)\" >> '$OUT/environment.txt'"
    n=$(echo "$SYS_Q" | wc -w)
    for r in $(seq "$REPS"); do
        order=$(rotate $((r % n)) "$SYS_Q")
        for s in $order; do
            start "$s" "$QL"
            case $s in null*) ;; *) first_query "$s" ;; esac
            w3 "$s" "$OUT/query/warmup/$s/rep$r"
            c0=$(daemon_cpu)
            w3 "$s" "$OUT/query/$s/rep$r"
            x "echo 'series=query rep=$r system=$s daemon_ticks='\$((\$(daemon_cpu) - $c0)) >> '$OUT/cpu.txt'"
            stop "$s"
        done
        x "echo 'rep=$r order=[$order] loadavg=['\"\$(cut -d' ' -f1-3 /proc/loadavg)\"']' >> '$OUT/runs.txt'"
        log "query rep $r ($order)"
    done ;;
esac

# ---- authz: the same shapes, homogeneous and in fallback --------------------------------------
case " $SERIES " in *" authz "*)
    x "mkdir -p '$QL/$DOM/e10a-fb' && [ -z \"\$(ls -A '$QL/$DOM/e10a-fb')\" ]"
    for r in $(seq "$REPS"); do
        for s in $(rotate $((r % $(echo "$SYS_A" | wc -w))) "$SYS_A"); do
            for m in homogeneous fallback; do
                start "$s" "$QL"; first_query "$s"
                t=$(target "$s" "$QL")
                [ $m = homogeneous ] || x "chmod 0750 '$t/$DOM/e10a-fb' && chmod 0755 '$t/$DOM/e10a-fb'"
                w3 "$s" "$OUT/authz/warmup/$s-$m/rep$r"
                w3 "$s" "$OUT/authz/$s-$m/rep$r"
                stop "$s"
            done
        done
        log "authz rep $r"
    done
    x "rmdir '$QL/$DOM/e10a-fb'" ;;
esac

# ---- perf: W1, W2, W4 against the bare lower ----------------------------------------------
case " $SERIES " in *" perf "*)
    x "'$H/bench-gen' --seed $SEED --inodes $SCALE_P --profile $PROFILE --out '$OUT/perf.manifest'"
    n=$(echo "$SYS_P" | wc -w)
    for r in $(seq "$REPS"); do
        for s in $(rotate $((r % n)) "$SYS_P"); do
            sub=e10p-$s-r$r
            x "mkdir -p '$LOWER/$sub' && chmod 0777 '$LOWER/$sub'"
            start "$s" "$LOWER/$sub"
            t=$(target "$s" "$LOWER/$sub")
            d=$OUT/perf/$s/rep$r
            x "mkdir -p '$d'"
            c0=$(daemon_cpu)
            for w in W1 W2 W4; do
                x "'$H/bench-load' --manifest '$OUT/perf.manifest' --target '$t' --workload $w --procs 4 --out '$d/$(echo $w | tr 'W' 'w')'"
            done
            x "echo 'series=perf rep=$r system=$s daemon_ticks='\$((\$(daemon_cpu) - $c0)) >> '$OUT/cpu.txt'"
            stop "$s"
            x "rm -rf '${LOWER:?}/$sub'"
        done
        log "perf rep $r"
    done ;;
esac

# ---- the end ------------------------------------------------------------------------------
if [ "$MODE" = dry ]; then
    echo "E10_DRYRUN_OK steps=$N plan=$OUT/plan.txt"
    exit 0
fi
echo "loadavg after: $(cat /proc/loadavg)" >> "$OUT/environment.txt"
empty=$(find "$OUT/query" "$OUT/authz" "$OUT/perf" -name '*.rec' -size 0 2>/dev/null | head -n 1)
[ -z "$empty" ] || fail "empty record file $empty"
if [ "$MODE" = smoke ]; then
    log "E10_SMOKE_PASS (functional only: the times of a smoke run are not results)"
else
    log "E10_MEASURE_DONE: bench/compare.py per series, system pair, shape and operation (plan §7)"
fi
