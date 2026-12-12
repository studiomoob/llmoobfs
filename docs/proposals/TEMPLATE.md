# Proposal NNNN — <title>

<!--
Template of ADR-0050 (accepted 2026-12-12), derived from the Kubernetes KEP template
(docs/references.md section 74). Use it for any new kernel feature: a new behavior of layer/, a
UAPI change or a format change (ADR-0042 item 3). Copy it to docs/proposals/NNNN-<slug>.md. The
proposal is the design; the ADR that accepts it is the decision and links here. Keep every
section; write "none" with a reason rather than deleting one. Everything in English.
-->

Date: YYYY-MM-DD. Status: **draft** | **under review** | **accepted in ADR-XXXX** | **withdrawn**.
Estimated effort: S (hours) | M (one to three days) | L (a week or more). Estimate, not labor
time. Journal: NNNN. Author and tools: <who wrote it, and the AI assistant used, if any>.

## Summary

One paragraph: what changes for a user of the layer.

## Motivation

The problem, with evidence (a measurement, a client's need that holds for more than one client
per `docs/client-contract.md` §9, a finding). Link the journal or issue.

### Goals

- ...

### Non-goals

- ... (what this deliberately does not do, and where that need is served instead)

## Use cases

User stories in the form "As <role>, I <do>, so that <outcome>". Name the role, never a
particular client; client-specific behavior belongs in an adapter (AGENTS.md).

## Prior art

What the kernel already does for the same problem, in the exact sources of the kernels of
`docs/compatibility.md` §1 (file and function), and any paper, library or tool used. Each one
goes to `docs/references.md` in the same commit.

## Design

The interface first (structures, commands, request versions, errno for each failure), then the
mechanism: locking and its order, object lifetime, credentials used for each lower access,
memory accounting and bounds. Point to the specification section that will hold the normative
text (`docs/spec-*.md`).

### Requirements

The requirements this adds or changes in `docs/requirements/requirements.yaml`, with their new
IDs (`REQ-<AREA>-<NNN>`) and statements. An ID is never reused.

## Risks and mitigations

Security (the threat model of ADR-0011: which caller can reach the new path, what a hostile lower
can feed it), denial of service and memory, races, and what a defect would do to the host.

## Test plan

- Suite steps and the markers they print (`*_PASS`), one per requirement above; what each marker
  proves and does not prove, as `docs/testing.md` records them.
- Invalid inputs: every malformed request and its errno.
- The negative round: which test fails without the change.
- KASAN and lockdep, at once if the change touches locking or object lifetime.
- `scripts/check-requirements.sh` passes with the new entries.

## Graduation criteria

Mapped to the stages of `docs/distribution-strategy.md` §8:

- **Alpha, stage 1 (lab).** Implemented behind its own request version or command; suite steps
  green in a dedicated VM; negative round recorded; requirements in the registry with
  stability `testing`; ABI entry in `docs/abi/testing/`.
- **Beta, stage 2 (technical preview).** Full `make vm-test` and the KASAN/lockdep suite green on
  every row of the matrix; syzkaller description updated and a nightly round with no open report;
  AI-assisted review under ADR-0030 criterion (2) (ADR-0042 item 3.4); documentation and
  changelog updated.
- **GA, stage 3 (public release).** The criteria of ADR-0049 hold with the feature in the tagged
  commit; the first release not marked experimental moves its ABI entry and requirements to
  `stable`, under `docs/compatibility.md` §3.

## Compatibility

- UAPI: new command, new request version, or a reserved field checked for zero
  (`docs/compatibility.md` §3, rule 1). What an older module answers (`ENOTTY`, `EINVAL`) and how
  a client discovers support (`GET_INFO`).
- On-disk format (`user.moob.*` encoding, `user.moob.format`): changed or not; if changed, the
  specification, tests of invalid inputs and the explicit compatibility decision (AGENTS.md).
- Version skew: kernel series × module version × tools and library version; what happens with
  each mismatch.
- Rollback: what a downgrade of the module leaves on the lower.

## Drawbacks

Why not to do this.

## Alternatives

Each alternative considered, and why it was not chosen. Include "do nothing" and "in user
space".
