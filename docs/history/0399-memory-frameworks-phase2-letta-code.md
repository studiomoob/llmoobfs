# 0399 — Agent memory frameworks, phase 2: Letta Code's memfs-v2 read from v0.34.130, the adapter extended, a watcher, plain ext4 against MoobFS in one guest

Started: 2026-12-30, 06:57 Brasília time. Ended: 2026-12-30, 07:15 Brasília time; the follow-up on the maintainer's decisions ended at 07:38 (all read
from `TZ=America/Sao_Paulo date`). Recorded: calendar time of one session, about 18 minutes,
of which about 2 minutes were the guest run on the test host. That is calendar time, not effort.
The estimate of phase 2 (ADR-0064 §8) is M (one to three days); this session did the code, the
offline tests and one smoke, not the configuration page or the campaign, so the two are not
comparable yet.

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/memfw-letta`, from `origin/main` `aef9086d`. Every result is exploratory (one
repetition, S1, not ADR-0061 §7's method).

Written by Claude Code, an AI assistant working as a subagent of the maintainer's coordinating
session. No person reviewed the code or this record yet.

## Goal

ADR-0064 phase 2: Letta Code's default memory layout under the ADR's multi-user scenario, on a
plain filesystem and on the MoobFS mount, with the same scenario, policy oracle, probers and judge
as the LangGraph series (journal 0395). Extend the Letta adapter (`bench/agent-trials/
letta_adapter.py`, journal 0344) to the memfs-v2 layout, add a watcher for freshness, and read
Letta's own selection from a pinned release. No change to `layer/`, `include/`, the UAPI or
`python/src`.

## Decisions

- **Pinned release: letta-code v0.34.130** (2026-12-29), commit
  `02d303efe664c57042e80932614488447a5b8761`, npm integrity recorded. The tag points at the
  commit, and the npm package names it as its `gitHead`. Every TypeScript file read has its
  SHA-256 in `letta_select.PIN`, so a later release can be diffed before it is used (ADR-0064
  §7, framework churn). Letta Code was read from a shallow clone of the tag, not installed and
  not run.
- **What "Letta's own selection" is, read from the source.** memfs-v2 is a memory directory
  with a root `MEMORY.md`. The system prompt reads only the root files (core memory) and the
  first-level `<dir>/MEMORY.md` indexes, from the committed git tree. Deeper files are listed as
  `<deferred-memory>` and opened on demand by the Memory tool: 10 entries, newest edit first,
  with their descriptions. Finding a memory by content is left to the model (Grep, Read). The
  deterministic parts are ported to `letta_select.py`; the model's choices are not reproduced.
  The scenario's searches are what such an agent ends up doing (list the directory, read every
  file, keep the matching descriptions), and that is "Letta's way" of ADR-0064 §3.
- **Phase 0's Letta layout was wrong on two points**, found by reading v0.34.130.
  `letta_layout.py` gave `MEMORY.md` files front matter, which memfs-v2's pre-commit check
  refuses. It also took `reference/` for a deferred directory without an index of its own. The
  new series uses `letta_backends.py`, checked against the port of
  `validateMemoryFileFrontmatter`. `letta_layout.py` keeps a dated note and its tests.
- **The scenario's memories as memfs-v2 files.** Each memory is `<space>/notes/<key>.md`.
  memfs-v2 accepts only `name` and `description` as front matter, so the scenario's fields go into
  the description: `<kind>: <topic>; importance <n>; by <writer>`. Searches are its prefixes
  (`fact: ` or `fact: storage;`), which `QUERY2` matches natively. The judge keeps the scenario's
  logical attributes (`v.kind`, `v.topic`), so a stale description on MoobFS counts as a miss or
  a window, and the question asked stays the same. Paths are rewritten once from the plan
  (`md_path`); `scenario.py` is unchanged.
- **Both back ends leave permission to the kernel.** A local Letta agent's memory is its user's
  files, so there is no application filter to compare. The two back ends differ in how a search
  is answered (walk and read, against one `QUERY2`), in freshness (an index kept by a watcher),
  and in what they need to run.
- **Shared spaces are this project's layout, stated as such.** Letta Code's shared memory is a
  repository on Letta Cloud, cloned once per agent next to its memory directory, with permissions
  kept by the cloud. The source says "Detach (leaves the local mount directory in place)", so a
  detach takes nothing from a local clone. That model needs an account and was not run. As
  ADR-0064 §5 requires, it is reported, not replaced by a model invented here: `team`, `ops` and
  `org` are one shared directory each, with the scenario's owners, modes and ACLs, identical on
  both back ends.
- **Mutations write in place**, as Letta's Write and Edit tools do (`writeUtf8Text` is
  `fs.writeFile`). An update keeps the file's inode, mode and ACL, so the replace issue of
  `MoobStore` 0.1.0 (journal 0387) cannot arise here. When an item is shared, the `notes/`
  directory gets the same search entry as the space's directory.
- **The watcher**, `letta_watch.py`, follows the pattern of Watchman and Git's fsmonitor: one
  inotify watch per directory, a scan of each new directory, a full scan on `IN_Q_OVERFLOW`.
  `IN_CLOSE_WRITE` and `IN_MOVED_TO` of a `.md` file call the adapter's new `sync_file()`. It
  does not watch `IN_ATTRIB`, so its own `setxattr` does not wake it. It skips hidden names, as
  Letta does. It runs as root in the smoke; without root, one watcher per writer could update
  only the files that writer may write. That privilege is a cost of the MoobFS back end. It uses
  `ctypes` and the C library, no third-party package, and has a polling mode for the offline
  tests. Before each run, the guest checked that a write through the mount raises
  `IN_CLOSE_WRITE` on the mount's inode. It does: `__fput` calls `fsnotify_close` on the
  user's file.
- **`sync_file()` does not reset the mtime**, unlike the memfs-v1 `sync()` of journal 0344.
  `setxattr` does not change it, and restoring a timestamp read before the update could undo a
  write that happened in between. It also removes managed attributes whose front matter key went
  away. The memfs-v1 path is unchanged.
- **Searches on MoobFS go to the kernel only** (`moobfs.Domain(backend="kernel")`). A refusal is
  reported, never answered by a walk, so that the series measures the kernel. A limited search
  keeps Letta's order (newest first, `Order("t", "time", desc)`); a complete one has no order.
- **Both back ends in one guest.** Phase 1 ran its app stores on the host and MoobFS in a guest.
  Here plain ext4 and MoobFS ran one after the other in the same guest, kernel and Python, through
  the same helper-per-uid plumbing, so their latencies are closer to comparable.
- **Kept out of shared files.** `judge.py`, `scenario.py`, `memfw.py`, `openloop.py` and the
  LangGraph files are unchanged. `letta_run.run` repeats `openloop.run`'s body, which takes its
  plan and back ends from `memfw` and `lg_backends`, and imports its `Prober`, `Agent` and
  `events`. `letta_run.repolicy` repeats `memfw.repolicy` with the Letta paths.

## Maintainer's decisions (2026-12-30)

The maintainer accepted the three recommendations of this phase's report on 2026-12-30:

1. **One watcher per writing user, not a root watcher**, in the configuration. Each runs as its
   user and updates the attributes of the files that user may write (`xattr_permission` in
   `fs/xattr.c`: a `user.*` attribute of a regular file needs write permission). The smoke's
   root watcher stays recorded as what was run, and as a cost the configuration removes.
   Written in `bench/memory-frameworks/config-letta.md`.
2. **The adapter parses front matter as Letta Code does**, YAML block scalars included, reusing
   the port in `letta_select.parse_frontmatter`. Only string values become attributes; `name`
   and `description` are trimmed, as Letta trims a description before showing it. Implemented
   in `bench/agent-trials/letta_adapter.py` (`front_matter`); the memfs-v1 path of journal 0344
   uses the same parser, which gives the same values for its flat files.
3. **The measured campaign measures freshness with a single-attribute probe every 2 ms**, not
   the smoke's 10 ms searches (next steps).

The site pages stay as they are for now: another branch (`claudiofp/comparisons-phases`)
updates `docs/comparisons.md` and the site, so this branch's change there is one sentence.

## Changes

- `bench/agent-trials/letta_adapter.py`: `front_matter` by Letta's parser (decision 2), `detect_format`, `area_v2` (`core`, `index`,
  `deferred`, `skills`), `attrs_for(..., fmt)`, `sync_file()`, and `sync()` taking the memfs-v2
  path when the directory has a root `MEMORY.md`.
- `bench/memory-frameworks/letta_select.py` (new): `PIN`; ports of `parseFrontmatter`,
  `validateMemoryFileFrontmatter` (memfs-v2), `detectMemoryFormat`, `isCoreMemoryPath`,
  `isProjectedMemoryPath`, the files the prompt reads, `renderRootMemoryProjection`'s parts,
  `renderDirectory`'s listing, `latestMemoryMtime`; `search_dir`, the scenario's search done
  Letta's way.
- `bench/memory-frameworks/letta_watch.py` (new): the watcher, its polling mode, and `probe`.
- `bench/memory-frameworks/letta_backends.py`, `letta_helper.py`, `letta_run.py` (new): the
  layout, the event realizations (`letta_calls`), `LettaBackend` (plain or moobfs, a helper per
  uid), `InprocBackend` (offline, with or without a polled index), the driver (`plan --dry-run`,
  `run`, `repolicy`).
- `bench/memory-frameworks/test_letta.py` (new, 23 tests); `config-letta.md` (new, decision 1); `letta_host_smoke.sh`,
  `letta_guest_smoke.sh` (new); `letta_layout.py` (a dated note in its docstring);
  `bench/memory-frameworks/README.md` (rows and a section, added).
- `bench/results/2026-12-30-macmini-memfw-letta-smoke/` (judgements, run settings, README);
  `bench/results/README.md` (a row).
- `docs/references.md` §131 (first numbered 127, renamed because the judge branch takes 127); `CHANGELOG.md`; `ROADMAP.md` E17 (one clause);
  `docs/comparisons.md` (one clause); the history index.

## Evidence

**Offline, on the developer machine** (macOS, Python 3.15.2):
`python3 -s -B -m unittest discover -s bench/memory-frameworks -p 'test_letta.py'`: 22 tests,
OK, 1 skipped (`sync_file` with real user xattrs needs Linux). `test_memfw.py`: 15 tests, OK,
unchanged. **On the test host** (Debian 13, Python 3.13.5, as the unprivileged user, with
`LETTA_XATTR_DIR` on its home directory): `test_letta.py` 22 tests, OK, none skipped.

*After the maintainer's decisions (2026-12-30):* `test_letta.py` has 23 tests, OK on the
developer machine (1 skipped, as above) and on the test host (none skipped, the adapter and the
test copied into `~/letta/src`). The new `test_block_scalars_as_letta` fails against the adapter
of the previous commit (`'>' != 'fact: storage; importance 2'`: the flat parser keeps the block
indicator as the description) and passes with Letta's parser. The smoke was not rerun; it will
be re-judged after the judge branch merges.

The tests compare the port with fixtures built from the TypeScript's rules: front matter with
block scalars, lists, CRLF and BOM; memfs-v2 refusals; the prompt's read set and projection; the
listing's order, limit and directory descriptions; and the search's prefix, order and limit, with
files and directories made unreadable. Every generated memory and index file passes the port of
Letta's memfs-v2 validation. The watcher tests cover event parsing, the handling of hidden, non-.md
and unknown-watch events and of new directories, and polling. Four open-loop runs on the stand-in
(both series, with and without the polled index) were judged by ADR-0061's judge: 0 leaks and 0
misses, and also 0 leaks after `repolicy`.

**On the test host**, in one virtme-ng guest (Linux 7.3.4, 4 vCPUs, 6 GB, a fresh ext4 disk),
under the host's shared VM lock, on CPUs 0 to 3, one repetition each, `letta_run.py run --scale
S1 --duration 20 --agents 8`, both series, both back ends, judged by `judge.py` of `main`
`aef9086d`, then `repolicy`. 819 calls, 36 or 40 mutations, no mutation error, no thread error.
The inotify probe saw `IN_CREATE` and `IN_CLOSE_WRITE` on the mount. dmesg had no BUG, WARNING or
Oops. The table is in the results directory's README. In short:

- **0 leaks in all eight judgements**, by the kernel and by the policy, on both back ends.
- **Misses: MoobFS loses, by the causes of phases 0 and 1.**
  - Contract: 6 on MoobFS (`org/notes/m0006.md`, private to its owner u7, fails the homogeneity
    rule in a public domain) against 0 on plain.
  - Realistic: 1390 on MoobFS (1309 static: group spaces written by several members, ADR-0063)
    against 1 on plain. That one is a refusal common to both: an item shared by ACL cannot be
    found by listing a directory its reader may only search.
  - By the policy, both add the 7 memories u4 loses with its removal from `team`. That is the
    run's one policy disagreement, the same as in phase 1.
- **Revocation windows**: zero in all four runs by `memfw.py revoke-windows`'s rule. The judge's
  own maximum is 1.50 s (plain, contract) and 0.50 s (MoobFS, contract): an item granted back
  while a probe that started before the grant was still running, the judge's rule of journal 0395,
  which another branch (journal 0397) is changing.
- **Freshness**: the watcher took 0.6 to 1.3 ms at the median, 2.5 ms at most, from reading an
  event to the attributes being set. The fresh windows were 5.5 to 7.2 ms at the median on MoobFS
  and 9.0 to 11.7 ms on plain. Both are bounded by the prober's next probe (10 ms period), and a
  plain probe takes about 8 ms, so this smoke does not show MoobFS's expected freshness loss. It
  cannot rule that loss out either. The 12 censored fresh events of the realistic MoobFS run are
  updates in multi-writer spaces, never answered there.
- **Latency from schedule**, Q2 p50 / p95: plain 8.9–9.0 / 15.9–16.3 ms, MoobFS 1.2–1.4 /
  2.9–3.0 ms, at 64 files per space. Same guest and plumbing, one repetition. The probe loads
  differ (13.8 to 17.5 thousand probes on plain, 23 to 27 thousand on MoobFS).
- **Privilege and processes**: plain needs nothing; MoobFS needs the module, a mount, a root
  watcher (or one per writer), and a first scan of 442 files before the clock.

## Limitations

- One repetition, S1, 20 s per run; exploratory.
- **Not run: Letta Code itself.** An agent session needs a model, and no account or API key was
  used. The following were not exercised: the prompt compiler (it reads the committed tree
  through git; the scenario's trees are not git repositories), the Memory tool's git-based edit
  order (mtimes were used, Letta's own fallback outside a repository), and Letta's pre-commit
  validation (its port is tested offline). The selection port is tested against fixtures, not
  against Letta's own output.
- **Not run: Letta's shared memory** (Letta Cloud, an account). Its multi-user permissions are
  the cloud's and undocumented here. The shared directories of the smoke are this project's
  layout.
- Writes go through the scenario's mutator, not Letta's tools, and without git commits; a
  checkout or `git pull` (writes by rename) reaches the watcher as `IN_MOVED_TO`, tested offline
  only.
- The smoke ran with the adapter's flat front matter parser (before decision 2); the scenario's
  files have no block scalars, so their attributes are the same with either parser. The smoke
  also ran one root watcher, not the per-user watchers of the configuration (decision 1).
- `letta_run.run` duplicates `openloop.run`'s body. Both move into `bench/compare-mcp/` together
  (ADR-0064 §6).
- **Left on the test host**, in `~/letta/`: the copied sources, the raw run directories
  (`smoke1/`, with the per-call logs and `watcher.jsonl`), `run.sh` and `run.log`, `xt/` (the
  xattr test's directory). To be deleted when the maintainer agrees.

## Next steps

- Review of the configuration page (`config-letta.md`, ADR-0064 §5) outside the project.
- Per-user watchers in the driver (decision 1): one `letta_watch.py` per writing uid, each
  updating only the files it may write, in place of the smoke's root watcher.
- The campaign's freshness measurement (decision 3): a probe that reads only the changed
  memory's attribute (`getxattr` of `description` through the mount, as the agent's uid) every
  2 ms, and writes by rename as git makes them.
- When the series moves into `bench/compare-mcp/` (after the judge branch, journal 0397): the
  Letta systems (`letta-plain`, `letta-moobfs`) beside LangGraph's, sharing one open-loop body.

## Note (2026-12-30, after pull request 289)

the raw runs, still on the test host, were judged
again with the judge of journal 0397, which leaves out a probe or call that ended after the file's
next change started. All eight judgements: 0 leaks and 0 revocation windows (the judge's maxima of
1.50 s on plain contract and 0.50 s on MoobFS contract above were such probes); probes left out as
straddling: 1, 1, 3 and 0 across the four runs. The other columns are not restated here; the
re-judged files are not published.
Re-judged by a Claude Code subagent of the maintainer's coordinating session (journal 0397's
branch, before its merge); the counts above are from its report.

## Note (2026-12-31, journal 0408)

Under Limitations, "a checkout or `git pull` (writes by rename)" is wrong: git's checkout unlinks
the old file and creates the new one with `O_EXCL` (`entry.c`, `checkout_entry_ca` and
`create_file`; `docs/references.md` §138), so a new file reaches the watcher as `IN_CREATE` and
`IN_CLOSE_WRITE`, which it handles as well; a rename (an atomic writer's) reaches it as
`IN_MOVED_TO`. The maintainer's three decisions above are implemented in ADR-0061's harness
(systems `letta-plain` and `letta-moobfs`, journal 0408): one watcher per writing user, the
adapter's parser checked on the watchers' path, and a freshness probe of one memory's
description every 2 ms with the mutator writing by rename. `letta_run.run`,
`letta_host_smoke.sh` and `letta_guest_smoke.sh`, which made this journal's smoke, were removed
there; the smoke stays as recorded.
