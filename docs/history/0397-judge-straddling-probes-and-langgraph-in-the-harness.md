# 0397 — The judge leaves out probes that straddle the next change; LangGraph's stores as systems of the comparison harness

Started: 2026-12-30, 06:51 Brasília time. Ended: 2026-12-30, 07:05 Brasília time for the code; the host runs of the dated section
ended at 08:10 and this record at 08:12 (both read
from `TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session; that is
calendar time, not effort. Estimates: the judge's fix S; the move of the series into the
harness is part of ADR-0064 phase 1 (M), of which this is the harness side without its guest
smoke.

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/compare-judge-memfw`, from `origin/main` `aef9086d`. Offline tests, then (dated
section below) a Linux smoke of the three systems and a re-judging of what survived on the
test host. Every result of the series stays exploratory.

Written by Claude Code, an AI assistant working as a subagent of the maintainer's coordinating
session. No person reviewed the code or this record.

## Goal

Two decisions of the maintainer of 2026-12-29 (journal 0395's follow-ups):

1. In `bench/compare-mcp/judge.py`, count in a window only the probes that finish before the
   file's next change: a probe that starts before a change and finishes after it must not
   inflate the window.
2. Move the memory-framework series into the harness (ADR-0064 §6): `langgraph-*` systems,
   the mutator driving the scenario's events, one judge; on the app side, one `PostgresStore`
   per agent. `bench/memory-frameworks/` keeps the scenario and the adapters.

## Decisions

- **A probe or call belongs to a window only if it ended before the next change started.**
  For every kind of event (revoke, grant, fresh), not only revocations: the same straddling
  probe can also mark a grant as censored when the next change is a revocation. The end of the
  probe window or of the run is not a change, so a probe that crosses it still counts. Probe
  counts, the first probe's delay and the period keep counting every probe that started before
  the horizon; the new field `straddling` says how many were left out.
- **Published numbers are not rewritten.** The raw run directories, with their probes, stayed
  on the test host and are not in `bench/results/`, so nothing could be recomputed here; each
  affected README gains a dated note saying which numbers would change and how.
- **One process per agent and prober, each with its own store.** The harness's model, and the
  maintainer's decision for `PostgresStore` (one connection per process, no pool).
  Consequence: the application's tables (members per space; owner, private flag and extra
  readers per memory) cannot live in one process's memory; they live in the same store, in the
  reserved namespace `("_app", ...)` (`lg_backends.StoreAclBackend`), and only the mutator
  writes them. The rule is the scenario's (`Policy.readable`); a test replays every event of
  both series and compares every user's reads and searches with the policy after each one.
  Alternative not taken: an application server process holding the tables and serving the
  agents over a socket; it adds a hop that the in-process library does not have.
- **`langgraph-inmemory` is not a system of the harness.** `InMemoryStore` lives in one
  process and cannot be shared by processes; it stays in `bench/memory-frameworks/openloop.py`
  (threads in one process). Open question below.
- **App processes do not change user**; their identity is the uid the application
  authenticates. They need neither root nor Linux, so the app runs go on the host as in journal
  0395. `langgraph-moobfs` agents and probers become their uid and call `MoobStore` themselves
  (`lg_backends.MoobClient`); the mutator and the oracle use the existing helpers
  (`lg_backends.MoobBackend`), which make each scenario call as the uid it names.
- **A gate against the policy.** Every user's search for every (space, kind) on the unchanged
  store, compared with what the policy allows (or a refusal where the user may read nothing in
  a space it is not a member of). `--gate stop` for the contract series, `report` for the
  realistic one, as the harness does.
- **A stand-in store for the offline tests**, `lg_backends.SqliteStandIn` (standard library's
  `sqlite3`, shared by processes), behind the system `langgraph-standin`: the whole pipeline
  (fork, pipes, probers, mutator, judge, `judge --policy`) runs on the developer machine
  without LangGraph. Not measured.

## Changes

- `bench/compare-mcp/judge.py`: `_windows()` keeps a probe, or an agent's call naming the file,
  only when it ended before the file's next change started; rows gain `straddling`; the module
  docstring states the rule. `test_harness.py`: `JudgeStraddle`, two tests (a straddling probe
  and call are left out; the same probe and call ending before the change count).
- `bench/compare-mcp/README.md`: the rule in "Reading the results"; the `langgraph-*` systems,
  files, commands and reading.
- `bench/results/` READMEs of the five smokes with probes: a dated note each.
- `bench/memory-frameworks/openloop.py`, `test_memfw.py`: docstrings only (`revoke_windows()`
  stays as a cross-check).
- `bench/compare-mcp/agents.py`: the prober's loop as `probe_loop(ask, ...)`, shared by
  `run_prober` and the langgraph prober.
- `bench/memory-frameworks/lg_backends.py`: `StoreAclBackend`, `MoobClient`, `SqliteStandIn`,
  `acl_readable` (appended; existing classes unchanged).
- `bench/compare-mcp/langgraphsys.py` (new): the systems, `check`, `plan`, `print_plan`, the
  agent, prober and gate children, the mutator, `run`, `judge_policy`.
- `bench/compare-mcp/harness.py`: the systems in `--system`; `--scale` also takes S0 and S2
  (the scenario's); `--gen`/`--manifest` required only for the other systems;
  `judge --policy NEW_DIR`.
- `bench/compare-mcp/test_langgraph.py` (new): six tests.
- `guest-smoke.sh`, `host-smoke.sh`: `CMCP_PY`, the guest's Python (one with LangGraph).
- `bench/memory-frameworks/README.md`, `config-langgraph.md`: a section and a dated note.
- ROADMAP E15 and E17, CHANGELOG, `docs/references.md` §127 (126 left to other branches),
  `docs/retired-claims.txt`, the history index.

## Evidence

On the developer machine (macOS, Python 3.15.2, no LangGraph), from each test's directory:

- `python3 -s -B -m unittest test_harness test_qdrant test_langgraph` in `bench/compare-mcp`:
  48 tests, OK, 4 skipped (Linux-only).
- `python3 -s -B -m unittest test_memfw` in `bench/memory-frameworks`: 15 tests, OK.
- **Negative round of the judge's fix:** the two new tests against `judge.py` of `origin/main`
  (a copy of `bench/` in a scratch directory): `test_straddling_probe_and_call_are_left_out`
  fails with `AssertionError: 385.0 != 0` (the call that started at 495 µs and ended after the
  grant at 500 µs counted as a 385 µs window); the other errors on the missing `straddling`
  field. Both pass with the fix.
- **Negative round of the app rule:** with `acl_readable` ignoring the private flag (a scratch
  copy), `StoreAcl.test_rule_follows_the_policy_through_the_plan` and
  `StandinRun.test_both_series` fail; they pass with the rule.
- A stand-in run by hand, `harness.py run --system langgraph-standin --scale S0 --agents 4
  --rate 10 --mut-rate 4 --duration 4 --probe-period-ms 5 --probe-window-s 0.5`: gate 0
  differences, 180 calls, 2 993 probes, 13 events, 0 leaks, 0 misses, revoke windows 0.
- `harness.py run --system langgraph-postgres --scale S1 --overlay realistic --dry-run`:
  prints the plan, writes nothing.
- `make lint`: passed. `shellcheck --shell=sh` on the two smoke scripts: clean.
  `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`. `git diff --check origin/main
  HEAD`: clean.

**Which published numbers the judge's fix changes** (not recomputed; raw probes on the test
host):

- `2026-12-29-macmini-memfw-langgraph-smoke`: the contract runs' revoke maxima (SqliteStore
  1 498.9 ms, PostgresStore 1 482.9 ms, MoobFS 1 499.4 ms) would be 0, as `memfw.py
  revoke-windows` already measured, and their censored revoke counts (9, 7, 1) would fall;
  grant and freshness censoring may change.
- The four `compare-mcp` smokes: zero revoke windows stay zero (the rule only removes
  evidence for a revocation); the non-zero maxima of `sql-root` (5.4 and 6.3 ms) and `qdrant`
  (46.6 and 61.5 ms) and the censored grant and freshness counts may change. Journals 0388
  and 0391 attribute them to probes a few milliseconds after the call returned (the follower's
  and the sync agent's delay), not to probes near the next change, so they are likely to stay;
  not verified against the raw probes.

## Dated section, 2026-12-30: Linux smoke and re-judging on the test host

Approved by the maintainer through the coordinating session. Run from `~/judge` on the test
host (a `git archive` of this branch at `40629b01`), under the host's shared VM lock, on CPUs 0
to 3: a hashed venv from `requirements-langgraph.txt`, PostgreSQL 17.12 in a container by the
digest of journal 0395, then both series of `langgraph-sqlite` and `langgraph-postgres` on the
host and of `langgraph-moobfs` in a guest (`host-smoke.sh` with `CMCP_PY`), with journal 0395's
settings (`--scale S1 --agents 8 --rate 5 --mut-rate 2 --duration 20 --probe-period-ms 10
--probe-window-s 2`). The lock was taken at 07:55 and the runs ended at 08:10 Brasília time.
Results and their table: `bench/results/2026-12-30-macmini-compare-langgraph-smoke/`.

- **Every run ended**, exit 0, 819 calls, 36 or 40 mutations, no mutation error, no lost
  probe event, no failed process; dmesg in the guest without BUG, WARNING or Oops. Neither risk
  named under Limitations showed: no lazy import failed after the children changed user, and no
  `database is locked` reached a SQLite process. Nothing needed a fix.
- **0 leaks in all eight judgements** (six runs, and the two MoobFS runs against the policy).
  **Revocation windows 0** everywhere. Straddling probes left out: 1, 0, 5, 1 in the app runs,
  0 on MoobFS.
- Gate: 0 differences on the app back ends and on MoobFS's contract series; 24 on MoobFS's
  realistic series (every member of `team` and `ops` misses the group spaces' memories written
  by others: the homogeneity rule, ADR-0063), recorded with `--gate report`.
- MoobFS's misses are journal 0395's: contract 6; realistic 1 363 by the kernel (1 309 static),
  1 370 by the policy.
- Q2 latency from schedule, p50 / p95: SQLite 38.8 / 1 481.8 and 37.7 / 3 753.6 ms, Postgres
  8.0 / 17.0 and 7.9 / 30.8 ms, MoobFS 1.4 / 3.2 and 1.2 / 3.0 ms. With 17 processes on one
  file SQLite is the bottleneck (a grant window of 1.5 s and the mutator up to 1.95 s late in
  the realistic run); Postgres without journal 0395's single lock answers in 8 ms against
  27–29 ms there. The MoobFS mutator ran up to 1.06 s late (nine helpers asked before and after
  each call on 4 vCPUs shared with 16 processes). Not a comparison.

**Re-judged with the new judge:**

- `2026-12-28-macmini-compare-mcp-smoke` (journal 0379): its raw runs were still in
  `~/harness1/out5/` (matched by calls, probes and mutations). Judged again on copies: both
  `judgement.json` files identical to the published ones; no probe straddled. Dated note
  added.
- `2026-12-28-macmini-compare-mcp-sql-smoke`, `-fuse-smoke`, `2026-12-29-macmini-compare-qdrant-smoke`
  and `2026-12-29-macmini-memfw-langgraph-smoke`: **could not be re-judged**; their raw
  directories had been deleted from the host earlier the same day. Dated notes say so; their
  numbers stay as published, with the earlier note on what would change.
- Letta's smoke runs (`~/letta/smoke1`, another branch, not on `main`): judged again on copies
  for that branch's information; leaks 0 and revocation windows 0 in all eight judgements;
  straddling probes 1, 1, 3, 0 in the four runs. Their results are that branch's to publish.

## Limitations

- One repetition per system and series, S1, 20 s: a smoke, not a measurement.
- `SqliteStore` is opened by up to 17 processes on one file with SQLite's default rollback
  journal and the 5 s busy timeout; contention there is part of what it measures, but a
  `database is locked` error would end a child.
- `langgraph-moobfs` children call `MoobStore` after changing user. Every module is imported
  before the fork, but a module that LangGraph or the library imports lazily, from a venv the
  test users cannot read, would fail there; the smoke will show it.
- The app back end in the harness keeps its tables in the store, which adds two store reads per
  search compared with journal 0395's in-memory tables; the numbers of the two are not
  comparable.

## Maintainer's decisions (2026-12-30)

The maintainer accepted the three recommendations of this journal on 2026-12-30:

- `InMemoryStore` stays in `bench/memory-frameworks/openloop.py` only; it is not a system of
  the harness, since it cannot be shared by processes.
- The app back end's permission tables live in the store's reserved namespace
  `("_app", ...)` (`lg_backends.StoreAclBackend`).
- A probe that straddles the next change is left out of grant and freshness windows as well,
  not only revocation windows.

## Next steps

- (Done on 2026-12-30, dated section above.) On the test host, the app systems (`VENV` from `requirements-langgraph.txt`; `MEMFW_PG` an
  empty database per run), both series:
  `VENV/bin/python -I bench/compare-mcp/harness.py run --system langgraph-sqlite --scale S1
  --agents 8 --rate 5 --mut-rate 2 --duration 20 --probe-period-ms 10 --probe-window-s 2
  --state NEW --out RUN` (and `langgraph-postgres`, and `--overlay realistic`).
- (Done.) In a guest: `CMCP_PY=VENV/bin/python CMCP_ARGS="--agents 8 --rate 5 --mut-rate 2 --duration 20
  --probe-period-ms 10 --probe-window-s 2 --overlay contract" sh bench/compare-mcp/host-smoke.sh
  ~/e13/kcache/linux-7.3.4 OUT langgraph-moobfs`, then `harness.py judge --policy COPY
  OUT/run-langgraph-moobfs`; the same with `--overlay realistic`.
- (Done for what survived; the rest was deleted.) Judge again the raw run directories still on the test host (journal 0395's `~/memfw1/smoke/`
  and the harness smokes) with the new judge, and replace the dated notes' "would" with
  numbers.
