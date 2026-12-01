# 0307 — G6 integrated reference-client evaluation: scope and bounds accepted

Date: 2026-10-31. Status: protocol accepted by the maintainer before implementation or
measurement; G6 final evaluation not run. Work started and ended on 2026-10-31 (this
documentation unit; wall-clock timestamps not used as an effort measure). Estimated
effort: S (hours) for the amendment; actual: S. Implementation and the dedicated-host
campaign remain L (a week or more), calendar time including corpus embedding.

*Note, 2026-11-18:* numbered 0256/0257 on the branch where it was written (2026-10-31 to
2026-11-03); renumbered 0307/0308 when the branch was rebased onto main, since those numbers
had been taken.

## Goal

Pre-register a technical G6 gate that can test whether removing the client's scalar
metadata replica has value in a complete memory workflow, while charging the module
for its own cost and preserving the common lexical/vector work on both paths. The
maintainer accepted the scope and the proposed Q1/Q3, cold-query and memory bounds
in the conversation on 2026-10-31, before a G6 run.

## Decisions

- Section 15 of the existing protocol evaluates the pinned LangGraph `BaseStore`
  reference client, LongMemEval subset and G5 retrieval stack. An external
  application's need or adoption is not inferred from the interface.
- Both paths keep files, typed attributes, a per-uid watcher, FTS5, vectors and
  result-open validation. The plain-ext4 path also keeps the `meta` table in the
  **same** derived database and watcher. Removing the whole watcher is not a
  claimed MoobFS benefit. Count the scalar replica and its repair work, not
  source lines as engineering time.
- Publication acknowledgment and context availability are distinct. The G5
  searcher loads its vector matrix at startup, so mutation episodes need an
  equal restart or live-refresh policy on both paths. A new synchronous SQL
  alternative would be a separate baseline and require an amendment.
- The homogeneous domain is the paired comparison. Readable files omitted by
  `QUERY2`'s homogeneity rule are reported separately, including a second
  author. The corporate FreeIPA pilot (journals 0246, 0249, 0251, 0252 in a
  separate local worktree) is independent evidence, not a G6 run.
- Each of three fresh gate runs must satisfy the correctness, access, relevance
  and freshness conditions of section 15. Warm search-to-context Q1 p95 is at
  most 0.5 s; Q3 p95 at most 2.5 s; the first query after a remount, cold only
  with respect to the domain index, at most 10 s; a dedicated cgroup v2
  `memory.peak` for one uid/path at most 2 GiB. These are host/workload
  targets, not production guarantees. Inability to verify the memory measure
  blocks this gate until a dated amendment. Failed targets remain failed
  results, not grounds for changing numbers after collection.
- Three runs do not support a speed-winner claim. At least 30 paired, reset
  episodes and a paired interval are required for one. The current
  `bench/compare.py` is independent-sample analysis and must not be relabeled.

## Alternatives and reasons

- Deep Agents was considered as a named external application. Its observed
  `StoreBackend` paginates unfiltered namespace searches and filters paths
  locally, so it does not exercise the scalar `QUERY2` advantage. Using it
  merely as a label would not validate the intended mechanism.
- The corporate synchronous SQLite adapter is suitable for its separate
  structured task, but substituting it for G5's asynchronous `--meta` path
  would change the integrated client's freshness and maintenance contract.
  Section 15 retains the G5 comparator and records any future substitution.
- A source-line count was rejected as a proxy for saved engineering time.
  A structural reduction can be real yet operationally small when both
  paths already need the same watcher for FTS and vectors.

## Changes and evidence

- `docs/g6-evaluation-protocol.md` §15: client, equivalent paths, complete
  episode, oracle, bounds, memory accounting and comparative-claim rule.
- `ROADMAP.md`: G6 protocol/bounds accepted, final run still unstarted.
- `docs/references.md` §41: Linux 6.12 cgroup v2 `memory.peak`/`memory.stat`
  source used to define total-workload memory without double counting.
- This journal, its index, `CHANGELOG.md` and the retired wording.

The G5 source `bench/client/g5_retrieval.py` has `items`, `emb` and `fts`
on both paths and `meta` only with `--meta`; `Watcher.settle()` updates that
table in the same derived SQLite store. The searcher loads all vectors on
initialization. G5's measured Q1 p95 was 0.129–0.135 s and Q3 p95
1.413–1.525 s on its mounted path (journal 0201); these orient but do not
pass G6. G2 is done on `main` (journal 0243). No G6 corpus was repopulated,
no module was loaded and no G6 timing or memory sample was collected here.

## Limitations and next step

The 2 GiB cgroup metric needs a guest preflight to prove the counters and
module charges belong to the intended cgroup. Page-cache first-touch charging
can bias comparison. The section 12.6 freshness bound was measured on a
smaller G4 workload with a simpler model; meeting it in G6 is unknown.
The 10 s cold-index target may fail on the dedicated host. An approved
target is not a measured result.

Implement the G6 episode and its oracles in a controlled worktree after the
other laboratory campaign is coordinated. Run only in a dedicated VM, retain
raw outputs and report negative outcomes. Before any push, rebase this
documentation branch on the moving `main` and resolve journal/reference
numbering against the other local branches. No push, PR, public contact or
host reservation in this unit.
