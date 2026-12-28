# 0375 — Scorecard Pinned-Dependencies: `vm/Dockerfile` braced, and a proposed ADR for the release provenance

Started: 2026-12-25, 12:16 Brasília time (with journal 0374, same session). Ended: 2026-12-25,
12:24 Brasília time (read from `date`). Status: **done locally, not pushed**; the Dockerfile change
still needs the CI's VM jobs; ADR-0062 is **proposed**. Branch `claudiofp/silver-and-pinning`,
from `origin/main` at `ca430f88`. Written by Claude Code (an AI assistant, a subagent of the
coordinating session) for the maintainer; no human reviewed it yet. Estimated effort: S. Effort
recorded: calendar time of one session, shared with journal 0374.

## Goal and decision

**Decision of the maintainer, 2026-12-25** (with journal 0374): prepare the two fixes of
OpenSSF Scorecard's Pinned-Dependencies, which scored 9 on `ca430f88` (Scorecard v5.7.0,
2026-12-25T14:48Z) with two alerts: `vm/Dockerfile` line 8 `FROM $MOOB_BASE`, and the
SLSA generator called by tag in `.github/workflows/release.yml`. Both together would give 10;
either alone leaves 9 (the check's weighted ratio).

## Changes

1. `vm/Dockerfile`: `FROM $MOOB_BASE` → `FROM ${MOOB_BASE}` with a one-line comment; no
   other change. Docker treats both forms alike (Dockerfile reference, environment replacement);
   Scorecard's `validateDockerfilesPinning` (`checks/raw/pinned_dependencies.go`, `main` at
   `c138c5e6`, read 2026-12-25) replaces only `${NAME}` with the value of an earlier
   `ARG NAME=`, then requires `@sha256:<64 hex>`; the default of `ARG MOOB_BASE` already
   carries the digest. The build arguments `vm/run.sh` passes are unchanged.
2. [ADR-0062](../decisions/0062-release-provenance-after-slsa-generator.md), **proposed**:
   replace the archived `slsa-framework/slsa-github-generator` by GitHub artifact attestations
   pinned by SHA, keep an `.intoto.jsonl` release asset, change the verification commands of
   `docs/security-operations.md` §4 for future tags only, with a test plan on a fork that
   needs the maintainer's approval. `release.yml` is **not** changed. Options compared:
   GitHub's attestations, `slsa-framework/actions` (the SLSA project's successor, a month old,
   mutable releases), keeping the generator. Found while reading Scorecard: Signed-Releases
   gives a release 10 when it is immutable, even without a provenance asset, so the score of
   that check does not depend on the choice.
3. `docs/security-operations.md` §4: the generator's exception row says the repository is
   archived and points to ADR-0062.
4. `docs/references.md` §111.

## Checks run

On the maintainer's macOS workstation, 2026-12-25: `docker build --check -f vm/Dockerfile vm`
printed "Check complete, no warnings found" (it resolved the base image's metadata; no image
was built). `gh release verify v0.8.0-experimental -R studiomoob/llmoobfs` verified GitHub's
release attestation over the four assets (read-only). `make lint`,
`sh scripts/check-retired-claims.sh`, `python3 scripts/check-site.py .` and
`git diff --check`: results in journal 0374's section, repeated after this commit, same
results. **Not run here:** the VM image build and `make vm-test` (no VM in this session): the
CI's `Native Linux VM` and the other VM jobs of the pull request confirm the Dockerfile change;
a Scorecard run after merge confirms the alert is gone. Context7 was used for `actions/attest`
(two commands); the other sources were read from the projects directly.

## Limitations

- Pinned-Dependencies reaches 10 only when ADR-0062 (or another SHA-pinned option) is applied.
- The SLSA level claim of option A is GitHub's own statement, not measured here.

## Pending (maintainer)

1. Decide ADR-0062 (A, its reusable-workflow variant, B or C).
2. If accepted, approve the rehearsal on a fork (a pushed tag there is outward-facing).

## Next step

One pull request with journal 0374's batch after review and sign-off.
