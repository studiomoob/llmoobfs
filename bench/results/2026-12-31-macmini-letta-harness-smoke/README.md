# Letta Code's memory in the comparison harness: smoke of 2026-12-31 (ADR-0064 §6, journal 0408)

**Exploratory: one repetition per system and series, S1, not a comparison.** The `letta-*`
systems of `bench/compare-mcp/` (journal 0408) on the test host, run on 2026-12-31 from branch
`claudiofp/letta-harness`, twice: the **in-place** series (the campaign's default write since the
maintainer's decision of 2026-12-31) at `3e7eb88b`, and the earlier **rename** series, now the
measured variant, at `8e7b329d` (each a `git archive`), under the host's shared VM lock, on
CPUs 0 to 3, through `host-smoke.sh` (one virtme-ng guest per series: Linux 7.3.4-virtme, 4
vCPUs, 6 GB, a fresh ext4 disk; the layer built from the same commit; the library from
`python/src`; CPython 3.13.5, standard library only). Letta Code itself was not run (it needs a
model) and neither was Letta Cloud: the layout and selection are journal 0399's port of
letta-code v0.34.130.

Common settings: `--scale S1 --agents 8 --rate 5 --mut-rate 2 --duration 20
--probe-period-ms 10 --probe-window-s 2 --fresh-period-ms 2 --gate report`, with
`--letta-write inplace` or `--letta-write rename`, seed 1, 60 memories per space, 7 spaces, drain 2 s. Every agent and prober is a process
of its uid; updates are probed by reading only the memory's description (on MoobFS its
attribute through the mount), every 2 ms; revocations and grants by the narrowest search, every
10 ms. On MoobFS one `letta_watch.py` per writing user ran as that user (six users in the
contract series, seven in the realistic one); the mutator wrote every create and update in
place, or by rename keeping mode and ACL. dmesg in the four guests showed no BUG, WARNING or
Oops.

### In place (the default)

| Run | Calls | Probes | Events (mutations) | Gate diff. | Leaks | Misses (refused, after a change, static) | Revoke: events, censored, max (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Straddling probes | Q2 from schedule p50 / p95 (ms) | Mutation lateness max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| plain, contract | 819 | 42 290 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 14.8 / 25.3 | 29, 0, 3.6 / 11.1 | 3 | 2.9 / 7.0 | 5 |
| plain, contract (policy) | | | | | 0 | 0 | same | same | same | | | |
| moobfs, contract | 819 | 44 155 | 36 | 0 | 0 | 6 (0, 6, 0) | 37, 0, 0 | 55, 0, 6.2 / 14.5 | 29, 0, 3.1 / 5.0 | 1 | 0.9 / 2.5 | 3 |
| moobfs, contract (policy) | | | | | 0 | 6 (0, 6, 0) | same | same | same | | | |
| plain, realistic | 819 | 52 501 | 40 | 0 | 0 | 1 (1, 1, 0) | 103, 0, 0 | 44, 6, 7.8 / 20.2 | 28, 0, 2.9 / 13.5 | 0 | 3.3 / 7.1 | 6 |
| plain, realistic (policy) | | | | | 0 | 8 (8, 8, 0) | same | same | same | | | |
| moobfs, realistic | 819 | 53 540 | 40 | 24 | 0 | 1 390 (1, 81, 1 309) | 103, 0, 0 | 44, 13, 6.3 / 14.1 | 28, 0, 2.7 / 6.9 | 0 | 0.9 / 1.9 | 7 |
| moobfs, realistic (policy) | | | | | 0 | 1 397 (8, 88, 1 309) | same | same | same | | | |

Watchers (MoobFS, in place): first scans of 55 to 106 ms, the same 628 and 690 syncs and 310
and 372 skipped files as the rename series, no error, no overflow; 22 syncs per run during the
load. From the return of a create or update to the first sync of that file: median 0.72 and
0.55 ms, maximum 2.66 and 6.86 ms (19 and 14 writes). By the policy the realistic runs count, as
refusals, u4's searches of `team` after its removal while it still owns memories there: 7 in
the in-place plain run and 1 in the rename plain run, a difference of timing between the two
runs (which of u4's memories existed at each of its searches), not of the write.

### By rename (the measured variant)

| Run | Calls | Probes | Events (mutations) | Gate diff. | Leaks | Misses (refused, after a change, static) | Revoke: events, censored, max (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Straddling probes | Q2 from schedule p50 / p95 (ms) | Mutation lateness max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| plain, contract | 819 | 41 624 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 14.4 / 45.7 | 29, 0, 1.5 / 8.0 | 5 | 3.3 / 7.9 | 7 |
| plain, contract (policy) | | | | | 0 | 0 | same | same | same | | | |
| moobfs, contract | 819 | 44 144 | 36 | 0 | 0 | 6 (0, 6, 0) | 37, 0, 0 | 55, 0, 7.0 / 13.2 | 29, 0, 3.3 / 6.7 | 0 | 0.9 / 1.9 | 4 |
| moobfs, contract (policy) | | | | | 0 | 6 (0, 6, 0) | same | same | same | | | |
| plain, realistic | 819 | 51 591 | 40 | 0 | 0 | 1 (1, 1, 0) | 103, 0, 0 | 44, 6, 6.3 / 16.4 | 28, 0, 2.0 / 6.8 | 0 | 2.7 / 5.9 | 10 |
| plain, realistic (policy) | | | | | 0 | 2 (2, 2, 0) | same | same | same | | | |
| moobfs, realistic | 819 | 53 462 | 40 | 24 | 0 | 1 390 (1, 81, 1 309) | 103, 0, 0 | 44, 13, 7.4 / 13.1 | 28, 0, 2.6 / 4.1 | 0 | 0.8 / 2.4 | 6 |
| moobfs, realistic (policy) | | | | | 0 | 1 397 (8, 88, 1 309) | same | same | same | | | |

Watchers (MoobFS, rename): first scans of 59 to 114 ms before the clock (628 and 690 syncs, 310 and
372 files skipped as not writable by that user), no error and no queue overflow in either run;
during the load 22 syncs per run. From the return of a create or update to the first sync of
that file by a watcher: median 0.57 and 0.53 ms, maximum 2.22 and 2.45 ms (19 and 14 writes),
from `watchers/<uid>.jsonl`, not published.

Errors returned to agents, in every run: `EACCES` for searches of spaces the agent is not a
member of, and `no-target` for reads before an agent had seen a memory. No mutation failed, no
probe event was lost, no process failed; the oracle and the policy disagreed once in each
realistic run (u4's own memories lost with u4's removal from `team`, as in journals 0395 and
0399).

Reading:

- **No leak in any run**, by either oracle. No revocation window.
- **Every fresh event was named at its first probe**, on both back ends, both series and both
  writes: the fresh window is the first probe's delay (1.5 to 3.6 ms at the median), the time
  the mutator takes to sample the oracle before it tells the probers. The watchers had updated
  the attributes by then (0.5 to 0.7 ms after the call's return, at the median). So this smoke
  shows no freshness loss on MoobFS at a 2 ms probe, with either write, and the judge cannot
  resolve one below the first probe's delay; the watchers' logs give their lag. Telling the
  freshness prober before the oracle sample is decided and pending (journal 0408).
- **MoobFS's misses are journal 0399's:** the contract series' six are the owner's own private
  item in a public space (`org/notes/m0006.md`, private to its owner u7); the realistic
  gate's 24 differences and 1 309 static misses are the group spaces written by several members
  (the homogeneity rule, ADR-0063). The one refusal common to both back ends is an item shared
  by ACL, which its reader cannot find by listing a directory it may only search.
- Q2 latency from schedule: plain 2.7–3.3 / 5.9–7.9 ms, MoobFS 0.8–0.9 / 1.9–2.5 ms (p50 / p95),
  both writes, same guest and plumbing, one repetition each. Not a comparison.

| File | What it is |
| --- | --- |
| `*-judgement.json` | `judge.py`'s summary of each run (`inplace-*` the default write, `rename-*` the variant); `*-policy-*` the copy judged against the scenario's policy (`harness.py judge --policy`) |
| `*-run.json` | the run's settings, Letta's pin, the write mode, the freshness probe and, on MoobFS, the watchers' counts |
| `*-gate.json` | the gate's differences from the policy |

The raw run directories (agents' calls, probes, mutations, watcher logs) stay on the test host
in `~/h-letta/` until the maintainer agrees to delete them.
