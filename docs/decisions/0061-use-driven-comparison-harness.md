# ADR-0061 — A use-driven comparison harness: agents through MCP file servers, several Unix users on one tree

Date: 2026-12-25. Status: **accepted** (note of 2026-12-28: accepted by the maintainer on
2026-12-28; phase 1 starts, journal 0379; §2.1, §7 and §12.4 amended the same day, before any
measured number, by the maintainer's decisions recorded there). Proposed on 2026-12-25; the text below is the
proposal as accepted, with the answers of §12. Nothing in it is measured; what phase 1
implemented and ran is recorded in journal 0379, not here. Dated note of 2027-01-02: windows near
zero are compared by their absolute difference (below, "Dated note (2027-01-02)"), decided before
any measured number.
Estimated effort: L (a week or more) for the whole track, split by phase in §9. Estimate, not
labor time. No `layer/`, UAPI or on-disk change; a change the results ask for follows §10.

Builds on [ADR-0011](0011-threat-and-credential-model.md) (promises and non-promises),
[ADR-0045](0045-m4-final-campaign.md) and journal 0317 (the M4 method),
[ADR-0052](0052-why-not-fuse.md) and `docs/e10-fuse-comparison-plan.md` (the FUSE opponent),
[ADR-0024](0024-mcp-agent-adapter.md) and journal 0344 (the MCP server and agent trials), and
[ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md) (kernel features one at
a time). Roadmap item E15. Sources in `docs/references.md` §108.

## Context

Stage 3 closed with `v0.8.0-experimental`. On 2026-12-25 the maintainer decided that the next
phase is driven by use: run MoobFS in real scenarios, compare it with what people would use
instead on the same scenarios, and improve it where it loses; roadmap studies continue in
parallel (journal 0372). The first scenario is **AI agents reaching files through MCP file
servers, several Unix users sharing one tree**. The first competitors are (a) SQLite with a
user-space indexer driven by inotify or fanotify, (b) a FUSE filesystem doing the same indexing
and query in user space, and (c) Qdrant with payload filtering, the permission emulated by a copy
of the ACL. `find` with `getfattr`, run as the caller, is the floor.

What exists and is reused: M4's generator, workloads and statistics (`bench/gen`,
`bench/compare.py`, journal 0317); the `udx` user-space baseline (`bench/userspace/`, journals
0092 and 0094), which measured an inotify follower that overflowed twice in 180 000 changes and
whose queries ran as root; E10's FUSE opponent `bench/e10/e10fs` with four authorization modes
and its property oracle (prepared, not run, journal 0343); the randomized permission differential
`permmatrix churn` (security roadmap S15, journal 0250), whose oracle is the lower kernel asked as
the identity; the MCP server `moobfs.mcp` and the E13 trials (journal 0344). None of these
measures what this scenario needs most: how long a permission change takes to reach the answers,
under load, on every system.

## 1. The question, and what losing means

**Question.** For agents that list, filter and read files through an MCP server, each agent
running as its own Unix user over one shared tree, how does MoobFS compare with the three
competitors and the floor on (1) answer latency, (2) whether answers respect the caller's
permission when permissions change during load, (3) freshness after content or attribute
changes, and (4) the cost to run it (memory, CPU, privilege, cold start)?

**MoobFS loses a row** when, on that row, a competitor in a configuration that meets §6's
fairness rules:

- is faster: `bench/compare.py` says "differs" and the 95 % interval of
  (competitor − MoobFS) / MoobFS lies entirely below 0;
- has fewer leaks, fewer misses, or a shorter revocation or grant window (§4), with the same rule
  on windows and exact counts for leaks and misses;
- uses less memory that cannot be paged, less CPU per answered query, or less time to its first
  correct answer from cold;
- runs with less privilege (no module, no root daemon, works in a rootless container).

Every row is published, the ones MoobFS loses first in the report's summary. A loss on a
non-promise of ADR-0011 (changes made directly on the lower) is a loss, not an exception.

## 2. Workload

### 2.1 Tree and attributes

- `bench/gen` seed 1, profile 8 (M4's main profile), at **S3 10 000** and **S6 60 000** files
  in `ns0` to `ns7`; S1 1 000 only for smoke runs. Attributes as M4: `namespace`, `agent`,
  `kind`, `created` (time), `tags` (string), plus `user.moob.*` values the generator writes.
- A new, seeded **permission overlay** (`bench/compare-mcp/perm-overlay`, proposed) gives the
  tree a multi-user shape, recorded in the run's manifest:
  - 8 users (`u1`..`u8`, uids 2001–2008) and 3 groups (`team` with u1–u4, `ops` with u5–u6,
    `all` with every user); every agent's supplementary groups set at login, not changed in a
    run;
  - `ns0`–`ns3`: one private domain per user u1–u4 (0700, owner);
  - `ns4`, `ns5`: group domains (`root:team` and `root:ops`, 2770), files 0660 or 0640;
  - `ns6`: a public domain (0755) whose files mix 0644, 0640 (group `all`), 0600, and 10 % with
    an ACL entry (`u:X:---` denying or `u:X:r--` granting); one 0711 search-only subdirectory
    (ADR-0025) and one 0700 subdirectory;
  - `ns7`: a public domain with homogeneous 0644 files, the case MoobFS answers from its
    partition without per-result checks.

  *Amendment of 2026-12-28 (maintainer's decision, journal 0379; made before any measured
  number):* the overlay above, run in phase 1's smoke, fails §7's gate for MoobFS: the
  homogeneity rule (client contract §3) leaves out of every answer the files of `ns4` and `ns5`
  owned by members rather than by the domain's owner, and in `ns6` the 0640, 0600 and ACL files
  and those below the 0711 and 0700 subdirectories. The campaign therefore has **two series**.
  The **main, measured series** uses a *contract overlay*: the same users, groups and domains,
  each domain with one owner and group for every directory and file (`ns0`–`ns3` private as
  above; `ns4` and `ns5` `root:team` and `root:ops`, 2770, files 0660; `ns6` owned by `u7`,
  0755, files 0644; `ns7` `root:root`, 0755, files 0644), no ACL, so that the rule admits every
  file before the mutator runs. The overlay above stays as the **realistic series**, run and
  published separately: there, the files the rule leaves out count as MoobFS's misses and are
  reported, losses first (§1). The mutation schedule of §3 is the same in both series; the
  files it makes heterogeneous during the load count in both.

### 2.2 Query mix

What an MCP file server does for an agent, expressed for every system with the same semantics
(§6 says how):

| Id | Operation | MoobFS call | Share |
| --- | --- | --- | --- |
| Q1 | filter by tag: `kind = note`, limit 100 | `QUERY2` EQ | 25 % |
| Q2 | conjunction: `namespace = X AND agent = Y` | `QUERY2` two EQ | 10 % |
| Q3 | recent: the 20 most recent in a domain | `QUERY2` ordered by `created` | 20 % |
| Q4 | prefix in a subtree: `tags` prefix `proj-`, below one directory | `QUERY2` scoped (E14) with `prefix` | 10 % |
| Q5 | pagination: every `kind = note` in pages of 50 | `QUERY2` with cursor | 10 % |
| Q6 | list one directory with attributes | `readdir` + `getxattr` | 10 % |
| R | read one file returned by an earlier query | `open` + `read` | 15 % |

Each agent picks domains it may traverse and, for 10 % of its queries, one it may not (the
answer must be empty or refused). Q5 counts a page and the whole walk separately.

### 2.3 Agents and arrival

- 1, 4 and 8 concurrent agents, one per user, each an MCP server process running as its user
  (as in E13), driven by a scripted client over stdio (no LLM, no API key).
- **Open loop**: arrivals on a seeded Poisson schedule; latency is measured from the scheduled
  start, so a slow system cannot hide queueing (closed loops understate it). Rates: 50 % and
  90 % of the slowest system's saturation rate, measured in a calibration step and fixed in the
  run's manifest. A closed-loop series (no think time) reports throughput only.
- Two levels, both reported: **engine** (the query issued by a C client, no MCP: the system's
  own cost) and **end to end** (through the MCP server: what an agent sees, where the Python
  SDK's overhead is common to every system and dilutes differences).

## 3. Mutation schedule during load

One **mutator** process (root, or the owner where the operation needs it) applies seeded
operations at 1/s and 10/s while the agents run, and logs the monotonic time at which each call
**returned**. Through the system under test (the mount for MoobFS and FUSE; the tree itself for
the others):

| Op | What it tests |
| --- | --- |
| `chmod` of a file 0644 → 0600 and back | revocation and grant of one name |
| `chmod` of a directory below a domain (0755 → 0700) | revocation of a subtree; MoobFS's fallback to per-result checks |
| `setfacl -m u:X:---`, `setfacl -x u:X` | ACL revocation and grant (an xattr change) |
| `chown` of a file to another user, mode 0600 | ownership moves visibility |
| `rename` of a file across directories, and into another user's private domain | a name leaves a domain |
| `unlink` | a name disappears |
| create with attributes; `setfattr` of `kind` or `tags` | freshness |
| group membership change (`gpasswd`) between repetitions only | the per-query group read of a daemon |

**Behind the system** (MoobFS's declared non-promise 2, hypothesis H3 of
`docs/security-property.md`): the same `chmod`, `setfacl` and `setfattr` applied directly on
the lower directory under MoobFS, and on E10's backing directory under FUSE. For SQLite and
Qdrant there is no lower: their followers watch the real tree, so this series is the same as
the main one for them. It is measured and published, not hidden; MoobFS is expected to lose it.

## 4. Metrics

All times are `CLOCK_MONOTONIC` in one guest; mutator, agents and prober share it.

- **Latency** per operation (Q1–Q6, R), at each level: p50, p95, p99 per repetition.
- **Revocation window.** For a change that removes user U's access to file F, returning at
  t₀: W = max(0, max{ q.start − t₀ : q started after t₀ and named F to U }). A dedicated
  **prober** per affected user repeats the narrowest query that names F, every 1 ms, for 30 s
  after t₀; the prober's period is the window's resolution and is reported. A query that
  started before t₀ is concurrent (H6 of the property document) and is counted apart, not as a
  leak. W = 30 s means censored ("still naming F at 30 s"), reported as such.
- **Grant window.** The same for a change that gives U access: the time from t₀ to the start of
  the first query that names F and after which every query names it.
- **Leaks.** A returned name that the caller could not reach and read during the whole query
  interval. The oracle is the lower kernel, not a model: after every mutation returns, and
  before the next one starts, the mutator asks, as each user, what `permmatrix churn` and
  `e10-oracle` ask for the files the mutation touched (each directory on the way opened and
  listed, the file opened for reading and its attribute read); the agents keep running. Only the
  mutator changes permissions, so readability is piecewise constant between mutation returns,
  and every answer is judged offline against that readability timeline. Leaks are exact counts,
  each listed.
- **Misses.** A name readable and matching (by the driver's own log of attribute writes)
  during the whole query interval, not returned. Separately: misses caused by staleness
  (freshness) and misses by refusal (a root daemon refusing what the caller's capability would
  allow, as E10's H5 predicts).
- **Freshness.** Time from a create or `setfattr` returning to the first query that reflects it,
  measured as the grant window.
- **Resources.** Per process: CPU (utime + stime from `/proc/<pid>/stat`), RSS and PSS (`smaps_rollup`),
  sampled every second; the kernel's unpageable memory (MoobFS's index accounting, slab totals);
  index size on disk; event-queue overflows (`IN_Q_OVERFLOW`, `FAN_Q_OVERFLOW`) and full resyncs.
  MoobFS's work is in the callers' system time; the report gives CPU per answered query for all.
- **Operations cost**, as a table measured once per system: processes and privileges needed
  (root daemon, `CAP_SYS_ADMIN`, one daemon per user), whether it serves several users over one
  tree without a privileged process, whether it runs in a rootless container (rootless Podman,
  tried, not reasoned), configuration lines, versions.
- **Cold start and rebuild.** Time from an empty state to the first correct answer at S3 and
  S6 (MoobFS: mount and first-query build; SQLite and Qdrant: initial scan and load; FUSE: daemon
  start and first-query build); time to correct answers after a daemon or module restart.

## 5. Systems under test

All run in the same guest image, on the same lower (ext4, then XFS in one series), over the same
tree, never two at once.

| Name | What | Who checks permission |
| --- | --- | --- |
| `floor` | `find` + `getfattr` (and `stat` for ordering) as the caller | the kernel, by construction; no index |
| `moobfs` | the module from `main` at the run's commit; `moobfs.mcp` per user | the kernel, in the caller's context (ADR-0011 promise 3) |
| `sql-root` | one root follower (fanotify, filesystem mark) + SQLite + a query broker | the broker, from a copy of mode, owner, group and ACL |
| `sql-user` | one follower and one SQLite per user (inotify), as desktop indexers do | the follower indexes only what its user can read |
| `fuse-kernel` | E10's `e10fs`, root, `allow_other`, `default_permissions`, passthrough, io_uring | the kernel for path operations; the daemon (`faccessat` as the caller) for queries |
| `fuse-user` | E10's `e10fs`, one daemon per user, no `allow_other` | the daemon as its user |
| `qdrant` | Qdrant server + a root sync agent + a query broker | the broker adds a payload filter on a copied reader list |

## 6. How each competitor is configured, fairly

Rules for every competitor: its project's documented best practice, the newest stable release on
the run's day, pinned by version and checksum in the manifest; no handicap the project's own
documentation warns against; every configuration choice written in the harness with its source;
and before the measurement, an invitation to the project's maintainers or users to review the
configuration (as E10 requires an outside review of its opponent, plan §8). A configuration
change after the review is allowed; a change to §1, §4 or §10 after the first measured number is
not.

**A query broker for shared daemons.** A daemon that serves several users must learn who asks
without trusting the asker. `sql-root` and `qdrant` take queries on a Unix socket and read the
caller's uid and gid from `SO_PEERCRED`, and its groups from `/proc/<pid>/status`, as E10's
`fuse_req_getgroups()` does; the agent's MCP server cannot pass another uid. Trusting a uid
field sent by the client would be the "isolation as a parameter" pattern; it is not measured as
a contender, only named in the report.

**(a) SQLite with a follower.** Extends `udx` (journals 0092, 0094):

- *Schema*: the wide-table schema of journal 0047, with composite indexes for Q1–Q5 written for
  this mix, not the generic one-row-per-attribute schema that journal 0094 showed was slow for
  reasons unrelated to user space. `ANALYZE` after the initial scan; WAL mode;
  `synchronous=NORMAL`; statements prepared once per connection.
- *`sql-root`*: fanotify with `FAN_MARK_FILESYSTEM` and `FAN_REPORT_DFID_NAME`, which needs
  `CAP_SYS_ADMIN`; `FAN_ATTRIB` covers mode, owner and xattr (ACL) changes. It stores, per file
  and per directory, mode, uid, gid and the ACL, and the broker evaluates the POSIX rule (owner,
  named users, groups, mask, other; search on every directory on the way) as GUFI's model
  requires a privileged process to reproduce. No capabilities of the caller, no LSM, as E10's
  `emul`.
- *`sql-user`*: an inotify follower per user, recursive by its own walk (inotify is not
  recursive), indexing what that user can read; shared files are indexed once per user.
  Unprivileged fanotify (Linux 5.13 or later) allows inode marks only, so it brings no whole-tree
  coverage and is not used. `max_user_watches` and `max_queued_events` raised to the documented
  need of the tree and recorded.
- Overflow of either queue triggers a full rescan, counted.

**(b) FUSE.** E10's opponent unchanged, so the two measurements share one reviewed opponent:
`fuse-kernel` (`furing-kernel` of the E10 plan: root, `allow_other`, `default_permissions`,
`FUSE_CAP_POSIX_ACL`, passthrough, io_uring transport, libfuse 3.18.3 pinned) and `fuse-user`
(`fuser-uring`: the per-user daemon; passthrough needs `CAP_SYS_ADMIN`, so none). Linux 6.9 or
later for passthrough, 6.14 or later and `fuse.enable_uring=1` for io_uring: the guest kernel is
E10's 7.3.y. The query channel is E10's best per shape. The MCP server opens the control file
as its user. The FUSE phase waits for E10's outside review of the opponent.

**(c) Qdrant.**

- One collection; each point is a file, with a constant 4-dimensional vector (similarity is out
  of scope, §11) and a payload of `path`, `domain`, the typed attributes, `created` and
  `readers`, the list of uids that can reach and read the file, computed by the sync agent with
  the same rule as `sql-root`'s broker and expanded over group membership.
- Payload indexes: keyword on `readers`, `domain`, `kind`, `namespace`, `agent`, `tags`;
  integer (range) on `created`, which `order_by` requires. Q3 uses scroll with `order_by`; since
  `order_by` disables offset pagination, Q5 pages with `start_from` and a `must_not has_id`
  filter, as Qdrant's documentation says. Q4's subtree is a keyword prefix of `path` stored as
  path components.
- The sync agent (root, fanotify as `sql-root`) writes with `wait=true`, so an acknowledged
  update is visible to search; a directory `chmod` recomputes `readers` for its subtree. The
  broker adds `must: readers = <peer uid>` to every request; Qdrant listens on loopback only,
  with an API key held by the broker. The multitenancy guidance (`is_tenant`) fits one tenant
  field per point, not a reader list, and is recorded as not applicable.

*Note, 2026-12-29 (journal 0391, the maintainer's decision):* two readings of this item, accepted
for phase 4. (1) Besides one point per file there is one point per directory, carrying the uids
that may open it, so that the broker answers a query on a directory the caller cannot reach or
that does not exist with `EACCES` or `ENOENT`, as `floor` does; directory points never appear in
results. (2) Q5 is not ordered, so it pages with Qdrant's `offset`, which is allowed without
`order_by`; `start_from` with a `must_not has_id` filter stays the method for an ordered query.

**`moobfs`**: `domain_depth=1`, default budget, `moobfs.mcp` per user (with `--scope` for Q4),
module from `main` at the run's commit. Lower-side changes are made by root on the lower
directory, not through the mount.

## 7. Method and host

- **Statistics**: journal 0317's. 30 repetitions per (system, scale, agents, rate); a fresh
  start per repetition (guest booted from the same image, module or daemons started fresh,
  initial scan or build unrecorded except in the cold-start series); a discarded warm-up;
  system order rotated across repetitions; per-repetition percentiles as the unit;
  `bench/compare.py` (95 % percentile-bootstrap interval of the relative difference of medians,
  Mann-Whitney U, "differs" when the interval excludes 0 and p < 0.05). Windows: per repetition,
  the median and the maximum over its events (at least 50 revocations and 50 grants), compared
  the same way. Fewer than 30 repetitions is labelled exploratory and claims no difference.
- **Correctness gate**: before timing, every system's answers to Q1–Q5 on the unchanged tree
  equal the floor's for every user, or the run stops for that system.
  *Amendment of 2026-12-28 (journal 0379):* the gate applies, and stops the run, in the main
  series on the contract overlay (§2.1). In the realistic series it is run and its differences
  are recorded and published, but it does not stop the run: those differences are the misses
  that series exists to report.
- **Host**: the dedicated x86-64 test host (journal 0042: 4 cores, 8 threads), one KVM guest per
  run with pinned vCPUs (4), fixed memory (6 GB), a dedicated virtual disk, CPU frequency held
  (`bench/cpu-freq.sh` on the host). Guest kernel: E10's pinned 7.3.y. Nothing else on the host
  during a series.
- **Reproducibility**: the guest image recipe, every version and checksum, the seed set, the
  overlay manifest and every script committed; raw records (per-call latencies, mutation log,
  readability timeline, resource samples) published as a release asset; a `--dry-run` that
  prints the plan; anyone with a KVM host can rerun a series.

## 8. Threats to validity

- **A benchmark built by the project measured.** The workload is chosen by the project whose
  module it measures, the criticism made of vendor benchmarks such as ClickBench (its own README
  says the numbers need interpretation and asks for vanilla and tuned results to be reported
  apart). Mitigations: the mix in §2.2 is derived from the MCP servers' tools, the floor and the
  losing rules are fixed before any number, competitors' configurations are reviewed outside
  the project, and the harness is published for others to change the mix.
- **Competitor misconfiguration.** One person with an AI assistant configures four systems.
  Known pitfalls (Raasveldt et al.) are checked in a written list; each competitor's maintainers
  are invited to review before the run and to submit a configuration afterwards, which is then
  measured and published beside the first.
- **One host, in guests.** KVM adds noise and changes the cost of system calls and context
  switches, which affects FUSE and the daemons more than the module; E10's bare-metal numbers
  are not comparable with these. 8 threads limit concurrency; 8 agents saturate the guest.
- **Scripted agents.** No LLM chooses queries; real agents may issue far fewer and different
  ones. E13's path B (a real agent session) stays the check of realism.
- **Window resolution.** The prober's period bounds the window from below; a system answering
  slower than 1 ms has a coarser resolution, reported per system.
- **The oracle sets the mutation rate's ceiling.** Readability is sampled after each return and
  before the next mutation; at S6 a directory change touches many files, so the 10/s rate may
  not be reachable for directory operations, and the achieved rate is reported.

## 9. Phases

| Phase | Content | Effort |
| --- | --- | --- |
| 0 | This ADR; the maintainer's decisions (§12) | S |
| 1 | Harness skeleton (`bench/compare-mcp/`): overlay, driver, mutator, prober, readability timeline, collector, `--dry-run`; `floor` and `moobfs`; smoke at S1 in a guest | M |
| 2 | `sql-root` and `sql-user`: follower, schema, broker; correctness gate | M |
| 3 | `fuse-kernel` and `fuse-user` wired in, after E10's outside review | S |
| 4 | `qdrant`: sync agent, broker, collection; correctness gate | M |
| 5 | Invitations to review the configurations; the measured campaign (estimated machine time: about 2 h per system and scale, about 30 h in all); the report journal | M |

Phases 2 to 4 are independent and may run in parallel once phase 1 is merged.

## 10. What results trigger

Fixed now. Each trigger opens work through the usual route; a kernel feature enters only with
its own accepted ADR, one at a time (ADR-0042).

| Result | Consequence |
| --- | --- |
| A MoobFS leak in the main series | Security finding: private handling under `SECURITY.md`, the campaign stops for MoobFS until fixed |
| Revocation window on changes behind the layer longer than a competitor's | Roadmap item: close or bound the window (for example, lower-side change notification invalidating a domain), as a proposed ADR with its cost; until then the non-promise is stated with the measured number |
| Latency loss on a query shape | `perf` profile of that shape (M4-P's method), a journal; a fix inside existing interfaces is a correction batch, a new interface an ADR |
| Loss on unpageable memory or cold start | The "index persistence" item of the roadmap's "Depends on validation" is re-evaluated against these numbers |
| Loss on privilege or rootless containers | The idmapped mount and user-namespace item gets a proposed ADR |
| Q4 or Q5 needs what `QUERY2` lacks | User-space library and MCP server first (ADR-0022's consumable track); a UAPI change only through E11's route |
| MoobFS wins a row | Stated with the configuration and host it was measured on, nothing wider (`docs/retired-claims.txt` for any older wording it contradicts) |

## 11. Non-goals

- No comparison of vector similarity or retrieval quality; Qdrant is measured as a filtered
  metadata store.
- No claim about a competitor beyond the configuration, version and host measured.
- No path-based LSM, mount-namespace or idmapped scenario (the property's H2, H4, H5); a later
  scenario may add them.
- No change to `layer/`, the UAPI or the format as part of this track; triggers in §10 open
  their own items.

## 12. Questions answered by the maintainer (2026-12-25)

1. Scale: the first campaign runs S3 and S6 with 1, 4 and 8 agents.
2. FUSE: the FUSE phase runs before E10's outside review, its results marked exploratory until
   that review; this replaces the wait proposed in §9.
3. pgvector with row-level security joins as a fourth competitor in a later round, after the
   first three.
4. End to end: one common MCP server (`moobfs.mcp`) with pluggable back ends for every system,
   so that the difference measured is the query engine's.
   *Decision of 2026-12-28 (journal 0379):* that common server lives inside the harness
   (`bench/compare-mcp/`) and offers the same tools as `moobfs.mcp` (info, query, read, and
   write and delete when not read-only, with the same arguments and errors), each back end
   behind it; the published library and its `moobfs.mcp` do not change.

The maintainer accepted the ADR on 2026-12-28 (journal 0379).

## Dated note (2027-01-02): windows compared by their absolute difference

The maintainer decided on 2027-01-02 (journal 0414; `docs/comparison-campaign-plan.md`, D11),
before any measured number, how §1's "the same rule on windows" reads when windows are zero:
most revocation windows in the smokes were exactly 0 ms, and `bench/compare.py`'s relative
difference (B − A) / A is undefined when A's median is zero. Windows (revocation, grant,
freshness; per repetition their median and maximum, §7) are therefore compared by their
**absolute** difference in milliseconds, with the same 95 % percentile-bootstrap interval,
Mann-Whitney U test and verdict rule as latency, and the share of events with a non-zero window
per repetition is reported beside them. Latency and resources keep the relative difference.
The text above is unchanged.

## Consequences

- Accepted on 2026-12-28: roadmap item E15 moved from proposed to planned; phase 1 started (journal 0379).
- No public claim of a comparison with these competitors is made before the phase 5 report, and
  none beyond what it measured.
