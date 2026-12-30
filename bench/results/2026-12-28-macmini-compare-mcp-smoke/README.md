# Smoke of the comparison harness, phase 1 (ADR-0061, journal 0379)

**Exploratory: a smoke of the harness, not a comparison.** One repetition per system, S1 (1 000
files, bench/gen seed 1, profile 8), in a virtme-ng guest (Linux 7.3.4-virtme, 4 vCPUs, 6 GB, a
fresh ext4 disk) on the dedicated test host, CPU frequency not held, run on 2026-12-28 with the
module and harness of branch `claudiofp/compare-harness-phase1`:

```sh
CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3 --gate report" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 OUT floor moobfs
```

| File | What it is |
| --- | --- |
| `floor-judgement.json`, `moobfs-judgement.json` | `judge.py`'s summary of each run: leaks, misses, windows, latency per operation, resources, gate count |
| `moobfs-gate-differences.txt` | the correctness gate's differences from the floor, per query shape and domain (320 of 308 queries × 8 users) |

The raw records (agents' calls, probes, mutation log, readability samples, resource samples)
stayed on the test host and are not published: a smoke does not go to the evidence release.
How to read the files: `bench/compare-mcp/README.md`; what they show: journal 0379.

## Dated note, 2026-12-30: the judge's window rule changed (journal 0397)

`bench/compare-mcp/judge.py` now leaves out of a window every probe, and every agent's call,
that ended after the file's next change started, and counts them as `straddling`; until then a
probe that started before the next change and returned after it could stretch a revocation
window up to that change (seen in the memory-framework runs of journal 0395). The summaries
here are kept as the judge of their day computed them. Judged again, no revocation window can
grow, and a zero stays zero; the non-zero ones and the censored grant and freshness counts may
change. Not recomputed: the raw run directories, with their probes, stayed on the test host and
are not published.

Dated note, 2026-12-30 (journal 0397): judged again with the new judge from the raw run
directories still on the test host (the runs of this README, matched by their calls, probes and
mutations): every number of `floor-judgement.json` and `moobfs-judgement.json` is unchanged; no
probe straddled a file's next change in either run.
