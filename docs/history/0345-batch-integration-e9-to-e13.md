# 0345 — Batch integration of E9, fadvise, E11, property, E10, E13

Started: 2026-12-15, 08:02 Brasília time. Ended: 08:10 (both read from `date`). Estimate: S.
Calendar time, which here is about the effort. Done by a Claude Code subagent (an AI assistant)
for the maintainer; no person reviewed it yet.

## Goal

Bring the parallel work branches into the private integration branch
`claudiofp/private-integrated` (at `90184bb2`, which holds unpublished security fixes, journal
0334), locally, so the batch is ready for its final full test run once the 72-hour syzkaller
campaign (ADR-0051, journal 0327) ends on 2026-12-17 11:21. Nothing was pushed; no pull request
was opened.

## Merges

One merge commit each (`git merge --no-ff`), in this order; no source branch was changed and no
existing commit rewritten:

| Branch | Journal | References | Merge |
| --- | --- | --- | --- |
| `claudiofp/e9-linux74` (from `main`) | 0338 | §85 | `d8477f45` |
| `claudiofp/fadvise-retry` (from `main`) | 0339 | §86 | `e1f4ec7d` |
| `claudiofp/e11-library` (from `main`) | 0341 | §87 | `61f0cd4e` |
| `claudiofp/property-statement` (from `5e801cc2` of this branch) | 0342 | §88 | `d6121bd1` |
| `claudiofp/e10-plan` (from `5e801cc2` of this branch) | 0343 | §89 | `0808b649` |
| `claudiofp/agent-trials` (from `main`) | 0344 | §90 | `f34ae479` |

Conflicts and how they were resolved:

- `CHANGELOG.md` (every merge): each branch added lines at the top of "Unreleased"; both sides
  kept, the incoming lines first.
- `docs/history/README.md` (every merge): both sides kept, then the entries from 0326 on sorted by
  number (the first merge put 0338 after 0340; the sort was folded into that merge commit before
  the next merge, a local commit nobody else had).
- `docs/references.md` (every merge): each branch appended its section after the last one it
  knew; both kept, in section order.
- `docs/faq.md` §6 (agent-trials against property): one paragraph with both additions, the
  agent sandbox's Landlock finding (journal 0344) and the pointer to `docs/security-property.md`
  (journal 0342); the source list names both.
- `docs/status.pt-BR.md` (agent-trials against this branch): this branch's sentence on the
  72-hour campaign kept (the incoming one still spoke of four weekly rounds, retired by ADR-0051),
  then the incoming 2026-12-15 update paragraph. `docs/status.md` merged without a conflict and
  reads the same.
- `scripts/site-journey.py`: both milestones kept (2026-12-12 campaign criterion, 2026-12-14
  agent trials). The generated pages (`site/journey.html`, `site/status.html` and their `pt/`
  twins) were regenerated with `python3 scripts/site-journey.py .`, and `site/faq.html` with
  `python3 scripts/site-faq.py`, not merged by hand.
- Merged without conflicts and read afterwards: `ROADMAP.md` (E10's validation cell and the new
  E12 row), `README.md` and `README.pt-BR.md` (the property section and E11's lines),
  `python/src/moobfs/__init__.py`, `site/sitemap.xml`.

## After the merges

- `6cf30950`: `python/tests/forms_equal.py` gets a reduced mode for sanitizer runs, a unit check
  of its coverage and the `vm/suite.sh` switch (journal 0341, addendum of 2026-12-15).
- `2943035b`: `ROADMAP.md` E11 marks step 1 (journal 0340) and step 2 (journal 0341) done and step
  3 (measure the library's IN against an in-kernel IN on one term) next; new row E13, agent-tool
  trials (M, no layer/: path A done, journal 0344; path B, a real agent-host session, needs the
  maintainer; the sandboxes' filters on x86_64 not run). `docs/agent-trials-results.md` says
  "roadmap item E13" instead of "proposed as". Journal 0344 keeps its own words ("proposed as
  roadmap item E13, `ROADMAP.md` not edited here"); this journal is where it was added.
- A trailing blank line at the end of journal 0343 (from its branch) removed, so
  `git diff --check` is clean.

## Numbering

- Journals 0326 to 0345: one file each, indexed in order; 0338 to 0345 are this batch's.
- ADRs: unique, the last is ADR-0052; this batch adds none.
- `docs/references.md`: sections unique and in order, §85 to §90 as each branch assigned them, so
  no renumbering and no in-text "§N" change was needed; the journals cite them as merged (0338
  §85, 0339 §86, 0341 §87, 0342 §88, 0343 §89; journal 0344 cites no number, and §90 names it). One gap found, older than this
  batch: there is no §75 (the section list goes §74, §76 since `76345845`, journal 0329's commit,
  on this branch; `main` ends before it). Nothing cites a §75. Left as it is, since renumbering
  §76 to §90 would change citations in 15 files; recorded here.

## Checks run (2026-12-15, locally on macOS; nothing in a VM)

- `make lint`: passes (shellcheck, SPDX, the step-filter check, `check-requirements: 51
  requirements, 111 distinct markers claimed`).
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `python3 scripts/site-faq.py --check`: `site/faq.html matches docs/faq.md`.
- `python3 scripts/check-site.py`: `Site links valid: 14 HTML pages; ...`.
- `python3 scripts/site-journey.py .` after the last commit: no change to `site/`.
- `sh scripts/check-matrix-page.sh`: `MATRIX_PAGE_OK`.
- `cd python && python3 -m unittest discover -s tests`: 68 tests, OK, 27 skipped (Linux-only).
- `git diff --check 90184bb2`: clean.
- Relative links in the 26 Markdown files changed since `90184bb2`: 1,251 links, none broken.
- `make checkpatch` (checkpatch.pl of v6.12.116 over `layer/` and `kernel/`): exit 0. The
  `layer/` changes are E9's; nothing in `layer/` was edited here.

Not run: the full `make vm-test`, the full KASAN/lockdep suite, the reduced `forms_equal.py` in a
VM, anything on x86_64. The Mac mini is reserved for the syzkaller campaign, and this tree must
not go to the shared s390x host, since it holds the private fixes.

## Next

- After 2026-12-17 11:21, on the Mac mini: the full `make vm-test` and the full local KASAN/lockdep
  suite on this branch (the first run of `forms_equal.py`'s reduced mode, and of E9's port and the
  `PT_FADVISE` retry together with the private fixes).
- E11 on x86_64 and Linux 6.12 (journal 0341 ran only on s390x, 7.3.4).
- The independent review of `forms.py`: done; its fixes passed the mounted s390x run under KASAN and were merged as a second merge of the E11 branch (journal 0341, addenda of 2026-12-15; addendum below).
- The maintainer's signatures (`sign-batch.sh`), then the batch's pull request, whose timing
  depends on the coordinated disclosure of journal 0334.

## Addendum, 2026-12-15: second merge of the E11 branch

At 11:14 Brasília time the branch `claudiofp/e11-library` was merged again, bringing the fixes
of the independent review of `forms.py` (commits c603d71b, 4d9dfbd1, 9bd224eb, 97b4f5a2,
d532e772; journal 0341). Conflicts in `CHANGELOG.md` and journal 0341 were both additions and
were resolved by keeping both sides, the reduced-mode addendum before the review addendum. The
Python unit tests pass on the merged tree. The reduced mode of `forms_equal.py` still has not
run in a VM. Done by Claude Code (an AI assistant).
