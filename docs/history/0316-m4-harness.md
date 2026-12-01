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

## M4-Q, the batch: `bench/load.c --batch 1`, `bench/m4-batch.sh`, `bench/m4-batch-summary.py`

`bench-load` had no way to issue `QUERY2_BATCH`. W3 gains `--batch 1` (with `--query2 1`, at
most `MOOB_QUERY2_BATCH_MAX` lines and one process): each repetition sends every query line in
one call, each request with its own results array, and records one sample whose shape is the
number of lines + 1 and whose result is the sum of the counts. `m4-batch.sh` measures, after a
fresh `insmod` per repetition, the same three requests of `v2-dom` one by one and as one batch,
alternating the order. `m4-batch-summary.py` applies ADR-0045's rule: per repetition, the batch's
median against the sum of the single requests' medians; the median of the paired relative
difference and its 95 % bootstrap interval over repetitions; kept if the interval includes or
is below zero. It also checks that each batch returns the sum of the single counts.

## Trials

On the test host (Debian 6.12.111, bare metal) at `main` `6c8f24f` plus this branch, on the
dataset of journals 0098 and 0313 (`/srv/moob/ext4/udx-lower`, eight domains `ns0`..`ns7`,
60 000 files; `ns3` 7 459 files, 54 472 entries), CPU frequency held. These are trials of the
procedure, with 1 to 3 repetitions and 5 to 20 calls per shape: they are not results.

- **M4-A**, 2 repetitions: the domain switched to fallback and back as expected
  (`fallback_domains` 1 and 0), and both modes returned the same 253 inodes each time.
- **M4-S, first version** (only the measured domain in the index), 2 repetitions: the domain's
  index is 4 652 551 bytes; from 50 to 100 % its build took about 123 ms with no release, and at
  110 % it was refused with `ENOMEM` (-12). With nothing else in the index the budget has nothing
  to release, so the steps below 100 % could not differ: the driver was changed so that the
  seven other domains are built first and the step is the whole index's share.
- **M4-S, second version**, 1 repetition, with the default `index_idle` and with `index_idle=0`:
  the whole index is 37 403 423 bytes (437 882 entries, 60 000 inodes). From 50 to 100 % the last
  build took 128 to 132 ms with no release; at 110 % it released one other domain and took about
  188 ms; `index_idle=0` gave the same. The whole dataset takes 28 % of the default 128 MiB
  budget.
- **M4-Q batch**, 3 repetitions: each batch returned 3 536 results (253 + 253 + 3 030); the
  paired difference was -1.0 % (interval -2.1 .. 0.0 %, 3 repetitions, below the 30 the method
  asks for).
- `make lint` and strict `gcc`/`clang` compilation of `bench/load.c` (`-Wall -Wextra -Werror
  -Wconversion -Wshadow`) passed on the test host.

## Next step

The rest of the harness for M4-B (datasets at scales S1 to S6 on the three lowers) and the
campaign's run plan with its host time, then the runs at 30 repetitions.
