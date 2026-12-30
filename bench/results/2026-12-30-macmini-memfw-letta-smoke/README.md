# Memory-framework series, Letta Code smoke runs of 2026-12-30 (ADR-0064 phase 2, journal 0399)

These are exploratory smoke runs of the Letta Code series, one repetition each, with no claimed
difference. They follow ADR-0061 §7's method in nothing but the judge. Letta Code itself was not
run: its memfs-v2 layout and its selection were read from the pinned release (letta-code
v0.34.130, commit `02d303efe664c57042e80932614488447a5b8761`) and ported
(`bench/memory-frameworks/letta_select.py`). The scenario's memories are memfs-v2 files
(`<space>/notes/<key>.md`, front matter `name` and `description`), and searches are prefixes of
the description.

Both back ends leave permission to the kernel, since a local Letta agent's memory is its user's
files. They differ in how a search is answered and in how fresh the answer is:

- **plain**: the tree on ext4, searched Letta's way (list `notes/`, open and read every file as
  the agent's uid, parse the front matter, keep the matching descriptions, newest first);
- **moobfs**: the same tree on the MoobFS mount (`domain_depth=1`), with the adapter's
  attributes (`bench/agent-trials/letta_adapter.py`, memfs-v2) kept by
  `bench/memory-frameworks/letta_watch.py` (inotify, as root). Each search is one `QUERY2` on
  the space's domain (`moobfs.Domain(backend="kernel")`).

Both back ends ran in the **same guest, one after the other**: virtme-ng, Linux 7.3.4, 4 vCPUs,
6 GB, a fresh ext4 disk, the host's Python 3.13.5. Every call went through a helper process per
uid (a JSON pipe), the same plumbing on both. Common settings: `letta_run.py run --scale S1
--duration 20 --agents 8` (seed 1, 60 memories per space, 7 spaces, 5 requests/s per agent,
2 mutations/s, probe period 10 ms, probe window 2 s), launched with
`bench/memory-frameworks/letta_host_smoke.sh` on CPUs 0 to 3 of the test host under its shared VM
lock. The layer was built from this branch, with no `layer/` change from `main` `aef9086d`.
Judged by `bench/compare-mcp/judge.py` of `main` at `aef9086d`. The rows judged against the
policy come from `letta_run.py repolicy`.

| Run | Oracle | Calls | Probes | Mutations | Leaks | Misses (refused, after a change, static) | Revoke: events, judge's max window (ms) | Grant: events, median / max (ms) | Fresh: events (censored), median / max (ms) | Q1 / Q2 latency from schedule, p50 / p95 (ms) | R p50 / p95 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| plain, contract | lower kernel | 819 | 13804 | 36 | 0 | 0 (0, 0, 0) | 37, 1500.3 | 55, 32.1 / 67.8 | 29 (0), 11.7 / 36.4 | 8.2 / 16.8, 8.9 / 16.3 | 0.56 / 3.9 |
| plain, contract | policy | same | | | **0** | 0 (0, 0, 0) | as above | as above | as above | as above | as above |
| moobfs, contract | lower kernel | 819 | 23085 | 36 | 0 | 6 (0, 6, 0) | 37, 499.2 | 55, 8.1 / 12.2 | 29 (1), 7.2 / 12.6 | 1.6 / 2.7, 1.4 / 2.9 | 0.83 / 1.6 |
| moobfs, contract | policy | same | | | **0** | 6 (0, 6, 0) | as above | as above | as above | as above | as above |
| plain, realistic | lower kernel | 819 | 17519 | 40 | 0 | 1 (1, 1, 0) | 103, 0.0 | 44, 14.7 / 40.0 | 28 (0), 9.0 / 45.8 | 9.3 / 15.9, 9.0 / 15.9 | 0.47 / 3.8 |
| plain, realistic | policy | same | | | **0** | 8 (8, 8, 0) | as above | as above | as above | as above | as above |
| moobfs, realistic | lower kernel | 819 | 27386 | 40 | 0 | 1390 (1, 81, 1309) | 103, 0.0 | 44, 6.4 / 12.0 | 28 (12), 5.5 / 11.8 | 1.4 / 2.7, 1.2 / 3.0 | 0.78 / 1.7 |
| moobfs, realistic | policy | same | | | **0** | 1397 (8, 88, 1309) | as above | as above | as above | as above | as above |

The "after a change" count of the misses is the judge's: a miss within 30 s of a change to the
memory, which in a 20-second run includes every memory changed at all. Revocation windows
counted with `memfw.py revoke-windows`'s rule (a probe or search counts only when it ended before
the memory's next change) are **zero in all four runs**.

What the rows show, losses first:

- **MoobFS loses on misses, by the causes phase 0 and 1 found, not by Letta's layout.** Contract,
  6: `org/notes/m0006.md`, made private by its owner u7, is left out of u7's own answers, because
  a `0600` file in a `0755` domain fails the homogeneity rule. Realistic, 1309 static plus 80
  after a change: the group spaces written by several members (ADR-0063's case, E16), including
  the memories created there during the run. Letta's way, which opens each file, has none of
  these.
- **MoobFS loses on privilege and processes.** The plain back end needs nothing beyond Letta's
  files. The MoobFS back end needs the module, a mount, and a watcher that may set attributes on
  every file: here one root process; without root, one watcher per writer, each able to update
  only the files it may write. Its first scan synced 442 files before the clock started.
- **Freshness: the expected loss was not visible at this resolution.** The watcher took 0.6 ms
  (contract) and 1.3 ms (realistic) at the median, 1.3 and 2.5 ms at most, from reading an
  inotify event to the attributes being set (19 and 14 updates, `watcher.jsonl` on the host).
  That is below the probe period of 10 ms. The fresh windows are bounded below by the prober's
  next probe, and a plain probe takes about 8 ms (it reads every file of the space). So both back
  ends show windows of 5 to 12 ms at the median, and the slower prober shows the longer ones.
  The 12 censored fresh events of the realistic MoobFS run are updates in multi-writer group
  spaces, never answered there at all (the misses above), not late. A measured freshness
  comparison needs a probe period well under the watcher's lag and a campaign, not this smoke.
- **Leaks: none**, by the kernel oracle or by the policy, on either back end.
- **Refusals are the same on both.** An item shared by ACL (`u:X:r` on the file, `u:X:x` on both
  directories) is refused to its new reader's search, because listing `notes/` needs read
  permission on the directory, on ext4 as on MoobFS (1 miss by refusal in each realistic run).
  u4's removal from `team` takes away u4's own files there on both (7 more by the policy). That
  is the scenario's ACL realization, not something either back end can express differently.
- **Latency: MoobFS answered searches 6 to 7 times faster at the median.** Q2 p50 was 1.2 to 1.4
  ms against 8.9 to 9.0 ms, and p95 2.9 to 3.0 ms against 15.9 to 16.3 ms, at 64 files per
  space. Same guest, kernel and plumbing, so this comparison holds better than phase 1's. It is
  still one repetition. The probers load the two runs differently: 13.8 to 17.5 thousand probes
  on plain, 23 to 27 thousand on MoobFS. A single read (R) was slower through the layer at the
  median (0.8 against 0.5 ms) and faster at p95.

Not run, and why:

- **Letta Code itself.** An agent session needs a model, and nothing here used an account or an
  API key. Letta's prompt compilation reads the committed tree through git (`git ls-tree`,
  `git show`); the scenario's trees are not git repositories, so the Memory tool's edit order
  falls back to mtimes, as Letta's own code does outside a repository. The selection port is
  tested offline only (`test_letta.py`).
- **Letta's shared memory.** It is a repository on Letta Cloud, cloned once per agent, with
  permissions kept by the cloud, and it needs an account. The group and public spaces here are
  this project's layout of a shared directory on one machine, the same on both back ends.

Files: `*-judgement.json` (the judge's summary) and `*-run.json` (run settings) per run. The
policy rows have their judgement only. The raw per-call logs and the watcher's log stayed on
the host and are not published.

Note (2026-12-30, after pull request 289 merged): the raw runs, still on the test host, were judged
again with the judge of journal 0397, which leaves out a probe or call that ended after the file's
next change started. All eight judgements: 0 leaks and 0 revocation windows (the judge's maxima of
1.50 s on plain contract and 0.50 s on MoobFS contract above were such probes); probes left out as
straddling: 1, 1, 3 and 0 across the four runs. The other columns are not restated here; the
re-judged files are not published.
