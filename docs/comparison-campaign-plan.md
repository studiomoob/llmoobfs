# The measured comparison campaign: a plan (ADR-0061 phase 5, ADR-0064 phase 5)

Date: 2027-01-02. Status: **accepted** by the maintainer on 2027-01-02, with the answers to §12
recorded in "Decisions of the maintainer (2027-01-02)" at the end; **nothing in it has been
executed.** Proposed the same day; the text above that section is the proposal as accepted.
Written in journal [0414](history/0414-comparison-campaign-plan.md). Roadmap items E15
(phase 5 of [ADR-0061](decisions/0061-use-driven-comparison-harness.md) §9) and E17 (phase 5 of
[ADR-0064](decisions/0064-memory-frameworks-on-two-back-ends.md) §8). Sources in
`docs/references.md` §143. Estimated effort: **L** for the whole campaign (preparation M,
machine time of about 146 host hours in the recommended design, 183 with every E15 agent count
at full strength, report M; §10). This is an estimate, not labor time.

This plan does not change the two ADRs (apart from the reading of windows near zero, D11, recorded
as a dated note on ADR-0061). Where they fix something (the question, what losing
means, the statistics of ADR-0061 §7, the triggers of ADR-0061 §10 and ADR-0064 §9), the plan
repeats it and cites it. Where they leave a choice open (which cells are measured at full
strength, durations, the number of repetitions of a variant, the order of work), the plan
proposes one and lists it among the open decisions (§12). Every number below is copied from the
record it cites. No number here is a result: the smokes it quotes are exploratory (one
repetition, S1) and serve only to size the runs.

## 1. What the campaign answers

- **E15** (ADR-0061 §1): for agents that list, filter and read files through an MCP server, one
  Unix user each over one tree, how MoobFS compares with `floor`, SQLite with a follower, E10's
  FUSE opponent and Qdrant on latency, on leaks and misses while permissions change, on
  revocation, grant and freshness windows, and on cost (memory, CPU, privilege, cold start).
- **E17** (ADR-0064 §1): for each memory framework, the same framework with permission passed as
  an application parameter (its default store) against permission taken from the filesystem
  (MoobFS), on leaks, misses, windows, freshness, latency and cost, and what each back end
  cannot express. The frameworks are clients, not competitors (`docs/comparisons.md`).

The losing rules are ADR-0061 §1's, applied per framework by ADR-0064 §1, fixed before any
number. Two losses were stated in advance by ADR-0064 §1 (membership revocation, and an item
restriction lost when `MoobStore.put` replaces a file); the campaign counts both whatever they
turn out to be (for the second, ADR-0064 §2's update of 2026-12-28 says the library keeps a
narrower mode on replace since 0.1.1, journal 0387; the campaign checks whether it still
appears).

## 2. What is ready and what is missing (2027-01-02)

Ready on `main` (pull request 296, journal 0412): the harness's seven file-system systems and
the twelve framework systems under one judge, one readiness barrier and one collector; every
result so far is exploratory (`bench/compare-mcp/README.md`). Missing before a measured run:

| # | Prerequisite | For | Source of the gap | Effort |
| --- | --- | --- | --- | --- |
| P1 | A **campaign driver**: one fresh guest per repetition (ADR-0061 §7), the layer and tools built once per campaign (today `host-smoke.sh` builds them and runs several systems in one guest), system order rotated across repetitions, `bench/cpu-freq.sh fix` around each block and `restore` after, under the host's VM lock, the raw run directories kept for the evidence release | both | `host-smoke.sh` (one guest, one build per call) | S–M |
| P2 | A **campaign aggregator**: per repetition, the windows' median and maximum, CPU per answered query, PSS and unpageable-memory peaks, censored and straddling counts, then the same bootstrap and U test as `bench/compare.py`; `judge.export_records` exports only the agents' latencies | both | `bench/compare-mcp/judge.py`, `bench/compare.py` | S |
| P3 | PostgreSQL **inside the guest** for `langgraph-postgres`, so that it runs under the same conditions as `langgraph-moobfs` (ADR-0061 §5: "the same guest image") | E17 | journal 0397 ran it on the host, in a container | S |
| P4 | Journal 0412's pending runs: `aimemory-moobfs` with its MCP servers counted by the collector, ai-memory's counters read at the wiki (`9f4c86c6`), `langgraph-sqlite` in a guest | E17 | journal 0412, "Limitations" | S (host) |
| P5 | A **pilot**: one repetition per cell of §3, to time each run and to check that each holds the events ADR-0061 §7 asks for (at least 50 revocations and 50 grants); the mutation plan is simulated before the run (`workload.py`, `--dry-run`), so the counts can be read before any guest boots | both | §4 below | S |
| P6 | Every configuration page re-read and its pins checked against the newest stable release on the run's day (ADR-0061 §6, ADR-0064 §5 and §7); a changed version means a new smoke before the campaign | E17 | `bench/memory-frameworks/config-*.md` (pins of 2026-12-29 and 2026-12-30) | S |
| P7 | Invitations to review the configuration pages, outside the repository (ADR-0061 §6, ADR-0064 §8 phase 5), published by the maintainer | both | not sent | S (drafting) |
| P8 | E15 only: the common MCP server of ADR-0061 §12.4, the C engine client (§2.3), the calibration step (§2.3), the cold-start, XFS and "behind the system" series (§3, §4) | E15 | `docs/comparisons.md`, "Not built yet" | M–L |
| P9 | E15's FUSE rows: E10's outside review of the opponent; until then they stay exploratory (ADR-0061 §12.2) | E15 | ADR-0061 §12.2 | outside |

The framework series need P1 to P7; E15 needs P8 as well. **Proposed order** (open decision
D1): the framework campaign first, because it needs no new system, then E15 once P8 is built.
ROADMAP gives E15 the higher priority (P1 against E17's P2), which is why the order is the
maintainer's to set.

## 3. Systems and series

### 3.1 Memory frameworks (E17)

Every framework runs the contract series (measured) and the realistic series (published apart,
ADR-0064 §2, ADR-0061 §2.1 as amended). The pair that answers each framework's question is
marked; the other systems are measured beside it.

| Framework | Default (app) back end | MoobFS back end | Pair for the claims | Variants, each a series of its own |
| --- | --- | --- | --- | --- |
| LangGraph store (`config-langgraph.md`) | `langgraph-postgres` (the documented production store); `langgraph-sqlite` as the embedded store | `langgraph-moobfs` (`MoobStore`, one process per agent) | postgres against moobfs | sqlite against moobfs, labelled "embedded store" |
| Letta Code (`config-letta.md`) | `letta-plain` (Letta's walk on ext4) | `letta-moobfs` (one `QUERY2`, one watcher per writing user) | plain against moobfs, writes **in place** (the maintainer's decision of 2026-12-31, journal 0408) | writes **by rename** (`--letta-write rename`), both systems, the measured variant |
| ai-memory (`config-aimemory.md`) | `aimemory-own` (its server, grants checked by it) | option C: `aimemory-moobfs-inproc` for the **revocation window**; `aimemory-moobfs` (MCP on stdio, pinned SDK) for **latency and the protocol's cost** (the maintainer's decision of 2026-12-31, journal 0409) | own against moobfs-inproc (windows); own against moobfs (latency end to end); moobfs against moobfs-inproc (cost of the framing) | the grant sidecar's source, **`listing` and `audit` alternated** A/B/A/B on `aimemory-moobfs-inproc`, `listing` the default until the numbers show a gain for `audit` (journal 0409) |
| mem0 (`config-mem0.md`) | `mem0-app` | `mem0-moobfs-post` (the hybrid's default read path, journal 0401) | app against post | `mem0-moobfs-pre` (QUERY2 first) as the alternative; the **ranking series** below |

**mem0's ranking series** (the maintainer's decision of 2026-12-31, journal 0412): the same 8
agents at about **0.5 requests a second** each (`--rate 0.5`), in a **12 GB guest**
(`CMCP_MEM=12G`), with `--mem0-rank` (fastembed `BAAI/bge-small-en-v1.5`, mem0's BM25 encoder,
spaCy, read offline from the pinned cache), **compared with `MockEmbeddings` at the same rate**,
not with the 5-a-second series. Proposed: both arms in the 12 GB guest, so that only the
embedder differs, and both `mem0-app` and `mem0-moobfs-post`, so that the ranking series still
answers the framework's question (D6). Why the lower rate: at 5 requests a second each search's
service time was 886 ms at the median against 22.4 ms with `MockEmbeddings`, and the 20 s load
took 56.6 s to drain (`bench/results/2026-12-31-macmini-mem0-rank-exploratory/`). Risk for the
pilot: that run's probers also ran the ranked search (106 probes in 20 s, against 6 757 with
`MockEmbeddings`), so the probers, not the agents, may keep the guest busy; if they do, the
ranking series claims leaks, misses and latency, and its windows are read as "no leak seen" with
the probe rate stated (D7).

Graphiti is not run (dropped on 2026-12-30, ADR-0064's dated note; journal 0401). Option A of
ai-memory is a transparency check run once (ADR-0064's decision of 2026-12-29), not a series.
`langgraph-inmemory` is not in the harness (one process only, `bench/compare-mcp/README.md`).

### 3.2 File-system systems (E15)

ADR-0061 §5's seven: `floor`, `moobfs`, `sql-root`, `sql-user`, `fuse-kernel`, `fuse-user`,
`qdrant`, each against `moobfs`; the contract overlay measured, the realistic overlay run and
published apart (ADR-0061 §2.1 as amended, §7). Series of ADR-0061 that exist only once P8 is
built: the end-to-end level through the common MCP server, the engine level through the C
client, cold start and rebuild, XFS as the lower, and "behind the system" (changes made on the
lower, where MoobFS is expected to lose, ADR-0061 §3). pgvector with row-level security is a
later round (ADR-0061 §12.3) and is not in this plan.

## 4. Scales, agents, rates, durations, probes

"Decided" cites the record; "proposed" is this plan's, and each is in §12.

| Item | Frameworks (E17) | File-system systems (E15) |
| --- | --- | --- |
| Scale | **S1** (60 memories per space, 420 in all) claim-grade; **S2** (600 per space) exploratory, LangGraph and Letta only unless a seeded snapshot is accepted (D4); S0 smoke only. Proposed; ADR-0064 §2 defines S0–S2 and fixes none for the campaign. | **S3** (10 000 files) and **S6** (60 000), decided (ADR-0061 §12.1); S1 smoke only. |
| Agents | **8**, one per user u1–u8 (every smoke of journals 0397 to 0412). Proposed. | 1, 4 and 8, decided (ADR-0061 §12.1); which of them are claim-grade is D3. The harness gives N agents the uids u1..uN (`harness.py`, `UIDS[:args.agents]`), so only 8 agents exercise the `ops` domain and the u7-owned public domain. |
| Arrival rate | **5 requests a second per agent** (the smokes' rate), open loop, latency from the scheduled start; mem0's ranking series 0.5 (decided, journal 0412). ADR-0061 §2.3's calibration (50 % and 90 % of the slowest system's saturation) does not exist yet (P8); D5. | 50 % and 90 % of the slowest system's saturation, decided (ADR-0061 §2.3), after the calibration step (P8). |
| Mutations | **1 a second** claim-grade for every framework; **10 a second** exploratory for LangGraph, Letta and mem0, the achieved rate reported (ADR-0061 §8); ai-memory **1 a second only** (decided 2026-12-30, ADR-0064's dated note). The smokes ran 2 a second (not one of ADR-0064 §2's rates). | 1 and 10 a second (ADR-0061 §3); the achieved rate reported. |
| Duration of the load | **60 s** for every framework (decided for ai-memory on 2026-12-31, journal 0409; proposed for the others so that every run holds at least 50 revocations and 50 grants at 1 a second: the 20 s smokes at 2 a second held 37 and 55, `bench/results/2026-12-31-macmini-harness-integration-smoke/`). ai-memory's 60 s smoke held 74 revocations but **42 grants**, below ADR-0061 §7's 50 (same source): D8. | Set by the pilot so that each run holds 50 revocations and 50 grants (P5). |
| Probe period | 10 ms for searches (the smokes'); Letta's freshness probe **2 ms**, one attribute (decided 2026-12-30, journal 0399; implemented in journal 0408). The window's resolution is the first probe's delay (`first_probe_delay_us`), reported per system. | 1 ms (ADR-0061 §4). |
| When probers are told | An update is told to the probers **before the oracle's second sample**, a permission change after it (decided 2026-12-31, journal 0412; `mutations.jsonl` records `notified` and `sampled`). | As implemented (after the sample); the same rule applies if the framework body is reused. |
| Probe window | 2 s (the smokes'), censored events counted and reported (D9). | 30 s (ADR-0061 §4). |
| Guest memory | 6 GB; **12 GB** for the ranking series only (decided 2026-12-31, journals 0407 and 0412). | 6 GB (ADR-0061 §7). |
| ai-memory specifics | `embedding_provider = "none"`, one mutation a second, sidecar period 50 ms, grant sources alternated (journals 0398, 0409). | — |

## 5. Repetitions, order and statistics

**How many.** 30 repetitions per cell for every claim of a difference. This is ADR-0061 §7's
number, inherited by ADR-0064 §6, and `bench/compare.py` flags fewer as exploratory; it is not
re-derived here. Why it is enough for what the plan claims:

- The unit of observation is one repetition's statistic (a percentile of its calls, or its
  windows' median and maximum), so calls inside a repetition, which are not independent, are
  never counted as samples (`bench/compare.py`, journal 0134).
- A difference is claimed only when the 95 % percentile-bootstrap interval of the relative
  difference of medians (Efron 1979; 10 000 resamples, fixed seed) excludes zero **and** the
  two-sided Mann-Whitney U test (Mann and Whitney 1947; normal approximation, tie-corrected)
  gives p < 0.05. With 30 repetitions per side the normal approximation of U is adequate, and
  the percentile bootstrap has enough distinct resamples to place its 2.5 % and 97.5 % points;
  with fewer than 8 per side `compare.py` calls its p-value only indicative (Efron and
  Tibshirani 1993 on the bootstrap's behaviour at small samples).
- The project's own check of the rule (journal 0134): on synthetic records with 30 repetitions
  per side, a 10 % shift was found on p50, p95 and p99, and equal distributions gave "no
  difference detected". The campaign cannot resolve smaller differences than that reliably, and
  the report says so.
- **Exact counts need no test, but "none" has a bound.** Leaks and misses are listed one by one
  (ADR-0061 §4). When a system has none, the report bounds what "none" means with the rule of
  three, the 95 % upper limit of a proportion after zero events in n trials, about 3/n
  (Hanley and Lippman-Hand 1983; the exact Clopper-Pearson limit, 1934, gives 1 − 0.05^(1/n)):
  with 30 leak-free repetitions the chance that a repetition leaks is below about 10 %; with at
  least 50 revocations in each, below about 0.2 % per revocation, **if** revocations are treated
  as independent trials, which they are only approximately (they share a guest and a run). The
  report states both bounds with that caveat, and nothing stronger.
- **Variants.** Letta's rename writes and ai-memory's `audit` source are compared with their
  defaults by the same rule, so a claim about them also needs 30 repetitions each. mem0's
  `pre`, LangGraph's SQLite store and the FUSE systems before E10's review are measured at 30
  as well when they are in the claim-grade design, and are labelled as they must be (FUSE
  exploratory until the review, ADR-0061 §12.2).
- **Exploratory cells** (the realistic series' latencies, 10 mutations a second, S2, agents
  outside the claim-grade cell): 7 to 10 repetitions, labelled exploratory, no difference
  claimed; their exact counts of leaks and misses are still listed, because a count is a fact of
  each run, not an estimate.
- **Many rows.** The report tests many rows at a 5 % level, which gives false positives; journal
  0134 left a correction for multiple comparisons out. Proposed (D10): keep §7's verdict as it
  is and add, in the summary table only, Holm's step-down adjustment (Holm 1979) over the rows of
  each framework's or system's family, as a second column; a row that differs only without the
  adjustment is marked so.
- **Windows.** Most revocation windows in the smokes were exactly zero, and `compare.py`'s
  relative difference is undefined when the reference median is zero (`rel_diff` returns
  `None`). Proposed (D11): compare windows by their **absolute** difference in milliseconds, with
  the same bootstrap and U test, and report beside it the share of events with a non-zero window
  per repetition. ADR-0061 §1 says "the same rule on windows"; this is a reading of it for
  zeros, made before any measured number, and needs the maintainer's decision.

**Order.** One fresh guest per repetition; inside a block, systems run in an order rotated
across repetitions (system k of repetition i at position (i + k) mod n), so that the host's
drift over hours falls on every system alike (M4's method, journal 0317). ai-memory's grant
sources alternate `listing`, `audit`, `listing`, `audit`, ... on the same guest settings
(journal 0409). The ranking series alternates ranking and `MockEmbeddings` the same way. A
discarded warm-up precedes the clock in each run (the readiness barrier and the gate already do
part of it).

## 6. Host conditions

- The dedicated x86-64 test host (journal 0042: 4 cores, 8 threads); **15 GB of memory**
  (15.0 GB available, no other guest up, before the ranking run of
  `bench/results/2026-12-31-macmini-mem0-rank-exploratory/`).
- **One VM at a time, under the host's VM lock**, the guest's 4 vCPUs on host **CPUs 0 to 3**
  (`taskset -c 0-3`), as every smoke ran; a 12 GB guest only when no other guest is up
  (`bench/compare-mcp/README.md`).
- Guest: virtme-ng, Linux 7.3.4 (the smokes' kernel; ADR-0061 §7 says E10's pinned 7.3.y), a
  fresh ext4 disk per run; `CONFIG_FANOTIFY=y` for `sql-root` and `qdrant`.
- **CPU frequency held** by `bench/cpu-freq.sh` for each block (ADR-0061 §7); no smoke did.
  The setting is host-wide, and ADR-0061 §7 asks for nothing else on the host during a series,
  while the lock is shared with other work: the campaign needs the host **reserved** for each
  block (D2).
- `environment.txt`-style records per block: host kernel, frequency state, guest kernel, every
  pin and checksum (ADR-0061 §7, "Reproducibility").

## 7. Measures and judgements

Per run, by `bench/compare-mcp/judge.py` (and `harness.py judge --policy`):

- **Leaks**: a name returned to a user who could not reach and read it at any instant of the
  query's interval. **By the kernel oracle** on every MoobFS system, both Letta systems and
  every E15 system (the lower kernel asked as each uid after each mutation); **by the policy**
  on the app back ends (ADR-0064 §2); on the MoobFS framework systems both, the second through
  `judge --policy`, which counts the events MoobFS cannot express (ADR-0064 §2).
  `oracle_policy_disagreements` are listed and classified (fault, fixed before publication; or a
  policy MoobFS cannot express, counted). ai-memory is judged by its grants
  (`GrantsPolicy`) and by the scenario's full policy, where its inexpressible item events count.
- **Misses**: refused, after a change, and static (the homogeneity rule), judged for complete
  answers only (`bench/compare-mcp/README.md`, "Reading the results").
- **Windows**: revocation, grant and freshness, from the mutator's call return; per repetition
  the median and maximum over its events; censored events (still open at the probe window's end)
  and straddling probes (left out, journal 0397) counted; the resolution (`first_probe_delay_us`)
  reported per system.
- **Latency**: per operation (Q1, Q2, R for the frameworks; Q1–Q6, R for E15), p50, p95, p99 per
  repetition, **from the scheduled start** (the claim, open loop) and **service time** beside it.
  A cell whose load did not drain within its drain period is marked **overloaded**: it may claim
  that the system did not keep up at that rate, not a service latency (proposed, D5).
- **Resources**: CPU (utime + stime) per answered query, RSS and PSS peaks per role with its
  descendants (since journal 0412; the MCP servers of `aimemory-moobfs` are counted with their
  agents, not yet shown in a run: P4), the module's index counters and slab totals, event-queue
  overflows and rescans of the followers.
- **Gate**: the contract series stops on a difference (ADR-0061 §7); the realistic series
  reports it.
- **Operations cost**, once per system: processes and privileges, rootless use, configuration
  lines, versions (ADR-0061 §4).

## 8. What each result may and may not claim

| Result | May claim | May not claim |
| --- | --- | --- |
| "Differs" at 30 repetitions (interval excludes 0, p < 0.05) | A difference of medians of per-repetition statistics, of about the size of the interval, on that host, guest, scale, agents, rate, versions and configuration | Any other host, kernel, scale or configuration; a difference smaller than the interval; a mechanism (that needs a profile, ADR-0061 §10) |
| "No difference detected" | That this campaign did not resolve one (journal 0134: a 10 % shift is resolved at 30) | Equality |
| Zero leaks in a cell | "No leak in N repetitions and M judged answers", with the rule-of-three bounds of §5 and their caveat | That the system cannot leak; anything about the realistic series from the contract one, or the reverse |
| A leak by the kernel oracle on MoobFS, contract series | That it happened, with the run; it takes ADR-0061 §10's and ADR-0064 §9's security route, and the campaign stops for MoobFS until fixed | A number in the report before that route allows it |
| A leak or miss by the policy only (`judge --policy`) | That MoobFS cannot express that event in this layout (ADR-0064 §2), counted as MoobFS's | A kernel fault |
| Windows | The measured distribution, with the probe's resolution; "not seen" below the first probe's delay | A window shorter than the resolution; ai-memory's window from `aimemory-moobfs` (its probes come too late, journal 0409) |
| Latency from an overloaded cell | That the system fell behind at that rate | A service latency |
| Exploratory cells (fewer than 30) | Counts, and "exploratory" | Any difference (ADR-0061 §7) |
| FUSE rows before E10's review | Exploratory results | A verdict (ADR-0061 §12.2) |
| mem0 ranking series | What ranking changes in leaks, misses, latency at 0.5 requests a second per agent, against `MockEmbeddings` at the same rate | Retrieval quality (ADR-0061 §11); anything at the 5-a-second rate |
| MoobFS wins a row | That row, with the framework or competitor, version, configuration and host | Anything wider (ADR-0061 §10, ADR-0064 §9); older wording it contradicts goes to `docs/retired-claims.txt` |

## 9. The report

One report journal per campaign (E17's first if D1 is taken), and the rows copied into
`docs/comparisons.md` and the site's comparisons page in both languages only from that journal.

- **Summary first, losses first** (ADR-0061 §1): every row MoobFS loses, then the rest; the two
  losses ADR-0064 §1 stated in advance appear whatever their outcome.
- **Per framework, one table per series** (contract, realistic): for each system, calls, gate
  differences, leaks (kernel, policy), misses (refused, after a change, static), revocation,
  grant and fresh windows (events, censored, median and maximum across repetitions), latency
  from schedule and service (p50, p95, p99), CPU per answered query, PSS peak; then the pair's
  `compare.py` rows: medians of A and B, relative (or, for windows, absolute) difference, 95 %
  interval, p, verdict, the Holm column if D10 is taken. The same shape as the smokes' tables in
  `bench/results/`, with repetitions instead of one run.
- **E15**: the same per system against `moobfs`, per scale, agents and rate; the operations-cost
  table; cold start; the "behind the system" series.
- **Wording**, as `docs/comparisons.md` states it: every number copied from the journal it
  links; nothing beyond the host, data and configuration measured; "differs" means the interval
  excludes zero and p < 0.05; fewer repetitions are labelled exploratory and claim no
  difference; guests are not the host; the competitors' and frameworks' configurations were made
  by the project and say whether anyone outside reviewed them (P7); the frameworks are clients,
  not competitors.
- Raw records (per-call latencies, mutation logs, readability timelines, resource samples) as a
  release asset of the evidence release (ADR-0061 §7), published by the maintainer.

## 10. Time budget

Per-run minutes are wall time per repetition with a fresh guest and the layer built once,
sized from the smokes (which include builds and several systems per guest, so they are upper
bounds for S1) and, for E15, from ADR-0061 §9's "about 2 h per system and scale" read as 30
repetitions, about 4 min each. **Every figure is an estimate to be replaced by the pilot (P5).**

| Source of a per-run figure | Figure |
| --- | --- |
| LangGraph, Letta at S1 (integration smoke: 5 runs in 4 guests in 13 min under the lock, 20 s loads; journal 0412) | 2.5 min with a 60 s load |
| mem0 with `MockEmbeddings` (420 memories stored in 122 s, gate 3 s, children ready in 0.84 s; `2026-12-31-macmini-mem0-harness-smoke-3`) | 4 min |
| mem0 with ranking (stored in 181.7 s, gate 41.0 s, ready in 15.7 s; `2026-12-31-macmini-mem0-rank-exploratory`) | 6 min |
| ai-memory (six runs in two guests in 36 min under the lock; seeding 129 to 276 s; 16 MCP servers started in 17 s and a 36 s gate on `aimemory-moobfs`; `2026-12-31-macmini-aimemory-harness-smoke`) | 6 min; 7 on `aimemory-moobfs` |
| E15 at S3 and S6 (ADR-0061 §9) | 4 min (S6 unmeasured) |

**Frameworks, recommended design** (contract, S1, 8 agents, 60 s, 1 mutation a second unless
said):

| Block | Runs | Host hours |
| --- | --- | --- |
| LangGraph ×3, 30 each | 90 × 2.5 min | 3.8 |
| Letta ×2, in place, 30 each; rename ×2, 30 each | 120 × 2.5 | 5.0 |
| ai-memory: own and moobfs-inproc (`listing`) 30 each; moobfs-inproc (`audit`) 30, alternated; moobfs (stdio) 30 | 90 × 6 + 30 × 7 | 12.5 |
| mem0 ×3, 30 each | 90 × 4 | 6.0 |
| mem0 ranking series: app and post, ranking and mock, 30 each, 12 GB, 0.5 requests a second | 60 × 6 + 60 × 4 | 10.0 |
| Realistic series, 10 systems (LangGraph 3, Letta 2, ai-memory 2, mem0 3), 10 each, exploratory | 30 × 2.5 + 20 × 2.5 + 20 × 6 + 30 × 4 | 6.1 |
| 10 mutations a second, 8 systems (not ai-memory), 7 each, exploratory | 35 × 2.5 + 21 × 4 | 2.9 |
| S2, LangGraph and Letta (5 systems), 7 each, exploratory (seeding time unknown; assumed 4 min) | 35 × 4 | 2.3 |
| Pilot and journal 0412's pending runs (P4, P5) | about 25 | 2.0 |
| **Sum** | | **50.5**; with 20 % for reruns, **about 61** |

**E15, recommended design** (after P8; open decision D3 chooses between the two rows of the
first block):

| Block | Runs | Host hours |
| --- | --- | --- |
| Contract, S3 and S6, 5 systems (not FUSE), 30 each: **(a)** agents 1, 4 and 8 all claim-grade | 900 × 4 min | 60.0 |
| — or **(b)** 8 agents claim-grade, 1 and 4 at 7 each | 300 × 4 + 140 × 4 | 29.3 |
| FUSE ×2, S3 and S6, agents 1, 4, 8, 7 each (exploratory until E10's review) | 84 × 4 | 5.6 |
| 90 % rate, and 10 mutations a second, S3, 8 agents, 7 systems, 7 each | 98 × 4 | 6.5 |
| Realistic overlay, S3, 8 agents, 7 systems, 10 each | 70 × 4 | 4.7 |
| Behind the system, S3, 8 agents, `moobfs` 30 and `fuse-kernel` 7 (the others' followers watch the tree itself, ADR-0061 §3) | 37 × 4 | 2.5 |
| Cold start, 7 systems, S3 and S6, 30 each (assumed 2 min) | 420 × 2 | 14.0 |
| XFS lower, S3, 8 agents, 7 systems, 7 each | 49 × 4 | 3.3 |
| Calibration, 7 systems × 2 scales (assumed 20 min each) | 14 | 4.7 |
| **Sum** | | **(a) 101.3, (b) 70.6**; with 20 % for reruns, **about 122 or 85** |

Recommended total, with (b): **about 61 + 85 = 146 host hours**; with (a), about 183. For
comparison: ADR-0061 §9 estimated about 30 h of machine time, before §12.1 decided three agent
counts and before the framework series existed; ADR-0061's full factorial (7 systems × 2 scales
× 3 agent counts × 2 rates × 2 mutation rates × 2 overlays × 30) would be 10 080 runs, about
670 h at 4 min, which is why the plan measures most cells at full strength only where a claim
needs it. The host's lock is shared and one guest runs at a time, so calendar time depends on
how many hours a day the host is reserved (D2): at 12 reserved hours a day, about 12 days
(15 with (a)).

**Effort** (estimate, not labor time): preparation P1–P3, P5, P6 **M** (one to three days);
E15's P8 **M–L** on its own (the common MCP server and the C client are M each); running **L**
in calendar; the report journals **M**; the whole campaign **L**.

## 11. What the smokes lead the campaign to check (not results)

From the exploratory smokes, so that none can be dropped later; each is one repetition at S1:

- MoobFS misses after a change in the contract series (6 on LangGraph and Letta; journal 0412's
  smoke) and 1 309 static misses in the realistic series (the homogeneity rule, ADR-0063;
  `2026-12-30-macmini-compare-langgraph-smoke`, `2026-12-31-macmini-letta-harness-smoke`).
- ai-memory option C's membership revocation window is the sidecar's poll: median 44.1 ms in
  journal 0412's smoke, 50.7 ms in journal 0409's, against 0 ms on ai-memory's own server; the
  `audit` source's one rerun was longer (78.2 against 50.7 ms median, contract), not
  established either way (`2026-12-31-macmini-aimemory-audit-sidecar`).
- ai-memory cannot express the scenario's item events (15 of 53 and 36 of 60 mutations), so
  every ai-memory system leaks by the full policy (`2026-12-31-macmini-aimemory-harness-smoke`).
- The MCP framing on stdio cost about 5 ms a call in the guest (Q2 service p50 5.7 against
  0.7 ms in process, same source).
- mem0's `pre` read path misses what the homogeneity rule leaves out, `post` does not
  (`2026-12-31-macmini-mem0-harness-smoke-3`); `mem0-moobfs-post`'s mutation lateness peaked at
  394.5 ms once, not explained (journal 0412).
- `langgraph-sqlite` with 17 processes on one file: Q2 p95 of 1.5 and 3.8 s
  (`2026-12-30-macmini-compare-langgraph-smoke`), likely overloaded at 5 requests a second.
- E15: MoobFS is the only system to fail the realistic gate (320 differences), and `fuse-user`
  missed files changed outside its daemons (journal 0391's dated note, `docs/comparisons.md`).

## 12. Open decisions for the maintainer

Each with the plan's recommendation.

- **D1. Order.** Frameworks first (ready once P1–P7 are done), then E15 after P8; or E15 first
  as its roadmap priority says. *Recommended: frameworks first.*
- **D2. Host reservation.** Reserve the test host for each block (no other guest, CPU frequency
  held host-wide by `bench/cpu-freq.sh`, ADR-0061 §7), in blocks of how many hours a day.
  *Recommended: reserved blocks, frequency held, the other work paused during a block.*
- **D3. E15's claim-grade cells**: (a) agents 1, 4 and 8 all at 30 repetitions (about 60 h for
  that block), or (b) 8 agents at 30 and 1 and 4 at 7, exploratory (about 29 h, close to
  ADR-0061 §9's estimate). *Recommended: (b)*, because only 8 agents exercise every domain of the
  overlay (u5–u8 are absent below 8) and ADR-0061 §12.1's three counts stay measured.
- **D4. Framework scales.** S1 claim-grade, S2 exploratory for LangGraph and Letta only; for
  mem0 and ai-memory, S2 only if each (system, scale, series) is seeded once and its state
  (lower disk image, Qdrant storage, ai-memory's data directory) copied fresh into each
  repetition's guest, since seeding through their own write calls took about 2 to 4.6 min for
  420 memories and would take about ten times as long at S2. *Recommended: S1 claim-grade; S2 as
  above with the seeded snapshot, labelled; the processes still start fresh.*
- **D5. Framework arrival rate.** The smokes' 5 requests a second per agent for every framework
  (with the overloaded cells marked as such), or one calibrated rate per framework (50 % of the
  slower back end's saturation) once a calibration exists. *Recommended: 5 a second now, overload
  marked; calibration with E15's P8.*
- **D6. The ranking series' systems and guest.** `mem0-app` and `mem0-moobfs-post` with ranking
  and with `MockEmbeddings`, all four arms in the 12 GB guest; or `mem0-moobfs-post` only
  (halves its 10 h). *Recommended: both systems, all arms at 12 GB.*
- **D7. The ranking series' probes.** Keep the 10 ms search probes and read windows as "no leak
  seen" if the probers saturate the guest, or probe every 100 ms in that series. *Recommended:
  decide after the pilot; claim windows only from the `MockEmbeddings` series.*
- **D8. ai-memory's duration.** 60 s (decided) held 42 grant events in the smoke, below
  ADR-0061 §7's 50: lengthen ai-memory's runs to about 90 s, or keep 60 s and record the
  deviation. *Recommended: 90 s, if the pilot confirms the count.*
- **D9. Framework probe window.** 2 s (the smokes') with censored events reported, or longer.
  *Recommended: 2 s; a system with censored events in more than a few repetitions gets a
  follow-up at 10 s.*
- **D10. Multiple comparisons.** Add Holm's adjustment as a second column in the summary,
  keeping ADR-0061 §7's verdict. *Recommended: yes.*
- **D11. Windows near zero.** Compare windows by their absolute difference in milliseconds (the
  relative difference is undefined when a median is zero), with the share of non-zero events
  beside it. *Recommended: yes, recorded as a dated note on ADR-0061 before any measured number.*
- **D12. Reviews before the run.** Wait for answers to the invitations of P7 for a fixed time
  before measuring, or measure and publish the reviewed configuration beside it afterwards
  (ADR-0061 §8 allows the second). *Recommended: send them, wait two weeks, then measure.*
- **D13. Variants at full strength.** Letta's rename writes and ai-memory's `audit` source at 30
  repetitions each (claim-grade, as budgeted), or at 10 each as an engineering guide for the
  default, without a published difference. *Recommended: 30, as budgeted (about 2.5 and 3 host
  hours).*

## Decisions of the maintainer (2027-01-02)

The maintainer accepted the plan on 2027-01-02 (journal 0414) and answered §12:

- **D1**: the framework campaign first, then E15 once P8 is built.
- **D2**: the test host reserved in blocks, the CPU frequency held by `bench/cpu-freq.sh` for
  each block.
- **D3**: design (b) for E15: 8 agents at 30 repetitions; 1 and 4 agents at 7, exploratory.
  The recommended total of §10 (about 146 host hours) is therefore the campaign's budget.
- **D4**: frameworks at S1 claim-grade; S2 exploratory (LangGraph and Letta; mem0 and ai-memory
  only with a seeded snapshot).
- **D5**: 5 requests a second per agent for the frameworks, overloaded cells marked.
- **D6**: the ranking series runs `mem0-app` and `mem0-moobfs-post`, with ranking and with
  `MockEmbeddings`, every arm in the 12 GB guest.
- **D7**: the ranking series' probe period is decided after the pilot; its windows are claimed
  only from the `MockEmbeddings` arm.
- **D8**: ai-memory's runs last 90 s if the pilot confirms that 60 s holds fewer than 50 grants.
- **D9**: the framework probe window is 2 s; a system with censored events in more than a few
  repetitions gets a follow-up at 10 s.
- **D10**: Holm's adjustment as a second column of the summary; ADR-0061 §7's verdict unchanged.
- **D11**: windows compared by their absolute difference in milliseconds, with the share of
  non-zero events beside it; recorded as a dated note on ADR-0061 on 2027-01-02, before any
  measured number.
- **D12**: the maintainer publishes the review invitations (P7, outside the repository); the
  measurement starts two weeks after that. Meanwhile P1 (driver), P2 (aggregator), P3
  (PostgreSQL in the guest) and P5 (pilot) are built.
- **D13**: the variants (Letta's rename writes, ai-memory's `audit` source) at 30 repetitions
  each.

## Sources

`docs/references.md` §143 (this plan's statistics and sources), with §2 (the bootstrap and the
U test of `bench/compare.py`), §108 (ADR-0061, including the open-versus-closed-loop argument)
and §117 (ADR-0064).
