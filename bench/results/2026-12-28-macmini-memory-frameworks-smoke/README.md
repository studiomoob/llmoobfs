# Memory-framework series, smoke runs of 2026-12-28 (ADR-0064 phase 0, journal 0386)

These are exploratory smoke runs of the LangGraph store series: one repetition each,
sequential, with no claimed difference. **The latencies are not a comparison.** The app back
end ran in one process on the test host's own kernel. The MoobFS back end ran in a virtme-ng
guest, with every call going through a JSON pipe to a helper process per uid. The setup costs
differ, and none of it is ADR-0061 §7's method.

Common settings: `memfw.py run --scale S1 --duration 20 --agents 8` (seed 1, 60 memories per
space, 7 spaces, 5 requests/s per agent, 2 mutations/s). Judged by ADR-0061's
`bench/compare-mcp/judge.py` at commit `9a37d271` of pull request 274.

| Run | Where | Store | Oracle | Calls | Mutations | Leaks | Misses (of them refused) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | host, Debian 6.12.111, Python 3.13.5 | langgraph 1.3.6 `InMemoryStore` | policy | 819 | 36 | 0 | 0 |
| app, realistic | host | `InMemoryStore` | policy | 819 | 40 | 0 | 0 |
| app, contract | host | langgraph-checkpoint-sqlite 3.2.0 `SqliteStore` | policy | 819 | 36 | 0 | 0 |
| app, realistic | host | `SqliteStore` | policy | 819 | 40 | 0 | 0 |
| moobfs, contract | guest, Linux 7.3.4, layer of `origin/main` 1c56c04a | `moobfs.langgraph.MoobStore` | lower kernel | 819 | 36 | 0 | 6 (0) |
| moobfs, contract | same run | same | policy (`memfw.py repolicy`) | 819 | 36 | **1** | 6 (0) |
| moobfs, realistic | guest | `MoobStore` | lower kernel | 819 | 40 | 0 | 1353 (1) |
| moobfs, realistic | same run | same | policy | 819 | 40 | 0 | 1360 (8) |

What the MoobFS rows show (journal 0386 has the analysis):

- **The contract series' leak judged by the policy** is `ops/m0000.json` read by u6. The item
  was made private (`chmod 0600`, mutation 3), then updated by its owner (mutation 15).
  `MoobStore.put` republished the file with the domain's mode, which gave group `ops` read
  again; the app back end kept the item private. The kernel oracle does not count it, because
  the kernel did allow the read. This is ADR-0064 §2's note, predicted from the code and seen
  here, and it is the one `oracle_policy_disagreements` of `moobfs-contract-run.json`.
  *Note, 2026-12-28:* fixed in the library 0.1.1 ([GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj), journal 0387); this run
  used 0.1.0.
- **The contract series' six misses** are `org/m0006.json`, missing from its owner u7's
  answers while it was private. A `0600` file in a `0755` domain fails the homogeneity rule, so
  the owner's own file leaves the owner's answers.
- **In the realistic series**, the group spaces written by several members (`team`, `ops`)
  are missing from every member's answers: 1309 static misses. The homogeneity rule leaves out
  files whose owner differs from the domain's, the case of ADR-0063.
- **Two more effects in the realistic series, both judged against the policy:**
  - An item shared by ACL with u8 is refused to u8's query, because the directory entry
    `u:2008:x` grants search but not the read that QUERY2 needs on the domain.
  - u4's removal from `team` by `setfacl -m u:2004:---` on the domain directory also takes
    away u4's own memories in that space. That one is the realistic run's policy disagreement.

Files: `*-judgement.json` (the judge's summary), `*-run.json` (run settings),
`moobfs-policy-contract-leaks.jsonl` (the one leak). The raw per-call logs stayed on the host
and are not published.
