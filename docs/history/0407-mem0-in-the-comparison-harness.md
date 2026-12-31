# 0407 — mem0 in the comparison harness: systems `mem0-app`, `mem0-moobfs-post` and `mem0-moobfs-pre`, one process per agent; the hybrid's two-step write tested; ranking without an LLM or network checked

Started: 2026-12-31, 08:41 Brasília time. Ended: 2026-12-31, 10:07 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session, about 1 h 26
min, of which about 36 minutes waiting for the test host's shared VM lock (08:55 to 09:27 and
09:46 to 09:50) and 33 minutes in the two smokes; that is calendar time, not effort. Estimate: the
move into the harness is part of ADR-0064 phase 4 for mem0 (M), as journal 0397 was for
LangGraph's phase 1; this step alone S–M.

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/mem0-harness`, from `origin/main` `d3c0826e`. Offline tests, a guest smoke on the
test host, a ranking probe on the test host. Every result is exploratory (one repetition, S1,
not ADR-0061 §7's method).

Written with Claude Code (an AI assistant, subagent of the maintainer's coordinating session);
no person reviewed the code or this record.

## Goal

The maintainer approved bringing every framework of ADR-0064 into ADR-0061's harness
(`bench/compare-mcp/`), as journal 0397 did for LangGraph, so that the measured campaign
(phase 5) runs all of them with one harness and one judge. This journal is mem0's part
(journal 0401's next step, the maintainer's decision 3 of 2026-12-30): systems `mem0-app`
(mem0 on Qdrant with the LangGraph series' authorization, one process per agent, as
`langgraph-postgres`) and the hybrid, `mem0-moobfs-post` (the default, by the maintainer's
decision of 2026-12-30) and `mem0-moobfs-pre`, with journal 0401's pins (mem0ai 2.2.1, Qdrant
1.21.0 by digest, hashed requirements). Also asked: an offline test of the hybrid's two-step
write (a vector without a file and a file without a vector invisible on both read paths), tests
only; and whether ranking can be exercised without an LLM or network, with a local model only
if it is pinned by hash and cached, proposed and not enabled.

## Decisions

- **A module of its own, `bench/compare-mcp/mem0sys.py`, beside `langgraphsys.py`.** It reuses
  `langgraphsys`'s plan, gate expectations, gate differences, mutator loop and `Opened`, and
  has its own `run`, children and `check`. Alternative: parametrize `langgraphsys.run` by
  framework. Rejected for this branch: two other branches add systems to the same registries
  on the same day, and the brief asks for additive changes only. Cost: about 150 lines of
  `run` and `_load` that repeat `langgraphsys`'s shape; a later refactor can join them.
  Shared files touched, each by a few added lines: `harness.py` (one import, the choices, the
  dispatch, two help texts), `guest-smoke.sh` (one `case` line and a comment), `host-smoke.sh`
  (comments).
- **A fresh Qdrant server per run, started by the harness.** `--qdrant BINARY` and `--state
  NEW_DIR` (its storage in `state/root`, mode 0700, mem0's SQLite histories in `state/hist`),
  on 127.0.0.1:6333 with a fresh API key, stopped after the load (`backend.json`), as journal
  0401's guest smoke and the `qdrant` system do. The key is in every child's environment.
- **`mem0-app`: the application's tables in the same Qdrant server, in a second collection**
  (`mem0fw_app`, `QdrantTables`: one point per row, its id a UUID made from the namespace and
  the key, writes with `wait=true`). The LangGraph series keeps them in its store's reserved
  namespace (the maintainer's decision of 2026-12-30); mem0's store is Qdrant. Alternative:
  rows as mem0 memories in a reserved `user_id`. Rejected: mem0's `add` embeds a text and
  makes its own id, and its metadata keeps only what a filter can match, not a table row.
- **A memory's mem0 id is found by a mem0 search on its space and key** (`Mem0AppStore`), since
  no process can keep journal 0401's in-memory map (`Mem0Store.ids`) for the others. It costs
  one mem0 search per update, delete and read by name.
- **Collection creation once, before the processes start**: a forked child makes one `Memory`
  (which creates mem0's collection and indexes), then exits, so that 17 or more processes do not
  race to create it; no client crosses a fork (each process opens its own after the fork).
- **The hybrid's agents and probers make their `Memory` as root and then become their user**,
  as `mem0_helper.main` does (the history file given to the user, mem0's lazy imports walked
  before the switch), then call `mem0_helper.Hybrid` in process (`HybridClient`, the role of
  `lg_backends.MoobClient`). The mutator and the oracle are journal 0401's helpers
  (`mem0_backends.HybridBackend`).
- **`mem0-standin`** runs `mem0-app`'s pipeline on stand-ins shared by processes (`SqliteMemory`
  for mem0's `Memory`, `lg_backends.SqliteStandIn` for the tables): the offline tests only,
  not measured.
- **The two-step write's recovery is tested, not changed.** A crashed create or forget leaves a
  vector without its file; a point mem0 loses leaves a file without a vector. Both are
  invisible to both read paths and to `get` (tested). The test also found that a create
  retried after a crash names the memory twice on both read paths (the orphan point keeps its
  key); recorded as an expected failure, not fixed (below, Open questions).
- **The clock starts when every child has its `Memory`.** Each agent and prober writes one
  byte to a pipe once its `Memory` is made; the harness then sets t0 one second ahead and
  sends it to the agents. And the first `Memory` is made in the harness's process before any
  fork (its clients closed after), so that the children inherit mem0's providers already
  imported. Found by the first smoke (below): without it the agents started 14 to 15 s after
  t0. `langgraphsys.py` sets t0 two seconds after the forks and is not changed here.
- **Ranking: a proposal, not enabled.** Result below.

## Changes

- `bench/compare-mcp/mem0sys.py` (new): the systems, `check`, `print_plan`, `QdrantTables`,
  `SqliteMemory`, `Mem0AppStore`, `HybridClient`, the Qdrant server, the children, the
  readiness barrier, `run`.
- `bench/compare-mcp/test_mem0sys.py` (new): seven tests (the stand-in run also checks that
  every child became ready).
- `bench/compare-mcp/harness.py`, `guest-smoke.sh`, `host-smoke.sh`: the additions above.
- `bench/memory-frameworks/test_mem0.py`: `TwoStepRecovery`, four tests (one an expected
  failure), with stand-ins for `moobfs.publish` and `moobfs.Domain` where user extended
  attributes do not exist.
- `bench/compare-mcp/README.md`, `bench/memory-frameworks/README.md`: the systems, how to run
  and read them; the recovery test.
- `bench/results/2026-12-31-macmini-mem0-harness-smoke/` (new), `bench/results/README.md`.
- ROADMAP E17 (mem0's clause only), CHANGELOG, `docs/references.md` §137, the history index.
- No change to `layer/`, `include/`, `python/src/moobfs`, `mem0_backends.py`, `mem0_helper.py`,
  `lg_backends.py`, `langgraphsys.py` or `judge.py`.

## Evidence

**Offline**, on the developer machine (macOS, Python 3.15.2, no mem0), from each test's
directory:

- `python3 -s -B -m unittest test_harness test_qdrant test_langgraph test_mem0sys` in
  `bench/compare-mcp`: 55 tests, OK, 4 skipped (Linux-only). `test_mem0sys` alone, with
  `-W error::ResourceWarning`: 7 tests, OK.
- `python3 -s -B -m unittest test_memfw test_mem0 test_letta test_aimemory` in
  `bench/memory-frameworks`: 59 tests, OK, 4 skipped, 1 expected failure.
- On the test host (Debian 13, CPython 3.13.5, the mem0 venv, user extended attributes on
  `/tmp`): `test_mem0`, 11 tests, OK, 1 skipped (the Qdrant test, no server named), 1
  expected failure; `TwoStepRecovery` ran there with `moobfs.publish` and `moobfs.Domain` as
  well as with the stand-ins.
- **Negative rounds** (scratch monkeypatches, not committed): `Mem0AppStore` without its lookup
  (every put a new mem0 memory) fails both `AppStore` tests; `QdrantTables.search` reading one
  scroll page fails `Tables`; the hybrid's `get` without its mem0 check fails
  `test_file_without_vector`; a `post` search that trusts mem0's candidates without reading
  their files fails `test_vector_without_file_after_a_crashed_create`. The expected failure
  fails for the stated reason (`['team/m0001.json', 'team/m0001.json', 'team/m0002.json']`).
- A first run of `mem0-app` on the test host (S0, 4 agents, 4 s, as an unprivileged user,
  outside any guest) failed twice before the smoke, both fixed: with `--state` on the host's
  disk, creating mem0's collection exceeded `qdrant-client`'s 5 s timeout while the host was
  busy (the later runs kept it in `/dev/shm` on the host and in the guest's `/tmp`; not a code
  change); and the tables' collection was made twice (`409`), now idempotent. The third run:
  98 calls, 1 776 probes, 6 mutations, 0 leaks, 0 misses, revocation windows 0.

**First guest smoke** (from `fdf0e93c`, lock taken at 09:27, ended 09:46 Brasília time; not
published; raw runs in `~/h-mem0/out-contract/` and `out-realistic/`): all six runs exit 0, 819
calls, no mutation error, no lost event, **0 leaks, revocation windows 0**, gate differences and
misses as in the second smoke except `pre`'s realistic count (1 358 by the kernel, 1 277
static). But every agent started 14 to 15 s after t0 (Q2 p50 from schedule 5.3 to 7.8 s, while
its service time was 9 to 33 ms), the app's mutator ran up to 14.2 s late, and the gate took 51
to 58 s: each child made its `Memory` after the clock started, and doing so took seconds in the
guest. On the host (outside the guest, with and without a network namespace) a `Memory` took
0.10 s, or 1.0 s for a process's first. The likely cause in the guest is a child importing
mem0's providers itself over the host's shared filesystem; not traced, but making the first
`Memory` before the forks brought the gate from 51–58 s to 3–4 s. Fixed in `de21f7a4`
(Decisions).

**Second guest smoke, the published one** (from `de21f7a4`, lock taken at 09:49, ended 10:03;
`bench/results/2026-12-31-macmini-mem0-harness-smoke/`): one virtme-ng guest per series (Linux
7.3.4, 4 vCPUs, 6 GB, a fresh ext4 disk), CPUs 0 to 3, `--scale S1 --agents 8 --rate 5
--mut-rate 2 --duration 20 --probe-period-ms 10 --probe-window-s 2`, judged by that commit's
judge, each MoobFS run also with `judge --policy`. Every run exit 0, 819 calls, 36 or 40
mutations, no mutation error, no lost event, all 16 children ready 0.06 s (app) or 0.82 to 0.86
s (hybrids) after the forks, gate 3 to 4 s; no BUG, WARNING or Oops; `NoLLM` never raised.
Losses first:

- `pre` misses what `MoobStore` misses, journal 0401's numbers to the unit: contract 6;
  realistic 1 366 by the kernel (1 309 static) and 1 373 by the policy, with 24 gate
  differences (`--gate report`).
- `post` realistic: 1 miss by the kernel, 2 by the policy (u4's own `team` memories after u4's
  removal, and the item shared by ACL refused to u8's search of `u2`), as journal 0401.
- **No leak in any of the ten judgements; every revocation window zero.** Straddling probes
  left out: 0 to 7 per run.
- Q2 latency from schedule, p50 / p95: app 16.1 / 33.3 ms (contract) and 18.6 / 40.9 ms
  (realistic); `post` 20.2 / 51.0 and 22.0 / 54.0 ms; `pre` 6.5 / 15.2 and 5.3 / 13.7 ms.
  Service-time medians about 1 ms lower. Mutation lateness at most 28.8 ms. Grant windows'
  medians 9 to 71 ms and freshness's 5 to 34 ms, equal to the first probe's delay: the probers'
  resolution. One repetition; not a comparison.

**Ranking without an LLM or network** (test host, outside the VM lock, CPUs 4 to 7, `nice`):
a separate venv, journal 0401's hashed requirements plus `fastembed` 0.10.1, `spacy` 3.8.21 and
`en_core_web_sm` 3.8.0 (60 wheels, `pip download` then `--no-index`; no pinned package changed
version: `pip freeze` before and after differ only by additions). The models were fetched once
into a fastembed cache, file by file from their pinned revisions (Hugging Face's listing API
answered `429` to the host that morning, so fastembed's own download failed; the file URLs
did not): `Qdrant/bm25` at `22b8d2af…e412` (31 files) and `Qdrant/bge-small-en-v1.5-onnx-Q` at
`aa8f8b06…ba55` (5 files, `model_optimized.onnx` SHA-256 `51f1bd0a…f2431`), 65 MB, every file's
SHA-256 recorded. Then, in a user and network namespace with loopback only (`unshare -rn`),
`HF_HUB_OFFLINE=1`, `FASTEMBED_CACHE_PATH` on that cache, a fresh Qdrant 1.21.0 and mem0 with
the `fastembed` embedder (384 dimensions) and `NoLLM`: five memories added with `infer=False`,
two searches ranked them by meaning (for "kernel CI failures": 0.666 the nightly kernel build
failure, 0.606 the CI matrix, then 0.26, 0.25, 0.19 the unrelated ones), mem0 loaded its BM25
encoder (`SparseTextEmbedding`) and both spaCy pipelines, with no network and no model
download. So mem0's ranking can be exercised offline with every file pinned by hash.

## Limitations

- One repetition per system and series, S1, 20 s: a smoke, not a measurement.
- `MockEmbeddings`: every candidate scores the same, so ranking is not exercised in the smoke.
- `mem0-app`'s latency includes the tables' reads (two or three Qdrant requests per search) and
  the mem0 search that finds a memory by name; journal 0401's app back end (threads in one
  process, tables in memory) did neither. Its numbers and journal 0401's are not comparable.
- The hybrid's agents hold Qdrant's API key: the vector store is outside the kernel's
  permission (journal 0401), unchanged here.
- The ranking probe used `unshare -rn` on the host, not the guest, and one model; whether a
  384-dimensional model changes the smoke's latency was not measured.

## Open questions for the maintainer

1. A create retried after a crash between mem0's write and the file's leaves an orphan point
   with the same key, and both read paths then name the memory twice (`TwoStepRecovery`'s
   expected failure). Fix in the hybrid (look the key up before `add` and reuse or delete the
   orphan; or drop duplicates by path on read), or leave it documented?
2. Ranking for the campaign: add `requirements-mem0-rank.in`/`.txt` (fastembed, spaCy and the
   `en_core_web_sm` wheel, hashed) and a pinned model cache (file list and SHA-256, fetched by a
   script from fixed revisions), behind an option off by default, so that ADR-0064's campaign
   can run one series with real ranking? The default stays `MockEmbeddings`.

3. `langgraphsys.py` starts its clock two seconds after the forks without waiting for its
   children; its smoke of journal 0397 did not show a late start, but the campaign could give
   both modules the readiness barrier of `mem0sys.py` (a shared change, left to the merge).

## Next steps

- The maintainer's session merges this branch with the Letta and ai-memory branches
  (additive conflicts only in `harness.py`, `guest-smoke.sh`, the READMEs, ROADMAP, CHANGELOG
  and the history index).
- Phase 5, the campaign, runs `mem0-app` and `mem0-moobfs-post` (and `pre` as the alternative)
  with ADR-0061 §7's method.
- **Left on the test host**, in `~/h-mem0/`: `src/` and `src2/` (`git archive`s of this branch
  at `fdf0e93c` and `de21f7a4`), `venv/` (from `requirements-mem0.txt`), `qdrant` (the pinned
  binary), `smoke.sh`, `smoke2.sh`, their logs and `nohup` files, the raw runs `out-contract/`,
  `out-realistic/` (first smoke), `out2-contract/`, `out2-realistic/` (second), `judged2/` (the
  `judge --policy` copies), `pub/` (the published summaries), `sum.py`, `table.py`,
  `netprobe.sh`, and `rank/` (the ranking probe: its venv, 60 wheels, the model cache, the
  scripts `setup.sh`, `fetch.py`, `offline.sh`, `probe.py` and the hash lists `wheels.sha256`,
  `cache.sha256`). To be deleted when the maintainer agrees.
