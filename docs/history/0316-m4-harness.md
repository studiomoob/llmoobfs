# 0316 — M4: the harness of the final campaign (ADR-0045)

Started: 2026-12-01, about 15:00 Brasília time. Status: **done** 2026-12-02; the results are reported in journal 0317. Branch
`claudiofp/b47-m4`. Work done by Claude Code (an AI assistant) for the maintainer.

## Goal

ADR-0045 (accepted 2026-11-30) completes M4 with a new campaign on the current module. Its
consequences name two missing harness pieces: a driver for the budget-saturation series (M4-S)
and the heterogeneous domain of the per-candidate authorization series (M4-A). This journal
records that harness and its trial runs; the campaign's results get their own report journal.

## Method fixed for the series

The method of journals 0139 and 0313: the test host (Mac mini, Debian 13, 6.12.111 on bare
metal), CPU frequency held by `bench/cpu-freq.sh`, a fresh `insmod` and mount per repetition,
one discarded warm-up pass, conditions alternated or rotated each repetition, `bench/report.py`
layout, `bench/compare.py` for intervals. ADR-0045 said "KVM guest" for the reference host; that
was wrong and is corrected there with a dated note.

## M4-A: `bench/m4-authz.sh`

"A domain where results need their own permission check" is, in the current module, a domain in
fallback (spec-query-v2 section 3, Q2a): after a mode, owner, group or ACL change of a directory
inside the domain, `QUERY2` checks each result's permissions until the next mount, and
`GET_INFO` counts the domain in `fallback_domains`. The driver measures the same domain, the same
data and the same shapes as an ordinary uid in both modes:

- it creates one empty directory, `<domain>/m4a-fb`, in the lower (no file, so the answers do
  not change), and switches the domain to fallback by changing that directory's mode and back;
- each repetition measures both modes after a fresh `insmod`; the order alternates (odd
  repetitions homogeneous first, even ones fallback first, then a remount clears the fallback);
- each mode is checked through `GET_INFO` before it is measured, and the inodes of the first
  shape must be the same in both modes, or the run fails.

Alternative not taken: a second domain built with heterogeneous permissions. Its files would be
left out of `QUERY2` (heterogeneous files are not answered), not checked one by one, so it
would measure a different answer, not the cost of the check.

## M4-S: `bench/m4-saturation.sh`

ADR-0045 asks for the index at 50, 70, 85, 95 and 100 % of its budget. Instead of filling a
domain until the shared budget reaches each ratio, the driver keeps the data fixed and sets
the budget: it builds the domain once with the default budget, reads `index_used`, and for each
step mounts with `index_budget` = `index_used` / step (rounded up, at least the 1 MiB minimum).
The same data at every step means that a change of build time or W3 latency comes from the
budget's pressure, not from a larger domain. A 110 % step records the refusal. Per step and
repetition it keeps the first query's build from the `moobfs_domain_build` tracepoint (errno,
tries, released domains, bytes, nanoseconds), the `GET_INFO` counters and the W3 samples; the
order of the steps rotates each repetition.

Alternative not taken: growing one domain until the default budget's ratio reaches each step.
That changes the data with the ratio, so it mixes the cost of size (M4-B's question) with the
cost of pressure.

## M4-Q, the batch: `bench/load.c --batch 1`, `bench/m4-batch.sh`, `bench/m4-batch-summary.py`

`bench-load` had no way to issue `QUERY2_BATCH`. W3 gains `--batch 1` (with `--query2 1`, at
most `MOOB_QUERY2_BATCH_MAX` lines and one process): each repetition sends every query line in
one call, each request with its own results array, and records one sample whose shape is the
number of lines + 1 and whose result is the sum of the counts. `m4-batch.sh` measures, after a
fresh `insmod` per repetition, the same three requests of `v2-dom` one by one and as one batch,
alternating the order. `m4-batch-summary.py` applies ADR-0045's rule: per repetition, the batch's
median against the sum of the single requests' medians; the median of the paired relative
difference and its 95 % bootstrap interval over repetitions; kept if the interval includes or
is below zero. It also checks that each batch returns the sum of the single counts.

## Trials

On the test host (Debian 6.12.111, bare metal) at `main` `6c8f24f` plus this branch, on the
dataset of journals 0098 and 0313 (`/srv/moob/ext4/udx-lower`, eight domains `ns0`..`ns7`,
60 000 files; `ns3` 7 459 files, 54 472 entries), CPU frequency held. These are trials of the
procedure, with 1 to 3 repetitions and 5 to 20 calls per shape: they are not results.

- **M4-A**, 2 repetitions: the domain switched to fallback and back as expected
  (`fallback_domains` 1 and 0), and both modes returned the same 253 inodes each time.
- **M4-S, first version** (only the measured domain in the index), 2 repetitions: the domain's
  index is 4 652 551 bytes; from 50 to 100 % its build took about 123 ms with no release, and at
  110 % it was refused with `ENOMEM` (-12). With nothing else in the index the budget has nothing
  to release, so the steps below 100 % could not differ: the driver was changed so that the
  seven other domains are built first and the step is the whole index's share.
- **M4-S, second version**, 1 repetition, with the default `index_idle` and with `index_idle=0`:
  the whole index is 37 403 423 bytes (437 882 entries, 60 000 inodes). From 50 to 100 % the last
  build took 128 to 132 ms with no release; at 110 % it released one other domain and took about
  188 ms; `index_idle=0` gave the same. The whole dataset takes 28 % of the default 128 MiB
  budget.
- **M4-Q batch**, 3 repetitions: each batch returned 3 536 results (253 + 253 + 3 030); the
  paired difference was -1.0 % (interval -2.1 .. 0.0 %, 3 repetitions, below the 30 the method
  asks for).
- `make lint` and strict `gcc`/`clang` compilation of `bench/load.c` (`-Wall -Wextra -Werror
  -Wconversion -Wshadow`) passed on the test host.

## First full series: M4-A, M4-Q batch, M4-S (2026-12-01)

Run at 30 repetitions, 50 calls per shape, on 2026-12-01 between about 15:07 and 15:14 Brasília
time, alone on the host, module of `main` `6c8f24f` (no change under `layer/` or `include/` in
this branch), tools of this branch at `43f920a`, uid 1001, domain `ns3`. Evidence on the test
host under `~/m4/r1` and `~/m4/r1-analysis`; it is copied into `bench/results/` with the report.
Comparisons by `bench/compare.py` (median of per-repetition values, 95 % bootstrap interval,
Mann-Whitney U); every comparison below has 30 repetitions per side.

**M4-A, per-candidate authorization.** All 30 repetitions returned the same 253 inodes in both
modes. Median of per-repetition p50, homogeneous against fallback:

| Shape | Results | Homogeneous | Fallback | Difference |
|---|---|---|---|---|
| v2-dom Q1, namespace AND agent | 253 | 154.7 µs | 505.5 µs | +227 % (+225..+228) |
| v2-dom Q2, agent | 253 | 94.9 µs | 370.7 µs | +291 % (+290..+292) |
| v2-dom Q3, kind | 3 030 | 1 024.4 µs | 5 184.2 µs | +406 % (+405..+407) |
| v2-recent Q1, newest 20 notes | 20 | 28.5 µs | 547.4 µs | +1 819 % |
| v2-recent Q2, newest 20 of an agent | 20 | 137.6 µs | 2 417.8 µs | +1 657 % |

The per-result check costs about 1.3 to 1.4 µs per result returned on the unordered shapes. On
the ordered top-20 shapes it costs far more than 20 checks would: in fallback the ordered answer
checks candidates beyond the 20 it returns. The cause, read in `query_run()` (`layer/index.c`):
without per-result checks a chunk gathers at most the results still missing plus one (journal
0048); with them, a chunk always gathers `MOOBL_QUERY_CHUNK` (256) candidates and checks every one
before the limit is applied, so a top-20 answer pays for up to 256 checks (about 2 µs each here).
A chunk sized to the results still missing, grown when checks reject candidates, would remove
most of that cost. It is a kernel change: it goes to a correction batch with its own test,
negative round and KASAN/lockdep run, not into this campaign, which measures the module as it is.

**M4-Q, `QUERY2_BATCH`.** The three `v2-dom` requests in one batch against the same requests one
by one: sum of medians 1 269.0 µs, batch 1 265.2 µs; paired difference -0.4 % (95 % interval
-0.6 .. -0.0 %). Every batch returned the sum of the single counts. Under ADR-0045's rule the
batch is kept (no slower). This series covers `ns3` on ext4 at one scale; the report states that.

**M4-S, budget saturation.** Whole index 37 403 423 bytes (eight domains, 437 882 entries, 60 000
inodes). The last domain's build, median (max) over 30: 131.5 ms at 50 %, 131.7 at 70 and 85 %,
131.6 at 95 and 100 % (max 133.6 ms), none released or refused; at 110 % every build released
one other domain and took 188.7 ms (max 190.7). W3 on `v2-dom` at 100 % against 50 %: no
difference detected on p50 or p99 of the three shapes (intervals within -4.2 .. +4.0 %). At
110 %: +1.5 % p50 on Q1 and +0.7 % on Q3, detected but small. With this dataset the default
128 MiB budget is 28 % used, so the steps were reached by lowering the budget, as described above.

## M4-B: build time of one domain, cold and warm (2026-12-01)

`bench/m4-build.sh`, 30 repetitions per lower and scale, profile 8, seed 1, domain `ns3` (about
12.4 % of the files), module at main 6c8f24f, Mac mini on bare metal. The lowers are directories on
the bench disk's ext4, btrfs and XFS partitions; each dataset was made once by `bench/gen` and W1
through the layer. No first `QUERY2` was refused in any of the 1 080 runs. Times in ms; "first"
is the whole first `QUERY2` as the client sees it, "build" is the `moobfs_domain_build`
tracepoint's duration.

| lower | scale | files in `ns3` | cold first p50 / p95 | cold build p50 | warm first p50 / p95 | warm build p50 |
|---|---|---|---|---|---|---|
| ext4 | S1 1 000 | 115 | 97.0 / 146.2 | 40.6 | 4.6 / 4.7 | 2.0 |
| ext4 | S2 5 000 | 606 | 238.2 / 287.6 | 190.4 | 12.7 / 12.8 | 9.7 |
| ext4 | S3 10 000 | 1 228 | 403.2 / 460.9 | 334.2 | 23.1 / 23.2 | 19.7 |
| ext4 | S4 25 000 | 3 081 | 963.0 / 1 034.3 | 903.9 | 55.7 / 55.9 | 51.3 |
| ext4 | S5 40 000 | 4 951 | 1 509.7 / 1 648.4 | 1 400.9 | 90.6 / 91.4 | 85.3 |
| ext4 | S6 60 000 | 7 459 | 2 273.9 / 2 403.4 | 2 185.6 | 139.6 / 140.5 | 133.2 |
| btrfs | S1 | 115 | 48.3 / 88.1 | 3.9 | 5.5 / 5.6 | 2.9 |
| btrfs | S2 | 606 | 76.1 / 126.5 | 18.6 | 17.1 / 17.2 | 14.1 |
| btrfs | S3 | 1 228 | 91.3 / 132.6 | 38.0 | 32.2 / 32.3 | 28.9 |
| btrfs | S4 | 3 081 | 162.2 / 203.3 | 96.6 | 77.4 / 78.6 | 73.4 |
| btrfs | S5 | 4 951 | 226.5 / 268.7 | 159.2 | 125.9 / 127.3 | 121.0 |
| btrfs | S6 | 7 459 | 308.1 / 335.3 | 242.5 | 191.5 / 192.8 | 185.4 |
| XFS | S1 | 115 | 77.0 / 131.7 | 21.5 | 4.1 / 4.4 | 1.5 |
| XFS | S2 | 606 | 156.8 / 199.0 | 101.0 | 10.6 / 10.7 | 7.6 |
| XFS | S3 | 1 228 | 238.5 / 287.9 | 184.6 | 18.9 / 19.0 | 15.6 |
| XFS | S4 | 3 081 | 494.9 / 523.2 | 442.2 | 43.9 / 44.2 | 39.9 |
| XFS | S5 | 4 951 | 829.5 / 869.5 | 762.3 | 70.3 / 70.6 | 65.4 |
| XFS | S6 | 7 459 | 1 228.1 / 1 280.1 | 1 165.5 | 107.3 / 107.9 | 101.2 |

Readings:

- The build grows about linearly with the domain's files on every lower, cold and warm.
- Warm, the build costs about 18 µs per file on ext4, 14 µs on XFS and 25 µs on btrfs.
- Cold, the build is dominated by reading the lower from disk: ext4 about 290 µs per file at S6,
  XFS about 155 µs, btrfs about 33 µs. btrfs's cold build is close to its warm one; why the three
  lowers differ this much cold (inode and extended attribute layout on disk) was not
  investigated in this series.
- The mount takes about 3.3 ms warm and 275 to 330 ms cold on every lower and scale, so the cold
  mount cost does not depend on the dataset's size. Its source was not investigated here.
- The ext4 S1 dataset was made in an earlier smoke run, so its W1 time is not in `dataset.txt`.

**Persistence rule (ADR-0045).** The worst cold first `QUERY2` at S6 is ext4's: p95 2 403.4 ms,
below the 10 s threshold. M4-S (above) shows the default 128 MiB budget 28 % used by the whole
S6 profile-8 index, with no refusal. Neither condition holds: index persistence stays under
"depends on validation", and no format ADR is opened.

## M4-Q against SQLite and the user-space index: trial and launch (2026-12-01)

Trial of `bench/m4-query.sh` on ext4, scale 1 000, profile 8, 2 repetitions of 5 calls, in a
separate directory removed afterwards: the data set was created in 11 s, the three `v2-dom`
shapes gave the same counts on all five systems (3, 3, 39) and the same paths on the layer and
`udx`, and every recorded call of the two ordered `v2-recent` shapes returned the same count on all
five systems (20 and 3). The equivalence check compares counts and, for layer and `udx`, paths; it
does not compare the order of the ordered answers, which the report states.

The full series started at 17:28 BRT: ext4, btrfs and XFS, profiles 6, 8 and 16, scale S6
(60 000), 30 repetitions of 50 calls, the five systems rotated each repetition.

## M4-Q results: `QUERY2` against SQLite and the user-space index (2026-12-01)

`bench/m4-query.sh`, scale S6 (60 000), profiles 6, 8 and 16, ext4, btrfs and XFS, 30
repetitions of 50 calls, module at main 6c8f24f, Mac mini on bare metal, 17:28 to 18:56 BRT.
Every run's equivalence check passed: on profile 8 the three `v2-dom` shapes returned 253, 253
and 3 030 results in every system, and the layer and `udx` returned the same paths. Analysis with
`bench/compare.py`, layer (as uid 1001) against each other system, per shape, on each run's 30
per-repetition medians; every one of the 180 comparisons below is "differs" (interval excluding
zero, p < 0.05).

p50 in µs, profile 8 (`v2-dom`: Q1 `namespace AND agent`, Q2 `agent` within the domain, Q3
`kind = note`; `v2-recent`: the 20 most recent `kind = note` and `agent = a07`, ordered by
`created`):

| lower | shape | layer | SQLite default | SQLite 256 MiB cache | SQLite 256 MiB mmap | `udx` |
|---|---|---|---|---|---|---|
| ext4 | dom Q1 | 156.1 | 693.0 | 271.4 | 269.6 | 9 417.3 |
| ext4 | dom Q2 | 95.5 | 256.1 | 247.9 | 253.7 | 344.7 |
| ext4 | dom Q3 | 1 040.3 | 5 893.3 | 3 283.3 | 3 373.8 | 3 196.6 |
| ext4 | recent Q1 | 29.2 | 59.0 | 58.8 | 59.9 | 5 841.9 |
| ext4 | recent Q2 | 142.3 | 379.5 | 383.1 | 394.6 | 647.2 |
| btrfs | dom Q1 | 140.6 | 667.0 | 271.9 | 270.6 | 9 659.9 |
| btrfs | dom Q2 | 96.7 | 255.8 | 248.0 | 253.1 | 343.3 |
| btrfs | dom Q3 | 986.9 | 5 680.5 | 3 199.6 | 3 298.2 | 3 194.6 |
| btrfs | recent Q1 | 27.1 | 58.9 | 59.1 | 59.7 | 5 811.2 |
| btrfs | recent Q2 | 116.8 | 374.4 | 379.2 | 384.7 | 637.2 |
| XFS | dom Q1 | 146.9 | 561.2 | 264.7 | 265.2 | 9 791.8 |
| XFS | dom Q2 | 95.1 | 247.7 | 242.7 | 248.1 | 352.1 |
| XFS | dom Q3 | 998.2 | 6 324.5 | 3 661.7 | 3 702.3 | 4 510.9 |
| XFS | recent Q1 | 26.3 | 60.7 | 60.5 | 61.0 | 6 150.7 |
| XFS | recent Q2 | 116.3 | 375.8 | 376.8 | 392.4 | 657.8 |

Readings:

- On every lower, profile and shape, `QUERY2` answered faster than SQLite in each of the three
  settings and faster than `udx`. Against the best SQLite setting the layer took 0.27 to 0.58 of
  its time at profile 8 (0.27 to 0.32 on Q3, the largest answer).
- Profiles 6 and 16 give the same ordering. The layer's Q1 grows with the profile (129, 156,
  187 µs on ext4), as do `udx`'s; SQLite's flat table does not.
- SQLite's default setting: Q1 and Q2 run the same SQL statement (the flat table has no domain),
  yet Q1 costs about 2.7 times Q2 in the default setting and the same as Q2 with the larger cache
  or mmap. Each round runs Q1 right after Q3, the largest answer; that is consistent with Q3
  evicting the default page cache (about 2 MiB) before Q1, but it was not verified.
- `udx` is slowest on the multi-term and ordered shapes (9 to 10 ms on Q1, 6 to 7.5 ms on the
  ordered Q1): its schema keeps one row per attribute, and its SQL (`udx-dom.sql` in the
  evidence) joins one such row per term and per ordering key; it is the user-space baseline of
  journal 0094, not a tuned design.
- The equivalence check compares counts and, for layer and `udx`, paths; for the ordered shapes
  it compares counts only.

The projection rule of ADR-0045 (does reading the results' attributes take at least as long as
the query, at profile 8 on `namespace AND agent`) needs a measurement these series do not make.
`bench/readcost.c` gained `--term` (files from the shape's terms, not "NAME exists") and a
`pattrs` timing (attributes read by path, without opening the file, what a client without
projection does), and `bench/m4-projection.sh` runs it 30 times with a fresh `insmod` on each
lower's profile-8 data set. It runs after the M4-P/W/C series.

## Projection rule: attributes of the results against the query (2026-12-01)

`bench/m4-projection.sh`, 30 repetitions with a fresh `insmod`, 50 rounds each (first discarded),
on the profile-8 S6 data set of M4-Q, `namespace = ns3 AND agent = a07` as uid 1001, 253 results
per round (7.3 typed attributes per file). Round medians, median over repetitions, in µs:

| lower | query | attributes by path (`pattrs`) | attributes on open descriptors (`attrs`) | `pattrs` / query (95 % interval) | `attrs` / query (95 % interval) |
|---|---|---|---|---|---|
| ext4 | 175.6 | 9 956.7 | 6 479.4 | 56.84 (56.26 .. 57.27) | 36.97 (36.62 .. 37.26) |
| btrfs | 181.4 | 12 296.9 | 8 130.1 | 67.70 (67.39 .. 68.14) | 44.80 (44.44 .. 44.91) |
| XFS | 158.6 | 8 703.9 | 5 353.9 | 54.68 (54.51 .. 55.21) | 33.67 (33.44 .. 33.86) |

Rule (ADR-0045): reading the results' attributes takes at least as long as the query, by a wide
margin, on every lower and with either way of reading them (both intervals far above 1). The
rule's outcome is that projection (`READ_BATCH`, ADR-0014) gets its own ADR; per ADR-0042 that
ADR builds nothing by itself. The trial on ext4 also timed the same attributes on the lower's
files without the layer (`lattrs` 6 016 µs against `attrs` 6 483 µs in that trial), so most of the
cost is the per-file extended attribute calls themselves, which is what a projection would
avoid. That comparison was not part of the 30-repetition series.

## M4-P, M4-W, M4-C: per-operation cost, device writes, concurrency (2026-12-01)

`bench/m4-perf.sh`, scale S3 (10 000), profile 8, 4 processes for W1, W2 and W4, W8 at 1, 10 and
100 processes, 30 repetitions plus a discarded warm-up, fresh `insmod` per repetition, layer and
bare lower alternating, ext4 19:00 to 19:44, btrfs to 20:31, XFS to 21:09 BRT. Layer mounted with
default options (domains on, `domain_depth=1`); the data set is one top-level directory, so one
domain.

**M4-P, layer against the bare lower** (p50 µs, bare → layer, difference with its 95 % interval;
p99 in the evidence):

| op | ext4 | btrfs | XFS |
|---|---|---|---|
| W1 create (write, attributes, fsync, rename, fsync dir) | 12 692 → 12 613, no difference | 14 119 → 14 321, +1.4 % [+0.5, +1.9] | 11 125 → 11 131, no difference |
| W2 read | 10.9 → 14.1, +29.5 % | 16.4 → 16.0, no difference | 12.3 → 15.7, +27.4 % |
| W4 attribute set | 11.7 → 14.7, +25.6 % | 14.5 → 22.6, +56.2 % | 7.7 → 10.5, +35.2 % |
| W4 attribute remove | 16.5 → 22.6, +37.4 % | 33.0 → 54.1, +64.1 % | 12.6 → 19.6, +55.5 % |

W1 is dominated by the two `fsync` calls (11 to 14 ms per file on this disk), and the layer adds
nothing measurable to it on ext4 and XFS. On the per-call operations the layer adds about 3 µs to
a read on ext4 and XFS (none detected on btrfs) and 3 to 21 µs to an attribute change, where the
index is updated.

**M4-W, bytes written to the device** (`/proc/diskstats`, after `sync`, layer / bare, 95 %
interval):

| lower | W1 (bare / layer MiB) | W1 ratio | W4 (bare / layer MiB) | W4 ratio |
|---|---|---|---|---|
| ext4 | 535.6 / 532.3 | 0.997 (0.990 .. 1.012) | 83.3 / 83.3 | 1.000 (1.000 .. 1.000) |
| btrfs | 1 540.9 / 1 622.5 | 1.052 (1.049 .. 1.055) | 47.2 / 46.2 | 0.967 (0.958 .. 0.994) |
| XFS | 230.8 / 230.5 | 0.991 (0.968 .. 1.034) | 4.4 / 4.5 | 1.000 (0.999 .. 1.003) |

The layer writes nothing of its own (the index lives in memory), so on ext4 and XFS the bytes
are the lower's. On btrfs W1 writes 5.2 % more through the layer; the cause was not investigated.

**M4-C, W8 at 1, 10 and 100 processes.** W8 picks per memory a read (70 %), an attribute update
(20 %) or, on the layer, one v1 `QUERY` over the whole mount (10 %); on the bare lower, with no
query, that share goes to updates (W8's design), so the two mixes differ and the comparison is per
operation. Q7 of `bench/queries-w3.txt` (`score` between 250 and 750) matches more than 4 096 of
the 10 000 files, so it always returns `EOVERFLOW` and has no latency; the other eight shapes do.

p50 µs at 1 → 100 processes (ext4; btrfs and XFS behave the same, in the evidence):

| op | bare lower | layer |
|---|---|---|
| read | 11.2 → 15.8 | 14.2 → 21.0 |
| attribute set | 7.3 → 13.5 | 18.2 → 10 413.6 |
| attribute remove | 18.7 → 29.4 | 33.2 → 67.7 |
| query Q1 (`kind = note`) | — | 9 937.7 → 237 667.5 |

At 10 processes the layer's attribute set is already 488 µs at p50 (bare 12.3 µs), and at 100 its
p99 is 33.6 ms. Reads scale like the bare lower's. The layer has one index lock per mount, an
rwsem (`ix->lock` in `layer/index.c`): a query holds it for reading over each chunk of up to 256
candidates, and every attribute change takes it for writing. The attribute-set delay is
consistent with writers waiting behind the queries' read sections, but these numbers alone do
not separate that from 100 processes sharing 8 hardware threads with queries of about 10 ms of CPU
each.

Exploratory run to separate the two (`--w8-queries 0`: the layer's W8 without queries, the same
mix as the bare lower's; ext4, 10 repetitions, 21:20 to 21:39 BRT, fewer than the 30 the method
asks for). p50 µs, bare → layer:

| processes | read | attribute set | attribute remove |
|---|---|---|---|
| 1 | 11.2 → 14.1 | 7.3 → 10.9 | 18.6 → 24.9 |
| 10 | 15.0 → 20.1 | 12.4 → 18.2 | 29.3 → 40.2 |
| 100 | 15.9 → 21.1 | 13.5 → 19.6 | 29.1 → 39.1 |

Without queries the layer's overhead stays the same from 1 to 100 processes (about +25 to +48 %
on these calls), and no attribute-set p99 is above 31 µs. The milliseconds of the main series come
from the queries: an attribute change waits for the index lock while whole-mount v1 queries,
each walking thousands of entries in chunks, hold it for reading. This is the contention cost the
report states for a mixed load with long queries; QUERY2 on a domain walks one domain's partition,
but takes the same lock, and was not measured under this mix. Shortening the read sections (or a
finer lock) would be a kernel change for its own ADR, not part of this campaign.

## Ordering check on Debian 7.3.4 and Ubuntu 7.0 (ADR-0045 decision 4): harness and launch

`vm/m4-order-host.sh` and `vm/m4-order-guest.sh`. The guest boots the distribution's own kernel
under virtme-ng with KVM (4 CPUs, 8 GiB), and its root is the userland of the `vm/Dockerfile`
image that carries that kernel, its headers and the compiler its headers need (sid for 7.3.4,
Ubuntu 26.04 for 7.0.0-43, the images `make vm-test` already uses). The image is unpacked into
the run directory as the host user, the guest writes only to overlays and to the run directory,
and the host's root and `/lib/modules` are not touched. The lower is an 8 GiB ext4 file attached
as a disk. The guest builds the module and the tools for its kernel and runs `bench/m4-query.sh`
unchanged.

Alternatives set aside: the `make vm-test` guest (an initramfs with 64 MiB lowers, 2 CPUs and no
user-space index tools) would have needed its disks, memory and staging changed; installing the
two kernels' packages on the host would have changed its boot configuration.

Trial on 7.3.4, scale 1 000, one repetition (22:16 to 22:20 BRT): the module and the tools built,
the equivalence check passed (3, 3 and 39 results on all five systems). W1 inside the guest is
slow, 0.18 s (layer) to 0.36 s (bare) per file at p50, since every `fsync` reaches the host's
file; at S6 each kernel's data set takes about 3 hours to write, which is outside what is
measured (W3 reads a data set at rest). Both kernels, profile 8, S6, 7 repetitions, started at
22:20 BRT, one after the other.

## Ordering check: results

- Debian 7.3.4: 22:20 BRT on 2026-12-01 to 00:08 BRT on 2026-12-02. The run finished, and the
  equivalence check passed on all three shapes.
- Ubuntu 7.0.0-43: the first attempt stopped at once with "has no kernel 7.0.0-43-generic with
  headers". The image's `/lib/modules/7.0.0-43-generic/build` is an absolute link, which the
  host script then resolved on the host instead of inside the unpacked root. The host script
  now resolves it inside the root. Rerun from 11:14 to 12:58 BRT on 2026-12-02.
  - The guest's `bench/m4-query.sh` completed. `M4Q_DONE` is in `m4q.log`, all 7 repetitions of
    the five systems are present, and the equivalence check passed on all three shapes.
  - Two things went wrong at the end. The guest's console reached the host empty, and
    virtme-ng returned 255 four seconds after `M4Q_DONE`. Neither the cause of the 255 nor the
    step that raised it (the `umount` of the lower, or the guest's exit) was found.
  - The guest script now also writes its final line to `/out/status`, and the host script
    accepts either source.
- Analysis: `bench/compare.py`, the layer against each of the four other systems, on `v2-dom`
  and `v2-recent`, with p50 and p95 per shape. That makes 40 comparisons per kernel, all with
  fewer than 30 repetitions.
  - Debian: 39 "differs", all with the layer faster. The one "no difference" is Q1 p95 against
    SQLite with a 256 MiB cache (471 against 590 µs; interval −10 .. +67 %).
  - Ubuntu: 40 "differs", all with the layer faster.
  - Neither kernel has a comparison where the layer is slower.

Layer p50 (Debian / Ubuntu): Q1 195 / 207 µs, Q2 110 / 108 µs, Q3 1 162 / 1 168 µs, the 20 most
recent notes 69 / 76 µs, and the 20 most recent of an agent 363 / 346 µs. The best other system
per shape is in journal 0317.

## Note, 2026-12-02: `sqlclient --pragma` replaced by `--setting`

- **The alert.** CodeQL on pull request #226 raised `cpp/sql-injection` on `bench/sqlclient.c`.
  The `--pragma` option this campaign added passed its command-line argument to
  `sqlite3_exec()`.
- **The fix.** The option is now `--setting default|cache|mmap`, which picks one of three PRAGMA
  statements fixed in the source. `bench/m4-query.sh` passes the setting name.
- **Effect on the measurements.** None. The three statements are the ones the M4-Q and ordering
  series ran: `query_only=1`, `cache_size=-262144` and `mmap_size=268435456`.
- **Checks.** On the test host:
  - `make lint` passed;
  - `bench-tools` built with gcc and clang;
  - each setting ran against a small database, and a free-form value was refused (exit status 64);
  - `make bench-smoke` passed under ASan/UBSan with no sanitizer report.

The other open CodeQL alert, `cpp/cleartext-storage-file` in `tools/workspace.h`, has been open
on `main` since 2026-11-21 and is not from this branch.

## Next step

The report (journal 0317). The benchmark plan's smallest profile is "3", which
`bench/gen` reads as 6 (its six fixed attributes, as its header says); the campaign uses profiles
6, 8 and 16.
