# ADR-0049 — The open criteria of stage 3, defined

Date: 2026-12-09. Status: **accepted** by the maintainer on 2026-12-09 (journal 0323); item 1 replaced by ADR-0051 on 2026-12-12. Estimated effort: S (hours) for the
decision and its amendments. The work it defines is estimated item by item in journal 0323.
These are estimates, not labor time.

*Note, 2026-12-27 (journals [0363](../history/0363-stage3-campaign-on-main.md),
[0365](../history/0365-v0-8-0-release-preparation.md) and 0377):* the criteria below are met;
the first stage-3 tag, `v0.8.0-experimental`, was cut on 2026-12-25 on the merge `ca430f88`.

Amends: [`docs/distribution-strategy.md`](../distribution-strategy.md) §8, stage 3. Builds on
[ADR-0030](0030-stage-2-review-criterion.md) and
[ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md), which it does not
replace.

## Context

Stage 3 is the public release (`docs/distribution-strategy.md` §8). Since ADR-0042 it needs no
human review. On 2026-12-09 the maintainer confirmed that a human review is not a milestone of
the project: it stays welcome and gates nothing.

Journal 0323 audits every stage-3 precondition, deliverable and acceptance criterion against the
evidence. Most are met. Several cannot be met because §8 never defined them:
- "syzkaller with no open reports for a defined period" names no period;
- "the full matrix" does not list its cells, and distribution kernels have no KASAN build;
- S11 "reviewed" has no done criterion, and its section lists only surfaces that never arrived;
- the support policy has no window;
- "scale above what was measured" is not stated as not validated anywhere;
- the packages are `.deb` for Debian 13. §8's deliverables list `.rpm`, but no RPM
  distribution is in the matrix.

## Decision

Each item below defines a criterion of §8. It does not add one, except item 7, which applies
ADR-0042's own rule to work done since that rule was written.

1. **Syzkaller period.** Four consecutive complete weekly rounds on the host's schedule. They run
   on a snapshot whose `layer/` and UAPI header equal those of the commit to be tagged, and they
   leave no open report. A change to `layer/` restarts the count. The first round that can count
   is that of 2026-12-13, on `main-982bea0`.

   *Note, 2026-12-11:* the fix R1 of journal 0323 changed `layer/`, so the rounds on
   `main-982bea0` no longer count. The snapshot moved to `main-32057c0` before the round of
   2026-12-13 (journal 0325), so that round can still be the first.

   *Note, 2026-12-12:* replaced by [ADR-0051](0051-continuous-syzkaller-campaign.md): one
   continuous campaign of 72 hours of fuzzing with no open report and a coverage plateau
   (journal 0327).
2. **The full matrix** is the kernel table of `docs/compatibility.md` §1, the distribution and
   kernel rows in force when the tag is made. KASAN, lockdep and KFENCE are green on the upstream
   build of each series in the `kasan.yml` legs: 6.12, 7.0 and 7.3. This stands in for
   each distribution kernel, as it already does for stage 2. Each distribution row passes the
   native VM suite in CI. KCSAN and KMSAN stay on 6.12, as recorded in S8.
3. **Stage 2 repeated per row.** Each distribution in the matrix gets the install test of its
   packages, or of the DKMS build where no package is published for that distribution, in a VM of
   that distribution:
   - Debian 13 on 6.12;
   - Debian 14 on 7.3;
   - Ubuntu 26.04 on 7.0.
   `.rpm` leaves stage 3's deliverables until an RPM distribution enters the matrix.

   *Note, 2026-12-18 (journal 0356):* [ADR-0057](0057-arch-aur-packages.md), proposed, adds
   Arch Linux packages for the AUR and their install test in an Arch VM (`make arch-test`). An
   Arch row enters this list only with its decision 3: an Arch `linux` entry in
   `scripts/supported-kernels` with the evidence of `docs/compatibility.md` rule 3. Until then
   the list above is unchanged.

   *Note, 2026-12-18:* RPM packages for Fedora and openSUSE are proposed in
   [ADR-0056](0056-rpm-packages-fedora-opensuse.md) (journal 0355): built and tested locally, not
   published. No RPM distribution is in the matrix, so this item is unchanged.

   *Note, 2026-12-19 (journal [0360](../history/0360-matrix-arch-fedora-tumbleweed.md),
   [ADR-0060](0060-rolling-distributions-7-3-series.md)):* ADR-0056 and ADR-0057 are accepted, and
   three rows entered the matrix with the evidence of `docs/compatibility.md` rule 3: Arch Linux
   on 7.3 (`7.3.*-arch1-*`), Fedora 45 on 7.3 (`7.3.*-*.fc45.x86_64`) and openSUSE Tumbleweed on
   7.3 (`7.3.*-*-default`). They join this list, each with its install test in a VM of that
   distribution (`make arch-test`; `make rpm-test` for Fedora 45 and Tumbleweed), and `.rpm` is
   again a deliverable of stage 3. Their packages are not published (the channels need the
   maintainer's accounts), so item 4's kernel-upgrade step is still to be added for them; under
   item 2 the upstream 7.3 legs stand for their KASAN evidence.
4. **Kernel upgrade with DKMS** is one VM step for each packaged distribution: install, upgrade
   to a newer kernel of the same series, reboot, and check that the module rebuilds, loads and
   mounts.
5. **S11 reviewed** means one journal with one entry per surface that M3 and M4 added, each
   followed by its test or by its absence with the reason:
   - `QUERY2` and its cursor;
   - `QUERY2_BATCH`;
   - `QUERY3`;
   - the tracepoints;
   - the yield of ADR-0048;
   - the client library and the MCP adapter.

   The surfaces S11 listed in advance are recorded as absent: `open_by_handle_at` handles,
   revisions and snapshots, and content policy for LLM clients.
6. **Support policy.** The latest stage-3 tag and `main` are supported, with no backports. A
   security fix comes as a new tag. `SECURITY.md` and `docs/compatibility.md` §5 say so.
7. **Per-feature AI-assisted review, made up.** ADR-0042 item 3.4 requires an AI-assisted review
   of each kernel feature before its pull request. Neither `QUERY3` (journal 0318) nor ADR-0048
   (journal 0321) had one: both were written by Claude Code, and no independent review was
   recorded. A review of both, with a different tool started without the authors' notes, under
   criterion (2), is a precondition of the stage-3 tag. The four exceptions that ADR-0042 item 4
   reopened (0114 item 3, M7, M8.2, M8.3) each get a regression test or a renewed reason in the
   same batch.

   *Note of 2026-12-09 (journal 0323):* Codex, the different tool, stopped twice on its
   provider's safety check before writing anything. The maintainer accepted instead a review by a
   Claude Code subagent started without the authors' notes and without the author's session
   context. It is the same tool as the author, which is a weaker independence than this item
   asks; a review by a different tool stays welcome.
8. **Scale.** README (both languages), `docs/when-not-to-use.md` and the status pages state that
   scale above the measured 60 000 files on one mount (eight domains) is not validated.
9. **S10 on real hardware.** The module is loaded and the suite runs on the dedicated host, a
   physical machine. This counts for "real hardware". Secure Boot enrolment on real firmware, and
   a rebuild by someone outside the project, stay welcome and gate nothing, as the human review
   does under ADR-0042: the project cannot produce either by itself.

## Alternatives

- **Leave the criteria undefined and judge at tag time.** Rejected: stage 3 could never be shown
  met, and the judgment would be made after the fact.
- **A longer syzkaller period, such as twelve weeks.** Not proposed: seven complete campaigns
  already passed for S18 (journal 0248), and the weekly round adds to them. Four weeks is about
  one month of calendar time.
- **KASAN builds of each distribution kernel.** Not proposed: the distributions ship no KASAN
  kernel, and a rebuild with their configuration is the upstream build already in CI, for the
  same series.
- **Keep Secure Boot on real firmware as a gate.** Not proposed: the dedicated host's 2011
  firmware has no Secure Boot, and no hardware that does is available to the project.

## Consequences

- Stage 3 has a finite list. Journal 0323 orders it, with effort.
- The earliest stage-3 tag is after the fourth counting weekly round. If `layer/` does not
  change, the round of 2027-01-03 is the fourth.
- Any `layer/` change before the tag restarts the count. Kernel features wait for the tag, or
  are accepted knowing that.
