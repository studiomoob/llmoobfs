# The integrated comparison harness after the shared changes: a smoke, 2026-12-31 (journal 0412)

**Exploratory: one repetition per system, S1, contract series only; a check that the shared
changes broke nothing, not a measurement.** Branch `claudiofp/harness-frameworks` (the Letta,
ai-memory and mem0 branches integrated, then journal 0412's three shared changes: one readiness
barrier, the collector's descendants and single counter error, an update told before the
oracle's second sample), from a `git archive` of `2431e7ea`. Test host: CPUs 0 to 3
(`taskset -c 0-3`), under the shared VM lock (held from 12:37 to 12:50 Brasília time); one
virtme-ng guest per framework (Linux 7.3.4-virtme, 4 vCPUs, 6 GB, a fresh ext4 disk) through
`host-smoke.sh`.

Not run: `langgraph-sqlite` failed at once in the guest (`guest-smoke.sh` gives the
`langgraph-*` systems no `--state`; journal 0397 ran the app systems on the host), and its
host run, with a second ai-memory guest (`aimemory-moobfs` over MCP, to show its MCP servers
counted, and `aimemory-moobfs-inproc` after the fix to its counters' path, below), waited for
the shared lock for over an hour behind another job and was cancelled. The LangGraph app
series and the MCP servers' count are therefore not shown in a guest.

Common settings: `--scale S1 --agents 8 --rate 5 --mut-rate 2 --duration 20 --probe-period-ms
10 --probe-window-s 2 --overlay contract`; Letta adds `--fresh-period-ms 2 --letta-write inplace
--gate report` (journal 0408's smoke); ai-memory runs `--mut-rate 1 --duration 60` (journal
0409's decision), the grant source `listing` (the default). Pythons: `langgraph-*` a venv with
LangGraph 1.3.6, `langgraph-checkpoint` 4.4.2 and `langgraph-checkpoint-sqlite` 3.2.0 (the
series' pins), `mem0-*` journal 0407's venv
(`requirements-mem0.txt`) with Qdrant 1.21.0, Letta and ai-memory the guest's Python; ai-memory
3.8.4's release binary. The
ranking option was not run. dmesg in every guest: no BUG, WARNING or Oops.

| Run | Calls | Probes | Gate diff. | Leaks | Misses | Revoke: events, censored, median / max (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Q2 from schedule p50 / p95 (ms) | Children ready (of 16), s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| langgraph-moobfs | 819 | 23 620 | 0 | 0 | 6 | 37, 0, 0 / 0 | 55, 0, 8.8 / 14.2 | 29, 1, 5.9 / 11.7 | 1.3 / 2.7 | 16, 0.00 |
| letta-plain | 819 | 42 388 | 0 | 0 | 0 | 37, 0, 0 / 0 | 55, 0, 11.9 / 25.7 | 29, 0, 1.0 / 9.5 | 2.9 / 6.7 | 16, 0.02 |
| letta-moobfs | 819 | 44 174 | 0 | 0 | 6 | 37, 0, 0 / 0 | 55, 0, 6.2 / 14.9 | 29, 0, 2.0 / 7.7 | 0.9 / 2.5 | 16, 0.03 |
| aimemory-moobfs-inproc | 2 359 | 29 591 | 0 | 0 | 0 | 74, 0, 44.1 / 66.0 | 42, 3, 2.5 / 9.8 | 39, 3, 1.4 / 11.0 | 1.4 / 1.8 | all (strict), 0.02 |
| mem0-moobfs-post | 819 | 6 701 | 0 | 0 | 0 | 37, 0, 0 / 0 | 55, 0, 77.3 / 179.8 | 29, 0, 29.2 / 88.8 | 20.4 / 47.6 | 16, 0.84 |

The kernel's judgement gives no leak on every run, and `judge --policy` none on the LangGraph,
Letta and mem0 runs; MoobFS's 6 misses are journal 0397's and 0408's (files the homogeneity rule
leaves out after a change). On `aimemory-moobfs-inproc`, `judge --policy` counts 51 leaks
against the scenario's full policy, the item events ai-memory cannot express (54 in journal
0409's smoke); ai-memory's revocation window is its grant sidecar's poll, as there (50.7 ms
median then, 44.1 ms now). `aimemory-moobfs-inproc` keeps its own load body and the barrier
in strict mode, so its `run.json` has `children_ready_s` but no count.

What the shared changes show:

- **Barrier.** Every run counts all 16 children ready before t0 (`run.json`'s
  `children_ready`); the LangGraph and Letta children were ready within 0.03 s of the forks,
  mem0's in 0.84 s (each makes a `Memory`), ai-memory's as in journal 0409.
- **An update told before the oracle's second sample.** In every run each successful update's
  `notified` precedes its `sampled` and each permission change's follows it
  (`mutations.jsonl`); no update changed any user's readability between the two samples. The
  freshness windows fall where the second sample used to bound them: against the same systems'
  earlier smokes (journals 0397, 0408, 0407; one repetition each, so only the direction is
  read), the fresh median went from 3.6 to 1.0 ms on `letta-plain`, 3.1 to 2.0 ms on
  `letta-moobfs`, 7.7 to 5.9 ms on `langgraph-moobfs` and 37.1 to 29.2 ms on
  `mem0-moobfs-post`. Revoke and grant windows are as before.
- **The collector.** The Letta probers are sampled with their two probing processes (3 processes
  per role); `aimemory-moobfs-inproc` has no MCP server (its agents and probers are one process
  each, as measured), and `aimemory-moobfs`, which has, was not run; `letta-plain`'s resources record the missing layer's counter error once
  (in its first sample) instead of in all 23. The first round showed that ai-memory's counters
  had never been read (`ENOTTY` at the workspace, below the wiki's mount, in every sample since
  journal 0409); with the change, the first sample recorded that once and stopped. The fix
  (`aimemorysys.py` passes the wiki, the mount's root, to the collector; commit `9f4c86c6`) is
  committed but not run in a guest.

One difference not explained by the changes: `mem0-moobfs-post`'s mutation lateness peaked at
394.5 ms (6.3 ms in journal 0407's third smoke); one repetition, not investigated further.

| File | What it is |
| --- | --- |
| `<system>-contract-judgement.json` | `judge.py`'s summary (the kernel's, or the policy on the app systems) |
| `<system>-policy-contract-judgement.json` | the copy judged against the scenario's policy (`judge --policy`) |
| `<system>-contract-run.json` | settings and counters (`children_ready`, `children_ready_s`, `update_notified`) |
| `<system>-contract-gate.json` | the gate's differences against the policy (none) |

The raw run directories (probes, agents, mutations, resources) stayed on the test host and are
not published.
