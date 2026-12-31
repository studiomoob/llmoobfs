# ai-memory option C with the sidecar reading the audit log, smoke of 2026-12-31 (journal 0409)

**Exploratory**: one repetition per series, no claimed difference. **Not ADR-0061 §7's
method.** The rerun that the maintainer's decision of 2026-12-31 asked for: the grant sidecar
reads only what changed, from ai-memory's audit log (`grant_source: audit`), and its lag and
option C's revocation window are compared with the runs of
[`2026-12-31-macmini-aimemory-harness-smoke`](../2026-12-31-macmini-aimemory-harness-smoke/README.md),
whose sidecar read every grant each poll (`listing`). Option C's revocation window is measured
by `aimemory-moobfs-inproc` (the maintainer's decision of 2026-12-31), so only that system ran.

Conditions as in that directory except the grant source: two virtme-ng guests (kernel 7.3.4,
4 CPUs, 6 GiB), one per series, on CPUs 0 to 3 of the test host under its shared VM lock (taken
at 11:31, released at 11:42 Brasília time), an ext4 disk image; `host-smoke.sh` with
`CMCP_ARGS="--scale S1 --agents 8 --rate 5 --mut-rate 1 --duration 60 --probe-period-ms 10
--probe-window-s 2 --overlay contract|realistic --aim-grant-source audit"`, system
`aimemory-moobfs-inproc`; the tree was the branch `claudiofp/aimemory-harness` at `2ffb707d`
(no `layer/` change from `main` `d3c0826e`); ai-memory v3.8.4's release binary, embeddings
`none`, one mutation a second; the sidecar's period 50 ms.

## Results, losses first

| | contract, `listing` | contract, `audit` | realistic, `listing` | realistic, `audit` |
| --- | --- | --- | --- | --- |
| Revocation window, median / max (ms, 74 pairs) | 50.7 / 60.9 | **78.2 / 100.8** | 50.6 / 64.3 | **68.7 / 81.2** |
| First probe after a revocation, median (ms) | 18.3 | 37.1 | 23.2 | 27.7 |
| Sidecar lag after the membership revocation (ms, one event) | 63 | **108** | 69 | **84** |
| Leaks / misses by ai-memory's grants | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Gate differences; kernel vs grants (before / after) | 0; 0 / 0 | 0; 0 / 0 | 0; 0 / 0 | 0; 0 / 0 |
| Sidecar polls | 1758 | 1363 | 1361 | 1356 |

- **Reading the audit log did not shorten the window in this run; it was longer**, by about
  28 ms (contract) and 18 ms (realistic) at the median. One repetition and one membership
  revocation per series cannot separate the source's cost from the guest's load: the first
  probe after a revocation also came later (37 against 18 ms in contract), which points at least
  in part at the probes' own lateness, not the sidecar. Not established either way.
- **For the campaign** (the maintainer's decision of 2026-12-31, after this rerun): the campaign runs both sources several times, alternated (`listing`, `audit`, `listing`,
  `audit`, ...), on the same guest settings, so that the source's own cost is separated from the
  guest's load; `listing` stays the default until those numbers show a gain for `audit`. The idle poll now asks for the newest row only (`limit=1`); these runs, at
  `2ffb707d`, asked for 50.
- What the audit source costs per poll is measured outside the guest (journal 0409): against
  the real server with S0 seeded, an idle poll took 3.0 ms against 2.0 ms for the whole listing
  of seven projects, and a poll that finds a change 12.5 to 13.6 ms (two to three requests).
  Each idle poll asks for the newest 50 rows and keeps none; asking for the newest row only, and
  paging when it is new, would make it lighter (not done; an open question).
- The sidecar counters: one whole listing (the first poll), one project read (the membership
  revocation of `team`), 35 and 23 audit rows read as new (mostly page writes), no poll error;
  8 ACL changes, 478 and 458 pages mirrored, as with `listing`.
- Item grants have no realization in ai-memory (inexpressible events: 15 and 36); the full
  policy's leaks and misses (59/0 and 156/57) are the scenario's, as in the earlier runs.
- No BUG, WARNING or Oops in the guests' consoles.

## Files

`aimemory-moobfs-inproc-<series>-{run,judgement,policy-judgement,gate,lag}.json`, as in the
earlier directory; `run.json` records `sidecar_grant_source: audit` and the sidecar's
counters. The full run directories stay on the test host under `~/h-aimem/s2-*`.
