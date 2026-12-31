# Use-driven comparison harness (ADR-0061), phases 1 to 4, and ADR-0064's LangGraph series

The harness of [ADR-0061](../../docs/decisions/0061-use-driven-comparison-harness.md): agents
reaching one tree as several Unix users while a mutator changes permissions and attributes,
judged against the lower kernel's own decision. Phase 1 (journal
[0379](../../docs/history/0379-compare-harness-phase-1.md)) has the skeleton and two systems,
`floor` and `moobfs`, at the engine level; phase 2 (journal
[0388](../../docs/history/0388-compare-harness-phase2-sql.md)) adds `sql-root` and `sql-user`,
SQLite with a follower (ADR-0061 §6 (a)). Phase 3 (journal
[0389](../../docs/history/0389-compare-harness-phase3-fuse.md)) adds `fuse-kernel` and
`fuse-user`, E10's FUSE opponent `bench/e10/e10fs` unchanged; by the maintainer's decision
(ADR-0061 §12.2) it runs before E10's outside review of that opponent, so its results stay
exploratory until that review. Phase 4 (journal
[0391](../../docs/history/0391-compare-harness-phase-4-qdrant.md)) adds `qdrant` (ADR-0061
§6 (c)). The memory-framework series of ADR-0064 runs here too (journal
[0397](../../docs/history/0397-judge-straddling-probes-and-langgraph-in-the-harness.md), ADR-0064
§6): `langgraph-sqlite`, `langgraph-postgres` and `langgraph-moobfs`, with the scenario of
`bench/memory-frameworks/`; mem0's (journal
[0407](../../docs/history/0407-mem0-in-the-comparison-harness.md)): `mem0-app`,
`mem0-moobfs-post` and `mem0-moobfs-pre`. Letta Code's memory joins them (journal
[0408](../../docs/history/0408-letta-in-the-comparison-harness.md)): `letta-plain` and
`letta-moobfs`; and ai-memory's (journal
[0409](../../docs/history/0409-aimemory-in-the-harness.md)): `aimemory-own`, `aimemory-moobfs`
(option C, reads over MCP on stdio) and `aimemory-moobfs-inproc` (the same, reads in process).
Every result so far is exploratory: one repetition, no claimed difference. Standard
library only (with `sqlite3` and `ctypes`), plus the project's Python library (`python/src`) for
`moobfs` and the Qdrant server for `qdrant`.

| File | What it does |
| --- | --- |
| `harness.py` | `run` (one repetition of one system, or `--dry-run`, which prints the whole plan and writes nothing) and `judge` |
| `overlay.py` | bench/gen's manifest, the `tags` attribute, the seeded permission overlay of ADR-0061 §2.1, and its application on the lower |
| `workload.py` | the query mix (§2.2) on a seeded Poisson schedule per agent (§2.3); the mutation plan (§3), simulated on the overlay so every operation is resolved before the run |
| `backends.py` | `floor` (a walk with `getxattr` as the caller), `moobfs` (`QUERY2` through the library, kernel only; Q4 scoped), the clients of `sql-root` (the broker's socket) and `sql-user` (the caller's own index), `fuse-kernel` and `fuse-user` (E10's control file; Q5 paged by offset and Q4 filtered by the client, since the opponent has neither cursor nor scope), and the table of systems with `qdrant`'s client |
| `sqlindex.py` | the SQL back ends' index: the wide-table schema with composite indexes for Q1–Q5, the refresh of one path, the translation of the mix's queries, the kernel's POSIX rule (`acl_permission_check`, `posix_acl_permission`) |
| `sqlfollow.py` | their daemons: `sql-root`'s fanotify follower (filesystem mark) and broker (`SO_PEERCRED`, groups from `/proc`, one process per connection); `sql-user`'s inotify follower per user; start and stop |
| `e10chan.py` | E10's query channel (`bench/e10/e10.h`) in Python: `struct e10_req`, the one-trip attribute name, the answer |
| `fusesys.py` | starts and stops the opponent: one root daemon (`--authz kernel`, passthrough, io_uring, `allow_other`) or one daemon per user (`--authz self`, io_uring, mounted for it as `fusermount3` would) |
| `qdrantsys.py` | the `qdrant` back end: Qdrant's REST API through `http.client`, the collection (one point per file and directory, payload indexes), the kernel's POSIX rule that fills each file's `readers`, the root sync agent (fanotify, filesystem mark), the broker (`SO_PEERCRED`; `must: readers = <peer uid>` in every request), the agents' client, start and stop |
| `agents.py` | the agents (one process per user, open loop, latency from the scheduled start) and the probers (one per user, the narrowest query naming a changed file, every period) |
| `mutator.py` | the oracle (one helper per user asking the lower kernel) and the mutator (root, logs start and return of every call, samples readability before and after) |
| `collector.py` | CPU, RSS and PSS per process with its descendants (since journal 0412: an agent's MCP server, the Letta prober's two probing processes; the mutator alone), slab totals, and the module's `GET_INFO` index counters, every second (a failed first read, no layer, recorded once) |
| `readiness.py` | the readiness barrier of the framework systems (journal 0412): each child says it is ready, the clock starts when all are, within `CMCP_READY_TIMEOUT_S` |
| `test_shared_load.py` | offline tests of journal 0412's shared changes: an update told before the oracle's second sample, a permission change after it; the barrier (all ready before t0, a late child does not hold the load); on Linux, the collector's descendants and its single counter error |
| `judge.py` | the readability timeline; leaks, misses, revocation, grant and freshness windows; latency per operation; the export to `bench/compare.py` |
| `test_harness.py` | offline tests: overlay, schedules, mutation plan, encodings, the judge on a synthetic run, the export, `--dry-run`; the POSIX rule against a model, the SQL queries against a reference, the broker's refusal, event parsing; on Linux, the per-user follower on a scratch tree |
| `langgraphsys.py` | the `langgraph-*` systems (journal 0397): the scenario's memories, events and searches from `bench/memory-frameworks/scenario.py`; one store per agent and prober process (`SqliteStore`, one `PostgresStore` connection each, or `MoobStore` as the agent's uid); the mutator through `lg_backends` (the app's tables in the store, or MoobFS helpers per uid); the gate against the scenario's policy; `judge --policy` |
| `aimemorysys.py` | the `aimemory-*` systems (journal 0409): ai-memory's server (`--aim`, the pinned v3.8.4) started as uid 2900 on `--state`, with embeddings `none`; the scenario's memories, events and searches; the mutator through ai-memory's tools and `/admin` routes (`bench/memory-frameworks/aimemory_backends.py`), one mutation a second; on option C the wiki on a MoobFS mount over `--lower` and the grant sidecar; the agents and probers through ai-memory's tools with their keys, or as their uids through `moobfs.mcp` over stdio (`StdioMcp`, one MCP server per process, the SDK from `--mcp-site`) or in process; the gate against ai-memory's grants |
| `test_aimemory_harness.py` | offline tests of the `aimemory-*` systems: `--dry-run`, refusals, the stdio client against a stand-in MCP server, whole runs of `aimemory-own` against `test_aimemory.py`'s stand-in of ai-memory's server, judged against both oracles |
| `test_langgraph.py` | offline tests of the `langgraph-*` systems: the app's rule against the policy through the whole plan, refusals, `--dry-run`, and whole runs of `langgraph-standin` (several processes on one standard-library `sqlite3` file, no LangGraph), judged against both oracles |
| `lettasys.py` | the `letta-*` systems (journal 0408): the scenario as Letta Code memfs-v2 files (`bench/memory-frameworks/letta_backends.py`); each agent and prober a process of its uid (`LettaClient`: Letta's walk on plain, `QUERY2` on MoobFS); per user a search prober and a freshness prober (one memory's description); one `letta_watch.py` per writing user on MoobFS; writes by rename or in place; the open-loop body of `langgraphsys.py` (`_load`, `run_mutator`); `judge --policy` |
| `test_letta_harness.py` | offline tests of the `letta-*` systems: the routing of events, the stand-in's policy snapshot through the whole plan, the write by rename, the watcher's skip of files it may not write, refusals, `--dry-run`, and whole runs of `letta-standin` in both series and both write modes, judged against both oracles |
| `mem0sys.py` | the `mem0-*` systems (journal 0407): the same scenario, mutator and gate as `langgraphsys.py`; a fresh Qdrant server per run (`--qdrant`, storage in `--state`, a fresh API key); one mem0 `Memory` per agent and prober process; on `mem0-app` the LangGraph series' rule (`lg_backends.StoreAclBackend`) with the application's tables in a second Qdrant collection (`QdrantTables`); on `mem0-moobfs-*` the hybrid of journal 0401 (`mem0_helper.Hybrid`) called as the agent's uid, the mutator through its helpers |
| `test_mem0sys.py` | offline tests of the `mem0-*` systems: the app's rule over `Mem0AppStore` against the policy through both plans, `QdrantTables` against a stand-in of Qdrant's REST API, refusals, `--dry-run`, and whole runs of `mem0-standin` (stand-ins for mem0 and the tables on `sqlite3`, no mem0, no Qdrant), judged against both oracles |
| `test_qdrant.py` | offline tests of `qdrant` against a stand-in for Qdrant's REST API: the gate's queries for every user in both overlays against an independent model, ties of Q3's order, paging, refusals, the API key, a negative check without the reader condition; on Linux, the broker's `SO_PEERCRED` and the sync agent on a scratch tree |
| `host-smoke.sh`, `guest-smoke.sh` | a smoke run at S1 in a virtme-ng guest on the test host |

## Running

Offline, anywhere:

```sh
python3 -I bench/compare-mcp/test_harness.py
python3 -I bench/compare-mcp/test_langgraph.py
python3 -I bench/compare-mcp/test_letta_harness.py
python3 -I bench/compare-mcp/test_mem0sys.py
cc -O2 -o /tmp/gen bench/gen.c -lm
python3 -I bench/compare-mcp/harness.py run --system moobfs --scale S1 --gen /tmp/gen \
    --agents 8 --duration 30 --dry-run
```

A smoke in a guest, on a Linux host with KVM, virtme-ng and the guest kernel of
`bench/agent-trials/kernel-build.sh` (Linux 7.3.4), from the repository root:

```sh
CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/cmcp/out floor moobfs
```

`sql-root` needs `CONFIG_FANOTIFY=y` in the guest kernel, which the config of
`bench/agent-trials/` leaves out: enable it in a copy of that tree (`scripts/config --enable
FANOTIFY`, `make olddefconfig`, `make`) and pass the copy as KDIR. The SQL back ends take
`--state NEW_DIR` for their indexes, on another filesystem than `--lower` (`guest-smoke.sh` uses
the guest's `/tmp`); their daemons' counters go to `backend.json`.

For the FUSE systems, build libfuse 3.18.3 and the opponent first
(`sh bench/e10/libfuse-build.sh DIR`, then `LIBFUSE_PREFIX=DIR/prefix sh bench/e10/build.sh
BUILD`) and pass them to the smoke:

```sh
E10FS=BUILD/e10fs LIBFUSE_LIB=DIR/prefix/lib CMCP_ARGS="--agents 4 --rate 20 --duration 20 \
    --probe-window-s 3" sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/cmcp/out \
    fuse-kernel fuse-user
```

`--fuse-channel rw|xattr` chooses E10's two-trip or one-trip channel (two trips by default,
as E10); `--fuse-transport uring|dev` io_uring (default) or `/dev/fuse`. For `fuse-user` the
mutator works on the lower directory, behind the daemons: no per-user daemon can apply root's
operations or reach the other users' files (journal 0389).

The `langgraph-*` systems (journal 0397) take the scenario's scale (`--scale S0|S1|S2`: 12, 60,
600 memories per space) and its series (`--overlay contract|realistic`), and no `--gen`. They
need a Python with `bench/memory-frameworks/requirements-langgraph.txt` (on the test host, not
on a developer machine). The app back ends run on the host as any user, or in a guest
(`guest-smoke.sh` gives `langgraph-sqlite` a `--state` on the guest's ext4 disk since journal
0412); `langgraph-sqlite` keeps its file in `--state NEW_DIR`, `langgraph-postgres` connects to
`MEMFW_PG` (an empty database per run). The settings of journal 0395's runs:

```sh
LG="--scale S1 --agents 8 --rate 5 --mut-rate 2 --duration 20 --probe-period-ms 10 --probe-window-s 2"
VENV/bin/python -I bench/compare-mcp/harness.py run --system langgraph-sqlite $LG --state NEW1 --out RUN1
MEMFW_PG=postgresql://USER:PASSWORD@127.0.0.1:5432/DB \
    VENV/bin/python -I bench/compare-mcp/harness.py run --system langgraph-postgres $LG --overlay realistic --out RUN2
CMCP_PY=VENV/bin/python CMCP_ARGS="$LG --overlay realistic" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/cmcp/lg langgraph-moobfs
python3 -I bench/compare-mcp/harness.py judge --policy POLICY_COPY ~/cmcp/lg/run-langgraph-moobfs
```

The `letta-*` systems (journal 0408) take the same scale and series as `langgraph-*`, and the
standard library's Python (Letta Code is not run: its layout and selection are ported,
`bench/memory-frameworks/letta_select.py`). Both need root on Linux; `letta-plain` writes its
tree on `--lower` and searches it Letta's way, `letta-moobfs` mounts the layer on `--mount`.
`--letta-write inplace|rename` (default inplace, as Letta's tools write: the maintainer's
decision of 2026-12-31; rename is a measured variant) and `--fresh-period-ms` (default 2) are
theirs. The smoke of journal 0408 (run with `inplace` and, as the variant, with `rename`):

```sh
LT="--agents 8 --rate 5 --mut-rate 2 --duration 20 --probe-period-ms 10 --probe-window-s 2 \
    --fresh-period-ms 2 --letta-write inplace --gate report"
CMCP_ARGS="$LT --overlay contract" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/h-letta/out-contract letta-plain letta-moobfs
python3 -I bench/compare-mcp/harness.py judge --policy POLICY_COPY ~/h-letta/out-contract/run-letta-moobfs
```

The `aimemory-*` systems (journal 0409) take the scenario's scales and series as the
`langgraph-*` ones, `--aim BINARY` (ai-memory v3.8.4's release binary,
`bench/memory-frameworks/config-aimemory.md` gives its checksums) and `--state NEW_DIR` (the
server's data; `guest-smoke.sh` puts it on the guest's ext4 disk), and refuse any mutation rate
but one a second (the maintainer's decision of 2026-12-30). `aimemory-moobfs` also takes
`--mcp-site DIR`, the site-packages of a venv made with `pip install --require-hashes --no-deps
-r bench/memory-frameworks/requirements-mcp.txt`; the harness copies it and `python/src/moobfs`
into `--state/py` for the test users. Root in a guest:

```sh
AIM="--scale S1 --agents 8 --rate 5 --mut-rate 1 --duration 60 --probe-period-ms 10 --probe-window-s 2"
CMCP_AIM=AI_MEMORY_BINARY CMCP_MCP_SITE=VENV/lib/python3.13/site-packages CMCP_ARGS="$AIM --overlay contract" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/cmcp/aim \
    aimemory-own aimemory-moobfs aimemory-moobfs-inproc
python3 -I bench/compare-mcp/harness.py judge --policy POLICY_COPY ~/cmcp/aim/run-aimemory-moobfs
```

The `mem0-*` systems (journal 0407) take the scenario's scale and series as the `langgraph-*`
systems do, `--qdrant BINARY` (the server of the pinned image of journal 0391; `CMCP_QDRANT`
for `host-smoke.sh`) and `--state NEW_DIR` (the server's storage, readable by root only, and
mem0's SQLite histories). Each run starts its own server on 127.0.0.1:6333 with a fresh API
key and stops it after the load (`backend.json`); the clock starts only once every agent and
prober has made its mem0 `Memory` (`run.json`'s `children_ready_s`). They need a Python with
`bench/memory-frameworks/requirements-mem0.txt` (`CMCP_PY`). `mem0-moobfs-post` is the
hybrid's default read path (the maintainer's decision of 2026-12-30), `mem0-moobfs-pre` the
measured alternative; both need root and the module, so the smoke runs all three in a guest.
`--mem0-rank CACHE` (off by default; the maintainer's decision of 2026-12-31) replaces
`MockEmbeddings` with mem0's ranking: fastembed's `BAAI/bge-small-en-v1.5` embedder (384
dimensions), mem0's BM25 encoder and spaCy, all read from CACHE with `HF_HUB_OFFLINE=1`; it
needs a Python with `bench/memory-frameworks/requirements-mem0-rank.txt` and a cache made by
`mem0_rank_fetch.py` (see [`../memory-frameworks/README.md`](../memory-frameworks/README.md));
`run.json` names the embedder and `ranking: true`. Each process then holds the models
(about 390 MB resident), so 8 agents need about 10 GB in the guest; a 6 GB guest ran out of
memory (journal 0407). Ranking runs therefore set `CMCP_MEM=12G` for `host-smoke.sh` (the
maintainer's decision of 2026-12-31; the host has 15 GB, so start one only when no other guest
is up); every other run keeps the default 6 GB. The campaign measures ranking as a series of
its own at a lower rate: the same 8 agents at about 0.5 requests a second each (`--rate 0.5`),
in the 12 GB guest, reported against `MockEmbeddings` at that same rate (the maintainer's
decision of 2026-12-31, journal 0412: at 5 a second each search took 886 ms at the median and
the 20 s load 57 s to drain). The clock waits at most `CMCP_READY_TIMEOUT_S` (300 s;
`MEM0FW_READY_TIMEOUT_S` is still read) for the children; `run.json`'s `children_ready` counts
those that were ready:

```sh
CMCP_PY=VENV/bin/python CMCP_QDRANT=QDRANT_BIN CMCP_ARGS="$LG --overlay contract" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/cmcp/m0 \
    mem0-app mem0-moobfs-post mem0-moobfs-pre
python3 -I bench/compare-mcp/harness.py judge --policy POLICY_COPY ~/cmcp/m0/run-mem0-moobfs-post
```

`qdrant` takes `--qdrant BINARY` (the Qdrant server; `CMCP_QDRANT` for `host-smoke.sh`) and
`--state NEW_DIR`, on another filesystem than `--lower` (`guest-smoke.sh` uses the guest's
`/tmp`), and needs `CONFIG_FANOTIFY=y` in the guest kernel; its counters go to `backend.json`.
The smoke of journal 0391 ran the binary of the official image
`qdrant/qdrant:v1.21.0@sha256:2cbc4543e574deb7df55e41eea0acfe577765ed5c3eebd850e9b6000466aeb23`,
copied out with `docker create` and `docker cp`.

Each run directory holds `manifest.txt`, `overlay.tsv`, `attrs.json`, `initial.json`,
`gate.json`, `run.json`, `agents/`, `probes/`, `mutations.jsonl`, `resources.jsonl`,
`judgement.json`, `leaks.jsonl`, `misses.jsonl`, `windows.jsonl`, `daemons/` (FUSE systems:
each daemon's output) and `rec/<system>/`, which
`bench/compare.py --a floor RUN... --b moobfs RUN...` reads (with `rec/` as the repetition
directory).

## Reading the results

- Latency is counted from the scheduled start of each request (open loop), and the service
  time from its actual start is reported beside it.
- A leak is a name returned to a user who could not reach and read it at any instant of the
  query's interval; a miss, a file readable and matching during the whole interval and not
  returned, judged only for complete answers (Q2, Q4, and Q1 or Q3 shorter than their limit).
  Q6 is not judged for leaks (readdir names what the caller may not read, on every system).
- Windows are measured from the return of the mutator's call; `first_probe_delay_us` bounds
  their resolution, since probers are told after the oracle's sample. On the framework
  systems (`langgraphsys.run_mutator`, since journal 0412) an update, which changes no
  permission, is told to the probers as soon as its call returns, before the oracle's second
  sample, so a watcher's lag shorter than that sample shows; a permission change is still told
  after it (`mutations.jsonl` records `notified` beside `sampled`). On those systems the clock
  starts only once every agent and prober is ready (`readiness.py`; `run.json`'s
  `children_ready`, `children_ready_s`). A probe, or an agent's
  call, that ended after the file's next change started is left out of the window (it may have
  answered from the state after that change) and counted in `straddling` (journal 0397; until
  then the judge kept every probe that started before the next change).
- Two series (ADR-0061 §2.1 and §7 as amended on 2026-12-28): `--overlay contract`, the
  default and the measured series, gives every domain one owner and group and files the
  homogeneity rule admits; `--overlay realistic` is the separate series with mixed owners,
  modes and ACLs, where the files that rule leaves out count as MoobFS's misses.
- The correctness gate compares every user's Q1–Q5 answers with the floor's on the unchanged
  tree. `--gate stop` (the default with the contract overlay, ADR-0061 §7) runs no load for a
  system that differs; `--gate report` (the default with the realistic overlay) records the
  differences and continues.
- For `sql-root` and `sql-user` the windows measure the follower's delay from a change's return
  to its commit in the index (the agents of `sql-user` read their index directly; those of
  `sql-root` go through the broker, which applies the rule to the copied permissions as they
  are in the index at that moment). `backend.json` holds the followers' event, batch,
  overflow and rescan counts.
- For the `langgraph-*` systems the oracle is the scenario's policy on the app back ends and
  the lower kernel on `langgraph-moobfs`, where `judge --policy` judges a copy against the
  policy too (what the kernel allowed or refused against the scenario's intent). The gate
  compares every user's (space, kind) searches on the unchanged store with the policy; the
  contract series stops on a difference, the realistic one reports it (its group spaces have
  several writers, which the homogeneity rule leaves out, ADR-0063). `langgraph-inmemory` is
  not here: `InMemoryStore` cannot be shared by processes, and stays in
  `bench/memory-frameworks/openloop.py`.
- For the `letta-*` systems the oracle is the lower kernel on both (a local Letta agent's
  memory is its user's files), and `judge --policy` judges a copy against the scenario's policy.
  Revocations and grants are probed with the narrowest search; an update is probed by reading
  only that memory's description as the user (on MoobFS the adapter's attribute through the
  mount, on plain the file's front matter), every `--fresh-period-ms`, in
  `probes/<uid>.attr.jsonl`: its fresh window is the watcher's delay plus the probe's period.
  On MoobFS the attributes are kept by one watcher per writing user, running as that user
  (`watchers/<uid>.jsonl`, counts in `run.json`); a write in place keeps the inode and its
  stale attributes until the watcher updates them, a write by rename gives the file a new inode
  without attributes until its writer's watcher sets them.
- For the `aimemory-*` systems the oracle is the policy that ai-memory's grants express
  (`aimemory_backends.GrantsPolicy`: space membership, no rule per item); the item events have
  no realization in ai-memory and change nothing; `judge --policy` judges a copy against the
  scenario's full policy, which counts them. On option C the windows measure the grant
  sidecar's poll (50 ms) and its ACL change after ai-memory's admin call returns, and the page's
  mirror after a write; `run.json` holds the lower kernel's disagreements with the grants before
  the load and after it (`kernel_vs_grants`), the sidecar's counters and, for
  `aimemory-moobfs`, the MCP SDK's version. Comparing `aimemory-moobfs` with
  `aimemory-moobfs-inproc` gives the cost of the MCP framing on stdio. By the maintainer's
  decision of 2026-12-31, option C's revocation window in the campaign is measured by
  `aimemory-moobfs-inproc`; `aimemory-moobfs` measures latency and the protocol's cost only
  (its probes come too late to resolve the window). `--aim-grant-source listing` (the default)
  has the sidecar read every grant each poll (journal 0398's runs); `audit` reads the newest
  audit-log row only, and when it is new the rows back to the last seen and the grants of the
  projects they name. For the campaign, the campaign runs both sources several times, alternated (`listing`, `audit`, `listing`,
  `audit`, ...), on the same guest settings, so that the source's own cost is separated from the
  guest's load; `listing` stays the default until those numbers show a gain for `audit`.
- The `mem0-*` systems read the same way as the `langgraph-*` ones (the policy on `mem0-app`,
  the lower kernel and `judge --policy` on `mem0-moobfs-*`). mem0 runs with its
  `MockEmbeddings` and no LLM: every candidate scores the same, so which memories a filter
  admits is measured and ranking is not. On `mem0-app` a memory's mem0 id is found by a mem0
  search on its space and key, and each search reads the space's rows of the application's
  tables first, so its latency includes two or three Qdrant requests beyond mem0's own. On the
  hybrids every agent holds Qdrant's API key: the vector store is outside the kernel's
  permission (journal 0401).
- For `qdrant` the windows measure the sync agent's delay from a change's return to Qdrant's
  acknowledgement of the update (`wait=true`); the agents go through the broker, which asks
  Qdrant with the caller's uid in every filter.
