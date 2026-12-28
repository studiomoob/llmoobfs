# 0372 — The use-driven phase: ADR-0061 (proposed), a comparison harness for agents through MCP with several users on one tree

Started: 2026-12-25, 12:00 Brasília time. Ended: 2026-12-25, 12:10 Brasília time (read from
`date`). Status: **done** for the design; the ADR is **proposed**, nothing implemented or
measured. Branch `claudiofp/compare-harness-adr`, from `origin/main` at `ca430f88`; local commit
only, not pushed. Written by Claude Code (an AI assistant, a subagent of the maintainer's
coordinating session) for the maintainer; no person reviewed it yet. Estimated effort of this
step: S (phase 0 of ADR-0061 §9); recorded: calendar time of one session, reading included.

## Goal

Turn the maintainer's direction of 2026-12-25 into a reproducible, pre-registered design: what
to measure, against whom, how fairly, with which statistics, what counts as a loss and what each
loss triggers, before any harness code or number exists.

## Decisions

- **The maintainer's decision of 2026-12-25 (recorded here).** After `v0.8.0-experimental`, the
  next phase is driven by real use: run MoobFS in real scenarios, compare it with competitors on
  the same scenarios, and improve where it loses; studies of roadmap items continue in parallel.
  First scenario: AI agents through MCP file servers, several Unix users on one tree. First
  competitors: SQLite with a user-space indexer driven by inotify or fanotify; a FUSE filesystem
  doing the same indexing and query in user space (passthrough where possible, io_uring on 7.x);
  Qdrant with payload filtering on a copied ACL. `find` + `getfattr` is the floor.
- **ADR-0061 proposed**, roadmap item **E15**, effort L in all, per phase in ADR-0061 §9.
  Choices made in it, with their reasons:
  - *Reuse before writing*: M4's generator, scales (S3, S6), profile 8 and `bench/compare.py`;
    E10's FUSE opponent unchanged (one reviewed opponent for both measurements, and the FUSE
    phase waits for E10's outside review); the `udx` follower extended rather than rewritten;
    the oracle of `permmatrix churn` (S15) and `e10-oracle` (the lower kernel asked as the
    identity), not a model of the permission rule.
  - *A readability timeline as the oracle under concurrent load*: only the mutator changes
    permissions, so the kernel's decision sampled after each mutation returns is valid until the
    next one; every answer is judged offline against it. Answers concurrent with a change are
    counted apart (hypothesis H6 of `docs/security-property.md`).
  - *Revocation and grant windows measured from the change's return to the start of the last
    leaking (first non-missing) query*, with a 1 ms prober and a 30 s censoring bound, so a
    system that never converges (MoobFS on changes behind the layer, H3) is reported as
    censored, not dropped.
  - *A broker with `SO_PEERCRED` for shared daemons* (SQLite as root, Qdrant): the fair way to
    learn the caller; a uid passed in the request is the pattern the comparison is about and is
    not a contender.
  - *SQLite with the schema of journal 0047*, not the generic schema journal 0094 found slow for
    reasons unrelated to user space.
  - *Open-loop arrivals*, latency from the scheduled start; a closed-loop series for throughput
    only.
  - *Two levels*: the engine call alone and end to end through an MCP server, because the MCP
    SDK's cost dilutes differences an agent would not see.
  - *Losing is defined before measuring*, on latency, correctness, windows, resources and
    privilege; changes behind the layer count as losses, not exceptions.
- **Numbers taken**: ADR-0061, journal 0372, `docs/references.md` §108, roadmap E15. The highest
  in use anywhere on 2026-12-25 (every local and remote branch and the worktrees beside the
  repository): ADR-0060, journal 0371, references §107 (on unmerged branches; `main` has §104),
  roadmap E14.

- **The maintainer's answers to ADR-0061 §12 (2026-12-25, recorded here).** The first campaign
  runs S3 and S6 with 1, 4 and 8 agents; the FUSE phase runs before E10's outside review, marked
  exploratory until it; pgvector with row-level security joins in a later round; end to end,
  one common MCP server with pluggable back ends. ADR-0061 §12 records them; it stays proposed.

## Alternatives considered

- **Measure end to end only, through each competitor's own MCP server.** Rejected as the only
  level: the servers differ in more than the store, and the SDK's overhead hides the stores'
  differences. Kept as open question 4 for the maintainer.
- **Trust a uid sent by the MCP server to the shared daemon.** Rejected as a contender (see
  above); the report names it.
- **A per-user Qdrant collection.** Not proposed: one collection per user duplicates shared files
  and is not what Qdrant's multitenancy guidance recommends; one collection with a filter is.
- **Pause the agents while the oracle samples.** Rejected: it would hide the window it is meant
  to measure; the mutation rate is limited instead, and the achieved rate reported.

## Changes

- `docs/decisions/0061-use-driven-comparison-harness.md`: new, proposed.
- `ROADMAP.md`: row E15, proposed.
- `CHANGELOG.md`: one entry under `## Unreleased`.
- `docs/references.md`: §108 (Qdrant's multitenancy, indexing, points and optimizer pages;
  `fanotify_init(2)`, `inotify(7)`, `unix(7)`; ClickBench's README; Raasveldt et al., DBTest
  2018; Schroeder et al., NSDI 2006), pointing to §2, §3, §81, §89 and §90 for what is reused.
- `docs/history/README.md`: index entry.

Not changed, on purpose: the README, the status pages and the site, because a proposed ADR
changes no stated state; they change when the ADR is accepted or the report is published
(`docs/public-surfaces.md`). No `layer/`, UAPI, test or benchmark code.

## Evidence

- Sources read: `AGENTS.md`, `README.md`, `docs/history/README.md`, journals 0092, 0094, 0317,
  0343, 0344, 0366; ADR-0011, ADR-0045, ADR-0052; `docs/e10-fuse-comparison-plan.md`,
  `docs/spec-query-v2.md`, `docs/security-property.md`, `docs/benchmark-plan.md`,
  `tests/permmatrix.c`, `python/src/moobfs/mcp.py`, `bench/`. Qdrant's documentation through
  `npx ctx7@latest` (library `/websites/qdrant_tech`, two queries); man pages, ClickBench's
  README and the two papers on the web.
- Checks before the commit: `make lint`, `sh scripts/check-retired-claims.sh`,
  `git diff --check`: `make lint` exit 0 (its existing warning that 99 printed `*_PASS` markers
  are claimed by no requirement is unchanged), `RETIRED_CLAIMS_OK`, no whitespace error.
- No VM, no test host, no measurement.

## Limitations

- A design written by an AI assistant without a person's review; competitor configurations are
  reasoned from documentation, not tried. ADR-0061 §6 makes an outside review a step before
  measuring.
- The machine-time estimate (about 30 h) is not calibrated; phase 1's smoke run gives the first
  number.
- The query mix's shares are chosen, not observed from real agents; E13's path B is the check.

## Next step

The maintainer accepts, amends or rejects ADR-0061 (its §12 is answered). If accepted, phase 1: the harness skeleton with `floor` and
`moobfs`, smoke at S1 in a guest.
