# 0385 — Heterogeneous files in query answers: ADR-0063 (proposed)

Started: 2026-12-28, 10:53 Brasília time. Ended: 2026-12-28, 11:04 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **done on a local branch**
(`claudiofp/heterogeneous-files-adr`, from `origin/main` at `aab0b19a`); not pushed, no pull
request. Written by Claude Code (an AI assistant, a subagent of the maintainer's coordinating
session), which also delegated the web search for prior art to a further Claude Code subagent;
no person reviewed it yet. Estimated effort: M (the issue's estimate for the ADR). Effort
recorded: calendar time of one session, about 11 minutes, with the web search running in
parallel; it is not comparable with the estimate, which counts the maintainer's review and
decision as well.

## Goal

Issue #272: the homogeneity rule (`docs/spec-query-v2.md` §3, §4.2) leaves heterogeneous files out
of every answer. The first harness smoke (journal 0379, on the unpushed branch
`claudiofp/compare-harness-phase1`; read from its worktree) had, as exploratory numbers, 0 leaks
and 16 767 misses on a multi-user tree. The maintainer decided on 2026-12-28 to study it: prior
art, then an ADR (proposed), with no change to `layer/`, `kernel/` or the UAPI.

## What was read

- `docs/spec-query-v2.md` §2–§4.7; ADR-0009 (alternatives, the correction from the literature,
  the timing channel), ADR-0011 (promises, non-promises, F1), ADR-0012, ADR-0042;
  `docs/client-contract.md` §3; journals 0043 (timing of `QUERY2`), 0114 (fallback timing "not
  assessed"), 0319 (fallback cost per check) and 0379 (the smoke).
- `layer/index.c` at `aab0b19a`: `struct moobl_ix_name` (partitions keyed by name, domain and
  `hetero`), `place_dentry_above()`, `query_run()` (only the homogeneous partition is scanned,
  also in fallback; the per-result check runs only on matching candidates, with `query_sem`
  released), `caller_may_read()` and its helpers, `query2_exec()`; `moobl_permission()` in
  `layer/main.c`; `tools/moobfs-check.c` (`left_out` reasons); `include/moobfs_ioctl.h`
  (`struct moob_query2`, flags). Issue #269.
- Kernel 6.12.112: `fs/namei.c`, `fs/posix_acl.c` from a local copy of the tag; `kernel/groups.c`
  from the upstream tag. 7.3 was not read; the lowers' own `permission` operations (btrfs, XFS)
  were not read.
- Prior art (web, `docs/references.md` §116): Büttcher and Clarke's paper, Singh et al.'s
  technical report, GUFI's rollup and xattr documentation, SharePoint 2007 search security,
  Windows Indexing Service trimming, Elasticsearch document-level security, ManifoldCF, plocate.
  Spotlight, Windows Search, Tracker and Robinhood: no primary statement found; recorded as such.

## Decisions (proposed, for the maintainer)

ADR-0063 weighs four options against five constraints (no leak, no value-dependent timing,
bounded lock holds, opt-in and client-neutral, one feature at a time):

- **A**, a per-result check of heterogeneous candidates merged with the partition: rejected,
  because it checks only what matches, so a caller learns by timing whether another user's file in
  its domain holds a value (the journal 0030 attack inside a domain).
- **B**, a "not evaluated" bit in the reply, opt-in: O(1), one bit of write activity per domain.
- **C**, heterogeneous files partitioned by permission signature (owner, group, mode, ACL of the
  file and the directories between), each signature decided once per call on a representative
  inode before the scan: closes the value channel; costs one lookup per signature and a k-way
  merge; capped per domain.
- **D**, status quo documented; **E**, a widened condition for group domains, rejected as unsound
  (group membership belongs to credentials, not uids).

Recommendation: B first (M + S), then C (L), each its own ADR-0042 batch. ROADMAP gains E16
(proposed) and a horizon row.

## Observation, not a finding

A domain in fallback already runs the per-result check only on matching candidates, so its cost
depends on the values of files the caller cannot read in that domain. Journal 0114 listed it as not
assessed; ADR-0063 notes it for the security roadmap without measuring it.

## Errors and discarded paths

- The first idea for option C decided signatures lazily, on the first matching candidate of each;
  discarded, since the cost of that first check still reveals that a match exists. The ADR decides
  every signature of the domain before the scan.

## Tests

Documentation only. `make lint`, `sh scripts/check-retired-claims.sh` and
`git diff --check origin/main HEAD`: lint exited 0, `RETIRED_CLAIMS_OK`, no whitespace error.

## Limitations

- The 1.4 µs per check is derived from journal 0319's figures, not measured here; signature
  counts on real trees are not known (Lethe's 1 475 sets is the warning).
- §116 may collide with §112–§115 on other open branches, and E16 with a row added elsewhere;
  renumber at merge if so.
- The UAPI names in option B are proposals.

## Next step

The maintainer's decision on ADR-0063. If accepted, feature 1's specification in
`docs/spec-query-v2.md` before any code.
