# ADR-0051 — A continuous 72-hour syzkaller campaign for stage 3

Date: 2026-12-12. Status: **Accepted** by the maintainer on 2026-12-12 (journal 0327). Estimated
effort: S (hours): a campaign driver on the dedicated host, this ADR and the documents that state
the criterion. Estimate, not labor time. No `layer/`, UAPI or format change.

Replaces item 1 of [ADR-0049](0049-stage-3-criteria-defined.md) ("four consecutive complete
weekly rounds"). ADR-0049's other items stand.

## Context

ADR-0049 item 1 asked for four consecutive complete weekly rounds of syzkaller on a snapshot whose
`layer/` and UAPI header equal those of the commit to be tagged, with no open report; a change to
`layer/` restarts the count. Its reason for four weeks was "about one month of calendar time".

A round on the dedicated host fuzzes for about 4.4 hours (2026-12-06: from 23:34 to 04:00, then a
replay to 04:39) on four of its eight CPUs, with two syzkaller VMs, once a week. Four weekly rounds
are about 18 hours of fuzzing spread over a month; the host fuzzes nothing on most hours. The
evidence a campaign gives comes from execution: hours of fuzzing, coverage and the corpus, and
whether coverage has stopped growing. Calendar time adds none of it by itself. The S18 campaigns
of November and the weekly rounds since then already show the manager's coverage near 16,370
(campaign c07, 2026-11-07: 16,374; round of 2026-12-06: 16,380).

The weekly cadence also made every change to `layer/` cost a month: a defect found by the new tests
of journal 0326 (roadmap E3, E4) could only be fixed after the fourth round.

## Decision

1. **Stage 3's syzkaller criterion is one continuous campaign of 72 hours of fuzzing**, followed by
   the replay of its corpus, on a snapshot whose `layer/` and UAPI header equal those of the commit
   to be tagged, with:
   - no open report (no crash directory, or each one triaged as not a defect of the layer);
   - a coverage plateau: the manager's coverage grows by less than 1% over the campaign's last 24
     hours, read from the coverage lines of `manager.log`.
   A change to `layer/` restarts the campaign. A campaign interrupted by the host (power cut,
   reboot) resumes from its kept corpus for the time left, as the nightly script already does;
   the interruption is recorded.
2. **It uses the host's nightly machinery** (`vm/syzkaller-nightly.sh` with an explicit deadline,
   the S3 descriptions and seeds, the corpus kept since the S18 campaigns) on four CPUs (4 to 7),
   and holds the nightly round's slots, so the nightly cron entry skips while it runs. The other
   four CPUs stay free for batch validation. Once the validation of batch b55 ends, the campaign
   may use all eight CPUs (four VMs) when no other VM job needs them; that change is recorded in
   the journal of the campaign.
3. **Between campaigns** the round runs every night at 23:00, no longer only on Sundays.

72 hours of fuzzing are four times the 18 hours of the four weekly rounds, in three days instead
of four weeks.

## Alternatives not taken

- **Keep four weekly rounds.** Calendar time without more fuzzing; a fix to `layer/` costs a month.
- **Seven nightly rounds** (about 31 hours in a week), the first form of this ADR on the same day,
  before publication. Replaced because the host was idle most hours and a continuous campaign
  gives more hours sooner.
- **A second, separate syzkaller manager in parallel.** Two managers with separate corpora explore
  mostly the same ground; one manager with more VMs shares what it learns. Hence item 2's eight
  CPUs instead.
- **Fuzzing on GitHub's runners.** No persistent corpus between jobs, and six-hour job limits.

## Consequences

- The earliest stage-3 tag moves from after 2027-01-03 to after the campaign, about 2026-12-15
  if `layer/` does not change and the campaign ends clean. *Note, 2026-12-13: restarted on
  2026-12-13 after a power loss; about 2026-12-16 (journal 0327).* *Note, 2026-12-14: restarted
  again with kmemleak off in the syzkaller kernel; about 2026-12-17 (journal 0327).* *Note, 2026-12-17: the campaign ended on 2026-12-17 with no
  crash and a coverage plateau; the earliest tag now waits only for the batch's validation and
  publication (journal 0327).* *Note, 2026-12-18 (journal 0353): the campaign does not cover
  `main`'s `layer/` as written: since its snapshot `fix-99dc380b`, `layer/` gained the Linux 7.4
  port's `moobl_idmap` alias (journal 0338; the same code on 6.12, 7.0 and 7.3) and the version
  string `0.7.0` (journal 0351). Item 1 makes no exception for such changes. The maintainer decided
  on 2026-12-18 that the stage-3 tag waits for one new 72-hour campaign after roadmap item E14
  (ADR-0054), which changes `layer/` anyway, rather than a campaign now. Item 1 does not say
  whether a replay stopped by its deadline (journal 0327: 952 of 1,211 programs) counts; open for
  the next campaign.* *Note, 2026-12-21 (journal 0363): the maintainer decided that a replay stopped by its
  deadline does not count; the replay must finish. The campaign's driver reserves 12 hours for it
  and, if it still stops, continues it from its cache until it finishes. The stage-3 tag will be
  `v0.8.0-experimental`; the module version `0.8.0` is set in `layer/` before the snapshot, so
  the tag needs no later `layer/` change.*
  *Note, 2026-12-25 (journal 0363): the campaign on `main-4a01a26f`
  met item 1: 72 hours of fuzzing from 2026-12-21 20:41 to 2026-12-24 20:41 Brasília
  time with no interruption, no crash directory and no open report, coverage 15,949 with
  0.0 % growth over the last 24 hours, and a finished replay of 1,164
  programs. The stage-3 tag `v0.8.0-experimental` follows it (journal 0365).*
- Every surface that stated four weekly rounds states the 72-hour campaign (journal 0327); the
  old wording is in `docs/retired-claims.txt`.
- The host fuzzes most of the time. Benchmark campaigns, which must not overlap a syzkaller run
  (ADR-0045), wait for a gap between campaigns.
- A defect in `layer/` found during the stage-3 work costs three days of fuzzing, not a month.
