# ADR-0048 — A query yields the index lock to a waiting writer

Date: 2026-12-06. Status: **accepted** by the maintainer on 2026-12-06 (journal 0321). Estimated effort: M (one to three
days), the change, its suite step and the before-and-after measurement included. Estimate, not
labor time. Under [ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md), a kernel change
enters with its own accepted ADR.

## Context

The M4 final report (journal 0317, M4-C) measured W8 on ext4 at S3 (10 000 files). W8 is a mixed
load in which 10 % of the operations are whole-mount v1 queries of thousands of results. Under
it, the layer's attribute set took:

- 18 µs at 1 process, 488 µs at 10 and 10.4 ms at 100 (p99 33.6 ms);
- 11 to 20 µs from 1 to 100 processes in the same series without the queries (exploratory, 10
  repetitions);
- 7 to 14 µs on the bare lower.

Reads scaled like the bare lower's. The report named the cause as the one index lock per mount,
`ix->lock`, a `rw_semaphore`.

How the lock is held today (`layer/index.c`):

- **Writers.** Every index update (attribute set and removal, unlink, rename, link, the
  permission hooks, builds and releases) takes `ix->lock` for writing, briefly.
- **The one long reader.** `query_run()` takes it for reading once per chunk. Within a chunk it
  walks the scanned name's entries until it has gathered the chunk's cap of candidates (up to
  `MOOBL_QUERY_CHUNK`, 256) or the run ends. For each candidate, `add_candidate()` builds the
  result's path (`result_path()`), copies the scan key and, for `QUERY3`, the values. Then it
  releases the lock, checks permissions if needed, and takes it again for the next chunk.
  `leap_collect()`, the intersection plan, has the same shape. `do_get_info()`,
  `cursor_decode()` and `rename_gen()` hold it for reading over a few fields only.
- **What a section costs.** A chunk's walk is bounded by its cap in candidates, not in entries
  visited: a selective term can visit many entries per candidate. A whole-mount v1 query of
  thousands of results runs chunk after chunk of 256 candidates, each with a path built under
  the lock.
- **How a writer waits.** A Linux `rw_semaphore` makes a writer wait for the readers that hold
  the lock, and readers that arrive while a writer waits normally queue behind it
  (`kernel/locking/rwsem.c`). So the writer's wait is the remainder of
  the current read sections. With several queries running, writers queue behind one another
  for that time.

The lock is already released between chunks, and a chunk resumes from the scan key of the last
entry it visited (`struct moobl_resume`). The answer of a query that spans several chunks was
never a snapshot: keyset paging allows a key changed between chunks to be seen twice or not at
all (spec-query-v2 §4.1, pagination; `docs/testing.md`, `QUERY2_RACE_PASS`). Where a chunk ends is
therefore free; journal 0319 already moved it for checked queries.

### Prior art

The kernel releases a long-held read lock when a writer waits, saves its position and resumes:

- **btrfs, Linux 6.12.116.** `load_extent_tree_free()` in `fs/btrfs/block-group.c` caches free
  space by walking the extent tree under `commit_root_sem` for reading. Between leaves it
  checks `need_resched() || rwsem_is_contended(&fs_info->commit_root_sem)`. When either is true
  it releases the path and the semaphore, calls `cond_resched()`, takes the semaphore again and
  resumes from the saved key. `send.c` does the same in its tree comparison loop.
- **f2fs.** `f2fs_get_node_info()` in `fs/f2fs/node.c` gives up `nat_tree_lock` and retries
  when `f2fs_rwsem_is_contended()` says the checkpoint waits for it.
- **The primitive.** `rwsem_is_contended()` (`include/linux/rwsem.h`) is true when the
  semaphore's wait list is not empty. The mm layer wraps it as `mmap_lock_is_contended()`. For
  `rwlock_t` the scheduler offers `cond_resched_rwlock_read()`, which has no `rw_semaphore`
  counterpart.

## Decision

1. **A chunk ends early when a writer waits.** In the walk of `query_run()` and in
   `leap_collect()`, after every `MOOBL_QUERY_YIELD_EVERY` entries visited (64 proposed), the
   query checks `need_resched() || rwsem_is_contended(&ix->lock)`. If either is true, the chunk
   ends as if it had reached its cap. The query keeps the candidates gathered so far, saves the
   resume key of the last entry visited and marks the query as not exhausted. It then releases
   the lock, handles those candidates as usual and starts the next chunk.
2. **Progress.** A chunk yields only after it has visited at least one entry. The resume key
   therefore moves forward at every chunk, and a stream of writers cannot hold a query in
   place.
3. **Observability.** The `moobfs_query_chunk` tracepoint gains a `yielded` field, true when the
   chunk ended because of contention or rescheduling.
4. **Unchanged.** Answers, order, cursors, limits and the UAPI do not change. Only where a
   chunk ends moves, as in journal 0319. Writers are not changed.

### Decision rule

W8, ext4, S3, profile 8, at 1, 10 and 100 processes, 30 repetitions, `main` and the change in one
session, `bench/compare.py`:

- **Accepted as sufficient** when the layer's attribute set p50 at 10 and at 100 processes falls
  by at least half, with an interval that excludes it, and the v1 query p50 at 1 process shows
  no difference beyond ±5 %. The query's p50 at 100 processes is reported, whatever it is,
  since yielding moves the wait from the writers to the queries.
- **Not sufficient** when the attribute set does not fall by half. The cause is then not only
  the length of read sections. The next step is alternative B or G below, in its own ADR, with
  the W8 trace of section lengths as evidence.

### Tests

- **A suite step, `ixyield`.** As root on ext4, a whole-mount v1 query of several thousand
  results runs while another process sets attributes in a loop, with the tracepoint on.
  - At least one chunk must end with `yielded=1`.
  - The answer must equal `moobfs-index` for the files not touched by the writer.
  - How long a writer waits is not judged there: a VM's timings are not a measurement.
- **A negative round.** Built without the check, the step shows no yielded chunk and fails.
- **KASAN and lockdep.** The step runs under them at once, since locking is touched, and the
  full suite runs once per batch.

## Alternatives

- **A. Do nothing; keep the limit documented.** That is the current state (README, "Where it
  loses or costs"). Rejected if the change above meets its rule, since it is small and local.
- **B. One lock per domain.** Splitting `ix->lock` would isolate a domain's writers from
  queries on other domains. It would not help a whole-mount v1 query, which walks every domain
  and is the case measured. The name tree is one tree for all domains (`ix->names`, keyed by
  name, domain and partition), and renames across domains would need a lock order. Effort L.
  Kept for later, if B's case (`QUERY2` on one domain beside writers on others) is measured to
  matter.
- **C. Readers under RCU.** The index is made of `rb_tree`s, which cannot be walked under RCU
  while they are rebalanced. A latched tree (`include/linux/rbtree_latch.h`) doubles every node;
  the maple tree means rewriting the index. Effort L or more, for a cost this ADR may remove at
  effort M.
- **D. A smaller fixed chunk for v1.** Cutting 256 to 32 shortens every section by about 8,
  contended or not. It costs every query its per-chunk overhead even when no writer waits, and
  does not bound the entries visited per candidate. The check of decision 1 costs one read of a
  list head per 64 entries when nobody waits.
- **E. Writers queue their updates and apply them later.** That would keep writers off the
  lock but would let a query miss a value its caller has just written. The index's value is
  current for every change made through the layer (spec-query-v2 §4.6, "What a value
  means"). Rejected.
- **F. Writers take the lock with a trylock and fall back.** An index update cannot be skipped
  ([ADR-0016](0016-failed-index-update-rebuilds-its-domain.md): a failed update rebuilds
  the domain). A fallback would turn contention into
  rebuilds. Rejected.
- **G. Build result paths outside the section.** `result_path()` runs under the lock for each
  candidate. The dentry it pins (`c->held`) could be formatted after the lock is released,
  which would shorten every section. It changes how a renamed file's name is read, so it needs
  its own review. Kept as the next step if decision 1 is not sufficient.

## Compatibility

No UAPI, format or mount option changes. The tracepoint gains a field. Tracepoints are not a
stable interface of this module, and they are readable by root only (journal 0102).

## References

`fs/btrfs/block-group.c`, `fs/btrfs/send.c`, `fs/f2fs/node.c`, `include/linux/rwsem.h` and
`include/linux/rbtree_latch.h` in Linux 6.12.116, listed in `docs/references.md`.

## Outcome

*2026-12-06 (journal 0321):* the rule was met. Under W8 the attribute set p50 fell by 61.0 % at
10 processes and 59.7 % at 100 (11.4 → 4.6 ms); uncontended v1 queries moved by less than 1 %.
At 100 processes the selective queries took up to 5.3 times as long, the whole-mount ones 9 to
14 % more. The remaining wait at 100 processes is the case for alternative G.

### Note of 2026-12-09 (journal 0323)

The independent review of journal 0323 (finding R1) found two walks that the implementation left
without the check, although decision 1 names `leap_collect()`:
- the lockstep walk that picks the shortest run of the equality plan, before any entry is
  handled;
- in v1, the hop to the next partition of the same name, when a partition has no entry in range.

Both now check. In the lockstep walk, when a writer waits, the first run leads and the chunk ends
with no candidate; the lead is kept for the next chunk, so the query still moves forward
(decision 2), and the answer does not depend on which run leads. After a hop, the new partition
is already saved in the resume state, so the chunk may end there. `ixyield` now also runs
`QUERY2`, `QUERY3` and the equality plan.
