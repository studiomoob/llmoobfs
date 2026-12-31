# 0412 — Integrating mem0, Letta and ai-memory into the harness; shared changes

Started: 2026-12-31, 12:11 Brasília time. Ended: 2026-12-31, 14:10 Brasília time (both read
from `TZ=America/Sao_Paulo date`); continued from 14:41 to 14:50 for the maintainer's decisions
after the smoke (the section of that name). Recorded: calendar time of one subagent session, about 2 h, of
which about 1 h 25 min went to the test host's shared VM lock (12 min waiting for it before
the smoke, then 1 h 14 min for a second round that never got it and was cancelled) and 13 min
to the guest runs; that
is calendar time, not effort. Estimate: S (hours) for the integration and the three shared
changes, part of ADR-0064's phase 5 preparation (roadmap E17).

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/harness-frameworks`, from `origin/main` `b2f57c9e` (which already has ROADMAP E19 to
E25 and ADR-0067). The smoke is exploratory (one repetition per system, S1, contract series,
not ADR-0061 §7's method).

Written with Claude Code (an AI assistant, subagent of the maintainer's coordinating session);
no person reviewed the code or this record.

## Goal

Bring the three finished topic branches of 2026-12-31 onto one branch over the current `main`,
and make the three changes to the harness's common code that the maintainer decided on
2026-12-31 and that each branch had left to the merge:

1. the readiness barrier of `mem0sys.py` (journal 0407) for the LangGraph systems too, as one
   helper all systems share;
2. the resource collector counting the processes the agents and probers start (ai-memory's MCP
   servers, journal 0409; the Letta router's two probing processes, journal 0408), and not
   recording a failed counter read every second when there is no layer (`letta-plain`);
3. in `run_mutator`, an update told to the freshness prober before the oracle's second sample,
   so that the judge sees a watcher's lag below that sample (journal 0408); permission changes
   keep the order.

No change to `layer/`, `include/`, the UAPI or `python/src/moobfs`.

## Integration

Each branch's commits were cherry-picked in order onto `claudiofp/harness-frameworks` (no merge
commit; the topic worktrees were not touched): `claudiofp/letta-harness` (journal 0408, 6
commits), `claudiofp/aimemory-harness` (journal 0409, 7 commits), then
`claudiofp/mem0-harness` (journal 0407, 21 commits, at `00baf39f`, once its agent had finished).
Every conflict was additive and kept both sides:

- `bench/compare-mcp/harness.py`: the module docstring names the three series; the imports of
  `LETTA_SYSTEMS` (with `add_letta_arguments`), `AIM_SYSTEMS` and `MEM0_SYSTEMS`; `--system`'s
  choices list all of them; `--qdrant`'s help names `mem0-*`; `--aim`, `--aim-grant-source`,
  `--mcp-site` and `--mem0-rank` side by side, then `add_letta_arguments(r)`; the dispatch
  tries Letta, mem0, LangGraph, ai-memory in turn (disjoint sets).
- `guest-smoke.sh`: the comment and the `--state` case lines for `aimemory-*` and `mem0-*`;
  `host-smoke.sh`: the comments for `CMCP_QDRANT`/`CMCP_PY` (mem0's wording), `CMCP_AIM`,
  `CMCP_MCP_SITE` and `CMCP_MEM`; the `vng` line passes `CMCP_AIM` and `CMCP_MCP_SITE` and takes
  `--memory "${CMCP_MEM:-6G}"` (mem0's default of 6 GB kept).
- `bench/compare-mcp/README.md`: the opening sentence names the four series; the file table,
  the run sections and the reading notes of Letta, ai-memory and mem0 one after the other;
  `bench/memory-frameworks/README.md`: Letta's table row and ai-memory's `requirements-mcp`
  row.
- `ROADMAP.md`, E17's row: each branch had edited only its own framework's clause; the three
  clauses were applied to the one row by text (the second ai-memory edit replaced its first).
- `CHANGELOG.md` (entries newest first: 0409, 0408, 0407, then 0406), `docs/history/README.md`
  (0406 to 0409 in order), `docs/references.md` (§136 of `main`, then §138, §139 and §137 in
  the order the branches arrived; the file is in order of addition, not of number).

`langgraphsys._load`: the Letta branch had added a `sysmod` parameter, the mem0 branch had its
own copy of `_load` with the barrier, and ai-memory its own `_load` (its children take a
context, not a system name, and it starts ai-memory's server). After the shared change below,
the LangGraph, Letta and mem0 systems share one `_load`; ai-memory keeps its own body but the
shared barrier helper.

`docs/retired-claims.txt` needed no line: no current-state document (`check-retired-claims.sh`'s
list) states anything this integration changes; E17's row still says "on a branch", which
stays true until the merge.

## Decisions (the maintainer's, 2026-12-31)

- **One readiness barrier for every framework system**, in a module of its own,
  `bench/compare-mcp/readiness.py`: `signal_ready`, `read_t0`, `wait_ready` (with a time limit,
  `CMCP_READY_TIMEOUT_S`, 300 s by default; `MEM0FW_READY_TIMEOUT_S` still read) and
  `release`. `langgraphsys._load` uses it, so `langgraph-*`, `letta-*` and (now through `_load`)
  `mem0-*` wait for every agent and prober to open its store, client or `Memory` before t0;
  t0 is one second after the last child is ready (was two seconds after the forks for
  LangGraph and Letta). A child late past the limit does not hold the run: the load starts
  without it and `run.json` counts the ready ones (`children_ready`, `children_ready_s`), as
  mem0's barrier did. `aimemorysys.py` calls the same helper in strict mode (no load unless
  every MCP server started, its behaviour since journal 0409, limit 180 s). The Letta prober,
  which forks a search and a freshness process, reports ready once both have. The "first heavy
  object before forking" of journal 0407 stays mem0's (`first_memory`); the LangGraph app
  systems already open and fill their store in the driver before the forks, and Letta's client
  is the standard library.
- **The collector samples every role with its descendants** (the sum over the process, its
  live descendants and their reaped children, as for `daemon-*` since journal 0388), stopping
  at any process that is a role of its own and at the collector, so nothing is counted twice;
  `mutator`, the driver whose children are the load's, is sampled alone as before. A role's
  sample now carries `procs`. When the first read of the layer's counters fails and none has
  succeeded, the collector records the error once and stops asking.
- **An update is told before the oracle's second sample.** In `langgraphsys.run_mutator`, for
  an event `update` whose call succeeded, the fresh events are computed from the oracle's first
  sample (an update changes no permission) and sent as soon as the call returns; the second
  sample follows and is logged as before. Permission changes (revoke, grant, create, forget,
  shares) keep the order: their events depend on the second sample. `mutations.jsonl` gains
  `notified` (when the last notification was sent) and, for an update,
  `update_readability_changed` (users whose readability differed between the samples; 0
  expected). `run.json` says `update_notified: before the oracle sample`.
- **mem0's ranking in the campaign is a series of its own at a lower rate**: the same 8 agents
  at about 0.5 requests a second each (`--rate 0.5`, which the harness already accepts), in the
  12 GB guest, reported against `MockEmbeddings` at that same rate. Recorded in both READMEs
  and as a dated note on `bench/results/2026-12-31-macmini-mem0-rank-exploratory/`; not run.

## Maintainer's decisions after the smoke (2026-12-31)

- `guest-smoke.sh` gives the `langgraph-*` app systems a `--state` (on the guest's ext4 disk,
  `/tmp/c/disk/state-SYSTEM`), so `langgraph-sqlite` runs in a guest; `langgraph-postgres`
  still needs `MEMFW_PG` and runs on the host. Commit `3ce17141`; checked offline (`sh -n`,
  `shellcheck --shell=sh`, the script's `case` evaluated for each system, and
  `langgraphsys.check` and `--dry-run` accepting the `--state` it gives); not run in a guest.
- ai-memory keeps its own load body (each agent and prober starts its own MCP server or reader,
  and the run starts ai-memory's server and the grant sidecar) and the strict barrier, through
  the shared helper.
- The branch merges now; the two runs cancelled above (`aim2.sh`, `sqlite.sh`) follow as a small
  results follow-up when the lock is free, not before the merge.
- Public surfaces state the merge: ROADMAP E17's row (the Letta, ai-memory and mem0 clauses say
  merged on 2026-12-31 with this integration, and the four frameworks share one load body, one
  barrier and one judge), `docs/comparisons.md`'s "Where the harness stands" and
  `site/comparisons.html` and `site/pt/comparisons.html` (from `scripts/site-journey.py`, both
  languages): the framework series run in the harness under the same judge. The old ROADMAP
  wording is in `docs/retired-claims.txt`.

Alternatives not taken: a copy of the barrier in each module (the maintainer asked for one
helper); folding `aimemorysys._load` into the shared one (its children, its server and its
sidecar differ; the helper is shared instead); sampling the mutator with its descendants (it
would add the collector and any untracked child of the driver).

## Changes

- `bench/compare-mcp/readiness.py` (new): the barrier.
- `bench/compare-mcp/langgraphsys.py`: `run_agent` and `run_prober` take the ready pipe (and
  the agent its t0 pipe); `_load` waits on the barrier, takes `sysmod`, `extra_pids`,
  `info_extra` and an optional `open_mutator` of the system module; `run_mutator` tells an
  update early.
- `bench/compare-mcp/lettasys.py`: its children take the pipes; the prober's two processes
  report to it, it reports once.
- `bench/compare-mcp/mem0sys.py`: `_load` is a wrapper of `langgraphsys._load` (the Qdrant
  server among the collector's processes, mem0's fields in `run.json`); `open_mutator`,
  `FRAMEWORK`; its own `signal_ready` gone.
- `bench/compare-mcp/aimemorysys.py`: `_ready` and `_wait_ready` replaced by the helper; the
  collector is given the wiki, the mount's root, instead of the workspace below it (commit
  `9f4c86c6`): the smoke showed `GET_INFO` failing with `ENOTTY` there, which journal 0409's
  runs had recorded in every sample, so ai-memory's index counters had never been read.
- `bench/compare-mcp/collector.py`: `children_map`, `tree_sample(pid, kids, skip)`,
  `sample_roles`; the counters' error recorded once.
- `bench/compare-mcp/test_shared_load.py` (new): seven tests (below).
- `bench/compare-mcp/guest-smoke.sh`: a `--state` for `langgraph-sqlite` and `langgraph-standin`.
- READMEs, `docs/references.md` §140, `CHANGELOG.md`, this journal and the history index;
  `bench/results/2026-12-31-macmini-harness-integration-smoke/`.

## Evidence

Offline on this Mac (Python 3.13, `python3 -s -B -m unittest` in each directory):
`bench/compare-mcp` 74 tests OK (6 skipped: Linux or root), `bench/memory-frameworks` 65 tests OK
(5 skipped). Before the shared changes, after the three integrations, the same suites gave 67 and
65 tests, OK.

On the test host (Debian 13, Linux 6.12.111, Python 3.13.5, not root), from a `git archive` of
`2431e7ea`: `bench/compare-mcp` 74 tests OK, `bench/memory-frameworks` 65 tests OK (1 skipped);
`test_shared_load` 7 of 7 run, the two collector tests included.

Negative rounds (each on a copy of the tree, the change reverted or altered, the new tests run):

- `run_mutator` as on `main` (oracle, then notify, for every event):
  `test_update_told_before_the_second_sample` fails (`['oracle', 'oracle'] != ['oracle']`), and
  the permission test errors (no `notified` field).
- Every event told early (the update's rule applied to all): the permission test fails, no
  revoke event is sent at all (the events of a permission change exist only from the second
  sample).
- `readiness.wait_ready` returning at once: `test_every_child_ready_before_t0` fails (`0 != 12`),
  the late-child test (`0 != 11`) and the strict test fail.
- On the test host, `collector.py` of `main`: the descendants test errors (no `sample_roles`),
  the counters test fails (`10 != 1`: the error recorded on every sample); the new collector
  with the old rule (descendants for `daemon-*` only): the descendants test fails (`procs`
  missing for an agent).

The guest smoke, on the test host, under the shared VM lock (held 12:37 to 12:50),
CPUs 0 to 3, one virtme-ng guest per framework (Linux 7.3.4-virtme, 4 vCPUs, 6 GB), from a
`git archive` of `2431e7ea`; S1, contract series, one repetition each, the settings of each
branch's smoke (journal 0409's 60 s and one mutation a second for ai-memory). Details and the
judgements in
[`bench/results/2026-12-31-macmini-harness-integration-smoke/`](../../bench/results/2026-12-31-macmini-harness-integration-smoke/README.md).

- `langgraph-moobfs`, `letta-plain`, `letta-moobfs`, `aimemory-moobfs-inproc`,
  `mem0-moobfs-post`: every run finished (rc 0), gate 0 differences, no leak in the kernel's
  judgement, MoobFS's 6 misses after a change as before on LangGraph and Letta, revocation
  windows 0 except ai-memory's sidecar poll (44.1 ms median, 50.7 ms in journal 0409's smoke);
  `judge --policy` no leak except ai-memory's 51 item events it cannot express (54 before).
  dmesg: no BUG, WARNING or Oops.
- Barrier: 16 of 16 children ready on every run of the shared `_load` (0.00 to 0.03 s after the
  forks for LangGraph and Letta, 0.84 s for mem0).
- Update order: in every run each successful update was notified before its second sample
  (12 of 12 on LangGraph, Letta and mem0, 18 of 18 on ai-memory) and each permission change
  with events after it (24 of 24; 20 of 20); no update changed a user's readability between the
  two samples. The fresh median fell against the earlier smokes (one repetition each): 3.6 to
  1.0 ms on `letta-plain`, 3.1 to 2.0 ms on `letta-moobfs`, 7.7 to 5.9 ms on
  `langgraph-moobfs`, 37.1 to 29.2 ms on `mem0-moobfs-post`; the median gap between an
  update's return and its second sample was 1.4 to 2.7 ms.
- Collector: the Letta probers sampled with their two probing processes (3 per role);
  `letta-plain` recorded the counter error once in 23 samples; `langgraph-moobfs`,
  `letta-moobfs` and `mem0-moobfs-post` read the counters in every sample;
  `aimemory-moobfs-inproc` recorded `ENOTTY` once, which led to the fix above.
- Not run: `langgraph-sqlite` failed at once in the guest (`guest-smoke.sh` passes no `--state`
  to the `langgraph-*` systems; journal 0397 ran the app systems on the host). Its host run and
  a second ai-memory guest (`aimemory-moobfs`, to show the MCP servers counted with their
  agents and probers, and `aimemory-moobfs-inproc` after the counters' fix) were queued under
  the lock, waited 1 h 14 min behind another job that held it, and were cancelled (their
  `flock` processes killed by pid; nothing of theirs ran).
- One difference not explained by the changes: `mem0-moobfs-post`'s mutation lateness peaked at
  394.5 ms (6.3 ms in journal 0407's third smoke); one repetition.

`make lint` passed; `sh scripts/check-retired-claims.sh` printed `RETIRED_CLAIMS_OK`;
`git diff --check origin/main` was clean.

## Limitations

- One repetition per system, S1, contract series only: a check that nothing broke, not a
  measurement. The ranking option was not run.
- **Not shown in a run:** the MCP servers counted with ai-memory's agents and probers
  (`aimemory-moobfs` not run; the offline test shows the rule on Linux), the counters read at
  ai-memory's wiki (`9f4c86c6`, not run in a guest), and the LangGraph app systems with the
  barrier (`langgraph-sqlite`, `langgraph-postgres` not run; `langgraph-standin` runs offline).
- The barrier test with a late child sleeps 4 s; on a loaded machine its 3 s bound could be
  tight.
- **Left on the test host**, in `~/hfw/`: `src/` and `src2/` (archives of `2431e7ea` and
  `9f4c86c6`), `neg/` (the collector's negative-round copy), the raw runs `out-lg/`,
  `out-letta/`, `out-aim/`, `out-mem0/`, the policy copies `pol-*` and their logs, `pub/`, the
  scripts `smoke.sh`, `sqlite.sh`, `aim2.sh`, `collect.py` and their logs. To be deleted when the
  maintainer agrees.

## Next steps

- The maintainer rebases, signs and merges the branch (one pull request).
- A small results follow-up, when the lock is free: `aimemory-moobfs` and
  `aimemory-moobfs-inproc` in one guest (the MCP servers' count, the counters at the wiki) and
  `langgraph-sqlite` (`~/hfw/aim2.sh`, `~/hfw/sqlite.sh`; `langgraph-sqlite` can now also run in
  a guest).
- The campaign (ADR-0061 §7's method) with the four frameworks, including mem0's ranking series
  at 0.5 requests a second per agent in the 12 GB guest.
