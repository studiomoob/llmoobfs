# 0315 — The final M4 campaign, proposed (ADR-0045)

Started: 2026-11-24, 17:30 Brasília time. Status: **in progress**: ADR-0045 proposed, waiting
for the maintainer's decision. Effort recorded at the end, when the work closes.

## Goal

Stage 3 needs "M4 completed and published" and decisions on `QUERY_BATCH`, `READ_BATCH` and
persistence (`docs/distribution-strategy.md` §8). The maintainer asked for a proposal of how to
close M4, to be accepted before anything runs.

## Decision proposed

[ADR-0045](../decisions/0045-m4-final-campaign.md): a new campaign on the current module, not a
relabelled journal 0088, because each area 0088 measured changed since (ADR-0012, ADR-0027,
ADR-0031, ADR-0038, journal 0313). Seven series (query, per-candidate authorization, mount and
build, budget saturation, per-operation cost, write amplification, concurrency) with the method of
the benchmark plan's revision of 2026-10-19. Question 3 (reflink) is not measured again;
question 4 (a real client) is answered by G6's gate runs. Decision rules for `QUERY2_BATCH`,
projection and index persistence are written before any number exists. One host, with the
ordering checked on Debian 7.3.4 and Ubuntu 7.0 guests; issue #68's second machine quoted if it
reruns, not waited for.

Alternatives considered and the reasons they were not proposed are in the ADR: accepting 0088
labelled as pilot, rerunning the whole plan with every client, waiting for a second machine.

## Sources read

`docs/benchmark-plan.md`, journal 0088 (pilot report, especially "What this changes" item 9),
`docs/distribution-strategy.md` §8, ADR-0042, `docs/spec-m3.md` (phase 3c, `QUERY2_BATCH`),
journals 0094 (user-space baseline) and 0134 (method review), `bench/load.c`, `bench/run.sh`.

## Changes

- `docs/decisions/0045-m4-final-campaign.md` (new, proposed).
- `docs/benchmark-plan.md`: dated note pointing to ADR-0045.
- `ROADMAP.md`: M4 row points to the proposal.

## Tests

None; documents only.

## Next step

The maintainer's decision on ADR-0045, including its three decision rules. If accepted: the
harness work (saturation driver, heterogeneous domain) and the runs, after the G6 gate frees the
dedicated host.
