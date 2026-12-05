# Fallback chunk correction, before and after, 2026-12-05

M4-A (`bench/m4-authz.sh`, journal 0316) run twice in one session: once with the module of
`main` and once with the corrected module. The measurement is described in
[journal 0319](../../../docs/history/0319-fallback-chunk.md).

- **Host.** The test host of journal 0042: a Mac mini with an Intel Core i7-2635QM, Debian 13 on
  bare metal, kernel 6.12.111, the CPU frequency held by `bench/cpu-freq.sh`.
- **Modules.** `m4a-main`: `main` at `255aa55` (module hash prefix `367344d1`). `m4a-b49`: the
  same tree with the change of commit `d3aa03a` applied (`e1b719e8`). Both series used the tools
  of `255aa55`, so `environment.txt` gives that commit for both; the module hash tells them
  apart. The main series ran first (07:50 to 07:51 Brasília time), then the corrected one
  (07:51 to 07:52).
- **Data.** ext4 lower, bench/gen S6 (60 000 files), profile 8, seed 1, domain `ns3`, queried as
  uid 1001.
- **Repetitions.** 30 per series, each with a fresh `insmod`, both modes per repetition in
  alternating order, plus a discarded warm-up.
- **Answers.** In each of the 60 repetitions the inodes of the first shape were the same in both
  modes (`equivalence.txt`).

## Files

| Path | What |
| --- | --- |
| `m4a-<module>/environment.txt`, `runs.txt`, `driver.log`, `equivalence.txt`, `q-*.txt` | the driver's records |
| `analysis/fb-main-vs-b49-<shape>.txt` | fallback mode, main (A) against the correction (B) |
| `analysis/b49-hom-vs-fb-<shape>.txt` | the correction, homogeneous (A) against fallback (B) |
| `analysis/hom-main-vs-b49-<shape>.txt` | homogeneous mode, main (A) against the correction (B) |
| `analysis/*/compare.csv` | the same comparisons as `bench/compare.py` writes them |

**Left out of Git.** The per-call records (`*.rec`), the `ecdf.csv` files and the per-repetition
answer lists are in the raw archive `2026-12-05-macmini-fallback-chunk-raw.tgz`
(689 615 bytes, SHA-256
`ace58672910335157f5b9032519cebdfbd5a16d81f4b8572fc48a112bbb4db42`), listed in [`../../evidence-release.md`](../../evidence-release.md)
and published in its own pre-release,
[`bench-evidence-2026-12-05-macmini-fallback-chunk`](https://github.com/studiomoob/llmoobfs/releases/download/bench-evidence-2026-12-05-macmini-fallback-chunk/2026-12-05-macmini-fallback-chunk-raw.tgz)
(journal 0320).
