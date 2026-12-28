# The apt repository

Date: 2026-11-17 ([ADR-0041](decisions/0041-signed-apt-repository-on-pages.md), journal
[0301](history/0301-signed-apt-repository.md)); key custody changed on 2026-12-18
([ADR-0055](decisions/0055-apt-index-signed-at-deploy.md), journal
[0352](history/0352-apt-key-as-environment-secret.md)). Status: **published since 2026-11-17
(journal [0302](history/0302-apt-repository-published.md)), with `0.6.2` the first version;
`0.7.0` added by journal 0352, published by the first deploy after its merge, the first signed
with the new key; `0.8.0` (seven packages, with `python3-moobfs` and the file-manager packages of
ADR-0058) added by journal 0380, published by the deploy of 2026-12-28 after its merge. Key fingerprint since 2026-12-18:
`9E7C 26DD B007 8065 631E  1C12 A5AC 86C1 E837 AE98`.** The key of 2026-11-17 (`35E6 715F 0D27 D8FA CD84  56C2 9491 8AEE 2850
F202`) is retired: its passphrase is lost; it is not known to be compromised. This page is the
procedure; the user's side is in `docs/operations.md`.

## What it is

A Debian repository at `https://studiomoob.github.io/llmoobfs/apt/`, suite `experimental`,
component `main`, architecture `amd64` (the architecture-independent `moobfs-dkms` is listed
under it). Its index, `dists/experimental/InRelease`, is signed at each deploy of the site by
`scripts/apt-site.sh`, with one OpenPGP key held only as the secret `APT_SIGNING_KEY` of the
`github-pages` environment (ADR-0055). The repository commits only text: the public key, the
index's inputs (`Release`, `Packages`), the expected package hashes and `site/apt/builds`. The
`.deb` files and `InRelease` are made at every deploy.

| File | Made by | Where |
| --- | --- | --- |
| `site/apt/moobfs-archive-keyring.pgp` | whoever makes the key (below) | committed |
| `site/apt/builds` | the publisher: `<version> <tag> <snapshot>` per version | committed |
| `site/apt/expected` | the publisher: the `<sha256> <file>` lines of two agreeing builds | committed |
| `dists/experimental/main/binary-amd64/Packages`, `Release` | `scripts/apt-index.sh` | committed |
| `dists/experimental/InRelease` | `scripts/apt-site.sh` at deploy, with `APT_SIGNING_KEY` | never committed |
| `pool/main/m/moobfs/*.deb` | `scripts/apt-site.sh` at deploy, from the tags | never committed |

## The key (once, and at each rotation)

On a trusted machine, in a temporary GnuPG home that is deleted at the end; no passphrase, no
backup (ADR-0055):

```sh
export GNUPGHOME=$(mktemp -d)
gpg --batch --passphrase '' --quick-gen-key 'MoobFS apt repository' ed25519 sign 2y
FPR=$(gpg --list-keys --with-colons 'MoobFS apt repository' | awk -F: '/^fpr/ { print $10; exit }')
gpg --export "$FPR" >site/apt/moobfs-archive-keyring.pgp
gpg --export-secret-keys --armor "$FPR" | gh secret set APT_SIGNING_KEY --env github-pages
gpgconf --kill all; rm -rf "$GNUPGHOME"; unset GNUPGHOME
```

The `github-pages` environment must accept deployments from `main` only. The fingerprint goes
into `SECURITY.md`, `docs/security-operations.md` §1, `docs/operations.md`, this page and
`vm/apt-test/live.sh`, in the same pull request as the public key.

## Publishing a version

1. **Two builds.** On the test host, `sh scripts/apt-debs.sh <tag> <snapshot> <dir>`; in CI, the
   `apt packages build` workflow with the same tag and snapshot (a recent
   `snapshot.debian.org` time, for example the day of the tag at `T000000Z`). Their
   `MOOBFS_APT_DEB` lines must be equal. Add them, without the `MOOBFS_APT_DEB: ` prefix, to
   `site/apt/expected`, which keeps the lines of every version that stays published.
2. **The index.** On a Linux host with apt-utils, with the packages of every version that stays
   published (each built as in step 1): `SOURCE_DATE_EPOCH=<newest tag's commit time> sh
   scripts/apt-index.sh <debs> <out>`. Copy `<out>/dists/` over `site/apt/dists/` and add the
   line to `site/apt/builds`.
3. **The pull request** with `site/apt/expected`, `Release`, `Packages` and `site/apt/builds`.
   The required checks run; after the merge, `pages.yml` runs `scripts/apt-site.sh`, which builds
   every version again from its tag, requires that the packages, `site/apt/expected` and
   `Packages` agree file by file, that `Release` hashes `Packages` and is dated the newest tag's
   commit time, and only then signs `Release` as `InRelease` and verifies it with the committed
   key. Any difference, or no key, fails the deploy of the whole site.
4. **Check from outside**: `make apt-live-test` follows the user's steps of `docs/operations.md` in
   a disposable Debian 13 VM against the published repository (journal 0303).

`scripts/apt-sign.sh` signs an index with a key in the local keyring after the same hash checks;
`make apt-test` uses it with throwaway keys, and it remains for an emergency signature by hand.

## Rotation and loss

- **Expiry (two years) or rotation.** Make a new key as above, which replaces the secret, and
  commit the new public key and fingerprint on every surface; users fetch the key again (the
  guide says so).
- **Lost secret** (the environment deleted, access lost): a rotation.
- **Stolen key** (a leaked log, a compromised workflow, action or admin): a rotation, plus a
  security advisory naming the old fingerprint.
- **The key of 2026-11-17** was retired on 2026-12-18 (passphrase lost, ADR-0055); it cannot be
  revoked, since a revocation needs the key. Users replace it as `docs/operations.md` says.

## Limits

- Whoever can run a job in the `github-pages` environment on `main` can sign (ADR-0055, "Threats
  and trade-off").
- No `Valid-Until`: an old signed index can be served again by someone who controls the network
  path; HTTPS to GitHub Pages narrows it (ADR-0041).
- Tested as an apt client on Debian 13 amd64 only (`make apt-test`).
- A deploy builds every published version, so it gets slower as versions are added; old versions
  can be dropped from `site/apt/builds` and the index when they are no longer needed.
