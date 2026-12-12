# 0335 — The index: a scheduling point inside one name, and names longer than a page

Started: 2026-12-12, 13:13 Brasília time. Ended: 2026-12-12, END Brasília time.
Status: **V2 fixed and its test written; VM runs pending**. Branch `claudiofp/private-fix-b`
(private for now, not pushed). Written by Claude Code (an AI agent) for the maintainer. Effort
recorded: calendar time of one AI agent's session; estimate S for each fix.

## Goal

Fix two defects of `layer/index.c` that journal 0332 (E5 pilot) predicted and that its
reproducers then confirmed under KVM on ext4, btrfs and XFS lowers, as the coordinating session
reported them to this agent:

- **V2**: `domain_drop()` frees every entry of one index name in an inner loop with no
  scheduling point. 300,000 entries of one name, planted through the layer into a built domain:
  a CPU-0 real-time probe was held off 262.5 ms during the domain's release by the shrinker,
  3.1 ms in the control, limit 50 ms (`tests/walklatency.c` `plantname` and `probe`, kernel with
  voluntary preemption).

Each fix gets a regression test that prints a `_PASS` marker only when the fix is present, as a
`vm/suite.sh` step.

## Who reviewed

No person reviewed the change. It was written and checked by an AI agent (Claude Code) launched
by the coordinating session.

## V2: a scheduling point between the entries of one name

### Prior art

- The walk itself: `domain_drop()` already calls `cond_resched()` once per name (review item 6,
  journal 0120), and `moobl_index_destroy()` once per inode; the step `walklatency` (journal
  0289) measured both with one entry per name, so the inner loop was never long.
- Linux 6.12.112, `kernel/sched/core.c` `__cond_resched()` and `include/linux/sched.h`
  `cond_resched()`: a scheduling point that may sleep, so it is allowed under a sleeping lock
  (a mutex or a semaphore) and forbidden under a spinlock or inside an RCU read section of a
  non-preemptible kernel. Linux 6.12.112, `fs/inode.c` (`evict_inodes()`, `invalidate_inodes()`):
  where the walk holds a spinlock, the kernel drops it before `cond_resched()`.

### Decision

One `cond_resched()` after each entry freed in the inner loop. The context is the one the outer
loop's `cond_resched()` already runs in: `ix->lock` (a `rw_semaphore`) held for writing, with
`memalloc_nofs_save()`; `entry_free()` and `inode_rec_put_if_empty()` take no spinlock and leave
no RCU read section open (a record is freed with `kfree_rcu()`). The tree cannot change under
the walk: every writer takes the same semaphore, and `cond_resched()` does not release it. The
callers (`domain_takedown()`, from `domain_release()` for the shrinker and the budget, from
`domain_reap()` for a removed directory's record and from a stale rebuild in
`domain_ensure_dom()`; and the build's failure path in `domain_ensure_dom()`) all reach the
existing outer `cond_resched()` first, so no new context is introduced.

Alternatives not taken:

- Yield every N entries: `cond_resched()` costs a flag test when nothing waits, so batching
  saves nothing measurable and adds a constant to calibrate.
- Free the entries on a private list outside the lock (as the kernel does when it holds a
  spinlock): not needed under a semaphore, and the entries are reached from three structures
  (the name's tree, the inode's list, the budget's charge) that must change together.

The semaphore stays held for writing across the scheduling point, as in the outer loop: the walk
lets other tasks run on the CPU, not other users of the index; queries of the mount still wait
for the release, as before.

### Test

Step `walkname` (`MOOB_ONLY=walkname`, optional: it formats the scratch disk). It plants
300,000 empty files through the layer into a built domain, each with `user.moob.one`, 5,000 at a
time, with a query after each batch so that the shrinker leaves the domain (`index_idle=30`);
then `drop_caches` while the domain is in use (the control, which must stay under the limit) and,
after `index_idle`, `drop_caches` again, which releases the domain through `domain_drop()`. Exit
of `walklatency probe` 0 prints `WALKNAME_PASS`; anything else fails (`wn-drop-latency`,
`wn-drop-too-short`, `wn-control-over-the-limit`). On a kernel with full, lazy or RT preemption
the probe cannot tell, and the step fails with `wn-forced-preemption` instead of passing. Limits
from `MOOB_WALKLAT` (fields 3 and 4, default 50 ms and 100 ms); the file count is the one that
reproduced V2. The step is the `e5repro` reproducer's V2 part made into a pass/fail test.

Negative round: remove the new `cond_resched()` of the inner loop of `domain_drop()` (the hunk
of this commit in `layer/index.c`); `walkname` must then fail with `wn-drop-latency`.

## Tests run here

- `make checkpatch`: clean.
- `shellcheck --shell=sh vm/suite.sh`: no new finding (two `SC1091` infos, already there).
- Not built: this Mac cannot build the module or run a VM. No step was run.

## Tests to run (VM, pending)

- `MOOB_ONLY=walkname make vm-test` on a kernel with voluntary preemption (Debian's 6.12 under
  KVM), then the negative round. The change keeps the locks as they were, so it needs no
  lockdep round of its own; the batch's full KASAN/lockdep run covers it (`cond_resched()` under
  a held `rw_semaphore` is the pattern the outer loop already exercises there).
- The existing `walklatency` step, which covers the outer loop.

## Limitations

- The measured numbers (262.5 ms, 3.1 ms) come from the coordinating session's run of the
  reproducers; this agent did not see the logs.
- The step's file count is the reproducing one; a faster host may need more files (the step then
  fails with `wn-drop-too-short` rather than passing).

## Next step

Run the steps above on the dedicated host, with their negative rounds, before the batch's pull
request.
