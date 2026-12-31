# ai-memory in the comparison harness, smoke runs of 2026-12-31 (ADR-0064 §6, journal 0409)

These are **exploratory** smoke runs, one repetition each, with no claimed difference. **None of
it is ADR-0061 §7's method.** The latencies of the three systems are not a comparison of
ai-memory with MoobFS: they go through different paths (ai-memory's HTTP server and its
full-text search; an MCP server over stdio; a library call in process).

The six runs were in two virtme-ng guests (kernel 7.3.4, 4 CPUs, 6 GiB), one per series, on
CPUs 0 to 3 of the test host under its shared VM lock (taken at 10:04 and released at 10:40
Brasília time), on an ext4 disk image: `bench/compare-mcp/host-smoke.sh` with
`CMCP_AIM`, `CMCP_MCP_SITE` and
`CMCP_ARGS="--scale S1 --agents 8 --rate 5 --mut-rate 1 --duration 60 --probe-period-ms 10
--probe-window-s 2 --overlay contract|realistic"`, systems `aimemory-own aimemory-moobfs
aimemory-moobfs-inproc`. The tree was the branch `claudiofp/aimemory-harness` at `ee713b58`
(no `layer/` change from `main` `d3c0826e`).

- ai-memory v3.8.4, the release's prebuilt binary, unchanged (SHA-256 in `ai-memory.sha256`,
  equal to `bench/memory-frameworks/config-aimemory.md`'s), run by the harness as uid 2900 with
  `AI_MEMORY_EMBEDDING_PROVIDER=none` (its log: "vector search disabled"),
  `AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED=true`, `[maintenance] enabled = false`, umask 027;
  `org` an open project, the other spaces restricted with grants per project; one mutation a
  second (the maintainer's decisions of 2026-12-30, journal 0398).
- Option C: the wiki on a MoobFS mount, `domain_depth=2`; the grant sidecar polling
  `GET /admin/projects/grants` every 50 ms; 2 s of settling before the final kernel check.
- `aimemory-moobfs`: every agent and prober process starts its own `python -m moobfs.mcp
  --root WORKSPACE --read-only` as its uid, with `mcp` 2.4.1 and its dependencies from a venv
  made with `pip install --require-hashes --no-deps -r
  bench/memory-frameworks/requirements-mcp.txt`, and talks MCP to it over stdio (16 servers per
  run). `aimemory-moobfs-inproc`: the same reads through `moobfs.mcp.Memory` in the process
  (journal 0398's).
- 60 s per run, not 20 s: at one mutation a second the 20 s plans hold no membership
  revocation (journal 0409); the 60 s plans are journal 0398's.
- Judged by `bench/compare-mcp/judge.py` of `main` at `d3c0826e`, unchanged, by the run's
  oracle (ai-memory's grants, `GrantsPolicy`) and by the scenario's full policy (`harness.py
  judge --policy`). Windows below in milliseconds.

| Series | System | Calls | Probes | Mutations (inexpressible) | Gate | Leaks | Misses | `revoke_member`: pairs, non-zero, max (ms); first probe, median (ms) | Unlinks, non-zero | Grant / fresh: median / max (ms) | Q2 from schedule p50 / p95 (ms); service p50 | Kernel vs grants (before, after) | Full policy: leaks, misses |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| contract | `aimemory-own` | 2359 | 6240 | 53 (15) | 0 | 0 | 0 | 58, 0, 0; 352 | 16, 0 | 1.1 / 115.5; 1.3 / 107.3 | 24.6 / 69.4; 23.3 | — | 44, 0 |
| contract | `aimemory-moobfs` (MCP stdio) | 2359 | 19217 | 53 (15) | 0 | 0 | 0 | 58, **11**, **69.6**; **112** | 16, 0 | 1.6 / 25.9; 0.8 / 16.8 | 5.9 / 10.7; 5.7 | 0, 0 | 57, 0 |
| contract | `aimemory-moobfs-inproc` | 2359 | 29730 | 53 (15) | 0 | 0 | 0 | 58, **58**, **60.9** (median 53.0); 21 | 16, 0 | 1.2 / 10.8; 1.4 / 12.0 | 0.9 / 1.7; 0.7 | 0, 0 | 54, 0 |
| realistic | `aimemory-own` | 2359 | 4661 | 60 (36) | 0 | 0 | 0 | 59, 0, 0; 629 | 15, 0 | 1.0 / 94.3; 1.8 / 122.3 | 29.0 / 78.2; 27.6 | — | 117, 57 |
| realistic | `aimemory-moobfs` (MCP stdio) | 2359 | 16659 | 60 (36) | 0 | 0 | 0 | 59, **28**, **99.3**; **105** | 15, 0 | 0.9 / 15.1; 1.9 / 14.0 | 7.0 / 10.7; 6.6 | 0, 0 | 161, 57 |
| realistic | `aimemory-moobfs-inproc` | 2359 | 27274 | 60 (36) | 0 | 0 | 0 | 59, **59**, **64.3** (median 53.8); 28 | 15, 0 | 2.1 / 10.5; 2.6 / 11.2 | 1.4 / 1.8; 1.2 | 0, 0 | 156, 57 |

By the maintainer's decision of 2026-12-31 (journal 0409), **option C's revocation window is
measured by `aimemory-moobfs-inproc`**; `aimemory-moobfs` measures latency and the cost of the
MCP protocol only.

Losses first:

- **Option C's membership revocation is still the sidecar's poll.** When root revokes a member
  of `team`, ai-memory's own server refuses the member as soon as the admin call returns (0 ms
  on `aimemory-own`, every pair); through MoobFS the files stay readable until the sidecar's next
  poll and its ACL change. Measured with in-process probes, which resolve it, every pair had a
  window: median 53.0 / 53.8 ms, max 60.9 / 64.3 ms (contract / realistic); the sidecar's own
  log puts its action 63 and 69 ms after the call returned (`*-lag.json`). Journal 0398 had
  max 62.1 / 56.3 ms.
- **Over MCP on stdio the probes are too slow to resolve that window, and the load slows the
  sidecar.** A prober asks one search per active event per period; the revocation opens 58 or
  59 events at once, and a search over MCP took about 6 ms, so the first probe of an event came
  a median 112 / 105 ms after the call returned, after most windows had closed: only 11 and 28
  of the pairs show a non-zero window, so **the zeros of `aimemory-moobfs` are not evidence of a
  shorter window**. Its maxima, 69.6 and 99.3 ms, are above the in-process runs', and the
  sidecar's lag rose to 73 and 113 ms: with 16 MCP servers and their clients on four vCPUs the
  sidecar waits for CPU. The in-process system is the one that measures option C's window here.
- **The framing costs about 5 ms a call in this guest**: a search's service time p50 5.7 / 6.6 ms
  over MCP against 0.7 / 1.2 ms in process (Q2), a read's 5.4 / 6.3 against 0.5 / 0.8 ms; p95
  about 10 ms against under 2 ms. Starting 16 MCP servers took 17.4 and 17.2 s before the load
  (the harness waits for every process to say it is ready, so no request paid for it), and the
  gate, which starts one server per user in turn, took 36.1 and 34.0 s against 0.1 s in process.
- **ai-memory cannot express the scenario's item events**, so neither can option C (15 of 53 and
  36 of 60 mutations): judged by the full policy every system leaks (44 to 161 answers) and the
  realistic series misses 57, as in journal 0398. The counts differ between systems because
  the number of requests and probes that fall in each event's interval differs.
- **Writes through ai-memory stay slow**: seeding the 420 pages took 129 to 276 s per run, and
  the mutator fell behind by up to 3.4 s (`aimemory-own`) and 10.5 s (`aimemory-moobfs-inproc`,
  contract) at one mutation a second.
- The collector counts the agent and prober processes, not the MCP servers they start: the
  agents' CPU per answer of `aimemory-moobfs` (0.45 and 0.52 ms) leaves out the servers' work,
  and their memory is not in the PSS peaks.
- Grant and freshness windows have 3 censored events each in the contract runs on MoobFS
  (probes cut by the run's end).

What holds:

- **No leak and no miss by ai-memory's grants on any of the six runs**; the gate (every user's
  (space, kind) searches on the unchanged store) found no difference from the grants on any
  system, through ai-memory's tools, over MCP and in process.
- Option C's lower kernel agreed with the grants before the load and after it in all four runs
  (0 and 0 disagreements); the sidecar mirrored 478 and 458 page writes and 8 ACL changes, with
  no error and no inotify overflow; no lost probe event; no failed process; no `BUG`, `WARNING`
  or `Oops` in the guests' kernel logs.
- No static miss on option C in the realistic series (one server owns every file, journal 0398).
- The unlinks close at 0 everywhere.

Files: `<system>-<series>-judgement.json` (by the grants), `-policy-judgement.json` (by the full
policy), `-run.json` (settings; `children_ready_s`, `mcp_sdk`, `kernel_vs_grants`,
`sidecar`), `-gate.json`, `-lag.json` (option C: the sidecar's time after each mirrored
mutation's return, negative when before), `ai-memory.sha256`. The raw per-call and per-probe
logs, the MCP servers' standard error and an S0 run of 10 s that brought the systems up (no
leak, no miss, no gate difference) stayed on the test host.
