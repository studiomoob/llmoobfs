# LangGraph's stores in the comparison harness: smoke of 2026-12-30 (ADR-0064 §6, journal 0397)

**Exploratory: one repetition per system and series, S1, not a comparison.** The `langgraph-*`
systems of `bench/compare-mcp/` (journal 0397) on the test host, run on 2026-12-30 from branch
`claudiofp/compare-judge-memfw` at `40629b01`, under the host's shared VM lock, on CPUs 0 to 3.
Every agent and prober is its own process with its own store; the judge is the one of that
commit (probes that straddle the next change left out).

Common settings (those of journal 0395): `--scale S1 --agents 8 --rate 5 --mut-rate 2
--duration 20 --probe-period-ms 10 --probe-window-s 2`, seed 1, 60 memories per space, 7 spaces,
drain 2 s. LangGraph and its stores from `bench/memory-frameworks/requirements-langgraph.txt`
(`--require-hashes`, CPython 3.13.5).

- `langgraph-sqlite`: on the host (Debian 13, kernel 6.12.111), as an unprivileged user,
  `SqliteStore` on one file in `--state`, 17 processes (8 agents, 8 probers, the mutator).
- `langgraph-postgres`: on the host, one `PostgresStore` (one connection, no pool) per process,
  PostgreSQL 17.12 in a container (`postgres` by digest
  `sha256:00bac32e99d4924150fa2a55aa5ae7ef0cea493b04f9484af55219ca20152a57`, CPUs 0 to 3), one
  new database per run.
- `langgraph-moobfs`: `MoobStore` on a `moobfs_layer` mount in a virtme-ng guest (Linux
  7.3.4-virtme, 4 vCPUs, 6 GB, a fresh ext4 disk) through `host-smoke.sh` with `CMCP_PY`, the
  layer built from the same commit, the library from `python/src`. dmesg showed no BUG,
  WARNING or Oops. `judge --policy` gives the second judgement.

| Run | Calls | Probes | Events (mutations) | Gate diff. | Leaks | Misses (refused, after a change, static) | Revoke: events, censored, max (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Straddling probes | Q2 from schedule p50 / p95 (ms) | Mutation lateness max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sqlite, contract | 819 | 9 497 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 46.4 / 113.9 | 29, 0, 26.8 / 873.8 | 1 | 38.8 / 1 481.8 | 101.1 |
| sqlite, realistic | 819 | 11 672 | 40 | 0 | 0 | 0 | 89, 0, 0 | 44, 0, 25.3 / 1 495.1 | 28, 0, 51.9 / 393.0 | 0 | 37.7 / 3 753.6 | 1 951.9 |
| postgres, contract | 819 | 14 653 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 24.4 / 74.7 | 29, 0, 14.9 / 35.3 | 5 | 8.0 / 17.0 | 54.2 |
| postgres, realistic | 819 | 15 709 | 40 | 0 | 0 | 0 | 89, 0, 0 | 44, 0, 11.5 / 71.7 | 28, 0, 12.4 / 74.9 | 1 | 7.9 / 30.8 | 206.0 |
| moobfs, contract (kernel) | 819 | 23 611 | 36 | 0 | 0 | 6 (0, 6, 0) | 37, 0, 0 | 55, 0, 9.2 / 21.7 | 29, 1, 7.7 / 14.2 | 0 | 1.4 / 3.2 | 1 062.0 |
| moobfs, contract (policy) | | | | | 0 | 6 (0, 6, 0) | same | same | same | 0 | | |
| moobfs, realistic (kernel) | 819 | 33 816 | 40 | 24 | 0 | 1 363 (1, 54, 1 309) | 103, 0, 0 | 44, 9, 8.1 / 14.6 | 28, 12, 7.1 / 13.4 | 0 | 1.2 / 3.0 | 532.2 |
| moobfs, realistic (policy) | | | | | 0 | 1 370 (8, 61, 1 309) | same | same | same | 0 | | |

Errors returned to agents, in every run: `EACCES` for the searches of spaces the agent is not a
member of (the scenario's 10 % of searches outside them), and `no-target` for reads before an
agent had seen a memory. No mutation failed, no probe event was lost, no thread or process
failed; the oracle and the policy disagreed once in the realistic MoobFS run (u4's own memories
lost with u4's removal from `team`, as in journal 0395).

Reading:

- **No leak in any run**, by either oracle. No revocation window: every revoked memory was gone
  from the first probe that ended before the memory's next change.
- **MoobFS's misses and gate differences are journal 0395's:** the contract series' six are the
  owner's own private item in a public space; the realistic gate's 24 differences are every
  member of `team` and `ops` missing the memories of group spaces written by several members
  (the homogeneity rule, ADR-0063), and they account for the 1 309 static misses.
- **One store per process removes the single lock of journal 0395's PostgresStore runs** (Q2 p50
  8 ms here against 27–29 ms there), not a comparison either. **SQLite's file is the bottleneck
  with 17 processes:** p95 of 1.5 and 3.8 s, a grant window of 1.5 s and a mutator up to 1.95 s
  late in the realistic run; no `database is locked` error reached a process.
- The mutator on MoobFS ran up to 1.06 s late (it asks nine helpers before and after each call,
  while 16 processes probe and search on 4 vCPUs). Windows are measured from the call's return,
  so lateness moves the events, not the windows.

| File | What it is |
| --- | --- |
| `*-judgement.json` | `judge.py`'s summary of each run; `moobfs-policy-*` the copy judged against the scenario's policy (`harness.py judge --policy`) |
| `*-run.json` | the run's settings and counters |
| `*-gate.json` | the gate's differences against the policy (only the realistic MoobFS run has any) |

The raw run directories (agents' calls, probes, mutations) stayed on the test host and are not
published.
