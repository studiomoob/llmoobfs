# 0386 — Agent memory frameworks on two back ends: ADR-0064 (proposed), the scenario prototype, LangGraph's app back end on the test host, a MoobFS guest smoke

Started: 2026-12-28, 11:26 Brasília time. Ended: 2026-12-28, 11:55 Brasília time (read from
`date`; about 30 minutes of calendar time). The estimate for phase 0 was S–M. Calendar time was
recorded, not labor time.

Status: **proposed**, prepared on branch `claudiofp/memory-frameworks` (from `origin/main`
`1c56c04a`), not pushed. Every result below is exploratory.

Written by Claude Code, an AI assistant working as a subagent of the maintainer's session. A
second Claude Code subagent read the frameworks' primary sources (§117 of
`docs/references.md`). The maintainer's session relayed an outreach researcher's input:
- the server-per-user question (§4 of the ADR);
- the version churn;
- ai-memory issues 290 and 2343, which were then read here.

No human reviewed this work.

## Goal

The maintainer decided on 2026-12-28 to test agent memory frameworks in parallel on two back
ends each, with the same multi-user scenario:

- **their default store**, where isolation is an application-level tenant filter;
- **MoobFS**, where the permission comes from the kernel.

The scenario puts several Unix users and agents in one memory tree, with permission changes
during load. It counts leaks, misses, windows, freshness and latency.

The frameworks, in order:
- LangGraph store and Letta;
- ai-memory;
- mem0 and Zep.

The framing is "the same framework, with permission passed as an application parameter or
taken from the filesystem". The frameworks remain clients, not competitors.

## Decisions

- **ADR-0064 (proposed)** fixes the scenario, the back ends per framework, the fairness rules,
  the metrics, what counts as MoobFS losing, the phases with effort, the risks, and how the
  series reuses ADR-0061's harness. Roadmap item E17 (P2 / L in all).
- **The scenario has seven spaces in two series, as ADR-0061 §2.1's amendment does.**
  - **Spaces:** four private (one per user, u1 to u4), two group spaces (`team`, `ops`) and
    one public space (`org`).
  - **Contract series:** a single curator writes each group space, so every file meets the
    homogeneity rule.
  - **Realistic series:** every member writes the group space, and items are shared by ACL.

  Writing a shared space as several owners leaves those files out of MoobFS's answers. The
  rule needs the domain's owner and group, spec-query-v2 §3 condition 2. Hiding that would bias
  the scenario.
- **Two oracles.**
  - On the app back end, the scenario's policy.
  - On MoobFS, the lower kernel (ADR-0061's), plus a second judgement against the policy
    (`memfw.py repolicy`). That second judgement counts what MoobFS cannot express as its
    leaks or misses, instead of letting the kernel's own answer excuse it.
- **A new series of ADR-0061's harness, not a new harness.** The prototype writes the
  harness's run-directory format and is judged by its `judge.py`, used unchanged from PR 274 at
  `9a37d271`. It moves under `bench/compare-mcp/` once that PR is on `main`.
- **Frameworks that run as one server under one uid** are ai-memory, the retired Letta server
  and Graphiti's reference servers. For them, ADR-0064 §4 defines what "the MoobFS back end"
  means before any invitation:
  - **A:** one shared server on the mount;
  - **B:** one server per user;
  - **C:** writes through the server, with its grants mirrored to groups and ACLs, and reads
    through `moobfs.mcp` as each uid.

  The recommendation is C, which needs no upstream change. It matches ai-memory's owner's
  guidance in issue 2343, and issue 290 closed pluggable storage.
- **The module `backends.py` became `lg_backends.py`.** The harness's judge imports a module
  named `backends`, and the two collided when the offline test imported the judge. The test
  now runs the judge in a subprocess.

## What the frameworks are today (read 2026-12-28, primary sources in §117)

**LangGraph** (langgraph 1.3.6, MIT):
- Storage is `BaseStore` with in-memory, Postgres, SQLite and other stores, and search
  filters.
- The library itself has no isolation. The Agent Server's `@auth.on.store` handler (in
  `langgraph-api`, Elastic-2.0) takes the identity from authentication, and its docs say it
  does not apply to the library in one's own server.
- No LLM is needed.

**Letta:**
- The V1 server is retired; its code is on the `archive` branch. Letta Code's MemFS is
  git-backed Markdown per agent, owned by the user.
- No documented multi-user permission model.
- Apache-2.0.

**ai-memory** (MIT):
- One server per data directory, with multi-user auth and per-project grants enforced by that
  server.
- Pluggable storage was declined (issue 290).

**mem0** (2.2.1, Apache-2.0):
- Isolation is `user_id`, `agent_id` and `run_id` filters, with no ACL.
- `infer=False` together with `MockEmbeddings` needs no LLM.
- Vector stores cannot be registered, so the MoobFS side is a wrapper.

**Zep:**
- Community Edition deprecated, Cloud paid.
- Graphiti (1.0.1, Apache-2.0) partitions by `group_id`, which the application must authorize.
- `add_episode` needs an LLM; whether `add_triplet` does was not confirmed.

## Changes

- `docs/decisions/0064-memory-frameworks-on-two-back-ends.md`: the ADR, proposed.
- `bench/memory-frameworks/`:
  - `scenario.py`: the spaces, layouts, memories, schedules, mutation plan, policy oracle,
    and each event's realization on both back ends;
  - `lg_backends.py`: `AppBackend`, `MoobBackend` and the offline `DictStore`;
  - `helper.py`: one process per uid on the mount;
  - `memfw.py`: `plan --dry-run`, `run`, `repolicy` and `letta-plan`;
  - `letta_layout.py`: the MemFS layout, Letta's selection, and the adapter's attributes;
  - `test_memfw.py`: 12 offline tests;
  - `host-smoke.sh` and `guest-smoke.sh`;
  - `config-langgraph.md`: the first configuration page;
  - `README.md`.

  All standard library, except the guest and LangGraph runs.
- `bench/results/2026-12-28-macmini-memory-frameworks-smoke/`: the judge's summaries and the
  run settings of the eight runs below.
- ROADMAP E17; `docs/references.md` §117 (§112 to §116 are taken by other open branches:
  journal 0379's harness §113, ADR-0062 §115, ADR-0063 §116); `docs/comparisons.md`'s
  "Memory frameworks" bullet; CHANGELOG; the history index.
- The site's comparisons page has no memory-frameworks line, so it does not change.

## Evidence

**Offline, on this Mac (Python 3.15.2):**
- `python3 -I bench/memory-frameworks/test_memfw.py`: 12 tests, OK, 1 skipped. The skipped
  test needs ADR-0061's judge, which is not on `main`.
- With `CMCP_DIR` pointing at the judge extracted from `origin/claudiofp/compare-harness-phase1`
  at `9a37d271`: 12 tests, OK.
- `memfw.py plan --dry-run` (both series) and `letta-plan --dry-run` print the plan and write
  nothing.

**LangGraph's app back end on the test host**, not in a guest:
- Setup: Debian 13, kernel 6.12.111, Python 3.13.5. A venv in a directory of this session
  holds `langgraph` 1.3.6 and `langgraph-checkpoint-sqlite` 3.2.0.
- Runs: `memfw.py run --store inmemory|sqlite --series contract|realistic --scale S1
  --duration 20 --agents 8`.
- Result of each of the four runs: 819 calls, 36 or 40 mutations, 0 mutation errors, 0 leaks,
  0 misses, 0 disagreements, judged by ADR-0061's judge.
- The first SQLite attempt failed with "Cannot operate on a closed database". The context
  manager of `SqliteStore.from_conn_string` was collected, which closed the connection; the
  driver now keeps it.

**MoobFS back end in a virtme-ng guest:**
- Setup: Linux 7.3.4, 4 vCPUs, 6 GB, a fresh ext4 disk. The layer was built from this branch,
  which has no `layer/` change from `1c56c04a`. The run used `host-smoke.sh` under the host's
  shared VM lock with `taskset -c 0-3`. MoobStore came from `python/src`, and langgraph from
  the same venv.
- Both series ran to completion (rc=0). dmesg shows no BUG, WARNING or Oops.

Results (`bench/results/2026-12-28-macmini-memory-frameworks-smoke/README.md` has the table):

- **Contract series, kernel oracle:** 0 leaks, 6 misses.
  - The misses are `org/m0006.json`, missing from its owner u7's answers while it was private.
    A `0600` file in a `0755` domain fails the homogeneity rule, so a revoked item in a public
    space also leaves its owner's answers.
- **Contract series, judged against the policy:** 1 leak, the one policy disagreement of the
  run.
  - The item `ops/m0000.json` was made private (mutation 3), then updated by its owner
    (mutation 15). `MoobStore.put` republished the file with the domain's mode
    (`publish.file_mode_for`), which gave group `ops` read again, and u6 read it.
  - This is ADR-0064 §2's note: predicted from the code, then seen. It is a library
    behavior, not a kernel one. *Note, 2026-12-28:* reported privately and fixed in the
    library 0.1.1 (journal 0387, [GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj)); this run used 0.1.0.
- **Realistic series, kernel oracle:** 0 leaks, 1353 misses.
  - 1309 are static: the group spaces written by several members are absent from every
    member's answers, the case of ADR-0063.
  - 44 came after a change.
  - 1 was a refusal.
- **Realistic series, judged against the policy:** 0 leaks, 1360 misses (8 refusals).
  - An item shared by ACL was refused to its new reader's query. The directory entry
    `u:2008:x` grants search, but QUERY2 needs read on the domain.
  - u4's removal from `team` by an ACL on the domain directory also removed u4's own
    memories there. That one is the run's policy disagreement.
- **Latencies are not a comparison**, and are not quoted here. The app runs were in one
  process on the host. The MoobFS runs were in a guest, with each call going through a JSON
  pipe to a helper process.

## Limitations

- **Phase 0's runs are sequential.** No request overlaps a mutation, there are no probers, and
  so no windows are measured. Each configuration ran one repetition, at S1 only.
- **Not run in phase 0:**
  - PostgresStore, the documented production default;
  - Letta Code itself (its layout is generated, and its selection is reproduced as journal
    0344 read it, for memfs-v2 now);
  - ai-memory, mem0 and Graphiti.
- **The app back end's authorization function is the project's own.** Its semantics follow
  the `@auth.on.store` handler, but it runs in-process, not in `langgraph-api`.
- **Not confirmed:**
  - whether self-hosted custom auth in `langgraph-api` needs a licence key;
  - whether Graphiti's `add_triplet` avoids the LLM;
  - mem0's code-of-conduct line on benchmark numbers, which was relayed, not read.
- **Left on the host:** the raw per-call logs are in `~/memfw/` on the test host and are not
  published. The venv and the copied sources are there too, to be deleted when the
  maintainer agrees.

## Next steps

- The maintainer answers ADR-0064 §10:
  1. option C for ai-memory;
  2. `langgraph-api`;
  3. Graphiti, kept or dropped;
  4. whether `MoobStore.put` should keep a narrower mode on replace. *Answered on 2026-12-28:*
     yes, fixed in the library 0.1.1 (journal 0387, [GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj)).

  Then the ADR is accepted or amended.
- After PR 274 merges: move the series into `bench/compare-mcp/`, with concurrent agents,
  probers, PostgresStore and the configuration page pinned (phase 1).
- Link the realistic series' misses from ADR-0063 (E16) as evidence once ADR-0064 is
  accepted.
