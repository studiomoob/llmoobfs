# 0378 — The passthrough test's readahead check: retry the lower's DONTNEED, as the fadvise check does (issue 262)

Started: 2026-12-27, about 15:40 Brasília time (estimated). Ended: 2026-12-28, 09:51 Brasília time
(read from `TZ=America/Sao_Paulo date`). Status: **done on branch `claudiofp/readahead-race`**.
Written by Claude Code (an AI assistant) in the maintainer's session; no person reviewed it yet.
Estimated effort: S. Effort recorded: calendar time, which includes about 18 hours when the test
host could not be reached from the maintainer's machine; the work itself took about an hour.

## Goal

Issue #262: the job `Native Linux VM (Tumbleweed 7.3.8-1)` failed twice on pull request 261 in
`PT_READAHEAD` (`resident_before=512` against a limit of 409 pages), while the same job on the
same kernel passed three times on pull request 260 (`resident_before=0`). Pull request 261
changed only the Arch recipe and documentation.

## Cause

`t_fadvise()` in `tests/passthrough.c` has two steps. The fadvise step already retries
`POSIX_FADV_DONTNEED` through the layer for up to 2 s, because dropping the page cache is best
effort (journal 0338). The readahead step then empties the lower's cache through the lower itself
**once**, with no retry, and measures at once. On a busy guest some pages were not dropped yet:
in both failed runs 512 pages, a 2 MiB large folio, were resident before readahead. The failure is
a race in the test, not in the layer.

## Change

`tests/passthrough.c`: the readahead step retries the lower's `DONTNEED` every 50 ms, up to 40
tries (2 s), until at most a tenth of the pages are resident, and prints the tries
(`PT_READAHEAD pages=… resident_before=… after_readahead=… tries=…`). The pass condition is
unchanged. No change to `layer/`, the UAPI or the format.

## Evidence

On the test host (KVM, Debian's default guest kernel 6.12.111+deb13-amd64, CPUs 0-3 under the
shared VM lock), `MOOB_ONLY="ext4 btrfs xfs" make vm-test`, 2026-12-28:

- With the change (`bc3d12d0`, the same content as this branch's commit): rc 0 in 694 s;
  `PT_FADVISE_PASS tries=1` and `PT_READAHEAD_PASS` on ext4, btrfs and XFS
  (`resident_before=0`, `after_readahead` 320, 1024 and 320 of 4096 pages, `tries=1`);
  `MOOBFS_ONLY_PASS`.
- Negative round, the same clone with `.fadvise = moobl_fadvise,` removed from `layer/main.c`:
  rc 2 in 73 s; `PT_FADVISE_FAIL tries=40` (4096 pages still resident) and `PT_READAHEAD_FAIL`
  (`after_readahead=0`); `MOOBFS_VM_FAIL: passthrough-ext4`. The test still catches a layer
  that does not forward fadvise.

## Limitations

- The race was not reproduced on purpose; the runs show that the change keeps the test's power,
  not that the Tumbleweed failure cannot recur. A guest that cannot drop the lower's cache in 2 s
  still fails, as the fadvise step already does.
- Not run under KASAN: the change is in a user-space test only.

## Next step

The pull request's CI, including the Tumbleweed job; close #262 when it merges.
