# mem0's ranking option in the comparison harness: one exploratory run, 2026-12-31 (ADR-0064, journal 0407)

**Exploratory: one run, one system, one series; overloaded; not a comparison.** `mem0-moobfs-post`
with `--mem0-rank` (fastembed `BAAI/bge-small-en-v1.5`, 384 dimensions; mem0's BM25 encoder
`Qdrant/bm25`; spaCy `en_core_web_sm`; all from a cache made by `mem0_rank_fetch.py`, with
`HF_HUB_OFFLINE=1`), in a 12 GB guest (`CMCP_MEM=12G`, the maintainer's decision of 2026-12-31,
after the same run in a 6 GB guest ran out of memory). Run from branch `claudiofp/mem0-harness`
at `03781447` (a `git archive`), under the test host's shared VM lock (taken at 12:06, released
at 12:12 Brasília time; no other guest up, 15.0 GB available on the host before the start), on
CPUs 0 to 3, one virtme-ng guest (Linux 7.3.4-virtme, 4 vCPUs, 12 GB, a fresh ext4 disk), the
Python of a venv from `requirements-mem0-rank.txt`. Otherwise the smokes' settings
([`../2026-12-31-macmini-mem0-harness-smoke-3/`](../2026-12-31-macmini-mem0-harness-smoke-3/README.md)):
contract series, `--scale S1 --agents 8 --rate 5 --mut-rate 2 --duration 20 --probe-period-ms 10
--probe-window-s 2`, Qdrant 1.21.0, no LLM. No BUG, WARNING, Oops or OOM kill in the console;
the guest's available memory never fell below 5.0 GB (the processes' resident sum peaked at
10.4 GB).

| Run | Calls | Probes | Mutations | Gate diff. | Leaks | Misses | Revoke: events, censored, max (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Straddling | Q2 from schedule p50 / p95 (ms) | Q2 service p50 / p95 (ms) | Mutation lateness max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| post + ranking, contract (kernel) | 819 | 106 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 458.3 / 1 983.4 | 29, 0, 29.5 / 1 550.7 | 1 | 24 121.1 / 35 839.0 | 885.9 / 2 114.4 | 6 209.1 |
| post + ranking, contract (policy) | | | | | 0 | 0 | same | same | same | 1 | | | |

Reading:

- **No leak, no miss, every revocation window zero, in both judgements**; the gate matched the
  policy. Ranking does not change which memories a filter admits in the hybrid: the file is
  read as the caller after mem0's search, whatever the order.
- **The load overran the host.** Each search embeds the query with the ONNX model, encodes it
  with BM25 and lemmatizes it with spaCy, in each of 8 agents and 8 probers on 4 vCPUs: Q2's
  service time is 886 ms at the median (22.4 ms with `MockEmbeddings` in the third smoke), the
  open loop fell 24 s behind its schedule, the 20 s load took 56.6 s to drain, the mutator ran
  up to 6.2 s late, and the probers made 106 probes (6 757 in the third smoke). The windows
  above are bounded by that probe rate, not by the store; read them as "no leak seen", not as
  window lengths.
- The startup also grows: the 420 initial memories took 181.7 s to store (122 s without
  ranking), the gate 41.0 s (3 s), and the 16 children were ready 15.7 s after the forks (0.85
  s), each loading the models.

For a measured ranking series, the scenario would need a lower rate or fewer agents per vCPU;
that is a campaign decision (journal 0407).

Dated note, 2026-12-31 (journal 0412): the maintainer decided that the campaign measures
ranking as a series of its own at a lower rate, the same 8 agents at about 0.5 requests a
second each, in the 12 GB guest, and reports ranking against `MockEmbeddings` at that same
rate. That series has not been run.

| File | What it is |
| --- | --- |
| `moobfs-post-rank-contract-judgement.json` | `judge.py`'s summary; `moobfs-post-rank-policy-contract-judgement.json` the copy judged against the scenario's policy |
| `moobfs-post-rank-contract-run.json` | settings and counters (`embedder`, `ranking: true`, `children_ready`) |
| `moobfs-post-rank-contract-gate.json` | the gate's differences against the policy (none) |
| `moobfs-post-rank-contract-backend.json` | the Qdrant server, the key masked |

The raw run directory stayed on the test host and is not published.
