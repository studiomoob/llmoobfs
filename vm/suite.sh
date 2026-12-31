#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# MoobFS layer test suite, shared by the Debian initramfs harness (vm/init) and the
# KASAN/lockdep harness (vm/kasan-guest.sh). The caller sets:
#   BIN        directory with layer, fsx, query, ipc, moobfs-*, replay-log, moobfs_layer.ko
#   TOOLS      directory with git, sqlite3, dmsetup, mke2fs, e2fsck, debugfs, setfacl, getfacl
#   MODS       optional directory with lower-fs modules and an "order" file
#   DEV_EXT4 DEV_BTRFS DEV_XFS   block devices carrying the prepared lower filesystems
#   DEV_SCRATCH DEV_LOG          blank block devices for dm-log-writes and dm-flakey
# and a fail() function. LOWER and LAYER (mount points) default to /lower and /mnt/layer.
# Prints MOOBFS_LAYER_PASS and MOOBFS_ACCEPTANCE_PASS on success.
# MOOB_ONLY (optional) runs only the named steps, for development:
#   ext4 btrfs xfs      everything of run_lower for that lower filesystem
#   demo clients powerloss ioerror reserve
#   casefold            a casefolded lower directory and lower root are refused (issue #95)
#   faults              only under the KASAN harness: the fault-injection block of kasan-guest.sh
#   fallbackfault       only under the KASAN harness: a chmod whose domain note cannot be stored
#                       still hides what the caller cannot reach (0083 E, journal 0283)
#   buildrace           the first query on a domain racing with writes to it (journal 0098)
#   hookrace            a build ending inside a rename hook, an unlink of one name during its
#                       reading, and a rename over that name during its reading (findings F1
#                       and F2 of the TLA+ model, journal 0266)
#   deeptree            names more than 64 components below the mount root are left out of a
#                       domain's index: a chmod or a value change there is never answered
#                       stale (finding R2-1, journals 0156 and 0276)
#   samedir             a same-directory rename during the scan's reading of the file: the record
#                       keeps the new name, not the listing's (finding R2-2, journal 0276)
#   longpath            a name longer than a page and than PATH_MAX is answered the same after a
#                       build and after a write through the layer (V3, journals 0332 and 0335)
#   attrlist            a file whose attribute list exceeds 64 KiB, on btrfs and XFS: moobfs-check
#                       reports it and the index leaves it out (finding R2-12, journal 0276)
#   release             built domains released by the budget and by the shrinker (journal 0101)
#   sqlext              the moobfs SQLite virtual table against an ordinary table (journal 0108)
#   permmatrix          QUERY2 against the lower's own permission decision, random modes (0116)
#   permchurn           seeded chmod, chown, setfacl, rename, link and unlink through the layer
#                       between QUERY2 calls, from several uids, some during a build, against
#                       the lower's own permission decision (S15, journal 0250);
#                       MOOB_PERMCHURN=SEEDS,STEPS[,FIRST] (default 6,24,1) for a longer run
#   selfcheck           the permchurn workload with the index self-check on (S16, ADR-0033):
#                       every record compared with the lower after each update and each build;
#                       MOOB_SELFCHECK=1 turns it on for the whole suite instead (journal 0271)
#   permgaps            decisive search, truncation, directory and encoding checks (0172)
#   rootpath            a domain directory renamed while a build waits to start (issue #110)
#   overbudget          builds over the budget while other domains are built (issue #111)
#   memcg               account a retained QUERY2 buffer to the calling memory cgroup (#116)
#   buildcost           bounded unprivileged first-build and post-rename cost probe (#118)
#   buildcostlarge      optional 7500-file scale of the same probe (not in the full suite)
#   builddenial         optional 17000-file cold QUERY2 cost with/without work cap
#   mountscale          optional mount and unmount time and memory over 100 to 200,100 files,
#                       with and without noindex, and the first query of a domain over
#                       index_build_work (S9, journal 0235); formats the ext4 disk
#   buildclient         optional 6000-file, six-attribute domain shape from client scale
#   buildcostevict      optional two-uid budget probe: the second uid lends the first one's room
#                       back, since that domain is over its share (ADR-0021, ADR-0027)
#   buildlimit          optional QUERY2 work and admission limit regression (#118)
#   buildwork           optional per-mount query-build work policy regression (#118)
#   buildtime           optional build CPU-time budget and elapsed backstop (#118, ADR-0031)
#   buildmoved          optional cumulative work across a moved-directory rescan (#118)
#   walklatency         optional: a real-time probe on CPU 0 is not held off by the index walks
#                       of a domain release and of the unmount, which give the CPU away between
#                       names and inodes (0114 item 6, journals 0120 and 0289); formats the
#                       scratch disk; meaningful only without forced preemption
#   walkname            optional: the same probe while a domain release frees 300,000 entries
#                       of one index name, which it now does giving the CPU away between them
#                       (V2, journals 0332 and 0335); formats the scratch disk; fails with no
#                       verdict on a kernel with forced preemption
#   stall               a FUSE mount that never answers, inside a checked domain (journal 0116)
#   dirstall            a reader stalled in getdents64 of a checked domain's directory, by a
#                       userfaultfd fault in its buffer (finding V-c of journal 0114, journal 0278)
#   lowerro             a read-only, frozen or idmapped lower mount (journal 0117)
#   multimode           the operation script of tests/multimode.c on the plain lower, through
#                       the layer and over a read-only lower, compared (E4, vm/suite-multimode.sh)
#   stackcve            the CVE classes of stacked filesystems: privileged attributes, changes
#                       behind the layer, a user-namespace root, stacking depth (roadmap E3,
#                       journal 0330; vm/suite-stackcve.sh)
#   stackcverm          caprm, the regression test of journal 0334; part of stackcve since
#                       2026-12-30 (journal 0402), or alone when named (vm/suite-stackcve.sh)
#   bigdir              a domain built from a directory larger than one read batch (journal 0120)
#   xattrread           a listed typed value that fails getxattr must fail a build or invalidate
#                       a built domain; an attribute removed between list/get is skipped
#   domainrecs          removed domain directories leave no record and no fallback mark (#113)
#   domainreuse         domain directories and files removed on the lower and their inode numbers
#                       reused: the new ones are not answered from the removed ones' index
#   minacl              minimal access ACLs planted with debugfs: the kernel, moobfs-index,
#                       moobfs-check and the Python scan agree on which ones are extended (0222)
#   ixlock              inodes with and without an index record are instantiated and evicted
#                       without waiting for the index lock held by a build (issue #117)
#   dcname              a result whose inode is in memory is named from the dentry cache: of
#                       two hard links, the one the layer has in memory (journal 0295)
#   fairshare           a uid over its share of index_budget lends room to a uid under its own,
#                       and a uid within its share keeps its domain (ADR-0027)
#   limits              S9 caps hit: a domain larger than index_budget, retained QUERY2 buffers
#                       and a build in a limited memory cgroup refused with ENOMEM, another uid
#                       answered meanwhile (journal 0235)
#   diag                G2 diagnostics: moobfs query says whether an ENOMEM came from the index
#                       budget or from the memory.max of an ancestor cgroup, and moobfs diagnose
#                       reports the limits that apply, as a user and as root (journal 0243)
#   landlock            the moobfs CLI under a Landlock sandbox that cannot read
#                       /proc/self/mountinfo answers as without it (issue #167)
#   sandboxquery        documented behavior for sandbox authors (ADR-0053 option A, journal
#                       0346): QUERY2 and QUERY3 name and give values of files Landlock refuses
#                       to open; mounts inside a domain hide files only from per-result answers;
#                       a seccomp filter refuses the query ioctls with EPERM
#   pylib               the Python library's kernel and scan backends give equal answers (C5),
#                       and its query forms equal a brute-force oracle (E11, journal 0341;
#                       its reduced mode under the sanitizer harness, MOOBFS_FORMS_MODE=full
#                       for the whole run), and publish(replace=True) through the layer keeps
#                       a narrower mode, owner and ACL (journal 0387; its MoobStore case only
#                       when MOOB_PYTHON names an interpreter with langgraph); needs python3 in
#                       the guest, so it runs under KASAN and not in vm-test
#   e5repro             only when named: the reproducers of the E5 pilot's candidates (journal
#                       0332), control on the lower and the same operation through the layer,
#                       one E5_<ID>_(NOT_)REPRODUCED line each (vm/suite-e5repro.sh);
#                       formats the scratch disk; MOOB_E5V2=FILES,LIMIT_MS,MIN_MS,IDLE_S
#   setflcopy           copy_file_range and FICLONE after F_SETFL cleared O_APPEND answer
#                       through the layer as on the lower (tests/setfl-copy.c, journal 0334)
#   e5p1                regression test of journal 0334 (vm/suite-e5fix.sh):
#                       truncation of a file a running program was executed from, ETXTBSY
#                       through the layer as on the lower
#   e5p2                regression test of journal 0334 (same file): append-only set on the
#                       lower behind a cached layer inode, refused through the layer as on it
#   pathlsm             hypothesis H5 (journal 0349): on ext4, btrfs and XFS, QUERY2, QUERY2_BATCH
#                       and QUERY3 name, with their values, files below a subdirectory Landlock
#                       denies (neither listable nor readable), homogeneous and in fallback;
#                       mode bits do remove a file
#   hidingmount         hypothesis H4 (journal 0350): on ext4, btrfs and XFS, in a private mount
#                       namespace, a tmpfs or an InaccessiblePaths=-like bind over a subdirectory
#                       of a domain does not bound a homogeneous answer (R1) and does bound a
#                       fallback one; a mount over the domain directory or above it hides it
#   pylib               the Python library's kernel and scan backends give equal answers (C5);
#                       needs python3 in the guest, so it runs under KASAN and not in vm-test
#   scopedquery         roadmap E14 (ADR-0054, journal 0354): QUERY2, QUERY2_BATCH and QUERY3 with
#                       MOOB_QUERY2_F_SCOPED on ext4, btrfs and XFS: invalid inputs, authorization,
#                       Landlock, a bind mount of the scope, mounts below it, equivalence with the
#                       filtered unflagged answer and with moobfs-index on random trees, and the
#                       RENAME_EXCHANGE race of the ADR
#   behindchange        a chmod and a value change made on the lower behind the layer do not reach
#                       a built domain's answers until a remount or a directory rename builds it
#                       again (H3 of the security property, ROADMAP E12, journal 0348)
#   checkerror          ADR-0065 (journal 0392): an I/O error from the lower while a query checks a
#                       candidate (dm error segments on ext4, the whole device on btrfs and XFS):
#                       EIO where the caller is entitled (a scoped query on a homogeneous
#                       domain), left out with a root-only tracepoint elsewhere, the same reply
#                       for a value the caller may not see and for none; stale paths stay silent
#   queryreport         ADR-0063 feature 1 (journal 0393): MOOB_QUERY2_F_REPORT on ext4, btrfs and
#                       XFS: invalid inputs, and MOOB_QUERY2_OUT_UNEVALUATED set exactly while the
#                       domain holds a file that fails the homogeneity rule, across chmod, ACLs,
#                       chown, hard links, renames, unlink, attribute removal, fallback and a
#                       remount; the same reply for a value the caller may not read and for none
#   crossmachine        only when named: lower trees and an M1 image written on another machine
#                       (vm/cross-machine.sh, MOOB_CROSS in vm/run.sh) read the same here
#                       (journal 0280); never part of the full suite
# A run with MOOB_ONLY ends in MOOBFS_ONLY_PASS, never in the two markers above, so it cannot
# be taken for a complete run.
set -u
# Capture the producer status before displaying its output: POSIX pipelines return
# the last command's status. A failed log read also makes the check fail.
run_logged() (
    log=$1; shift
    rc=0
    "$@" > "$log" || rc=$?
    cat "$log" || return 1
    return "$rc"
)
want() {
    # with MOOB_SELFCHECK=1, the self-check's counts where each step begins (journal 0271)
    [ "${MOOB_SELFCHECK:-0}" = 1 ] && [ -r /sys/module/moobfs_layer/parameters/selfcheck_counts ] &&
        echo "selfcheck at $1: $(cat /sys/module/moobfs_layer/parameters/selfcheck_counts)"
    [ -z "${MOOB_ONLY:-}" ] && return 0
    case " $MOOB_ONLY " in *" $1 "*) return 0 ;; esac
    return 1
}
for step in ${MOOB_ONLY:-}; do
    case "$step" in ext4|btrfs|xfs|demo|clients|powerloss|ioerror|reserve|casefold|faults|buildrace|hookrace|deeptree|samedir|attrlist|release|sqlext|permmatrix|permchurn|selfcheck|permgaps|rootpath|overbudget|memcg|buildcost|buildcostlarge|builddenial|buildclient|buildcostevict|buildlimit|buildwork|buildtime|buildmoved|walklatency|stall|dirstall|lowerro|bigdir|xattrread|domainrecs|domainreuse|minacl|pylib|ixlock|dcname|fairshare|limits|diag|mountscale|landlock|sandboxquery|crossmachine|fallbackfault|mounthide|paramperm|renamewin|stalebit|refusedrecs|fbchunk|ixyield|fuseflush|multimode|stackcve|stackcverm|e5repro|e5p1|e5p2|setflcopy|walkname|behindchange|pathlsm|hidingmount|scopedquery|longpath|checkerror|queryreport) ;; *) fail "unknown MOOB_ONLY step $step" ;; esac
done
LOWER=${LOWER:-/lower}
LAYER=${LAYER:-/mnt/layer}
mkdir -p "$LOWER" "$LAYER" /tmp
# Phases 2a/2b: memory layer stacked over ext4, btrfs and XFS (virtio disks vda, vdb, vdc; on
# s390x found by serial, below).
# shellcheck disable=SC2153   # MODS comes from the environment (vm/init, vm/kasan-guest.sh)
if [ -f "$MODS/order" ]; then while read -r m; do insmod "$MODS/$m" || fail "lower module $m"; done < "$MODS/order"; fi
# Disks that carry a serial (only the s390x guest of vm/in-container.sh, journal 0280) are found
# by it: there the CCW disks finish probing in any order. Without serials nothing changes.
for b in /sys/block/vd*; do
    case "$(cat "$b/serial" 2>/dev/null)" in
        moob-ext4) DEV_EXT4=/dev/${b##*/} ;;
        moob-btrfs) DEV_BTRFS=/dev/${b##*/} ;;
        moob-xfs) DEV_XFS=/dev/${b##*/} ;;
        moob-scratch) DEV_SCRATCH=/dev/${b##*/} ;;
        moob-log) DEV_LOG=/dev/${b##*/} ;;
    esac
done
insmod "$BIN/moobfs_layer.ko" || fail layer-module
# S16 (ADR-0033, journal 0271): MOOB_SELFCHECK=1 runs the whole suite with the self-check on.
sc_param=/sys/module/moobfs_layer/parameters/selfcheck
sc_field() { sed -n "s/.*$1=\([0-9]*\).*/\1/p" /sys/module/moobfs_layer/parameters/selfcheck_counts; }
# the kinds of difference logged so far, with their counts (the log is rate-limited)
sc_kinds() { dmesg | sed -n 's/.*selfcheck: ino [0-9]*: //p' | sort | uniq -c; }
case "${MOOB_SELFCHECK:-}" in
    ''|0) MOOB_SELFCHECK=0 ;;
    1) echo 1 > "$sc_param" || fail selfcheck-on ;;
    *) fail "MOOB_SELFCHECK must be 0 or 1" ;;
esac
mount -t moobfs_layer none "$LAYER" && fail layer-mount-without-lower
mount -t moobfs_layer -o lower=/nonexistent none "$LAYER" && fail layer-mount-bad-lower
# moobfs query --values (QUERY3 in the CLI, journal 0322): rebuilds /tmp/cv.txt, the CLI's
# "path<TAB>value..." lines, from moobfs-attr get on the lower directory $1 for the names that
# follow; a raw, invalid or missing attribute is an empty field, as the index never holds it.
cli_values_oracle() {
    cvd=$1; shift
    cvt=$(printf '\t')
    : > /tmp/cvo.txt
    while IFS= read -r cvl; do
        cvp=${cvl%%"$cvt"*}
        cvo=$cvp
        for cvn in "$@"; do
            cvv=$("$BIN/moobfs-attr" get "$cvd/$cvp" "$cvn" 2>/dev/null) &&
                [ "$(printf '%s' "$cvv" | cut -f2)" != raw ] &&
                cvv=$(printf '%s' "$cvv" | cut -f3-) || cvv=
            cvo="$cvo$cvt$cvv"
        done
        printf '%s\n' "$cvo" >> /tmp/cvo.txt
    done < /tmp/cv.txt
    [ -s /tmp/cv.txt ] && cmp -s /tmp/cv.txt /tmp/cvo.txt ||
        { echo "cli:"; cat /tmp/cv.txt; echo "getxattr:"; cat /tmp/cvo.txt; return 1; }
}
run_lower() {
    fs=$1; dev=$2; reflink=$3
    mount -t "$fs" "$dev" "$LOWER" || fail "lower-mount-$fs"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "layer-mount-$fs"
    grep -q 'moobfs_layer' /proc/mounts || fail "layer-proc-mounts-$fs"
    mount -t moobfs_layer -o lower="$LAYER" none /mnt && fail "layer-stack-on-itself-$fs"
    # names changed on the lower behind the layer are looked up again (V4/M5, journal 0276)
    "$BIN/layer" behind "$LAYER" "$LOWER" || fail "layer-behind-$fs"
    "$BIN/layer" "$LAYER" "$LOWER" "$reflink" links || fail "layer-tests-$fs"
    "$BIN/fcntl-flags" "$LAYER/fcntl-flags" || fail "fcntl-flags-$fs"
    rm "$LAYER/fcntl-flags" || fail "fcntl-flags-cleanup-$fs"
    # fadvise, readahead, statx fields, drop_inode, F_SETFL O_NOATIME act as on the lower
    # (issue #115, journal 0224); prints PASSTHROUGH_PASS and removes its files
    "$BIN/passthrough" "$LAYER" "$LOWER" || fail "passthrough-$fs"
    # every refusal of a typed attribute write with its errno, and the limit of 64 per file,
    # paths a syzkaller seed reaches poorly (journal 0141); prints TYPED_LIMITS_PASS
    "$BIN/layer" typed "$LAYER" "$LOWER" || fail "typed-limits-$fs"
    # typed attribute tools: write through the layer, check the lower tree
    echo memo > "$LAYER/typed.md" || fail "typed-create-$fs"
    "$BIN/moobfs-attr" set "$LAYER/typed.md" kind string decision || fail "attr-set-$fs"
    "$BIN/moobfs-attr" set "$LAYER/typed.md" created time 1760000000000000000 || fail "attr-time-$fs"
    "$BIN/moobfs-attr" set "$LAYER/typed.md" pinned bool true || fail "attr-bool-$fs"
    "$BIN/moobfs-attr" set "$LAYER/typed.md" score double 0.5 || fail "attr-double-$fs"
    [ "$("$BIN/moobfs-attr" get "$LAYER/typed.md" kind)" = "$(printf 'kind\tstring\tdecision')" ] || fail "attr-get-$fs"
    [ "$("$BIN/moobfs-attr" list "$LOWER/typed.md" | wc -l)" -eq 4 ] || fail "attr-list-lower-$fs"
    "$BIN/moobfs-attr" set "$LAYER/typed.md" Bad string x 2>/dev/null && fail "attr-badname-accepted-$fs"
    "$BIN/moobfs-check" "$LOWER" > /tmp/check.json || fail "check-clean-$fs"
    grep -q '"problem_count": 0' /tmp/check.json || fail "check-count-$fs"
    # plant an invalid encoding directly on the lower tree: the checker must flag it
    "$BIN/moobfs-attr" rawset "$LOWER/typed.md" broken 0402 || fail "rawset-lower-$fs"
    "$BIN/moobfs-check" "$LOWER" > /tmp/check.json; [ $? -eq 2 ] || fail "check-detects-$fs"
    grep -q 'payload is not a valid value' /tmp/check.json || fail "check-reason-$fs"
    "$BIN/moobfs-attr" get "$LAYER/typed.md" broken >/dev/null; [ $? -eq 2 ] || fail "attr-get-invalid-$fs"
    "$BIN/moobfs-attr" rm "$LAYER/typed.md" broken || fail "attr-rm-$fs"
    "$BIN/moobfs-check" "$LOWER" > /dev/null || fail "check-clean-again-$fs"
    rm "$LAYER/typed.md" || fail "typed-rm-$fs"
    # index and QUERY: the kernel answer must equal the user-space oracle on the lower tree
    same_query() {
        "$BIN/query" "$LAYER" "$@" > /tmp/k.txt || return 1
        "$BIN/moobfs-index" "$LOWER" "$@" > /tmp/o.txt || return 1
        cmp -s /tmp/k.txt /tmp/o.txt || { echo "kernel:"; cat /tmp/k.txt; echo "oracle:"; cat /tmp/o.txt; return 1; }
    }
    mkdir -p "$LAYER/q/sub" || fail "q-mkdir-$fs"
    for i in 1 2 3 4 5; do
        echo "memory $i" > "$LAYER/q/f"$i
        "$BIN/moobfs-attr" set "$LAYER/q/f"$i score int64 $((i * 10)) || fail "q-score-$fs"
    done
    "$BIN/moobfs-attr" set "$LAYER/q/f1" kind string decision || fail "q-kind-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f2" kind string note || fail "q-kind-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f3" kind string decided || fail "q-kind-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f4" kind string note || fail "q-kind-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/sub" kind string folder || fail "q-kind-dir-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f2" pinned bool true || fail "q-pinned-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f5" pinned bool false || fail "q-pinned-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f3" weight double 0.75 || fail "q-double-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f4" weight double -2.5 || fail "q-double-$fs"
    "$BIN/moobfs-attr" set "$LAYER/q/f1" raw raw deadbeef || fail "q-raw-$fs"
    same_query kind eq string decision || fail "query-eq-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 1 ] && grep -q 'q/f1$' /tmp/k.txt || fail "query-eq-content-$fs"
    same_query kind eq string note score ge int64 40 || fail "query-and-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 1 ] && grep -q 'q/f4$' /tmp/k.txt || fail "query-and-content-$fs"
    # Index findings of the inspection of 2026-10-13 (journal 0083), in a directory of their own.
    mkdir -p "$LAYER/insp" || fail "insp-mkdir-$fs"
    echo v > "$LAYER/insp/victim" && echo m > "$LAYER/insp/mover" || fail "insp-create-$fs"
    "$BIN/moobfs-attr" set "$LAYER/insp/victim" rk string victim || fail "insp-attr-$fs"
    "$BIN/moobfs-attr" set "$LAYER/insp/mover" rk string mover || fail "insp-attr-$fs"
    # a rename over an indexed file removes the replaced file from the index
    "$BIN/query" "$LAYER" build || fail "insp-build-$fs"   # counters cover built domains only (ADR-0012)
    n0=$("$BIN/query" "$LAYER" info | sed -n 's/.* inodes=\([0-9]*\).*/\1/p')
    mv "$LAYER/insp/mover" "$LAYER/insp/victim" || fail "insp-rename-$fs"
    n1=$("$BIN/query" "$LAYER" info | sed -n 's/.* inodes=\([0-9]*\).*/\1/p')
    [ -n "$n0" ] && [ "$n1" -eq $((n0 - 1)) ] || { echo "inodes $n0 -> $n1"; fail "insp-rename-over-count-$fs"; }
    same_query rk eq string victim || fail "insp-rename-over-$fs"
    [ ! -s /tmp/k.txt ] || fail "insp-rename-over-stale-$fs"
    same_query rk eq string mover || fail "insp-rename-mover-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 1 ] && grep -q 'insp/victim$' /tmp/k.txt || fail "insp-rename-mover-content-$fs"
    # a typed value replaced by a raw one is no longer found
    "$BIN/moobfs-attr" set "$LAYER/insp/victim" tr string typed || fail "insp-typed-$fs"
    same_query tr eq string typed || fail "insp-typed-query-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 1 ] || fail "insp-typed-count-$fs"
    "$BIN/moobfs-attr" set "$LAYER/insp/victim" tr raw c0ffee || fail "insp-raw-$fs"
    same_query tr eq string typed || fail "insp-raw-over-typed-$fs"
    [ ! -s /tmp/k.txt ] || fail "insp-raw-over-typed-stale-$fs"
    # a name longer than the result field is returned cut and marked, not dropped
    deep=$(head -c 120 /dev/zero | tr '\0' d)
    mkdir -p "$LAYER/insp/$deep/$deep/$deep" && echo l > "$LAYER/insp/$deep/$deep/$deep/leaf" || fail "insp-deep-$fs"
    "$BIN/moobfs-attr" set "$LAYER/insp/$deep/$deep/$deep/leaf" lp string deep || fail "insp-deep-attr-$fs"
    "$BIN/query" "$LAYER" lp eq string deep > /tmp/k.txt || fail "insp-deep-query-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 1 ] && grep -q '(truncated)$' /tmp/k.txt || { cat /tmp/k.txt; fail "insp-deep-truncated-$fs"; }
    # moobfs-check --domain-depth lists the files QUERY2 would leave out, with the reason
    mkdir -p "$LAYER/insp/lo/dom/open" "$LAYER/insp/lo/dom/shut" && chmod 755 "$LAYER/insp/lo" "$LAYER/insp/lo/dom" "$LAYER/insp/lo/dom/open" || fail "lo-mkdir-$fs"
    chmod 700 "$LAYER/insp/lo/dom/shut" || fail "lo-chmod-$fs"
    for f in dom/open/in.md dom/shut/hidden.md dom/open/linked.md top.md; do
        echo x > "$LAYER/insp/lo/$f" && chmod 644 "$LAYER/insp/lo/$f" && "$BIN/moobfs-attr" set "$LAYER/insp/lo/$f" lo string v || fail "lo-file-$f-$fs"
    done
    ln "$LAYER/insp/lo/dom/open/linked.md" "$LAYER/insp/lo/dom/open/second-name.md" || fail "lo-link-$fs"
    "$BIN/moobfs-check" --domain-depth 1 "$LOWER/insp/lo" > /tmp/lo.json || { cat /tmp/lo.json; fail "lo-check-status-$fs"; }
    grep -q '"left_out_count": 4' /tmp/lo.json || { cat /tmp/lo.json; fail "lo-count-$fs"; }
    grep -q '"path": "dom/shut/hidden.md", "reason": "directory dom/shut: more private than the domain directory"' /tmp/lo.json || { cat /tmp/lo.json; fail "lo-private-dir-$fs"; }
    grep -q '"path": "dom/open/linked.md", "reason": "has more than one hard link"' /tmp/lo.json || fail "lo-hardlink-$fs"
    grep -q '"path": "top.md", "reason": "above every domain directory"' /tmp/lo.json || fail "lo-above-$fs"
    grep -q '"path": "dom/open/in.md"' /tmp/lo.json && { cat /tmp/lo.json; fail "lo-listed-a-queryable-file-$fs"; }
    "$BIN/moobfs-check" "$LOWER/insp/lo" | grep -q left_out && fail "lo-listed-without-option-$fs"
    rm -rf "$LAYER/insp" || fail "insp-cleanup-$fs"
    same_query lp eq string deep || fail "insp-cleanup-query-$fs"
    [ ! -s /tmp/k.txt ] || fail "insp-cleanup-stale-$fs"
    same_query kind prefix string dec || fail "query-prefix-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 2 ] || fail "query-prefix-count-$fs"
    same_query score gt int64 20 || fail "query-gt-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 3 ] || fail "query-gt-count-$fs"
    same_query score lt int64 0 || fail "query-empty-$fs"
    [ ! -s /tmp/k.txt ] || fail "query-empty-count-$fs"
    # one attribute name holding several types across files: the scan seeks to the first
    # candidate and stops after the last one, so every op must still equal the oracle when
    # entries of other types sit before and after the term's run in the tree
    i=0
    for v in "string b" "string ba" "string bz" "string c" "string a" "int64 5" "int64 -3" "int64 5" "double 1.5" "double -2.25" "bool true" "bool false" "time 100" "time 50"; do
        i=$((i + 1)); : > "$LAYER/q/m"$i
        # shellcheck disable=SC2086
        $BIN/moobfs-attr set $LAYER/q/m$i mix $v || fail "q-mix-set-$i-$fs"
    done
    for t in "eq string b" "prefix string b" "prefix string bz" "prefix string x" "lt string c" "le string ba" "gt string b" "ge string bz" \
             "eq int64 5" "lt int64 5" "le int64 5" "gt int64 -3" "ge int64 -3" "gt int64 100" "lt int64 -10" \
             "eq double 1.5" "lt double 0" "ge double -2.25" "eq bool true" "lt bool true" "gt time 50" "le time 100" "exists - -"; do
        # shellcheck disable=SC2086
        same_query mix $t || fail "query-mix-$t-$fs"
    done
    [ "$("$BIN/query" "$LAYER" mix eq int64 5 | wc -l)" -eq 2 ] || fail "query-mix-eq-count-$fs"
    [ "$("$BIN/query" "$LAYER" mix prefix string b | wc -l)" -eq 3 ] || fail "query-mix-prefix-count-$fs"
    [ "$("$BIN/query" "$LAYER" mix exists - - | wc -l)" -eq 14 ] || fail "query-mix-exists-count-$fs"
    rm -f "$LAYER/q/m"* || fail "q-mix-cleanup-$fs"
    same_query pinned exists - - || fail "query-exists-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 2 ] || fail "query-exists-count-$fs"
    same_query pinned eq bool true || fail "query-bool-$fs"
    same_query weight lt double 0 || fail "query-double-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 1 ] && grep -q 'q/f4$' /tmp/k.txt || fail "query-double-content-$fs"
    same_query kind eq string folder || fail "query-dir-$fs"
    grep -q 'q/sub$' /tmp/k.txt || fail "query-dir-content-$fs"
    "$BIN/query" "$LAYER" raw exists - - > /tmp/k.txt || fail "query-raw-$fs"
    [ ! -s /tmp/k.txt ] || fail "query-raw-not-indexed-$fs"
    "$BIN/query" "$LAYER" invalid || fail "query-invalid-$fs"
    "$BIN/query" "$LAYER" build || fail "query-build-$fs"
    "$BIN/query" "$LAYER" info > /tmp/info.txt || fail "query-info-$fs"
    grep -q "lower=$fs" /tmp/info.txt || fail "query-info-lower-$fs"
    grep -q 'entries=1[0-9] inodes=6' /tmp/info.txt || { cat /tmp/info.txt; fail "query-info-counts-$fs"; }
    # updates: rename, directory rename, unlink and removexattr are reflected
    mv "$LAYER/q/f1" "$LAYER/q/g1" || fail "q-rename-$fs"
    same_query kind eq string decision || fail "query-renamed-$fs"
    grep -q 'q/g1$' /tmp/k.txt || fail "query-renamed-path-$fs"
    mv "$LAYER/q" "$LAYER/r" || fail "q-dir-rename-$fs"
    same_query kind eq string decision || fail "query-dir-renamed-$fs"
    grep -q 'r/g1$' /tmp/k.txt || fail "query-dir-renamed-path-$fs"
    rm "$LAYER/r/f2" || fail "q-unlink-$fs"
    same_query kind eq string note || fail "query-unlinked-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 1 ] || fail "query-unlinked-count-$fs"
    "$BIN/moobfs-attr" rm "$LAYER/r/f4" kind || fail "q-removexattr-$fs"
    same_query kind eq string note || fail "query-removexattr-$fs"
    [ ! -s /tmp/k.txt ] || fail "query-removexattr-count-$fs"
    # remount rebuilds the index from the lower tree
    umount "$LAYER" || fail "q-umount-$fs"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "q-remount-$fs"
    same_query score ge int64 10 || fail "query-after-remount-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 4 ] || fail "query-after-remount-count-$fs"
    same_query kind eq string decision || fail "query-after-remount-eq-$fs"
    grep -q 'r/g1$' /tmp/k.txt || fail "query-after-remount-path-$fs"
    # moobfs CLI (roadmap C4): without domains the mount root answers the mount-wide QUERY
    "$BIN/moobfs" query --ino "$LAYER" score ge int64 10 > /tmp/k.txt || fail "cli-v1-$fs"
    "$BIN/moobfs-index" "$LOWER" score ge int64 10 > /tmp/o.txt || fail "cli-v1-oracle-$fs"
    cmp -s /tmp/k.txt /tmp/o.txt || { cat /tmp/k.txt /tmp/o.txt; fail "cli-v1-mismatch-$fs"; }
    [ "$(wc -l < /tmp/k.txt)" -eq 4 ] || fail "cli-v1-count-$fs"
    "$BIN/moobfs" query "$LAYER/r" score ge int64 10 > /dev/null 2> /tmp/e.txt; [ $? -eq 69 ] || fail "cli-v1-subdir-status-$fs"
    grep -q 'domains are off' /tmp/e.txt || { cat /tmp/e.txt; fail "cli-v1-subdir-message-$fs"; }
    # the mount-wide QUERY has no projection: the CLI reads --values with getxattr
    "$BIN/moobfs" query --values score,kind,nosuch "$LAYER" score ge int64 10 > /tmp/cv.txt || fail "cli-v1-values-$fs"
    cli_values_oracle "$LOWER" score kind nosuch || fail "cli-v1-values-mismatch-$fs"
    umount "$LAYER" || fail "q-umount2-$fs"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0,noindex none "$LAYER" || fail "q-noindex-mount-$fs"
    "$BIN/query" "$LAYER" score ge int64 10 > /tmp/noindex.txt 2>&1 && fail "query-noindex-answered-$fs"
    grep -q 'Operation not supported' /tmp/noindex.txt || { cat /tmp/noindex.txt; fail "query-noindex-errno-$fs"; }
    [ "$("$BIN/query" "$LAYER" q2errno kind exists x x)" = "q2 95" ] || fail "query2-noindex-errno-$fs"   # EOPNOTSUPP
    "$BIN/moobfs" query "$LAYER" score ge int64 10 > /dev/null 2> /tmp/e.txt; [ $? -eq 69 ] || fail "cli-noindex-status-$fs"
    grep -q 'index of this mount is off' /tmp/e.txt || { cat /tmp/e.txt; fail "cli-noindex-message-$fs"; }
    f=$("$BIN/query" "$LAYER" info | sed -n 's/.* flags=\([0-9a-fx]*\) .*/\1/p')
    [ -n "$f" ] && [ $(( f & 2 )) -ne 0 ] || fail "query-noindex-flag-$fs"   # MOOB_FLAG_INDEX_OFF
    umount "$LAYER" || fail "q-umount3-$fs"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0,index_budget=1M none "$LAYER" || fail "q-budget-mount-$fs"
    same_query score ge int64 10 || fail "query-budget-$fs"
    umount "$LAYER" || fail "q-umount4-$fs"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "q-remount-final-$fs"
    # a v1 QUERY from an ordinary user with a bad request is refused before anything is built
    # (journal 0105): before, with domain_depth=0, it built the whole index first
    [ "$("$BIN/query" --uid 1001 "$LAYER" v1bad)" = "q1 22" ] || fail "v1-bad-request-$fs"
    [ "$("$BIN/query" "$LAYER" info | sed -n 's/^domains_built=\([0-9]*\) .*/\1/p')" = 0 ] || fail "v1-bad-request-built-$fs"
    # a typed attribute on a write-only file, set by its owner: the lower accepts it, so must the
    # layer (review item 7, journal 0120)
    : > "$LAYER/wo.md" && chown 1001:1001 "$LAYER/wo.md" && chmod 0200 "$LAYER/wo.md" || fail "wo-setup-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER" xset "$LAYER/wo.md" kind decision)" = "xset 0" ] || fail "typed-attr-write-only-refused-$fs"
    [ "$("$BIN/moobfs-attr" get "$LOWER/wo.md" kind)" = "$(printf 'kind\tstring\tdecision')" ] || fail "wo-lower-$fs"
    rm -f "$LAYER/wo.md" || fail "wo-cleanup-$fs"
    # remount (journal 0106): read-only refuses writes and read-write restores them; an option
    # given on remount through mount(2) is ignored, as overlayfs does, and through the new mount
    # API (fsconfig) refused when it changes the mount, accepted when it repeats the current
    # value, as libmount does on every remount (util-linux 2.41, journal 0118)
    mount -o remount,ro "$LAYER" || fail "remount-ro-$fs"
    touch "$LAYER/ro-probe" 2> /dev/null && fail "remount-ro-writable-$fs"
    mount -o remount,rw "$LAYER" || fail "remount-rw-$fs"
    touch "$LAYER/ro-probe" && rm "$LAYER/ro-probe" || fail "remount-rw-not-writable-$fs"
    "$BIN/reconf" "$LAYER" "$LOWER" 0 || fail "remount-fsconfig-$fs"
    grep " $LAYER " /proc/mounts | grep -q "index_budget" && fail "remount-option-changed-$fs"
    rm -rf "$LAYER/r" || fail "q-cleanup-$fs"
    # isolation (M3 phase 3b): two users, two namespaces; QUERY as each user must equal the
    # oracle run as that user, and must not reveal the other namespace, not even in counts
    mkdir -p "$LAYER/ns/a" "$LAYER/ns/b" "$LAYER/ns/shared" || fail "iso-mkdir-$fs"
    for d in a b shared; do
        for i in 1 2 3; do
            echo "secret $d $i" > "$LAYER/ns/$d/m"$i.md
            chmod 0600 "$LAYER/ns/$d/m"$i.md || fail "iso-mode-$fs"
            "$BIN/moobfs-attr" set "$LAYER/ns/$d/m"$i.md kind string note || fail "iso-attr-$fs"
            "$BIN/moobfs-attr" set "$LAYER/ns/$d/m"$i.md namespace string $d || fail "iso-ns-$fs"
        done
    done
    chown -R 1001:1001 "$LAYER/ns/a" && chmod 0700 "$LAYER/ns/a" || fail "iso-chown-a-$fs"
    chown -R 1002:1002 "$LAYER/ns/b" && chmod 0700 "$LAYER/ns/b" || fail "iso-chown-b-$fs"
    chmod -R a+rX "$LAYER/ns/shared" && chmod 0755 "$LAYER/ns" "$LAYER/ns/shared" || fail "iso-shared-$fs"
    chmod 0755 "$LAYER" || fail "iso-root-mode-$fs"   # QUERY needs an open descriptor of the root
    for u in 1001 1002; do
        "$BIN/query" --uid $u "$LAYER" kind eq string note > /tmp/k.txt || fail "iso-query-$u-$fs"
        "$BIN/moobfs-index" --uid $u "$LOWER" kind eq string note > /tmp/o.txt || fail "iso-oracle-$u-$fs"
        cmp -s /tmp/k.txt /tmp/o.txt || { echo "kernel:"; cat /tmp/k.txt; echo "oracle:"; cat /tmp/o.txt; fail "iso-mismatch-$u-$fs"; }
        [ "$(wc -l < /tmp/k.txt)" -eq 6 ] || fail "iso-count-$u-$fs"
        other=$([ $u = 1001 ] && echo b || echo a)
        grep -q "ns/$other/" /tmp/k.txt && fail "iso-leak-$u-$fs"
        grep -q "ns/shared/" /tmp/k.txt || fail "iso-shared-missing-$u-$fs"
    done
    "$BIN/query" "$LAYER" kind eq string note > /tmp/k.txt || fail "iso-query-root-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 9 ] || fail "iso-root-count-$fs"
    # many candidates, few authorized: results and counts must stay exact beyond one chunk
    mkdir -p "$LAYER/ns/bulk" && chmod 0700 "$LAYER/ns/bulk" || fail "iso-bulk-$fs"
    for i in $(seq 1 600); do : > "$LAYER/ns/bulk/f$i"; done
    "$BIN/moobfs-attr" set "$LAYER/ns/bulk/f1" kind string note >/dev/null || fail "iso-bulk-attr-$fs"
    for i in $(seq 2 600); do setfattr -n user.moob.kind -v "$(printf '\001note')" "$LAYER/ns/bulk/f$i" 2>/dev/null || "$BIN/moobfs-attr" set "$LAYER/ns/bulk/f$i" kind string note || fail "iso-bulk-attr-$fs"; done
    chown -R 1002:1002 "$LAYER/ns/bulk" || fail "iso-bulk-chown-$fs"
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt || fail "iso-bulk-query-$fs"
    [ "$(wc -l < /tmp/k.txt)" -eq 6 ] || fail "iso-bulk-count-$fs"
    "$BIN/moobfs-index" --uid 1001 "$LOWER" kind eq string note > /tmp/o.txt || fail "iso-bulk-oracle-$fs"
    cmp -s /tmp/k.txt /tmp/o.txt || fail "iso-bulk-mismatch-$fs"
    rm -rf "$LAYER/ns/bulk" || fail "iso-bulk-rm-$fs"
    # changing the attribute never grants access; changing permissions does, immediately
    "$BIN/moobfs-attr" set "$LAYER/ns/b/m1.md" namespace string a || fail "iso-reattr-$fs"
    "$BIN/query" --uid 1001 "$LAYER" namespace eq string a > /tmp/k.txt || fail "iso-query-reattr-$fs"
    grep -q "ns/b/" /tmp/k.txt && fail "iso-attr-grants-$fs"
    chmod 0755 "$LAYER/ns/b" && chmod a+r "$LAYER/ns/b/m1.md" || fail "iso-chmod-$fs"
    "$BIN/query" --uid 1001 "$LAYER" namespace eq string a > /tmp/k.txt || fail "iso-query-chmod-$fs"
    grep -q "ns/b/m1.md" /tmp/k.txt || fail "iso-perm-not-seen-$fs"
    grep -q "ns/b/m2.md" /tmp/k.txt && fail "iso-perm-overreach-$fs"
    umount "$LAYER" || fail "iso-umount-$fs"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "iso-remount-$fs"
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt || fail "iso-query-remount-$fs"
    grep -q "ns/b/m2.md" /tmp/k.txt && fail "iso-leak-remount-$fs"
    # ACLs: QUERY must agree with open() under the same uid when ACLs grant or deny
    chmod 0700 "$LAYER/ns/b" && chmod 0600 "$LAYER/ns/b/m1.md" || fail "acl-reset-$fs"
    "$TOOLS/setfacl" -m u:1001:x "$LAYER/ns/b" && "$TOOLS/setfacl" -m u:1001:r "$LAYER/ns/b/m2.md" || fail "acl-set-$fs"
    "$BIN/query" --uid 1001 "$LAYER" open ns/b/m2.md | grep -q ': ok' || fail "acl-open-grant-$fs"
    # search alone on ns/b: 1001 opens m2.md by name but cannot list ns/b, so no answer names
    # it (journal 0215); read and search on ns/b let it be answered
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt || fail "acl-query-$fs"
    grep -q 'ns/b/m2.md' /tmp/k.txt && fail "acl-search-only-leak-$fs"
    "$TOOLS/setfacl" -m u:1001:rx "$LAYER/ns/b" || fail "acl-set-rx-$fs"
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt || fail "acl-query-rx-$fs"
    grep -q 'ns/b/m2.md' /tmp/k.txt || fail "acl-grant-not-seen-$fs"
    grep -q 'ns/b/m1.md' /tmp/k.txt && fail "acl-overreach-$fs"
    "$TOOLS/setfacl" -m u:1001:- "$LAYER/ns/shared/m1.md" || fail "acl-deny-$fs"
    "$BIN/query" --uid 1001 "$LAYER" open ns/shared/m1.md | grep -q 'Permission denied' || fail "acl-open-deny-$fs"
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt || fail "acl-query2-$fs"
    grep -q 'ns/shared/m1.md' /tmp/k.txt && fail "acl-deny-leak-$fs"
    "$TOOLS/setfacl" -b "$LAYER/ns/b" "$LAYER/ns/b/m2.md" "$LAYER/ns/shared/m1.md" || fail "acl-clear-$fs"
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt || fail "acl-query3-$fs"
    grep -q 'ns/b/m2.md' /tmp/k.txt && fail "acl-clear-leak-$fs"
    grep -q 'ns/shared/m1.md' /tmp/k.txt || fail "acl-clear-missing-$fs"
    # identity (spec-m3 §2): same id across namespaces is normal, on two inodes in one namespace is an error
    for f in ns/a/m1.md ns/shared/m1.md; do "$BIN/moobfs-attr" set "$LAYER/$f" memory_id string id-1 || fail "id-set-$fs"; done
    "$BIN/moobfs-attr" set "$LAYER/ns/a/m1.md" namespace string a && "$BIN/moobfs-attr" set "$LAYER/ns/shared/m1.md" namespace string shared || fail "id-ns-$fs"
    "$BIN/moobfs-check" "$LOWER" > /tmp/check.json || { cat /tmp/check.json; fail "id-check-normal-$fs"; }
    grep -q '"same_id_other_namespace": 1' /tmp/check.json || fail "id-cross-count-$fs"
    ln "$LAYER/ns/a/m1.md" "$LAYER/ns/a/link1.md" 2>/dev/null && { "$BIN/moobfs-check" "$LOWER" > /tmp/check.json || fail "id-hardlink-flagged-$fs"; rm "$LAYER/ns/a/link1.md"; }
    "$BIN/moobfs-attr" set "$LAYER/ns/a/m2.md" memory_id string id-1 && "$BIN/moobfs-attr" set "$LAYER/ns/a/m2.md" namespace string a || fail "id-dup-set-$fs"
    "$BIN/moobfs-check" "$LOWER" > /tmp/check.json; [ $? -eq 2 ] || fail "id-dup-not-detected-$fs"
    grep -q 'duplicate (namespace, memory_id)' /tmp/check.json || fail "id-dup-reason-$fs"
    "$BIN/moobfs-attr" rm "$LAYER/ns/a/m2.md" memory_id || fail "id-dup-rm-$fs"
    # QUERY v2 (docs/spec-query-v2.md, phase Q2a): first-level directories are domains.
    # The tree is built under domain_depth=0 so that no permission change happens after the
    # domain mount; the kernel answer is compared with the oracle's independent homogeneity rule.
    mkdir -p "$LAYER/da/sub" "$LAYER/db" "$LAYER/dshared" || fail "q2-mkdir-$fs"
    for d in da db dshared da/sub; do
        for i in 1 2 3; do
            [ $d = da/sub ] && [ $i -gt 1 ] && continue
            echo "q2 $d $i" > "$LAYER/$d/m"$i.md
            "$BIN/moobfs-attr" set "$LAYER/$d/m"$i.md kind string note >/dev/null || fail "q2-attr-$fs"
        done
    done
    chmod 0600 "$LAYER/da/m"*.md "$LAYER/da/sub/m"*.md "$LAYER/db/m"*.md && chmod 0644 "$LAYER/dshared/m"*.md || fail "q2-mode-$fs"
    chown -R 1001:1001 "$LAYER/da" && chmod 0700 "$LAYER/da" "$LAYER/da/sub" || fail "q2-chown-a-$fs"
    chown -R 1002:1002 "$LAYER/db" && chmod 0700 "$LAYER/db" || fail "q2-chown-b-$fs"
    chmod 0755 "$LAYER/dshared" || fail "q2-shared-$fs"
    umount "$LAYER" || fail "q2-umount-$fs"
    mount -t moobfs_layer -o lower="$LOWER" none "$LAYER" || fail "q2-mount-$fs"
    "$BIN/query" "$LAYER" build || fail "q2-build-$fs"
    "$BIN/query" "$LAYER" info > /tmp/info.txt || fail "q2-info-$fs"
    grep -q 'domain_depth=1 ' /tmp/info.txt || { cat /tmp/info.txt; fail "q2-info-depth-$fs"; }
    grep -q 'fallback_domains=0' /tmp/info.txt || { cat /tmp/info.txt; fail "q2-info-fallback0-$fs"; }
    f=$(sed -n 's/.* flags=\([0-9a-fx]*\) .*/\1/p' /tmp/info.txt)
    [ $(( f & 16 )) -ne 0 ] || { cat /tmp/info.txt; fail "q2-info-flag-$fs"; }   # MOOB_FLAG_DOMAINS
    hetero() { "$BIN/query" "$LAYER" info | sed -n 's/.*heterogeneous=\([0-9]*\).*/\1/p'; }
    q2cmp() {   # uid domain expected-count tag
        "$BIN/query" --uid "$1" "$LAYER/""$2" q2 kind eq string note > /tmp/k.txt || fail "q2-query-$4-$fs"
        "$BIN/moobfs-index" --domain "$LOWER/""$2" kind eq string note > /tmp/o.txt || fail "q2-oracle-$4-$fs"
        cmp -s /tmp/k.txt /tmp/o.txt || { echo "kernel:"; cat /tmp/k.txt; echo "oracle:"; cat /tmp/o.txt; fail "q2-mismatch-$4-$fs"; }
        [ "$(wc -l < /tmp/k.txt)" -eq "$3" ] || { cat /tmp/k.txt; fail "q2-count-$4-$fs"; }
    }
    q2cmp 1001 da 4 own-a
    q2cmp 1002 db 3 own-b
    q2cmp 1001 dshared 3 shared
    grep -q 'sub/m1.md' /tmp/k.txt && fail "q2-shared-path-$fs"
    "$BIN/query" --uid 1001 "$LAYER/da" q2 kind eq string note | grep -q "	sub/m1.md$" || fail "q2-relative-path-$fs"
    # isolation (test 5) and descriptors that are not domains
    [ "$("$BIN/query" --uid 1001 "$LAYER/db" q2errno kind eq string note)" = "q2 13" ] || fail "q2-isolation-$fs"
    [ "$("$BIN/query" "$LAYER/da/sub" q2errno kind eq string note)" = "q2 25" ] || fail "q2-enotty-sub-$fs"
    [ "$("$BIN/query" "$LAYER" q2errno kind eq string note)" = "q2 25" ] || fail "q2-enotty-root-$fs"
    # moobfs CLI (roadmap C4): as two users, equal to the oracle, paged, ordered and limited
    clicmp() {   # uid domain tag [cli options]: the CLI's answer equals the oracle's
        u=$1; d=$2; tag=$3; shift 3
        "$BIN/asuid" "$u" "$BIN/moobfs" query --ino "$@" "$LAYER/$d" kind eq string note > /tmp/k.txt || fail "cli-query-$tag-$fs"
        "$BIN/moobfs-index" --domain "$LOWER/$d" kind eq string note > /tmp/o.txt || fail "cli-oracle-$tag-$fs"
        cmp -s /tmp/k.txt /tmp/o.txt || { echo "cli:"; cat /tmp/k.txt; echo "oracle:"; cat /tmp/o.txt; fail "cli-mismatch-$tag-$fs"; }
    }
    clicmp 1001 da own-a
    clicmp 1002 db own-b
    clicmp 1001 dshared shared-a
    clicmp 1002 dshared shared-b
    clicmp 1001 da paged --page 1
    "$BIN/asuid" 1001 "$BIN/moobfs" query --ino --page 1 --order kind string desc "$LAYER/da" kind eq string note > /tmp/k.txt || fail "cli-order-$fs"
    "$BIN/moobfs-index" --domain --order kind string desc "$LOWER/da" kind eq string note > /tmp/o.txt || fail "cli-order-oracle-$fs"
    cmp -s /tmp/k.txt /tmp/o.txt && [ "$(wc -l < /tmp/k.txt)" -eq 4 ] || { cat /tmp/k.txt /tmp/o.txt; fail "cli-order-mismatch-$fs"; }
    "$BIN/asuid" 1001 "$BIN/moobfs" query --ino --page 1 --limit 2 --order kind string asc "$LAYER/da" kind eq string note > /tmp/k.txt || fail "cli-limit-$fs"
    "$BIN/moobfs-index" --domain --order kind string asc --limit 2 "$LOWER/da" kind eq string note > /tmp/o.txt || fail "cli-limit-oracle-$fs"
    cmp -s /tmp/k.txt /tmp/o.txt && [ "$(wc -l < /tmp/k.txt)" -eq 2 ] || { cat /tmp/k.txt /tmp/o.txt; fail "cli-limit-mismatch-$fs"; }
    "$BIN/asuid" 1001 "$BIN/moobfs" query --json "$LAYER/da" kind eq string note > /tmp/k.json || fail "cli-json-$fs"
    grep -q '"complete": true, "count": 4,' /tmp/k.json && grep -q '"path": "sub/m1.md"' /tmp/k.json || { cat /tmp/k.json; fail "cli-json-content-$fs"; }
    # explicit errors: another user's domain, a directory that is not a domain, no layer
    "$BIN/asuid" 1001 "$BIN/moobfs" query "$LAYER/db" kind eq string note > /tmp/k.txt 2> /tmp/e.txt; [ $? -eq 77 ] || fail "cli-eacces-status-$fs"
    [ ! -s /tmp/k.txt ] && grep -q 'permission denied' /tmp/e.txt || { cat /tmp/k.txt /tmp/e.txt; fail "cli-eacces-message-$fs"; }
    "$BIN/moobfs" query "$LAYER" kind eq string note > /dev/null 2> /tmp/e.txt; [ $? -eq 69 ] || fail "cli-root-status-$fs"
    grep -q 'give a domain directory (1 level below' /tmp/e.txt || { cat /tmp/e.txt; fail "cli-root-message-$fs"; }
    "$BIN/moobfs" query /tmp kind eq string note > /dev/null 2> /tmp/e.txt; [ $? -eq 69 ] || fail "cli-nolayer-status-$fs"
    grep -q 'is not on a moobfs_layer mount' /tmp/e.txt || { cat /tmp/e.txt; fail "cli-nolayer-message-$fs"; }
    "$BIN/moobfs" query "$LAYER/da" kind zz string note > /dev/null 2>&1; [ $? -eq 65 ] || fail "cli-bad-terms-$fs"
    # info: counters for root only; check runs moobfs-check
    "$BIN/asuid" 1001 "$BIN/moobfs" info "$LAYER/da" > /tmp/k.txt 2>&1 || { cat /tmp/k.txt; fail "cli-info-user-$fs"; }
    grep -q 'directories 1 level below' /tmp/k.txt && grep -q 'administrators only' /tmp/k.txt || { cat /tmp/k.txt; fail "cli-info-user-content-$fs"; }
    "$BIN/moobfs" info --json "$LAYER" > /tmp/k.json || fail "cli-info-json-$fs"
    grep -q '"domain_depth": 1,' /tmp/k.json && grep -q '"counters": {' /tmp/k.json && grep -q "\"lower_fs\": \"$fs\"" /tmp/k.json || { cat /tmp/k.json; fail "cli-info-json-content-$fs"; }
    "$BIN/moobfs" check "$LOWER" > /tmp/k.json || { cat /tmp/k.json; fail "cli-check-$fs"; }
    grep -q '"problems"' /tmp/k.json || { cat /tmp/k.json; fail "cli-check-output-$fs"; }
    echo "CLI_PASS: $fs; two users equal to the oracle, paging, order, limit, JSON, info, check and explicit errors"
    "$BIN/query" "$LAYER/dshared" q2invalid | grep -q QUERY2_INVALID_REQUESTS_REFUSED || fail "q2-invalid-$fs"
    # v1 is restricted to CAP_SYS_ADMIN while domains are on (spec §4.5)
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt 2>/dev/null && fail "q2-v1-open-to-user-$fs"
    "$BIN/query" "$LAYER" kind eq string note > /tmp/k.txt || fail "q2-v1-root-$fs"
    grep -q 'db/m1.md' /tmp/k.txt || fail "q2-v1-root-content-$fs"
    # homogeneity (test 3): a stricter mode removes a file at the next call; reverting restores it
    h0=$(hetero)
    chmod 0640 "$LAYER/dshared/m1.md" || fail "q2-chmod-file-$fs"
    q2cmp 1001 dshared 2 hetero-mode
    grep -q 'm1.md' /tmp/k.txt && fail "q2-hetero-leak-$fs"
    [ "$(hetero)" -eq $((h0 + 1)) ] || fail "q2-hetero-count-$fs"
    chmod 0644 "$LAYER/dshared/m1.md" || fail "q2-chmod-back-$fs"
    q2cmp 1001 dshared 3 hetero-back
    [ "$(hetero)" -eq "$h0" ] || fail "q2-hetero-count-back-$fs"
    # an extended access ACL excludes a file unless the mode alone makes it world readable
    "$TOOLS/setfacl" -m u:1002:r "$LAYER/dshared/m2.md" || fail "q2-acl-set-$fs"
    q2cmp 1001 dshared 2 acl
    "$TOOLS/setfacl" -b "$LAYER/dshared/m2.md" && chmod 0644 "$LAYER/dshared/m2.md" || fail "q2-acl-clear-$fs"
    q2cmp 1001 dshared 3 acl-back
    # hard links make a file heterogeneous (another name may sit in another domain)
    ln "$LAYER/dshared/m3.md" "$LAYER/dshared/l3.md" || fail "q2-link-$fs"
    q2cmp 1001 dshared 2 nlink
    rm "$LAYER/dshared/l3.md" || fail "q2-unlink-$fs"
    # back to one link the file may stay excluded (fail-safe) until its next mode change
    chmod 0644 "$LAYER/dshared/m3.md" || fail "q2-chmod-relink-$fs"
    q2cmp 1001 dshared 3 relinked
    # a directory permission change inside a domain switches it to per-result checks
    chmod 0600 "$LAYER/da/sub" || fail "q2-chmod-dir-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=1' || fail "q2-fallback-$fs"
    q2cmp 1001 da 3 fallback
    chmod 0700 "$LAYER/da/sub" || fail "q2-chmod-dir-back-$fs"
    q2cmp 1001 da 4 fallback-back
    # renames: a directory may not leave its domain or depth (EXDEV); a file changes partition
    [ "$("$BIN/query" "$LAYER" rename "$LAYER/da/sub" "$LAYER/dshared/sub")" = "rename 18" ] || fail "q2-exdev-domain-$fs"
    [ "$("$BIN/query" "$LAYER" rename "$LAYER/da/sub" "$LAYER/sub")" = "rename 18" ] || fail "q2-exdev-depth-$fs"
    [ "$("$BIN/query" "$LAYER" rename "$LAYER/da/sub" "$LAYER/da/sub2")" = "rename 0" ] || fail "q2-rename-inside-$fs"
    mv "$LAYER/da/sub2" "$LAYER/da/sub" || fail "q2-rename-back-$fs"
    mv "$LAYER/dshared/m3.md" "$LAYER/da/m9.md" && chown 1001:1001 "$LAYER/da/m9.md" && chmod 0600 "$LAYER/da/m9.md" || fail "q2-move-file-$fs"
    q2cmp 1001 da 5 moved-in
    q2cmp 1001 dshared 2 moved-out
    # V6 (journal 0155): RENAME_WHITEOUT would create a device node; the layer refuses it
    echo w > "$LAYER/dshared/wo.src" || fail "v6-file-$fs"
    [ "$("$BIN/query" "$LAYER" whiteout "$LAYER/dshared/wo.src" "$LAYER/dshared/wo.dst")" = "whiteout 22" ] || fail "v6-rename-whiteout-not-refused-$fs"
    rm "$LAYER/dshared/wo.src" || fail "v6-clean-$fs"
    # T3 (journal 0155): an extended ACL on the domain directory itself. dacl is 0750 and 1001's,
    # its file 0640: without the ACL only 1001 and its group traverse and read it. The ACL lets
    # 1002 traverse, so the file must leave the homogeneous answers, or 1002 would receive it.
    # Set before the remount, so that the build decides, not a hook (the hook sets the fallback).
    mkdir -m 0750 "$LAYER/dacl" && echo t3 > "$LAYER/dacl/f.md" && chmod 0640 "$LAYER/dacl/f.md" || fail "t3-mk-$fs"
    "$BIN/moobfs-attr" set "$LAYER/dacl/f.md" kind string note >/dev/null || fail "t3-attr-$fs"
    chown -R 1001:1001 "$LAYER/dacl" && "$TOOLS/setfacl" -m u:1002:rx "$LAYER/dacl" || fail "t3-acl-$fs"
    # a remount rebuilds the same partitions and clears the fallback
    umount "$LAYER" && mount -t moobfs_layer -o lower="$LOWER" none "$LAYER" || fail "q2-remount-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "q2-fallback-cleared-$fs"
    q2cmp 1001 da 5 remount-a
    q2cmp 1002 db 3 remount-b
    q2cmp 1002 dshared 2 remount-shared
    "$BIN/query" --uid 1002 "$LAYER" open dacl/f.md | grep -q 'Permission denied' || fail "t3-precondition-$fs"
    "$BIN/query" --uid 1002 "$LAYER/dacl" q2 kind eq string note > /tmp/k.txt || fail "t3-query-$fs"
    [ ! -s /tmp/k.txt ] || { cat /tmp/k.txt; fail "t3-acl-on-domain-directory-leaks-$fs"; }
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "t3-fallback-$fs"
    # T4 (journal 0155): writes under a private directory inside a built domain. What a write or
    # a rename puts below dshared/priv (0700, root's) must stay out of 1001's homogeneous
    # answers, decided by the write paths, while the domain stays out of fallback mode.
    # modes from umask, not chmod: a chmod of a directory in the domain would set the fallback
    ( umask 077 && mkdir "$LAYER/dshared/priv" ) || fail "t4-mkdir-$fs"
    ( umask 022 && echo t4 > "$LAYER/dshared/priv/w.md" ) || fail "t4-file-$fs"
    "$BIN/moobfs-attr" set "$LAYER/dshared/priv/w.md" kind string note >/dev/null || fail "t4-attr-$fs"
    mv "$LAYER/dshared/m1.md" "$LAYER/dshared/priv/r.md" || fail "t4-rename-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "t4-fallback-$fs"
    "$BIN/query" --uid 1001 "$LAYER/dshared" q2 kind eq string note > /tmp/k.txt || fail "t4-query-$fs"
    grep -q 'priv/' /tmp/k.txt && { cat /tmp/k.txt; fail "t4-private-directory-leaks-$fs"; }
    mv "$LAYER/dshared/priv/r.md" "$LAYER/dshared/m1.md" && rm -rf "$LAYER/dshared/priv" "$LAYER/dacl" || fail "t4-clean-$fs"
    # S14 (journal 0242): directories that carry attributes below a private directory, which the
    # first mutation run found untested (mutant M19; M22 and M23, a move during the build, are in
    # step permmatrix). Domain ds14 (0755, root's) holds
    # a private directory pv (0700): 1001 traverses the domain but not pv. Read by the build:
    # pv/d (0755, with an attribute) must stay out of 1001's answers. Moved in by a rename after
    # the build: s/m (0755, with an attribute, and its file m/f.md 0644 with one) to pv/m; m and
    # f.md must stay out too. ok.md is the control that 1001 must receive.
    mkdir -m 0755 "$LAYER/ds14" "$LAYER/ds14/s" "$LAYER/ds14/s/m" && mkdir -m 0700 "$LAYER/ds14/pv" &&
        mkdir -m 0755 "$LAYER/ds14/pv/d" || fail "s14-mkdir-$fs"
    echo ok > "$LAYER/ds14/ok.md" && echo f > "$LAYER/ds14/s/m/f.md" &&
        chmod 0644 "$LAYER/ds14/ok.md" "$LAYER/ds14/s/m/f.md" || fail "s14-files-$fs"
    for p in ok.md pv/d s/m s/m/f.md; do
        "$BIN/moobfs-attr" set "$LAYER/ds14/$p" kind string note >/dev/null || fail "s14-attr-$fs"
    done
    # a remount, so that the build reads pv/d (as for T3)
    umount "$LAYER" && mount -t moobfs_layer -o lower="$LOWER" none "$LAYER" || fail "s14-remount-$fs"
    q2cmp 1001 ds14 3 s14-build
    grep -q 'pv/' /tmp/k.txt && { cat /tmp/k.txt; fail "s14-dir-under-private-leaks-$fs"; }
    mv "$LAYER/ds14/s/m" "$LAYER/ds14/pv/m" || fail "s14-rename-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "s14-fallback-$fs"
    q2cmp 1001 ds14 1 s14-moved
    grep -q 'pv/' /tmp/k.txt && { cat /tmp/k.txt; fail "s14-moved-dir-under-private-leaks-$fs"; }
    # mutant M16: a file deeper than the 64 levels the layer evaluates, given an attribute, is
    # placed outside every domain and counted heterogeneous. Its write is recorded only when the
    # outside part is built, which a mount-wide QUERY does.
    deep=$LAYER/ds14; i=0
    while [ $i -lt 66 ]; do deep=$deep/z; i=$((i + 1)); done
    "$BIN/query" "$LAYER" kind eq string note > /dev/null || fail "s14-deep-mount-query-$fs"
    h0=$(hetero)
    mkdir -p "$deep" && echo z > "$deep/f.md" || fail "s14-deep-mkdir-$fs"
    "$BIN/moobfs-attr" set "$deep/f.md" kind string note >/dev/null || fail "s14-deep-attr-$fs"
    [ "$(hetero)" -eq $((h0 + 1)) ] || fail "s14-deep-not-heterogeneous-$fs"
    rm -rf "$LAYER/ds14" || fail "s14-clean-$fs"
    echo "HOMOGENEITY_GAPS_PASS: $fs, ACL on the domain directory (T3), writes under a private directory (T4), directories below a private directory by build and rename, a path too deep (S14)"
    # QUERY2 ordering and cursor (phase Q2b, spec test 7): 30 files in domain da with a time
    # attribute (ties included), two of them with an int64 under the same name, and string
    # titles, ten of them longer than the cursor's inline space
    long=$(head -c 100 /dev/zero | tr '\0' x)
    for i in $(seq 1 30); do
        f=$LAYER/da/o$i.md; echo "o $i" > "$f"
        if [ "$i" -ge 29 ]; then t="int64"; else t="time"; fi
        "$BIN/moobfs-attr" set "$f" created $t $(( (i % 10) * 1000 )) >/dev/null || fail "q2b-attr-$fs"
        [ $((i % 2)) -eq 1 ] && { "$BIN/moobfs-attr" set "$f" kind string note >/dev/null || fail "q2b-kind-$fs"; }
        if [ "$i" -le 10 ]; then ti="$long$((40 - i))"; else ti="t$i"; fi
        "$BIN/moobfs-attr" set "$f" title string "$ti" >/dev/null || fail "q2b-title-$fs"
        chown 1001:1001 "$f" && chmod 0600 "$f" || fail "q2b-mode-$fs"
    done
    q2ord() {   # tag expected-count query-options... -- oracle-options...
        tag=$1; want=$2; shift 2
        kq=""; while [ "$1" != "--" ]; do kq="$kq $1"; shift; done; shift
        # shellcheck disable=SC2086
        $BIN/query --uid 1001 $LAYER/da q2 $kq > /tmp/k.txt || fail "q2b-query-$tag-$fs"
        # shellcheck disable=SC2086
        $BIN/moobfs-index --domain "$@" > /tmp/o.txt || fail "q2b-oracle-$tag-$fs"
        cmp -s /tmp/k.txt /tmp/o.txt || { echo "kernel:"; cat /tmp/k.txt; echo "oracle:"; cat /tmp/o.txt; fail "q2b-mismatch-$tag-$fs"; }
        [ "$(wc -l < /tmp/k.txt)" -eq "$want" ] || { cat /tmp/k.txt; fail "q2b-count-$tag-$fs"; }
    }
    q2ord asc 28 --order created time asc -- --order created time asc "$LOWER/da"
    q2ord desc 28 --order created time desc -- --order created time desc "$LOWER/da"
    q2ord int64 2 --order created int64 desc -- --order created int64 desc "$LOWER/da"
    q2ord top5 5 --order created time desc --limit 5 kind eq string note -- --order created time desc --limit 5 "$LOWER/da" kind eq string note
    q2ord pages-desc 14 --order created time desc --limit 4 --pages kind eq string note -- --order created time desc "$LOWER/da" kind eq string note
    q2ord pages-asc 28 --order created time asc --limit 1 --pages -- --order created time asc "$LOWER/da"
    q2ord pages-long 30 --order title string asc --limit 3 --pages -- --order title string asc "$LOWER/da"
    q2ord pages-long-desc 30 --order title string desc --limit 4 --pages -- --order title string desc "$LOWER/da"
    q2ord range 8 --order created time asc --pages --limit 2 created ge time 7000 -- --order created time asc "$LOWER/da" created ge time 7000
    q2ord unordered-pages 20 --limit 3 --pages kind eq string note -- "$LOWER/da" kind eq string note
    # cursors: the same query continues; another query, a remount or a fallback refuses it
    q2_cursors=$(mktemp -d /tmp/moob-cursors.XXXXXX) || fail "q2b-cursor-dir-$fs"
    chown 1001:1001 "$q2_cursors" || fail "q2b-cursor-dir-owner-$fs"
    "$BIN/query" --uid 1001 "$LAYER/da" q2 --limit 3 --cursor-out "$q2_cursors/c1" kind eq string note > /dev/null 2>&1 || fail "q2b-cursor-out-$fs"
    [ "$(stat -c %a "$q2_cursors/c1")" = 600 ] || fail "q2b-cursor-private-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --limit 3 --cursor-in "$q2_cursors/c1" kind eq string note)" = "q2 0" ] || fail "q2b-cursor-same-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --limit 9 --cursor-in "$q2_cursors/c1" kind eq string note)" = "q2 0" ] || fail "q2b-cursor-other-limit-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --cursor-in "$q2_cursors/c1" kind exists x x)" = "q2 116" ] || fail "q2b-cursor-other-query-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --cursor-in "$q2_cursors/c1" --order created time asc kind eq string note)" = "q2 116" ] || fail "q2b-cursor-other-order-$fs"
    # T2 (journal 0155): the MAC alone must refuse a cursor whose fields changed while its query
    # hash (offset 16 of struct moobl_cursor) stayed valid: the pad (5), the high byte of the
    # inode and the last inline value byte (119), all zero in this cursor. The inode is a native
    # u64 at offsets 8-15: its high byte is at 15 on little-endian and at 8 on big-endian, read
    # from the guest's byte order (journal 0280)
    case "$(printf '\001\000' | od -An -tx2 | tr -d ' \n')" in
        0001) t2_hi=15 ;;
        0100) t2_hi=8 ;;
        *) fail "t2-byte-order-$fs" ;;
    esac
    for off in 5 $t2_hi 119; do
        cp "$q2_cursors/c1" "$q2_cursors/ct" && printf '\377' | dd of="$q2_cursors/ct" bs=1 seek="$off" conv=notrunc 2>/dev/null || fail "t2-patch-$fs"
        # Cursor files are private (0600); root's copy must remain readable by the test uid.
        chown 1001:1001 "$q2_cursors/ct" || fail "t2-cursor-owner-$fs"
        cmp -s "$q2_cursors/c1" "$q2_cursors/ct" && fail "t2-patch-changed-nothing-$off-$fs"
        [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --limit 3 --cursor-in "$q2_cursors/ct" kind eq string note)" = "q2 116" ] || fail "t2-tampered-cursor-accepted-at-$off-$fs"
    done
    chmod 0700 "$LAYER/da/sub" || fail "q2b-fallback-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --limit 3 --cursor-in "$q2_cursors/c1" kind eq string note)" = "q2 116" ] || fail "q2b-cursor-fallback-$fs"
    q2ord fallback-pages 14 --order created time desc --limit 4 --pages kind eq string note -- --order created time desc "$LOWER/da" kind eq string note
    "$BIN/query" --uid 1001 "$LAYER/da" q2 --limit 3 --cursor-out "$q2_cursors/c1" kind eq string note > /dev/null 2>&1 || fail "q2b-cursor-out2-$fs"
    umount "$LAYER" && mount -t moobfs_layer -o lower="$LOWER" none "$LAYER" || fail "q2b-remount-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --limit 3 --cursor-in "$q2_cursors/c1" kind eq string note)" = "q2 116" ] || fail "q2b-cursor-remount-$fs"
    rm -rf "$q2_cursors"
    q2ord remount-pages 30 --order title string desc --limit 7 --pages -- --order title string desc "$LOWER/da"
    # results reach user space only after query_sem is released (finding F7, journal 0105): an
    # unmapped results buffer gets EFAULT, and the semaphore is free afterwards, since a rebuild,
    # which takes it for writing, completes (a directory renamed in the domain forces one)
    [ "$("$BIN/query" --uid 1001 "$LAYER/da" q2errno --bad-results kind eq string note)" = "q2 14" ] || fail "q2-efault-$fs"
    rb0=$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')
    mkdir "$LAYER/da/efd" && mv "$LAYER/da/efd" "$LAYER/da/efd2" || fail "q2-efault-rename-$fs"
    timeout 30 "$BIN/query" --uid 1001 "$LAYER/da" q2 kind eq string note > /dev/null || fail "q2-efault-then-query-$fs"
    [ "$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')" -gt "$rb0" ] || fail "q2-efault-no-rebuild-$fs (the test proved nothing)"
    rmdir "$LAYER/da/efd2" || fail "q2-efault-cleanup-$fs"
    echo "QUERY2_ORDER_PASS: $fs"
    # leapfrog intersection of equality terms (phase Q2c): answers equal the oracle, paging
    # works, and the plan is really taken: with a non-equality first term whose values fall
    # as inodes rise, a plain scan would answer in falling inode order, the intersection in
    # rising inode order
    for i in $(seq 1 30); do
        f=$LAYER/da/o$i.md
        "$BIN/moobfs-attr" set "$f" ns string n$((i % 3)) >/dev/null &&
        "$BIN/moobfs-attr" set "$f" agent int64 $((i % 5)) >/dev/null &&
        "$BIN/moobfs-attr" set "$f" rank string r$((100 - i)) >/dev/null || fail "q2c-attr-$fs"
    done
    q2ord leap2 2 ns eq string n1 agent eq int64 2 -- "$LOWER/da" ns eq string n1 agent eq int64 2
    q2ord leap3 1 ns eq string n1 agent eq int64 2 kind eq string note -- "$LOWER/da" ns eq string n1 agent eq int64 2 kind eq string note
    q2ord leap-mixed 2 rank exists x x ns eq string n1 agent eq int64 2 -- "$LOWER/da" rank exists x x ns eq string n1 agent eq int64 2
    q2ord leap-range 1 ns eq string n1 created ge time 7000 agent eq int64 2 -- "$LOWER/da" ns eq string n1 created ge time 7000 agent eq int64 2
    q2ord leap-none 0 ns eq string n1 agent eq int64 7 -- "$LOWER/da" ns eq string n1 agent eq int64 7
    q2ord leap-type 0 ns eq string n1 agent eq string 2 -- "$LOWER/da" ns eq string n1 agent eq string 2
    q2ord leap-pages 5 --limit 2 --pages ns eq string n1 kind eq string note -- "$LOWER/da" ns eq string n1 kind eq string note
    q2ord leap-pages1 5 --limit 1 --pages kind eq string note ns eq string n1 -- "$LOWER/da" kind eq string note ns eq string n1
    "$BIN/query" --uid 1001 "$LAYER/da" q2 --raw rank exists x x ns eq string n1 kind eq string note | cut -f1 > /tmp/raw.txt || fail "q2c-raw-$fs"
    [ "$(wc -l < /tmp/raw.txt)" -eq 5 ] || fail "q2c-raw-count-$fs"
    sort -n -c /tmp/raw.txt || { cat /tmp/raw.txt; fail "q2c-plan-not-leapfrog-$fs"; }
    q2ord single-eq 10 rank exists x x ns eq string n1 -- "$LOWER/da" rank exists x x ns eq string n1
    # "missing or ..." terms and batches (phase Q2d): an expiry on every fourth file.
    # Operators such as gt? are unquoted words: globbing stays off until the block ends.
    set -f
    for i in 4 8 12 16 20 24 28; do
        "$BIN/moobfs-attr" set "$LAYER/da/o"$i.md expires time $((i * 1000)) >/dev/null || fail "q2d-attr-$fs"
    done
    q2ord miss-gt 9 ns eq string n1 expires gt? time 10000 -- "$LOWER/da" ns eq string n1 expires gt? time 10000
    q2ord miss-le 8 ns eq string n1 expires le? time 4000 -- "$LOWER/da" ns eq string n1 expires le? time 4000
    q2ord miss-first 9 expires gt? time 10000 ns eq string n1 -- "$LOWER/da" expires gt? time 10000 ns eq string n1
    q2ord miss-eq 10 ns eq string n1 kind eq? string note -- "$LOWER/da" ns eq string n1 kind eq? string note
    q2ord miss-type 0 ns eq string n1 agent eq? string 2 -- "$LOWER/da" ns eq string n1 agent eq? string 2
    q2ord miss-ordered 26 --order created time desc expires gt? time 10000 -- --order created time desc "$LOWER/da" expires gt? time 10000
    q2ord miss-pages 9 --limit 2 --pages ns eq string n1 expires gt? time 10000 -- "$LOWER/da" ns eq string n1 expires gt? time 10000
    q2batchcmp() {   # tag: three requests, one per namespace value, each equal to the oracle
        "$BIN/query" --uid 1001 "$LAYER/da" q2batch -- ns eq string n0 -- ns eq string n1 expires gt? time 10000 -- ns eq string n2 > /tmp/kb.txt || fail "q2d-batch-$1-$fs"
        k=0
        for q in "ns eq string n0" "ns eq string n1 expires gt? time 10000" "ns eq string n2"; do
            grep "^q$k	" /tmp/kb.txt | cut -f2- > /tmp/k.txt
            # shellcheck disable=SC2086
            $BIN/moobfs-index --domain $LOWER/da $q > /tmp/o.txt || fail "q2d-batch-oracle-$1-$fs"
            cmp -s /tmp/k.txt /tmp/o.txt || { echo "kernel:"; cat /tmp/kb.txt; echo "oracle $k:"; cat /tmp/o.txt; fail "q2d-batch-mismatch-$1-$k-$fs"; }
            k=$((k + 1))
        done
        [ "$(wc -l < /tmp/kb.txt)" -eq 29 ] || { cat /tmp/kb.txt; fail "q2d-batch-count-$1-$fs"; }
    }
    q2batchcmp plain
    "$BIN/batch-errors" "$LAYER/da" || fail "q2-batch-errors-plain-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/db" q2batcherrno -- kind exists x x)" = "q2batch 13" ] || fail "q2d-batch-isolation-$fs"
    [ "$("$BIN/query" "$LAYER/da/sub" q2batcherrno -- kind exists x x)" = "q2batch 25" ] || fail "q2d-batch-enotty-$fs"
    [ "$("$BIN/query" "$LAYER/da" q2batcherrno -- kind exists x x -- kind exists x x -- kind exists x x -- kind exists x x -- kind exists x x -- kind exists x x -- kind exists x x -- kind exists x x -- kind exists x x)" = "q2batch 22" ] || fail "q2d-batch-nine-$fs"
    [ "$("$BIN/query" "$LAYER/da" q2batcherrno -- kind exists x x -- kind eq? string note)" = "q2batch 22" ] || fail "q2d-batch-one-invalid-$fs"
    echo "QUERY2_MISSING_BATCH_PASS: $fs"
    set +f
    # QUERY3, values with the results (docs/spec-query-v2.md §4.6, journal 0318): every
    # projected value equals getxattr, absent ones included (no attribute, raw, a name no file
    # carries), the results equal QUERY2's on the plain, equality and ordered plans, a small
    # values buffer pages, and malformed requests are refused. Homogeneous here, in fallback
    # below.
    "$BIN/moobfs-attr" set "$LAYER/da/o1.md" score double 1.5 >/dev/null &&
        "$BIN/moobfs-attr" set "$LAYER/da/o4.md" score double -2.25 >/dev/null &&
        "$BIN/moobfs-attr" set "$LAYER/da/o2.md" flag bool 1 >/dev/null &&
        "$BIN/moobfs-attr" set "$LAYER/da/o3.md" blob raw 00ff10 >/dev/null || fail "q3-attr-$fs"
    q3check() {   # tag, then the arguments of proj check
        tag=$1; shift
        "$BIN/proj" --uid 1001 "$LAYER/da" check "$@" > /tmp/p3.txt || { cat /tmp/p3.txt; fail "q3-$tag-$fs"; }
        grep -q '^PROJ_CHECK results=[1-9]' /tmp/p3.txt || { cat /tmp/p3.txt; fail "q3-$tag-empty-$fs"; }
        # nothing refuses a value here: an absent value must be a true absence (journal 0323, R3)
        grep -q ' incomplete=0$' /tmp/p3.txt || { cat /tmp/p3.txt; fail "q3-$tag-incomplete-$fs"; }
        sed "s/^/  q3 $tag: /" /tmp/p3.txt
    }
    q3proj() {   # tag: the four plans
        q3check "plain-$1" --proj kind created score flag -- ns eq string n1
        q3check "pages-$1" --limit 3 --values-size 300 --min-pages 3 --proj title blob nosuch rank -- kind eq string note
        q3check "ordered-$1" --order created time desc --limit 4 --proj title created expires -- kind eq string note
        q3check "leap-$1" --proj agent ns -- ns eq string n1 agent eq int64 2
        q3check "types-$1" --proj score flag blob created -- rank exists x x
    }
    set -f
    q3proj homogeneous
    "$BIN/proj" --uid 1001 "$LAYER/da" invalid -- kind eq string note | grep -q '^PROJ_INVALID_PASS' || fail "q3-invalid-$fs"
    set +f
    chmod 0700 "$LAYER/da/sub" || fail "q2c-fallback-$fs"
    set -f; q3proj fallback; set +f
    cliq3() {   # tag: moobfs query --values (QUERY3) equal to getxattr, paged and ordered
        for cq in "ns eq string n1" "kind eq string note"; do
            for cn in kind,score,flag,blob created,title,nosuch,rank; do
                # shellcheck disable=SC2086
                "$BIN/asuid" 1001 "$BIN/moobfs" query "$@" --values "$cn" "$LAYER/da" $cq > /tmp/cv.txt || fail "cli-q3-$1-$fs"
                # shellcheck disable=SC2046
                cli_values_oracle "$LOWER/da" $(echo "$cn" | tr , ' ') || fail "cli-q3-mismatch-$cn-$fs"
            done
        done
    }
    set -f
    cliq3 --page 1
    cliq3 --order created time desc
    set +f
    "$BIN/asuid" 1001 "$BIN/moobfs" query --json --values kind,blob,nosuch "$LAYER/da" kind eq string note > /tmp/k.json || fail "cli-q3-json-$fs"
    grep -q '"ioctl": "QUERY3"' /tmp/k.json &&
        grep -q '"values": {"kind": {"type": "string", "value": "note"}, "blob": null, "nosuch": null}' /tmp/k.json ||
        { cat /tmp/k.json; fail "cli-q3-json-content-$fs"; }
    "$BIN/moobfs" query --values kind,kind "$LAYER/da" kind exists x x > /dev/null 2>&1; [ $? -eq 64 ] || fail "cli-q3-twice-$fs"
    "$BIN/moobfs" query --values a,b,c,d,e "$LAYER/da" kind exists x x > /dev/null 2>&1; [ $? -eq 64 ] || fail "cli-q3-five-$fs"
    echo "QUERY3_PROJ_PASS: $fs, homogeneous and in fallback; moobfs query --values equal to getxattr"
    q2ord leap-fallback 5 --limit 2 --pages ns eq string n1 kind eq string note -- "$LOWER/da" ns eq string n1 kind eq string note
    set -f; q2batchcmp fallback; set +f
    "$BIN/batch-errors" "$LAYER/da" || fail "q2-batch-errors-fallback-$fs"
    echo "QUERY2_LEAPFROG_PASS: $fs"
    # QUERY2 under concurrency (phase Q2e, spec test 8): mode changes, renames, unlink and
    # recreate, files moving to another domain and back, and chmod of the domain directory
    # itself (which switches the domain to fallback and closes it for a moment), racing for
    # 5 s with paged QUERY2 as uid 1001 over the plain, equality and ordered plans. Answers
    # must stay well formed and every result openable unless changed after the answer; the
    # final answer must equal the oracle, paged or not.
    mkdir -p "$LAYER/dr" "$LAYER/dr2" && chmod 0755 "$LAYER/dr" "$LAYER/dr2" || fail "q2e-mkdir-$fs"
    q2e_new() {   # $1: file index
        f=$LAYER/dr/r$1.md
        echo "r$1" > "$f" && "$BIN/moobfs-attr" set "$f" kind string note >/dev/null &&
            "$BIN/moobfs-attr" set "$f" ns string r >/dev/null &&
            "$BIN/moobfs-attr" set "$f" created time $(( $1 * 1000 )) >/dev/null && chmod 0644 "$f"
    }
    for i in $(seq 1 40); do q2e_new "$i" || fail "q2e-attr-$fs"; done
    umount "$LAYER" && mount -t moobfs_layer -o lower="$LOWER" none "$LAYER" || fail "q2e-remount-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "q2e-fallback-start-$fs"
    : > /tmp/q2e.go
    ( n=0; while [ -e /tmp/q2e.go ]; do
          i=$(( n % 40 + 1 )); n=$(( n + 1 ))
          chmod 0600 "$LAYER/dr/r"$i.md 2>/dev/null; chmod 0644 "$LAYER/dr/r"$i.md 2>/dev/null
          mv "$LAYER/dr/r"$i.md "$LAYER/dr/t"$i.md 2>/dev/null && mv "$LAYER/dr/t"$i.md "$LAYER/dr/r"$i.md 2>/dev/null
          rm -f "$LAYER/dr/r"$i.md; q2e_new $i 2>/dev/null
          [ $(( n % 5 )) -eq 0 ] && { mv "$LAYER/dr/r"$i.md "$LAYER/dr2/r"$i.md 2>/dev/null; mv "$LAYER/dr2/r"$i.md "$LAYER/dr/r"$i.md 2>/dev/null; }
          [ $(( n % 7 )) -eq 0 ] && { chmod 0711 "$LAYER/dr"; chmod 0755 "$LAYER/dr"; }
      done ) &
    racer=$!
    # two processes on one open file: one finds its result buffer lent (journal 0139)
    MOOB_RACE2_FORK=1 run_logged /tmp/q2e.txt "$BIN/query" --uid 1001 "$LAYER/dr" race2 5 || { rm -f /tmp/q2e.go; wait $racer; fail "q2e-race-$fs"; }
    rm -f /tmp/q2e.go; wait $racer
    grep -q '^race2: [1-9]' /tmp/q2e.txt || fail "q2e-no-iterations-$fs"
    # a rename or move cut by the end of the race may leave t<i>.md behind or r<i>.md in dr2
    chmod 0755 "$LAYER/dr" && rm -f "$LAYER/dr/t"*.md "$LAYER/dr2/"*.md || fail "q2e-tidy-$fs"
    for i in $(seq 1 40); do [ -e "$LAYER/dr/r$i.md" ] || q2e_new "$i" || fail "q2e-restore-$fs"; done
    chmod 0644 "$LAYER/dr/"*.md || fail "q2e-final-mode-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' && fail "q2e-no-fallback-$fs"   # the race must have switched it
    "$BIN/query" --uid 1001 "$LAYER/dr" q2 kind eq string note > /tmp/k.txt || fail "q2e-final-query-$fs"
    "$BIN/moobfs-index" --domain "$LOWER/dr" kind eq string note > /tmp/o.txt || fail "q2e-final-oracle-$fs"
    cmp -s /tmp/k.txt /tmp/o.txt || { diff /tmp/k.txt /tmp/o.txt; fail "q2e-final-mismatch-$fs"; }
    [ "$(wc -l < /tmp/k.txt)" -eq 40 ] || fail "q2e-final-count-$fs"
    "$BIN/query" --uid 1001 "$LAYER/dr" q2 --limit 3 --pages kind eq string note > /tmp/k2.txt || fail "q2e-final-pages-$fs"
    cmp -s /tmp/k.txt /tmp/k2.txt || fail "q2e-final-pages-mismatch-$fs"
    rm -rf "$LAYER/dr" "$LAYER/dr2" || fail "q2e-cleanup-$fs"
    echo "QUERY2_RACE_PASS: $fs"
    echo "kind eq string note" > /tmp/q2q.txt
    "$BIN/bench-load" --workload W3 --target "$LAYER/da" --root "$LAYER/da" --query2 1 --uid 1001 --queries /tmp/q2q.txt --repeat 3 --out /tmp/q2w3 || fail "q2-bench-w3-$fs"
    rm -rf "$LAYER/da" "$LAYER/db" "$LAYER/dshared" || fail "q2-cleanup-$fs"
    umount "$LAYER" && mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "q2-restore-$fs"
    echo "QUERY2_PASS: $fs"
    # mount contract: idmapped mounts and user-namespace mounts are refused by the VFS
    "$BIN/idmap" idmap "$LAYER" || fail "contract-idmap-$fs"
    mkdir -p /tmp/userns-mnt && "$BIN/idmap" userns "$LOWER" /tmp/userns-mnt || fail "contract-userns-$fs"
    # concurrency: chmod, rename and unlink+recreate racing with QUERY as uid 1001 for 5 s;
    # answers must stay well formed, every result openable unless changed after the answer,
    # and the final answer must equal the oracle
    mkdir -p "$LAYER/ns/race" && chmod 0755 "$LAYER/ns/race" || fail "race-mkdir-$fs"
    for i in $(seq 1 40); do echo r"$i" > "$LAYER/ns/race/r$i.md"; "$BIN/moobfs-attr" set "$LAYER/ns/race/r$i.md" kind string note >/dev/null || fail "race-attr-$fs"; done
    chmod 0644 "$LAYER/ns/race/"*.md || fail "race-mode-$fs"
    : > /tmp/race.go
    ( n=0; while [ -e /tmp/race.go ]; do
          i=$(( n % 40 + 1 )); n=$(( n + 1 ))
          chmod 0600 "$LAYER/ns/race/r"$i.md 2>/dev/null; chmod 0644 "$LAYER/ns/race/r"$i.md 2>/dev/null
          mv "$LAYER/ns/race/r"$i.md "$LAYER/ns/race/t"$i.md 2>/dev/null && mv "$LAYER/ns/race/t"$i.md "$LAYER/ns/race/r"$i.md 2>/dev/null
          rm -f "$LAYER/ns/race/r"$i.md; echo r$i > "$LAYER/ns/race/r"$i.md; "$BIN/moobfs-attr" set "$LAYER/ns/race/r"$i.md kind string note >/dev/null 2>&1
          [ $(( n % 7 )) -eq 0 ] && { mv "$LAYER/ns/race" "$LAYER/ns/race2" 2>/dev/null; mv "$LAYER/ns/race2" "$LAYER/ns/race" 2>/dev/null; }
      done ) &
    racer=$!
    run_logged /tmp/race.txt "$BIN/query" --uid 1001 "$LAYER" race 5 || { rm -f /tmp/race.go; wait $racer; fail "race-query-$fs"; }
    rm -f /tmp/race.go; wait $racer
    grep -q '^race: [1-9]' /tmp/race.txt || fail "race-no-iterations-$fs"
    chmod 0644 "$LAYER/ns/race/"*.md || fail "race-final-mode-$fs"
    "$BIN/query" --uid 1001 "$LAYER" kind eq string note > /tmp/k.txt || fail "race-final-query-$fs"
    "$BIN/moobfs-index" --uid 1001 "$LOWER" kind eq string note > /tmp/o.txt || fail "race-final-oracle-$fs"
    cmp -s /tmp/k.txt /tmp/o.txt || { diff /tmp/k.txt /tmp/o.txt; fail "race-final-mismatch-$fs"; }
    rm -rf "$LAYER/ns" || fail "iso-cleanup-$fs"
    echo "ISOLATION_PASS: $fs"
    # M4 harness over the layer (correctness, no numbers): W1 creates a profile-16 dataset,
    # W2 reads it, every W3 shape agrees with the oracle, W3 and W4 record one entry per call
    mkdir -p "$LAYER/bench" && chmod 0755 "$LAYER/bench" || fail "bench-mkdir-$fs"
    "$BIN/bench-gen" --seed 11 --inodes 300 --profile 16 --out /tmp/bench-m.txt || fail "bench-gen-$fs"
    "$BIN/bench-load" --manifest /tmp/bench-m.txt --target "$LAYER/bench" --workload W1 --procs 2 --out /tmp/bench-w1 || fail "bench-w1-$fs"
    [ "$(find "$LAYER/bench" -type f -name '*.md' | wc -l)" -eq 300 ] || fail "bench-w1-count-$fs"
    "$BIN/moobfs-check" "$LOWER/bench" > /tmp/bench-check.json || { cat /tmp/bench-check.json; fail "bench-check-$fs"; }
    bench_attrs=$(grep -v '^#' /tmp/bench-m.txt | awk -F'\t' '{ n += split($5, a, " ") } END { print n }')
    grep -q "\"typed_attributes\": $bench_attrs" /tmp/bench-check.json || fail "bench-check-attrs-$fs"
    "$BIN/bench-load" --manifest /tmp/bench-m.txt --target "$LAYER/bench" --workload W2 --procs 2 --out /tmp/bench-w2 || fail "bench-w2-$fs"
    grep -v '^#' "$BIN/bench-queries-w3.txt" > /tmp/bench-q.txt || fail "bench-queries-$fs"
    nq=0
    while read -r qline; do
        # shellcheck disable=SC2086
        same_query $qline || fail "bench-w3-equiv-$nq-$fs"
        nq=$((nq + 1))
    done < /tmp/bench-q.txt
    [ "$nq" -eq 9 ] || fail "bench-w3-shapes-$fs"
    "$BIN/bench-load" --queries /tmp/bench-q.txt --target "$LAYER/bench" --root "$LAYER" --workload W3 --out /tmp/bench-w3 || fail "bench-w3-$fs"
    # SQLite baseline next to the files: plan gate (SEARCH, never SCAN) and three-way equivalence
    rm -f /tmp/bench-base.db*
    SQLITE=$TOOLS/sqlite3 sh "$BIN/bench-sqlbase.sh" init /tmp/bench-base.db || fail "bench-sqlbase-init-$fs"
    SQLITE=$TOOLS/sqlite3 sh "$BIN/bench-sqlbase.sh" load /tmp/bench-base.db /tmp/bench-m.txt "$LAYER/bench" || fail "bench-sqlbase-load-$fs"
    run_logged /tmp/bench-equiv.txt env SQLITE="$TOOLS/sqlite3" SQLBASE="$BIN/bench-sqlbase.sh" BIN="$BIN" sh "$BIN/bench-equiv.sh" "$BIN/bench-queries-w3.txt" /tmp/bench-base.db "$LOWER/bench" "$LAYER" || fail "bench-equiv-$fs"
    tail -1 /tmp/bench-equiv.txt | grep -q '^EQUIV_PASS: 9 shapes (kernel' || fail "bench-equiv-marker-$fs"
    tail -1 /tmp/bench-equiv.txt
    "$BIN/bench-load" --manifest /tmp/bench-m.txt --target "$LAYER/bench" --workload W4 --out /tmp/bench-w4 || fail "bench-w4-$fs"
    [ "$(cat /tmp/bench-w1.*.rec /tmp/bench-w2.*.rec /tmp/bench-w3.*.rec /tmp/bench-w4.*.rec | wc -c)" -eq $(( (300 + 300 + 9 + 600) * 32 )) ] || fail "bench-records-$fs"
    # W8: mixed reads, attribute updates and queries from 10 processes; every call recorded
    "$BIN/bench-load" --manifest /tmp/bench-m.txt --target "$LAYER/bench" --root "$LAYER" --queries /tmp/bench-q.txt --workload W8 --procs 10 --out /tmp/bench-w8 || fail "bench-w8-$fs"
    [ "$(cat /tmp/bench-w8.*.rec | wc -c)" -ge $(( 300 * 32 )) ] || fail "bench-w8-records-$fs"
    # W5: three mutators renaming and recreating every memory while process 0 cycles the queries;
    # afterwards the tree must be whole and every W3 shape must still equal the oracle
    "$BIN/bench-load" --manifest /tmp/bench-m.txt --target "$LAYER/bench" --root "$LAYER" --queries /tmp/bench-q.txt --workload W5 --procs 4 --out /tmp/bench-w5 || fail "bench-w5-$fs"
    [ "$(find "$LAYER/bench" -type f -name '*.md' | wc -l)" -eq 300 ] || fail "bench-w5-count-$fs"
    find "$LAYER/bench" -name '*.away' | grep -q . && fail "bench-w5-leftover-$fs"
    "$BIN/moobfs-check" "$LOWER/bench" > /tmp/bench-check.json || { cat /tmp/bench-check.json; fail "bench-w5-check-$fs"; }
    while read -r qline; do
        # shellcheck disable=SC2086
        same_query $qline || fail "bench-w5-equiv-$fs"
    done < /tmp/bench-q.txt
    # W6 (cold: page cache dropped) and W7 (warm): remount and first QUERY; the layer must be mounted again afterwards
    "$BIN/bench-load" --workload W6 --target "$LAYER" --lower "$LOWER" --mount-opts domain_depth=0 --queries /tmp/bench-q.txt --out /tmp/bench-w6 --repeat 2 || fail "bench-w6-$fs"
    "$BIN/bench-load" --workload W7 --target "$LAYER" --lower "$LOWER" --mount-opts domain_depth=0 --queries /tmp/bench-q.txt --out /tmp/bench-w7 --repeat 2 || fail "bench-w7-$fs"
    [ "$(cat /tmp/bench-w6.0.rec /tmp/bench-w7.0.rec | wc -c)" -eq $(( 4 * 32 )) ] || fail "bench-mount-records-$fs"
    grep -q "moobfs_layer $LAYER\| $LAYER " /proc/mounts || fail "bench-remounted-$fs"
    # after the remount: index on, paths current, index complete (flag bits 0x2, 0x4 and 0x8 clear;
    # root also gets MOOB_FLAG_COUNTERS 0x20, ADR-0011)
    f=$("$BIN/query" "$LAYER" info | sed -n 's/.* flags=\([0-9a-fx]*\) .*/\1/p')
    [ -n "$f" ] && [ $(( f & 0xe )) -eq 0 ] || fail "bench-remount-flags-$fs"
    rm -rf "$LAYER/bench" /tmp/bench-* || fail "bench-cleanup-$fs"
    # the campaign orchestrator, one repetition at a tiny scale: procedure only, never numbers
    env BIN="$BIN" SQLITE="$TOOLS/sqlite3" sh "$BIN/bench-run.sh" --out /tmp/bench-run --scale 60 --profile 16 --reps 1 --procs 2 --layer "C-$fs=$LAYER:$LOWER" > /tmp/bench-run.log 2>&1 || { tail -20 /tmp/bench-run.log; fail "bench-run-$fs"; }
    grep -q '^BENCH_RUN_DONE\|BENCH_RUN_DONE' /tmp/bench-run.log || fail "bench-run-done-$fs"
    [ -s /tmp/bench-run/environment.txt ] && [ -s "/tmp/bench-run/rep1/C-$fs/w3.0.rec" ] && [ -s "/tmp/bench-run/rep1/C-$fs/equiv.txt" ] || fail "bench-run-artifacts-$fs"
    rm -rf /tmp/bench-run /tmp/bench-run.log "$LAYER/bench"
    echo "BENCH_LAYER_PASS: $fs"
    mkdir -p "$LAYER/fsx"
    "$BIN/fsx" -q -N 5000 -S 1 "$LAYER/fsx/file1" || fail "fsx-1-$fs"
    "$BIN/fsx" -q -N 3000 -S 2 -r 512 -w 512 "$LAYER/fsx/file2" || fail "fsx-2-$fs"
    "$BIN/fsx" -q -N 1000 -S 3 -l 2000000 "$LAYER/fsx/file3" || fail "fsx-large-$fs"
    cmp "$LAYER/fsx/file1" "$LOWER/fsx/file1" || fail "fsx-lower-mismatch-$fs"
    rm -rf "$LAYER/fsx" || fail "layer-cleanup-$fs"
    sync
    umount "$LAYER" || fail "layer-unmount-$fs"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0,nolinks none "$LAYER" || fail "layer-remount-$fs"
    "$BIN/layer" "$LAYER" "$LOWER" "$reflink" nolinks || fail "layer-nolinks-tests-$fs"
    umount "$LAYER" || fail "layer-second-unmount-$fs"
    # The lower as hostile input (security roadmap S4, ADR-0011 promise 5): trees planted directly
    # on the lower with every rule of the attribute encoding broken, names the layer must skip and
    # files beyond the per-file limit. The mount must succeed, the index must equal the user-space
    # oracle, changes made behind the mount must not crash or hang, and after a remount the index
    # must equal the oracle again. HOSTILE_SEEDS sets how many trees (default 3).
    hsame() {   # tag, then a term: inode sets of the kernel and of the oracle must be equal
        tag=$1; shift
        "$BIN/query" "$LAYER" "$@" | cut -f1 | sort -u > /tmp/k.txt || fail "hostile-query-$tag-$fs"
        "$BIN/moobfs-index" "$LOWER/hostile" "$@" | cut -f1 | sort -u > /tmp/o.txt || fail "hostile-oracle-$tag-$fs"
        cmp -s /tmp/k.txt /tmp/o.txt || { echo "kernel:"; cat /tmp/k.txt; echo "oracle:"; cat /tmp/o.txt; fail "hostile-mismatch-$tag-$fs"; }
    }
    hall() {
        for n in k0 k1 k2 k3 k4 k5; do hsame "$1-$n" $n exists - -; done
        hsame "$1-str" k0 eq string a; hsame "$1-pfx" k1 prefix string b; hsame "$1-int" k2 ge int64 3
        hsame "$1-bool" k3 eq bool true; hsame "$1-and" k4 exists - - k5 exists - -
    }
    hseed=1
    while [ $hseed -le "${HOSTILE_SEEDS:-3}" ]; do
        rm -rf "$LOWER/hostile"; mkdir "$LOWER/hostile" || fail "hostile-mkdir-$fs"
        "$BIN/hostile" plant "$LOWER/hostile" $hseed 300 > /tmp/h.txt || { cat /tmp/h.txt; fail "hostile-plant-$hseed-$fs"; }
        mount -t moobfs_layer -o lower="$LOWER/hostile",domain_depth=0 none "$LAYER" || fail "hostile-mount-$hseed-$fs"
        hall "s$hseed"
        [ -s /tmp/k.txt ] || fail "hostile-empty-answer-$hseed-$fs"   # the last query must have matched something
        "$BIN/hostile" probe "$LAYER" > /dev/null || fail "hostile-probe-$hseed-$fs"
        "$BIN/moobfs-check" "$LOWER/hostile" > /dev/null; [ $? -eq 2 ] || fail "hostile-check-$hseed-$fs"
        "$BIN/hostile" mutate "$LOWER/hostile" $hseed 300 > /dev/null || fail "hostile-mutate-$hseed-$fs"
        "$BIN/hostile" probe "$LAYER" > /dev/null || fail "hostile-probe-stale-$hseed-$fs"
        for n in k0 k1 k2 k3 k4 k5; do "$BIN/query" "$LAYER" $n exists - - > /dev/null 2>&1; done   # stale by contract; must return
        umount "$LAYER" || fail "hostile-umount-$hseed-$fs"
        mount -t moobfs_layer -o lower="$LOWER/hostile",domain_depth=0 none "$LAYER" || fail "hostile-remount-$hseed-$fs"
        hall "r$hseed"
        umount "$LAYER" || fail "hostile-umount2-$hseed-$fs"
        # with domains on, each first-level directory answers like the oracle of that domain
        mount -t moobfs_layer -o lower="$LOWER/hostile" none "$LAYER" || fail "hostile-domain-mount-$hseed-$fs"
        for d in d0 d1 d2 d3 d4; do
            [ -d "$LOWER/hostile/$d" ] || continue
            "$BIN/query" "$LAYER/$d" q2 k0 exists - - | cut -f1 | sort -u > /tmp/k.txt || fail "hostile-q2-$d-$hseed-$fs"
            "$BIN/moobfs-index" --domain "$LOWER/hostile/$d" k0 exists - - | cut -f1 | sort -u > /tmp/o.txt || fail "hostile-q2-oracle-$d-$hseed-$fs"
            cmp -s /tmp/k.txt /tmp/o.txt || { echo "kernel:"; cat /tmp/k.txt; echo "oracle:"; cat /tmp/o.txt; fail "hostile-q2-mismatch-$d-$hseed-$fs"; }
        done
        umount "$LAYER" || fail "hostile-domain-umount-$hseed-$fs"
        hseed=$((hseed + 1))
    done
    # the format marker on the lower root: only a decimal version this module knows is accepted
    rm -rf "$LOWER/hostile"; mkdir "$LOWER/hostile" || fail "hostile-marker-mkdir-$fs"
    for m in 2 999999999 abc 1x " 1" -1; do
        "$BIN/hostile" marker "$LOWER/hostile" "$m" || fail "hostile-marker-set-$fs"
        mount -t moobfs_layer -o lower="$LOWER/hostile" none "$LAYER" 2>/dev/null && fail "hostile-marker-accepted-$m-$fs"
    done
    for n in 0 10 17 4000; do
        "$BIN/hostile" marker "$LOWER/hostile" --size $n || fail "hostile-marker-size-set-$fs"
        mount -t moobfs_layer -o lower="$LOWER/hostile" none "$LAYER" 2>/dev/null && fail "hostile-marker-size-accepted-$n-$fs"
    done
    "$BIN/hostile" marker "$LOWER/hostile" 1 || fail "hostile-marker-valid-set-$fs"
    mount -t moobfs_layer -o lower="$LOWER/hostile" none "$LAYER" || fail "hostile-marker-valid-$fs"
    umount "$LAYER" || fail "hostile-marker-umount-$fs"
    rm -rf "$LOWER/hostile"
    if [ "$fs" = ext4 ]; then
        # moobfs CLI (roadmap C4): a build over the work allowance (E2BIG) is a temporary refusal
        # that names the option; 1100 names against index_build_work=1024, with no layer mounted
        # while the tree is written
        mkdir -p "$LOWER/cliwork/big" || fail "cli-work-mkdir"
        i=0; while [ $i -lt 1100 ]; do : > "$LOWER/cliwork/big/f$i" || fail "cli-work-files"; i=$((i + 1)); done
        mount -t moobfs_layer -o lower="$LOWER/cliwork",index_build_work=1024 none "$LAYER" || fail "cli-work-mount"
        "$BIN/asuid" 1001 "$BIN/moobfs" query "$LAYER/big" kind eq string note > /dev/null 2> /tmp/e.txt; [ $? -eq 75 ] || { cat /tmp/e.txt; fail "cli-e2big-status"; }
        grep -q 'index_build_work' /tmp/e.txt || { cat /tmp/e.txt; fail "cli-e2big-message"; }
        umount "$LAYER" && rm -rf "$LOWER/cliwork" || fail "cli-work-cleanup"
        echo "CLI_E2BIG_PASS"
    fi
    # A btrfs subvolume inside the tree numbers its files from the start again, so two files
    # could share one index record: the layer refuses to enter it and the scan leaves it out.
    if [ "$fs" = btrfs ]; then
        "$BIN/layer" subvol "$LOWER" nested || fail "subvol-create"
        echo inside > "$LOWER/nested/f" || fail "subvol-file"
        "$BIN/moobfs-attr" set "$LOWER/nested/f" sv string inside || fail "subvol-attr"
        mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "subvol-mount"
        [ -e "$LAYER/nested" ] && fail "subvol-entered"
        "$BIN/layer" svcheck "$LAYER" nested || fail "subvol-check"
        "$BIN/query" "$LAYER" sv eq string inside > /tmp/k.txt || fail "subvol-query"
        [ ! -s /tmp/k.txt ] || { cat /tmp/k.txt; fail "subvol-indexed"; }
        umount "$LAYER" || fail "subvol-umount"
        rm "$LOWER/nested/f" && rmdir "$LOWER/nested" || fail "subvol-remove"
        echo "NESTED_SUBVOLUME_REFUSED"
    fi
    echo "HOSTILE_LOWER_PASS: $fs, ${HOSTILE_SEEDS:-3} trees"
    umount "$LOWER" || fail "lower-unmount-$fs"
    echo "LAYER_LOWER_PASS: $fs reflink=$reflink"
}
# crossmachine (journal 0280; only when named in MOOB_ONLY, with MOOB_CROSS in vm/run.sh): the
# lower disks carry trees, and /cross an M1 image, written on another machine by
# vm/cross-machine.sh. The kernel's answers and the attributes read through the layer must equal
# the writing machine's oracle and listing, and the M1 files their hashes there.
if [ -n "${MOOB_ONLY:-}" ] && want crossmachine; then
    X=$BIN/cross
    [ -f "$X/queries.txt" ] || fail cx-no-artifacts
    cx_n=0
    for fs in ext4 btrfs xfs; do
        case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
        mount -t $fs "$dev" "$LOWER" || fail "cx-lower-mount-$fs"
        mount -t moobfs_layer -o lower="$LOWER" none "$LAYER" || fail "cx-layer-mount-$fs"
        while IFS='|' read -r tag dom kopt oopt terms; do
            # shellcheck disable=SC2086   # options and terms are word lists
            "$BIN/query" --uid 1001 "$LAYER/$dom" q2 $kopt $terms > /tmp/k.txt || fail "cx-query-$tag-$fs"
            cmp -s /tmp/k.txt "$X/$fs/$tag.txt" || { echo "kernel:"; cat /tmp/k.txt; echo "writer's oracle:"; cat "$X/$fs/$tag.txt"; fail "cx-mismatch-$tag-$fs"; }
            # shellcheck disable=SC2086
            "$BIN/moobfs-index" --uid 1001 --domain $oopt "$LOWER/$dom" $terms > /tmp/o.txt || fail "cx-oracle-$tag-$fs"
            cmp -s /tmp/o.txt "$X/$fs/$tag.txt" || fail "cx-oracle-mismatch-$tag-$fs"
            cx_n=$((cx_n + 1))
        done < "$X/queries.txt"
        (cd "$LAYER" && find da dt -type f | sort | while read -r f; do
            "$BIN/moobfs-attr" list "$f" | sort | awk -v f="$f" '{ print f "\t" $0 }'
        done) > /tmp/cx-attrs.txt || fail "cx-attrs-list-$fs"
        cmp -s /tmp/cx-attrs.txt "$X/$fs/attrs.txt" || { diff /tmp/cx-attrs.txt "$X/$fs/attrs.txt"; fail "cx-attrs-$fs"; }
        umount "$LAYER" && mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "cx-v1-mount-$fs"
        while IFS='|' read -r tag terms; do
            # shellcheck disable=SC2086
            "$BIN/query" "$LAYER" $terms > /tmp/k.txt || fail "cx-v1-query-$tag-$fs"
            cmp -s /tmp/k.txt "$X/$fs/v1-$tag.txt" || { cat /tmp/k.txt; fail "cx-v1-mismatch-$tag-$fs"; }
            cx_n=$((cx_n + 1))
        done < "$X/queries-v1.txt"
        umount "$LAYER" && umount "$LOWER" || fail "cx-umount-$fs"
        cx_a=$(wc -l < /tmp/cx-attrs.txt)
    done
    cx_m1="M1 module not built for this kernel"
    if [ -f "$BIN/moobfs.ko" ]; then
        insmod "$BIN/moobfs.ko" || fail cx-m1-insmod
        mount -t moobfs -o loop,ro "$X/m1.img" /mnt/moob || fail cx-m1-mount
        (cd /mnt/moob && for n in a b c d e; do sha256sum "$n"; done) > /tmp/cx-m1.txt || fail cx-m1-read
        umount /mnt/moob && rmmod moobfs || fail cx-m1-unload
        cmp -s /tmp/cx-m1.txt "$X/m1.sha256" || { cat /tmp/cx-m1.txt; fail cx-m1-content; }
        cx_m1="M1 image of 5 files read with the writer's hashes"
    fi
    echo "CROSS_MACHINE_PASS: written on $(head -1 "$X/writer-machine.txt"), read on $(uname -m): $cx_n answers on ext4, btrfs and xfs equal to the writer's oracle, $cx_a attribute lines per lower equal; $cx_m1"
fi
want ext4 && run_lower ext4 "$DEV_EXT4" no
want btrfs && run_lower btrfs "$DEV_BTRFS" yes
want xfs && run_lower xfs "$DEV_XFS" yes

if want demo; then
# Readable demonstration, quoted in the README: typed attributes written through the layer,
# QUERY2 on domain directories under the default mount options, results filtered by permission.
# Lines starting with "DEMO| " are each command as run (with $BIN on PATH) and its output.
demo() {
    printf 'DEMO| # %s\n' "$*"
    # shellcheck disable=SC2030   # PATH changes only inside this subshell, on purpose
    ( PATH=$BIN:$PATH; eval "$*" ) > /tmp/demo.out 2>&1; rc=$?
    sed 's/^/DEMO| /' /tmp/demo.out
    return $rc
}
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail demo-lower-mount
mkdir "$LOWER/alice" "$LOWER/bob" "$LOWER/team" || fail demo-mkdir
echo 'Cache: keep SQLite next to the files' > "$LOWER/alice/cache.md" || fail demo-write
echo 'Deploys are frozen on Fridays' > "$LOWER/bob/deploy.md" || fail demo-write
echo 'C code follows the kernel style' > "$LOWER/team/style.md" || fail demo-write
echo 'Notes for the salary review' > "$LOWER/team/salary.md" || fail demo-write
chown -R 1001:1001 "$LOWER/alice" && chmod 0700 "$LOWER/alice" && chmod 0600 "$LOWER/alice/cache.md" || fail demo-alice
chown -R 1002:1002 "$LOWER/bob" && chmod 0700 "$LOWER/bob" && chmod 0600 "$LOWER/bob/deploy.md" || fail demo-bob
chmod 0755 "$LOWER/team" && chmod 0644 "$LOWER/team/style.md" || fail demo-team
chown 1002:1002 "$LOWER/team/salary.md" && chmod 0600 "$LOWER/team/salary.md" || fail demo-salary
echo "DEMO| # (prepared on the lower ext4: alice/ uid 1001 0700, bob/ uid 1002 0700, team/ 0755)"
demo "mount -t moobfs_layer -o lower=$LOWER none $LAYER" || fail demo-mount
for f in alice/cache.md bob/deploy.md team/style.md team/salary.md; do
    demo "moobfs-attr set $LAYER/$f kind string decision" || fail "demo-attr-$f"
done
demo "moobfs-attr list $LOWER/alice/cache.md" || fail demo-attr-lower
grep -q "^kind	string	decision$" /tmp/demo.out || fail demo-attr-lower-content
demo "stat -c '%A %u %n' $LAYER/team/*" || fail demo-stat
demo "query --uid 1001 $LAYER/alice q2 kind eq string decision" || fail demo-q2-alice
[ "$(wc -l < /tmp/demo.out)" -eq 1 ] && grep -q '	cache.md$' /tmp/demo.out || fail demo-q2-alice-content
demo "query --uid 1001 $LAYER/team q2 kind eq string decision" || fail demo-q2-team
[ "$(wc -l < /tmp/demo.out)" -eq 1 ] && grep -q '	style.md$' /tmp/demo.out || fail demo-q2-team-content
demo "query --uid 1001 $LAYER/bob q2 kind eq string decision" && fail demo-q2-bob-answered
grep -q 'Permission denied' /tmp/demo.out || fail demo-q2-bob-errno
demo "query --uid 1001 $LAYER kind eq string decision" && fail demo-v1-user-answered
grep -q 'Operation not permitted' /tmp/demo.out || fail demo-v1-user-errno
demo "query $LAYER kind eq string decision" || fail demo-v1-root
[ "$(wc -l < /tmp/demo.out)" -eq 4 ] || fail demo-v1-root-count
demo "query $LAYER build" || fail demo-build
demo "query $LAYER info" || fail demo-info
grep -q 'domain_depth=1 heterogeneous=1 fallback_domains=0' /tmp/demo.out || fail demo-info-counts
# ADR-0011 F1: the index counters sum every user's memories; root gets them, a user gets zeros
grep -q 'counters=shown' /tmp/demo.out || fail demo-info-root-counters
demo "query --uid 1001 $LAYER info" || fail demo-info-user
grep -q 'domain_depth=1 heterogeneous=0 fallback_domains=0 counters=hidden' /tmp/demo.out || fail demo-info-user-hidden
grep -q ' used=0 entries=0 inodes=0$' /tmp/demo.out || fail demo-info-user-counters
umount "$LAYER" || fail demo-umount
rm -rf "$LOWER/alice" "$LOWER/bob" "$LOWER/team" /tmp/demo.out || fail demo-cleanup
umount "$LOWER" || fail demo-lower-umount
echo "DEMO_PASS: QUERY2 per domain, v1 refused to a user, heterogeneous file left out"
fi

# Phase 2e: acceptance with clients that do not know MoobFS (git, SQLite), an own memory
# client, power loss under dm-log-writes and I/O errors under dm-flakey.
# shellcheck disable=SC2031   # sets PATH afresh; the subshell change in demo() is meant to be lost
export PATH="$TOOLS":/bin:/usr/bin:/sbin:/usr/sbin
export HOME=/tmp GIT_CONFIG_NOSYSTEM=1 GIT_EXEC_PATH=/usr/lib/git-core GIT_TEMPLATE_DIR=/nonexistent
export DM_DISABLE_UDEV=1
remember() {   # remember <mount> <relative path> <kind> <score> : the client convention of spec-m2 §6
    tmp="$1/.tmp.$$"
    printf '# %s\n\nmemory %s\n' "$2" "$2" > "$tmp" || return 1
    "$BIN/moobfs-attr" set "$tmp" kind string "$3" || return 1
    "$BIN/moobfs-attr" set "$tmp" score int64 "$4" || return 1
    "$BIN/moobfs-attr" set "$tmp" created time 1760000000000000000 || return 1
    mkdir -p "$(dirname "$1/$2")" || return 1
    sync "$tmp" 2>/dev/null || sync
    mv "$tmp" "$1/$2" || return 1
    sync    # a rename is durable only after the parent directory is synced; clients must fsync it
}
SCRATCH=$DEV_SCRATCH; LOGDEV=$DEV_LOG
if want clients; then
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail acc-lower-mount
mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail acc-layer-mount
# git: a repository living on the layer, with memories as tracked files
mkdir -p "$LAYER/repo" && cd "$LAYER/repo" || fail acc-repo-dir
git init -q . 2>/dev/null || fail acc-git-init
for i in 1 2 3; do
    remember "$LAYER/repo" "notes/n$i.md" note $((i * 7)) || fail "acc-remember-$i"
    git add -A || fail "acc-git-add-$i"
    git -c user.name=moob -c user.email=moob@test commit -q -m "memory $i" || fail "acc-git-commit-$i"
done
[ "$(git log --oneline | wc -l)" -eq 3 ] || fail acc-git-log
[ -z "$(git status --porcelain)" ] || fail acc-git-status
git fsck --strict --no-progress 2>&1 | grep -v '^$' && fail acc-git-fsck
git cat-file -p HEAD:notes/n2.md | grep -q 'memory notes/n2.md' || fail acc-git-content
cd /
"$BIN/query" "$LAYER" kind eq string note score gt int64 10 > /tmp/k.txt || fail acc-query
[ "$(wc -l < /tmp/k.txt)" -eq 2 ] || fail acc-query-count
# SQLite in WAL mode: a writer and a reader at the same time, then integrity_check.
# Run as a controlled experiment: directly on the lower fs (control), on the layer without a
# concurrent reader, and on the layer with one. Counts are printed before any verdict.
sqlite_run() {   # sqlite_run <writer db path> <reader db path or -> <mode wal|delete> <label> [vfs]
    DB=$1; RDB=$2; MODE=$3
    VFS=${5:-}
    # concurrent CLI processes wait for fcntl locks instead of failing
    if [ -n "$VFS" ]; then sq() { sqlite3 -vfs "$VFS" -cmd ".timeout 10000" "$@"; }; else sq() { sqlite3 -cmd ".timeout 10000" "$@"; }; fi
    rm -f "$DB" "$DB-wal" "$DB-shm" "$DB-journal"
    sq "$DB" "PRAGMA journal_mode=$MODE; CREATE TABLE memories(id INTEGER PRIMARY KEY, path TEXT, score INT);" | grep -qi "$MODE" || fail "sqlite-mode-$4"
    ( for i in $(seq 1 200); do sq "$DB" "INSERT INTO memories(path, score) VALUES('p$i', $i);" || { echo "writer failed at $i ($4)"; exit 1; }; done ) &
    writer=$!
    reads=0
    if [ "$RDB" != - ]; then
        while kill -0 $writer 2>/dev/null; do sq "$RDB" 'SELECT count(*) FROM memories;' > /dev/null || echo "reader error ($4)"; reads=$((reads + 1)); done
    fi
    wait $writer || echo "writer exit code $? ($4)"
    count=$(sq "$DB" 'SELECT count(*) FROM memories;')
    integrity=$(sq "$DB" 'PRAGMA integrity_check;')
    missing=$(sq "$DB" "WITH RECURSIVE s(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM s WHERE x<200) SELECT group_concat(x) FROM s WHERE x NOT IN (SELECT score FROM memories);")
    echo "SQLITE_RESULT $4: rows=$count integrity=$integrity reads=$reads missing=[$missing]"
    [ "$count" = 200 ]
}
sqlite_run "$LOWER/c1.db" "$LOWER/c1.db" wal lower-wal; r1=$?
sqlite_run "$LAYER/a1.db" - wal layer-wal-alone; r2=$?
sqlite_run "$LAYER/m1.db" "$LAYER/m1.db" wal layer-wal; r3=$?
sqlite_run "$LAYER/m2.db" "$LAYER/m2.db" delete layer-rollback; r4=$?
sqlite_run "$LAYER/m3.db" "$LAYER/m3.db" wal layer-wal-unix-excl unix-excl; r5=$?
sqlite_run "$LAYER/m5.db" "$LAYER/m5.db" wal layer-wal-again; r6=$?
echo "SQLITE_VARIANTS: lower=$r1 alone=$r2 layer=$r3 rollback=$r4 excl=$r5 again=$r6"
[ $r1 -eq 0 ] || fail acc-sqlite-control
[ $r2 -eq 0 ] || fail acc-sqlite-layer-alone
[ $r3 -eq 0 ] && [ $r6 -eq 0 ] || fail acc-sqlite-layer-reader
echo "SQLITE_CONCURRENT_OK"
"$BIN/moobfs-check" "$LOWER" > /dev/null || fail acc-check
umount "$LAYER" || fail acc-layer-umount
umount "$LOWER" || fail acc-lower-umount
echo "ACCEPTANCE_CLIENTS_PASS"
fi
if want powerloss; then
# Power loss: format and use a device under dm-log-writes, then replay the log to each mark
# on a zeroed disk and check that every memory completed before the mark is whole.
dd if=/dev/zero of="$SCRATCH" bs=1M count=64 2>/dev/null || fail lw-zero
"$TOOLS/dmsetup" create lw --table "0 $(blockdev --getsz "$SCRATCH") log-writes $SCRATCH $LOGDEV" || fail lw-create
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 /dev/mapper/lw || fail lw-mkfs
"$TOOLS/dmsetup" message lw 0 mark mkfs || fail lw-mark-mkfs
mount -t ext4 /dev/mapper/lw "$LOWER" || fail lw-lower-mount
mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail lw-layer-mount
for i in 1 2 3 4; do
    remember "$LAYER" "mem/m$i.md" decision $i || fail "lw-remember-$i"
    "$TOOLS/dmsetup" message lw 0 mark "m$i" || fail "lw-mark-$i"
done
# syncfs on the layer, with no fsync of the file, must make it durable in the lower filesystem
mkdir -p "$LAYER/mem" && printf 'kept by syncfs\n' > "$LAYER/mem/syncfs.md" || fail lw-syncfs-write
"$BIN/layer" syncfs "$LAYER" || fail lw-syncfs
"$TOOLS/dmsetup" message lw 0 mark sf || fail lw-mark-sf
umount "$LAYER" || fail lw-layer-umount
umount "$LOWER" || fail lw-lower-umount
"$TOOLS/dmsetup" message lw 0 mark end || fail lw-mark-end
"$TOOLS/dmsetup" remove --retry lw || fail lw-remove
check_mark() {   # replay up to a mark; memories 1..$2 must be whole, later ones absent
    dd if=/dev/zero of="$SCRATCH" bs=1M count=64 2>/dev/null || return 1
    "$BIN/replay-log" --log "$LOGDEV" --replay "$SCRATCH" --end-mark "$1" || return 1
    mount -t ext4 "$SCRATCH" "$LOWER" && umount "$LOWER" || return 1      # journal recovery, as after a reboot
    "$TOOLS/e2fsck" -fn "$SCRATCH" > /tmp/fsck.txt 2>&1 || { cat /tmp/fsck.txt; return 1; }
    mount -t ext4 -o ro "$SCRATCH" "$LOWER" || return 1
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || return 1
    n=0
    for i in 1 2 3 4; do
        if [ "$i" -le "$2" ]; then
            grep -q "memory mem/m$i.md" "$LAYER/mem/m$i.md" || return 1
            [ "$("$BIN/moobfs-attr" get "$LAYER/mem/m"$i.md score)" = "$(printf 'score\tint64\t%s' $i)" ] || return 1
        else
            [ ! -e "$LAYER/mem/m$i.md" ] || return 1
        fi
    done
    if [ "${3:-}" = syncfs ]; then grep -q 'kept by syncfs' "$LAYER/mem/syncfs.md" || return 1; fi
    "$BIN/query" "$LAYER" kind eq string decision > /tmp/k.txt || return 1
    [ "$(wc -l < /tmp/k.txt)" -eq "$2" ] || return 1
    for leftover in "$LOWER/.tmp."*; do [ -e "$leftover" ] && echo "note: a temporary file survived the crash at $1 (allowed)"; break; done
    umount "$LAYER" && umount "$LOWER"
}
check_mark mkfs 0 || fail lw-check-mkfs
check_mark m1 1 || fail lw-check-m1
check_mark m2 2 || fail lw-check-m2
check_mark m4 4 || fail lw-check-m4
check_mark sf 4 syncfs || fail lw-check-syncfs
check_mark end 4 syncfs || fail lw-check-end
echo "POWER_LOSS_REPLAY_PASS: marks mkfs m1 m2 m4 sf end"
fi
if want ioerror; then
# I/O errors: the lower device starts erroring every write; errors must reach the caller,
# nothing may crash, and the tree must come back clean once the device is healthy again.
dd if=/dev/zero of="$SCRATCH" bs=1M count=64 2>/dev/null || fail fl-zero
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 "$SCRATCH" || fail fl-mkfs
SZ=$(blockdev --getsz "$SCRATCH")
"$TOOLS/dmsetup" create fl --table "0 $SZ linear $SCRATCH 0" || fail fl-create
mount -t ext4 /dev/mapper/fl "$LOWER" || fail fl-lower-mount
mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail fl-layer-mount
remember "$LAYER" "ok.md" note 1 || fail fl-remember-ok
sync
"$TOOLS/dmsetup" suspend fl && dmsetup reload fl --table "0 $SZ flakey $SCRATCH 0 0 1 1 error_writes" && dmsetup resume fl || fail fl-reload-down
remember "$LAYER" "lost.md" note 2 2>/dev/null && sync && echo "note: writes were absorbed by the page cache before the device reported errors"
sync 2>/dev/null
"$TOOLS/dmsetup" suspend --noflush --nolockfs fl && dmsetup reload fl --table "0 $SZ linear $SCRATCH 0" && dmsetup resume fl || fail fl-reload-up
umount "$LAYER" 2>/dev/null || true
umount "$LOWER" 2>/dev/null || true
"$TOOLS/dmsetup" remove --retry fl || fail fl-remove
"$TOOLS/e2fsck" -fy "$SCRATCH" > /tmp/fsck.txt 2>&1; rc=$?; [ $rc -le 1 ] || { cat /tmp/fsck.txt; fail fl-fsck; }
mount -t ext4 "$SCRATCH" "$LOWER" || fail fl-remount
mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail fl-layer-remount
grep -q 'memory ok.md' "$LAYER/ok.md" || fail fl-ok-content
"$BIN/moobfs-check" "$LOWER" > /dev/null || fail fl-check
umount "$LAYER" && umount "$LOWER" || fail fl-final-umount
echo "IO_ERROR_INJECTION_PASS"
fi
if want reserve; then
# Reserved space: an ordinary user writing through the layer cannot spend the blocks ext4
# reserves. First with a reserve owner other than root, where only CAP_SYS_RESOURCE in the
# mounter credentials could spend it (lowered, as overlayfs, journal 0069); then with the default
# reserve owner, uid 0, which ext4 grants by the fsuid of the writing task: writes run with the
# writer's fsuid, not the mounter's (finding F4, journal 0132).
for opts in resuid=4242 defaults; do
    "$TOOLS/mke2fs" -q -F -t ext4 -b 4096 "$SCRATCH" || fail "rs-mkfs-$opts"
    mount -t ext4 -o "$opts" "$SCRATCH" "$LOWER" || fail "rs-lower-mount-$opts"
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail "rs-layer-mount-$opts"
    "$BIN/layer" reserve "$LAYER" "$LOWER" || fail "rs-reserve-$opts"
    umount "$LAYER" && umount "$LOWER" || fail "rs-final-umount-$opts"
done
fi
if want casefold; then
# A casefolded lower directory (issue #95, journal 0136): the layer's names are case-sensitive, so
# it refuses a casefolded directory and every name in it, and a casefolded lower root, as overlayfs
# refuses layers whose casefolding differs. Skipped when the kernel has no casefolding.
if "$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -O casefold "$SCRATCH" 2>/dev/null &&
   mount -t ext4 "$SCRATCH" "$LOWER" 2>/dev/null; then
    "$BIN/layer" cfsetup "$LOWER" || fail cf-setup
    mount -t moobfs_layer -o lower="$LOWER",domain_depth=0 none "$LAYER" || fail cf-layer-mount
    "$BIN/layer" cfcheck "$LAYER" "$LOWER" || fail cf-check
    "$BIN/query" "$LAYER" build > /dev/null || fail cf-build
    umount "$LAYER" || fail cf-layer-umount
    if mount -t moobfs_layer -o lower="$LOWER/ci" none "$LAYER" 2>/dev/null; then
        umount "$LAYER"; fail cf-root-accepted
    fi
    umount "$LOWER" || fail cf-umount
    echo "CASEFOLD_REFUSED_PASS"
else
    echo "CASEFOLD_SKIPPED: no casefolding in this kernel or mke2fs"
fi
fi
# Tracepoints of the index (journal 0102): tr_on clears the buffer and enables the named events
# of the moobfs system, tr_count counts one event in the buffer. It also turns the ring buffer
# on: tests/query-build-moved.c and tests/deadscan.c leave tracing_on at 0.
TR=/sys/kernel/tracing
tr_on() {
    [ -e $TR/trace ] || mount -t tracefs nodev $TR || return 1
    echo 1 > $TR/tracing_on || return 1
    echo > $TR/trace || return 1
    for e in "$@"; do echo 1 > $TR/events/moobfs/"$e/enable" || return 1; done
}
tr_off() { for e in "$@"; do echo 0 > $TR/events/moobfs/"$e/enable"; done; }
tr_count() { grep -c " $1: " $TR/trace; }
if want fbchunk; then
# Chunks of a query with per-result checks (journal 0319): sized to the results still missing,
# grown while checks refuse candidates. Domain df holds 300 notes with a time each, the 150
# newest in df/sub; a chmod of the empty df/other switches the domain to per-result checks. The
# five newest as uid 1001 must gather at most six candidates in one chunk (a full chunk of 256
# before the correction). Then df/sub is closed (0700) after the build: its files stay in the
# domain's partition and the checks refuse them, so the answer must skip 150 refusals and still
# take few chunks.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail fb-lower-mount
rm -rf "$LOWER/fb" && mkdir -m 755 "$LOWER/fb" || fail fb-mkdir
mount -t moobfs_layer -o lower="$LOWER/fb" none "$LAYER" || fail fb-mount
mkdir -m 755 "$LAYER/df" "$LAYER/df/sub" "$LAYER/df/other" || fail fb-domain
for i in $(seq 1 300); do
    if [ "$i" -gt 150 ]; then f=$LAYER/df/sub/f$i.md; else f=$LAYER/df/f$i.md; fi
    echo "$i" > "$f" && chmod 0644 "$f" &&
        "$BIN/moobfs-attr" set "$f" kind string note >/dev/null &&
        "$BIN/moobfs-attr" set "$f" created time $((i * 1000)) >/dev/null || fail fb-files
done
"$BIN/query" --uid 1001 "$LAYER/df" q2 kind eq string note > /dev/null || fail fb-build
chmod 0700 "$LAYER/df/other" || fail fb-chmod
"$BIN/query" "$LAYER" info | grep -q 'fallback_domains=[1-9]' || fail fb-not-in-fallback
fbq() {   # tag expected-first-file: the five newest notes as uid 1001
    tr_on moobfs_query_chunk || fail "fb-trace-on-$1"
    "$BIN/query" --uid 1001 "$LAYER/df" q2 --order created time desc --limit 5 kind eq string note > /tmp/fb.txt || fail "fb-query-$1"
    tr_off moobfs_query_chunk
    grep ' moobfs_query_chunk: ' $TR/trace | sed 's/^.*moobfs_query_chunk: /  fb '"$1"': /' > /tmp/fb.tr
    cat /tmp/fb.tr
    [ "$(wc -l < /tmp/fb.txt)" -eq 5 ] || { cat /tmp/fb.txt; fail "fb-count-$1"; }
    [ "$(head -1 /tmp/fb.txt | cut -f2)" = "$2" ] || { cat /tmp/fb.txt; fail "fb-first-$1"; }
    grep -q 'check=1' /tmp/fb.tr || fail "fb-not-checked-$1"
    fb_chunks=$(wc -l < /tmp/fb.tr)
    fb_cand=$(sed 's/.*ncand=\([0-9]*\).*/\1/' /tmp/fb.tr | awk '{ s += $1 } END { print s + 0 }')
}
fbq readable sub/f300.md
[ "$fb_chunks" -eq 1 ] && [ "$fb_cand" -le 6 ] || fail "fb-readable-gathered-$fb_cand-in-$fb_chunks-chunks"
fb_first=$fb_cand
chmod 0700 "$LAYER/df/sub" || fail fb-close-sub
fbq refused f150.md
[ "$fb_chunks" -ge 2 ] && [ "$fb_chunks" -le 8 ] || fail "fb-refused-took-$fb_chunks-chunks"
echo "FALLBACK_CHUNK_PASS: the five newest in fallback gathered $fb_first candidates in one chunk; past 150 refusals, $fb_cand candidates in $fb_chunks chunks"
umount "$LAYER" && rm -rf "$LOWER/fb" && umount "$LOWER" || fail fb-cleanup
fi
if want ixyield; then
# ADR-0048 (journal 0321): a query's chunk ends early when a writer waits for the index lock.
# 4000 notes in domain q; four loops set an attribute on the files of domain w, each set taking
# the index lock for writing, while queries of the 4000 notes run with the moobfs_query_chunk
# tracepoint on. Each kind of query must see at least one chunk end with yielded=1, within 20
# queries, and every answer must equal the user-space oracle (the writers touch no note). How
# long a writer waits is not judged here: a VM's timings are not a measurement (journal 0321).
# Journal 0323 (review findings R1, R4) adds the QUERY2 plain scan, QUERY3 and the equality plan
# (two equality terms): there the walk that picks the shortest run must yield too, which shows
# as a chunk that ends with no candidate (ncand=0) and yielded=1.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail iy-lower-mount
rm -rf "$LOWER/iy" && mkdir -m 755 "$LOWER/iy" || fail iy-mkdir
mount -t moobfs_layer -o lower="$LOWER/iy",domain_depth=1 none "$LAYER" || fail iy-mount
mkdir -p "$LAYER/q" "$LAYER/w" || fail iy-dirs
for i in $(seq 1 4000); do
    echo "$i" > "$LAYER/q/n$i.md" && "$BIN/moobfs-attr" set "$LAYER/q/n$i.md" kind string note >/dev/null &&
        "$BIN/moobfs-attr" set "$LAYER/q/n$i.md" tag string t >/dev/null || fail iy-notes
done
for i in $(seq 1 16); do
    : > "$LAYER/w/w$i" && "$BIN/moobfs-attr" set "$LAYER/w/w$i" tick int64 0 >/dev/null || fail iy-wfiles
done
"$BIN/moobfs-index" "$LOWER/iy" kind eq string note > /tmp/iy-o.txt || fail iy-oracle
[ "$(wc -l < /tmp/iy-o.txt)" -eq 4000 ] || fail iy-oracle-count
"$BIN/moobfs-index" --domain "$LOWER/iy/q" kind eq string note > /tmp/iy-o2.txt || fail iy-oracle2
"$BIN/moobfs-index" --domain "$LOWER/iy/q" kind eq string note tag eq string t > /tmp/iy-ol.txt || fail iy-oracle-leap
[ "$(wc -l < /tmp/iy-o2.txt)" -eq 4000 ] && [ "$(wc -l < /tmp/iy-ol.txt)" -eq 4000 ] || fail iy-oracle2-count
rm -f /tmp/iy-stop
for k in 1 2 3 4; do
    (
        n=0
        while [ ! -e /tmp/iy-stop ]; do
            "$BIN/moobfs-attr" set "$LAYER/w/w$(( (n % 4) * 4 + k ))" tick int64 $n >/dev/null || { echo fail > /tmp/iy-w$k; exit 1; }
            n=$((n + 1))
        done
        echo "$n" > /tmp/iy-w$k
    ) &
done
iyrun() {   # tag, the pattern a yielded chunk must match, the oracle file ("-": none), the query
    iy_tag=$1; iy_pat=$2; iy_or=$3; shift 3
    iy_q=0; iy_y=0; iy_chunks=0
    while [ $iy_q -lt 20 ] && [ "$iy_y" -eq 0 ]; do
        iy_q=$((iy_q + 1))
        tr_on moobfs_query_chunk || { touch /tmp/iy-stop; wait; fail "iy-trace-on-$iy_tag"; }
        "$@" > /tmp/iy-k.txt || { touch /tmp/iy-stop; wait; cat /tmp/iy-k.txt; fail "iy-query-$iy_tag-$iy_q"; }
        tr_off moobfs_query_chunk
        if [ "$iy_or" != - ]; then
            cmp -s /tmp/iy-k.txt "$iy_or" || { touch /tmp/iy-stop; wait; diff /tmp/iy-k.txt "$iy_or" | head; fail "iy-answer-$iy_tag-$iy_q"; }
        fi
        iy_chunks=$(tr_count moobfs_query_chunk)
        iy_y=$(grep -c " moobfs_query_chunk: .*$iy_pat" $TR/trace)
    done
    grep ' moobfs_query_chunk: ' $TR/trace | sed "s/^.*moobfs_query_chunk: /  iy $iy_tag: /" | head -6
    [ "$iy_y" -gt 0 ] || { touch /tmp/iy-stop; wait; fail "iy-no-yield-$iy_tag (20 queries, no chunk matched '$iy_pat'; last query $iy_chunks chunks)"; }
    echo "  iy $iy_tag: query $iy_q had $iy_y of $iy_chunks chunks match '$iy_pat'"
}
iyrun v1 'yielded=1' /tmp/iy-o.txt "$BIN/query" "$LAYER" kind eq string note
iyrun query2 'yielded=1' /tmp/iy-o2.txt "$BIN/query" "$LAYER/q" q2 kind eq string note
iyrun leap 'ncand=0 .*yielded=1' /tmp/iy-ol.txt "$BIN/query" "$LAYER/q" q2 kind eq string note tag eq string t
iyrun query3 'yielded=1' - "$BIN/proj" "$LAYER/q" check --proj kind tag -- kind eq string note
grep -q '^PROJ_CHECK results=4000 .* incomplete=0$' /tmp/iy-k.txt || { touch /tmp/iy-stop; wait; cat /tmp/iy-k.txt; fail iy-query3-check; }
touch /tmp/iy-stop; wait
for k in 1 2 3 4; do grep -qE '^[0-9]+$' /tmp/iy-w$k || fail "iy-writer-$k"; done
iy_sets=$(cat /tmp/iy-w1 /tmp/iy-w2 /tmp/iy-w3 /tmp/iy-w4 | awk '{ s += $1 } END { print s + 0 }')
[ "$iy_sets" -gt 0 ] || fail "iy-no-writes (the writers set nothing: the test proved nothing)"
echo "IXYIELD_PASS: v1, QUERY2, the equality plan's shortest-run walk and QUERY3 over 4000 notes each yielded the index lock beside $iy_sets attribute sets; every answer equal to the oracle"
rm -f /tmp/iy-stop /tmp/iy-w1 /tmp/iy-w2 /tmp/iy-w3 /tmp/iy-w4
umount "$LAYER" && rm -rf "$LOWER/iy" && umount "$LOWER" || fail iy-cleanup
fi
if want buildrace; then
# ADR-0012: the index of a domain is built by the first query on it, with the domain still
# being written. tests/buildrace.c writes, renames and unlinks inside each domain while the
# first query builds it; whatever the interleaving, every domain must then equal the oracle,
# and again after the mount-wide query has built what is left.
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "br-lower-mount-$fs"
    rm -rf "$LOWER/br" && mkdir -m 755 "$LOWER/br" || fail "br-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/br",domain_depth=1 none "$LAYER" || fail "br-mount-$fs"
    for d in $(seq 0 23); do
        dd=$LAYER/$(printf 'r%03d' "$d")
        mkdir -p "$dd/s/t" "$dd/u" || fail "br-domain-$fs"
        for i in $(seq 0 59); do
            f=$dd/$(printf 'f%04d' "$i"); : > "$f"
            [ $((i % 3)) -eq 0 ] || "$BIN/moobfs-attr" set "$f" kind string k$((i % 4)) > /dev/null || fail "br-attr-$fs"
        done
        echo t > "$dd/s/t/inner" && "$BIN/moobfs-attr" set "$dd/s/t/inner" kind string k1 > /dev/null || fail "br-inner-$fs"
    done
    umount "$LAYER" || fail "br-umount-$fs"
    mount -t moobfs_layer -o lower="$LOWER/br",domain_depth=1 none "$LAYER" || fail "br-remount-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'domains_built=0 ' || { "$BIN/query" "$LAYER" info; fail "br-built-at-mount-$fs"; }
    # the scan sleeps between reading a file and storing it, so that writes do land in the
    # window the counter check protects; without the delay this test passes with the check
    # removed. Not longer than this: at 300 us nearly every reading saw a write and no build
    # ever finished (EAGAIN for ever), which is the starvation journal 0098 records as a limit.
    tr_on moobfs_scan_reread || fail "br-trace-on-$fs"
    echo 40 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "br-delay-$fs"
    run_logged /tmp/br.txt "$BIN/buildrace" "$LAYER" 24 60; rc=$?
    echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us
    [ $rc -eq 0 ] || fail "br-run-$fs"
    grep -q '^BUILDRACE_DONE' /tmp/br.txt || fail "br-done-$fs"
    retries=$(tr_count moobfs_scan_reread)
    tr_off moobfs_scan_reread
    [ "$retries" -gt 0 ] || fail "br-no-write-landed-in-the-window-$fs (the test proved nothing)"
    br_cmp() {
        for p in "$LOWER/br/"*; do
            d=${p##*/}
            for q in "kind exists - -" "kind eq string k1" "score ge int64 50"; do
                # $q holds one condition as four words; it is split on purpose
                # shellcheck disable=SC2086
                "$BIN/query" "$LAYER/$d" q2 $q | cut -f2 | sort > /tmp/br.k || return 1
                # shellcheck disable=SC2086
                "$BIN/moobfs-index" --domain "$LOWER/br/$d" $q | cut -f2 | sort > /tmp/br.o || return 1
                cmp -s /tmp/br.k /tmp/br.o || { echo "domain $d, $q: kernel $(wc -l < /tmp/br.k) oracle $(wc -l < /tmp/br.o)"; diff /tmp/br.k /tmp/br.o | grep '^[-+<>][^-+]' | head -6; return 1; }
            done
        done
    }
    br_cmp || fail "br-index-differs-from-oracle-$fs"
    # A directory moved below a private one, inside the domain: its files stop being reachable
    # by whoever can only traverse the domain, and must leave the domain's answers. The rename
    # makes the domain stale and the next query builds it again with the new placement.
    mkdir -p "$LAYER/r000/open/box" "$LAYER/r000/priv" && chmod 0700 "$LAYER/r000/priv" || fail "br-priv-mkdir-$fs"
    echo x > "$LAYER/r000/open/box/secret" && "$BIN/moobfs-attr" set "$LAYER/r000/open/box/secret" kind string moved > /dev/null || fail "br-priv-attr-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/r000" q2 kind eq string moved | wc -l)" -eq 1 ] || fail "br-priv-before-$fs"
    mv "$LAYER/r000/open/box" "$LAYER/r000/priv/box" || fail "br-priv-mv-$fs"
    [ "$("$BIN/query" --uid 1001 "$LAYER/r000" q2 kind eq string moved | wc -l)" -eq 0 ] || fail "br-moved-under-private-directory-still-answered-$fs"
    [ "$("$BIN/query" "$LAYER" kind eq string moved | wc -l)" -eq 1 ] || fail "br-priv-still-indexed-$fs"   # the mount-wide query sees it
    rm -rf "$LAYER/r000/priv" "$LAYER/r000/open" || fail "br-priv-rm-$fs"
    "$BIN/query" "$LAYER" build || fail "br-build-all-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'domains_built=25 ' || { "$BIN/query" "$LAYER" info; fail "br-built-count-$fs"; }
    br_cmp || fail "br-index-differs-after-build-all-$fs"
    f=$("$BIN/query" "$LAYER" info | sed -n 's/.* flags=\([0-9a-fx]*\) .*/\1/p')
    [ $(( f & 8 )) -eq 0 ] || fail "br-index-incomplete-$fs"
    # A chmod to 0600 while the first build of a new domain reads the file (journal 0152): the
    # reading is repeated, and the file's own homogeneity must be decided again with it, or the
    # file stays in the answers to a caller that can no longer read it. The scan sleeps one
    # second per file so that the chmod, 0.3 s in, lands inside the reading.
    tr_on moobfs_scan_reread || fail "br-chmod-trace-on-$fs"
    echo 1000000 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "br-chmod-delay-$fs"
    "$BIN/chmodrace" "$LAYER/chmodrace" 300000 > /tmp/br-chmod.txt; rc=$?
    echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us
    cr_retries=$(tr_count moobfs_scan_reread)
    tr_off moobfs_scan_reread
    cat /tmp/br-chmod.txt
    [ $rc -ne 1 ] || fail "br-chmod-during-build-still-answered-$fs"
    [ $rc -eq 0 ] || fail "br-chmod-run-$fs"
    [ "$cr_retries" -gt 0 ] || fail "br-chmod-not-in-the-window-$fs (the test proved nothing)"
    # Finding 1 of issue #195 (journal 0310): a domain that fits index_build_work is not refused
    # with E2BIG, "too large", because writers made its build read and scan again. With the
    # smallest allowance every domain is first built with no writer, which shows it fits; the
    # same domains, on a new mount, are then built under the writers of tests/buildrace.c.
    umount "$LAYER" || fail "br-small-umount-$fs"
    mount -t moobfs_layer -o lower="$LOWER/br",domain_depth=1,index_build_work=1024 none "$LAYER" || fail "br-small-mount-$fs"
    for p in "$LOWER/br/"r*; do
        "$BIN/query" "$LAYER/${p##*/}" q2 kind exists - - > /dev/null || fail "br-small-quiet-${p##*/}-$fs"
    done
    umount "$LAYER" || fail "br-small-umount2-$fs"
    mount -t moobfs_layer -o lower="$LOWER/br",domain_depth=1,index_build_work=1024 none "$LAYER" || fail "br-small-mount2-$fs"
    tr_on moobfs_domain_build || fail "br-small-trace-on-$fs"
    echo 40 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "br-small-delay-$fs"
    run_logged /tmp/br-small.txt "$BIN/buildrace" "$LAYER" 24 60; rc=$?
    echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us
    sm_builds=$(tr_count moobfs_domain_build)
    sm_e2big=$(grep -c ' moobfs_domain_build: .* err=-7 ' $TR/trace)
    sm_again=$(grep -c ' moobfs_domain_build: .* err=-11 ' $TR/trace)
    tr_off moobfs_domain_build
    echo "br-small-$fs: builds=$sm_builds e2big=$sm_e2big eagain=$sm_again"
    grep ' moobfs_domain_build: .* err=-' $TR/trace | sed 's/^.*moobfs_domain_build: /br-small-refused: /' | head -5
    [ $rc -eq 0 ] || fail "br-small-budget-refused-a-domain-that-fits-$fs"
    br_cmp || fail "br-small-index-differs-from-oracle-$fs"
    umount "$LAYER" && rm -rf "$LOWER/br" && umount "$LOWER" || fail "br-cleanup-$fs"
    echo "BUILD_RACE_PASS: $fs, $(cut -d' ' -f2- /tmp/br.txt) readings_repeated=$retries; every domain equal to the oracle; chmod during a build: absent"
done
fi
if want hookrace; then
# Findings F1 and F2 of the TLA+ model of the index loader (formal/README.md, journal 0266).
# F1: a write during the first build makes a record with one attribute, a rename leaves the file
# to its hook, and the build ends before the hook runs (rename_hook_delay_us holds it), which
# must still read the file whole. F2: an unlink of one of two names while the scan reads the file
# through it; the record must not keep the removed name (the reading is repeated: the tracepoint
# counts it, or the unlink missed the window and the test proved nothing). The same with the name
# removed by a rename of another file over it, which has its own call of the hook.
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "hr-lower-mount-$fs"
    rm -rf "$LOWER/hr" && mkdir -m 755 "$LOWER/hr" || fail "hr-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/hr",domain_depth=1 none "$LAYER" || fail "hr-mount-$fs"
    "$BIN/hookrace" "$LAYER" mv rename || fail "hr-rename-$fs"
    tr_on moobfs_scan_reread || fail "hr-trace-on-$fs"
    "$BIN/hookrace" "$LAYER" ul unlink; rc=$?
    hr_retries=$(tr_count moobfs_scan_reread)
    tr_off moobfs_scan_reread
    [ $rc -eq 0 ] || fail "hr-unlink-$fs"
    [ "$hr_retries" -gt 0 ] || fail "hr-unlink-not-in-the-window-$fs (the test proved nothing)"
    tr_on moobfs_scan_reread || fail "hr-trace-on-rv-$fs"
    "$BIN/hookrace" "$LAYER" rv renameover; rc=$?
    hr_rv_retries=$(tr_count moobfs_scan_reread)
    tr_off moobfs_scan_reread
    [ $rc -eq 0 ] || fail "hr-renameover-$fs"
    [ "$hr_rv_retries" -gt 0 ] || fail "hr-renameover-not-in-the-window-$fs (the test proved nothing)"
    umount "$LAYER" && rm -rf "$LOWER/hr" && umount "$LOWER" || fail "hr-cleanup-$fs"
    echo "HOOK_RACE_PASS: $fs, rename hook after the build: whole; unlink during the reading: readings_repeated=$hr_retries"
    echo "HOOK_RACE_RENAMEOVER_PASS: $fs, rename over one name during the reading: readings_repeated=$hr_rv_retries"
done
fi
if want deeptree; then
# Finding R2-1 (journals 0153 and 0156): where_is() walks at most 64 components, so the write
# paths place nothing deeper (a chmod there sets no fallback, a value change is not applied)
# and the scan leaves deeper names out of the index. tests/review-deep-tree.c builds a chain of
# directories in a fresh domain, lets uid 1001 query it, then makes one of them private and
# changes the file's value: the control (file at depth 12, private directory at depth 6) hides
# the file; a file at depth 68 under a private directory at depth 66, and one at depth 72 whose
# value changed, were never answered (before=0), so neither is answered stale afterwards.
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "dt-lower-mount-$fs"
    rm -rf "$LOWER/dt" && mkdir -m 755 "$LOWER/dt" || fail "dt-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/dt",domain_depth=1 none "$LAYER" || fail "dt-mount-$fs"
    echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "dt-delay-$fs"
    run_logged /tmp/dt.txt "$BIN/review-deep-tree" "$LAYER/control" 10 5 || fail "dt-control-run-$fs"
    grep -q 'REVIEW2_RESULT depth=10 chmod_depth=5 uid=1001 before=1 exists=0 eq_x=0 eq_y=0 open=-1 errno=13 ' /tmp/dt.txt ||
        fail "dt-control-$fs"
    run_logged /tmp/dt.txt "$BIN/review-deep-tree" "$LAYER/deep" 66 65 || fail "dt-deep-run-$fs"
    grep -q 'REVIEW2_RESULT depth=66 chmod_depth=65 uid=1001 before=0 exists=0 eq_x=0 eq_y=0 open=-1 errno=13 ' /tmp/dt.txt ||
        fail "dt-deep-indexed-$fs"
    run_logged /tmp/dt.txt "$BIN/review-deep-tree" "$LAYER/value" 70 0 || fail "dt-value-run-$fs"
    grep -q 'REVIEW2_RESULT depth=70 chmod_depth=0 uid=1001 before=0 exists=0 eq_x=0 eq_y=0 open=0 errno=0 ' /tmp/dt.txt ||
        fail "dt-value-indexed-$fs"
    umount "$LAYER" && rm -rf "$LOWER/dt" && umount "$LOWER" || fail "dt-cleanup-$fs"
    echo "DEEP_TREE_PASS: $fs"
done
fi
if want samedir; then
# Finding R2-2 (journals 0153 and 0156): a rename of a file within its directory while the
# first build of the domain reads it. The scan must not store the name it listed (a): the
# rename hook adopted the file under b. tests/review-samedir-rename.c renames 0.3 s into a
# reading the scan stretches to 1 s, then asks again once the inode is evicted, when only the
# record's name can give the path. The control renames after the build.
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "sd-lower-mount-$fs"
    rm -rf "$LOWER/sd" && mkdir -m 755 "$LOWER/sd" || fail "sd-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/sd",domain_depth=1 none "$LAYER" || fail "sd-mount-$fs"
    run_logged /tmp/sd.txt "$BIN/review-samedir-rename" "$LAYER/control" -1 || fail "sd-control-run-$fs"
    grep -q 'REVIEW2_RESULT samedir delay=-1 cached=1 after_drop=1 path_after_drop=b exists_b=1 exists_a=0$' /tmp/sd.txt ||
        fail "sd-control-$fs"
    tr_on moobfs_scan_reread || fail "sd-trace-on-$fs"
    echo 1000000 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "sd-delay-$fs"
    run_logged /tmp/sd.txt "$BIN/review-samedir-rename" "$LAYER/race" 300000; rc=$?
    echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us
    sd_retries=$(tr_count moobfs_scan_reread)
    tr_off moobfs_scan_reread
    [ $rc -eq 0 ] || fail "sd-race-run-$fs"
    grep -q '^RENAMED' /tmp/sd.txt &&
        grep -q 'REVIEW2_RESULT samedir delay=300000 cached=1 after_drop=1 path_after_drop=b exists_b=1 exists_a=0$' /tmp/sd.txt ||
        fail "sd-race-keeps-listing-name-$fs"
    [ "$sd_retries" -gt 0 ] || fail "sd-not-in-the-window-$fs (the test proved nothing)"
    umount "$LAYER" && rm -rf "$LOWER/sd" && umount "$LOWER" || fail "sd-cleanup-$fs"
    echo "SAMEDIR_RENAME_PASS: $fs readings_repeated=$sd_retries"
done
fi
if want longpath; then
# V3 of journal 0332, fixed in journal 0335: the scan of a build names a record with kasprintf()
# and no bound, while a write through the layer named it with dentry_path_raw() into one page and
# dropped a longer name, so the same file was answered with its name after the build and with
# none ("?") after a write. tests/longpath.c makes the file f 20 directories of 250 bytes below
# the domain directory d (a name of about 5,000 bytes, longer than a page and than PATH_MAX) with
# user.moob.kind=v; a privileged QUERY2 answers it after the build; longpath sets kind=w through
# the layer and the same query for w must give the same line: inode, the name cut to 255 bytes
# in the reply, "(truncated)".
# rm of busybox, and cd of its shell, use the full path, which the tree makes longer than
# PATH_MAX: peel it one level at a time, moving each level's subdirectory up to the top
lp_rmdeep() {
    mkdir "$1.peel" && mv "$1" "$1.peel/x" || return 1
    while lp_sub=$(find "$1.peel/x" -mindepth 1 -maxdepth 1 -type d | head -1) && [ -n "$lp_sub" ]; do
        mv "$lp_sub" "$1.peel/y" && rm -rf "$1.peel/x" && mv "$1.peel/y" "$1.peel/x" || return 1
    done
    rm -rf "$1.peel"
}
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "lp-lower-mount-$fs"
    { [ ! -e "$LOWER/lp" ] || lp_rmdeep "$LOWER/lp"; } && mkdir -p "$LOWER/lp/d" || fail "lp-mkdir-$fs"
    "$BIN/longpath" "$LOWER/lp/d" 20 250 || fail "lp-plant-$fs"
    mount -t moobfs_layer -o lower="$LOWER/lp",domain_depth=1 none "$LAYER" || fail "lp-mount-$fs"
    "$BIN/query" "$LAYER/d" q2 kind eq string v > /tmp/lp-build.txt || fail "lp-query-build-$fs"
    "$BIN/longpath" "$LAYER/d" 20 250 w || fail "lp-write-$fs"
    "$BIN/query" "$LAYER/d" q2 kind eq string w > /tmp/lp-write.txt || fail "lp-query-write-$fs"
    umount "$LAYER" || fail "lp-umount-$fs"
    cat /tmp/lp-build.txt /tmp/lp-write.txt
    [ "$(wc -l < /tmp/lp-build.txt)" -eq 1 ] && [ "$(wc -l < /tmp/lp-write.txt)" -eq 1 ] || fail "lp-results-$fs"
    lp_name=$(cut -f2 /tmp/lp-build.txt)
    [ "${#lp_name}" -eq 255 ] && [ "${lp_name%\?}" = "$lp_name" ] || fail "lp-build-unnamed-$fs (${#lp_name} bytes)"
    [ "$(cat /tmp/lp-build.txt)" = "$(cat /tmp/lp-write.txt)" ] || fail "lp-write-dropped-the-name-$fs"
    lp_rmdeep "$LOWER/lp" && umount "$LOWER" || fail "lp-cleanup-$fs"
    echo "LONG_PATH_NAME_PASS: $fs, a name over a page answered the same after the build and after a write through the layer"
done
fi
if want attrlist; then
# Finding R2-12 (journal 0156): the index reads at most XATTR_LIST_MAX (64 KiB) of a file's
# attribute list and leaves a file with a longer one out, which moobfs-check reports. ext4
# without ea_inode keeps a file's attributes in one block, so only btrfs and XFS can hold such
# a list. big gets a valid user.moob.kind and enough 255-byte user.pad.* names to pass 64 KiB;
# ctl the same kind alone. The build succeeds, answers ctl and leaves big out.
for fs in btrfs xfs; do
    case $fs in btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "r212-lower-mount-$fs"
    rm -rf "$LOWER/r212" && mkdir -m 755 "$LOWER/r212" "$LOWER/r212/d" || fail "r212-mkdir-$fs"
    echo big > "$LOWER/r212/d/big" && echo ctl > "$LOWER/r212/d/ctl" || fail "r212-files-$fs"
    "$BIN/moobfs-attr" set "$LOWER/r212/d/big" kind string pad || fail "r212-kind-big-$fs"
    "$BIN/moobfs-attr" set "$LOWER/r212/d/ctl" kind string pad || fail "r212-kind-ctl-$fs"
    "$BIN/layer" padattrs "$LOWER/r212/d/big" 300 || fail "r212-plant-$fs"
    "$BIN/moobfs-check" "$LOWER/r212" > /tmp/r212.json; rc=$?
    [ $rc -eq 2 ] || { cat /tmp/r212.json; fail "r212-check-status-$fs (exit $rc)"; }
    grep -q 'attribute list larger than 64 KiB: left out of the layer'"'"'s index' /tmp/r212.json ||
        { cat /tmp/r212.json; fail "r212-check-message-$fs"; }
    mount -t moobfs_layer -o lower="$LOWER/r212",domain_depth=1 none "$LAYER" || fail "r212-mount-$fs"
    "$BIN/query" "$LAYER/d" q2 kind eq string pad > /tmp/r212.k || fail "r212-build-$fs"
    cut -f2 /tmp/r212.k > /tmp/r212.p
    [ "$(cat /tmp/r212.p)" = ctl ] || { cat /tmp/r212.k; fail "r212-answer-$fs (want ctl only)"; }
    umount "$LAYER" && rm -rf "$LOWER/r212" && umount "$LOWER" || fail "r212-cleanup-$fs"
    echo "ATTRLIST_LIMIT_PASS: $fs"
done
fi
if want release; then
# ADR-0012, second half: a built domain is released when a build needs its room in the index
# budget, least recently queried first, and by the shrinker under memory pressure, except the
# domains used in the last index_idle seconds. Every answer after a release, and after the
# rebuild it causes, must equal the oracle.
rl_info() { "$BIN/query" "$LAYER" info | sed -n "s/.*$1=\([0-9]*\).*/\1/p" | head -1; }
rl_cmp() {
    for d in "$@"; do
        "$BIN/query" "$LAYER/$d" q2 kind exists - - | cut -f2 | sort > /tmp/rl.k || return 1
        "$BIN/moobfs-index" --domain "$LOWER/rl/$d" kind exists - - | cut -f2 | sort > /tmp/rl.o || return 1
        [ -s /tmp/rl.o ] && cmp -s /tmp/rl.k /tmp/rl.o || { echo "domain $d: kernel $(wc -l < /tmp/rl.k) oracle $(wc -l < /tmp/rl.o)"; return 1; }
    done
}
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "rl-lower-mount-$fs"
    rm -rf "$LOWER/rl" && mkdir -m 755 "$LOWER/rl" || fail "rl-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/rl" none "$LAYER" || fail "rl-mount-$fs"
    for d in d0 d1 d2 d3; do
        mkdir -m 755 "$LAYER/$d" || fail "rl-domain-$fs"
        "$BIN/bench-gen" --seed 7 --inodes 500 --profile 16 --out /tmp/rl-m.txt || fail "rl-gen-$fs"
        "$BIN/bench-load" --manifest /tmp/rl-m.txt --target "$LAYER/$d" --workload W1 --procs 2 --out /tmp/rl-w1 > /dev/null || fail "rl-w1-$fs"
    done
    # for the cursor check below: twelve files with values longer than the cursor's inline space
    mkdir -m 755 "$LAYER/d0/cur" || fail "rl-cur-dir-$fs"
    long=$(head -c 100 /dev/zero | tr '\0' x)
    for i in $(seq 10 21); do
        f=$LAYER/d0/cur/c$i; : > "$f"
        "$BIN/moobfs-attr" set "$f" rlcur string "$long$i" > /dev/null &&
            "$BIN/moobfs-attr" set "$f" rlgrp string g > /dev/null &&
            "$BIN/moobfs-attr" set "$f" rltag string t > /dev/null || fail "rl-cur-attr-$fs"
    done
    umount "$LAYER" || fail "rl-umount-$fs"

    # the budget: sized from what one domain takes, so that two fit and three do not
    mount -t moobfs_layer -o lower="$LOWER/rl" none "$LAYER" || fail "rl-measure-mount-$fs"
    rl_cmp d0 || fail "rl-measure-$fs"
    one=$(rl_info used)
    umount "$LAYER" || fail "rl-measure-umount-$fs"
    budget=$(( one * 5 / 2 ))
    [ $budget -ge 1048576 ] || fail "rl-domains-too-small-for-the-1M-minimum-budget-$fs (one domain: $one bytes)"
    mount -t moobfs_layer -o lower="$LOWER/rl",index_budget=$budget none "$LAYER" || fail "rl-budget-mount-$fs"
    tr_on moobfs_domain_build moobfs_domain_release || fail "rl-trace-on-$fs"
    rl_cmp d0 d1 d2 d3 || fail "rl-budget-answer-differs-$fs"
    # the tracepoints saw it: four builds that succeeded, at least two of them after releasing
    [ "$(grep ' moobfs_domain_build: ' $TR/trace | grep -c ' err=0 ')" -eq 4 ] || { cat $TR/trace; fail "rl-trace-builds-$fs"; }
    [ "$(grep ' moobfs_domain_release: ' $TR/trace | grep -c ' by=budget ')" -ge 2 ] || { cat $TR/trace; fail "rl-trace-budget-releases-$fs"; }
    [ "$(rl_info domain_releases)" -ge 2 ] || { "$BIN/query" "$LAYER" info; fail "rl-budget-nothing-released-$fs"; }
    [ "$(rl_info domains_built)" -le 2 ] || { "$BIN/query" "$LAYER" info; fail "rl-budget-too-many-built-$fs"; }
    [ "$(rl_info used)" -le $budget ] || fail "rl-budget-exceeded-$fs"
    rl_cmp d0 || fail "rl-budget-rebuild-differs-$fs"
    # the least recently queried goes first: once d0 and d1 are the last two queried, both stay
    rl_cmp d1 || fail "rl-budget-lru-query-$fs"
    rl_cmp d0 || fail "rl-budget-lru-query2-$fs"
    b0=$(rl_info domain_builds)
    rl_cmp d0 d1 || fail "rl-budget-lru-again-$fs"
    [ "$(rl_info domain_builds)" -eq "$b0" ] || fail "rl-budget-recent-domain-was-released-$fs"
    # F2 (ADR-0016): with d0 and d1 built, writes into d0 overflow the budget. A failed update
    # makes d0 be built again by its next query, which must answer with every file, never
    # without the ones whose update failed; the room comes from releasing d1.
    tr_on moobfs_index_incomplete || fail "rl-fill-trace-on-$fs"
    n=$(( one * 9 / 10 / 1000 ))
    long=$(head -c 1000 /dev/zero | tr '\0' y)
    mkdir -m 755 "$LAYER/d0/fill" || fail "rl-fill-dir-$fs"
    for i in $(seq 1 $n); do
        f=$LAYER/d0/fill/f$i; : > "$f" && "$BIN/moobfs-attr" set "$f" rlfill string "$long" > /dev/null || fail "rl-fill-attr-$fs"
    done
    grep -q ' moobfs_index_incomplete: ' $TR/trace || fail "rl-fill-never-overflowed-$fs (the test proved nothing)"
    "$BIN/query" "$LAYER/d0" q2 rlfill exists - - | cut -f2 | sort > /tmp/rl.k || fail "rl-fill-query-$fs"
    "$BIN/moobfs-index" --domain "$LOWER/rl/d0" rlfill exists - - | cut -f2 | sort > /tmp/rl.o || fail "rl-fill-oracle-$fs"
    [ "$(wc -l < /tmp/rl.o)" -eq $n ] && cmp -s /tmp/rl.k /tmp/rl.o ||
        { echo "fill: kernel $(wc -l < /tmp/rl.k) oracle $(wc -l < /tmp/rl.o) written $n"; fail "rl-fill-answer-differs-$fs"; }
    [ "$(rl_info used)" -le $budget ] || fail "rl-fill-budget-exceeded-$fs"
    rm -r "$LAYER/d0/fill" || fail "rl-fill-rm-$fs"
    echo "RELEASE_FILL: $fs, $n writes overflowed the budget; d0 built again with all of them"
    # the mount-wide query needs every domain at once and does not release any: it fails
    "$BIN/query" "$LAYER" build 2> /dev/null && fail "rl-budget-mount-wide-query-did-not-fail-$fs"
    f=$("$BIN/query" "$LAYER" info | sed -n 's/.* flags=\([0-9a-fx]*\) .*/\1/p')
    [ $(( f & 8 )) -eq 0 ] || fail "rl-budget-index-incomplete-$fs"
    umount "$LAYER" || fail "rl-budget-umount-$fs"

    # the shrinker, with no idle floor: drop_caches=2 asks every shrinker for everything
    mount -t moobfs_layer -o lower="$LOWER/rl",index_idle=0 none "$LAYER" || fail "rl-shrink-mount-$fs"
    grep -q "index_idle=0" /proc/mounts || fail "rl-shrink-option-not-shown-$fs"
    rl_cmp d0 d1 d2 d3 || fail "rl-shrink-before-$fs"
    [ "$(rl_info domains_built)" -eq 4 ] || fail "rl-shrink-built-$fs"
    echo > $TR/trace
    sync; echo 2 > /proc/sys/vm/drop_caches
    [ "$(rl_info domains_built)" -eq 0 ] || { "$BIN/query" "$LAYER" info; fail "rl-shrinker-released-nothing-$fs"; }
    [ "$(grep ' moobfs_domain_release: ' $TR/trace | grep -c ' by=shrinker ')" -eq 4 ] || { cat $TR/trace; fail "rl-trace-shrinker-releases-$fs"; }
    [ "$(rl_info domain_releases)" -eq 4 ] || fail "rl-shrink-count-$fs"
    rl_cmp d0 d1 d2 d3 || fail "rl-shrink-rebuild-differs-$fs"
    # a cursor taken before a release resumes after the rebuild (spec §9): the first page, a
    # release, the remaining pages; together they must be the whole answer, in its order
    rl_page() {
        "$BIN/query" "$LAYER/d0" q2 --raw --limit 5 --cursor-out /tmp/rl.c "$@" > /tmp/rl.p || return 1
        r0=$(rl_info domain_releases)
        sync; echo 2 > /proc/sys/vm/drop_caches
        [ "$(rl_info domain_releases)" -gt "$r0" ] || { echo "nothing was released"; return 1; }
        "$BIN/query" "$LAYER/d0" q2 --raw --limit 5 --pages --cursor-in /tmp/rl.c "$@" >> /tmp/rl.p || return 1
        "$BIN/query" "$LAYER/d0" q2 --raw "$@" > /tmp/rl.f || return 1
        [ "$(wc -l < /tmp/rl.f)" -eq 12 ] && cmp -s /tmp/rl.p /tmp/rl.f || { cat /tmp/rl.p; echo ---; cat /tmp/rl.f; return 1; }
    }
    rl_page --order rlcur string asc || fail "rl-cursor-long-asc-$fs"
    rl_page --order rlcur string desc || fail "rl-cursor-long-desc-$fs"
    rl_page rlgrp eq string g || fail "rl-cursor-unordered-$fs"
    rl_page rlgrp eq string g rltag eq string t || fail "rl-cursor-intersection-$fs"
    tr_off moobfs_domain_build moobfs_domain_release
    # tracefs is root's: the counts these events carry must not reach other users (ADR-0011, F1)
    [ "$(stat -c %a $TR)" = 700 ] || fail "rl-tracefs-not-root-only-$fs ($(stat -c %a $TR))"
    umount "$LAYER" || fail "rl-shrink-umount-$fs"

    # with the default floor (60 s) the domains just queried stay
    mount -t moobfs_layer -o lower="$LOWER/rl" none "$LAYER" || fail "rl-idle-mount-$fs"
    rl_cmp d0 d1 d2 d3 || fail "rl-idle-before-$fs"
    sync; echo 2 > /proc/sys/vm/drop_caches
    [ "$(rl_info domains_built)" -eq 4 ] && [ "$(rl_info domain_releases)" -eq 0 ] || { "$BIN/query" "$LAYER" info; fail "rl-idle-floor-not-kept-$fs"; }
    umount "$LAYER" || fail "rl-idle-umount-$fs"

    # releases racing with builds and writes: the shrinker runs in a loop during buildrace
    rm -rf "$LOWER/rl/"* && mount -t moobfs_layer -o lower="$LOWER/rl",index_idle=0 none "$LAYER" || fail "rl-race-mount-$fs"
    for d in $(seq 0 7); do
        dd=$LAYER/$(printf 'r%03d' "$d")
        mkdir -p "$dd/s/t" "$dd/u" || fail "rl-race-domain-$fs"
        for i in $(seq 0 59); do
            f=$dd/$(printf 'f%04d' "$i"); : > "$f"
            "$BIN/moobfs-attr" set "$f" kind string k$((i % 4)) > /dev/null || fail "rl-race-attr-$fs"
        done
    done
    rm -f /tmp/rl.stop
    ( while [ ! -e /tmp/rl.stop ]; do echo 2 > /proc/sys/vm/drop_caches; done ) &
    # one buildrace lasts well under a second; five, with pauses in which the loop releases
    # what they built, so that later rounds build again what was released while being written
    rc=0
    for k in 1 2 3 4 5; do
        "$BIN/buildrace" "$LAYER" 8 60 > /tmp/rl-br.txt || { rc=1; break; }
        sleep 0.3
    done
    touch /tmp/rl.stop; wait
    [ $rc -eq 0 ] || { cat /tmp/rl-br.txt; fail "rl-race-run-$fs"; }
    rl_race_releases=$(rl_info domain_releases)
    [ "$rl_race_releases" -gt 0 ] || fail "rl-race-no-release-happened-$fs (the test proved nothing)"
    for d in $(seq 0 7); do
        d=$(printf 'r%03d' "$d")
        "$BIN/query" "$LAYER/$d" q2 kind exists - - | cut -f2 | sort > /tmp/rl.k || fail "rl-race-query-$fs"
        "$BIN/moobfs-index" --domain "$LOWER/rl/$d" kind exists - - | cut -f2 | sort > /tmp/rl.o || fail "rl-race-oracle-$fs"
        cmp -s /tmp/rl.k /tmp/rl.o || fail "rl-race-differs-$d-$fs"
    done
    "$BIN/permission-gaps" release "$LAYER" "$LOWER/rl" || fail "rl-unprivileged-$fs"
    umount "$LAYER" && rm -rf "$LOWER/rl" && umount "$LOWER" || fail "rl-cleanup-$fs"
    echo "RELEASE_PASS: $fs, one domain $one bytes, budget $budget; shrinker, idle floor and cursors across a release; releases during buildrace: $rl_race_releases; every answer equal to the oracle"
done
fi
if want lowerro; then
# The layer takes write access on the lower mount for every change it makes there (journal 0117):
# a read-only lower mount refuses them as it would refuse the caller directly, and the freeze of
# the lower filesystem holds them back instead of reaching ext4 frozen (which warns). An
# idmapped lower mount is refused at mount.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail "lr-lower-mount"
rm -rf "$LOWER/lr" && mkdir -m 755 "$LOWER/lr" "$LOWER/lr/d" "$LOWER/lr/gone" || fail "lr-mkdir"
echo keep > "$LOWER/lr/d/f" && chmod 644 "$LOWER/lr/d/f" || fail "lr-file"
lr_state() { (cd "$LOWER/lr" && find . | sort && stat -c '%a %s %n' d/f && "$BIN/moobfs-attr" list d/f); }
lr_state > /tmp/lr.before 2>&1
mkdir -p /tmp/moob-ro
mount --bind "$LOWER/lr" /tmp/moob-ro && mount -o remount,bind,ro /tmp/moob-ro || fail "lr-ro-bind"
touch /tmp/moob-ro/x 2>/dev/null && fail "lr-ro-bind-is-writable (the test would prove nothing)"
mount -t moobfs_layer -o lower=/tmp/moob-ro none "$LAYER" || fail "lr-ro-layer-mount"
cat "$LAYER/d/f" > /dev/null || fail "lr-ro-read"
for op in "touch $LAYER/d/new" "mkdir $LAYER/d/sub" "ln -s f $LAYER/d/l" "mv $LAYER/d/f $LAYER/d/g" \
          "rm $LAYER/d/f" "rmdir $LAYER/gone" "chmod 600 $LAYER/d/f" "truncate -s 0 $LAYER/d/f" \
          "$BIN/moobfs-attr set $LAYER/d/f kind string note"; do
    # shellcheck disable=SC2086
    if $op 2> /tmp/lr.err; then fail "lr-ro-accepted: $op"; fi
    grep -qi 'read-only' /tmp/lr.err || { cat /tmp/lr.err; fail "lr-ro-not-erofs: $op"; }
done
umount "$LAYER" && umount /tmp/moob-ro || fail "lr-ro-umount"
lr_state > /tmp/lr.after 2>&1
cmp -s /tmp/lr.before /tmp/lr.after || { diff /tmp/lr.before /tmp/lr.after; fail "lr-ro-lower-changed"; }
# frozen lower: each change waits for the thaw, with no kernel warning meanwhile
mount -t moobfs_layer -o lower="$LOWER/lr" none "$LAYER" || fail "lr-fz-layer-mount"
echo "moobfs-suite: lowerro freeze" > /dev/kmsg
fsfreeze --freeze "$LOWER" || fail "lr-fz-freeze"
rm -f /tmp/lr.done.*
(touch "$LAYER/d/new" && echo ok > /tmp/lr.done.create) &
(chmod 600 "$LAYER/d/f" && echo ok > /tmp/lr.done.setattr) &
("$BIN/moobfs-attr" set "$LAYER/gone" kind string note > /dev/null && echo ok > /tmp/lr.done.xattr) &
sleep 2
lr_early=$(ls /tmp/lr.done.* 2>/dev/null)
# kdiag (the KASAN harness) leaves out KCSAN reports with no access in the layer: one in virtio,
# from this check's own read of the 9p root, failed it once (issue #195, finding 4; journal 0306)
dmesg | sed -n '/moobfs-suite: lowerro freeze/,$p' > /tmp/lr.dmesg
if command -v kdiag > /dev/null 2>&1; then
    lr_warn=$(kdiag /tmp/lr.dmesg '\] WARNING:|^WARNING:|BUG:' | grep -v -E '^(KCSAN|KMSAN)_OUTSIDE:' | head -3)
else
    lr_warn=$(grep -E '\] WARNING:|^WARNING:|BUG:' /tmp/lr.dmesg | head -3)
fi
fsfreeze --unfreeze "$LOWER" || fail "lr-fz-thaw"
wait
[ -z "$lr_warn" ] || { echo "$lr_warn"; grep -E -A15 '\] WARNING:|^WARNING:|BUG:' /tmp/lr.dmesg | head -40; fail "lr-fz-kernel-warning"; }
[ -z "$lr_early" ] || fail "lr-fz-change-completed-while-frozen: $lr_early"
for k in create setattr xattr; do [ -f /tmp/lr.done.$k ] || fail "lr-fz-$k-failed-after-thaw"; done
[ -f "$LOWER/lr/d/new" ] && [ "$(stat -c %a "$LOWER/lr/d/f")" = 600 ] || fail "lr-fz-lower-not-changed-after-thaw"
umount "$LAYER" || fail "lr-fz-umount"
# idmapped lower: refused (needs util-linux mount with X-mount.idmap, 2.39 or later)
if mount -V 2>/dev/null | grep -q util-linux && mount --bind -o X-mount.idmap=b:0:10000:65536 "$LOWER/lr" /tmp/moob-ro 2>/dev/null; then
    if mount -t moobfs_layer -o lower=/tmp/moob-ro none "$LAYER" 2> /tmp/lr.err; then umount "$LAYER"; fail "lr-idmapped-lower-accepted"; fi
    # the new mount API hands the message to mount(8); mount(2) logs it in the kernel log
    { cat /tmp/lr.err; dmesg | tail -20; } | grep -q 'lower cannot be an idmapped mount' || { cat /tmp/lr.err; fail "lr-idmapped-no-message"; }
    umount /tmp/moob-ro || fail "lr-idmap-umount"
    lr_idmap=refused
else
    lr_idmap="not tested (no idmapped bind mount here)"
fi
rm -rf "$LOWER/lr" && umount "$LOWER" || fail "lr-cleanup"
echo "LOWERRO_PASS: read-only lower mount refused 9 changes with EROFS, lower unchanged; 3 changes waited for the thaw of a frozen lower, no kernel warning; idmapped lower: $lr_idmap"
fi
# roadmap E4 (journal 0331): in /suite-multimode.sh in the initramfs, in vm/ under the KASAN harness
if want multimode; then
    # shellcheck source=vm/suite-multimode.sh
    . "${REPO:+$REPO/vm}/suite-multimode.sh"
fi
# Roadmap E3 (journal 0330): steps stackcve and stackcverm live in their own file.
# shellcheck source=vm/suite-stackcve.sh
. "$BIN/suite-stackcve.sh"
if want sqlext; then
# The moobfs SQLite virtual table (ADR-0013, journal 0108): every statement is run on the virtual
# table over a domain and on an ordinary table filled from the lower filesystem; the rows must be
# equal. The query plans are printed, to see what SQLite hands to the module. The COLLATE NOCASE
# statements return rows only when the condition stays SQLite's: the kernel compares bytes
# (journal 0120).
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail "sx-lower-mount"
rm -rf "$LOWER/sx" && mkdir -m 755 "$LOWER/sx" || fail "sx-mkdir"
mount -t moobfs_layer -o lower="$LOWER/sx" none "$LAYER" || fail "sx-mount"
mkdir -m 755 "$LAYER/dm" "$LAYER/dm/sub" "$LAYER/dp" || fail "sx-domains"
for i in $(seq 0 119); do
    if [ $((i % 4)) -eq 0 ]; then f=$LAYER/dm/sub/f$i; else f=$LAYER/dm/f$i; fi
    : > "$f" || fail "sx-file"
    case $((i % 3)) in 0) k=note ;; 1) k=decision ;; *) k=fact ;; esac
    [ "$i" -eq 7 ] || "$BIN/moobfs-attr" set "$f" kind string $k > /dev/null || fail "sx-kind"
    "$BIN/moobfs-attr" set "$f" agent string a$((i % 5)) > /dev/null || fail "sx-agent"
    "$BIN/moobfs-attr" set "$f" created time $(( (i * 37 % 120) * 1000 )) > /dev/null || fail "sx-created"
    [ $((i % 10)) -eq 0 ] || "$BIN/moobfs-attr" set "$f" score int64 $((i % 17)) > /dev/null || fail "sx-score"
    "$BIN/moobfs-attr" set "$f" weight double "$(( i - 60 )).25" > /dev/null || fail "sx-weight"
    "$BIN/moobfs-attr" set "$f" flag bool $((i % 2)) > /dev/null || fail "sx-flag"
    if [ $((i % 6)) -eq 0 ]; then t="título $i"; else t="title $i"; fi
    "$BIN/moobfs-attr" set "$f" title string "$t" > /dev/null || fail "sx-title"
done
sxcols="kind string|agent string|created time|score int64|weight double|flag bool|title string"
sx() {  # sx <sql>...: compare vt and ref
    IFS='|'
    # shellcheck disable=SC2086
    set -- $sxcols -- "$@"
    unset IFS
    "$BIN/sqlq" compare "$LAYER/dm" "$LOWER/sx/dm" "$@"
}
sx "SELECT rowid, path, kind, agent, created, score, weight, flag, title FROM {T}" \
   "SELECT path FROM {T} WHERE kind = 'note'" \
   "SELECT path FROM {T} WHERE kind IN ('note', 'decision')" \
   "SELECT path FROM {T} WHERE kind IN ('note', 'decision') AND agent = 'a1'" \
   "SELECT path, score FROM {T} WHERE agent IN ('a1', 'a3') AND score >= 5" \
   "SELECT path FROM {T} WHERE kind = 'fact' OR agent = 'a2'" \
   "SELECT path FROM {T} WHERE (kind = 'note' AND score > 10) OR (agent = 'a4' AND flag = 1)" \
   "SELECT path FROM {T} WHERE score IS NULL" \
   "SELECT path, score FROM {T} WHERE score IS NOT NULL AND score < 3" \
   "SELECT path FROM {T} WHERE score != 5" \
   "SELECT path, title FROM {T} WHERE title LIKE 'tí%'" \
   "SELECT path, title FROM {T} WHERE title >= 'título' AND title < 'títulp'" \
   "SELECT path, created FROM {T} ORDER BY created DESC LIMIT 7" \
   "SELECT path, created FROM {T} WHERE kind = 'decision' ORDER BY created LIMIT 5" \
   "SELECT path, created FROM {T} WHERE kind IN ('note', 'fact') ORDER BY created DESC, path LIMIT 10" \
   "SELECT path, score FROM {T} ORDER BY score, path LIMIT 12" \
   "SELECT path, created FROM {T} ORDER BY created LIMIT 50 OFFSET 30" \
   "SELECT count(*) FROM {T}" \
   "SELECT kind, count(*) FROM {T} GROUP BY kind ORDER BY kind" \
   "SELECT agent, max(created), count(score) FROM {T} WHERE score > 3 GROUP BY agent ORDER BY agent" \
   "SELECT path, weight FROM {T} WHERE weight BETWEEN -2.5 AND 3.5 ORDER BY weight" \
   "SELECT path FROM {T} WHERE score = '5'" \
   "SELECT path FROM {T} WHERE score = 5.0" \
   "SELECT path FROM {T} WHERE kind = 'note' AND kind = 'fact'" \
   "SELECT path FROM {T} WHERE flag = 1 AND kind = 'note' AND agent = 'a3' AND score >= 2 AND created > 5000" \
   "SELECT a.path, b.path FROM {T} a JOIN {T} b ON a.agent = b.agent WHERE b.path = 'f1' AND a.kind = 'note'" \
   "SELECT path FROM {T} WHERE kind = 'NOTE' COLLATE NOCASE" \
   "SELECT path FROM {T} WHERE kind COLLATE NOCASE IN ('Note', 'FACT') AND agent = 'a2'" \
   "SELECT path, title FROM {T} WHERE title >= 'TITLE 5' COLLATE NOCASE AND title < 'TITLE 6' COLLATE NOCASE" \
   > /tmp/sx.txt 2>&1 || { cat /tmp/sx.txt; fail "sx-differs"; }
grep -q SQLQ_COMPARE_DONE /tmp/sx.txt || { cat /tmp/sx.txt; fail "sx-incomplete"; }
# with created declared required, the newest N are the kernel's ordered scan with its limit
sxcols="kind string|created time required|agent string|score int64"
sx "SELECT path, created FROM {T} ORDER BY created DESC LIMIT 7" \
   "SELECT path, created FROM {T} WHERE kind = 'decision' ORDER BY created LIMIT 5" \
   "SELECT path, created FROM {T} WHERE agent = 'a2' AND score >= 4 ORDER BY created DESC LIMIT 3" \
   "SELECT path, created FROM {T} ORDER BY created LIMIT 50 OFFSET 30" \
   > /tmp/sx2.txt 2>&1 || { cat /tmp/sx2.txt; fail "sx-required-differs"; }
grep -E '^(query|  plan):' /tmp/sx2.txt | sed 's/^/  /'
grep -q 'TEMP B-TREE' /tmp/sx2.txt && { cat /tmp/sx2.txt; fail "sx-required-order-not-the-kernels"; }
cat /tmp/sx2.txt >> /tmp/sx.txt
grep -E '^(query|  plan):' /tmp/sx.txt | sed 's/^/  /'
sx_or=$(grep -c 'MULTI-INDEX OR' /tmp/sx.txt)
# a file of another user, alone in its domain: not in any answer, neither for its owner's
# neighbours nor for root (it fails the homogeneity rule of its domain)
: > "$LAYER/dp/secret" && "$BIN/moobfs-attr" set "$LAYER/dp/secret" kind string note > /dev/null &&
    : > "$LAYER/dp/open" && "$BIN/moobfs-attr" set "$LAYER/dp/open" kind string note > /dev/null &&
    chown 1002:1002 "$LAYER/dp/secret" && chmod 600 "$LAYER/dp/secret" || fail "sx-private"
"$BIN/sqlq" --uid 1001 run "$LAYER/dp" "kind string" -- "SELECT path FROM vt" > /tmp/sxp.txt || fail "sx-uid-run"
grep -q secret /tmp/sxp.txt && fail "sx-private-file-returned"
grep -q open /tmp/sxp.txt || fail "sx-public-file-missing"
n_root=$("$BIN/sqlq" run "$LAYER/dm" "kind string" -- "SELECT count(*) FROM vt")
n_user=$("$BIN/sqlq" --uid 1001 run "$LAYER/dm" "kind string" -- "SELECT count(*) FROM vt")
[ "$n_root" = "$n_user" ] && [ "$n_root" -eq 119 ] || fail "sx-uid-count ($n_root, $n_user)"
umount "$LAYER" && rm -rf "$LOWER/sx" && umount "$LOWER" || fail "sx-cleanup"
echo "SQLEXT_PASS: $(grep -c SQLQ_SAME /tmp/sx.txt) statements equal to the ordinary table; MULTI-INDEX OR in $sx_or plans; private file never returned"
fi
if want permmatrix; then
# Journal 0116: a domain answered from its partition (no per-result checks) must return a file
# only to those who can read it on the lower, whatever the modes, owners and groups. The
# oracle is the lower kernel (getxattr with the identity's credentials), not a copy of the
# homogeneity rule; tests/permmatrix.c also counts the cases the rule before 0116 got wrong,
# so the run proves the matrix reached them. Journal 0215: the oracle also lists each directory
# on the way, since a search-only one (0711) lets getxattr through but hides its names, and the
# matrix is checked again in fallback mode (per-result checks) after a chmod through the layer;
# the cases the rule before 0215 (search alone for a directory) got wrong are counted too.
# Journal 0233 (issue #168): the matrix and the three fixtures after it run on ext4, btrfs and XFS.
pm_hetero() { "$BIN/query" "$LAYER" info | sed -n 's/.*heterogeneous=\([0-9]*\).*/\1/p'; }
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "pm-lower-mount-$fs"
    pm_wrong=0
    pm_prev=0
    for seed in 1 2 3 4 5 6 7 8 9 10 11 12; do
        rm -rf "$LOWER/pmx" && mkdir -m 755 "$LOWER/pmx" || fail "pm-mkdir-$fs-$seed"
        "$BIN/permmatrix" plant "$LOWER/pmx" $seed || fail "pm-plant-$fs-$seed"
        mount -t moobfs_layer -o lower="$LOWER/pmx",domain_depth=1 none "$LAYER" || fail "pm-mount-$fs-$seed"
        "$BIN/permmatrix" check "$LAYER" "$LOWER/pmx" > /tmp/pm.txt; rc=$?
        cat /tmp/pm.txt
        "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || { "$BIN/query" "$LAYER" info; fail "pm-fallback-$fs-$seed (the partition was not what answered)"; }
        [ $rc -eq 0 ] || fail "pm-mismatch-$fs-$seed"
        pm_wrong=$((pm_wrong + $(sed -n 's/.* old_rule_wrong=\([0-9]*\).*/\1/p' /tmp/pm.txt)))
        pm_prev=$((pm_prev + $(sed -n 's/.* prev_rule_wrong=\([0-9]*\).*/\1/p' /tmp/pm.txt)))
        chmod "$(stat -c %a "$LOWER/pmx/pm")" "$LAYER/pm" || fail "pm-chmod-$fs-$seed"
        "$BIN/permmatrix" check "$LAYER" "$LOWER/pmx" > /tmp/pm.txt; rc=$?
        cat /tmp/pm.txt
        "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=1' || { "$BIN/query" "$LAYER" info; fail "pm-no-fallback-$fs-$seed (per-result checks were not what answered)"; }
        [ $rc -eq 0 ] || fail "pm-mismatch-fallback-$fs-$seed"
        umount "$LAYER" || fail "pm-umount-$fs-$seed"
    done
    [ $pm_wrong -gt 0 ] || fail "pm-no-case-of-the-old-rule-$fs (the matrix proved nothing)"
    [ $pm_prev -gt 0 ] || fail "pm-no-case-of-the-rule-before-0215-$fs (the matrix proved nothing)"
    # The matrix's fallback round meets only files the rule already left out. A directory made
    # search-only through the layer after the build leaves its files in the partition and puts the
    # domain in fallback mode: the per-result check must ask read of that directory too (0215).
    rm -rf "$LOWER/pmx" && mkdir -m 755 "$LOWER/pmx" || fail "pm-so-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pmx",domain_depth=1 none "$LAYER" || fail "pm-so-mount-$fs"
    mkdir -m 755 "$LAYER/d" "$LAYER/d/s" && : > "$LAYER/d/s/f" && chmod 644 "$LAYER/d/s/f" || fail "pm-so-files-$fs"
    "$BIN/moobfs-attr" set "$LAYER/d/s/f" kind string so > /dev/null || fail "pm-so-attr-$fs"
    "$BIN/query" --uid 1001 "$LAYER/d" q2 kind exists - - | grep -q 's/f' || fail "pm-so-before-$fs"
    chmod 0711 "$LAYER/d/s" || fail "pm-so-chmod-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=1' || { "$BIN/query" "$LAYER" info; fail "pm-so-no-fallback-$fs"; }
    "$BIN/query" --uid 1001 "$LAYER/d" q2 kind exists - - > /tmp/pm-so.txt || fail "pm-so-query-$fs"
    grep -q 's/f' /tmp/pm-so.txt && fail "pm-so-leak-$fs (a search-only directory's file named per result)"
    "$BIN/query" "$LAYER/d" q2 kind exists - - | grep -q 's/f' || fail "pm-so-owner-missing-$fs"
    umount "$LAYER" || fail "pm-so-umount-$fs"
    # The two other places the rule is applied, with no permission change and so no fallback: a
    # search-only directory created through the layer in a built domain (place_dentry_above), and
    # one renamed during the domain's first build (dir_moved_prepare). Its file stays out of the
    # partition: uid 1001 does not get it and it is counted heterogeneous.
    rm -rf "$LOWER/pmx" && mkdir -m 755 "$LOWER/pmx" || fail "pm-cr-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pmx",domain_depth=1 none "$LAYER" || fail "pm-cr-mount-$fs"
    # no mkdir -m nor chmod through the layer: busybox mkdir -m chmods, and a chmod of a directory
    # puts the domain in fallback mode
    (umask 022; mkdir "$LAYER/d" && : > "$LAYER/d/top") && "$BIN/moobfs-attr" set "$LAYER/d/top" kind string so > /dev/null || fail "pm-cr-domain-$fs"
    "$BIN/query" --uid 1001 "$LAYER/d" q2 kind exists - - | grep -q top || fail "pm-cr-build-$fs"
    h0=$(pm_hetero)
    (umask 066; mkdir "$LAYER/d/s") && [ "$(stat -c %a "$LAYER/d/s")" = 711 ] || fail "pm-cr-mkdir-0711-$fs"
    (umask 022; : > "$LAYER/d/s/f") && "$BIN/moobfs-attr" set "$LAYER/d/s/f" kind string so > /dev/null || fail "pm-cr-file-$fs"
    [ "$(stat -c %a "$LAYER/d/s/f")" = 644 ] || fail "pm-cr-file-mode-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || { "$BIN/query" "$LAYER" info; fail "pm-cr-fallback-$fs (the partition was not what answered)"; }
    "$BIN/query" --uid 1001 "$LAYER/d" q2 kind exists - - > /tmp/pm-cr.txt || fail "pm-cr-query-$fs"
    grep -q 's/f' /tmp/pm-cr.txt && fail "pm-cr-leak-$fs (a file created under a search-only directory answered)"
    [ "$(pm_hetero)" -gt "$h0" ] || fail "pm-cr-not-heterogeneous-$fs"
    umount "$LAYER" || fail "pm-cr-umount-$fs"
    rm -rf "$LOWER/pmx" && mkdir -m 755 "$LOWER/pmx" "$LOWER/pmx/d" && mkdir -m 711 "$LOWER/pmx/d/s" || fail "pm-mv-mkdir-$fs"
    "$BIN/query-build-limit" plant6 "$LOWER/pmx/d/s" 600 || fail "pm-mv-plant-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pmx",domain_depth=1 none "$LAYER" || fail "pm-mv-mount-$fs"
    [ -e /sys/kernel/tracing/trace ] || mount -t tracefs nodev /sys/kernel/tracing || fail "pm-mv-tracefs-$fs"
    echo 100 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "pm-mv-delay-on-$fs"
    "$BIN/query-build-moved" "$LAYER/d" any; pm_rc=$?
    echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "pm-mv-delay-off-$fs"
    [ "$pm_rc" -eq 0 ] || fail "pm-mv-no-move-during-build-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || { "$BIN/query" "$LAYER" info; fail "pm-mv-fallback-$fs (the partition was not what answered)"; }
    "$BIN/query" --uid 1001 "$LAYER/d" q2 kind exists - - > /tmp/pm-mv.txt || fail "pm-mv-query-$fs"
    grep -q 't/' /tmp/pm-mv.txt && fail "pm-mv-leak-$fs (a directory moved during the build answered)"
    [ "$(pm_hetero)" -ge 600 ] || fail "pm-mv-not-heterogeneous-$fs"
    umount "$LAYER" || fail "pm-mv-umount-$fs"
    # S14 (journal 0242, mutants M22 and M23): a directory that passes the rule (a/s, 0755, with
    # an attribute of its own and 600 files) moved during the build, at the same depth, below a
    # private directory (pv, 0700): neither s nor its files may reach 1001's answer
    rm -rf "$LOWER/pmx" && mkdir -m 755 "$LOWER/pmx" "$LOWER/pmx/d" "$LOWER/pmx/d/a" "$LOWER/pmx/d/a/s" &&
        mkdir -m 700 "$LOWER/pmx/d/pv" || fail "pm-mvp-mkdir-$fs"
    "$BIN/query-build-limit" plant6 "$LOWER/pmx/d/a/s" 600 || fail "pm-mvp-plant-$fs"
    "$BIN/moobfs-attr" set "$LOWER/pmx/d/a/s" kind string dir > /dev/null || fail "pm-mvp-attr-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pmx",domain_depth=1 none "$LAYER" || fail "pm-mvp-mount-$fs"
    echo 100 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "pm-mvp-delay-on-$fs"
    "$BIN/query-build-moved" "$LAYER/d" any a/s pv/s; pm_rc=$?
    echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "pm-mvp-delay-off-$fs"
    [ "$pm_rc" -eq 0 ] || fail "pm-mvp-no-move-during-build-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || { "$BIN/query" "$LAYER" info; fail "pm-mvp-fallback-$fs (the partition was not what answered)"; }
    "$BIN/query" --uid 1001 "$LAYER/d" q2 kind exists - - > /tmp/pm-mvp.txt || fail "pm-mvp-query-$fs"
    grep -q 'pv/s' /tmp/pm-mvp.txt && { head -3 /tmp/pm-mvp.txt; fail "pm-mvp-leak-$fs (a directory moved below a private one during the build answered)"; }
    umount "$LAYER" || fail "pm-mvp-umount-$fs"
    rm -rf "$LOWER/pmx" && umount "$LOWER" || fail "pm-cleanup-$fs"
    echo "PERMMATRIX_STEP_PASS: $fs, 12 seeds, partition and per-result checks, no answer the lower would refuse; $pm_wrong answers the rule before journal 0116 gave wrongly, $pm_prev the rule before 0215"
done
fi
if want permchurn; then
# Security roadmap S15 (journal 0250): the matrix of permmatrix, now changing. Each seed plants a
# tree as the permmatrix step does, and tests/permmatrix.c mounts the layer over it four times;
# each mount runs STEPS seeded operations through the layer (chmod, chown, setfacl, rename,
# link, unlink), as root, as the owner concerned or as another identity, and after each one
# QUERY2 for the nine identities, judged by the lower kernel as that identity: no returned path
# it would not let that identity reach, no reachable file the rule admits missing. In the
# second and fourth mounts scan_delay_us (3000) slows the builds, at the mount and after a
# directory rename, and operations land while they run. The default seeds are fixed (1 to 6, 24
# steps); MOOB_PERMCHURN=SEEDS,STEPS[,FIRST] runs more, for the nightly job (S18).
pc_conf=${MOOB_PERMCHURN:-6,24,1}
pc_seeds=${pc_conf%%,*}
pc_rest=${pc_conf#*,}
pc_steps=${pc_rest%%,*}
pc_first=${pc_rest#*,}
[ "$pc_first" = "$pc_rest" ] && pc_first=1
case "$pc_seeds,$pc_steps,$pc_first" in *[!0-9,]*|,*|*,,*|*,) fail "permchurn-config ($pc_conf)" ;; esac
pc_last=$((pc_first + pc_seeds - 1))
pc_sum() { sed -n "s/.* $1=\([0-9]*\).*/\1/p" /tmp/pc.txt; }
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "pc-lower-mount-$fs"
    pc_ops=0 pc_uid=0 pc_during=0 pc_builds=0 pc_checks=0 pc_expected=0
    seed=$pc_first
    while [ "$seed" -le "$pc_last" ]; do
        rm -rf "$LOWER/pmx" && mkdir -m 755 "$LOWER/pmx" || fail "pc-mkdir-$fs-$seed"
        "$BIN/permmatrix" plant "$LOWER/pmx" "$seed" || fail "pc-plant-$fs-$seed"
        "$BIN/permmatrix" churn "$LAYER" "$LOWER/pmx" "$seed" 4 "$pc_steps" 3000 > /tmp/pc.txt; rc=$?
        echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "pc-delay-off-$fs-$seed"
        head -n 60 /tmp/pc.txt
        grep -q '^PERMCHURN' /tmp/pc.txt || tail -n 1 /tmp/pc.txt
        [ $rc -eq 0 ] || fail "pc-mismatch-$fs-$seed"
        pc_ops=$((pc_ops + $(pc_sum "done")))
        pc_uid=$((pc_uid + $(pc_sum done_by_uid)))
        pc_during=$((pc_during + $(pc_sum during_build)))
        pc_builds=$((pc_builds + $(pc_sum builds)))
        pc_checks=$((pc_checks + $(pc_sum checks)))
        pc_expected=$((pc_expected + $(pc_sum expected_checked)))
        seed=$((seed + 1))
    done
    # the run proves something only if operations were done by users and during builds
    [ "$pc_uid" -gt 0 ] || fail "pc-no-operation-by-a-user-$fs"
    [ "$pc_during" -gt 0 ] && [ "$pc_builds" -gt 0 ] || fail "pc-no-operation-during-a-build-$fs ($pc_during, $pc_builds builds)"
    [ "$pc_expected" -gt 0 ] || fail "pc-no-file-expected-$fs"
    rm -rf "$LOWER/pmx" && umount "$LOWER" || fail "pc-cleanup-$fs"
    echo "PERMCHURN_STEP_PASS: $fs, seeds $pc_first to $pc_last, 4 mounts of $pc_steps steps; $pc_ops operations done ($pc_uid by users, $pc_during during $pc_builds builds), $pc_checks QUERY2 answers equal to the lower's decision, $pc_expected expected files found"
done
fi
if want selfcheck; then
# Security roadmap S16 (ADR-0033, journal 0271): the permchurn workload (chmod, chown, setfacl,
# rename, link and unlink between QUERY2 calls, some during builds) with the self-check on. After
# each update and each file a build reads, the module reads the file again from the lower and
# compares its attributes and its partition, computed from the lower tree, with its record. The
# step fails on any difference, and proves something only if checks ran.
echo 1 > "$sc_param" || fail sc-on
sc_c0=$(sc_field checks) sc_d0=$(sc_field differences) sc_o0=$(sc_field inconclusive)
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "sc-lower-mount-$fs"
    for seed in 1 2 3; do
        rm -rf "$LOWER/scx" && mkdir -m 755 "$LOWER/scx" || fail "sc-mkdir-$fs-$seed"
        "$BIN/permmatrix" plant "$LOWER/scx" "$seed" || fail "sc-plant-$fs-$seed"
        "$BIN/permmatrix" churn "$LAYER" "$LOWER/scx" "$seed" 4 24 3000 > /tmp/sc.txt; rc=$?
        echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail "sc-delay-off-$fs-$seed"
        grep '^PERMCHURN' /tmp/sc.txt || tail -n 1 /tmp/sc.txt
        echo "selfcheck after $fs seed $seed: $(cat /sys/module/moobfs_layer/parameters/selfcheck_counts)"
        [ "$(sc_field differences)" -eq "$sc_d0" ] || { dmesg | grep 'selfcheck:' | tail -n 5; sc_kinds; fail "sc-difference-$fs-$seed"; }
        [ $rc -eq 0 ] || fail "sc-churn-$fs-$seed"
    done
    rm -rf "$LOWER/scx" && umount "$LOWER" || fail "sc-cleanup-$fs"
done
sc_c=$(( $(sc_field checks) - sc_c0 )) sc_o=$(( $(sc_field inconclusive) - sc_o0 ))
[ "$sc_c" -gt "$sc_o" ] || fail "sc-no-conclusive-check ($sc_c checks, $sc_o inconclusive)"
[ "$MOOB_SELFCHECK" = 1 ] || echo 0 > "$sc_param" || fail sc-off
echo "SELFCHECK_PASS: permchurn seeds 1 to 3 on ext4, btrfs and xfs: $sc_c self-checks, no difference, $sc_o not conclusive"
fi
if want permgaps; then
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "pg-lower-$fs"
    # Independent fixture for 0259: only A is built; B must stay cold across alias chmod.
    rm -rf "$LOWER/pg-cold" && mkdir -m 755 "$LOWER/pg-cold" || fail "pg-cold-directory-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pg-cold",domain_depth=1 none "$LAYER" || fail "pg-cold-mount-$fs"
    "$BIN/permission-gaps" coldlink "$LAYER" "$LOWER/pg-cold" || fail "pg-cold-link-$fs"
    umount "$LAYER" && rm -rf "$LOWER/pg-cold" || fail "pg-cold-unmount-$fs"
    # S20: regression test written by a second model from the specification only (journal 0265).
    rm -rf "$LOWER/pg-move" && mkdir -m 755 "$LOWER/pg-move" || fail "pg-move-directory-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pg-move",domain_depth=1 none "$LAYER" || fail "pg-move-mount-$fs"
    "$BIN/coldmove" "$LAYER" "$LOWER/pg-move" || fail "pg-coldmove-$fs"
    umount "$LAYER" && rm -rf "$LOWER/pg-move" || fail "pg-move-unmount-$fs"
    rm -rf "$LOWER/pg" && mkdir -m 755 "$LOWER/pg" || fail "pg-directory-$fs"
    "$BIN/permission-gaps" plant "$LOWER/pg" || fail "pg-plant-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pg" none "$LAYER" || fail "pg-mount-$fs"
    "$BIN/permission-gaps" check "$LAYER" "$LOWER/pg" q2 || fail "pg-query2-$fs"
    umount "$LAYER" || fail "pg-unmount-$fs"
    mount -t moobfs_layer -o lower="$LOWER/pg",domain_depth=0 none "$LAYER" || fail "pg-v1-mount-$fs"
    "$BIN/permission-gaps" check "$LAYER" "$LOWER/pg" v1 || fail "pg-v1-$fs"
    umount "$LAYER" && rm -rf "$LOWER/pg" && umount "$LOWER" || fail "pg-cleanup-$fs"
    echo "PERMISSION_GAPS_PASS: $fs (T5/T6/T8, independent T10 fixtures, S20 coldmove)"
done
fi
if want rootpath; then
# Issue #110 (R2-5 of journal 0155): QUERY2 takes the name of the domain directory before the
# build records the generation of renames. tests/rootpath-race.c holds the domain's build mutex
# with a mount-wide QUERY, makes a QUERY2 wait for it, and renames the domain directory
# meanwhile; the mount-wide QUERY after that must find every attributed file under the new
# name. The files are planted on the lower and the caches dropped, so that the build is slow
# and the layer has no inode of them: the answer comes from the names the build recorded.
rp_files0=${ROOTPATH_FILES:-10000}; rp_every=200
# kmemleak (journal 0326) tracks every allocation: in the full KASAN run of 2026-12-12 B's build of
# 10 000 btrfs files used up the layer's 10 s CPU budget (MOOBL_BUILD_CPU_NS) and the mount-wide
# QUERY failed with ETIMEDOUT, while the step alone passed under the same kernel (btrfs 18-19 s
# wall). Under kmemleak the step starts from 5 000 files; the build is still slow enough there to
# reach the interleaving, and an attempt that does not reach it doubles the files as before.
if [ -z "${ROOTPATH_FILES:-}" ] && [ -e /sys/kernel/debug/kmemleak ]; then rp_files0=5000; fi
# Journal 0233 (issue #168): a fast guest (KVM) could finish B's build before the interleaving
# was reached in all three attempts. tests/rootpath-race.c now starts A when the outside part is
# built rather than after a fixed wait, and each attempt that does not reach the interleaving
# plants twice the files for the next one where the lower has the inodes, up to four attempts
# (10 000 to 80 000 files). What makes a run conclusive is unchanged; four inconclusive attempts
# still fail the step.
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "rp-lower-$fs"
    rp_ok=0
    rp_files=$rp_files0
    for attempt in 1 2 3 4; do
        rp_expect=$(( (rp_files + rp_every - 1) / rp_every ))
        rm -rf "$LOWER/rp" && mkdir -p "$LOWER/rp/d" || fail "rp-directory-$fs"
        "$BIN/rootpath-race" plant "$LOWER/rp/d" "$rp_files" "$rp_every" || fail "rp-plant-$fs"
        sync && echo 3 > /proc/sys/vm/drop_caches
        mount -t moobfs_layer -o lower="$LOWER/rp",domain_depth=1 none "$LAYER" || fail "rp-mount-$fs"
        run_logged /tmp/rp.txt "$BIN/rootpath-race" run "$LAYER" d e "$rp_expect"; rc=$?
        [ $rc -eq 0 ] && { rp_ok=1; break; }
        [ $rc -eq 3 ] || fail "rootpath-race-$fs"
        echo "rootpath: $fs attempt $attempt with $rp_files files did not reach the interleaving"
        # start again from a cold mount over a fresh tree twice as large, when the lower has
        # the inodes for it (the 64 MiB ext4 image does not hold 20 000; btrfs reports none)
        umount "$LAYER" || fail "rp-unmount-$fs"
        rp_free=$(stat -f -c %d "$LOWER") || fail "rp-statfs-$fs"
        if [ "$rp_free" -eq 0 ] || [ "$rp_free" -gt $((rp_files + 1000)) ]; then
            rp_files=$((rp_files * 2))
        fi
    done
    [ $rp_ok -eq 1 ] || fail "rootpath-race-inconclusive-$fs"
    umount "$LAYER" && rm -rf "$LOWER/rp" && umount "$LOWER" || fail "rp-cleanup-$fs"
    echo "ROOTPATH_PASS: $fs ($rp_files files, attempt $attempt)"
done
fi
if want overbudget; then
# Issue #111 (R2-7 of journal 0155): a build over the budget releases the domain queried least
# recently and tries again. The flag that told it so was mount-wide and cleared by every build,
# so a build of another domain in between made it fail with ENOMEM instead. Domains x and y fit
# the budget alone, not together; tests/overbudget-race.c queries them in turn while churners
# rebuild four domains without attributes without pause. No query of x or y may fail. The race
# is not widened: the test counts over many turns.
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "ob-lower-$fs"
    rm -rf "$LOWER/ob" && mkdir -p "$LOWER/ob/x" "$LOWER/ob/y" || fail "ob-directory-$fs"
    "$BIN/overbudget-race" plant "$LOWER/ob/x" 650 && "$BIN/overbudget-race" plant "$LOWER/ob/y" 650 || fail "ob-plant-$fs"
    for k in 0 1 2 3; do
        # no attribute: a build of z<k> clears the old flag but charges nothing, so it never
        # releases a domain itself; the only releases are those of x and y
        mkdir -p "$LOWER/ob/z$k/s" && : > "$LOWER/ob/z$k/f" || fail "ob-small-$fs"
    done
    mount -t moobfs_layer -o lower="$LOWER/ob",domain_depth=1 none "$LAYER" || fail "ob-mount-$fs"
    ob_one=$("$BIN/overbudget-race" used "$LAYER" x) || fail "ob-measure-$fs"
    umount "$LAYER" || fail "ob-unmount-$fs"
    ob_budget=$((ob_one * 3 / 2 + 65536)); [ "$ob_budget" -ge 1048576 ] || fail "ob-domain-too-small-$fs ($ob_one)"
    mount -t moobfs_layer -o lower="$LOWER/ob",domain_depth=1,index_budget=$ob_budget none "$LAYER" || fail "ob-budget-mount-$fs"
    tr_on moobfs_domain_build moobfs_domain_release || fail "ob-trace-$fs"
    # under KMSAN a build of x or y takes about 2.5 s, so 10 s (a 60 s cap) gave 24 queries, not
    # the 30 the test needs (journal 0304); kmemleak, which tracks every allocation, slows a build
    # under KASAN as much (24 queries, journal 0326); the pass condition is the same
    ob_secs=10
    if [ "${SAN:-}" = KMSAN ] || [ -e /sys/kernel/debug/kmemleak ]; then ob_secs=30; fi
    run_logged /tmp/ob.txt "$BIN/overbudget-race" run "$LAYER" "$ob_secs" 4; rc=$?
    tr_off moobfs_domain_build moobfs_domain_release
    if [ $rc -ne 0 ]; then
        # the builds of x and y that failed with ENOMEM, and what was released around them
        ob_x=$(stat -c %i "$LOWER/ob/x"); ob_y=$(stat -c %i "$LOWER/ob/y")
        grep -E "domain=($ob_x|$ob_y) err=-12" $TR/trace | head -5
        echo "ob: builds $(tr_count moobfs_domain_build), releases $(tr_count moobfs_domain_release)"
        grep " moobfs_domain_release: " $TR/trace | tail -5
        fail "overbudget-race-$fs"
    fi
    umount "$LAYER" && rm -rf "$LOWER/ob" && umount "$LOWER" || fail "ob-cleanup-$fs"
    echo "OVERBUDGET_PASS: $fs, one domain $ob_one bytes, budget $ob_budget"
done
fi
if want memcg; then
# The Debian reference guest enables CONFIG_MEMCG; the pinned KASAN kernel does
# not. In the latter, exercise the other suite steps but report this one as
# skipped instead of pretending that an uncharged allocation was measured.
cgroot=$(mktemp -d /tmp/moob-cgroup.XXXXXX) || fail memcg-tempdir
if ! mount -t cgroup2 none "$cgroot"; then
    [ "${MOOB_EXPECT_MEMCG:-0}" = 1 ] && fail memcg-cgroup2-mount
    rmdir "$cgroot" || fail memcg-skip-cleanup
    echo "MEMCG_SKIPPED: cgroup v2 unavailable in this guest"
elif ! grep -qw memory "$cgroot/cgroup.controllers"; then
    [ "${MOOB_EXPECT_MEMCG:-0}" = 1 ] && fail memcg-controller-unavailable
    umount "$cgroot" && rmdir "$cgroot" || fail memcg-skip-cleanup
    echo "MEMCG_SKIPPED: kernel built without the memory controller"
else
    echo +memory > "$cgroot/cgroup.subtree_control" || fail memcg-enable
    mount -t ext4 "$DEV_EXT4" "$LOWER" || fail memcg-lower-mount
    mkdir -m 755 "$LOWER/mc" "$LOWER/mc/empty" "$LOWER/mc/index" || fail memcg-domain-create
    "$BIN/overbudget-race" plant "$LOWER/mc/index" 650 || fail memcg-index-plant
    mount -t moobfs_layer -o lower="$LOWER/mc",domain_depth=1 none "$LAYER" || fail memcg-layer-mount
    cg="$cgroot/buffer-$$"
    mkdir "$cg" && [ -f "$cg/memory.current" ] || fail memcg-buffer-cgroup
    run_logged /tmp/memcg-buffer.txt "$BIN/memcg-query" buffer "$cg" "$LAYER/empty" || fail memcg-query-uncharged
    rmdir "$cg" || fail memcg-buffer-cgroup-cleanup
    cg="$cgroot/index-$$"
    mkdir "$cg" && [ -f "$cg/memory.stat" ] || fail memcg-index-cgroup
    run_logged /tmp/memcg-index.txt "$BIN/memcg-query" index "$cg" "$LAYER/index" || fail memcg-index-uncharged
    rmdir "$cg" && umount "$cgroot" && rmdir "$cgroot" || fail memcg-cgroup-cleanup
    umount "$LAYER" && rm -rf "$LOWER/mc" && umount "$LOWER" || fail memcg-layer-cleanup
    echo "MEMCG_ACCOUNT_PASS: retained QUERY2 buffer and built index charged to caller cgroup"
fi
fi
if want stall && [ ! -c /dev/fuse ]; then
    echo "STALL_SKIPPED: this kernel has no /dev/fuse (the KASAN harness has FUSE built in)"
elif want stall; then
# Journal 0116: in a domain with per-result checks (here after a chmod inside it), a FUSE mount
# over one of its directories whose daemon never answers (tests/fusestall.c) must neither hold
# the query of the domain (the check does not leave the mount) nor, through query_sem, the
# queries of other users once a rebuild queues for writing.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail "st-lower-mount"
rm -rf "$LOWER/stx" && mkdir -m 755 "$LOWER/stx" || fail "st-mkdir"
mount -t moobfs_layer -o lower="$LOWER/stx",domain_depth=1 none "$LAYER" || fail "st-mount"
mkdir -p "$LAYER/D/a" "$LAYER/E" && : > "$LAYER/D/a/f" && : > "$LAYER/D/top" && : > "$LAYER/E/g" || fail "st-files"
for f in $LAYER/D/a/f $LAYER/D/top $LAYER/E/g; do "$BIN/moobfs-attr" set "$f" kind string st > /dev/null || fail "st-attr"; done
chown -R 1001:1001 "$LAYER/D" && chown -R 1002:1002 "$LAYER/E" || fail "st-chown"
[ "$("$BIN/query" --uid 1001 "$LAYER/D" q2 kind exists - - | wc -l)" -eq 2 ] || fail "st-before"
[ "$("$BIN/query" --uid 1002 "$LAYER/E" q2 kind exists - - | wc -l)" -eq 1 ] || fail "st-before-e"
chmod 0711 "$LAYER/D/a" || fail "st-chmod"   # a permission change inside D: D is checked per result
# (the chown -R above already put D and E in fallback; the chmod makes sure of D)
"$BIN/query" "$LAYER" info | grep -q 'fallback_domains=[1-9]' || { "$BIN/query" "$LAYER" info; fail "st-no-fallback"; }
rm -f /tmp/st.ready
"$BIN/fusestall" "$LAYER/D/a" /tmp/st.ready & st_pid=$!
for i in 1 2 3 4 5 6 7 8 9 10; do [ -e /tmp/st.ready ] && break; sleep 1; done
[ -e /tmp/st.ready ] || { kill $st_pid; fail "st-fuse-not-ready"; }
st_cleanup() { kill $st_pid 2>/dev/null; wait 2>/dev/null; umount -l "$LAYER/D/a" 2>/dev/null; }
# Three queries while the FUSE mount is there: (1) one of D, (2) after a directory rename in D,
# one that rebuilds D and so takes query_sem for writing, (3) one of E by another user. The
# answer of (3) is checked first: it fails if a query of D waiting on FUSE kept query_sem
# (the rebuild then waits for it and (3) behind the rebuild); (1) and (2) fail next if the
# check of a/f entered the FUSE mount at all.
( timeout 20 "$BIN/query" --uid 1001 "$LAYER/D" q2 kind exists - - > /tmp/st1.txt; echo $? > /tmp/st1.rc ) &
sleep 2
mkdir "$LAYER/D/b" && mv "$LAYER/D/b" "$LAYER/D/c" || { st_cleanup; fail "st-rename"; }
( timeout 20 "$BIN/query" --uid 1001 "$LAYER/D" q2 kind exists - - > /tmp/st2.txt; echo $? > /tmp/st2.rc ) &
sleep 2
( timeout 20 "$BIN/query" --uid 1002 "$LAYER/E" q2 kind exists - - > /tmp/st3.txt; echo $? > /tmp/st3.rc ) &
sleep 3
[ -s /tmp/st3.rc ] && [ "$(cat /tmp/st3.rc)" = 0 ] && grep -q '	g$' /tmp/st3.txt || { st_cleanup; fail "st-other-user-held-up-by-a-query-waiting-on-fuse"; }
for k in 1 2; do
    [ -s /tmp/st$k.rc ] || { st_cleanup; fail "st-domain-query-$k-waits-on-the-fuse-mount"; }
    [ "$(cat /tmp/st$k.rc)" = 0 ] && grep -q '	top$' /tmp/st$k.txt && ! grep -q 'a/f' /tmp/st$k.txt || { cat /tmp/st$k.txt; st_cleanup; fail "st-domain-answer-$k"; }
done
st_cleanup
umount "$LAYER" && rm -rf "$LOWER/stx" && umount "$LOWER" || fail "st-cleanup"
echo "STALL_PASS: a FUSE mount that never answers holds neither the checked domain nor the other users"
fi
if want fuseflush && [ ! -c /dev/fuse ]; then
    echo "FUSEFLUSH_SKIPPED: this kernel has no /dev/fuse"
elif want fuseflush; then
# Review item M8.3 (journals 0221 and 0323): moobl_flush() calls the lower's ->flush with the
# mounter's credentials, as overlayfs's ovl_flush(). ext4, btrfs and XFS have no ->flush, so
# the lower here is tests/fuseflush.c, a FUSE file system that logs the uid FUSE stamps on each
# FUSE_FLUSH (the fsuid of the task that sends it). A FUSE lower is not supported
# (docs/compatibility.md §1.4); it stands in only to observe the call. uid 1001 opens and
# closes the file through the layer: every flush must carry uid 0, the mounter's.
mkdir -p /tmp/ff && rm -f /tmp/ff.ready /tmp/ff.log
"$BIN/fuseflush" /tmp/ff /tmp/ff.ready /tmp/ff.log & ff_pid=$!
for i in 1 2 3 4 5 6 7 8 9 10; do [ -e /tmp/ff.ready ] && break; sleep 1; done
[ -e /tmp/ff.ready ] || { kill $ff_pid; fail "ff-fuse-not-ready"; }
mount -t moobfs_layer -o lower=/tmp/ff none "$LAYER" || { umount /tmp/ff; wait; fail ff-mount; }
: > /tmp/ff.log
# the file is closed when the program exits, by the task of uid 1001 (busybox has no cat path
# for asuid, journal 0222)
"$BIN/query" --uid 1001 "$LAYER" open f | grep -q '^open f: ok$' || { umount "$LAYER"; umount /tmp/ff; wait; fail ff-cat; }
umount "$LAYER" || fail ff-umount
umount /tmp/ff; wait $ff_pid
sed 's/^/  ff: /' /tmp/ff.log
[ "$(grep -c '^flush uid=' /tmp/ff.log)" -ge 1 ] || fail "ff-no-flush (the lower's ->flush was not called: the test proved nothing)"
grep -v '^flush uid=0$' /tmp/ff.log && fail "ff-caller-creds (a flush reached the lower with the caller's uid, not the mounter's)"
echo "FUSEFLUSH_PASS: $(grep -c '^flush uid=0$' /tmp/ff.log) flushes of a file closed by uid 1001 reached the lower as uid 0, the mounter"
rm -rf /tmp/ff /tmp/ff.ready /tmp/ff.log
fi
if want dirstall; then
    ds_rc=0
    "$BIN/dirstall" probe || ds_rc=$?
    case $ds_rc in 0|77) ;; *) fail "ds-probe" ;; esac
fi
if want dirstall && [ "$ds_rc" = 77 ]; then
    echo "DIRSTALL_SKIPPED: this kernel gives no userfaultfd that handles kernel faults"
elif want dirstall; then
# Review finding V-c (journal 0114, "Verification"; journal 0278): the per-result check of a
# checked domain resolves each result's path; a lookup that misses the dentry cache takes the
# lock of the layer's directory it walks (lookup_slow, fs/namei.c). A reader stalled inside
# getdents64 of that directory (tests/dirstall.c: its buffer faults into userfaultfd) holds the
# lock for reading (iterate_dir, fs/readdir.c), a creation in it queues for writing, and the
# check queues behind the creation. Since journal 0116 the check runs with query_sem released,
# so that wait holds only the query that made it: a rebuild of the domain is not stuck behind
# it, and a query of another domain by another user answers. Before journal 0116 the check held
# query_sem, the rebuild queued for writing behind it and every other query behind the rebuild.
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t $fs "$dev" "$LOWER" || fail "ds-lower-mount-$fs"
    rm -rf "$LOWER/dsx" && mkdir -m 755 "$LOWER/dsx" || fail "ds-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/dsx",domain_depth=1 none "$LAYER" || fail "ds-mount-$fs"
    mkdir -p "$LAYER/D/a" "$LAYER/E" && : > "$LAYER/D/a/f" && : > "$LAYER/D/top" && : > "$LAYER/E/g" || fail "ds-files-$fs"
    for f in $LAYER/D/a/f $LAYER/D/top $LAYER/E/g; do "$BIN/moobfs-attr" set "$f" kind string ds > /dev/null || fail "ds-attr-$fs"; done
    chown -R 1001:1001 "$LAYER/D" && chown -R 1002:1002 "$LAYER/E" || fail "ds-chown-$fs"
    "$BIN/query" --uid 1001 "$LAYER/D" q2 kind exists - - > /tmp/ds0.txt 2>&1
    [ "$(wc -l < /tmp/ds0.txt)" -eq 2 ] || { cat /tmp/ds0.txt; fail "ds-before-$fs"; }
    [ "$("$BIN/query" --uid 1002 "$LAYER/E" q2 kind exists - - | wc -l)" -eq 1 ] || fail "ds-before-e-$fs"
    # a permission change inside D, so D is checked per result (the chown -R above already did
    # it); the mode stays a+rx, so a/f stays in D's partition through the rebuild after the
    # rename below (a search-only D/a would make it heterogeneous, ADR-0025)
    chmod 0755 "$LAYER/D/a" || fail "ds-chmod-$fs"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=[1-9]' || { "$BIN/query" "$LAYER" info; fail "ds-no-fallback-$fs"; }
    "$BIN/query" --uid 1001 "$LAYER/D" q2 kind exists - - > /tmp/ds0.txt 2>&1
    grep -q '	top$' /tmp/ds0.txt && grep -q '	a/f$' /tmp/ds0.txt || { cat /tmp/ds0.txt; fail "ds-before-checked-$fs"; }
    rm -f /tmp/ds.ready /tmp/ds.release /tmp/ds1.rc /tmp/ds2.rc /tmp/ds3.rc /tmp/dsw.rc /tmp/ds1.txt /tmp/ds2.txt /tmp/ds3.txt
    "$BIN/dirstall" "$LAYER/D/a" /tmp/ds.ready /tmp/ds.release 45 > /tmp/ds.reader.txt 2>&1 & ds_pid=$!
    for i in $(seq 1 50); do [ -e /tmp/ds.ready ] && break; kill -0 $ds_pid 2>/dev/null || break; sleep 0.2; done
    # every process started below ends once the reader is released, so a failure releases it first
    ds_cleanup() { : > /tmp/ds.release; wait; cat /tmp/ds.reader.txt; }
    [ -e /tmp/ds.ready ] || { ds_cleanup; fail "ds-reader-not-stalled-$fs"; }
    # the result's own dentry must be evicted, or its lookup never needs the directory's lock
    echo 2 > /proc/sys/vm/drop_caches || { ds_cleanup; fail "ds-drop-caches-$fs"; }
    ( : > "$LAYER/D/a/w"; echo $? > /tmp/dsw.rc ) &
    sleep 1
    [ ! -e /tmp/dsw.rc ] || { ds_cleanup; fail "ds-creation-not-queued-behind-the-reader-$fs"; }
    # (1) a query of D, whose check of a/f waits on the lock of D/a; (2) after a directory rename
    # in D, one that rebuilds D and takes query_sem for writing; (3) one of E by another user.
    ( timeout 60 "$BIN/query" --uid 1001 "$LAYER/D" q2 kind exists - - > /tmp/ds1.txt; echo $? > /tmp/ds1.rc ) &
    sleep 2
    mkdir "$LAYER/D/b" && mv "$LAYER/D/b" "$LAYER/D/c" || { ds_cleanup; fail "ds-rename-$fs"; }
    ( timeout 60 "$BIN/query" --uid 1001 "$LAYER/D" q2 kind exists - - > /tmp/ds2.txt; echo $? > /tmp/ds2.rc ) &
    sleep 2
    ( timeout 60 "$BIN/query" --uid 1002 "$LAYER/E" q2 kind exists - - > /tmp/ds3.txt; echo $? > /tmp/ds3.rc ) &
    sleep 3
    # checked first: it fails if the check waiting on D/a kept query_sem (the rebuild of (2) then
    # waits for it, and (3) behind the rebuild)
    [ -s /tmp/ds3.rc ] && [ "$(cat /tmp/ds3.rc)" = 0 ] && grep -q '	g$' /tmp/ds3.txt || { ds_cleanup; fail "ds-other-user-held-up-by-a-check-waiting-on-a-directory-lock-$fs"; }
    # the scenario was reached: the query of D is still waiting on the reader's directory
    [ ! -e /tmp/ds1.rc ] || { cat /tmp/ds1.txt; ds_cleanup; fail "ds-domain-query-did-not-wait-on-the-directory-lock-$fs"; }
    t0=$(date +%s)
    : > /tmp/ds.release
    for i in $(seq 1 150); do [ -s /tmp/ds1.rc ] && [ -s /tmp/ds2.rc ] && [ -s /tmp/dsw.rc ] && break; sleep 0.2; done
    t1=$(date +%s)
    wait $ds_pid || { ds_cleanup; fail "ds-reader-$fs"; }
    cat /tmp/ds.reader.txt
    for k in 1 2; do
        [ -s /tmp/ds$k.rc ] && [ "$(cat /tmp/ds$k.rc)" = 0 ] && grep -q '	top$' /tmp/ds$k.txt && grep -q '	a/f$' /tmp/ds$k.txt || { cat /tmp/ds$k.txt; ds_cleanup; fail "ds-domain-answer-$k-after-release-$fs"; }
    done
    [ -s /tmp/dsw.rc ] && [ "$(cat /tmp/dsw.rc)" = 0 ] && [ -e "$LAYER/D/a/w" ] || { ds_cleanup; fail "ds-creation-after-release-$fs"; }
    wait
    echo "ds-$fs: the waiting queries of D answered within $((t1 - t0)) s of the release"
    umount "$LAYER" && rm -rf "$LOWER/dsx" && umount "$LOWER" || fail "ds-cleanup-$fs"
done
echo "DIRSTALL_PASS: a reader stalled in getdents64 holds only the checks of its own directory, on ext4, btrfs and XFS"
fi
if want bigdir; then
# Journal 0120: a build reads a directory in batches of 1024 names (MOOBL_SCAN_BATCH) instead of
# holding its whole listing. A domain whose one directory holds 3000 entries, planted on the lower
# and built by the first query, must equal the oracle: no name lost or doubled between batches.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail "bd-lower-mount"
rm -rf "$LOWER/bdx" && mkdir -m 755 "$LOWER/bdx" && mkdir -p "$LOWER/bdx/big/sub" || fail "bd-mkdir"
i=0
while [ $i -lt 3000 ]; do
    f=$LOWER/bdx/big/$(printf 'memory-with-a-long-name-%04d' $i)
    : > "$f" || fail "bd-file"
    [ $((i % 6)) -eq 0 ] || "$BIN/moobfs-attr" set "$f" kind string k$((i % 3)) > /dev/null || fail "bd-attr"
    i=$((i + 1))
done
: > "$LOWER/bdx/big/sub/inner" && "$BIN/moobfs-attr" set "$LOWER/bdx/big/sub/inner" kind string k1 > /dev/null || fail "bd-inner"
mount -t moobfs_layer -o lower="$LOWER/bdx",domain_depth=1 none "$LAYER" || fail "bd-mount"
for q in "kind exists - -" "kind eq string k1"; do
    # shellcheck disable=SC2086
    $BIN/query $LAYER/big q2 $q | cut -f2 | sort > /tmp/bd.k || fail "bd-query"
    # shellcheck disable=SC2086
    $BIN/moobfs-index --domain $LOWER/bdx/big $q | cut -f2 | sort > /tmp/bd.o || fail "bd-oracle"
    cmp -s /tmp/bd.k /tmp/bd.o || { echo "kernel $(wc -l < /tmp/bd.k) oracle $(wc -l < /tmp/bd.o)"; diff /tmp/bd.k /tmp/bd.o | head -5; fail "bd-differs-from-oracle"; }
done
[ "$(wc -l < /tmp/bd.k)" -eq 1001 ] || fail "bd-count ($(wc -l < /tmp/bd.k))"
umount "$LAYER" && rm -rf "$LOWER/bdx" && umount "$LOWER" || fail "bd-cleanup"
echo "BIGDIR_PASS: a 3000-entry directory built in batches, equal to the oracle"
fi
if want buildcost || { [ -n "${MOOB_ONLY:-}" ] && want buildcostlarge; }; then
# Exploratory issue 118 probe in a disposable VM: one domain with 1000 files,
# one first build after drop_caches, then seven directory renames with a query
# over the already-built index after each rebuild.
# Counters and the build tracepoint make a missed invalidation or an accidental
# extra build visible. The opt-in large scale uses 7500 files; it never runs as
# part of the full suite. The probe reports only bounded per-ioctl observations.
bc_files=1000
if [ -n "${MOOB_ONLY:-}" ] && want buildcostlarge; then bc_files=7500; fi
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bc-lower-mount
mkdir -p "$LOWER/bc/d/s" || fail bc-directory
"$BIN/overbudget-race" plant "$LOWER/bc/d/s" "$bc_files" || fail bc-plant
sync && umount "$LOWER" || fail bc-lower-unmount-before-cold
echo 3 > /proc/sys/vm/drop_caches || fail bc-drop-caches
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bc-lower-remount
mount -t moobfs_layer -o lower="$LOWER/bc",domain_depth=1 none "$LAYER" || fail bc-layer-mount
bc_builds() { "$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p'; }
tr_on moobfs_domain_build || fail bc-trace-on
bc_before=$(bc_builds)
"$BIN/query-build-cost" "$LAYER/d" 1001 first-after-remount || fail bc-first
[ "$(bc_builds)" -eq $((bc_before + 1)) ] || fail bc-first-build-count
"$BIN/query-build-cost" "$LAYER/d" 1001 first-warm || fail bc-warm
[ "$(bc_builds)" -eq $((bc_before + 1)) ] || fail bc-warm-built-again
for bc_rep in 1 2 3 4 5 6 7; do
    if [ $((bc_rep % 2)) -eq 1 ]; then
        mv "$LAYER/d/s" "$LAYER/d/t" || fail bc-rename
    else
        mv "$LAYER/d/t" "$LAYER/d/s" || fail bc-rename
    fi
    "$BIN/query-build-cost" "$LAYER/d" 1001 "rename-$bc_rep" || fail bc-rebuild
    [ "$(bc_builds)" -eq $((bc_before + 1 + bc_rep)) ] || fail bc-rename-build-count
    "$BIN/query-build-cost" "$LAYER/d" 1001 "warm-$bc_rep" || fail bc-after-warm
    [ "$(bc_builds)" -eq $((bc_before + 1 + bc_rep)) ] || fail bc-warm-built-again
done
bc_traced=$(tr_count moobfs_domain_build)
[ "$bc_traced" -eq 8 ] || fail "bc-trace-build-count-$bc_traced"
grep ' moobfs_domain_build: ' "$TR/trace" | sed 's/^.* moobfs_domain_build: /QUERY_BUILD_TRACE /'
tr_off moobfs_domain_build
umount "$LAYER" && rm -rf "$LOWER/bc" && umount "$LOWER" || fail bc-cleanup
bc_raw_before=$(awk '{print $3}' "/sys/block/${DEV_EXT4##*/}/stat")
dd if="$DEV_EXT4" of=/dev/null bs=4096 skip=10000 count=1 >/dev/null 2>&1 || fail bc-block-counter-read
bc_raw_after=$(awk '{print $3}' "/sys/block/${DEV_EXT4##*/}/stat")
[ "$bc_raw_after" -gt "$bc_raw_before" ] || fail bc-block-counter-no-increase
echo "BUILD_COST_DEVICE_CONTROL: raw device read advanced sectors by $((bc_raw_after - bc_raw_before))"
echo "BUILD_COST_OBSERVED: files=$bc_files one first build, seven rename rebuilds, and no warm-query rebuilds"
fi
if [ -n "${MOOB_ONLY:-}" ] && want buildcostevict; then
# Two private domains belong to different users. Size the shared budget from
# one measured domain so either fits alone but not together. Under ADR-0021 uid 1002's QUERY2
# failed with ENOMEM; since ADR-0027 uid 1001's domain is over its share (half the budget) and
# uid 1002, under its own, releases it and builds. The fairshare step checks the rest.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bce-lower-mount
mkdir -p "$LOWER/bce/a/s" "$LOWER/bce/b/s" || fail bce-directories
"$BIN/overbudget-race" plant "$LOWER/bce/a/s" 1000 || fail bce-plant-a
"$BIN/overbudget-race" plant "$LOWER/bce/b/s" 1000 || fail bce-plant-b
chown 1001:1001 "$LOWER/bce/a" && chown 1002:1002 "$LOWER/bce/b" &&
    chmod 700 "$LOWER/bce/a" "$LOWER/bce/b" || fail bce-private-domains
mount -t moobfs_layer -o lower="$LOWER/bce",domain_depth=1 none "$LAYER" || fail bce-measure-mount
"$BIN/query-build-cost" "$LAYER/a" 1001 measure-a || fail bce-measure-a
bce_one=$("$BIN/query" "$LAYER" info | sed -n 's/.* used=\([0-9]*\).*/\1/p')
umount "$LAYER" || fail bce-measure-unmount
[ -n "$bce_one" ] || fail bce-missing-used-counter
bce_budget=$((bce_one * 3 / 2 + 65536))
[ "$bce_budget" -ge 1048576 ] || fail bce-budget-below-minimum
mount -t moobfs_layer -o "lower=$LOWER/bce,domain_depth=1,index_budget=$bce_budget" none "$LAYER" || fail bce-budget-mount
tr_on moobfs_domain_build moobfs_domain_release || fail bce-trace-on
bce_builds() { "$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p'; }
bce_releases() { "$BIN/query" "$LAYER" info | sed -n 's/.*domain_releases=\([0-9]*\).*/\1/p'; }
bce_before=$(bce_builds)
"$BIN/query-build-cost" "$LAYER/a" 1001 first-user || fail bce-first-user
[ "$(bce_builds)" -eq $((bce_before + 1)) ] || fail bce-first-build
"$BIN/query-build-cost" "$LAYER/b" 1002 second-user || fail bce-second-user
[ "$(bce_builds)" -eq $((bce_before + 2)) ] || fail bce-second-not-built
[ "$(bce_releases)" -eq 1 ] || fail bce-no-lend
[ "$(grep ' moobfs_domain_release: ' "$TR/trace" | grep -c ' by=budget ')" -eq 1 ] || fail bce-budget-trace
tr_off moobfs_domain_build moobfs_domain_release
umount "$LAYER" && rm -rf "$LOWER/bce" && umount "$LOWER" || fail bce-cleanup
echo "BUILD_COST_CROSS_USER_LENT: uid 1001's domain was over its share; uid 1002 released it and built; budget=$bce_budget"
fi
if want fairshare; then
# ADR-0027. On ext4, uid 1002 owns a private 2000-file domain b and uid 1001 a 600-file domain a.
# The budget is b's bytes plus half of a's: either fits alone, both do not, and the share (half
# the budget) is above a's bytes and below b's. 1002 builds b alone (one uid may use the whole
# budget); 1001's a then does not fit, 1001 holds nothing and 1002 is over its share, so 1001
# releases b and builds. 1002's next query does not fit: 1001 holds less than its share, so b is
# refused with ENOMEM and a stays built. 1001's next query does not build again.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail fs-lower-mount
mkdir -p "$LOWER/fs/a/s" "$LOWER/fs/b/s" || fail fs-directories
"$BIN/overbudget-race" plant "$LOWER/fs/a/s" 600 || fail fs-plant-a
"$BIN/overbudget-race" plant "$LOWER/fs/b/s" 2000 || fail fs-plant-b
chown -R 1001:1001 "$LOWER/fs/a" && chown -R 1002:1002 "$LOWER/fs/b" &&
    chmod 700 "$LOWER/fs/a" "$LOWER/fs/b" || fail fs-private-domains
fs_used() { "$BIN/query" "$LAYER" info | sed -n 's/.* used=\([0-9]*\).*/\1/p'; }
fs_builds() { "$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p'; }
fs_releases() { "$BIN/query" "$LAYER" info | sed -n 's/.*domain_releases=\([0-9]*\).*/\1/p'; }
mount -t moobfs_layer -o lower="$LOWER/fs",domain_depth=1 none "$LAYER" || fail fs-measure-mount
"$BIN/query-build-cost" "$LAYER/a" 1001 measure-a > /dev/null || fail fs-measure-a
fs_a=$(fs_used)
"$BIN/query-build-cost" "$LAYER/b" 1002 measure-b > /dev/null || fail fs-measure-b
fs_b=$(($(fs_used) - fs_a))
umount "$LAYER" || fail fs-measure-unmount
fs_budget=$((fs_b + fs_a / 2))
[ "$fs_budget" -ge 1048576 ] && [ $((fs_budget / 2)) -gt "$fs_a" ] && [ $((fs_budget / 2)) -lt "$fs_b" ] ||
    fail "fs-shape a=$fs_a b=$fs_b budget=$fs_budget"
mount -t moobfs_layer -o "lower=$LOWER/fs,domain_depth=1,index_budget=$fs_budget" none "$LAYER" || fail fs-budget-mount
tr_on moobfs_domain_release || fail fs-trace-on
fs_before=$(fs_builds)
"$BIN/query-build-cost" "$LAYER/b" 1002 b-alone > /dev/null || fail fs-b-alone
[ "$(fs_builds)" -eq $((fs_before + 1)) ] && [ "$(fs_releases)" -eq 0 ] || fail fs-b-alone-counters
"$BIN/query-build-cost" "$LAYER/a" 1001 a-lent > /dev/null || fail fs-a-not-lent
[ "$(fs_builds)" -eq $((fs_before + 2)) ] && [ "$(fs_releases)" -eq 1 ] || fail fs-a-lent-counters
"$BIN/query-build-cost" "$LAYER/b" 1002 b-refused expect-enomem > /dev/null || fail fs-b-not-refused
[ "$(fs_builds)" -eq $((fs_before + 2)) ] && [ "$(fs_releases)" -eq 1 ] || fail fs-a-released
"$BIN/query-build-cost" "$LAYER/a" 1001 a-kept > /dev/null || fail fs-a-again
[ "$(fs_builds)" -eq $((fs_before + 2)) ] || fail fs-a-rebuilt
[ "$(grep ' moobfs_domain_release: ' "$TR/trace" | grep -c ' by=budget ')" -eq 1 ] || fail fs-budget-trace
tr_off moobfs_domain_release
umount "$LAYER" && rm -rf "$LOWER/fs" && umount "$LOWER" || fail fs-cleanup
echo "FAIRSHARE_PASS: a=$fs_a b=$fs_b budget=$fs_budget; b alone, a lent b's room, b refused while a within its share"
fi
if want limits; then
# S9 (journal 0235, ADR-0029): the caps on index memory and on QUERY2 results, hit. Every
# refusal is an errno with no answer, and another uid is answered meanwhile.
# 1. index_budget. On a 1 MiB budget, uid 1003's private domain c is larger than the whole
#    budget; uid 1001's small domain a is built first and holds less than its share. c's build
#    is refused with ENOMEM to its caller, releases nothing, leaves the index's bytes as they
#    were, and a is answered again without a rebuild.
lm_info() { "$BIN/query" "$LAYER" info | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail lm-lower-mount
mkdir -p "$LOWER/lm/a/s" "$LOWER/lm/c/s" || fail lm-directories
"$BIN/overbudget-race" plant "$LOWER/lm/a/s" 100 || fail lm-plant-a
"$BIN/overbudget-race" plant "$LOWER/lm/c/s" 4000 || fail lm-plant-c
chown -R 1001:1001 "$LOWER/lm/a" && chown -R 1003:1003 "$LOWER/lm/c" &&
    chmod 700 "$LOWER/lm/a" "$LOWER/lm/c" || fail lm-private-domains
mount -t moobfs_layer -o lower="$LOWER/lm",domain_depth=1 none "$LAYER" || fail lm-measure-mount
"$BIN/query-build-cost" "$LAYER/c" 1003 measure-c > /dev/null || fail lm-measure-c
lm_c=$(lm_info used)
umount "$LAYER" || fail lm-measure-unmount
[ "$lm_c" -gt 1048576 ] || fail "lm-c-fits-the-budget c=$lm_c"
mount -t moobfs_layer -o "lower=$LOWER/lm,domain_depth=1,index_budget=1048576" none "$LAYER" ||
    fail lm-budget-mount
"$BIN/query-build-cost" "$LAYER/a" 1001 a > /dev/null || fail lm-a
lm_used=$(lm_info used)
lm_builds=$(lm_info domain_builds)
lm_built=$(lm_info domains_built)
[ $((lm_used * 2)) -lt 1048576 ] || fail "lm-a-over-its-share a=$lm_used"
"$BIN/query-build-cost" "$LAYER/c" 1003 c-over-budget expect-enomem || fail lm-c-not-refused
[ "$(lm_info domain_builds)" -eq "$lm_builds" ] && [ "$(lm_info domain_releases)" -eq 0 ] &&
    [ "$(lm_info used)" -eq "$lm_used" ] && [ "$(lm_info domains_built)" -eq "$lm_built" ] ||
    { "$BIN/query" "$LAYER" info; fail lm-budget-counters; }
# M8.7 (journal 0221): a failed build is logged once, not once per query. The refused build of
# c, twelve times more (uid 1003 then has 13 of its 16 attempts a minute), adds at most the one
# line (none if an earlier step already logged it).
lm_logged() { dmesg | grep -c 'building the index of a domain failed'; }
lm_log0=$(lm_logged)
lm_i=0
while [ $lm_i -lt 12 ]; do
    "$BIN/query-build-cost" "$LAYER/c" 1003 c-again expect-enomem > /dev/null || fail "lm-c-again-not-refused-$lm_i"
    lm_i=$((lm_i + 1))
done
lm_log1=$(lm_logged)
[ $((lm_log1 - lm_log0)) -le 1 ] || fail "lm-build-failure-logged-repeatedly ($lm_log0 -> $lm_log1)"
"$BIN/query-build-cost" "$LAYER/a" 1001 a-kept > /dev/null || fail lm-a-again
[ "$(lm_info domain_builds)" -eq "$lm_builds" ] || fail lm-a-rebuilt
umount "$LAYER" || fail lm-budget-unmount
echo "LIMITS_BUDGET_PASS: c=$lm_c bytes refused with ENOMEM on a 1048576-byte budget, 13 times, logged $lm_log1 time(s) in all; a=$lm_used bytes kept, no release, no rebuild"
# 2. The memory cgroup (ADR-0018). In a cgroup limited to 16 MiB, uid 1001 keeps descriptors
#    whose retained QUERY2 buffers (limit 4096) fill it until a query fails with ENOMEM, its
#    request untouched (tests/memcg-query.c hold). While it holds them, uid 1002 outside the
#    cgroup gets a complete answer equal to the oracle; when it exits, the buffers are freed.
#    In a cgroup limited to 4 MiB, uid 1001's build of a 6000-file domain fails with ENOMEM and
#    builds nothing; the same uid outside the cgroup then builds it.
lm_cgroot=$(mktemp -d /tmp/moob-lm-cgroup.XXXXXX) || fail lm-cgroup-tempdir
if ! mount -t cgroup2 none "$lm_cgroot"; then
    [ "${MOOB_EXPECT_MEMCG:-0}" = 1 ] && fail lm-cgroup2-mount
    rmdir "$lm_cgroot" || fail lm-cgroup-skip-cleanup
    echo "LIMITS_MEMCG_SKIPPED: cgroup v2 unavailable in this guest"
elif ! grep -qw memory "$lm_cgroot/cgroup.controllers"; then
    [ "${MOOB_EXPECT_MEMCG:-0}" = 1 ] && fail lm-memcg-controller-unavailable
    umount "$lm_cgroot" && rmdir "$lm_cgroot" || fail lm-cgroup-skip-cleanup
    echo "LIMITS_MEMCG_SKIPPED: kernel built without the memory controller"
else
    echo +memory > "$lm_cgroot/cgroup.subtree_control" || fail lm-memcg-enable
    mkdir -m 755 "$LOWER/lm/empty" "$LOWER/lm/u2" "$LOWER/lm/big" || fail lm-memcg-domains
    "$BIN/overbudget-race" plant "$LOWER/lm/u2" 20 || fail lm-plant-u2
    "$BIN/overbudget-race" plant "$LOWER/lm/big" 6000 || fail lm-plant-big
    chown -R 1002:1002 "$LOWER/lm/u2" && chown -R 1001:1001 "$LOWER/lm/big" || fail lm-memcg-owners
    mount -t moobfs_layer -o lower="$LOWER/lm",domain_depth=1 none "$LAYER" || fail lm-memcg-mount
    lm_cg="$lm_cgroot/hold"
    mkdir "$lm_cg" && echo 16777216 > "$lm_cg/memory.max" || fail lm-hold-cgroup
    "$BIN/memcg-query" hold "$lm_cg" "$LAYER/empty" > /tmp/lm-hold.txt 2>&1 &
    lm_pid=$!
    lm_wait=0
    while ! grep -q '^MEMCG_HOLD_' /tmp/lm-hold.txt && kill -0 "$lm_pid" 2> /dev/null &&
        [ "$lm_wait" -lt 120 ]; do
        sleep 1; lm_wait=$((lm_wait + 1))
    done
    cat /tmp/lm-hold.txt
    grep -q '^MEMCG_HOLD_CAPPED: ' /tmp/lm-hold.txt || { kill "$lm_pid" 2> /dev/null; fail lm-hold-not-capped; }
    lm_held=$(sed -n 's/^MEMCG_HOLD_CAPPED: descriptors=\([0-9]*\) .*/\1/p' /tmp/lm-hold.txt)
    lm_capped=$(cat "$lm_cg/memory.current") || fail lm-hold-current
    "$BIN/query" --uid 1002 "$LAYER/u2" q2 kind exists - - | cut -f2 | sort > /tmp/lm.k || fail lm-u2-query
    "$BIN/moobfs-index" --domain "$LOWER/lm/u2" kind exists - - | cut -f2 | sort > /tmp/lm.o || fail lm-u2-oracle
    cmp -s /tmp/lm.k /tmp/lm.o && [ "$(wc -l < /tmp/lm.k)" -eq 20 ] ||
        { kill "$lm_pid"; fail "lm-u2-differs kernel=$(wc -l < /tmp/lm.k) oracle=$(wc -l < /tmp/lm.o)"; }
    kill -0 "$lm_pid" || fail lm-holder-gone-before-the-other-uid
    kill "$lm_pid" && wait "$lm_pid"
    lm_freed=$(cat "$lm_cg/memory.current") || fail lm-freed-current
    [ "$lm_freed" -lt 2097152 ] || fail "lm-buffers-not-freed current=$lm_freed"
    rmdir "$lm_cg" || fail lm-hold-cgroup-cleanup
    lm_cg="$lm_cgroot/build"
    mkdir "$lm_cg" && echo 4194304 > "$lm_cg/memory.max" || fail lm-build-cgroup
    lm_used=$(lm_info used)
    lm_built=$(lm_info domains_built)
    lm_builds=$(lm_info domain_builds)
    "$BIN/memcg-query" build "$lm_cg" "$LAYER/big" || fail lm-build-not-capped
    [ "$(lm_info used)" -eq "$lm_used" ] && [ "$(lm_info domains_built)" -eq "$lm_built" ] &&
        [ "$(lm_info domain_builds)" -eq "$lm_builds" ] ||
        { "$BIN/query" "$LAYER" info; fail lm-capped-build-left-something; }
    rmdir "$lm_cg" || fail lm-build-cgroup-cleanup
    "$BIN/query-build-cost" "$LAYER/big" 1001 big-outside-the-cgroup > /dev/null || fail lm-big-outside
    [ "$(lm_info domain_builds)" -eq $((lm_builds + 1)) ] || fail lm-big-not-built-outside
    lm_big=$(($(lm_info used) - lm_used))
    umount "$LAYER" && umount "$lm_cgroot" && rmdir "$lm_cgroot" || fail lm-memcg-cleanup
    echo "LIMITS_MEMCG_PASS: $lm_held retained buffers filled a 16 MiB cgroup (current=$lm_capped) until ENOMEM; uid 1002 answered meanwhile; freed to $lm_freed; a $lm_big-byte build refused with ENOMEM in a 4 MiB cgroup and built outside it"
fi
rm -rf "$LOWER/lm" && umount "$LOWER" || fail lm-cleanup
fi
if want diag; then
# G2 (journal 0243): the refusals of the limits step, as a user sees them through the moobfs
# CLI. 1. On a 1 MiB index_budget, uid 1003's domain larger than the budget is refused with exit
#    75 and a message naming the index budget, not a memory cgroup (the process is in the root
#    cgroup, which has no memory.max); moobfs diagnose as a user warns that no memory.max
#    applies, and as root also shows the index counters, the tracepoints and a test-only module
#    parameter left set.
# 2. In a cgroup /moob-dg/leaf whose parent /moob-dg holds a 4 MiB memory.max (the shape of a
#    systemd session scope below user-UID.slice), uid 1001's build of a 6000-file domain is
#    refused with exit 75 and a message naming /moob-dg and its memory.max; diagnose there names
#    the same limit and that it was reached. The test process is made unkillable, as in limits,
#    so the cap is seen as ENOMEM. The same uid outside the cgroup then gets the oracle's answer.
dg_info() { "$BIN/query" "$LAYER" info | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
dg_has() { grep -q "\"code\": \"$2\"" "$1"; }
# the CLI reads the caller's cgroups under /sys/fs/cgroup, which the initramfs guest leaves empty
dg_cg=/sys/fs/cgroup dg_mounted=0
if [ ! -e "$dg_cg/cgroup.controllers" ]; then
    mount -t cgroup2 none "$dg_cg" || fail dg-cgroup2-mount
    dg_mounted=1
fi
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail dg-lower-mount
mkdir -p "$LOWER/dg/a" "$LOWER/dg/c" "$LOWER/dg/big" || fail dg-directories
"$BIN/overbudget-race" plant "$LOWER/dg/a" 100 || fail dg-plant-a
"$BIN/overbudget-race" plant "$LOWER/dg/c" 4000 || fail dg-plant-c
"$BIN/overbudget-race" plant "$LOWER/dg/big" 6000 || fail dg-plant-big
chown -R 1001:1001 "$LOWER/dg/a" "$LOWER/dg/big" && chown -R 1003:1003 "$LOWER/dg/c" &&
    chmod 700 "$LOWER/dg/a" "$LOWER/dg/c" "$LOWER/dg/big" || fail dg-private-domains
mount -t moobfs_layer -o "lower=$LOWER/dg,domain_depth=1,index_budget=1048576" none "$LAYER" ||
    fail dg-budget-mount
[ -e /sys/kernel/tracing/trace ] || mount -t tracefs nodev /sys/kernel/tracing || fail dg-tracefs
"$BIN/asuid" 1001 "$BIN/moobfs" query "$LAYER/a" kind exists - - > /tmp/dg.k || fail dg-a
[ "$(wc -l < /tmp/dg.k)" -eq 100 ] || fail "dg-a-count $(wc -l < /tmp/dg.k)"
dg_builds=$(dg_info domain_builds)
rc=0; "$BIN/asuid" 1003 "$BIN/moobfs" query "$LAYER/c" kind exists - - > /tmp/dg.k 2> /tmp/dg.e || rc=$?
cat /tmp/dg.e
[ "$rc" -eq 75 ] && [ ! -s /tmp/dg.k ] || fail "dg-budget-status $rc"
grep -q 'refused (ENOMEM): the domain does not fit the mount.s index budget (index_budget, 1 MiB)' /tmp/dg.e &&
    grep -q 'no memory cgroup limit applies' /tmp/dg.e && ! grep -q 'reached its memory.max' /tmp/dg.e ||
    fail dg-budget-message
[ "$(dg_info domain_builds)" -eq "$dg_builds" ] || fail dg-budget-built
rc=0; "$BIN/asuid" 1001 "$BIN/moobfs" diagnose --json "$LAYER/a" > /tmp/dg.j 2> /tmp/dg.e || rc=$?
cat /tmp/dg.j /tmp/dg.e
[ "$rc" -eq 2 ] && dg_has /tmp/dg.j no-memory-limit && dg_has /tmp/dg.j administrator-only &&
    grep -q '"role": "domain"' /tmp/dg.j && grep -q '"index_budget": 1048576' /tmp/dg.j &&
    grep -q '"index_used": null' /tmp/dg.j || fail "dg-diagnose-user $rc"
"$BIN/asuid" 1001 "$BIN/moobfs" diagnose "$LAYER" > /tmp/dg.t 2>&1; grep -q '(above the domains)' /tmp/dg.t || fail dg-diagnose-above
echo 7 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail dg-param-set
rc=0; "$BIN/moobfs" diagnose --json "$LAYER/a" > /tmp/dg.j 2> /tmp/dg.e || rc=$?
echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail dg-param-reset
cat /tmp/dg.j /tmp/dg.e
[ "$rc" -eq 2 ] && dg_has /tmp/dg.j test-parameter && dg_has /tmp/dg.j tracepoints &&
    grep -q '"scan_delay_us": 7' /tmp/dg.j && grep -q '"index_used": [0-9]' /tmp/dg.j &&
    grep -q '"tracepoints": "\(on\|off\)"' /tmp/dg.j || fail "dg-diagnose-root $rc"
umount "$LAYER" || fail dg-budget-unmount
echo "DIAG_BUDGET_PASS: ENOMEM of a domain over index_budget named the budget, not a cgroup; diagnose warned of no memory.max (user) and of a test parameter (root)"
if ! grep -qw memory "$dg_cg/cgroup.controllers"; then
    [ "${MOOB_EXPECT_MEMCG:-0}" = 1 ] && fail dg-memcg-unavailable
    echo "DIAG_MEMCG_SKIPPED: no cgroup v2 memory controller in this guest"
else
    echo +memory > "$dg_cg/cgroup.subtree_control" &&
        mkdir "$dg_cg/moob-dg" && echo +memory > "$dg_cg/moob-dg/cgroup.subtree_control" &&
        mkdir "$dg_cg/moob-dg/leaf" && echo 4194304 > "$dg_cg/moob-dg/memory.max" || fail dg-cgroups
    mount -t moobfs_layer -o lower="$LOWER/dg",domain_depth=1 none "$LAYER" || fail dg-memcg-mount
    dg_builds=$(dg_info domain_builds)
    dg_inleaf() { sh -c 'echo $$ > "$1/moob-dg/leaf/cgroup.procs" && echo -1000 > /proc/self/oom_score_adj && shift && exec "$@"' sh "$dg_cg" "$@"; }
    rc=0; dg_inleaf "$BIN/asuid" 1001 "$BIN/moobfs" query --page 16 "$LAYER/big" kind exists - - > /tmp/dg.k 2> /tmp/dg.e || rc=$?
    cat /tmp/dg.e
    [ "$rc" -eq 75 ] && [ ! -s /tmp/dg.k ] || fail "dg-memcg-status $rc"
    grep -q 'refused (ENOMEM): the memory cgroup /moob-dg reached its memory.max (4 MiB)' /tmp/dg.e ||
        fail dg-memcg-not-named
    [ "$(dg_info domain_builds)" -eq "$dg_builds" ] || fail dg-memcg-built
    rc=0; dg_inleaf "$BIN/asuid" 1001 "$BIN/moobfs" diagnose --json "$LAYER/big" > /tmp/dg.j 2> /tmp/dg.e || rc=$?
    cat /tmp/dg.j /tmp/dg.e
    [ "$rc" -eq 0 ] || [ "$rc" -eq 2 ] || fail "dg-diagnose-cgroup-status $rc"
    ! dg_has /tmp/dg.j no-memory-limit && dg_has /tmp/dg.j limit-reached &&
        grep -q '"cgroup": "/moob-dg/leaf", "limit": {"cgroup": "/moob-dg", "memory_max": 4194304}' /tmp/dg.j ||
        fail dg-diagnose-cgroup
    "$BIN/asuid" 1001 "$BIN/moobfs" query "$LAYER/big" kind exists - - | sort > /tmp/dg.k || fail dg-big-outside
    "$BIN/moobfs-index" --domain "$LOWER/dg/big" kind exists - - | cut -f2 | sort > /tmp/dg.o || fail dg-big-oracle
    cmp -s /tmp/dg.k /tmp/dg.o && [ "$(wc -l < /tmp/dg.k)" -eq 6000 ] ||
        fail "dg-big-differs kernel=$(wc -l < /tmp/dg.k) oracle=$(wc -l < /tmp/dg.o)"
    umount "$LAYER" && rmdir "$dg_cg/moob-dg/leaf" "$dg_cg/moob-dg" || fail dg-memcg-cleanup
    echo "DIAG_MEMCG_PASS: ENOMEM of a build in /moob-dg/leaf named the 4 MiB memory.max of /moob-dg; diagnose named the same limit, reached; built outside, equal to the oracle"
fi
rm -rf "$LOWER/dg" && umount "$LOWER" || fail dg-cleanup
[ "$dg_mounted" -eq 0 ] || umount "$dg_cg" || fail dg-cgroup-unmount
fi
if [ -n "${MOOB_ONLY:-}" ] && want builddenial; then
# Compare the same cold 17,000-file QUERY2 with the pre-limit and limited
# modules. The helper accepts only a complete empty answer or E2BIG with
# untouched output, and reports process CPU/read bytes plus device sectors.
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -N 40000 "$DEV_EXT4" || fail bdn-format
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bdn-lower-mount
mkdir -p "$LOWER/bdn/d/s" || fail bdn-directory
"$BIN/query-build-limit" plant "$LOWER/bdn/d/s" 17000 || fail bdn-plant
sync && umount "$LOWER" || fail bdn-lower-unmount-before-cold
echo 3 > /proc/sys/vm/drop_caches || fail bdn-drop-caches
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bdn-lower-remount
mount -t moobfs_layer -o lower="$LOWER/bdn",domain_depth=1 none "$LAYER" || fail bdn-layer-mount
bdn_result=$("$BIN/query-build-denial" "$LAYER/d" 1001) || fail bdn-query
echo "$bdn_result"
case "$bdn_result" in
    *"outcome=full "*) bdn_expected_builds=1 ;;
    *"outcome=denied "*) bdn_expected_builds=0 ;;
    *) fail bdn-outcome ;;
esac
[ "$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')" -eq "$bdn_expected_builds" ] || fail bdn-build-count
umount "$LAYER" && rm -rf "$LOWER/bdn" && umount "$LOWER" || fail bdn-cleanup
bdn_raw_before=$(awk '{print $3}' "/sys/block/${DEV_EXT4##*/}/stat")
dd if="$DEV_EXT4" of=/dev/null bs=4096 skip=10000 count=1 >/dev/null 2>&1 || fail bdn-block-counter-read
bdn_raw_after=$(awk '{print $3}' "/sys/block/${DEV_EXT4##*/}/stat")
[ "$bdn_raw_after" -gt "$bdn_raw_before" ] || fail bdn-block-counter-no-increase
echo "BUILD_DENIAL_DEVICE_CONTROL: raw device read advanced sectors by $((bdn_raw_after - bdn_raw_before))"
echo "BUILD_DENIAL_OBSERVED: 17000 empty files, one cold query, outcome=$bdn_result"
fi
if [ -n "${MOOB_ONLY:-}" ] && want mountscale; then
# S9 (journal 0235): the mount does not scan the lower (ADR-0012; moobl_index_mount() reads
# only whether the lower root answers listxattr). Mount and unmount are timed over a lower of
# about 100, 50,100 and 200,100 files, with the index (default) and with noindex, five times
# each, cold (caches dropped, lower mounted again) and warm. At each scale the first QUERY2 of
# the bulk domain is measured: over index_build_work it is refused with E2BIG and nothing is
# built, while a small domain is answered. Optional: it formats the ext4 disk with 210,000
# inodes of 128 bytes, and the timings are those of a guest that may share its host.
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -I 128 -N 210000 "$DEV_EXT4" || fail ms-format
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail ms-lower-mount
mkdir -p "$LOWER/ms/big/p0" "$LOWER/ms/big/p1" "$LOWER/ms/big/p2" "$LOWER/ms/small" || fail ms-directories
"$BIN/overbudget-race" plant "$LOWER/ms/small" 100 || fail ms-plant-small
sync && umount "$LOWER" || fail ms-lower-unmount
ms_info() { "$BIN/query" "$LAYER" info | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
ms_round() {   # files
    for ms_rep in 1 2 3 4 5; do
        for ms_mode in default noindex; do
            ms_opts=domain_depth=1
            [ "$ms_mode" = noindex ] && ms_opts=domain_depth=1,noindex
            echo 3 > /proc/sys/vm/drop_caches || return 1
            mount -t ext4 "$DEV_EXT4" "$LOWER" || return 1
            for ms_cache in cold warm; do
                ms_r=$("$BIN/mount-scale" mount "$LOWER/ms" "$LAYER" "$ms_opts") || return 1
                echo "MOUNT_SCALE_RESULT files=$1 mode=$ms_mode cache=$ms_cache rep=$ms_rep ${ms_r#MOUNT_SCALE op=mount }"
                ms_r=$("$BIN/mount-scale" umount "$LAYER") || return 1
                echo "MOUNT_SCALE_RESULT files=$1 mode=$ms_mode cache=$ms_cache rep=$ms_rep ${ms_r#MOUNT_SCALE }"
            done
            umount "$LOWER" || return 1
        done
    done
    echo 3 > /proc/sys/vm/drop_caches || return 1
    mount -t ext4 "$DEV_EXT4" "$LOWER" || return 1
    mount -t moobfs_layer -o lower="$LOWER/ms",domain_depth=1 none "$LAYER" || return 1
    ms_r=$("$BIN/query-build-denial" "$LAYER/big" 1001) || return 1
    echo "MOUNT_SCALE_FIRST_QUERY files=$1 ${ms_r#QUERY_BUILD_DENIAL }"
    case "$1:$ms_r" in
        100:*"outcome=full "*) ms_big=1 ;;
        100:*) echo "ms: the empty bulk domain was not answered"; return 1 ;;
        *:*"outcome=denied "*) ms_big=0 ;;
        *) echo "ms: the bulk domain over index_build_work was not refused with E2BIG"; return 1 ;;
    esac
    [ "$(ms_info domain_builds)" -eq "$ms_big" ] || return 1
    ms_r=$("$BIN/query-build-cost" "$LAYER/small" 1001 small) || return 1
    echo "MOUNT_SCALE_SMALL files=$1 ${ms_r#QUERY_BUILD_COST }"
    [ "$(ms_info domain_builds)" -eq $((ms_big + 1)) ] || return 1
    echo "MOUNT_SCALE_INDEX files=$1 used=$(ms_info used) domains_built=$(ms_info domains_built)"
    if [ "$ms_big" -eq 0 ]; then
        # the mount-wide QUERY of an administrator needs the bulk domain too: refused the same way
        "$BIN/query" "$LAYER" kind exists - - > /dev/null 2> /tmp/ms-v1.err && return 1
        grep -q 'Argument list too long' /tmp/ms-v1.err || { cat /tmp/ms-v1.err; return 1; }
    fi
    umount "$LAYER" || return 1
    mount -t moobfs_layer -o lower="$LOWER/ms",domain_depth=1,noindex none "$LAYER" || return 1
    [ "$("$BIN/query" --uid 1001 "$LAYER/small" q2errno kind exists - -)" = "q2 95" ] || return 1
    umount "$LAYER" && umount "$LOWER"
}
ms_round 100 || fail ms-round-100
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail ms-lower-mount-50k
"$BIN/query-build-limit" plant "$LOWER/ms/big/p0" 50000 || fail ms-plant-50k
sync && umount "$LOWER" || fail ms-lower-unmount-50k
ms_round 50100 || fail ms-round-50k
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail ms-lower-mount-200k
"$BIN/query-build-limit" plant "$LOWER/ms/big/p1" 100000 &&
    "$BIN/query-build-limit" plant "$LOWER/ms/big/p2" 50000 || fail ms-plant-200k
df -i "$LOWER" | tail -1
sync && umount "$LOWER" || fail ms-lower-unmount-200k
ms_round 200100 || fail ms-round-200k
echo "MOUNT_SCALE_OBSERVED: mount and unmount over 100, 50100 and 200100 files, with and without noindex; first query of the bulk domain refused with E2BIG above index_build_work"
fi
if [ -n "${MOOB_ONLY:-}" ] && want buildclient; then
# Journal 0068 measured 60,000 client pages in ten similarly sized domains,
# with five or six typed attributes per file. This tests one 6,000-file,
# six-attribute domain against the proposed per-build work cap in a VM.
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -N 20000 "$DEV_EXT4" || fail bcl-format
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bcl-lower-mount
mkdir -p "$LOWER/bcl/d/s" || fail bcl-directory
"$BIN/query-build-limit" plant6 "$LOWER/bcl/d/s" 6000 || fail bcl-plant
sync && umount "$LOWER" || fail bcl-lower-unmount-before-cold
echo 3 > /proc/sys/vm/drop_caches || fail bcl-drop-caches
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bcl-lower-remount
mount -t moobfs_layer -o lower="$LOWER/bcl",domain_depth=1 none "$LAYER" || fail bcl-layer-mount
"$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bcl-query
bcl_info=$("$BIN/query" "$LAYER" info) || fail bcl-info
echo "$bcl_info"
echo "$bcl_info" | grep -q 'domain_builds=1 ' || fail bcl-build-count
echo "$bcl_info" | grep -q 'entries=36000 inodes=6000' || fail bcl-index-counts
umount "$LAYER" && rm -rf "$LOWER/bcl" && umount "$LOWER" || fail bcl-cleanup
echo 'BUILD_CLIENT_SHAPE_PASS: 6000 files with six typed attributes, one cold QUERY2 build'
fi
if [ -n "${MOOB_ONLY:-}" ] && want buildlimit; then
# Issue 118: a too-large build is discarded, while a separate small domain
# demonstrates per-uid and mount-wide admission. This slow step is opt-in.
# The 17,000-file over-limit fixture needs more inodes than the default ext4
# format of the disposable device provides.
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -N 40000 "$DEV_EXT4" || fail bl-format
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bl-lower-mount
mkdir -p "$LOWER/blwork/d/s" "$LOWER/blrate/d/s" || fail bl-mkdir
"$BIN/query-build-limit" plant "$LOWER/blwork/d/s" 17000 || fail bl-plant-work
"$BIN/overbudget-race" plant "$LOWER/blrate/d/s" 1 || fail bl-plant-rate
mount -t moobfs_layer -o lower="$LOWER/blwork",domain_depth=1 none "$LAYER" || fail bl-work-mount
"$BIN/query-build-limit" "$LAYER/d" 1001 work || fail bl-work-errno-or-output
[ "$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')" -eq 0 ] || fail bl-work-left-built-domain
umount "$LAYER" || fail bl-work-unmount
mount -t moobfs_layer -o lower="$LOWER/blrate",domain_depth=1 none "$LAYER" || fail bl-rate-mount
bl_builds() { "$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p'; }
bl_rename() {
    if [ $((bl_i % 2)) -eq 0 ]; then
        mv "$LAYER/d/s" "$LAYER/d/t"
    else
        mv "$LAYER/d/t" "$LAYER/d/s"
    fi
}
bl_i=1
while [ "$bl_i" -le 16 ]; do
    [ "$bl_i" -eq 1 ] || bl_rename || fail bl-uid-rename
    "$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bl-uid-admitted
    bl_i=$((bl_i + 1))
done
[ "$(bl_builds)" -eq 16 ] || fail bl-uid-build-count
bl_rename || fail bl-uid-limit-rename
"$BIN/query-build-limit" "$LAYER/d" 1001 quota || fail bl-uid-quota
"$BIN/query-build-limit" "$LAYER/d" 1002 ok || fail bl-other-uid-admitted
"$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bl-fresh-bypasses-admission
[ "$(bl_builds)" -eq 17 ] || fail bl-other-uid-build-count
umount "$LAYER" || fail bl-rate-unmount
mount -t moobfs_layer -o lower="$LOWER/blrate",domain_depth=1 none "$LAYER" || fail bl-mount-cap-mount
bl_i=1
while [ "$bl_i" -le 64 ]; do
    if [ "$bl_i" -gt 1 ]; then bl_rename || fail bl-mount-rename; fi
    bl_uid=$((1001 + (bl_i - 1) / 16))
    "$BIN/query-build-limit" "$LAYER/d" "$bl_uid" ok || fail bl-mount-admitted
    bl_i=$((bl_i + 1))
done
[ "$(bl_builds)" -eq 64 ] || fail bl-mount-build-count
bl_rename || fail bl-mount-quota-rename
"$BIN/query-build-limit" "$LAYER/d" 1005 quota || fail bl-mount-quota
# CAP_SYS_ADMIN is outside the admission (moobl_index_admin(), ADR-0026): root builds the
# domain the mount-wide limit refused, and a rename leaves it stale again for the recovery
[ "$("$BIN/query" "$LAYER/d" q2errno kind exists - -)" = "q2 0" ] || fail bl-admin-not-exempt
[ "$(bl_builds)" -eq 65 ] || fail bl-admin-build-count
bl_i=$((bl_i + 1))
bl_rename || fail bl-admin-rename
sleep 61
"$BIN/query-build-limit" "$LAYER/d" 1005 ok || fail bl-window-recovery
[ "$(bl_builds)" -eq 66 ] || fail bl-recovery-build-count
umount "$LAYER" && rm -rf "$LOWER/blwork" "$LOWER/blrate" &&
    umount "$LOWER" || fail bl-cleanup
for fs in btrfs xfs; do
    case $fs in btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "bl-lower-mount-$fs"
    mkdir -p "$LOWER/blwork/d/s" || fail "bl-mkdir-$fs"
    "$BIN/query-build-limit" plant "$LOWER/blwork/d/s" 17000 || fail "bl-plant-$fs"
    mount -t moobfs_layer -o lower="$LOWER/blwork",domain_depth=1 none "$LAYER" || fail "bl-work-mount-$fs"
    "$BIN/query-build-limit" "$LAYER/d" 1001 work || fail "bl-work-errno-or-output-$fs"
    [ "$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')" -eq 0 ] || fail "bl-work-left-built-domain-$fs"
    umount "$LAYER" && rm -rf "$LOWER/blwork" && umount "$LOWER" || fail "bl-cleanup-$fs"
done
echo "BUILD_LIMIT_PASS: work denied on ext4, btrfs and XFS without published output; uid and mount admission recover; CAP_SYS_ADMIN outside the admission"
fi
if [ -n "${MOOB_ONLY:-}" ] && want buildwork; then
# ADR-0020: the default still denies the measured attributed domain; an
# explicit bounded mount choice admits it. Invalid choices must not mount.
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -N 40000 "$DEV_EXT4" || fail bw-format
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bw-lower-mount
mkdir -p "$LOWER/bw/d/s" || fail bw-mkdir
"$BIN/query-build-limit" plant6 "$LOWER/bw/d/s" 17000 || fail bw-plant
for bw_value in 0 1023 65537 -1 nope; do
    if mount -t moobfs_layer -o "lower=$LOWER/bw,index_build_work=$bw_value" none "$LAYER" 2>/dev/null; then
        umount "$LAYER" || fail bw-invalid-unmount
        fail "bw-invalid-accepted-$bw_value"
    fi
done
mount -t moobfs_layer -o lower="$LOWER/bw" none "$LAYER" || fail bw-default-mount
grep " $LAYER " /proc/mounts | grep -q 'index_build_work' && fail bw-default-shown
"$BIN/query-build-limit" "$LAYER/d" 1001 work || fail bw-default-denial
umount "$LAYER" || fail bw-default-unmount
mount -t moobfs_layer -o "lower=$LOWER/bw,index_build_work=1024" none "$LAYER" || fail bw-min-mount
"$BIN/query-build-limit" "$LAYER/d" 1001 work || fail bw-min-denial
umount "$LAYER" || fail bw-min-unmount
mount -t moobfs_layer -o "lower=$LOWER/bw,index_build_work=65536" none "$LAYER" || fail bw-max-mount
grep " $LAYER " /proc/mounts | grep -q 'index_build_work=65536' || fail bw-max-not-shown
"$BIN/reconf" "$LAYER" "$LOWER/bw" 1 65536 || fail bw-remount-contract
"$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bw-max-full-answer
[ "$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')" -eq 1 ] || fail bw-max-build-count
umount "$LAYER" && rm -rf "$LOWER/bw" && umount "$LOWER" || fail bw-cleanup
echo 'BUILD_WORK_OPTION_PASS: invalid values refused; default and minimum denied; 65536 completed 17000 attributed files; remount contract preserved'
fi
if [ -n "${MOOB_ONLY:-}" ] && want buildtime; then
# ADR-0031: the ten-second build budget counts the builder's CPU time; a 120 s elapsed
# backstop remains. Test-only knobs make each bound reachable without relying on a
# particular lower device's speed: scan_delay_us sleeps per file (as a slow disk does),
# scan_spin_us busy-waits per file. Sixty files at 200 ms is 12 s; at 2.1 s, 126 s.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bt-lower-mount
mkdir -p "$LOWER/bt/d/s" || fail bt-mkdir
"$BIN/overbudget-race" plant "$LOWER/bt/d/s" 60 || fail bt-plant
bt_info() { "$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p'; }
bt_param=/sys/module/moobfs_layer/parameters
mount -t moobfs_layer -o lower="$LOWER/bt",domain_depth=1 none "$LAYER" || fail bt-mount
echo 200000 > "$bt_param/scan_delay_us" || fail bt-sleep-on
"$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bt-sleep-refused
echo 0 > "$bt_param/scan_delay_us" || fail bt-sleep-off
[ "$(bt_info)" -eq 1 ] || fail bt-sleep-build-count
umount "$LAYER" || fail bt-sleep-unmount
mount -t moobfs_layer -o lower="$LOWER/bt",domain_depth=1 none "$LAYER" || fail bt-cpu-mount
echo 200000 > "$bt_param/scan_spin_us" || fail bt-spin-on
"$BIN/query-build-limit" "$LAYER/d" 1001 timeout || fail bt-cpu-errno-or-output
echo 0 > "$bt_param/scan_spin_us" || fail bt-spin-off
[ "$(bt_info)" -eq 0 ] || fail bt-cpu-partial-build
"$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bt-cpu-recovery
[ "$(bt_info)" -eq 1 ] || fail bt-cpu-build-count
umount "$LAYER" || fail bt-cpu-unmount
mount -t moobfs_layer -o lower="$LOWER/bt",domain_depth=1 none "$LAYER" || fail bt-wall-mount
echo 2100000 > "$bt_param/scan_delay_us" || fail bt-wall-on
"$BIN/query-build-limit" "$LAYER/d" 1001 timeout || fail bt-wall-errno-or-output
echo 0 > "$bt_param/scan_delay_us" || fail bt-wall-off
[ "$(bt_info)" -eq 0 ] || fail bt-wall-partial-build
"$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bt-wall-recovery
umount "$LAYER" && rm -rf "$LOWER/bt" && umount "$LOWER" || fail bt-cleanup
echo "BUILD_TIME_PASS: 12 s asleep built; 12 s on the CPU and 126 s asleep timed out with no results; the next query rebuilt"
fi
if [ -n "${MOOB_ONLY:-}" ] && want buildmoved; then
# Function tracing synchronizes a same-domain directory rename with the
# first scan. Each of the 9,000 names fits alone; scanning them twice must
# exceed the cumulative 32,768-unit allowance. Since ADR-0043 that refusal is
# EAGAIN: the domain fits one walk, the rescan is what it could not pay for.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail bm-lower-mount
mkdir -p "$LOWER/bm/d/s" || fail bm-mkdir
"$BIN/query-build-limit" plant "$LOWER/bm/d/s" 9000 || fail bm-plant
: > "$LOWER/bm/d/visible" || fail bm-visible
"$BIN/moobfs-attr" set "$LOWER/bm/d/visible" kind string note || fail bm-attr
mount -t moobfs_layer -o lower="$LOWER/bm",domain_depth=1 none "$LAYER" || fail bm-mount
[ -e /sys/kernel/tracing/trace ] || mount -t tracefs nodev /sys/kernel/tracing || fail bm-tracefs
echo 100 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail bm-delay-on
"$BIN/query-build-moved" "$LAYER/d"; bm_rc=$?
echo 0 > /sys/module/moobfs_layer/parameters/scan_delay_us || fail bm-delay-off
[ "$bm_rc" -eq 0 ] || fail bm-moved-scan-work-cap
[ "$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')" -eq 0 ] || fail bm-partial-build
"$BIN/query-build-limit" "$LAYER/d" 1001 ok || fail bm-rebuild-after-denial
[ "$("$BIN/query" "$LAYER" info | sed -n 's/.*domain_builds=\([0-9]*\).*/\1/p')" -eq 1 ] || fail bm-rebuild-count
umount "$LAYER" && rm -rf "$LOWER/bm" && umount "$LOWER" || fail bm-cleanup
echo "BUILD_MOVED_PASS: one allowance across original and moved-directory scans"
fi
if [ -n "${MOOB_ONLY:-}" ] && want walkname; then
# V2 of journal 0332, fixed in journal 0335: domain_drop() freed the entries of one index name
# without giving the CPU away, so one name held by every file of a domain delayed a CPU-0
# real-time probe by the whole release (262.5 ms for 300,000 entries, 3.1 ms in the control).
# The entries are written through the layer into a built domain, 5,000 files at a time, each
# batch followed by a query that keeps the domain from the shrinker (index_idle); the write path
# is bounded by index_budget, not by index_build_work. A first drop_caches while the domain is in
# use measures the other shrinkers (the control); a second one after index_idle releases the
# domain through domain_drop(). ext4 with 128-byte inodes on the scratch disk. Only on kernels
# without forced preemption, as the walklatency step; with forced preemption it fails with no
# verdict rather than pass. LIMIT_MS and MIN_MS come from MOOB_WALKLAT (default 50 and 100).
wn_files=300000; wn_idle=30
wn_limit=$(echo "${MOOB_WALKLAT:-12000,8,50,100}" | cut -d, -f3)
wn_min=$(echo "${MOOB_WALKLAT:-12000,8,50,100}" | cut -d, -f4)
wn_info() { "$BIN/query" "$LAYER" info | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
wn_touch() { "$BIN/query" "$LAYER/d" q2 kind exists - - > /dev/null; }
[ -r /sys/kernel/debug/sched/preempt ] || mount -t debugfs none /sys/kernel/debug 2>/dev/null
wn_preempt=$(cat /sys/kernel/debug/sched/preempt 2>/dev/null || echo unknown)
case "$wn_preempt" in
    *'(full)'*|*'(lazy)'*|*'(rt)'*) fail "wn-forced-preemption ($wn_preempt: the probe cannot tell)" ;;
esac
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -I 128 -N $((wn_files + 10000)) "$DEV_SCRATCH" || fail wn-mkfs
mount -t ext4 "$DEV_SCRATCH" "$LOWER" && mkdir -p "$LOWER/wn/d" || fail wn-lower
mount -t moobfs_layer -o "lower=$LOWER/wn,domain_depth=1,index_budget=1073741824,index_idle=$wn_idle" none "$LAYER" ||
    fail wn-mount
wn_touch && [ "$(wn_info domains_built)" -eq 1 ] || fail wn-build
wn_left=$wn_files; wn_k=0
while [ "$wn_left" -gt 0 ]; do
    wn_n=5000; [ "$wn_left" -lt 5000 ] && wn_n=$wn_left
    mkdir "$LAYER/d/c$wn_k" && "$BIN/walklatency" plantname "$LAYER/d/c$wn_k" "$wn_n" one > /dev/null ||
        fail "wn-plant (batch $wn_k; df -i: $(df -i "$LOWER" | tail -1))"
    wn_touch || fail wn-touch
    wn_left=$((wn_left - wn_n)); wn_k=$((wn_k + 1))
done
[ "$(wn_info domains_built)" -eq 1 ] && [ "$(wn_info entries)" -ge "$wn_files" ] ||
    fail "wn-domain-released-while-planting (entries $(wn_info entries))"
sync
wn_touch || fail wn-touch
# the control: the domain was just used, so the moobfs shrinker leaves it
"$BIN/walklatency" probe "$wn_limit" 0 write /proc/sys/vm/drop_caches 2; wn_crc=$?
[ "$wn_crc" -eq 0 ] || fail "wn-control-over-the-limit (rc $wn_crc: no verdict)"
[ "$(wn_info domains_built)" -eq 1 ] || fail wn-control-released-the-domain
sleep $((wn_idle + 2))
[ "$(wn_info domains_built)" -eq 1 ] || fail "wn-released-before-the-probe (memory pressure; MOOB_VM_MEM)"
"$BIN/walklatency" probe "$wn_limit" "$wn_min" write /proc/sys/vm/drop_caches 2; wn_rc=$?
[ "$(wn_info domains_built)" -eq 0 ] || fail wn-shrinker-released-nothing
case $wn_rc in 0) ;; 3) fail "wn-drop-too-short (more files)" ;; *) fail "wn-drop-latency (rc $wn_rc)" ;; esac
umount "$LAYER" && umount "$LOWER" || fail wn-cleanup
echo "WALKNAME_PASS: $wn_files entries of one name; the shrinker's domain release kept a CPU-0 real-time probe under $wn_limit ms (preempt: $wn_preempt)"
fi
if [ -n "${MOOB_ONLY:-}" ] && want walklatency; then
# 0114 item 6 (journals 0120 and 0289): domain_drop() and moobl_index_destroy() walk every name
# and every inode of the index with its lock held for writing, and give the CPU away between
# them with cond_resched(). A SCHED_FIFO probe pinned to CPU 0 measures how late it wakes up
# while the action runs on CPU 0: the shrinker's release of a built domain (drop_caches,
# index_idle=0) and the unmount. Each file's attributes have names no other file uses, so each
# name has one entry. Only on kernels without forced preemption (none or voluntary): with full
# or lazy preemption the probe preempts the walk anyway and cannot tell. Optional: it formats
# the scratch disk, and the limit is a wall-clock time of a guest that may share its host.
# MOOB_WALKLAT=FILES,ATTRS,LIMIT_MS,MIN_MS (default 12000,8,50,100).
wl_cfg=${MOOB_WALKLAT:-12000,8,50,100}
IFS=, read -r wl_files wl_attrs wl_limit wl_min <<EOF_WL
$wl_cfg
EOF_WL
wl_info() { "$BIN/query" "$LAYER" info | tr ' ' '\n' | sed -n "s/^$1=//p" | head -1; }
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 -I 512 -N $((wl_files + 1000)) "$DEV_SCRATCH" || fail wl-mkfs
mount -t ext4 "$DEV_SCRATCH" "$LOWER" && mkdir -p "$LOWER/wl/d" || fail wl-lower
"$BIN/walklatency" plant "$LOWER/wl/d" "$wl_files" "$wl_attrs" || fail wl-plant
wl_build() {
    "$BIN/query" "$LAYER/d" q2 kind exists - - > /dev/null || return 1
    [ "$(wl_info domains_built)" -eq 1 ] || { "$BIN/query" "$LAYER" info; return 1; }
    echo "walklatency: domain built, index used=$(wl_info used)"
}
mount -t moobfs_layer -o lower="$LOWER/wl",domain_depth=1,index_budget=1073741824,index_build_work=65536,index_idle=0 none "$LAYER" || fail wl-mount
wl_build || fail wl-build
sync
# domain_drop(), through the shrinker: drop_caches runs the shrinkers in the writing task
"$BIN/walklatency" probe "$wl_limit" "$wl_min" write /proc/sys/vm/drop_caches 2; wl_rc=$?
[ "$(wl_info domains_built)" -eq 0 ] || fail wl-shrinker-released-nothing
case $wl_rc in 0) ;; 3) fail "wl-drop-too-short (MOOB_WALKLAT: more files)" ;; *) fail "wl-drop-latency (rc $wl_rc)" ;; esac
# moobl_index_destroy(), at unmount (cleanup_mnt() runs in the unmounting task)
wl_build || fail wl-rebuild
"$BIN/walklatency" probe "$wl_limit" "$wl_min" umount "$LAYER"; wl_rc=$?
case $wl_rc in 0) ;; 3) fail "wl-destroy-too-short (MOOB_WALKLAT: more files)" ;; *) fail "wl-destroy-latency (rc $wl_rc)" ;; esac
umount "$LOWER" || fail wl-cleanup
echo "WALKLATENCY_PASS: $wl_files files with $wl_attrs names each; the shrinker's domain release and the unmount kept a CPU-0 real-time probe under $wl_limit ms"
fi
# V1 of journal 0332, fixed in journal 0334: the layer's copy_file_range and remap_file_range
# bring the backing files' flags up to date (moobl_sync_flags) before the lower call
if want setflcopy; then
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "sfc-lower-mount-$fs"
    rm -rf "$LOWER/sfc" && mkdir -p "$LOWER/sfc/lower" "$LOWER/sfc/layer" || fail "sfc-mkdir-$fs"
    mount -t moobfs_layer -o lower="$LOWER/sfc" none "$LAYER" || fail "sfc-mount-$fs"
    "$BIN/setfl-copy" "$LOWER/sfc/lower" > /tmp/sfc-lower.txt; sfl=$?
    "$BIN/setfl-copy" "$LAYER/layer" > /tmp/sfc-layer.txt; sfy=$?
    cat /tmp/sfc-lower.txt /tmp/sfc-layer.txt
    [ "$sfl" -eq 0 ] || fail "sfc-control-$fs (rc $sfl on the lower)"
    [ "$sfy" -eq 0 ] || fail "sfc-layer-$fs (rc $sfy through the layer: EBADF from the backing file's stale O_APPEND)"
    for k in copy_file_range clone; do
        sfa=$(sed -n "s/.* $k=\([0-9-]*\).*/\1/p" /tmp/sfc-lower.txt)
        sfb=$(sed -n "s/.* $k=\([0-9-]*\).*/\1/p" /tmp/sfc-layer.txt)
        [ -n "$sfa" ] && [ "$sfa" = "$sfb" ] || fail "sfc-$k-$fs (lower $sfa, layer $sfb)"
    done
    umount "$LAYER" && rm -rf "$LOWER/sfc" && umount "$LOWER" || fail "sfc-cleanup-$fs"
done
echo "SETFL_COPY_PASS: copy_file_range and FICLONE after F_SETFL cleared O_APPEND answer through the layer as on the lower (ext4, btrfs, XFS)"
fi
# Regression tests of journal 0334 (private branch): in $BIN, as suite-stackcve.sh
# shellcheck source=vm/suite-e5fix.sh
. "$BIN/suite-e5fix.sh"
# E5 pilot (journal 0332): in /suite-e5repro.sh in the initramfs, in vm/ under the KASAN harness
if [ -n "${MOOB_ONLY:-}" ] && want e5repro; then
    # shellcheck source=vm/suite-e5repro.sh
    . "${REPO:+$REPO/vm}/suite-e5repro.sh"
fi
if want xattrread; then
# The test-only knob returns one error after listxattr finds a typed attribute. A failed
# first build must return EIO and the next query must rebuild it. A failed adoption into
# a built domain must invalidate it so that the next query finds the moved file.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail "xr-lower-mount"
mkdir "$LOWER/xattr-read-0150" || fail "xr-root"
mkdir "$LOWER/xattr-read-0150/source" "$LOWER/xattr-read-0150/incoming" \
      "$LOWER/xattr-read-0150/target" "$LOWER/xattr-read-0150/memory" \
      "$LOWER/xattr-read-0150/removed" || fail "xr-domains"
: > "$LOWER/xattr-read-0150/source/file" || fail "xr-file"
: > "$LOWER/xattr-read-0150/incoming/file" || fail "xr-incoming-file"
: > "$LOWER/xattr-read-0150/memory/file" || fail "xr-memory-file"
: > "$LOWER/xattr-read-0150/removed/file" || fail "xr-removed-file"
"$BIN/moobfs-attr" set "$LOWER/xattr-read-0150/source/file" kind string note || fail "xr-attr"
"$BIN/moobfs-attr" set "$LOWER/xattr-read-0150/incoming/file" kind string note || fail "xr-incoming-attr"
"$BIN/moobfs-attr" set "$LOWER/xattr-read-0150/memory/file" kind string note || fail "xr-memory-attr"
"$BIN/moobfs-attr" set "$LOWER/xattr-read-0150/removed/file" kind string note || fail "xr-removed-attr"
mount -t moobfs_layer -o lower="$LOWER/xattr-read-0150",domain_depth=1 none "$LAYER" || fail "xr-layer-mount"
knob=/sys/module/moobfs_layer/parameters/scan_getxattr_errno_once
echo 5 > "$knob" || fail "xr-arm-eio"
got=$("$BIN/query" "$LAYER/source" q2errno kind eq string note) || fail "xr-build-query"
[ "$got" = 'q2 5' ] || { echo "XR_BUILD_EIO: $got"; fail "xr-build-eio"; }
[ "$("$BIN/query" "$LAYER/source" q2 kind eq string note | cut -f2)" = file ] || fail "xr-retry"
echo 12 > "$knob" || fail "xr-arm-enomem"
[ "$("$BIN/query" "$LAYER/memory" q2errno kind eq string note)" = 'q2 12' ] || fail "xr-build-enomem"
[ "$("$BIN/query" "$LAYER/memory" q2 kind eq string note | cut -f2)" = file ] || fail "xr-enomem-retry"
[ "$("$BIN/query" "$LAYER/target" q2errno kind eq string note)" = 'q2 0' ] || fail "xr-target-build"
echo 5 > "$knob" || fail "xr-arm-adopt-eio"
mv "$LAYER/incoming/file" "$LAYER/target/link" || fail "xr-rename"
"$BIN/query" "$LAYER/target" q2 kind eq string note > /tmp/xr-adopt.txt || fail "xr-adopt-query"
[ "$(cut -f2 /tmp/xr-adopt.txt)" = link ] || { cat /tmp/xr-adopt.txt; fail "xr-adopt-rebuild"; }
# ENODATA means that the listed name disappeared before its value was fetched; it is
# permitted to skip that value. The test knob simulates that race without another writer.
echo 61 > "$knob" || fail "xr-arm-enodata"
[ "$("$BIN/query" "$LAYER/removed" q2errno kind eq string note)" = 'q2 0' ] || fail "xr-enodata"
[ "$(cat "$knob")" = 0 ] || fail "xr-disarmed"
umount "$LAYER" && umount "$LOWER" || fail "xr-unmount"
echo "XATTRREAD_PASS: EIO/ENOMEM build errors, retry, adoption rebuild and ENODATA race"
fi
if want domainrecs; then
# Issue #113 (journal 0210): a domain record and a fallback mark used to stay until unmount, so
# creating, querying and removing domain directories in a loop grew the index outside its budget.
# btrfs does not reuse inode numbers (one new record per directory before the fix); ext4 does, so
# there a new directory takes over a removed one's record and must answer with its own files.
# A QUERY2 or a chmod through a descriptor of a removed directory must not record it again.
dr_param=/sys/module/moobfs_layer/parameters/domain_records
[ -r "$dr_param" ] || fail "dr-no-counter (module without the domain_records test counter)"
dr_fallback() { "$BIN/query" "$LAYER" info | sed -n 's/.*fallback_domains=\([0-9]*\).*/\1/p'; }
for dr_fs in btrfs ext4; do
    if [ "$dr_fs" = btrfs ]; then dr_dev=$DEV_BTRFS; else dr_dev=$DEV_EXT4; fi
    mount -t "$dr_fs" "$dr_dev" "$LOWER" || fail "dr-lower-mount-$dr_fs"
    rm -rf "$LOWER/dr" && mkdir -m 755 "$LOWER/dr" || fail "dr-mkdir-$dr_fs"
    mount -t moobfs_layer -o lower="$LOWER/dr",domain_depth=1 none "$LAYER" || fail "dr-mount-$dr_fs"
    dr_base=$(cat "$dr_param")
    i=0
    while [ $i -lt 200 ]; do
        mkdir "$LAYER/d" && : > "$LAYER/d/f" || fail "dr-make-$dr_fs-$i"
        "$BIN/moobfs-attr" set "$LAYER/d/f" kind string "v$i" || fail "dr-attr-$dr_fs-$i"
        [ "$("$BIN/query" "$LAYER/d" q2 kind eq string "v$i" | cut -f2)" = f ] || fail "dr-answer-$dr_fs-$i"
        rm "$LAYER/d/f" && rmdir "$LAYER/d" || fail "dr-remove-$dr_fs-$i"
        i=$((i + 1))
    done
    dr_after=$(cat "$dr_param")
    [ $((dr_after - dr_base)) -le 1 ] || fail "dr-records-$dr_fs: $dr_base before, $dr_after after 200 domains"
    dr_fb0=$(dr_fallback)
    i=0
    while [ $i -lt 50 ]; do
        mkdir "$LAYER/c" && chmod 750 "$LAYER/c" && rmdir "$LAYER/c" || fail "dr-chmod-$dr_fs-$i"
        i=$((i + 1))
    done
    [ "$(dr_fallback)" = "$dr_fb0" ] || fail "dr-fallback-$dr_fs: $dr_fb0 before, $(dr_fallback) after 50 domains"
    mkdir "$LAYER/z" && : > "$LAYER/z/f" && "$BIN/moobfs-attr" set "$LAYER/z/f" kind string z || fail "dr-dead-make-$dr_fs"
    exec 3<"$LAYER/z"
    rm "$LAYER/z/f" && rmdir "$LAYER/z" || fail "dr-dead-remove-$dr_fs"
    dr_mid=$(cat "$dr_param")
    [ "$("$BIN/query" /proc/self/fd/3 q2errno kind eq string z)" = "q2 2" ] || fail "dr-dead-query-$dr_fs (want ENOENT)"
    chmod 700 /proc/self/fd/3 2>/dev/null
    exec 3<&-
    [ "$(cat "$dr_param")" -le "$dr_mid" ] || fail "dr-dead-record-$dr_fs"
    dr_fb1=$(dr_fallback)
    [ "$dr_fb1" = "$dr_fb0" ] || fail "dr-dead-fallback-$dr_fs"
    umount "$LAYER" && rm -rf "$LOWER/dr" && umount "$LOWER" || fail "dr-cleanup-$dr_fs"
    echo "DOMAINRECS_$dr_fs: records $dr_base -> $dr_after after 200 domains; fallback marks $dr_fb0 -> $dr_fb1 after 50 and the removed directory"
done
echo "DOMAINRECS_PASS: removed domain directories leave no record and no fallback mark; a removed directory's descriptor gets ENOENT"
fi
if want domainreuse; then
# GHSA-756j-cgwq-gvwm (journal 0216): domain records and file records are keyed by inode number.
# A tree removed on the lower, behind the layer, and new inodes given the same numbers used to be
# answered from the removed ones' entries, to their new owner. The records now also keep the
# lower inode's i_generation. ext4 and XFS reuse numbers; btrfs does not, so there the step only
# checks that nothing else changes. Three cases: a reused domain directory queried first with
# QUERY2, a reused domain directory queried first with the mount-wide v1 QUERY (the rebuild of
# domain_ensure_all), and a reused file number given a new file in another, built domain.
du_entries() { "$BIN/query" "$LAYER" info | sed -n 's/.* entries=\([0-9]*\).*/\1/p'; }
# du_free <path>: removes a tree on the lower and waits until its inodes are free. The layer's
# dentries hold the lower ones until reclaimed, and one drop_caches=2 left them allocated in a
# fresh guest (likely drop_slab() stopping before the parent of a file was unused); a few rounds
# free them. XFS then frees unlinked inodes in its background inactivation, which statfs pushes.
du_free() {
    rm -rf "$1" && sync || fail "du-remove-$du_fs"
    for k in 1 2 3 4; do echo 2 > /proc/sys/vm/drop_caches; done
    stat -f "$LOWER" > /dev/null && sleep 1
}
# du_dir <prefix> <ino>: new 0700 directories on the lower until one gets ino (the others stay);
# sets du_new, or du_new='' when the filesystem gave it to none of 64
du_dir() {
    du_new='' i=0
    while [ $i -lt 64 ]; do
        mkdir -m 700 "$LOWER/du/$1$i" || fail "du-dir-$du_fs-$1$i"
        if [ "$(stat -c %i "$LOWER/du/$1$i")" = "$2" ]; then du_new=$1$i; return; fi
        i=$((i + 1))
    done
}
# du_alice <dir> <file>: a 0700 domain of uid 1001 with one file, built by a QUERY2 of uid 1001.
# XFS frees a whole inode chunk once all its inodes are free, and gives new inodes a new chunk: a
# file made in the directory, next to it, and moved out keeps the chunk and the numbers free.
du_alice() {
    mkdir -m 700 "$LOWER/du/$1" && chown 1001:1001 "$LOWER/du/$1" || fail "du-alice-$du_fs-$1"
    : > "$LOWER/du/$1/keep" && mv "$LOWER/du/$1/keep" "$LOWER/du/keep-$1" || fail "du-keep-$du_fs-$1"
    : > "$LAYER/$1/$2" && chown 1001:1001 "$LAYER/$1/$2" && chmod 600 "$LAYER/$1/$2" &&
        "$BIN/moobfs-attr" set "$LAYER/$1/$2" kind string decision &&
        "$BIN/moobfs-attr" set "$LAYER/$1/$2" secret string s3cret || fail "du-file-$du_fs-$1"
    [ "$("$BIN/query" --uid 1001 "$LAYER/$1" q2 kind eq string decision | cut -f2)" = "$2" ] ||
        fail "du-build-$du_fs-$1"
}
for du_fs in ext4 xfs btrfs; do
    case $du_fs in ext4) du_dev=$DEV_EXT4 ;; xfs) du_dev=$DEV_XFS ;; btrfs) du_dev=$DEV_BTRFS ;; esac
    mount -t "$du_fs" "$du_dev" "$LOWER" || fail "du-lower-mount-$du_fs"
    rm -rf "$LOWER/du" && mkdir -m 755 "$LOWER/du" || fail "du-mkdir-$du_fs"
    mount -t moobfs_layer -o lower="$LOWER/du",domain_depth=1 none "$LAYER" || fail "du-mount-$du_fs"
    du_note=''
    # 1. a reused domain directory, QUERY2 first
    du_alice alice plan.md
    du_ino=$(stat -c %i "$LOWER/du/alice")
    du_free "$LOWER/du/alice"
    du_dir bob "$du_ino"
    if [ -n "$du_new" ]; then
        chown 1002:1002 "$LOWER/du/$du_new" || fail "du-chown-$du_fs"
        du_got=$("$BIN/query" --uid 1002 "$LAYER/$du_new" q2 kind eq string decision) || fail "du-query-$du_fs"
        [ -z "$du_got" ] || fail "du-stale-$du_fs: $du_new (inode $du_ino) answered $du_got"
        : > "$LAYER/$du_new/own.md" && chown 1002:1002 "$LAYER/$du_new/own.md" &&
            "$BIN/moobfs-attr" set "$LAYER/$du_new/own.md" kind string decision || fail "du-own-$du_fs"
        [ "$("$BIN/query" --uid 1002 "$LAYER/$du_new" q2 kind eq string decision | cut -f2)" = own.md ] ||
            fail "du-own-answer-$du_fs"
        du_note="QUERY2-first: inode $du_ino reused by $du_new; "
    elif [ "$du_fs" != btrfs ]; then
        fail "du-no-reuse-$du_fs (inode $du_ino not reused in 64 directories)"
    fi
    # 2. a reused domain directory, the mount-wide v1 QUERY first: it must build the new domain
    # again by itself, so the removed file's two entries leave the index
    du_alice carol notes.md
    du_ino=$(stat -c %i "$LOWER/du/carol")
    du_e0=$(du_entries)
    du_free "$LOWER/du/carol"
    du_dir dave "$du_ino"
    if [ -n "$du_new" ]; then
        chown 1002:1002 "$LOWER/du/$du_new" || fail "du-v1-chown-$du_fs"
        "$BIN/query" "$LAYER" secret eq string s3cret > /tmp/du-v1.txt || fail "du-v1-$du_fs"
        [ -s /tmp/du-v1.txt ] && fail "du-v1-stale-$du_fs: $(cat /tmp/du-v1.txt)"
        du_e1=$(du_entries)
        [ "$du_e1" -eq $((du_e0 - 2)) ] ||
            fail "du-v1-entries-$du_fs: $du_e0 entries with carol's file, $du_e1 after the v1 QUERY on $du_new"
        [ -z "$("$BIN/query" --uid 1002 "$LAYER/$du_new" q2 secret eq string s3cret)" ] ||
            fail "du-v1-q2-$du_fs"
        du_note="${du_note}v1-first: inode $du_ino reused by $du_new; "
    elif [ "$du_fs" != btrfs ]; then
        fail "du-v1-no-reuse-$du_fs (inode $du_ino not reused in 64 directories)"
    fi
    # 3. a reused file number: erin's file removed on the lower, a new file of uid 1002 in frank's
    # built domain given its number and one attribute through the layer; erin's other value must
    # not move into frank's partition
    mkdir -m 700 "$LOWER/du/frank" && chown 1002:1002 "$LOWER/du/frank" || fail "du-frank-$du_fs"
    [ -z "$("$BIN/query" --uid 1002 "$LAYER/frank" q2 kind eq string mine)" ] || fail "du-frank-build-$du_fs"
    du_alice erin secret.md
    du_fino=$(stat -c %i "$LOWER/du/erin/secret.md")
    du_free "$LOWER/du/erin"
    du_new='' i=0
    while [ $i -lt 64 ]; do
        : > "$LAYER/frank/x$i" || fail "du-x-$du_fs-$i"
        if [ "$(stat -c %i "$LAYER/frank/x$i")" = "$du_fino" ]; then du_new=x$i; break; fi
        i=$((i + 1))
    done
    if [ -n "$du_new" ]; then
        chown 1002:1002 "$LAYER/frank/$du_new" &&
            "$BIN/moobfs-attr" set "$LAYER/frank/$du_new" kind string mine || fail "du-x-attr-$du_fs"
        du_got=$("$BIN/query" --uid 1002 "$LAYER/frank" q2 secret eq string s3cret) || fail "du-x-query-$du_fs"
        [ -z "$du_got" ] || fail "du-file-stale-$du_fs: frank/$du_new (inode $du_fino) answered $du_got"
        [ "$("$BIN/query" --uid 1002 "$LAYER/frank" q2 kind eq string mine | cut -f2)" = "$du_new" ] ||
            fail "du-x-own-$du_fs"
        du_note="${du_note}file: inode $du_fino reused by frank/$du_new"
    else
        du_note="${du_note}file: inode $du_fino not reused in 64 files"
        [ "$du_fs" = ext4 ] && fail "du-file-no-reuse-ext4 (inode $du_fino not reused in 64 files)"
    fi
    umount "$LAYER" && rm -rf "$LOWER/du" && umount "$LOWER" || fail "du-cleanup-$du_fs"
    echo "DOMAINREUSE_$du_fs: $du_note"
done
echo "DOMAINREUSE_PASS: reused domain directory and file inode numbers are not answered from the removed ones' index"
fi
if want minacl; then
# Journal 0222: an access ACL is extended when it may decide otherwise than the mode bits: a
# named or mask entry, or three entries that differ from the bits (posix_acl_equiv_mode() and
# the bits). ext4 never keeps a minimal ACL written through the VFS (posix_acl_update_mode()
# drops it), so debugfs plants two on the unmounted filesystem: "same" (u=rw,g=r,o=r on 0644)
# and "other0" (u=rw,g=r,o=- on 0644: for uid 1001 the ACL refuses what the bits grant).
# "named" has a named-user entry, "plain" no ACL. The kernel must answer plain and same to uid
# 1001 and nothing it cannot read; moobfs-index --domain, moobfs-check and the Python scan
# must give the same partition.
ma_acl() {   # perm of the owner, group and other entries: version 2, then {tag, perm, id}
    # The arguments are single octal digits that complete the escapes \00N of the format.
    # shellcheck disable=SC2059
    printf "\002\000\000\000\001\000\00$1\000\377\377\377\377\004\000\00$2\000\377\377\377\377\040\000\00$3\000\377\377\377\377"
}
"$TOOLS/mke2fs" -q -F -t ext4 -b 4096 "$DEV_SCRATCH" || fail ma-mkfs
mount -t ext4 "$DEV_SCRATCH" "$LOWER" || fail ma-lower-mount
mkdir "$LOWER/d" && chmod 755 "$LOWER/d" || fail ma-mkdir
for f in plain same other0 named; do
    echo "$f" > "$LOWER/d/$f" && chmod 644 "$LOWER/d/$f" || fail "ma-file-$f"
    "$BIN/moobfs-attr" set "$LOWER/d/$f" kind string note > /dev/null || fail "ma-attr-$f"
done
"$TOOLS/setfacl" -m u:1002:r "$LOWER/d/named" || fail ma-setfacl
mkdir -m 755 "$LOWER/x" && echo bad > "$LOWER/x/bad" && chmod 644 "$LOWER/x/bad" || fail ma-bad-file
"$BIN/moobfs-attr" set "$LOWER/x/bad" kind string note > /dev/null || fail ma-bad-attr
umount "$LOWER" || fail ma-lower-umount
ma_acl 6 4 4 > /tmp/ma-same.acl && ma_acl 6 4 0 > /tmp/ma-other0.acl || fail ma-acl-files
for f in same other0; do
    "$TOOLS/debugfs" -w -R "ea_set -f /tmp/ma-$f.acl /d/$f system.posix_acl_access" "$DEV_SCRATCH" 2> /dev/null || fail "ma-plant-$f"
    "$TOOLS/debugfs" -R "ea_list /d/$f" "$DEV_SCRATCH" 2> /dev/null | grep -q 'system.posix_acl_access (16)' || fail "ma-planted-$f"
done
mount -t ext4 "$DEV_SCRATCH" "$LOWER" || fail ma-lower-remount
[ "$(stat -c %a "$LOWER/d/same") $(stat -c %a "$LOWER/d/other0")" = "644 644" ] || fail ma-modes
[ "$("$BIN/query" --uid 1001 "$LOWER/d" open same)" = "open same: ok" ] || fail ma-same-unreadable
"$BIN/query" --uid 1001 "$LOWER/d" open other0 | grep -q 'Permission denied' || fail "ma-other0-readable (the planted ACL is not in force)"
mount -t moobfs_layer -o lower="$LOWER",domain_depth=1 none "$LAYER" || fail ma-mount
"$BIN/query" --uid 1001 "$LAYER/d" q2 kind eq string note > /tmp/ma-k.txt || fail ma-query
cat /tmp/ma-k.txt
"$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "ma-fallback (the partition was not what answered)"
"$BIN/moobfs-index" --uid 1001 "$LOWER/d" kind eq string note > /tmp/ma-r.txt || fail ma-readable
while read -r _ p; do
    grep -q "	$p$" /tmp/ma-r.txt || fail "ma-leak: $p answered to uid 1001, which cannot read it"
done < /tmp/ma-k.txt
[ "$(cut -f2 /tmp/ma-k.txt | sort | tr '\n' ' ')" = "plain same " ] || fail "ma-kernel-partition"
"$BIN/moobfs-index" --domain "$LOWER/d" kind eq string note > /tmp/ma-o.txt || fail ma-oracle
cmp -s /tmp/ma-k.txt /tmp/ma-o.txt || { echo "kernel:"; cat /tmp/ma-k.txt; echo "moobfs-index:"; cat /tmp/ma-o.txt; fail ma-oracle-mismatch; }
"$BIN/moobfs-check" --domain-depth 1 "$LOWER" > /tmp/ma.json || { cat /tmp/ma.json; fail ma-check-status; }
for f in other0 named; do
    grep -q "\"path\": \"d/$f\", \"reason\": \"has an extended access ACL\"" /tmp/ma.json || { cat /tmp/ma.json; fail "ma-check-$f"; }
done
grep -q '"path": "d/same"\|"path": "d/plain"' /tmp/ma.json && { cat /tmp/ma.json; fail ma-check-listed-a-queryable-file; }
ma_py=not-run
if command -v python3 > /dev/null 2>&1; then
    python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from moobfs import scan
print(" ".join(sorted(p for p, _, _ in scan.candidates(sys.argv[2]))))' "${REPO:-.}/python/src" "$LOWER/d" > /tmp/ma-py.txt || fail ma-python
    [ "$(cat /tmp/ma-py.txt)" = "plain same" ] || { cat /tmp/ma-py.txt; fail ma-python-mismatch; }
    ma_py=equal
fi
# S14 (journal 0242, mutant M11): an access ACL the lower cannot read counts as restrictive in
# the write paths too. debugfs writes x/bad's ACL raw, in ext4's on-disk format with a wrong
# version (ext4_acl_from_disk() refuses it with EINVAL), so every read of it fails. x/bad
# (0644, with an attribute) is renamed into the built domain d by the layer; the rename's
# placement must keep it out of 1001's answer, which stays "plain same".
umount "$LAYER" && umount "$LOWER" || fail ma-bad-umount
printf '\002\000\000\000\001\000\006\000\004\000\004\000\040\000\004\000' > /tmp/ma-bad.acl || fail ma-bad-acl
"$TOOLS/debugfs" -w -R "ea_set -r -f /tmp/ma-bad.acl /x/bad system.posix_acl_access" "$DEV_SCRATCH" 2> /dev/null || fail ma-bad-plant
mount -t ext4 "$DEV_SCRATCH" "$LOWER" || fail ma-bad-lower-mount
"$BIN/query" --uid 1001 "$LOWER/x" open bad | grep -q 'Invalid argument' || fail "ma-bad-precondition (the planted ACL reads)"
mount -t moobfs_layer -o lower="$LOWER",domain_depth=1 none "$LAYER" || fail ma-bad-mount
"$BIN/query" --uid 1001 "$LAYER/d" q2 kind eq string note > /dev/null || fail ma-bad-build
mv "$LAYER/x/bad" "$LAYER/d/bad" || fail ma-bad-rename
"$BIN/query" --uid 1001 "$LAYER/d" q2 kind eq string note > /tmp/ma-k.txt || fail ma-bad-query
[ "$(cut -f2 /tmp/ma-k.txt | sort | tr '\n' ' ')" = "plain same " ] || { cat /tmp/ma-k.txt; fail "ma-unreadable-acl-answered"; }
umount "$LAYER" && umount "$LOWER" || fail ma-cleanup
echo "MINACL_PASS: kernel answered plain and same, left out other0 (minimal ACL other than the mode) and named; moobfs-index and moobfs-check equal; python scan: $ma_py"
fi
if want ixlock; then
# Issue #117 (journals 0223 and 0295, ADR-0038): instantiating or evicting a layer inode took
# the index lock for writing, first for every inode, then (0223) only for inodes with a record.
# A build holds that lock for 2.5 s per file (scan_hold_us, 3 files per domain), and each
# measurement starts 1 s into a build, so a path that takes the lock waits at least the 1.5 s
# left of the first hold (a few evictions in a row may then get the lock between two holds).
# Domain plain has 8 files without attributes, so without records; domain rec has 8 files with
# one, and is built first, so its files have records. tests/ixlock.c instantiates the files of
# plain during the build of s1 and evicts them with drop_caches during the build of s2, then
# does the same with the files of rec during the builds of s3 and s4. None may wait for the
# build, and each build must still be running when its measurement ends, or nothing was
# measured under the lock.
il_hold=/sys/module/moobfs_layer/parameters/scan_hold_us
[ -w "$il_hold" ] || fail "il-no-param (module without the scan_hold_us test parameter)"
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail il-lower-mount
rm -rf "$LOWER/il" && mkdir -p "$LOWER/il/s1" "$LOWER/il/s2" "$LOWER/il/s3" "$LOWER/il/s4" "$LOWER/il/plain" "$LOWER/il/rec" || fail il-mkdir
for d in s1 s2 s3 s4; do "$BIN/overbudget-race" plant "$LOWER/il/$d" 3 || fail "il-plant-$d"; done
"$BIN/overbudget-race" plant "$LOWER/il/rec" 8 || fail il-plant-rec
i=0
while [ $i -lt 8 ]; do : > "$LOWER/il/plain/f0000$i" || fail "il-plain-$i"; i=$((i + 1)); done
mount -t moobfs_layer -o lower="$LOWER/il",domain_depth=1 none "$LAYER" || fail il-mount
"$BIN/query" "$LAYER/rec" q2 kind exists - - | cut -f2 | sort > /tmp/il-rec.txt || fail il-rec-build
[ "$(wc -l < /tmp/il-rec.txt)" -eq 8 ] || { cat /tmp/il-rec.txt; fail "il-rec-records (domain rec did not index its 8 files)"; }
echo 2 > /proc/sys/vm/drop_caches || fail il-rec-evict
echo 2500000 > "$il_hold" || fail il-hold-on
# il_under <domain> <ixlock arguments>: runs ixlock while the build of <domain> holds the lock
il_under() {
    il_d=$1; shift
    "$BIN/query" "$LAYER/$il_d" q2 kind eq string x > /tmp/il-q.txt 2>&1 &
    il_q=$!
    sleep 1
    run_logged /tmp/il.txt "$BIN/ixlock" "$@" || { echo 0 > "$il_hold"; wait $il_q; fail "il-helper-$il_d"; }
    kill -0 $il_q 2>/dev/null; il_alive=$?
    wait $il_q || { cat /tmp/il-q.txt; echo 0 > "$il_hold"; fail "il-build-query-$il_d"; }
}
il_under s1 stat "$LAYER/plain" 8
il_stat=$(sed -n 's/.*stat_ms=\([0-9]*\).*/\1/p' /tmp/il.txt); il_alive1=$il_alive
il_under s2 drop
il_drop=$(sed -n 's/.*drop_ms=\([0-9]*\).*/\1/p' /tmp/il.txt); il_alive2=$il_alive
il_under s3 stat "$LAYER/rec" 8
il_rstat=$(sed -n 's/.*stat_ms=\([0-9]*\).*/\1/p' /tmp/il.txt); il_alive3=$il_alive
il_under s4 drop
il_rdrop=$(sed -n 's/.*drop_ms=\([0-9]*\).*/\1/p' /tmp/il.txt); il_alive4=$il_alive
echo 0 > "$il_hold" || fail il-hold-off
[ -n "$il_stat" ] && [ -n "$il_drop" ] && [ -n "$il_rstat" ] && [ -n "$il_rdrop" ] || fail il-parse
[ "$il_stat" -lt 1000 ] || fail "il-instantiate-waited ($il_stat ms for 8 files without a record)"
[ "$il_drop" -lt 1000 ] || fail "il-evict-waited ($il_drop ms to evict them)"
[ "$il_rstat" -lt 1000 ] || fail "il-instantiate-record-waited ($il_rstat ms for 8 files with a record)"
[ "$il_rdrop" -lt 1000 ] || fail "il-evict-record-waited ($il_rdrop ms to evict them)"
[ $il_alive1 -eq 0 ] && [ $il_alive2 -eq 0 ] && [ $il_alive3 -eq 0 ] && [ $il_alive4 -eq 0 ] || fail "il-window (a build ended before its measurement did)"
"$BIN/query" "$LAYER" info | grep -q 'domain_builds=5' || fail il-build-count
# the records survived the evictions: the kernel still answers for every file of rec
"$BIN/query" "$LAYER/rec" q2 kind exists - - | cut -f2 | sort > /tmp/il-rec2.txt || fail il-rec-query
cmp -s /tmp/il-rec.txt /tmp/il-rec2.txt || { cat /tmp/il-rec.txt /tmp/il-rec2.txt; fail il-rec-answer-changed; }
umount "$LAYER" && rm -rf "$LOWER/il" && umount "$LOWER" || fail il-cleanup
echo "IXLOCK_PASS: while builds held the index lock, 8 inodes without a record instantiated in $il_stat ms and evicted (drop_caches) in $il_drop ms, 8 with a record in $il_rstat ms and $il_rdrop ms"
fi
if want dcname; then
# Journal 0295 (ADR-0038): a query names a result from the dentry cache when the layer has the
# file's inode in memory, else by the name the build recorded. The inode is found by number in
# the inode cache since ADR-0038; before, through a pointer in the record. Of a file with two
# hard links, the build records the name it read last. A linked file is left out of a domain
# (target_ok()), so the mount has no domains and the mount-wide QUERY answers. With the layer's
# caches dropped and only the other name looked up through the layer, the answer must give that
# other name; a lookup that never finds the inode gives the recorded one.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail dn-lower-mount
rm -rf "$LOWER/dn" && mkdir -p "$LOWER/dn/d" || fail dn-mkdir
echo dn > "$LOWER/dn/d/one" && ln "$LOWER/dn/d/one" "$LOWER/dn/d/two" || fail dn-link
"$BIN/moobfs-attr" set "$LOWER/dn/d/one" kind string note > /dev/null || fail dn-attr
mount -t moobfs_layer -o lower="$LOWER/dn",domain_depth=0 none "$LAYER" || fail dn-mount
"$BIN/query" "$LAYER" kind eq string note | cut -f2 > /tmp/dn-1.txt || fail dn-query-1
dn_rec=$(cat /tmp/dn-1.txt)
case $dn_rec in d/one) dn_other=d/two ;; d/two) dn_other=d/one ;; *) cat /tmp/dn-1.txt; fail "dn-first-answer (not one name of the file)" ;; esac
echo 2 > /proc/sys/vm/drop_caches || fail dn-drop
stat "$LAYER/$dn_other" > /dev/null || fail dn-stat
"$BIN/query" "$LAYER" kind eq string note | cut -f2 > /tmp/dn-2.txt || fail dn-query-2
[ "$(cat /tmp/dn-2.txt)" = "$dn_other" ] || { cat /tmp/dn-2.txt; fail "dn-not-from-dentry-cache (recorded $dn_rec, in memory $dn_other)"; }
umount "$LAYER" && rm -rf "$LOWER/dn" && umount "$LOWER" || fail dn-cleanup
echo "DCNAME_PASS: recorded name $dn_rec; with only $dn_other in the dentry cache, the answer named $dn_other"
fi
if [ -n "${MOOB_ONLY:-}" ] && want mounthide; then
# Opt-in, and it fails on this code: R1 is a recorded exception (maintainer, 2026-11-19, journal
# 0312), next to ADR-0011 non-promise 3. It is kept to show the limit and to test a later fix.
# Stage-3 review #1, R1 (journal 0312): a homogeneous QUERY2 answer named a file under a
# directory that the caller's mount namespace hides (a tmpfs mounted over it, as a container or
# systemd's InaccessiblePaths= does); the per-result check leaves it out, since it does not
# cross a mount. Both answers must leave it out. Without the hiding mount, it is answered.
mh_bin=/tmp/mh-bin
rm -rf "$mh_bin" && mkdir -m 755 "$mh_bin" && cp "$BIN/moobfs" "$mh_bin/" || fail mh-bin
for mh_fs in ext4 btrfs xfs; do
    case $mh_fs in ext4) mh_dev=$DEV_EXT4 ;; btrfs) mh_dev=$DEV_BTRFS ;; xfs) mh_dev=$DEV_XFS ;; esac
    mount -t "$mh_fs" "$mh_dev" "$LOWER" || fail "mh-lower-mount-$mh_fs"
    rm -rf "$LOWER/mh" && mkdir -p "$LOWER/mh/dom/s" "$LOWER/mh/dom/v" && chmod -R 755 "$LOWER/mh" || fail "mh-mkdir-$mh_fs"
    for f in s/hidden v/shown; do
        echo "$f" > "$LOWER/mh/dom/$f" && chmod 644 "$LOWER/mh/dom/$f" &&
            "$BIN/moobfs-attr" set "$LOWER/mh/dom/$f" kind string note > /dev/null || fail "mh-file-$f-$mh_fs"
    done
    mount -t moobfs_layer -o lower="$LOWER/mh",domain_depth=1 none "$LAYER" || fail "mh-mount-$mh_fs"
    "$BIN/asuid" 1001 "$mh_bin/moobfs" query "$LAYER/dom" kind eq string note > /tmp/mh-o.txt 2>&1 || { cat /tmp/mh-o.txt; fail "mh-query-free-$mh_fs"; }
    grep -q 's/hidden' /tmp/mh-o.txt && grep -q 'v/shown' /tmp/mh-o.txt || { cat /tmp/mh-o.txt; fail "mh-free-answer-$mh_fs"; }
    unshare -m --propagation private sh -c "mount -t tmpfs none '$LAYER/dom/s' && '$BIN/asuid' 1001 '$mh_bin/moobfs' query '$LAYER/dom' kind eq string note" > /tmp/mh-k.txt 2>&1 || { cat /tmp/mh-k.txt; fail "mh-query-hidden-$mh_fs"; }
    grep -q 'v/shown' /tmp/mh-k.txt || { cat /tmp/mh-k.txt; fail "mh-hidden-answer-$mh_fs"; }
    ! grep -q 's/hidden' /tmp/mh-k.txt || { cat /tmp/mh-k.txt; fail "mh-answer-named-a-file-under-a-hiding-mount-$mh_fs"; }
    umount "$LAYER" && rm -rf "$LOWER/mh" && umount "$LOWER" || fail "mh-cleanup-$mh_fs"
done
echo "MOUNTHIDE_PASS: a file under a directory the caller's mount namespace hides is not answered on ext4, btrfs and XFS"
fi
if want behindchange; then
# H3 of the security property (ROADMAP E12, journal 0348; ADR-0011 non-promise 2; spec §4.6 and
# §9): a change made on the lower directly, not through the layer, reaches a built domain's
# index only when the domain is next built. This pins that behavior so that a change to it is
# noticed. After a chmod 600 of a and a new value of b made behind the layer, uid 1001's QUERY2
# still names a (which it cannot open) and QUERY3 still gives b's old value, while getxattr and
# the user-space oracle (moobfs-index --domain) do not. moobfs-check reads the lower, not the
# index: it exits 0, and only its left_out list names a. A remount builds the domain again;
# after a chmod 644 of a behind the layer, the answer leaves a out until a directory rename made
# through the layer in the domain builds it again.
bc_bin=/tmp/bc-bin
rm -rf "$bc_bin" && mkdir -m 755 "$bc_bin" && cp "$BIN/moobfs" "$bc_bin/" || fail bc-bin
bcq() { "$BIN/asuid" 1001 "$bc_bin/moobfs" query "$@"; }
bc_names() { bcq "$LAYER/dom" kind eq string note > /tmp/bc-q.txt 2>&1 || { cat /tmp/bc-q.txt; return 1; }; sort /tmp/bc-q.txt | tr '\n' ' '; }
bc_oracle() {   # the kernel's answer with inode numbers against the oracle's
    bcq --ino "$LAYER/dom" kind eq string note > /tmp/bc-k.txt || return 1
    "$BIN/moobfs-index" --domain "$LOWER/bc/dom" kind eq string note > /tmp/bc-r.txt || return 1
    cmp -s /tmp/bc-k.txt /tmp/bc-r.txt
}
for bc_fs in ext4 btrfs xfs; do
    case $bc_fs in ext4) bc_dev=$DEV_EXT4 ;; btrfs) bc_dev=$DEV_BTRFS ;; xfs) bc_dev=$DEV_XFS ;; esac
    mount -t "$bc_fs" "$bc_dev" "$LOWER" || fail "bc-lower-mount-$bc_fs"
    rm -rf "$LOWER/bc" && mkdir -p "$LOWER/bc/dom/d1" && chmod -R 755 "$LOWER/bc" || fail "bc-mkdir-$bc_fs"
    for f in a b; do
        echo "$f" > "$LOWER/bc/dom/$f" && chmod 644 "$LOWER/bc/dom/$f" &&
            "$BIN/moobfs-attr" set "$LOWER/bc/dom/$f" kind string note > /dev/null &&
            "$BIN/moobfs-attr" set "$LOWER/bc/dom/$f" title string old > /dev/null || fail "bc-file-$f-$bc_fs"
    done
    mount -t moobfs_layer -o lower="$LOWER/bc",domain_depth=1 none "$LAYER" || fail "bc-mount-$bc_fs"
    [ "$(bc_names)" = "a b " ] || fail "bc-first-answer-$bc_fs"
    bc_oracle || { cat /tmp/bc-k.txt /tmp/bc-r.txt; fail "bc-first-oracle-$bc_fs"; }
    # behind the layer: a made private, b given a new value
    chmod 600 "$LOWER/bc/dom/a" && "$BIN/moobfs-attr" set "$LOWER/bc/dom/b" title string new > /dev/null || fail "bc-behind-$bc_fs"
    [ "$(bc_names)" = "a b " ] || fail "bc-stale-name-gone-$bc_fs (a chmod behind the layer reached the built index: revise H3)"
    bcq --values title "$LAYER/dom" kind eq string note > /tmp/bc-v.txt || fail "bc-values-$bc_fs"
    grep -qx "b$(printf '\t')old" /tmp/bc-v.txt || { cat /tmp/bc-v.txt; fail "bc-stale-value-gone-$bc_fs (a value set behind the layer reached the built index: revise H3)"; }
    bcq "$LAYER/dom" title eq string old > /tmp/bc-t.txt && grep -qx b /tmp/bc-t.txt || { cat /tmp/bc-t.txt; fail "bc-stale-term-$bc_fs"; }
    bcq "$LAYER/dom" title eq string new > /tmp/bc-t.txt && [ ! -s /tmp/bc-t.txt ] || { cat /tmp/bc-t.txt; fail "bc-new-term-answered-$bc_fs"; }
    [ "$("$BIN/moobfs-attr" get "$LAYER/dom/b" title | cut -f3)" = new ] || fail "bc-getxattr-$bc_fs"
    "$BIN/asuid" 1001 /bin/cat "$LAYER/dom/a" > /dev/null 2>&1 && fail "bc-private-file-opened-by-uid-1001-$bc_fs"
    ! bc_oracle && [ "$(wc -l < /tmp/bc-k.txt)" -eq 2 ] && [ "$(cut -f2 /tmp/bc-r.txt)" = b ] || { cat /tmp/bc-k.txt /tmp/bc-r.txt; fail "bc-oracle-stale-$bc_fs"; }
    "$BIN/moobfs-check" --domain-depth 1 "$LOWER/bc" > /tmp/bc-c.json || { cat /tmp/bc-c.json; fail "bc-check-status-$bc_fs"; }
    grep -q '"problem_count": 0' /tmp/bc-c.json && grep -q '"left_out_count": 1' /tmp/bc-c.json &&
        grep -q '"path": "dom/a", "reason": "more private than the domain directory"' /tmp/bc-c.json || { cat /tmp/bc-c.json; fail "bc-check-$bc_fs"; }
    # a remount builds the domain again
    umount "$LAYER" && mount -t moobfs_layer -o lower="$LOWER/bc",domain_depth=1 none "$LAYER" || fail "bc-remount-$bc_fs"
    [ "$(bc_names)" = "b " ] || fail "bc-remount-answer-$bc_fs"
    bc_oracle || { cat /tmp/bc-k.txt /tmp/bc-r.txt; fail "bc-remount-oracle-$bc_fs"; }
    bcq --values title "$LAYER/dom" kind eq string note > /tmp/bc-v.txt && grep -qx "b$(printf '\t')new" /tmp/bc-v.txt || { cat /tmp/bc-v.txt; fail "bc-remount-value-$bc_fs"; }
    # behind the layer again: a made public is left out until a directory rename in the domain
    chmod 644 "$LOWER/bc/dom/a" || fail "bc-behind-2-$bc_fs"
    [ "$(bc_names)" = "b " ] || fail "bc-stale-absence-gone-$bc_fs (a chmod behind the layer reached the built index: revise H3)"
    mv "$LAYER/dom/d1" "$LAYER/dom/d2" || fail "bc-rename-$bc_fs"
    [ "$(bc_names)" = "a b " ] || fail "bc-rename-answer-$bc_fs (a directory rename no longer builds the domain again)"
    bc_oracle || { cat /tmp/bc-k.txt /tmp/bc-r.txt; fail "bc-rename-oracle-$bc_fs"; }
    umount "$LAYER" && rm -rf "$LOWER/bc" && umount "$LOWER" || fail "bc-cleanup-$bc_fs"
done
rm -rf "$bc_bin"
echo "BEHINDCHANGE_PASS: on ext4, btrfs and XFS a chmod 600 and a value set behind the layer stayed in a built domain's QUERY2 and QUERY3 answers (the file not openable by uid 1001; moobfs-check: only left_out) until a remount; a chmod 644 behind it stayed out until a directory rename in the domain"
fi
if want paramperm; then
# Stage-3 review #1, R3 (journal 0312): no module parameter that counts every user's activity
# may be readable by other users; domain_records (a test counter, journal 0210) is root-only.
pp_dir=/sys/module/moobfs_layer/parameters
for pp in domain_records selfcheck_counts; do
    [ -e "$pp_dir/$pp" ] || fail "pp-missing-$pp"
    pp_mode=$(stat -c %a "$pp_dir/$pp")
    [ "$pp_mode" = 400 ] || fail "pp-$pp-readable-by-others (mode $pp_mode)"
    "$BIN/asuid" 1001 /bin/cat "$pp_dir/$pp" > /dev/null 2>&1 && fail "pp-$pp-read-by-uid-1001"
done
echo "PARAMPERM_PASS: the cross-user counters of the module are root-only"
fi
if want renamewin; then
# Stage-3 review #1, R7 (journal 0312): between a file rename's index hook and the VFS's move of
# the dentries, the file is in its new domain's partition while its dentry still has the old
# name. A homogeneous answer from the new domain must not give the old path (here priv/x, a
# directory of another domain that uid 1001 cannot traverse). rename_end_delay_us holds a
# rename in that window while uid 1001 queries the new domain.
rw_bin=/tmp/rw-bin
rw_param=/sys/module/moobfs_layer/parameters/rename_end_delay_us
[ -w "$rw_param" ] || fail "rw-no-param (module without rename_end_delay_us)"
rm -rf "$rw_bin" && mkdir -m 755 "$rw_bin" && cp "$BIN/moobfs" "$rw_bin/" || fail rw-bin
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail rw-lower-mount
rm -rf "$LOWER/rw" && mkdir -p "$LOWER/rw/a/priv" "$LOWER/rw/e" && chmod -R 755 "$LOWER/rw" && chmod 700 "$LOWER/rw/a/priv" || fail rw-mkdir
for f in a/priv/x e/y; do
    echo "$f" > "$LOWER/rw/$f" && chmod 644 "$LOWER/rw/$f" &&
        "$BIN/moobfs-attr" set "$LOWER/rw/$f" kind string note > /dev/null || fail "rw-file-$f"
done
mount -t moobfs_layer -o lower="$LOWER/rw",domain_depth=1 none "$LAYER" || fail rw-mount
"$BIN/asuid" 1001 "$rw_bin/moobfs" query "$LAYER/e" kind eq string note > /tmp/rw-o.txt 2>&1 || { cat /tmp/rw-o.txt; fail rw-query-before; }
ls -l "$LAYER/a/priv/x" > /dev/null || fail rw-cache-x
echo 1500000 > "$rw_param" || fail rw-param-set
mv "$LAYER/a/priv/x" "$LAYER/e/x" & rw_pid=$!
sleep 0.5
"$BIN/asuid" 1001 "$rw_bin/moobfs" query "$LAYER/e" kind eq string note > /tmp/rw-k.txt 2>&1; rw_rc=$?
wait $rw_pid; rw_mv=$?
echo 0 > "$rw_param"
[ $rw_mv -eq 0 ] || fail rw-mv
[ $rw_rc -eq 0 ] || { cat /tmp/rw-k.txt; fail rw-query-window; }
! grep -q 'priv' /tmp/rw-k.txt || { cat /tmp/rw-k.txt; fail "rw-window-answer-named-a-directory-of-another-domain"; }
grep -q '^y$' /tmp/rw-k.txt || { cat /tmp/rw-k.txt; fail rw-window-answer; }
"$BIN/asuid" 1001 "$rw_bin/moobfs" query "$LAYER/e" kind eq string note > /tmp/rw-a.txt 2>&1 || fail rw-query-after
grep -q '^x$' /tmp/rw-a.txt || { cat /tmp/rw-a.txt; fail rw-after-answer; }
umount "$LAYER" && rm -rf "$LOWER/rw" && umount "$LOWER" || fail rw-cleanup
echo "RENAMEWIN_PASS: inside the rename window the new domain's answer gives no name from the old domain"
fi
if want stalebit; then
# Stage-3 review #1 R4 and review #2 C3 (journal 0312): with domains on, MOOB_FLAG_PATHS_STALE
# (0x4) told every user that some directory had been renamed, also inside a domain the user
# cannot traverse. It is now given to administrators only, like the counters (ADR-0011, F1);
# with domain_depth=0 (a single-user mount) it is unchanged.
sb_bin=/tmp/sb-bin
rm -rf "$sb_bin" && mkdir -m 755 "$sb_bin" && cp "$BIN/query" "$sb_bin/" || fail sb-bin
sb_flags() { "$@" "$LAYER" info | sed -n 's/.* flags=\(0x[0-9a-f]*\|0\) .*/\1/p'; }
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail sb-lower-mount
rm -rf "$LOWER/sb" && mkdir -p "$LOWER/sb/pub" "$LOWER/sb/priv/d" && chmod -R 755 "$LOWER/sb" && chmod 700 "$LOWER/sb/priv" || fail sb-mkdir
mount -t moobfs_layer -o lower="$LOWER/sb",domain_depth=1 none "$LAYER" || fail sb-mount
[ $(( $(sb_flags "$BIN/asuid" 1001 "$sb_bin/query") & 4 )) -eq 0 ] || fail sb-stale-before
mv "$LAYER/priv/d" "$LAYER/priv/e" || fail sb-rename
sb_root=$(sb_flags "$sb_bin/query"); sb_user=$(sb_flags "$BIN/asuid" 1001 "$sb_bin/query")
[ -n "$sb_root" ] && [ -n "$sb_user" ] || fail "sb-no-flags (root '$sb_root', user '$sb_user')"
[ $(( sb_root & 4 )) -ne 0 ] || fail "sb-root-lost-the-flag ($sb_root)"
[ $(( sb_user & 4 )) -eq 0 ] || fail "sb-flag-told-uid-1001-of-a-rename-in-a-private-domain ($sb_user)"
umount "$LAYER" || fail sb-umount
mount -t moobfs_layer -o lower="$LOWER/sb",domain_depth=0 none "$LAYER" || fail sb-mount-0
mv "$LAYER/priv/e" "$LAYER/priv/d" || fail sb-rename-0
sb_user=$(sb_flags "$BIN/asuid" 1001 "$sb_bin/query")
[ $(( sb_user & 4 )) -ne 0 ] || fail "sb-depth0-flag-lost ($sb_user)"
umount "$LAYER" && rm -rf "$LOWER/sb" && umount "$LOWER" || fail sb-cleanup
echo "STALEBIT_PASS: with domains on, PATHS_STALE is given to administrators only; with domain_depth=0 to everyone"
fi
if want refusedrecs; then
# Stage-3 review #2 C2 (journal 0312): a query refused by the build admission (EDQUOT) left the
# domain record it had made, outside the index budget and the shrinker, until unmount; an
# unprivileged user could make one per directory. A refused query must leave no record.
rr_param=/sys/module/moobfs_layer/parameters/domain_records
rr_bin=/tmp/rr-bin
[ -r "$rr_param" ] || fail rr-no-counter
rm -rf "$rr_bin" && mkdir -m 755 "$rr_bin" && cp "$BIN/moobfs" "$rr_bin/" || fail rr-bin
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail rr-lower-mount
rm -rf "$LOWER/rr" && mkdir -m 755 "$LOWER/rr" || fail rr-mkdir
i=0; while [ $i -lt 56 ]; do
    mkdir -m 755 "$LOWER/rr/d$i" && echo x > "$LOWER/rr/d$i/f" && chmod 644 "$LOWER/rr/d$i/f" &&
        "$BIN/moobfs-attr" set "$LOWER/rr/d$i/f" kind string note > /dev/null || fail "rr-dir-$i"
    i=$((i + 1))
done
mount -t moobfs_layer -o lower="$LOWER/rr",domain_depth=1 none "$LAYER" || fail rr-mount
rr_ok=0; i=0
while [ $i -lt 16 ]; do
    "$BIN/asuid" 1001 "$rr_bin/moobfs" query "$LAYER/d$i" kind eq string note > /dev/null 2>&1 && rr_ok=$((rr_ok + 1))
    i=$((i + 1))
done
[ $rr_ok -eq 16 ] || fail "rr-admitted ($rr_ok of 16)"
rr_before=$(cat "$rr_param")
rr_refused=0
while [ $i -lt 56 ]; do
    "$BIN/asuid" 1001 "$rr_bin/moobfs" query "$LAYER/d$i" kind eq string note > /tmp/rr-e.txt 2>&1 || rr_refused=$((rr_refused + 1))
    i=$((i + 1))
done
rr_after=$(cat "$rr_param")
[ $rr_refused -eq 40 ] || { cat /tmp/rr-e.txt; fail "rr-refused ($rr_refused of 40)"; }
[ "$rr_after" -eq "$rr_before" ] || fail "rr-refused-queries-left-records ($rr_before before, $rr_after after 40 refusals)"
"$BIN/query" "$LAYER/d20" q2 kind eq string note > /tmp/rr-root.txt || fail rr-root-query
umount "$LAYER" && rm -rf "$LOWER/rr" && umount "$LOWER" || fail rr-cleanup
echo "REFUSEDRECS_PASS: 40 queries refused by the build admission left no domain record"
fi
if want landlock; then
# Issue #167 (journal 0230): the moobfs CLI read /proc/self/mountinfo before every query and
# info, so a Landlock sandbox without READ_FILE on /proc stopped it although QUERY2 would have
# answered. Under tests/landlock_run.c (directory listing beneath one tree, file reads beneath a
# subdirectory and the directory of the command), as uid 1001, the CLI must give the answers it
# gives without the sandbox: QUERY2 on a domain, the mount-wide QUERY on the root of a mount
# without domains, and info on the mount root, whose build work and idle options (shown only in
# the mount record) are then unknown. The programs are copied to a directory uid 1001 can reach
# (the KASAN harness keeps BIN under the runner's home, journal 0198).
ll_bin=/tmp/ll-bin
rm -rf "$ll_bin" && mkdir -m 755 "$ll_bin" && cp "$BIN/moobfs" "$BIN/query" "$BIN/landlock_run" "$ll_bin/" || fail ll-bin
ll() { "$BIN/asuid" 1001 "$ll_bin/landlock_run" "$@"; }
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail ll-lower-mount
rm -rf "$LOWER/ll" && mkdir -p "$LOWER/ll/d1/dom/a" "$LOWER/ll/d1/dom/b" "$LOWER/ll/d0/r" || fail ll-mkdir
for f in d1/dom/a/m1 d1/dom/a/m2 d1/dom/b/m1 d0/m1 d0/r/m2; do
    echo "$f" > "$LOWER/ll/$f" && "$BIN/moobfs-attr" set "$LOWER/ll/$f" kind string note > /dev/null || fail "ll-file-$f"
done
chown -R 1001:1001 "$LOWER/ll" || fail ll-chown
mount -t moobfs_layer -o lower="$LOWER/ll/d1",domain_depth=1 none "$LAYER" || fail ll-mount
ll "$LAYER/dom" "$LAYER/dom/a" "$ll_bin/query" /proc/self open mountinfo > /tmp/ll.txt 2> /tmp/ll-e.txt; rc=$?
if [ $rc -eq 2 ] && grep -q 'landlock unavailable' /tmp/ll-e.txt; then
    umount "$LAYER" && rm -rf "$LOWER/ll" && umount "$LOWER" || fail ll-cleanup
    echo "LANDLOCK_SKIPPED: this kernel has no Landlock"
else
[ $rc -eq 3 ] && grep -q 'open mountinfo: Permission denied' /tmp/ll.txt || { cat /tmp/ll.txt /tmp/ll-e.txt; fail "ll-sandbox (mountinfo readable under landlock_run)"; }
# QUERY2 on a domain: the same answer as without the sandbox and as the oracle
"$BIN/asuid" 1001 "$ll_bin/moobfs" query --ino "$LAYER/dom" kind eq string note > /tmp/ll-o.txt || fail ll-query-free
ll "$LAYER/dom" "$LAYER/dom/a" "$ll_bin/moobfs" query --ino "$LAYER/dom" kind eq string note > /tmp/ll-k.txt 2> /tmp/ll-e.txt || { cat /tmp/ll-e.txt; fail ll-query; }
cmp -s /tmp/ll-k.txt /tmp/ll-o.txt && [ "$(wc -l < /tmp/ll-k.txt)" -eq 3 ] || { cat /tmp/ll-k.txt /tmp/ll-o.txt; fail ll-query-mismatch; }
"$BIN/moobfs-index" --domain "$LOWER/ll/d1/dom" kind eq string note > /tmp/ll-r.txt || fail ll-oracle
cmp -s /tmp/ll-k.txt /tmp/ll-r.txt || { cat /tmp/ll-k.txt /tmp/ll-r.txt; fail ll-oracle-mismatch; }
ll "$LAYER/dom" "$LAYER/dom/a" "$ll_bin/moobfs" query --json "$LAYER/dom" kind eq string note > /tmp/ll-k.json 2> /dev/null || fail ll-json
grep -q '"ioctl": "QUERY2", "complete": true, "count": 3,' /tmp/ll-k.json || { cat /tmp/ll-k.json; fail ll-json-content; }
# a directory that is not a domain and a path that is not on a layer: the same exit status
ll "$LAYER/dom" "$LAYER/dom/a" "$ll_bin/moobfs" query "$LAYER/dom/a" kind eq string note > /dev/null 2> /tmp/ll-e.txt; [ $? -eq 69 ] || { cat /tmp/ll-e.txt; fail ll-notdomain-status; }
grep -q 'domain depth is unknown' /tmp/ll-e.txt || { cat /tmp/ll-e.txt; fail ll-notdomain-message; }
ll "$LAYER/dom" "$LAYER/dom/a" "$ll_bin/moobfs" query /tmp kind eq string note > /dev/null 2> /tmp/ll-e.txt; [ $? -eq 69 ] || { cat /tmp/ll-e.txt; fail ll-nolayer-status; }
grep -q 'is not on a moobfs_layer mount' /tmp/ll-e.txt || { cat /tmp/ll-e.txt; fail ll-nolayer-message; }
# info on the mount root, and from a domain directory below it
"$BIN/asuid" 1001 "$ll_bin/moobfs" info --json "$LAYER" > /tmp/ll-o.json || fail ll-info-free
ll "$LAYER" "$LAYER/dom/a" "$ll_bin/moobfs" info --json "$LAYER" > /tmp/ll-k.json 2> /tmp/ll-e.txt || { cat /tmp/ll-e.txt; fail ll-info; }
sed 's/"index_build_work": [0-9]*, "index_idle": [0-9]*,/"index_build_work": null, "index_idle": null,/' /tmp/ll-o.json | cmp -s - /tmp/ll-k.json || { cat /tmp/ll-o.json /tmp/ll-k.json; fail ll-info-mismatch; }
ll "$LAYER" "$LAYER/dom/a" "$ll_bin/moobfs" info "$LAYER/dom" > /tmp/ll-k.txt 2> /tmp/ll-e.txt || { cat /tmp/ll-e.txt; fail ll-info-domain; }
grep -q "^mount: *$LAYER\$" /tmp/ll-k.txt && grep -q 'directories 1 level below' /tmp/ll-k.txt && grep -q 'build work: *unknown' /tmp/ll-k.txt || { cat /tmp/ll-k.txt; fail ll-info-domain-content; }
umount "$LAYER" || fail ll-umount
# no domains: the mount root still answers the mount-wide QUERY; GET_INFO gives the depth
mount -t moobfs_layer -o lower="$LOWER/ll/d0",domain_depth=0 none "$LAYER" || fail ll-mount0
"$BIN/asuid" 1001 "$ll_bin/moobfs" query --ino "$LAYER" kind eq string note > /tmp/ll-o.txt || fail ll-v1-free
ll "$LAYER" "$LAYER" "$ll_bin/moobfs" query --ino "$LAYER" kind eq string note > /tmp/ll-k.txt 2> /tmp/ll-e.txt || { cat /tmp/ll-e.txt; fail ll-v1; }
cmp -s /tmp/ll-k.txt /tmp/ll-o.txt && [ "$(wc -l < /tmp/ll-k.txt)" -eq 2 ] || { cat /tmp/ll-k.txt /tmp/ll-o.txt; fail ll-v1-mismatch; }
ll "$LAYER" "$LAYER" "$ll_bin/moobfs" query --json "$LAYER" kind eq string note 2> /dev/null | grep -q '"ioctl": "QUERY", "complete": true, "count": 2,' || fail ll-v1-ioctl
ll "$LAYER" "$LAYER" "$ll_bin/moobfs" query "$LAYER/r" kind eq string note > /dev/null 2>&1; [ $? -eq 69 ] || fail ll-v1-subdir-status
umount "$LAYER" && rm -rf "$LOWER/ll" && umount "$LOWER" || fail ll-cleanup
echo "LANDLOCK_PASS: under Landlock without /proc/self/mountinfo the moobfs CLI gave the same QUERY2 and mount-wide QUERY answers and the same info as without it"
fi
rm -rf "$ll_bin"
fi
if want sandboxquery; then
# ADR-0053 option A (journal 0346): what a sandboxed process learns from a domain through the
# query ioctls, asserted as documented so that a change is noticed. uid 1001 owns a homogeneous
# domain dom with pub/ and sec/, two files each, attributes kind and codename:
# (a) under tests/landlock_run.c (listing beneath dom, file reads beneath dom/pub only), open()
#     of sec/s0 is refused, yet QUERY2 names sec/s0 and sec/s1 and QUERY3 (moobfs query
#     --values) returns their codename values;
# (c) tests/sandbox_run.c's seccomp filter makes QUERY2, QUERY2_BATCH and QUERY3 fail with
#     EPERM, also with bit 32 of the command set, while files still open and read;
# (b) a tmpfs over sec/ and /dev/null bound over pub/p1 do not change a homogeneous answer
#     (recorded exception R1, ADR-0011 item 3, step mounthide); once the domain answers with
#     per-result checks (fallback, after a chmod of pub/) they leave both out; a tmpfs over the
#     domain directory itself leaves no domain to query (ENOTTY).
sq_bin=/tmp/sq-bin
sq_all='pub/p0 pub/p1 sec/s0 sec/s1 '
rm -rf "$sq_bin" && mkdir -m 755 "$sq_bin" && cp "$BIN/moobfs" "$BIN/query" "$BIN/landlock_run" "$BIN/sandbox_run" "$sq_bin/" || fail sq-bin
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail sq-lower-mount
rm -rf "$LOWER/sq" && mkdir -p "$LOWER/sq/dom/pub" "$LOWER/sq/dom/sec" || fail sq-mkdir
for f in pub/p0 pub/p1 sec/s0 sec/s1; do
    echo "$f" > "$LOWER/sq/dom/$f" && "$BIN/moobfs-attr" set "$LOWER/sq/dom/$f" kind string note > /dev/null &&
        "$BIN/moobfs-attr" set "$LOWER/sq/dom/$f" codename string "code-${f#*/}" > /dev/null || fail "sq-file-$f"
done
chown -R 1001:1001 "$LOWER/sq/dom" && chmod 700 "$LOWER/sq/dom" "$LOWER/sq/dom/pub" "$LOWER/sq/dom/sec" &&
    chmod 600 "$LOWER/sq/dom/pub/p0" "$LOWER/sq/dom/pub/p1" "$LOWER/sq/dom/sec/s0" "$LOWER/sq/dom/sec/s1" || fail sq-modes
mount -t moobfs_layer -o lower="$LOWER/sq",domain_depth=1 none "$LAYER" || fail sq-mount
sqq() { "$BIN/asuid" 1001 "$sq_bin/query" "$LAYER/dom" q2 kind eq string note > /tmp/sq-q.txt 2>&1; sqr=$?; cut -f2 /tmp/sq-q.txt | sort | tr '\n' ' '; return $sqr; }
[ "$(sqq)" = "$sq_all" ] || { cat /tmp/sq-q.txt; fail sq-free-answer; }
"$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail sq-not-homogeneous
# (a) Landlock
sql() { "$BIN/asuid" 1001 "$sq_bin/landlock_run" "$LAYER/dom" "$LAYER/dom/pub" "$@"; }
sql "$sq_bin/sandbox_run" open "$LAYER/dom/pub/p0" "$LAYER/dom/sec/s0" > /tmp/sq-o.txt 2> /tmp/sq-e.txt; rc=$?
if [ $rc -eq 2 ] && grep -q 'landlock unavailable' /tmp/sq-e.txt; then
    sq_ll="Landlock: not tested (SANDBOXQUERY_LANDLOCK_SKIPPED, no Landlock in this kernel)"
    echo "SANDBOXQUERY_LANDLOCK_SKIPPED: this kernel has no Landlock"
else
    [ $rc -eq 0 ] && grep -qx "$LAYER/dom/pub/p0 ok" /tmp/sq-o.txt && grep -qx "$LAYER/dom/sec/s0 EACCES" /tmp/sq-o.txt ||
        { cat /tmp/sq-o.txt /tmp/sq-e.txt; fail "sq-landlock-open (sec/s0 not refused, or pub/p0 refused)"; }
    sql "$sq_bin/moobfs" query --values codename "$LAYER/dom" kind eq string note > /tmp/sq-k.txt 2> /tmp/sq-e.txt ||
        { cat /tmp/sq-k.txt /tmp/sq-e.txt; fail sq-landlock-query; }
    for f in pub/p0 pub/p1 sec/s0 sec/s1; do
        grep -qx "$f	code-${f#*/}" /tmp/sq-k.txt || { cat /tmp/sq-k.txt; fail "sq-landlock-answer-changed ($f and its value not answered)"; }
    done
    sq_ll="Landlock (list beneath the domain, read beneath pub/): open of sec/s0 EACCES, QUERY2 and QUERY3 named sec/s0 and sec/s1 with their values"
fi
# (c) seccomp
"$BIN/asuid" 1001 "$sq_bin/sandbox_run" ioctls "$LAYER/dom" > /tmp/sq-i0.txt || fail sq-ioctls-free
grep -qx 'QUERY2 EFAULT' /tmp/sq-i0.txt && ! grep -q ' EPERM$' /tmp/sq-i0.txt || { cat /tmp/sq-i0.txt; fail sq-ioctls-free-answer; }
"$BIN/asuid" 1001 "$sq_bin/sandbox_run" seccomp-noquery "$sq_bin/sandbox_run" ioctls "$LAYER/dom" > /tmp/sq-i.txt 2> /tmp/sq-e.txt; rc=$?
if [ $rc -eq 2 ] && grep -q 'seccomp unavailable' /tmp/sq-e.txt; then
    sq_sc="seccomp: not tested (SANDBOXQUERY_SECCOMP_SKIPPED)"
    echo "SANDBOXQUERY_SECCOMP_SKIPPED: $(cat /tmp/sq-e.txt)"
else
    [ $rc -eq 0 ] && [ "$(grep -c ' EPERM$' /tmp/sq-i.txt)" -eq "$(wc -l < /tmp/sq-i.txt)" ] && [ "$(wc -l < /tmp/sq-i.txt)" -ge 3 ] ||
        { cat /tmp/sq-i.txt /tmp/sq-e.txt; fail "sq-seccomp-ioctls (a query ioctl not refused with EPERM)"; }
    [ "$("$BIN/asuid" 1001 "$sq_bin/sandbox_run" seccomp-noquery "$sq_bin/query" "$LAYER/dom" q2errno kind eq string note)" = "q2 1" ] ||
        fail "sq-seccomp-query (QUERY2 not refused with EPERM)"
    "$BIN/asuid" 1001 "$sq_bin/sandbox_run" seccomp-noquery "$sq_bin/sandbox_run" open "$LAYER/dom/pub/p0" "$LAYER/dom/sec/s0" > /tmp/sq-o.txt 2>&1 &&
        grep -qx "$LAYER/dom/pub/p0 ok" /tmp/sq-o.txt && grep -qx "$LAYER/dom/sec/s0 ok" /tmp/sq-o.txt || { cat /tmp/sq-o.txt; fail sq-seccomp-reads; }
    sq_sc="seccomp: $(wc -l < /tmp/sq-i.txt) query ioctl calls EPERM, files read"
fi
# (b) mounts, in the guest's own namespace, removed after each query
sq_hide() { mount -t tmpfs none "$LAYER/dom/sec" && mount -o bind /dev/null "$LAYER/dom/pub/p1" || fail sq-hide-mount; }
sq_unhide() { umount "$LAYER/dom/pub/p1" && umount "$LAYER/dom/sec" || fail sq-hide-umount; }
sq_hide
sq_m=$(sqq) || { sq_unhide; cat /tmp/sq-q.txt; fail sq-hidden-query-homogeneous; }
sq_unhide
[ "$sq_m" = "$sq_all" ] || fail "sq-homogeneous-answer-changed (answer under hiding mounts: $sq_m; R1 says a homogeneous answer names them)"
chmod 750 "$LAYER/dom/pub" || fail sq-chmod
"$BIN/query" "$LAYER" info | grep -q 'fallback_domains=1' || fail sq-no-fallback
[ "$(sqq)" = "$sq_all" ] || { cat /tmp/sq-q.txt; fail sq-fallback-free-answer; }
sq_hide
sq_m=$(sqq) || { sq_unhide; cat /tmp/sq-q.txt; fail sq-hidden-query-fallback; }
sq_unhide
[ "$sq_m" = "pub/p0 " ] || fail "sq-fallback-mounts-not-hidden (answer under hiding mounts: $sq_m)"
mount -t tmpfs none "$LAYER/dom" || fail sq-hide-domain
sq_d=$("$BIN/asuid" 1001 "$sq_bin/query" "$LAYER/dom" q2errno kind eq string note)
umount "$LAYER/dom" || fail sq-unhide-domain
[ "$sq_d" = "q2 25" ] || fail "sq-hidden-domain ($sq_d, not ENOTTY)"
umount "$LAYER" && rm -rf "$LOWER/sq" && umount "$LOWER" || fail sq-cleanup
rm -rf "$sq_bin"
echo "SANDBOXQUERY_PASS: $sq_ll; $sq_sc; a tmpfs over sec/ and /dev/null over pub/p1 left a homogeneous answer whole (R1) and hid both from a fallback one; a tmpfs over the domain left nothing to query (ENOTTY)"
fi
if want pathlsm; then
# Hypothesis H5 (journal 0349): path-based security modules are not consulted by queries; what a
# query names is decided by mode bits, ACLs, capabilities and labelling modules. Pinned on the
# kernel interface (tests/sandbox_run.c landlock-query), on ext4, btrfs and XFS: uid 1001 owns a
# domain dom with pub/p0, pub/p1, sec/s0, sec/s1 and sec/deep/s2 (attributes kind and codename).
# The helper opens dom, then confines itself with Landlock to dom/pub (READ_FILE and READ_DIR
# handled), so it can neither list nor read sec/, nor open dom again; on the descriptor opened
# before, QUERY2, QUERY2_BATCH and QUERY3 must still name the three files of sec/ and give their
# values, byte for byte as unconfined: in a homogeneous domain and in fallback (per-result checks
# do not consult Landlock either). Then mode 000 on sec/deep removes s2 from both answers: the
# per-result check does decide by mode bits. The step sandboxquery covers the CLI, hiding mounts
# and seccomp; this one the ioctls, three lowers, a denied directory and the fallback answer.
pl_bin=/tmp/pl-bin
pl_all='pub/p0 pub/p1 sec/deep/s2 sec/s0 sec/s1 '
pl_vals='pub/p0 code-p0|pub/p1 code-p1|sec/deep/s2 code-s2|sec/s0 code-s0|sec/s1 code-s1|'
pl_less='pub/p0 pub/p1 sec/s0 sec/s1 '
pl_lessv='pub/p0 code-p0|pub/p1 code-p1|sec/s0 code-s0|sec/s1 code-s1|'
pl_open="open $LAYER/dom EACCES|open $LAYER/dom/pub ok|open $LAYER/dom/pub/p0 ok|open $LAYER/dom/sec EACCES|open $LAYER/dom/sec/s0 EACCES|open $LAYER/dom/sec/deep EACCES|open $LAYER/dom/sec/deep/s2 EACCES|"
rm -rf "$pl_bin" && mkdir -m 755 "$pl_bin" && cp "$BIN/sandbox_run" "$pl_bin/" || fail pl-bin
# plr <read-dir or -> <tag>: the helper's output in /tmp/pl-<tag>.txt
plr() {
    "$BIN/asuid" 1001 "$pl_bin/sandbox_run" landlock-query "$LAYER/dom" "$1" kind note codename "$LAYER/dom" \
        "$LAYER/dom/pub" "$LAYER/dom/pub/p0" "$LAYER/dom/sec" "$LAYER/dom/sec/s0" "$LAYER/dom/sec/deep" \
        "$LAYER/dom/sec/deep/s2" > "/tmp/pl-$2.txt" 2> /tmp/pl-e.txt
}
# pla <ioctl tag> <tag>: the paths that ioctl answered, sorted; plv <tag>: QUERY3's paths and values
pla() { grep "^$1 " "/tmp/pl-$2.txt" | cut -d' ' -f2 | LC_ALL=C sort | tr '\n' ' '; }
plv() { grep '^q3 ' "/tmp/pl-$1.txt" | cut -d' ' -f2- | LC_ALL=C sort | tr '\n' '|'; }
# plq <tag> <expected paths> <expected values> <what>: the three ioctls give that answer
plq() {
    for t in q2 batch0 batch1; do
        [ "$(pla $t "$1")" = "$2" ] || { cat "/tmp/pl-$1.txt" /tmp/pl-e.txt; fail "pl-$fs-$4-$t (answer changed: $(pla $t "$1"))"; }
    done
    [ "$(plv "$1")" = "$3" ] || { cat "/tmp/pl-$1.txt"; fail "pl-$fs-$4-q3 (values changed: $(plv "$1"))"; }
}
pl_note=
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "pl-$fs-lower-mount"
    rm -rf "$LOWER/pl" && mkdir -p "$LOWER/pl/dom/pub" "$LOWER/pl/dom/sec/deep" || fail "pl-$fs-mkdir"
    for f in pub/p0 pub/p1 sec/s0 sec/s1 sec/deep/s2; do
        echo "$f" > "$LOWER/pl/dom/$f" && "$BIN/moobfs-attr" set "$LOWER/pl/dom/$f" kind string note > /dev/null &&
            "$BIN/moobfs-attr" set "$LOWER/pl/dom/$f" codename string "code-${f##*/}" > /dev/null || fail "pl-$fs-file-$f"
    done
    chown -R 1001:1001 "$LOWER/pl/dom" && find "$LOWER/pl/dom" -type d -exec chmod 700 {} + &&
        find "$LOWER/pl/dom" -type f -exec chmod 600 {} + || fail "pl-$fs-modes"
    mount -t moobfs_layer -o lower="$LOWER/pl",domain_depth=1 none "$LAYER" || fail "pl-$fs-mount"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "pl-$fs-not-homogeneous"
    plr - free || { cat /tmp/pl-free.txt /tmp/pl-e.txt; fail "pl-$fs-free"; }
    [ "$(grep '^open ' /tmp/pl-free.txt | grep -vc ' ok$')" -eq 0 ] || { cat /tmp/pl-free.txt; fail "pl-$fs-free-open"; }
    plq free "$pl_all" "$pl_vals" free
    plr "$LAYER/dom/pub" ll; rc=$?
    if [ $rc -eq 2 ] && grep -q 'landlock unavailable' /tmp/pl-e.txt; then
        umount "$LAYER" && rm -rf "$LOWER/pl" && umount "$LOWER" || fail pl-cleanup
        pl_note=skipped
        break
    fi
    [ $rc -eq 0 ] || { cat /tmp/pl-ll.txt /tmp/pl-e.txt; fail "pl-$fs-landlock"; }
    [ "$(grep '^open ' /tmp/pl-ll.txt | tr '\n' '|')" = "$pl_open" ] ||
        { cat /tmp/pl-ll.txt; fail "pl-$fs-landlock-open (the sandbox is not the one the step assumes)"; }
    plq ll "$pl_all" "$pl_vals" homogeneous
    grep -v '^open ' /tmp/pl-free.txt > /tmp/pl-freeq.txt && grep -v '^open ' /tmp/pl-ll.txt > /tmp/pl-llq.txt &&
        cmp -s /tmp/pl-freeq.txt /tmp/pl-llq.txt || { cat /tmp/pl-ll.txt /tmp/pl-free.txt; fail "pl-$fs-homogeneous-differs (the confined answer is not the unconfined one)"; }
    # fallback: per-result checks
    chmod 750 "$LAYER/dom/pub" || fail "pl-$fs-chmod"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=1' || fail "pl-$fs-no-fallback"
    plr "$LAYER/dom/pub" ll || { cat /tmp/pl-ll.txt /tmp/pl-e.txt; fail "pl-$fs-fallback-landlock"; }
    plq ll "$pl_all" "$pl_vals" fallback
    # mode bits do decide: sec/deep closed to its owner
    chmod 000 "$LAYER/dom/sec/deep" || fail "pl-$fs-chmod-deep"
    plr - free || { cat /tmp/pl-free.txt /tmp/pl-e.txt; fail "pl-$fs-modebits-free"; }
    plq free "$pl_less" "$pl_lessv" modebits-free
    plr "$LAYER/dom/pub" ll || { cat /tmp/pl-ll.txt /tmp/pl-e.txt; fail "pl-$fs-modebits-landlock"; }
    plq ll "$pl_less" "$pl_lessv" modebits-landlock
    umount "$LAYER" && rm -rf "$LOWER/pl" && umount "$LOWER" || fail "pl-$fs-cleanup"
done
rm -rf "$pl_bin" /tmp/pl-*.txt
if [ "$pl_note" = skipped ]; then
    echo "PATHLSM_SKIPPED: this kernel has no Landlock"
else
    echo "PATHLSM_PASS: on ext4, btrfs and XFS, a process Landlock confines to dom/pub could neither list nor read sec/ nor open dom (EACCES), yet QUERY2, QUERY2_BATCH and QUERY3 on its descriptor of dom named sec/s0, sec/s1 and sec/deep/s2 with their values, as unconfined, in a homogeneous domain and in fallback; mode 000 on sec/deep removed s2 from both answers (H5)"
fi
fi
if want hidingmount; then
# Hypothesis H4 of the security property (journal 0350): what C's mount namespace hides inside a
# domain does not bound a homogeneous answer, which is judged on the layer's tree (recorded
# exception R1, journal 0312, ADR-0011 item 3); per-result checks, which do not cross a mount,
# leave the covered files out; only a mount over the domain directory, or above it, hides a
# homogeneous domain (ADR-0053, note of 2026-12-15). This step pins today's behavior as passing;
# the opt-in step mounthide states the same exception as a failure. On ext4, btrfs and XFS, uid
# 1001 owns two domains made on the lower before the mount (a chmod through the layer would put
# them in fallback, spec-query-v2 §3): dom (pub/p0, pub/p1, sec/s0, sec/s1, sec/deep/s2;
# attributes kind and codename) and own (own/o0), the documented way to hide part of a tree.
# Each query runs in a private mount namespace (unshare -m) where root first mounts the hiding
# mount, then tests/sandbox_run.c landlock-query, unconfined, as uid 1001, opens the domain,
# tries three files and issues QUERY2, QUERY2_BATCH and QUERY3 (projecting codename):
# (1) homogeneous, a tmpfs over dom/sec (the first query of the mount, so the domain is built
#     under it), and an empty root-owned mode-000 directory of the lower bound over dom/sec and
#     made read-only (a stand-in for systemd's InaccessiblePaths=, which overmounts the path
#     with an inaccessible node): the files of sec/ cannot be opened (ENOENT, EACCES), yet all
#     three ioctls name them with their values, as without the mount;
# (2) the same domain in fallback (after a chmod of pub/): both mounts leave sec/ out;
# (3) a tmpfs over dom gives ENOTTY to the three ioctls, homogeneous and in fallback; a tmpfs
#     over the layer root (above the domain) leaves no domain to open; a tmpfs over own hides
#     own (ENOTTY) while dom answers whole. No hiding mount is left in the guest's namespace.
hm_bin=/tmp/hm-bin
hm_inacc=$LOWER/hm-inaccessible
hm_all='pub/p0 pub/p1 sec/deep/s2 sec/s0 sec/s1 '
hm_vals='pub/p0 code-p0|pub/p1 code-p1|sec/deep/s2 code-s2|sec/s0 code-s0|sec/s1 code-s1|'
hm_pub='pub/p0 pub/p1 '
hm_pubv='pub/p0 code-p0|pub/p1 code-p1|'
hm_tmpfs="mount -t tmpfs none '$LAYER/dom/sec'"
hm_inaccm="mount -o bind '$hm_inacc' '$LAYER/dom/sec' && mount -o remount,bind,ro,nosuid,nodev,noexec '$LAYER/dom/sec'"
rm -rf "$hm_bin" && mkdir -m 755 "$hm_bin" && cp "$BIN/sandbox_run" "$hm_bin/" || fail hm-bin
# hmr <tag> <hiding mount command> <domain>: the helper's output, in its own mount namespace,
# in /tmp/hm-<tag>.txt; the guest's namespace must keep no mount below the layer
hmr() {
    unshare -m --propagation private sh -c "$2 && exec '$BIN/asuid' 1001 '$hm_bin/sandbox_run' landlock-query '$3' - kind note codename '$LAYER/dom/pub/p0' '$LAYER/dom/sec/s0' '$LAYER/dom/sec/deep/s2'" > "/tmp/hm-$1.txt" 2> /tmp/hm-e.txt
    hm_rc=$?
    ! awk '{print $5}' /proc/self/mountinfo | grep -q "^$LAYER/" || fail "hm-$fs-$1-mount-leaked (the hiding mount is in the guest's namespace)"
    return $hm_rc
}
hma() { grep "^$1 " "/tmp/hm-$2.txt" | cut -d' ' -f2 | LC_ALL=C sort | tr '\n' ' '; }
hmv() { grep '^q3 ' "/tmp/hm-$1.txt" | cut -d' ' -f2- | LC_ALL=C sort | tr '\n' '|'; }
# hmo <tag> <p0> <s0> <s2>: what the three opens gave
hmo() {
    [ "$(grep '^open ' "/tmp/hm-$1.txt" | cut -d' ' -f3 | tr '\n' ' ')" = "$2 $3 $4 " ] ||
        { cat "/tmp/hm-$1.txt" /tmp/hm-e.txt; fail "hm-$fs-$1-open (the namespace is not the one the step assumes)"; }
}
# hmq <tag> <expected paths> <expected values>: QUERY2, both batch requests and QUERY3
hmq() {
    for t in q2 batch0 batch1; do
        [ "$(hma $t "$1")" = "$2" ] || { cat "/tmp/hm-$1.txt" /tmp/hm-e.txt; fail "hm-$fs-$1-$t (answer: $(hma $t "$1"))"; }
    done
    [ "$(hmv "$1")" = "$3" ] || { cat "/tmp/hm-$1.txt"; fail "hm-$fs-$1-q3 (values: $(hmv "$1"))"; }
}
# hmn <tag>: the three ioctls refused with ENOTTY (the descriptor is not on the layer)
hmn() {
    [ "$(grep -v '^open ' "/tmp/hm-$1.txt" | tr '\n' '|')" = 'q2 error ENOTTY|batch error ENOTTY|q3 error ENOTTY|' ] ||
        { cat "/tmp/hm-$1.txt" /tmp/hm-e.txt; fail "hm-$fs-$1 (a hidden domain answered)"; }
}
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "hm-$fs-lower-mount"
    rm -rf "$LOWER/hm" "$hm_inacc" && mkdir -p "$LOWER/hm/dom/pub" "$LOWER/hm/dom/sec/deep" "$LOWER/hm/own" && chmod 755 "$LOWER/hm" &&
        mkdir -m 000 "$hm_inacc" || fail "hm-$fs-mkdir"
    for f in dom/pub/p0 dom/pub/p1 dom/sec/s0 dom/sec/s1 dom/sec/deep/s2 own/o0; do
        echo "$f" > "$LOWER/hm/$f" && "$BIN/moobfs-attr" set "$LOWER/hm/$f" kind string note > /dev/null &&
            "$BIN/moobfs-attr" set "$LOWER/hm/$f" codename string "code-${f##*/}" > /dev/null || fail "hm-$fs-file-$f"
    done
    chown -R 1001:1001 "$LOWER/hm/dom" "$LOWER/hm/own" && find "$LOWER/hm/dom" "$LOWER/hm/own" -type d -exec chmod 700 {} + &&
        find "$LOWER/hm/dom" "$LOWER/hm/own" -type f -exec chmod 600 {} + || fail "hm-$fs-modes"
    mount -t moobfs_layer -o lower="$LOWER/hm",domain_depth=1 none "$LAYER" || fail "hm-$fs-mount"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "hm-$fs-not-homogeneous"
    # (1) homogeneous: the hiding mounts do not bound the answer
    hmr homogeneous-tmpfs "$hm_tmpfs" "$LAYER/dom" || { cat /tmp/hm-homogeneous-tmpfs.txt /tmp/hm-e.txt; fail "hm-$fs-homogeneous-tmpfs-run"; }
    hmo homogeneous-tmpfs ok ENOENT ENOENT
    hmq homogeneous-tmpfs "$hm_all" "$hm_vals"
    hmr homogeneous-free true "$LAYER/dom" || fail "hm-$fs-homogeneous-free-run"
    hmo homogeneous-free ok ok ok
    hmq homogeneous-free "$hm_all" "$hm_vals"
    hmr homogeneous-inaccessible "$hm_inaccm" "$LAYER/dom" || { cat /tmp/hm-homogeneous-inaccessible.txt /tmp/hm-e.txt; fail "hm-$fs-homogeneous-inaccessible-run"; }
    hmo homogeneous-inaccessible ok EACCES EACCES
    hmq homogeneous-inaccessible "$hm_all" "$hm_vals"
    # (3) a mount over the domain directory, or above it, hides the domain
    hmr homogeneous-domain "mount -t tmpfs none '$LAYER/dom'" "$LAYER/dom" || fail "hm-$fs-homogeneous-domain-run"
    hmo homogeneous-domain ENOENT ENOENT ENOENT
    hmn homogeneous-domain
    hmr above "mount -t tmpfs none '$LAYER'" "$LAYER/dom"
    [ "$(cat /tmp/hm-above.txt)" = "domain ENOENT" ] || { cat /tmp/hm-above.txt /tmp/hm-e.txt; fail "hm-$fs-above (the domain stayed reachable under a mount above it)"; }
    hmr own-free true "$LAYER/own" || fail "hm-$fs-own-free-run"
    [ "$(hma q2 own-free)" = "o0 " ] || { cat /tmp/hm-own-free.txt; fail "hm-$fs-own-free (answer: $(hma q2 own-free))"; }
    hmr own-hidden "mount -t tmpfs none '$LAYER/own'" "$LAYER/own" || fail "hm-$fs-own-hidden-run"
    hmn own-hidden
    hmr own-dom "mount -t tmpfs none '$LAYER/own'" "$LAYER/dom" || fail "hm-$fs-own-dom-run"
    hmq own-dom "$hm_all" "$hm_vals"
    # (2) fallback: per-result checks do not cross the hiding mounts
    chmod 750 "$LAYER/dom/pub" || fail "hm-$fs-chmod"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=1' || fail "hm-$fs-no-fallback"
    hmr fallback-free true "$LAYER/dom" || fail "hm-$fs-fallback-free-run"
    hmq fallback-free "$hm_all" "$hm_vals"
    hmr fallback-tmpfs "$hm_tmpfs" "$LAYER/dom" || fail "hm-$fs-fallback-tmpfs-run"
    hmo fallback-tmpfs ok ENOENT ENOENT
    hmq fallback-tmpfs "$hm_pub" "$hm_pubv"
    hmr fallback-inaccessible "$hm_inaccm" "$LAYER/dom" || fail "hm-$fs-fallback-inaccessible-run"
    hmo fallback-inaccessible ok EACCES EACCES
    hmq fallback-inaccessible "$hm_pub" "$hm_pubv"
    hmr fallback-domain "mount -t tmpfs none '$LAYER/dom'" "$LAYER/dom" || fail "hm-$fs-fallback-domain-run"
    hmn fallback-domain
    umount "$LAYER" && rm -rf "$LOWER/hm" "$hm_inacc" && umount "$LOWER" || fail "hm-$fs-cleanup"
done
rm -rf "$hm_bin" /tmp/hm-*.txt
echo "HIDINGMOUNT_PASS: on ext4, btrfs and XFS, in a private mount namespace, a tmpfs and a read-only mode-000 bind (InaccessiblePaths=) over dom/sec made its files unopenable, yet QUERY2, QUERY2_BATCH and QUERY3 of the homogeneous domain named sec/s0, sec/s1 and sec/deep/s2 with their values (R1); in fallback both mounts left them out; a tmpfs over dom (homogeneous and fallback) gave ENOTTY, one over the layer root left no domain to open, one over the domain own hid own while dom answered whole (H4)"
fi
if want scopedquery; then
# Roadmap E14, ADR-0054, docs/spec-query-v2.md §4.7 (journal 0354): MOOB_QUERY2_F_SCOPED makes
# QUERY2, QUERY2_BATCH and QUERY3 answer only for files below the directory the call is made on,
# with paths relative to it, each result proven by a lookup from that directory. On ext4, btrfs
# and XFS (tests/scoped.c), with a root-owned homogeneous domain dom (pub/p0, pub/p1,
# pub/deep/p2, sec/s0, sec/s1, f0; attributes kind=note and home=<its directory>) and a domain
# rc for the rename race:
# (1) GET_INFO sets MOOB_FLAG_QUERY_SCOPED; invalid inputs (the flag on the mount root, a file,
#     another filesystem, an O_PATH descriptor, a removed scope; unknown bits; unflagged requests
#     and a mixed batch below the domain; cursors across scopes and across the flag) give the
#     errno of §4.7, and a refused batch writes nothing back;
# (2) a process holding the scope from before a setuid is refused (EACCES) without MAY_EXEC on
#     the domain directory, and without MAY_READ on the scope, and neither refusal builds the
#     domain;
# (3) Landlock, read beneath dom/pub only: dom cannot be opened, the scoped query on dom/pub
#     answers its three files with their values, the unflagged one is refused (ENOTTY);
# (4) a bind mount of dom/pub, in a private mount namespace, answers as dom/pub itself;
# (5) a tmpfs over dom/pub/deep and /dev/null over dom/pub/p1 leave both out of a scoped answer
#     on dom/pub and of a flagged one on dom, homogeneous and in fallback, while the unflagged
#     homogeneous answer still names them (R1, unchanged);
# (6) equivalence: each scoped answer, as root and as uid 1001, paged one result at a time,
#     equals the unflagged answer on dom filtered by the scope's name and re-rooted, homogeneous
#     and in fallback (after a chmod 750 of sec/);
# (7) the race of ADR-0054 section 12 test 6: rc/a and rc/b swapped with RENAME_EXCHANGE, rc/a
#     renamed away and back, files moved in and out of rc/a, rename_end_delay_us widening the
#     window between the index hook and the VFS's move, while scoped QUERY3s page on a
#     descriptor of rc/a: no result may come from rc/b's files (home=b);
# (8), (9) and (10), after the review of 2026-12-18 (journal 0354): no result without a name in
#     a scoped answer while caches are dropped during the race; random trees against
#     moobfs-index --domain (MOOB_SC_SEED fixes the seed); a record whose inode number was
#     taken by another file behind the layer is not answered for that file (generation);
# (2) also: read and search on every directory between the domain directory and the scope,
#     search alone on the domain directory, and the order EFAULT, EACCES, EINVAL on a scope;
# also, on ext4: a directory above the domain depth (domain_depth=2) gives ENOTTY, and a mount
# with domains off EOPNOTSUPP.
# (11) since journal 0362, the C tool: moobfs query --scoped on every scope of (6), paged one
#     result at a time and with the values of home, equals moobfs query on dom filtered and
#     re-rooted, as root and as uid 1001, homogeneous and in fallback; unscoped below the
#     domain it names --scoped; above the domain depth and with domains off it exits 69, the
#     latter without falling back to the mount-wide QUERY that answers unscoped.
sc_bin=/tmp/sc-bin
sc_param=/sys/module/moobfs_layer/parameters/rename_end_delay_us
[ -w "$sc_param" ] || fail "sc-no-param (module without rename_end_delay_us)"
rm -rf "$sc_bin" && mkdir -m 755 "$sc_bin" && cp "$BIN/scoped" "$sc_bin/" || fail sc-bin
mkdir -p /tmp/sc-bind || fail sc-bind-dir
sc_errors='root-scoped ENOTTY|file-scoped ENOTTY|otherfs-scoped ENOTTY|domain-unknown-bit EINVAL|domain-scoped-unknown-bit EINVAL|scope-unknown-bit ENOTTY|scope-scoped-unknown-bit EINVAL|scope-unflagged-q2 ENOTTY|scope-unflagged-q3 ENOTTY|scope-unflagged-batch ENOTTY|scope-mixed-batch EINVAL|scope-mixed-batch-untouched yes|domain-mixed-batch EINVAL|domain-mixed-batch-untouched yes|scope-scoped-q2 0|scope-scoped-q3 0|scope-scoped-batch 0|domain-scoped-q2 0|domain-scoped-q3 0|domain-scoped-batch 0|scope-unknown-bit-q3 ENOTTY|scope-scoped-unknown-bit-q3 EINVAL|domain-efault-q2 EFAULT|scope-efault-q2 EFAULT|scope-efault-q3 EFAULT|scope-efault-batch EFAULT|scope-batch-bad-version EINVAL|scope-batch-no-request EINVAL|scope-batch-reserved EINVAL|scope-batch-efault-requests EFAULT|scope-batch-control ENOTTY|scope-unflagged-bad-version ENOTTY|scope-scoped-bad-version EINVAL|cursor-scope-page1 0 truncated=1|cursor-scope-same 0|cursor-scope-other ESTALE|cursor-domain-flagged-page1 0 truncated=1|cursor-domain-flagged-to-unflagged ESTALE|cursor-domain-unflagged-page1 0 truncated=1|cursor-domain-unflagged-same 0|cursor-domain-unflagged-to-flagged ESTALE|cursor-rename-page1 0 truncated=1|cursor-scope-renamed 0|cursor-scope-renamed-back 0|scope-opath EBADF|removed-scoped ENOENT|removed-unflagged ENOTTY|removed-domain-scoped ENOENT|removed-domain-unflagged ENOENT|'
# scr <tag> <uid|root> <scoped args...>: the helper's output in /tmp/sc-<tag>.txt
scr() {
    t=$1; u=$2; shift 2
    if [ "$u" = root ]; then "$sc_bin/scoped" q "$@" > "/tmp/sc-$t.txt" 2> /tmp/sc-e.txt
    else "$BIN/asuid" "$u" "$sc_bin/scoped" q "$@" > "/tmp/sc-$t.txt" 2> /tmp/sc-e.txt; fi
}
# scs <tag>: the answers, sorted (the open line left out); scf <tag> <prefix>: an unflagged
# answer on dom filtered by <prefix> (empty: none) and re-rooted, sorted
scs() { grep -v '^open ' "/tmp/sc-$1.txt" | LC_ALL=C sort; }
scf() { grep -v '^open ' "/tmp/sc-$1.txt" | awk -v p="$2" '$2 == "truncated" || $2 == "error" { next } substr($2, 1, length(p)) == p { $2 = substr($2, length(p) + 1); print }' | LC_ALL=C sort; }
# sca <tag> <ioctl>: the paths one ioctl answered, sorted, on one line
sca() { grep "^$2 " "/tmp/sc-$1.txt" | cut -d' ' -f2 | LC_ALL=C sort | tr '\n' ' '; }
# sceq <uid> <what>: every scope's answer equals the filtered unflagged answer on dom
sceq() {
    scr "full-$1" "$1" -n "$LAYER/dom" kind note home || fail "sc-$fs-$2-full-$1"
    grep -q '^q2 error\|^batch error\|^q3 error' "/tmp/sc-full-$1.txt" && { cat "/tmp/sc-full-$1.txt"; fail "sc-$fs-$2-full-$1-error"; }
    for s in pub pub/deep sec mid/s -; do
        if [ "$s" = - ]; then d=$LAYER/dom; p=; else d=$LAYER/dom/$s; p=$s/; fi
        scr "eq-$1" "$1" -l 1 "$d" kind note home || fail "sc-$fs-$2-eq-$1-$s"
        grep -qx 'open error EACCES' "/tmp/sc-eq-$1.txt" && [ "$s" = sec ] && [ "$1" != root ] && [ "$2" = fallback ] && continue
        if [ "$s" = mid/s ] && [ "$1" != root ] && [ "$2" = fallback ]; then
            # dom/mid is 0711 here: the scope opens, the query is refused (decision of
            # 2026-12-18), and the unflagged answer on dom names nothing below dom/mid
            [ "$(grep -v '^open ' "/tmp/sc-eq-$1.txt" | tr '\n' '|')" = 'q2 error EACCES|batch error EACCES|q3 error EACCES|' ] ||
                { cat "/tmp/sc-eq-$1.txt"; fail "sc-$fs-$2-search-only-between-$1"; }
            [ -z "$(scf "full-$1" mid/)" ] || { cat "/tmp/sc-full-$1.txt"; fail "sc-$fs-$2-search-only-between-unflagged-$1"; }
            sc_between=$((sc_between + 1))
            continue
        fi
        scs "eq-$1" > /tmp/sc-got.txt && scf "full-$1" "$p" > /tmp/sc-want.txt
        cmp -s /tmp/sc-got.txt /tmp/sc-want.txt && [ -s /tmp/sc-want.txt ] ||
            { echo "scope $s:"; cat /tmp/sc-got.txt; echo "want:"; cat /tmp/sc-want.txt; fail "sc-$fs-$2-equivalence-$1-$s"; }
        sc_eq=$((sc_eq + 1))
    done
}
# sccli <uid> <what>: moobfs query --scoped (journal 0362), one result a page, with the values
# of home, on every scope equals moobfs query on dom filtered by the scope's name and re-rooted;
# a scope the caller cannot open or query (exit 77) is accepted only where sceq accepts it
sccli() {
    if [ "$1" = root ]; then sc_as=; else sc_as="$BIN/asuid $1"; fi
    # shellcheck disable=SC2086
    $sc_as "$BIN/moobfs" query --values home "$LAYER/dom" kind eq string note > /tmp/sc-cfull.txt 2> /tmp/sc-e.txt || { cat /tmp/sc-e.txt; fail "sc-$fs-$2-cli-full-$1"; }
    for s in pub pub/deep sec mid/s -; do
        if [ "$s" = - ]; then d=$LAYER/dom; p=; else d=$LAYER/dom/$s; p=$s/; fi
        # shellcheck disable=SC2086
        $sc_as "$BIN/moobfs" query --scoped --page 1 --values home "$d" kind eq string note > /tmp/sc-cli.txt 2> /tmp/sc-e.txt; rc=$?
        if [ $rc -eq 77 ] && [ "$1" != root ] && [ "$2" = fallback ] && { [ "$s" = sec ] || [ "$s" = mid/s ]; }; then
            grep -q 'permission denied' /tmp/sc-e.txt || { cat /tmp/sc-e.txt; fail "sc-$fs-$2-cli-refusal-$1-$s"; }
            continue
        fi
        [ $rc -eq 0 ] || { cat /tmp/sc-e.txt; fail "sc-$fs-$2-cli-$1-$s (exit $rc)"; }
        LC_ALL=C sort /tmp/sc-cli.txt > /tmp/sc-got.txt
        awk -F '\t' -v p="$p" 'substr($1, 1, length(p)) == p { print substr($0, length(p) + 1) }' /tmp/sc-cfull.txt | LC_ALL=C sort > /tmp/sc-want.txt
        cmp -s /tmp/sc-got.txt /tmp/sc-want.txt && [ -s /tmp/sc-want.txt ] ||
            { echo "cli scope $s:"; cat /tmp/sc-got.txt; echo "want:"; cat /tmp/sc-want.txt; fail "sc-$fs-$2-cli-equivalence-$1-$s"; }
        sc_cli=$((sc_cli + 1))
    done
}
# scm <tag> <dir> [-n]: the answer on <dir> in a private mount namespace with a tmpfs over
# dom/pub/deep and /dev/null over dom/pub/p1
scm() {
    unshare -m --propagation private sh -c "mount -t tmpfs none '$LAYER/dom/pub/deep' && mount -o bind /dev/null '$LAYER/dom/pub/p1' && exec '$BIN/asuid' 1001 '$sc_bin/scoped' q ${3:-} '$2' kind note home" > "/tmp/sc-$1.txt" 2> /tmp/sc-e.txt ||
        { cat "/tmp/sc-$1.txt" /tmp/sc-e.txt; fail "sc-$fs-$1-run"; }
    ! awk '{print $5}' /proc/self/mountinfo | grep -q "^$LAYER/" || fail "sc-$fs-$1-mount-leaked"
}
scmq() {
    for t in q2 batch0 q3; do
        [ "$(sca "$1" $t)" = "$2" ] || { cat "/tmp/sc-$1.txt"; fail "sc-$fs-$1-$t (answer: $(sca "$1" $t))"; }
    done
}
# scrnd <fs>: part (9) below; the seed is printed so that a failure can be made again
scrnd() {
    sc_seed=${MOOB_SC_SEED:-$(od -An -N2 -tu2 /dev/urandom | tr -d ' ')}
    rm -rf "$LOWER/sc/rnd" && mkdir -m 755 "$LOWER/sc/rnd" || fail "sc-$1-rnd-mkdir"
    awk -v seed="$sc_seed" 'BEGIN { srand(seed); nd = 1; d[0] = "";
        for (i = 0; i < 24; i++) { p = d[int(rand() * nd)]; if (split(p, x, "/") >= 4) continue;
            d[nd] = p "d" i "/"; print "d " d[nd] " " (rand() < 0.25 ? "711" : "755"); nd++ }
        for (i = 0; i < 60; i++) print "f " d[int(rand() * nd)] "f" i " " (rand() < 0.2 ? "600" : "644") }' > /tmp/sc-rnd.txt
    while read -r t r m; do
        if [ "$t" = d ]; then mkdir "$LOWER/sc/rnd/$r" || fail "sc-$1-rnd-dir"
        else echo x > "$LOWER/sc/rnd/$r" && "$BIN/moobfs-attr" set "$LOWER/sc/rnd/$r" kind string note > /dev/null &&
            "$BIN/moobfs-attr" set "$LOWER/sc/rnd/$r" home string rnd > /dev/null || fail "sc-$1-rnd-file"; fi
    done < /tmp/sc-rnd.txt
    # modes last, so that root's walk above could make every file
    while read -r t r m; do chmod "$m" "$LOWER/sc/rnd/$r" || fail "sc-$1-rnd-mode"; done < /tmp/sc-rnd.txt
    "$BIN/moobfs-index" --domain "$LOWER/sc/rnd" kind eq string note | cut -f2 | LC_ALL=C sort > /tmp/sc-oracle.txt || fail "sc-$1-rnd-oracle"
    for s in - $(awk '$1 == "d" { print $2 }' /tmp/sc-rnd.txt); do
        if [ "$s" = - ]; then d=$LAYER/rnd; p=; else d=$LAYER/rnd/${s%/}; p=$s; fi
        awk -v p="$p" 'substr($0, 1, length(p)) == p { print "q2 " substr($0, length(p) + 1) }' /tmp/sc-oracle.txt > /tmp/sc-want.txt
        for u in root 1001; do
            scr rnd "$u" -l 3 "$d" kind note home || fail "sc-$1-rnd-run-$u (seed $sc_seed, scope $s)"
            grep -qx 'open error EACCES' /tmp/sc-rnd.txt && [ "$u" = 1001 ] && continue
            if grep -qx 'q2 error EACCES' /tmp/sc-rnd.txt && [ "$u" = 1001 ]; then
                [ ! -s /tmp/sc-want.txt ] || { cat /tmp/sc-want.txt; fail "sc-$1-rnd-refused-with-files (seed $sc_seed, scope $s)"; }
                continue
            fi
            grep '^q2 ' /tmp/sc-rnd.txt | LC_ALL=C sort > /tmp/sc-got.txt
            cmp -s /tmp/sc-got.txt /tmp/sc-want.txt ||
                { echo "scope $s as $u:"; cat /tmp/sc-got.txt; echo "oracle:"; cat /tmp/sc-want.txt; fail "sc-$1-rnd-oracle-differs (seed $sc_seed)"; }
            sc_oracle=$((sc_oracle + 1))
        done
    done
    sc_seeds="$sc_seeds $1=$sc_seed"
}
sc_eq=0; sc_cli=0; sc_race=; sc_ll=; sc_between=0; sc_oracle=0; sc_drop=; sc_seeds=; sc_gen=
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "sc-$fs-lower-mount"
    rm -rf "$LOWER/sc" && mkdir -p "$LOWER/sc/dom/pub/deep" "$LOWER/sc/dom/sec" "$LOWER/sc/dom/mid/s" "$LOWER/sc/rc/a" "$LOWER/sc/rc/b" "$LOWER/sc/rc/c" "$LOWER/sc/au/s" "$LOWER/sc/au/m/s2" "$LOWER/sc/gn/s" || fail "sc-$fs-mkdir"
    for f in dom/pub/p0 dom/pub/p1 dom/pub/deep/p2 dom/sec/s0 dom/sec/s1 dom/mid/s/f dom/f0 rc/a/f0 rc/a/f1 rc/a/f2 rc/a/f3 rc/b/f0 rc/b/f1 rc/b/f2 rc/b/f3 rc/c/m0 rc/c/m1 rc/c/m2 rc/c/m3 au/s/x au/m/s2/y gn/s/v; do
        h=${f%/*}; h=${h#*/}; h=${h%%/*}; case $f in rc/c/*) h=m ;; dom/f0) h=top ;; gn/*) h=old ;; esac
        echo "$f" > "$LOWER/sc/$f" && "$BIN/moobfs-attr" set "$LOWER/sc/$f" kind string note > /dev/null &&
            "$BIN/moobfs-attr" set "$LOWER/sc/$f" home string "$h" > /dev/null || fail "sc-$fs-file-$f"
    done
    find "$LOWER/sc" -type d -exec chmod 755 {} + && find "$LOWER/sc" -type f -exec chmod 644 {} + || fail "sc-$fs-modes"
    mount -t moobfs_layer -o lower="$LOWER/sc",domain_depth=1 none "$LAYER" || fail "sc-$fs-mount"
    [ "$("$sc_bin/scoped" info "$LAYER")" = "scoped 1" ] || fail "sc-$fs-info-flag"
    "$BIN/moobfs" info --json "$LAYER" | grep -q '"scoped_queries": true' || fail "sc-$fs-cli-info-flag"
    # (2) authorization, first, so that no domain is built yet; in a domain of its own, au,
    # since a chmod through the layer leaves a domain in fallback. schold <tag> <scope> <path>
    # <mode> <expected>: the three answers of "scoped hold", joined by '|'
    schold() {
        "$sc_bin/scoped" hold "$LAYER/$2" "$LAYER/$3" "$4" 1001 > /tmp/sc-hold.txt 2> /tmp/sc-e.txt || { cat /tmp/sc-e.txt; fail "sc-$fs-$1-run"; }
        [ "$(tr '\n' '|' < /tmp/sc-hold.txt)" = "$5" ] || { cat /tmp/sc-hold.txt; fail "sc-$fs-$1"; }
    }
    sc_refused='hold EACCES|hold-invalid EACCES|hold-efault EFAULT|'
    schold no-exec-on-domain-answered au/s au 700 "$sc_refused"
    chmod 755 "$LAYER/au" || fail "sc-$fs-chmod-back"
    schold no-read-on-scope-answered au/s au/s 711 "$sc_refused"
    chmod 755 "$LAYER/au/s" || fail "sc-$fs-chmod-back-s"
    # the decision of 2026-12-18: read and search on every directory between D and S
    schold no-read-between-answered au/m/s2 au/m 711 "$sc_refused"
    chmod 755 "$LAYER/au/m" || fail "sc-$fs-chmod-back-m"
    "$BIN/query" "$LAYER" info | grep -q 'domains_built=0 ' || { "$BIN/query" "$LAYER" info; fail "sc-$fs-refused-scope-built-the-domain"; }
    schold hold-control au/s au/s 755 'hold 0 x|hold-invalid EINVAL|hold-efault EFAULT|'
    # search without read on D is enough (ADR-0054 section 2; review F4)
    schold search-only-domain au/s au 711 'hold 0 x|hold-invalid EINVAL|hold-efault EFAULT|'
    chmod 755 "$LAYER/au" || fail "sc-$fs-chmod-back-2"
    sc_fb0=$("$BIN/query" "$LAYER" info | sed -n 's/.*fallback_domains=\([0-9]*\).*/\1/p')
    [ -n "$sc_fb0" ] || fail "sc-$fs-info-fallback"
    # (10) a number reused by another file is not that file (review F1): gn is built by an
    # unflagged query, which looks up no file; then, behind the layer (H3), gn/s/v is removed
    # and made again, and on ext4 and XFS the new file usually takes the freed number, with
    # another generation. The index keeps the old record (home=old), which the unflagged answer
    # still names; the scoped answer's proof reaches the new inode and must leave it out
    scr gn-build root -n "$LAYER/gn" kind note home || fail "sc-$fs-gn-build"
    [ "$(sca gn-build q3)" = "s/v " ] || { cat /tmp/sc-gn-build.txt; fail "sc-$fs-gn-build-answer"; }
    sc_ino=$(stat -c %i "$LOWER/sc/gn/s/v")
    rm "$LOWER/sc/gn/s/v" && echo new > "$LOWER/sc/gn/s/v" && "$BIN/moobfs-attr" set "$LOWER/sc/gn/s/v" kind string note > /dev/null &&
        "$BIN/moobfs-attr" set "$LOWER/sc/gn/s/v" home string new > /dev/null || fail "sc-$fs-gn-remake"
    if [ "$(stat -c %i "$LOWER/sc/gn/s/v")" = "$sc_ino" ]; then
        scr gn-n root -n "$LAYER/gn" kind note home || fail "sc-$fs-gn-n"
        grep -qx 'q3 s/v old' /tmp/sc-gn-n.txt || { cat /tmp/sc-gn-n.txt; fail "sc-$fs-gn-stale-record-gone"; }
        scr gn-s root "$LAYER/gn/s" kind note home || fail "sc-$fs-gn-s"
        [ "$(grep -vc '^open ' /tmp/sc-gn-s.txt)" -eq 0 ] || { cat /tmp/sc-gn-s.txt; fail "sc-$fs-number-reused-answered"; }
        sc_gen="$sc_gen $fs: number reused, left out;"
    else
        [ "$fs" != ext4 ] || fail "sc-ext4-number-not-reused"
        sc_gen="$sc_gen $fs: number not reused, not tested;"
    fi
    # (1) invalid inputs
    "$sc_bin/scoped" errors "$LAYER" - "$LAYER/dom" "$LAYER/dom/pub" "$LAYER/dom/sec" "$LAYER/dom/f0" "$LAYER/dom/new" kind note > /tmp/sc-err.txt 2> /tmp/sc-e.txt ||
        { cat /tmp/sc-err.txt /tmp/sc-e.txt; fail "sc-$fs-errors-run"; }
    [ "$(tr '\n' '|' < /tmp/sc-err.txt)" = "$sc_errors" ] || { cat /tmp/sc-err.txt; fail "sc-$fs-errors"; }
    # (3) Landlock
    scr ll-dom 1001 -L "$LAYER/dom/pub" "$LAYER/dom" kind note home; rc=$?
    if [ $rc -eq 2 ] && grep -q 'landlock unavailable' /tmp/sc-e.txt; then
        sc_ll="Landlock not tested (no Landlock in this kernel)"
    else
        [ $rc -eq 0 ] && grep -qx 'open error EACCES' /tmp/sc-ll-dom.txt || { cat /tmp/sc-ll-dom.txt /tmp/sc-e.txt; fail "sc-$fs-landlock-dom-opened"; }
        scr ll-pub 1001 -L "$LAYER/dom/pub" "$LAYER/dom/pub" kind note home || fail "sc-$fs-landlock-pub"
        [ "$(sca ll-pub q2)" = "deep/p2 p0 p1 " ] && [ "$(grep '^q3 ' /tmp/sc-ll-pub.txt | LC_ALL=C sort | tr '\n' '|')" = "q3 deep/p2 pub|q3 p0 pub|q3 p1 pub|" ] ||
            { cat /tmp/sc-ll-pub.txt /tmp/sc-e.txt; fail "sc-$fs-landlock-scoped-answer"; }
        scr ll-pubn 1001 -n -L "$LAYER/dom/pub" "$LAYER/dom/pub" kind note home || fail "sc-$fs-landlock-pub-n"
        grep -qx 'q2 error ENOTTY' /tmp/sc-ll-pubn.txt || { cat /tmp/sc-ll-pubn.txt; fail "sc-$fs-landlock-unflagged"; }
        sc_ll="Landlock (read beneath dom/pub): dom refused, the scoped answer on dom/pub its three files and values, the unflagged one ENOTTY"
    fi
    # (4) a bind mount of the scope
    scr pub 1001 "$LAYER/dom/pub" kind note home || fail "sc-$fs-pub"
    unshare -m --propagation private sh -c "mount -o bind '$LAYER/dom/pub' /tmp/sc-bind && exec '$BIN/asuid' 1001 '$sc_bin/scoped' q /tmp/sc-bind kind note home" > /tmp/sc-bind.txt 2> /tmp/sc-e.txt ||
        { cat /tmp/sc-bind.txt /tmp/sc-e.txt; fail "sc-$fs-bind-run"; }
    cmp -s /tmp/sc-bind.txt /tmp/sc-pub.txt && [ "$(sca pub q2)" = "deep/p2 p0 p1 " ] || { cat /tmp/sc-bind.txt /tmp/sc-pub.txt; fail "sc-$fs-bind-differs"; }
    # (5) mounts below the scope, homogeneous
    scm m-pub "$LAYER/dom/pub"; scmq m-pub "p0 "
    scm m-dom "$LAYER/dom"; scmq m-dom "f0 mid/s/f pub/p0 sec/s0 sec/s1 "
    scm m-domn "$LAYER/dom" -n; scmq m-domn "f0 mid/s/f pub/deep/p2 pub/p0 pub/p1 sec/s0 sec/s1 "
    # (6) equivalence, homogeneous
    sceq root homogeneous; sceq 1001 homogeneous
    sccli root homogeneous; sccli 1001 homogeneous
    # unscoped below the domain: refused (69), and the message names --scoped
    "$BIN/moobfs" query "$LAYER/dom/pub" kind eq string note > /tmp/sc-cli.txt 2> /tmp/sc-e.txt; rc=$?
    [ $rc -eq 69 ] && [ ! -s /tmp/sc-cli.txt ] && grep -q 'queried with moobfs query --scoped' /tmp/sc-e.txt || { cat /tmp/sc-e.txt; fail "sc-$fs-cli-unscoped-hint (exit $rc)"; }
    # (7) the rename race
    echo 20000 > "$sc_param" || fail "sc-$fs-param"
    "$sc_bin/scoped" race "$LAYER/rc" 6 kind home > /tmp/sc-race.txt 2> /tmp/sc-e.txt; rc=$?
    echo 0 > "$sc_param"
    sc_r=$(cat /tmp/sc-race.txt)
    case "$sc_r" in *" foreign=0 errors=0") ;; *) cat /tmp/sc-race.txt; head -20 /tmp/sc-e.txt; fail "sc-$fs-race ($sc_r)" ;; esac
    [ $rc -eq 0 ] && ! echo "$sc_r" | grep -q ' a=0 ' || fail "sc-$fs-race-empty ($sc_r)"
    sc_race="$sc_race $fs: $sc_r;"
    # (8) unknown names (review F5): the same race with no widened window, the dentry and inode
    # caches dropped every 2 ms, and an unflagged QUERY2 on rc after each scoped paging; a
    # scoped answer gives no result without a name; unflagged_unknown counts the ones the
    # unflagged answers gave meanwhile, the case the scoped rule leaves out
    "$sc_bin/scoped" race "$LAYER/rc" 4 kind home drop > /tmp/sc-race.txt 2> /tmp/sc-e.txt; rc=$?
    sc_r=$(cat /tmp/sc-race.txt)
    case "$sc_r" in *" foreign=0 errors=0 unknown=0 unflagged_unknown="*) ;; *) cat /tmp/sc-race.txt; head -20 /tmp/sc-e.txt; fail "sc-$fs-race-drop ($sc_r)" ;; esac
    [ $rc -eq 0 ] || fail "sc-$fs-race-drop-status ($sc_r)"
    sc_drop="$sc_drop $fs: ${sc_r#race };"
    # (9) an independent oracle (review F9, ADR-0054 test 3): a random tree in the domain rnd,
    # made on the lower before this mount saw it, directories 0755 or 0711 and files 0644 or
    # 0600 at random; for every directory S of it, as root and as uid 1001, the scoped answer
    # equals moobfs-index --domain's answer on the lower, filtered by S's name and re-rooted;
    # for uid 1001, a scope it cannot open is skipped, and a refused one (a search-only
    # directory between rnd and S) must have no file of the oracle below it
    scrnd "$fs"
    # fallback: per-result checks from the scope; dom/mid search-only (review F6)
    chmod 750 "$LAYER/dom/sec" && chmod 711 "$LAYER/dom/mid" || fail "sc-$fs-chmod"
    "$BIN/query" "$LAYER" info | grep -q "fallback_domains=$((sc_fb0 + 1)) " || { "$BIN/query" "$LAYER" info; fail "sc-$fs-no-fallback"; }
    sceq root fallback; sceq 1001 fallback
    sccli root fallback; sccli 1001 fallback
    scm f-pub "$LAYER/dom/pub"; scmq f-pub "p0 "
    scm f-dom "$LAYER/dom"; scmq f-dom "f0 pub/p0 "
    umount "$LAYER" || fail "sc-$fs-umount"
    if [ $fs = ext4 ]; then
        mount -t moobfs_layer -o lower="$LOWER/sc",domain_depth=2 none "$LAYER" || fail sc-depth2-mount
        scr above root "$LAYER/dom" kind note home && grep -qx 'q2 error ENOTTY' /tmp/sc-above.txt || { cat /tmp/sc-above.txt; fail sc-above-domain-depth; }
        "$BIN/moobfs" query --scoped "$LAYER/dom" kind eq string note > /tmp/sc-cli.txt 2> /tmp/sc-e.txt; rc=$?
        [ $rc -eq 69 ] && [ ! -s /tmp/sc-cli.txt ] && grep -q 'cannot be queried scoped' /tmp/sc-e.txt || { cat /tmp/sc-e.txt; fail "sc-cli-above-domain-depth (exit $rc)"; }
        umount "$LAYER" || fail sc-depth2-umount
        mount -t moobfs_layer -o lower="$LOWER/sc",domain_depth=0 none "$LAYER" || fail sc-depth0-mount
        scr off root "$LAYER/dom/pub" kind note home && grep -qx 'q2 error EOPNOTSUPP' /tmp/sc-off.txt || { cat /tmp/sc-off.txt; fail sc-domains-off; }
        [ "$("$sc_bin/scoped" info "$LAYER")" = "scoped 0" ] || fail sc-depth0-info-flag
        "$BIN/moobfs" info --json "$LAYER" | grep -q '"scoped_queries": false' || fail sc-depth0-cli-info-flag
        # domains off: the unscoped query on the root answers by the mount-wide QUERY; the
        # scoped one is refused and does not fall back to it
        "$BIN/moobfs" query "$LAYER" kind eq string note > /tmp/sc-cli.txt 2> /tmp/sc-e.txt && [ -s /tmp/sc-cli.txt ] || { cat /tmp/sc-e.txt; fail sc-depth0-cli-control; }
        "$BIN/moobfs" query --scoped "$LAYER" kind eq string note > /tmp/sc-cli.txt 2> /tmp/sc-e.txt; rc=$?
        [ $rc -eq 69 ] && [ ! -s /tmp/sc-cli.txt ] && grep -q 'index or domains are off' /tmp/sc-e.txt || { cat /tmp/sc-cli.txt /tmp/sc-e.txt; fail "sc-depth0-cli-scoped-widened (exit $rc)"; }
        umount "$LAYER" || fail sc-depth0-umount
    fi
    rm -rf "$LOWER/sc" && umount "$LOWER" || fail "sc-$fs-cleanup"
done
rm -rf "$sc_bin" /tmp/sc-*.txt
echo "SCOPEDQUERY_PASS: on ext4, btrfs and XFS: GET_INFO sets the flag; 49 invalid-input, error-order and cursor cases give the errno of spec §4.7; a scope held without MAY_EXEC on the domain, MAY_READ on itself, or read and search on a directory between them is refused (EACCES before EINVAL, after EFAULT) and builds nothing, and search alone on the domain is enough; $sc_ll; a bind mount of the scope answers as the scope; mounts inside the scope hide their files from scoped answers (homogeneous and fallback) while the unflagged homogeneous answer keeps them (R1); $sc_eq scoped answers equal the filtered unflagged one, and $sc_cli of moobfs query --scoped (values of home included) equal moobfs query's on the domain filtered (journal 0362), and a scope below a search-only directory was refused ($sc_between times) while the unflagged answer named nothing below it; $sc_oracle scoped answers on random trees equal moobfs-index --domain's (seeds$sc_seeds); a file whose number another took behind the layer is not given in its place:$sc_gen the rename race gave no file of the other directory:$sc_race with caches dropped, no result without a name:$sc_drop above the domain depth ENOTTY, domains off EOPNOTSUPP (moobfs query --scoped: exit 69 for both, no mount-wide fallback; moobfs info shows scoped_queries)"
fi
if want checkerror; then
# ADR-0065 (issue #269, journal 0392): an operational error while a query checks a candidate. On
# ext4 (a scratch device, errors=continue) the lower sits on a dm-linear device whose table is
# reloaded live with an error segment over the directory blocks of domh/bad and domf/bad and
# over the external ACL block of acl/a/t1, found with debugfs; on btrfs and XFS (the prepared
# lowers, behind the same dm-linear) the whole device errors, and the control files and the
# domain directories are held open so that only uncached lookups fail. The lower is mounted
# again after the tree is written, caches are dropped and the lower is probed: the fault must
# reach it, except on btrfs where drop_caches does not free its metadata (6.12, journal 0392):
# there the step says so and runs case 5 only. Lowers mounted noatime: a read must not dirty
# an inode a failing device would have to write. Uid 1001 queries, through tests/scoped.c:
# (1) a scoped query on the homogeneous domain domh: QUERY2 (one page and paged one result at a
#     time), QUERY2_BATCH and QUERY3 fail with EIO, the tracepoint moobfs_query_check_error
#     says stage=lookup reported=1; a scoped query on domh/ok (the control) answers c0;
# (2) the fallback domain domf (domf/bad/sec closed through the layer), unflagged and scoped:
#     the call succeeds with ok/c0 only, the tracepoint says stage=lookup reported=0;
# (3) ext4: the mount-wide QUERY as root leaves out acl/a/t1, whose ACL cannot be read, with
#     stage=permission reported=0, and the faulted files of both domains;
# (4) no disclosure: on domf, uid 1001 asks secret=xyz, the value of the file another uid holds
#     in the closed domf/bad/sec, and secret=none, a value nothing has: identical replies
#     (results, truncation, errors) of the three ioctls, with the fault and without it;
# (5) before the fault, the stale classes stay left out without error or tracepoint: a component
#     replaced by a symbolic link on the lower (ELOOP), a tmpfs over a component (EXDEV), a
#     rename on the lower (ENOENT).
# Case 6 of the ADR (a labelling LSM, the error after its getxattr hook) is not run here: the
# suite's kernels have no labelling LSM. ENOMEM (case 7) stays with the steps faults and
# fallbackfault.
ce_bin=/tmp/ce-bin
rm -rf "$ce_bin" && mkdir -m 755 "$ce_bin" && cp "$BIN/scoped" "$ce_bin/" || fail ce-bin
# ceq <tag> <uid> <scoped q args...>: the helper's output, sorted, on one line, in /tmp/ce-<tag>.txt
ceq() {
    t=$1; u=$2; shift 2
    "$BIN/asuid" "$u" "$ce_bin/scoped" q "$@" > /tmp/ce-raw.txt 2> /tmp/ce-e.txt ||
        { cat /tmp/ce-raw.txt /tmp/ce-e.txt; fail "ce-$fs-$t-run"; }
    LC_ALL=C sort /tmp/ce-raw.txt | tr '\n' '|' > "/tmp/ce-$t.txt"
}
# cep <tag> <ioctl>: the paths one ioctl answered, sorted, on one line
cep() { tr '|' '\n' < "/tmp/ce-$1.txt" | grep "^$2 " | cut -d' ' -f2 | LC_ALL=C sort | tr '\n' ' '; }
# ceok <tag> <paths>: QUERY2, the first batch request and QUERY3 answered exactly <paths>
ceok() {
    for i in q2 batch0 q3; do
        [ "$(cep "$1" $i)" = "$2" ] || { cat "/tmp/ce-$1.txt"; echo; cat "$TR/trace"; fail "ce-$fs-$1-$i (answer: $(cep "$1" $i))"; }
    done
    ! grep -q 'error' "/tmp/ce-$1.txt" || { cat "/tmp/ce-$1.txt"; fail "ce-$fs-$1-error"; }
}
# ceeio <tag>: the three ioctls failed with EIO
ceeio() {
    for i in q2 batch q3; do
        tr '|' '\n' < "/tmp/ce-$1.txt" | grep -qx "$i error EIO" ||
            { cat "/tmp/ce-$1.txt"; echo; cat "$TR/trace"; fail "ce-$fs-$1-$i (no EIO: the error was left out)"; }
    done
}
# cetr: enable the tracepoint (and the domain releases: a domain the shrinker released would be
# built again from the failing lower, which is not what is tested), clearing the buffer; a
# module without it is noted, and the step fails on that only after case 1's reply (the
# negative round must fail on the reply)
cetr() { ce_tr=1; tr_on moobfs_query_check_error moobfs_domain_release 2>/dev/null || ce_tr=0; }
# cerel: no domain was released since cetr
cerel() { [ "$ce_tr" = 0 ] || [ "$(grep -c 'moobfs_domain_release:' "$TR/trace")" -eq 0 ] || { cat "$TR/trace"; fail "ce-$fs-$1-released"; }; }
# cetc <pattern>: tracepoint lines matching <pattern> since cetr
cetc() { if [ "$ce_tr" = 1 ]; then grep -c "moobfs_query_check_error: .*$1" "$TR/trace"; else echo 0; fi; }
# cefile <path> <uid> <kind> [secret]: a file of the lower tree with its attributes
cefile() {
    echo "$1" > "$ce_l/$1" && chown "$2:$2" "$ce_l/$1" && chmod 644 "$ce_l/$1" &&
        "$BIN/moobfs-attr" set "$ce_l/$1" kind string "$3" > /dev/null || return 1
    if [ "$3" = note ]; then "$BIN/moobfs-attr" set "$ce_l/$1" codename string "code-${1##*/}" > /dev/null || return 1; fi
    if [ -n "${4:-}" ]; then "$BIN/moobfs-attr" set "$ce_l/$1" secret string "$4" > /dev/null || return 1; fi
}
# cetable <device> <sectors> <8-sector runs to fail, sorted>...: a dm table, one segment a line
cetable() {
    d=$1; tot=$2; pos=0; shift 2
    for s in "$@"; do
        if [ "$s" -gt "$pos" ]; then echo "$pos $((s - pos)) linear $d $pos"; fi
        echo "$s 8 error"; pos=$((s + 8))
    done
    if [ "$pos" -lt "$tot" ]; then echo "$pos $((tot - pos)) linear $d $pos"; fi
}
ce_l=$LOWER/ce
ce_btrfs=
ce_where='ext4 (an error segment over two directory blocks and an ACL block), XFS (the whole device erroring)'
for fs in ext4 btrfs xfs; do
    case $fs in
    ext4) dev=$DEV_SCRATCH; ce_opts=noatime,errors=continue
          "$TOOLS/mke2fs" -q -F -t ext4 -b 4096 "$dev" || fail ce-ext4-mkfs ;;
    btrfs) dev=$DEV_BTRFS; ce_opts=noatime ;;
    xfs) dev=$DEV_XFS; ce_opts=noatime ;;
    esac
    sz=$(blockdev --getsz "$dev")
    "$TOOLS/dmsetup" create ce --table "0 $sz linear $dev 0" || fail "ce-$fs-create"
    mount -t "$fs" -o "$ce_opts" /dev/mapper/ce "$LOWER" || fail "ce-$fs-lower-mount"
    rm -rf "$ce_l" && mkdir -p "$ce_l/domh/bad" "$ce_l/domh/ok" "$ce_l/domf/bad/sec" "$ce_l/domf/ok" \
        "$ce_l/domf/sl" "$ce_l/domf/mx" "$ce_l/domf/rn" "$ce_l/domf/st" || fail "ce-$fs-mkdir"
    cefile domh/bad/t0 1001 note && cefile domh/ok/c0 1001 note && cefile domf/bad/t0 1001 note &&
        cefile domf/bad/sec/t9 1002 note xyz && cefile domf/ok/c0 1001 note ctl &&
        cefile domf/sl/s0 1001 stale && cefile domf/mx/m0 1001 stale && cefile domf/rn/r0 1001 stale &&
        cefile domf/st/k0 1001 stale || fail "ce-$fs-files"
    if [ $fs = ext4 ]; then
        # sixty named entries do not fit in the inode: the ACL goes to an external block
        mkdir -p "$ce_l/acl/a" "$ce_l/acl/ok" && cefile acl/a/t1 1001 note && cefile acl/ok/c1 1001 note || fail ce-ext4-acl-files
        ce_acl=; for i in $(seq 2001 2060); do ce_acl="${ce_acl}u:$i:r,"; done
        "$TOOLS/setfacl" -m "${ce_acl%,}" "$ce_l/acl/a/t1" || fail ce-ext4-setfacl
    fi
    if [ $fs = btrfs ]; then
        # a tree of more than one leaf: its root node stays in memory, the leaves do not; outside
        # the layer's lower directory, so that no domain of the mount needs it
        rm -rf "$LOWER/ce-fill" && mkdir "$LOWER/ce-fill" &&
            for i in $(seq 1 600); do : > "$LOWER/ce-fill/f$i" || break; done || fail ce-btrfs-fill
    fi
    find "$ce_l" -type d -exec chmod 755 {} + || fail "ce-$fs-modes"
    # mounted again: blocks written through the journal stay attached to it (jbd2's checkpoint
    # list, XFS's AIL) and drop_caches cannot free them; read back after a mount, they can go
    umount "$LOWER" && mount -t "$fs" -o "$ce_opts" /dev/mapper/ce "$LOWER" || fail "ce-$fs-lower-remount"
    # index_idle: no domain is released by the shrinker that drop_caches runs
    mount -t moobfs_layer -o lower="$ce_l",domain_depth=1,index_idle=86400 none "$LAYER" || fail "ce-$fs-mount"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=0' || fail "ce-$fs-not-homogeneous"
    # domf is built before bad/sec is closed, so that t9 stays in its partition (spec §3)
    ceq w0 1001 -n "$LAYER/domf" kind note codename
    ceok w0 'bad/sec/t9 bad/t0 ok/c0 '
    chmod 700 "$LAYER/domf/bad/sec" || fail "ce-$fs-chmod"
    "$BIN/query" "$LAYER" info | grep -q 'fallback_domains=1' || fail "ce-$fs-no-fallback"
    ce_v1all='domf/bad/sec/t9 domf/bad/t0 domf/ok/c0 domh/bad/t0 domh/ok/c0 '
    ce_v1ok='domf/ok/c0 domh/ok/c0 '
    if [ $fs = ext4 ]; then ce_v1all="acl/a/t1 acl/ok/c1 $ce_v1all"; ce_v1ok="acl/ok/c1 $ce_v1ok"; fi
    # before the fault: the whole answers (and every inode and ACL the pins keep, read once)
    ceq h0 1001 "$LAYER/domh" kind note codename
    ceok h0 'bad/t0 ok/c0 '
    # the control's scope opened once by uid 1001 before the fault: on 7.3.4 its first open on
    # btrfs failed under the fault (most likely the directory's ACL or last index, read once and
    # then kept with the inode, which the pins hold)
    ceq hc0 1001 "$LAYER/domh/ok" kind note codename
    ceok hc0 'c0 '
    ceq f0 1001 -n "$LAYER/domf" kind note codename
    ceok f0 'bad/t0 ok/c0 '
    ceq x0 1001 -n "$LAYER/domf" secret xyz codename
    ceq n0 1001 -n "$LAYER/domf" secret none codename
    cmp -s /tmp/ce-x0.txt /tmp/ce-n0.txt || { cat /tmp/ce-x0.txt; echo; cat /tmp/ce-n0.txt; fail "ce-$fs-disclosure-healthy"; }
    "$BIN/query" "$LAYER" kind eq string note > /tmp/ce-v1.txt || fail "ce-$fs-v1-healthy"
    [ "$(cut -f2 /tmp/ce-v1.txt | sed 's|^/||' | LC_ALL=C sort | tr '\n' ' ')" = "$ce_v1all" ] ||
        { cat /tmp/ce-v1.txt; fail "ce-$fs-v1-healthy-answer"; }
    # (5) stale classes, no fault: left out, no error, no tracepoint
    ceq s0 1001 -n "$LAYER/domf" kind stale codename
    ceok s0 'mx/m0 rn/r0 sl/s0 st/k0 '
    mv "$ce_l/domf/sl" "$ce_l/domf/sl.r" && ln -s sl.r "$ce_l/domf/sl" &&
        mv "$ce_l/domf/rn/r0" "$ce_l/domf/rn/r0.moved" && mount -t tmpfs none "$LAYER/domf/mx" || fail "ce-$fs-stale-setup"
    echo 3 > /proc/sys/vm/drop_caches
    cetr
    ceq s1 1001 -n "$LAYER/domf" kind stale codename
    ceok s1 'st/k0 '
    [ "$(cetc .)" -eq 0 ] || { cat "$TR/trace"; fail "ce-$fs-stale-traced (a stale path taken for an operational error)"; }
    umount "$LAYER/domf/mx" || fail "ce-$fs-stale-umount"
    # the fault
    # the control directories too: on 7.3.4 btrfs, a scoped query's open of domh/ok failed
    # under the fault while only c0 was held
    exec 5< "$LAYER/domh" 6< "$LAYER/domf" 3< "$LAYER/domh/ok/c0" 4< "$LAYER/domf/ok/c0" \
        8< "$LAYER/domh/ok" 9< "$LAYER/domf/ok" || fail "ce-$fs-pin"
    if [ $fs = ext4 ]; then exec 7< "$LAYER/acl/ok/c1" || fail ce-ext4-pin; fi
    sync
    if [ $fs = ext4 ]; then
        ce_acl=$("$TOOLS/debugfs" -R "stat /ce/acl/a/t1" /dev/mapper/ce 2>/dev/null | sed -n 's/.*File ACL: \([0-9][0-9]*\).*/\1/p')
        [ -n "$ce_acl" ] && [ "$ce_acl" -gt 0 ] || fail "ce-ext4-acl-inline (the ACL of acl/a/t1 is not in an external block)"
        ce_secs=$({ "$TOOLS/debugfs" -R "blocks /ce/domh/bad" /dev/mapper/ce; "$TOOLS/debugfs" -R "blocks /ce/domf/bad" /dev/mapper/ce; echo "$ce_acl"; } 2>/dev/null |
            tr ' ' '\n' | grep -E '^[0-9]+$' | awk '{ print $1 * 8 }' | sort -n -u)
        [ "$(echo "$ce_secs" | wc -l)" -eq 3 ] || { echo "$ce_secs"; fail "ce-ext4-blocks (expected two directory blocks and one ACL block)"; }
        # shellcheck disable=SC2086
        ce_tbl=$(cetable "$dev" "$sz" $ce_secs)
    else
        ce_tbl="0 $sz error"
    fi
    "$TOOLS/dmsetup" suspend --nolockfs ce && echo "$ce_tbl" | "$TOOLS/dmsetup" reload ce && "$TOOLS/dmsetup" resume ce ||
        { echo "$ce_tbl"; fail "ce-$fs-reload-error"; }
    # XFS frees its buffers and reclaimable inodes over several passes: drop and probe again,
    # up to ten times, until neither faulted directory can be read on the lower
    for i in 1 2 3 4 5 6 7 8 9 10; do
        echo 3 > /proc/sys/vm/drop_caches
        if ! [ -e "$ce_l/domh/bad/t0" ] && ! [ -e "$ce_l/domf/bad/t0" ]; then echo "checkerror $fs: fault reached after $i drop(s)"; break; fi
        sleep 1
    done
    ce_reached=1
    if [ -e "$ce_l/domh/bad/t0" ] || [ -e "$ce_l/domf/bad/t0" ]; then
        # btrfs on 6.12 keeps its metadata in extent buffers that drop_caches does not free (on
        # 6.12.111 the btrfs_extent_buffer slab kept its count; on 7.3.4 they are freed): the
        # lookups never reach the failing device. Elsewhere this is a failure of the step.
        [ $fs = btrfs ] || fail "ce-$fs-fault-not-effective (the lower still reads the directories)"
        ce_reached=0
        ce_btrfs=" btrfs: the fault did not reach the lookups (metadata cached), cases 1 to 4 not run there;"
    elif [ $fs = btrfs ]; then
        ce_where="$ce_where, btrfs (the whole device erroring; case 3 not run, the listing of the lower root fails first)"
    fi
    if [ "$ce_reached" = 1 ]; then
        # (1) entitled: refused with EIO
        cetr
        ceq h1 1001 "$LAYER/domh" kind note codename
        ceeio h1
        ceq h1p 1001 -l 1 "$LAYER/domh" kind note codename
        ceeio h1p
        [ "$ce_tr" = 1 ] || fail "ce-$fs-no-tracepoint (moobfs_query_check_error)"
        [ "$(cetc 'stage=lookup reported=1')" -gt 0 ] || { cat "$TR/trace"; fail "ce-$fs-h1-trace"; }
        cerel h1
        echo "checkerror $fs: case 1 refused with EIO, tracepoint: $(cetc 'stage=lookup reported=1') lookup errors reported"
        ceq hc 1001 "$LAYER/domh/ok" kind note codename
        ceok hc 'c0 '
        # (2) not entitled: left out, the administrator told
        cetr
        ceq f1 1001 -n "$LAYER/domf" kind note codename
        ceok f1 'ok/c0 '
        ceq f1s 1001 "$LAYER/domf" kind note codename
        ceok f1s 'ok/c0 '
        [ "$(cetc 'stage=lookup reported=0')" -gt 0 ] && [ "$(cetc 'reported=1')" -eq 0 ] || { cat "$TR/trace"; fail "ce-$fs-f1-trace"; }
        # (4) no disclosure
        ceq x1 1001 -n "$LAYER/domf" secret xyz codename
        ceq n1 1001 -n "$LAYER/domf" secret none codename
        cmp -s /tmp/ce-x1.txt /tmp/ce-n1.txt ||
            { cat /tmp/ce-x1.txt; echo; cat /tmp/ce-n1.txt; fail "ce-$fs-disclosure (the reply depends on the value of a file the caller may not read)"; }
        cerel f1
        echo "checkerror $fs: cases 2 and 4 answered ok/c0, tracepoint: $(cetc 'stage=lookup reported=0') lookup errors left out, $(cetc 'reported=1') reported"
        # (3) the mount-wide QUERY, as root. It lists the lower root on every call to find the
        # domains (domain_ensure_all): under a whole-device fault on btrfs that listing fails
        # before any result is checked (XFS keeps the small root directory in its inode), so
        # case 3 is not run on btrfs
        if [ $fs != btrfs ]; then
            cetr
            "$BIN/query" "$LAYER" kind eq string note > /tmp/ce-v1.txt || fail "ce-$fs-v1"
            [ "$(cut -f2 /tmp/ce-v1.txt | sed 's|^/||' | LC_ALL=C sort | tr '\n' ' ')" = "$ce_v1ok" ] ||
                { cat /tmp/ce-v1.txt "$TR/trace"; fail "ce-$fs-v1-answer"; }
            if [ $fs = ext4 ]; then
                [ "$(cetc 'stage=permission reported=0')" -gt 0 ] || { cat "$TR/trace"; fail ce-ext4-acl-trace; }
            fi
            [ "$(cetc 'reported=1')" -eq 0 ] || { cat "$TR/trace"; fail "ce-$fs-v1-trace"; }
            echo "checkerror $fs: case 3 (QUERY as root) answered $ce_v1ok tracepoint: $(cetc 'stage=lookup reported=0') lookup, $(cetc 'stage=permission reported=0') permission errors left out"
        fi
    fi
    tr_off moobfs_query_check_error
    "$TOOLS/dmsetup" suspend --nolockfs ce && "$TOOLS/dmsetup" reload ce --table "0 $sz linear $dev 0" && "$TOOLS/dmsetup" resume ce ||
        fail "ce-$fs-reload-linear"
    exec 3<&- 4<&- 5<&- 6<&- 7<&- 8<&- 9<&-
    umount "$LAYER" && umount "$LOWER" && "$TOOLS/dmsetup" remove --retry ce || fail "ce-$fs-umount"
    if [ $fs != ext4 ]; then
        mount -t "$fs" "$dev" "$LOWER" && rm -rf "$ce_l" "$LOWER/ce-fill" && umount "$LOWER" || fail "ce-$fs-cleanup"
    fi
done
rm -rf "$ce_bin" /tmp/ce-*.txt
echo "CHECKERROR_PASS:$ce_btrfs on $ce_where, with caches dropped: a scoped query on a homogeneous domain failed with EIO (QUERY2 paged and not, QUERY2_BATCH, QUERY3) and its control answered; in fallback the call succeeded without the files it could not check, unflagged and scoped, and the mount-wide QUERY as root left them out (on ext4 also a file whose ACL could not be read, stage permission); the tracepoint moobfs_query_check_error said which; a query naming another uid's value in a closed directory and one naming no value replied the same, with and without the fault; on ext4, btrfs and XFS, ELOOP, EXDEV and ENOENT stayed silent omissions (ADR-0065 cases 1 to 5)"
fi
if want queryreport; then
# ADR-0063 feature 1 (journal 0393), docs/spec-query-v2.md §4.8: MOOB_QUERY2_F_REPORT asks
# whether the domain holds files that fail the homogeneity rule, which no answer evaluates; the
# reply's out_flags carries MOOB_QUERY2_OUT_UNEVALUATED. On ext4, btrfs and XFS, through
# tests/report.c (QUERY2, a QUERY2_BATCH of a flagged and an unflagged request, QUERY3), with a
# root-owned 0755 domain dom (f0..f5 and sub/s0, 0644, kind=note; f1 also secret=xyz), a second
# domain dom2 and a team domain team (root:1001 0750, files of uid 1002 group 1001 mode 0640):
# (1) GET_INFO sets MOOB_FLAG_QUERY_REPORT; out_flags set on input is ignored and overwritten
#     (with and without the flag, in QUERY2, QUERY3 and both requests of a batch; review
#     finding F3 of 2026-12-30); invalid inputs (a reserved field, an unknown bit with the flag,
#     the flag on the mount root) give EINVAL or ENOTTY; a batch may flag one request and not
#     another; a cursor continues across the flag; a paging loop that reuses each reply as the
#     next request reads the whole answer while the bit is set;
# (2) the bit, as uid 1001 and as root, flagged and scoped (dom/sub), is clear while every file
#     passes and set, for the same answer, while one does not, for each way in and out: a chmod
#     600 and back, a named-user ACL and its removal, a chown with mode 0640 and a mode 0644, a
#     second hard link (removed, then a chmod), a rename into dom2 (dom clears, dom2 sets), an
#     unlink, the removal of the file's typed attribute; an unflagged request always replies
#     0 with the same results, and the file that fails stays out of root's answer too;
# (3) no disclosure: with f1 at 0600, uid 1001 asks secret=xyz (f1's value) and secret=none: the
#     replies are identical;
# (4) the team domain: set at its first build, and t0, t1 in no answer;
# (5) a domain in fallback (dom/sub closed through the layer) sets and clears the bit the same;
# (6) after a remount, a domain built with f1 at 0600 sets the bit at its build;
# (8) review finding F1 of 2026-12-30: a hard link whose new name is in another domain, or in a
#     domain and in none either way, and a rename of a name of a file with two names into
#     another domain, fail with EXDEV and leave no name; a link within the domain, into a
#     subdirectory, and a rename of that name within the domain, succeed and set the bit;
# (7) review finding F2 of 2026-12-30: a domain priv (root 0711, p0 0600 fails the rule) with a
#     scope priv/open (0755, o0 0644): uid 1001, who may search priv but not list it, gets
#     OUT_UNEVALUATED | OUT_UNREPORTED (3) on a flagged scoped request whatever priv holds, and
#     the same answer; root, who may list it, gets the domain's bit.
qr_bin=/tmp/qr-bin
rm -rf "$qr_bin" && mkdir -m 755 "$qr_bin" && cp "$BIN/report" "$qr_bin/" || fail qr-bin
qr_errors='q2-out-in-report 0 out=0|q2-out-in-plain 0 out=0|q2-reserved EINVAL|q2-unknown-bit EINVAL|q2-report-unknown-bit EINVAL|q2-report 0|q2-report-scoped 0|q2-report-root ENOTTY|q2-plain 0 out=0|q3-out-in 0 out=0|q3-report-unknown-bit EINVAL|batch-out-in 0|batch-out-in-written 0 0|batch-mixed 0|batch-mixed-plain-out 0|cursor-report-page1 0 truncated=1|cursor-report-to-plain 0|cursor-plain-page1 0 truncated=1|cursor-plain-to-report 0|'
qr_checks=0
qr_links=0
# qrq <tag> <uid|root> <report q args...>: the helper's output in /tmp/qr-<tag>.txt
qrq() {
    t=$1; u=$2; shift 2
    if [ "$u" = root ]; then "$qr_bin/report" q "$@" > "/tmp/qr-$t.txt" 2> /tmp/qr-e.txt
    else "$BIN/asuid" "$u" "$qr_bin/report" q "$@" > "/tmp/qr-$t.txt" 2> /tmp/qr-e.txt; fi ||
        { cat /tmp/qr-e.txt; fail "qr-$fs-$t-run"; }
}
# qrbit <tag> <0|1>: QUERY2, the flagged batch request and QUERY3 replied out=<n>, the
# unflagged batch request out=0, and nothing failed
qrbit() {
    for i in q2 batch0 q3; do
        grep -q "^$i out=$2 " "/tmp/qr-$1.txt" || { cat "/tmp/qr-$1.txt"; fail "qr-$fs-$1-$i (want out=$2)"; }
    done
    grep -q '^batch1 out=0 ' "/tmp/qr-$1.txt" || { cat "/tmp/qr-$1.txt"; fail "qr-$fs-$1-batch1-unflagged"; }
    ! grep -q ' error \|^open ' "/tmp/qr-$1.txt" || { cat "/tmp/qr-$1.txt"; fail "qr-$fs-$1-error"; }
    qr_checks=$((qr_checks + 1))
}
# qrpaths <tag>: the paths QUERY2 answered, on one line
qrpaths() { sed -n 's/^q2 out=[0-9]* count=[0-9]* truncated=[0-9]* *//p' "/tmp/qr-$1.txt"; }
# qrall <what> <0|1> [domain] [noscope]: as uid 1001 and as root, flagged, the bit is <n>; as
# uid 1001 unflagged, 0 with the same results; and, on dom unless noscope, scoped on dom/sub
qrall() {
    d=${3:-dom}
    qrq "$1-u" 1001 "$LAYER/$d" kind note && qrbit "$1-u" "$2"
    qrq "$1-r" root "$LAYER/$d" kind note && qrbit "$1-r" "$2"
    qrq "$1-n" 1001 -n "$LAYER/$d" kind note && qrbit "$1-n" 0
    [ "$(sed 's/ out=[0-9]*//' "/tmp/qr-$1-u.txt")" = "$(sed 's/ out=[0-9]*//' "/tmp/qr-$1-n.txt")" ] ||
        { cat "/tmp/qr-$1-u.txt" "/tmp/qr-$1-n.txt"; fail "qr-$fs-$1-answer-differs"; }
    if [ "$d" = dom ] && [ -z "${4:-}" ]; then
        qrq "$1-s" 1001 -s "$LAYER/dom/sub" kind note && qrbit "$1-s" "$2"
    fi
}
# qrpages <tag> <want>: report pages on dom as uid 1001 printed <want>
qrpages() {
    "$BIN/asuid" 1001 "$qr_bin/report" pages "$LAYER/dom" kind > "/tmp/qr-$1.txt" 2> /tmp/qr-e.txt ||
        { cat /tmp/qr-e.txt; fail "qr-$fs-$1-run"; }
    [ "$(cat "/tmp/qr-$1.txt")" = "$2" ] || { cat "/tmp/qr-$1.txt"; fail "qr-$fs-$1 (want $2)"; }
}
# qrlink <tag> <errno|0> <link|rename> <old> <new>: the call, under $LAYER, gave <errno|0>
qrlink() {
    t=$1; w=$2; shift 2
    g=$("$qr_bin/report" "$1" "$LAYER/$2" "$LAYER/$3") || fail "qr-$fs-$t-run"
    [ "$g" = "$1 $w" ] || { echo "$g"; fail "qr-$fs-$t (want $w)"; }
    qr_links=$((qr_links + 1))
}
# qrin <tag> <path> / qrout <tag> <path>: QUERY2 named, or did not name, <path>
qrin() { qrpaths "$1" | tr ' ' '\n' | grep -qx "$2" || { cat "/tmp/qr-$1.txt"; fail "qr-$fs-$1-missing-$2"; }; }
qrout() { ! qrpaths "$1" | tr ' ' '\n' | grep -qx "$2" || { cat "/tmp/qr-$1.txt"; fail "qr-$fs-$1-named-$2"; }; }
# qrfile <path> <owner:group> <mode> [secret]: a file of the lower tree, kind=note
qrfile() {
    echo "$1" > "$qr_l/$1" && chown "$2" "$qr_l/$1" && chmod "$3" "$qr_l/$1" &&
        "$BIN/moobfs-attr" set "$qr_l/$1" kind string note > /dev/null || return 1
    if [ -n "${4:-}" ]; then "$BIN/moobfs-attr" set "$qr_l/$1" secret string "$4" > /dev/null || return 1; fi
}
qr_l=$LOWER/qr
for fs in ext4 btrfs xfs; do
    case $fs in ext4) dev=$DEV_EXT4 ;; btrfs) dev=$DEV_BTRFS ;; xfs) dev=$DEV_XFS ;; esac
    mount -t "$fs" "$dev" "$LOWER" || fail "qr-$fs-lower-mount"
    rm -rf "$qr_l" && mkdir -p "$qr_l/dom/sub" "$qr_l/dom2" "$qr_l/team" "$qr_l/priv/open" &&
        chmod 755 "$qr_l" "$qr_l/dom" "$qr_l/dom/sub" "$qr_l/dom2" "$qr_l/priv/open" &&
        chmod 711 "$qr_l/priv" || fail "qr-$fs-mkdir"
    qrfile priv/open/o0 0:0 644 && qrfile priv/p0 0:0 600 || fail "qr-$fs-priv"
    for f in f0 f2 f3 f4 f5 sub/s0; do qrfile "dom/$f" 0:0 644 || fail "qr-$fs-files"; done
    qrfile dom/f1 0:0 644 xyz && qrfile dom2/g0 0:0 644 || fail "qr-$fs-files"
    chown 0:1001 "$qr_l/team" && chmod 750 "$qr_l/team" &&
        qrfile team/t0 1002:1001 640 && qrfile team/t1 1002:1001 640 || fail "qr-$fs-team"
    mount -t moobfs_layer -o lower="$qr_l",domain_depth=1 none "$LAYER" || fail "qr-$fs-mount"
    # (1)
    [ "$("$qr_bin/report" info "$LAYER")" = "report 1" ] || fail "qr-$fs-info"
    "$BIN/asuid" 1001 "$qr_bin/report" errors "$LAYER" "$LAYER/dom" kind > /tmp/qr-errors.txt 2> /tmp/qr-e.txt ||
        { cat /tmp/qr-e.txt; fail "qr-$fs-errors-run"; }
    [ "$(tr '\n' '|' < /tmp/qr-errors.txt)" = "$qr_errors" ] || { cat /tmp/qr-errors.txt; fail "qr-$fs-errors"; }
    # (2) and (3)
    qrall clean 0
    qrin clean-u f1
    qrpages pages-clean "pages 0 results=7 out=0"
    chmod 600 "$LAYER/dom/f1" || fail "qr-$fs-chmod"
    qrall chmod 1
    qrpages pages-chmod "pages 0 results=6 out=1"
    qrout chmod-u f1; qrout chmod-r f1
    qrq secret-xyz 1001 "$LAYER/dom" secret xyz && qrq secret-none 1001 "$LAYER/dom" secret none
    cmp -s /tmp/qr-secret-xyz.txt /tmp/qr-secret-none.txt && grep -q '^q2 out=1 count=0 ' /tmp/qr-secret-xyz.txt ||
        { cat /tmp/qr-secret-xyz.txt /tmp/qr-secret-none.txt; fail "qr-$fs-secret"; }
    chmod 644 "$LAYER/dom/f1" || fail "qr-$fs-chmod-back"
    qrall chmod-back 0
    qrin chmod-back-u f1; qrin chmod-back-r f1
    "$TOOLS/setfacl" -m u:1002:r "$LAYER/dom/f2" || fail "qr-$fs-setfacl"
    qrall acl 1
    qrout acl-r f2
    "$TOOLS/setfacl" -b "$LAYER/dom/f2" || fail "qr-$fs-setfacl-b"
    qrall acl-gone 0
    chown 1002:1002 "$LAYER/dom/f3" && chmod 640 "$LAYER/dom/f3" || fail "qr-$fs-chown"
    qrall chown 1
    chmod 644 "$LAYER/dom/f3" || fail "qr-$fs-chown-644"
    qrall chown-644 0
    qrin chown-644-u f3
    ln "$LAYER/dom/f4" "$LAYER/dom/f4b" || fail "qr-$fs-link"
    qrall link 1
    # (8)
    echo top > "$LAYER/top0" || fail "qr-$fs-top0"
    qrlink across EXDEV link dom/f3 dom2/f3x
    qrlink into-none EXDEV link dom/f3 f3x
    qrlink from-none EXDEV link top0 dom/top0
    qrlink rename-two-names EXDEV rename dom/f4b dom2/f4b
    qrlink rename-two-names-none EXDEV rename dom/f4b f4b
    [ ! -e "$LAYER/dom2/f3x" ] && [ ! -e "$LAYER/f3x" ] && [ ! -e "$LAYER/dom/top0" ] &&
        [ ! -e "$LAYER/dom2/f4b" ] && [ ! -e "$LAYER/f4b" ] && [ -f "$LAYER/dom/f4b" ] &&
        [ "$(stat -c %h "$LAYER/dom/f3")" = 1 ] || fail "qr-$fs-exdev-left-a-name"
    qrlink within-sub 0 link dom/f4 dom/sub/f4s
    qrall link-sub 1
    qrlink rename-within 0 rename dom/sub/f4s dom/f4s
    qrall link-renamed 1
    rm "$LAYER/dom/f4s" "$LAYER/top0" || fail "qr-$fs-link-cleanup"
    rm "$LAYER/dom/f4b" && chmod 644 "$LAYER/dom/f4" || fail "qr-$fs-unlink-second"
    qrall link-gone 0
    qrall dom2-built 0 dom2
    chmod 600 "$LAYER/dom/f5" || fail "qr-$fs-chmod-f5"
    qrall move-before 1
    mv "$LAYER/dom/f5" "$LAYER/dom2/f5" || fail "qr-$fs-mv"
    qrall move-dom 0
    qrall move-dom2 1 dom2
    chmod 644 "$LAYER/dom2/f5" || fail "qr-$fs-chmod-dom2"
    qrall move-dom2-644 0 dom2
    qrin move-dom2-644-u f5
    chmod 600 "$LAYER/dom/f0" || fail "qr-$fs-chmod-f0"
    qrall unlink-before 1
    rm "$LAYER/dom/f0" || fail "qr-$fs-rm"
    qrall unlink 0
    chmod 600 "$LAYER/dom/f2" || fail "qr-$fs-chmod-f2"
    qrall attr-before 1
    "$BIN/moobfs-attr" rm "$LAYER/dom/f2" kind > /dev/null || fail "qr-$fs-attr-rm"
    qrall attr-gone 0
    # (4)
    qrall team 1 team
    [ -z "$(qrpaths team-u)" ] && [ -z "$(qrpaths team-r)" ] || fail "qr-$fs-team-answered"
    # (5) dom/sub closed through the layer: dom answers with per-result checks
    chmod 750 "$LAYER/dom/sub" || fail "qr-$fs-chmod-sub"
    qrall fallback 0 dom noscope
    qrout fallback-u sub/s0; qrin fallback-r sub/s0
    chmod 600 "$LAYER/dom/f1" || fail "qr-$fs-chmod-fallback"
    qrall fallback-set 1 dom noscope
    chmod 644 "$LAYER/dom/f1" || fail "qr-$fs-chmod-fallback-back"
    qrall fallback-clear 0 dom noscope
    # (6) sub open again (else s0 fails the rule at the next build), f1 closed
    chmod 755 "$LAYER/dom/sub" && chmod 600 "$LAYER/dom/f1" || fail "qr-$fs-chmod-remount"
    umount "$LAYER" && mount -t moobfs_layer -o lower="$qr_l",domain_depth=1 none "$LAYER" || fail "qr-$fs-remount"
    qrall rebuilt 1
    chmod 644 "$LAYER/dom/f1" || fail "qr-$fs-chmod-rebuilt"
    qrall rebuilt-clear 0
    # (7)
    qrq priv-u 1001 -s "$LAYER/priv/open" kind note && qrbit priv-u 3
    qrq priv-r root -s "$LAYER/priv/open" kind note && qrbit priv-r 1
    qrq priv-n 1001 -n -s "$LAYER/priv/open" kind note && qrbit priv-n 0
    [ "$(qrpaths priv-u)" = o0 ] && [ "$(qrpaths priv-r)" = o0 ] && [ "$(qrpaths priv-n)" = o0 ] ||
        { cat /tmp/qr-priv-u.txt /tmp/qr-priv-r.txt /tmp/qr-priv-n.txt; fail "qr-$fs-priv-answer"; }
    chmod 644 "$LAYER/priv/p0" || fail "qr-$fs-chmod-p0"
    qrq priv-u2 1001 -s "$LAYER/priv/open" kind note && qrbit priv-u2 3
    qrq priv-r2 root -s "$LAYER/priv/open" kind note && qrbit priv-r2 0
    umount "$LAYER" && rm -rf "$qr_l" && umount "$LOWER" || fail "qr-$fs-cleanup"
done
rm -rf "$qr_bin" /tmp/qr-*.txt
echo "QUERYREPORT_PASS: on ext4, btrfs and XFS: GET_INFO sets MOOB_FLAG_QUERY_REPORT; 19 input, batch and cursor cases as spec §4.8 says (out_flags ignored on input and always written); a paging loop reusing each reply read the whole answer with the bit set; $qr_checks replies of QUERY2, QUERY2_BATCH and QUERY3 (uid 1001 and root, flagged, unflagged and scoped) set MOOB_QUERY2_OUT_UNEVALUATED exactly while the domain held a file failing the homogeneity rule: chmod, a named-user ACL, chown, a second hard link, a rename across domains, unlink and the removal of the typed attribute, each way; in fallback; at a team domain's first build and after a remount; unflagged replies 0 with the same results; a query naming the unreadable file's value and one naming none replied the same; a scoped caller that may search but not list the domain directory got OUT_UNEVALUATED|OUT_UNREPORTED whatever the domain held; $qr_links links and renames: across domains, into or out of none, and a name of a two-name file renamed out of its domain refused with EXDEV, within a domain done"
fi
if want pylib && ! command -v python3 > /dev/null 2>&1; then
    echo "PYLIB_SKIPPED: no python3 in this guest (the KASAN harness boots the host's root)"
elif want pylib; then
# Roadmap C5 (journal 0204): python/tests/kernel_equal.py builds a random corpus through the
# layer and compares QUERY2 and QUERY2_BATCH with the library's scan of the same directory and
# of the lower one, as root, as the domain's owner and as a team member; another uid is refused
# by both backends; a domain over index_build_work=1024 raises QueryRefused or is answered by
# the scan. -B: the repository may be read-only.
mount -t ext4 "$DEV_EXT4" "$LOWER" || fail "py-lower-mount"
rm -rf "$LOWER/py" "$LOWER/py-refusal" && mkdir -m 755 "$LOWER/py" || fail "py-mkdir"
mount -t moobfs_layer -o lower="$LOWER/py",domain_depth=1 none "$LAYER" || fail "py-mount"
python3 -B "${REPO:-.}/python/tests/kernel_equal.py" "$LAYER" "$LOWER/py" > /tmp/pylib.txt 2>&1; rc=$?
cat /tmp/pylib.txt
grep -q '^MOOBFS_PYLIB_PASS:' /tmp/pylib.txt && [ $rc -eq 0 ] || fail "pylib (python/tests/kernel_equal.py)"
# Roadmap E11 step 2 (journal 0341): the library's query forms (In, Or, more than four terms,
# Not, the ordered merge and its cursor) against a brute-force oracle, on the same mount. Under
# the sanitizer harness (SAN set by vm/kasan-guest.sh) the reduced mode: the full one added about
# 2.5 hours to this step under KASAN (journal 0341, addendum of 2026-12-15); MOOBFS_FORMS_MODE=full
# in the environment keeps the full run.
forms_mode=${MOOBFS_FORMS_MODE:-}
if [ -z "$forms_mode" ] && [ -n "${SAN:-}" ]; then forms_mode=reduced; fi
MOOBFS_FORMS_MODE=$forms_mode python3 -B "${REPO:-.}/python/tests/forms_equal.py" "$LAYER" "$LOWER/py" > /tmp/pyforms.txt 2>&1; rc=$?
cat /tmp/pyforms.txt
grep -q '^MOOBFS_FORMS_PASS:' /tmp/pyforms.txt && [ $rc -eq 0 ] || fail "pylib (python/tests/forms_equal.py)"
# ADR-0063 feature 1 (journal 0393): MOOB_QUERY2_F_REPORT through Domain, Scope and the MCP
# server, and the completion walk as the caller.
python3 -B "${REPO:-.}/python/tests/report_mounted.py" "$LAYER" > /tmp/pyreport.txt 2>&1; rc=$?
cat /tmp/pyreport.txt
grep -q '^MOOBFS_REPORT_PYLIB_PASS:' /tmp/pyreport.txt && [ $rc -eq 0 ] || fail "pylib (python/tests/report_mounted.py)"
# Journal 0387: publish(replace=True) through the layer keeps a narrower mode, owner and access
# ACL, and the user they exclude neither opens the file nor gets it from QUERY2. The MoobStore
# case needs langgraph: MOOB_PYTHON may name an interpreter that has it (else it is reported as
# not run).
"${MOOB_PYTHON:-python3}" -B "${REPO:-.}/python/tests/replace_mounted.py" "$LAYER" > /tmp/pyreplace.txt 2>&1; rc=$?
cat /tmp/pyreplace.txt
grep -q '^MOOBFS_REPLACE_PASS:' /tmp/pyreplace.txt && [ $rc -eq 0 ] || fail "pylib (python/tests/replace_mounted.py)"
umount "$LAYER" && rm -rf "$LOWER/py" "$LOWER/py-refusal" && umount "$LOWER" || fail "py-cleanup"
rmdir "$LAYER-refusal" 2>/dev/null || true
fi
if [ "$MOOB_SELFCHECK" = 1 ]; then
    sc_counts=$(cat /sys/module/moobfs_layer/parameters/selfcheck_counts)
    [ "$(sc_field differences)" -eq 0 ] || { dmesg | grep 'selfcheck:' | tail -n 10; sc_kinds; fail "selfcheck-suite ($sc_counts)"; }
    [ "$(sc_field checks)" -gt 0 ] || fail "selfcheck-suite-no-check ($sc_counts)"
    echo "SELFCHECK_SUITE_PASS: the suite ran with the self-check on: $sc_counts"
fi
rmmod moobfs_layer || fail layer-unload
"$BIN/moobfs" query /tmp kind eq string note > /dev/null 2> /tmp/e.txt; [ $? -eq 69 ] || fail cli-unloaded-status
grep -q 'module is not loaded' /tmp/e.txt || { cat /tmp/e.txt; fail cli-unloaded-message; }
# under the KASAN harness kdiag (vm/kdiag.sh) leaves out KCSAN reports with no racing access in
# the layer; the initramfs harness has no KCSAN and keeps the plain grep
if command -v kdiag > /dev/null 2>&1; then
    dmesg > /tmp/kdiag-layer.txt
    kdiag /tmp/kdiag-layer.txt 'BUG:|Oops:|^WARNING:|Kernel panic|KASAN:' || fail kernel-diagnostic-layer
elif dmesg | grep -E 'BUG:|Oops:|\] WARNING:|^WARNING:|Kernel panic|KASAN:'; then fail kernel-diagnostic-layer; fi
if [ -n "${MOOB_ONLY:-}" ]; then
    echo "MOOBFS_ONLY_PASS: steps $MOOB_ONLY (not a complete run)"
else
echo "MOOBFS_ACCEPTANCE_PASS: git, sqlite wal, memory client, dm-log-writes replay, dm-flakey"
echo "MOOBFS_LAYER_PASS: pass-through over ext4, btrfs and xfs; layer tests; typed attributes and tools; index and QUERY equal to the oracle; fsx 9000 ops each; reflink on btrfs/xfs; nolinks; unload"
fi
