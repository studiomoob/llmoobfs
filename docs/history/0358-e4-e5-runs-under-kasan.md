# 0358 — E4 and E5 closed: the multi-mode harness and the E5 reproducers on x86-64 under KASAN

Started: 2026-12-18, 15:48 Brasília time. Ended: 2026-12-18, 21:40 Brasília time (both read from `date`).
Status: **done: E4 passes on ext4, btrfs and XFS on x86-64 under KVM and under KASAN/lockdep, every difference listed, and its negative round fails as required; the five E5 candidates reproduce under KASAN/lockdep on the tree before their fixes and none reproduces on the current tree. No new finding.** Branch `claudiofp/b57-e4e5`, from `4c6ba877`. Written by Claude Code (an AI
assistant, a subagent of the coordinating session) for the maintainer. Effort recorded: calendar
time, most of it waiting for the shared host's VM lock; the roadmap estimates are M for E4 and M
for the E5 pilot. No change to `layer/`, `include/` or the on-disk format.

## Goal

Close roadmap items E4 (multi-mode harness, journal 0331) and E5 (execution-validated bug
hunting pilot, journal 0332), both "no layer/". E4: run the harness in a VM on ext4, btrfs and
XFS and triage every difference. E5: run each candidate's reproducer under KASAN/lockdep on 6.12,
as the roadmap's rule asks ("a candidate counts only with a reproducer under KASAN in a VM"), and
classify it.

## State found before the runs

The records were further along than the status lines of journals 0331 and 0332 say:

- **E4.** Journal 0331 records a first run on s390x (2026-12-12): ext4 and btrfs passed, XFS
  failed on directory sizes, a layer defect fixed in `moobl_getattr()` (`ba71cb7b`). The step is
  in the default step list of `vm/suite.sh`, so the full `make vm-test` of 2026-12-12 (journal
  0334) and the full `make vm-test` and full KASAN run of 2026-12-17 (journal 0345, addendum)
  ran it; neither journal names `MULTIMODE_PASS` among its markers, and no journal records the
  negative round of the `getattr` fix that `CHANGELOG.md` (v0.7.0 section) states.
- **E5.** All five candidates of journal 0332 given reproducers (V1, V2, V3 and the two then-private P1, P2) were
  reproduced by step `e5repro` (`vm/suite-e5repro.sh`) on the dedicated host under KVM, with the
  host's Debian kernel `6.12.111+deb13-amd64`, not under KASAN; each was then fixed with a
  regression test and a negative round (journals 0334 and 0335), the fixes passed the batch's
  full KASAN runs, and P1/P2 were disclosed (advisory GHSA-hprj-f5m6-vr5j, journal 0351). What
  was missing for the roadmap's rule is a reproducer run under KASAN.

So this round re-runs E4 on x86-64, adds its negative round, and runs the E5 reproducers under
KASAN on the tree without the fixes (where they must reproduce) and with them (where they must
not).

## Method

Host: the dedicated Mac mini (x86-64, Debian 13, KVM), shared with other agents; every VM under
`flock ~/hostvm.lock`, 2 vCPUs, at most 3 GiB, in `~/b57e4e5`. Trees shipped with `git archive`:

- **A**: `4c6ba877` (current `main`), unchanged.
- **B**: A with `layer/` replaced by `layer/` of `dd0dffd2`, the last commit before the fixes of
  journals 0334, 0335 and 0331 (`517ab394^`); `include/` and `common/` are the same in both. Only
  on the host, never committed.
- **C**: A with only `ba71cb7b`'s hunk in `layer/main.c` reversed (`patch -R`): the two lines
  that take `stat->size` from the lower's `getattr`. Only on the host, never committed.

Commands (from each tree's root, `PATH=$HOME/.venv-vng/bin:$PATH`):

```sh
MOOB_VM_KVM=1 MOOB_VM_MEM=3G MOOB_ONLY="multimode e5repro" make vm-test            # A-kvm
MOOB_ONLY="multimode e5repro" sh vm/kasan-local.sh                                # A-kasan
MOOB_ONLY=multimode sh vm/kasan-local.sh                                          # C-kasan
MOOB_VM_KVM=1 MOOB_VM_MEM=3G MOOB_ONLY=e5repro make vm-test                       # B-kvm
MOOB_ONLY=e5repro sh vm/kasan-local.sh                                            # B-kasan, planned, then dropped (below)
MOOB_ONLY=e5repro MOOB_E5V2=300000,50,100,900 sh vm/kasan-local.sh                # B-kasan-v2, A-kasan-v2
```

B-kasan was dropped before it started: A-kasan had shown that V2 needs a longer idle window
under KASAN, and B-kasan-v2 runs every candidate with one.

`vm/kasan-local.sh` uses the workflow's pinned 6.12.116 with `vm/kasan.config` (KASAN, UBSAN,
lockdep, kmemleak); its config check found that the cached build did not match and rebuilt the
kernel once (15:55 to about 16:08). `make vm-test` boots the host's Debian kernel
`6.12.111+deb13-amd64`.

## E4: results

Times are Brasília time, from the host's `date`.

| Run | Tree | Kernel | Time | Result |
| --- | --- | --- | --- | --- |
| A-kvm | A | Debian 6.12.111, KVM | 15:50-15:54 | `MULTIMODE_PASS` |
| A-kasan | A | 6.12.116 KASAN/UBSAN/lockdep | 15:54-16:25 (with the kernel rebuild) | `MULTIMODE_PASS`; no kernel diagnostic |
| C-kasan | C | 6.12.116 KASAN/UBSAN/lockdep | 16:25-17:54 (mostly waiting for the lock) | fails as required: `MOOBFS_VM_FAIL: mm-layer-view-differs-from-lower-xfs` |

The PASS line, the same in A-kvm and A-kasan:

```
MULTIMODE_PASS: plain, layer, read-only plain and layer over read-only on ext4, btrfs and xfs; 96 differences, each listed with its source; the layer's view equal to the lower's, read-only fixtures unchanged
```

The 96 are 13 in the rw pair and 19 in the ro pair on each of the three filesystems, the same
identifiers on each, and the same set the s390x run found on ext4 and btrfs (journal 0331):

- rw: B10, B11, B12, B13, B14, B15, B16, B17, B32, B33, B64, B65, B66.
- ro: B10, B11, B12, B14, B15, B16, B18, B30, B32, B33, B35, B43, B44, B45, B46, B48, B64, B65,
  B66.

**Triage: all expected, none a finding.** Each is printed as `MULTIMODE_EXPECTED` only because
the table of `tests/multimode.c` lists it with its source, and each source states the behavior:
typed attribute names and values refused (REQ-ATTR-001, REQ-ATTR-002: B10-B12, B14-B16) and the
removal after each refused set that finds nothing (B13, B17); a directory renamed into another
domain refused with `EXDEV` (REQ-DOMAIN-001: B32) and the rename back that finds nothing (B33);
no `mkfifo` and no `O_TMPFILE` through the layer (journals 0075 and 0155: B64, B66) and the unlink
of the FIFO that was not made (B65); and, over a read-only lower, the layer's own refusals and
the VFS's lookups on the layer's writable mount answering before the lower's `EROFS` (R-LOWER-4
of `docs/research-stacked-fs-kernel-rules.md`: the ro-only B18, B30, B33, B35, B43-B46, B48,
B65). No `MULTIMODE_DIFF` on the current tree; XFS now matches ext4 and btrfs.

**Negative round (C-kasan).** With the two lines of `ba71cb7b` reversed, ext4 and btrfs still pass
both pairs (13 and 19 expected, 0 other), and XFS fails at the check that the layer's view after
the writable run equals the lower's after unmount, with four `MULTIMODE_DIFF`, all directory
sizes, the layer's first:

```
dump . d 0755 0:0 nlink=4 size=0 ...           dump . d 0755 0:0 nlink=4 size=26 ...
dump ./d1 d 0711 0:0 nlink=3 size=0 ...        dump ./d1 d 0711 0:0 nlink=3 size=99 ...
dump ./d1/sub2 d 0755 0:0 nlink=2 size=0 ...   dump ./d1/sub2 d 0755 0:0 nlink=2 size=15 ...
dump ./d2 d 0755 0:0 nlink=2 size=0 ...        dump ./d2 d 0755 0:0 nlink=2 size=25 ...
```

the same four lines as the s390x run of journal 0331. So the step is the `getattr` fix's
regression test, as `CHANGELOG.md` states; this is the first recorded negative round of it.

E4's validation ("equal answers in every mode, or each difference explained") is met: E4 is done.

## E5: results

Each line of step `e5repro` compares the lower directly (the control) with the layer. Times are
Brasília time.

| Run | Tree | Kernel | Time | V1, P1, P2, V3 (each on ext4, btrfs, XFS) | V2 |
| --- | --- | --- | --- | --- | --- |
| B-kvm | B (no fixes) | Debian 6.12.111, KVM | 17:55-19:46 (mostly waiting for the lock) | 12 × `REPRODUCED` | `REPRODUCED`: 128.9 ms, control 2.9 ms, limit 50 ms (voluntary preemption) |
| B-kasan-v2 | B (no fixes) | 6.12.116 KASAN/UBSAN/lockdep/kmemleak | 19:47-20:52 | 12 × `REPRODUCED` | `REPRODUCED`: 22 633.7 ms, control 2.4 ms |
| A-kvm | A (fixed) | Debian 6.12.111, KVM | 15:50-15:54 | 12 × `NOT_REPRODUCED` (agree) | `NOT_REPRODUCED`: 0.232 ms, control 1.856 ms |
| A-kasan | A (fixed) | 6.12.116 KASAN/UBSAN/lockdep | 15:54-16:25 | 12 × `NOT_REPRODUCED` (agree) | setup stop, see below |
| A-kasan-v2 | A (fixed) | 6.12.116 KASAN/UBSAN/lockdep/kmemleak | 20:52-21:33 (with the wait) | 12 × `NOT_REPRODUCED` (agree) | `NOT_REPRODUCED`: 8.9 ms (release 25.4 s), control 2.1 ms; `KMEMLEAK_PASS` |

B-kasan-v2 ended `MOOBFS_KASAN_ONLY_PASS: steps e5repro under KASAN, UBSAN and lockdep with no
kernel diagnostics` and `KMEMLEAK_PASS`: the defects reproduce under KASAN as wrong answers, not as
memory or lock errors. The values, the same on the three lowers unless noted:

- **V1** (`copy_file_range` and `FICLONE` after `F_SETFL` cleared `O_APPEND`): lower `cfr=0`
  (`clone=95`, `EOPNOTSUPP`, on ext4; `0` on btrfs and XFS), layer `cfr=9 clone=9` (`EBADF`).
- **P1** (`truncate(2)` and `open(O_RDONLY|O_TRUNC)` of a running program, uid 1001): lower 26
  (`ETXTBSY`) for both, layer 0 for both; the program files were truncated to 0 bytes through the
  layer.
- **P2** (append-only set on the lower behind a cached layer inode): lower `O_WRONLY` 1 (`EPERM`)
  and shared writable `mmap` of `O_RDWR|O_APPEND` 13 (`EACCES`); layer 0 for both.
- **V3** (a name longer than a page): after the build the name is answered (255 bytes in the
  reply); after a write through the layer it is unknown (length 0).
- **V2** (`domain_drop()` over 300,000 entries of one name, released by the shrinker): under
  KASAN a CPU-0 real-time probe was held off 22.6 s (the release itself took 22.7 s); the KASAN
  kernel's preemption model was not readable (`preempt: unknown`), and no soft-lockup or RCU-stall
  report was printed.

On the fixed tree every candidate agrees with the lower, under KVM and under KASAN.

**A-kasan's V2 stop.** In A-kasan, V2's control `drop_caches` took 128.9 s under KASAN, longer
than the step's default idle window (`MOOB_E5V2` IDLE_S=30), so the shrinker released the domain
during the control and the step stopped at `e5-v2-control-released-the-domain` (its message names
the remedy, a larger IDLE_S). A harness condition, not a module defect; the `-v2` runs use
IDLE_S=900. The rest of A-kasan had run before it, with no kernel diagnostic.

**Classification**, by the roadmap's rule (a candidate counts only with a reproducer under KASAN
in a VM):

| Candidate | Outcome | Evidence | Fixed in |
| --- | --- | --- | --- |
| V1 | defect, reproduced under KASAN | B-kasan-v2, B-kvm; not on A | journal 0334 (`d862387c`) |
| V2 | defect, reproduced under KASAN | B-kasan-v2 (22.6 s), B-kvm (128.9 ms); A-kvm 0.232 ms, A-kasan-v2 8.9 ms | journal 0335 (`085c7251`) |
| V3 | defect, reproduced under KASAN | B-kasan-v2, B-kvm; not on A | journal 0335 (`900fc03e`) |
| P1 | defect (security, low), reproduced under KASAN | B-kasan-v2, B-kvm; not on A | journal 0334 (`80bfb705`), GHSA-hprj-f5m6-vr5j |
| P2 | defect (security, low), reproduced under KASAN | B-kasan-v2, B-kvm; not on A | journal 0334 (`e9a2d8a5`, `575fba81`), GHSA-hprj-f5m6-vr5j |

None is a new finding: all five were found by journal 0332, reproduced under KVM, fixed, given
regression tests with negative rounds and (P1, P2) disclosed before this round. This round adds
the KASAN reproduction the roadmap asks for and the check that the current tree does not
reproduce them.

**Yield of the pilot** (journal 0332's counts): 30 seed patterns, 23 candidates examined, 19
dismissed by the assistant's adversarial check (one of them as a duplicate of a register entry
that it reached by one more path), 4 survivors; the reproducers covered 5 candidates (V1, V2, V3
and the two entries of the private file, the security-relevant survivor and that duplicate, named
P1 and P2 in `tests/e5-private.c`), and all 5 reproduced: none of the reproduced candidates was a
false positive, 2 of them security-relevant (low). The 19 dismissed candidates
were not run, so the pilot's false-negative rate among them is unknown. Cost: about 40 minutes
and 300,000 to 400,000 tokens for the search (journal 0332); the reproduction and fixes are in
journals 0334 and 0335; this round is VM time only: six runs, from 15:50 to 21:33, most of that
calendar time spent waiting for the shared host's VM lock.

E5's validation ("candidates, reproduced findings and cost recorded") is met: the pilot is done.

## Findings

None. No run printed a KASAN, UBSAN, lockdep or kmemleak report, and no candidate reproduced on
the current tree. Nothing was written to the private folder.

## Changes

- This journal and its index line.
- Dated status notes on journals 0331 and 0332.
- `ROADMAP.md`: the status of rows E4 and E5 only.
- `docs/testing.md`: the `MULTIMODE_PASS` row and the "Multi-mode comparison" section no longer
  say that the XFS run and the negative round are pending.
- `docs/review-findings.md` B9: a dated note with the KASAN reproduction and the fixes of V1, P1
  and P2.
- No test was added, so no `CHANGELOG.md` line.

## Checks

On the coordinator's Mac, on the changed tree: `make lint` exit 0 (`check-requirements: 51
requirements, 111 distinct markers claimed`), `sh scripts/check-retired-claims.sh`
`RETIRED_CLAIMS_OK` (three old wordings added to `docs/retired-claims.txt`), `git diff --check`
clean. No C code was added, so `make checkpatch` was not needed. The VM runs are the ones above;
each KASAN run ended with `kasan-local: pass` (or, for A-kasan and C-kasan, failed at the step
named above, not on a kernel diagnostic): the guest's dmesg and the host's console check found
no KASAN, UBSAN, lockdep, soft-lockup or RCU-stall report.

## Limitations

- One kernel series, 6.12 (Debian 6.12.111 under KVM, 6.12.116 under KASAN); 7.0 and 7.3 were
  not run for this round.
- The full suite was not run here: only `multimode` and `e5repro`. The full `make vm-test` and
  full KASAN run of the batch (journal 0345) are not repeated.
- E4 runs as root only and on a read-only bind mount, not a read-only superblock (journal 0331's
  limitations stand).
- V2's latency under KASAN (22.6 s) is not a measure of production latency: KASAN slows the walk
  many times over and the preemption model of that kernel was not read. Its KVM value (128.9 ms
  against a 50 ms limit) is the one to quote.
- E5's yield is counted over the 5 candidates that were given reproducers; the 19 the assistant
  dismissed were never run, so the pilot says nothing about what it missed.
- Trees B and C exist only on the host (`~/b57e4e5`), as `git archive` of `4c6ba877` with
  `layer/` taken from `dd0dffd2` (B) or with `ba71cb7b` reversed (C); they were not committed.
- `vm/kasan-local.sh` rebuilt the shared KASAN kernel cache (`~/.cache/moobfs-kasan`) once,
  because the cached build did not match its config check; that is what the script does,
  but other agents using the same cache saw a rebuilt kernel.

## Next steps

- E4 and E5 are closed on the roadmap. E5's method could be repeated on the fixes made since
  (journals 0334, 0335, 0331's `getattr`) as new seeds; that is a new pilot, not part of this item.
- If the maintainer wants it: a read-only superblock (squashfs or EROFS) as a fifth E4 mode, and
  E4 and `e5repro` on 7.0 and 7.3.
- Optional harness change, not made here: the default IDLE_S of `MOOB_E5V2` (30 s) is too short
  under KASAN; a KASAN run of `e5repro` needs `MOOB_E5V2=300000,50,100,900`.
