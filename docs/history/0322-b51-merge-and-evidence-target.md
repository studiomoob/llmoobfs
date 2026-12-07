# 0322 — Batch b51 merged, its evidence published, and a short `--target` resolved

Started: 2026-12-07, about 07:05 Brasília time. Status: **in progress** on branch
`claudiofp/b52-next`. Written by Claude Code (an AI assistant) for the maintainer. Effort
recorded: calendar time.

## Batch b51 merged

Pull request #230 (ADR-0048, journal 0321) passed its 25 checks and was merged with the
maintainer's approval on 2026-12-06 at 17:13 Brasília time, merge commit `982bea0`. CodeQL
alert 55 (`cpp/cleartext-storage-file` in `tools/workspace.h`, open since 2026-11-21) had been
dismissed before as a false positive with the maintainer's approval: the value it follows is a
user or group name from `getpwuid()`/`getgrgid()` written into the workspace's JSON, not a
secret.

## Evidence published

The raw archive of the W8 measurement, `2026-12-06-macmini-index-lock-raw.tgz` (91 871 433
bytes, SHA-256 `3c5187e3…940d9e` as in `bench/evidence-release.md`), went to its own
pre-release, `bench-evidence-2026-12-06-macmini-index-lock`, with
`scripts/bench-evidence-release.sh --apply --target <merge commit> campaign` (journal 0320).
Size and digest were checked through the API and again on a download from the public URL.

## `--target` takes an abbreviated commit

The first `--apply` passed `--target 982bea01`. GitHub refused the release:
`HTTP 422: Validation Failed … Release.target_commitish is invalid`. Nothing was created
(`gh release view` found no release, draft or not). The rerun with the full SHA succeeded.

The script now resolves a hexadecimal `--target` shorter than 40 characters with
`git rev-parse --verify "<ref>^{commit}"` before any call to GitHub, and stops with a message
when the clone does not know the commit. A branch name is passed through unchanged.

Tests (local, macOS `sh`): `sh -n` and `shellcheck` clean; the resolution block run alone with
`982bea01` gave the full SHA, `deadbee1` stopped with the message, `main` and a full SHA were
unchanged.

## Index

The entry of journal 0321 in `docs/history/README.md` still said "in progress"; it now says
what the journal says, done.

## The weekly fuzzing round of 2026-12-06, and the code it fuzzes

The scheduled round (`nightly-host.sh`, Sundays 23:00 on the test host) ran 23:00–04:39 with
every phase exiting 0: the permission phase, 15 929 s of fuzzing (corpus 1 048, coverage
16 380, 337 518 executions, `crash_dirs=0`) and the replay (1 065 programs, all replayed, none
failed). Manager handlers 681/811 (84.0 %), call sites 685/781 (87.7 %), in the range of the
rounds of 2026-11-08 (84.6 %), 11-15 (83.5 %) and 11-22 (83.7 %). There was no round on
2026-11-29: the host was off from 2026-11-24 to 11-30. It was found off again on the morning
of 2026-12-07, after this round had reported; the maintainer switched it on. The cause is not
known; the round's log ends normally.

The round fuzzed `9dce137` (2026-11-04), as every scheduled round since journal 0248: the
script points at the snapshot `corrected-9dce137`, prepared for the S18 campaigns. Journal 0270
noted that it differed from the head only in documents; that stopped being true. `main` is 442
commits ahead, with `QUERY3` (ADR-0047), the G6 work, the fallback chunk (journal 0319) and the
index lock yield (ADR-0048), none of which a scheduled round has fuzzed, and the syzkaller
description of `QUERY3`, whose constant was written by hand (journal 0318), was never
extracted on the host.

Decision (maintainer, 2026-12-07): the scheduled round moves to a snapshot of `main`. Coverage
figures from then on are not comparable with the rounds on `9dce137`, since the module and the
description change; the S3 series is read per snapshot.
