# 0407 — mem0 in the comparison harness: systems `mem0-app`, `mem0-moobfs-post` and `mem0-moobfs-pre`, one process per agent; the hybrid's two-step write tested and its retried create fixed; ranking without an LLM or network as an option

Started: 2026-12-31, 08:41 Brasília time. Ended: 2026-12-31, 10:07 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session, about 1 h 26
min, of which about 36 minutes waiting for the test host's shared VM lock (08:55 to 09:27 and
09:46 to 09:50) and 33 minutes in the two smokes; that is calendar time, not effort. Second
round, after the maintainer's decisions: 10:12 to 11:35 Brasília time, about 1 h 23 min of
calendar time, of which about 18 minutes waiting for the lock (10:25 to 10:43), 13 minutes in
the third smoke and 31 minutes in the ranking run that ran out of memory. Third round (the 12
GB guest): 11:45 to 12:20 Brasília time, about 35 min of calendar time, of which about 16
minutes waiting for the lock and 6 minutes in the run. Estimate: the
move into the harness is part of ADR-0064 phase 4 for mem0 (M), as journal 0397 was for
LangGraph's phase 1; this step alone S–M.

Status: **implemented on a local branch, not pushed, no pull request**; second round (the
maintainer's decisions of 2026-12-31) implemented on the same branch. Branch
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

The maintainer decided on 2026-12-31, after the first round of this journal (whose open
questions 1 to 3 below are kept as they were asked, each with its answer):

- **The hybrid's retried create is fixed on both sides, in the bench code only**
  (`mem0_helper.Hybrid`; not `python/src/moobfs`). Write side: before `add`, `create` looks up
  mem0's points that name the key in the space (a search filtered on `user_id` and `key`) and
  deletes them. Such a point is normally an orphan of a create that crashed between its two
  steps (or of a forget that removed the file and crashed before mem0's delete); if the key is
  live, its point is replaced as well and the file, rewritten last, names the new point, so one
  point per key remains either way. Read
  side: both read paths name each file once; `pre`, which cuts mem0's result at the limit,
  asks mem0 for more when duplicates took places, up to `QUERY_TOP`. Either half alone fixes
  the case the first round found; both are kept because the read half also covers points the
  write half cannot see (a create racing another create of the same key, a point added
  outside the hybrid). This is an instance of roadmap E23's pattern (an atomic write pattern
  for hybrids, proposed in journal 0406): recovery that makes an orphan vector harmless and
  removes it. It is not E23's full pattern: the hybrid still writes mem0 first and the file
  last, and nothing lists orphans in bulk.
- **Ranking becomes an option, off by default**: hashed requirements
  (`requirements-mem0-rank.in`/`.txt`), a model cache pinned file by file
  (`mem0-rank-models.txt`, SHA-256 per file) and a fetch script that downloads file by file
  without Hugging Face's listing API (`mem0_rank_fetch.py`); `--mem0-rank CACHE` in the harness
  and `--rank CACHE` in `mem0_run.py` enable fastembed's BM25, the bge-small ONNX model and
  spaCy, with `HF_HUB_OFFLINE=1`. The default stays `MockEmbeddings`.
- **Ranking runs use a 12 GB guest** (the maintainer's answer to open question 4, after the
  ranking run below ran out of memory in 6 GB): every process keeps its own model; the test
  host has 15 GB, so 16 GB does not fit. `host-smoke.sh` takes `CMCP_MEM` (default `6G`); a
  ranking run sets `CMCP_MEM=12G` and starts only when no other guest is up. Other runs keep
  6 GB. If 12 GB had run out of memory too, the run was to stop there, without switching to a
  shared embedder.
- **The readiness barrier for `langgraphsys.py` is left to the maintainer**, who applies it when
  merging the mem0, Letta and ai-memory branches. Not changed here.

The decisions of the first round:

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
- **The two-step write's recovery is tested, not changed** (first round). A crashed create or
  forget leaves a vector without its file; a point mem0 loses leaves a file without a vector.
  Both are invisible to both read paths and to `get` (tested). The test also found that a
  create retried after a crash names the memory twice on both read paths (the orphan point
  keeps its key); recorded as an expected failure, then fixed by the maintainer's decision
  above.
- **The clock starts when every child has its `Memory`.** Each agent and prober writes one
  byte to a pipe once its `Memory` is made; the harness then sets t0 one second ahead and
  sends it to the agents. And the first `Memory` is made in the harness's process before any
  fork (its clients closed after), so that the children inherit mem0's providers already
  imported. Found by the first smoke (below): without it the agents started 14 to 15 s after
  t0. `langgraphsys.py` sets t0 two seconds after the forks and is not changed here.
- **Ranking: a proposal, not enabled** (first round). Result below; made an option by the
  maintainer's decision above.
- **The ranking requirements hold `openai` and `posthog` at `requirements-mem0.txt`'s
  versions.** Compiled alone, `requirements-mem0-rank.in` took `openai` 3.77.0 and `posthog`
  8.21.1; pinned back in the `.in` file, every package of `requirements-mem0.txt` has the same
  version in both files (75 against 33 packages), so a ranking run differs from the default
  only by the embedder and its dependencies.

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
- After the maintainer's decisions: `mem0_helper.py` (`Hybrid.create` deletes a key's orphan
  points before `add`; `unique()`; both read paths drop a second point of one file);
  `test_mem0.py` (`TwoStepRecovery`: the expected failure is now a passing test of the write
  half, and a new test of the read half, three points for one file and a limit that counts
  files); `mem0_backends.py` (`RANK_ENV`, `rank_cache()`, `offline_env()`, `embedder_name()`;
  `make_memory()` uses fastembed's embedder when the option is set), `mem0_run.py` (`--rank`),
  `harness.py` (`--mem0-rank`, one argument), `mem0sys.py` (the option, its check, `run.json`'s
  `embedder` and `ranking`); new: `requirements-mem0-rank.in`, `requirements-mem0-rank.txt`,
  `mem0-rank-models.txt`, `mem0_rank_fetch.py`, `test_mem0_rank_fetch.py` (four tests).
- `mem0sys.py`'s readiness barrier has a time limit (`READY_TIMEOUT_S`, 300 s,
  `MEM0FW_READY_TIMEOUT_S`) and `test_mem0sys.py` a test of it (`ReadyTimeout`), after the
  ranking run below; `bench/results/2026-12-31-macmini-mem0-harness-smoke-3/` (new) and a dated
  note in the second smoke's README.
- No change to `layer/`, `include/`, `python/src/moobfs`, `lg_backends.py`, `langgraphsys.py` or
  `judge.py`.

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

**After the maintainer's decisions** (second round, same day):

- Offline, developer machine: `bench/compare-mcp`, 56 tests (with `ReadyTimeout`), OK, 4 skipped;
  `bench/memory-frameworks` (`test_memfw test_mem0 test_letta test_aimemory
  test_mem0_rank_fetch`), 64 tests, OK, 4 skipped, no expected failure left.
- Test host, CPython 3.13.5, the mem0 venv, `moobfs.publish` and `moobfs.Domain` real:
  `test_mem0 test_mem0_rank_fetch`, 16 tests, OK, 1 skipped; and `test_mem0.HybridOnQdrant`
  on a fresh Qdrant 1.21.0 inside `unshare -rn` (the write half's lookup against mem0 and
  Qdrant themselves), OK.
- **Negative round of the fix** (scratch copies, not committed): `Hybrid.create` without the
  orphan lookup fails `test_retry_after_a_crashed_create_names_the_memory_once` (the orphan
  point stays: three points for two memories), and the read paths without `unique()` and the
  `post` path's repeat check fail `test_two_points_for_one_file_are_named_once`; each half
  removed alone fails exactly its own test.
- **The ranking option, built from the committed files** (test host, outside the VM lock, CPUs 4
  to 7, 10:24 to 10:26): a venv from `requirements-mem0-rank.txt` with `pip install
  --require-hashes --no-deps` (`pip check`: no broken requirements); `mem0_rank_fetch.py`
  fetched 36 files (65 MB) into a new cache and `--check` printed `MEM0_RANK_CACHE_OK`. Then in
  `unshare -rn` (loopback only; a connection to the model host fails with `gaierror`), with
  `MEM0FW_RANK_CACHE` set, `mem0_backends.make_memory()` built mem0 with
  `FastEmbedEmbedding`, `HF_HUB_OFFLINE=1`, and mem0's BM25 encoder loaded; four memories
  ranked for "kernel CI failures": 0.582 the nightly kernel build failure, 0.521 the CI matrix,
  0.262 and 0.192 the unrelated two. No file in the cache was written by the run.
- **Third guest smoke** (from `da2794d2`, lock taken at 10:43, released at 10:56; published in
  `bench/results/2026-12-31-macmini-mem0-harness-smoke-3/`): the second smoke's settings, all
  six runs exit 0, 819 calls, no mutation error, no lost event, all 16 children ready, no BUG,
  WARNING or Oops. **0 leaks in the ten judgements, revocation windows 0.** Misses: app 0 and
  0; `post` 0 and 1 (2 by the policy); `pre` 6 and 1 365 by the kernel (1 309 static), 1 372 by
  the policy, gate 24. Q2 p50 / p95 from schedule: app 16.0 / 31.1 (contract) and 18.8 / 44.4 ms
  (realistic); `post` 22.4 / 56.5 and 20.7 / 60.8 ms; `pre` 6.2 / 16.6 and 4.9 / 13.1 ms. The
  hybrid's 420 initial memories took 122.1 and 122.3 s to store, against 116.5 and 114.2 s
  before the fix (the write half's extra search per create). `pre`'s realistic mutation
  lateness, 210.8 ms, follows a 700 ms `setattr` (200 ms for the same mutation in the second
  smoke); not traced.
- **One ranking-enabled run of `mem0-moobfs-post`, exploratory: failed, out of memory.** From
  `da2794d2` with `--mem0-rank` on the cache above and the ranking venv, contract series, the
  smoke's settings, lock taken at 10:58, released at 11:29. Qdrant started, mem0's collection
  was made (11.9 s), the 420 memories were stored through the hybrid (154.4 s, against 122 s
  with `MockEmbeddings`) and the gate matched the policy (0 differences, 39.2 s against 3 s:
  each gate child loads the models). Then the 16 agents and probers each made their `Memory`,
  each loading the bge-small ONNX model, the BM25 encoder and spaCy (about 390 MB resident
  per process, 27 Python processes counting the mutator's helpers: about 9.8 GB at the peak,
  in a 6 GB guest); the guest's OOM killer killed five of them (`oom-kill` in the console,
  four as root before their switch of user, one as uid 2001), and the readiness barrier,
  which had no time limit, waited until `guest-smoke.sh`'s 30-minute step timeout (rc 124).
  The surviving children used CPU but never all became ready; why they did not finish making
  their `Memory` after the kills was not traced. No judgement; nothing published. Fixed in the
  harness afterwards (`5d88a420`): the barrier gives up after `MEM0FW_READY_TIMEOUT_S` (300 s by
  default), the load runs with the children that are ready and `run.json` counts them, a
  write to an ended agent's pipe is ignored; tested (`ReadyTimeout`, and its negative round:
  without the limit the test fails, 12 children counted instead of 11).
- **The ranking run again, in a 12 GB guest** (the maintainer's decision; from `03781447`,
  `CMCP_MEM=12G`; lock taken at 12:06, released at 12:12; no other guest up and 15.0 GB
  available on the host before the start; published in
  `bench/results/2026-12-31-macmini-mem0-rank-exploratory/`): exit 0, no OOM kill, no BUG,
  WARNING or Oops; the guest's available memory never fell below 5.0 GB, the processes'
  resident sum peaked at 10.4 GB. `run.json`: the fastembed embedder, `ranking: true`, 16 of 16
  children ready 15.7 s after the forks. **0 leaks and 0 misses in both judgements, revocation
  windows 0, gate 0 differences.** But the load overran the 4 vCPUs: Q2 service p50 / p95 885.9
  / 2 114.4 ms (22.4 / 53.0 with `MockEmbeddings`), 24.1 / 35.8 s from schedule, the 20 s load
  drained after 56.6 s, mutation lateness up to 6.2 s, and only 106 probes (6 757 without
  ranking), so its windows say "no leak seen", not how long a window is. Storing the 420
  memories took 181.7 s and the gate 41.0 s.

## Limitations

- One repetition per system and series, S1, 20 s: a smoke, not a measurement.
- `MockEmbeddings`: every candidate scores the same, so ranking is not exercised in the
  smokes; the ranking option exists but is off by default.
- In the hybrid, mem0's text is the memory's path: with the ranking option only the dense
  vector comes from the memory's text (`FileText`); mem0's BM25 half and its lemmatized text
  (`text_lemmatized`, which mem0 stores in the point) come from the path.
- The duplicate fix is tested offline and on a real Qdrant without a crash; no smoke crashed a
  writer. A create that races another create of the same key can still leave two points for a
  moment; the read half hides them, and nothing removes them in bulk (E23's recovery pass).
- `requirements-mem0-rank.txt`'s `en_core_web_sm` comes from a GitHub release URL with its
  SHA-256, not from PyPI.
- `mem0-app`'s latency includes the tables' reads (two or three Qdrant requests per search) and
  the mem0 search that finds a memory by name; journal 0401's app back end (threads in one
  process, tables in memory) did neither. Its numbers and journal 0401's are not comparable.
- The hybrid's agents hold Qdrant's API key: the vector store is outside the kernel's
  permission (journal 0401), unchanged here.
- The ranking probe used `unshare -rn` on the host, not the guest, and one model; whether a
  384-dimensional model changes the smoke's latency was not measured.

## Open questions for the maintainer

Questions 1 to 3 were answered on 2026-12-31 (Decisions, first list): 1, fixed on both sides;
2, an option off by default; 3, left to the maintainer at the merge. Kept as asked:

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

4. (Second round; answered on 2026-12-31: a 12 GB guest, every process with its own model.)
   Ranking in the campaign needs memory: with one process per agent and
   prober, each loading the models (about 390 MB resident), 8 agents need about 10 GB in the
   guest. Either a larger guest for ranking runs (16 GB on the test host's 4 CPUs), fewer
   processes (a smaller ranking series), or one embedding process shared by the run's
   processes (a harness change: mem0's embedder pointed at a local service). Which one?

## Next steps

- The maintainer's session merges this branch with the Letta and ai-memory branches
  (additive conflicts only in `harness.py`, `guest-smoke.sh`, the READMEs, ROADMAP, CHANGELOG
  and the history index).
- A measured ranking series needs a lower rate or fewer agents per vCPU than the smokes' (the
  12 GB run overran 4 vCPUs); a campaign decision.
- Phase 5, the campaign, runs `mem0-app` and `mem0-moobfs-post` (and `pre` as the alternative)
  with ADR-0061 §7's method.
- **Left on the test host**, in `~/h-mem0/`: `src/` and `src2/` (`git archive`s of this branch
  at `fdf0e93c` and `de21f7a4`), `venv/` (from `requirements-mem0.txt`), `qdrant` (the pinned
  binary), `smoke.sh`, `smoke2.sh`, their logs and `nohup` files, the raw runs `out-contract/`,
  `out-realistic/` (first smoke), `out2-contract/`, `out2-realistic/` (second), `judged2/` (the
  `judge --policy` copies), `pub/` (the published summaries), `sum.py`, `table.py`,
  `netprobe.sh`, and `rank/` (the ranking probe: its venv, 60 wheels, the model cache, the
  scripts `setup.sh`, `fetch.py`, `offline.sh`, `probe.py` and the hash lists `wheels.sha256`,
  `cache.sha256`). Second round: `src3/` (`git archive` at `da2794d2`), `smoke3.sh`,
  `smoke-rank.sh`, `rankbuild.sh` and their logs, `out3-contract/`, `out3-realistic/`,
  `judged3/`, `pub3/`, `out-rank-contract/` (the run that ran out of memory), `venv-rank/` (from
  `requirements-mem0-rank.txt`), `rank-cache/` (from `mem0_rank_fetch.py`, 65 MB), `req/` (the
  compilation of `requirements-mem0-rank.txt`), `rank3/` (the offline probe and the Qdrant
  test scripts); third round: `src4/` (`git archive` at `03781447`), `smoke-rank2.sh`,
  `smoke-rank2-locked.sh`, their log and `nohup` file, `out-rank2-contract/`, `judged-rank2/`,
  `pub-rank2/`. To be deleted when the maintainer agrees.
