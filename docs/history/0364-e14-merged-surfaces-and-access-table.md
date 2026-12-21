# 0364 — E14 on `main`: public surfaces brought in step, E10 after the campaign, the scoped flag in the compatibility policy; the access table re-read (S22)

Started: 2026-12-21, 14:00 Brasília time. Ended: 2026-12-21, 14:40 Brasília time (read from
`date`). Status: **done** on branch `claudiofp/stage3-surfaces`, made from
`origin/claudiofp/e14-cli` (pull request 248, which enters `main` first), documentation only,
not pushed. Written by Claude Code (an AI assistant, a subagent of the maintainer's session).
Effort recorded: calendar time, which here equals the effort. Estimated effort: S.

Numbering: `main` ends at journal 0361 and the open branches hold 0362 (`claudiofp/e14-cli`) and
0363 (`claudiofp/stage3-campaign-main`, uncommitted in its worktree when this was written), so
this journal takes 0364.

## Goal

Roadmap item E14 entered `main` in three pull requests: the kernel part in PR 245 (merge
`07170030`, 2026-12-20 at 14:37), the Python library and MCP server in PR 246 (`00633fd9`,
2026-12-21 at 08:51) and, with the file-manager integrations of journal 0357, PR 247
(`dbf61eb1`, 2026-12-21 at 12:35); the C tool's `moobfs query --scoped` is PR 248, open with its
CI green except the long jobs when this was written, to be merged before this branch. Several
current-state texts still called E14 local. This unit brings every surface of
`docs/public-surfaces.md` in step, records the maintainer's decision on E10's timing, and adds
the scoped flag to the compatibility policy. Part 2 re-reads the access table of
`docs/security-operations.md` §1 against GitHub (security roadmap S22, tag checklist step 7).

## Decisions

- **E10 runs after the 72-hour campaign.** The maintainer decided on 2026-12-21 that E10's
  measurement against FUSE runs after the new stage-3 campaign on `main`, not in parallel with
  it, because the benchmark host must be idle (`docs/e10-fuse-comparison-plan.md` §6). The
  ROADMAP's update of 2026-12-18, which put E10 in parallel, is kept as written; a dated update
  follows it, and the E10 row says "after the stage-3 72-hour campaign". The plan's §6 gets a
  dated note: its date "until 2026-12-17" was the first campaign's (journal 0327).
- **Journal statuses closed with dated notes**, as journal 0353 did: journals 0354, 0357, 0361
  and 0362 get a note before their first section giving the status line read before and the
  status now; their bodies are unchanged. Their index lines in `docs/history/README.md` say
  "merged by PR N" as earlier index lines do (for example 0187). ADR-0054 gets a status note;
  its decision text and its earlier notes are unchanged. ADR-0058's status (proposed) is not
  this unit's to change.
- **`docs/compatibility.md` §3** states the flag as journal 0323 stated `QUERY3`: what was added
  (bit 0 of `flags`, `base.flags` in `QUERY3`; `MOOB_FLAG_QUERY_SCOPED` 0x80 in `GET_INFO`), that
  no structure, size, command or version number changed, and how an older module refuses it
  (`ENOTTY` below the domain, `EINVAL` on it), from `include/moobfs_ioctl.h` and spec §4.7.
- **Test evidence from CI, read from the job logs.** `gh api .../actions/jobs/<id>/logs` of PR
  245's checks: `SCOPEDQUERY_PASS` in the native VM jobs on Debian 6.12.111, 6.12.113, 6.12.115,
  7.3.3 and 7.3.4 and Ubuntu 7.0.0-43, and in the KASAN/lockdep jobs on 6.12.116, 7.0.14, 7.3.3
  and 7.3.4 (each log names its kernel). PR 246's KASAN jobs passed without running the suite
  (no kernel-side change, journal 0209). PR 248's step `scopedquery` includes the C tool's checks
  unconditionally (`vm/suite.sh`, `sccli`): it printed `SCOPEDQUERY_PASS` on the six native
  kernels and, with `MOOBFS_PYLIB_SCOPED_PASS`, under KASAN on 6.12.116; its 7.0.14, 7.3.3 and
  7.3.4 KASAN legs were still running. `docs/testing.md` and the README's evidence table say
  this and no more.
- **The site.** No page under `site/` stated E14 as local; the status pages do not mention it.
  The journey page gains a milestone (2026-12-20, both languages) in `scripts/site-journey.py`,
  regenerated with `python3 scripts/site-journey.py .`; the status page's answers and its date
  are unchanged.

## Changes

- `ROADMAP.md`: E14 row (done, PRs 245, 246 and 248, CI evidence, what is left); E10 row; a
  dated update after the order of 2026-12-18.
- `CHANGELOG.md`: the E14 entries say merged (PR 245, PR 246) or PR 248; the library entry no
  longer says the C tool has no scoped mode; two lines left by a merge inside the file-manager
  packages entry removed; an entry for this journal.
- `docs/decisions/0054-query-scoped-to-an-opened-directory.md`: status note.
- `docs/security-property.md`: the dated note of 2026-12-19 says on `main` since PR 245, with a
  dated correction mark. `docs/security-roadmap.md`: a note after the 2026-12-19 note.
- `docs/testing.md`: the `SCOPEDQUERY_PASS` row's run record.
- `docs/compatibility.md` §3: the scoped flag.
- `README.md`, `README.pt-BR.md`: a row in the evidence table. `docs/status.md`,
  `docs/status.pt-BR.md`: a dated update.
- `scripts/site-journey.py`, `site/journey.html`, `site/pt/journey.html`: the milestone.
- `docs/e10-fuse-comparison-plan.md` §6: dated note.
- Journals 0354, 0357, 0361, 0362: dated status notes; `docs/history/README.md`: their index
  lines and this journal.
- `docs/retired-claims.txt`: nine retired wordings (E14 local or not merged, "Left: the pull
  request", E10 "may run now, in parallel with E14", the old run records of `scopedquery`).

## Checks

- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `make lint` (shellcheck, SPDX, step filter, requirements): exit 0. `python3 scripts/check-site.py`,
  `python3 scripts/site-faq.py --check`, `sh scripts/check-matrix-page.sh` and `git diff --check`
  passed. No VM run: nothing here changes code or tests.

## Limitations

- PR 248 was open when this was written; the surfaces call the C tool's part "PR 248" and the
  ROADMAP counts E14 as done on the coordinator's statement that it merges first. Its merge
  commit is not recorded here; the coordinator adds it at integration if wanted. Its 7.x KASAN
  legs had not finished.
- The branch of journal 0363 (`claudiofp/stage3-campaign-main`) edits the same lines of
  `README.md`, `ROADMAP.md`, `docs/status*.md` and journal 0354; the two need a merge by hand.

## Next step

Merge PR 248, rebase this branch on `main`, then the stage-3 campaign of journal 0363.
