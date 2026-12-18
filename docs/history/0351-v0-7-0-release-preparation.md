# 0351 — v0.7.0-experimental: the release commit, the tag and the advisories

Started: 2026-12-18, 08:11 Brasília time. Ended: 2026-12-18, 08:18 Brasília time (read from `date`). Status: **done: the tag
`v0.7.0-experimental` exists, its release is published and verified, and the two advisories are
published (section "The tag and the release", added 2026-12-18, 11:30).** Written by Claude Code (an AI assistant, a subagent of the session) for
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

## The tag and the release (2026-12-18, added after the tag)

With the maintainer's agreement for each publishing step (times Brasília):

- The version: the maintainer chose `0.7.0` at about 08:20 (the open point above); the release
  commit and every surface were changed from `0.6.3` before the push, and the draft advisories'
  patched version with them (journal 0334, note of 2026-12-18).
- Pull request #235 (`claudiofp/b55-stage3`), opened at 08:10 on `6b64dc93`. Its CI found two
  defects that the local runs had missed, each fixed on the branch with a recorded check:
  a cursor accepted with text after its padding on Python before 3.13 (journal 0341, addendum),
  and `RWF_NOAPPEND` missing from the CI's Ubuntu 24.04 uapi headers (journal 0345, addendum).
  All 26 checks passed on `57ff3fb1` at 11:01, the four KASAN/lockdep jobs (6.12.116, 7.0.14,
  7.3.3, 7.3.4) with `MOOBFS_KASAN_PASS`, `KMEMLEAK_PASS` and `MOOBFS_PYLIB_PASS`; the slowest
  took 2 h 09 of its 150-minute limit. Merged with a merge commit at 11:19 as `3c30c66d`
  (parents `3f6fb872` and `57ff3fb1`), the merge call pinned to the checked head.
- The annotated tag `v0.7.0-experimental` on `3c30c66d`, pushed at 11:20.
- The release workflow, run `50314129976`: `Source archive, signature and pre-release`, the SLSA
  generator (`upload-assets` skipped, as configured) and `Attach the provenance and publish`
  succeeded; the pre-release was published at 11:21 with
  `llmoobfs-v0.7.0-experimental.tar.gz`, its `.sha256`, its `.sigstore.json` and
  `llmoobfs-v0.7.0-experimental.intoto.jsonl`:
  <https://github.com/studiomoob/llmoobfs/releases/tag/v0.7.0-experimental>.
- Verification (checklist step 11), the assets downloaded from the release, the tools in a
  disposable `python:3.12-slim` container (nothing installed on the maintainer's machine):
  `shasum -a 256 -c`: `OK`; `python -m sigstore verify github ... --repository
  studiomoob/llmoobfs --ref refs/tags/v0.7.0-experimental`, sigstore 4.6.0: `OK`;
  `slsa-verifier verify-artifact ... --source-uri github.com/studiomoob/llmoobfs --source-tag
  v0.7.0-experimental`, slsa-verifier 2.7.1: `PASSED: SLSA verification passed`; the archive's
  `layer/main.c` has `MODULE_VERSION("0.7.0")`. The slsa-verifier binary was downloaded from its
  release (sha256 `946dbec7...0339`) without checking it against that release's own provenance.
- Advisories: [GHSA-vv68-5wvq-3c3q](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-vv68-5wvq-3c3q)
  (A, removal of file capabilities after an owner change behind the layer) and
  [GHSA-hprj-f5m6-vr5j](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-hprj-f5m6-vr5j)
  (B, truncation under write denial and three append-only bypasses), both severity low, no CVE
  requested, patched version `0.7.0-experimental`, their references naming the fix commits as
  merged (`517ab394`; `80bfb705`, `e9a2d8a5`, `575fba81`), the release, the pull request and
  journals 0330, 0332 and 0334; published at 11:23.

- Release notes: the release's text was replaced at about 11:40 by the notes of this tag
  (security fixes with the three advisories it fixes, other fixes, what is new, the packages'
  state); the assets did not change (immutable releases keep the text editable).

Not done yet: the packages of
the signed apt repository for this tag (a separate decision, checklist step 14), issue #195's pin
(step 12, the maintainer edits the issue), and the Zenodo check (step 14).

## Next step (after the tag)

The packages of the signed apt repository for this tag (the maintainer agreed on 2026-12-18);
then issue #195's pin and the Zenodo check.
