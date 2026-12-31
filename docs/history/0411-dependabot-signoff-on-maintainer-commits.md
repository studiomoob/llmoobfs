# 0411 — Sixty-five commits merged with dependabot's sign-off instead of the maintainer's

Date: 2026-12-31. Started 10:40, ended 11:10 BRT (calendar time). Recorded by the maintainer's
coordinating session (Claude Code).

## What happened

From the early morning of 2026-12-30 until 2026-12-31, the coordinating session signed the
maintainer's branches before each push with a command that copied the first `Signed-off-by:`
line found in the last thirty commit messages of `origin/main`, instead of building the line
from the maintainer's own identity as `sign-batch.sh` does (journal 0333). After the merges of
Dependabot's pull requests 241, 243, 258 and 259 on 2026-12-30 (main `837466ae`), the first such
line was dependabot's. Every branch signed after that carried `Signed-off-by: dependabot[bot]`
on commits the maintainer authored. `scripts/check-signoff.sh` accepts dependabot's sign-off by
design and is not part of CI (journal 0333), so nothing refused them.

A subagent writing ADR-0068 noticed it on 2026-12-31 and reported it; the count below was taken
from `git log origin/main` that day.

## Affected commits on `main` (65, non-merge, authored by the maintainer)

| Pull request | Merge commit | Commits |
| --- | --- | --- |
| #293 | `d3c0826e` | `521dd9ef` `7d60d84e` `7d035b6b` |
| #292 | `c7f18ca4` | `5a16fcc8` `90095d41` `bdb5e9d1` `888a9e22` `cb218d11` `74b74bbb` `b3bf88e6` `8703d120` `3adf3a94` `bfa5f3f7` `2d3bb035` |
| #291 | `7cbe012c` | `54d913d5` `375b612d` `6894c431` `e02077c0` `0ca7bafa` `9ac1b77d` `b0e83b41` `d68a2b0e` `4f55a968` `74841c7f` `406d7c05` `9a10984b` `8c16da82` `8ab8bc6d` `ed9c6165` `0e4bfb6a` `008384c2` `97d84fec` |
| #290 | `8b93899f` | `dc8c3d09` `18829868` `8ce5895f` `f31f4c98` `1dd4743d` `503055ed` `a18c824d` `a36c28be` `24b941f5` `fddfbd8b` `adc1c646` |
| #289 | `91561155` | `457b001e` `9d342db4` `8f0d61e1` `39fa158a` `2ec0e93d` `f2135019` `917b6328` `53ebea71` `b78fb83d` |
| #288 | `80d30491` | `b84f7aa2` `2b70f681` |
| #287 | `aef9086d` | `3bd36103` `c6f5b4fd` `e43d113f` `b5c60bf6` `6737de4d` `bb100c07` `1411434f` `6553f945` `8b651b77` `7c6fd215` `f3c4522c` |

The trees of these commits are what was reviewed, tested and merged; only the sign-off line is
wrong. The merge commits themselves carry no sign-off.

## Decision of the maintainer (2026-12-31)

- **No rewrite of `main`** (AGENTS.md: shared history is not rewritten). This journal is the
  record: **the maintainer certifies the Developer Certificate of Origin for the 65 commits
  listed above**, as he would have by his own `Signed-off-by:`; dependabot's line on them is an
  error of the signing step and certifies nothing.
- `scripts/check-signoff.sh` now refuses an accepted bot's sign-off on a commit that the bot did
  not author (it accepted it before). Checked on `7d60d84e` (refused, as it should be) and on
  Dependabot's own commits of pull request 259 (accepted).

## Fix of the signing step

The coordinating session now builds the line from the maintainer's `git config` (as
`sign-batch.sh` does), deletes any dependabot sign-off on the maintainer's commits, and checks
that every new commit carries the maintainer's line and none carries dependabot's. The open
branches signed the wrong way were signed again and pushed with their trees unchanged: pull
requests 286 and 294, and the private branches of two corrections in preparation.

## Limitations and next steps

- The maintainer decided the same day to run `check-signoff.sh` in `make lint` (when
  `origin/main` exists) and in CI's sign-off step on every pull request's range, which would
  have caught this; journal 0333's proposal is thereby adopted. It checks only the commits of a
  range, so the 65 commits above, already on `main`, are not re-checked.
- The tags are not affected: `v0.8.0-experimental` predates 2026-12-30.
