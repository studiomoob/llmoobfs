# M4 final campaign (ADR-0045), 2026-12-01 and 2026-12-02

These are the text artifacts of the series that answer M4. The report is
[journal 0317](../../../docs/history/0317-m4-final-report.md); the harness, the trials and the
full tables are in [journal 0316](../../../docs/history/0316-m4-harness.md).

- **Host and modules.** Every series ran on the test host of journal 0042: a Mac mini with an
  Intel Core i7-2635QM, Debian 13, kernel 6.12.111, and the CPU frequency held by
  `bench/cpu-freq.sh`. The lowers are ext4, btrfs and XFS on three partitions of one disk.
  The module is `main` at `6c8f24f`. The tools are those of branch `claudiofp/b47-m4`. Each
  series' `environment.txt` gives the commit it ran.
- **Repetitions.** 30, with a fresh `insmod` per repetition and a discarded warm-up. Two
  exceptions: `r6-noq` has 10 (exploratory) and `r7` has 7 (exploratory).

| Directory | Series | Driver | Journal 0316 section |
| --- | --- | --- | --- |
| `r1/m4a`, `r1-analysis/m4a-*` | M4-A: a domain in per-result-check fallback against the homogeneous domain, S6 ext4 | `bench/m4-authz.sh` | M4-A, first full series |
| `r1/m4s`, `r1-analysis/m4s-*` | M4-S: index memory and the budget, S6 ext4 | `bench/m4-saturation.sh` | M4-S, first full series |
| `r1/m4q-batch` | `QUERY2_BATCH` against the same requests one by one | `bench/m4-batch.sh` | M4-Q, the batch; first full series |
| `r2/<fs>-s<scale>` | M4-B: mount and first-query build, S1 to S6, three lowers | `bench/m4-build.sh` | M4-B |
| `r3/<fs>-p<profile>`, `r3-analysis` | M4-Q: W3 against SQLite (three settings) and `udx`, S6, profiles 6, 8 and 16 | `bench/m4-query.sh` | M4-Q results |
| `r4/<fs>`, `r4-analysis` | M4-P, M4-W and M4-C: W1, W2, W4 and W8 at 1, 10 and 100 processes, layer against the bare lower, S3 | `bench/m4-perf.sh` | M4-P, M4-W, M4-C |
| `r5/<fs>` | Projection rule: query against the attribute reads of its results, S6 profile 8 | `bench/m4-projection.sh` | Projection rule |
| `r6-noq`, `r6-noq-analysis` | W8 without queries, ext4, 10 repetitions (exploratory) | `bench/m4-perf.sh --w8-queries 0` | M4-P, M4-W, M4-C |
| `r7/<kernel>`, `r7-analysis` | Ordering check in KVM guests: Debian 7.3.4 and Ubuntu 7.0.0-43, W3 profile 8 S6 ext4, 7 repetitions (exploratory) | `vm/m4-order-host.sh` | Ordering check |

Each series directory holds the following files:

- `environment.txt`: host, commit, module hash, CPU frequency state and load.
- `runs.txt`: one line per repetition, with its order and the CPU frequency.
- `driver.log`: the driver's log.
- Where the series has them: `equivalence.txt` (same counts or paths on every system), the
  query files, and the summaries `summary.txt`, `writes.txt` and `queries.txt`.

The `*-analysis` directories hold the `bench/compare.py` outputs (`compare.csv`) that the
journals quote. In `r3-analysis` and `r7-analysis`, A is the layer and B is the system named by
the directory. In `r4-analysis`, A is the left-hand name of `<a>-vs-<b>`. `compare.csv` was not
kept for every combination the journals did not quote; `bench/compare.py` regenerates any of
them from the raw records.

**Left out of Git.** These are in the raw archive `2026-12-01-macmini-m4-raw.tgz` on the
`bench-evidence` release (size and SHA-256 in
[`../../evidence-release.md`](../../evidence-release.md)):

- the per-call records (`*.rec`);
- the data set manifests;
- the per-repetition `/proc/diskstats` snapshots of M4-W;
- the `ecdf.csv` files;
- the per-path equivalence lists (`eq.layer`, `eq.udx`).

The archive holds the same `r1` to `r7` and `r1-analysis` trees with everything in them. It
does not hold the bench data sets or the SQLite databases. `bench/gen` (seed 1) and the drivers
recreate them.
