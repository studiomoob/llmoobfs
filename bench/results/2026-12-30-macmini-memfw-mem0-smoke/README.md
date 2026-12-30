# Memory-framework series, mem0 smoke of 2026-12-30 (ADR-0064 phase 4, journal 0401)

*Dated note, 2026-12-30: this directory holds the second run, 10:04 to 10:19 Brasília time, made
after the maintainer's decisions of that day (the hybrid keeps text and metadata only in the
MoobFS files; `post` is its default read path). It supersedes the first run, 08:42 to 08:57
Brasília time, whose hybrid kept the text and metadata in Qdrant too; that run's files are in
this directory's Git history (the branch's first commit of results) and its raw runs on the test
host (`~/mem0fw/s1/`), and journal 0401 records its table. The app back end did not change
between the two runs.*

These are exploratory smoke runs of the mem0 series, one repetition each, with no claimed
difference. **The latencies and windows are not a comparison**: the app back end is one
process whose agents' and probers' threads share one `Memory` and one application lock, the
hybrid gives every agent, prober and the mutator a helper process per uid, and each window is
bounded below by its prober's cadence. None of it is ADR-0061 §7's method.

Common settings: `mem0_run.py --scale S1 --duration 20 --agents 8` (seed 1, 60 memories per
space, 7 spaces, 5 requests/s per agent, 2 mutations/s, probe period 10 ms, probe window 2 s),
open loop. All six runs, 10:04 to 10:19 Brasília time, in **one** virtme-ng guest (Linux 7.3.4,
4 vCPUs, 6 GB, a fresh ext4 disk) on CPUs 0 to 3 of the test host under its shared VM lock,
through `bench/memory-frameworks/mem0-host-smoke.sh`: the app back end and the MoobFS hybrid
share the guest's kernel and the same Qdrant build. Versions: `mem0ai` 2.2.1 and `qdrant-client`
1.21.0 from `requirements-mem0.txt` (installed with `--require-hashes`); Qdrant 1.21.0, the
binary of `qdrant/qdrant:v1.21.0` by digest
`sha256:2cbc4543e574deb7df55e41eea0acfe577765ed5c3eebd850e9b6000466aeb23` (binary SHA-256
`ca3c12b7…400d9`), a fresh server with a fresh API key per run, on the guest's loopback;
`MockEmbeddings`; no LLM (`NoLLM` never raised). The Python library from `python/src`; the layer
built from the branch (no `layer/` change from `main`). The runs used the branch with the
maintainer's decisions implemented, on `main` `8b93899f`, and were judged by that `main`'s
`bench/compare-mcp/judge.py` (journal 0397's rule on straddling probes). `rw` is `memfw.py
revoke-windows`'s cross-check. In the hybrid, Qdrant's points hold the vector, the space, the
key and the path, no text and no metadata; `post` (the default): mem0 searches the space, then
each candidate's file is read as the caller and its metadata matched; `pre`: QUERY2 first, then
mem0 on the readable keys (`config-mem0.md`).

| Run | Oracle | Calls | Probes | Mutations (errors) | Leaks | Misses (refused, after a change, static) | Revoke: events, max window (ms); rw | Grant: events, median / max (ms) | Fresh: events, median / max (ms) | Q2 from schedule, p50 / p95 (ms) | Mutation lateness, max (ms) | Policy disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | policy | 819 | 5719 | 36 (0) | 0 | 0 (0, 0, 0) | 37, 0.0; 0.0 | 55, 76.5 / 189.2 | 29, 53.5 / 123.1 | 21.8 / 190.7 | 13.8 | 0 |
| hybrid post, contract | lower kernel | 819 | 5429 | 36 (0) | 0 | 0 (0, 0, 0) | 37, 0.0; 0.0 | 55, 88.4 / 209.4 | 29, 46.0 / 95.5 | 22.5 / 65.2 | 19.3 | 0 |
| hybrid post, contract | policy (`repolicy`) | same run | | | **0** | 0 (0, 0, 0) | as above | | | | | |
| hybrid pre, contract | lower kernel | 819 | 11777 | 36 (0) | 0 | 6 (0, 6, 0) | 37, 0.0; 0.0 | 55, 40.4 / 109.6 | 29, 11.9 / 55.5 | 8.0 / 28.9 | 8.4 | 0 |
| hybrid pre, contract | policy (`repolicy`) | same run | | | **0** | 6 (0, 6, 0) | as above | | | | | |
| app, realistic | policy | 819 | 5438 | 40 (0) | 0 | 0 (0, 0, 0) | 89, 0.0; 0.0 | 44, 60.5 / 1078.9 | 28, 40.3 / 220.0 | 25.9 / 1172.0 | 720.0 | 0 |
| hybrid post, realistic | lower kernel | 819 | 6835 | 40 (0) | 0 | 1 (1, 1, 0) | 103, 0.0; 0.0 | 44, 36.2 / 171.6 | 28, 15.1 / 115.5 | 25.8 / 59.5 | 35.9 | 1 |
| hybrid post, realistic | policy (`repolicy`) | same run | | | **0** | 2 (2, 2, 0) | as above | | | | | |
| hybrid pre, realistic | lower kernel | 819 | 18035 | 40 (0) | 0 | 1366 (1, 57, 1309) | 103, 0.0; 0.0 | 44, 10.3 / 44.7 | 28, 4.6 / 13.3 | 5.4 / 14.5 | 64.3 | 1 |
| hybrid pre, realistic | policy (`repolicy`) | same run | | | **0** | 1373 (8, 64, 1309) | as above | | | | | |

(The judge counts a miss once in its total and in every cause that applies to it, so the
causes can add up to more than the total.)

What the rows show, MoobFS's losses first:

- **The `pre` hybrid misses what MoobStore misses, for the same reasons.** QUERY2 decides which
  files are candidates, so the realistic series loses the 1309 memories of group spaces
  written by several members (ADR-0063's case) and the contract series the six answers of
  `org/m0006.json` to its own owner while private (a `0600` file in a `0755` domain fails the
  homogeneity rule): the numbers of journal 0395's LangGraph runs, and of the first run, to the
  unit.
- **Membership revocation costs the member's own memories on both hybrids.** Judged by the
  policy, u4's own memories in `team` leave its answers once u4 is removed from `team` by an
  ACL on the domain directory (the one policy disagreement of each realistic run; the `post`
  run's second miss by the policy, `team/m0035.json`).
- **An item shared by ACL is refused to its reader's search on both hybrids.** u8, given
  `u:u8:r` on `u2/m0042.json` and `u:u8:x` on `u2/`, may read the file but not open `u2/` as a
  domain, so its search of `u2` is refused (the `post` run's one miss by the kernel). The app
  back end answers it.
- **`post` is slower than `pre` and answered fewer probes.** It reads every candidate's file
  (since the metadata left Qdrant, to match the filter), after mem0's search of the whole
  space: Q2 p50 22.5 and 25.8 ms against `pre`'s 8.0 and 5.4 ms, and in 20 s its probers made
  5429 and 6835 probes against `pre`'s 11777 and 18035. The first run's `post`, which only
  opened each file and filtered in Qdrant, had 8.9 and 8.8 ms. One repetition; not a
  comparison.
- **What the hybrid still does not cover** (stated): every agent process holds Qdrant's
  address and key, so a process that bypasses mem0 can read every vector and every point's
  space, key and path, and can change or delete points. It no longer reads a memory's text or
  metadata there (`test_mem0.py`: `test_text_and_metadata_only_in_files`, and
  `HybridOnQdrant` on a real server, both passed on the test host).
- **No leak in any run**, by either oracle; every revocation window is zero, by the judge and
  by `revoke-windows`.
- **The `post` hybrid has no homogeneity misses**: contract 0; realistic 1 by the kernel and 2
  by the policy, the two losses above.
- **Latency and windows measure the run as much as the store.** The app back end is one
  process whose application lock is held across each mutation's mem0 call; its realistic
  run's mutation lateness reached 720 ms and its Q2 p95 1.2 s (the first run: 1.6 s and 2.9
  s). Not a comparison.

Files: `<run>-run.json` (the run's settings, as written) and `<run>-judgement.json` (the
judge's summary) for each run, `<run>-policy-<series>-judgement.json` for the `repolicy` copies.
The raw run directories are on the test host, `~/mem0fw/s1b/` (journal 0401).
