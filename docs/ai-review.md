# AI review pass on each pull request

Roadmap item E2. Status: **run on two batches** of the three the roadmap's acceptance asks
for: b54 (journal 0329, `main...claudiofp/b54-dkms-matrix`), and pull requests 286 and 287
(journal 0400; 286 before its merge, 287 after it). Counts so far: 8 findings, 8 real, 0 false
positives, 0 unresolved.

An AI review pass is one more reader of a change, beside `make checkpatch`, shellcheck, the
static analysers and the VM suite. It never blocks a merge and never replaces a person's
review. What it adds is a written list of findings that each have to be fixed or answered with
a reason, the contract BPF CI states at the end of its reviews ("Please fix the bug or email
reply why it's not a bug.", docs/references.md §76).

## When it runs

- **On each batch's pull request**, once the branch is rebased on `main` and before the
  maintainer merges it: the diff `main...<branch>`.
- **Again after a fix round** that touches `layer/`, `include/` or `kernel/`: the diff of the
  fixes alone.
- **Optionally on a contributor's pull request**, run by the maintainer on the fetched branch.

It is run locally, by a person, with a coding agent (Claude Code, Codex or another). No CI job
calls a model (see "Why not in CI" below).

## Inputs

`scripts/ai-review.sh [-f] [base [head]]` (defaults `main` and `HEAD`) builds the bundle in
`build/ai-review/<base>-<head>/`:

| File | What |
| --- | --- |
| `diff.patch`, `diffstat.txt`, `files.txt` | The change (`git diff` from the merge base, 8 lines of context) |
| `log.txt` | The commit messages |
| `files/` | Each touched file whole, at the head: a hunk hides the lock taken above it |
| `context/`, `context.list` | The ADRs and specifications named by the commit messages or by the lines the change adds outside the documents, and the ones its paths imply: for `layer/`, `include/`, `kernel/` the stacked-filesystem rules, `spec-query-v2.md`, ADR-0012, ADR-0025 and ADR-0048; for the packaging and its tests ADR-0028 and ADR-0041 |
| `prompts/` | The prompt set of `tools/ai-review/` |
| `START.md` | What the agent does, in order |

The script runs only `git` and copies files. It calls no network service and no model, and it
refuses to replace an existing bundle without `-f`. The agent may read the rest of the
repository at the head commit; the bundle is where it starts, not a fence.

## The prompt set (`tools/ai-review/`)

- `notes.md`: the project's invariants and bug classes, with the place in the code that states
  each one: credentials and permission on query results; writes to the lower on behalf of a
  user (`override_creds()` with the mounter's credentials, `moobl_wcred_get()`); the lock order
  (`dom->build`, `ix->lock`, `ix->query_sem`, the shrinker's trylocks) and ADR-0048's yield and
  progress rule; object lifetime (the domain's reference count and RCU free); error paths. Also
  what is not a finding here. It plays the role of Sashiko's per-tree notes and of
  review-prompts' subsystem guides.
- `review.md`: step 1. The reviewer states the change's intent, lists the changed functions,
  then makes five passes (permission and credentials, locking, lifetime, error paths, intent
  and tests), each a single focus, as Sashiko's specialist stages are. Every candidate needs
  the path that triggers it, quoted as `file:line`, or is dropped or marked `unproven`. Each
  candidate is checked against the base commit: one the base already has is **pre-existing**
  and goes to its own list. Dropped candidates are listed with the code that rules them out.
- `verify.md`: step 2, in a **new session**. The verifier reads the cited code itself and
  decides each finding and each dismissal: **real**, **false positive** or **unresolved**,
  always with code quoted. A dismissal without proof is reopened. This is the symmetric rule of
  Sashiko's verifier: neither a bug claim nor a dismissal stands without code proof.

The prompts are this project's own, written from the published descriptions of review-prompts
(MIT) and Sashiko (Apache-2.0); no text is copied from them.

## How to run it

```sh
sh scripts/ai-review.sh main claudiofp/<branch>
# open the agent at the repository root:
#   "Follow build/ai-review/<dir>/START.md, step 1."   -> findings.md
# then a new session:
#   "Follow build/ai-review/<dir>/START.md, step 2."   -> verdicts.md
```

For a change to `layer/`, `include/` or `kernel/`, run step 1 **twice**, in two sessions (two
tools or two models where available), and give the verifier both lists: one run of a model
misses bugs another run finds (Heelan's measurements, docs/references.md §76). For scripts and
documents one run is enough.

## Triage: fix or explain

A person reads `findings.md` and `verdicts.md` and, for each finding the verifier kept as
**real** or **unresolved**:

- **Fix it** in the batch, with a regression test where AGENTS.md asks for one (a kernel fix
  keeps its negative round), and credit the tool in the commit message, as CONTRIBUTING.md asks;
  or
- **Explain why it is not a bug**, in one or two lines that cite the code, the specification or
  the ADR. "The AI is wrong" is not an explanation.

A finding needs a code-level argument both ways: a finding without a triggering path is not
acted on, and a dismissal without code is not accepted. An **unresolved** finding gets the
evidence the verifier asked for (a test, a lockdep or KASAN run) or stays open in the journal
with its reason.

**Pre-existing** findings do not block or delay the batch. They go to a separate list in the
journal, and from there to an issue or to `docs/review-findings.md` like any other review
finding.

**Severity** (`review.md`): high, medium, low. Every finding is recorded; only high and medium
ones need an answer before the merge. Low ones may be fixed in the batch or listed.

## Never blocking

No check depends on the pass. The merge waits for the required CI checks and the maintainer, as
before. A finding the maintainer accepts as real is fixed like any other defect; the pass does
not hold a merge by itself. A model cannot approve or reject a change: BPF CI's README says the
same ("a LLM must never make an Ack/Nack decision").

## How results are recorded

In the batch's journal, a section "AI review pass" with:

- the tool and the model, by name and version as the tool reports it, and who ran it (by role);
- the base and head commits, and the date;
- a table of findings: id, title, severity, verdict (real, false positive, unresolved), new or
  pre-existing, and what was done (fixed in `<commit>`, explained, issue);
- the pre-existing list;
- counts: findings, real, false positives, unresolved, and the dismissals the verifier reopened.

The bundle, `findings.md` and `verdicts.md` stay under `build/` (not committed); the journal
holds what matters. When the pull request description lists the checks a batch passed, it
names the pass and its counts, as CONTRIBUTING.md asks of any AI tool's part.

## Why not in CI

No workflow calls a model. Reasons, recorded in journal 0329:

- CONTRIBUTING.md: "An agent never submits by itself. A person opens the pull request, sends the
  report or posts the review comment, after reading it." A bot posting its own review
  contradicts that.
- A pull request from a fork cannot read repository secrets under `pull_request`, and running
  an agent that holds an API key on a fork's code under `pull_request_target` is the pattern
  GitHub warns against: the diff is untrusted input to an agent that has a token.
- The pass is cheap to run locally, and the person who runs it is the one who triages it.

If the maintainer wants a CI job later, the safe shape is one that only builds the bundle (no
secret, no model) and uploads it as an artifact; a decision for an ADR.
