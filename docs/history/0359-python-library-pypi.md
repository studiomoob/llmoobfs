# 0359 — The Python library on PyPI: ADR-0059 (accepted), the Trusted Publishing workflow, the local build check, the first publication (`moobfs` 0.1.0)

Started: 2026-12-18, 16:01 Brasília time. Ended: 2026-12-22, 13:47 Brasília time, the upload of
`moobfs` 0.1.0 to PyPI (16:47:36 UTC); this record closed at 14:06 the same day (read from
`date`). Status: **done: `moobfs` 0.1.0 is published on PyPI**
(<https://pypi.org/project/moobfs/0.1.0/>) by the workflow `pypi.yml` from the tag `py-v0.1.0`
on `main` (`cdc1df79`, the merge of PR 251), with PEP 740 attestations; an install from PyPI
in a fresh environment is not verified yet (see "Limitations"). *Dated note, 2026-12-27
(journal 0377):* that install and the attestations' verification were done on 2026-12-22, as the
bullet "Checked on 2026-12-22 on the test host" below records; only a rebuild from the tag
compared with PyPI's files is not done. ADR-0059 is accepted
(2026-12-18; it read "proposed" before). *Status until 2026-12-22:* in progress, prepared on
branch `claudiofp/b57-pypi` (merged with the batch in PR 251), with no PyPI account, publisher,
environment or upload, and the workflow never run on GitHub. Written by Claude Code (an AI
assistant, a subagent of the session) for the maintainer; the publication section below names
which steps were the maintainer's and which the assistant's. Effort recorded: calendar time.
Estimated effort: S (ADR-0059).

## Goal

The maintainer decided on 2026-12-18 to publish the Python library `moobfs` (`python/`) on PyPI.
Prepare it locally: the decision record, a publishing workflow, the package's metadata and
README, a build check on the test host, and the maintainer's PyPI-side steps. No push, no
GitHub or PyPI write, no upload to TestPyPI.

## Decisions (ADR-0059, accepted on 2026-12-18)

- Trusted Publishing (OIDC) from `.github/workflows/pypi.yml`, publish job in an environment
  `pypi` limited to `py-v*` tags, with `id-token: write` on that job only; no API token, no
  stored secret. Rejected: an API token in a secret (a long-lived credential), `twine upload`
  from the maintainer's machine (no CI identity, no attestation), publishing from `release.yml`
  (couples the versions and puts PyPI's OIDC into the release workflow).
- A separate tag `py-v<version>`, not `v*-experimental`: the library keeps its own SemVer and
  PyPI refuses an existing version, so a module release would fail or republish an unchanged
  library. The build job requires the tag, `pyproject.toml` and `__version__` to agree.
- Build in the workflow with `build`, `twine` and their dependencies pinned by SHA-256
  (`python/release-requirements.txt`, from `pip-compile --generate-hashes` in `python:3.12-slim`)
  and setuptools from `python/build-requirements.txt`, `--no-isolation`, `SOURCE_DATE_EPOCH` =
  the tag's commit time; two builds that must be equal byte for byte.
- PEP 740 attestations through the action's default, stated explicitly.
- Versions: the library's own `0.y.z`; its README states the module version it was tested with
  (`0.7.0`) and that older modules are served by the fallbacks, untested per release. First
  version `0.1.0`, never published before.
- The package promises: experimental, Linux only for file operations, works without the module
  (the walk gives the same answers, slower), the module needed for indexed queries.
- Incident handling: remove the publisher, secure the account, disable the workflow; yank (not
  delete) affected versions; a new version; an advisory with the files' SHA-256.
- The access table gets a PyPI row only when the steps are done; a planned-change note now.

## Findings during the work

- The library is not in the `.deb` packages: `moobfs-tools` holds the C tools and their manual
  pages only (`packaging/debian/rules`). The PyPI package is its first binary distribution.
- **The sdist was not reproducible.** The first double build (setuptools 84.2.1, build 1.6.1,
  `SOURCE_DATE_EPOCH` set) gave the same wheel (`2d451260…`) but two different sdists
  (`add2b958…`, `c2e0bee4…`): the gzip header held the build time (bytes 4–7 differed), and the
  tar members held each copied file's own time and the builder's uid 1000. Fixed with
  `scripts/sdist-normalize.py` (members sorted, times `SOURCE_DATE_EPOCH`, owner 0 with no names,
  modes 0644/0755, gzip header time `SOURCE_DATE_EPOCH` and no file name), run on each sdist
  after the build; the wheel needs nothing (its members already carry `SOURCE_DATE_EPOCH`).
- The sdist had `tests/test_*.py` (setuptools' default) but not the helpers they import
  (`forms_equal.py`, `kernel_equal.py`, `mcp_mounted.py`), so the tests could not run from it.
  `python/MANIFEST.in` grafts `tests/` and excludes bytecode.
- The README's relative link (`../docs/client-contract.md`) would be broken on PyPI; links are
  absolute now. The README example was first written with an integer time; the library takes an
  aware `datetime` for a `time` order, and the example was corrected before the check ran it.
- actionlint's shellcheck flagged an `ls | wc -l` and then `-f` on globs in the first draft of the
  workflow; replaced by an exact comparison of the two expected file names.

## Changes

- `docs/decisions/0059-python-library-on-pypi.md`: the proposal. `docs/decisions/0023-…`: a
  dated note on item 1 pointing to it.
- `.github/workflows/pypi.yml`: jobs `build` (version agreement, pinned tools, double build and
  comparison, `twine check --strict`, the wheel installed in a fresh venv and the tests run
  against it, artifact upload) and `publish` (environment `pypi`, `id-token: write`,
  `actions/download-artifact` and `pypa/gh-action-pypi-publish` v1.14.3 pinned by SHA,
  `attestations: true`, `print-hash: true`).
- `python/release-requirements.txt` (new, hash-pinned), `python/MANIFEST.in` (new),
  `scripts/sdist-normalize.py` (new).
- `python/pyproject.toml`: project URLs (Homepage, Source, Issues, Documentation, Changelog),
  keywords, classifiers (audience, `3 :: Only`, Python 3.9 to 3.14, where the tests passed, topics).
  Version unchanged, `0.1.0`.
- `python/README.md`: a new opening for the PyPI page (status, Linux only, works without the
  module, module version tested, install, a short example run in the check below), the
  `mcp-name:` marker as an HTML comment, absolute links; the "Not on PyPI" sentence removed and
  the duplicated requirements paragraph folded into the opening.
- `docs/security-operations.md` §1: a planned-change note. `docs/public-surfaces.md`: rows for
  the library's README and metadata, the environment `pypi` and the PyPI project, all marked
  planned. `CHANGELOG.md` (Unreleased), `docs/references.md` (`## §96`), this journal and
  its index line. `ROADMAP.md` is not touched (other agents edit it).

## Evidence

All on the test host (the Mac mini, Debian, x86_64), in containers, under `~/b57pypi` only;
nothing installed on the coordinator's machine. Sources copied from the working tree of this
branch; `SOURCE_DATE_EPOCH=1797618757` (the commit time of `4c6ba877`, the branch's base).

- Pins: `pip-compile --generate-hashes` of `build` and `twine` in `python:3.12-slim`
  (`python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`, Python
  3.12.16) gave build 1.6.1, twine 7.0.0 and 27 dependencies; installed with `--require-hashes
  --only-binary :all:` together with setuptools 84.2.1 from `python/build-requirements.txt`.
- Build check (`python:3.12-slim`, uid 1000), the workflow's commands by hand: two builds from
  fresh copies three seconds apart, each sdist normalized. Final run (16:26), both builds:

  ```
  8f22a9298893c751a5ac55d8167589405b35fd3556752bd8e0fdefb3c3bde789  moobfs-0.1.0-py3-none-any.whl
  bdf260a76dcf062cb31e5fb7219bb1160ee764c2da940504e8952a59cf7ccb9c  moobfs-0.1.0.tar.gz
  ```

  equal (`REPRO_SAME`). `twine check --strict`: PASSED for both. The wheel installed with
  `--no-index --no-deps` in a fresh venv and imported from `/tmp` (`0.1.0`, from the venv's
  `site-packages`); the README's example ran there without the module and printed
  `note-1.json`; `MOOBFS_TEST_INSTALLED=1 python -m unittest discover -s python/tests`: 83
  tests, OK, 16 skipped (kernel, root, LangGraph, MCP and C-compiler cases). These hashes are for
  that `SOURCE_DATE_EPOCH`; a tag on another commit gives other bytes.
- Before the normalization (first run, about 16:07): wheel `2d451260…` twice, sdist `add2b958…` and
  `c2e0bee4…` (see "Findings").
- Python versions: the same wheel (previous metadata, before the 3.14 classifier) installed in
  `python:3.9-slim` (3.9.25), `3.10-slim` (3.10.22), `3.11-slim` (3.11.18), `3.13-slim` (3.13.18)
  and `3.14-slim` (3.14.11), as uid 1000: import OK and 83 tests OK, 16 skipped, on each. The
  classifiers list 3.9 to 3.14 from this.
- Locally (no install): `actionlint .github/workflows/pypi.yml` clean (actionlint over all
  workflows reports only an existing SC2012 note in `fuzz.yml`); `sh scripts/check-pins.sh`:
  `PINS_OK`; `make lint`: exit 0; `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`;
  `git diff --cached --check`: clean.
- `make pylib-test` was not run on the coordinator's machine (it makes a venv and installs
  setuptools there, which this task forbids); the container check above runs the same tests
  against an installed wheel.
- Context7 (MCP tool, three questions): Warehouse docs (pending publishers do not reserve a name),
  PyPI docs (`id-token: write`, environment `pypi`, attestations by default), Warehouse
  attestation docs (PEP 740), MCP registry (`mcp-name:` format). The action's inputs were read
  from its `action.yml` at the pinned commit with `gh api` (read only).

## The first publication (2026-12-22)

The steps of "Next steps" below, done on 2026-12-22 (Brasília time), and what was read back.

- **Step 1, the PyPI account (the maintainer).** The maintainer created the account `studiomoob`
  (its e-mail address is not public and is written nowhere in the repository) and turned on
  two-factor authentication.
- **Step 2, the pending publisher (the assistant, at the maintainer's request).** Registered on
  that account: project `moobfs`, owner `studiomoob`, repository `llmoobfs`, workflow `pypi.yml`,
  environment `pypi`. Claude Code filled in the form in the maintainer's signed-in browser through
  Orca's computer-use tool and submitted it; PyPI answered "Registered a new pending publisher to
  create the project 'moobfs'".
- **Step 3, GitHub (the assistant, with the maintainer's approval, through `gh api`).** The
  environment `pypi`: deployment rule of type tag, pattern `py-v*` only, no branch rule;
  `can_admins_bypass: false`; no secret (environment secrets `total_count` 0). A repository tag
  ruleset "py-v tags" (id 30235284) on `refs/tags/py-v*`, active, with the rules `update` and
  `deletion` and no bypass actor: a `py-v*` tag, once pushed, cannot be moved or deleted. No
  required reviewer (ADR-0059, open decision 2). Creating a `py-v*` tag is not restricted beyond
  push access (the three organization owners).
- **Step 4, the tag and the run.** The annotated tag `py-v0.1.0` ("moobfs 0.1.0 (Python
  library)") on `main`'s merge commit `cdc1df79` (the merge of PR 251, which brought
  `pypi.yml` to `main`), pushed at 13:46. Workflow run 51113898588 of `.github/workflows/pypi.yml`:
  both jobs succeeded, "Build, check and test the distributions" and "Publish to PyPI (Trusted
  Publishing)". The build job found the tag's version, `pyproject.toml` and `__version__` all
  `0.1.0`; the step comparing the two builds passed (equal bytes); `twine check --strict` passed.
  `SOURCE_DATE_EPOCH` is the tag commit's time (2026-12-22 11:01:46 -03:00), not the base commit
  of the local check of 2026-12-18, so the hashes differ from those under "Evidence".
- **PyPI.** <https://pypi.org/project/moobfs/0.1.0/> holds two files, with the SHA-256 the run
  printed:

  ```
  49be6198b6887c1ac7ec841cc2bfe8b270f8af37f9d5de59aeb8509c0c174029  moobfs-0.1.0-py3-none-any.whl   (uploaded 16:47:35 UTC)
  aab244a456769d2868fc3c54b58fbdcec3b566bd5732c4726b20fd0c029d86d2  moobfs-0.1.0.tar.gz            (uploaded 16:47:36 UTC)
  ```

  `https://pypi.org/integrity/moobfs/0.1.0/<file>/provenance` answers HTTP 200 for both files,
  with PEP 740 publish attestations (predicate type `https://docs.pypi.org/attestations/publish/v1`).
  The first upload created the project, so the pending publisher became the project's Trusted
  Publisher; the account `studiomoob` is its only owner.
- **Step 5 (the assistant, this record):** the PyPI row of `docs/security-operations.md` §1
  replaces its planned-change note; ADR-0059 gains a dated note; the public surfaces say the
  library is on PyPI (`pip install moobfs`) in both languages where they have two (READMEs,
  status pages, `python/README.md`, `ROADMAP.md` C5, the site's plan page,
  `docs/public-surfaces.md`), and `docs/retired-claims.txt` lists the wordings that stopped being
  true; `CHANGELOG.md` in the `v0.8.0-experimental` section. The references' section number is
  96 on `main` (journal 0360), as written. Made on the local branch `claudiofp/v0.8.0-release`, not
  pushed.

Which steps were whose: the account, its 2FA and every approval were the maintainer's; the
pending publisher's form, the environment, the ruleset and these records were the assistant's
(Claude Code). The assistant also created the annotated tag and pushed it, after the maintainer
approved that step; the tag carries the maintainer's identity as tagger (the local git identity).

## Limitations

- The workflow has not run: no tag was pushed, the environment does not exist, and the publish
  job cannot be tried without PyPI. actionlint and shellcheck read it; the build job's commands
  were run by hand in the container, not by Actions on `ubuntu-24.04` (same Python minor, 3.12).
- Reproducibility is shown between two builds on one host. Bytes equal across hosts are not
  promised: the gzip stream depends on the zlib in use.
- The tests ran without the module (the walk and the unit tests); the kernel-backed paths
  (`kernel_equal.py`, `mcp_mounted.py`) need a mounted layer in a VM and were not run here. The
  test helpers compile no C in `python:*-slim` (no compiler), so `test_uapi` skipped there.
- A pending publisher does not reserve the name `moobfs`: until the first upload anyone can take
  it.
- *Note of 2026-12-22:* the first and last items above held until the publication. Since then
  the workflow has run once on GitHub (run 51113898588, both jobs green) and the name is taken by
  the project. Still not verified: an install of `moobfs` from PyPI in a fresh environment (the
  coordinator's machine installs nothing, and no container or VM ran it yet), and
  `pypi-attestations verify pypi` on the published files; only the provenance endpoints' HTTP 200
  and their predicate type were read. The double build compared two builds of one runner, not a
  rebuild elsewhere against PyPI's hashes.

- Checked on 2026-12-22 on the test host, in a clean `python:3.13-slim` container (CPUs 0-3, no VM):
  `pip download` of `moobfs==0.1.0` gave the wheel `49be6198…4029` and the sdist `aab244a4…86d2`,
  the hashes the run printed; the wheel installed in a fresh venv and `import moobfs` reported
  `0.1.0`; `python -m pypi_attestations verify pypi --repository
  https://github.com/studiomoob/llmoobfs` printed `OK` for both files. Not done: a rebuild from
  the tag compared with PyPI's files (the run's own double build compared equal).

## Next steps

*Done on 2026-12-22* (section "The first publication" above): steps 1 to 5 below. What is left:

- *Done on 2026-12-22 except the optional rebuild (noted 2026-12-27, journal 0377; see "Checked
  on 2026-12-22 on the test host"):* install `moobfs==0.1.0` from PyPI in a fresh container on the test host (for example
  `python:3.12-slim`, as uid 1000), check `moobfs.__version__` and run the README's example;
  verify the attestations with `pypi-attestations verify pypi` against the repository identity;
  optionally rebuild the wheel from `py-v0.1.0` with the pinned tools and compare it with
  `49be6198…`.
- The next library release: a new version in `pyproject.toml` and `__init__.py` in the same pull
  request, its CHANGELOG entry and a new `py-v*` tag (ADR-0059, "Consequences").
- The MCP registry listing of `moobfs.mcp` (ADR-0059, open decision 3), a later step.

The steps as written on 2026-12-18. The maintainer's steps, in this order, after ADR-0059 is accepted and this branch is merged
(the workflow must be on `main` before the tag; the tag is made from `main`):

1. **PyPI account.** Register at <https://pypi.org/account/register/> with an e-mail address of
   the maintainer's choice (written nowhere in the repository), verify it, and turn on
   two-factor authentication (a security key, or a TOTP app) under Account settings; save the
   recovery codes offline. PyPI requires 2FA before it lets an account publish.
2. **Pending publisher.** Account → Publishing (<https://pypi.org/manage/account/publishing/>),
   "Add a new pending publisher", GitHub tab: PyPI project name `moobfs`; owner `studiomoob`;
   repository name `llmoobfs`; workflow name `pypi.yml`; environment name `pypi`. It does **not**
   reserve the name; it becomes a normal publisher on its first use and is invalidated if
   someone else creates `moobfs` first.
3. **GitHub environment `pypi`.** Repository Settings → Environments → New environment `pypi`;
   Deployment branches and tags → "Selected branches and tags" → add a rule of type **Tag** with
   the pattern `py-v*` (and no branch rule); no secret. Optional: a required reviewer (the
   maintainer), so each publication waits for an approval; and a tag ruleset forbidding update
   and deletion of `py-v*`. Read back with `gh api
   repos/studiomoob/llmoobfs/environments/pypi` and `.../environments/pypi/deployment-branch-policies`.
4. **The first publication.** On an up-to-date `main` where `python/pyproject.toml` and
   `python/src/moobfs/__init__.py` say `0.1.0`: `git tag -a py-v0.1.0 -m 'moobfs 0.1.0 (Python
   library)'` and `git push origin py-v0.1.0`; watch the
   run (`gh run watch`), check <https://pypi.org/project/moobfs/0.1.0/> shows the two files with
   attestations ("Provenance"), and compare the printed SHA-256 with the double build's.
5. Then, in the same unit of work: the PyPI row of the access table, the public surfaces moved
   from planned to current, `docs/retired-claims.txt` for wordings that stop being true, the
   section number of `## §96`, and this journal closed.

Can the name be reserved before the first upload? **No.** A pending publisher does not reserve
it; only a first upload creates the project. To hold it sooner, the first tag must be pushed
soon after step 2, or a first version uploaded by hand (ADR-0059, alternative 4, not proposed).

Open decisions: answered by the maintainer on 2026-12-18 (ADR-0059, "Open decisions"): `py-v0.1.0` soon after the PyPI steps, no upload by hand; no required reviewer; a tag ruleset for `py-v*`; the MCP registry name left for the listing; first version `0.1.0`. ADR-0059 accepted the same day.
