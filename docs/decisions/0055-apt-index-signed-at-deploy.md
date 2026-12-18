# ADR-0055 — The apt repository's index signed at deploy, with a key held as a GitHub environment secret

Date: 2026-12-18. Status: **accepted** by the maintainer on 2026-12-18 (journal 0352). Replaces
the key custody of [ADR-0041](0041-signed-apt-repository-on-pages.md) (its items 2 and 3, and
its alternative 1, which it had not taken): who holds the signing key and where the index is
signed. The rest of ADR-0041 stands: the repository's layout, the packages built from their tags
at every deploy and never committed, the two independent builds, the tests. User space and
packaging only: nothing under `layer/`, the UAPI or the format changes. Estimated effort: S
(hours) for the decision and the script; M (one to three days) with the first signed deploy, the
key's replacement on users' hosts and `make apt-live-test`. Estimates, not labor time.

## Context

- ADR-0041 had the maintainer sign `Release` as `InRelease` on the maintainer's own machine with
  an offline Ed25519 key protected by a passphrase, and commit `InRelease`. Its fingerprint was
  `35E6 715F 0D27 D8FA CD84  56C2 9491 8AEE 2850 F202`.
- On 2026-12-18, preparing the index of `0.7.0` (journal 0351), the maintainer found that the
  passphrase of that key is lost. Without it the key cannot sign: it is lost in effect. It is not
  known to be compromised; the secret key file stays encrypted with the lost passphrase.
- The maintainer wants no secret to remember or keep: no passphrase, no offline backup.
- GitHub Actions gives a job the secrets of an environment only when the job names that
  environment, and only after the environment's protection rules pass (deployment branches,
  reviewers). The site is already deployed through the `github-pages` environment
  (`.github/workflows/pages.yml`).

## Decision

1. **The key.** One OpenPGP key, Ed25519, signing only, with no passphrase and a two-year
   expiry, made for this repository by the coordinating session at the maintainer's request.
   Its secret part, ASCII-armored, is stored only as the secret `APT_SIGNING_KEY` of the
   `github-pages` environment; that environment accepts deployments from `main` only. No copy is
   kept elsewhere: not on the maintainer's machine, the test hosts, the repository or an
   assistant's session. Its public part is `site/apt/moobfs-archive-keyring.pgp`; its fingerprint
   is in `SECURITY.md`, `docs/security-operations.md` §1, `docs/operations.md` and
   `docs/apt-repository.md`.
2. **The expected hashes are committed.** `site/apt/expected` has one `<sha256> <file>` line per
   published package, the `MOOBFS_APT_DEB` lines on which the two independent builds of ADR-0041
   item 4 agreed (the test host and the `apt packages build` workflow). It replaces the
   `expected` file the maintainer kept for `scripts/apt-sign.sh`. It is reviewed in the pull
   request with `Release`, `Packages` and the line of `site/apt/builds`.
3. **Signed at deploy, never committed.** `InRelease` leaves the tree. `scripts/apt-site.sh`,
   in the build job of `pages.yml`, which now names the `github-pages` environment: builds every
   version of `site/apt/builds` again from its tag; requires that the packages built,
   `site/apt/expected` and the committed `Packages` name the same files with the same SHA-256,
   that `Release` gives the SHA-256 of `Packages`, and that `Release` is dated the newest tag's
   commit time (`scripts/apt-index.sh` with `SOURCE_DATE_EPOCH`); only then imports the key into
   a temporary GnuPG home, clear-signs `Release` with the fingerprint of the committed public
   key, deletes that home, and verifies the new `InRelease` with the committed public key (`sqv`
   or `gpgv`). The key is passed to that step only. Fails closed: no key, a key that is not the
   committed one's secret part, any difference or a failed verification stops the deploy of the
   whole site.
4. **`scripts/apt-sign.sh` stays** for `make apt-test` (throwaway keys) and for an emergency
   signature by hand with a key given to it; it no longer signs the published index.

## Threats and trade-off

Whoever can run a job in the `github-pages` environment on `main` can sign: a merged change to a
workflow or a script it runs, a compromised admin account, or a compromised action in that job.
With ADR-0041 that needed the maintainer's machine and passphrase. Mitigations:

- the environment's deployments are limited to `main`, which takes changes only through pull
  requests with the required checks and no bypass (ruleset `main`, `docs/security-operations.md`
  §1);
- every action is pinned by commit SHA (`scripts/check-pins.sh`), and the step that receives the
  key runs only the repository's own script;
- the deploy signs only an index whose every package it has just rebuilt from its tag and found
  equal to `site/apt/expected`, so a signature never covers a package that was not reproduced
  and whose hash was not reviewed in a pull request;
- the committed expected hashes come from two independent builds that must agree byte for byte.

What remains: a compromised admin or a malicious merged change can still sign an index of
packages built from a tag it controls. That is the price of a key no person keeps; a stolen key
is handled as below.

## Alternatives

1. **The maintainer's offline key, its passphrase in the macOS Keychain.** Keeps ADR-0041's
   custody with a passphrase that cannot be forgotten. Rejected by the maintainer on 2026-12-18:
   it is still a secret the maintainer keeps.
2. **An unsigned repository, or `[trusted=yes]` in the user's source.** apt would install
   anything served at the URL. Rejected.
3. **Sigstore (keyless signing from the workflow's OIDC identity).** No long-lived key, but apt
   cannot verify a Sigstore signature on `InRelease`; it verifies OpenPGP only. Not possible for
   apt clients.
4. **A new offline key without passphrase on the maintainer's machine.** A key on a disk anyone
   with the machine can use, and still a file to keep and back up. Not taken.

## Rotation, expiry and loss

- **Rotation or expiry.** Make a new key as in `docs/apt-repository.md`, replace the secret and
  the committed public key and the fingerprint on every surface in one pull request; the next
  deploy signs with the new key. Users fetch the key again.
- **Loss of the secret** (deleted environment, lost access): a rotation.
- **Suspected theft** (a leaked log, a compromised workflow or admin): a rotation, plus a security
  advisory naming the old fingerprint.

## The retired key

`35E6 715F 0D27 D8FA CD84  56C2 9491 8AEE 2850 F202` (created 2026-11-17) is retired on
2026-12-18: not compromised, its passphrase lost. It cannot be revoked (a revocation needs the
key or a revocation certificate made with it). Users who installed it must replace
`/usr/share/keyrings/moobfs-archive-keyring.pgp` with the new key (`docs/operations.md`); until
they do, `apt update` refuses the repository's new `InRelease`.

## Consequences

- No manual signing step: a version is published by a pull request with its index inputs and
  expected hashes; the deploy signs.
- The repository's first Actions secret, in the `github-pages` environment;
  `docs/security-operations.md` §1 records it.
- Every deploy of the site needs the key and rebuilds every published version; a missing or
  wrong key stops the site's deploy, not only the apt repository's.
- The signature changes at every deploy (a new `InRelease` over the same `Release`); apt accepts
  that, since `Release` and its date do not change.
