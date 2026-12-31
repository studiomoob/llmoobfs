# Agent memory frameworks on two back ends (ADR-0064, accepted 2026-12-29): phase 0

This is the prototype series of [ADR-0064](../../docs/decisions/0064-memory-frameworks-on-two-back-ends.md),
recorded in journal [0386](../../docs/history/0386-memory-frameworks-two-back-ends.md). It runs
the same multi-user memory scenario on two back ends of one framework:

- **app**: the framework's default store, where isolation is an application filter;
- **moobfs**: the framework's store on a MoobFS mount, where the kernel decides permission.

It writes [ADR-0061](../../docs/decisions/0061-use-driven-comparison-harness.md)'s run-directory
format, so that harness's judge counts leaks, misses, windows and latency. Once pull request 274
is on `main`, the series moves into `bench/compare-mcp/` (ADR-0064 §6). Every result here is
exploratory.

| File | What it does |
| --- | --- |
| `scenario.py` | Identities (ADR-0061's), spaces and their two layouts (contract and realistic), seeded memories, agents' schedules, the mutation plan, the policy oracle, and each event's realization on both back ends. |
| `lg_backends.py` | The LangGraph store's back ends. `AppBackend`: any `BaseStore`, with an authorization function checked on every call. `MoobBackend`: `MoobStore` through one helper per uid. `DictStore`: a stand-in for the offline tests only. |
| `helper.py` | One helper process per uid for `MoobBackend`: store calls on the mount, permission changes, and the lower-kernel oracle. |
| `memfw.py` | `plan --dry-run`, `run` (sequential in phase 0; `--open-loop` in phase 1), `repolicy` (judge a run against the scenario's policy), `letta-plan`. |
| `openloop.py` | Phase 1 (journal 0395): agents, one prober per user and the mutator in parallel, open loop, as ADR-0061's harness runs them; the run directory gains `probes/`, so the judge measures revocation, grant and freshness windows. |
| `requirements-langgraph.in`, `requirements-langgraph.txt` | LangGraph and its stores (SQLite, Postgres with psycopg and its pool), pinned by version and SHA-256, for the test host and its guests only. |
| `letta_layout.py` | Letta Code's MemFS layout for several users, Letta's own selection (walk, read, parse), and the attributes an adapter would set. |
| `test_memfw.py` | Offline tests. When `CMCP_DIR` or `../compare-mcp` holds ADR-0061's `judge.py`, the exported run is also judged by it. |
| `host-smoke.sh`, `guest-smoke.sh` | A smoke of the MoobFS back end in a virtme-ng guest. |
| `config-langgraph.md` | The LangGraph configuration page: versions, and the document behind each choice. |
| `letta_select.py` | Phase 2 (journal 0399): Letta Code's memfs-v2 selection, read at letta-code v0.34.130 (commit and source hashes in `PIN`) and ported: front matter, the format, what the system prompt reads, the Memory tool's listing, and the scenario's searches done Letta's way. |
| `letta_backends.py`, `letta_helper.py` | The scenario as memfs-v2 files (`<space>/notes/<key>.md`) and its two back ends, plain ext4 and MoobFS: the mutator's helpers, one per uid, writing in place or by rename; the harness's per-process client (`LettaClient`) and its offline stand-in (journal 0408). |
| `letta_watch.py` | The watcher that keeps the Letta adapter's attributes (`bench/agent-trials/letta_adapter.py`, extended to memfs-v2) fresh, from inotify, or by polling; with `--as-uid`, one per writing user, updating only the files that user may write (journal 0408). |
| `letta_run.py` | `plan --dry-run` and `repolicy`. Runs are the harness's systems `letta-plain` and `letta-moobfs` since journal 0408 (`bench/compare-mcp/lettasys.py`); its own open loop is gone. |
| `config-letta.md` | The Letta Code configuration page: the pin, the layout, the shared-directory choice, one watcher per writing user, and the document behind each choice. |
| `test_letta.py` | Offline tests of the Letta series. Its guest smoke scripts of journal 0399 were removed in journal 0408; the harness's `host-smoke.sh` runs it. |
| `requirements-mcp.in`, `requirements-mcp.txt` | The MCP Python SDK (`mcp` 2.4.1) for `python -m moobfs.mcp`, pinned by version and SHA-256, for option C's reads over stdio in the harness (journal 0409); test host and guests only. |
| `aimemory_run.py`, `aimemory_backends.py`, `aimemory_client.py`, `aimemory_helper.py`, `aimemory_sidecar.py`, `aimemory-host.sh`, `aimemory-guest.sh`, `test_aimemory.py`, `config-aimemory.md` | Phase 3 (journal 0398): ai-memory's own server, unchanged, with its default back end, option C (writes through the server; a grant sidecar mirrors project grants into groups and ACLs and page fields into typed attributes; agents read through `moobfs.mcp`'s tool code as their uids) and option A once (the server's wiki on the mount, a transparency check). `config-aimemory.md` is its configuration page. |

## Running

Offline, anywhere:

```sh
python3 -I bench/memory-frameworks/test_memfw.py
python3 -I bench/memory-frameworks/memfw.py plan --series realistic --dry-run
python3 -I bench/memory-frameworks/memfw.py run --fast /tmp/memfw-app      # stand-in store
```

The app back end with LangGraph needs a venv made from the pinned requirements, on the test
host (not on a developer machine):

```sh
python3 -m venv VENV
VENV/bin/pip install --require-hashes --no-deps -r bench/memory-frameworks/requirements-langgraph.txt
```

Phase 0's sequential runs:

```sh
python bench/memory-frameworks/memfw.py run --store inmemory --scale S1 --duration 20 OUT
python bench/memory-frameworks/memfw.py run --store sqlite --series realistic --scale S1 --duration 20 OUT
```

Phase 1's open-loop runs (journal 0395). `--store postgres` needs `MEMFW_PG`, a libpq
connection string to an empty database (one per run):

```sh
python bench/memory-frameworks/memfw.py run --open-loop --store inmemory --scale S1 --duration 20 OUT
MEMFW_PG=postgresql://USER:PASSWORD@127.0.0.1:5432/DB \
    python bench/memory-frameworks/memfw.py run --open-loop --store postgres --series realistic --scale S1 --duration 20 OUT
```

The MoobFS back end needs a guest, from the repository root on a host with KVM, virtme-ng and
the guest kernel of `bench/agent-trials/kernel-build.sh`. Do not use the host's shared VM lock
or CPUs without the host's rules:

```sh
MEMFW_PY=$HOME/memfw/venv/bin/python MEMFW_ARGS="--open-loop --scale S1 --duration 20 --agents 8" \
    sh bench/memory-frameworks/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/memfw/smoke1
python3 -I bench/memory-frameworks/memfw.py repolicy ~/memfw/smoke1/run-contract ~/memfw/smoke1/policy-contract
```

Then judge each run directory with ADR-0061's judge:

```sh
python3 -I -c 'import sys; sys.path.insert(0, "bench/compare-mcp"); import judge; print(judge.judge(sys.argv[1]))' RUN
```

## Reading the results

- **Oracle.** On the app back end, the oracle is the scenario's policy. On MoobFS it is the
  lower kernel, and `repolicy` gives a second judgement against the policy. That second
  judgement is what counts the events MoobFS cannot express: an item restriction lost on
  update, or a member's own files lost with the member.
- **Sequential runs.** Phase 0's runs are sequential, so no request overlaps a mutation.
  Windows are therefore not measured (no probers), and latencies include each back end's own
  plumbing.
- **Open-loop runs (phase 1).** Requests and mutations overlap. The app back end is one
  application process: the agents' and probers' threads call one store, and the authorization
  function and the mutator share a lock over the application's tables (`InMemoryStore`, which
  has no lock of its own, is also called under one). The MoobFS back end gives the agents, the
  probers and the mutator their own helper processes, one per uid. Each prober repeats the
  narrowest search that names a changed memory (its space, its kind and topic) every probe
  period (10 ms) for the probe window (2 s). Latencies still include each back end's plumbing
  (threads on one interpreter for app, a JSON pipe to a helper for MoobFS), so they are not a
  comparison.

## In ADR-0061's harness (journal 0397)

Since journal [0397](../../docs/history/0397-judge-straddling-probes-and-langgraph-in-the-harness.md)
the open-loop series also runs in `bench/compare-mcp/` as the systems `langgraph-sqlite`,
`langgraph-postgres` and `langgraph-moobfs` (`bench/compare-mcp/langgraphsys.py`, and its
README for the commands): every agent and prober is its own process with its own store (one
`PostgresStore` per agent, the maintainer's decision of 2026-12-29), the app's tables live in
the store (`lg_backends.StoreAclBackend`), MoobFS's agents call `MoobStore` as their uid
(`lg_backends.MoobClient`), and the harness's judge, gate and collector apply. This directory
keeps the scenario, the back ends' adapters, the helpers, `InMemoryStore`'s runs (one process,
threads: `openloop.py`) and `repolicy`. `revoke-windows` stays as a cross-check: the judge now
leaves out probes that end after the next change (journal 0397).

ai-memory's series runs there too since journal
[0409](../../docs/history/0409-aimemory-in-the-harness.md) (`bench/compare-mcp/aimemorysys.py`):
`aimemory-own` (ai-memory's server alone), `aimemory-moobfs` (option C, every agent and prober
reading as its uid through its own `python -m moobfs.mcp` server over stdio, with the SDK
pinned in `requirements-mcp.txt`) and `aimemory-moobfs-inproc` (option C with journal 0398's
in-process reads, to show the framing's cost). They reuse this directory's
`aimemory_backends.py`, `aimemory_sidecar.py`, `aimemory_helper.py` and `aimemory_run.py`'s
sidecar start; `aimemory_run.py` and its guest scripts stay for options A and the phase-3 runs.

## Letta Code (phase 2, journal 0399)

Letta Code is not run: its layout and selection are read from the pinned release and ported
(`letta_select.py`). Both back ends leave permission to the kernel, as a local Letta agent's
memory is its user's files. **plain** searches Letta's way (list, open and read every file,
parse); **moobfs** asks one `QUERY2` per space, on attributes that `letta_watch.py` keeps fresh.

Since journal 0408 the series runs in ADR-0061's harness, systems `letta-plain` and
`letta-moobfs` (`bench/compare-mcp/lettasys.py`, commands in `bench/compare-mcp/README.md`):
one process per agent and prober, one watcher per writing user running as that user, the
mutator writing in place as Letta does (or, as a measured variant, by rename), and a freshness probe that reads only the changed
memory's description every 2 ms. `letta_run.py run` (journal 0399's threads in one process,
a copy of `openloop.run`'s body) was removed.

```sh
python3 -s -B -m unittest discover -s bench/memory-frameworks -p 'test_letta.py'
python3 -I bench/memory-frameworks/letta_run.py plan --series realistic --scale S1 --dry-run
python3 -I bench/compare-mcp/harness.py run --system letta-moobfs --scale S1 --overlay realistic --dry-run
python3 -I bench/memory-frameworks/letta_run.py repolicy RUN RUN-policy
```

## Phase 4: mem0 (journal 0401)

mem0 (`mem0ai` 2.2.1) on its two back ends, in the same scenario, open loop, probers, policy
oracle and run-directory format as the LangGraph series. No LLM is configured to be reachable
and no API key is used: `add(..., infer=False)`, mem0's `MockEmbeddings`, Qdrant as the vector
store. The configuration and the document behind each choice are on
[`config-mem0.md`](config-mem0.md).

| File | What it does |
| --- | --- |
| `mem0_backends.py` | `make_memory()` (mem0 on Qdrant, no LLM), `Mem0Store` (mem0 with BaseStore's call shapes, so the app back end is `lg_backends.AppBackend` with the LangGraph series' authorization function), `HybridBackend` (the MoobFS back end through `mem0_helper.py`). |
| `mem0_helper.py` | One helper per uid: vectors through mem0, one MoobFS file per memory with its text, metadata and permission (mem0's point holds no text or metadata, the maintainer's decision of 2026-12-30); read path `post`, the default (mem0 first, then each candidate's file read as the caller and matched), or `pre` (QUERY2 first, then mem0 on the readable keys). |
| `mem0_run.py` | The driver: `openloop.run` with this series' back ends. |
| `mem0-host-smoke.sh`, `mem0-guest-smoke.sh` | One virtme-ng guest per smoke: for each series, the app back end and both hybrids, each on a fresh Qdrant server (the pinned image's binary, run in the guest on loopback). |
| `requirements-mem0.in`, `requirements-mem0.txt` | mem0 and its dependencies, pinned by version and SHA-256. |
| `requirements-mem0-rank.in`, `requirements-mem0-rank.txt`, `mem0-rank-models.txt`, `mem0_rank_fetch.py` | The ranking option (journal 0407, off by default): the same stack plus fastembed, spaCy and `en_core_web_sm`, pinned by version and SHA-256; the model files of `Qdrant/bm25` and `Qdrant/bge-small-en-v1.5-onnx-Q`, each pinned by revision and SHA-256; the script that fetches them file by file into a cache and checks it. |
| `test_mem0_rank_fetch.py` | Offline tests of the fetch script: the pinned list, a download checked before it takes its name, nothing in place overwritten. |
| `test_mem0.py` | Offline tests on a stand-in for mem0's `Memory`; the hybrid's two read paths and the absence of text and metadata from mem0's points where user extended attributes exist (Linux); the same on mem0 and a Qdrant server when `MEM0FW_QDRANT` (and `MEM0FW_QDRANT_KEY`) name one; the hybrid's recovery from a two-step write left half done (journal 0407). |
| `graphiti_probe.py`, `requirements-graphiti.in`, `requirements-graphiti.txt` | Whether Graphiti's `add_triplet` writes without an LLM (journal 0401: it does not, in this scenario; the maintainer dropped Graphiti from E17 on 2026-12-30). |

```sh
python3 -I bench/memory-frameworks/test_mem0.py
# on the test host, from the repository root (MEM0FW_PY: a venv from requirements-mem0.txt;
# MEM0FW_QDRANT: the Qdrant binary of config-mem0.md):
MEM0FW_PY=$HOME/mem0fw/venv-mem0/bin/python MEM0FW_QDRANT=$HOME/mem0fw/qdrant \
    MEM0FW_ARGS="--scale S1 --duration 20 --agents 8" \
    sh bench/memory-frameworks/mem0-host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/mem0fw/s1
```

Then judge each `run-<series>-<app|post|pre>` with ADR-0061's judge, and each MoobFS run's
`memfw.py repolicy` copy too, as for LangGraph.

Since journal [0407](../../docs/history/0407-mem0-in-the-comparison-harness.md) (on a branch,
2026-12-31) the series also runs in ADR-0061's harness, one process per agent and prober, as
the systems `mem0-app`, `mem0-moobfs-post` and `mem0-moobfs-pre` of
`bench/compare-mcp/mem0sys.py` (see [`../compare-mcp/README.md`](../compare-mcp/README.md));
`mem0_run.py` and its smoke scripts stay as the series' open-loop driver of journal 0401.
`test_mem0.py`'s `TwoStepRecovery` checks the hybrid's two-step write on a plain directory (with
`moobfs.publish` and `moobfs.Domain` where user extended attributes exist, stand-ins
elsewhere): a vector left without its file by a crashed create or forget, and a file whose
point mem0 lost, are invisible to both read paths' searches and to `get`; a create retried after
a crash names the memory once (the hybrid deletes the key's orphan point before `add`), and two
points of one file are named once by both read paths (the maintainer's decision of
2026-12-31, journal 0407).

**Ranking, an option off by default** (journal 0407). The default embedder is `MockEmbeddings`,
under which every candidate scores the same. With `MEM0FW_RANK_CACHE` set (`mem0_run.py --rank
CACHE`, or `harness.py run --mem0-rank CACHE` for the `mem0-*` systems) `make_memory()` uses
mem0's fastembed embedder with `BAAI/bge-small-en-v1.5` (384 dimensions); mem0 then loads its
BM25 encoder (`Qdrant/bm25`) and spaCy itself, and `HF_HUB_OFFLINE=1` and
`FASTEMBED_CACHE_PATH` make a missing file an error instead of a download. No LLM either way.
On the test host:

```sh
python3 -m venv ~/m0rank/venv
~/m0rank/venv/bin/pip install --require-hashes --no-deps \
    -r bench/memory-frameworks/requirements-mem0-rank.txt      # network, once
python3 -I bench/memory-frameworks/mem0_rank_fetch.py ~/m0rank/cache       # network, once
python3 -I bench/memory-frameworks/mem0_rank_fetch.py --check ~/m0rank/cache
# offline from here; to show that nothing is fetched, run inside a user and network
# namespace with loopback only (unshare -rn sh -c 'ip link set lo up; ...'):
CMCP_MEM=12G CMCP_PY=~/m0rank/venv/bin/python CMCP_QDRANT=QDRANT_BIN \
    CMCP_ARGS="--scale S1 --agents 8 --duration 20 --overlay contract --mem0-rank $HOME/m0rank/cache" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/cmcp/m0rank mem0-moobfs-post
```

The fetch script reads `https://huggingface.co/<repo>/resolve/<revision>/<file>` for each line
of `mem0-rank-models.txt` (not Hugging Face's listing API), checks each file's SHA-256 before
it takes its name and overwrites nothing. In the hybrid, mem0's text is the memory's path, and
only the dense vector is computed from the memory's text (`FileText`): mem0's BM25 half
therefore scores the path, not the text.

In the campaign, ranking is a series of its own at a lower rate: the same 8 agents at about 0.5
requests a second each (`--rate 0.5` in `CMCP_ARGS`, in the 12 GB guest), reported against
`MockEmbeddings` at that same rate, not against the 5-a-second series (the maintainer's
decision of 2026-12-31, journal 0412; at 5 a second the 4 vCPUs could not keep up, journal
0407). Not run yet.
