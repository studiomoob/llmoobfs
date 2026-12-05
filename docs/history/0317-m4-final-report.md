# 0317 — M4 final report: the four questions of the benchmark plan on the current module

Started: 2026-12-01, about 22:30 Brasília time. Status: **accepted** by the maintainer on
2026-12-02, with ADR-0046 and the publication of the evidence (ADR-0045 decision 6); M4 is
complete. Branch `claudiofp/b47-m4`. Written by Claude Code (an AI assistant) for
the maintainer. Effort recorded: calendar time; the estimate of ADR-0045 was L.

This report completes M4 as [ADR-0045](../decisions/0045-m4-final-campaign.md) decided: a new
campaign on the current module, the plan's method, and the decision rules set before any number
existed, applied as written. It supersedes the pilot report, [journal 0088](0088-m4-report.md),
for stage 3; 0088 stays as the pilot. The harness, the trials and every series' full tables are
in [journal 0316](0316-m4-harness.md); this journal states what they answer.

## How to read the numbers

- **One host**: the Mac mini of journal 0042 (Intel Core i7-2635QM, 8 hardware threads),
  Debian 13 on bare metal, kernel 6.12.111, CPU frequency held by `bench/cpu-freq.sh`
  (`performance` governor, turbo off). The bench lowers are three partitions of one disk, separate from
  the system disk: ext4, btrfs and XFS. Only the ordering check below runs in guests.
- **One module**: `main` at `6c8f24f` (PR #225). The branch changes nothing under `layer/` or
  `include/`; its tools are recorded in each series' `environment.txt`.
- **Method** (benchmark plan, revision of 2026-10-19): a fresh `insmod` per repetition, a
  discarded warm-up, conditions alternated or rotated between repetitions, 30 repetitions,
  per-repetition medians as the unit, 95 % bootstrap intervals and Mann-Whitney U
  (`bench/compare.py`). "Differs" means the interval excludes zero and p < 0.05. One series,
  the W8 run without queries, has 10 repetitions and is labelled exploratory.
- **Data**: `bench/gen`, seed 1, profiles 6, 8 and 16 (the plan's "3" is read as 6, journal
  0316), scales S1 1 000 to S6 60 000 files in eight top-level directories (`ns0` to `ns7`),
  each a domain at the default `domain_depth=1`; the measured domain is `ns3` (12.4 % of the
  files). Queries run as uid 1001 unless stated.
- Every series ran alone on the host and none crossed the Sunday syzkaller round.
- Evidence: `bench/results/2026-12-01-macmini-m4/` (text) and the `bench-evidence` release (raw
  records), listed at the end.

## Question 1 — Is the layer's query faster or cheaper than an index the application keeps?

**Yes, on every shape measured, against SQLite in three settings and against the user-space
per-domain index, on three lowers and three profiles** (M4-Q, S6, 30 repetitions; 180
comparisons, all "differs"). At profile 8, `QUERY2` took 0.27 to 0.58 of the time of the best
SQLite setting:

| Shape (profile 8, ext4) | `QUERY2` | SQLite, 256 MiB cache | `udx` |
|---|---|---|---|
| `namespace AND agent`, 253 results | 156 µs | 271 µs | 9 417 µs |
| `agent` in the domain, 253 results | 96 µs | 248 µs | 345 µs |
| `kind = note`, 3 030 results | 1 040 µs | 3 283 µs | 3 197 µs |
| 20 most recent notes | 29 µs | 59 µs | 5 842 µs |
| 20 most recent of an agent | 142 µs | 383 µs | 647 µs |

btrfs and XFS give the same ordering within a few percent; so do profiles 6 and 16. SQLite with
its default cache was slower still (up to 5.9 ms on Q3). Every system returned the same counts,
and the layer and `udx` the same paths, in every run; for the ordered shapes the order itself
was not compared.

**Where the layer loses or costs more:**

1. **Directories whose permissions differ from their domain's** (M4-A). A `chmod` inside a domain
   switches it to per-result checks until the next mount (spec-query-v2, Q2a). The same 253
   results then cost +227 % (155 → 506 µs), and Q3 +406 % (1.0 → 5.2 ms): about 1.3 to 1.4 µs per
   result. The ordered top-20 shapes cost far more (29 → 547 µs, 138 → 2 418 µs), because a
   checked chunk gathers 256 candidates before the limit applies (`query_run()`,
   `layer/index.c`). Against SQLite with a 256 MiB cache, a domain in fallback is slower on
   every shape: 506 against 271 µs (Q1), 371 against 248 µs (Q2), 5.2 against 3.3 ms (Q3),
   547 against 59 µs and 2 418 against 383 µs (the ordered shapes; M4-A and M4-Q are separate
   series on the same data set). **A domain in fallback loses to SQLite on every shape measured.**
   *Note, 2026-12-05 (journal 0319):* a checked chunk now gathers the results still missing plus
   one, doubling after refusals. The ordered shapes in fallback took 59 and 173 µs on the same
   host (+89 % and +18.5 % over the homogeneous domain), level with or faster than SQLite; the
   three unordered shapes are unchanged and still slower.
2. **Long queries under concurrent writes** (M4-C, below): queries are not slowed by writers, but
   writers wait for them.

**`QUERY2_BATCH`**: three requests in one call against the same three one by one, paired: −0.4 %
(95 % interval −0.6 .. −0.0 %). Under the ADR-0045 rule the batch is **kept**. This was measured
on ext4 at S6, profile 8, domain `ns3`.

## Question 2 — What does the layer cost?

### 2.1 Per operation, against the bare lower (M4-P, S3 10 000, 4 processes)

| Operation | ext4 | btrfs | XFS |
|---|---|---|---|
| W1 create (write, attributes, `fsync`, rename, `fsync` dir) | no difference (12.7 ms) | +1.4 % (14.1 → 14.3 ms) | no difference (11.1 ms) |
| W2 read | +29.5 % (10.9 → 14.1 µs) | no difference (16 µs) | +27.4 % (12.3 → 15.7 µs) |
| W4 attribute set | +25.6 % (11.7 → 14.7 µs) | +56.2 % (14.5 → 22.6 µs) | +35.2 % (7.7 → 10.5 µs) |
| W4 attribute remove | +37.4 % (16.5 → 22.6 µs) | +64.1 % (33.0 → 54.1 µs) | +55.5 % (12.6 → 19.6 µs) |

The layer adds about 3 µs to a read and 3 to 21 µs to an attribute change (the index update);
a durable create is dominated by the two `fsync` calls and does not move.

### 2.2 Bytes written to the device (M4-W)

Layer / bare, during W1 and W4, after `sync`: ext4 0.997 and 1.000, XFS 0.991 and 1.000 (no
difference), btrfs **1.052** (95 % interval 1.049 .. 1.055) on W1 and 0.967 on W4. The index
is in memory and writes nothing; the 5.2 % more that btrfs writes on W1 through the layer was
not explained in this campaign.

### 2.3 Mount and first-query build (M4-B, S1 to S6, three lowers)

The mount itself is 3.3 ms warm and 275 to 330 ms cold, at every scale. The first `QUERY2` on a
domain builds its index; the build grows linearly with the domain's files. At S6 (7 459 files in
the domain):

| Lower | Cold first `QUERY2`, p50 / p95 | Warm first `QUERY2`, p50 |
|---|---|---|
| ext4 | 2 274 / 2 403 ms | 140 ms |
| XFS | 1 228 / 1 280 ms | 107 ms |
| btrfs | 308 / 335 ms | 192 ms |

Warm, the build costs 14 to 25 µs per file. Cold, it is the lower's disk reads (ext4 about
290 µs per file, btrfs 33 µs). 1 080 runs, none refused.

### 2.4 Index memory and the budget (M4-S)

The whole S6 profile-8 index (eight domains, 60 000 files, 437 882 entries) used 37.4 MB, about
620 bytes per file, 28 % of the default 128 MiB budget. With the budget lowered so that the index
filled 50 to 100 % of it, the last domain's build took 131.5 to 131.7 ms with nothing released;
at 110 % each build released one other domain and took 188.7 ms. W3 at 100 % showed no
difference from 50 %; at 110 %, +1.5 % on Q1.

### 2.5 Concurrency (M4-C, W8 at 1, 10 and 100 processes)

Reads scale like the bare lower's (ext4 p50 14.2 → 21.0 µs from 1 to 100 processes; bare
11.2 → 15.8 µs). **Attribute changes do not, when long queries run beside them**: in W8, where
10 % of the picks are whole-mount v1 queries of thousands of results, the layer's attribute set
went from 18 µs at 1 process to 488 µs at 10 and 10.4 ms at 100 (p99 33.6 ms); bare, 7 to 14 µs.
The same series without the queries (exploratory, 10 repetitions) kept the attribute set at
11 to 20 µs from 1 to 100 processes. The cause is the one index lock per mount (`ix->lock`, an
rwsem): a query holds it for reading over each chunk of candidates, and an attribute change
takes it for writing. A client that mixes long whole-mount queries with frequent writes from many
processes pays this; `QUERY2` on one domain takes the same lock over a smaller walk and was not
measured under this mix.

## Question 3 — Do reflink and dedupe save space on agent-memory loads?

Not measured again (ADR-0045): journal 0085's answer stands — they work and are worth keeping
delegated to the lower, and they are no reason to adopt the layer for this kind of load.

## Question 4 — Does a real client run unchanged over the layer at an acceptable cost?

Answered by G6 (journal 0314): the LangGraph `BaseStore` reference client ran its protocol in
three gate runs on this host, and every pre-registered bound of section 15.3 of the
[G6 protocol](../g6-evaluation-protocol.md) held. That evaluation is newer and more complete than
0088's client campaign.

## Other kernels: the ordering check (ADR-0045 decision 4)

This check is exploratory. It ran M4-Q's W3 (profile 8, S6, ext4, 7 repetitions) in KVM guests
on the same host (`vm/m4-order-host.sh`; 4 CPUs, 8 GiB) under two kernels: Debian 7.3.4 and
Ubuntu 7.0.0-43. It asks only whether the five systems keep their order. Its numbers are not
compared with the reference host's.

**The order holds on both kernels.** Each kernel had 40 comparisons: the layer against each of the
other four systems, on five shapes, at p50 and p95.

- The layer was faster in 79 of the 80 and slower in none.
- The one "no difference" is on Debian: Q1 p95 against SQLite with a 256 MiB cache.
- With 7 repetitions, every verdict carries `compare.py`'s "fewer than 30 repetitions" label.

| Shape, p50 | Debian 7.3.4: layer / best other | Ubuntu 7.0: layer / best other |
|---|---|---|
| `namespace AND agent` | 195 / 475 µs (SQLite, cache) | 207 / 381 µs (SQLite, mmap) |
| `agent` in the domain | 110 / 281 µs (`udx`) | 108 / 249 µs (SQLite, default) |
| `kind = note` | 1 162 / 2 475 µs (`udx`) | 1 168 / 2 451 µs (`udx`) |
| 20 most recent notes | 69 / 221 µs (SQLite, mmap) | 76 / 135 µs (SQLite, cache) |
| 20 most recent of an agent | 363 / 743 µs (`udx`) | 346 / 640 µs (`udx`) |

- The layer took 0.31 to 0.56 of the time of the best other system on each shape.
- The Ubuntu guest's records and logs are complete, but its run ended with exit status 255 and
  an empty console (journal 0316); the cause was not found.

## The decision rules of ADR-0045, applied

| Rule | Measured | Outcome |
|---|---|---|
| `QUERY_BATCH`: kept if no slower than the same requests one by one | −0.4 % (−0.6 .. −0.0 %) | **Kept** |
| `READ_BATCH` / projection: its own ADR if, at profile 8 on `namespace AND agent`, reading the results' attributes takes at least as long as the query | 34 to 68 times the query on the three lowers (intervals 33.4 .. 68.1) | **ADR opened**: [ADR-0046](../decisions/0046-projection-resumes.md), accepted 2026-12-02; projection is the next kernel feature, in its own batch |
| Index persistence: a format ADR if the cold first `QUERY2` at S6 has p95 > 10 s, or the default budget refuses before S6 at profile 8 | worst p95 2.4 s (ext4); default budget 28 % used at S6 | **Not opened**: persistence stays under "depends on validation" |

## What this changes

1. **The query advantage holds, and now with intervals, three lowers and three profiles.** The
   limits to state with it: it is `QUERY2` on a homogeneous domain; a domain in fallback loses to
   SQLite on every shape; and the order of ordered answers was not compared.
2. **The price is per-operation microseconds, a cold build on the first query, and
   contention between long queries and writers.** Mount time is no longer the price (3 ms warm,
   0.3 s cold, the build moved to the first query); memory is about 0.6 KB per file.
3. **Two kernel improvements are indicated, each for its own batch or ADR, neither done here:**
   the fallback chunk sized to the results still missing (a correction; journal 0316), and
   shorter read sections or a finer lock for the index under mixed load (a design change for an
   ADR).
   *Note, 2026-12-05:* the first is done (journal 0319).
4. **Projection is the next kernel feature** (ADR-0046, accepted 2026-12-02), in its own batch.
5. **Everything rests on one machine.** The second physical machine of journal 0313 has not
   rerun these series; the report does not wait for it (ADR-0045 decision 4).

## Evidence

- **Text**: [`bench/results/2026-12-01-macmini-m4/`](../../bench/results/2026-12-01-macmini-m4/README.md).
  It has one directory per series (`r1` to `r7`), each with its environment, runs, driver
  log, equivalence check and summaries. The `*-analysis` directories hold the `compare.csv`
  files that this report and journal 0316 quote. The directory's README maps each series to
  its driver and to its section of journal 0316.
- **Raw**: `2026-12-01-macmini-m4-raw.tgz` on the
  [`bench-evidence`](https://github.com/studiomoob/llmoobfs/releases/tag/bench-evidence) release.
  - Size: 184 213 251 bytes.
  - SHA-256: `100b55d95ededbb8d5ac981c852141a5152159669caf6c9002f0ee819fa4acd4` (also in
    `bench/evidence-release.md`).
  - Contents: the same trees plus the per-call records, data set manifests, `/proc/diskstats`
    snapshots and per-path equivalence lists.
  - It goes up with `scripts/bench-evidence-release.sh add` after this branch is merged, since
    the script reads the manifest row from the checkout.
- **Not kept**: the data sets and the SQLite databases. `bench/gen` with seed 1 and the drivers
  recreate them.

## Next step

The pull request of the branch (rebased on `main`, `make lint` and the clang preflight), then
the upload of the raw archive once it is merged. After that, the kernel work this report
indicates, each in its own batch: projection (ADR-0046), the fallback chunk correction, and an
ADR on the index lock under mixed load.

## Note, 2026-12-03

PR #226 was merged on 2026-12-03 at about 07:55 BRT (merge commit `d284165`), after all its
checks passed.

CodeQL's `cpp/sql-injection` alert on the first run was fixed in the branch before the merge
(journal 0316, note of 2026-12-02).

`2026-12-01-macmini-m4-raw.tgz` was uploaded to the `bench-evidence` release with
`scripts/bench-evidence-release.sh --apply add`. The release notes were refreshed from
`bench/evidence-release.md`. The script checked the archive against the manifest row (184 213 251
bytes, SHA-256 `100b55d9…`) through the API and through the public URL, and both matched.

Next: the projection batch (ADR-0046) on branch `claudiofp/b48-projection`.
