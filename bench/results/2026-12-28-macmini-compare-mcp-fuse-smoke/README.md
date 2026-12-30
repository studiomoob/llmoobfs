# Smoke of the comparison harness, phase 3: the FUSE back ends (ADR-0061, journal 0389)

**Exploratory: a smoke of the harness, not a comparison, and run before E10's outside review of
the FUSE opponent** (the maintainer's decision, ADR-0061 §12.2). One repetition per system and
series, S1 (1 000 files, bench/gen seed 1, profile 8), in a virtme-ng guest (Linux
7.3.4-virtme, 4 vCPUs, 6 GB, a fresh ext4 disk) on the dedicated test host, CPU frequency not
held, run on 2026-12-28 with branch `claudiofp/compare-phase3-fuse` at `8bcc5dc6`, libfuse
3.18.3 built by `bench/e10/libfuse-build.sh` and `bench/e10/e10fs` built by
`bench/e10/build.sh`:

```sh
E10FS=BUILD/e10fs LIBFUSE_LIB=PREFIX/lib CMCP_TIMEOUT=900 \
CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3 --overlay contract" \
    sh bench/compare-mcp/host-smoke.sh ~/e13/kcache/linux-7.3.4 OUT fuse-kernel fuse-user
# and the same with --overlay realistic
```

| File | What it is |
| --- | --- |
| `contract-fuse-kernel-judgement.json`, `contract-fuse-user-judgement.json` | `judge.py`'s summary of each run of the contract (main) series: leaks, misses, windows, latency per operation, resources, gate count |
| `realistic-fuse-kernel-judgement.json`, `realistic-fuse-user-judgement.json` | the same for the realistic series |
| `daemons.txt` | per run: query channel, transport, `fuse.enable_uring`, where the mutator worked, and each daemon's start lines, thread count and the libfuse the loader mapped |

The raw records (agents' calls, probes, mutation log, readability samples, resource samples,
the daemons' output) stayed on the test host and are not published: a smoke does not go to the
evidence release. How to read the files: `bench/compare-mcp/README.md`; what they show:
journal 0389.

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
