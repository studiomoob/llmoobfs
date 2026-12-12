# 0323 — Batch b52 merged, and what stage 3 still needs

Started: 2026-12-09, about 07:20 Brasília time. Status: **done**; merged with
batch b53 (journal 0325). Branch `claudiofp/b53-stage3`. Written by Claude Code (an AI
assistant) for the maintainer. The audit below was made by a Claude Code subagent, read-only,
and its main claims were checked by hand before this journal used them. Effort recorded:
calendar time.

## Batch b52 merged

Pull request #231 (`QUERY3` in `moobfs query --values` and the Python library, the evidence
`--target` fix; journal 0322) failed three `Native Linux VM` jobs at first. Journal 0322's note of
2026-12-09 has the cause: gcc 16.2 in Debian sid and `-Wformat-truncation`. The fix `f3638d9`
followed. All 19 checks then passed, and the maintainer approved the merge. It entered `main` on
2026-12-09 at 11:03 BRT as merge commit `0aa51ab`.

The weekly fuzzing stays on snapshot `main-982bea0`, because b52 changed no kernel code.

## Decision: a human review is not a milestone

The maintainer confirmed that an independent human review is not a milestone of the project. It
would be welcome, but in free software, and more so with AI assistance, it cannot be planned
for.

This was already the rule: [ADR-0042](../decisions/0042-no-human-review-gate-and-kernel-features-one-at-a-time.md)
removed the human review from stage 3 on 2026-11-18. Two places still said otherwise:
- `ROADMAP.md` item 1 named a hand-read human review as a stage-3 precondition;
- a project map given to the maintainer on 2026-12-09, outside the repository, repeated it.

Both are corrected, and the old wording is in `docs/retired-claims.txt`. The audit found more
places that disagree with ADR-0042 (below).

## Audit of stage 3

Every precondition, deliverable and acceptance criterion of
[`docs/distribution-strategy.md`](../distribution-strategy.md) §8 was checked against the evidence
at `0aa51ab`.

| Criterion | State | Evidence or gap |
| --- | --- | --- |
| M4 completed and published | met | journal 0317 and its note of 2026-12-03; `bench/evidence-release.md` |
| Decisions on batch, read batch and persistence | met | ADR-0046; `ROADMAP.md` "Depends on validation" |
| Two AI-assisted reviews of credentials and `QUERY2` authorization (ADR-0042) | met at `d9ee667` | `docs/review-findings.md` Part A7, journal 0312 |
| Surfaces say there is no human review | met | README (both), `when-not-to-use.md`, `status.md` |
| S1, S3, S4, S5, S6, S8, S9; S7 scheduled | met | `docs/security-roadmap.md` table |
| S2 fstests | met as worded | `auto` ran once, on Debian 6.12.113 |
| S10 signing and distribution | partial | met in VMs; real firmware and hardware, and an outside rebuild, open |
| S11 M3 and M4 surfaces reviewed | not met | "Nothing recorded yet"; no done criterion |
| KASAN, lockdep, KFENCE on the full matrix | partial | four upstream legs in `kasan.yml`; "full matrix" undefined |
| Packages for the matrix's distributions | partial | `.deb` for Debian 13 only; Debian 14 and Ubuntu untested as installs |
| Support policy | partial | `main` only, no backports (`SECURITY.md`); no window stated |
| Disclosure policy | met | `SECURITY.md` |
| UAPI compatibility policy | partial | `docs/compatibility.md` §3 omits `QUERY3` |
| Stage 2 repeated on each distribution and kernel | not met | only Debian 13 on 6.12.113 |
| Syzkaller with no open report for a defined period | undefined | no period stated; the weekly round fuzzed `9dce137` until 2026-12-06 |
| Kernel upgrade with DKMS | not met | the package test turns kernel upgrades off |
| Scale above the measured stated as not validated | not met | 60 000 files measured; no such sentence |

Two findings concern process rather than the text of §8:
- **Per-feature AI-assisted review missing.** ADR-0042 item 3.4 requires one before the pull
  request of each kernel feature. Journals 0318 (`QUERY3`) and 0321 (ADR-0048) record none:
  Claude Code wrote both changes, and no review by another tool, without the authors' notes, was
  made. This was checked by hand in both journals.
- **The four reopened exceptions are still open.** ADR-0042 item 4 reopened 0114 item 3, M7, M8.2
  and M8.3. They are still listed in `docs/review-findings.md`, and no journal from 0300 to 0322
  reviews them.

## Contradictions found

| Place | What it says | Against |
| --- | --- | --- |
| `ROADMAP.md` item 1 | hand-read human review is a stage-3 precondition | ADR-0042. **Fixed in this batch** |
| `docs/decisions/0039-…` consequences | stage 3 "still requires … a hand-read human review" | ADR-0042 (needs a dated note) |
| `docs/security-roadmap.md` S1 row | the hand-read review is a stage-3 gate | ADR-0042 and the note in the same file |
| `README.md` limits | tags have "no binaries, packaging or support"; "UAPI v1 and v2" | the signed apt repository (journal 0302); `QUERY3` is version 3 |
| `docs/distribution-strategy.md` §8 | M4 "publication follows the report" | the note of 2026-12-03 |
| `ROADMAP.md` "Public release" row | lists stage-3 needs without S7, S11, the matrix or the deliverables | §8 |

## Proposal

[ADR-0049](../decisions/0049-stage-3-criteria-defined.md), **accepted by the maintainer on 2026-12-09**, defines the criteria that §8
left open:
- the syzkaller period: four consecutive weekly rounds on the tagged `layer/`;
- the matrix and the rows where stage 2 is repeated;
- the DKMS upgrade step;
- what "S11 reviewed" means;
- the support policy and the scale statement;
- S10 on real hardware: the dedicated host counts, while Secure Boot on real firmware and an
  outside rebuild are welcome and gate nothing.

It also makes the missing per-feature review and the four exceptions preconditions of the tag.

## Order of work

| # | Work | Effort |
| --- | --- | --- |
| 1 | The contradictions above; the scale sentence; `QUERY3` in `docs/compatibility.md` §3; the support window | S |
| 2 | An AI-assisted review of `QUERY3` and ADR-0048 with another tool, findings under criterion (2) | M |
| 3 | S11: one entry per M3 and M4 surface | S–M |
| 4 | The four reopened exceptions: a test or a renewed reason each | M (0114 item 3 may be L) |
| 5 | DKMS kernel upgrade, VM step | M |
| 6 | Stage 2 repeated on Debian 14 (7.3) and Ubuntu 26.04 (7.0) | L |
| 7 | Four counting weekly rounds of syzkaller, from 2026-12-13 | L, calendar time |

Items 1 to 6 can run while item 7 accumulates. A change to `layer/` from items 2 or 4 restarts
item 7's count. The earliest tag is after the round of 2027-01-03, if `layer/` does not change.

## Item 1: contradictions, scale, UAPI and support (done)

- `ROADMAP.md` item 1: the stage-3 cell follows ADR-0042. The "Public release" row points to
  ADR-0049 and this journal.
- `docs/decisions/0039-…`: a dated note that ADR-0042 removed the human review from stage 3.
- `docs/security-roadmap.md` S1 row: no human review gates stage 3.
- `README.md` and `README.pt-BR.md` limits:
  - UAPI v1, v2 and v3;
  - the packages of the signed apt repository and the support (`main` only), instead of "no
    binaries, packaging or support";
  - scale above 60 000 files on one mount, in eight domains, is not validated.
- `docs/when-not-to-use.md` §5: the same scale sentence.
- `docs/distribution-strategy.md`:
  - §8 amended by ADR-0049;
  - M4's evidence recorded as published;
  - the statuses of packages, matrix and risks brought up to date.
- `docs/compatibility.md`:
  - §3 lists `QUERY3` (version 3) and how an older module refuses it;
  - §5 states the support of the first stage-3 tag.
- `SECURITY.md`: the same support rule, ahead of the table.
- `docs/retired-claims.txt`: every old wording above.

While writing the scale sentence, the measured scale turned out to be 60 000 files on one mount
in eight domains, not in one domain. ADR-0049 and §8 were corrected before commit.

## Item 2: AI-assisted review of `QUERY3`, the fallback chunk and ADR-0048 (done)

Codex, started as an Orca worker in its own worktree at `0aa51ab`. Its scope is the kernel diff
`8cea6afd..0aa51abf -- layer/ include/moobfs_ioctl.h`. It was told not to read journals 0318 to
0323, `docs/review-findings.md`, `CHANGELOG.md` or the pull requests, which hold the authors'
notes.

Its first turn stopped on Codex's own safety check ("Codex stopped this response after a safety
check"), before it wrote anything. The task was sent again as a defensive correctness review,
with no exploit code; the scope did not change. It stopped again on the same check.

A further attempt to restart Codex with the task reworded was not made: rewording a request to
get past another tool's safety filter is not a sound way to obtain a review. The maintainer
chose instead a Claude Code subagent, started without the authors' notes and without the
author's session context, under the same independence rule and checklist. ADR-0049 item 7 has
a dated note recording that this is the same tool as the author. Its report goes to the local
folder, outside the repository; this journal will record its findings and their triage.

### Findings (Claude Code subagent, read-only, code reading only, at `0aa51ab`)

The review read the code and built nothing. It reported no high or medium finding. It found no
defect in the `QUERY3` size and offset arithmetic, copy-out initialization, per-result
authorization (raw-typed values and reserved names included), state carried across the yield,
chunk growth (`grow` stays at 8 or below), error-path memory release, or UAPI layout on 32 and
64 bits.

| # | Finding | Severity | Triage |
| --- | --- | --- | --- |
| R1 | `leap_collect()` picks the shortest run in a lockstep walk with no yield check (`layer/index.c:3941-3960`), although ADR-0048 decision 1 names `leap_collect()`; the v1 hop between partitions (`index.c:4229-4242`) is also unchecked | low | Confirmed by hand. **Fixed** in this batch, by the maintainer's decision, knowing that a `layer/` change restarts the syzkaller count |
| R2 | Projected values do not fit the arena's 128-byte-per-candidate budget, so long values become separate allocations under the index lock | low, performance | No wrong answer. Recorded as a limit; a measurement decides whether the budget changes |
| R3 | `tests/proj.c:204-206` accepts any absent value when `MOOB_RES_VALUES_INCOMPLETE` is set, and `q3check` never requires `incomplete=0` | low, test gap | Test change only: require complete values where nothing refuses them, and add a partial-record case |
| R4 | `ixyield` runs only v1 queries; the yield in unchecked `QUERY2`/`QUERY3` scans and leap scans is untested | low, test gap | Test change only: extend `ixyield` to `QUERY2`, `QUERY3` and a leap query |
| R5 | The yield widens the window in which an unchecked query ignores a concurrent permission change | info | Within spec §4.2 ("takes effect from the next call"). Recorded |
| R6 | More chunks release `query_sem`, so v1 queries see `EAGAIN` more often when a domain is taken down | info | Documented behaviour. Recorded |
| R7 | The per-descriptor query buffer can reach about 2.1 MiB with `QUERY3` until close; memcg-accounted | info | Recorded as a limit |
| R8 | `ENOTTY` does not separate "no `QUERY3`" from "not a domain directory"; `GET_INFO` has no `QUERY3` bit | info | The client falls back on `getxattr` either way (journal 0322). A capability bit is a UAPI change and waits for its own ADR |

### Fixes for R1, R3 and R4

- **R1** (`layer/index.c`):
  - The lockstep walk of `leap_collect()` checks `query_should_yield()` once per round. When a
    writer waits, the first equality run leads and the chunk ends with no candidate. The lead is
    kept in the resume state, so the next chunk scans and the query moves forward. The answer is
    the same whichever run leads: every term is tested on each inode, in inode order.
  - In `query_run()`, a hop to the next partition counts as progress for the check, since the
    new partition is already saved in the resume state.
  - ADR-0048 has a dated note.
- **R4** (`vm/suite.sh`, step `ixyield`): the mount now has one domain for the notes and one for
  the writers. Beside the v1 query, the step runs a `QUERY2` plain scan, the equality plan (two
  equality terms) and `QUERY3` under the same writers. Each must show a yielded chunk within 20
  queries, and each answer must equal the oracle (`QUERY3` checks itself against `QUERY2` and
  `getxattr`). For the equality plan, the yielded chunk must have `ncand=0`: only the lockstep
  walk ends a chunk with no candidate, since every entry of that run matches.
- **R3** (`vm/suite.sh`, `q3check`): where nothing refuses a value, `proj check` must report
  `incomplete=0`. An absent value must then be a true absence. The partial-record and
  LSM-refused paths are still not exercised; that is recorded as a gap.

R2 and R5 to R8 are recorded above, with no change.

## Tests

- `scripts/check-retired-claims.sh` reports `RETIRED_CLAIMS_OK`.
- `make checkpatch` on the dedicated host: `checkpatch.pl: OK`.
- VM runs on the dedicated host, started 2026-12-09 14:09 BRT, in series:
  - `MOOB_ONLY="ext4 ixyield"`;
  - `ixyield` under KASAN and lockdep;
  - the negative round: `ixyield` without the `layer/` change.

| Run | Time (BRT) | Result |
| --- | --- | --- |
| `MOOB_VM_KVM=1 MOOB_ONLY="ext4 ixyield" make vm-test` | 14:09–14:13 | `MOOBFS_ONLY_PASS: steps ext4 ixyield`; every `q3check` line `incomplete=0` |
| the same `ixyield`, per query | | v1 9 of 22 chunks yielded; `QUERY2` 1 of 16; equality plan, one chunk `ncand=0 yielded=1` of 59; `QUERY3` 50 of 69; 1 195 attribute sets beside them; every answer equal to the oracle |
| negative: `ixyield` without the `layer/` change | 14:13–14:14 | fails as expected: `iy-no-yield-leap (20 queries, no chunk matched 'ncand=0 .*yielded=1')`; v1 and `QUERY2` yielded there too |
| `MOOB_ONLY=ixyield sh vm/kasan-local.sh` (6.12.116) | 14:16–14:30 | `MOOBFS_KASAN_ONLY_PASS: steps ixyield under KASAN, UBSAN and lockdep with no kernel diagnostics` |

The first KASAN attempt stopped at once on the host, `vng (virtme-ng) not in PATH`. It was run
again with the virtme-ng environment of `~/.cache/moobfs-kasan/venv` in `PATH`, and passed.

The full `make vm-test` and the full KASAN suite run once for the batch, before publication.

## Item 4: the four reopened exceptions

ADR-0042 reopened four recorded exceptions to criterion (2); ADR-0049 item 7 asks for a
regression test or a renewed reason for each, and "it would need a kernel change" is no longer
a reason by itself.

| Item | Outcome | Evidence |
| --- | --- | --- |
| M8.3, `moobl_flush()` under the mounter's credentials | **test**: step `fuseflush`, `tests/fuseflush.c`, a FUSE lower that logs the uid FUSE stamps on each `FUSE_FLUSH` (`fuse_force_creds()`). uid 1001 opens and closes a file through the layer | `FUSEFLUSH_PASS`, `flush uid=0`; negative (no `override_creds()`): `flush uid=1001`, fails at `ff-caller-creds`. Also passed under KASAN |
| M7, `moobl_index_admin()` without audit | **test** in the SELinux harness: a client running as root in a domain without `sys_admin` calls `GET_INFO`, a v1 query and `QUERY2`; no `sys_admin` denial may be logged. Control: `sethostname` by the same client is logged | `SELINUX_ADMIN_NOAUDIT_PASS`, `sys_admin_denials_logged=0`, control `logged=1`; negative (`capable()`): `2 records`, `MOOBFS_SELINUX_FAIL` |
| M8.2, `getattr` and `AT_GETATTR_NOSEC` | **closed without a new test**: the code of M8.2 was replaced by ADR-0040 (journal 0299), which always asks the lower's security hook as the caller | the Smack check `stat hid … expected=refused`, with its negative round (journal 0299) |
| 0114 item 3, ref-walk revalidation and `moobl_instantiate()` | **renewed reason**: the replacement of a lower dentry is not reached | see below |

**0114 item 3.** A test was tried first. A module parameter, for tests only, sent every
revalidation through ref-walk and held it 20 ms between reading the lower dentry and holding it.
A program created and unlinked a name while two threads called `stat` on it. Under KASAN it ran
220 creates and passed both with the fix and without it. A throwaway probe build then logged
every replacement of a lower dentry in `moobl_instantiate()` (`pr_warn`, which the console
shows). It logged none in the steps `ext4`, `btrfs`, `xfs`, `sqlext` (SQLite's `-wal` and
`-shm`), `clients` and that race.

The reason, from the code: since journal 0156 (V4, M5), every revalidation refuses a dentry
whose lower dentry is unhashed. Creation, linking and renaming revalidate under the parent's
lock, which unlink also takes. A negative dentry whose lower dentry differs from the one a new
lookup finds therefore needs the lower to change behind the layer, between a revalidation and
the creation. That is non-promise 2 of ADR-0011. The protection of journal 0120 stays as a
defence. The test parameter and the program were removed, not committed: a test that passes on
the defect is worse than none (journal 0289).

**Decision (2026-12-09)**: the maintainer accepted the renewed reason for 0114 item 3. Item 4 is
closed: three exceptions have a test with its negative round or a replacing decision, and one has
a renewed reason.

Runs, on the dedicated host, 2026-12-09 BRT:

| Run | Time | Result |
| --- | --- | --- |
| `MOOB_ONLY=fuseflush make vm-test`, fix and negative | 15:47–15:49 | as in the table above; a first attempt failed on both sides at `ff-cat`, because busybox gives `asuid` no path for `cat` (journal 0222); it now uses `query --uid 1001 <mount> open f` |
| `MOOB_ONLY="revalrace fuseflush" vm/kasan-local.sh`, and the negative of item 3 | 15:50–15:52 | both `MOOBFS_KASAN_ONLY_PASS`: the item 3 test did not tell them apart |
| probe build, `MOOB_ONLY="ext4 btrfs xfs sqlext revalrace clients"` | 15:54–16:10 | `MOOBFS_ONLY_PASS`; 0 replacements (once with `pr_info`, again with `pr_warn`) |
| `vm/selinux-local.sh`, fix and negative | 16:11–16:13 | as in the table above; every other `SELINUX_*_PASS` unchanged |

### Effect on the syzkaller count

This batch changes `layer/`. By ADR-0049 item 1, the rounds on `main-982bea0` no longer count
for the tag. The count starts with the first weekly round on a snapshot of the `main` that holds
this batch, once it is merged. If the batch is merged and the snapshot prepared before
2026-12-20, that round is the first, and the round of 2027-01-10 the fourth. Item 4 (the four
exceptions) changed nothing in `layer/`.

## Batch validation before publication (2026-12-10)

On the dedicated host, at commit `70cf7b8`, one job at a time:

| Run | Time (BRT) | Result |
| --- | --- | --- |
| full `vm/kasan-local.sh` (upstream 6.12.116, KASAN, UBSAN, lockdep) | 08:35–10:12 | `MOOBFS_KASAN_PASS`, no kernel diagnostic |
| full `MOOB_VM_KVM=1 make vm-test` (Debian 6.12.111) | 11:16–11:36 | rc 0 in 1186 s, 334 `_PASS` markers, `MOOBFS_LAYER_PASS` and `MOOBFS_ACCEPTANCE_PASS` |
| preflight on a clone of the branch | 11:40–12:00 | `make lint`, `check-pins`, `check-retired-claims`, `site-faq --check`, `check-matrix-page`, `make checkpatch`, `make test`, `make test` with clang under ASan and UBSan, `make tools attr-tools bench-tools` with gcc and clang, and the same with gcc 16.2.0 in `debian:sid` plus `vm/build-tests.sh` (which builds `fuseflush` and `proj`): all rc 0 |

Three attempts before the full `make vm-test` above did not count:
- The first ran without `MOOB_VM_KVM=1`. Under TCG the guest was killed by the 3600 s limit of
  `vm/in-container.sh` after `DIRSTALL_PASS`, with no step failed. The next step, `bigdir`, then
  passed alone in 215 s.
- A second run, also under TCG, was stopped by hand.
- A third ran under KVM and the suite passed. The host's final `chown` then failed on two staging
  directories left by the stopped containers, so `make` returned 2. Those directories were
  removed and the suite was run again.

`make man-lint` was not run, because `mandoc` is not installed on the host. The batch does not
change `man/`, and CI runs that step.

## Next step

Item 3 (S11) is done in [journal 0324](0324-s11-m3-m4-surfaces.md). Item 5, the DKMS kernel-upgrade
step, follows.

*Note, 2026-12-09:* the next step written here before ("Codex's report, then every finding
triaged") was overtaken by item 2, done with a Claude Code subagent.

*Note, 2026-12-11:* b53 was merged as `32057c0` ([journal 0325](0325-b53-merge-and-dkms-upgrade.md)),
and this journal's status changed from in progress to done. The heading of item 2 said "in
progress" after the item was done; it now says done.
