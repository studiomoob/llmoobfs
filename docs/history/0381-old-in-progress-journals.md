# 0381 — Old journals left "in progress" or "pending": dated closing notes

Started: 2026-12-28, 09:51 Brasília time. Ended: 2026-12-28, 10:12 Brasília time (first round 09:51–09:56, second round
from 10:00). Status: **done
on branch `claudiofp/old-journals`; not pushed.** Estimated effort: S (hours); the time recorded
is calendar time. Written by Claude Code (an AI assistant), as a subagent of the maintainer's
session.

## Goal

Item B13 of the audit of journal 0377: journals 0020, 0248, 0250, 0259 and 0273 still said
"in progress" although their work had ended. Check every journal of `docs/history/` whose status
says in progress (or not finished), find in later journals, ADRs, the changelog, `git log` and
the GitHub merges whether its work finished, was superseded or was abandoned, and add a dated
note where the status went stale. The original text is kept, as `AGENTS.md` asks for a
correction of a record.

## Method

- The first eight lines of every journal were searched for "in progress", "em andamento",
  "ongoing", "not finished" and "pending"; each hit was read in full where its status is set.
- For each journal: `git log --oneline -- docs/history/<file>`, the later journals, ADRs and
  `CHANGELOG.md` that cite its number, the merge commits of its branch, and, for 0129, the
  checks of the pull requests named in the table (`gh pr view`).
- Every commit cited in a note was checked to be an ancestor of `origin/main`
  (`git merge-base --is-ancestor`).
- A note was added right after the status paragraph: `*Note, 2026-12-28:*` with what closed the
  work, the commit and the journal. Nothing else in those journals changed.

## Decisions

The maintainer decided on 2026-12-28 that journal 0147 closes as superseded, not completed, and
that the thirteen journals whose status says "pending" (CI, publication or a VM run) get the same
check and the same kind of dated note (second round below).

## Journals checked: first round, "in progress"

| Journal | Status found | Evidence | Decision |
| --- | --- | --- | --- |
| 0016 KASAN/lockdep harness | in progress, "closed when the first workflow run completes" | its own note of 2026-10-10: run 38074631812 passed on `main` | note added: closed |
| 0020 Phase 3b | in progress | last section (run 38079499011); merge `d8d69ca4` (2026-10-10) | note added: done; index line updated |
| 0025 M4 harness | in progress (no numbers) | merge `455f1c22` (2026-10-10, tagged in journal 0026); numbers in journal 0088 | note added: done |
| 0111 inspection of 5582e06 | in progress | its note of 2026-10-18: left incomplete, see journal 0114 | already closed as abandoned; unchanged |
| 0128 shellcheck (issue #5) | in progress | its own closing note; PR 85 merged as `c3c73e4a` (2026-10-18); issue #5 closed | note added: done |
| 0129 one list of test programs (issue #72) | in progress | PR 86 merged as `8694f344` (2026-10-18), all checks green; issue #72 closed; journal 0131 | note added: done |
| 0147 QUERY residual | investigation in progress | experiment never run; journal 0313 (PR 218, `8faeab7`) fixed a larger regression and retired the 1–3 % figure | note added: superseded, cause not found |
| 0226 v0.5.0 tag | in progress | its note: tagged, journal 0228 | already closed; unchanged |
| 0248 S18 and S2 | in progress | S2 reruns 2026-11-01, S18 done 2026-11-07; PR 186 merged as `26d18a8f` (journal 0270) | note added: done; index line updated |
| 0250 S15 | in progress | PR 181 `e59a244f`, PR 182 `a1f313b2`; S15 done in journal 0270 | note added: done; index line updated |
| 0253 batch 11 integration | "remaining nightly work is open" | PR 182 (journal 0264); S18 done (journals 0248, 0270) | note added: closed |
| 0259 partition accounting warning | in progress | fix `4f17fb45` in PR 182 `a1f313b2` (journal 0264); c01–c07 on corrected code (journal 0248) | note added: done; index line updated |
| 0272 kernel matrix | in progress | its note of 2026-11-09: done | already closed; unchanged |
| 0273 workspace CLI | in progress | PR 189 merged as `fc50fe38` (journal 0277) | note added: done; index line updated |
| 0275 port to 7.3 | in progress | its note of 2026-11-09: done | already closed; unchanged |
| 0301 signed apt repository | in progress | its note of 2026-11-17: done | already closed; unchanged |
| 0308 G6 checker | in progress (heading and body) | journal 0314, PR 225 merged as `6c8f24fe` (2026-12-01) | note added: closed (the index line already said so) |
| 0323, 0326, 0327, 0334, 0352, 0359 | in progress, then later notes | each has a dated note with its closing | already closed; unchanged |

## Journals checked: second round, "pending"

| Journal | Status found | Evidence | Decision |
| --- | --- | --- | --- |
| 0023 project review | fixes and reproductions pending | R1, R2, R4 fixed in journal 0083; R5 in journal 0117 (F12); R6 in journal 0027; R7 in journals 0213 and 0232; R3 as far as `docs/spec-m3.md` defines operational failures | note added: closed; R3 residue below |
| 0024 community readiness | CI validation pending | PR 3 merged as `8260238b` (2026-10-10), four checks green | note added: done |
| 0125 seven issues closed | CI of PR 81 pending | PR 81 merged as `a24fa3ab` (2026-10-18), eleven checks green | note added: done |
| 0146 public documentation audit | integration and publication pending | PR 107 merged as `7cc6da8a` (2026-10-20), checks green | note added: done |
| 0149 backing-file flags | publication pending | PR 107, `7cc6da8a` | note added: done |
| 0150 attribute-read errors | publication pending | PR 107, `7cc6da8a` | note added: done |
| 0176 review batch publication | exact-head CI pending | PR 126 merged as `ca52fa7e` (2026-10-21), checks green | note added: done |
| 0178 allocation-fault queries | PR 127 open, remote CI pending | PR 127 merged as `0d378360` (2026-10-22), checks green | note added: done |
| 0179 KVM over-budget race | PR 127 open, remote CI pending | the same merge, recorded in its own body | note added: done |
| 0184 issue-118 guard | publication pending; open policy question | PR 136 merged as `c2fc2df2` (2026-10-25); issue 118 closed on the evidence of journal 0210 (PR 160, `f7c83cf1`) | note added: done |
| 0203 Debian 6.12.113 in CI | fstests pending | PR 148 merged as `ace4acb2`; fstests `quick` passed in journal 0206 (PR 155, `46916971`); issue 142 closed | note added: done; index line updated |
| 0263 private cursor fixture | full suites of the final unit pending | full suites passed (`cb471786`); PR 182 merged as `a1f313b2` (journal 0264) | note added: done |
| 0283 stage-2 decisions | VM runs and negative rounds pending | the runs passed in journal 0284; PR 196 merged as `5b5b237d` (journal 0286), 19 checks green | note added: done |

PR 107's merge is recorded in no journal; the notes on 0146, 0149 and 0150 say so.

Journal 0368 (the rpm live test that waits for the package channels), which stays in progress on
purpose, is not on `main` at `0e9edc1b`, so it was not touched.

## What stays open

No journal with an "in progress" or "pending" status remains open after the two rounds.

One residue is recorded, not reopened: finding R3 of journal 0023. `caller_may_read()` in
`layer/index.c` turns an `ENOMEM` from a check into a failed call, as `docs/spec-m3.md` asks, but
any other lookup error (for example `EIO`) still omits the result instead of failing the query.
Whether that needs a change or an explicit statement in the specification is open.

## Changes

- First round: dated notes in journals 0016, 0020, 0025, 0128, 0129, 0147, 0248, 0250, 0253,
  0259, 0273 and 0308.
- Second round: dated notes in journals 0023, 0024, 0125, 0146, 0149, 0150, 0176, 0178, 0179,
  0184, 0203, 0263 and 0283.
- `docs/history/README.md`: the index lines of 0020, 0203, 0248, 0250, 0259 and 0273 no longer
  say "in progress" or "pending" alone; this journal's line.
- `CHANGELOG.md`: one line under Unreleased.

## Tests

Both rounds:

- `make lint`: exit 0 (`check-requirements: 51 requirements, 111 distinct markers`).
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `git diff --check origin/main HEAD`: no output.

Documentation only; no build, VM or kernel test applies.

## Limitations

The evidence is the repository's own records, the merge commits and GitHub's pull request and
issue states; no test was rerun. The note on 0147 records that its question was overtaken, not
answered. The second round was limited to the thirteen journals named; other wordings of an
unfinished status beyond the first eight lines of a journal were not searched.

## Next step

The maintainer reviews the branch, and decides whether the R3 residue above needs an issue.
