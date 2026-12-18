# 0351 — v0.7.0-experimental: the release commit prepared

Started: 2026-12-18, 08:11 Brasília time. Ended: 2026-12-18, 08:18 Brasília time (read from `date`). Status: **in
progress: tag not cut.** Written by Claude Code (an AI assistant, a subagent of the session) for
the maintainer. Effort recorded: calendar time, about 7 minutes. Estimated effort: S.

## Goal

Steps 3 to 8 of `docs/tag-checklist.md` for `v0.7.0-experimental` (first prepared as `v0.6.3-experimental`; see Decisions), dated 2026-12-18, on the batch
branch `claudiofp/private-integrated` (public pull request #235, branch `claudiofp/b55-stage3`):
module version, changelog section, surfaces naming the latest tag, retired wording, access table
and local checks. Nothing was pushed and no tag was made; steps 9 to 14 wait for the batch's
merge with the maintainer's approval.

## Decisions

- The version `0.6.3` and the tag name were set by the maintainer on 2026-12-13 (journal 0334,
  "Disclosure decisions"): the fixes of journal 0334 ship in a tag so that the published packages
  can carry them; only `main` stays supported and this tag is a recorded exception, as
  `v0.6.1-experimental` was. ADR-0054 (roadmap E14) is accepted and not implemented; it is the
  first kernel feature after this tag.
- The maintainer's instruction for this step gave the reason as a patch under journal 0284's rule:
  in batch b55 the changes to `layer/` are fixes (journal 0334, the getattr size of journal 0331,
  the index's scheduling point and long names of journal 0335) and the port to Linux 7.4 (journal
  0338). **Open point for the maintainer before the tag:** the tag also carries everything merged
  since `v0.6.2-experimental` (batches b51 to b54), and among it `MOOB_IOC_QUERY3` and its
  structures in `include/moobfs_ioctl.h` (ADR-0047, journal 0318), a backwards-compatible addition
  of functionality. Journal 0284 applies Semantic Versioning, which marks such an addition with a
  minor version (`0.7.0`), and journal 0300 took a patch for `0.6.1` because "nothing adds
  functionality". This step first kept `0.6.3`, as decided, and raised the point.
- **Decision (maintainer, 2026-12-18, about 09:00):** the version is `0.7.0`, by journal 0284's
  rule, and the tag `v0.7.0-experimental`. Every file of this commit, the advisories' patched
  version, ADR-0054, ROADMAP E14 and the security roadmap name it; journals 0334 and 0347 keep
  `v0.6.3-experimental` as what was decided then. Because of this point, the new surface sentences say "a
  release of stage 2" and not "a patch release".
- It is a release of stage 2, not the stage-3 tag: `SECURITY.md` keeps "only `main` is
  supported".
- Packages are a separate decision: `docs/apt-repository.md`, `site/apt/`, package versions and
  the sentences that say the published packages are built from `v0.6.2-experimental` are not
  changed. `docs/distribution-strategy.md` and `docs/help-wanted.md` name `v0.6.2-experimental`
  only for the packages and `v0.6.1-experimental` only for issue #195's pin (checklist step 12,
  after the tag); they are not changed. `ROADMAP.md` and `docs/matrix-and-limits.md` name no
  latest tag.
- As for `v0.6.1-experimental` (journal 0300), the surfaces state the tag as the tag of
  2026-12-18, the date it is expected to be cut, because the tagged files cannot change later.

## Changes

- `layer/main.c`: `MODULE_VERSION("0.7.0")`, the only change in `layer/`.
- `CHANGELOG.md`: section `v0.7.0-experimental — 2026-12-18` with a summary above the former
  "Unreleased" entries; an empty "Unreleased" stays on top.
- `README.md`, `README.pt-BR.md`: the status box names `v0.7.0-experimental` (2026-12-18), its
  advisories fixed (GHSA-59qj-q6gj-8p72, GHSA-vv68-5wvq-3c3q, GHSA-hprj-f5m6-vr5j) and that
  `v0.6.2-experimental` and earlier tags have them; the limitations name the tag with every fix up
  to 2026-12-18. The packages sentence still names `v0.6.2-experimental`.
- `CONTRIBUTING.md`, `CITATION.cff` (version and `date-released`).
- `SECURITY.md`: the `v0.7.0-experimental` row rewritten for a cut tag, in the form of the other
  rows; the `v0.6.2-experimental` row says GHSA-59qj-q6gj-8p72 is fixed on `main` and in the new
  tag; the update of 2026-11-19 adds that the new tag has those fixes. The older rows' defect
  sentences stay.
- `docs/status.md`, `docs/status.pt-BR.md`: the latest tag; `v0.6.2-experimental` joins the earlier
  tags; the updates of 2026-12-12 and 2026-12-15, which said their changes were not in a tag, point
  to the new tag; a dated update of 2026-12-18 lists what the tag carries.
- `docs/faq.md` and `site/faq.html` (by `python3 scripts/site-faq.py`).
- `docs/compatibility.md` §5: an entry for the new tag, with the UAPI addition stated.
- `site/index.html`, `site/guide.html`, `site/plan.html`; the `site/pt/` pages name no latest tag.
- `scripts/site-journey.py`: a milestone of 2026-12-18 in both languages, then
  `python3 scripts/site-journey.py .` (`site/journey.html`, `site/pt/journey.html`).
- `docs/retired-claims.txt`: the old "latest tag" sentences and the "not in a tag" sentences.
- `docs/security-operations.md` §1: the dated note below.
- `docs/history/README.md`: this journal in the index.

## The access table, read before the tag

Read at 08:15 with read-only `gh api` GET calls of `docs/security-operations.md` §1
(collaborators, Actions secrets, deploy keys, the protection of `main`, the rulesets, immutable
releases, environments, security and analysis, private vulnerability reporting, automated
security fixes): unchanged. Three admins by inheritance and no direct or outside collaborator; no
Actions secret; no deploy key; the classic protection of `main` with the same three required
checks, no force push or deletion, administrators not enforced; the ruleset `main` active with no
bypass actor (deletion, non-fast-forward, pull request, required checks, code scanning);
immutable releases on; web commit sign-off required; the `github-pages` environment only; private
vulnerability reporting, secret scanning, push protection, Dependabot alerts and security updates
enabled.

## Evidence

Local checks of step 8 on the Mac, before the commit, all passed: `sh
scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`), `python3 scripts/check-site.py .` (14
pages), `sh scripts/check-matrix-page.sh` (`MATRIX_PAGE_OK`), `sh scripts/check-pins.sh`
(`PINS_OK`, the kernel.org signatures agreeing with the pinned SHA-256 of 6.12.116, 7.0.14, 7.3.3
and 7.3.4), `python3 scripts/site-faq.py --check`, `make lint` (rc 0; 51 requirements, every
marker printed under `vm/` or `tests/`) and `git diff --check`.

Not run here: the pre-push checks of the test host, the full `make vm-test` and KASAN suite on
the batch commit (journal 0345 records those on the integrated tree), and steps 9 to 14.

## Next step

The maintainer settles the version number (open point above), signs the batch (`sign-batch.sh`),
and the batch's pull request is merged with the required checks; then the tag, the release and
its verification (checklist steps 9 to 14), the advisories updated to name the tag, and the
packages as a separate decision.
