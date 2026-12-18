# 0342 — The security property of the query interface, stated with its hypotheses

Started: 2026-12-14, 16:05 Brasília time. Ended: 16:12 (by the shell's clock). Estimated effort: S (hours);
recorded: about 7 minutes of calendar time, which here equals effort. Written by Claude Code (an AI
assistant), run as a subagent of the maintainer's session. Status: **done locally** on branch
`claudiofp/property-statement`; not pushed, not reviewed by the maintainer.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status, which read "done locally; not pushed, not reviewed by the maintainer": **merged**; the
maintainer's decisions on its open questions are in "Next step" (2026-12-14). No other reader is
recorded.

## Goal

A competitive study kept outside the repository (recommendation 1 of its table) asked for a
precise statement of what the query interface guarantees, in the form seL4 uses for what is
assumed and what is shown, with the non-promises and the recorded exceptions as explicit
hypotheses, and for the headline on every surface to say no more than it.

## What was done

- `docs/security-property.md` (new): terms (domain directory, caller, answer, and
  Readable(C, f, D), the relation every answer is judged against); the property, in three parts
  (P1 the homogeneous partition, P2 per-result checks, P3 projection); hypotheses H1 to H7; six
  non-promises; an evidence table that marks each part as tested, model-checked or argued and not
  tested; and six ways the property would be shown false. It is listed in `docs/README.md`.
- Every statement in it is taken from ADR-0011, `docs/spec-query-v2.md` (§2 to §4.6, §9),
  ADR-0040, ADR-0047, journals 0312, 0318 and 0324, `formal/README.md` and `docs/testing.md`;
  nothing in the module changes.
- Surfaces: a "Security property" section in `README.md` and `README.pt-BR.md`; item 3 of "What
  MoobFS is" and the paragraph "What it is" in both READMEs; the matching sentence of
  `site/index.html`; FAQ question 6 links the document and FAQ question 21's "cannot lag behind
  the files" is narrowed to changes made through the layer (`site/faq.html` regenerated);
  `SECURITY.md` points to the document next to ADR-0011.

## Decisions

- **Claims narrowed.** "It returns only files that everyone allowed into that directory may
  read" (README item 3, `site/index.html`) and "returning only files that everyone who can enter
  the domain may read" (README, "What it is"), and their Portuguese forms, said more than the
  property: in a domain in fallback the answer is per caller, not per domain, and a change made
  behind the layer can leave a file that not everyone may read in the partition until the
  domain is built again. They now say the answer holds only files the caller may read, with a
  link to the hypotheses. The FAQ's "so it cannot lag behind the files" contradicted its own
  next sentence about writes on the lower. All five wordings are in `docs/retired-claims.txt`.
  The README's tagline ("with file permissions deciding who sees what") and the sentences that
  describe the partition rule itself (a domain indexes only files everyone who can enter it can
  read) are accurate as written and stay.
- **No ADR.** The document decides nothing; it restates accepted decisions. A change to the
  property is made in the ADR or the specification it comes from, and the document follows.
- **English only.** `docs/public-surfaces.md` gives two languages to the READMEs, the status
  pages and the journey pages; security documents (ADR-0011, `security-roadmap.md`) are in
  English. The Portuguese README carries the statement in its section.
- **Readable judged from D.** The relation excludes D's ancestors because the call checks only
  D (spec §4.2) and a caller may hold a descriptor of D passed by another process; this is
  stated as argued, not tested.

## Alternatives

- **The property in ADR-0011.** Not taken: ADR-0011 is a dated decision with findings and notes;
  a statement read on its own is easier to check and to cite.
- **A formal statement in TLA+.** Not taken here: the existing model covers the build against
  the update hooks of one domain, not queries, fallback or more than one domain
  (`formal/README.md`, "What is not modeled"). A model of the whole property is recommendation
  5 of the same study (effort L).
- **Leaving the headline as it was and listing exceptions beside it.** Not taken: AGENTS.md asks
  that no surface say more than the current state.

## Sources

ADR-0011, ADR-0019, ADR-0027, ADR-0040, ADR-0043, ADR-0047; `docs/spec-query-v2.md`;
journals 0020, 0030, 0043, 0104, 0116, 0117, 0172, 0178, 0215, 0222, 0230, 0239, 0242, 0245,
0247, 0248, 0266, 0267, 0270, 0271, 0283, 0290, 0294, 0298, 0312, 0318, 0324; `formal/README.md`;
`docs/testing.md`; seL4 (Klein et al., SOSP 2009), cited in `docs/references.md` §88.

## Checks

On this Mac: `scripts/check-retired-claims.sh`, `scripts/site-faq.py --check`, `scripts/check-site.py`, `make lint` and `git diff --check`: all pass (`RETIRED_CLAIMS_OK`; `site/faq.html matches
docs/faq.md`; site links valid; `make lint` exit 0). Nothing was run in a VM: the change is
documentation only.

## Limitations

- The statement is only as good as the reading of its sources; it was written by an AI
  assistant and has not been read by the maintainer or anyone else.
- Several parts are argued, not tested: the projection's absent value with
  `MOOB_RES_VALUES_INCOMPLETE` under a labelling LSM, `QUERY2_BATCH` as a property of its own,
  D's ancestors not checked again, and H6 for versions 2 and 3.
- The evidence table cites runs as recorded in their journals; none was repeated for this
  document.

## Next step

The maintainer reads the statement and the open questions of the session (whether H3 to H5
should stay hypotheses or become items with tests that pin the exceptions, and whether
`SECURITY.md` should call a counterexample a vulnerability in those words). Then recommendation
5 of the study: a model of the whole property.

Maintainer's decisions on the open questions (2026-12-14, same session): `SECURITY.md` keeps the
sentence that a counterexample under the hypotheses is a vulnerability; H3, H4 and H5 stay
hypotheses and become roadmap item E12, tests that pin today's answers, H3 first, after the
stage-3 campaign; the GitHub repository description and outside posts are aligned with the
statement together with the batch's pull request, not before.
