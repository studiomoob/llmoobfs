# Comparisons with alternatives

What MoobFS has been measured against, what it has not been compared with yet, and the harness
that will add comparisons from now on. Every number on this page is copied from the journal it
links; nothing here is newer than its source, and nothing is claimed beyond the host, data and
configuration it was measured on. The site has the same page in English and Portuguese
([comparisons](https://studiomoob.github.io/llmoobfs/comparisons.html)). Last checked against the
records: 2026-12-30 (journal [0396](history/0396-comparisons-harness-phases.md); the area was
opened in journal [0373](history/0373-comparisons-area.md)).

## How to read these numbers

- **One host for the query and cost comparisons**: the dedicated x86-64 test machine of
  [journal 0042](history/0042-bench-host-macmini.md) (a Mac mini, Intel Core i7-2635QM,
  8 hardware threads), Debian 13 on bare metal, kernel 6.12.111, CPU frequency held by
  `bench/cpu-freq.sh`. A second physical machine has not rerun these series.
- **Synthetic data**: `bench/gen`, seed 1, profiles 6, 8 and 16, 1 000 to 60 000 files in eight
  domains. No real agent's memory was measured.
- **Method** (M4, [journal 0317](history/0317-m4-final-report.md)): a fresh module load per
  repetition, a discarded warm-up, conditions alternated between repetitions, 30 repetitions,
  per-repetition medians, 95 % bootstrap intervals and Mann-Whitney U (`bench/compare.py`).
  "Differs" means the interval excludes zero and p < 0.05. Series with fewer repetitions are
  labelled exploratory and claim no difference.
- **Guests are not the host.** The agent-tool trials ran in a nested KVM guest on a slow s390x
  instance shared with another test; the ordering check on other kernels ran in KVM guests on the
  test machine. Their absolute times are not comparable with the host's; only the comparison
  inside one run carries over.
- **The competitors were configured by the project**, with the settings each journal states, by
  one maintainer with AI assistants; nobody from those projects reviewed them. Someone who tunes
  SQLite for a living may do better.

## What has been measured

### `QUERY2` against SQLite and a user-space index (M4, journal 0317)

The current comparison. [Journal 0317](history/0317-m4-final-report.md) (accepted on 2026-12-02)
ran the five query shapes of the benchmark plan on `main` at `6c8f24f`, on ext4, btrfs and XFS,
at profiles 6, 8 and 16, against SQLite in three settings (default cache, 256 MiB cache, mmap)
and against `udx`, the user-space per-domain index described below. Harness and full tables:
[journal 0316](history/0316-m4-harness.md).

`QUERY2` was faster in all 180 comparisons. At profile 8 it took 0.27 to 0.58 of the time of the
best SQLite setting. Profile 8, ext4, domain of 7 459 files, median:

| Shape | `QUERY2` | SQLite, 256 MiB cache | `udx` |
| --- | --- | --- | --- |
| `namespace AND agent`, 253 results | 156 µs | 271 µs | 9 417 µs |
| `agent` in the domain, 253 results | 96 µs | 248 µs | 345 µs |
| `kind = note`, 3 030 results | 1 040 µs | 3 283 µs | 3 197 µs |
| 20 most recent notes | 29 µs | 59 µs | 5 842 µs |
| 20 most recent of an agent | 142 µs | 383 µs | 647 µs |

- Every system returned the same counts, and the layer and `udx` the same paths; for the ordered
  shapes the order itself was not compared.
- **Index size**: the whole index of 60 000 files (437 882 entries) used 37.4 MB of kernel memory,
  about 620 bytes per file, 28 % of the default 128 MiB budget. It cannot be paged out. The
  SQLite databases' size was not recorded in this campaign.
- **Where the layer loses.** In a domain in fallback (a directory whose permissions differ from
  its domain's, checked per result until the next mount), the three unordered shapes are slower
  than SQLite: 506 against 271 µs, 371 against 248 µs, 5.2 against 3.3 ms. After the correction of
  [journal 0319](history/0319-fallback-chunk.md), the two ordered shapes in fallback took 59 and
  173 µs, level with SQLite on the first (59 µs) and faster on the second (383 µs).
- **Other kernels** (exploratory, 7 repetitions, KVM guests on the same host, Debian 7.3.4 and
  Ubuntu 7.0): the order held; the layer was faster in 79 of 80 comparisons, with one "no
  difference", and took 0.31 to 0.56 of the time of the best other system.
- **What it does not show**: SQL's other strengths (joins, arbitrary expressions, transactions
  over data and metadata); the cost of keeping a side database in step with the files, which
  this series does not count; reading the results' attributes, which took 34 to 68 times as long
  as the query until projection (`QUERY3`, [journal 0318](history/0318-projection.md)); any
  host but one; CPU per query.

### The alternative without a kernel module: `udx` (journals 0092, 0094)

[Journal 0092](history/0092-userspace-index-baseline.md) built the obvious alternative to the
layer: typed attributes as ordinary extended attributes on a plain filesystem, a SQLite index per
domain directory kept by an inotify follower (`bench/userspace/`). It gave the oracle's answers.
[Journal 0094](history/0094-userspace-baseline-measured.md) measured it once against the layer on
the test machine (60 000 files, profile 8, ext4; pilot grade: one run, three repetitions of 50
calls):

- **Queries**: the layer was 2 to 150 times faster, and most of that is the baseline's generic
  one-row-per-attribute schema, not user space. A schema written for these queries
  ([journal 0047](history/0047-sqlite-baseline-macmini.md)) came close to the layer.
- **Writes**: a tie for the writer (13.2 against 13.4 ms for a durable create; 10.5 against
  16.2 µs for one attribute set). The follower paid later: 54.9 s of CPU for about 180 000
  changes, two event-queue overflows, each forcing a full pass, and an index reported as not live
  right after the load.
- **Resources**: the follower held 19 to 22 MB of pageable memory and a 69 MB database on disk;
  the layer, 36.4 MB of kernel memory that cannot be paged.
- **Limits**: the baseline's queries ran as root on a database readable only by its owner; the
  layer's ran as an ordinary user. Freshness was observed, not measured.

The maintainer's decision after it ([journal 0095](history/0095-direction-after-the-baseline.md)):
the index stays in the kernel module, its costs are attacked there, and `udx` stays as a
measuring stick. In M4 (above), `udx` is the third column.

### Agent tools through MCP servers (journal 0344)

[Journal 0344](history/0344-agent-tool-trials.md), results in
[agent-trials-results.md](agent-trials-results.md): two agents under two uids sharing one tree
through MCP servers, scripted clients (the official MCP Python SDK, no LLM), on an IBM LinuxONE
s390x instance with 2 vCPUs shared with another test, nested KVM, 20 repetitions at 100 files
and 5 at 1,000 (so the p95 at 1,000 files is the maximum of five).

- **Isolation**: no leak and no miss from the indexed query for either uid; the reference MCP
  filesystem server (`@modelcontextprotocol/server-filesystem` 2.4.3) also had no leak, because
  each server runs as its agent's uid.
- **Query "recent decisions"**, p50 / p95: through `moobfs.mcp` on the layer 138 / 187 ms at
  100 files and 194 / 215 ms at 1,000; the same server scanning a plain copy 865 / 883 ms and
  6.4 / 6.7 s; the reference server, which cannot query attributes and reads every file,
  4.4 / 5.4 s and 33.0 / 35.6 s.
- **Reading or writing one file**: the three servers were the same within noise; the cost is the
  round trip and the server process.
- **Path-escape attacks**: stopped by the MCP servers' own checks and by ordinary Linux
  permissions, not by the module; the reference server before its 2025 fixes let 5 of 9 through.
- **What it does not show**: a real agent host (path B of E13 is open); a fast machine; more than
  two users.

### A real client over the layer and over plain files (G6, journal 0314)

The LangGraph `BaseStore` reference client ran its protocol over the layer within every bound set
before the runs ([journal 0314](history/0314-g6-launcher-and-gate-gaps.md)); the same client over
plain files was as fast or faster, and no speed advantage is claimed.

### Against the bare lower filesystem (the layer's cost)

Not a competitor but the baseline every user starts from: on the test machine, the layer adds
about 3 µs to a read and 3 to 21 µs to an attribute change; a durable create does not move. The
table, the bytes written to the device and the contention between long queries and writers are in
the README's [What was measured](../README.md#what-was-measured), from journals
[0317](history/0317-m4-final-report.md) and [0321](history/0321-index-lock-under-mixed-load.md).

### Earlier comparisons, kept as history

Not rerun on the current module; each was superseded by the series above.

- [Journal 0029](history/0029-query-scale-series.md) (pilot, cloud VM): the first interface, v1
  `QUERY` on the mount root, was 18 times slower than SQLite at 60 000 memories in one campaign.
- [Journal 0047](history/0047-sqlite-baseline-macmini.md): `QUERY2` against SQLite with composite
  indexes on the test machine; faster on filtered shapes, slower on the "20 most recent" shapes,
  whose cause was found and fixed in [journal 0048](history/0048-recent-optimization.md).
- [Journal 0088](history/0088-m4-report.md) (the M4 pilot, one seed, few repetitions): with the
  ai-memory client, answers equal to the client's SQLite from 150 to 60 000 memories.

## What has not been compared yet

Stated so that no comparison is read into silence.

- **FUSE.** [ADR-0052](decisions/0052-why-not-fuse.md) gives the reasons for a kernel module
  rather than FUSE and says what would make it wrong. Roadmap item E10 turns that into a
  measurement: the plan, its hypotheses and decision rules are fixed in
  [e10-fuse-comparison-plan.md](e10-fuse-comparison-plan.md) ([journal 0343](history/0343-e10-fuse-comparison-plan.md)).
  The harness passed a functional smoke run; **no number has been measured**. E10's opponent is
  also wired into the use-driven harness (phase 3, below) and ran there in an exploratory smoke,
  before E10's outside review of its configuration.
- **Vector stores and databases with row-level permissions**: Qdrant is wired into the harness
  (phase 4, below) and ran in an exploratory smoke only; no number has been measured. pgvector
  with row-level security: not built, a later round of the harness.
- **Desktop and file indexers** (Tracker, Baloo, Recoll, GUFI, `plocate`): not measured. Recoll
  can read MoobFS's typed attributes ([journal 0296](history/0296-recoll-decodes-typed-attributes.md)),
  which is an integration, not a comparison.
- **Memory frameworks** (LangGraph's store, Letta, ai-memory, mem0): they decide what
  to remember; MoobFS stores files and answers attribute predicates. They are clients, not
  competitors ([when-not-to-use.md](when-not-to-use.md)). What is planned is to run each
  framework twice, on its default store (isolation as an application filter) and on MoobFS
  (permission from the kernel), in one multi-user scenario: the same framework with permission
  as an application parameter or from the filesystem, not MoobFS against the framework
  ([ADR-0064](decisions/0064-memory-frameworks-on-two-back-ends.md), accepted on 2026-12-29,
  roadmap E17).
  Nothing is measured yet; phase 0's smoke runs, phase 1's open-loop smoke of LangGraph's
  stores and phase 2's smoke of Letta Code's files on ext4 and on MoobFS are exploratory
  ([journal 0386](history/0386-memory-frameworks-two-back-ends.md),
  [journal 0395](history/0395-memory-frameworks-phase1-langgraph.md),
  [journal 0399](history/0399-memory-frameworks-phase2-letta-code.md)). In phase 1's smoke (S1,
  one repetition per store, [bench/results/2026-12-29-macmini-memfw-langgraph-smoke/](../bench/results/2026-12-29-macmini-memfw-langgraph-smoke/README.md))
  no store leaked; `MoobStore` on MoobFS missed what the homogeneity rule leaves out: 6 answers
  after a change in the contract series and 1 309 static misses in the realistic one, the group
  spaces written by several members ([ADR-0063](decisions/0063-heterogeneous-files-in-query-answers.md)'s
  case). The application stores missed nothing. In phase 3's smoke of ai-memory (S1, one
  repetition, [bench/results/2026-12-30-macmini-memfw-aimemory-smoke/](../bench/results/2026-12-30-macmini-memfw-aimemory-smoke/README.md),
  [journal 0398](history/0398-memory-frameworks-phase3-aimemory.md)), its own server writing
  onto MoobFS through a grant sidecar, nothing leaked by ai-memory's grants and nothing was
  missed; removing a member took up to 62 ms to reach MoobFS's answers (the sidecar's 50 ms
  poll), against 0 on ai-memory's own store. ai-memory has no permission on one page, so the
  scenario's item rules are lost on both back ends.
  Phase 4's smoke of mem0 (S1, one repetition, [journal 0401](history/0401-memory-frameworks-phase4-mem0-graphiti.md),
  [bench/results/2026-12-30-macmini-memfw-mem0-smoke/](../bench/results/2026-12-30-macmini-memfw-mem0-smoke/README.md)),
  exploratory: no leak on either back end. The MoobFS hybrid keeps each memory's text and
  metadata in its file and only vectors and ids in mem0's Qdrant; its default read path, mem0
  first and then each candidate's file read as the caller, missed none of what the homogeneity
  rule leaves out, at the cost of reading the files; the alternative that asks QUERY2 first
  missed what `MoobStore` misses. Graphiti was dropped on 2026-12-30: its `add_triplet` asked an
  LLM for 59 of 60 writes of one space ([bench/results/2026-12-30-macmini-memfw-graphiti-smoke/](../bench/results/2026-12-30-macmini-memfw-graphiti-smoke/README.md)).
- **Permission changes under load.** No series has measured how long a `chmod` or an ACL change
  takes to reach the answers, on MoobFS or on any alternative. The harness's smokes record
  revocation and grant windows (below), exploratory only, with a resolution of several
  milliseconds.

## The use-driven comparison harness (being built; nothing measured)

*The plan below is ADR-0061's; the state of the harness and its exploratory smokes follow it.
[ADR-0061](decisions/0061-use-driven-comparison-harness.md) was accepted by the maintainer on
2026-12-28; roadmap item E15 is planned ([ROADMAP.md](../ROADMAP.md)). Phases 1 to 4 of the
harness are on `main`; the campaign (phase 5) has not run, so no comparison number comes from it.*

On 2026-12-25, after stage 3 closed with `v0.8.0-experimental`, the maintainer decided that the
next phase is driven by use: run MoobFS in a real scenario, compare it with what people would use
instead, and improve it where it loses. The plan:

- **The question.** For AI agents that list, filter and read files through an MCP server, each
  agent running as its own Unix user over one shared tree, how does MoobFS compare on answer
  latency, on whether answers respect the caller's permission while permissions change, on
  freshness, and on the cost to run it?
- **The first round**: SQLite with a user-space indexer (inotify or fanotify); FUSE, E10's
  opponent, marked exploratory until E10's outside review; Qdrant with payload filtering and a
  copied reader list standing for the permission; and `find` with `getfattr`, run as the caller,
  as the floor. pgvector with row-level security comes in a later round.
- **Scale**: S3 (10 000 files) and S6 (60 000 files), 1, 4 and 8 agents; one common MCP server
  with pluggable back ends, so that the difference measured is the engine's.
- **Metrics**: latency per operation; the revocation and grant windows (how long after a change
  returns a query still names, or does not yet name, the file); leaks and misses, judged against
  the kernel asked as each user; freshness; CPU, memory that cannot be paged, cold start; and the
  privilege each system needs (a module, a root daemon, a rootless container or not).
- **Publication**: every row is published, including the ones MoobFS loses, and those come first
  in the report's summary. A loss on something MoobFS declares it does not promise (changes made
  directly on the lower filesystem) is counted as a loss. Competitors' maintainers are invited to
  review their configuration before the run.
- **Two series** (decided on 2026-12-28, before any number): the measured one on a tree laid out
  as the client contract asks (one owner per domain), and a realistic one with mixed owners,
  modes and ACLs, where the files MoobFS's homogeneity rule leaves out of its answers count as
  MoobFS's misses; both are published.

### Where the harness stands (2026-12-30)

`bench/compare-mcp/` on `main` has seven systems behind one query interface, judged by one judge
(leaks, misses, revocation, grant and freshness windows, latency, resources):

| Phase | Systems | Journal, pull request | Smoke results |
| --- | --- | --- | --- |
| 1: skeleton | `floor` (a walk with `getxattr` as the caller), `moobfs` | [0379](history/0379-compare-harness-phase-1.md), 274 | [compare-mcp-smoke](../bench/results/2026-12-28-macmini-compare-mcp-smoke/README.md) |
| 2: SQL | `sql-root` (a root follower and a query broker), `sql-user` (one follower and index per user) | [0388](history/0388-compare-harness-phase2-sql.md), 278 | [compare-mcp-sql-smoke](../bench/results/2026-12-28-macmini-compare-mcp-sql-smoke/README.md) |
| 3: FUSE | `fuse-kernel`, `fuse-user` (E10's opponent `e10fs`, libfuse 3.18.3) | [0389](history/0389-compare-harness-phase3-fuse.md), 279 | [compare-mcp-fuse-smoke](../bench/results/2026-12-28-macmini-compare-mcp-fuse-smoke/README.md) |
| 4: Qdrant | `qdrant` (Qdrant 1.21.0, a root sync agent, a reader list per point, a broker that adds the caller's uid) | [0391](history/0391-compare-harness-phase-4-qdrant.md), 287 | [compare-qdrant-smoke](../bench/results/2026-12-29-macmini-compare-qdrant-smoke/README.md) |

The memory-framework series of [ADR-0064](decisions/0064-memory-frameworks-on-two-back-ends.md)
run in the same harness and under the same judge, as systems of their own: LangGraph's stores
since pull request 289 (2026-12-30, [journal 0397](history/0397-judge-straddling-probes-and-langgraph-in-the-harness.md)),
and Letta Code's memory files, ai-memory and mem0 since 2026-12-31
([journals 0408](history/0408-letta-in-the-comparison-harness.md),
[0409](history/0409-aimemory-in-the-harness.md), [0407](history/0407-mem0-in-the-comparison-harness.md)
and [0412](history/0412-harness-integration-and-shared-changes.md), which merged the three and
gave them one load body and one readiness barrier). Their smokes are exploratory
([bench/results/2026-12-31-macmini-harness-integration-smoke/](../bench/results/2026-12-31-macmini-harness-integration-smoke/README.md)):
no leak in the kernel's judgement; MoobFS's misses after a change as in phase 1.

Not built yet: the common MCP server (every phase runs at the engine level, the agents calling
the back ends in-process), the C engine client, the calibration of the load, the cold-start,
XFS and "behind the system" series, and pgvector. The FUSE systems stay exploratory until E10's
outside review of the opponent's configuration (ADR-0061 §12.2).

### What the exploratory smokes show

**These are smokes of the harness, not comparisons.** Every run is S1 (1 000 files, seed 1),
one repetition per system and series, in a virtme-ng guest (Linux 7.3.4, 4 vCPUs shared by the
agents, the probers and the daemons) on the test machine, CPU frequency not held. The latencies
they recorded are in the journals and are not repeated here: one repetition in separate guest
boots compares nothing. What carries over is categorical: whether a system's answers equal the
floor's (the gate), and whether it leaked or missed.

The last run of all seven systems, after phase 4 was rebased on phases 2 and 3 ([journal
0391](history/0391-compare-harness-phase-4-qdrant.md), dated note of 2026-12-29), 4 agents,
1 831 calls and 20 mutations per system:

| Series | Gate differences from the floor (308 queries × 8 users) | Leaks | Misses: after a change; static |
| --- | --- | --- | --- |
| contract (one owner per domain, as the client contract asks) | 0 for every system | 0 for every system | `moobfs` 39; 0. `fuse-user` 13; 0. All others 0 |
| realistic (mixed owners, modes and ACLs) | **`moobfs` 320**; 0 for the six others | 0 for every system | `moobfs` 116; **16 651**. `fuse-user` 6; 0. All others 0 |

Where MoobFS loses, first:

- **The realistic series.** MoobFS fails the correctness gate there, and it is the only system
  that does. Its homogeneity rule leaves out of answers the files whose owner, group, mode or
  ACL differ from their domain's (client contract §3): in this series, every file of a group
  domain written by several members, and the mixed-mode and ACL files of the public domain.
  Every other system checks each file on its own and answers them. That is a limit of the
  design, not of the harness; [ADR-0063](decisions/0063-heterogeneous-files-in-query-answers.md)
  (accepted on 2026-12-29, issue [#272](https://github.com/studiomoob/llmoobfs/issues/272))
  addresses it. On 2026-12-30 its first feature was in pull request 286, not merged; until a
  feature of it is on `main` and the series is rerun, these files count as MoobFS's misses.
- **Misses after a change, in both series.** A `chown`, or a `chmod` to 0600, during the load
  makes a file heterogeneous; MoobFS then leaves it out of its owner's answers. The SQL
  systems, `fuse-kernel` and `qdrant` had none.
- `fuse-user` (one daemon per user) missed files the mutator created or renamed after the
  daemons built their index, and 25 of 34 and 17 of 58 grants and every freshness event stayed
  censored at the end of the probe window (phase 3's smoke): a per-user daemon's index does not see changes made outside
  it, as E10's hypothesis H5 predicts.

Windows, from each phase's own smoke: MoobFS, `floor`, `sql-user` and the FUSE systems had no
non-zero revocation window; `sql-root` had one per series (5.4 and 6.3 ms) and `qdrant` 8 and 6
(4.8 to 61.5 ms), the follower or sync agent not yet having applied the change. A window
shorter than the delay to the first probe (2.6 to 26 ms in these runs) is not seen.

Next, by ADR-0061 §9: the open items above, then S3 and S6 in both series, then the campaign of
phase 5 with ADR-0061 §7's method. Nothing above is a measured comparison.

## Evidence

- Text results: [bench/results/](../bench/results/README.md); M4 in
  [bench/results/2026-12-01-macmini-m4/](../bench/results/2026-12-01-macmini-m4/README.md).
- Raw archives: the `bench-evidence` release, listed in
  [bench/evidence-release.md](../bench/evidence-release.md).
- Agent trials: [bench/agent-trials/](../bench/agent-trials/README.md).
- Qualitative comparison and when not to use MoobFS: [when-not-to-use.md](when-not-to-use.md).
