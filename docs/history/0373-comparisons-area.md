# 0373 — A comparisons area: `docs/comparisons.md` and the site's comparisons page

Started: 2026-12-25, 12:10 Brasília time. Ended: 2026-12-25, 12:17 Brasília time (read from
`date`; calendar time, not labor time). Status: **done on a local branch**
(`claudiofp/comparisons-area`, from `origin/main` at `ca430f88`), not pushed, no pull request.
Written by Claude Code (an AI assistant, a subagent of the coordinating session) for the
maintainer. Estimated effort: S (hours).

## Goal

On 2026-12-25 the maintainer asked for a place in the repository and on the site where the
comparisons of MoobFS with alternatives live: the ones already measured and, from now on, the
results of the use-driven comparison harness (ADR-0061, proposed, roadmap E15, journal 0372, on
a branch not yet merged). Until now the measured comparisons were spread over the README's
"What was measured", the agent-trials page and the journals.

## Decisions

1. **One English document, two site pages.** `docs/comparisons.md` in English, as the other
   result pages of `docs/` (`agent-trials-results.md` has no Portuguese copy); the Portuguese
   reader has `site/pt/comparisons.html`. Only the README and the status page keep `*.pt-BR.md`
   mirrors.
2. **Generated, not hand-written.** The pages are produced by `scripts/site-journey.py`, like the
   agent-trials page, and linked from the journey pages' secondary navigation. *Updated the same
   day by the maintainer's decision (below):* also in the top navigation and on the home page.
3. **Only recorded numbers, each with its journal.** M4 (journal 0317, with the fallback
   correction of 0319), the `udx` baseline (0092, 0094, the decision of 0095), the agent trials
   (0344), the G6 client (0314), the layer's cost against the bare lower (0317, 0321, by
   reference to the README), and the earlier comparisons kept as history (0029, 0047, 0048,
   0088). The journals were searched for "baseline", "compared", "SQLite", "FUSE" and "GUFI";
   no other measured comparison with an alternative was found.
4. **What is not compared is stated as such**: FUSE (E10's plan fixed, nothing measured),
   vector stores and databases with row-level permissions, desktop and file indexers, and
   permission changes under load.
5. **The harness section is marked as a proposal.** ADR-0061 is not on `main`, so it is named by
   number with "(proposed; pull request pending)" and not linked, which keeps the link check
   green; the section says that the ADR's pull request completes it (adds the link to the ADR
   and to roadmap E15). Alternative not taken: leaving the harness out until the ADR merges,
   which would have left the page silent on the next comparisons the maintainer asked for.
6. **The new page is a current-state document**: `docs/comparisons.md` joins the files that
   `scripts/check-retired-claims.sh` reads, and `docs/public-surfaces.md` lists it with its site
   pages.

## The maintainer's decisions of 2026-12-25

Taken after the first commit of this branch, on the audit of the public surfaces made alongside
it (kept outside the repository):

1. **The comparisons page goes into the site's top navigation**, in English and Portuguese, on
   every page that carries it (the generated pages through `scripts/site-journey.py`; `index.html`,
   `guide.html`, `plan.html` and the header of `faq.html`, which `scripts/site-faq.py` does not
   generate, by hand), **and gets a card on the home page** (`site/index.html`, among the
   documentation links). The site has no Portuguese home page, so there is no Portuguese card.
2. **The audit's corrections are applied later**, in one batch after the post-tag queue (the
   `prep/*` branches and pull requests 253 and 256) is merged, not on this branch.
3. **The bodies of the pinned issues and of the welcome discussion** are drafted outside the
   repository and pasted by the maintainer; nothing is edited on GitHub by an agent.

## Changes

- `docs/comparisons.md` (new).
- `scripts/site-journey.py`: the `COMPARE` page in both languages, its titles, its link in the
  journey pages' navigation; `site/comparisons.html`, `site/pt/comparisons.html` generated, and
  the ten other generated pages regenerated (only their navigation line changed).
- `site/sitemap.xml`: the two pages.
- Second commit (decision 1 above): the link in the top navigation of every page and a card on
  `site/index.html`.
- `README.md`, `README.pt-BR.md`: one line in "Compared with plain files, SQLite and memory
  frameworks" / "Comparado com arquivos comuns, SQLite e frameworks de memória".
- `docs/README.md` (index), `docs/public-surfaces.md` (inventory), `scripts/check-retired-claims.sh`
  (the new file), `docs/references.md` §109 (pgvector and PostgreSQL row security, named for the
  first time; §105 to §108 are taken by branches not yet merged), `CHANGELOG.md`.

## Evidence

Run in the worktree on macOS, after the changes:

- `make lint`: exit 0.
- `python3 scripts/check-site.py .`: "Site links valid: 16 HTML pages".
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`, with the new file included.
- `python3 scripts/site-faq.py --check`: `site/faq.html matches docs/faq.md`.
- `git diff --check`: nothing.
- Every relative link of `docs/comparisons.md` resolved, checked by a short script, except
  this journal's before it was written.

## Limitations

- No measurement was made; the page only collects. Its numbers are as good as their journals.
- The README's "What was measured" keeps its own copy of the M4 table; the two must change
  together (the inventory row says so).
- Four branches and two pull requests that touch the READMEs, the site and the journal index
  were open at the time; this branch must be rebased after them.

## Next step

The maintainer reviews the branch; then the pull request, rebased on `main`. ADR-0061's pull
request adds the link to the ADR and to E15 in the harness section of both the document and the
site page. Each later comparison (E10, the E15 campaign) updates this page in the same unit of
work.
