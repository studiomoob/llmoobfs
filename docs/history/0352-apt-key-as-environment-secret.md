# 0352 — The apt index signed at deploy with a key held as an environment secret (ADR-0055); the index of 0.7.0

Started: 2026-12-18, 13:04 Brasília time. Ended: 2026-12-18, about 16:05 Brasília time (read from
`date`). Status: **done**: merged in PR #237 (`4c6ba877`) on 2026-12-18 at 15:32; the deploy
signed the index with the new key and the live test passed (below). It read before "in progress:
implemented locally on branch `claudiofp/apt-070`, not pushed; the new key is not made yet, the
secret is not set, nothing is deployed". Written by Claude Code
(an AI assistant, a subagent of the session) for the maintainer. Effort recorded: calendar time.
Estimated effort: S for this step (ADR-0055 gives S/M with the deploy and the users' side).

## Goal

Publish the packages of `0.7.0` (from `v0.7.0-experimental`, journal 0351) in the apt repository
of ADR-0041. The index of `0.7.0` (`Release`, `Packages`, the `site/apt/builds` line
`0.7.0 v0.7.0-experimental 20261218T000000Z`) was committed unsigned in `f905dd14`; it had to be
signed with the maintainer's offline key (`scripts/apt-sign.sh`).

## Decision

- The maintainer found on 2026-12-18 that the passphrase of the apt key of 2026-11-17
  (`35E6 715F 0D27 D8FA CD84  56C2 9491 8AEE 2850 F202`) is lost, so the key cannot sign. It is
  retired; it is not known to be compromised, and it cannot be revoked without it.
- The maintainer decided the same day that the index is signed in GitHub Actions with a new key
  held only as the secret `APT_SIGNING_KEY` of the `github-pages` environment (deployments from
  `main` only), and that no person keeps a secret for it: ADR-0055, accepted, which replaces
  ADR-0041's key custody (items 2 and 3) and leaves the rest of ADR-0041 in place.
- Rejected: the maintainer's offline key with its passphrase in the macOS Keychain (the
  maintainer wants no secret to keep), an unsigned repository or `[trusted=yes]` (apt would
  install anything served), Sigstore (apt verifies only OpenPGP on `InRelease`), and a new
  offline key without passphrase (still a file to keep).
- The trade-off, stated in ADR-0055: whoever can run a job in that environment on `main` can sign.
  Mitigations: the environment limited to `main`, actions pinned by SHA, and a deploy that signs
  only after every package is rebuilt from its tag and found equal to expected hashes committed
  from two independent builds.
- `scripts/apt-site.sh` does not regenerate the index with `apt-ftparchive`: the CI runner
  (Ubuntu 24.04, apt 2.7) and the test host (Debian 13, apt 3.0) have different `apt-ftparchive`
  versions, and a byte difference in a regenerated `Packages` would fail every deploy for no
  security gain. It checks instead that the committed `Packages` names exactly the packages built
  and expected, with their hashes, that `Release` hashes `Packages`, and that `Release` is dated
  the newest tag's commit time, as `scripts/apt-index.sh` makes it.
- `scripts/apt-sign.sh` stays, for `make apt-test` (throwaway keys) and an emergency signature by
  hand; it no longer signs the published index.

## Changes

- `docs/decisions/0055-apt-index-signed-at-deploy.md`: the new ADR; ADR-0041 gets a dated note
  pointing to it, its text kept.
- `scripts/apt-site.sh`: rewritten. Order: refuse a committed `pool/` or `InRelease`, and an empty
  `APT_SIGNING_KEY`; read the fingerprint of the committed public key (exactly one key);
  check that `Release` hashes `Packages` and is dated the newest tag's commit time; build every
  version of `site/apt/builds` from its tag (`scripts/apt-debs.sh`); require that the built
  packages, `site/apt/expected` and `Packages` give the same `<sha256> <file>` set; import the key
  into a temporary `GNUPGHOME`, unset the variable, require the secret key of the committed
  fingerprint, clear-sign `Release` (`--local-user <fpr>!`, SHA-512, no pinentry), kill the agent
  and delete that home; verify `InRelease` with the committed public key (`sqv` or `gpgv`) and
  require that it signs exactly the committed `Release`; only then put `InRelease` and the
  packages into `site/apt/`.
- `.github/workflows/pages.yml`: the build job names `environment: github-pages` (a job gets an
  environment's secrets only when it names it); `APT_SIGNING_KEY` is passed only to the step that
  runs `scripts/apt-site.sh`. No action added or re-pinned.
- `site/apt/expected`: the four `<sha256> <file>` lines of `0.6.2` and `0.7.0` (dkms and tools),
  on which the test host's build and the CI build agreed; they equal the hashes in the committed
  `Packages`, and `Release` gives the SHA-256 of that `Packages` (`f2a49ff1...`, checked).
- `site/apt/dists/experimental/InRelease` removed from the tree (it signed the `Release` of
  `0.6.2`); `.gitignore` ignores it and `site/apt/pool/`.
- `site/apt/moobfs-archive-keyring.pgp`: the old public key replaced by the placeholder
  `<NEW_KEY_FILE>`, so that a deploy without the new key fails ("not an OpenPGP key").
- `vm/apt-test/live.sh`: the fingerprint is the placeholder `<NEW_FINGERPRINT>`.
- `scripts/apt-index.sh`, `scripts/apt-sign.sh`: header comments for ADR-0055.
- Documents: `docs/apt-repository.md` (custody, key creation, publishing steps, rotation),
  `SECURITY.md` (key section with the new fingerprint placeholder and the retired key; the rows of
  `v0.7.0-experimental` and `v0.6.2-experimental`), `docs/operations.md` (how to replace the old
  key), `docs/security-operations.md` §1 (the environment secret, the site row, the key row, a
  dated note) and §2 (a suspected run in the environment means a stolen key),
  `docs/public-surfaces.md` (the `site/apt` row; the environment as a surface on GitHub),
  `README.md`, `README.pt-BR.md`, `docs/status.md`, `docs/status.pt-BR.md`,
  `docs/distribution-strategy.md` (dated amendment), `CHANGELOG.md` (Unreleased),
  `docs/retired-claims.txt`, `docs/references.md` §95.

## Checks

- `scripts/apt-site.sh` on macOS, in a scratch Git repository with two tags whose commit times are
  those of `v0.6.2-experimental` and `v0.7.0-experimental`, a stand-in `scripts/apt-debs.sh` that
  writes fixed bytes per tag, a hand-made `Packages` and `Release`, a `date` shim for GNU
  `date -d`, and a **throwaway key** made in a temporary GnuPG home for the test only (never
  committed or used elsewhere; deleted after): the positive run printed `MOOBFS_APT_SITE_PASS`
  and its `InRelease` verified with `gpgv`. Each of these failed with `MOOBFS_APT_FAIL` and left
  no `InRelease`: an empty key, a key that is not OpenPGP, another throwaway key, a key with a
  passphrase, a changed expected hash, an extra expected line, a `Release` dated one second off,
  a changed `Packages`, a committed `InRelease`, a leftover `pool/`. No temporary directory was
  left behind.
- The committed `Release` of `0.7.0` clear-signed with the same throwaway key verified with `gpgv`
  against the throwaway public key, and the signed text equals the file; `gpgv` against the old
  public key could not check it (no public key), as expected.
- Passed on macOS: `make lint` (shellcheck of every script, SPDX, step filter, requirements),
  `sh scripts/check-pins.sh` (`PINS_OK`, with the online kernel.org check),
  `sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`), `python3 scripts/check-site.py .`,
  `python3 scripts/site-faq.py --check`, `actionlint .github/workflows/pages.yml`, `sh -n` on the
  changed scripts, `git diff --check`.
- Not run: `scripts/apt-site.sh` with Docker and the real tags (needs the new key and Linux), the
  deploy, `make apt-test`, `make apt-live-test`.

## The key and the secret (2026-12-18, about 13:15 to 13:20)

- The coordinating session (Claude Code) made the key in a temporary `GNUPGHOME` in its scratch
  directory: `gpg --batch --pinentry-mode loopback --passphrase '' --quick-gen-key 'MoobFS apt
  repository' ed25519 sign 2y`. Fingerprint `9E7C 26DD B007 8065 631E  1C12 A5AC 86C1 E837 AE98`,
  created 2026-12-18, expires 2028-12-17. Its public part is `site/apt/moobfs-archive-keyring.pgp`;
  the fingerprint placeholders were filled (commit "apt: the new repository key").
- Check before the secret: the committed 0.7.0 `Release` clear-signed with the new key
  (`--local-user 9E7C...AE98!`, SHA-512) verified with `gpgv --keyring
  site/apt/moobfs-archive-keyring.pgp` ("Good signature"); the test signature was deleted.
- Read back with `gh api` before setting the secret: the `github-pages` environment already allows
  deployments only from `main` (custom branch policy `main`) and held no secret.
- With the maintainer's approval, `gh secret set APT_SIGNING_KEY --env github-pages` from the
  armored secret key at 16:19:34 UTC (13:19 Brasília); read back: one secret,
  `APT_SIGNING_KEY`. The local copy and the temporary `GNUPGHOME` were then deleted; no other copy
  exists. Losing the secret means a new key (ADR-0055).

## Limitations

- Until the first deploy after the merge, the live site still serves the `InRelease` of `0.6.2`
  signed by the old key. After it, hosts with the old key fail `apt update` until they replace it.
- The access table's change was written before the secret existed; the secret and the
  environment's branch policy were read back with `gh api` afterwards (above).

## Merge, deploy and live test (2026-12-18)

- PR #237: 21 required checks passed (15:28 Brasília time); merged by the maintainer's approval at
  15:32 as `4c6ba877` (merge commit).
- Pages run 50361588666 (push of `4c6ba877`): build and deploy succeeded, and `apt-site.sh`
  printed `apt-site: the committed key is 9E7C26DDB0078065631E1C12A5AC86C1E837AE98` and
  `MOOBFS_APT_SITE_PASS: 4 packages built from their tags, equal to the expected hashes and the
  index; InRelease signed by 9E7C26DDB0078065631E1C12A5AC86C1E837AE98`. This was the first run of
  the new `apt-site.sh` with Docker and the real key.
- From outside, on the maintainer's machine: the published `InRelease` verified with `gpgv`
  against the published key ("Good signature from \"MoobFS apt repository\""); the published key
  equals `site/apt/moobfs-archive-keyring.pgp`; `Packages` lists `moobfs-dkms` and
  `moobfs-tools` 0.6.2 and 0.7.0, and the four files answer HTTP 200.
- `make apt-live-test` on the test host (a fresh clone of `main` at `4c6ba877`), 421 s under KVM:
  `MOOBFS_APTLIVE_PASS: docs/operations.md followed on Debian 13 against the published apt
  repository; the key's fingerprint is SECURITY.md's, both packages installed by apt, DKMS built
  the module for 6.12.113, a layer mounted and passed a typed attribute to the lower, purged`.
  The guest is Debian 13 with kernel 6.12.113, so this exercises the 0.7.0 package (apt installs
  the newest version).
- The release notes of `v0.7.0-experimental` on GitHub were edited (text only; assets unchanged)
  to say the packages are published, with the new fingerprint and the key replacement.

## Next steps

None for this journal. A later rotation or loss of the key follows ADR-0055.
