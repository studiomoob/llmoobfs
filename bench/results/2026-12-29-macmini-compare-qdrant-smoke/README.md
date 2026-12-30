# Smoke of the Qdrant back end, phase 4 of the comparison harness (ADR-0061, journal 0391)

**Exploratory: a smoke of the harness's `qdrant` back end, not a comparison.** One repetition per
system and series, S1 (1 000 files, bench/gen seed 1, profile 8), in a virtme-ng guest (Linux
7.3.4-virtme with `CONFIG_FANOTIFY=y`, the tree of journal 0388 used read-only; 4 vCPUs, 6 GB, a
fresh ext4 disk; Qdrant's storage on the guest's `/tmp`, not the disk) on the dedicated test
host, CPU frequency not held, run on 2026-12-29 with the harness of branch
`claudiofp/compare-phase4-qdrant` at `07e37ea4`. Qdrant 1.21.0: the server binary of the official
image `qdrant/qdrant@sha256:2cbc4543e574deb7df55e41eea0acfe577765ed5c3eebd850e9b6000466aeb23`
(binary SHA-256 `ca3c12b7f395853cbd44375c5cb7193333de5547ad7e1e9d56d138bf616400d9`), copied out
of the image on the host and run inside the guest on 127.0.0.1:

```sh
CMCP_QDRANT=PATH/qdrant CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3 \
    --overlay contract" sh bench/compare-mcp/host-smoke.sh KDIR OUT floor qdrant
# then the same with --overlay realistic
```

| File | What it is |
| --- | --- |
| `contract-*-judgement.json`, `realistic-*-judgement.json` | `judge.py`'s summary of each run (floor, qdrant): leaks, misses, windows, latency per operation, resources, gate count |
| `*-qdrant-backend.json` | the back end's counters: the sync agent's events, batches, deletes, upserts, overflows, rescans, initial scan, requests to Qdrant; the broker's connections; Qdrant's version, environment (the API key elided) and start time |
| `first-run-gate-differences.txt` | the correctness gate's differences in the first guest run (harness at `a9d529bf`), 17 and 21 answers to Q3 one file short, before the fix that the second run carries |

The raw records stayed on the test host and are not published: a smoke does not go to the
evidence release. How to read the files: `bench/compare-mcp/README.md`; what they show: journal
0391.
