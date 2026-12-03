# 0314 — G6: the gate launcher under virtme-ng (ADR-0044) and what the collector still lacks

Date: 2026-11-21. Work started at about 11:35 Brasília time; ended on 2026-12-01 at about
04:15 Brasília time. Status: **done**: G6 passed in three gate runs (gate1c, gate2c, gate3d). Branch
`claudiofp/b42-g6`. Work done by Claude Code (an AI assistant) for the maintainer.

## Goal

The next step of journal 0311: decide the launcher of the formal G6 runs, then scope what is
left before the three gate runs of protocol section 15.

## Branch

`claudiofp/b42-g6` was rebased onto `main` at `8faeab7`. The only conflicts were the ends of
`docs/history/README.md` and `docs/retired-claims.txt`, where both sides had appended; both
sides were kept. Replaying the branch's own renumbering of journals 0254–0257 to 0307–0308 left
entries for files that no longer exist in the history index, and the G6 entries after 0313;
`b6b9df5` drops the missing ones and restores the numeric order.

## G5 assets on the test host

The test host was unreachable on 2026-11-19 and 2026-11-20 (no SSH, no ping) and came back on
2026-11-21 after the maintainer powered it on (uptime 47 min at 11:38).

`manifest.json` and `venv-packages.json`, kept outside the repository since journal 0308, were
copied to `/opt/g5-0197` on the test host. Their SHA-256 are the ones pinned in
`vm/g6-libvirt-guest.py` (`e97f0d1e…`, `74ffa9c2…`). Against them, on the test host: the
dataset hash matches; the 36 model files match by hash, and the directory holds no other file;
the venv's full package list equals `venv-packages.json`.

## Decision

[ADR-0044](../decisions/0044-g6-gate-runs-under-virtme-ng.md) (accepted by the maintainer on 2026-11-21): the gate runs are
launched with virtme-ng on the test host, the way every other VM test there runs, instead of in
a libvirt guest that does not exist there. Checks that depend on libvirt are replaced. The
hostname check becomes an exclusive-host check, and the dedicated data disk becomes a new
disposable image per run. The libvirt launcher stays in the tree but no longer launches the gate.

## What the gate checker reports on the smoke

`bench/client/g6_checks.py --evidence-dir … smoke.json` on the output of the smoke of journal
0311 (`G6_CHECK_FAIL`, as expected of an exploratory run). Beyond the smoke's smaller sample, it
names what the collector does not emit yet:

- `manifest`: the pinned dataset hash and the 110 ordered G5 question IDs;
- the full sample: 110 Q1, 110 Q2 and 100 Q3 queries in the publish stage (the smoke had 8, 8
  and 4);
- the raw inventory receipts per stage, caller and path, retained in the evidence directory
  (`g6-<stage>-<uid>-<path>-inventory.json`);
- `warm_seconds` (Q1 and Q3 samples per path), `cold_first_seconds` and `memory_peak_bytes` per
  path (the smoke records a cgroup peak for the query window, not yet in that shape);
- `live_freshness_seconds`, `recovery_seconds`, `relevance` (fusion, vector and lexical against
  G5), `access_leaks`, `partial_answers` and `readable_omitted`.

The smoke's publish stage became usable 4 622 s after the start, almost all of it embedding:
the full sample will take longer per run, which bounds how many runs fit in a day.

## Launcher (ADR-0044)

- `vm/g6_guest_checks.py`: the source, G5 Python and G5 asset checks moved out of
  `vm/g6-libvirt-guest.py`, which now calls them; its behaviour is unchanged. The source check
  names the one checkout as `safe.directory`, because the virtme-ng guest runs as root over a tree
  another user owns.
- `vm/g6-gate-host.sh RUN_ID COMMIT [calibrate]`: refuses another QEMU, virtme-ng, syzkaller or fio
  process (exact process names) and a 1-minute load average of 1.0 or more; checks the commit and a
  clean tree; builds the module; creates a new 16 GiB ext4 image labelled `moobg6gate`; runs the
  guest; records `host.txt` (times, load before and after, virtme-ng and QEMU versions). A run
  that finds one of those processes after the guest ends is marked void.
- `vm/g6-gate-guest.py`: in the guest, refuses a reused output, cgroup or mount path before any
  other check, then checks root in a VM, kernel headers, cgroup v2, the source, the G5 Python and
  assets, and the disk (label, not mounted, empty but `lost+found`); writes `preflight.json`.

Runs on the test host (fresh clones of the branch):

- `pf1` at `95bdd8c`, 11:54–11:55: `G6_GATE_PREFLIGHT_OK`, module SHA-256 `b0bea6d8…`.
- Negative round: a second `pf1` (run directory exists), a wrong commit, a tracked change: each
  refused with its own reason. The first attempt of the three was refused by the load check
  instead, 1.11 just after `pf1`'s VM; they were repeated once the load fell below 0.5.
- Guest-side negative: an image labelled `moobg6gate` holding one file: `G6_GATE_REFUSED:
  disposable disk is not new`, no `preflight.json`.
- `tests/test_g6_guest_checks.py`: a changed model file, an extra model file, a changed manifest
  and a changed dataset are refused; a reused output is refused before the guest or disk checks.

## Cgroup calibration (protocol section 15.3, "Memory")

`bench/client/g6_calibrate.py`, run by the launcher's `calibrate` mode on the run's own disk:
one domain of 8 000 files, then three phases, one query each by the domain's owner in a leaf of
a private cgroup v2 tree: `build-a` (after a remount, the query in leaf A builds the index),
`warm-b` (the same query in leaf B, index built) and `build-b` (after another remount, leaf B
builds). The module allocates its index with `GFP_KERNEL_ACCOUNT` from kmalloc caches, which
`memory.stat` reports as `slab_unreclaimable`. The criterion was written before the first run:
the building leaf's `slab_unreclaimable` + `vmalloc` growth is at least 50 % of the `index_used`
growth and the other leaf's under 10 %; the warm query builds nothing and charges under 10 %.

Run `cal1` at `3ab951f`, 12:00–12:19: `G6_CALIBRATION_PASS`.

| phase | `index_used` growth | leaf A charged | leaf B charged |
| --- | --- | --- | --- |
| build-a (A builds) | 3 429 981 | 5 256 336 | 0 |
| warm-b (B queries) | 0 | -2 640 | 3 896 |
| build-b (B builds) | 3 429 981 | -2 848 | 5 252 072 |

The build charges 1.53 times `index_used` to the building cgroup, and nothing to the other; the
first leaf's charge fell to about 4 KiB after the remount freed its index. The guest exposes
`memory.peak`, `memory.stat` (with `vmalloc`) and per-leaf accounting. Negative round, offline:
`tests/test_g6_calibrate.py` makes the criterion fail a charge in the other leaf, a build that
charged nothing, a warm query that built and an index that did not grow. Evidence:
`bench/results/2026-11-21-g6-calibration/`.

## Duration, and the oracle's vector memo (D6)

Each snapshot runs a fresh oracle per uid and a fresh inventory per uid and path. Each one
embedded every file again. In the smoke (3 022 files), a stage after the publication took 38 to
48 minutes. The full sample has about 54 000 files, and one G5 pass took about five hours
(`G5_BUILD` 17 860 to 18 037 s). One gate run would take about four days, the three runs about
twelve, all of it on the exclusive test host.

The maintainer chose, on 2026-11-21, a per-run memo of content vectors for the oracle and the
inventory: protocol section 15.6, D6 (accepted). Alternatives were running the protocol as
written, or measuring a reduced run first.
- `g5_retrieval.py --vector-memo` is accepted by the oracle and the inventory only; the search and
  watch commands refuse it.
- There is one SQLite file per uid, created by the run, keyed by the SHA-256 of the text and
  bound to the model path.
- The first 25 hits of each process, and every hit in one sixty-fourth of the key space, are
  encoded again and must be byte-identical (`G6_VECTOR_MEMO_MISMATCH` otherwise).
- `tests/test_g6_vector_memo.py` covers: a stored vector is returned, hits are only partly
  re-encoded, a forged stored vector stops the process, and another model's memo is refused.

## The collector (D7, accepted)

`bench/client/g6_gate.py` follows the smoke's seven stages with the full sample and emits every
field `g6_checks.py` reads. Section 15.6 records how each remaining field is measured (D7,
proposed to the maintainer before any gate run):
- warm Q1/Q3 from a `--timed` pass per uid and path;
- live freshness from 100 new `team` memories per path (`question_id` `g6-live`), read in uid
  1001's watcher log;
- recovery from the four watchers' restarts in the watcher-restart and remount stages;
- the cold query and the memory peak as in the smoke;
- leaks and partial answers counted over every answer the run receives;
- the raw inventory files copied to `evidence/` with their hashes checked.

While the watchers build, an oracle per uid fills that uid's memo. `--trial` runs the same code
on the smoke's six instances; the checker then fails on the sample size, as it must. The
launcher gained the modes `trial` and `gate`.

## Collector trials

Each trial ran with `sh vm/g6-gate-host.sh <run> <commit> trial` on the test host, from a fresh
clone.

- **trial1** (commit d78d99b, 2026-11-21 ~12:55–13:30 BRT): stopped before the first stage.
  `g6-prime-1001` raised `sqlite3.OperationalError: unable to open database file`; the log was
  read from the run's disk image with `debugfs`. The runner's umask (077) had left the memo
  directory closed to the uids. Fixed in 73fcc31 (explicit `chmod 0755`).
- **trial2** (commit 73fcc31, 13:49–15:03 BRT): the publish snapshot (watchers, primed oracles,
  inventories) and the four warm passes completed, then the run stopped with
  `G6_GATE_FAIL live changes never reflected`. uid 1001's `applied.log` held all 100 probe
  keys on both paths, with fresh times. The cause was in the collector: it kept only log
  lines written at or after the `put` returned, and the adapter renames the file before it
  syncs the directory (`bench/client/langgraph_store.py`), so the watcher can apply a change
  before `put()` returns. The G4 runner (`bench/client/g4_mounted.py`, `e1_e3`) takes the
  first applied time without that filter. The fix keeps lines written after the `put`
  began, counts a change applied before its acknowledgment as 0 s (the checker refuses
  negative samples), and reports that count per path as `live_applied_before_ack`;
  section 15.6's D7 text says so.

- **trial3** (commit 2b1216e, 15:06–18:56 BRT, 3 h 50 min): `G6_GATE_EPISODE_COMPLETE`, all
  seven stages. The checker failed on the sample size, as a six-instance trial must, and on
  one measurement: `recovery maximum > 60s`. Measured: live freshness on the MoobFS path max
  0.44 s, 0 never reflected, 11 of 100 applied before the `put` returned (2 on the plain
  path); warm Q1/Q3 p95 0.046/0.054 s (MoobFS), 0.046/0.051 s (plain); cold first query
  0.056/0.043 s; memory peak 756/769 MB; 0 access leaks; 0 partial answers; one readable
  memory omitted in the heterogeneous stage (`team/c960da58-s000-t000`, the protocol's
  expected case). Build times: plant 428 s; publish watchers 2065–2148 s with the oracle
  priming beside them (2129–2139 s); restore watchers 1510–1521 s. All eight recovery
  samples were 101.7–102.4 s, with 0 embeddings in the restarted watchers.

### Where the recovery time went

Two diagnostic guests on copies of trial3's disk (`~/b11night/b42g/diag1`, `diag2` on the
test host; the same launcher options, not gate runs):

| Step (one process, plain path, existing cache) | Seconds |
| --- | --- |
| watcher construction (imports and model load), alone | 104.7 |
| the same with four watchers at once | 95.7–96.3 |
| first full pass with nothing to re-embed | 0.5 |
| `import sentence_transformers` from `/opt/g5-0197` (host root, 9p) | 146.0, then 107.1 |
| `import torch` from `/opt/g5-0197` | 19.3, then 16.7 |
| model load from `/opt/g5-0197` | 104.6 |
| `import sentence_transformers` from a copy on the guest's ext4 disk | 11.4, 11.5 |
| model load from that copy | 11.5, 11.7 |
| copying `/opt/g5-0197` (venv, model, data) to that disk | 403.8 |

The guest's root is 9p (`ro,msize=512000,trans=virtio`); `/opt` is an overlay over it. The
recovery samples therefore measured the 9p transport of the interpreter's packages, not the
index. Fix: the guest preflight copies the assets onto the run's disk, checks the copy's
tree against the source and runs the interpreter, package and asset-hash checks on the copy;
the calibration and the run use only the copy (ADR-0044, amendment of 2026-11-21). The
other measurements above were taken with processes started the same way and are not
re-based by this; trial4 measures all of them again.

- **trial4** (commit e19af92, 2026-11-21 19:31–21:04 BRT, 1 h 33 min): assets staged in
  467.7 s; `G6_GATE_EPISODE_COMPLETE`, all seven stages. The checker failed only on the
  sample size (Q1/Q2/Q3 counts, manifest coverage, warm sample counts), as a six-instance
  trial must. Measured: recovery 13.8–14.4 s (eight samples); live freshness max 0.45 s;
  warm Q1/Q3 p95 0.046/0.053 s (MoobFS), 0.045/0.050 s (plain); cold first query
  0.065/0.042 s; memory peak 726/722 MB; 0 access leaks; 0 partial answers; one readable
  omitted. Builds: plant 451 s; publish watchers 1709–1874 s, oracle priming 1867–1874 s;
  restore watchers 1343–1346 s. trial3 took 2 h 17 min longer, almost all of it in the
  process starts of every searcher, oracle and inventory job over 9p.

Duration of a gate run, estimated from trial4: plant, the publish build and the restore
build make up about 70 of its 93 minutes and grow with the number of memories (110
instances against 6). Scaling those linearly gives about 18 hours, an estimate only; the
first gate run measures it.

## Gate run 1

`sh vm/g6-gate-host.sh gate1 392d0b5… gate`, fresh clone, exclusive host (load 0.00 before),
2026-11-21 22:45 to 2026-11-22 14:43 BRT (15 h 58 min). All seven stages completed
(`G6_GATE_EPISODE_COMPLETE`, 340 publish queries). **The checker failed it on one bound:
`live freshness p99 > 1s`.** Every other bound passed.

| Measurement | MoobFS path | Plain path | Bound |
| --- | --- | --- | --- |
| live freshness p99 / max | 1.021 / 1.021 s | 0.670 s max (reported) | 1 s / 5 s |
| live freshness p50 / p90 | 0.094 / 0.157 s | 0.108 / 0.153 s | — |
| live, applied before the `put` returned | 7 of 100 | 6 of 100 | — |
| recovery (eight samples) | 19.4–20.0 s | | 60 s |
| warm Q1 / Q3 p95 | 0.095 / 1.034 s | 0.094 / 0.948 s | |
| cold first query | 0.445 s | 0.061 s | |
| memory peak | 999 MB | 950 MB | |
| relevance all@10, vector / lexical / fusion | 0.791 / 0.809 / 0.845 | | |

0 access leaks, 0 partial answers, one readable memory omitted in the heterogeneous stage.
Builds: plant 5409 s; publish watchers 26 526–26 848 s with the oracle priming beside them
(26 850–26 931 s); restore watchers 19 843–19 994 s.

The p99 is computed with the nearest-rank convention used since G4 (`g6_checks.percentile`,
`g5_mounted.pctl`): with 100 samples it is the largest one. The MoobFS path's samples were
under 0.26 s except three, consecutive in time: 0.85 s and 1.02 s (probes 54 and 55),
then 0.59 s (probe 68); the plain path had two, 0.67 s and 0.60 s. The bound and the
convention were fixed before the run and stay as they are; this run counts as failed.

### What stalled the watcher

Diagnostic guests on copies of gate run 1's disk (`~/b11night/b42g/diag3`, `diag4`; plain
path, both uids' watchers over copies of their caches, uid 1002 writing 1000 new `team`
memories through the adapter; not gate runs):

- diag3, the watcher as in gate run 1: p50 0.070 s, p99 0.961 s, max 1.119 s; 34 samples
  over 0.5 s, 5 over 1 s; the slow ones came in pairs about every 65 probes (indices 98/99,
  163/164, 229/230, 295/296, …), every 7.5 s.
- The watcher commits once per change in WAL mode with SQLite's defaults: synchronous FULL
  and an automatic checkpoint once the log passes 1000 pages, run by the committing thread.
  About 15 pages per change put a checkpoint every ~65 changes. SQLite's documentation
  describes exactly this ("an occasional COMMIT … to be much slower") and the remedy:
  disable the automatic checkpoint, checkpoint from a separate thread, and with
  `synchronous=NORMAL` only the checkpoint syncs.
- diag4, four variants in one guest, 1000 probes each:

| Variant | p50 | p99 | max | > 0.5 s | > 1 s |
| --- | --- | --- | --- | --- | --- |
| defaults (as in gate run 1) | 0.088 | 0.895 | 1.336 | 33 | 7 |
| `synchronous=NORMAL` | 0.020 | 0.857 | 1.795 | 22 | 2 |
| automatic checkpoint off, passive checkpoint thread every 1 s | 0.158 | 0.749 | 1.734 | 21 | 2 |
| both | 0.023 | 0.078 | 0.161 | 0 | 0 |

Change (`bench/client/g5_retrieval.py`, the watcher only; searchers and the oracle are
unchanged): `PRAGMA synchronous=NORMAL`, `PRAGMA wal_autocheckpoint=0`, and a daemon thread
with its own connection running `PRAGMA wal_checkpoint(PASSIVE)` every second. WAL stays
atomic and consistent under NORMAL; a power cut can roll back the last commits, which the
watcher's start-up full pass redoes, since it compares every file's hash with the index.
New test `tests/test_g6_watcher_checkpoint.py`: with the automatic checkpoint off, committed
pages stay in the log without the loop and reach the database file with it. Not a layer or
UAPI change. Gate run 1 stays recorded as failed.

- **trial5** (commit b3a0dbe, 2026-11-22 15:12–16:46 BRT, 1 h 34 min): episode complete; the
  checker failed only on the sample size. Live freshness on the MoobFS path p50 0.026 s,
  max 0.150 s (trial4: max 0.45 s), plain path max 0.264 s; applied before the `put`
  returned: 30 of 100 (MoobFS), 29 (plain); recovery 13.9–14.0 s; warm Q1/Q3 p95
  0.047/0.055 s; cold first query 0.056 s; memory peak 734 MB; 0 leaks, 0 partial answers.

## Next step

The maintainer accepted D7 on 2026-11-21 after trial4 (section 15.6). Gate run 1 failed on
live freshness p99; the watcher's checkpoint stall is fixed above and trial5 passed with the
fix.

On 2026-11-22 the maintainer decided that the gate restarts from zero: three new gate runs,
gate1b, gate2b and gate3b, all on commit 70d5073 (the fixed watcher), one after another,
each in a fresh clone on the Mac mini. Gate run 1 stays recorded as failed and does not count
towards the three. Alternative not taken: keep gate1's other results and rerun only live
freshness; rejected because a gate run is accepted as a whole episode on one commit.

gate1b started on 2026-11-22 at 21:55:58 UTC (clone `r1`). *Correction, 2026-11-23: an
earlier version of this line said 18:56 UTC; that was the Mac mini's local time (UTC-3).*

### gate1b: void

gate1b ended on 2026-11-23 at 09:38 UTC, void (`G6_GATE_VOID: another job ran during the run`,
guest exit 1). The other job was this project's weekly syzkaller round (the batch 11 cron, Sundays
at 23:00 local time on the Mac mini), which started about four hours into the run and ran two
2-vCPU guests next to the gate's 4-vCPU guest on the host's four cores. Under that load the
publish watchers took about 35,400 s (gate run 1: about 26,500 s), and the first publish search
of uid 1001 on MoobFS got `ETIMEDOUT` from `QUERY2` (the build deadline of ADR-0031), which the
client raised as a resource refusal with no list. Section 6 of the protocol classes a resource
error on the main corpus as an invalid environment, not a product result, and the host script
voided the run as ADR-0044 decision 3 requires. gate1b gives no evidence for or against the gate.

Change in how the runs are launched: the three gate runs, gate1c, gate2c and gate3c, run in one
chain on commit 70d5073, each in a fresh clone (`r2`, `r3`, `r4`), and each waits until the host
load is below 0.5, no QEMU guest runs and no syzkaller round runs. At about 16 hours each the
chain ends before the next weekly round (2026-11-29, 23:00 local). The chain started waiting on
2026-11-23 at about 09:50 UTC, while that week's syzkaller replay was still running. Next: the
results of gate1c, gate2c and gate3c.

### Gate run gate1c: passed

Commit 70d5073, clone `r2`, 2026-11-23 10:00:11 UTC to 2026-11-24 02:02:54 UTC (16 h 03 min),
guest exit 0, `G6_CHECK_PASS` with no problems. Only the gate's guest ran on the host.

| Measure | MoobFS | plain |
|---|---|---|
| Live freshness p99 = max (100 puts) | 0.178 s | — |
| Recovery, max of 8 | 18.6 s | — |
| Warm Q1 p95 | 0.096 s | 0.094 s |
| Warm Q3 p95 | 1.049 s | 0.938 s |
| Cold first query | 0.442 s | 0.061 s |
| Peak memory | 1,203 MB | 1,160 MB |

Relevance (all@10): vector 0.791, lexical 0.809, fusion 0.845, the same as gate run 1 on the
same sample. `readable_omitted_count` 1. Build times: plant 5,441 s; publish watchers
25,813–26,360 s; oracle priming 25,981–26,153 s; restore watchers 20,632–20,749 s.
gate2c started on 2026-11-24 at 02:04 UTC (clone `r3`).

### Gate run gate2c: passed

Commit 70d5073, clone `r3`, 2026-11-24 02:04:38 UTC to 18:23:36 UTC (16 h 19 min), guest exit 0,
`G6_CHECK_PASS` with no problems. Only the gate's guest ran on the host.

| Measure | MoobFS | plain |
|---|---|---|
| Live freshness p99 = max (100 puts) | 0.232 s | — |
| Recovery, max of 8 | 20.1 s | — |
| Warm Q1 p95 | 0.093 s | 0.093 s |
| Warm Q3 p95 | 1.008 s | 0.931 s |
| Cold first query | 0.441 s | 0.060 s |
| Peak memory | 1,209 MB | 1,164 MB |

Relevance (all@10): vector 0.791, lexical 0.809, fusion 0.845, as in gate1c.
`readable_omitted_count` 1. Build times: plant 5,353 s; publish watchers 26,045–27,003 s;
oracle priming 26,426–26,998 s; restore watchers 21,023–21,134 s. gate3c started on
2026-11-24 at about 18:25 UTC (clone `r4`).

### gate3c: void (host down), rerun as gate3d

The dedicated host stopped on 2026-11-24 at 21:50 Brasília time (00:50 UTC on 2026-11-25), about
6.5 hours into gate3c. Its journal ends without any shutdown message, and the next boot was on
2026-11-30 at 12:15: a power loss or a host hang, not a guest event. The run's `console.log` ends
after the plant (54,017 files in 5,054 s) and the three preflight queries; the result directory is
empty and no `check.json` exists. Under ADR-0044 decision 3 the run is void, not failed: it made
no measurement. No syzkaller round ran in the meantime (the host was down on 2026-11-29).

The third run was restarted from zero as gate3d on 2026-11-30 at about 15:25 UTC, in a fresh
clone (`r5`) at the same commit `70d5073`, with the same guards (load below 0.5, no other guest,
no syzkaller round). It ends before the next weekly round.

### Gate run gate3d: passed

Commit 70d5073, clone `r5`, 2026-11-30 15:25:23 UTC to 2026-12-01 07:03:55 UTC (15 h 39 min),
guest exit 0, `G6_CHECK_PASS` with no problems. Only the gate's guest ran on the host, which stayed up
through the run.

| Measure | MoobFS | plain |
|---|---|---|
| Live freshness p99 = max (100 puts) | 0.153 s | — |
| Recovery, max of 8 | 18.1 s | — |
| Warm Q1 p95 | 0.095 s | 0.091 s |
| Warm Q3 p95 | 1.030 s | 0.930 s |
| Cold first query | 0.446 s | 0.061 s |
| Peak memory | 1,208 MB | 1,165 MB |

Relevance (all@10): vector 0.791, lexical 0.809, fusion 0.845, as in gate1c and gate2c.
`readable_omitted_count` 1. Build times: plant 5,300 s; publish watchers 24,903–25,988 s;
oracle priming 24,742–25,849 s; restore watchers 19,827–19,934 s.

## Result: G6 passed

Every bound of protocol section 15.3 held in each of the three gate runs, gate1c, gate2c and
gate3d, all on commit 70d5073, each in a fresh clone and a fresh initial state on the dedicated
host. gate1 (failed on live freshness before the watcher fix), gate1b and gate3c (both void)
do not count, as decided on 2026-11-22.

| Measure (bound) | gate1c | gate2c | gate3d |
|---|---|---|---|
| Live freshness p99 (≤ 1 s) and maximum (≤ 5 s) | 0.178 s | 0.232 s | 0.153 s |
| Recovery, max (≤ 60 s) | 18.6 s | 20.1 s | 18.1 s |
| Warm Q1 p95, MoobFS (≤ 0.5 s) | 0.096 s | 0.093 s | 0.095 s |
| Warm Q3 p95, MoobFS (≤ 2.5 s) | 1.049 s | 1.008 s | 1.030 s |
| Cold first query, MoobFS (≤ 10 s) | 0.442 s | 0.441 s | 0.446 s |
| Peak memory, MoobFS (≤ 2 GiB) | 1,203 MB | 1,209 MB | 1,208 MB |
| Fusion all@10 (section 13.6 floor) | 0.845 | 0.845 | 0.845 |

What this result is and is not (protocol section 15.4 and D4): the three runs establish that the
integrated LangGraph `BaseStore` scenario over MoobFS meets the pre-registered absolute bounds on
this host and workload. They establish no speed winner: the plain path's timings are
descriptive, and the paired 30-episode comparison stays deferred. On these runs the plain path's
warm and cold first-query times were lower than the MoobFS path's, and its peak memory 43 to
45 MB lower; that is reported, not tested. The integration-burden observation (D5) is the
MoobFS path's lack of a scalar replica and its reconciliation; it has no pass condition. One
host, one kernel (Debian 6.12.111 guest), one data sample.

## Closing

Calendar time: 2026-11-21 to 2026-12-01, ten days, of which the three gate runs that count took
about 48 hours of host time and the two void runs and their waits most of the rest. Labor time
was not recorded. The ROADMAP's estimate for G6 P2 was L (a week or more).

Next step: publish the batch (rebase on `main`, lint and clang preflight, pull request with the
maintainer's approval). Then M4's final campaign under ADR-0045, which needs the dedicated host
for three to four days.

*Note, 2026-12-01:* the batch was merged into `main` as
[PR #225](https://github.com/studiomoob/llmoobfs/pull/225) (merge commit `6c8f24f`) at 14:48
Brasília time, after its 21 required checks passed, with the maintainer's approval.
