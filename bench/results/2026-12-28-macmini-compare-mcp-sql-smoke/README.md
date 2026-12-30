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

## Dated note, 2026-12-30: the judge's window rule changed (journal 0397)

`bench/compare-mcp/judge.py` now leaves out of a window every probe, and every agent's call,
that ended after the file's next change started, and counts them as `straddling`; until then a
probe that started before the next change and returned after it could stretch a revocation
window up to that change (seen in the memory-framework runs of journal 0395). The summaries
here are kept as the judge of their day computed them. Judged again, no revocation window can
grow, and a zero stays zero; the non-zero ones and the censored grant and freshness counts may
change. Not recomputed: the raw run directories, with their probes, stayed on the test host and
are not published.

Dated note, 2026-12-30, later (journal 0397): these raw run directories were deleted from the
test host before they could be judged again; the numbers above stay as their day's judge
computed them.
