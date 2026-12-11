# ADR-0030 — Review criterion of the technical preview: automated coverage and triaged AI-assisted findings; a targeted human review for the public release

Date: 2026-10-29. Status: **accepted by the maintainer on 2026-10-29** (journal 0240); amended on 2026-11-11 (journals 0283 and 0284, at the end).
Estimated effort: S (hours) for the decision and the documents. No kernel, UAPI or format change
(ADR-0022).

Amends: [`docs/distribution-strategy.md`](../distribution-strategy.md) §8 (stage 2 and stage 3),
[`ROADMAP.md`](../ROADMAP.md) (item 1, S1, of "Agreed sequence" and the "Public release" row) and
[`docs/security-roadmap.md`](../security-roadmap.md) S1. Their earlier text is kept, with dated
notes pointing here. It does not replace an earlier ADR.

## Context

`docs/distribution-strategy.md` §8 lists, for stage 2 (technical preview), "S1 (threat ADR), S4
(hostile lower), S5 (lint), S6 (`SECURITY.md`, versioning policy) completed; S2 (fstests) with
recorded results; signing documented and tested in a VM with lockdown (S10)". S1's own done-when
criterion in `docs/security-roadmap.md` is "ADR published, the module's `fs_flags` reviewed against
it, and `moobfs-check` reports the model version", which ADR-0011 met on 2026-10-12. But
`ROADMAP.md` keeps S1 open with "Independent human review of the whole kernel code" as its
remaining work, and its "Public release" row makes stage 2 wait for S1. Read together, the
preview waited for an independent human review of the whole kernel code.

No such reviewer is available. Review requests have been open since 2026-10-13 (journal 0084);
no one outside the project has read the kernel code by hand. What exists falls into three
categories, used from now on in every document:

1. **Automated tools:** the VM suite under KASAN, UBSAN and lockdep (a required check of `main`),
   KCSAN, syzkaller (five six-hour runs, journal 0143), fstests' `quick` group (journal 0091), the
   libFuzzer targets (journal 0237) and fault injection.
2. **AI-assisted reviews:** the two source reviews made by AI assistants (journals 0111 and 0114)
   and the later review rounds made by AI assistants (journals 0144, 0151 and 0155; the maintainer
   confirmed on 2026-10-30 that rounds 0151 and 0155 were AI-assisted); and the external
   reviewer's private reports of 2026-10-27 and 2026-10-28 (F15, F16 and GHSA-756j-cgwq-gvwm in
   the kernel; GHSA-4gr9-rvgr-44qj, GHSA-3wx4-fh9w-2v66 and the scan-walk pointer behind
   GHSA-f769-xjf5-54wc in user space). Those reports were produced with AI assistance: the reviewer
   chose where to look, reproduced the defects and wrote (F16) or checked the fixes, but the
   analysis was AI-assisted. Every defect they found was real, was reproduced, was fixed and has a
   regression test. Some current documents presented them as a partial independent human review;
   journal 0240 corrects that.
3. **Independent human review:** none yet.

## Decision

**Stage 2 (technical preview)** no longer waits for a human review. It requires:

1. strong automated coverage: the existing suite, KASAN/UBSAN/lockdep, KCSAN, syzkaller meeting
   the S3 threshold, fstests (S2 results recorded) and fuzzing (S7);
2. every finding of an AI-assisted review triaged, reproduced and turned into a regression test;
3. the S14 to S21 block of `docs/security-roadmap.md` ("making the tests find what reviews
   found") done, so that coverage does not depend on who reviewed.

The other stage-2 deliverables and acceptance tests of §8 (S1's ADR, S4, S5, S6, S10, the
packages, the five acceptance steps) are unchanged.

**Stage 3 (public release)** requires, besides its existing preconditions, at least one
independent human review, read by hand by someone who knows the VFS, targeted at the credential
paths (`override_creds()` and the paths that reach the lower filesystem) and at the `QUERY2`
authorization. It is to come from a volunteer reviewer. A hand-read review of all of the kernel
code remains a goal of stage 3, not a gate of stage 2.

S1 is closed by its own done-when criterion (ADR-0011); the human review it carried as remaining
work moves to the stage-3 preconditions.

## Alternatives

- **Keep the human review of the whole kernel code as a stage-2 gate.** Rejected: no reviewer is
  available and none is in sight, so the preview would stall indefinitely, while the risk it
  guards against can be reduced, for the preview's audience of technical users in VMs, by tests
  that find the classes of defect reviews found.
- **A paid audit** (for example through OSTIF, whose published range for initial audits is
  roughly US$30k–200k; in an AWS-funded program of ten audits the average was about US$74k;
  `docs/references.md` §38). Rejected: there is no budget for it.
- **Count the AI-assisted reports as a partial human review.** Rejected: the analysis was
  AI-assisted, so calling it independent human review would overstate what was checked. They are
  credited for what they are.

## Consequences

- Stage 2 now waits for: the S2 results (the `auto` group, beyond `quick`), the S3 threshold
  (the per-function criterion of journal 0154 still open), the S14 to S21 block (planned, not
  started) and the remaining §8 deliverables; packages stay prepared, not published, until then.
- The targeted human review moves to stage 3; `docs/help-wanted.md` asks for it.
- Documents state the three categories; no document may describe the AI-assisted reports as
  human review. Old wordings are in `docs/retired-claims.txt`.
- Risk: a defect class that neither the tests nor an AI-assisted review can see reaches the
  preview's users. The preview stays limited to VMs or dedicated hosts with documented limits.

## Amendment, 2026-11-11 (journal 0283)

Decided by the maintainer on 2026-11-11, about 08:30 Brasília time; the text above is kept.

- **Part B of [`docs/review-findings.md`](../review-findings.md) is informative.** The reviews and
  inspections journal 0240 does not classify as AI-assisted (journals 0019, 0020, 0023, 0066,
  0079, 0081, 0083, 0105, and the contributor's reviews of journals 0211 to 0213) stay outside
  criterion (2) of the decision above; the maintainer first agreed to this on 2026-11-09 and
  confirmed it on 2026-11-11. Their findings are still tracked in that register, and journal 0283
  added regression tests for those that lacked one and need no kernel change.
- **Issue 117 (finding M2 of journal 0155) is a documented limit of stage 2**, not a gap of
  criterion (2): its regression test for the part fixed (step `ixlock`) exists; the remainder
  (inodes with an index record still take the index lock for writing on instantiation and
  eviction) is contention under load, with no wrong answer and no security effect, and removing
  it needs a kernel change, frozen by ADR-0022. The issue stays open for the review of the freeze
  after `v0.6.0`. *Note, 2026-11-14:* [ADR-0038](0038-index-keeps-no-inode-pointer.md) makes
  that change an exception to the freeze, and journal 0295 removes the remainder.
- **GHSA-756j-cgwq-gvwm is not an open known leak** for the "no leak is known" condition of §8:
  fixed in journal 0216 with a regression test (`domainreuse`) and published (journal 0219).
- Acceptance step 5 of §8 is restated to match the behaviour of `QUERY2` (see the amendment of
  `docs/distribution-strategy.md` §8 of the same date).

## Amendment, 2026-11-11, about 13:00 Brasília time (journal 0284): recorded exceptions to criterion (2)

Decided by the maintainer; the text above is kept. Six findings of Part A of
[`docs/review-findings.md`](../review-findings.md) are accepted as **recorded exceptions** to
criterion (2) ("every finding of an AI-assisted review triaged, reproduced and turned into a
regression test"). Each fix was checked against the code; none can be shown by a regression test
without changing the frozen kernel (ADR-0022), or none has a symptom observable on the supported
kernels and lower filesystems:

| Finding | Fix | Why no regression test |
| --- | --- | --- |
| 0114 item 3, ref-walk revalidation reads a lower dentry `moobl_instantiate()` may free | journal 0120 | A test that fails without the fix needs a hold point inside ref-walk revalidation, a kernel change; a stress race would pass on the fixed code and fail only by chance on the old one. |
| 0114 item 6, long walks without `cond_resched()` | journal 0120 | The only symptom is scheduling latency or a soft lockup, reached only with a domain far beyond the index budget or with a scheduler-latency probe. |
| V8, rename copied the lower's whole `i_flags` | journal 0156 | No flag outside the copied mask has an effect the VFS shows on the layer inode after a rename that succeeds on ext4, btrfs or XFS; `S_SWAPFILE`, the one with a clear effect, makes the rename fail first. |
| M7, `capable()` and `ns_capable_noaudit()` | journal 0222 | No allowed or denied outcome differs; only whether an LSM logs the check. |
| M8.2, `getattr` without `AT_GETATTR_NOSEC` | journal 0221 | On the supported kernels `vfs_getattr()` adds the flag itself, so the two paths cannot be told apart. |
| M8.3, `flush` with the mounter's credentials | journal 0221 | None of ext4, btrfs and XFS has `->flush`. |

0114 item 8 is not an exception: it gets a regression test under the SELinux setup of S12
(`SELINUX_DIRREAD_PASS`, journal 0284), pending until it passes. A change to the kernel freeze
reopens these exceptions: each then gets a test or a renewed reason.

*Amended, 2026-11-11, about 21:30 Brasília time (maintainer's decision; journal 0284):* 0114
item 8 joins the exceptions. The SELinux test written for it cannot work: a domain without
`fd use` on the guest's `kernel_t` cannot even map its own executable, and SELinux gives the
lower file the SID of the task that opens it, which is the caller, so the old and the current
`moobl_iterate()` are both allowed with an unconfined mounter. Telling them apart needs a
confined mounter, and that run exposed a separate defect: since journal 0120 the read runs as
the mounter on a file with the caller's SID, so a confined mounter needs `fd use` on every
caller's domain (overlayfs opens its real files under the mounter's credentials and has no such
need). That defect is a documented stage-2 limit; its fix is a change to `layer/` for a later
batch under the freeze rules. The test was reverted.

*Amended, 2026-11-12, about 06:15 Brasília time (maintainer's decision; journal 0286):* the
defect is fixed under [ADR-0037](0037-open-lower-files-as-the-mounter.md). That change to the
freeze reopens the item 8 exception, as this criterion requires: a confined mounter now makes
its test possible; it gets the test or a renewed reason in a later batch.

*Amended, 2026-11-12, about 07:30 Brasília time (journal 0286):* it got the test in the same
batch (`SELINUX_DIRREAD_PASS` in the SELinux harness, which fails without `override_creds()` in
`moobl_iterate()`). 0114 item 8 leaves the exceptions; the six of 13:00 on 2026-11-11 remain.

*Amended, 2026-11-12, about 23:30 Brasília time (journal 0289):* V8 and 0114 item 6 got
regression tests that fail without their fixes, with no change to `layer/`, and leave the
exceptions, as item 8 did. V8: `tests/passthrough.c` case `swapflag` (suite), which covers the
site of the fix where a layer inode is made (a lower that is an active swap area gave the layer
inode `S_SWAPFILE`, kept after `swapoff`); the reason in the table above still holds for the
four rename sites. 0114 item 6: the opt-in suite step `walklatency`, a real-time latency probe
on the walk's CPU, meaningful on kernels without forced preemption. Four exceptions remain:
0114 item 3, M7, M8.2 and M8.3. Recorded without the maintainer, by the rule applied to item 8;
for the maintainer to confirm, in particular that V8's partial coverage suffices.

## Note, 2026-11-18 ([ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md), journal 0305)

The stage-3 precondition of the decision above (an independent human review of the credential
paths and the `QUERY2` authorization) is replaced: stage 3 needs two independent AI-assisted reviews
of that scope, made with different tools, under criterion (2). The kernel freeze ended with the same
ADR, so, by the rule of the amendment of 2026-11-11, the four exceptions left (0114 item 3, M7,
M8.2 and M8.3) are reopened: each gets a regression test or a renewed reason in a later batch, and
"it would need a kernel change" is no longer a reason by itself.

*Note, 2026-12-09 ([journal 0323](../history/0323-stage-3-audit.md)):* of the four reopened
exceptions, M7 and M8.3 have regression tests with negative rounds, and M8.2 is closed by
ADR-0040. 0114 item 3 has a renewed reason, not a kernel change: a probe saw no replacement of a
lower dentry in `moobl_instantiate()` in six suite steps, and the code shows it needs the lower
to change behind the layer. Pending the maintainer's acceptance.
