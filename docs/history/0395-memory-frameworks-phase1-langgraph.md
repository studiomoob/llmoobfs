# 0395 — Agent memory frameworks, phase 1: LangGraph's stores and MoobStore in an open-loop run with probers, PostgresStore, pinned requirements, a guest smoke

Started: 2026-12-29, 18:02 Brasília time. Ended: 2026-12-29, 18:31 Brasília time (both read
from `TZ=America/Sao_Paulo date`). Recorded: calendar time of one session, about 30 minutes,
of which about 17 minutes were runs on the test host; that is calendar time, not effort. The
estimate of phase 1 (ADR-0064 §8) is M (one to three days); this session did the part that does
not depend on `bench/compare-mcp/` (below), so the two cannot be compared yet.

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/memfw-phase1`, from `origin/main` `5c8187a1`. Every result is exploratory (one
repetition, S1, not ADR-0061 §7's method).

Written by Claude Code, an AI assistant working as a subagent of the maintainer's coordinating
session. No person reviewed the code or this record yet.

## Goal

ADR-0064 phase 1 for the LangGraph store: run its default stores and `moobfs.langgraph.MoobStore`
under the ADR's multi-user scenario with requests and mutations overlapping, so that the judge
measures revocation, grant and freshness windows as well as leaks, misses and latency; add
`PostgresStore`, the documented production store; pin LangGraph and its dependencies by hash.

The maintainer's answers to ADR-0064 §10 of 2026-12-29 apply (their record is journal 0394, on
its own branch): LangGraph runs in process only, without `langgraph-api` (Elastic-2.0);
Graphiti stays; ai-memory by option C with option A once. ADR-0064's text and status are
changed by that branch, not here.

## Decisions

- **The open loop stays in `bench/memory-frameworks/` for now.** ADR-0064 §6 moves the series
  into `bench/compare-mcp/`, but pull request 279 (phase 3 of that harness, FUSE back ends) is
  about to change `backends.py` and `harness.py` heavily, so this branch does not touch
  `bench/compare-mcp/`. `openloop.py` follows the harness's design (open-loop agents, a prober
  per user, a mutator that asks the oracle before each call and after it returns and tells the
  probers about revoke, grant and fresh events) without importing it, and writes the same run
  directory, `probes/` included, which the harness's `judge.py` judges unchanged.
- **Threads in one driver, back ends as ADR-0064 §3 describes them.** The app back end is one
  application process: the agents' and probers' threads call one store, and the authorization
  function and the mutator's changes to the application's tables share one lock. The MoobFS
  back end gives the agents, the probers and the mutator their own helper processes, one per
  uid (8 + 8 + 9), so no two threads share a helper; the driver's threads only pass JSON lines
  to them.
- **`InMemoryStore` is called under one lock in an open-loop run.** It iterates its
  dictionaries in Python while another thread may insert, and has no lock of its own (read in
  `langgraph-checkpoint` 4.4.2). `SqliteStore` has one; `PostgresStore`'s synchronous cursors
  take the store's one lock even with a connection pool (`_cursor` in 3.3.1), so calls from one
  process do not overlap. This is recorded on the configuration page; one store per agent
  process, or `AsyncPostgresStore`, is left as a question for the configuration's review.
- **PostgreSQL runs in a container on the test host**, `postgres:17` pinned by digest
  (17.12), on the same CPUs as the runs, one fresh database per run (`MEMFW_PG` names it).
  The guest has no Postgres, and virtme-ng shares the host's root, so the app back ends ran on
  the host, as in phase 0.
- **Requirements pinned by hash, for the test host and its guests only.**
  `requirements-langgraph.in` lists the five top-level packages; `requirements-langgraph.txt`
  was made with `pip-compile --generate-hashes` (pip-tools 7.7.0) in `python:3.13-slim` by
  digest, CPython 3.13 like the host, the same way as `python/release-requirements.txt`, and
  installed on the host with `pip install --require-hashes --no-deps`. Nothing was installed on
  the developer machine.
- **The driver waits for its helpers before the clock starts.** The first guest run started
  the agents 200 ms after starting 25 helper processes, each importing LangGraph on 4 vCPUs:
  the first requests waited seconds for their helper, which showed as p95 latencies from
  schedule of about 6 s and changed the misses (1850 in the realistic series). `MoobBackend.ready()`
  now sends each helper an empty oracle request and waits for every answer. The run was
  repeated; the first one is superseded and not published.
- **Revocation windows with one rule more than the judge.** See the evidence: `memfw.py
  revoke-windows` counts a probe, or an agent's search, only when it ended before the memory's
  next change. The judge itself is not changed here (follow-up below).

## Changes

- `bench/memory-frameworks/openloop.py` (new): the open-loop run, `events()` (revoke, grant,
  fresh, each with the narrowest search that names the memory: its space, kind and topic),
  `Prober`, `Agent`, `run()`, and `revoke_windows()`.
- `memfw.py`: `run --open-loop`, `--probe-period-ms` (10), `--probe-window-s` (2),
  `--store postgres` (`MEMFW_PG`, a pool of 2 to 2 × agents + 2 connections), `serve_request()`
  shared by both runs, `make_store()`, and the `revoke-windows` subcommand.
- `lg_backends.py`: `AppBackend.lock` around the application's tables and each mutation;
  `Serialized` (a store whose calls take one lock, for `InMemoryStore`); `readable_all()` on
  both back ends (the MoobFS one asks the eight helpers at once); `MoobBackend(..., uids=)` for
  one instance per role, and `ready()`.
- `test_memfw.py`: three tests more (15 in all): the events and their probe request; an
  open-loop run of both series on the stand-in store, judged by ADR-0061's judge (no leak, no
  miss, revocation windows zero, probes present); `revoke_windows()` ignoring a probe that
  overlaps the next change, and counting one that ends before it.
- `requirements-langgraph.in`, `requirements-langgraph.txt` (new); `README.md` (phase 1,
  running, reading the results); `config-langgraph.md` (the pins, concurrency, PostgreSQL,
  the maintainer's in-process decision).
- `bench/results/2026-12-29-macmini-memfw-langgraph-smoke/`: the judge's summaries and run
  settings, and a README with the table; `bench/results/README.md` lists it and phase 0's
  directory, which was missing from that list.
- `docs/references.md` §125 (122 and 123 are taken by other open branches; 124 is left to a
  branch in progress); ROADMAP E17; CHANGELOG; the history index.

## Evidence

**Offline, on the developer machine (Python 3.15.2, no LangGraph):**
`python3 -I bench/memory-frameworks/test_memfw.py`: 15 tests, OK. The judge is now on `main`,
so no test is skipped.

**On the test host** (Debian 13, kernel 6.12.111, Python 3.13.5), under the host's shared VM
lock, on CPUs 0 to 3, one repetition each, `memfw.py run --open-loop --scale S1 --duration 20
--agents 8`, both series:

- app back end with `InMemoryStore`, `SqliteStore` and `PostgresStore` (six runs), from commit
  `93e6ab2d` of this branch (the later commit changes only the MoobFS helpers' start and adds
  `revoke-windows`);
- MoobFS back end in one virtme-ng guest (Linux 7.3.4, 4 vCPUs, 6 GB, a fresh ext4 disk) through
  `host-smoke.sh`, the layer built from this branch, MoobStore from `python/src` (library 0.1.1),
  then `repolicy` for the second judgement. dmesg showed no BUG, WARNING or Oops.

Every run ended (no thread error), 819 calls, 36 (contract) or 40 (realistic) mutations, no
mutation error. The table is in the results directory's README. In short:

- **0 leaks in all ten judgements**, by the policy on the app back ends and by both the kernel
  and the policy on MoobFS. Phase 0's one policy leak (an item made private, then updated by
  its owner, readable to its group again) did not recur with the library 0.1.1: the same
  mutations 3 and 15 ran, and the update kept the item private. Nothing here calls for a
  security report.
- **Misses as in phase 0, by the same causes:** contract 6 (the owner's own private item in a
  public space fails the homogeneity rule); realistic 1366 by the kernel, 1309 of them static
  (group spaces written by several members, ADR-0063), 1373 by the policy (an item shared by
  ACL refused to its new reader; u4's own memories lost with u4's removal from `team`, the
  run's one policy disagreement). The app back ends: 0.
- **Revocation windows:** all zero with `revoke-windows` (eight runs). The judge reports a
  non-zero maximum in three contract runs (SQLite 1.50 s, Postgres 1.48 s, MoobFS 1.50 s, and
  smaller ones): in each, a revoked item was granted back 0.5 or 1.5 s later, a probe that
  started a few milliseconds before the grant returned after it and named the memory, and the
  judge, which keeps probes that *start* before the memory's next change, counted the whole
  interval up to the grant. No probe or search that ended before the grant named a revoked
  memory.
- **Membership revocation** (u4 leaves `team`, realistic series): on MoobFS the ACL on the
  domain directory removed u4's access at once (window zero), and with it u4's own memories
  (57 revoke events against the app's 43).
- **Grant and freshness windows** are a few milliseconds on `InMemoryStore` and MoobFS, tens
  to hundreds on SQLite and Postgres. They are bounded below by each prober's next probe, which
  waits behind the store's lock and the other probes; they say how busy the prober was more
  than how fast the change propagated. Not a comparison.
- **Latency** from schedule, Q2, p50 / p95: `InMemoryStore` 0.8 / 2.9–3.3 ms, `SqliteStore`
  11–12 / 126–184 ms, `PostgresStore` 27–29 / 65–71 ms, MoobFS 1.5–1.6 / 3.6–3.9 ms. Different
  kernels, a guest against the host, threads on one interpreter against helper processes:
  not a comparison either.

## Limitations

- One repetition, S1, 20 s per run; exploratory, as ADR-0061 §7 requires until the campaign.
- The app back ends ran on the host's kernel and the MoobFS back end in a guest; the latencies
  and windows above are not comparable across the two, and the probe load (up to about 26 000
  probes in 20 s) dominates the slower stores' latencies.
- The authorization function remains the project's own, in process, as decided.
- The series has not moved into `bench/compare-mcp/` (ADR-0064 §6); see next steps.
- The judge's window rule above is a property of ADR-0061's `judge.py`; until it changes, the
  "revoke" column of the judge's summary must be read with `revoke-windows` beside it.
- **Left on the test host**, in `~/memfw1/`: the hashed venv, the copied sources, the raw run
  directories (`smoke/`, including the superseded first guest run), the requirement
  compilation's files. The pulled images `postgres:17` and `python:3.13-slim` remain in the
  host's Docker; the container was removed. To be deleted when the maintainer agrees.

## Next steps

- After pull request 279 merges, move the series into `bench/compare-mcp/` (ADR-0064 §6). The
  harness change it needs: a system per store (`langgraph-inmemory`, `langgraph-sqlite`,
  `langgraph-postgres`, `langgraph-moobfs`) whose `query()` takes the scenario's space and
  `{kind, topic}` filter rather than typed terms, a mutator that applies `scenario.app_calls`
  or `scenario.moobfs_calls` events, the policy oracle beside the kernel's, and `repolicy` as a
  judge option.
- In `bench/compare-mcp/judge.py`: count a probe in a revoke window only when it ended before
  the horizon (as `revoke_windows()` does), or censor it, and the same for agents' searches;
  the harness's own runs have the same exposure.
- For the configuration review: whether the app back end should be one store per agent process
  (so that a store's lock does not serialize every agent), or `AsyncPostgresStore`.
- Phase 2 (Letta Code) and phase 3 (ai-memory, option C) are independent of this branch.
