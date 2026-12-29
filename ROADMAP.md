# Roadmap

A sequence of research milestones, not a delivery schedule. Items are grouped by
their state of evidence. "Done, with evidence" means a journal entry records the
tests that actually ran, on which kernel and lower filesystem; it never means
production readiness. Nothing here is a compatibility commitment.

## Done, with evidence

The early rows describe the milestone when it was tested; their "What was not" cells are
historical gaps, some closed by later rows or the completed work below. Current security gaps
are tracked in [security-roadmap](docs/security-roadmap.md).

| Item | What was tested | What was not | Evidence |
| --- | --- | --- | --- |
| M0 — Project memory | Versioned journal, ADRs, shared AI instructions, Git history, GitHub replica | — | [0001](docs/history/0001-origin.md), [0002](docs/history/0002-native-read-milestone.md), [0003](docs/history/0003-open-source-github.md) |
| M1 — Native shared reads (read-only image) | Image creation, mount in QEMU, distinct inodes sharing physical bytes (FIEMAP), reads, read-only enforcement, 15 malformed images, remount; kept as a regression in every `make vm-test` | Writes, other kernels, KASAN on the Debian kernel | [0002](docs/history/0002-native-read-milestone.md), [format](docs/format-m1.md), [ADR-0003](docs/decisions/0003-readonly-milestone.md) |
| M1 hardening | Frozen as a completed experiment by [ADR-0007](docs/decisions/0007-stacked-memory-layer.md) | Its original exit criteria (fuzzing of the image parser, lifecycle tests) were not completed before freezing | [0010](docs/history/0010-adr-0007-stacked-layer.md) |
| M2 phase 2a — Minimal stacked pass-through | `moobfs_layer.ko` over ext4 in the VM; pass-through acceptance test; 23,000 `fsx` operations | btrfs, XFS | [0011](docs/history/0011-phase-2a-stacked-passthrough.md), [spec](docs/spec-m2.md) |
| M2 phase 2b — Full pass-through | Rename, links, symlinks, `nolinks`, opaque xattr, delegated reflink/dedupe/`copy_file_range`, FIEMAP over ext4, btrfs and XFS | xfstests | [0012](docs/history/0012-phase-2b-full-passthrough.md) |
| M2 phase 2c — Typed attributes | `user.moob.*` validated in the kernel (shared `common/attr.c`), `moobfs-attr`, `moobfs-check`, host unit tests, libFuzzer target | Longer-term operation of `fuzz.yml` (45 minutes per target, twice a week); its first manual run 40953229237 and first scheduled run 41193336695 reported success (journals 0242, 0261) | [0013](docs/history/0013-phase-2c-typed-attributes.md), [0237](docs/history/0237-s7-fuzzing-and-s8-hardening.md) |
| M2 phase 2d — In-memory index and `QUERY` | Index built at mount and kept current (since ADR-0012, per domain on first query); `QUERY`/`GET_INFO` (UAPI v1); kernel answers identical to the `moobfs-index` oracle over the three lower filesystems, after rename, unlink, removexattr and remount; `noindex`, `index_budget` | Budget exhaustion on large trees; persistence | [0014](docs/history/0014-phase-2d-index-query.md) |
| M2 phase 2e — Acceptance with real clients | git, SQLite WAL with concurrent reader (six variants), own memory client, power-loss replay with dm-log-writes, I/O errors with dm-flakey; two layer bugs found and fixed (stale lower dentry losing WAL frames; `set_nlink` race) | Acceptance over btrfs and XFS; full xfstests | [0015](docs/history/0015-phase-2e-investigation.md) |
| KASAN/UBSAN/lockdep harness | Upstream 6.12.116 and, since journals 0277, 0281 and 0287, 7.3.3, 7.0.14 and 7.3.4 built with `vm/kasan.config` under virtme-ng, same `vm/suite.sh`; the 6.12 leg required on every pull request that touches the module, weekly and on demand; a third defect found (uninitialized `rwsem`/xarray on early mount failure) | KMSAN (KCSAN runs in `kcsan.yml`; KFENCE and the S8 hardening options are in `vm/kasan.config` since journal 0237) | [0016](docs/history/0016-kasan-lockdep-harness.md), [0237](docs/history/0237-s7-fuzzing-and-s8-hardening.md) |
| M3 phase 3b — POSIX authorization in `QUERY` | Per-candidate authorization with the caller's credentials; two users, two namespaces, counts and chunking exact; attribute changes never grant; chmod and POSIX ACLs honoured immediately and across remount; idmapped mounts refused (`EINVAL`), user-namespace mounts refused (`EPERM`); 5-second race of chmod/rename/unlink against `QUERY`; passed in the VM and under KASAN on 6.12.112 | Timing channels; M3 phase 3a identity convention (only the `moobfs-check` duplicate detection exists); phase 3c | [0020](docs/history/0020-phase-3b-query-authorization.md), [spec-m3](docs/spec-m3.md) §3 |
| M3 timing and change-stream verifications | Change stream (fanotify and inotify) and Landlock checked against the layer; the v1 `QUERY` timing channel measured (about 1 µs per hidden entry) | — | [0030](docs/history/0030-verification-notify-landlock-timing.md) |
| ADR-0009 — Per-domain `QUERY2` (phases Q2a to Q2e) | UAPI v2 issued on a domain directory, partitions by domain with the homogeneity rule, ordering and authenticated cursor, equality plan, "missing or" terms, `QUERY2_BATCH`, `EXDEV` for directories renamed across domains; answers equal to the oracle on ext4, btrfs and XFS; a 5-second race per lower filesystem of mode changes, renames, unlink/recreate and cross-domain moves against paged `QUERY2`; passed in the VM and under KASAN | Timing channels other than the one of 0043; persistence | [0034](docs/history/0034-adr-0009-accepted.md) to [0038](docs/history/0038-phase-q2d-missing-batch.md), [0052](docs/history/0052-phase-q2e-concurrency.md), [spec](docs/spec-query-v2.md) |
| ADR-0014 — Projection (`QUERY3`) | `MOOB_IOC_QUERY3` returns `QUERY2`'s results plus the index's values of up to four named attributes; versions 1 and 2 and `QUERY2_BATCH` unchanged; every value compared with `getxattr`, results equal to `QUERY2`'s on the plain, equality and ordered plans, paging, invalid requests, homogeneous and in fallback, on ext4, btrfs and XFS, with a negative round; full suite and local KASAN/lockdep; the SQLite extension uses `colUsed` for up to four columns. Measured on the test host (profile 8, S6, 253 results): the query with four values took 1.57 to 1.75 times the query alone; the query plus `getxattr` of the same values took 16.8 to 21.5 times as long as the query with values | A version 3 batch (none, ADR-0047); other hosts | [0318](docs/history/0318-projection.md), [spec §4.6](docs/spec-query-v2.md), [ADR-0047](docs/decisions/0047-projection-ioctl-letter-and-scope.md) |
| M4 — Harness and first campaigns | `bench/` (dataset generator, loader, SQLite client and baselines, equivalence check against the oracle, report); Azure pilots, then a dedicated Mac mini host: `QUERY2` against v1 (24 to 30 times faster on `namespace AND agent`) and against SQLite with composite indexes (faster on the five synthetic shapes measured, on ext4, btrfs and XFS; slower on a real client's long ordered traversal, see the [M4 report](docs/history/0088-m4-report.md)); timing channel closed (10 to 23 µs while another domain grows); cold cache, mount time at 60 000 files, write cost of domains | **Done** 2026-12-02: the final campaign of [ADR-0045](docs/decisions/0045-m4-final-campaign.md) on the current module, reported in [journal 0317](docs/history/0317-m4-final-report.md) (accepted by the maintainer); a second physical machine has not rerun it | [0025](docs/history/0025-m4-harness-first-slice.md), [0029](docs/history/0029-query-scale-series.md), [0031](docs/history/0031-remount-time.md), [0042](docs/history/0042-bench-host-macmini.md) to [0049](docs/history/0049-q2-btrfs-xfs.md), [0055](docs/history/0055-measurement-gaps.md) |
| First real-client test, stage 1 (ai-memory, unchanged) | Its own 1 147 tests pass inside the layer as on ext4, after a layer bug they exposed was fixed (rename over a just-deleted name); LongMemEval-S retrieval, 50 questions, identical results per question | Repeated runs and the 500 questions; `QUERY2` with its data (stage 2) | [0054](docs/history/0054-real-client-plan.md), [0057](docs/history/0057-rename-over-deleted-name.md), [plan](docs/client-test-plan.md) |
| Tooling and static analysis | checkpatch clean and failing the CI Lint job on any finding; sparse and `W=1` report nothing on both modules; CodeQL triaged; KASAN job reproducible on a local KVM host; `make static` (`W=1` with gcc and clang, sparse, smatch, Coccinelle, the clang analyzer, kernel-doc) with six findings justified in a baseline, run locally ([0242](docs/history/0242-s14-s21-plan-static-analysis-mutants.md)) | Making `static.yml` a required check; its initial GitHub runs passed in PR179 (journal 0242) | [0045](docs/history/0045-codeql-triage.md), [0050](docs/history/0050-dx-code-items.md), [0056](docs/history/0056-sparse-w1.md), [0058](docs/history/0058-kasan-local.md) |

## Agreed sequence: completed work and follow-ups

Updated on 2026-10-21. This keeps the order agreed on 2026-10-12 and records what subsequently
finished. New features wait for project review and the maintainer's decision; since
2026-10-25, ADR-0022 keeps that freeze for the kernel, UAPI and format and lets the user-space
"Consumable path" items proceed one by one. *Update, 2026-10-27 (journal 0210):* the maintainer
set the order security, then consumable C6, then evolution G6. *Update, 2026-11-18 ([ADR-0042](docs/decisions/0042-no-human-review-gate-and-kernel-features-one-at-a-time.md),
journal 0305):* the kernel freeze ended: a kernel, UAPI or format feature enters one at a time,
each by its own ADR accepted by the maintainer; G6 is the current item. *Update, 2026-12-01
(journal 0314):* G6 passed; the next item is M4's final campaign ([ADR-0045](docs/decisions/0045-m4-final-campaign.md)). *Update, 2026-12-02
(journal 0317):* M4 is complete; by its rules `QUERY2_BATCH` is kept, index persistence stays
under "depends on validation", and projection is the next kernel feature ([ADR-0046](docs/decisions/0046-projection-resumes.md)). *Update, 2026-12-03
(journal 0318):* projection is implemented as `MOOB_IOC_QUERY3` ([ADR-0047](docs/decisions/0047-projection-ioctl-letter-and-scope.md));
the next kernel work was then the fallback-chunk correction and an ADR on the index lock under
mixed load (journal 0317, "What this changes"). *Update, 2026-12-05 ([journal 0319](docs/history/0319-fallback-chunk.md)):*
the per-result-check chunk is sized to the results still missing, plus one, and doubles after a
chunk in which the checks refused a candidate; an ordered top 20 in a domain in fallback went
from 562 to 59 µs, level with SQLite, while the three unordered shapes are unchanged; the next
kernel work is the ADR on the index lock under long queries mixed with writes. *Update,
2026-12-06 ([journal 0321](docs/history/0321-index-lock-under-mixed-load.md)):* a query chunk
yields the index lock when a writer waits ([ADR-0048](docs/decisions/0048-query-yields-the-index-lock.md));
under W8 the attribute set p50 fell by 61 % at 10 processes and 60 % at 100 (11.4 → 4.6 ms),
which meets the ADR's rule, and the selective queries took up to 5.3 times as long at 100
processes; building result paths outside the lock (alternative G) is the option kept for the
rest of the wait, by its own ADR if taken. *Update, 2026-12-18 ([journal
0353](docs/history/0353-journal-statuses-and-campaign-scope.md)):* batch b55 (roadmap items E1 to
E13 as their rows below say, the fixes of journals 0331, 0334 and 0335) is on `main` (PR 235) and
in `v0.7.0-experimental`, a release of stage 2. The 72-hour campaign of ADR-0051 (journal 0327)
ran on a snapshot whose `layer/` differs from `main`'s by the 7.4 port's type alias and the
version string, so it does not count for a tag of `main`. The order agreed by the maintainer on
2026-12-18: (1) E14 ([ADR-0054](docs/decisions/0054-query-scoped-to-an-opened-directory.md)), the
next kernel feature, already in progress (journal 0354); (2) then one new 72-hour campaign on a
`layer/` with E14; (3) then the stage-3 tag. In parallel, with no `layer/` change: E10's
measurement against FUSE, and the pin of issue #195's route to `v0.7.0-experimental` (the
maintainer edits the issue). *Update, 2026-12-21 ([journal
0364](docs/history/0364-e14-merged-surfaces-and-access-table.md)):* step (1) is done: E14 is on
`main` (the kernel part in PR 245, the Python library and MCP server in PR 246, the C tool in
PR 248). The maintainer decided on 2026-12-21 that E10's measurement runs after the 72-hour
campaign, not in parallel with it, because the benchmark host must be idle
(`docs/e10-fuse-comparison-plan.md` §6). *Update, 2026-12-21 ([journal
0363](docs/history/0363-stage3-campaign-on-main.md)):* the maintainer
named the stage-3 tag `v0.8.0-experimental`; the module version `0.8.0` and the scoped calls of
the syzkaller description go to `main` first, then the snapshot of `main` is taken and the
campaign starts; its replay must finish. *Update, 2026-12-21 (journal
0365):* the release commit of `v0.8.0-experimental` is prepared, not pushed; then step
(3). *Update, 2026-12-25 (journal 0363):* step (2) is done: the stage-3 syzkaller campaign (ADR-0051) passed on snapshot `main-4a01a26f`, whose `layer/` and UAPI header equal the tag's: 72 hours of fuzzing from 2026-12-21 20:41 to 2026-12-24 20:41 Brasília time, 2,896,341 executions, no open report, coverage 15,949 with no growth in its last 7 hours, and a finished replay of 1,164 programs. *Update, 2026-12-27 (journals 0365 and 0377):* step (3)
is done: `v0.8.0-experimental`, the first tag of stage 3, was cut on 2026-12-25 on the merge
`ca430f88`, and its release is published and verified. After it: Debian's 6.12.122 entered the
matrix (pull request 257, journal 0369) and the Arch recipe moved to 0.8.0 (pull request 261,
journal 0376). Next: E10's measurement against FUSE, whose precondition (the campaign over) is
met; the packages of `0.8.0`; issue #195's route moved to `v0.8.0-experimental`, the first tag
whose Debian 6.12 images still build (journal 0366; the maintainer edits the issue).

| Item | Current evidence | Remaining work |
| --- | --- | --- |
| 1. S1 — Threat and credential model | [ADR-0011](docs/decisions/0011-threat-and-credential-model.md), findings F1 to F17 fixed, F2's fair shares by ADR-0027 (journal 0228); found by the project's tests, AI-assisted reviews (journals 0111, 0114 and the external reviewer's AI-assisted reports) and automated tools, with no independent human review yet | None for stage 2 since [ADR-0030](docs/decisions/0030-stage-2-review-criterion.md) (2026-10-29; until then this cell named an independent human review of all the kernel code); since [ADR-0042](docs/decisions/0042-no-human-review-gate-and-kernel-features-one-at-a-time.md) (2026-11-18) no human review is a precondition of stage 3 either: its two AI-assisted reviews of the credential paths and the `QUERY2` authorization are done (journal 0312), and a human review stays welcome without gating anything (corrected 2026-12-09, journal 0323) |
| 2. Real-client test, stage 2 | Structured query equivalence and latency from 150 to 60 000 memories, live mirror cost ([0068](docs/history/0068-client-stage2-scale.md), [0071](docs/history/0071-client-stage2-live-mirror.md)) | Current-module rerun with intervals; broader client workloads |
| 3. Remaining M3 | Client contract ([0070](docs/history/0070-client-contract.md)); batch content read dropped, change cursor stays in the client ([0072](docs/history/0072-m3-phase-3c.md)) | Attribute-value projection (ADR-0014) is implemented as `MOOB_IOC_QUERY3` ([0318](docs/history/0318-projection.md), [ADR-0047](docs/decisions/0047-projection-ioctl-letter-and-scope.md)); the SQLite extension, `moobfs query --values` and the Python library's `Domain.query(values=...)` use it ([0322](docs/history/0322-b51-merge-and-evidence-target.md)) |
| 4. S4 and S2 | Hostile-lower tests ([0073](docs/history/0073-s4-hostile-lower.md)); fstests `quick` passes on ext4, btrfs and XFS with exclusions ([0091](docs/history/0091-s2-fstests-clean-with-exclusions.md)); `auto` ran once on the three lowers: 1, 4 and 1 failures of 779, none a layer defect, now in exclusion lists ([0239](docs/history/0239-s2-auto-and-s3-round.md)) | **Done locally for quick/auto**: target and exclusion-list reruns passed on all three lowers, zero failures ([0248](docs/history/0248-nightly-fuzzing-replay-tool-fstests-auto.md)); skipped cases remain explicit |
| 5. S6 and test infrastructure | Compatibility policy and `MOOB_ONLY` ([0084](docs/history/0084-s6-moob-only-kasan-required.md)); required KASAN job runs the suite when module/test inputs change | Other kernel series and distribution work remain under the security roadmap |
| Review round 2, R2-5 and R2-7 | Domain-rename and concurrent index-budget corrections reproduced negatively and validated in the complete native VM suite on ext4, btrfs and XFS; the unchanged kernel/layer code passed local KASAN/UBSAN/lockdep ([0174](docs/history/0174-root-path-race.md), [0175](docs/history/0175-over-budget-build-race.md)); all 11 checks on [PR 126](https://github.com/studiomoob/llmoobfs/pull/126) passed and it was merged on 2026-10-21 | Issues 110 and 111 were closed after the merge. This does not implement S9 fair budget shares or the broader S14–S21 test plan |
| M4 report | **Final report accepted 2026-12-02** ([0317](docs/history/0317-m4-final-report.md), harness [0316](docs/history/0316-m4-harness.md)): `QUERY2` against SQLite in three cache settings and the user-space index on ext4, btrfs and XFS, profiles 6, 8 and 16, 30 repetitions with intervals; per-candidate authorization, build time S1 to S6, budget saturation, per-operation cost, device writes and concurrency at 1 to 100 processes; the pilot ([0088](docs/history/0088-m4-report.md)) stays as history; a weekly trend run on GitHub's runner is not a reference measurement ([0238](docs/history/0238-weekly-bench-workflow.md)) | A second physical machine's rerun (welcome, not required); the index lock under long queries mixed with writes, by its own ADR (ADR-0048, journal 0321: the attribute set's wait at 100 processes fell from 11.4 to 4.6 ms; the report also indicated the per-result-check chunk in fallback domains, corrected in [0319](docs/history/0319-fallback-chunk.md)) |
| ADR-0012 — On-demand, reclaimable index | Domain build ([0098](docs/history/0098-index-on-demand.md)), releases ([0101](docs/history/0101-domains-released.md)), tracepoints ([0102](docs/history/0102-index-tracepoints.md)); steady-state cost measured ([0139](docs/history/0139-query-buffer-regression.md)) | Performance residual investigation; fair shares are complete (ADR-0027, journal 0228) |
| S3 — syzkaller | Seven six-hour runs, no open report. The fifth reached 88.7 % aggregate handler coverage ([0143](docs/history/0143-syzkaller-fifth-run-threshold-met.md)). The sixth and seventh, on the hardened KASAN kernel, report `moobl_xattr_get` covered, so every handler function is exercised ([0239](docs/history/0239-s2-auto-and-s3-round.md)) | **Done** ([0245](docs/history/0245-s3-threshold-call-sites.md), [ADR-0032](docs/decisions/0032-s3-threshold-counts-kcov-call-sites.md)): the threshold counts KCOV call sites, and the handlers reach 688 of 781, 88.1 %. Next: seven complete S18 campaigns, scheduled by day or night on coordinated hosts (maintainer amendment, 2026-11-02) |

Stabilization update, 2026-10-20: a third finding, from the review of
[0151](docs/history/0151-review-d110d4e.md) (a chmod during the first build of a domain left the
file in `QUERY2` answers), is fixed in [0152](docs/history/0152-chmod-during-build-fixed.md).
The two correctness findings of the
[independent review](docs/history/0144-independent-review.md) have corrections
in [0149](docs/history/0149-sync-backing-file-flags.md) and
[0150](docs/history/0150-propagate-index-xattr-read-errors.md). Their integrated
full VM suite and local KASAN/UBSAN/lockdep run passed at `49098aa`;
pull-request CI is still a separate pre-merge gate, and publication awaits the
maintainer's approval. This
does not close the S3 per-function coverage gap or the performance residual.

Pause checkpoint, 2026-10-21: the combined correction of issues 110 and 111
had been published as [PR 126](https://github.com/studiomoob/llmoobfs/pull/126),
and new implementation was paused. At that point, exact-head CI, review, a
merge decision and issue reconciliation were the next steps.
Issue 112's batch-error contract was merged by PR 125 and its issue closed;
issue 114 remains partial because unprivileged allocation-fault coverage
(T9) is deferred.
The separate Dependabot PR 75 updated `ossf/scorecard-action`; at that
checkpoint, its old checks had passed but the branch was behind `main` and
needed refresh and recheck before a merge decision. That dependency update
was not part of the correction batch.

Integration update, 2026-10-22: PR 127 merged after all eleven checks passed,
including KASAN/lockdep. It completed issue 114's remaining T9 test and the
concurrent-budget follow-up of issue 111; issue 114 was reconciled and closed.
Issue 116 is being validated separately in journal 0180, while issue 118 and
the broader S9 fair-sharing policy remain open. The pause checkpoint above
describes its earlier date, not the present publication state.

Local validation update, 2026-10-22: issue 116's memcg correction passed
separate negative controls, the full native-KVM suite on ext4, btrfs and XFS
after PR 127 integration, and the full KASAN/UBSAN/lockdep suite. Its
accounting policy is accepted in ADR-0018. No controlled performance
comparison or pull-request CI has run for issue 116; its branch remains local
and the issue open. S9 fair sharing remains separate.

Publication update, 2026-10-22: the maintainer authorized push and
[PR 128](https://github.com/studiomoob/llmoobfs/pull/128) was opened for issue
116. Its exact-head CI and review are the next gates; no check or merge is
claimed at this checkpoint. The issue remains open, and the unmeasured
performance overhead remains disclosed in ADR-0018 and journal 0180.

CI correction, 2026-10-22: PR 128's `Lint` job rejected four documentation
commits without DCO `Signed-off-by` trailers. The original branch remains
preserved; [draft PR 129](https://github.com/studiomoob/llmoobfs/pull/129)
replays the same final code and tests from `main` in signed-off commits.
Its complete exact-head CI, review and integration are still pending.

*Status correction, 2026-10-22 ([0177](docs/history/0177-merged-pr-state-reconciled.md)):*
The checkpoint above records the state before merge. The exact published head
of [PR 126](https://github.com/studiomoob/llmoobfs/pull/126) passed its 11
reported checks; the maintainer merged it on 2026-10-21 and issues 110 and
111 were closed. [PR 75](https://github.com/studiomoob/llmoobfs/pull/75)
also passed its nine reported checks and was merged separately that day.
There are no open pull requests at this checkpoint. Resume with issue 114's
remaining T9 test gap, then investigate the resource-cost issues 116 and 118;
the pause did not imply production readiness or complete S9 fair sharing.

*Local progress, 2026-10-22 ([0178](docs/history/0178-unprivileged-allocation-fault-queries.md)):*
The T9 fault test found that an allocation failure during a per-result
permission lookup could produce a successful but incomplete QUERY2 answer.
The local correction makes that query return `ENOMEM` and adds unprivileged
fault cases. The full local KASAN and native Docker VM suites passed;
publication and issue reconciliation are pending. Issues 116 and 118 remain the next
resource-cost investigations after this step. A separate direct KVM run on the
dedicated Mac mini repeatedly returned `ENOMEM` in the issue 111 concurrent
budget test on ext4, although the reference Docker VM and full KASAN runs
passed. Investigate that KVM finding before treating the budget race as fully
stabilized; journal 0178 records the exact results and limits.

*Local follow-up, 2026-10-22 ([0179](docs/history/0179-kvm-overbudget-race-followup.md)):*
The dedicated-host KVM failure reproduced in an isolated run. The local
correction tries the next eligible built domain if the oldest one's build
mutex is busy. The targeted KVM case and the full Docker VM, native KVM and
KASAN/UBSAN/lockdep suites passed on the changed module, including budget
checks on ext4, btrfs and XFS. This remains unpublished; PR CI and integration
are separate gates. Issues 116 and 118 remain next in the stabilization order.

*Integration update, 2026-10-23 ([0181](docs/history/0181-merged-memcg-state-reconciled.md)):*
The exact head `90b3e68` of
[PR 129](https://github.com/studiomoob/llmoobfs/pull/129) passed all eleven
reported checks, including KASAN/lockdep, and was merged into `main` as
`40645e2` with the maintainer's approval. Issue 116 closed automatically.
The earlier checkpoints above retain their publication-time meaning. No
controlled before/after performance comparison was run for the memcg change;
issue 118 is the next resource-cost investigation, while S9 fair sharing
remains separate.

*Local issue 118 progress, 2026-10-23 ([0182](docs/history/0182-query-build-resource-cost-investigation.md)):*
Repeated KVM probes measured unprivileged build CPU/I/O and cross-user
budget eviction. ADR-0019 records the maintainer's resource-limit direction.
An experimental cumulative-work, elapsed-time and rebuild-frequency guard
is implemented locally. The targeted KVM regression and a pre-fix negative
control passed; the complete KVM suite, KASAN, performance comparison and
publication are separate gates. This does not implement S9 fair index-memory
shares or guarantee strict CPU-time or physical-I/O-byte limits. Journal
0192 later stopped a budget release from dropping another filesystem uid's
domain on the host; the sentences above remain the 2026-10-23 measurement.

*Integration update, 2026-10-25 ([0193](docs/history/0193-merged-per-mount-build-work-policy.md)):*
PR 138 merged the bounded `index_build_work` mount option after twelve green
checks. The 32,768-unit default remains, with an administrative 1,024–65,536
choice. Issue 118 stays open for real slow lower-device and large
single-project client evidence; S9 fair sharing remains separate. The
preceding 2026-10-23 paragraph is the earlier local checkpoint.

*Update, 2026-10-27 ([0210](docs/history/0210-security-batch-1-domain-records-and-slow-lower.md)):*
issue 118 is closed. Over an ext4 lower slowed to 400 ms per I/O the first build of a domain
stopped at its deadline with `ETIMEDOUT` and no partial answer. The statements above that issues
116 and 118 remain next or open are earlier checkpoints; both are closed.

*Update, 2026-10-28 ([0221](docs/history/0221-lookup-errnos-and-m8.md) to
[0224](docs/history/0224-passthrough-gaps-issue-115.md)):* the third batch of the security order
fixes F17 and closes issues 119 and 115; issue 117 is fixed for inodes without an index record and
stays open for inodes with one. S9 fair sharing remains open.

*Update, 2026-10-28 ([0228](docs/history/0228-security-batch-5-fair-shares.md)):* the fifth batch
implements S9 fair sharing ([ADR-0027](docs/decisions/0027-fair-shares-of-the-index-budget.md)): a
uid above its share of the index budget lends its room back to a uid below its own, and a uid
within its share keeps its domains. F2 is fixed. The statements above that S9 fair sharing is
open or separate are earlier checkpoints.

Planned from ADR-0017 (accepted 2026-10-20, journal 0156), the answers to the design objections of
review round 2:
- **Per-result checks as the default?** Measure every query answered with per-result permission
  checks (the fallback mode) against the homogeneous partition, by the method of
  `docs/benchmark-plan.md`. If the difference is small, per-result checks become the default.
- **The user-space comparison, extended.** The `udx` baseline (journals 0092, 0094) under
  concurrent writes and renames, right after permission changes, and with a `fanotify` mark;
  publish what each side gets right and wrong.

## Client integration and retrieval — G1 gate, G3 drill and G4 gate passed

Added on 2026-10-20 at the maintainer's request, following
[assessment 0164](docs/history/0164-roadmap-product-gaps.md) and recorded in
[journal 0165](docs/history/0165-client-roadmap-priorities.md). On 2026-10-24 the
maintainer accepted the first evolution batch as a document: the evaluation
protocol, the G1 scope and the G3 recovery bounds, in
[the protocol](docs/g6-evaluation-protocol.md) and
[journal 0188](docs/history/0188-g6-protocol-and-g1-scope.md). Journal
[0189](docs/history/0189-g1-adapter-package.md) then wrote the G1 adapter
package. The same evening the mounted gate passed on the dedicated Debian
host (ext4, kernel 6.12.111). The counters and the limits are in that
journal. The G3 identity-map drill then passed on that same corpus
([journal 0190](docs/history/0190-g3-restore-drill.md)). G2's fairness property is registered. A host regression then stopped a budget release from dropping another filesystem uid's domain ([ADR-0021](docs/decisions/0021-budget-release-keeps-the-builders-domain.md), [journal 0192](docs/history/0192-same-fsuid-budget-release.md)). A reserved share is not implemented and no latency ceiling is set, so G2 was incomplete at that checkpoint; the completion below supersedes that state. On 2026-10-25 a G4 amendment to the protocol was proposed ([journal 0194](docs/history/0194-g4-protocol-amendment.md)): freshness, inventory and revocation bounds for a per-uid derived index in user space. The maintainer accepted it, and the G4 package then met those bounds in three runs on the dedicated host ([journal 0195](docs/history/0195-g4-derived-index-package.md)). A G5 amendment with relevance and latency bounds was then proposed ([journal 0200](docs/history/0200-g5-protocol-amendment.md)) and accepted; on 2026-10-26 the G5 package met those bounds on the dedicated host ([journal 0201](docs/history/0201-g5-hybrid-retrieval-package.md)). On 2026-10-28 ADR-0027 gave the budget fair shares and protocol section 14 set G2's latency ceiling before the measurement; the noisy-neighbour shape met it in three runs on the dedicated host (journal [0228](docs/history/0228-security-batch-5-fair-shares.md)). On 2026-10-29 the user-visible diagnostics (`moobfs diagnose`, and `moobfs query` naming the bound that refused an `ENOMEM`) and the deployment recipe (`docs/operations.md` §5, a `user-.slice.d` drop-in setting `MemoryMax=`) were written in user space ([journal 0243](docs/history/0243-g2-diagnostics-and-deployment-recipe.md)); their dedicated-VM runs (suite step `diag`, `make install-test`) passed on 2026-10-30, and the maintainer accepted them on 2026-10-30, and G2 is done. The G6 final evaluation was
then unstarted. The maintainer accepted the G6 reference-client scope and its
latency, memory, correctness, relevance and freshness bounds on 2026-10-31
([protocol section 15](docs/g6-evaluation-protocol.md), journal 0307), before
implementation or measurement. On 2026-12-01 G6 passed: every one of those bounds held in three
gate runs on the dedicated host ([journal 0314](docs/history/0314-g6-launcher-and-gate-gaps.md)). Priorities are
not delivery dates or a production-readiness commitment.

The target experiment is file-backed agent memory on a managed Linux host, with
two distinct OS identities and private/shared domains. Application tenant labels
alone do not provide OS isolation. Reuse existing query, security and distribution
work; these packages do not replace their acceptance criteria or the institutional
collaboration track maintained separately.

**P0 — Existing correctness and security work remains open.** S9 fair sharing is
done since journal 0228 (ADR-0027); S9's remaining caps and the mount cost were tested when hit
and measured in journal 0235, and S9 closes when the maintainer accepts
[ADR-0029](docs/decisions/0029-s9-limits-met-by-existing-bounds.md); the open issues remain. Passing a test gate does not start a feature package. The protocol
batch of journal 0188 does not close P0 and does not contain the G1 package.

Effort is a preliminary engineering estimate: S = hours, M = one to three days,
L = one week or more. Estimates exclude external review and infrastructure wait
time and must be refined when a batch is scoped.

The [known-algorithm assessment](docs/research-algorithm-fit.md) maps existing
techniques to these packages, with evidence, trade-offs and experiment proposals.
It does not select an algorithm or authorize implementation.

| Item | Priority / effort | Scope and dependencies | Validation required before completion |
| --- | --- | --- | --- |
| **G1 — Usable client integration** | P1 / L, mounted gate passed 2026-10-24 | One narrow client package and one adapter, scoped in the protocol: durable publication, typed fields, paging, explicit errors, capability detection from an accessible domain and fallback. Builds on the [client contract](docs/client-contract.md) and [ADR-0013](docs/decisions/0013-user-space-query-library.md). Any new UAPI needs its own decision; projection remains the separately accepted ADR-0014. | Adapter answers equal the reference on the supported query shapes, including multi-page results; test a caller unable to open the mount root, missing/unsupported module, budget exhaustion and heterogeneous files. Fallback must preserve the caller's access restrictions. Crash injection at publication steps yields an old complete or new complete final file (or absence before first publication), never mixed content/attributes. Document concurrent-writer semantics and unsupported operations. |
| **G2 — Predictable shared operation** | P1 / L, cross-user budget release stopped on the host (ADR-0021); fair shares (ADR-0027) and the latency ceiling of protocol §14 met on the dedicated host in 3 of 3 runs on 2026-10-28 (journal 0228); S9 caps hit and mount cost measured in suite steps `limits` and `mountscale` (journal 0235, ADR-0029 accepted); user-visible diagnostics and the deployment recipe that sets `MemoryMax=` for the users of a shared mount written on 2026-10-29 (journal 0243: `moobfs diagnose`, the `ENOMEM` attribution of `moobfs query`, `docs/operations.md` §5), their VM runs (suite step `diag`, `make install-test`) passed on 2026-10-30; **done**, accepted by the maintainer on 2026-10-30 | Deliver the remaining [S9](docs/security-roadmap.md#s9-resource-limits-and-denial-of-service) work with user-visible diagnostics, workload limits and a supported deployment recipe. Reuse ADR-0012 and tracepoints. Distribution continues to require its existing gates. | In a dedicated VM, exercise two users, a noisy neighbor, cold/warm domains and budget saturation. Verify the configured resource policy and explicit errors, compare answers with the oracle, record actual memory including query buffers, rebuild counts and p50/p95/p99 latency. The declared workload must meet pre-registered resource and latency bounds under contention. No silent partial success. |
| **G3 — Portable backup and recovery** | P1 / M, identity-map drill passed 2026-10-24 | Complete the export/recovery work already proposed in [distribution strategy section 2.7](docs/distribution-strategy.md). Bounds for the identity-map drill are in the protocol. Content, typed attributes, identity and relevant permissions form the recovery unit. It does not require G1 or a persistent kernel index. | Restore into a fresh tree; compare content hashes, typed values, identity and ownership/mode/ACL semantics under a declared UID/GID mapping. Rebuild and compare query answers and denials for both users. Missing/corrupt metadata and incompatible versions must be detected. Refuse overwrite by default; verify content remains readable without the module. Any new export format requires a specification and compatibility decision. |
| **G4 — Derived-index lifecycle** | P2 / L, protocol amendment accepted and mounted gate passed in three runs 2026-10-25 (journals 0194, 0195) | A user-space contract for stable client identity, content version/hash, embedding-model version, reconciliation and protected caches. Depends on G1; shares the restored-data contract of G3. Revisions and change tracking remain in the client under [M3 section 5](docs/spec-m3.md). | Exercise update, rename, delete, permission revocation, watcher interruption, lost events, restart and model change. After reconciliation the derived inventory equals a fresh scan for the declared scope/version; no orphaned or obsolete version is served. Measure freshness against pre-registered bounds. New retrieval after a completed revocation must not deliver forbidden content; define in-flight behavior and test protected vectors/caches as well as files. |
| **G5 — Optional hybrid retrieval** | P2 / L, protocol amendment accepted 2026-10-25 and mounted gate passed 2026-10-26 (journals 0200, 0201) | Integrate structured filters, lexical retrieval and vector ranking in user space. Depends on G1 and G4; use G2's measured envelope for multi-user claims. Select an existing engine only after a bounded comparison. No vector/ANN implementation in the kernel is planned. | Establish an exact-scoring oracle over the complete eligible set, including sets larger than one QUERY2 page. Verify filter/authorization correctness and deterministic tie handling; measure relevance and recall@k, usable-result count, p50/p95/p99, CPU and total RAM against the same search engine over plain files plus a user-space metadata index. Any approximate mode must meet its pre-registered recall threshold. Include lexical-only and vector-only baselines, restrictive filters and revocation tests; no claim of inherited protection from timing/count/ranking leaks. |
| **G6 — End-to-end usefulness** | Cross-cutting: P1 protocol and section 15 bounds accepted 2026-10-31 (journal 0307); P2 **done** 2026-12-01: every section 15.3 bound held in three gate runs on the dedicated host ([journal 0314](docs/history/0314-g6-launcher-and-gate-gaps.md)) / L | The [G6 protocol](docs/g6-evaluation-protocol.md) (journals 0188, 0307) fixes a technical evaluation of the LangGraph `BaseStore` reference client. It combines G1–G5; G2 is done and G3's identity-map drill passed. External application adoption remains a separate question. Extend [M4](docs/benchmark-plan.md), without treating existing pilot results as fresh evidence. | Reproduce write → retrieve usable context → update → revoke/delete → restart/restore with two OS identities and private/shared domains. Publish raw data, pinned versions, repeated runs and intervals. Measure correctness, relevance, time to usable context, freshness, resources, recovery and adapter-specific maintenance burden under section 15's pre-registered bounds. The MoobFS path removes the scalar `meta` table, while both paths retain the watcher, FTS5 and vectors. Do not claim a speed advantage without paired episodes or a material integration gain from a table count alone; publish negative outcomes too. |

### Selection and validation rules

1. P1 foundations are considered before the P2 retrieval extension. G2 and G3
   need not wait for each other; this is a dependency statement, not an instruction
   to start concurrent work. Within P2, G4 precedes G5. G6 defines the method first
   and evaluates the completed integration last.
2. Before authorizing implementation, scope one client/workload and record numeric
   targets for latency, memory, freshness and relevance, corpus size, filter
   selectivity, concurrency, repetitions and the baseline. These are workload
   choices, not universal guarantees. A package cannot pass with unspecified
   targets or targets chosen after seeing results. Predefine how any reduction
   in integration burden will be measured (for example, duplicated metadata fields
   and client-specific synchronization paths).
3. Correctness failures, forbidden-content exposure, irrecoverable metadata loss
   or failure of a declared acceptance bound block completion. Defer, narrow or
   cancel an item when its benefit is not demonstrated; do not move work into the
   kernel merely to retain it on the roadmap. Runtime tests use dedicated VMs;
   kernel changes retain the existing regression, negative-run and sanitizer gates.
4. A fallback or search service must carry the intended credentials and protect
   derived data. Opening a result again does not establish absence of side
   channels. Revocation cannot retract content already delivered to a process.
5. Preserve ADR-0007: MoobFS already is a native stacked filesystem. An independent
   on-disk filesystem remains conditional on a measured lower-filesystem bottleneck.
   Kernel index persistence and a kernel change cursor retain their separate
   evidence gates below. No backend, new disk format or revised UAPI is selected
   by adding this plan.

## Consumable path — planned, user space only (ADR-0022)

Added on 2026-10-25 ([ADR-0022](docs/decisions/0022-kernel-freeze-and-user-space-consumable-track.md),
[journal 0196](docs/history/0196-consumable-path-roadmap.md)). Under the kernel freeze of the time (ended
on 2026-11-18 by [ADR-0042](docs/decisions/0042-no-human-review-gate-and-kernel-features-one-at-a-time.md)), these items
change no code in `layer/`, no UAPI and no format. They turn what exists into something a
technical user can install, mount and reach from an application, and they reuse stage 2 of
[distribution-strategy](docs/distribution-strategy.md) §8 and risks 5, 6, 10 and 11 of
[adoption-risks](docs/adoption-risks.md). Each needs the maintainer's go-ahead; C1 and C2 were started on 2026-10-25.
Packages were prepared and tested in VMs until the stage 2 gates passed; since 2026-11-17 they are
published in a signed apt repository (ADR-0041, journal 0302).

**Definition of done for the path.** On a clean Debian 13 VM with the matrix kernel, someone who
did not write the documents follows them and, within 15 minutes of their own time, installs the module, mounts it,
writes and queries memories from Python as two OS users with no leak between them, and
uninstalls it, leaving an ordinary tree with its attributes. The run is recorded with its time.

Three fronts run in parallel: the core (kernel fixes, S9/G2), the evolution track (G1–G6) and
this path. C5 builds on G1's adapter package and is scheduled with that front.

| Item | Priority / effort | Scope and dependencies | Validation required before completion |
| --- | --- | --- | --- |
| **C1 — First contact** | P1 / S, done 2026-10-25 ([0197](docs/history/0197-first-contact-and-install.md), PR 143) | Both READMEs open with what MoobFS is, for whom, its warning and one path to try it; the running status paragraph moves to a status page that the READMEs link. Same facts, both languages, every public surface in step. | A reader reaches "what it is", "is it for me" and "how to try" without scrolling past status history; `scripts/check-retired-claims.sh`, the site checks and the public-surfaces walk pass. |
| **C2 — Install and mount outside the test harness** | P1 / M, written 2026-10-25; `make install-test` passed in an emulated Debian 13 VM ([0197](docs/history/0197-first-contact-and-install.md)); merged in PR 143; a fresh Debian 13 kernel is outside the list (issue 142) | `docs/operations.md`: build against the running kernel's headers, `make install`/`modprobe`, a mount by `fstab` and by a systemd mount unit, `index_budget` and `index_build_work` choices, upgrade and uninstall. Needs an `install` target, which does not exist today. Matrix kernels only. | Followed step by step on a clean Debian 13 VM: the module loads, mounts at boot, survives a reboot and is removed cleanly; the lower stays readable with `getfattr`. A kernel outside the matrix is refused with a clear message. |
| **C3 — Container recipe, validated** | P1 / M, done 2026-10-25 ([0199](docs/history/0199-container-recipe.md)); `make container-test` passed twice (TCG, then KVM), Docker and Podman, rootless Podman with `--userns=keep-id` included | `docs/container-integration.md` from distribution strategy §2.5: host mounts, container gets a bind mount with aligned uids. Test the untested alternative there (a read-only bind of the whole root for `QUERY2`) and state the outcome. A kernel change found necessary goes to the core front (ADR-0022, decision 3). | In a dedicated VM with Docker or Podman: read, write and `setxattr` work through the bind mount; `QUERY2` works or fails exactly as documented; a second container under another uid sees nothing of the first. Rootless and user-namespace runtimes stated as refused or untested. |
| **C4 — `moobfs` command-line tool** | P1 / M, done 2026-10-25 ([0198](docs/history/0198-moobfs-command-line-tool.md), PR 144); full VM suite (three lower filesystems) and install test passed | `moobfs info`, `moobfs query` and `moobfs check` over existing ioctls and tools (`tools/query-common.h`, `moobfs-check`), with text and JSON output. User space; no new ioctl. | Answers equal `moobfs-index` (the oracle) on the shapes `QUERY2` supports, paging included; explicit errors for no module, wrong directory, budget exhaustion and `EACCES`; tested as two users in the VM suite. |
| **C5 — Supported client library** | P1 / M–L, after G1; phase 1 (library, `pip` install, kernel = scan) done 2026-10-26 ([0204](docs/history/0204-python-client-library.md), [ADR-0023](docs/decisions/0023-python-client-library.md)); phase 2 done 2026-10-27: `moobfs.langgraph`, G1's mounted gate passed three times on it ([0207](docs/history/0207-python-library-langgraph-store.md)); **done**; published on PyPI as `moobfs` 0.1.0 on 2026-12-22 by Trusted Publishing (`pip install moobfs`; [ADR-0059](docs/decisions/0059-python-library-on-pypi.md), [0359](docs/history/0359-python-library-pypi.md)) | Promote G1's adapter (`bench/client/`) into an installable, versioned Python package with capability detection and the scan fallback of [ADR-0013](docs/decisions/0013-user-space-query-library.md) and the [client contract](docs/client-contract.md). Scheduled with the evolution front. | G1's validation carried over to the package; installs with `pip` in a clean environment; the fallback returns the same answers without the module and keeps the caller's access restrictions. |
| **C6 — DKMS, packages and signing, prepared** | P2 / L, done 2026-10-29 in a VM, published 2026-11-17 in a signed apt repository (ADR-0041, journal 0302): `moobfs-dkms` and `moobfs-tools`, signed by the host's own DKMS key, `make package-test` under Secure Boot ([0229](docs/history/0229-dkms-and-debian-packages.md), [ADR-0028](docs/decisions/0028-dkms-and-debian-packages.md)) | `dkms.conf` that refuses kernels outside the matrix, `moobfs-dkms` and `moobfs-tools` `.deb` packages, MOK signing for Secure Boot, as proposed in distribution strategy §6. Built and tested in VMs only. Publishing stays behind stage 2 and the "Public release" row below. | Stage 2 acceptance 1, 2 and 4 of distribution strategy §8 in a VM: install on clean Debian, upgrade and roll back with `moobfs-check` and `QUERY2` equal to the oracle, kernel outside the matrix refused, signed module loads under lockdown and unsigned one is refused. |
| **C7 — Agent adapter (optional)** | P2 / M, after C5; done 2026-10-27: `moobfs.mcp`, an MCP server over stdio as the agent's uid ([0208](docs/history/0208-mcp-agent-adapter.md), [ADR-0024](docs/decisions/0024-mcp-agent-adapter.md)) | One adapter that exposes the library to agents through a standard protocol (for example a Model Context Protocol server), as an adapter outside `layer/`, client-neutral. Chosen only if C5 is done and a second client is wanted. | Its answers equal the library's; it runs under the agent's own uid and cannot act with another identity (the confused-deputy risk of distribution strategy §2.5); the two-user isolation test passes through it. |

## Applicability: corporate directory identities — planned, after the current batch

Added on 2026-10-30 ([journal 0244](docs/history/0244-directory-identities-roadmap.md)). A query
over the layer answers with the caller's own credentials, so on a host that resolves users and
groups from a directory service (SSSD with Active Directory or FreeIPA, LDAP), results follow the
directory's users and groups without a copy of permissions in an index. These items check that
claim and its limits; they change no code in `layer/`, no UAPI and no format (ADR-0022), stay
client-neutral, and each needs the maintainer's go-ahead. They start after the current batch.

| Item | Priority / effort | Scope and dependencies | Validation required before completion |
| --- | --- | --- | --- |
| **D1 — Directory-service identities** | P2 / M | A dedicated VM joined to a directory (FreeIPA or Samba AD in a second VM) through SSSD; domain users and groups own trees on a local lower; queries by those users. Group membership changes take effect at the user's next login, as everywhere in Linux; the test states it. | Answers equal the oracle for each domain user; a user removed from a group stops receiving that group's files after a new login and still receives them in the old session (documented, not hidden); no result reaches a user who cannot open the file. |
| **D2 — Network lower filesystems** | P2 / M, investigation | NFS and SMB (`cifs`) as the lower. [compatibility](docs/compatibility.md) item 4 already records that the NFS client leaves `i_generation` 0, so a reused inode number is not detected over it; SMB is unmeasured. The outcome may be a refusal or a documented limit, not support. | The VM suite's relevant steps run over each lower, or the lower is refused at mount with a clear message; the `i_generation` behaviour of `cifs` is measured; every result is recorded in compatibility, positive or negative. |
| **D3 — Positioning page** | P3 / S, after D1 (and D2's outcome) | One page in both languages: queries that follow Linux permissions and directory-service groups without replicating ACLs, with D1's evidence and D2's limits, no claim about timing or count leaks. | Every sentence points to a journal; the public-surfaces walk and `check-retired-claims.sh` pass. |

## Engineering practice — from the research of journal 0326

Added on 2026-12-12 ([journal 0326](docs/history/0326-engineering-practice-review.md)). What the
research on how robust kernel modules are engineered left for MoobFS. Items marked *no layer/*
change no code in `layer/`, no UAPI and no format, so they do not restart the syzkaller count of
ADR-0049 item 1; a defect they find is fixed after the 72-hour campaign of ADR-0051 (about 2026-12-17)
unless it is a security fix.

| Item | Priority / effort | Scope | Validation required before completion |
| --- | --- | --- | --- |
| **E1 — Grow the requirements registry** | P1 / M, no layer/; **done** 2026-12-12 ([0328](docs/history/0328-requirements-registry-growth.md)), merged in PR 235 | ADR-0050 acceptance: the LSM and permission behavior, the packages and the stated limits, each entry from a statement a document makes. | `scripts/check-requirements.sh` passes; the count of unclaimed markers falls. |
| **E2 — AI review on each pull request** | P2 / M, no layer/; in progress: procedure and prompts merged in PR 235, one batch of three reviewed (b54, [0329](docs/history/0329-ai-review-per-pull-request.md)) | A review pass with a published prompt set (review-prompts, or Sashiko self-hosted), posted as a comment, never blocking; "fix or explain" for each finding. | Three batches reviewed; false positives and real findings counted in a journal. |
| **E3 — Regression tests for the CVE classes of stacked filesystems** | P1 / M, no layer/; step `stackcve` in the suite, merged in PR 235 ([0330](docs/history/0330-stacked-fs-cve-class-tests.md)); its predicted finding fixed ([0334](docs/history/0334-private-security-fixes.md)); **done**: the isolating negative round for creation and the rounds for ACLs and file flags run on 6.12.111 and 7.3.4 ([0402](docs/history/0402-e3-e5-close.md)) | Writes of `user.moob.*` and metadata to the lower on behalf of a user: credentials, user namespaces, nosuid and idmapped lowers, as in overlayfs CVE-2023-0386, CVE-2021-3493 and GameOver(lay). | Each test fails on a build with the check removed (negative round, in a clone). **Done, 2026-12-30:** every `stale` case, `userns` and the depth check fail as named without their guard, each round moving only its own case (cases 6, 7 and 8 on Debian 6.12.111 and 7.3.4, journal 0402; the rest on s390x, journal 0330); `privx` cannot be reached from `layer/` (the VFS refuses first), as journal 0330 states. |
| **E4 — Multi-mode harness** | P2 / M, no layer/; **done** ([0331](docs/history/0331-multi-mode-harness.md)): step `multimode`, its XFS finding fixed, merged in PR 235 | The same operations on the plain lower, through the layer, and over a read-only lower, results compared, as unionmount-testsuite does. | Equal answers in every mode, or each difference explained. **Done, 2026-12-18:** `MULTIMODE_PASS` on ext4, btrfs and XFS on x86-64 under KVM and under KASAN/lockdep, 96 differences each listed with its source; the one unlisted difference found (XFS directory sizes) was a layer defect, fixed with a negative round (journals 0331, 0358). |
| **E5 — Execution-validated bug hunting with an LLM** | P3 / M pilot, no layer/; pilot run ([0332](docs/history/0332-variant-analysis-pilot.md)), its candidates reproduced and fixed ([0334](docs/history/0334-private-security-fixes.md), [0335](docs/history/0335-index-latency-and-long-paths.md)), merged in PR 235; **done**: reproduced under KASAN ([0358](docs/history/0358-e4-e5-runs-under-kasan.md)), count and cost of reproduction recorded ([0402](docs/history/0402-e3-e5-close.md)) | Variant analysis from the fixes already made; a candidate counts only with a reproducer under KASAN in a VM. | Candidates, reproduced findings and cost recorded. **Done, 2026-12-18:** 30 seed patterns, 23 candidates, 4 survivors; 5 reproducers (V1, V2, V3, P1, P2), all 5 reproduced under KASAN/lockdep in a VM on the tree before their fixes and none on the current tree; all five fixed with regression tests, P1/P2 disclosed (journals 0332, 0334, 0335, 0358). Cost (journal 0402): the search about 40 minutes and 300,000 to 400,000 tokens; the confirmation under KASAN about 65 minutes of VM time for the five on the tree before the fixes; the time of the first reproduction under KVM, the tokens of the reproduction and fix sessions and any person's time not recorded. |
| **E6 — A check against agent sign-offs** | P3 / S, study; **done** ([0333](docs/history/0333-agent-sign-off-study.md)), merged in PR 235 | Whether anything in a commit can tell an agent session apart; until then the rule is CONTRIBUTING's. | A journal with the answer. |
| **E7 — Compile-time probes for kernel functions** | P2 / L, touches layer/, after the stage-3 rounds | Feature probes in the manner of OpenZFS and Lustre instead of version numbers. | The suite on every supported kernel. |
| **E8 — TLA+ model checked against execution traces** | P3 / L, touches layer/ (tracepoints), after the stage-3 rounds | Trace validation of the index model. | Traces of the suite accepted by the model; a planted divergence rejected. |
| **E9 — Port to Linux 7.4** | P1 / M, touches layer/, after the 72-hour campaign; **done** for the build on 7.4-rc6 and the suite steps the change touches, under KASAN on s390x ([0338](docs/history/0338-e9-linux-7-4.md)), merged in PR 235; 7.4 joins `docs/compatibility.md` only after its release and CI evidence | The mainline canary of journal 0326 failed on 7.4-rc6: `const struct mnt_idmap *` in the inode operations and the xattr `set`, and the 7.3-or-later checks of `layer/moobl_compat.h`. A 7.4 branch there (or E7's probes), and 7.4 in `docs/compatibility.md` once tested. | `MAINLINE_CANARY_PASS` on 7.4; the suite and KASAN on 7.4; 6.12, 7.0 and 7.3 unchanged. |
| **E10 — A measured case against FUSE** | P2 / M, no layer/, after the stage-3 72-hour campaign (the benchmark host must be idle, `docs/e10-fuse-comparison-plan.md` §6; the maintainer's decision of 2026-12-21, update above; the campaign passed on 2026-12-25, so it may start); prepared, not run ([0343](docs/history/0343-e10-fuse-comparison-plan.md)) | ADR-0052: a minimal FUSE passthrough layer over the same lower with the same attributes in a user-space index; the project's benchmark workloads on both on the dedicated host (metadata operations, reads and writes, a query with per-result permission checks for several users). | Results in `bench/results/` and a journal; ADR-0052 confirmed or revisited; the checklist's FUSE row updated (plan, harness and decision rules prepared, not run: `docs/e10-fuse-comparison-plan.md`, journal 0343). |
| **E11 — Query expressiveness measured, then met in user space** | P2 / M, no layer/; steps 1 and 2 done and merged in PR 235 ([0340](docs/history/0340-query-coverage-matrix.md), [0341](docs/history/0341-e11-library-forms.md)); step 3 open | `QUERY2` takes up to four ANDed terms and orders by one attribute; OR across attributes, more terms and a second sort key are the client's (`docs/client-contract.md` §8). First count, in the ai-memory adapter and the second client's (journals 0007, 0089), how many terms real queries use and how often they need OR, more than four terms, a tie-break or paths over 256 bytes; and, for the attribute types, how many values one field holds (tags), whether 64 typed attributes per file suffice with one attribute per tag, and how often values need nesting, more than 1024 bytes of string or a vector. A list type in the kernel only with its own ADR and a measured cost. Before proposing anything, the prior art: the Be File System's query language and attribute indexes (Haiku's `bfs/Query.cpp`, references), the freedesktop `user.xdg.tags` convention for tags in one extended attribute, desktop indexers (Baloo, Tracker, Spotlight) and any kernel mechanism that already covers the need. Then give the Python library (`python/`, ADR-0023) OR across attributes, more terms and a second sort key over `QUERY2_BATCH`, the kernel still authorizing every result. A wider UAPI (a QUERY4) only if the counts ask for it, with its own ADR (ADR-0042: kernel features one at a time). | The counts in a journal (step 1 done from the source reading, journal 0340: 22 of 32 client queries need nothing the interface lacks; IN/OR is the main gap); the library's new forms tested against a brute-force oracle over the same tree, for several users; no result a caller could not see directly (step 2 done, journal 0341: `In`, `Or`, more than four terms and `Not` in `Domain.find`, equal to the oracle under KASAN on s390x, Linux 7.3.4, and on x86-64 under KASAN on 6.12.116, journal 0345, and in the CI KASAN legs of PR #235). Next, step 3: measure the library's IN against an in-kernel IN on one term before any ADR. |
| **E12 — Tests that pin the property's hypotheses** | P2 / M, tests and vm/ only, after the stage-3 campaign; **done** ([0348](docs/history/0348-e12-h3-behind-the-layer.md) to [0350](docs/history/0350-h4-hiding-mount-step.md)), merged in PR 235 | `docs/security-property.md` states the query property under hypotheses H1 to H7; three of them describe answers the layer gives today without a test fixing them: H3, a change made behind the layer (the answer may name a file made private on the lower until the domain's next build), first; then H4, a mount inside the domain that hides part of it in the caller's mount namespace (only `mounthide` pins it today); then H5, path-based LSMs (AppArmor, Landlock) not filtering answers. Each test pins today's behavior, so a change to it is seen, with a negative round. H3 done: step `behindchange` (journal 0348). H5 done: step `pathlsm` (journal 0349), Landlock on ext4, btrfs and XFS; an AppArmor subtree not run (no AppArmor in the KASAN guest kernel). H4 done: step `hidingmount` (journal 0350); `mounthide` stays opt-in as the test of a later fix of R1. The three tests are done. | One test per hypothesis in the suite, each with a negative round; the property document links them as evidence. |
| **E13 — Agent-tool trials** | P2 / M, no layer/; path A done ([0344](docs/history/0344-agent-tool-trials.md)), merged in PR 235; path B open | The module used as agent tools would use it as memory: two agents under two uids sharing one tree through MCP servers (`moobfs.mcp` and the reference filesystem server), Letta Code's memory layout, and the sandboxes Claude Code and Codex CLI put around commands (`bench/agent-trials/`). Path A, scripted clients with no LLM, done (journal 0344, [results](docs/agent-trials-results.md)); path B, one real agent-host session, needs the maintainer (his account and key); the sandboxes' seccomp filters on x86_64, as their products build them, not run (s390x only so far). | No leak and no miss between the uids, compared with an oracle; each attack's outcome and what stopped it recorded; path B's session and the x86_64 run in a journal. |
| **E14 — A query scoped to a directory the caller opened** | P2 / M, kernel feature (layer/ and UAPI), first after v0.7.0-experimental; **done** and on `main`: the kernel part in PR 245 (2026-12-20), the Python library and MCP server in PR 246, the C tool in PR 248 (journals [0354](docs/history/0354-e14-scoped-query.md), [0361](docs/history/0361-e14-library-and-mcp.md), [0362](docs/history/0362-e14-cli-scoped-query.md)); in `v0.8.0-experimental` | [ADR-0054](docs/decisions/0054-query-scoped-to-an-opened-directory.md), accepted 2026-12-15 (ADR-0053 option E): a flag `MOOB_QUERY2_F_SCOPED` makes `QUERY2`, `QUERY2_BATCH` and `QUERY3` answer only for files below the directory the call is made on, with paths relative to it; each result proven by a lookup from it. | **Done.** Kernel (journal 0354): spec-query-v2 §4.7 written; step `scopedquery` on three lowers (the rename race widened, Landlock, bind mount, hiding mounts, equivalence); negative rounds and KASAN/lockdep as journal 0354 records; AI-assisted review (ADR-0042 3.4) made 2026-12-18, nothing critical or high, its findings addressed 2026-12-19 with the maintainer's decisions (the directories between the domain and the scope need read and search; the proof compares the generation). Merged in PR 245 (`07170030`, 2026-12-20), whose CI printed `SCOPEDQUERY_PASS` on Debian 6.12.111, 6.12.113, 6.12.115, 7.3.3 and 7.3.4 and Ubuntu 7.0.0-43, and under KASAN/lockdep on 6.12.116, 7.0.14, 7.3.3 and 7.3.4. User space: `moobfs.Scope` in the Python library and `--scope` in its MCP server (journal 0361, AI-assisted review addressed), merged in PR 246 (`00633fd9`, 2026-12-21); the C tool's `moobfs query --scoped` (journal 0362: no unscoped fallback, an older module told by `GET_INFO` or a probe; step `scopedquery` checks it against the filtered unscoped answer), PR 248. Left: the new 72-hour campaign on a `layer/` with E14 and the stage-3 tag (update of 2026-12-21 above). |
| **E15 — Use-driven comparison: agents through MCP, several users on one tree** | P1 / L in all (harness and baseline M; each competitor M, FUSE S; campaign and report M), no layer/; **planned** ([ADR-0061](docs/decisions/0061-use-driven-comparison-harness.md) accepted by the maintainer on 2026-12-28, [0372](docs/history/0372-use-driven-comparison-adr.md)); phase 1, the harness skeleton, started 2026-12-28 ([0379](docs/history/0379-compare-harness-phase-1.md)), merged in PR 274; phase 2, the `sql-root` and `sql-user` back ends, implemented the same day ([0388](docs/history/0388-compare-harness-phase2-sql.md)), merged in PR 278; phase 3, the `fuse-kernel` and `fuse-user` back ends ([0389](docs/history/0389-compare-harness-phase3-fuse.md)), merged in PR 279; phase 4, the `qdrant` back end, implemented on 2026-12-29 ([0391](docs/history/0391-compare-harness-phase-4-qdrant.md)); the judge's windows leave out probes that straddle the next change, on a branch on 2026-12-30 ([0397](docs/history/0397-judge-straddling-probes-and-langgraph-in-the-harness.md)) | The maintainer's direction of 2026-12-25: the next phase is driven by real use, compared with what people would use instead, and MoobFS improved where it loses. First scenario: agents reaching files through MCP servers, one Unix user each, over one tree, with `chmod`, `setfacl`, `chown`, renames, unlinks and changes behind the layer during load. Competitors: SQLite with a fanotify or inotify follower (root with a broker, and per user), E10's FUSE opponent (root and per user), Qdrant with a payload filter on a copied reader list; `find` + `getfattr` as the floor. Metrics: latency per query type, revocation and grant windows, leaks and misses against the lower kernel's own decision, freshness, memory and CPU, privilege and rootless use, cold start. | Accepted ADR (done 2026-12-28); then the harness's `--dry-run` and a smoke run per system; the campaign with journal 0317's method (30 repetitions, bootstrap intervals, Mann-Whitney U) and a report journal that publishes every row, losses first; each trigger of ADR-0061 §10 opened as its own item (kernel features one per accepted ADR). |
| **E16 — Heterogeneous files in query answers** | P1 / L in all (ADR M; feature 1, a "not evaluated" signal, M in the kernel and S in user space; feature 2, partitions by permission signature, L), kernel features one at a time; **planned** ([ADR-0063](docs/decisions/0063-heterogeneous-files-in-query-answers.md) accepted by the maintainer on 2026-12-29, path "B then C", [0394](docs/history/0394-adr-0063-0064-0065-accepted.md); proposed in [0385](docs/history/0385-heterogeneous-files-adr.md), issue [#272](https://github.com/studiomoob/llmoobfs/issues/272)); feature 1 (option B) implemented and tested in the VM suite ([0393](docs/history/0393-adr0063-feature1-unevaluated-signal.md)); feature 2 (option C) only after feature 1's evidence | The homogeneity rule leaves files with another owner, a narrower mode or an extended ACL out of every answer, with no signal; the first harness smoke (exploratory) had 0 leaks and 16 767 misses on a multi-user tree. Feature 1 reports in the reply that such files were not evaluated, and the Python library and MCP server complete or flag the answer; feature 2 answers them from the kernel, one permission check per signature before the scan, so that no work depends on values the caller cannot read. | Accepted ADR; per feature, its specification in `docs/spec-query-v2.md` first, the suite steps of ADR-0063 §4 on the three lowers, a negative round, KASAN and lockdep for feature 2, an AI-assisted review (ADR-0042); the harness's realistic series with no silent miss after feature 1 and no leak. |
| **E17 — Agent memory frameworks on two back ends** | P2 / L in all (phase 0 S–M; LangGraph in the harness M; Letta Code M; ai-memory M; mem0 M; campaign and report M), no layer/; **planned** ([ADR-0064](docs/decisions/0064-memory-frameworks-on-two-back-ends.md) accepted by the maintainer on 2026-12-29, [0394](docs/history/0394-adr-0063-0064-0065-accepted.md); proposed in [0386](docs/history/0386-memory-frameworks-two-back-ends.md)); phase 0's prototype and smoke runs done, exploratory; ai-memory by option C (writes through its own server, a sidecar mirroring grants, reads through `moobfs.mcp` as each uid; option A once, as a transparency check), LangGraph in process only (no `langgraph-api`); phase 1 for LangGraph (open loop with probers, `PostgresStore`, pinned requirements) run as a smoke ([0395](docs/history/0395-memory-frameworks-phase1-langgraph.md)), no leak, exploratory; its move into E15's harness merged in pull request 289 on 2026-12-30 (systems `langgraph-sqlite`, `langgraph-postgres`, `langgraph-moobfs`; one `PostgresStore` per agent; a smoke on the test host with no leak and no revocation window, exploratory, [0397](docs/history/0397-judge-straddling-probes-and-langgraph-in-the-harness.md)); phase 2 for Letta Code (memfs-v2 read from v0.34.130, the adapter extended, a watcher, plain ext4 against MoobFS) run as a smoke ([0399](docs/history/0399-memory-frameworks-phase2-letta-code.md)), no leak, exploratory; phase 3 for ai-memory (option C, and option A once) run as a smoke ([0398](docs/history/0398-memory-frameworks-phase3-aimemory.md)), no leak by ai-memory's grants, option C's membership revocation bounded by its sidecar's poll, the item events inexpressible in ai-memory, exploratory; phase 4 for mem0 implemented on 2026-12-30 (app back end and a MoobFS hybrid, text and metadata only in the files, read path `post` by default and `pre` measured, no LLM; a guest smoke, exploratory); Graphiti dropped by the maintainer on 2026-12-30, its `add_triplet` having asked an LLM for 59 of 60 writes ([0401](docs/history/0401-memory-frameworks-phase4-mem0-graphiti.md)) | The maintainer's decision of 2026-12-28: each memory framework on its default store, with isolation as an application filter, and on MoobFS, with permission from the kernel, in the same multi-user scenario (private, group and public spaces; items revoked, shared and deleted, members removed during load). LangGraph store and Letta Code first, then ai-memory, then mem0 (a hybrid: vectors in its store; text, metadata and permission in files). Graphiti was dropped on 2026-12-30 (ADR-0064 §10's exit), to be reopened only if its maintainers point to a write path without an LLM. Frameworks stay clients, not competitors. A new series of E15's harness, not a new harness. | Accepted ADR and the maintainer's answers to ADR-0064 §10 (both 2026-12-29); one configuration page per framework, reviewed outside the project; the campaign with ADR-0061 §7's method and a report journal, losses first, including the two expected from phase 0 (membership revocation, and an item restriction lost on update in `MoobStore`). |
| **E18 — Errors while checking query results** | P2 / M (ADR S; kernel S, specification S, fault-injection tests M), a correction (the maintainer's decision); **done** ([ADR-0065](docs/decisions/0065-errors-while-checking-query-results.md) accepted on 2026-12-29, option E, tracepoint only, whole-call failure, [0394](docs/history/0394-adr-0063-0064-0065-accepted.md); proposed in [0390](docs/history/0390-errors-while-checking-query-results.md), issue [#269](https://github.com/studiomoob/llmoobfs/issues/269)); implemented in pull request 283, merged on 2026-12-29 ([0392](docs/history/0392-query-check-errors-correction.md)) | `caller_may_read()` turns every error other than `ENOMEM` into "left out", so an `EIO` from the lower silently shortens an answer, against `docs/spec-m3.md`. ADR-0065 proposes to decide by entitlement: an operational error refuses the call where the caller's right to the file is already established (a scoped query in a homogeneous domain; an error after the read and listing checks passed), and the candidate stays left out, visible to the administrator by a tracepoint, where it is not (fallback, labelling LSM), so that no reply reveals a matching file the caller may not read. | Accepted ADR; `docs/spec-query-v2.md` §4.2 and `docs/spec-m3.md` with dated notes; step `checkerror` with `dm-linear`/`dm-error` and `dm-flakey` on the three lowers, including the no-disclosure case; a negative round; the batch's KASAN/lockdep round. |

## Horizon to 2027-12, and what we will not do

Added on 2026-12-25 ([journal 0374](docs/history/0374-silver-badge-documents.md)). The next twelve
months as already decided or proposed; nothing here is new and nothing is a delivery date or a
compatibility commitment. Effort: S (hours), M (one to three days), L (a week or more), estimates
of work, not calendar time. The tables above keep each item's validation.

| Intention | State on 2026-12-25 | Effort |
| --- | --- | --- |
| A use-driven comparison: agents reaching one tree through MCP servers, one Unix user each, against the systems people would use instead, and improvements where MoobFS loses | Planned: ADR-0061 accepted on 2026-12-28 (roadmap item E15); phase 1, the harness skeleton (journal 0379), phase 2, the SQLite back ends (journal 0388), and phase 3, the FUSE back ends (journal 0389), on `main`; phase 4, the Qdrant back end (journal 0391) | L |
| Heterogeneous files in query answers: a signal that some were not evaluated, then partitions by permission signature (E16) | Planned: [ADR-0063](docs/decisions/0063-heterogeneous-files-in-query-answers.md) accepted on 2026-12-29; feature 1, the signal, implemented ([0393](docs/history/0393-adr0063-feature1-unevaluated-signal.md)) | M + S, then L |
| E10, a measured case against FUSE | Prepared, not run (row E10 above) | M |
| Packages of `v0.8.0-experimental`: the signed apt repository, COPR, OBS and the AUR | Recipes and install tests on `main` (ADR-0056, ADR-0057); publishing waits for the maintainer's decision and accounts | S per channel |
| Debian's 6.12.122 kernel in the matrix | Done: a supported kernel since pull request 257 (journal 0369) | S |
| OpenSSF Best Practices silver badge | The four missing documents written (journal 0374); the form is the maintainer's | S |
| E11 step 3, E7 and E8 | Open rows above | M, L, L |
| A second reviewer of the kernel code | Called for in [help-wanted](docs/help-wanted.md); no one yet | — |
| The items under "Depends on validation" below | Not scheduled; each needs its evidence first | — |

What we will not do, each with the decision that says so:

- Replace the kernel module with FUSE or a user-space API ([ADR-0052](docs/decisions/0052-why-not-fuse.md), `AGENTS.md` "Scope and validation").
- Change `layer/` or the UAPI for one client's need; client-specific behavior lives in an adapter (`AGENTS.md`).
- Change the on-disk conventions or the UAPI without a specification, tests of invalid inputs and an explicit compatibility decision, or add more than one kernel feature at a time, each by its own accepted ADR ([ADR-0042](docs/decisions/0042-no-human-review-gate-and-kernel-features-one-at-a-time.md)).
- Persist the index before measurements justify it (row "Index persistence" below, [ADR-0045](docs/decisions/0045-m4-final-campaign.md)).
- Accept user-namespace or idmapped mounts without a new ADR ([ADR-0011](docs/decisions/0011-threat-and-credential-model.md), "Credentials").
- Provide encryption or confidentiality against root; the lower's dm-crypt or fscrypt serve that ([ADR-0011](docs/decisions/0011-threat-and-credential-model.md), non-promise 1).
- Backport fixes to older tags: the latest stage-3 tag and `main` are supported ([SECURITY.md](SECURITY.md), [ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md) item 6).
- Call any release stable or production-ready before its stage's criteria are met ([ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md)).

## Depends on validation

These are deliberately **not** scheduled: each is conditioned on M4 results or
on the security roadmap, and a negative result may cancel it.

| Item | Condition | Reference |
| --- | --- | --- |
| Index persistence (surviving remount) | M4 must show that rebuild time or memory at the target scale justifies an on-disk structure, and a format and compatibility ADR must exist. The final M4 did not meet ADR-0045's rule (worst cold first query at S6: p95 2.4 s against 10 s; the whole S6 index used 28 % of the default budget; journal 0317), so it stays here | [spec-m3](docs/spec-m3.md) §1, [value-assessment](docs/value-assessment.md) §9 |
| Change cursor ("changes since revision") | Decision deferred; needs a client with a measured benefit and answers to the open questions in spec-m3 §5 | [spec-m3](docs/spec-m3.md) §5 |
| Own filesystem as a lower (the pre-ADR-0007 path) | Returns only as an alternative implementation of the same interface, and only with evidence that the mature lower filesystems are the bottleneck | [ADR-0007](docs/decisions/0007-stacked-memory-layer.md) |
| Public release (DKMS, `.deb`, kernel matrix) | *Met on 2026-12-25* with `v0.8.0-experimental` ([ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md); journals 0363, 0365); the packages of 0.8.0 and publication on COPR, OBS and the AUR are separate steps. *Since 2026-12-09 ([ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md), journal 0323):* stage 3's criteria are defined and audited; what is left is the order of work in journal 0323. Packages may be prepared in VMs under item C6; publishing them follows these gates. Stage 2 (technical preview) needs S1, S4, S5, S6, S2 results and S10, and, since [ADR-0030](docs/decisions/0030-stage-2-review-criterion.md) (2026-10-29), strong automated coverage (S3 threshold, fstests, fuzzing, KCSAN), every AI-assisted review finding reproduced with a regression test, and S14–S21 done, with no human review required; since 2026-11-11 (journal 0283) the remainder of issue 117 was a documented stage-2 limit, removed on 2026-11-14 (journal 0295, ADR-0038), GHSA-756j-cgwq-gvwm (fixed, published) is not an open known leak, and Part B of `docs/review-findings.md` is outside that criterion; by the release decisions of the same day (journal 0284), "a third party reproduces everything" means Parts A and B of the route of issue #195 (Part C, syzkaller, welcome but not required), a reproduction at `d96b0db` counts for the tagged commit if `layer/` does not change in between, and the tag `v0.6.0-experimental` and the `.deb` packages both wait for stage 2 to be declared; **stage 2 was declared on 2026-11-15** ([ADR-0039](docs/decisions/0039-stage-2-declared-reproduction-pending.md), journal 0297) with the third-party reproduction pending as a known open item (it came on 2026-11-18, journal 0306; its findings are fixed, the last by ADR-0043, journal 0310), issue #195's route pinned to the tag `v0.6.1-experimental` since 2026-11-17 (journal 0300; `v0.6.0-experimental` before), and the `.deb` packages published as a separate step, done on 2026-11-17 in a signed apt repository (ADR-0041, journal 0302); stage 3 (public) needs M4 published, S1–S6, S8–S10 done and, since 2026-11-18 ([ADR-0042](docs/decisions/0042-no-human-review-gate-and-kernel-features-one-at-a-time.md)), two independent AI-assisted reviews of the credential paths and the `QUERY2` authorization, made with different tools, every finding reproduced with a regression test; no human review is required, and one remains welcome. *Since 2026-12-19 ([ADR-0060](docs/decisions/0060-rolling-distributions-7-3-series.md), journal 0360):* Arch Linux, Fedora 45 and openSUSE Tumbleweed are in the matrix on 7.3 and their packages' ADRs (0056, 0057) are accepted, so stage 3 also needs their kernel-upgrade step (ADR-0049 item 4) and `.rpm` packages; publishing on COPR, OBS and the AUR waits for the maintainer's accounts (effort: M for the upgrade steps, S per channel) | [distribution-strategy](docs/distribution-strategy.md) §8 |
| Security roadmap, remaining items | S3 complete (ADR-0032); S7 continuous fuzzing (workflow written, journal 0237; first manual run passed on 2026-10-29, journal 0242; first scheduled run reported success on 2026-10-31, journal 0261), S8 runtime hardening (done 2026-11-18 with KMSAN, journal 0304), S9 (done 2026-10-29, ADR-0029), S10 real firmware and hardware (signing under Secure Boot and the reproducible module build are done in VMs and containers, journals 0229 and 0236), S11 M3/M4 surfaces (done 2026-12-09, journal 0324) | [security-roadmap](docs/security-roadmap.md) |

The [original architecture](docs/native-mvp.md) explores the full transactional
MVP; the [M1 format](docs/format-m1.md) intentionally does not implement it, and
ADR-0007 moved the project to a stacked layer. Any extension starts with an ADR,
a format or UAPI compatibility decision and measurable tests.
