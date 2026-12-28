# Security operations

Date: 2026-10-26 (journal [0205](history/0205-security-operations.md)). Status: documented;
the access table was read from the GitHub API on that date. This page covers what
`SECURITY.md` does not: who can change what, what to do when something other than a reported
vulnerability goes wrong, which advisories concern the project and what it is built from. It
follows the OSTIF security best-practices guide (chapters 2 to 7; see `docs/references.md`).
Reporting a vulnerability is in [SECURITY.md](../SECURITY.md).

## 1. Access

The repository is hosted by the Studio Moob organization on GitHub. Nothing below is a setting
of that organization; the project changes only what belongs to its own repository and site.

| What | State on 2026-10-26 |
| --- | --- |
| Admin on the repository | The three owners of the hosting organization, by inheritance from the organization role; one of them is the maintainer. No direct collaborators on the repository. The external reviewer who reported GHSA-95h9-j7c2-gcw6, GHSA-756j-cgwq-gvwm and GHSA-6xf4-r246-92r6 (2026-10-27) is a collaborator on those three advisories and on their temporary private forks until publication; the forks are to be deleted after publication. *Re-read 2026-12-21 (journal 0364):* the same reviewer is listed as a collaborator on five advisories, these three and GHSA-3wx4-fh9w-2v66 and GHSA-4gr9-rvgr-44qj, all published on 2026-10-28; no temporary private fork remains. No team has access and no invitation is pending. |
| Review routing | `CODEOWNERS` routes every path to the maintainer; no approval count is required (`GOVERNANCE.md`). |
| `main` branch | Pull requests and the checks `Tools and sanitizers`, `Native Linux VM` and `Layer suite under KASAN/lockdep` are required. Force pushes and deletion are disabled. Administrators can bypass the classic protection; signed commits are not required. Since 2026-10-28 a repository ruleset `main` repeats these rules with no bypass and allows only merge commits (journal 0217), so that OpenSSF Scorecard can read the protection with the default token (journal 0225). Since 2026-10-30 the ruleset also blocks a merge that adds a CodeQL alert of high or critical security severity or of error severity (journal 0240). Both the classic protection and the ruleset also require the branch to be up to date with `main` and review conversations resolved, and dismiss stale approvals (read on 2026-12-21, journal 0364; not listed here before). |
| Releases | Immutable since 2026-10-30: a published release's assets cannot be changed and its tag cannot be moved or deleted (journal 0240). |
| Web commits | Commits made in the GitHub web interface must carry a `Signed-off-by` line since 2026-10-30 (journal 0240), as the DCO requires of every commit. |
| Actions secrets | Since 2026-12-18, one environment secret: `APT_SIGNING_KEY` in the `github-pages` environment, the apt repository's signing key, passed only to the step of `.github/workflows/pages.yml` that runs `scripts/apt-site.sh` (ADR-0055, journal 0352). No repository or organization secret; every other workflow uses the job's `GITHUB_TOKEN` only. |
| Deploy keys | None. |
| PyPI | Since 2026-12-22 (ADR-0059, journal 0359): the project `moobfs` (<https://pypi.org/project/moobfs/>) is owned by one PyPI account, `studiomoob`, the maintainer's, with two-factor authentication on (its e-mail address is not public and is written nowhere here); no other owner or maintainer. Its one Trusted Publisher is GitHub: owner `studiomoob`, repository `llmoobfs`, workflow `pypi.yml`, environment `pypi`; no API token exists. The GitHub environment `pypi` accepts deployments only from tags matching `py-v*` (a tag rule, no branch rule), administrators cannot bypass it (`can_admins_bypass: false`), it has no required reviewer and holds no secret. The repository tag ruleset "py-v tags" (id 30235284) on `refs/tags/py-v*`, active with no bypass actor, forbids updating and deleting those tags; creating one needs push access (the three admins). Each file is published with a PEP 740 attestation tied to that workflow. |
| Site | The `github-pages` environment, deployed from `main` by `.github/workflows/pages.yml` with an OIDC token (`id-token: write`). Its deployment branches must be `main` only, since it holds `APT_SIGNING_KEY` (ADR-0055). Since 2026-12-22 administrators cannot bypass the environment's protection rules (GitHub's `can_admins_bypass` set to off by the maintainer's decision, journal 0365; it was on when read on 2026-12-21, journal 0364). |
| Actions settings | Read on 2026-12-21 (journal 0364): the default `GITHUB_TOKEN` is read-only and workflows cannot approve pull requests; the setting allows any action, and pinning by full commit SHA is enforced by `scripts/check-pins.sh` in CI, not by GitHub's SHA-pinning setting. No Actions variable, no repository webhook, no self-hosted runner registered on the repository; no Dependabot or Codespaces secret. |
| GitHub Apps | Organization installations, listed because they reach this repository (read on 2026-12-21, journal 0364; not listed here before). The Claude GitHub App is installed, since 2026-12-22, for selected repositories only, this one (the maintainer's decision, journal 0365; `repository_selection: selected` read back with `gh api orgs/studiomoob/installations`; before, all of the organization's repositories), with write access to contents, pull requests, issues, discussions, checks, Actions, workflows and repository hooks. Three other organization apps (Xcode Cloud, Cursor, RISE RISC-V runners) are installed on selected repositories; whether this one is among them cannot be read with a user token, and no workflow of this repository uses them. No app is a bypass actor of the ruleset `main`, so none can change `main` without a pull request and the required checks. |
| Private vulnerability reporting | Enabled. |
| Secret scanning and push protection | Enabled. |
| Dependabot | Alerts enabled; version updates for actions by `.github/dependabot.yml`; automatic security-fix pull requests enabled on 2026-10-26 (journal 0205). |
| apt repository key | Since 2026-12-18, one OpenPGP key (Ed25519, signing only, no passphrase, two-year expiry, fingerprint `9E7C 26DD B007 8065 631E  1C12 A5AC 86C1 E837 AE98`) signs the apt repository's index at each deploy of the site; it exists only as the environment secret `APT_SIGNING_KEY` above, with no other copy (ADR-0055, journal 0352). The key of 2026-11-17 (`35E6 715F 0D27 D8FA CD84  56C2 9491 8AEE 2850 F202`, ADR-0041) is retired: its passphrase was lost; not known to be compromised. Rotation and loss: `docs/apt-repository.md`. |
| Outside GitHub | The maintainer's own kernel.org account and patch-signing key, used for upstream kernel patches, not for this repository. The dedicated benchmark host is reached by an SSH key the maintainer holds; CI has no access to it, and its address is not published. |

Re-read this table when an owner, a collaborator, a secret, a key or a protection rule changes,
and in any case before a tag ([tag-checklist.md](tag-checklist.md), step 7). Read it again with `gh api repos/studiomoob/llmoobfs/collaborators`,
`.../actions/secrets`, `.../keys`, `.../branches/main/protection`, `.../rulesets`,
`.../environments` and `.../immutable-releases`; the PyPI side on the project's page and the
account's publishing settings.
*Re-read on 2026-11-16 (journal 0297), after the tag `v0.6.0-experimental` rather than before
it:* unchanged. Three admins by inheritance from the organization and no direct or outside
collaborator; no Actions secret; no deploy key; the classic protection of `main` with the same
three required checks, no force push or deletion, administrators not enforced; the ruleset `main`
active with no bypass actor (deletion, non-fast-forward, pull request, required checks, code
scanning); immutable releases on; the `github-pages` environment only; private vulnerability
reporting, secret scanning, push protection and Dependabot security updates enabled.
*Re-read on 2026-11-17 (journal 0300), before the tag `v0.6.1-experimental`:* unchanged, item by
item as on 2026-11-16.
*Re-read on 2026-11-17 at 13:52 (journal 0301), before the tag `v0.6.2-experimental`:*
unchanged; still no Actions secret, which ADR-0041 keeps so (the apt key is offline).
*Re-read on 2026-12-18 at 08:15 (journal 0351), before the tag `v0.7.0-experimental`:*
unchanged. Three admins by inheritance and no direct or outside collaborator; no Actions secret;
no deploy key; the classic protection of `main` with the same three required checks, no force
push or deletion, administrators not enforced; the ruleset `main` active with no bypass actor
(deletion, non-fast-forward, pull request, required checks, code scanning); immutable releases
on; web commit sign-off required; the `github-pages` environment only; private vulnerability
reporting, secret scanning, push protection, Dependabot alerts and security updates enabled.
*Changed on 2026-12-18 (journal 0352, ADR-0055):* the apt signing key moved from the maintainer's
machine to the environment secret `APT_SIGNING_KEY` of `github-pages`, the repository's first
Actions secret. Read back on 2026-12-18 with `gh api
repos/studiomoob/llmoobfs/environments/github-pages` (deployments only from `main`, by a custom
branch policy) and `.../environments/github-pages/secrets` (one secret, `APT_SIGNING_KEY`, set at
16:19 UTC).
*Re-read on 2026-12-21 at 14:06 (journal 0364), for security roadmap S22, not before a tag:*
the three admins by inheritance, no direct or outside collaborator, no team, no pending
invitation, no deploy key; no repository, organization, Dependabot or Codespaces secret and no
variable; one environment, `github-pages`, with one secret (`APT_SIGNING_KEY`, set 2026-12-18)
and a custom branch policy `main`; the classic protection and the ruleset `main` as in the row
above; immutable releases, web commit sign-off, private vulnerability reporting, secret
scanning, push protection, Dependabot alerts and security updates on. Not in the table until
this date: the organization's GitHub Apps that reach the repository, the Actions settings, the
environment's administrator bypass and the up-to-date and conversation rules of `main` (rows
above). Also `GOVERNANCE.md` said administrators retain a bypass; the ruleset has no bypass
actor, so it now says so. The `pypi` environment of ADR-0059 does not exist yet.
*Changed on 2026-12-22 (journal 0359, ADR-0059):* the Python library is published on PyPI as
`moobfs` (0.1.0, from the tag `py-v0.1.0`), and the table gained the PyPI row above, which
replaces the planned-change note of 2026-12-18 (ADR-0059 item 9). Read back with `gh api
repos/studiomoob/llmoobfs/environments/pypi`, `.../environments/pypi/deployment-branch-policies`,
`.../environments/pypi/secrets` (`total_count` 0) and `.../rulesets/30235284`. The number of
Actions secrets did not change: one, `APT_SIGNING_KEY`.
*Changed on 2026-12-28 (journal 0387):* `moobfs` 0.1.1 was published from the tag `py-v0.1.1` by
the same environment and workflow; it fixes
[GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj).
*Re-read on 2026-12-22 at 14:45 (journal 0365), before the tag `v0.8.0-experimental`, to be
repeated on the day of the tag:* the three admins by inheritance (`collaborators`: three, role
admin; `affiliation=direct`: none) and three organization admins; no repository secret, no deploy
key; the classic protection of `main` with the three required checks, up to date and conversation
resolution required, force pushes and deletion off, administrators not enforced; two active
rulesets with no bypass actor, `main` (deletion, non-fast-forward, pull request, required checks,
code scanning) and `py-v tags` (update, deletion); two environments, neither with an
administrator bypass: `github-pages` (branch `main`, one secret `APT_SIGNING_KEY`) and `pypi`
(tags `py-v*`, no secret); immutable releases on; the four organization apps on selected
repositories, the Claude GitHub App among them since 2026-12-22. Matches the table.

*Re-read on 2026-12-25 at 08:55 (journal 0365), on the day of the tag:* the same answers as on
2026-12-22, item by item: three admins by inheritance and none direct, three organization admins,
no repository secret, no deploy key, no webhook, no pending invitation; the classic protection of
`main` unchanged; the rulesets `main` and `py-v tags` active with no bypass actor; `github-pages`
(one secret `APT_SIGNING_KEY`) and `pypi` (no secret) with no administrator bypass; immutable
releases on; the four organization apps on selected repositories. Matches the table.

## 2. Incidents

An incident is anything that may have let someone change the code, the history, the site or a
tag, or read what they should not: a compromised account or token, a malicious pull request,
dependency or action, a leaked secret, a tampered tag or a defaced site. A vulnerability in the
code itself follows `SECURITY.md` instead.

Steps, in order, by the maintainer (there is one; a second person with access helps when
available):

1. **Contain.** Revoke what may be compromised: GitHub sessions and personal tokens, SSH keys,
   the patch-signing key if it is involved. Disable the affected workflow (`gh workflow disable`)
   if an action is suspected. If a workflow, an action or an admin account of the repository may
   have run in the `github-pages` environment, treat the apt signing key as stolen: delete the
   secret `APT_SIGNING_KEY` and rotate the key (`docs/apt-repository.md`, ADR-0055). Do not delete evidence: no force-push, no history rewrite.
2. **Record privately.** Open a draft security advisory in the repository and keep the timeline
   there until it can be public.
3. **Triage.** What could have been changed or read, since when. Compare `main` and every tag
   with an independent clone (`git fsck`, `git log --all`, tag targets against the commits named
   in `CHANGELOG.md`), the action pins with `scripts/check-pins.sh`, the site with its source on
   `main`.
4. **Remediate.** Revert through a pull request with the usual checks. A tampered tag is not
   moved silently: a new tag is made and the old one is named as bad in the release notes and
   `CHANGELOG.md`.
5. **Tell people.** Those who may have used what was affected: a public advisory, a note in the
   README's status, the release page, and the projects or upstream lists involved.
6. **Close.** A journal entry in `docs/history/` with what happened, the cause, the fix and the
   evidence, and an update of section 1 if access changed.

## 3. Advisories that concern the project

| Source | Why |
| --- | --- |
| [linux-cve-announce](https://lore.kernel.org/linux-cve-announce/) | CVEs assigned by the kernel CNA, for `fs/overlayfs`, `fs/` and the VFS the layer stacks on, and for the kernels the harness pins |
| [Debian security tracker](https://security-tracker.debian.org/tracker/source-package/linux), source package `linux` | The Debian 6.12 kernels of `make vm-test` and the CI |
| Dependabot alerts and Scorecard results of the repository | Pinned actions and the Python packages of `vm/kasan-requirements.txt` |
| [SQLite security page](https://www.sqlite.org/cves.html) | The optional SQLite extension (`sqlite/`) links the system's `libsqlite3` |

Subscribing to the first two is the maintainer's action; this list does not claim it is done.

## 4. Third-party components

The kernel module depends only on the kernel it is built against. Everything else below is a
tool, a test or an optional client.

| Component | Where | How it is fixed |
| --- | --- | --- |
| Linux headers, Debian 6.12.111, 6.12.113, 6.12.115, 6.12.122, 7.3.3 and 7.3.4, Ubuntu 7.0.0-43; upstream 6.12.116, 7.0.14, 7.3.3 and 7.3.4 for KASAN | `vm/Dockerfile`, `vm/run.sh`, `.github/workflows/kasan.yml` | Exact package versions and an image digest |
| Kernel packages of Arch 7.3.9-arch1-1, Fedora 45 7.3.9-300.fc45 and Tumbleweed 7.3.10-1-default, and each distribution's image (ADR-0060) | `vm/distro-kernel.sh` | SHA-256 of each package (Fedora's are unsigned Koji copies, so the hash is the only check), image digests; the weekly drift job reads today's mirrors, unpinned, and builds only |
| Debian `trixie-slim` and its packages (gcc, make, libc, QEMU, busybox, e2fsprogs, btrfs-progs, xfsprogs, dmsetup, acl, git, sqlite3, libsqlite3-dev) | `vm/Dockerfile`, `vm/install-test/Dockerfile` | Base image by digest; packages from that release |
| `fsx` and `log-writes`, vendored from fstests | `tests/third_party/` | Upstream commit in each `UPSTREAM` file |
| fstests with the project's patch | `vm/fstests/` | Tag `v2026.09.22`, cloned by hand as `vm/fstests/README.md` says |
| syzkaller | `vm/syzkaller-local.sh` | A local checkout given by `SYZ=`; the revision of each run is in its journal |
| virtme-ng and its Python dependencies | `vm/kasan-requirements.txt` | Version and SHA-256 (`pip --require-hashes`) |
| GitHub Actions | `.github/workflows/` | Full commit SHA with a version comment, every one; `scripts/check-pins.sh` in CI refuses any other form since journal 0384. The archived SLSA generator, which had to be referenced by its release tag, was replaced by `actions/attest` pinned by SHA ([ADR-0062](decisions/0062-release-provenance-after-slsa-generator.md), accepted 2026-12-28) |
| `libsqlite3` ≥ 3.38 | optional `sqlite/` extension | The system's library |

**SBOM.** GitHub exports an SPDX SBOM from the dependency graph
(`gh api repos/studiomoob/llmoobfs/dependency-graph/sbom`, or Insights → Dependency graph →
Export SBOM). On 2026-10-26 it listed 19 packages: the pinned actions and the Python packages of
`vm/kasan-requirements.txt`. It does not see the kernel headers, the Debian packages or the
vendored code; the table above is the complete list.

**Release assets.** From the first tag after 2026-10-28, `.github/workflows/release.yml` attaches
to each `v*-experimental` pre-release a source archive of the tag, its SHA-256, a Sigstore bundle
and SLSA provenance (journal 0225). Since journal 0284 the release is created as a draft, the four
assets are attached to the draft, and the last job publishes it: the repository has immutable
releases, so a published release takes no new asset. The workflow was rehearsed in a fork on
2026-11-12 (journal 0288). The commands below accepted the assets of `v0.6.0-experimental`, the
first release made this way, on 2026-11-16 (journal 0297), and those of every tag since.

The provenance asset `llmoobfs-<tag>.intoto.jsonl` comes in two forms
([ADR-0062](decisions/0062-release-provenance-after-slsa-generator.md), journal 0384):

- **Up to `v0.8.0-experimental`**: made by `slsa-framework/slsa-github-generator` v2.1.0 (now
  archived), a Sigstore bundle of an SLSA v0.2 provenance statement signed by the generator's
  reusable workflow. These releases are immutable and keep it.
- **From the first tag after 2026-12-28**: a GitHub artifact attestation made by `actions/attest`
  (pinned by SHA) in `release.yml`'s archive job, an SLSA v1 provenance statement signed by
  `release.yml`'s own identity, stored in GitHub's attestations API and the public transparency
  log; the asset is that Sigstore bundle as one JSON line. GitHub states SLSA Build Level 2 for
  attestations made in the build workflow, below the generator's Level 3 (the ADR gives the
  reason and the variant that would reach Level 3). Before publishing, the workflow's last job
  downloads the draft's assets and runs `sha256sum -c` and the offline `gh attestation verify`
  below; a failure leaves the draft unpublished. As of 2026-12-28 no tag has run this form; the
  next tag is its first run.

`sh scripts/verify-release.sh <tag>` runs every check below that has its tool installed, picks
the provenance form from the predicate, and then requires each verifier to refuse a copy of the
archive with one byte appended (and, for attestations, another tag as source ref); it installs
nothing, reports a missing tool as `MISSING` and fails. By hand, for any tag:

```sh
sha256sum -c llmoobfs-<tag>.tar.gz.sha256
python -m pip install sigstore
python -m sigstore verify github llmoobfs-<tag>.tar.gz --bundle llmoobfs-<tag>.tar.gz.sigstore.json \
    --repository studiomoob/llmoobfs --ref refs/tags/<tag>
gh release verify <tag> -R studiomoob/llmoobfs          # GitHub's attestation of the immutable release
```

The provenance, for a tag after `v0.8.0-experimental` (commands checked with GitHub CLI 2.89.0):

```sh
gh attestation verify llmoobfs-<tag>.tar.gz --repo studiomoob/llmoobfs \
    --signer-workflow studiomoob/llmoobfs/.github/workflows/release.yml \
    --source-ref refs/tags/<tag> --deny-self-hosted-runners
# offline, from the release asset instead of the attestations API:
gh attestation verify llmoobfs-<tag>.tar.gz --bundle llmoobfs-<tag>.intoto.jsonl --repo studiomoob/llmoobfs \
    --signer-workflow studiomoob/llmoobfs/.github/workflows/release.yml \
    --source-ref refs/tags/<tag> --deny-self-hosted-runners
```

The provenance, for `v0.8.0-experimental` and older (as before; `slsa-verifier` is no longer
actively maintained, and its successor `slsa-framework/verifier` keeps the binary name):

```sh
slsa-verifier verify-artifact llmoobfs-<tag>.tar.gz --provenance-path llmoobfs-<tag>.intoto.jsonl \
    --source-uri github.com/studiomoob/llmoobfs --source-tag <tag>
# or with gh alone, offline, pinned to the generator's exact identity (accepted v0.8.0-experimental
# on 2026-12-28, journal 0384):
gh attestation verify llmoobfs-<tag>.tar.gz --bundle llmoobfs-<tag>.intoto.jsonl --repo studiomoob/llmoobfs \
    --predicate-type https://slsa.dev/provenance/v0.2 \
    --cert-identity https://github.com/slsa-framework/slsa-github-generator/.github/workflows/generator_generic_slsa3.yml@refs/tags/v2.1.0 \
    --source-ref refs/tags/<tag> --deny-self-hosted-runners
```

The tags before that date have no such assets; their source is the tag itself.

**Reproducible build** of the `.ko` (roadmap item S10, [journal 0236](history/0236-reproducible-module-build.md)):
`make repro-test` (`scripts/repro-ko.sh`) builds the unsigned module twice for each listed
kernel, in two clean `debian:trixie-slim` containers pinned by digest that differ in build path,
user, host name, time zone, umask and time, and requires byte-identical results; the two
experimental `.deb` packages are compared the same way. The unsigned module is the reproducible
artifact: a signature depends on the key that made it (DKMS signs with the host's own key), and
removing it gives the unsigned module back. The hashes of each commit are those the command
prints; the ones recorded for the commit of journal 0236 are in that journal.

## 5. When to raise the security effort

From chapter 7 of the guide, applied here. Any of these is a moment to ask for an outside review
or audit again, and to tell the organizations already contacted that the project's status
changed:

- a first release that is not a source snapshot, or a UAPI declared stable;
- a client running MoobFS outside a test VM, or a second independent client;
- index persistence or any on-disk format change;
- a new third-party library linked into the module or the tools;
- any use of cryptography (none today; encryption is left to the lower filesystem, ADR-0007).
