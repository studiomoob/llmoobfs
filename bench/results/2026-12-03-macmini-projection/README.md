# Projection measurement (ADR-0046, decision 2), 2026-12-03

The query with projected values (`QUERY3`), measured against the query plus `getxattr` by path of
the same names. The measurement is described in
[journal 0318](../../../docs/history/0318-projection.md).

- **Driver and arguments.** `bench/m4-projection.sh --proj kind,created,score,pinned` on the
  test host of journal 0042: a Mac mini with an Intel Core i7-2635QM, Debian 13 on bare metal,
  kernel 6.12.111, the CPU frequency held by `bench/cpu-freq.sh`.
- **Module and data.** Module and tools at commit `50dff11` (branch
  `claudiofp/b48-projection`). The data set is M4-Q's: profile 8, S6, seed 1, domain `ns3`,
  agent `a07`, 253 results, queried as uid 1001.
- **Repetitions.** 30, each with a fresh `insmod`, plus a discarded warm-up (`warmup/`). Each
  repetition is 50 rounds of `bench/readcost`.

## What `readcost` times per round

- `query`: the `QUERY2`.
- `qproj`: the same query as `QUERY3`, with the four values.
- `pnames`: `getxattr` by path of the same four names, for each result.
- `pattrs` and `attrs`: every attribute, as in M4.

In its first round, `readcost` checks every projected value against `getxattr`.

## Files

| Path | What |
| --- | --- |
| `<fs>/rep<r>.txt` | `readcost`'s output, one per repetition |
| `<fs>/summary.txt` | medians and 95 % bootstrap intervals of `qproj / query` and `(query + pnames) / qproj` |
| `<fs>/environment.txt`, `<fs>/runs.txt`, `<fs>/driver.log` | host state, per-repetition lines, the driver's log |
| `<fs>.log`, `status` | the run's logs |
| `trial-ext4/` | the trial before the run: one repetition of 20 rounds, not part of the result |

No raw records exist beyond these files: `readcost` prints medians, not per-call records.
