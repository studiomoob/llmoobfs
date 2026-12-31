# 0409 — ai-memory in the comparison harness: `aimemory-own` and `aimemory-moobfs` (option C, reads over MCP on stdio with a pinned SDK), a guest smoke

Started: 2026-12-31, 08:41 Brasília time. Ended: 2026-12-31, 10:46 Brasília time (both read from
`TZ=America/Sao_Paulo date`); continued after the maintainer's decisions from 11:00 to 11:44
(the dated section below: about 44 min calendar time, of which 11 min the guest runs and
about 9 min the wait for the lock). Recorded: calendar time of one subagent session, about 2 h 05 min, of
which about 1 h 10 min were waits for the test host's shared VM lock and 36 min the guest runs; that
is calendar time, not effort. Estimate: the move of a framework into E15's harness is part of
ADR-0064's phase 5 preparation, M (one to three days); this work did the systems, the offline
tests and an exploratory smoke, not the campaign.

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/aimemory-harness`, from `origin/main` `d3c0826e`. Every result is exploratory (one
repetition, S1, not ADR-0061 §7's method).

Written with Claude Code (an AI assistant, subagent of the maintainer's coordinating session);
no person reviewed the code or this record.

## Goal

The maintainer's step of 2026-12-31: bring every ADR-0064 framework into ADR-0061's harness
(`bench/compare-mcp/`), as journal 0397 did for LangGraph, so that phase 5's campaign runs all of
them with one harness and one judge. This branch does ai-memory, by option C as journal 0398
decided it, and carries out the maintainer's three decisions of 2026-12-30 still pending there:

1. option C's reads over the real MCP framing on stdio, with a pinned `mcp` SDK (hashed
   requirements), one MCP server process per agent, compared in the smoke with journal 0398's
   in-process reads so that the framing's cost is visible;
2. the mutator at one mutation a second for ai-memory only (the recorded deviation, ADR-0064's
   dated note of 2026-12-30);
3. `embedding_provider = "none"`.

And to find out, without implementing it, whether ai-memory 3.8.4 offers a notification of grant
changes that could replace the sidecar's 50 ms poll.

No change to `layer/`, `include/`, the UAPI or `python/src/moobfs`.

## Decisions

- **Three systems in one module**, `bench/compare-mcp/aimemorysys.py`, imported by one line
  of `harness.py` (additive, so that the three framework branches of 2026-12-31 merge with
  additive conflicts only):
  - `aimemory-own`: ai-memory's server alone (its data directory in `--state`); every agent and
    prober process calls ai-memory's MCP tools over Streamable HTTP with its user's own key
    (`aimemory_backends.AimApp`, unchanged); these processes do not change user.
  - `aimemory-moobfs`: option C; every agent and prober process becomes its uid and starts its
    own `python -m moobfs.mcp --root WORKSPACE --read-only`, talking MCP to it over stdio.
  - `aimemory-moobfs-inproc`: option C with journal 0398's reads (`moobfs.mcp.Memory` in the
    agent's process), the baseline that shows the framing's cost. It is a system of its own
    rather than a flag, so that `guest-smoke.sh` runs both in one guest by name.
- **One MCP server per agent and per prober process.** The harness has one agent and one
  prober process per uid; each starts its own server, as an agent host starts one for its
  agent. The probers read through the same path as the agents, so the windows are what an
  agent reading over MCP would see; the cost is two servers per uid (16 in a run).
- **The client is the standard library; the server is the SDK's.** `aimemorysys.StdioMcp`
  speaks the stdio transport of the MCP specification (newline-delimited JSON-RPC:
  `initialize`, `notifications/initialized`, `tools/call`; it skips notifications and
  requests of the server's). The framing under test is the server's, `moobfs.mcp.build_server`
  on `mcp.server.MCPServer`; an SDK client in every agent process would have added the SDK's
  own client cost and an asynchronous runtime to the agents, which ai-memory's HTTP agents
  (`aimemory_client.py`, also standard library) do not have.
- **The SDK pinned**: `mcp` 2.4.1, the newest release on 2026-12-31, with its 27 dependencies,
  in `bench/memory-frameworks/requirements-mcp.txt` (pip-compile 7.7.0 `--generate-hashes` in
  `python:3.13-slim` by digest, as the LangGraph and mem0 requirements). The test users cannot
  read the checkout or a venv in a home directory, so the harness copies the venv's
  site-packages (`--mcp-site`) and `python/src/moobfs` into `--state/py`, readable by all, and
  each server runs with that `PYTHONPATH` and `cwd=/`; its standard error goes to
  `--state/mcp-log` (mode 1777), copied into the run directory as `mcp/`.
- **The children say when they are ready.** Sixteen MCP servers starting at once on four vCPUs
  take many seconds, which a fixed start delay (2 s in `langgraphsys`) would have charged to
  the first requests. Every agent and prober writes a byte to a pipe once its read path is up;
  the driver then sets `t0` half a second ahead and sends it to the agents. `run.json` records
  the wait (`children_ready_s`).
- **One mutation a second, enforced**: the `aimemory-*` systems refuse any other `--mut-rate`.
- **Embeddings off**: the server runs with `AI_MEMORY_EMBEDDING_PROVIDER=none`, as in journal
  0398; `config.rs` (`embedder_config`, line 4280 at the tag) maps `none` to no embedder. Its log
  says "AI_MEMORY_EMBEDDING_PROVIDER unset; vector search disabled": the wording is the same for
  `none` and for no setting, but an unset variable would have chosen the local provider, so the
  line confirms that vectors are off. `run.json` records `embedding_provider: none`.
- **60 s per run, not the brief's 20 s.** At one mutation a second, the seeded plans of 20, 30
  and 40 s (contract) and 20 and 30 s (realistic) hold no membership revocation (dry runs of
  both series), and the revocation is option C's known loss; at 60 s both series hold one, the
  same plans as journal 0398.
- **The oracle stays ai-memory's grants** (`GrantsPolicy`): with the lower kernel as the
  oracle, the mutator's sample right after the admin call would still find the file readable
  (the sidecar has not mirrored the change yet), and the revocation window would vanish from
  the judgement. The kernel is compared with the grants before the load and after it
  (`kernel_vs_grants`), as in journal 0398; `judge --policy` gives the full policy's judgement
  (`langgraphsys.judge_policy`, unchanged).
- **Reused, not refactored**: `langgraphsys.gate_expected`, `gate_differences` and
  `run_mutator`; `aimemory_run.start_sidecar`, `project_dirs` and `kernel_disagreements`;
  `aimemory_helper.terms`, `error_name`; `agents.probe_loop`; `harness.fork_json` and
  `_child`. The server's start (journal 0398's guest script) moved into the harness
  (`AimServer`), so that the harness's `guest-smoke.sh` runs these systems like the others.
- **`--mount` is not used** by these systems: the mount point is the server's `wiki` directory
  under `--state/data`, which ai-memory requires.

## Investigation: a notification of grant changes in ai-memory 3.8.4

Read on the test host at commit `24e7e530` (references §139). **ai-memory 3.8.4 offers no
notification of grant changes.**

- Its admission webhooks (`docs/admission-webhooks.md`, `crates/ai-memory-wiki/src/admission.rs`)
  fire on `write_page`, `consolidate`, `delete`, `delete_event_ledger`, the purges, the moves and
  the handoff and message operations (`AdmissionOp`); none is a grant, a revocation or an access
  change.
- Its MCP server has no notification or subscription (`crates/ai-memory-mcp/src`).
- Its wiki watcher (`crates/ai-memory-wiki/src/watcher.rs`) is inbound: ai-memory reindexing
  files that change under it.
- Every grant change is recorded in `audit_log` (`crates/ai-memory-store/src/grants.rs`:
  `grant_access`, `revoke_access`, `set_project_access`, and the workspace ones), readable
  through `GET /admin/audit-log` (root-only on a multi-user server, newest first, an `op`
  filter and a `before_id` cursor, at most 200 rows). Polling the newest row would make each
  poll cheaper than listing every grant, but it is still a poll: the window is the period, not
  shorter.

What could shorten the window, not implemented: an inotify watch on ai-memory's SQLite files as
a doorbell for the poll (it couples the sidecar to an internal file and rings on every page
write too), or a change upstream (an admission operation for grants, or a webhook on
`audit_log`). Listed as questions for the maintainer.

## Changes

- `bench/compare-mcp/aimemorysys.py` (new): the systems, `check`, `print_plan`, `StdioMcp`,
  `MoobReader`, `AimServer`, the agent, prober and gate children, `run`, `_load`.
- `bench/compare-mcp/harness.py`: one import, the systems in `--system`, `--aim`,
  `--mcp-site`, the dispatch in `main` (an additive block).
- `bench/compare-mcp/host-smoke.sh`, `guest-smoke.sh`: `CMCP_AIM`, `CMCP_MCP_SITE`, and an
  `aimemory-*` case (state on the guest's ext4 disk).
- `bench/compare-mcp/test_aimemory_harness.py` (new): four offline tests.
- `bench/memory-frameworks/requirements-mcp.in`, `requirements-mcp.txt` (new).
- `bench/compare-mcp/README.md`, `bench/memory-frameworks/README.md`, `config-aimemory.md`
  (the reads, a section on the harness, the investigation under "For review").
- `bench/results/2026-12-31-macmini-aimemory-harness-smoke/` (new), `bench/results/README.md`.
- ROADMAP E17 (ai-memory's clause only), CHANGELOG, `docs/references.md` §139, the history
  index.

## Evidence

Offline, on the development machine (macOS, Python 3.15.2, no package installed), from each
test's directory:

- `python3 -s -B -m unittest test_aimemory_harness` in `bench/compare-mcp`: 4 tests, OK
  (`--dry-run` of the three systems writes nothing and the 60 s plan holds a membership
  revocation; the refusals; `StdioMcp` against a stand-in stdio server that interleaves
  notifications, and `MoobReader`'s mapping of its answers and refusals; two whole runs of
  `aimemory-own`, one per series, against `test_aimemory.py`'s stand-in of ai-memory's server,
  in several processes: gate 0, no leak, no miss, the judgement against the full policy
  differing where the inexpressible events are).
- `python3 -s -B -m unittest test_harness test_langgraph test_qdrant`: 48 tests, OK, 4 skipped
  (Linux only); `test_aimemory test_memfw` in `bench/memory-frameworks`: 25 tests, OK.
- At the end of the work: `make lint` passed; `sh scripts/check-retired-claims.sh`:
  `RETIRED_CLAIMS_OK`; `shellcheck --shell=sh` on the two smoke scripts: clean; `git diff --check
  origin/main HEAD`: clean; the four test modules of `bench/compare-mcp` together: 52 tests, OK, 4
  skipped. The guest runs used the tree at `ee713b58`; the only later code change wraps a line
  of the dry-run's text.

On the test host, outside a guest: `requirements-mcp.txt` installed with `--require-hashes
--no-deps` in `~/h-aimem/venv-mcp`; `python -m moobfs.mcp --read-only` from this tree answered
`initialize`, `tools/list` and `tools/call` over stdio with `mcp` 2.4.1 (protocol
`2025-06-18`), and `StdioMcp` against it: `info`, an empty `query`, a refused `read` mapped to
`ENOENT`; 200 `info` calls took 3.3 ms each on the busy host; the server took 1.6 s to start.

**First guest attempt** (no result): `host-smoke.sh` stopped at `vng: not found`; the test host
keeps virtme-ng in `~/vng-venv`, which the launching script now puts on `PATH`. The lock was
then taken again at the back of the queue.

**Guest runs**, under the shared VM lock from 10:04 to 10:40 Brasília time, one hold, CPUs 0 to
3, kernel 7.3.4, the tree at `ee713b58`: an S0 sanity run of 10 s of the three systems (contract;
no leak, no miss, gate 0, the kernel agreeing with the grants, 84 pages seeded in 80 to 83 s),
then S1 for 60 s in both series. Every run ended with rc=0, no mutation error, no lost probe
event; no `BUG`, `WARNING` or `Oops` in the guests' kernel logs. The table is in
`bench/results/2026-12-31-macmini-aimemory-harness-smoke/README.md`; in short:

- **By ai-memory's grants: no leak and no miss on any of the six runs, and the gate found no
  difference** on any system (through ai-memory's tools, over MCP, in process). Option C's
  lower kernel agreed with the grants before and after the load (0 and 0, four runs).
- **The membership revocation**: 0 ms on `aimemory-own` (all 58 and 59 pairs). On option C,
  measured by the in-process system, every pair had a window, median 53.0 / 53.8 ms, max 60.9 /
  64.3 ms (contract / realistic); the sidecar acted 63 and 69 ms after the call returned. On
  `aimemory-moobfs` only 11 and 28 pairs show a window (max 69.6 / 99.3 ms), because a probe over
  MCP takes about 6 ms and a prober has 58 events to ask after the revocation: its first probe
  came a median 112 / 105 ms after the call, past most windows. Its zeros are not a shorter
  window; and the sidecar's own lag rose to 73 and 113 ms under the MCP load (16 servers and
  their clients on four vCPUs).
- **The framing's cost**: a search's service time p50 5.7 / 6.6 ms over MCP against 0.7 /
  1.2 ms in process; a read's 5.4 / 6.3 against 0.5 / 0.8 ms; p95 about 10 ms against under
  2 ms. Sixteen servers took 17.4 and 17.2 s to be ready; the gate (one server per user, in turn)
  took 36.1 and 34.0 s against 0.1 s. Through ai-memory's own server a search took 23 to 28 ms
  (p50, service).
- By the full policy every system leaks (44 to 161 answers) and the realistic series misses 57:
  the item events ai-memory cannot express (15 of 53, 36 of 60), as in journal 0398.
- Seeding 420 pages took 129 to 276 s; the mutator fell behind by up to 3.4 s
  (`aimemory-own`) and 10.5 s (`aimemory-moobfs-inproc`, contract).

Errors met and fixed before the commit: the MCP servers' standard error was first opened in
the run directory, which sits in the host's home directory that the test users cannot reach
(moved to `--state/mcp-log` and copied back); an offline assertion that the full policy must
find a leak in a 4 s run failed (no request fell in such an interval) and was replaced by the
check that the inexpressible events change the policy's samples; the stdio client left its
standard output open (closed in `close`).

## Maintainer's decisions (2026-12-31)

Taken on this journal's first report; recorded as a dated note in ADR-0064 and in
`config-aimemory.md`.

1. **Option C's revocation window in the campaign is measured by `aimemory-moobfs-inproc`.**
   `aimemory-moobfs` (MCP on stdio) measures latency and the protocol's cost only. No new probe
   code.
2. **The sidecar reads only what changed**, from ai-memory's audit log, keeping the 50 ms
   period; a notification is asked of ai-memory upstream (a draft written outside the
   repository; the maintainer publishes it). The decision of 2026-12-30 (journal 0398), "the
   sidecar reads only the grant listing, without the root bearer, if the API allows it",
   does not conflict: the grant listing is root-only too, so there is no non-root path to
   keep; the audit path became the harness's default and the listing an option
   (`aimemory_run.py`'s default, so that journal 0398's runs keep their meaning). Reversed
   the same day by decision 5 below.
3. **60 s runs** for ai-memory at one mutation a second are accepted.
4. The collector's counting of the MCP servers is the maintainer's, when the three harness
   branches merge; not done here.
5. **Measure before choosing** (taken after the rerun below): `harness.py
   --aim-grant-source` goes back to `listing` by default until the numbers show a gain, and
   `audit` stays an option; the audit source's idle poll asks for the newest row only
   (`limit=1`) and pages back only when that row is new; the campaign runs both sources
   several times, alternated (A/B/A/B), to separate the source's cost from the guest's load.

## Dated section, 2026-12-31: the sidecar reads the audit log

Continued at 11:00 Brasília time after the decisions above.

- `aimemory_sidecar.py` gains two grant sources, chosen by the configuration's
  `grant_source`. `ListingSource` is journal 0398's poll (every grant, each time).
  `AuditSource` polls `GET /admin/audit-log?workspace=memfw&limit=50` and pages back with
  `before_id` until it reaches the last row it applied; when a new row is a project grant
  operation (`grant_access`, `revoke_access`, `set_project_access`) it reads that project's
  grants again (`GET /admin/projects/grants?workspace=&project=`, which also returns the
  workspace's grants); a workspace grant row, or the first poll, reads the whole listing. The
  rows name the project but carry the user's id, not the user name, so the project's grants
  are read again rather than applied from the row. When nothing changed, a poll is one request
  that returns no new row. Its counters (`audit_reads`, `audit_rows`, `project_reads`,
  `listing_reads`) go to the sidecar's summary.
- `aimemory_run.py --grant-source listing|audit` (default `listing`); `harness.py
  --aim-grant-source audit|listing` (default `audit`), recorded in `run.json`
  (`sidecar_grant_source`).
- `test_aimemory.py`: the stand-in serves the audit log (a row per grant change and per page
  write, newest first, `before_id`, `limit`) and the grants of one project; the new test
  `GrantSources` makes six grant changes, each followed by more page writes than one page of
  rows (a page of 3 in the test), and checks after each that the audit source holds what the
  whole listing holds, that it paged, and that an idle poll returns nothing.
- **Negative rounds** (scratch copies, never committed): without the paging, and without
  `revoke_access` among the grant operations, the test fails at the first change
  (`AssertionError: unexpectedly None : ('revoke', 2004, 'team')`); with the code, it passes.
  The first version of the test wrote the pages before each change, and the paging round
  passed (the grant row was always on the first page); the test now writes them after.
- **Against the real server**, on the test host outside a guest (ai-memory v3.8.4 as the
  unprivileged user, S0 seeded): the audit log's rows are as read in the source (`id`, `op`,
  `workspace`, `project`, `page_path`, `author_username`, `detail`; the access change's detail
  is `{"previous":"restricted","mode":"open"}`); after a revocation, a grant and a revocation,
  each followed by four page writes, the audit source equalled the listing (`HOSTCHK OK`). An
  idle poll took 3.0 ms through the audit log against 2.0 ms for the whole listing of seven
  projects; a poll that finds a change, 12.5 to 13.6 ms (with a page of 3; 50 in the sidecar).
  At this scenario's size, reading only what changed is not cheaper per poll; it bounds the
  work by the changes rather than by the number of grants.

- **The rerun** ([`bench/results/2026-12-31-macmini-aimemory-audit-sidecar/`](../../bench/results/2026-12-31-macmini-aimemory-audit-sidecar/README.md)):
  `aimemory-moobfs-inproc`, both series, the same settings as the first smoke with
  `--aim-grant-source audit`, tree `2ffb707d`, under the shared VM lock from 11:31 to 11:42
  Brasília time. No leak, no miss, no gate difference, no disagreement between the kernel and
  the grants, no console BUG/WARNING/Oops. The sidecar's lag after the membership revocation
  was 108 ms (contract) and 84 ms (realistic), against 63 and 69 ms with the listing; the
  revocation window's median 78.2 and 68.7 ms (max 100.8 and 81.2), against 50.7 and 50.6 ms
  (judged medians of the first smoke). The first probe after a revocation also came later
  (median 37.1 and 27.7 ms, against 18.3 and 23.2), so the guest's load explains at least part
  of it; with one revocation per series and one repetition, the source's own cost is not
  separated from it. The audit source **did not shorten the window here**; its benefit is that
  a poll's work follows the changes rather than the number of grants, which at this scenario's
  size (about twenty grants) does not pay.

## Dated section, 2026-12-31: decision 5 implemented

From 11:47 to 11:51 Brasília time (calendar time).

- `harness.py --aim-grant-source` defaults to `listing` again; `audit` stays an option.
- `AuditSource`: a poll asks for the newest audit row only (`limit=1`); when it is not newer
  than the last row applied, the poll ends there (one request, one row). When it is new, the
  source pages back from it with `before_id`, 50 rows a request, to the last row applied. The
  first poll also asks for the newest row only, before the whole listing.
- `GrantSources` records the `limit` and `before_id` of every audit-log request in the
  stand-in, and checks after the first poll and after each of the six changes that an idle
  poll is exactly one request with `limit=1` and no cursor.
- Negative rounds (scratch copies, never committed): an idle poll asking for a full page fails
  the test (`Lists differ: [(3, None)] != [(1, None)]`); without the paging, or without
  `revoke_access` among the grant operations, it fails at the first change (`unexpectedly None
  : ('revoke', 2004, 'team')`); with the code it passes.
- No smoke: at 11:51 the test host's VM lock was held with two more runs of other branches
  queued, and both sources back to back take about 22 minutes of guest time, more than the
  15 minutes allowed for it. The rerun above, at `2ffb707d`, used the earlier idle poll (50
  rows).
- The campaign plan text (`config-aimemory.md`, `bench/compare-mcp/README.md`, the rerun's
  README) says that both sources run several times, alternated, and that `listing` stays the
  default until the numbers show a gain.

## Limitations

- One repetition at S1, two guests, on a test host shared with other agents' work; nothing here
  is ADR-0061 §7's method.
- **The prober's resolution over MCP.** A prober asks its events one after another; with one
  search over MCP at about 6 ms and 58 events opened by one revocation, the first probe of an
  event comes about 100 ms late. Over MCP the harness cannot see option C's revocation window;
  the in-process system can. Shorter windows would need more probers per user, or probes
  grouped by space (one search answers every event of that space), neither done here.
- The collector does not count the MCP servers (children of the agents and probers): their CPU
  and memory are missing from `resources` (the maintainer adds the count when merging the three
  harness branches, decision 4 above).
- The runs last 60 s, not 20 s, so that both series hold a membership revocation at one
  mutation a second.
- The gate starts one MCP server per user in turn (about 4.5 s each): the gate is slow over MCP,
  not wrong.
- Everything journal 0398 lists for ai-memory stays: no permission on one page, the sidecar's
  root bearer (the grant listing is root-only in 3.8.4), the open project's members from the
  sidecar's configuration, the x86_64 binary only.
- `aimemory_run.py`, `aimemory-host.sh` and `aimemory-guest.sh` stay for option A, which is not a
  system of the harness (a transparency check, not a permission measurement).

## Next steps

- The maintainer's merge of the three framework branches of 2026-12-31 (additive conflicts in
  `harness.py`, the smoke scripts, the READMEs, ROADMAP E17 and the CHANGELOG).
- Phase 5's campaign with ADR-0061 §7's method, all frameworks in this harness; for ai-memory,
  option C's window by `aimemory-moobfs-inproc` (the maintainer's decision 1 above).
- The request upstream for a grant notification: the maintainer publishes the draft (outside
  the repository, in English and Portuguese).
- In the campaign: both grant sources run several times, alternated (`listing`, `audit`,
  `listing`, `audit`, ...), before either is chosen (decision 5).
