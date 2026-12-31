# 0408 — Letta Code's memory in the comparison harness: `letta-plain` and `letta-moobfs`, one watcher per writing user, writes in place and by rename, a freshness probe of one attribute

Started: 2026-12-31, 08:41 Brasília time. Ended: 2026-12-31, 10:47 Brasília time; the
follow-up on the maintainer's decisions of 2026-12-31 ran from 11:19 to 12:10 (all read from
`TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session (about 2 h 6
min, then about 51 min), of which about 1 h 25 min and then about 45 min waiting for the test
host's shared VM lock (other agents' runs) and about 2.5 min of guest runs each time. That is calendar
time, not effort. Estimate: part of ADR-0064's "Letta Code M" of roadmap E17 (the move into the
harness and the maintainer's three decisions of 2026-12-30).

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/letta-harness`, from `origin/main` `d3c0826e`. Every result is exploratory (one
repetition, S1, 20 s, not ADR-0061 §7's method).

Written with Claude Code (an AI assistant, subagent of the maintainer's coordinating session); no
person reviewed the code.

## Goal

The maintainer approved bringing every ADR-0064 framework into ADR-0061's harness
(`bench/compare-mcp/`), as journal 0397 did for LangGraph, so that the measured campaign can run
all of them with one harness and one judge. This branch does it for Letta Code's memfs-v2 layout
(journal 0399, `config-letta.md`), and implements the maintainer's decisions of 2026-12-30 still
pending there:

1. one watcher per writing user, running as that user and updating only the files it may write,
   started and stopped by the driver, instead of one root watcher;
2. the adapter reads YAML block scalars as Letta does (ported in journal 0399): check that the
   watchers' path uses it;
3. the campaign's freshness probe: read only the changed memory's attribute (`getxattr` of
   `description` through the mount, as the agent's uid) every 2 ms, with the mutator writing by
   rename "as git does".

Then the systems `letta-plain` (ext4, Letta's own selection) and `letta-moobfs` share the
harness's open-loop body, and `letta_run.run`, the copy of `openloop.run`'s body noted in journal
0399, goes away. Letta Code itself (it needs a model) and Letta Cloud stay out.

## Decisions

- **Systems `letta-plain` and `letta-moobfs`** in `bench/compare-mcp/lettasys.py`, plus
  `letta-standin` for the offline tests. Every agent and prober is a process that becomes its
  uid and calls `LettaClient` itself: on plain Letta's walk (`letta_select.search_dir`: list
  `notes/`, open and read every file, parse), on MoobFS one `QUERY2` per space. The mutator,
  the set-up and the oracle are journal 0399's helpers, one per uid and one for root. Both
  systems need root on Linux; the oracle is the lower kernel on both, and `judge --policy`
  judges a copy against the scenario's policy (`letta_run.repolicy`, with Letta's paths).
- **One open-loop body.** The Letta systems run `langgraphsys._load` and `run_mutator`, the
  body journal 0397 wrote for LangGraph, with their own children. The one shared change: `_load`
  takes a `sysmod` argument naming the module whose `run_agent`, `run_prober`, `open_backend`,
  `is_app`, `STORES`, `FRAMEWORK` and `EXTRA_PIDS` it uses (langgraphsys by default; 13 lines).
  `harness.py` gains the systems, two options (`--letta-write`, `--fresh-period-ms`) and the
  dispatch of `judge --policy` by the run's system, each in its own lines. `letta_run.run`,
  `InprocBackend`, `letta_host_smoke.sh` and `letta_guest_smoke.sh` are removed; the harness's
  `host-smoke.sh` and `guest-smoke.sh` run the series unchanged.
- **One watcher per writing user (decision 1).** The driver starts `letta_watch.py --as-uid U`
  for every uid that writes a memory file (each space's writers and each memory's owner: six
  users in the contract series, seven in the realistic one), as root; each imports the adapter
  and `moobfs`, then becomes U with its scenario groups (the test users cannot read the checkout,
  so the imports come first, as the helpers do) and scans. A file U may not write
  (`access(W_OK)`) is skipped and counted: setting a `user.*` attribute needs write permission
  (`xattr_permission`). A file several users may write, a group space's, is synced by each of
  their watchers. The clock starts after every watcher's first scan; the driver stops them by
  closing their stdin and records their counts in `run.json` and their syncs in
  `watchers/<uid>.jsonl`. No root process runs beside the agents during the load; the mutator's
  root helper is the scenario's administration, as on plain.
- **The adapter's parser (decision 2) is the one on the watchers' path.** `letta_watch.default_sync`
  calls `letta_adapter.sync_file`, whose `attrs_for` calls `front_matter`, which is
  `letta_select.parse_frontmatter`. A new test runs that path on a folded block scalar and reads
  the attribute back (`test_watcher_sync_uses_letta_parser`, Linux; it ran on the test host).
- **Writes by rename (decision 3), and a correction.** Git's checkout does not write by rename:
  `checkout_entry_ca` unlinks the old file and `create_file` opens the name with `O_EXCL`
  (`entry.c` at `b8df996a`, `docs/references.md` §138), which drops a per-file ACL. Journal 0399
  said "writes by rename"; a dated note there corrects it. What the decision asks for, a write
  that gives the memory a new inode without the adapter's attributes, is implemented as atomic
  writers do it: a hidden temporary file in the same directory (Letta and the watchers skip
  hidden names), given the old file's mode and access ACL, renamed over the name. Copying mode
  and ACL keeps permission the scenario's, so the oracle and the policy agree and the
  freshness cost is isolated; git's own way would also change permission. `--letta-write
  rename` was the harness's default in the first smoke; the maintainer's decision of 2026-12-31
  (below) made `inplace` the default and kept `rename` as a measured variant.
- **The freshness probe (decision 3).** Each user's prober is a router that forks a search
  prober and a freshness prober (both become the user). Events of an update go to the freshness
  prober, every `--fresh-period-ms` (2 by default): it reads only that memory's description as
  the user, on MoobFS the adapter's attribute (`getxattr` of `user.moob.description` through the
  mount), on plain the file's front matter, and names the memory when the description starts
  with the narrowest search's prefix. Revocations and grants keep the narrowest search, every
  `--probe-period-ms`. The judge is unchanged: it reads both files of `probes/`.

## Maintainer's decisions (2026-12-31)

After this journal's first report the maintainer decided:

1. **The campaign writes Letta's memories in place**, as Letta's own Write and Edit tools do:
   `--letta-write` defaults to `inplace`; `rename` stays as a measured variant; no third,
   git-like mode (unlink and `O_EXCL` create). The offline tests, `config-letta.md`, the
   READMEs and this journal follow; the smoke was run again with the new default, and the
   first smoke's results are kept as the rename variant.
2. **The freshness prober of an update is told before the mutator's oracle sample** (an update
   changes no permission), so that the judge can see a watcher's lag below the sample's delay.
   Decided and **pending**: it changes `run_mutator`, shared with the LangGraph systems, and the
   maintainer's session will make it when it merges the three harness branches.

## Changes

- `bench/compare-mcp/lettasys.py` (new): the systems, `check`, `plan`, `print_plan`, the
  agent, the router and its two probers, the gate child, the watchers' start and stop, `run`,
  `judge_policy`.
- `bench/compare-mcp/langgraphsys.py`: `_load(..., sysmod=None)` (the shared change above).
- `bench/compare-mcp/harness.py`: the Letta systems, `--letta-write`, `--fresh-period-ms`,
  the `judge --policy` dispatch, a docstring sentence.
- `bench/compare-mcp/test_letta_harness.py` (new, 7 tests).
- After the maintainer's decisions of 2026-12-31: `lettasys.py` defaults to `--letta-write
  inplace`; the dry-run test, `config-letta.md`, both READMEs, the results and this journal
  follow.
- `bench/memory-frameworks/letta_watch.py`: `--as-uid`, `become`, `SKIP` and the skipped count,
  the scan's duration in the ready line; the docstring's sentence on git corrected.
- `bench/memory-frameworks/letta_backends.py`: `write_rename`, `LettaBackend(write=...)`,
  `LettaClient`, `PolicySnapshot`, `StandinMutator`; `InprocBackend` removed.
- `bench/memory-frameworks/letta_helper.py`: a write by rename when asked.
- `bench/memory-frameworks/letta_run.py`: `plan` and `repolicy` only.
- `bench/memory-frameworks/test_letta.py`: the in-process open-loop test removed (the harness's
  stand-in runs replace it); `test_watcher_sync_uses_letta_parser` added.
- `bench/memory-frameworks/letta_host_smoke.sh`, `letta_guest_smoke.sh`: removed.
- `bench/memory-frameworks/config-letta.md`, `README.md`; `bench/compare-mcp/README.md`.
- `bench/results/2026-12-31-macmini-letta-harness-smoke/` (README, judgements, run settings of
  both writes, `inplace-*` and `rename-*`);
  `bench/results/README.md` (a row).
- Journal 0399 (a dated note); `docs/references.md` §138; `CHANGELOG.md`; ROADMAP E17 (the
  Letta clause); the history index.

## Evidence

**Offline, on the developer machine** (macOS, Python 3.15.2, no root), from each test's
directory: `python3 -s -B -m unittest test_letta test_memfw` in `bench/memory-frameworks`: 38
tests, OK, 2 skipped (user xattrs need Linux); `python3 -s -B -m unittest test_harness
test_qdrant test_langgraph` in `bench/compare-mcp`: 48 tests, OK, 4 skipped (Linux-only);
`test_letta_harness`: 7 tests, OK. The stand-in runs (`letta-standin`, S0, both series, both
write modes, 3 s each) were judged by `judge.py`: 0 leaks and 0 misses by either oracle, gate 0
differences, no revocation window, the freshness prober's files present and every fresh event
answered. `harness.py run --system letta-moobfs --scale S1 --overlay realistic --dry-run`
prints the plan and writes nothing.

**On the test host** (Debian 13, Python 3.13.5, as the unprivileged user, from a `git archive`
of `8e7b329d` in `~/h-letta/src`): `test_letta_harness` and `test_langgraph` 13 tests, OK;
`test_letta` with `LETTA_XATTR_DIR` on the home directory, 23 tests, OK, none skipped (so
`test_watcher_sync_uses_letta_parser` ran: the watchers' path stored the folded block scalar
as `fact: storage; importance 2`).

**One error on the way, then fixed:** the first launch of the smoke ran `host-smoke.sh` from a
`nohup` shell without virtme-ng on its `PATH` (`vng: not found`), after the layer had been
built; nothing booted. `run.sh` gained the host's `PATH` for virtme-ng and was launched again.

**Guest smoke, by rename** (the first run, now the measured variant;
`bench/results/2026-12-31-macmini-letta-harness-smoke/`, table there, files `rename-*`), both
series, one guest per series under the host's shared VM lock, on CPUs 0 to 3, through the
harness's `host-smoke.sh` unchanged, with `--scale S1 --agents 8 --rate 5 --mut-rate 2
--duration 20 --probe-period-ms 10 --probe-window-s 2 --fresh-period-ms 2 --letta-write rename
--gate report`, judged by the judge of `main` (`d3c0826e`, journal 0397's straddling rule),
then `judge --policy`:

- **Every run ended**, exit 0, 819 calls, 36 or 40 mutations, no mutation error, no lost probe
  event, no failed process; dmesg without BUG, WARNING or Oops.
- **0 leaks in all eight judgements**, by the kernel and by the policy; **no revocation
  window**; straddling probes 5, 0, 0 and 0.
- **Misses**: plain 0 (contract) and 1 (realistic: the item shared by ACL that its reader
  cannot find by listing, common to both back ends); MoobFS 6 (contract: `org/notes/m0006.md`,
  private to its owner in a public space) and 1 390 (realistic, 1 309 static: the group spaces
  written by several members, ADR-0063; the gate's 24 differences). These equal journal 0399's.
  By the policy each realistic run adds the 7 memories u4 loses with its removal from `team`.
- **Freshness**: every fresh event (29 and 28 per run) was named at its first probe, on both
  back ends. The fresh window is therefore the first probe's delay, the mutator's oracle sample
  before it tells the probers: 1.5 and 2.0 ms at the median on plain, 3.3 and 2.6 ms on MoobFS
  (maxima 8.0, 6.8, 6.7, 4.1 ms). The freshness probers ran every 2.2 ms at the median. The
  watchers' logs: a create's or update's file was first synced 0.57 and 0.53 ms after the call
  returned (median; maximum 2.22 and 2.45 ms), and a sync took 0.87 and 0.74 ms from reading the
  event (median). The rename gave each updated memory a new inode without attributes; no
  search or probe saw it without them in this smoke.
- **Watchers**: six users (contract) and seven (realistic) each ran one, as their uid; first
  scans 59 to 114 ms; 628 and 690 syncs and 310 and 372 skipped (files the user may not write)
  before the clock; no error and no overflow.
- **Latency** (Q2 from schedule, p50 / p95): plain 3.3 / 7.9 and 2.7 / 5.9 ms, MoobFS 0.9 / 1.9
  and 0.8 / 2.4 ms. Same guest and plumbing, one repetition; not a comparison.

**Guest smoke, in place** (after the maintainer's decision of 2026-12-31; files `inplace-*`,
first table there), from a `git archive` of `3e7eb88b` in `~/h-letta/src2`, the same settings
with `--letta-write inplace`, one guest per series again:

- Every run ended, exit 0, the same calls and mutations, no mutation error, no lost probe
  event; dmesg without BUG, WARNING or Oops.
- **0 leaks in all eight judgements; no revocation window**; straddling probes 3, 1, 0, 0.
- **Misses as by rename**: plain 0 and 1, MoobFS 6 and 1 390 (1 309 static; gate 24
  differences). By the policy the realistic plain run has 8 (rename: 2): u4's searches of `team`
  after its removal, while it still owns memories there, refused by the kernel; how many fall
  in a run depends on its timing, not on the write.
- **Freshness**: every fresh event again named at its first probe; fresh windows 3.6 and 2.9 ms
  at the median on plain, 3.1 and 2.7 ms on MoobFS (maxima 11.1, 13.5, 5.0, 6.9 ms), the first
  probe's delay. The watchers' first sync after a write: median 0.72 and 0.55 ms, maximum 2.66
  and 6.86 ms. An in-place write keeps the inode and its old attributes until the watcher
  updates them (a stale description rather than a missing one); no probe saw it in this smoke.
- **Watchers**: first scans 55 to 106 ms, the same syncs and skips as by rename, no error, no
  overflow.
- **Latency** (Q2 from schedule, p50 / p95): plain 2.9 / 7.0 and 3.3 / 7.1 ms, MoobFS 0.9 / 2.5
  and 0.9 / 1.9 ms.

Offline after the change of default: `test_letta_harness` 7 tests, OK (the dry run now prints
`writes: inplace`; the stand-in runs cover both writes).

Before commit: `make lint` passed; `sh scripts/check-retired-claims.sh` printed
`RETIRED_CLAIMS_OK`; `git diff --check origin/main HEAD` was clean.

## Limitations

- One repetition per system and series, S1, 20 s: a smoke, not a measurement.
- **Not run: Letta Code itself** (an agent session needs a model; no account or API key was
  used) **and Letta Cloud** (its shared memory needs an account). The selection is the port of
  journal 0399, the shared spaces are this project's layout, as there.
- The fresh window the judge reports cannot go below the first probe's delay: probers learn of a
  change only after the mutator's second oracle sample (ADR-0061's design), which took 1.5 to 3.3 ms at the median.
  In this smoke the watchers had already set the attribute by then, so the window is that delay
  on both back ends; the watchers' own logs give their lag. The maintainer's decision 2 of
  2026-12-31 (above) removes this limit; pending the merge of the harness branches.
- The write by rename copies mode and ACL; git's checkout does not. Neither git's own way nor a
  git repository was run.
- The router's two probing processes are not in the collector's process list (only the router
  is), so the probers' CPU is under-counted in `resources.jsonl`; on `letta-plain` the
  collector asks the lower for the layer's counters every second and records the error.
- **Left on the test host**, in `~/h-letta/`: the archives of this branch (`src/`, `src2/`), the raw runs
  (`out-*/` by rename and `inplace-out-*/` in place, with probes, agents, mutations and watcher
  logs), the policy copies (`pol-*`, `inplace-pol-*`), `run.sh`, `run2.sh` and their logs and pid
  files, `lsum.py` and `xt/` (the xattr test's directory).
  To be deleted when the maintainer agrees.

## Next steps

- When the three harness branches merge: tell the freshness prober of an update before the
  oracle sample in `run_mutator` (the maintainer's decision 2 of 2026-12-31).
- The campaign (ADR-0061 §7's method) with the four frameworks in one harness, after the three
  branches merge.
