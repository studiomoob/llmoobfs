# mem0 in the comparison harness: smoke of 2026-12-31 (ADR-0064, journal 0407)

*Note, 2026-12-31 (later the same day): the hybrid's retried create was fixed after this smoke
(journal 0407); the smoke was run again afterwards, with the same losses and no leak:
[`../2026-12-31-macmini-mem0-harness-smoke-3/`](../2026-12-31-macmini-mem0-harness-smoke-3/README.md).*

**Exploratory: one repetition per system and series, S1, not a comparison.** The `mem0-*`
systems of `bench/compare-mcp/` (journal 0407) on the test host, run on 2026-12-31 from branch
`claudiofp/mem0-harness` at `de21f7a4`, under the host's shared VM lock (taken at 09:49, released
at 10:03 Brasília time), on CPUs 0 to 3, in one virtme-ng guest per series (Linux 7.3.4-virtme,
4 vCPUs, 6 GB, a fresh ext4 disk) through `host-smoke.sh` with `CMCP_PY` and `CMCP_QDRANT`. The
layer was built from the same commit; the judge is that commit's (probes that straddle the next
change left out). dmesg showed no BUG, WARNING or Oops; mem0's `NoLLM` never raised.

Common settings (those of journals 0395, 0397 and 0401): `--scale S1 --agents 8 --rate 5
--mut-rate 2 --duration 20 --probe-period-ms 10 --probe-window-s 2`, seed 1, 60 memories per
space, 7 spaces, drain 2 s. `mem0ai` 2.2.1 and `qdrant-client` 1.21.0 from
`bench/memory-frameworks/requirements-mem0.txt` (`--require-hashes`, CPython 3.13.5); Qdrant
1.21.0, the binary of the pinned image (SHA-256 `ca3c12b7…00d9`), a fresh server per run on the
guest's loopback with a fresh API key, its storage in the guest's `/tmp`. mem0's
`MockEmbeddings` and no LLM: which memories a filter admits is measured, ranking is not.

- `mem0-app`: one mem0 `Memory` per process (8 agents, 8 probers, the mutator), not changing
  user; the LangGraph series' authorization with the application's tables in a second Qdrant
  collection. Oracle: the scenario's policy.
- `mem0-moobfs-post` (the default read path) and `mem0-moobfs-pre`: the hybrid of journal 0401
  on a `moobfs_layer` mount (`domain_depth=1`), each agent and prober as its user; the mutator
  through `mem0_helper.py` helpers per uid. Oracle: the lower kernel; `judge --policy` gives the
  second judgement.

Every run: exit 0, 819 calls, 36 (contract) or 40 (realistic) mutations, no mutation error, no
lost probe event, all 16 children ready before the clock started (0.06 s or less after the
forks on the app, 0.82 to 0.86 s on the hybrids).

| Run | Calls | Probes | Mutations | Gate diff. | Leaks | Misses (refused, after a change, static) | Revoke: events, censored, max (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Straddling | Q2 from schedule p50 / p95 (ms) | Q2 service p50 / p95 (ms) | Mutation lateness max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | 819 | 7 864 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 60.9 / 122.8 | 29, 0, 23.7 / 91.7 | 2 | 16.1 / 33.3 | 15.0 / 27.2 | 2.8 |
| post, contract (kernel) | 819 | 6 804 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 71.3 / 170.5 | 29, 0, 34.3 / 91.1 | 7 | 20.2 / 51.0 | 19.2 / 41.0 | 24.0 |
| post, contract (policy) | | | | | 0 | 0 | same | same | same | 7 | | | |
| pre, contract (kernel) | 819 | 14 540 | 36 | 0 | 0 | 6 (0, 6, 0) | 37, 0, 0 | 55, 0, 31.6 / 72.0 | 29, 1, 7.1 / 28.5 | 2 | 6.5 / 15.2 | 5.9 / 12.9 | 28.8 |
| pre, contract (policy) | | | | | 0 | 6 (0, 6, 0) | same | same | same | 2 | | | |
| app, realistic | 819 | 8 293 | 40 | 0 | 0 | 0 | 89, 0, 0 | 44, 0, 25.5 / 114.1 | 28, 0, 20.6 / 80.6 | 0 | 18.6 / 40.9 | 17.6 / 37.2 | 4.7 |
| post, realistic (kernel) | 819 | 12 036 | 40 | 0 | 0 | 1 (1, 1, 0) | 103, 0, 0 | 44, 6, 32.7 / 139.8 | 28, 0, 21.2 / 103.9 | 0 | 22.0 / 54.0 | 21.1 / 47.2 | 11.8 |
| post, realistic (policy) | | | | | 0 | 2 (2, 2, 0) | same | same | same | 0 | | | |
| pre, realistic (kernel) | 819 | 26 858 | 40 | 24 | 0 | 1 366 (1, 57, 1 309) | 103, 0, 0 | 44, 9, 9.2 / 42.7 | 28, 12, 5.2 / 11.5 | 0 | 5.3 / 13.7 | 4.8 / 13.3 | 26.7 |
| pre, realistic (policy) | | | | | 0 | 1 373 (8, 64, 1 309) | same | same | same | 0 | | | |

Errors returned to agents, in every run: `EACCES` for the searches of spaces the agent is not a
member of (the scenario's searches outside them), and `no-target` for reads before an agent had
seen a memory. The oracle and the policy disagreed once in each realistic MoobFS run (u4's own
`team` memories lost with u4's removal from `team`, as in journals 0395 and 0401).

Reading:

- **No leak in any of the ten judgements; every revocation window zero.**
- **The hybrids' losses are journal 0401's, to the unit:** `pre` misses what `MoobStore`
  misses (contract 6; realistic 1 366 by the kernel, 1 309 of them static, and 1 373 by the
  policy, with the realistic gate's 24 differences, the homogeneity rule of ADR-0063); `post`
  misses 1 by the kernel and 2 by the policy in the realistic series (u4's own memories after
  u4's removal from `team`, and the item shared by ACL that u8's search of `u2` refuses).
- **`pre` answers fastest, then the app, then `post`** (Q2 p50 6.5, 16.1 and 20.2 ms in the
  contract series): `post` reads every candidate's file as the caller after mem0's search of
  the whole space, and `mem0-app` reads the space's rows of the application's tables and, for a
  read by name, finds the memory's mem0 id by a search. One repetition; not a comparison.
- Grant and freshness windows of tens of milliseconds, whose medians equal the median delay of
  the first probe (within 0.2 ms, except `pre`'s realistic freshness, 5.2 against 9.5): the
  windows are as short as the probers can see, each prober's search taking milliseconds on 4
  vCPUs shared by 17 processes and the Qdrant server.

A first smoke the same morning (09:27 to 09:46 Brasília time, from `fdf0e93c`, the branch before the
readiness fix) is not published: each child made its `Memory` after the clock had started,
importing mem0's providers over the guest's shared filesystem, and the agents started 14 to 15
s late (Q2 p50 from schedule 5.3 to 7.8 s, service 9 to 33 ms). Its leaks (0), misses and gate
differences equalled this smoke's except `pre`'s realistic count (1 358 by the kernel); journal
0407 has its numbers.

| File | What it is |
| --- | --- |
| `<system>-<series>-judgement.json` | `judge.py`'s summary of each run; `moobfs-<post|pre>-policy-<series>-judgement.json` the copy judged against the scenario's policy (`harness.py judge --policy`) |
| `<system>-<series>-run.json` | the run's settings and counters (versions, read path, children's readiness) |
| `<system>-<series>-gate.json` | the gate's differences against the policy (only the realistic `pre` run has any) |
| `<system>-<series>-backend.json` | the Qdrant server: version, environment with the key masked, start time, exit status |

The raw run directories (agents' calls, probes, mutations) stayed on the test host and are not
published.
