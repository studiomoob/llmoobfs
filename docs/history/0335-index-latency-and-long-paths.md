# 0335 — The index: a scheduling point inside one name, and names longer than a page

Started: 2026-12-12, 13:13 Brasília time. Ended: 2026-12-12, 13:24 Brasília time.
Status: **V2 and V3 fixed; their steps pass in a VM and their negative rounds fail as required (2026-12-12); the batch's full `make vm-test` and full KASAN/lockdep runs pass on the integrated tree (2026-12-12, journal 0334)**. Branch `claudiofp/private-fix-b`
(private for now, not pushed). Written by Claude Code (an AI agent) for the maintainer. Effort
recorded: calendar time of one AI agent's session; estimate S for each fix.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351),
with the batch. Status, which read "private for now, not pushed": **done and published**; V2 is
announced as a fix note in the release notes of `v0.7.0-experimental` (journal 0351).

## Goal

Fix two defects of `layer/index.c` that journal 0332 (E5 pilot) predicted and that its
reproducers then confirmed under KVM on ext4, btrfs and XFS lowers, as the coordinating session
reported them to this agent:

- **V2**: `domain_drop()` frees every entry of one index name in an inner loop with no
  scheduling point. 300,000 entries of one name, planted through the layer into a built domain:
  a CPU-0 real-time probe was held off 262.5 ms during the domain's release by the shrinker,
  3.1 ms in the control, limit 50 ms (`tests/walklatency.c` `plantname` and `probe`, kernel with
  voluntary preemption).
- **V3**: a write through the layer names the file's record with `dentry_path_raw()` in one page,
  while the build names it with `kasprintf()` and no bound (`scan_child()`). For a name longer
  than a page the write dropped the recorded name: a privileged `QUERY2` answered the file with
  its name (255 bytes in the reply) after the build and with an unknown name after a write
  (`tests/longpath.c`, 20 directories of 250 bytes).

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

## V3: the write path builds a name as long as the build does

### Prior art

- Linux 6.12.112, `fs/d_path.c`: `dentry_path_raw()` builds the name from the end of the
  caller's buffer under `rename_lock` and returns `-ENAMETOOLONG` when it does not fit; it never
  says how large a buffer would be needed.
- Linux 6.12.112, `security/tomoyo/realpath.c`, `tomoyo_realpath_from_path()`: for a path of
  unknown length the kernel starts with one page and doubles the buffer until the name fits.
- Linux 6.12.112, `mm/util.c`, `kvmalloc()`: `kmalloc()` first, `vmalloc()` when the slab
  allocator cannot give a larger buffer.
- Journal 0156 (R2-6): when the write path cannot build the name, the record gets no name rather
  than the old one, which a rename may have made wrong; `QUERY` then takes the dentry cache or
  answers the name as unknown.

### Decision

A helper, `ix_dentry_path()`, builds the name as `tomoyo_realpath_from_path()` does: one page
first (`kvmalloc()` of `PAGE_SIZE`, which `kmalloc()` serves, as the page before), and on
`-ENAMETOOLONG` a buffer twice as large, up to 1 MiB (`MOOBL_PATH_BUF_MAX`, about 4,000 names of
`NAME_MAX` bytes). Beyond the bound the behavior is the one before: no name. The three write-side
sites use it:

- `record_dentry_path()`: every write that updates a record, the rename hook, and the loader of
  a file without a scan name. This is the fix of V3.
- `moobl_index_unlinked()`: it compares the removed name with the recorded one; with a name it
  could not build it took them as equal and made the domain be built again. Now it compares.
- `dir_moved_prepare()`: a directory renamed during a build; without the name it made the build
  start again, and a renamed directory with a long name could make every attempt start again.

Journal 0156's choice is kept: when the name still cannot be built (no memory, or past the
bound), the record gets no name, never the old one. The bound is not the build's: the scan bounds
a domain's names to 64 components below the mount root (`MOOBL_MAX_DEPTH`, at most about 16 KiB),
which the buffer covers; the part of the index outside every domain is scanned without that bound,
and a name there past 1 MiB still gets no name after a write.

Alternatives not taken:

- `PATH_MAX` buffers: the reproducing name is about 5,000 bytes, longer than `PATH_MAX` (4,096),
  so it would not fix V3; the build records names longer than `PATH_MAX`.
- Keep the old name when the path cannot be built: wrong after a rename (journal 0156, R2-6), and
  the record cannot tell a rename from a write.
- Bound the build's names to one page instead (journal 0332 named this choice): it would make
  the two sources agree by answering such files with no name after the build too, a loss for a
  privileged whole-mount caller that has the name today; and it is a change of what the index
  answers, where the fix only makes the write path agree with the build.
- One buffer of the largest size on every call: 16 KiB or more on every write, where nearly
  every name fits a page.

Not changed, on purpose:

- `result_path()` (the name of a result from the dentry cache) keeps the query's one-page
  buffer. It runs for each candidate under the index lock, so a larger buffer would be allocated
  once per query for every query. In a domain the recorded name comes first while the domain's
  names are fresh, and the record now holds the long name; when they are stale, the domain is
  built again by the next `QUERY2`. Outside the domains a long name in memory is still answered
  from the record when the names are fresh.
- `lower_rel_path()` (two pages) and the prefix of the queried directory (`PATH_MAX`): the name of
  the queried domain directory itself, not of a result; a domain directory with a longer name is
  refused with `ENAMETOOLONG` by every query, which is consistent, not a disagreement.

Format: unchanged. The record's name lives in memory only; no on-disk structure and no UAPI field
changes, so no compatibility decision is needed.

### Test

Step `longpath`, in the full suite (`MOOB_ONLY=longpath` alone), on ext4, btrfs and XFS: the
`e5repro` reproducer's V3 part made pass/fail. `tests/longpath.c` makes `d/a…a/…/f` on the
lower, 20 directories of 250 bytes, with `user.moob.kind=v`; after the mount a privileged
`query d q2 kind eq string v` answers it (the build); `longpath` sets `kind=w` through the layer
and `query d q2 kind eq string w` must print the same line: same inode, the same 255 bytes of
name, `(truncated)`. The step also checks that the build's name has 255 bytes and is not
unknown. Marker `LONG_PATH_NAME_PASS: <fs>`; tags `lp-build-unnamed-$fs`,
`lp-write-dropped-the-name-$fs`. The tree is removed one level at a time, as the `e5repro`
step does (busybox `rm` and `cd` use paths longer than `PATH_MAX`).

Negative round: in `record_dentry_path()`, replace `ix_dentry_path(dentry, &buf)` with the one-page
call it replaced (`buf = kvmalloc(PAGE_SIZE, GFP_KERNEL_ACCOUNT)` and
`dentry_path_raw(dentry, buf, PAGE_SIZE)`); `longpath` must then fail with
`lp-write-dropped-the-name-ext4`. Reverting the other two sites does not change this test.

## Tests run here

- `make checkpatch`: clean.
- `shellcheck --shell=sh vm/suite.sh`: no new finding (two `SC1091` infos, already there).
- Not built: this Mac cannot build the module or run a VM. No step was run.

## Tests to run (VM, pending)

*Note, 2026-12-13: all run; see the VM runs above and journal 0334's batch validation.*

- `MOOB_ONLY=longpath make vm-test`, then its negative round.
- Under KASAN/lockdep: `MOOB_ONLY="longpath hookrace samedir buildmoved"` and the KASAN harness's
  fault-injection block (`MOOB_ONLY=faults`), since V3 changes the allocation in
  `record_dentry_path()`, `moobl_index_unlinked()` and `dir_moved_prepare()` from
  `__get_free_page()` to `kvmalloc()`, freed with `kvfree()`, and takes a sleeping allocation of
  up to 1 MiB under the index lock held for writing (as the page before). The R2-6 test
  (`RENAMEPATH_FAULT_PASS`) arms `failslab` and `fail_page_alloc` with a stack filter on the
  address range of `record_dentry_path`: the first failure must still land in its path buffer
  (now a `kmalloc()` of one page, a `failslab` site); if the compiler inlines
  `record_dentry_path` now, the test cannot find the symbol and fails, which would need a change
  of the test, not of the fix.

- `MOOB_ONLY=walkname make vm-test` on a kernel with voluntary preemption (Debian's 6.12 under
  KVM), then the negative round. The change keeps the locks as they were, so it needs no
  lockdep round of its own; the batch's full KASAN/lockdep run covers it (`cond_resched()` under
  a held `rw_semaphore` is the pattern the outer loop already exercises there).
- The existing `walklatency` step, which covers the outer loop.

## VM runs (2026-12-12, Brasília time)

Dedicated host (Mac mini, Debian 13, KVM), guest kernel `6.12.111+deb13-amd64`, combined branch
`claudiofp/private-fixes`.

- 13:35-13:40, `MOOB_ONLY="longpath walkname hookrace samedir buildmoved faults"` (native, not
  KASAN): rc 0; `LONG_PATH_NAME_PASS`, `WALKNAME_PASS`, `HOOK_RACE_PASS`,
  `HOOK_RACE_RENAMEOVER_PASS`, `SAMEDIR_RENAME_PASS`, `BUILD_MOVED_PASS`.
- Negative rounds, each reverting only that fix's `layer/` hunk: V2 failed with `wn-drop-latency`
  (14:15-14:18), V3 with `lp-write-dropped-the-name-ext4` (14:18-14:20), as required.
- The full KASAN/lockdep run (which holds the fault-injection block and `RENAMEPATH_FAULT`)
  started 14:20; full `make vm-test` follows. *Result, 2026-12-13:* both pass on the integrated
  tree (18:03-22:26 on 2026-12-12); details and the two failures on the way in journal 0334.

## Limitations

- The measured numbers (262.5 ms, 3.1 ms, and V3's 255 and unknown) come from the coordinating session's run of the
  reproducers; this agent did not see the logs.
- V3's long-name branch (`ix_dentry_path()` past one page) is reached only by the `longpath` step;
  the other two sites have no test with a long name (`hookrace`, `samedir` and `buildmoved` cover
  them with short names).
- The step's file count is the reproducing one; a faster host may need more files (the step then
  fails with `wn-drop-too-short` rather than passing).

## Next step

Run the steps above on the dedicated host, with their negative rounds, before the batch's pull
request.
