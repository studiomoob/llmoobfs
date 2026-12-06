# A query yields the index lock, before and after, 2026-12-06

W8 of M4-C (`bench/m4-perf.sh`, journal 0316) run twice in one session: once with the module of
`main` and once with the change of ADR-0048. The measurement and its decision rule are described
in [journal 0321](../../../docs/history/0321-index-lock-under-mixed-load.md).

- **Host.** The test host of journal 0042: a Mac mini with an Intel Core i7-2635QM, Debian 13 on
  bare metal, kernel 6.12.111, the CPU frequency held by `bench/cpu-freq.sh`.
- **Modules.** `w8-main`: `main` at `95a61be` (module hash prefix `e1b719e8`). `w8-b51`: the
  same tree with the change of the branch `claudiofp/b51-index-lock` applied (`fc60d1a2`). Both
  series used the tools of `95a61be`, so `environment.txt` gives that commit for both; the module
  hash tells them apart. The main series ran first (08:32 to 09:16 Brasília time), then the
  changed one (09:16 to 10:00).
- **Data.** ext4 lower, bench/gen S3 (10 000 files), profile 8, seed 1. W8 issues whole-mount v1
  queries (`queries.txt`, the W3 shapes) as 10 % of its operations, at 1, 10 and 100 processes.
- **Repetitions.** 30 per series, each with a fresh `insmod`, the layer and the bare lower in
  alternating order, plus a discarded warm-up. Every series also ran W1, W2 and W4, which this
  campaign does not analyse.
- **Q7 and Q8.** Q7 (`score` between 250 and 750) matches more than 4 096 files, so it always
  returns `EOVERFLOW` and has no latency, as in journal 0316. Q8 names `tag1`, which profile 8 does not generate, so
  its answer is empty.

## Files

| Path | What |
| --- | --- |
| `w8-<module>/environment.txt`, `runs.txt`, `driver.log`, `queries.txt`, `writes.txt` | the driver's records |
| `analysis/layer-c<n>-main-vs-b51.txt`, `analysis/layer-c<n>-main-vs-b51/compare.csv` | the layer at `<n>` processes, `main` (A) against the change (B) |
| `analysis/plain-vs-layer-b51-c100/compare.csv` | the change at 100 processes, the bare lower (A) against the layer (B) |

**Left out of Git.** The per-call records (`*.rec`), the generated manifest (`manifest.txt`,
1.9 MB, reproducible from the seed) and the `ecdf.csv` files are in the raw archive
`2026-12-06-macmini-index-lock-raw.tgz` (91 871 433 bytes, SHA-256
`3c5187e3a0a0bf4c37c6eac5b85efeb2b0b0a2fc3d4331a00edbe75542940d9e`), listed in
[`../../evidence-release.md`](../../evidence-release.md). It goes to its own pre-release,
`bench-evidence-2026-12-06-macmini-index-lock`, after the pull request of this batch is merged
(journal 0320).
