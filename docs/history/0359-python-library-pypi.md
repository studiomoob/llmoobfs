# 0359 — The Python library prepared for PyPI: ADR-0059 (accepted), the Trusted Publishing workflow, the local build check

Started: 2026-12-18, 16:01 Brasília time. Ended: (in progress; see "Next steps") (read from
`date`). Status: **in progress: prepared locally on branch `claudiofp/b57-pypi`, not pushed;
ADR-0059 is accepted (2026-12-18; it read "proposed" before); no PyPI account, publisher, environment or upload exists, and the workflow
has not run on GitHub.** Written by Claude Code (an AI assistant, a subagent of the session) for
the maintainer. Effort recorded: calendar time. Estimated effort: S (ADR-0059).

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
  planned. `CHANGELOG.md` (Unreleased), `docs/references.md` (`## §TBD-pypi`), this journal and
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

## Next steps

The maintainer's steps, in this order, after ADR-0059 is accepted and this branch is merged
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
   section number of `## §TBD-pypi`, and this journal closed.

Can the name be reserved before the first upload? **No.** A pending publisher does not reserve
it; only a first upload creates the project. To hold it sooner, the first tag must be pushed
soon after step 2, or a first version uploaded by hand (ADR-0059, alternative 4, not proposed).

Open decisions: answered by the maintainer on 2026-12-18 (ADR-0059, "Open decisions"): `py-v0.1.0` soon after the PyPI steps, no upload by hand; no required reviewer; a tag ruleset for `py-v*`; the MCP registry name left for the listing; first version `0.1.0`. ADR-0059 accepted the same day.
