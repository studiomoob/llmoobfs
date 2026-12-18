# ADR-0050 — Requirements and contracts: a registry tied to suite markers, ABI-style entries, a proposal template

Date: 2026-12-12. Status: **Accepted** by the maintainer on 2026-12-12 (proposed the same day; journal 0326). Estimated effort: M (one to
three days) for the whole decision: the registry, its check and the ABI entries S (hours) each,
the proposal template and the "Adding New Filesystems" checklist S each, and wiring the check
into CI S. Estimate, not labor time. No `layer/`, UAPI or format change; the syzkaller count of
ADR-0049 item 1 is not affected.

Builds on [ADR-0030](0030-stage-2-review-criterion.md),
[ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md) and
[ADR-0049](0049-stage-3-criteria-defined.md), which it does not replace.

## Context

The second research round of journal 0326 asked how kernel modules write requirements and
specifications. What it found (sources in `docs/references.md` §74):

- **The kernel has no requirements documents.** Its contracts are implicit and verified by
  execution: `Documentation/ABI` entries (fields `What`, `Date`, `KernelVersion`, `Contact`,
  `Description`, `Users`, one of the levels `stable`, `testing`, `obsolete`, `removed`), the rule
  that userspace is not broken, per-filesystem design documents, and fstests and kselftests.
- **Explicit traceability exists outside the tree.** ELISA's 2025 RFC of in-source, per-function
  "testable code specifications" was received with questions about who writes and maintains
  them and about tests that did not follow the kernel's own test style. In 2026 ELISA keeps
  requirements and test specifications out of tree, as sidecar data with an SPDX-based model;
  its tool BASIL traces requirement, test specification, test case and result. ELISA names
  drift between requirement and code as the open gap.
- **The Kubernetes KEP template** is the most complete proposal format for a system component:
  goals and non-goals, user stories, risks, a test plan, graduation criteria (alpha, beta, GA),
  upgrade and version-skew strategy, alternatives.
- **"Adding New Filesystems"** (`Documentation/filesystems/adding-new-filesystems.rst`, read on
  2026-12-12 at docs.kernel.org, 7.4.0-rc6) states what a new filesystem is expected to show:
  why not FUSE, modern VFS interfaces, `mkfs`/`fsck`, a credible documented way to test with a
  pass/fail/not-applicable summary, documentation, maintainers, separate justification of each
  filesystem-specific ioctl, and graceful handling of corrupted input.

MoobFS already has most of the classic side: ADRs, journals, specifications
(`docs/spec-m2.md`, `docs/spec-m3.md`, `docs/spec-query-v2.md`), the threat model (ADR-0011),
the client contract (`docs/client-contract.md`), a compatibility policy
(`docs/compatibility.md` §3), and a VM suite whose `*_PASS` markers `docs/testing.md` explains.
What is missing is the explicit link: which stated behavior is verified by which marker, and the
stability of each user-visible interface in one place. Today a marker can be removed, or a rule
can change in a specification, without anything noticing the other side.

## Decision

1. **A requirements registry**, `docs/requirements/requirements.yaml`. One entry per requirement,
   with a stable ID `REQ-<AREA>-<NNN>` that is never reused, and the fields `title`,
   `statement`, `rationale`, `source` (specification section, ADR or journal), `stability`
   (`stable`, `testing` or `obsolete`, the levels of `Documentation/ABI`), `verified_by` (suite
   markers or tests that print a marker) and `not_covered` (what the markers do not prove, from
   `docs/testing.md`). It records behavior that a specification or the client contract already
   states; it never introduces one. A requirement whose source changes is updated in the same
   commit; a dropped requirement becomes `obsolete` and keeps its ID.
2. **A check**, `scripts/check-requirements.sh` (POSIX `sh` and `awk`), which fails when an entry
   is malformed (ID format, duplicate ID, unknown stability, empty `verified_by`), names a marker
   that no file in `vm/` or `tests/` prints, or cites a source file that does not exist. It warns,
   without failing, about `*_PASS` markers printed in `vm/` or `tests/` that no requirement
   claims. This is the drift detection ELISA leaves open, reduced to what the project can check
   cheaply. It does not run the suite: a marker that exists is not a marker that passed.
3. **ABI-style entries**, `docs/abi/`, one file per ioctl and one for the `user.moob.*` xattr
   namespace, with the fields of `Documentation/ABI` plus `Stability`. Until the first release
   that is not marked experimental every entry is `testing`, which matches
   `docs/compatibility.md` §3 ("all experimental"); its rules 1 to 4 decide when an entry may
   become `stable` or `obsolete`.
4. **A proposal template**, `docs/proposals/TEMPLATE.md`, derived from the KEP, for any new
   kernel feature under ADR-0042 item 3. The accepted ADR stays the decision; the proposal is the
   design document it points to. Its test plan names the requirement IDs and markers to add, and
   its graduation criteria map to the stages of `docs/distribution-strategy.md` §8. Earlier ADRs
   are not rewritten.
5. **An "Adding New Filesystems" checklist**, `docs/adding-new-filesystems-checklist.md`: each
   expectation the kernel page states, with the MoobFS evidence or the gap. MoobFS has no plan to
   go upstream; the page is used as an outside acceptance list.

## Alternatives not taken

- **Requirements tooling now (StrictDoc, Sphinx-needs, BASIL).** Not taken: each adds a toolchain
  and a format to a project with one maintainer, for about fifteen requirements. The registry is
  plain YAML in a restricted shape that `awk` reads, so a later move to BASIL or an SPDX export
  is a conversion, not a rewrite.
- **`SPDX-REQ` tags or per-function specifications in the source.** Not taken: they would touch
  `layer/` (restarting ADR-0049's count) and repeat the form the kernel community questioned in
  2025. The sidecar keeps the code unchanged.
- **A full requirements document derived from every specification.** Not taken: most of it would
  restate `docs/spec-*.md`. The registry starts with the user-visible contract (attributes,
  domains, queries, durability) and grows when a proposal adds a requirement.
- **Failing the check on unclaimed markers.** Not taken now: about 150 markers exist and many are
  regression, platform or packaging steps rather than requirements. A warning keeps the list
  visible; making it an error is a later choice.

## Consequences

- A specification change that drops a marker, or a test change that removes one, fails the check
  until the registry is updated.
- The ABI entries say in one place what a client can rely on and at which stability, and give the
  version-skew facts (which release introduced each command) the README does not.
- New kernel features start from a written proposal with goals, non-goals, test plan and
  graduation; the ADR that accepts them points to it.
- The registry proves only that a marker is printed somewhere. Whether it passed on a given
  kernel stays in the journals and CI runs, and the `not_covered` field keeps the limits visible.
- The check runs in `make lint`, and so in CI's lint job.

## Acceptance (2026-12-12)

The maintainer accepted the decision and the three points left open:

- The check joins `make lint` and CI now. Unclaimed markers stay a warning, not an error.
- An entry moves from `testing` to `stable` with the first release that is not marked
  experimental, as `docs/compatibility.md` §3 already says; if the stage-3 tag is that release,
  it is the same moment. Until then every entry stays `testing`.
- The registry grows beyond the contract a client sees, in later batches: the LSM and permission
  behavior, the packages (install, DKMS, Secure Boot, kernel upgrade) and the stated limits, each
  entry from a statement a document already makes. The count of unclaimed markers measures the
  progress.

An automatic check that no commit was signed off by an agent (plan item 12 of the research) is
not part of this ADR: a commit carries nothing that reliably tells an agent session apart, so it
becomes a roadmap item to study, not a rule.
