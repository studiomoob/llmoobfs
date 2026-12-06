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

## Proposal

[ADR-0048](../decisions/0048-query-yields-the-index-lock.md), proposed, effort M.

- **The change.** A query chunk ends early when a writer waits or the CPU is wanted. The check
  runs every 64 entries visited and needs at least one entry visited, so that the scan always
  moves forward.
- **Not proposed now.** A per-domain lock, RCU readers, and building result paths outside the
  section. They are alternatives B, C and G of the ADR.
- **The decision rule.** The attribute set p50 at 10 and 100 processes must fall by at least
  half. The uncontended v1 query must stay within ±5 %.

*To be continued: the maintainer's decision on ADR-0048, then the change, its step `ixyield`, a
negative round, KASAN/lockdep and the W8 measurement.*
