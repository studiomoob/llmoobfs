# 0316 — M4: the harness of the final campaign (ADR-0045)

Started: 2026-12-01, about 15:00 Brasília time. Status: **in progress**. Branch
`claudiofp/b47-m4`. Work done by Claude Code (an AI assistant) for the maintainer.

## Goal

ADR-0045 (accepted 2026-11-30) completes M4 with a new campaign on the current module. Its
consequences name two missing harness pieces: a driver for the budget-saturation series (M4-S)
and the heterogeneous domain of the per-candidate authorization series (M4-A). This journal
records that harness and its trial runs; the campaign's results get their own report journal.

## Method fixed for the series

The method of journals 0139 and 0313: the test host (Mac mini, Debian 13, 6.12.111 on bare
metal), CPU frequency held by `bench/cpu-freq.sh`, a fresh `insmod` and mount per repetition,
one discarded warm-up pass, conditions alternated or rotated each repetition, `bench/report.py`
layout, `bench/compare.py` for intervals. ADR-0045 said "KVM guest" for the reference host; that
was wrong and is corrected there with a dated note.

## M4-A: `bench/m4-authz.sh`

"A domain where results need their own permission check" is, in the current module, a domain in
fallback (spec-query-v2 section 3, Q2a): after a mode, owner, group or ACL change of a directory
inside the domain, `QUERY2` checks each result's permissions until the next mount, and
`GET_INFO` counts the domain in `fallback_domains`. The driver measures the same domain, the same
data and the same shapes as an ordinary uid in both modes:

- it creates one empty directory, `<domain>/m4a-fb`, in the lower (no file, so the answers do
  not change), and switches the domain to fallback by changing that directory's mode and back;
- each repetition measures both modes after a fresh `insmod`; the order alternates (odd
  repetitions homogeneous first, even ones fallback first, then a remount clears the fallback);
- each mode is checked through `GET_INFO` before it is measured, and the inodes of the first
  shape must be the same in both modes, or the run fails.

Alternative not taken: a second domain built with heterogeneous permissions. Its files would be
left out of `QUERY2` (heterogeneous files are not answered), not checked one by one, so it
would measure a different answer, not the cost of the check.

## M4-S: `bench/m4-saturation.sh`

ADR-0045 asks for the index at 50, 70, 85, 95 and 100 % of its budget. Instead of filling a
domain until the shared budget reaches each ratio, the driver keeps the data fixed and sets
the budget: it builds the domain once with the default budget, reads `index_used`, and for each
step mounts with `index_budget` = `index_used` / step (rounded up, at least the 1 MiB minimum).
The same data at every step means that a change of build time or W3 latency comes from the
budget's pressure, not from a larger domain. A 110 % step records the refusal. Per step and
repetition it keeps the first query's build from the `moobfs_domain_build` tracepoint (errno,
tries, released domains, bytes, nanoseconds), the `GET_INFO` counters and the W3 samples; the
order of the steps rotates each repetition.

Alternative not taken: growing one domain until the default budget's ratio reaches each step.
That changes the data with the ratio, so it mixes the cost of size (M4-B's question) with the
cost of pressure.

## Trials

(Recorded as they run.)
