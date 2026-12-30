# 0396 — The comparisons page and site brought up to phases 1 to 4 of the harness and phase 1 of the memory frameworks

Started: 2026-12-30, 06:51 Brasília time. Ended: 2026-12-30, 06:55 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Status: **done on a local branch, not pushed, no pull request**.
Branch `claudiofp/comparisons-phases`, from `origin/main` at `aef9086d`. Written with Claude Code
(an AI assistant, a subagent of the maintainer's coordinating session); no person reviewed this
change or this record. Estimated effort: S (hours). Recorded: calendar time of one session, about
4 minutes (06:51 to 06:55); that is calendar time, not effort. Documentation only.

## Goal

`docs/comparisons.md` and the site's comparisons page (`site/comparisons.html`,
`site/pt/comparisons.html`) described only phase 1 of the use-driven comparison harness
(ADR-0061, roadmap E15). Phases 2 to 4 entered `main` since (journals 0388, 0389 and 0391, pull
requests 278, 279 and 287), with phase 1 itself (journal 0379, pull request 274), and phase 1 of
the memory-framework series ran (journal 0395, ADR-0064, pull request 285). Journals 0389 and
0391 left these surfaces to the coordinating session on purpose. This change brings them in
step, in English and Portuguese, from what the journals and `bench/results/*/README.md` say.

## Decisions

- **No latency from the smokes on the public pages.** Every smoke is S1, one repetition, in
  separate guest boots with CPU frequency not held; their latencies stay in the journals. The
  pages report what is categorical: the correctness gate, leaks and misses, and the revocation
  windows with their resolution. Each section says plainly that these are smokes, not
  comparisons.
- **The gate, leak and miss table comes from one run**: journal 0391's dated note, where all
  seven systems ran in one guest per series after the rebase on phases 2 and 3, so that the
  rows share a guest boot. The windows come from each phase's own smoke and say so.
- **MoobFS's losses first**, as ADR-0061 asks for the report: it is the only system that fails
  the gate in the realistic series (320 differences, 16 651 static misses) because of its
  homogeneity rule, and it misses files made heterogeneous during the load in both series.
  ADR-0063 (accepted, issue #272) is named as what addresses it, in wording that stays true when
  its first feature merges: "until a feature of it is on `main` and the series is rerun". Pull
  request 286 is named once, dated ("on 2026-12-30 ... not merged"), in `docs/comparisons.md`
  only.
- **The site's `UPDATED` date of the journey pages is left at 2026-12-25**, as journal 0379 left
  it: it is shared by every generated page, and the others did not change.
- `ROADMAP.md` is not touched (other branches change it). README rows, `docs/faq.md` question 11
  and `docs/when-not-to-use.md` §1 say no comparison with FUSE has been *measured*; that is
  still true, since the smokes are not measurements, so they are left as they are.

## Changes

1. `docs/comparisons.md`: the harness section renamed "being built; nothing measured", with a
   table of the four phases (systems, journal, pull request, smoke directory), what is not built
   yet (the common MCP server, the C client, calibration, cold-start, XFS and "behind the
   system" series, pgvector), and "What the exploratory smokes show" (method caveats, the gate
   and miss table of both series, where MoobFS loses, `fuse-user`'s misses, the windows). The
   "not compared yet" bullets on FUSE, vector stores, memory frameworks (phase 1's result) and
   permission changes updated. "Last checked" now points here.
2. `scripts/site-journey.py`: the same, shorter, in English and Portuguese (the page's
   description, the "not compared yet" list with a memory-framework bullet, the harness section
   with its smokes); `site/comparisons.html` and `site/pt/comparisons.html` regenerated (no other
   generated page changed).
3. `site/index.html`: the comparisons card says "the comparison harness being built and its
   exploratory smokes" instead of "the coming harness".
4. `docs/retired-claims.txt`: eleven retired wordings (the "coming"/"planned" headings, phase 1
   as the only phase, "(Qdrant, pgvector): not measured" in both languages, the card and page
   descriptions).
5. `CHANGELOG.md`, this journal and its index line.

## Tests run

All on this Mac, 2026-12-30; nothing installed.

- `python3 scripts/site-journey.py .`: `ok`; `git status` showed only the two comparisons pages
  among the generated files. The generator has no `--check` mode.
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `python3 scripts/site-faq.py --check`: `site/faq.html matches docs/faq.md` (the FAQ was not
  changed).
- `make lint`: passed (exit 0).
- `git diff --check origin/main HEAD`: clean.

## Limitations

- The numbers were copied from the journals and result READMEs by an AI assistant and checked
  against them by the same session; no person compared them.
- The site page was not looked at in a browser.

## Next step

Review by the maintainer; when ADR-0063's first feature merges and the realistic series is
rerun, update the "Where MoobFS loses" paragraph and the site at once (and the dated mention of
pull request 286).

## Note (2026-12-30, coordinating session)

The same branch also corrects one stale row of `ROADMAP.md`'s table of intentions: Debian's
6.12.122 kernel was still "prepared on a branch, not merged", although pull request 257 (journal
0369) made it a supported kernel; the row now says so, and its old wording is a retired claim.
