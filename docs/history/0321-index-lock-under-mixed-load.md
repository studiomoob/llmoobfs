# 0321 — The index lock under long queries mixed with writes

Started: 2026-12-06, about 06:40 Brasília time. Status: **in progress**. Branch
`claudiofp/b51-index-lock`. Written by Claude Code (an AI assistant) for the maintainer.
Effort recorded: calendar time.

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

*To be continued: the negative round, KASAN/lockdep, the W8 measurement, the
full suite.*
