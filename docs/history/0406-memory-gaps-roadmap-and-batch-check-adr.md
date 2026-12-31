# 0406 — The memory-framework series' gaps in the roadmap (E19 to E25), and ADR-0067, a batch check of candidates (proposed)

Started: 2026-12-31, 08:39 Brasília time. Ended: 2026-12-31, 08:51 Brasília time (both read
from `TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session; that is
calendar time, not effort. Estimates: this record and the ADR S; the items' own estimates are in
their rows.

Status: **documentation only, on a local branch, not pushed, no pull request**. Branch
`claudiofp/roadmap-memory-gaps`, from `origin/main` `d3c0826e`. No change to `layer/`,
`include/`, `python/` or the on-disk format. Written with Claude Code (an AI assistant, subagent
of the maintainer's coordinating session); no person reviewed this record or the ADR.

## Goal

The maintainer asked on 2026-12-31 (a) to put into `ROADMAP.md` the gaps that ADR-0064's
memory-framework series showed (journals 0395, 0397, 0398, 0399 and 0401, `docs/comparisons.md`,
`bench/memory-frameworks/`), and (b) to write a proposed ADR for a batch check: the application
hands the kernel a list of candidates and gets back only those the caller may read, so that a
hybrid store (mem0 with Qdrant, any vector database) can filter a vector search's candidates
with the kernel's permission cheaply.

## Decisions

- **Seven roadmap items, E19 to E25, all proposed.** E19 the batch check (ADR-0067), E20 query
  expressiveness for the frameworks' filters, E21 a per-domain generation readable in O(1), E22
  an identity kit in the Python library, E23 an atomic write pattern for hybrids, E24 a study of
  memory services across many hosts, E25 one convention for content-derived attributes. The
  three kernel items (E19 step 2, E20, E21) each need their own accepted ADR and go one at a
  time (ADR-0042); the other four are library or study work and change no `layer/` or UAPI.
  Each row names its source journals, a priority, an S/M/L estimate and its validation, in the
  table's existing format; one row in "Horizon to 2027-12" lists them together.
- **E20 follows E11 step 3** instead of repeating it: E11 already measures the library's IN
  against an in-kernel IN before any ADR. E20 adds the frameworks' evidence, read in their
  sources: mem0 2.2.1's open-source filters (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `in`, `nin`,
  `contains`, `icontains`, with `AND`, `OR`, `NOT`), LangGraph's store filter (`$eq`, `$ne`,
  `$gt`, `$gte`, `$lt`, `$lte`, ANDed, no IN or OR). The series' scenario used equality on two
  fields only, which `QUERY2` meets.
- **E21 is narrower than the change cursor** that stays under "Depends on validation" (a number,
  not a log), and names the prior art to read before its ADR (`i_version` and
  `STATX_CHANGE_COOKIE`, fanotify, ADR-0063's per-domain count).
- **E24 is worded as a study** that proposes no support: shared network storage is not a
  supported lower (`docs/compatibility.md`), and the study assumes a layer per host on a local
  lower with replication outside MoobFS.
- **ADR-0067 recommends measuring before a kernel change**: the library's user-space check
  (`openat2()` confined beneath the domain, or `faccessat2()`, with an optional `getxattr` of
  each term) first, then the ioctl with paths and terms (option B+) only if a stated rule on the
  measurement asks for it. Inode identifiers (option C) and a `QUERY2` IN term (option D) are not
  recommended: identifiers change when `moobfs.publish` replaces a file by rename and need the
  index's coverage, and an IN term answers from the index and so inherits the homogeneity
  rule's misses, which are what made `post` the hybrid's default. The answer is one bit per
  candidate, so that it reveals less than `open()`'s error codes (which separate "denied" from
  "absent").

## Alternatives not taken

- One roadmap item for all the gaps: rejected, the kernel items need one ADR each and the
  library items can close on their own.
- Writing ADR-0067 for option B directly: rejected for now, because the one measurement there is
  (journal 0401, one repetition at S1) cannot separate the cost of the permission check from that
  of reading and parsing each file; the first smoke's open-only `post` was close to `pre`.

## Changes

- `ROADMAP.md`: rows E19 to E25 after E18; one row in "Horizon to 2027-12". No other row edited.
- `docs/decisions/0067-batch-check-of-candidates.md` (new, proposed).
- `docs/references.md` §136 (the kernel sources read, RFC 8881's `ACCESS`, mem0's and
  LangGraph's filter sources).
- `CHANGELOG.md`; `docs/history/README.md`.

**Public surfaces** (`docs/public-surfaces.md`): the site's roadmap (`site/index.html`) lists
milestones, not proposed items; `README.md`, `README.pt-BR.md`, `docs/status.md` and
`docs/status.pt-BR.md` name roadmap items only as done or in progress (E14); `docs/comparisons.md`
and the comparisons pages state measured results, which this change does not alter. None lists
E15 to E18 or proposed items, so none changes. No stated fact stopped being true, so
`docs/retired-claims.txt` is unchanged.

## Evidence

- Kernel sources read on the test host in the Linux 7.3.4 tree of the KASAN pin (references
  §136); the 6.12 tree was not re-read.
- mem0's filter operators read in the documentation of v2.2.1 (Context7) and in the pinned
  wheel's `mem0/vector_stores/qdrant.py` on the test host; LangGraph's in `langgraph-checkpoint`
  4.3.0 on the test host (the series pins 4.4.2, not re-read).
- The numbers ADR-0067 and E19 quote are journal 0401's, exploratory (one repetition, S1); none
  was measured for this record.
- Checks: `make lint` (exit 0), `sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`) and `git diff --check origin/main
  HEAD` (clean).

## Limitations

- Nothing was run or measured; every cost in ADR-0067 is an expectation for its step 1 to test.
- One `grep` for LangGraph's sources on the test host matched, read-only, a virtual environment
  under another session's directory; the lines quoted come from `~/lg/venv` (4.3.0).
- E20's frameworks' filters are what their APIs accept, not counts of what applications use;
  E11 step 3 and the frameworks' series provide counts.

## Next steps

- The maintainer's decisions on ADR-0067 §6 (the two-step plan; "readable" by `open()`'s or
  `QUERY2`'s semantics; one bit; the batch limit and the rule's threshold; paths as the hybrid's
  candidate names).
- If accepted, step 1 of E19: `Domain.readable()` in the library, and the mem0 series rerun with
  it.
- The priorities of E19 to E25 against the open items (E15, E16, E17 and E11 step 3).

## Decision (2026-12-31), a dated note

After this journal's commits the maintainer accepted ADR-0067's two-step plan (`open()`'s
semantics, a one-bit reply, a batch limit of 4096, a threshold of half the `post`–`pre` gap;
question 5 open until step 1's measurement) and the priorities of E19 to E25 as written. He
approved the sign-off, push, pull request and merge after CI; no person has reviewed the text
line by line.
