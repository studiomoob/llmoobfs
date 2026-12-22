# ADR-0059 — The Python library `moobfs` on PyPI, by Trusted Publishing from a tag-only workflow

Date: 2026-12-18. Status: **accepted** on 2026-12-18 by the maintainer, with the answers to the
open decisions below (journal 0359). The status line first read "proposed" on the same day. The maintainer decided on 2026-12-18 that
the library is to be published on PyPI; this ADR proposes how. Nothing is published: the
workflow is written and checked locally, the PyPI account, the pending publisher and the GitHub
environment do not exist yet. Replaces the distribution clause of
[ADR-0023](0023-python-client-library.md) item 1 ("not published on PyPI until the distribution
gates of `docs/distribution-strategy.md` §8"); the rest of ADR-0023 stands. User space only:
nothing under `layer/`, `include/`, the UAPI or the format changes. Estimated effort: **S**
(hours) for this proposal, the workflow and the local build check; **S** for the maintainer's
PyPI-side steps and the first publication once accepted. Estimates, not labor time.

Numbering: `main` ends at ADR-0055 and other local branches use numbers up to ADR-0058, so this
proposal takes 0059. The number is confirmed when the batch is integrated.

*Note of 2026-12-22 (journal 0359):* implemented and in use. The sentence above that the PyPI
account, the pending publisher and the GitHub environment "do not exist yet" was true on
2026-12-18. On 2026-12-22 the maintainer's PyPI account `studiomoob` (with 2FA), the pending
publisher (project `moobfs`, owner `studiomoob`, repository `llmoobfs`, workflow `pypi.yml`,
environment `pypi`), the environment `pypi` (tags `py-v*` only, no administrator bypass, no
secret) and a tag ruleset forbidding update and deletion of `py-v*` (decision 2 below) were made,
and the tag `py-v0.1.0` on `cdc1df79` published `moobfs` 0.1.0
(<https://pypi.org/project/moobfs/0.1.0/>, run 51113898588) with PEP 740 attestations; the
first upload turned the pending publisher into the project's Trusted Publisher. The PyPI row of
`docs/security-operations.md` §1 (item 9) replaces its planned-change note. The number 0059 is
the one on `main`.

## Context

- The library (`python/`, package `moobfs`, LGPL-2.1-or-later, standard library only, Python
  3.9 or later, extras `langgraph` and `mcp`) is installed today from a clone
  (`pip install ./python`, `make pylib-test`). It is not in the `.deb` packages: `moobfs-tools`
  carries the C tools and their manual pages only (`packaging/debian/rules`).
- The name `moobfs` is free on PyPI (HTTP 404 from `https://pypi.org/pypi/moobfs/json`, read on
  2026-12-18).
- PyPI's Trusted Publishing lets a GitHub Actions job exchange its OIDC token for a short-lived
  upload token, for one project, one repository, one workflow file and optionally one
  environment, configured on PyPI. A "pending" publisher creates the project on its first use;
  it **does not reserve the name**: until the first upload anyone may create the project, and the
  pending publisher is then invalidated (PyPI documentation, read through Context7 on
  2026-12-18).
- `pypa/gh-action-pypi-publish` needs `id-token: write` on the job, recommends an environment
  (PyPI's documentation names it `pypi`), and by default (`attestations: true`) signs and uploads
  a PEP 740 publish attestation for every file, bound to the workflow's identity; PyPI verifies
  it at upload against the configured Trusted Publisher.
- The repository's actions are pinned by commit SHA; since ADR-0055 it holds one environment
  secret, `APT_SIGNING_KEY` in `github-pages` (`docs/security-operations.md` §1). The source
  releases (`v*-experimental`) are signed with Sigstore and carry SLSA provenance
  (`.github/workflows/release.yml`).
- The library is at `0.1.0`; the module was released as `0.7.0` (`v0.7.0-experimental`). The
  library detects what the kernel serves (`ENOTTY` and the like: the walk; no `QUERY3`: the value
  read from the file), so it does not need a given module version to work.

## Decision

1. **Trusted Publishing, no token.** A dedicated workflow, `.github/workflows/pypi.yml`, with two
   jobs. `build` (read-only token, no environment, no OIDC) builds, checks and tests; `publish`
   names the environment `pypi`, is the only job with `id-token: write`, downloads the built
   files and runs `pypa/gh-action-pypi-publish` pinned by SHA (v1.14.3). It checks out and runs
   no code of the repository. No API token is made on PyPI and no secret is stored in GitHub for
   PyPI.
2. **Trigger: a tag `py-v<version>` only.** Not the release tags `v*-experimental`: the library
   keeps its own versions (item 5), PyPI refuses a version it already has, and a module release
   that does not change the library would otherwise fail or publish an unchanged copy. A
   separate tag also keeps the PyPI job out of `release.yml`, whose immutable-release flow it does
   not need. The `build` job fails unless the tag's version, `version` in `pyproject.toml` and
   `moobfs.__version__` are equal. The environment `pypi` accepts deployments only from tags
   matching `py-v*` (a deployment tag rule), so the OIDC token PyPI trusts can be had only from
   such a tag.
3. **Build in the workflow, pinned and reproducible where feasible.** `python -m build
   --no-isolation` (the sdist, then the wheel from the sdist) with `build`, `twine` and every
   dependency pinned by version and SHA-256 (`python/release-requirements.txt`, made with
   `pip-compile --generate-hashes`) and the build backend pinned as for `make pylib-test`
   (`python/build-requirements.txt`, setuptools 84.2.1). `SOURCE_DATE_EPOCH` is the tag's commit
   time. The wheel is reproducible as built. setuptools writes the sdist with file times, the
   builder's uid and the current time in the gzip header, so `scripts/sdist-normalize.py`
   rewrites it (sorted members, `SOURCE_DATE_EPOCH` times, owner 0, fixed modes, fixed gzip
   header), keeping every name and content. The job builds twice from fresh copies and fails
   unless the two builds are byte for byte equal. Bytes equal across different machines are not
   promised: the gzip stream depends on the zlib in use.
4. **Checks before publishing.** `twine check --strict` on both files; the wheel installed in a
   fresh venv with `--no-index --no-deps`, imported from outside the tree, and the library's
   tests run against it (`MOOBFS_TEST_INSTALLED=1`, as `make pylib-test`). The publish action
   also runs its own metadata check (`verify-metadata`, default).
5. **Versions: the library keeps its own SemVer.** `0.y.z` while experimental: a minor bump may
   break the API, a patch does not. The library does not follow the module's numbers, since it
   also works with no module at all. Each release's `README.md` (the PyPI page) states the
   module version it was tested with (now `0.7.0`) and says that an older module is served by the
   fallbacks without being tested on every release. A library release that needs a module
   feature with no fallback must name that module version as its minimum in the same place. The
   first PyPI release is `0.1.0`, the version the library has carried since journal 0204, never
   published before.
6. **What the package promises.** Experimental (classifier "Development Status :: 3 - Alpha",
   and the first lines of its README); Linux only for anything that touches files
   ("Operating System :: POSIX :: Linux"); it works without the kernel module, with the same
   answers from the directory walk at a higher cost, and the module is needed for the indexed
   queries. It promises nothing about the module's own maturity, which the README sends to the
   status page. Python versions are listed as classifiers only where the tests passed (journal
   0359). The `mcp-name:` line the MCP registry reads (an HTML comment in the README) is in place
   for a later listing of `moobfs.mcp`; the listing itself is not part of this decision.
7. **Attestations.** PEP 740 publish attestations, on by default in the action and set
   explicitly (`attestations: true`). They prove that a file was uploaded by this repository's
   `pypi.yml` through Trusted Publishing; they do not prove the build was correct. That is what
   item 3's double build and item 4's tests are for, and anyone can rebuild the wheel from the tag
   with the same pins and compare it with PyPI's SHA-256 (printed by the action, `print-hash`).
8. **The account.** A PyPI account held by the maintainer, with two-factor authentication
   (a security key or TOTP) and its recovery codes kept by the maintainer; the e-mail address is
   the maintainer's choice and is written nowhere in the repository. The account owns the
   project; no other owner or maintainer is added. Steps in journal 0359, "Next steps".
9. **Access table.** `docs/security-operations.md` §1 gains, when the steps are done, a row for
   PyPI: the account and its 2FA, the project's owners, the Trusted Publisher (owner
   `studiomoob`, repository `llmoobfs`, workflow `pypi.yml`, environment `pypi`) and the
   environment `pypi` with its tag rule and no secret. Until then it carries a planned-change
   note. The number of Actions secrets does not change.

## Threats and handling

Whoever can push a `py-v*` tag can publish a version: today the three organization owners
(admins by inheritance). Whoever controls a merged change to `pypi.yml` or to a pinned action it
runs can publish from such a tag. A stolen PyPI session or account can upload without the
workflow and change the publishers. Mitigations: tags only, the environment's tag rule, actions
pinned by SHA, no stored token to steal, 2FA on the account, attestations that tie each file to
the workflow (a file without one, or with another identity, is a sign of a direct upload).
Optional, the maintainer's choice: a tag ruleset that forbids moving or deleting `py-v*` tags,
and a required reviewer on the environment `pypi` (a manual approval for each publication).

**A compromised account or workflow, or a bad release:**

1. *Contain:* on PyPI, remove the Trusted Publisher and revoke sessions, change the password and
   2FA, and check the project's collaborators and publishers; on GitHub, disable `pypi.yml`
   (`gh workflow disable pypi.yml`) and follow `docs/security-operations.md` §2.
2. *Yank* every affected version on PyPI (a yanked version is not chosen by a resolver unless
   pinned exactly); do not delete it, since PyPI never lets a deleted file name or version be
   used again and deletion hides the evidence.
3. *Release* a fixed version with a new number (PyPI accepts no replacement file for a version).
4. *Advise:* a GitHub security advisory naming the affected versions and the files' SHA-256,
   and the CHANGELOG; a key or token never existed, so there is nothing to rotate beyond the
   account's credentials and the publisher.

## Alternatives

1. **An API token in a repository or environment secret.** A long-lived credential to store and
   rotate, which Trusted Publishing makes unnecessary; it would also add a second secret to the
   access table. Rejected.
2. **Publishing from the maintainer's machine with `twine upload`.** No CI identity, no
   attestation, a token on a laptop, and a build no one else reruns. Rejected.
3. **Publishing from `release.yml` on `v*-experimental`.** Couples the library's version to the
   module's (see item 2) and puts `id-token: write` for PyPI into the release workflow.
   Rejected.
4. **Uploading the first version by hand to reserve the name, then Trusted Publishing.** Reserves
   the name sooner, but the first files would have no attestation and would come from a machine
   rather than the workflow. Not proposed; open decision 1.
5. **Leaving the sdist as setuptools writes it.** Simpler, but two builds of one tag differ and
   the published sdist cannot be checked against a rebuild. Rejected for a 60-line script.
6. **SLSA provenance or `actions/attest-build-provenance` for the Python files as well.** PEP 740
   attestations are what PyPI verifies and shows; a second provenance format adds a reusable
   workflow pinned by tag (as in `release.yml`) for little gain. Not now.

## Open decisions (for the maintainer)

*Decided on 2026-12-18 by the maintainer, on the assistant's recommendation:*
1. The first publication follows the maintainer's PyPI steps at once (`py-v0.1.0` soon after the
   pending publisher exists); no upload by hand.
2. No required reviewer on `pypi` (a publication needs no click besides the tag); a tag ruleset
   that blocks updating and deleting `py-v*` tags, made with the environment.
3. The MCP registry name is left for the listing, a later step; the README marker stays as
   written until then and is checked again before any listing.
4. The first version is `0.1.0`: no version was ever published, so there is nothing to mark.

The questions as first written:


1. Reserve the name before the first publication? A pending publisher does not reserve it; only
   a first upload does. Either publish `py-v0.1.0` soon after the steps, or upload a first
   version by hand (alternative 4).
2. A required reviewer on the environment `pypi`, and a tag ruleset for `py-v*`.
3. The MCP registry server name in the README marker (`io.github.studiomoob/moobfs` now): it
   must equal the `server.json` name when `moobfs.mcp` is listed, and the `io.github.studiomoob/`
   namespace needs a GitHub login with rights in that organization.
4. The first version: `0.1.0` as proposed, or a new minor (`0.2.0`) to mark the API grown since
   `0.1.0` was first written (E11 forms, `QUERY3` values).

## Consequences

- One more workflow and one more environment (`pypi`), with no secret; the access table and the
  public surfaces gain a PyPI row when it exists.
- Every library release is a `py-v*` tag on `main` with its CHANGELOG entry; the version in
  `pyproject.toml` and `__init__.py` changes in the same pull request.
- `make pylib-test` is unchanged; the workflow adds the double build and `twine check`.
- `python/release-requirements.txt` is remade when `build` or `twine` must be updated.
