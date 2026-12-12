# ADR-0051 — Daily syzkaller rounds for stage 3

Date: 2026-12-12. Status: **Accepted** by the maintainer on 2026-12-12 (journal 0327). Estimated
effort: S (hours): the host's schedule, this ADR and the documents that state the criterion.
Estimate, not labor time. No `layer/`, UAPI or format change.

Replaces item 1 of [ADR-0049](0049-stage-3-criteria-defined.md) ("four consecutive complete
weekly rounds"). ADR-0049's other items stand.

## Context

ADR-0049 item 1 asked for four consecutive complete weekly rounds of syzkaller on a snapshot whose
`layer/` and UAPI header equal those of the commit to be tagged, with no open report; a change to
`layer/` restarts the count. Its reason for four weeks was "about one month of calendar time".

A round on the dedicated host fuzzes for about 4.4 hours (2026-12-06: from 23:34 to 04:00, then
a replay to 04:39; `NIGHT_FUZZ_S=18000`, `NIGHT_END=07:00`) and runs once a week, on Sundays at
23:00. Four weekly rounds are therefore about 18 hours of fuzzing spread over a month, and the
host fuzzes nothing on the other six nights. The evidence a round gives comes from execution:
hours of fuzzing, coverage and the corpus. Calendar time adds none of it by itself.

The weekly cadence also made every change to `layer/` cost a month: a defect found by the new
tests of journal 0326 (roadmap E3, E4) could only be fixed after the fourth round.

## Decision

1. **The round runs every night** at 23:00 on the dedicated host, with the same script, snapshot
   and limits as the weekly round (`nightly-host.sh`, `vm/syzkaller-nightly.sh`).
2. **Stage 3's syzkaller criterion is seven complete rounds on consecutive nights**, on a snapshot
   whose `layer/` and UAPI header equal those of the commit to be tagged, with no open report. A
   night without a complete round (host down, round skipped or cut short) breaks the sequence,
   as a missed week did. A change to `layer/` restarts the count.
3. **Daytime work on the host leaves the night to the round**: a job that cannot end before 23:00
   waits until the round has ended (by 07:00).

Seven nights are about 31 hours of fuzzing, close to twice the 18 hours of the four weekly rounds,
in one week instead of four. The first counting round is the first nightly round after the
host's schedule changes; if `layer/` does not change, the seventh ends a week later.

## Alternatives not taken

- **Keep four weekly rounds.** Calendar time without more fuzzing; a fix to `layer/` costs a month.
- **Four daily rounds**, the same 18 hours in four nights. Faster, but no more evidence than
  today; seven nights give more.
- **More virtual machines per round, or fuzzing on GitHub's runners.** The host's round already
  uses its four reserved CPUs; GitHub's runners have no persistent corpus between jobs and their
  runs would not be the host's rounds this criterion counts. Left for later.

## Consequences

- The earliest stage-3 tag moves from after 2027-01-03 to about a week after the switch.
- Every surface that stated four weekly rounds states seven daily ones (journal 0327); the old
  wording is in `docs/retired-claims.txt`.
- The host is busy every night from 23:00 to at most 07:00. Benchmark campaigns, which must not
  overlap a fuzzing round (ADR-0045), and long VM jobs run in the day.
- A defect in `layer/` found during the stage-3 work costs a week of rounds, not a month.
