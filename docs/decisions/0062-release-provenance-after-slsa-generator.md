# ADR-0062 — Release provenance after the archiving of slsa-github-generator

Date: 2026-12-25. Status: **accepted** on 2026-12-28 by the maintainer, option A, implemented in
journal [0384](../history/0384-release-attestations.md) (see "Decision" below); proposed in journal
[0375](../history/0375-scorecard-pinning.md). *Note, 2026-12-28:* until then this ADR said that
nothing was changed by it and `release.yml` was as it was; that described the proposal.
Estimated effort: S (hours) to change `release.yml`, `docs/security-operations.md` §4,
`docs/tag-checklist.md` and the status pages; S for the rehearsal on a fork; calendar time
depends on when a tag is next made. Estimates, not labor time.

Amends the release design of journal 0225 and the exception recorded in
`docs/security-operations.md` §4 ("GitHub Actions" row).

## Context

- `release.yml` (journals 0225, 0284, 0288) makes, on a pushed `v*-experimental` tag, a source
  archive, its SHA-256, a Sigstore bundle (`sigstore/gh-action-sigstore-python`, pinned by SHA)
  and SLSA provenance by the reusable workflow
  `slsa-framework/slsa-github-generator/.github/workflows/generator_generic_slsa3.yml@v2.1.0`,
  attached as `llmoobfs-<tag>.intoto.jsonl` to a draft release that the last job publishes.
  The generator must be called by its release tag (its README, "Referencing the SLSA
  generator"), so it is the one action not pinned by commit SHA; `scripts/check-pins.sh` excepts
  it.
- On 2026-12-25 the GitHub API reports `slsa-framework/slsa-github-generator` as **archived**;
  its README says the project is archived and recommends GitHub artifact attestations, verified
  with `gh attestation verify` or `slsa-framework/verifier`, and names `slsa-framework/actions`
  for L3 build provenance. `slsa-framework/actions/docs/migration.md` says the generator and
  `slsa-framework/slsa-verifier` are no longer actively maintained (last releases v2.1.0 and
  v2.7.1).
- OpenSSF Scorecard's Pinned-Dependencies counts the generator as unpinned: its v2.1.0 release
  is not immutable, and only a tag backed by an immutable release is excepted. This is one of
  the two alerts of the check (the other was `vm/Dockerfile`, fixed in journal 0375).
- Scorecard's Signed-Releases (v5.7.0 and `main` at `c138c5e6`, read 2026-12-25): a release gets
  10 if it has an asset ending in `.intoto.jsonl` (`probes/releasesHaveProvenance`) **or** if it
  is an immutable GitHub release (`probes/releasesAreImmutable`, "GitHub immutable releases
  include an attestation for the release, so they are treated the same as provenance"); 8 for a
  signature asset (`.sigstore.json` among others). This repository's releases are immutable
  since 2026-10-30 (journal 0240); `gh release verify v0.8.0-experimental -R studiomoob/llmoobfs`
  verified GitHub's release attestation over the four assets on 2026-12-25.

## Options

| | A. GitHub artifact attestations (`actions/attest`, or its wrapper `actions/attest-build-provenance`), pinned by SHA | B. `slsa-framework/actions` (`attest_actions.yml`), pinned by SHA | C. Keep the archived generator at `@v2.1.0` |
| --- | --- | --- | --- |
| Maintained | Yes, by GitHub; `actions/attest` v4.2.2 (2026-08-04) and `actions/attest-build-provenance` v4.2.2 (2026-08-06), both immutable releases | Yes, young: v0.1.0 to v0.2.3 between 2026-11 and 2026-11-25; releases not immutable | No (archived) |
| Pinned-Dependencies | Pinned by SHA, so 10 with `vm/Dockerfile` braced | Pinned by SHA (its migration guide allows a SHA; the signer identity then carries the SHA) | Stays 9 |
| Where the provenance is | Sigstore bundle stored in GitHub's attestations API and the public transparency log; the step's `bundle-path` output can also be attached to the release | A workflow artifact `provenance.intoto.json`, which a job of ours attaches; the SLSA tools name it `attestations.intoto.jsonl` | `llmoobfs-<tag>.intoto.jsonl` as today |
| Predicate and level | SLSA provenance v1; GitHub states Build Level 2 for attestations made in the build workflow, Level 3 when made in a reusable workflow that isolates the build | SLSA provenance v1, build type `watcher/v1`, signed by the `slsa-framework/actions` workflow identity (an observer job that refuses to share its job with any other step) | v0.2 predicate, generic generator, Level 3 by its isolated reusable workflow |
| Verification | `gh attestation verify llmoobfs-<tag>.tar.gz --repo studiomoob/llmoobfs --signer-workflow studiomoob/llmoobfs/.github/workflows/release.yml --source-ref refs/tags/<tag>`, online or with `--bundle` offline | `slsa-verifier` from `slsa-framework/verifier` (new repository, same binary name), with the trusted builder named by the verifier | `slsa-verifier verify-artifact …` from the unmaintained repository, as in §4 today |

Kept in every option: the Sigstore bundle of the archive (signed by `release.yml`'s identity,
verified by `python -m sigstore verify github`), the SHA-256 file, immutable releases and GitHub's
release attestation (`gh release verify`).

## Proposed decision

**Option A, with `actions/attest-build-provenance` (or `actions/attest`, whichever the maintainer
prefers; the first is the wrapper GitHub names for provenance) pinned by full commit SHA, in the
`archive` job's place of the `provenance` job.** Reasons:

1. It is maintained by the platform the release already depends on, its releases are immutable,
   and it removes the only exception of `scripts/check-pins.sh`.
2. Verification needs only `gh` (already used for the release) or Sigstore tooling, not an
   unmaintained verifier.
3. Level: provenance made in `release.yml` itself is SLSA Build Level 2 by GitHub's statement,
   below the generator's Level 3. For a source archive made by `git archive` from a tag, whose
   content is checked against the tag by `sha256sum` and the Sigstore bundle, the difference is
   whether a compromised step of the same job could forge the provenance. If the maintainer wants
   Level 3, the attestation step moves into a reusable workflow of this repository, called by
   `release.yml`, and verifiers pin it with `--signer-workflow`; that is a variant of A, effort S.
4. Option B is the SLSA project's own successor and keeps an observer identity independent of
   our workflow, but it is a month old, its releases are mutable and its verifier is new; it can
   be reconsidered when it has an immutable 1.x release.

Continuity of Scorecard's Signed-Releases: the attestation bundle written by the step is attached
to the draft as `llmoobfs-<tag>.intoto.jsonl` (a Sigstore bundle of an in-toto statement, one JSON
line), so the provenance asset stays and the check does not depend on the immutable-release probe
alone. The publish job's asset check keeps its four names.

## Decision (2026-12-28)

Accepted by the maintainer: option A, in the `archive` job of `release.yml`. The details the
proposal left open were settled as follows, recorded in journal 0384:

- **`actions/attest` v4.2.2, pinned at `1e69f48acb82d1966a394da916b4c1698aa569d6`**, rather than
  the wrapper `actions/attest-build-provenance`: the wrapper's own README at v4.2.2 says it is "simply
  a wrapper on top of `actions/attest`" and that new implementations should use `actions/attest`;
  calling it directly also avoids the wrapper's nested pin (it calls `actions/attest` v4.2.1). With
  no predicate input, `actions/attest` makes SLSA build provenance v1.
- **Permissions of the `archive` job**: `contents: write`, `id-token: write`, `attestations: write`.
  `artifact-metadata: write` is not given: the README ties it to the artifact storage record,
  which requires `push-to-registry`, and nothing is pushed to a registry.
- **SLSA Build Level 2** (the attestation in the build workflow itself), not the reusable-workflow
  variant for Level 3; that variant stays available as a later change of effort S.
- The step's `bundle-path` is compacted by `jq -c` into one line and attached to the draft as
  `llmoobfs-<tag>.intoto.jsonl`; the step fails unless the file is one non-empty line.
- **One addition**: the `publish` job downloads the draft's archive, `.sha256` and
  `.intoto.jsonl`, runs `sha256sum -c` and `gh attestation verify --bundle` with
  `--signer-workflow`, `--source-ref` and `--deny-self-hosted-runners`, and publishes only if
  both pass; with immutable releases a bad provenance would otherwise be published for good.
- The `provenance` job, its `actions: read` permission, the subject-hash step and the download of
  the generator's artifact are gone. `scripts/check-pins.sh` had no exception in code (only the
  documents named one); it now refuses any `uses:` that is not a full commit SHA with a version
  comment, and requires `actions/attest` pinned by SHA in `release.yml`.
- Verification: `scripts/verify-release.sh` (new) picks the form by the predicate type of the
  asset. A finding while testing: the generator's `.intoto.jsonl` is also a Sigstore bundle, and
  `gh attestation verify --bundle --predicate-type https://slsa.dev/provenance/v0.2
  --cert-identity <generator workflow>@refs/tags/v2.1.0` verifies `v0.8.0-experimental` offline,
  so the older releases can be checked with `gh` alone; `slsa-verifier` stays documented for them.
- The test plan's fork rehearsal (step 1) was not run: pushing a tag, even on a fork, waits for the
  maintainer. Without it, the next tag of this repository is the first run of the new job.

## Consequences (as proposed; the decision above says what was done)

- `release.yml`: the `provenance` job and its `actions: read` permission go; the `archive` job
  gains `attestations: write` (and `artifact-metadata: write` if `actions/attest` asks for it) and
  one pinned step with `subject-path: llmoobfs-<tag>.tar.gz`; its `bundle-path` output is copied to
  `llmoobfs-<tag>.intoto.jsonl` and uploaded to the draft. `scripts/check-pins.sh` loses its
  exception.
- `docs/security-operations.md` §4: the `slsa-verifier` line is replaced by the
  `gh attestation verify` line above, with an offline form using `--bundle`; the commands for
  releases up to `v0.8.0-experimental`, whose provenance came from the generator, stay as they
  are, with a note that `slsa-verifier` from `slsa-framework/verifier` still reads them.
- `docs/tag-checklist.md` step 7 and the release notes name the new command; `SECURITY.md` and
  the status pages that mention SLSA provenance are walked (`docs/public-surfaces.md`).
- Releases already published are immutable and keep their generator provenance.

## Test plan (needs the maintainer's approval before any step)

1. On a fork or a throwaway repository with immutable releases on, a tag `v0.0.0-test-experimental`
   with the changed `release.yml`: the draft takes the four assets, the publish job publishes it.
2. On the published test release: `sha256sum -c`, `python -m sigstore verify github` with the
   fork's repository, `gh attestation verify` online and with `--bundle` on the attached
   `.intoto.jsonl`, `gh release verify`; and a negative round: a modified archive must fail
   `gh attestation verify`.
3. Record the run in a journal, then the change on `main` and a Scorecard run after the next tag.
   Pushing a tag, even on a fork, is outward-facing: it waits for the maintainer.

## Alternatives not taken

- Pinning the generator by SHA: the generator requires its release tag ("Referencing the SLSA
  generator" in its README; the comment at the top of `release.yml`), and it is archived anyway.
- Dropping provenance and relying on immutable releases and the Sigstore bundle: Scorecard would
  still give 10 for immutable releases, but users would lose a statement of how the archive was
  built; rejected.

## References

`docs/references.md` §111 (proposal) and §115 (decision and implementation).
