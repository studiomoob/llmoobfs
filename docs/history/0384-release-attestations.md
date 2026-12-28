# 0384 — Release provenance by GitHub artifact attestations: ADR-0062 accepted and implemented

Started: 2026-12-28, 10:12 Brasília time. Ended: 2026-12-28, 10:32 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **done locally, not pushed, not exercised by a tag**.
Branch `claudiofp/release-attestations`, from `origin/main` at `0e9edc1b`. Written by Claude Code
(an AI assistant, a subagent of the maintainer's coordinating session); no human reviewed it yet.
Estimated effort (ADR-0062): S for the change of `release.yml` and the documents. Recorded:
calendar time of about 20 minutes in one session, which is also the labor time of the agent; the
fork rehearsal (ADR-0062's test plan) is not part of it.

## Goal and decision

**Decision of the maintainer, 2026-12-28:** accept
[ADR-0062](../decisions/0062-release-provenance-after-slsa-generator.md), option A, and prepare the
change on a branch: replace the archived `slsa-framework/slsa-github-generator` of
`.github/workflows/release.yml` by GitHub artifact attestations, pinned by full commit SHA, keep
the Sigstore bundle of the archive, and keep the verification of `v0.8.0-experimental` and
earlier valid.

The details the ADR left open, decided conservatively (also in the ADR's new "Decision" section):

- `actions/attest` v4.2.2 at `1e69f48acb82d1966a394da916b4c1698aa569d6` (tag commit read with
  `gh api repos/actions/attest/commits/v4.2.2`; immutable release) rather than its wrapper
  `actions/attest-build-provenance`, whose README at v4.2.2 says new implementations should use
  `actions/attest` and which pins `actions/attest` v4.2.1 inside itself.
- Job permissions `contents: write`, `id-token: write`, `attestations: write`; no
  `artifact-metadata: write`, which the README ties to storage records that need
  `push-to-registry`.
- Level 2 (attestation in the build workflow), not the reusable-workflow variant; it stays a
  possible later change.
- The publish job verifies the draft's assets (`sha256sum -c`, offline `gh attestation verify`
  with signer workflow, source ref and `--deny-self-hosted-runners`) before publishing, because a
  published release is immutable. This is the one addition beyond the ADR's text.
- `scripts/check-pins.sh` had no exception in code; the documents said it checked action pins, but
  it did not. It now refuses any `uses:` that is not a full commit SHA with a version comment and
  requires `actions/attest` pinned by SHA in `release.yml`.
- No verification script existed; `scripts/verify-release.sh` is new.

## Changes

1. `.github/workflows/release.yml`: the `provenance` job (generator, `actions: read`), the
   subject-hash step and the `actions/download-artifact` step are gone. The `archive` job gains
   `attestations: write`, a step `actions/attest@1e69f48a… # v4.2.2` with `subject-path:
   llmoobfs-<tag>.tar.gz`, and a step that writes the step's `bundle-path` with `jq -c` as
   `llmoobfs-<tag>.intoto.jsonl` (one line, checked); the draft takes the four assets at once. The
   `publish` job (`contents: write` only) checks the four names, downloads three assets, runs
   `sha256sum -c` and `gh attestation verify --bundle`, then publishes. Release notes name
   `scripts/verify-release.sh`. Unchanged pins: `actions/checkout@3d3c42e5… # v7.0.1`,
   `sigstore/gh-action-sigstore-python@790bc6be… # v3.5.0`.
2. `scripts/verify-release.sh` (new, POSIX sh): downloads the four assets (gh, else curl) or reads
   `--dir`; `sha256sum -c`; `python -m sigstore verify github`; provenance chosen by the
   statement's predicate type: v1 → `gh attestation verify` offline (`--bundle`) and online, pinned
   to `release.yml` and `refs/tags/<tag>`; v0.2 (generator) → `gh attestation verify --bundle
   --predicate-type https://slsa.dev/provenance/v0.2 --cert-identity
   …/generator_generic_slsa3.yml@refs/tags/v2.1.0` and `slsa-verifier verify-artifact`;
   `gh release verify` and `gh release verify-asset`. Negative round: one byte appended to a copy
   of the archive must fail every verifier, and another tag as source ref must fail the gh
   provenance checks. Missing tools are `MISSING` and fail; `MOOB_VERIFY_SKIP` skips on purpose.
3. `scripts/check-pins.sh`: the action pin check above.
4. Documents: ADR-0062 accepted with a dated note and a "Decision" section;
   `docs/security-operations.md` (the GitHub Actions row; §4 "Release assets": the two forms,
   the commands for each, the script); `docs/tag-checklist.md` steps 10 and 11; `SECURITY.md` (a
   paragraph on verifying tags); `docs/assurance-case.md` C6; `docs/public-surfaces.md` (a row for
   how releases are signed and verified); `docs/retired-claims.txt` ("The one exception is the
   SLSA generator", "with one exception (the SLSA generator"); `docs/development.md` "Pinned
   versions" (a row for the actions); `docs/references.md` §115;
   `CHANGELOG.md`; this journal and its index line.
5. Surfaces walked with no change: `README.md` and `README.pt-BR.md` (they do not describe release
   signing), `docs/status.md` and `docs/status.pt-BR.md` (only the dated update of 2026-10-28 on
   `v0.5.0-experimental`, still true), the site (no page describes release verification; the
   journey page's v0.5.0 milestone is history), ADR-0041, ADR-0057 and ADR-0059 (history).

## Evidence

- On this Mac (nothing installed; gh 2.89.0, actionlint, shellcheck present):
  - The command forms on a real v1 attestation, `cli/cli` `v2.108.0` asset
    `gh_2.108.0_linux_arm64.tar.gz` and its bundle from `gh attestation download`: offline
    `--bundle` with the right signer workflow and ref accepted; wrong `--source-ref`, wrong
    `--signer-workflow`, a modified file and a wrong `--repo` refused. Each provenance bundle of
    that file compacted to one line by `jq -c` from a pretty-printed copy was accepted (the one
    refused line is GitHub's release attestation, predicate `release/v0.2`, filtered by the
    default predicate type), so the asset form the workflow writes is readable by `--bundle`.
  - A finding: the generator's `llmoobfs-v0.8.0-experimental.intoto.jsonl` is itself a Sigstore
    bundle (v0.3) of an in-toto v0.1 statement with an SLSA v0.2 predicate.
    `gh attestation verify --bundle --predicate-type https://slsa.dev/provenance/v0.2
    --cert-identity …generator_generic_slsa3.yml@refs/tags/v2.1.0 --source-ref
    refs/tags/v0.8.0-experimental` accepted it (signer URI at `refs/tags/v2.1.0`, source digest
    `ca430f88…`, subject `9b93b573…`); a wrong ref, a wrong generator tag in the identity,
    `release.yml` as signer and a modified archive were refused.
  - `MOOB_VERIFY_SKIP="sigstore slsa-verifier" sh scripts/verify-release.sh
    v0.8.0-experimental` (downloaded with gh): `VERIFY_RELEASE_OK`, 9 PASS (sha256 and its
    negative; gh provenance, generator form, and two negatives; `gh release verify`,
    `verify-asset` and its negative). Without the skip it reported sigstore and slsa-verifier as
    `MISSING` and exited 1, as designed.
  - Foreign v1 provenance (the `cli/cli` asset and bundle presented as
    `llmoobfs-v9.9.9-experimental`): the v1 branch was taken and both positive gh checks failed,
    `VERIFY_RELEASE_FAILED`, as they must.
  - `scripts/check-pins.sh` negatives: with `origin/main`'s `release.yml` it reports the generator
    line and the missing `actions/attest` pin; with `actions/attest@v4` it reports that line.
- On the Linux test host, in a throwaway `python:3.13-slim` container pinned by digest
  (`sha256:168d3a5d…`): sigstore 4.6.0 and slsa-verifier v2.7.1 (SHA-256 checked, `OK`);
  `MOOB_VERIFY_SKIP="gh release" sh verify-release.sh --dir … v0.8.0-experimental`:
  `VERIFY_RELEASE_OK`: sha256, `sigstore verify github`, `slsa-verifier verify-artifact`, and the
  negative of each. zizmor 1.33.1 `--offline` on the new `release.yml`: no findings (1 suppressed);
  on `origin/main`'s: 1 high (`unpinned-uses`, the generator). Pedantic persona on the new file:
  one low, `concurrency-limits`, present before too. The host's directories `~/attest-*` were
  removed afterwards.
- `make lint`: exit 0. `actionlint` on `release.yml`: clean (on the whole tree, one existing
  `info` in `fuzz.yml`, untouched). `sh scripts/check-pins.sh`: `PINS_OK` (19 distinct SHA pins).
  `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`. `python3 scripts/check-site.py .`:
  valid. `git diff --check origin/main HEAD`: clean; the checks above repeated after the commits, same results.
- Context7: `/actions/attest` (two commands); the rest read from the projects through `gh api`.

## What only the next tag (or a fork rehearsal) can prove

Nothing above ran the workflow. Not yet shown: that `actions/attest` succeeds with these
permissions in this repository, that `bundle-path` is where the step says, that `jq -c` and the
one-line check pass on its output, that the publish job's `gh attestation verify --bundle` accepts
it on the runner (gh 2.106.0 by the image's list), that `scripts/verify-release.sh <tag>` passes on
the published release, and that Scorecard's Pinned-Dependencies reaches 10 and Signed-Releases
still counts the `.intoto.jsonl` asset. A failure before publishing leaves a draft, which a rerun
of the failed jobs can repair; immutability applies only once published.

## Limitations

- SLSA Build Level 2 by GitHub's statement, below the generator's Level 3; not measured here.
- No workflow was triggered, no tag or release made, nothing pushed (the task's limits).
- Every gh check here ran with a logged-in gh; whether each form works without a login was not
  tested. The script downloads with gh when present, else with curl.

## Pending (maintainer)

1. Review, sign off and push the branch; one pull request (or fold it into the current batch).
2. Decide whether to rehearse on a fork with a throwaway tag (ADR-0062 test plan step 1) before
   the next real tag, or let the next tag be the first run.

## Next step

At the next tag: run `sh scripts/verify-release.sh <tag>` with gh and sigstore, record the run
id and results in the tag's journal, then a Scorecard run.
