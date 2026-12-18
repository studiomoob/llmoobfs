# 0329 — AI review pass on each pull request (roadmap E2)

Started: 2026-12-12, 10:54 Brasília time. Ended: 2026-12-12, about 11:10 Brasília time. Status:
**done** on branch `claudiofp/b55-e2`, not merged. Written by Claude Code (an AI assistant) for the
maintainer. Effort recorded: calendar time, about 20 minutes, against the roadmap's estimate M
(one to three days) for the whole item, whose acceptance (three batches reviewed and counted) is
not met by this journal.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status, which read "done on branch `claudiofp/b55-e2`, not merged": **merged; E2 still open**. The
pass has run on one batch (b54); E2's acceptance asks for three, at least one with a `layer/`
change. No pass on batch b55's pull request is recorded.

## Goal

Roadmap item E2 (journal 0326): a review pass by an AI tool on each batch's pull request, with a
published prompt set, a "fix or explain" rule for each finding, and never blocking the merge.
This unit writes the procedure, the prompts and the bundle script, and runs the pass once on a
real diff as a first data point.

## Decisions

- **Our own prompts, informed by prior art, nothing copied.** review-prompts (C. Mason, MIT)
  and Sashiko (Apache-2.0) were read for their structure: regression analysis that assumes the
  patch has bugs, single-focus passes, a separate verifier under a symmetric proof rule (neither
  a bug nor a dismissal stands without code), per-tree notes. The licences would allow copying
  with attribution; our prompts are short and specific to this module instead (docs/references.md
  §76). Alternative not taken: install review-prompts with its `setup.sh`; its kernel guides
  target in-tree subsystems, not this module's bug classes.
- **Three files** in `tools/ai-review/`: `notes.md` (the module's invariants and bug classes,
  each with the place in the code that states it), `review.md` (intent, inventory, five passes,
  prove or drop, new versus pre-existing, ruled-out list), `verify.md` (new session; real, false
  positive or unresolved, with code both ways; dismissals re-checked).
- **A local bundle, no model call.** `scripts/ai-review.sh` writes `build/ai-review/<base>-<head>/`
  with the diff, the log, the touched files whole, the ADRs and specifications named by commit
  messages and non-document lines plus the ones implied by the paths, and the prompts. A first
  version took every ADR named anywhere in the diff: on b54, 21 of them, because journals and
  status pages name many; it now takes 3 there and 6 on a `layer/index.c` commit.
- **Two review runs for kernel changes**, one for scripts and documents, because a single run
  of a model misses what another finds (Heelan's measurements, §76).
- **No CI workflow.** CONTRIBUTING.md says an agent never posts by itself; a fork's pull request
  cannot read secrets under `pull_request`, and running an agent that holds a key on a fork's
  diff under `pull_request_target` is the "pwn request" pattern; the person who runs the pass is
  the one who triages it. A bundle-only job (no secret, no model) is the safe shape if wanted
  later, for its own ADR.

## Changes

- `docs/ai-review.md`: the procedure (when, inputs, prompts, triage "fix or explain", never
  blocking, recording).
- `tools/ai-review/notes.md`, `review.md`, `verify.md`.
- `scripts/ai-review.sh`: POSIX sh; refuses to replace an existing bundle without `-f`.
- `docs/README.md` (index line), `CONTRIBUTING.md` (one bullet pointing to the procedure),
  `docs/references.md` §76.

## Tests

- `shellcheck --shell=sh scripts/ai-review.sh`: clean. `make lint`: exit 0.
  `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `sh scripts/ai-review.sh main claudiofp/b54-dkms-matrix`: bundle of 22 files and 3 context
  documents; a second run without `-f` exits 1 and leaves the bundle; `HEAD HEAD` exits 2 ("adds
  nothing"); a range over commit `cead989` (a `layer/index.c` change) takes ADR-0012, 0025, 0048,
  0049, the stacked-filesystem rules and `spec-query-v2.md`.

## AI review pass: first data point (batch b54)

- Change: `main...claudiofp/b54-dkms-matrix`, `32057c08943e..13ed63f7a0db`, 22 files (package
  test phase 2 and the sid and Ubuntu images; scripts and documents, no kernel code).
- Tool and model: Claude Code, Claude Opus 5.5, both steps, run for the maintainer on
  2026-12-12. Step 1 by the session that wrote this journal (one run: no kernel code); step 2
  in a separate session that read the code itself. No person has reviewed the verdicts yet.
- Passes P1 to P4 (permission, locking, lifetime, kernel error paths) did not apply; P5 (intent
  and tests) found everything below.

| Id | Finding | Severity | Verdict | New or pre-existing | Action |
| --- | --- | --- | --- | --- | --- |
| F1 | `MOOBFS_PACKAGE_PASS` says "skipped an unlisted one" whichever branch ran (`vm/install-test/in-container.sh:274`); the Ubuntu run took `KERNEL_NEWEST_LISTED` (`guest.sh:348-350`), so its PASS line claims a skip it never checked | low | real | new | recorded; to fix in b54 or explain |
| F2 | Header of `in-container.sh` (lines 3-4) still says it boots the Debian 13 image | low | real | new (made stale) | recorded |
| F3 | "built before the image, from its headers" (`guest.sh:339`) reads as the cloud image | low | real, borderline nit | new | recorded |
| V1 | Found by the verifier: `prebuilt=yes` (`guest.sh:334-339`) is only printed. If the archive's newest kernel ever equals `$KVER2`, the package install (Recommends pulls the newest headers) builds for it before the upgrade, and `KERNEL_UPGRADE_BUILT` passes with the kernel hook off: the `AUTOINSTALL="no"` negative round would pass. Not the case on 2026-12-12 (newest 6.12.121, 7.3.8, 7.0.0-48) | low | real | new | recorded; possible fix: fail or say "hook not tested" when `prebuilt=yes`, or `dkms remove -k $KVER2` first |

Pre-existing: none. Ruled out by the reviewer, each with code, and upheld by the verifier: 9
(R1 stray lines in `installed()`, R2 the regular expression's escaping, R3 `GUEST_ENV` for BENCH,
R4 a PEM certificate, R5 a leftover `/lib/modules` directory, R6 Ubuntu's newest-kernel build,
R7 the unlisted probe, R8 the weekly-rounds wording at that head, R9 the MOK enrolment order).
Dismissals reopened: 0.

Counts: 4 findings, 4 real (all low), 0 false positives, 0 unresolved, 0 pre-existing; the
verifier added 1 of the 4. None blocks b54. Nothing was changed on `claudiofp/b54-dkms-matrix`.

## Limitations

- One run, one model, on a diff without kernel code: P1 to P4 are untried. The pass says
  nothing yet about false-positive rates on `layer/` changes, the case it is built for.
- The reviewer and the verifier are the same model; the verifier's independence is a new
  session, not a different model.
- Sources marked in §76 as summarized by journal 0326's research notes were not re-read.
- `ROADMAP.md` (E2's state), `CHANGELOG.md` and `docs/history/README.md` are not edited in this
  unit, by instruction; the lines are proposed below for the person who integrates the batch.

## Next step

The maintainer triages F1, F3 and V1 for b54 (fix or explain); then the pass runs on the next two
batches, at least one with a `layer/` change and two review runs, to meet E2's acceptance.

## CHANGELOG lines

Under "Unreleased", "Added":

- AI review pass on each batch's pull request (roadmap E2, journal 0329): `docs/ai-review.md`,
  the prompt set in `tools/ai-review/` (project notes, a review prompt by bug class, a verifier
  that must cite code to keep or dismiss a finding) and `scripts/ai-review.sh`, which builds the
  review bundle for a local agent and calls no model. Never blocks a merge; each finding is fixed
  or answered with a reason. First run on batch b54: 4 low findings, all real, none
  pre-existing.

For `docs/history/README.md`:

- `0329` — AI review pass on each pull request (roadmap E2): procedure, prompts, bundle script,
  first run on b54.
