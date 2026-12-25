# 0365 — v0.8.0-experimental: the release commit, prepared before the campaign; the tag and the release

Started: 2026-12-21, 17:37 Brasília time. Ended: 2026-12-21, 17:45 Brasília time (read from
`date`). Status: **done: the tag `v0.8.0-experimental` exists, its release is published and verified
(section "The tag and the release", added 2026-12-25, 12:00).** The markers were filled on
2026-12-25 (section "The campaign's result filled in").
Written by Claude Code (an AI assistant, a subagent of the coordinating session) for the
maintainer. Effort recorded: calendar time, about 8 minutes. Estimated effort: S.

## Goal

Steps 4 to 6 and 8 of `docs/tag-checklist.md` for `v0.8.0-experimental`, the stage-3 tag named by
the maintainer on 2026-12-21 (journal 0363, decision 1), done as journal 0351 did them for
`v0.7.0-experimental`, minus everything that only becomes true after the 72-hour campaign of
ADR-0051. Branch `claudiofp/v0.8.0-release`, from `origin/claudiofp/b57-matrix` (`90532484`, pull
request 251, which merges before the tag and carries the Arch and RPM recipes). Step 3, the module
version, is already done on `main` (`MODULE_VERSION("0.8.0")`, journal 0363); `layer/`,
`include/` and the UAPI are not touched.

## Decisions

- **Tag date.** Journal 0363 gives no expected date: the campaign has not started, and its length
  depends on the replay, which must finish (ADR-0051, note of 2026-12-21). Every date of the tag
  is the placeholder `TODO(v0.8.0): tag date`, not a guessed date. `CITATION.cff` needs a valid
  date to stay a valid CFF file, so its `date-released` is the preparation date, 2026-12-21, with
  a `TODO(v0.8.0): tag date` comment line above it.
- **Tests on the tag commit (maintainer's decision, 2026-12-22).** The full VM suite and the full
  local KASAN/lockdep suite run on the release commit before the campaign ends count for the tag
  commit when the two differ only in documents (the markers filled, the journey milestone, the
  journal): no file under `layer/`, `include/`, `tools/`, `common/`, `vm/` or the build changes
  between them, checked with `git diff --stat` and named in this journal. Any other change
  between them runs both suites again on the tag commit.
- **ADR-0058 accepted (maintainer's decision, 2026-12-22).** The file-manager integrations are on
  `main` since pull request 247, tested in a VM and packaged; the ADR had no open question. Its
  status line, the changelog entry, the journal index and `python/README.md` say accepted.
- **`github-pages`: no administrator bypass (maintainer's decision, 2026-12-22).** The environment
  holds `APT_SIGNING_KEY` and deploys only from `main`; with `can_admins_bypass` on, an
  administrator's account or token could deploy from another branch and use the key. Set to off
  with `gh api -X PUT repos/studiomoob/llmoobfs/environments/github-pages` (body
  `can_admins_bypass: false`, the custom branch policy kept); read back on 2026-12-22:
  `can_admins_bypass: false`, branch policy `main`, protection rule `branch_policy`.
  `docs/security-operations.md` §1 updated (journal 0364 finding 3).
- **Claude GitHub App on this repository only (maintainer's decision, 2026-12-22).** The
  maintainer changed the organization installation from all repositories to selected ones,
  `llmoobfs` only, in the organization's settings (13:38 Brasília time); read back with `gh api
  orgs/studiomoob/installations`: `claude selected`. The list of selected repositories cannot be
  read with the maintainer's CLI token. A pending request of the app for more permissions was
  left unapproved. `docs/security-operations.md` §1 updated (journal 0364 finding).
- **RPM channels after the tag (maintainer's decisions, 2026-12-22).** Publication on COPR
  (`studiomoob/moobfs`, Fedora 45) and OBS (`home:studiomoob:moobfs`, Tumbleweed) is approved for
  after the tag, created in the maintainer's browser (no API token or password handed to the
  assistant), each followed by an install test from the real channel in a VM before any
  announcement. The checks and settings are a dated note on ADR-0056 (served packages checked by
  file digests, not byte for byte; COPR signs packages only; Fedora 45 only; no automatic
  rebuilds or deletions; the SELinux rule not shipped). The accounts, all named `studiomoob`
  and held by the maintainer, exist since 2026-12-22: Fedora (with two-factor authentication)
  with COPR activated, and SUSE with OBS's `home:studiomoob`; the SUSE account has a second
  factor since 2026-12-22 14:31 (an e-mail code device, read on its MFA page; an authenticator
  app is the stronger choice and is recommended). The AUR's registration was closed (HTTP 503, "temporarily
  closed"), so the Arch package waits for it.
- **Wording.** The surfaces name `v0.8.0-experimental` as the latest tag and the first tag of
  stage 3, as journal 0351 wrote the surfaces before its tag (the tagged files cannot change
  later). What depends on the campaign (no open report, coverage plateau, finished replay) and on
  the tests of the tagged commit (full `make vm-test`, full `vm/kasan-local.sh`) is not stated:
  each place holds `TODO(v0.8.0): campaign result` or `TODO(v0.8.0): tests on the tag commit`.
- **Support.** ADR-0049 item 6 makes the latest stage-3 tag supported with `main`. `SECURITY.md`
  gets a `v0.8.0-experimental` row marked supported, its introduction says the rule applies since
  this tag, and the README's limitations line says the same in both languages. The
  `v0.7.0-experimental` row stays as it was (not supported).
- **Arch recipe: not bumped in this commit.** `packaging/arch/PKGBUILD` pins the release asset
  `llmoobfs-<tag>.tar.gz` by the SHA-256 the release publishes. That hash cannot exist before the
  tag, and the PKGBUILD cannot pin the archive of the tree that contains it (the archive's bytes
  depend on the PKGBUILD). ADR-0057 decision 5 already orders the update after the tag: download
  and verify the release's assets, then set `pkgver`, `pkgrel=1` and `sha256sums`, regenerate
  `.SRCINFO`, build twice with `scripts/build-arch.sh` and run `make arch-test`. A placeholder hash
  would also break `make arch` and `make arch-test` on this commit. So `pkgver=0.7.0`, its source
  and its hash stay; the Arch update is a follow-up commit after the tag (step 6 below). This
  narrows journal 0363's decision 1, which listed the Arch recipe version in the release commit.
  Journal 0351 had no release-tarball pin to follow: the Arch and RPM recipes came after it
  (journals 0355, 0356).
- **RPM spec: bumped on `main` by pull request 251, not here.** `packaging/rpm/moobfs.spec` takes
  its source from `git archive` of a revision, with no pin, and `scripts/build-rpms.sh` refuses a
  spec whose `Version` differs from the revision's `MODULE_VERSION`. With `layer/main.c` at `0.8.0`
  since journal 0363 and the spec at `0.7.0`, `make rpm-test` would stop at that check. This
  branch first carried the bump (`Version: 0.8.0`, a `%changelog` entry, `vm/rpm-test/guest.sh`'s
  `V` at `0.8.0`); the same bump went into the matrix branch, where `make rpm-test` passed on
  Tumbleweed and Fedora 45 with it (journal 0360), and entered `main` with pull request 251. On the
  rebase of 2026-12-22 onto that `main`, this commit's copy of the bump was dropped in favour of
  `main`'s, whose changelog line names pull request 250 and journal 0363; the release commit no
  longer touches either file.
- **Debian packages: nothing to change.** `packaging/debian/moobfs-dkms.dkms.in` and `rules` take
  the version from `MODULE_VERSION`.
- **Python library: not bumped.** Journal 0351 did not change `python/`, and ADR-0059 gives the
  library its own version and `py-v*` tags. `python/README.md` says the library was tested with
  the module `0.7.0`; that is a statement of a test, left until the library is tested with
  `0.8.0`.
- **Packages and apt repository**: a separate decision, as for `v0.7.0-experimental`;
  `docs/apt-repository.md`, `site/apt/` and the sentences on the published packages are not
  changed.
- **Not done here**, each listed as a step below: the access table of `docs/security-operations.md`
  §1 (checklist step 7, read-only `gh api` calls; this step made no call to GitHub), the journey
  milestone of the tag in `scripts/site-journey.py` (its text is the campaign's result), and the
  pre-push checks of the test host.

## Changes

- `CHANGELOG.md`: section `v0.8.0-experimental — TODO(v0.8.0): tag date` with a summary above the
  former "Unreleased" entries (the E14 entries, ADR-0059, the matrix rows of ADR-0060, the RPM and
  Arch recipes, the apt key, the campaign preparation); an empty "Unreleased" stays on top.
- `CITATION.cff`: `version: "v0.8.0-experimental"`; `date-released` as in Decisions.
- `CONTRIBUTING.md`: the latest tag.
- `README.md`, `README.pt-BR.md`: the status box names `v0.8.0-experimental`, the first tag of
  stage 3, and moves stage 2 to `v0.6.0-experimental`; the stage-3 bullet gets a marker for its
  heading and a dated update; the limitations name the supported tag and the tag with every fix.
- `SECURITY.md`: supported-versions introduction, the `main` row, a `v0.8.0-experimental` row.
- `docs/status.md`, `docs/status.pt-BR.md`: the latest tag, `v0.7.0-experimental` joins the
  earlier tags as the last of stage 2, the E14 update of 2026-12-21 points to the new tag, and a
  dated update for the tag with its markers.
- `docs/faq.md` and `site/faq.html` (by `python3 scripts/site-faq.py`).
- `docs/compatibility.md` §5: an entry for the new tag, the UAPI addition stated
  (`MOOB_QUERY2_F_SCOPED`, `MOOB_FLAG_QUERY_SCOPED`; earlier commands unchanged).
- `site/index.html`, `site/guide.html`, `site/plan.html`; the `site/pt/` pages name no latest tag.
- `scripts/site-journey.py`: the milestone of 2026-12-20 no longer says E14 is not in a tag; then
  `python3 scripts/site-journey.py .` (`site/journey.html`, `site/pt/journey.html`).
- `ROADMAP.md`: E14's row names the tag; a dated update on the release commit.
- `docs/security-roadmap.md`: the note of 2026-12-21 (dated, outside the current-state section)
  names the tag.
- `packaging/rpm/moobfs.spec`, `vm/rpm-test/guest.sh`: version `0.8.0`, already on `main` (pull
  request 251); see above.
- `docs/retired-claims.txt`: the old "latest tag", "only `main` is supported" and "not yet in a
  tag" sentences.
- `docs/history/README.md`: this journal in the index.

## Markers to fill after the campaign

`git grep -n 'TODO(v0.8.0)'` lists them; it must print nothing before the tag. At this commit:

| Marker | Where | Filled with |
| --- | --- | --- |
| `TODO(v0.8.0): tag date` | `CHANGELOG.md` (section heading); `CITATION.cff` (comment; set `date-released`); `README.md` and `README.pt-BR.md` (status box, limitations); `SECURITY.md` (row); `docs/status.md` and `docs/status.pt-BR.md` (latest tag, update heading); `docs/faq.md` (§1, §15); `docs/compatibility.md` §5 (entry); `site/index.html` | the date the tag is cut, `YYYY-MM-DD` |
| `TODO(v0.8.0): campaign result` | `CHANGELOG.md`; `README.md` and `README.pt-BR.md` (status box, stage-3 update); `SECURITY.md` (row); `docs/status.md` and `docs/status.pt-BR.md` (latest tag, update); `docs/faq.md` (§1, §15); `site/index.html`; `ROADMAP.md` | the campaign's facts from journal 0363: dates, hours of fuzzing, open reports (none), the coverage plateau, the replay finished, the snapshot's revision |
| `TODO(v0.8.0): tests on the tag commit` | `CHANGELOG.md`; `docs/status.md`, `docs/status.pt-BR.md` | the full `MOOB_VM_KVM=1 make vm-test` and `sh vm/kasan-local.sh` results on the commit to be tagged; filled on 2026-12-23 with the runs on `b1acb82e` |
| `TODO(v0.8.0): "met" once the campaign passes` | `README.md`, `README.pt-BR.md` (stage-3 bullet heading; "cumprida" in Portuguese) | the heading changed from "in progress" to "met" with the date |

After filling them: `python3 scripts/site-faq.py`, add the replaced wording to
`docs/retired-claims.txt` if any sentence is retired, and the checks of step 8.

## Remaining tag steps

1. The campaign of journal 0363 (snapshot of the merged `main`, 72 hours of fuzzing, the replay
   finished, no open report, coverage plateau) and its result in journal 0363.
2. The full `MOOB_VM_KVM=1 make vm-test` and the full `sh vm/kasan-local.sh` on this commit (or
   its rebased successor), on the test host (checklist step 2).
3. The markers above filled; the journey milestone of the tag added to `scripts/site-journey.py`
   in both languages and `site/journey.html` regenerated.
4. The access table of `docs/security-operations.md` §1 re-read with its `gh api` GET calls and a
   dated note (checklist step 7); the pre-push checks of the test host (step 8).
5. The maintainer's tag decision; his sign-off (`sign-batch.sh`), the pull request with its
   required checks, merge, then the annotated tag on the merge commit, the release and its
   verification (checklist steps 9 to 13).
6. After the tag, ADR-0057 decision 5: `packaging/arch/PKGBUILD` to `pkgver=0.8.0`, `pkgrel=1`
   and the release's verified SHA-256, `.SRCINFO` regenerated, two builds with
   `scripts/build-arch.sh`, `make arch-test`; with it, the comment of `vm/arch-test/guest.sh` and
   the consequence in ADR-0060 that describe the test-only override while the PKGBUILD's tag
   predates the Arch row (a tag with the row no longer needs it).
7. Packages of `0.8.0` (apt, COPR, OBS, AUR) as separate decisions; the Zenodo check (step 14).

## Evidence

Local checks on the Mac, on the working tree before the commit, all passed:
`sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`; its first run found "not yet in a
tag" in the 2026-12-20 milestone of `scripts/site-journey.py`, changed in this commit),
`python3 scripts/check-site.py .` (14 pages), `python3 scripts/site-faq.py --check`,
`sh scripts/check-matrix-page.sh` (`MATRIX_PAGE_OK`), `sh scripts/check-pins.sh` (`PINS_OK`),
`make lint` (rc 0; 51 requirements), `sh -n vm/rpm-test/guest.sh` and `git diff --check`.

Not run: `rpmspec`/`rpmbuild` on the changed spec and `makepkg --printsrcinfo` (none of them is
installed on this Mac, and nothing was installed); `make rpm-test`, `make arch-test`, the VM
suite and the KASAN suite (no VM run in this step); the pre-push checks of the test host.

Test host, 2026-12-22, on the release commit `1609444c` (worktree `~/rel080`; CPUs 0-3 under
`taskset` and the shared VM lock, while the campaign ran on CPUs 4-7):

- `sh vm/kasan-local.sh`, full: **passed**, 11:04:34 to 15:03:55 Brasília time (calendar time,
  3 h 59 min), rc 0, `MOOBFS_KASAN_PASS: layer suite under KASAN, UBSAN and lockdep with no
  kernel diagnostics`, with `MOOBFS_LAYER_PASS`, `MOOBFS_FORMS_PASS` and `MOOBFS_ACCEPTANCE_PASS`;
  no `BUG:`, `WARNING:` or lockdep report in the console. The commits added on the branch since
  `1609444c` change documents only, so by the decision above this run counts for the tag commit
  if the branch's later commits stay documents only.
- `make vm-test`, full: **failed before any test**, rc 2 after 23 s (11:04:11 to 11:04:34),
  because Debian's mirrors no longer serve the pinned 6.12 kernels (journal 0366); it was also
  started without `MOOB_VM_KVM=1`. It is to be run again, with KVM, on the release branch rebased
  on the merge of pull request 252.

*Run again on 2026-12-22 and 23, after pull request 252 (journal 0366) merged and the branch was
rebased on it (`main` at `6c787484`; the branch's diff against `main` identical before and after,
checked with `git diff`):* pull request 252 changed `vm/` and test harnesses, not only documents,
so by the decision above the KASAN run on `1609444c` no longer counts for the tag; both suites
were run on the rebased commit `b1acb82e` (worktree `~/rel080`, same host, CPUs and lock):

- `MOOB_VM_KVM=1 make vm-test`, full, default kernel 6.12.111 from the snapshot: **passed**, rc 0,
  19:52:46 to 20:15:13 (1347 s), `MOOBFS_VM_PASS`, `MOOBFS_ACCEPTANCE_PASS`,
  `MOOBFS_LAYER_PASS`, no `MOOBFS_VM_FAIL`.
- `sh vm/kasan-local.sh`, full: **passed**, rc 0, 2026-12-22 20:15:13 to 2026-12-23 00:00:45
  (13532 s), `MOOBFS_KASAN_PASS: layer suite under KASAN, UBSAN and lockdep with no kernel
  diagnostics`; no `BUG:`, `WARNING:` or `KASAN:` line in its log.

The commits after `b1acb82e` on this branch are to change documents only, so these runs count
for the tag commit (log `~/rel080b-tests.log`).

## The campaign's result filled in (2026-12-25, added before the tag)

The campaign of journal 0363 passed on 2026-12-25 (its section "Result"): 72 hours of fuzzing on
`main-4a01a26f` with no open report, 0.0 % coverage growth over the last 24 hours and a finished
replay of 1,164 programs. Remaining tag step 1 is done. On 2026-12-25 at 08:29 Brasília time, on the
release branch at `1127c908`:

- **Markers** (remaining step 3): every marker of the table above filled by `fill-todos.py`, a
  script kept outside the repository, from a parameter file with the campaign's numbers. It refuses
  any outcome but a clean one and checks again that `layer/` and `include/` equal the snapshot's.
  The tag date is 2026-12-25 everywhere, `CITATION.cff`'s `date-released` included, and its comment
  line is gone; the old stage-3 headings ("in progress", "em andamento") are in
  `docs/retired-claims.txt`; `site/faq.html` regenerated. `git grep -n 'TODO(v0.8.0)' -- .
  ':(exclude)docs/history'` prints nothing.
- **Journey milestone** (remaining step 3): 2026-12-25, in both languages, in
  `scripts/site-journey.py`, its "Updated" date set to 2026-12-25;
  `python3 scripts/site-journey.py .` regenerated `site/journey.html`, `site/pt/journey.html` and
  the other journey pages, whose date changed.
- Journal 0363's result section and status line, a dated note in ADR-0051 and the journal index.
- **Tests on the tag commit** (Decisions, 2026-12-22): `git diff --stat b1acb82e` on the working
  tree lists 28 files, all documents: `CHANGELOG.md`, `CITATION.cff`, `README.md`,
  `README.pt-BR.md`, `ROADMAP.md`, `SECURITY.md`, `docs/compatibility.md`,
  `docs/decisions/0051-continuous-syzkaller-campaign.md`, `docs/faq.md`,
  `docs/history/0363-stage3-campaign-on-main.md`, `docs/history/0365-v0-8-0-release-preparation.md`,
  `docs/history/README.md`, `docs/retired-claims.txt`, `docs/status.md`, `docs/status.pt-BR.md`,
  `scripts/site-journey.py` and 12 pages under `site/`. No file under `layer/`, `include/`,
  `tools/`, `common/`, `vm/` or the build changed, so the full VM suite and the full KASAN/lockdep
  suite run on `b1acb82e` count for the tag commit, if nothing else enters the branch before the
  tag.
- **Checks** on the Mac, after the changes: `python3 scripts/site-faq.py --check`,
  `sh scripts/check-retired-claims.sh`, `python3 scripts/check-site.py .`,
  `sh scripts/check-matrix-page.sh`, `git diff --check`, `make lint` and `sh scripts/check-pins.sh`
  (`PINS_OK`) all passed.
- **Status page, by hand:** the "Sanitizers and fuzzing" row of `scripts/site-journey.py` names
  the campaign in both languages; the site was regenerated and `check-site.py` passed again.
- **Pre-push checks of the test host** (checklist step 8), on a clone of `b2d0edba`: `make lint`
  rc 0, and the CI's clang build with AddressSanitizer and UndefinedBehaviorSanitizer
  (`make test CC=clang BUILD=build/asan`, with the CI's `CFLAGS` and `LDFLAGS`) rc 0. A first
  attempt on a `git archive` copy failed for reasons of the copy, not of the code: `make lint`
  lists its files with `git ls-files`, and a loop of single-file clang links missed the tools'
  other objects.
- **Access table** (step 4) re-read on 2026-12-25 at 08:55, the day of the tag: it matches
  (`docs/security-operations.md` §1).

Reviewed by the maintainer's AI assistant (Claude Code), which ran the scripts and the checks; the
wording goes to the maintainer in the release pull request.

## Next step (before the tag)

Remaining tag steps 5 to 7: the maintainer's approval, the sign-off, the pull request, the merge,
the tag and its verification, the Arch recipe, the packages.

*Note, 2026-12-25 (sign-off before the push):* the maintainer's sign-off rewrote the branch's
commit identifiers; the trees did not change. The release commit on which the full VM suite and the
full KASAN/lockdep suite passed, written `b1acb82e` above, is `f71b543b` on GitHub, with the same
tree `040c3df7dab2`; `1127c908` is `071354ea` and `b2d0edba` is `722568bb`. The current-state
pages (`CHANGELOG.md`, `docs/status.md`, `docs/status.pt-BR.md`) name `f71b543b`.

## The tag and the release (2026-12-25, added after the tag)

With the maintainer's agreement for each publishing step (times Brasília):

- Sign-off by the maintainer, then pull request #255 (`claudiofp/v0.8.0-release`), opened at
  08:42 on `e4c09e1e`. The sign-off rewrote the branch's commit identifiers, not its trees: the
  tested release commit `b1acb82e` became `f71b543b`, and a commit before the push made the
  current-state pages name `f71b543b` (dated note above). All 24 checks passed on `e4c09e1e` by
  09:02, the KASAN/lockdep jobs (Debian 6.12, 7.0.14, 7.3.3, 7.3.4) among them. Merged with a merge
  commit at 11:48 as `ca430f88` (parents `6c787484` and `e4c09e1e`), the merge call pinned to the
  checked head; the merge commit's tree equals `e4c09e1e`'s.
- Tests on the tag commit (Decisions, 2026-12-22): between `f71b543b` and `ca430f88` only
  documents, `scripts/site-journey.py` and `site/` differ; `git diff 4a01a26f ca430f88 -- layer/
  include/` is empty (ADR-0051 item 1).
- The annotated tag `v0.8.0-experimental` on `ca430f88`, pushed at 11:49 by the maintainer's AI
  assistant (Claude Code) with the maintainer's approval, from a script that refuses unless
  `origin/main` is that merge commit, the tag does not exist and the module says `0.8.0`.
- The release workflow, run `51802301398`: `Source archive, signature and pre-release`, the SLSA
  generator (`upload-assets` skipped, as configured) and `Attach the provenance and publish`
  succeeded; the pre-release was published at 11:50 (immutable) with
  `llmoobfs-v0.8.0-experimental.tar.gz`, its `.sha256`, its `.sigstore.json` and
  `llmoobfs-v0.8.0-experimental.intoto.jsonl`:
  <https://github.com/studiomoob/llmoobfs/releases/tag/v0.8.0-experimental>.
- Verification (checklist step 11), the four assets downloaded from the release, on the test host
  in a throwaway `python:3.13-slim` container pinned by digest: `sha256sum -c`: `OK`
  (`9b93b573...`); `python -m sigstore verify github ... --repository studiomoob/llmoobfs --ref
  refs/tags/v0.8.0-experimental`, sigstore 4.6.0: `OK`; `slsa-verifier verify-artifact ...
  --source-uri github.com/studiomoob/llmoobfs --source-tag v0.8.0-experimental`, slsa-verifier
  v2.7.1, downloaded from its release and checked against a pinned SHA-256 before use: `PASSED:
  SLSA verification passed`, built at commit `ca430f88`; the archive's `layer/main.c` has
  `MODULE_VERSION("0.8.0")`.
- The tag was cut on the day the changelog, `CITATION.cff` and `SECURITY.md` give, 2026-12-25.
- Release notes: the release's generic text was replaced at about 11:55 by the notes of this tag;
  the assets did not change.
- Issue #195 (checklist step 12): not yet; the maintainer edits the body.
- Zenodo (checklist step 14): not checked yet.

Not done yet: the Arch recipe of ADR-0057 decision 5; the packages of 0.8.0 (apt, COPR, OBS, AUR)
as separate decisions; issue #195; Zenodo.

## Next step (after the tag)

Remaining tag step 6, the Arch recipe on the release's verified SHA-256 (`pkgver=0.8.0`,
`pkgrel=1`, `.SRCINFO`, two builds with `scripts/build-arch.sh`, `make arch-test`); then step 7,
the packages of `0.8.0` as separate decisions (apt, COPR and OBS approved on 2026-12-22, each with
an install test from the real channel in a VM before any announcement; AUR when its registration
reopens).
