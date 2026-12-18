# 0345 — Batch integration of E9, fadvise, E11, property, E10, E13

Started: 2026-12-15, 08:02 Brasília time. Ended: 08:10 (both read from `date`). Estimate: S.
Calendar time, which here is about the effort. Done by a Claude Code subagent (an AI assistant)
for the maintainer; no person reviewed it yet.

*Note, 2026-12-18:* the integrated branch was merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19
Brasília time, journal 0351). Status: **done**; its "Next" items were closed by the addenda of
2026-12-15 to 2026-12-18.

## Goal

Bring the parallel work branches into the private integration branch
`claudiofp/private-integrated` (at `90184bb2`, which holds unpublished security fixes, journal
0334), locally, so the batch is ready for its final full test run once the 72-hour syzkaller
campaign (ADR-0051, journal 0327) ends on 2026-12-17 11:21. Nothing was pushed; no pull request
was opened.

## Merges

One merge commit each (`git merge --no-ff`), in this order; no source branch was changed and no
existing commit rewritten:

| Branch | Journal | References | Merge |
| --- | --- | --- | --- |
| `claudiofp/e9-linux74` (from `main`) | 0338 | §85 | `d8477f45` |
| `claudiofp/fadvise-retry` (from `main`) | 0339 | §86 | `e1f4ec7d` |
| `claudiofp/e11-library` (from `main`) | 0341 | §87 | `61f0cd4e` |
| `claudiofp/property-statement` (from `5e801cc2` of this branch) | 0342 | §88 | `d6121bd1` |
| `claudiofp/e10-plan` (from `5e801cc2` of this branch) | 0343 | §89 | `0808b649` |
| `claudiofp/agent-trials` (from `main`) | 0344 | §90 | `f34ae479` |

Conflicts and how they were resolved:

- `CHANGELOG.md` (every merge): each branch added lines at the top of "Unreleased"; both sides
  kept, the incoming lines first.
- `docs/history/README.md` (every merge): both sides kept, then the entries from 0326 on sorted by
  number (the first merge put 0338 after 0340; the sort was folded into that merge commit before
  the next merge, a local commit nobody else had).
- `docs/references.md` (every merge): each branch appended its section after the last one it
  knew; both kept, in section order.
- `docs/faq.md` §6 (agent-trials against property): one paragraph with both additions, the
  agent sandbox's Landlock finding (journal 0344) and the pointer to `docs/security-property.md`
  (journal 0342); the source list names both.
- `docs/status.pt-BR.md` (agent-trials against this branch): this branch's sentence on the
  72-hour campaign kept (the incoming one still spoke of four weekly rounds, retired by ADR-0051),
  then the incoming 2026-12-15 update paragraph. `docs/status.md` merged without a conflict and
  reads the same.
- `scripts/site-journey.py`: both milestones kept (2026-12-12 campaign criterion, 2026-12-14
  agent trials). The generated pages (`site/journey.html`, `site/status.html` and their `pt/`
  twins) were regenerated with `python3 scripts/site-journey.py .`, and `site/faq.html` with
  `python3 scripts/site-faq.py`, not merged by hand.
- Merged without conflicts and read afterwards: `ROADMAP.md` (E10's validation cell and the new
  E12 row), `README.md` and `README.pt-BR.md` (the property section and E11's lines),
  `python/src/moobfs/__init__.py`, `site/sitemap.xml`.

## After the merges

- `6cf30950`: `python/tests/forms_equal.py` gets a reduced mode for sanitizer runs, a unit check
  of its coverage and the `vm/suite.sh` switch (journal 0341, addendum of 2026-12-15).
- `2943035b`: `ROADMAP.md` E11 marks step 1 (journal 0340) and step 2 (journal 0341) done and step
  3 (measure the library's IN against an in-kernel IN on one term) next; new row E13, agent-tool
  trials (M, no layer/: path A done, journal 0344; path B, a real agent-host session, needs the
  maintainer; the sandboxes' filters on x86_64 not run). `docs/agent-trials-results.md` says
  "roadmap item E13" instead of "proposed as". Journal 0344 keeps its own words ("proposed as
  roadmap item E13, `ROADMAP.md` not edited here"); this journal is where it was added.
- A trailing blank line at the end of journal 0343 (from its branch) removed, so
  `git diff --check` is clean.

## Numbering

- Journals 0326 to 0345: one file each, indexed in order; 0338 to 0345 are this batch's.
- ADRs: unique, the last is ADR-0052; this batch adds none.
- `docs/references.md`: sections unique and in order, §85 to §90 as each branch assigned them, so
  no renumbering and no in-text "§N" change was needed; the journals cite them as merged (0338
  §85, 0339 §86, 0341 §87, 0342 §88, 0343 §89; journal 0344 cites no number, and §90 names it). One gap found, older than this
  batch: there is no §75 (the section list goes §74, §76 since `76345845`, journal 0329's commit,
  on this branch; `main` ends before it). Nothing cites a §75. Left as it is, since renumbering
  §76 to §90 would change citations in 15 files; recorded here.

## Checks run (2026-12-15, locally on macOS; nothing in a VM)

- `make lint`: passes (shellcheck, SPDX, the step-filter check, `check-requirements: 51
  requirements, 111 distinct markers claimed`).
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `python3 scripts/site-faq.py --check`: `site/faq.html matches docs/faq.md`.
- `python3 scripts/check-site.py`: `Site links valid: 14 HTML pages; ...`.
- `python3 scripts/site-journey.py .` after the last commit: no change to `site/`.
- `sh scripts/check-matrix-page.sh`: `MATRIX_PAGE_OK`.
- `cd python && python3 -m unittest discover -s tests`: 68 tests, OK, 27 skipped (Linux-only).
- `git diff --check 90184bb2`: clean.
- Relative links in the 26 Markdown files changed since `90184bb2`: 1,251 links, none broken.
- `make checkpatch` (checkpatch.pl of v6.12.116 over `layer/` and `kernel/`): exit 0. The
  `layer/` changes are E9's; nothing in `layer/` was edited here.

Not run: the full `make vm-test`, the full KASAN/lockdep suite, the reduced `forms_equal.py` in a
VM, anything on x86_64. The Mac mini is reserved for the syzkaller campaign, and this tree must
not go to the shared s390x host, since it holds the private fixes.

## Next

- After 2026-12-17 11:21, on the Mac mini: the full `make vm-test` and the full local KASAN/lockdep
  suite on this branch (the first run of `forms_equal.py`'s reduced mode, and of E9's port and the
  `PT_FADVISE` retry together with the private fixes).
- E11 on x86_64 and Linux 6.12 (journal 0341 ran only on s390x, 7.3.4).
- With the same full run: the first full-suite run of the step `sandboxquery` (journal 0346)
  together with the batch's steps, on x86_64 under KVM; until now it ran only alone
  (`MOOB_ONLY=sandboxquery`) under KASAN on s390x, Linux 7.3.4, from its own branch.
- The independent review of `forms.py`: done; its fixes passed the mounted s390x run under KASAN and were merged as a second merge of the E11 branch (journal 0341, addenda of 2026-12-15; addendum below).
- The maintainer's signatures (`sign-batch.sh`), then the batch's pull request, whose timing
  depends on the coordinated disclosure of journal 0334.

## Addendum, 2026-12-15: second merge of the E11 branch

At 11:14 Brasília time the branch `claudiofp/e11-library` was merged again, bringing the fixes
of the independent review of `forms.py` (commits c603d71b, 4d9dfbd1, 9bd224eb, 97b4f5a2,
d532e772; journal 0341). Conflicts in `CHANGELOG.md` and journal 0341 were both additions and
were resolved by keeping both sides, the reduced-mode addendum before the review addendum. The
Python unit tests pass on the merged tree. The reduced mode of `forms_equal.py` still has not
run in a VM. Done by Claude Code (an AI assistant).

## Addendum, 2026-12-15: the agent-trials correction and ADR-0053 merged

Started 11:22 Brasília time, ended 11:27 (read from `date`; calendar time, about the effort).
Done by Claude Code (an AI assistant, a subagent for the maintainer); no person reviewed it yet.

- `claudiofp/agent-trials` merged again (`56431f1d`), bringing the dated correction of journal
  0344 (commit `36957304`): a tmpfs or a `/dev/null` bind inside a domain hid files from
  `QUERY2`/`QUERY3` in its sandbox scenario only because the fixture left alice's domain in
  fallback. `bench/agent-trials/sandbox_trial.py` creates the domain directory through the layer
  as root and then calls `os.chown` and `os.chmod` on it (`fixture()`); that setattr reaches
  `moobl_index_perm_changed()`, which marks the domain as in fallback until the next mount, and
  the trial mounts once. Inferred from the code; the trial was not rerun. In a homogeneous
  domain such a mount leaves the answer whole (recorded exception R1). The correction also
  changed `docs/agent-trials-results.md`, both `agent-trials.html` pages (from
  `scripts/site-journey.py`) and `CHANGELOG.md`. One conflict, `CHANGELOG.md`, both additions:
  the correction entry placed right after the agent-trials results entry.
- `claudiofp/adr-path-lsm` merged (`ef3bc958`): ADR-0053 (accepted, option A), journal 0346,
  the rule for sandbox authors, step `sandboxquery` and `tests/sandbox_run.c`. Conflicts, all
  resolved by keeping both sides:
  - `CHANGELOG.md`: the two journal 0346 entries first, above this batch's entries.
  - `docs/history/README.md`: 0346 after 0345.
  - `docs/references.md`: §91 after §90; §85 to §91 are unique (§75 still absent, as above).
  - `docs/faq.md` question 6: one paragraph with ADR-0053's rule for sandbox authors, the
    agent-trials Landlock finding (journal 0344) and the pointer to `docs/security-property.md`
    (journal 0342); its source line lists both ADRs' documents and journals 0344 and 0346.
    `site/faq.html` regenerated with `scripts/site-faq.py`, not merged by hand.
  - `vm/build-tests.sh`: `sandbox_run` after `landlock_run`, then the batch's `multimode` and
    private `e5-private`.
  - `vm/suite.sh`: the step list of `MOOB_ONLY` has the batch's steps and `sandboxquery` after
    `landlock`; in the header, `sandboxquery`'s description followed by the batch's `pylib`
    (with E11's forms), `e5repro`, `setflcopy`, `e5p1` and `e5p2`.
  - `docs/security-roadmap.md`, `docs/testing.md`, `docs/container-integration.md` and
    `docs/client-contract.md` merged without conflict.
- Numbering: ADR-0053 is unique; journals 0326 to 0346 are unique and each is in the index.
- Checks on the merged tree (macOS, nothing in a VM): `make lint` exit 0
  (`STEPS_FILTER_PASS`; the requirements check warns, as before, of markers no requirement
  claims), `scripts/check-retired-claims.sh` `RETIRED_CLAIMS_OK`, `scripts/site-faq.py --check`
  matched, `scripts/check-site.py` passed (14 pages), `scripts/site-journey.py` with no drift,
  `git diff --check` clean, `sh -n` on `vm/suite.sh` and `vm/build-tests.sh`, the Python unit
  tests (83 run, 27 skipped, OK), `make checkpatch` exit 0. `sandboxquery` has not run on this
  tree.

## Addendum, 2026-12-17: the batch's validation on the integrated tree

After the 72-hour campaign ended clean (journal 0327), the integration branch at `c2a01b98` was
exported with `git archive` to the Mac mini (x86-64, KVM) and validated there; times are
Brasília time and calendar time, not effort.

- **Full `MOOB_VM_KVM=1 make vm-test`.** 11:24 to 11:47, exit 0. 355 `_PASS` markers, among them
  `MOOBFS_LAYER_PASS` and `MOOBFS_ACCEPTANCE_PASS`; no `MOOBFS_VM_FAIL`; one skip,
  `PYLIB_SKIPPED` (no python3 in that guest, by design); the end-of-run dmesg check passed.
- **Full `sh vm/kasan-local.sh`** (KASAN, UBSAN, lockdep, kmemleak), the cached 6.12.116 KASAN
  kernel. A first launch failed at once with "vng (virtme-ng) not in PATH": the detached shell
  lacked the virtme-ng environment; nothing ran, and it was relaunched with that on `PATH`. The
  relaunch ran 11:47 to 14:03, exit 0: `MOOBFS_KASAN_PASS: layer suite under KASAN, UBSAN and
  lockdep with no kernel diagnostics`, 347 `_PASS` markers in the console, `KMEMLEAK_PASS` (no
  unreferenced object from the layer, 0 other reports). The steps added in this batch ran under
  KASAN: `IXYIELD_PASS`, `BEHINDCHANGE_PASS`, `SANDBOXQUERY_PASS`, `PATHLSM_PASS`,
  `HIDINGMOUNT_PASS`, `PT_FADVISE_PASS`, and `MOOBFS_PYLIB_PASS` with `MOOBFS_FORMS_PASS` (E11's
  reduced forms equal to the scan and the brute-force oracle). Three skips, all for the memory
  controller the KASAN kernel is built without: `MEMCG_SKIPPED`, `LIMITS_MEMCG_SKIPPED`,
  `DIAG_MEMCG_SKIPPED`. No circular-locking report: the btrfs `PT_SWAPFLAG` cycle of journal
  0339 is a 7.3.4 report and does not appear on 6.12.116.

This closes the per-batch full `make vm-test` and full KASAN/lockdep run that `AGENTS.md`
requires before publication. Left before the pull request: the remaining x86-64 runs of E13,
the preflight at the signed head, and the maintainer's signature.

## Addendum, 2026-12-17: preflight at the signed head

The maintainer asked for the branch to be signed. `MoobFS-local`'s `rebase --signoff` would have
flattened or redone the branch's merge commits, so the sign-off was added to the messages only
(`git filter-branch --msg-filter` with `git interpret-trailers`): every commit since `main` keeps
its tree, author, date and parents. The validated tree of `c2a01b98`/`4d2f173a` is unchanged;
the E13 commit (journal 0344) was added after it.

Preflight at the signed head `7e8652eb`, exported with `git archive` to the Mac mini (Debian 13,
gcc 14, clang), 20:30 to 20:35 Brasília time: `make lint`, `scripts/check-pins.sh`,
`scripts/check-retired-claims.sh`, `scripts/site-faq.py --check`, `scripts/check-matrix-page.sh`,
`scripts/check-site.py`, `make checkpatch`, `make test`, `make test` with clang under ASan and
UBSan (the CI's flags), `make bench-smoke` with clang under ASan and UBSan, `make tools
attr-tools bench-tools` with gcc and with clang, `vm/build-tests.sh` (49 binaries) and `make
pylib-test`: all exit 0. Two first attempts failed on the invocation, not the tree: `make lint`
lists files with `git ls-files`, so it was rerun in a `git init` of the export, and
`vm/build-tests.sh` was first called without its output directory. `make man-lint` passed in a
`debian:trixie` container with mandoc, since the host has none.

## Addendum, 2026-12-18: the CI's KASAN jobs and an older uapi header

On the pull request (#235, head `bf68af07`) the four "Layer suite under KASAN/lockdep" jobs failed
while building the tests: `tests/e5-private.c` uses `RWF_NOAPPEND`, which Linux's uapi added in
6.9, and the CI's Ubuntu 24.04 runner has the 6.8 headers. The preflight above built the tests on
Debian 13 only; the check of new tests in an `ubuntu:24.04` container, a known step for this
reason since 2026-10-28, was not run. Fix: the test defines `RWF_NOAPPEND` as the kernel does
(`0x00000020`, `include/uapi/linux/fs.h` of 7.3.4) when the header lacks it. `vm/build-tests.sh`
then built all 49 binaries in an `ubuntu:24.04` container (gcc 13), and `make checkpatch` passed.
