# 0321 — The index lock under long queries mixed with writes

Started: 2026-12-06, about 06:40 Brasília time. Ended: 2026-12-06, about 12:00 Brasília time. Status: **done** on the branch; the pull request
awaits the maintainer. Branch
`claudiofp/b51-index-lock`. Written by Claude Code (an AI assistant) for the maintainer.
Effort recorded: calendar time.

*Note, 2026-12-18:* merged in PR #230 (`982bea01`) on 2026-12-06 at 17:13 Brasília time (journal
0322), which also records the raw archive's pre-release
`bench-evidence-2026-12-06-macmini-index-lock`. Status, which read "done on the branch; the pull
request awaits the maintainer": **done and merged**. Alternative G stays a possible later ADR.

## Goal

The second kernel change indicated by the M4 final report (journal 0317, "What this changes"):
under W8 at 100 processes, with whole-mount v1 queries in the mix, the layer's attribute set
took 10.4 ms p50, against 11 to 20 µs without the queries. The report traced it to the one
index lock per mount.

## What the code shows

`query_run()` is the only long holder of `ix->lock` for reading: one section per chunk, with up
to 256 candidates. Each candidate's path is built by `result_path()` under the lock, and the walk
within a chunk is bounded in candidates, not in entries visited. `leap_collect()` has the same
shape. Every other read section reads a few fields. Writers hold the lock briefly. The lock is
already released between chunks, and the next chunk resumes from the scan key of the last
entry visited, so where a chunk ends is free (journal 0319 moved it for checked queries).

## Prior art

btrfs (`fs/btrfs/block-group.c`, `fs/btrfs/send.c`) and f2fs (`fs/f2fs/node.c`), in Linux
6.12.116, release a read-held `rw_semaphore` when `rwsem_is_contended()` says a writer waits,
then resume from a saved key. References are in `docs/references.md`.

## Decision

[ADR-0048](../decisions/0048-query-yields-the-index-lock.md), effort M, accepted by the
maintainer on 2026-12-06 at about 08:10.

- **The change.** A query chunk ends early when a writer waits or the CPU is wanted. The check
  runs every 64 entries visited and needs at least one entry visited, so that the scan always
  moves forward.
- **Not proposed now.** A per-domain lock, RCU readers, and building result paths outside the
  section. They are alternatives B, C and G of the ADR.
- **The decision rule.** The attribute set p50 at 10 and 100 processes must fall by at least
  half. The uncontended v1 query must stay within ±5 %.

## Change (`layer/index.c`, `layer/moobl_trace.h`)

- **`query_should_yield()`.** Every `MOOBL_QUERY_YIELD_EVERY` (64) entries visited, it returns
  `need_resched() || rwsem_is_contended(&ix->lock)`.
- **`query_run()`.** The check runs at the top of the walk, once the previous entry (`seen`) has
  been handled, before the next entry is read. If it is true, the chunk ends as when its cap is
  reached: `more` is set and the resume key is copied from `seen`. Since `seen` is reset when
  the walk moves to the next partition of a v1 query, a chunk never yields before it has
  handled an entry of the partition it is in.
- **`leap_collect()`.** The same check runs after an entry of the leading run has been handled;
  the resume key is already that entry's.
- **After the lock.** A chunk that yielded calls `cond_resched()` once the lock is released, as
  btrfs does after `up_read()`.
- **Tracepoint.** `moobfs_query_chunk` gains `yielded`.
- **Unchanged.** Writers, answers, order, cursors and the UAPI. `query_sem` is held as before.

## Tests

- **Step `ixyield`** (`vm/suite.sh`, ext4, marker `IXYIELD_PASS`, row in `docs/testing.md`).
  4000 notes under `q/`; four shell loops set an attribute on 16 files under `w/`; whole-mount
  v1 queries of the notes run with the tracepoint on, up to 20 times, until a chunk shows
  `yielded=1`. Each answer must equal `moobfs-index` on the lower, and the writers must have set
  something. How long a writer waits is not judged in a VM.

Runs of the step on the test host (KVM, Debian 6.12.111 guest), `make checkpatch` clean:

- **First run.** It failed, `iy-writer-1`, and proved nothing. Each writer timed its sets with
  `date +%s%N`, which the guest's shell tools do not support. The arithmetic failed, and the
  writers ended before the first query, so no chunk yielded. The timing was removed: a VM's
  timings were never to be judged. The step now also fails when the writers set nothing.
- **Second run.** `IXYIELD_PASS: query 1 of 4000 notes beside 286 attribute sets had 21 of 30
  chunks yield the index lock; every answer equal to the oracle`. Each yielded chunk ended at
  64 candidates, `ncand=64 yielded=1`. A v1 query is checked (`check=1`), so `query_sem` was
  also released between its chunks.

- **Negative round.** The module was built with `query_should_yield()` returning false. The
  step failed as it should, `MOOBFS_VM_FAIL: iy-no-yield (20 queries beside 3239 sets, no chunk
  yielded; last query 16 chunks)`: without the check, the 4000 results took 16 full chunks.
- **KASAN, UBSAN and lockdep.** The step under `vm/kasan-local.sh` (local kernel 6.12.116):
  `IXYIELD_PASS: query 1 of 4000 notes beside 429 attribute sets had 9 of 22 chunks yield the
  index lock; every answer equal to the oracle`, then `MOOBFS_KASAN_ONLY_PASS` with no kernel
  diagnostics.

## Measurement

W8 of M4-C (`bench/m4-perf.sh`) ran twice in one session on the test host (Debian 13, bare
metal, kernel 6.12.111, CPU frequency held): with the module of `main` (`95a61be`) from 08:32 to
09:16, then with the change from 09:16 to 10:00. ext4, S3 (10 000 files), profile 8, 1, 10 and
100 processes, 30 repetitions each with a fresh `insmod`. Medians of the per-repetition p50 of
the layer, `main` against the change, with `bench/compare.py` 95 % bootstrap intervals; the
evidence is in `bench/results/2026-12-06-macmini-index-lock/`.

| Operation | 1 process | 10 processes | 100 processes |
| --- | --- | --- | --- |
| attribute set | 18.4 → 18.5 µs, no difference | 505.8 → 197.3 µs, −61.0 % [−64.8, −59.4] | 11 379.5 → 4 580.7 µs, −59.7 % [−60.7, −56.2] |
| attribute set, p95 | 33.2 → 33.4 µs | 1 920.6 → 957.2 µs, −50.2 % | 28 619.1 → 9 427.0 µs, −67.1 % |
| attribute remove | 32.0 → 32.3 µs, +0.9 % | 501.3 → 372.6 µs, −25.7 % | 69.8 → 88.6 µs, +27.0 %; p95 −42.1 % |
| read | 14.3 → 14.3 µs, +0.5 % | 19.6 → 19.7 µs, +0.6 % | 21.2 → 21.7 µs, +2.1 % |
| Q1, `kind = note` (whole mount) | 9.98 → 10.06 ms, +0.8 % | 22.6 → 22.2 ms, −1.8 % | 238.9 → 261.4 ms, +9.4 % |
| Q2, two terms | 3.34 → 3.37 ms, +0.8 % | 6.65 → 7.94 ms, +19.4 % | 60.2 → 120.8 ms, +100.5 % |
| Q3, `namespace` and `agent` | 706 → 710 µs, +0.6 % | 1.46 → 2.21 ms, +50.6 % | 17.2 → 79.9 ms, +363.9 % |
| Q4, three terms | 1.00 → 1.01 ms, +0.7 % | 1.92 → 2.82 ms, +46.3 % | 15.8 → 84.2 ms, +431.9 % |
| Q5, two terms | 1.59 → 1.61 ms, +0.9 % | 3.27 → 3.67 ms, +12.1 % | 33.7 → 67.3 ms, +99.8 % |
| Q6, prefix | 4.88 → 4.92 ms, +0.8 % | 11.1 → 10.5 ms, −5.3 % | 115.2 → 128.9 ms, +11.9 % |
| Q8, empty answer | 39.5 → 39.6 µs, no difference | 607 → 144 µs, −76.3 % | 15.5 → 5.6 ms, −63.8 % |
| Q9, `weight` exists | 7.35 → 7.42 ms, +0.9 % | 16.7 → 16.2 ms, −3.0 % | 171.0 → 195.2 ms, +14.1 % |

Q7 has no latency in either series: it matches more than 4 096 files and returns `EOVERFLOW`,
as in journal 0316.

**The decision rule is met.**
- **Attribute set.** It fell by 61.0 % at 10 processes and 59.7 % at 100. Both intervals
  exclude a fall of a half.
- **Queries at 1 process.** No uncontended v1 query moved by more than 1 % (+0.3 to +0.9 %),
  well within ±5 %.

What the numbers also show:

- **The rest of the wait.** At 100 processes the attribute set still takes 4.6 ms, against
  13.8 µs on the bare lower in the same series. Yielding shortened the sections, but with many
  queries running at once a writer still waits for the sections in progress. Alternative G
  (paths built outside the lock) and B (a lock per domain) remain the options for it. B would
  not help these whole-mount queries.
- **What the queries pay.** As the ADR expected, yielding moves the wait from the writers to the
  queries, and the selective shapes pay most. Q3 and Q4 visit many entries per result, so they
  check often and yield often. Each yield is a new chunk that queues behind the waiting writers
  for the lock. At 100 processes they took 4.6 and 5.3 times as long. The whole-mount shapes
  (Q1, Q6, Q9) took 9 to 14 % more. Q8, whose answer is empty, became faster, since it no
  longer waits behind writers that waited behind long sections.
- **Attribute remove at 100 processes.** The p50 rose from 70 to 89 µs while its p95 fell by
  42 %. The cause was not investigated.

## Limitations

- One host, one lower (ext4), one data size. btrfs and XFS were not measured with the change,
  since the walk does not depend on the lower.
- `QUERY2` on one domain beside writers was not measured, as in journal 0317.
- The interval of 64 entries was not tuned. A larger interval would cost the selective queries
  less and the writers more. The rule was met with the proposed value, so it was kept.

## Full runs and preflight

- **Full suite.** The full `make vm-test` passed on the test host (KVM, Debian 6.12.111 guest),
  with `IXYIELD_PASS` (1 of 17 chunks yielded in that run) and `FALLBACK_CHUNK_PASS` among its
  markers.
- **KASAN/lockdep.** The layer suite under KASAN, UBSAN and lockdep (local kernel 6.12.116)
  passed with no kernel diagnostics (`MOOBFS_KASAN_PASS`).
- **Preflight**, on a fresh clone of the branch: `make lint`, the tools with gcc and clang, the
  tests under ASan and UBSan, `make checkpatch`, `make static` (seven tools, six findings, all in
  the baseline), the retired-claims and site checks, and `git diff --check`.

## Effort

Estimated M (one to three days). Calendar time, from the ADR's start to the end of the batch:
about 06:40 to 12:00 on 2026-12-06, the two W8 series and the full suite included.

## Next step

The maintainer's review of the pull request. After the merge, the raw archive goes to its own
pre-release, `bench-evidence-2026-12-06-macmini-index-lock` (journal 0320). Whether to take on
alternative G for the remaining wait is a decision for a later ADR.
