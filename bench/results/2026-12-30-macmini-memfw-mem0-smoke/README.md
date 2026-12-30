# Memory-framework series, mem0 smoke of 2026-12-30 (ADR-0064 phase 4, journal 0401)

These are exploratory smoke runs of the mem0 series, one repetition each, with no claimed
difference. **The latencies and windows are not a comparison**: the app back end is one
process whose agents' and probers' threads share one `Memory` and one application lock, the
hybrid gives every agent, prober and the mutator a helper process per uid, and each window is
bounded below by its prober's cadence. None of it is ADR-0061 §7's method.

Common settings: `mem0_run.py --scale S1 --duration 20 --agents 8` (seed 1, 60 memories per
space, 7 spaces, 5 requests/s per agent, 2 mutations/s, probe period 10 ms, probe window 2 s),
open loop. All six runs in **one** virtme-ng guest (Linux 7.3.4, 4 vCPUs, 6 GB, a fresh ext4
disk) on CPUs 0 to 3 of the test host under its shared VM lock, through
`bench/memory-frameworks/mem0-host-smoke.sh`: the app back end and the MoobFS hybrid share the
guest's kernel and the same Qdrant build. Versions: `mem0ai` 2.2.1 and `qdrant-client` 1.21.0
from `requirements-mem0.txt` (installed with `--require-hashes`); Qdrant 1.21.0, the binary of
`qdrant/qdrant:v1.21.0` by digest
`sha256:2cbc4543e574deb7df55e41eea0acfe577765ed5c3eebd850e9b6000466aeb23` (binary SHA-256
`ca3c12b7…400d9`), a fresh server with a fresh API key per run, on the guest's loopback;
`MockEmbeddings`; no LLM (`NoLLM` never raised). The Python library from `python/src`; the
layer built from the branch (no `layer/` change from `main`). The runs used the branch on its
first base, `aef9086d`; they were judged by `bench/compare-mcp/judge.py` of
`91561155` (journal 0397's rule on straddling probes). `rw` is `memfw.py revoke-windows`'s
cross-check. Hybrid `pre`: QUERY2 first, then mem0 on the readable keys; `post`: mem0 first,
then each candidate's file opened as the caller (`config-mem0.md`).

| Run | Oracle | Calls | Probes | Mutations (errors) | Leaks | Misses (refused, after a change, static) | Revoke: events, max window (ms); rw | Grant: events, median / max (ms) | Fresh: events, median / max (ms) | Q2 from schedule, p50 / p95 (ms) | Mutation lateness, max (ms) | Policy disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | policy | 819 | 4097 | 36 (0) | 0 | 0 (0, 0, 0) | 37, 0.0; 0.0 | 55, 78.8 / 207.2 | 29, 73.0 / 521.9 | 57.3 / 4558.1 | 969.9 | 0 |
| hybrid pre, contract | lower kernel | 819 | 11480 | 36 (0) | 0 | 6 (0, 6, 0) | 37, 0.0; 0.0 | 55, 38.8 / 85.9 | 29, 10.4 / 73.2 | 7.9 / 33.2 | 11.8 | 0 |
| hybrid pre, contract | policy (`repolicy`) | same run | | | **0** | 6 (0, 6, 0) | as above | | | | | |
| hybrid post, contract | lower kernel | 819 | 11430 | 36 (0) | 0 | 0 (0, 0, 0) | 37, 0.0; 0.0 | 55, 33.3 / 97.9 | 29, 18.6 / 53.8 | 8.9 / 28.1 | 1004.0 | 0 |
| hybrid post, contract | policy (`repolicy`) | same run | | | **0** | 0 (0, 0, 0) | as above | | | | | |
| app, realistic | policy | 819 | 5289 | 40 (0) | 0 | 0 (0, 0, 0) | 89, 0.0; 0.0 | 44, 50.0 / 1452.8 | 28, 26.4 / 930.9 | 29.8 / 2936.5 | 1566.0 | 0 |
| hybrid pre, realistic | lower kernel | 819 | 17299 | 40 (0) | 0 | 1366 (1, 57, 1309) | 103, 0.0; 0.0 | 44, 15.2 / 54.7 | 28, 4.7 / 10.7 | 5.5 / 16.4 | 129.7 | 1 |
| hybrid pre, realistic | policy (`repolicy`) | same run | | | **0** | 1373 (8, 64, 1309) | as above | | | | | |
| hybrid post, realistic | lower kernel | 819 | 14233 | 40 (0) | 0 | 1 (1, 1, 0) | 103, 0.0; 0.0 | 44, 14.5 / 72.2 | 28, 7.9 / 34.3 | 8.8 / 26.3 | 250.2 | 1 |
| hybrid post, realistic | policy (`repolicy`) | same run | | | **0** | 8 (8, 8, 0) | as above | | | | | |

(The judge counts a miss once in its total and in every cause that applies to it, so the
causes can add up to more than the total.)

What the rows show, MoobFS's losses first:

- **The `pre` hybrid misses what MoobStore misses, for the same reasons.** QUERY2 decides which
  files are candidates, so the realistic series loses the 1309 memories of group spaces
  written by several members (ADR-0063's case) and the contract series the six answers of
  `org/m0006.json` to its own owner while private (a `0600` file in a `0755` domain fails the
  homogeneity rule): the numbers of journal 0395's LangGraph runs, to the unit.
- **Membership revocation costs the member's own memories on both hybrids.** Judged by the
  policy, u4's own memories in `team` leave its answers once u4 is removed from `team` by an
  ACL on the domain directory (the one policy disagreement of each realistic run; in the
  `post` run, 7 of the 8 misses by the policy are u4's searches of `team`).
- **An item shared by ACL is refused to its reader's search on both hybrids.** u8, given
  `u:u8:r` on `u2/m0042.json` and `u:u8:x` on `u2/`, may read the file but not open `u2/` as a
  domain, so its search of `u2` is refused (the `post` run's one miss by the kernel). The app
  back end answers it.
- **What the hybrid does not cover** (stated, not measured): every agent process holds
  Qdrant's address and key, so a process that bypasses mem0 reads every vector and payload,
  the memories' text included. The kernel's permission covers mem0's read path through the
  files, not the vector store (`config-mem0.md`).
- **No leak in any run**, by either oracle; every revocation window is zero, by the judge and
  by `revoke-windows`.
- **The `post` hybrid has no homogeneity misses**: it opens each candidate's file as the caller
  instead of asking QUERY2, so files of several owners and narrower files stay answerable
  (contract 0 misses, realistic 1). Its cost is one `open` per candidate, made after mem0's
  search of the whole space.
- **Latency and windows measure the run as much as the store.** The app back end's p95 of
  seconds and its mutation lateness of about 1 to 1.6 s go with one process: its application
  lock is held across each mutation's mem0 call (as in the LangGraph series), and one
  forget (mem0's `delete`) took 256 ms there; why mem0's calls took that long in the guest was not
  investigated. One `post` contract mutation was also 1 s late (mutation 7, an update that
  took 309 ms). Not a comparison.

Files: `<run>-run.json` (the run's settings, as written) and `<run>-judgement.json` (the
judge's summary) for each run, `<run>-policy-<series>-judgement.json` for the `repolicy` copies.
The raw run directories are on the test host (journal 0401).
