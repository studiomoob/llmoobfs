# Smoke of the SQL back ends, phase 2 of the comparison harness (ADR-0061, journal 0388)

**Exploratory: a smoke of the harness's `sql-root` and `sql-user` back ends, not a comparison.**
One repetition per system and series, S1 (1 000 files, bench/gen seed 1, profile 8), in a
virtme-ng guest (Linux 7.3.4-virtme with `CONFIG_FANOTIFY=y`, 4 vCPUs, 6 GB, a fresh ext4 disk;
the indexes on the guest's `/tmp`, an overlayfs, not the disk) on the dedicated test host, CPU
frequency not held, run on 2026-12-28 with the harness of branch
`claudiofp/compare-phase2-sql` at `534b4ae7`:

```sh
CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3 --overlay contract" \
    sh bench/compare-mcp/host-smoke.sh KDIR OUT floor sql-root sql-user
# then the same with --overlay realistic
```

| File | What it is |
| --- | --- |
| `contract-*-judgement.json`, `realistic-*-judgement.json` | `judge.py`'s summary of each run (floor, sql-root, sql-user): leaks, misses, windows, latency per operation, resources, gate count |
| `*-sql-*-backend.json` | the daemons' counters: events, batches, overflows, rescans, initial scan, watches; the inotify limits; whether the indexes were on another filesystem than the lower |

The raw records stayed on the test host and are not published: a smoke does not go to the
evidence release. How to read the files: `bench/compare-mcp/README.md`; what they show: journal
0388.
