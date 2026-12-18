# 0353 — Stale journal statuses closed with dated notes; the 72-hour campaign does not cover `main`'s `layer/`; the agreed order to stage 3

Started: 2026-12-18, 15:40 Brasília time. Ended: 15:48 Brasília time (both read from `date`).
Status: **done** on branch `claudiofp/b56-tidy`, documentation only, not pushed. Written by Claude
Code (an AI assistant, a subagent of the maintainer's session). Effort recorded: calendar time,
which here equals the effort. Estimated effort: S.

## Goal

A tidy batch after pull requests #234 to #237: (1) the journals of 0300 to 0352 whose status line
no longer holds get a dated note saying where their work ended; (2) the scope of the 72-hour
syzkaller campaign (journal 0327, ADR-0051) against today's `layer/` is recorded, with the
maintainer's decision of 2026-12-18; (3) `ROADMAP.md` states the state of E1 to E14 and the agreed
order. No code, no `layer/`, no UAPI.

## Journal statuses

Method: for each journal of 0300 to 0352, the pull request that brought it to `main` was found
from the first-parent merges (`git log --merges --first-parent origin/main`, then the journals
each merge added); its later sections and the journals that follow it were read for where the
work ended. A note "*Note, 2026-12-18:* merged in PR #N (`sha`) ..." was added before the first
section, giving the status the line read before and the status now; the old text is kept, as
`AGENTS.md` asks.

| Journal | Status line read | Now | Merged in |
| --- | --- | --- | --- |
| 0308 | in progress | closed; G6 passed in journal 0314 (index title updated) | #225 `6c8f24fe` |
| 0321 | done on the branch; pull request awaits the maintainer | done and merged | #230 `982bea01` |
| 0326 | in progress | done; the second research round became ADR-0050 and E1 to E8 | #235 `3c30c66d` |
| 0327 | in progress | campaign ended 2026-12-17; does not count for `main` (below) | #235 |
| 0329 | done on branch, not merged | merged; E2 open (one batch of three) | #235 |
| 0330 | written, not yet run in a VM | done; left: the isolating creation round, the ACL and file-flag metadata rounds, x86-64 negative rounds | #235 |
| 0331 | implemented, not yet run in a VM | done; the step passed with the fix in the batch's full runs | #235 |
| 0332 | nothing run | candidates reproduced and fixed (0334, 0335); E5's count and cost record open | #235 |
| 0334 | in progress; private, not pushed | done; advisories published with v0.7.0 | #235 |
| 0335 | private, not pushed | done and published | #235 |
| 0338 | done locally, not pushed | done and merged; 7.4 still not supported | #235 |
| 0339 | done locally, not pushed | done and merged; CI KASAN legs passed | #235 |
| 0340 | step 1 done; decision proposed | unchanged; order followed by step 2 | #235 |
| 0341 | (none) | step 2 done; also x86-64 KASAN; step 3 open | #235 |
| 0342 | done locally; not pushed, not reviewed | merged; the maintainer's decisions are in it | #235 |
| 0343 | plan and harness ready; nothing measured | unchanged; outside review and the run left | #235 |
| 0344 | path A done; path B not run | unchanged; path B left | #235 |
| 0345 | (none) | done; "Next" closed by its addenda | #235 |
| 0348 | done on branch, not pushed | done and merged | #235 |

Left without a note, since their status line still holds or a dated note already closes it: 0300
to 0307, 0309 to 0320, 0322 to 0325, 0328, 0333, 0336, 0337, 0346, 0347, 0349 to 0351. Journal
0352 is left to the coordinator, who closes it after `make apt-live-test`.

`docs/testing.md` stated the steps `stackcve` and `multimode` as not run under KASAN and their
fixed rounds as pending, and `STACKCVE_CAPRM_PASS` as a predicted failure: corrected from journals
0334, 0345 and 0351 (the four CI KASAN legs of PR #235). ROADMAP's E11 row said "x86_64 and 6.12
not run": corrected from journal 0345. The old wordings are in `docs/retired-claims.txt`.

## The campaign and `layer/` on `main`

`git diff --stat 99dc380b origin/main -- layer/ include/` (main at `4c6ba877`): `layer/main.c`
28 lines, `layer/moobl_compat.h` 60 lines, `include/` none. `99dc380b` is not an ancestor of
`main` (the batch's messages were rewritten for the sign-off, journal 0345), so
`git log 99dc380b..origin/main -- layer/` also lists the private fixes; their content is already
in the snapshot, since the diff does not show them. The diff is two commits:

- `122b0255` (journal 0338, E9), merged into the batch by `1306985b`: `moobl_idmap`, a macro in
  `layer/moobl_compat.h`, is `const struct mnt_idmap` from 7.4 on and `struct mnt_idmap` before;
  the prototypes in `layer/main.c` use it; the compile-time assertions use it and one is added for
  the xattr `->set`; comments and the refusal message of 6.13 to 6.19 change.
- `cc1e18b3` (journal 0351): `MODULE_VERSION("0.7.0")`.

Code generated on the fuzzed kernel: on 6.12, 7.0 and 7.3 the macro expands to the tokens the
snapshot had, and static assertions emit no code, so the functions are the same; the version
string changes `.modinfo` (and the module's `srcversion`) only. Journal 0338 measured it: every
allocated section other than debug information, notes, `.modinfo`, symbols and BTF, built before
and after for 6.12.116, 7.0.14 and 7.3.4, 0 differ. That comparison used s390 `defconfig` builds,
not the x86-64 syzkaller configuration of the campaign; nothing was rebuilt here.

ADR-0051 item 1 says a change to `layer/` restarts the campaign, with no exception for a change
that leaves the code the same, so the campaign does not cover `main`'s `layer/` as written. The
maintainer decided on 2026-12-18: no campaign now; the stage-3 tag waits for one new 72-hour
campaign after E14 (ADR-0054), which changes `layer/` anyway. Recorded as dated notes in journal
0327 ("Result") and ADR-0051 ("Consequences"); `README.md`, `README.pt-BR.md`, `docs/status.md`
and `docs/status.pt-BR.md`, which state the campaign as done, now say it does not count for a tag
of `main`. No surface said the campaign meets stage 3 for `main` in words that are now false, so
no wording was retired for this part. The site's pages state no stage-3 order; not regenerated.

**The replay.** ADR-0051 item 1 asks for the fuzzing "followed by the replay of its corpus"; it
states no completeness, and its two conditions (no open report; coverage growing by less than 1 %
over the last 24 hours, read from `manager.log`) do not come from the replay. ADR-0032's 85 % of
call sites, measured on the replay, is S3's threshold, already met (journal 0239). The replay of
2026-12-17 stopped at its deadline at 952 of 1,211 programs (77.9 % of call sites). Whether a
replay stopped by its deadline satisfies item 1 is not decided here; it is recorded as open for
the next campaign.

## Roadmap

`ROADMAP.md`: each row E1 to E14 states its state (done, in progress, open, with the journal and
PR 235); the "Agreed sequence" section gets an update of 2026-12-18 with the maintainer's order:
(1) E14, the next kernel feature, in progress (journal 0354); (2) one new 72-hour campaign on
`layer/` with E14; (3) the stage-3 tag; in parallel, with no `layer/` change, E10's measurement
against FUSE and the pin of issue #195's route to `v0.7.0-experimental` (the maintainer edits the
issue).

## Checks

On the maintainer's machine (macOS), after the edits: `make lint` (rc 0; `check-requirements: 51
requirements, 111 distinct markers claimed`), `sh scripts/check-retired-claims.sh`
(`RETIRED_CLAIMS_OK`), `python3 scripts/check-site.py .` (14 pages valid),
`python3 scripts/site-faq.py --check` (`site/faq.html matches docs/faq.md`),
`sh scripts/check-matrix-page.sh` (`MATRIX_PAGE_OK`) and `git diff --check`: all pass. No site
page is generated from the edited documents; nothing was regenerated. Nothing ran in a VM.

## Limitations

- The statuses were judged from the journals and the merge commits, not from the host's logs; the
  KASAN runs of `stackcve` and `multimode` are inferred from those steps being part of the complete
  run whose `MOOBFS_KASAN_PASS` the journals record, not from their markers in a log.
- The "same code" finding rests on journal 0338's s390 comparison and on reading the macro; no
  x86-64 build with the syzkaller configuration was compared.

## Next steps

- The coordinator closes journal 0352 after `make apt-live-test`.
- Left open by the journals above: E2's two further batches; E3's isolating creation round and
  the ACL and file-flag rounds; E5's record of findings and cost, and `docs/review-findings.md`
  B9, which lists V2 and V3 only (V1 and the private candidate were fixed in journal 0334); step
  `stackcverm` still runs only when named, though it now passes; E10's run; E11 step 3; E13 path B.
- The maintainer decides, before the next campaign, whether its replay must be complete.
