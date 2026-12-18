# 0339 — `PT_FADVISE` advises again before it judges

Started: 2026-12-14, 06:39 Brasília time. Status: **done locally** on branch
`claudiofp/fadvise-retry` (from `main` `3f6fb872`), not pushed. Written by Claude Code (an AI
assistant) for the maintainer. Effort recorded: calendar time, with the effort noted at the end.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status, which read "done locally ... not pushed": **done and merged**. The pull request's four KASAN
legs (6.12.116, 7.0.14, 7.3.3, 7.3.4) passed (journal 0351), so the btrfs lockdep report did not hit
them.

## Goal

Journal 0338 found the `PT_FADVISE` check of `tests/passthrough.c` failing once in five runs of
the `xfs` step on a two-CPU s390x KASAN guest (v7.4-rc6), and leaving the same kind of residue on
7.3.4: one `POSIX_FADV_DONTNEED` left whole large folios of the lower file cached. It proposed a
retry; the maintainer approved it on 2026-12-14. Estimated effort: S (hours).

## Change

`t_fadvise()`: instead of one advice and one count, up to 40 tries 50 ms apart; each try gives
`posix_fadvise(fd, 0, 0, POSIX_FADV_DONTNEED)` on the layer descriptor again and counts the lower
file's resident pages (`mmap` and `mincore`, as before), stopping as soon as no more than
`pages / 10` stay. The verdict and its bounds are unchanged (at least half resident before, at
most a tenth after). The measurement line and the verdict line print `tries=N`. Nothing in `vm/`
reads those lines beyond the step's exit status and `PASSTHROUGH_PASS`.

Why a retry and not a wider bound: `DONTNEED` is best effort. `generic_fadvise()` drains the
local LRU cache, invalidates, and once more after `lru_add_drain_all()`; a folio that is still
referenced, dirty, under writeback or locked at that moment is kept (`mapping_evict_folio()`,
`mm/truncate.c`). Giving the advice again later lets such folios go, while a layer that does not
forward the advice leaves every page on every try. Raising the bound would accept residue the
kernel does not leave. Prior art: the same function's readahead check already polls `mincore`
40 times 50 ms apart for its reads (journal 0224).

Alternatives not taken: a wider bound (above); a `sync` or `drop_caches` before the advice (would
change what is measured: the check is that the layer's advice reaches the lower).

`docs/testing.md` (the `PASSTHROUGH_PASS` row), `CHANGELOG.md`, `docs/references.md` §86 and the
history index are updated. Section 85 and journal 0338 are on the E9 branch; the numbers follow
them.

## Tests

On the IBM LinuxONE instance (s390x, 2 vCPUs, KVM), through `vm/kasan-local.sh` with the kernels
of journal 0338 (v7.4-rc6 and 7.3.4, `vm/kasan.config`, KASAN, UBSAN, lockdep), the tree shipped
as `git archive` of this branch. `main` does not build on 7.4, so the 7.4 runs used this branch
with the `layer/` change of the E9 branch (`0c44515f`) applied on the host; the 7.3.4 run used
this branch as it is. The 7.4 pin of `kasan-local.sh` is the host-only one of journal 0338.

Runs (times BRT; `after` is the count of the last try):

| Run | Kernel | Steps | `PT_FADVISE` lines | Result |
| --- | --- | --- | --- | --- |
| 1, 06:40 to 08:22 | v7.4-rc6 | `ext4 btrfs xfs` | ext4 `after_dontneed=0 tries=1`, btrfs `0 tries=1`, xfs `0 tries=1`, each `PT_FADVISE_PASS tries=1` | `MOOBFS_KASAN_ONLY_PASS`, exit 0 |
| 2, 08:22 to 08:56 | v7.4-rc6 | `xfs` | `after_dontneed=240 tries=1`, `PT_FADVISE_PASS tries=1` | `MOOBFS_KASAN_ONLY_PASS`, exit 0 |
| 3, 08:56 to 09:30 | v7.4-rc6 | `xfs` | `after_dontneed=0 tries=1`, `PT_FADVISE_PASS tries=1` | `MOOBFS_KASAN_ONLY_PASS`, exit 0 |
| negative, 09:30 to 09:32 | v7.4-rc6, `moobl_fadvise` calling `generic_fadvise(file, ...)` (the layer's own empty mapping) instead of `vfs_fadvise()` on the lower | `xfs` | `after_dontneed=4096 tries=40`, `PT_FADVISE_FAIL tries=40` | `MOOBFS_VM_FAIL: passthrough-xfs`, exit 1, as required |
| 4, 09:32 to 10:37 | 7.3.4 | `ext4 btrfs xfs` | ext4 `128 tries=1`, btrfs `0 tries=1`, xfs `256 tries=1`, each `PT_FADVISE_PASS tries=1` | **failed**: `MOOBFS_VM_FAIL: kernel-diagnostic-layer` (below) |

Every positive run passed `PT_FADVISE` on the first try: in these eight checks the first advice
was always within the bound, so the retry was never exercised on the positive side; it is shown
working only by the negative, which made all 40 tries. The residue seen in journal 0338 (up to
416 pages) did not recur here; 240 on 7.4 and 128 and 256 on 7.3.4 are under the bound.

Run 4's failure is not in the checked code. All three lowers passed (`LAYER_LOWER_PASS` for
ext4, btrfs and XFS, `PASSTHROUGH_PASS` on ext4 and btrfs, the XFS `PT_FADVISE_PASS`), and the
suite's end-of-phase dmesg check then found a lockdep report, "WARNING: possible circular
locking dependency detected", raised by `PT_SWAPFLAG` (journal 0289) calling `swapon` on the
btrfs lower's own path: `btrfs_swap_activate()` holds the inode's `i_mmap_lock` and, through
`btrfs_exclop_finish()`, calls `sysfs_notify()`, which takes `kernfs_rwsem`; the chain closes
through an earlier `getdents` on sysfs that faulted (`mmap_lock`) and `btrfs_page_mkwrite()`. No
`moobfs_layer` frame is in it. `btrfs_swap_activate()` has the same structure in v7.4-rc6, whose
two btrfs runs (journal 0338 run 1 and run 1 here) printed no such report: lockdep reports the
cycle only when the other chain was recorded first in the same boot. Not seen in earlier
journals. Rerun twice afterwards (below).

`make checkpatch` and `make lint` on the maintainer's machine (no install): both exit 0.
`tests/passthrough.c` built with the flags of `vm/build-tests.sh` (`-static -O2 -Wall -Wextra
-Werror`) on the host: exit 0.

## Follow-up: the btrfs lockdep report on 7.3.4 (2026-12-14, 10:39 to 12:10)

Two more 7.3.4 runs on the same host and kernel, with this branch as committed, to see whether
the report recurs:

| Run | Steps | Report | `moobfs_layer` frames | Result |
| --- | --- | --- | --- | --- |
| a, 10:39 to 11:48 | `ext4 btrfs xfs` | once, at guest time 1739.9 s, in the btrfs `PT_SWAPFLAG` test | 0 | `MOOBFS_VM_FAIL: kernel-diagnostic-layer`, exit 1 |
| b, 11:48 to 12:09 | `btrfs` | at guest time 132.9 s, same test | 0 | `MOOBFS_VM_FAIL: kernel-diagnostic-layer`, exit 1 |

Both are the report of run 4: `passthrough` trying to take `&root->kernfs_rwsem` at
`kernfs_find_and_get_ns()` while holding `&ei->i_mmap_lock` taken at `btrfs_swap_activate()`;
the recorded chain goes `kernfs_rwsem` -> `sb_pagefaults` -> `i_mmap_lock` (through
`btrfs_page_mkwrite()`). `PT_SWAPFLAG_PASS` is printed after it each time. Three runs out of
three on 7.3.4 on s390x: it is reproducible there, not a one-off.

Sources read (the kernel trees of the runs, on the LinuxONE host): `btrfs_swap_activate()` in
`fs/btrfs/inode.c` takes `down_write(&BTRFS_I(inode)->i_mmap_lock)` before
`btrfs_exclop_start()` and releases it after `btrfs_exclop_finish()`, and
`btrfs_exclop_finish()` (`fs/btrfs/fs.c`; `fs/btrfs/ioctl.c` in 6.12) calls
`sysfs_notify(..., "exclusive_operation")` after dropping `super_lock`. The structure is the same
in 6.12.116, 7.0.14, 7.3.4 and v7.4-rc6 (`btrfs_exclop_finish()` is identical in 7.3.4 and
v7.4-rc6), so v7.4-rc6 carries no fix; its runs did not print the report only because the other
chain was not recorded first in those boots.

The cycle was already reported upstream: a linux-btrfs thread of July 2026, "Lockdep circular
dependency: btrfs_swap_activate() calls sysfs_notify()", with the same chain and the suggestion
to move the `sysfs_notify()` out from under `i_mmap_lock` (references §86). A merged fix was not
found. It is a btrfs report, not one about the layer: the test calls `swapon` on the lower file
itself, without the layer in the path.

Decision (maintainer, 2026-12-14): the test is not changed to avoid or filter the report; the
suite's dmesg check and the KASAN workflow's lockdep pattern keep failing on any lockdep report,
so that one from the layer is never hidden. The report is recorded here as a known upstream
btrfs report seen on 7.3.4 on s390x. The CI KASAN legs (x86-64, 6.12.116, 7.3.3, 7.3.4 and
7.0.14, the full suite with `PT_SWAPFLAG` on btrfs) have not been recorded hitting it; if one
does, this section is the explanation, and the job stays red until the run is repeated or the
upstream fix lands. No public tracking issue for now (maintainer, same day): one is opened only
if a CI KASAN leg hits the report.

Correction, same day, before publication: the first version of this journal said the
`sysfs_notify()` came through `btrfs_exclop_start()`; it comes through `btrfs_exclop_finish()`,
as read in the sources above.

## Limitations

- KASAN guests on one s390x host only; no x86-64 run, no distribution kernel, no full suite.
- A retry can hide a regression that leaves pages only on the first advice; the line's `tries`
  shows it, and the bound is unchanged.
- What holds the folios on the first advice was not traced (journal 0338).
- The retry did not fire in any positive run here (every one passed on the first try).
- The 7.3.4 runs end on a btrfs lockdep report from `PT_SWAPFLAG`'s `swapon` (above and below),
  not on this check; a clean 7.3.4 run of the whole step set was therefore not obtained on s390x.

## Next steps

- Watch the CI KASAN legs for the btrfs lockdep report; open a public tracking issue only if one
  hits it (follow-up above).
- For the maintainer: integrate on its own or with E9; the CI KASAN legs and native jobs run the
  changed test on the next pull request.

Ended: 2026-12-14, about 12:20 Brasília time (calendar time 06:39 to 12:20, about 5 h 40 min, of
which 10:40 to 12:20 the lockdep follow-up).
Effort: about 45 min on the change, the documents and the reading of the lockdep report; the rest
waiting on five KASAN runs (no kernel rebuilt). Estimate S; actual S.
