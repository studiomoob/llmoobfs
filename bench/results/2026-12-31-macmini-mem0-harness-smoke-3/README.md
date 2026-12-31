# mem0 in the comparison harness: smoke after the hybrid's duplicate fix, 2026-12-31 (ADR-0064, journal 0407)

**Exploratory: one repetition per system and series, S1, not a comparison.** The third smoke
of journal 0407, run after the maintainer's decision of 2026-12-31 to fix the hybrid's
retried create on both sides (`mem0_helper.Hybrid.create` deletes a key's orphan points before
`add`; both read paths drop a second point of one file). Same host, guest, settings, pins and
judge as [`../2026-12-31-macmini-mem0-harness-smoke/`](../2026-12-31-macmini-mem0-harness-smoke/README.md)
(read that README for the setup and the columns), run from branch `claudiofp/mem0-harness` at
`da2794d2` (a `git archive`; the later commits on the branch change a docstring and the
documentation only), under the host's shared VM lock (taken at 10:43, released at 10:56
Brasília time), CPUs 0 to 3, one virtme-ng guest per series (Linux 7.3.4-virtme). `MockEmbeddings`
and no LLM, as before (`run.json`: `"ranking": false`). dmesg showed no BUG, WARNING or Oops.

Every run: exit 0, 819 calls, 36 (contract) or 40 (realistic) mutations, no mutation error, no
lost probe event, all 16 children ready before the clock started (0.07 s or less after the
forks on the app, 0.84 to 0.87 s on the hybrids).

| Run | Calls | Probes | Mutations | Gate diff. | Leaks | Misses (refused, after a change, static) | Revoke: events, censored, max (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Straddling | Q2 from schedule p50 / p95 (ms) | Q2 service p50 / p95 (ms) | Mutation lateness max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | 819 | 7 827 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 67.5 / 116.3 | 29, 0, 28.0 / 67.5 | 6 | 16.0 / 31.1 | 15.2 / 28.9 | 2.1 |
| post, contract (kernel) | 819 | 6 757 | 36 | 0 | 0 | 0 | 37, 0, 0 | 55, 0, 78.8 / 170.8 | 29, 0, 37.1 / 115.4 | 7 | 22.4 / 56.5 | 20.8 / 53.0 | 6.3 |
| post, contract (policy) | | | | | 0 | 0 | same | same | same | 7 | | | |
| pre, contract (kernel) | 819 | 14 415 | 36 | 0 | 0 | 6 (0, 6, 0) | 37, 0, 0 | 55, 0, 31.4 / 69.6 | 29, 1, 11.8 / 55.1 | 1 | 6.2 / 16.6 | 5.9 / 14.7 | 26.7 |
| pre, contract (policy) | | | | | 0 | 6 (0, 6, 0) | same | same | same | 1 | | | |
| app, realistic | 819 | 8 101 | 40 | 0 | 0 | 0 | 89, 0, 0 | 44, 0, 27.2 / 108.8 | 28, 0, 23.3 / 102.3 | 1 | 18.8 / 44.4 | 17.5 / 36.8 | 4.5 |
| post, realistic (kernel) | 819 | 12 496 | 40 | 0 | 0 | 1 (1, 1, 0) | 103, 0, 0 | 44, 6, 29.7 / 99.5 | 28, 0, 18.6 / 126.8 | 0 | 20.7 / 60.8 | 19.7 / 59.5 | 10.2 |
| post, realistic (policy) | | | | | 0 | 2 (2, 2, 0) | same | same | same | 0 | | | |
| pre, realistic (kernel) | 819 | 26 913 | 40 | 24 | 0 | 1 365 (1, 56, 1 309) | 103, 0, 0 | 44, 9, 11.7 / 39.1 | 28, 12, 5.0 / 9.5 | 0 | 4.9 / 13.1 | 4.5 / 11.8 | 210.8 |
| pre, realistic (policy) | | | | | 0 | 1 372 (8, 63, 1 309) | same | same | same | 0 | | | |

Reading, against the second smoke of the same morning:

- **No leak in any of the ten judgements; every revocation window zero**, as before.
- **The same losses**: `post` 0 and 1 (2 by the policy), `pre` 6 and 1 365 (1 366 in the second
  smoke, 1 358 in the first; the static part, 1 309, is unchanged, and the rest moves by a few
  units from run to run). The oracle and the policy disagreed once in each realistic MoobFS
  run, as before. The fix did not change what a filter admits; it was not exercised by a
  crash here (no write crashed).
- **Latency within run-to-run noise** (Q2 p50 from schedule: app 16.0 / 18.8 ms, `post` 22.4 /
  20.7, `pre` 6.2 / 4.9, against 16.1 / 18.6, 20.2 / 22.0 and 6.5 / 5.3). The write half adds one
  mem0 search to each create: storing the 420 initial memories through the hybrid took 122.1
  and 122.3 s in the contract guest, against 116.5 and 114.2 s in the second smoke (about 5 %);
  during the load the agents only read (Q1, Q2, R), and the mutator's 7 (contract) or 6
  (realistic) creates each make that one extra search.
- `pre`'s realistic mutation lateness, 210.8 ms, follows one `setattr` (`v.kind`) that took
  700 ms; the same mutation took 200 ms in the second smoke, and `setattr`s of 250 to 510 ms
  occur in both. Not traced; one repetition.

The files are named as in the second smoke's directory (`<system>-<series>-{judgement,run,gate,
backend}.json`, `moobfs-<post|pre>-policy-<series>-judgement.json`); the Qdrant key is masked
in `backend.json`. The raw run directories stayed on the test host.
