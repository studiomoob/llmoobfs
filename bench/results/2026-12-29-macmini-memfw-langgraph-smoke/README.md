# Memory-framework series, open-loop smoke runs of 2026-12-29 (ADR-0064 phase 1, journal 0395)

These are exploratory smoke runs of the LangGraph store series, one repetition each, with no
claimed difference. Phase 1 runs the agents, one prober per user and the mutator in parallel
(`memfw.py run --open-loop`), so requests overlap mutations and the judge measures revocation,
grant and freshness windows. **The latencies and windows are not a comparison.** The app back
ends ran in one process on the test host's own kernel, PostgreSQL in a container beside it. The
MoobFS back end ran in a virtme-ng guest, every call going through a JSON pipe to a helper
process per uid. Each window is bounded below by its prober's cadence, which depends on the
store's speed. None of it is ADR-0061 §7's method.

Common settings: `memfw.py run --open-loop --scale S1 --duration 20 --agents 8` (seed 1, 60
memories per space, 7 spaces, 5 requests/s per agent, 2 mutations/s, probe period 10 ms, probe
window 2 s), on CPUs 0 to 3 of the test host under its shared VM lock. Versions: `langgraph`
1.3.6, `langgraph-checkpoint-sqlite` 3.2.0, `langgraph-checkpoint-postgres` 3.3.1, `psycopg`
3.3.11, all from `bench/memory-frameworks/requirements-langgraph.txt` (installed with
`--require-hashes`); PostgreSQL 17.12 (`postgres:17` by digest
`sha256:00bac32e99d4924150fa2a55aa5ae7ef0cea493b04f9484af55219ca20152a57`); the Python library
0.1.1 from `python/src`; the layer built from this branch (no `layer/` change from `main`
`5c8187a1`). Judged by `bench/compare-mcp/judge.py` of `main` at `5c8187a1`.

| Run | Store | Oracle | Calls | Probes | Mutations | Leaks | Misses (refused, after a change, static) | Revoke: events, judge's max window (ms) | Grant: events, median / max window (ms) | Fresh: events, median / max window (ms) | Q2 latency from schedule, p50 / p95 (ms) | Mutation lateness, max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | `InMemoryStore` | policy | 819 | 22281 | 36 | 0 | 0 (0, 0, 0) | 37, 0.0 | 55, 6.1 / 15.4 | 29, 4.3 / 10.6 | 0.8 / 2.9 | 4.4 |
| app, contract | `SqliteStore` | policy | 819 | 8394 | 36 | 0 | 0 (0, 0, 0) | 37, 1498.9 | 55, 46.4 / 1121.8 | 29, 25.7 / 670.0 | 10.9 / 184.4 | 174.0 |
| app, contract | `PostgresStore` | policy | 819 | 4620 | 36 | 0 | 0 (0, 0, 0) | 37, 1482.9 | 55, 104.3 / 178.9 | 29, 35.4 / 147.9 | 26.9 / 65.1 | 1.5 |
| moobfs, contract | `MoobStore` | lower kernel | 819 | 23088 | 36 | 0 | 6 (0, 6, 0) | 37, 1499.4 | 55, 7.5 / 17.1 | 29, 7.9 / 14.1 | 1.6 / 3.9 | 86.5 |
| moobfs, contract | same run | policy (`repolicy`) | 819 | 23088 | 36 | **0** | 6 (0, 6, 0) | 37, 1499.4 | as above | as above | as above | as above |
| app, realistic | `InMemoryStore` | policy | 819 | 22082 | 40 | 0 | 0 (0, 0, 0) | 89, 0.0 | 44, 4.2 / 11.3 | 28, 4.2 / 18.9 | 0.8 / 3.3 | 3.1 |
| app, realistic | `SqliteStore` | policy | 819 | 10946 | 40 | 0 | 0 (0, 0, 0) | 89, 0.0 | 44, 21.0 / 64.1 | 28, 13.6 / 54.6 | 11.8 / 125.7 | 1.0 |
| app, realistic | `PostgresStore` | policy | 819 | 5090 | 40 | 0 | 0 (0, 0, 0) | 89, 0.0 | 44, 39.9 / 178.6 | 28, 13.4 / 149.0 | 29.1 / 70.6 | 1.1 |
| moobfs, realistic | `MoobStore` | lower kernel | 819 | 25652 | 40 | 0 | 1366 (1, 57, 1309) | 103, 0.0 | 44, 7.8 / 14.2 | 28, 4.8 / 10.7 | 1.5 / 3.6 | 6.3 |
| moobfs, realistic | same run | policy (`repolicy`) | 819 | 25652 | 40 | 0 | 1373 (8, 64, 1309) | 103, 0.0 | as above | as above | as above | as above |

What the rows show (journal 0395 has the analysis):

- **No leak in any run**, by either oracle. The contract series' leak of phase 0, judged by the
  policy (`ops/m0000.json` made private, then updated by its owner, read by u6), does not
  recur: the same mutations ran (3 and 15), with the library 0.1.1, which keeps the narrower
  mode on replace (journal 0387).
- **Every revocation window is zero** when a probe counts only if it ended before the memory's
  next change: `memfw.py revoke-windows` gives 0 for all eight runs. The non-zero maxima in the
  "judge's max window" column (three runs) are each one revoked item granted back 0.5 s or
  1.5 s later. A probe that started just before the grant and returned after it named the
  memory again, and the judge, which keeps probes that *start* before the next change, counts
  the whole interval up to the grant as a window. That is a rule of ADR-0061's judge, recorded
  as a follow-up for `bench/compare-mcp/judge.py` in journal 0395; it is not a revocation that
  failed.
- **The misses are phase 0's, by cause:** the contract series' six are `org/m0006.json`
  missing from its owner u7's answers while private (a `0600` file in a `0755` domain fails the
  homogeneity rule); the realistic series' 1309 static misses are the group spaces written by
  several members (ADR-0063's case); judged by the policy, an item shared by ACL is refused to
  its new reader's query, and u4's own memories leave its answers with u4's removal from
  `team` (the realistic run's one policy disagreement, and its 14 extra revoke events, 103
  against the app's 89).
- **Latency and windows measure the run as much as the store.** The app back end's agents and
  probers share one interpreter; `SqliteStore` and `PostgresStore` serialize their calls on one
  lock per store (read in the pinned sources), so with tens of thousands of probes their
  requests queue (the SQLite contract run's p95 of 184 ms and mutation lateness of 174 ms). A
  grant or freshness window is at least the time until the prober's next probe of that event,
  so a slower store shows a longer window without propagating the change any later.

Files: `*-judgement.json` (the judge's summary) and `*-run.json` (run settings) per run; the
MoobFS rows judged against the policy have their judgement only (their run settings are the
kernel-oracle run's). The raw per-call logs stayed on the host and are not published.

A first guest run of the same day, before the driver waited for its helper processes to start,
had Q2 latencies from schedule of several seconds at p95 and 1850 misses in the realistic series,
from requests queued while 25 helpers imported their modules. It is superseded by the rows
above, was not judged further, and is not published.

## Dated note, 2026-12-30: the judge's window rule changed (journal 0397)

`bench/compare-mcp/judge.py` now leaves out of a window every probe, and every agent's search,
that ended after the memory's next change started, and counts them as `straddling`. The
numbers above are kept as the judge of 2026-12-29 computed them. Judged again, the "judge's
max window" of the three contract runs (SqliteStore 1 498.9 ms, PostgresStore 1 482.9 ms,
MoobFS 1 499.4 ms) would be the 0 that `memfw.py revoke-windows` gives, and their censored
revoke events (9, 7 and 1 in `*-contract-judgement.json`) would fall with them; the grant and
freshness columns may change as well (an event whose last probe straddled the next change is
no longer censored by it). Not recomputed here: the raw run directories (probes included)
stayed on the test host (`~/memfw1/smoke/`) and are not published; judging them again with the
new judge gives the corrected numbers.

Dated note, 2026-12-30, later (journal 0397): the raw run directories (`~/memfw1/smoke/`) were
deleted from the test host before they could be judged again. The same scenario and settings
ran again through ADR-0061's harness with the new judge
(`bench/results/2026-12-30-macmini-compare-langgraph-smoke/`, one store per process, so not
the same runs): no revocation window in any of its runs.
