# 0401 — Agent memory frameworks, phase 4: mem0 on its app back end and as a MoobFS hybrid (two read paths), a guest smoke; Graphiti stopped, add_triplet needs an LLM

Started: 2026-12-30, 07:34 Brasília time. Ended: 2026-12-30, 08:59 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Recorded: calendar time of one session, about 1 h 25 min, of
which about 50 minutes (07:51 to 08:42) waiting for the test host's shared VM lock; that is
calendar time, not effort.
ADR-0064 §8 estimates phase 4 at M (one to three days) for each of mem0 and Graphiti; this
session did mem0's back ends and smoke and Graphiti's feasibility check, so the two cannot be
compared yet.

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/mem0-graphiti`, from `origin/main` `aef9086d`, rebased on `8b93899f`. Every
result is exploratory (one repetition, S1, not ADR-0061 §7's method).

Written with Claude Code (an AI assistant, subagent of the maintainer's coordinating session);
no person reviewed the code or this record yet.

## Goal

ADR-0064 phase 4: mem0 as a hybrid, then Graphiti as a hybrid. A hybrid keeps the vectors (or
the graph) in the framework's own store; MoobFS holds one file per memory with its metadata and
permission, and the read path keeps only what the caller's kernel-checked permission allows.
No LLM, account or API key; versions pinned by hash; the LangGraph series' scenario, policy
oracle and judge; a smoke on the test host at S1, app back end against the hybrid, the MoobFS
side in a virtme-ng guest. If Graphiti cannot run without an LLM, stop at mem0 and record why.

## Decisions

- **The app back end reuses the LangGraph series' authorization function.** `Mem0Store` gives
  mem0's `Memory` the call shapes of LangGraph's `BaseStore`, so `lg_backends.AppBackend`
  applies the same rule (identity from the process; a membership table and a reader list per
  memory, kept by the application, checked on every call). One mem0 `user_id` per space; the
  scenario's filter goes to mem0 as `filters`. Alternative: an authorization layer written for
  mem0. Rejected: the series compares one rule on two back ends, and a second implementation
  of it would be a second thing to review.
- **Two read paths for the hybrid, both run, as ADR-0064 §3 asks** ("both are measured"):
  `pre` asks QUERY2 first and lets mem0 rank only the readable keys (a `key` in-list filter);
  `post` asks mem0 first and opens each candidate's file as the caller, keeping it when the
  open succeeds, after opening the space's directory so that a space the caller may not enter
  is refused, as QUERY2 refuses it. Writes reach mem0 first and the file last; a forget removes
  the file first. The file holds the metadata (`user.moob.v.kind`, `topic`, `importance` as a
  double, `writer`, `mem0_id`), not the text, which stays in mem0.
- **The file is published with `moobfs.publish`, not `MoobStore`.** The same name and the same
  attributes as MoobStore's (`<space>/<key>.json`, `v.<field>`), so the judge's paths and terms
  are the LangGraph series'; no LangGraph dependency in the mem0 environment.
- **No LLM is reachable, by construction.** mem0's configuration accepts neither a mock embedder
  nor "no LLM" (its provider lists are validated), so `make_memory()` names the LM Studio
  provider on the discard port (`127.0.0.1:9`) and then replaces the instance's embedder with
  mem0's own `MockEmbeddings` and its LLM with `NoLLM`, which raises if called. Alternative:
  `OPENAI_API_KEY` set to a dummy value; rejected, since no key of any kind was to be used.
- **Qdrant in the guest, a fresh server per run, with an API key.** The binary of the pinned
  image of journal 0391 (same digest and SHA-256), run in the guest on loopback; the app back
  end runs in the same guest, so both back ends share one kernel and one Qdrant build (phase
  1's app runs were on the host). Each run starts a fresh server with a fresh key.
- **The hybrid's helpers import before they drop root**, and `mem0_backends.warm()` runs one
  search first: the test users cannot read the checkout or the venv on the test host, and mem0
  imports spaCy's and fastembed's absent-module paths lazily.
- **Graphiti stopped at a probe.** `graphiti_probe.py` writes one space's 60 memories through
  `add_triplet` with an LLM client that records the prompt and raises: 59 of 60 writes needed
  the model under a constant or a per-text random embedder, 38 of 60 even with every fact made
  a unique token (results below). ADR-0064's table recorded "seems not to need one, but that was
  not confirmed"; it is now refuted for this scenario, and the series stops at mem0, as
  decided when the phase was assigned. ADR-0064 is not edited here: its text is the accepted
  proposal, and the finding is recorded in this journal, the results directory and ROADMAP
  E17.

## Changes

- `bench/memory-frameworks/mem0_backends.py`, `mem0_helper.py`, `mem0_run.py` (new): the two
  back ends and the driver (`openloop.run` with this series' back ends, put back after the
  call); `mem0-host-smoke.sh`, `mem0-guest-smoke.sh` (new): one guest, for each series the app
  back end and both hybrids, each on a fresh Qdrant server and, for MoobFS, a fresh lower.
- `bench/memory-frameworks/test_mem0.py` (new): five tests on a stand-in for `Memory`
  (Mem0Store's mapping, `NoLLM`, the attributes; an open-loop run of the app back end in both
  series judged by ADR-0061's judge, no leak, no miss, revocation windows zero; the hybrid's two
  read paths on a plain directory where user extended attributes exist).
- `bench/memory-frameworks/graphiti_probe.py` (new); `requirements-mem0.in`/`.txt`,
  `requirements-graphiti.in`/`.txt` (new, pinned by SHA-256, made as phase 1's);
  `config-mem0.md` (new configuration page); `README.md` (a phase 4 section, appended).
- `bench/results/2026-12-30-macmini-memfw-mem0-smoke/` and
  `bench/results/2026-12-30-macmini-memfw-graphiti-smoke/` (new); `bench/results/README.md`
  lists them.
- `docs/references.md` §133 (first written as §128, which another branch took);
  `ROADMAP.md` E17 (one clause); `docs/comparisons.md` (one sentence
  appended to the memory frameworks' item); `CHANGELOG.md`; the history index.
- No change to `judge.py`, `scenario.py`, `memfw.py`, `openloop.py`, the LangGraph, Letta or
  ai-memory files, `layer/` or the UAPI.

## Evidence

**Offline.** `python3 -s -B -m unittest test_mem0` from `bench/memory-frameworks/`: on the
developer machine (Python 3.15.2, no mem0, no user extended attributes) 5 tests, OK, 1
skipped (the hybrid on a directory); on the test host (Debian 13, Python 3.13.5, no mem0) 5
tests, OK, none skipped. ADR-0061's judge is used by the open-loop test. `make lint` and
`shellcheck --shell=sh` of the two new scripts: clean.

**mem0 smoke on the test host**, under the shared VM lock, on CPUs 0 to 3, one virtme-ng guest
(Linux 7.3.4, 4 vCPUs, 6 GB, a fresh ext4 disk) for all six runs, 08:42 to 08:57 Brasília time:
`mem0_run.py --scale S1 --duration 20 --agents 8`, the app back end and the hybrid with read
paths `pre` and `post`, both series, each on a fresh Qdrant server with a fresh API key. Every
run ended with rc 0, no thread error, no mutation error, 819 calls, 36 or 40 mutations; `NoLLM`
never raised; dmesg showed no BUG, WARNING or Oops. Judged by `bench/compare-mcp/judge.py` of
`main` `91561155` (journal 0397's rule on straddling probes), each MoobFS run also through
`memfw.py repolicy`. The table is in `bench/results/2026-12-30-macmini-memfw-mem0-smoke/`. In
short, losses first:

- **`pre` misses what MoobStore misses**: contract 6 (`org/m0006.json` private, its owner's
  answers), realistic 1366 by the kernel (1309 static: group spaces with several writers,
  ADR-0063) and 1373 by the policy, the numbers of journal 0395 to the unit.
- **Both hybrids lose u4's own `team` memories** when u4 is removed from `team` by an ACL on
  the domain directory (the one policy disagreement of each realistic run), and **refuse an
  item shared by ACL** to its reader's search of the owner's space (`u:u8:x` on `u2/` does not
  let u8 open it as a domain).
- **The vector store is outside the kernel's permission** in the hybrid: each agent holds
  Qdrant's key. Stated, not measured.
- **No leak** in any of the ten judgements; every revocation window zero, by the judge and by
  `revoke-windows`.
- **`post` has no homogeneity misses** (contract 0; realistic 1 by the kernel, 8 by the policy),
  since it opens each candidate's file as the caller instead of asking QUERY2.
- Latency, Q2 from schedule, p50 / p95: app 57.3 / 4558 ms (contract) and 29.8 / 2937 ms
  (realistic), `pre` 7.9 / 33.2 and 5.5 / 16.4 ms, `post` 8.9 / 28.1 and 8.8 / 26.3 ms; the
  app's mutation lateness reached 1.0 and 1.6 s. Its application lock is held across each
  mutation's mem0 call, and one forget took 256 ms; not investigated further, and not a
  comparison (one process with threads against helper processes per uid).

**Graphiti probe**, on the test host (no guest), FalkorDB in a container on its loopback
(`falkordb/falkordb:latest`, digest `sha256:3a6c9381…86e6`, graph module 60402), removed
afterwards: `graphiti_probe.py` wrote the 60 memories of `team` (S1, contract) as triplets
`writer --[KIND]--> topic` with `valid_at` set and the nodes reused by uuid. Writes that
needed the LLM: 59 of 60 with a constant embedder, 59 of 60 with a per-text random one, 38 of
60 with random vectors and every fact a unique token; the prompts asked were Graphiti's fact
and entity deduplication (`dedupe_edges.resolve_edge` and the node dedupe). Read in the code:
`decide_edge_against_candidates` calls the model whenever the edge's group holds a related or
invalidation candidate, unless one has the same endpoints and fact. Raw result and table:
`bench/results/2026-12-30-macmini-memfw-graphiti-smoke/`.

## Limitations

- One repetition, S1, 20 s per run; exploratory, as ADR-0061 §7 requires until the campaign.
- mem0 runs without spaCy and fastembed (its `nlp` and `extras`), so its BM25 and entity
  scoring are off; with `MockEmbeddings` every candidate scores the same. The filters decide
  what is returned; ranking is not exercised.
- The app back end is one process with threads, as in the LangGraph series' open-loop runs;
  journal 0397 moved that series to one process per agent in the harness, which this series
  has not followed yet.
- The hybrid's write is two steps (mem0, then the file) and not atomic; a crash between them
  leaves a vector without a file (invisible on both read paths) or, on forget, a file removed
  before its vector (invisible too). Not exercised.
- The runs used this branch on its first base, `aef9086d`. What `main` changed since under the
  code they ran is additive (`lg_backends.py`) or a docstring (`openloop.py`); the judgement
  used the judge of `main` `91561155`, which is also that of `8b93899f`.
- Graphiti: one probe, one space; `FalkorDriver` starts index creation tasks in the background
  and four failed with `ConnectionError` when each variant closed its driver; the writes and
  searches completed. Graphiti's search is relevance-ranked (BM25 and cosine above a minimum
  score) and its `SearchFilters` have no filter on an edge's own attributes, so a complete
  answer to the scenario's Q2 would also need a listing outside `search`, read in the code,
  not tried.
- **Left on the test host**, in `~/mem0fw/`: the two hashed venvs, `src/` and `jsrc/` (copies of
  the branch), the Qdrant binary, the raw runs (`s1/`, with `repolicy` copies), `judged/`,
  `gprobe/` (the probe's output and stderr), `qtest/` (a first app run on the host, S0, not
  published), `req/`, `tmp/`, the scripts `s1.sh`, `dbg.sh` (a debug run queued then cancelled
  before it got the lock), `judge_all.py`, and the logs. The images `qdrant/qdrant:v1.21.0` and
  `python:3.13-slim` were pulled again by digest and remain in Docker; FalkorDB's container and
  image were removed. To be deleted when the maintainer agrees.

## Next steps

- The maintainer decides Graphiti's next step (ADR-0064 §8 allowed dropping it): drop it
  from E17 with this probe as the record; or run it with an LLM, which needs an account or a
  local model and is outside the series' rule; or write through the driver's `save()` without
  `add_triplet`'s resolution, which is not Graphiti's documented write path.
- Move the mem0 series into `bench/compare-mcp/` as journal 0397 did for LangGraph (one process
  per agent, the app's tables in the store).
- For the configuration review: whether the hybrid should keep the text only in the file
  (closing the vector store's exposure), and whether `post`'s per-candidate `open` should be
  the default hybrid read path given its absence of homogeneity misses.
- The membership-revocation and shared-item losses are evidence for ADR-0063 (E16).
