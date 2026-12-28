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
