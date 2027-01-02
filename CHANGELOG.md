# Changelog

## Unreleased

- **The plan of the measured comparison campaign, accepted** (ADR-0061 and ADR-0064 phase 5,
  roadmap E15 and E17, journal 0414; not executed). `docs/comparison-campaign-plan.md`: the
  prerequisites (a campaign driver with one fresh guest per repetition, an aggregator for windows
  and resources, PostgreSQL in the guest, a pilot, pins re-read, invitations to review; E15's
  missing series), the systems and series per framework with the maintainer's decisions for the
  campaign and their journals (mem0's ranking series at 0.5 requests a second per agent in a
  12 GB guest against `MockEmbeddings`; ai-memory's 60 s runs at one mutation a second, its
  grant sources alternated, its window measured by `aimemory-moobfs-inproc`; Letta's writes in
  place with rename as a variant; updates told to the probers before the oracle's sample), the
  cells, 30 repetitions per claim with bounds on zero counts (rule of three, Clopper-Pearson),
  host conditions, judgements, what each result may claim, the report's shape, about 146 host
  hours in the recommended design, and thirteen decisions, all answered by the maintainer on
  2027-01-02 (frameworks first; E15 with 8 agents at 30 repetitions, 1 and 4 at 7; measurement two
  weeks after the review invitations). ADR-0061 gains a dated note: windows are compared by their
  absolute difference in milliseconds. References §143.

- **`Domain.readable()`: which of these candidates the caller may read** (ADR-0067 step 1,
  roadmap E19, journal 0413; library only, no kernel change). `Domain.readable(names,
  terms=(), method="open")` and `Scope.readable` in `python/src/moobfs/readable.py` answer one
  `bool` per candidate name, with `open()`'s semantics for the calling process (the
  maintainer's decision on ADR-0067): `openat2()` with `RESOLVE_BENEATH | RESOLVE_NO_XDEV |
  RESOLVE_NO_SYMLINKS` and `fstat` by default (a component walk without following links where
  `openat2()` is not offered), `faccessat2()` with `AT_EACCESS` as `method="access"`; up to four
  terms matched on the attributes read through the opened descriptor. `False` covers absent,
  denied, not a regular file, a link or a mount on the way, and names that are absolute, have an
  empty, `.` or `..` component, or exceed 255 bytes; at most 4096 names; an error that does not
  concern one candidate refuses the call. Offline tests on macOS (`python/tests/test_readable.py`,
  34 tests, the 4 Linux-only ones skipped there) and ten negative rounds
  (`python/tests/readable_negative.py`), each failing as it should. The mem0 hybrid gains a
  third read path, `check` (`post`'s order, the candidates asked of `Domain.readable` in
  chunks), as `mem0_run.py --hybrid check`, the harness system `mem0-moobfs-check` and
  `MEM0FW_SYSTEMS` in the guest smoke; `post` and `pre` are unchanged. Step 1's measurement on
  mem0, which decides whether step 2 (a kernel call) is written, was not run: the test host
  was unreachable; its command is in the journal.

- **The comparison harness with all four memory frameworks; three shared changes** (ADR-0061,
  ADR-0064, roadmap E17, journal 0412; exploratory). The Letta, ai-memory and mem0 branches of
  2026-12-31 integrated on one branch (cherry-picked in that order, every conflict additive).
  The maintainer's three shared decisions of 2026-12-31 implemented in `bench/compare-mcp/`:
  one readiness barrier (`readiness.py`, limit `CMCP_READY_TIMEOUT_S`, 300 s) used by every
  framework system, so the LangGraph and Letta clocks also start only once every agent and
  prober is ready, and the mem0 systems run on `langgraphsys._load`; the collector samples
  every role with its descendants (ai-memory's MCP servers, the Letta prober's two processes),
  the mutator alone, and records a missing layer's counter error once (and reads ai-memory's
  counters at the wiki, the mount's root); `run_mutator` tells the probers of an update before
  the oracle's second sample, a permission change after it as before. Offline tests in
  `test_shared_load.py` with negative rounds. Also the maintainer's decision that the
  campaign measures mem0's ranking as its own series at about 0.5 requests a second per agent,
  in the 12 GB guest, against `MockEmbeddings` at that rate (not run). A guest smoke, S1,
  contract series, one repetition per system
  (`langgraph-moobfs`, `letta-plain`, `letta-moobfs`, `aimemory-moobfs-inproc`,
  `mem0-moobfs-post`): no leak in the kernel's judgement, every child ready before t0, every
  update told before its second sample, the fresh medians lower than in the branches' smokes;
  `langgraph-sqlite` and `aimemory-moobfs` (the MCP servers' count) were not run
  ([results](bench/results/2026-12-31-macmini-harness-integration-smoke/README.md)), and follow
  as a small results run. `guest-smoke.sh` gives `langgraph-sqlite` a `--state`, so it runs in
  a guest. ROADMAP E17, `docs/comparisons.md` and the site's comparisons page (both languages)
  state the frameworks' systems as merged.

- **ai-memory in the comparison harness** (ADR-0064 §6, roadmap E17, journal 0409;
  exploratory). `bench/compare-mcp/aimemorysys.py` adds the systems `aimemory-own` (ai-memory
  v3.8.4's own server), `aimemory-moobfs` (option C: the server writes onto MoobFS, the grant
  sidecar mirrors its grants, and every agent and prober reads as its uid through its own
  `python -m moobfs.mcp` server over stdio, with `mcp` 2.4.1 pinned by SHA-256 in
  `bench/memory-frameworks/requirements-mcp.txt`) and `aimemory-moobfs-inproc` (the same reads
  in process, to show the framing's cost); embeddings `none`, one mutation a second (the
  maintainer's decisions of 2026-12-30). A guest smoke at S1, 60 s, both series, one repetition:
  no leak and no miss by ai-memory's grants and no gate difference on any system; option C's
  membership revocation measured in process at a median of 53 ms and at most 64 ms (the
  sidecar's 50 ms poll), which the probes over MCP, at about 6 ms a search, are too slow to
  resolve; the MCP framing cost about 5 ms a call in the guest. ai-memory 3.8.4 offers no
  notification of grant changes that could replace the poll (its sources read; not
  implemented). By the maintainer's decisions of 2026-12-31, option C's revocation window is
  measured by `aimemory-moobfs-inproc` only, and the grant sidecar can read only what changed
  from ai-memory's audit log (`grant_source: audit`, an option; the full grant listing each
  poll stays the default `listing` until runs alternating both sources show a gain; an idle
  audit poll asks for the newest row only), with an offline test against the stand-in
  and a negative round. A rerun of `aimemory-moobfs-inproc` with the audit source
  (one repetition): no leak or miss; the sidecar's lag after the membership revocation 108 and
  84 ms against 63 and 69 ms with the listing, the window's median 78 and 69 ms against 51 and
  51 ms, with the probes themselves later too; not shorter here, cause not separated.

- **Letta Code's memory in the comparison harness** (ADR-0061 and ADR-0064, roadmap E17,
  journal 0408; exploratory). `bench/compare-mcp/` gains the systems `letta-plain` (memfs-v2
  files on ext4, searched Letta's way) and `letta-moobfs` (the same files on MoobFS, one
  `QUERY2` per space), on the open-loop body the LangGraph systems use (`langgraphsys._load`
  takes the systems' module; `letta_run.py`'s own copy of the open loop and its smoke scripts
  are removed). The maintainer's decisions of 2026-12-30 are implemented: one
  `letta_watch.py` per writing user, running as that user and updating only the files it may
  write; the adapter's Letta parser checked on the watchers' path; and a freshness probe that
  reads only the changed memory's description every 2 ms (`--fresh-period-ms`; on MoobFS its attribute through
  the mount). By the maintainer's decision of 2026-12-31 the mutator writes in place, as Letta's
  tools do (`--letta-write inplace`, the default), with a write by rename (keeping mode and ACL)
  as a measured variant; telling the freshness prober before the oracle sample is decided and
  left for the merge of the harness branches. Git's checkout, read in `entry.c`, unlinks and recreates a file rather than
  renaming one; journal 0399's sentence is corrected. Guest smokes at S1, one repetition per
  series and write: no leak, no revocation window, MoobFS's misses as in journal 0399, and every update
  named at its first probe on both back ends (the watchers updated the attributes about 0.5 to
  0.7 ms after the write returned, before the probers were told). Letta Code itself and Letta
  Cloud are not run.

- **mem0 in the comparison harness** (ADR-0061, ADR-0064, roadmap E17, journal 0407;
  exploratory). `bench/compare-mcp/` gains the systems `mem0-app` (one mem0 `Memory` per agent
  and prober process, the LangGraph series' authorization with the application's tables in a
  second Qdrant collection), `mem0-moobfs-post` (the hybrid's default read path) and
  `mem0-moobfs-pre`, each run on a fresh Qdrant 1.21.0 server with a fresh API key, mem0ai 2.2.1
  from the hashed requirements, `MockEmbeddings` and no LLM; the clock starts once every child
  has its `Memory`. A guest smoke at S1, one repetition, both series: no leak in ten
  judgements, revocation windows zero, the hybrids' misses those of journal 0401 to the unit.
  `test_mem0.py` now checks the hybrid's two-step write: a vector left without its file and a
  file without its vector are invisible on both read paths. A create retried after a crash
  named the memory twice; by the maintainer's decision the hybrid now deletes a key's orphan
  point before `add` and both read paths drop a second point of one file (each half tested
  alone; an instance of roadmap E23's pattern). mem0's ranking is an option, off by default
  (`--mem0-rank CACHE`, `mem0_run.py --rank`): fastembed's bge-small embedder, mem0's BM25
  encoder and spaCy from `requirements-mem0-rank.txt` (hashed) and a model cache whose every
  file is pinned by SHA-256 (`mem0-rank-models.txt`, fetched by `mem0_rank_fetch.py`), run
  with `HF_HUB_OFFLINE=1` and checked inside a network namespace with no route out. The smoke,
  rerun after the fix, keeps no leak and the same misses. A first ranking run of
  `mem0-moobfs-post` ran out of memory in its 6 GB guest (each process loads the models), and
  the readiness barrier now gives up after 300 s instead of waiting. Ranking runs now use a
  12 GB guest (`CMCP_MEM=12G`, other runs keep 6 GB): one run had no leak and no miss, but its
  load overran 4 vCPUs (Q2 service p50 886 ms).

- **Roadmap: the memory-framework series' gaps, and ADR-0067 proposed** (journal 0406;
  documentation only). `ROADMAP.md` gains seven proposed items from ADR-0064's series: E19, a
  batch check of candidates for hybrid stores ([ADR-0067](docs/decisions/0067-batch-check-of-candidates.md),
  proposed: the library's `openat2()` or `faccessat2()` check measured first, an ioctl taking
  relative paths and terms only if that measurement asks for it; one bit per candidate, revealing
  nothing an `open()` would not); E20, query expressiveness for the frameworks' filters (after
  E11 step 3); E21, a per-domain generation readable in O(1); E22, an identity kit in the Python
  library; E23, an atomic write pattern for hybrids; E24, a study of memory services across many
  hosts; E25, one convention for content-derived attributes. The kernel items each need an
  accepted ADR, one at a time (ADR-0042). Nothing is implemented or measured.

- **Sign-off record** (journal 0411). 65 of the maintainer's commits merged on 2026-12-30 and
  2026-12-31 (pull requests 287 to 293) carry dependabot's `Signed-off-by:` through an error of
  the signing step; the maintainer certifies the DCO for them in journal 0411, `main` is not
  rewritten. `scripts/check-signoff.sh` now refuses an accepted bot's sign-off on a commit the
  bot did not author, and runs in `make lint` and in CI's sign-off step on every pull request.

- **AI review pass, second batch** (roadmap E2, journal 0400; documentation only). The verifier
  (step 2) read the code of pull request 286 at the commit step 1 reviewed and confirmed its
  four findings (F1 medium, links across domains; F2 and F3 low; F4 a nit), no false positive;
  it checked their fixes on the pull request's branch and found no new defect; an independent
  pass over pull request 287 (the Qdrant back end) agrees it has no finding. One related path
  (renames of a multi-name file across domains) was missed by both steps and found while
  fixing F1. E2 has two batches of three; `ROADMAP.md` and `docs/ai-review.md` say so.

- **Memory frameworks, phase 4: mem0, and Graphiti dropped** (ADR-0064, roadmap E17, journal
  0401; exploratory). `bench/memory-frameworks/mem0_run.py` runs mem0 (`mem0ai` 2.2.1, Qdrant
  1.21.0, `MockEmbeddings`, `infer=False`, no LLM or API key) in the LangGraph series' scenario,
  open loop, probers and policy oracle: on its app back end, with the LangGraph series'
  authorization function, and as a MoobFS hybrid. After the maintainer's decisions of
  2026-12-30 the hybrid keeps each memory's text and metadata only in its MoobFS file (mem0's
  Qdrant point holds the vector, the space, the key and the path; offline tests and a test on
  a real Qdrant server read the payloads back), and its default read path is `post` (mem0
  searches, then each candidate's file is read as the caller), with `pre` (QUERY2 first) kept
  as a measured alternative. Requirements pinned by SHA-256; a configuration page; a guest
  smoke at S1, one repetition: no leak on either back end, revocation windows zero; `pre`
  misses what `MoobStore` misses, `post` has no homogeneity misses but reads every candidate's
  file; both lose a revoked member's own memories and refuse an item shared by ACL to its
  reader's search. `graphiti_probe.py` showed that Graphiti's `add_triplet`
  (`graphiti-core` 1.0.1, FalkorDB) asks an LLM for 59 of 60 writes of one space; the
  maintainer dropped Graphiti from E17 (a dated note in ADR-0064).

- **Comparisons page brought up to the harness's phases 1 to 4** (journal 0396; documentation
  only). `docs/comparisons.md` and the site's comparisons page, in English and Portuguese, now
  list the seven systems of `bench/compare-mcp/` on `main` (floor, MoobFS, two SQL, two FUSE,
  Qdrant), what is not built yet, and what the exploratory smokes (S1, one repetition) show:
  no leak anywhere; MoobFS the only system failing the correctness gate in the realistic series
  (its homogeneity rule, ADR-0063), and missing files made heterogeneous during the load; the
  phase-1 memory-framework result. Nothing is a measured comparison. Retired claims updated.

- **Comparison harness: windows without straddling probes, and LangGraph's stores as systems**
  (ADR-0061 and ADR-0064, roadmap E15 and E17, journal 0397; exploratory). `bench/compare-mcp/judge.py`
  leaves out of a window every probe, and every agent's call, that ended after the file's next
  change started (counted as `straddling`): such a probe could name a revoked file again after a
  grant and stretch the window up to it (1.5 s in journal 0395's runs). Published smokes keep
  their numbers, with dated notes on which would change. The harness gains the systems
  `langgraph-sqlite`, `langgraph-postgres` (one `PostgresStore` per agent process) and
  `langgraph-moobfs`, running ADR-0064's scenario with its own probers, gate (against the
  scenario's policy), judge and `judge --policy`; `bench/memory-frameworks/` keeps the scenario
  and the adapters. A smoke of the three systems on the test host, S1, both series, one repetition each:
  no leak, no revocation window, MoobFS's misses as in journal 0395
  (`bench/results/2026-12-30-macmini-compare-langgraph-smoke/`). The phase 1 smoke judged
  again gives the published numbers; the SQL, FUSE, Qdrant and journal 0395 smokes could not
  be judged again (their raw runs were deleted).

- **Roadmap E3 and E5 closed** (journal 0402). E3: the last negative rounds of step `stackcve`
  ran on Debian 6.12.111 and 7.3.4, each a throwaway change to the layer kept outside the tree:
  the lower ACL and file-flag calls run as the mounter fail only the ACL case and only the
  file-flag case, and a round that judges directories on the layer's stale inode and creates as
  the mounter fails only the creation-through-a-held-descriptor case. `tests/stackcve.c stale`
  now judges all nine cases before failing and names the failing ones. Step `stackcverm` (`caprm`, the regression test of journal 0334) now runs as part of `stackcve`. E5: the count of
  reproduced findings (5 of 5 run) and the recorded cost of reproduction gathered from journals
  0332 to 0358, with what was never recorded (tokens after the search, the first KVM
  reproduction's duration, any person's time).

- **Kernel correction: errors while a query checks its results** (ADR-0065 option E, issue
  [#269](https://github.com/studiomoob/llmoobfs/issues/269), journal 0392): the per-result check
  of `QUERY`, `QUERY2`, `QUERY2_BATCH` and `QUERY3` no longer turns every error but `ENOMEM` into
  a silent omission. Denials and vanished paths are still left out; `ENOMEM` and `EINTR` refuse
  the call; any other error (an `EIO` from the lower, for example) refuses the whole call where
  the caller is entitled to the file (a scoped query on a homogeneous domain, or a `getxattr`
  error after the read checks passed) and is left out elsewhere, so that no reply depends on a
  file the caller may not read; the root-only tracepoint `moobfs_query_check_error` records
  each. No UAPI change. Test: VM suite step `checkerror` (device-mapper error segments on ext4,
  the whole device on XFS and, on 7.3.4, btrfs; on 6.12 btrfs's metadata stays cached),
  with a negative round; `docs/spec-query-v2.md` §4.2 and `docs/spec-m3.md` carry dated notes.

- **ADR-0063, ADR-0064 and ADR-0065 accepted** by the maintainer on 2026-12-29 (journal 0394).
  ADR-0063 (E16, planned): path "B then C", feature 1 a one-bit "files not evaluated for you"
  signal in the reply, completed or reported by the Python library and the MCP server, in
  progress on a branch; feature 2, partitions by permission signature, only after feature 1's
  evidence. ADR-0064 (E17, planned): ai-memory and other one-user servers by option C (writes
  through their own server, a sidecar mirroring grants into groups and ACLs, reads through
  `moobfs.mcp` as each uid), option A once as a transparency check; LangGraph in process only,
  no `langgraph-api`; Graphiti kept, its LLM-bound writes noted as a cost. ADR-0065 (E18):
  option E as a correction, tracepoint only, whole-call failure; implemented in pull request
  283 (journal 0392), merged on 2026-12-29; E18 done. Status lines, dated decision sections, ROADMAP, comparisons,
  references and retired claims updated. Documentation only.

- **Memory frameworks, phase 3: ai-memory by option C and option A** (ADR-0064, roadmap E17,
  journal 0398; exploratory). ai-memory v3.8.4, its release binary pinned by hash, runs
  unchanged with no LLM and no embeddings. `bench/memory-frameworks/aimemory_run.py` drives its
  server through MCP with one user and API key per test user (each space a restricted project
  with grants per project, the public space an `open` project, as the maintainer decided on
  2026-12-30). Option C writes through that server onto the MoobFS mount, with a root
  sidecar (`aimemory_sidecar.py`) that mirrors the project grants into groups and ACLs and the
  pages' fields into typed attributes, and agents that read through `moobfs.mcp`'s tool code as
  their own uids; option A puts the server's wiki on the mount once. Smoke in a guest, S1, one
  repetition: no leak and no miss by ai-memory's grants on any back end, the lower kernel
  agreeing with the grants before and after; option C's membership revocation closes after the
  sidecar's 50 ms poll (max 62 ms, 0 on the app back end); judged by the judge of pull request
  289; the scenario's item events cannot be
  expressed in ai-memory (no per-page permission), so every back end leaks by the full policy.
  Results in `bench/results/2026-12-30-macmini-memfw-aimemory-smoke/`; ADR-0064 has a dated note
  on ai-memory's mutation rate (1/s only). No `layer/` change.

- **Memory frameworks, phase 1: LangGraph in an open-loop run** (ADR-0064, roadmap E17, journal
  0395; exploratory). `bench/memory-frameworks/memfw.py run --open-loop` runs the agents, one
  prober per user and the mutator in parallel, so ADR-0061's judge also measures revocation,
  grant and freshness windows; `--store postgres` adds `PostgresStore` (PostgreSQL 17 in a
  container); LangGraph and its stores are pinned by hash in
  `bench/memory-frameworks/requirements-langgraph.txt`, for the test host only; `memfw.py
  revoke-windows` counts only probes that ended before the memory's next change. Smoke on the
  test host, S1, one repetition per store and series: no leak on any back end, by either
  oracle (phase 0's leak on update did not recur with the library 0.1.1); revocation windows
  zero; MoobFS's misses are phase 0's (the homogeneity rule, ADR-0063).
  Results in `bench/results/2026-12-29-macmini-memfw-langgraph-smoke/`; latencies and windows
  are not a comparison.

- **Memory frameworks, phase 2: Letta Code** (ADR-0064, roadmap E17, journal 0399;
  exploratory). Letta Code's memfs-v2 layout and selection were read from the pinned
  letta-code v0.34.130 (commit `02d303ef`, source hashes in
  `bench/memory-frameworks/letta_select.py`) and ported; Letta Code itself was not run (an agent
  session needs a model; no account or key was used). `bench/agent-trials/letta_adapter.py`
  now reads memfs-v2 (`core`, `index`, `deferred`, `skills`) and updates one file at a time;
  `bench/memory-frameworks/letta_watch.py` keeps its attributes fresh from inotify;
  `letta_run.py` runs the scenario on Letta's files on plain ext4 (Letta's way: list, read,
  parse) and on MoobFS (one `QUERY2` per space). Offline tests: `test_letta.py` (22). Smoke in
  one guest, S1, one repetition per back end and series: no leak by either oracle; MoobFS loses
  on misses (the homogeneity rule, as in phases 0 and 1) and on privilege (a root watcher); the
  watcher's lag (about 1 ms) stayed under the probe period, so no freshness loss was visible;
  searches 6 to 7 times faster at the median on MoobFS, one repetition. Results in
  `bench/results/2026-12-30-macmini-memfw-letta-smoke/`.

- **Comparison harness, phase 4: the `qdrant` back end** (journal 0391, ADR-0061 §6 (c), on a
  branch, not merged): `bench/compare-mcp/qdrantsys.py` runs Qdrant on 127.0.0.1 with an API
  key only root holds, a root sync agent that follows the lower with fanotify and keeps one
  collection (one point per file, a constant 4-dimensional vector, a payload with the path, its
  ancestors, the typed attributes and `readers`, the uids the kernel's rule lets reach and read
  the file), and a broker that reads the caller's uid from `SO_PEERCRED` and adds `must: readers
  = <uid>` to every request. `harness.py run --system qdrant --qdrant BINARY --state DIR`.
  Offline tests: `python3 -I bench/compare-mcp/test_qdrant.py` (10 tests, a stand-in for
  Qdrant's REST API). The correctness gate passed in both series in a guest with Qdrant 1.21.0
  after a fix found by its first run (Q3 one file short: a `range` on nanosecond times missed
  ties); an exploratory smoke at S1 found no leak and no miss
  (`bench/results/2026-12-29-macmini-compare-qdrant-smoke/`). No comparison is claimed.
  Rebased on phases 2 and 3 on 2026-12-29 (journal 0391's dated note): the seven systems side
  by side in `harness.py`, and `qdrant`'s client names its tree (`be.tree`), which phase 3's
  agents read; one more offline test (11).

- **Python library 0.1.1: replacing an item keeps a narrower mode, owner and ACL** (journal
  0387, security advisory
  [GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj)): `publish(..., replace=True)`, and with it `MoobStore.put` and the MCP `write` tool with
  `replace`, gives the new file the replaced file's owner, group and access ACL, and a mode no
  wider than that file's; it raises `PermissionError` when it cannot keep that owner and group.
  `widen=True` keeps the earlier behavior. Tests: `python/tests/test_replace.py`, and on a
  mounted layer `python/tests/replace_mounted.py` in the suite's `pylib` step. Published to PyPI from
  the tag `py-v0.1.1` on 2026-12-28, the advisory the same day; status pages and security
  operations carry dated notes.

- **apt: 0.8.0 published** (journal 0380): the deploy after pull request 268 built the 11 packages
  again from their tags, matched them with the index and signed it; `make apt-live-test` installed
  `moobfs-dkms` and `moobfs-tools` 0.8.0 from the published repository with the project's key.
  The surfaces say "published"; the README no longer says "one tested kernel".

- **ADR-0065 (proposed): errors while checking query results** (issue #269, roadmap E18, journal
  0390). `caller_may_read()` leaves a candidate out on any error other than `ENOMEM`, so an `EIO`
  from the lower silently shortens a `QUERY`, `QUERY2` or `QUERY3` answer, against
  `docs/spec-m3.md`. The ADR weighs failing the call on every operational error and reporting a
  per-reply bit (both rejected: every checked candidate already matched the query, so either
  would tell a caller that a file holding its value exists, even one it may not read), keeping
  the omission and documenting it, and retrying; it recommends deciding by entitlement: refuse
  the call where the caller's right to the file is already established (a scoped query in a
  homogeneous domain, an error after the read and listing checks passed), fail closed with a
  root-only tracepoint elsewhere. Prior art (`nftw()`, XFS bulkstat, `getdents`, fanotify,
  `statx`, btrfs tree search, plocate) in `docs/references.md` §121; a fault-injection test plan
  with `dm-error` and `dm-flakey`. No code changed.

- **Agent memory frameworks on two back ends, proposed** (ADR-0064, roadmap E17, journal 0386).
  Each memory framework would run twice in one multi-user scenario: on its default store,
  where isolation is an application filter, and on MoobFS, where the kernel decides
  permission. The frameworks are LangGraph's store, Letta Code, ai-memory, mem0 and Graphiti,
  and they stay clients, not competitors.
  - **Prototype:** `bench/memory-frameworks/` has the scenario, a policy oracle, LangGraph
    drivers for both back ends, the Letta Code MemFS layout, `--dry-run` and 12 offline tests.
    It writes ADR-0061's run-directory format, so that harness's judge counts the results.
  - **Smoke runs (exploratory):**
    - LangGraph's `InMemoryStore` and `SqliteStore`: 0 leaks and 0 misses.
    - `MoobStore` in a guest: the realistic series lost every group space written by several
      members to the homogeneity rule. Judged against the scenario's policy, the contract
      series showed one leak: an item made private became readable again after an update,
      because `MoobStore.put` republished with the domain's mode, which the library 0.1.1
      fixes ([GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj)).
  - **Unchanged:** `layer/`, the UAPI and the library.

- **Comparison harness, phase 3: the FUSE back ends** (journal 0389, ADR-0061 §9; exploratory,
  before E10's outside review of the opponent): `bench/compare-mcp` runs `fuse-kernel` (E10's
  root daemon, `--authz kernel`, passthrough, io_uring, `allow_other`) and `fuse-user` (one
  daemon per user, `--authz self`, io_uring) with `bench/e10/e10fs` unchanged, through its
  control file on either query channel; 19 offline tests. A smoke at S1 in a guest passed the
  correctness gate for both systems in the contract and the realistic series, with no leak;
  `fuse-user` missed files changed behind its daemons, as E10's hypothesis H5 predicts. No
  measured result and no public claim.

- **apt: the index for 0.8.0** (journal 0380, maintainer's approval of 2026-12-28): the seven
  packages of `v0.8.0-experimental` (`moobfs-dkms`, `moobfs-tools` and, for the first time,
  `python3-moobfs`, `moobfs-file-manager`, `nautilus-moobfs`, `nemo-moobfs`, `dolphin-moobfs`)
  join those of `0.7.0` and `0.6.2` in `site/apt/expected` and the index, from two builds that
  agreed (CI run 52298832563 and the test host, snapshot `20261225T000000Z`). Built; published
  once the pull request merges. `scripts/apt-index.sh` now indexes every package of its
  directory, not only `moobfs-*`, which would have left four of them out and failed the deploy.
  `docs/faq.md` question 9 no longer lists published packages as not implemented.

- **Old journals left "in progress" or "pending"** (journal 0381, audit item B13): dated notes
  close 25 journals whose status had gone stale: 0016, 0020, 0025, 0128, 0129, 0147 (superseded
  by journal 0313), 0248, 0250, 0253, 0259, 0273 and 0308, then 0023, 0024, 0125, 0146, 0149,
  0150, 0176, 0178, 0179, 0184, 0203, 0263 and 0283, each with the merge or journal that ended
  it; the history index follows. No other text of those journals changed.
- **Old journals left "in progress"** (journal 0381, audit item B13): dated notes close
  journals 0016, 0020, 0025, 0128, 0129, 0147 (superseded by journal 0313), 0248, 0250, 0253,
  0259, 0273 and 0308, with the merge or journal that ended each; the history index follows.
  No other text of those journals changed.

- **Release provenance by GitHub artifact attestations** (ADR-0062 accepted 2026-12-28, journal
  0384): `.github/workflows/release.yml` drops the archived `slsa-github-generator` and attests
  the source archive with `actions/attest` v4.2.2 pinned by SHA, attached as
  `llmoobfs-<tag>.intoto.jsonl`; its publish job verifies the draft's archive and provenance
  before publishing. New `scripts/verify-release.sh` verifies any tag (SHA-256, Sigstore bundle,
  provenance in either form, GitHub's release attestation) with a negative round; it accepted
  `v0.8.0-experimental`, whose generator provenance it also checks with `gh attestation verify`.
  `scripts/check-pins.sh` now refuses any action not pinned by commit SHA. Releases up to
  `v0.8.0-experimental` keep their provenance and commands (`docs/security-operations.md` §4).
  Not exercised by a tag yet.

- **ADR-0063 (proposed): heterogeneous files in query answers** (issue #272, roadmap E16, journal
  0385). The homogeneity rule leaves files with another owner, a narrower mode or an extended ACL
  out of every `QUERY2` answer, with no signal; the first harness smoke (exploratory) had 0 leaks
  and 16 767 misses on a multi-user tree. The ADR weighs a per-result check of those files
  (rejected: its cost depends on values the caller cannot read, the timing channel ADR-0009
  closed), a "not evaluated" signal in the reply, partitions by permission signature decided by
  one kernel check per signature before the scan, and the status quo; it recommends the signal
  first, then the signature partitions, each its own kernel feature. Prior art in
  `docs/references.md` §116. No code changed.

- **The Python library is stated as tested with the module 0.8.0** (journal 0382): the library in
  the tree is that of `moobfs` 0.1.0, and the tag's KASAN run printed `MOOBFS_PYLIB_PASS` and
  `MOOBFS_FORMS_PASS`; `python/README.md` and the status pages updated. The PyPI page keeps
  0.1.0's text until the next library release.

- **`make rpm-live-test`: the RPM packages from the published channels** (ADR-0056, journal
  0368; implemented, not run: the channels are created after the tag `v0.8.0-experimental`). In
  the Secure Boot and SELinux VM of `make rpm-test`, `vm/rpm-test/guest.sh` in a channel mode
  (`MOOB_RPM_SOURCE=channel`) enables the COPR repository `studiomoob/moobfs` on Fedora 45 or adds
  the OBS repository `home:studiomoob:moobfs` on Tumbleweed, imports the channel key only after
  its fingerprint equals `MOOB_COPR_KEY_FPR` or `MOOB_OBS_KEY_FPR` (required, no default), installs
  both packages with signature checks on, and checks their origin, the signing key and `rpm -K`;
  with `MOOB_RPM_EXPECTED_DIGESTS`, the file digests of `moobfs-dkms` (else
  `CHANNEL_DIGESTS: SKIPPED`). Then DKMS's build and signature for the listed kernel, the MOK, the
  layer with the SELinux rule, the Tumbleweed `dkms.service` step and the removal, without the
  kernel upgrade. A missing channel stops before any VM boots (`CHANNEL_MISSING`). `make
  rpm-test` is unchanged in behaviour (diff review; not run). Checked: `make lint`, `sh -n`, `git
  diff --check`, the refusals without a fingerprint and with the channels missing.

- **The passthrough test's readahead check no longer races the page cache** (issue 262, journal
  0378): `tests/passthrough.c` retries the lower's `POSIX_FADV_DONTNEED` for up to 2 s before the
  readahead check, as the fadvise check already does, and prints its tries. On pull request 261 a
  single try left a 2 MiB folio's 512 pages resident on the Tumbleweed guest. Passed on ext4,
  btrfs and XFS on the test host; the negative round without the layer's fadvise forwarding
  still fails.
- **Public surfaces brought in step after `v0.8.0-experimental`** (journal 0377, from an audit of
  2026-12-25). The landing page no longer says the tags come without packaging or support and
  names UAPI v3, the supported tag, the apt repository and PyPI, with E14 and stage-3 cards; the
  test guide lists every kernel `make install` accepts and says the Debian packages are
  published; ADR-0031 reads "accepted" on every page; the README, the site and the FAQ name the
  two 72-hour syzkaller campaigns and the KASAN kernels of the harness; the README's security
  property covers scoped calls; ROADMAP records step (3) done, E10 free to start and the public
  release met; help-wanted and ROADMAP move issue #195's route to `v0.8.0-experimental` (the
  issue's own text is the maintainer's to edit); the current-state sections of adoption-risks and
  security-roadmap start from the tag; ADR-0049 and distribution-strategy §8 gain dated notes that
  stage 3 is met. A directory rename is no longer described as giving false negatives until
  remount: since ADR-0012 the next query builds the renamed domain again (matrix, architecture
  overview; dated corrections in distribution-strategy). The old wordings are in
  `docs/retired-claims.txt`.
- **Correction to the notes of `v0.8.0-experimental`** (journal 0377): ADR-0059 is accepted and
  `moobfs` 0.1.0 is on PyPI; the entry "The Python library is prepared for PyPI; nothing is
  published" describes the state of 2026-12-18, and the install from PyPI in a fresh environment,
  listed there as not checked, was checked on 2026-12-22 in a clean container, with the
  attestations verified (journal 0359). The tagged section is left as released.

- **Phase 2 of the comparison harness: `sql-root` and `sql-user`** (ADR-0061 §6 (a), roadmap
  E15, journal 0388). `bench/compare-mcp/sqlindex.py` and `sqlfollow.py`: a SQLite wide-table
  index with composite indexes for Q1–Q5; `sql-root`, a root fanotify follower
  (`FAN_MARK_FILESYSTEM`, `FAN_REPORT_DFID_NAME`) keeping modes, owners and ACLs, and a broker
  that learns the caller from `SO_PEERCRED` and `/proc` and filters answers with the kernel's
  own permission rule; `sql-user`, one inotify follower and index per user, indexing what that
  user can list and read. The harness's `--state`, `backend.json` and daemon process trees in
  the collector; the judge is unchanged; 23 offline tests (9 new). A smoke at S1 in a guest
  (one repetition, exploratory, not a comparison; the guest kernel needs `CONFIG_FANOTIFY=y`):
  both back ends passed the correctness gate with 0 differences in the contract and the
  realistic series, with no leak and no miss under load.

- **ADR-0061 accepted (2026-12-28); phase 1 of the comparison harness** (roadmap E15, now
  planned; journal 0379). `bench/compare-mcp/`: the seeded permission overlay, the query mix on
  an open-loop schedule per agent, the mutator with the lower kernel as oracle, probers,
  resource samples, a judge (leaks, misses, revocation, grant and freshness windows, latency,
  the export to `bench/compare.py`), the correctness gate and `--dry-run`, for `floor` and
  `moobfs` at the engine level; 14 offline tests. A smoke at S1 in a guest (Linux 7.3.4, one
  repetition per system, exploratory, not a comparison) ran every component: no leak and no
  revocation window on either system; MoobFS failed the gate (320 differences) because its
  homogeneity rule leaves out the overlay's group-domain and mixed-mode files. The maintainer
  then decided (2026-12-28; ADR-0061 §2.1, §7 and §12.4 amended before any number): two series,
  the measured one on a contract overlay (`--overlay contract`, the default, gate stops) and the
  realistic one (`--overlay realistic`, its left-out files counted as MoobFS's misses); the
  common MCP server with pluggable back ends lives inside the harness, the published library
  unchanged. No MCP level, C client or calibration yet. No change to `layer/` or the UAPI.

- **Tumbleweed re-pinned to its 7.3.10 kernel** (journal 0383, the maintainer's decision of
  2026-12-23 in journal 0367). The native CI job, now `Native Linux VM (Tumbleweed 7.3.10-1)`,
  and `vm/distro-kernel.sh` install `kernel-default` 7.3.10-1.1 from history snapshot 20261226,
  which `scripts/build-rpms.sh` also takes for its toolchain. `make rpm-test MOOB_DISTRO=tumbleweed`
  starts from the Snapshot20261221 cloud image (7.3.9-1-default, kept in the test host's cache)
  and upgrades to 7.3.10-1-default, with the unlisted 7.3.10-1-kvmsmall, pinned by SHA-256.
  `scripts/check-pins.sh` checks that the upgrade target is the native job's release with the
  same hashes. The listed `7.3.*-*-default` row is unchanged. The pins expire with the history
  snapshots, about 2027-01-15 (20261221) and 2027-01-20 (20261226).
  On the test host both runs passed: `make rpm-test` (7.3.9 to 7.3.10, Secure Boot, SELinux
  enforcing) and the native suite on 7.3.10-1-default (`MOOBFS_LAYER_PASS`, `MOOBFS_ACCEPTANCE_PASS`).

- **Scorecard pinning** (journal 0375): `vm/Dockerfile` writes `FROM ${MOOB_BASE}` so that
  Scorecard reads the pinned digest (to be confirmed by the CI's VM jobs);
  [ADR-0062](docs/decisions/0062-release-provenance-after-slsa-generator.md), proposed, replaces
  the archived SLSA generator by GitHub artifact attestations pinned by SHA. `release.yml` is
  unchanged until the ADR is decided. *(ADR-0062 was accepted and applied on 2026-12-28, entry
  above.)*

- **Documents for the OpenSSF Best Practices silver level** (journal 0374, maintainer's decision
  of 2026-12-25): `GOVERNANCE.md` gains "Roles and responsibilities" and "Continuity of access"
  (the PyPI project and the badge entry still depend on one account); `ROADMAP.md` a horizon to
  2027-12 and a list of what the project will not do; a new `docs/assurance-case.md` (threat
  model, trust boundaries, claims and evidence, design principles, CWE countermeasures, residual
  risks), linked from `SECURITY.md`. No code changed. The form is not filled yet.
- A comparisons area: [docs/comparisons.md](docs/comparisons.md) and the site's comparisons page in English and Portuguese, generated by `scripts/site-journey.py`, collect every measured comparison with alternatives (M4 against SQLite and `udx`, the agent trials, the G6 client), each with its journal, state what is not compared yet (FUSE, vector stores, indexers) and describe the proposed use-driven harness (ADR-0061, pending at the time; accepted 2026-12-28, journal 0379); journal 0373.
- **ADR-0061 (proposed): a use-driven comparison harness** (roadmap E15, journal 0372). Designs,
  without implementing it, a reproducible comparison for agents reaching files through MCP
  servers as several Unix users over one tree: MoobFS against SQLite with a fanotify or inotify
  follower, E10's FUSE opponent and Qdrant with a payload filter on a copied reader list, with
  `find` + `getfattr` as the floor; permission changes during load (including changes behind the
  layer, measured rather than excluded); latency, revocation and grant windows, leaks and misses
  against the lower kernel's own decision, freshness, resources, privilege and cold start; the
  M4 statistics; what counts as MoobFS losing and what each loss triggers. Nothing measured.
- **M1: FIEMAP over the whole range works again on Debian 6.12.117 and later** (issue 254,
  journal 0371). `moob_iomap_begin()` in `kernel/main.c` returned `-EINVAL` past the object's
  aligned end; since stable commit `512d832beec8` (6.12.117) `iomap_fiemap()` returns that error,
  so FIEMAP with `fm_length = ~0` failed with `EINVAL`. Past the end it now reports a hole
  (`IOMAP_HOLE`, `IOMAP_NULL_ADDR`), as zonefs does. `tests/mounted.c` also checks that FIEMAP
  from the end of the extent returns no extent and no error, which fails without the fix on
  6.12.111 too. Tested on 2026-12-24 on the test host: the M1 phase of `make vm-test`
  (`MOOB_ONLY=demo`) passed on 6.12.111 and on 6.12.122 (the latter with the kernel case of
  branch `claudiofp/debian-6-12-122` added to the clone, uncommitted) and failed without the fix
  on both; `make checkpatch` and `make lint` passed. Not run under KASAN: the KASAN harness loads
  only the layer. With this fix the skip of M1 from 6.12.117 that journal 0369 added to
  `vm/in-container.sh` is removed: M1 is left out on 7.x only and runs on 6.12.122 again.

- **The Arch recipe is at 0.8.0** (journal 0376): `packaging/arch/PKGBUILD` and `.SRCINFO`
  take the tag `v0.8.0-experimental` and its published SHA-256; `make arch` and `make arch-test`
  passed on the test host. Not published; the AUR does not take new accounts yet.
- **Debian's 6.12.122 is a supported kernel** (journal 0369; merged after the tag
  `v0.8.0-experimental`). Tested on 2026-12-23/24: full `make vm-test`, fstests `quick` over
  ext4, btrfs and XFS (630, 629 and 630 passed, no failure) and the local KASAN/lockdep suite on
  6.12.122, all passed. The M1 module was left out from 6.12.117 for these runs (issue #254);
  it runs there again with the fix of journal 0371 above.
  `scripts/supported-kernels` (so `make install` and DKMS) lists `6.12.122+deb13-amd64`, and the
  surfaces that name the supported kernels say so; `scripts/repro-ko.sh` knows its headers.
  The image case and job:
  `MOOB_DEBIAN_KERNEL=6.12.122 make vm-test` installs `linux-image-6.12.122+deb13-amd64` and its
  headers at `6.12.122-1`, what trixie-security ships since 2026-12-16, from that suite's
  snapshot of `20261222T120000Z` with `check-valid-until=no`; a CI job
  `Native Linux VM (Debian 6.12.122)` runs it, not as a required check. The default kernel of
  `make vm-test` stays 6.12.111, as journal 0366 decided before the tag. The
  evidence of the listing: the full suite, KASAN on upstream 6.12.122 and fstests `quick` on
  ext4, btrfs and XFS on the test host.
- **`make rpm-test` on Fedora 45 takes its start kernel from Koji** (journal 0367). Fedora 45's
  `updates` replaced `7.3.9-300.fc45` with 7.3.10 by 2026-12-22, and phase `p` installed 7.3.9
  from there by name. It now downloads Koji's five 7.3.9 RPMs, checks each against a SHA-256 pin
  (the four that `vm/distro-kernel.sh` also pins carry the same hashes, which
  `scripts/check-pins.sh` now checks) and installs the files; the kernels and the upgrade it
  tests are unchanged. Tumbleweed has no permanent archive: its cloud image has left the mirrors
  (the test host's cache keeps it) and history snapshots 20261216 and 20261218 go in January
  2027; the test now fails with a message naming the missing image or snapshot. Arch's pins
  already come from the Arch Linux Archive.

## v0.8.0-experimental — 2026-12-25

The first tag of stage 3, the public release ([ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md)),
named by the maintainer on 2026-12-21 (journal 0363) and prepared the same day (journal 0365).
A minor version by journal 0284's rule: since `v0.7.0-experimental` the UAPI header gained the
request flag `MOOB_QUERY2_F_SCOPED` of `QUERY2`, `QUERY2_BATCH` and `QUERY3` and the feature bit
`MOOB_FLAG_QUERY_SCOPED` (roadmap E14, ADR-0054, journal 0354), an addition that leaves the
earlier commands' sizes, offsets and numbers unchanged; the on-disk conventions did not change;
the module version is `0.8.0`. It carries every change on `main` since `v0.7.0-experimental`
listed below: E14 in the kernel, the Python library, the MCP server and the C tool; Arch Linux,
Fedora 45 and openSUSE Tumbleweed on 7.3 in the matrix (ADR-0060), with the recipes and install
tests of their packages (ADR-0056, ADR-0057), not published; the Python library's PyPI
workflow (ADR-0059), which published `moobfs` 0.1.0 on 2026-12-22 from its own tag `py-v0.1.0`. Stage 3's syzkaller criterion (ADR-0051, journal 0363):
met. The campaign on snapshot `main-4a01a26f` (`main` at `4a01a26f`, whose `layer/` and UAPI header equal the tag's) fuzzed for 72 hours, from 2026-12-21 20:41 to 2026-12-24 20:41 Brasília time, with no interruption: 2,896,341 executions, a corpus of 1,145 programs and coverage 15,949, which last grew 7 hours before the fuzzing ended (0.0 % growth over the last 24 hours, under ADR-0051's 1 % limit). No crash directory and no open report. Its replay (ADR-0032) ran from 2026-12-24 20:41 to 2026-12-25 00:55 and finished: 1,164 of 1,164 programs replayed, none failed. Full VM suite and local KASAN/lockdep suite on the tagged commit: both passed on the release commit `f71b543b` (full `MOOB_VM_KVM=1 make vm-test`, rc 0, 2026-12-22, 1,347 s; full `sh vm/kasan-local.sh`, rc 0, ended 2026-12-23, 13,532 s, no kernel diagnostic), which differs from the tagged commit in documents only (maintainer's decision of 2026-12-22, journal 0365). From this tag the
latest stage-3 tag and `main` are supported, with no backports (`SECURITY.md`, ADR-0049 item
6). Its source archive is to be signed with Sigstore and to carry SLSA provenance, as before; no
binaries are attached, and its packages are a separate decision. No independent human review of
the kernel code.

- **The VM suite's Debian 6.12 kernels come from snapshot.debian.org** (journal 0366). On
  2026-12-22 Debian's mirrors dropped `6.12.111`, `6.12.113` and `6.12.115+deb13.1` (trixie-security
  lists only 6.12.122), and `make vm-test`, the required `Native Linux VM` check, the 6.12.113 and
  6.12.115 jobs and the mutation workflow failed at `apt-get install`. `vm/Dockerfile` adds
  trixie-security's snapshot of `20261215T000000Z` as a source for those cases and the s390x
  6.12.111 case, with `check-valid-until=no`, as the 7.3 cases do with sid's; the pinned packages
  and versions are unchanged. The static-analysis image (`make static`, `make mutants-check`,
  the static job), the cloud-image harnesses (install, workspace, fm, bench, container, package
  and apt tests) and `scripts/repro-ko.sh` add the same source before their `apt-get update`
  (the apt tests remove it again after installing the headers). `docs/operations.md` gives the
  same source for installing a listed kernel by hand.
  Tested on 2026-12-22: the full `MOOB_VM_KVM=1 make vm-test` on 6.12.111, 6.12.113 and
  6.12.115, the static image and `make workspace-test` on the test host, the s390x case (four
  steps) on the LinuxONE host, and the pull request's CI. Tags made before this change cannot
  build these images any more.
- **Stage-3 campaign prepared; module version `0.8.0`** (journal 0363). The maintainer named
  the stage-3 tag `v0.8.0-experimental` and decided that the 72-hour campaign's replay must
  finish (ADR-0051, note of 2026-12-21). `layer/main.c` carries `MODULE_VERSION("0.8.0")` before
  the campaign's snapshot. The syzkaller description gains `QUERY2`, `QUERY2_NEXT`,
  `QUERY2_BATCH` and `QUERY3` calls with `MOOB_QUERY2_F_SCOPED` always set and two seeds that
  query a directory below the domain; `vm/syzkaller-local.sh` enables `QUERY3`, which the manager
  had never generated, and the scoped calls. The campaign itself has not started.
- **The Python library is on PyPI: `moobfs` 0.1.0** (ADR-0059, journal 0359; 2026-12-22).
  `pip install moobfs` (<https://pypi.org/project/moobfs/0.1.0/>). The tag `py-v0.1.0` on
  `cdc1df79` ran `.github/workflows/pypi.yml` (run 51113898588): the tag, `pyproject.toml` and
  `__version__` agreed, the two builds were equal, `twine check --strict` passed, and the publish
  job uploaded by Trusted Publishing from the environment `pypi` with PEP 740 attestations.
  SHA-256: wheel `moobfs-0.1.0-py3-none-any.whl`
  `49be6198b6887c1ac7ec841cc2bfe8b270f8af37f9d5de59aeb8509c0c174029`, sdist
  `moobfs-0.1.0.tar.gz` `aab244a456769d2868fc3c54b58fbdcec3b566bd5732c4726b20fd0c029d86d2`. The
  maintainer's PyPI account holds the project, with 2FA; the environment `pypi` takes `py-v*`
  tags only, with no secret and no administrator bypass, and a tag ruleset forbids moving or
  deleting `py-v*` tags (`docs/security-operations.md` §1). The library's version is its own,
  not the module's. Not checked yet: an install from PyPI in a fresh environment.
- **The Python library is prepared for PyPI; nothing is published** (ADR-0059, proposed;
  journal 0359). `.github/workflows/pypi.yml` builds `moobfs` on a tag `py-v<version>` (the
  library keeps its own versions; the tag must equal `pyproject.toml` and `__version__`), with
  `build` and `twine` pinned by hash (`python/release-requirements.txt`), builds twice and
  requires equal bytes (`scripts/sdist-normalize.py` makes the sdist reproducible; the wheel
  already is), runs `twine check --strict` and the tests against the installed wheel, then
  publishes by Trusted Publishing from an environment `pypi` with PEP 740 attestations: no API
  token, no secret. The library's metadata gains project URLs, keywords and classifiers (Python
  3.9 to 3.14, where its tests passed); its README opens with what the PyPI page needs (status,
  Linux only, works without the module through the walk, the module version it was tested
  with) and carries the MCP registry's `mcp-name:` marker; `python/MANIFEST.in` adds the test
  helpers to the sdist. Not run on GitHub: the PyPI account, the pending publisher and the
  environment are the maintainer's steps (journal 0359). Done and published on 2026-12-22: the
  entry above.
- **UAPI: scoped queries (roadmap E14, ADR-0054, spec-query-v2 §4.7, journal 0354; merged in
  PR #245).** A new request flag, `MOOB_QUERY2_F_SCOPED` (bit 0 of
  `flags`, a field checked for zero until now; `base.flags` in `QUERY3`), lets `QUERY2`,
  `QUERY2_BATCH` and `QUERY3` run on a directory below the domain directory and answer only for
  files below it, with paths relative to it; each result is proven by a lookup from that
  directory, so mounts inside the scope hide what they cover, and compared by inode number and
  generation. The caller needs read and search on the scope and on every directory between the
  domain directory and the scope, and search on the domain directory, so a scoped answer is never
  wider than the unflagged answer on the domain directory (the maintainer's decision after the
  AI-assisted review of 2026-12-18). `GET_INFO` sets `MOOB_FLAG_QUERY_SCOPED` (0x80).
  No structure, size, offset or command number changed; unflagged requests are unchanged on
  every descriptor; an older module refuses the flag (`ENOTTY` below the domain, `EINVAL` on it).
  The Python library and its MCP server (the next entry, journal 0361) and the C tool's
  `moobfs query --scoped` (journal 0362) use the flag. New VM step `scopedquery` (`tests/scoped.c`).
  `docs/security-property.md` states the property for scoped calls, and
  `scripts/check-retired-claims.sh` now checks it.
- **Python library and MCP server: scoped queries (roadmap E14, journal 0361; merged in
  PR #246).** `moobfs.Scope(directory)` opens a
  directory of a domain once and sends every `QUERY2`, `QUERY2_BATCH` and `QUERY3` on that
  descriptor with `MOOB_QUERY2_F_SCOPED`; paths come back relative to it, and `query`, `batch`,
  `find` (whose cursor is bound to the scope) and `values=` work as on a `Domain`. An older
  module, detected by `GET_INFO`'s `MOOB_FLAG_QUERY_SCOPED` or by one probe query when the
  mount root is out of reach, raises `ScopeUnsupported`, as do domains or the index off; it is
  an `OSError` and deliberately not a `KernelUnavailable`, so code that falls back on that
  class does not catch it. The library never answers a scope from the domain or from a walk,
  which would widen it. `ENOENT` raises `ScopeRemoved`, `EACCES` `PermissionError`. A scoped
  call refused with `EAGAIN` (directories renamed between its chunks) is sent again up to four
  times. **Changed for every query:** `EAGAIN` now raises `QueryRefused` (before, a bare
  `BlockingIOError`), so a `Domain` with `on_refusal="scan"` answers it from the walk. Values the
  library reads for a `Scope` come from the file found below the scope with `openat2(2)`
  (`RESOLVE_BENEATH`, no mount crossing, no links) where available and only when its device and
  inode are the result's; a `Scope` is safe to close while another thread queries it. `python -m moobfs.mcp --scope DOMAIN/DIR` confines every tool to one
  directory, opened at start without following links; the tools then take no domain argument
  and the server refuses to start without scoped queries. The C tool's scoped mode is
  `moobfs query --scoped` (below).
- File-manager integrations (ADR-0058, accepted on 2026-12-22; journal 0357): `moobfs.desktop` in the Python
  library, a GNOME Files (Nautilus 43+) and Nemo extension with columns, a properties page and a
  "MoobFS" menu, Dolphin service menus, Thunar custom actions, and the `moobfs-fm` helper
  (`show`, `edit`, `find`). Typed attributes are shown and edited through the layer and "find
  files here where ..." asks the folder's domain as the user; off a layer they show the plain
  `user.*` attributes and KDE's tags, comment and rating, with no search. `make fm-install`,
  `make fm-test`, `make fm-vm-test`.
- Debian packages for the Python library and the file-manager integrations (ADR-0058 amendment
  of 2026-12-19; journal 0357): `python3-moobfs`, `moobfs-file-manager`, `nautilus-moobfs`,
  `nemo-moobfs` and `dolphin-moobfs`, built with the other two by `make deb`, reproducible, and
  installed, upgraded, rolled back and purged by `make package-test` with a smoke test of the
  helper and the extension. Not yet in the apt repository: adding them is a release step.
- **`moobfs query --scoped` (roadmap E14, journal 0362; PR #248).** The C tool sets `MOOB_QUERY2_F_SCOPED` on every `QUERY2` and `QUERY3` it sends, so
  `<dir>` may be a domain directory or any directory below one, with paths relative to it. It
  never answers from an unscoped query (the domain or the mount-wide `QUERY`): a module older
  than E14 (`GET_INFO` on the mount root without `MOOB_FLAG_QUERY_SCOPED`, or, when the root
  cannot be read, a scoped probe refused with `EINVAL`), the index or domains off, a directory
  outside every domain, or one removed, exit 69 with a message that says which; permission
  denied exits 77 and names the directories a scoped query needs. `EAGAIN` is tried five times
  instead of three for a scoped query. A value read from the file (`--values`) is read beneath
  the scope only (`openat2` with `RESOLVE_BENEATH`, no links, no other mount) and only from the
  result's inode. `--json` gains `"scoped"`; `moobfs info` shows whether the module serves
  scoped queries (`"scoped_queries"`); an unscoped query below a domain names `--scoped` in its
  error. New offline test `tests/tools-scoped.sh` (`make hostile-test`, through the
  `LD_PRELOAD` stand-in `tests/fake-query2.c`); the step `scopedquery` compares the tool's
  scoped answers with its filtered unscoped ones.
- Documentation (journal 0364): E14 is on `main` (PRs 245, 246 and 248), and the surfaces that
  still called it local say so: `ROADMAP.md`, ADR-0054's status, `docs/security-property.md`,
  `docs/security-roadmap.md`, `docs/testing.md` (`SCOPEDQUERY_PASS` in the CI of PRs 245 and 248),
  the README's evidence table and `docs/status.md` in both languages, the journey page, and the
  journal index with dated notes on journals 0354, 0357, 0361 and 0362. `docs/compatibility.md`
  §3 lists the scoped flag and `MOOB_FLAG_QUERY_SCOPED`. E10's measurement runs after the
  stage-3 campaign (the maintainer's decision of 2026-12-21). Retired wordings in
  `docs/retired-claims.txt`. The access table of `docs/security-operations.md` §1, re-read
  against GitHub (S22), gains the organization's GitHub Apps, the Actions settings, the
  `github-pages` environment's administrator bypass and two rules of `main`; `GOVERNANCE.md` no
  longer says administrators keep a bypass (the ruleset has none).
- **Arch Linux, Fedora 45 and openSUSE Tumbleweed join the kernel matrix on 7.3, layer module
  only** (ADR-0060, journal 0360). `scripts/supported-kernels` lists `7.3.*-arch1-*`,
  `7.3.*-*.fc45.x86_64` and `7.3.*-*-default`; an entry may now hold several `*`, read the same
  way by `make install`, `moobfs mount` and the DKMS packages. Tested on `7.3.9-arch1-1`,
  `7.3.9-300.fc45.x86_64` and `7.3.8-1-default`: each runs the VM suite in CI on the
  distribution's own kernel and build (`MOOB_DISTRO_KERNEL`), fstests `quick` passed on ext4,
  btrfs and XFS over each, and `distro-drift.yml` builds weekly against each distribution's newest
  kernel. ADR-0056 and ADR-0057 are accepted, so the two entries below are no longer only
  proposals: DKMS now builds on these kernels, and `make rpm-test` runs without its override.
  Their packages are still not published (COPR, OBS and the AUR need the maintainer's accounts).
  Arch's `linux-lts` (6.18) and openSUSE Leap 16.0 are not supported.
- Kernel upgrade with DKMS on the three new rows (ADR-0049 item 4, journal 0360): `make rpm-test`
  and `make arch-test` upgrade to a newer listed 7.3 from pinned packages, check that DKMS built
  and signed the module for it and nothing for an unlisted flavour, reboot and load it. Passes on
  Fedora 45 (7.3.9 to 7.3.10), Arch (7.3.8 to 7.3.9) and Tumbleweed (7.3.8 to 7.3.9), each with
  a negative round that fails. **On openSUSE with GRUB nothing rebuilds the module after a kernel
  upgrade unless the administrator enables `dkms.service`** (or runs `dkms autoinstall` before
  rebooting): the kernel's install does not run DKMS's hook, and openSUSE's presets keep the
  service disabled. The package does not enable it (maintainer's decision, ADR-0056 note);
  `docs/operations.md` gives the step, and the Tumbleweed test does it as the administrator's.
- Arch Linux packages proposed (ADR-0057, journal 0356): `packaging/arch/PKGBUILD` builds
  `moobfs-dkms` and `moobfs-tools` from the `v0.7.0-experimental` release tarball pinned by
  SHA-256; `make arch` (`scripts/build-arch.sh`) builds them reproducibly in a pinned `archlinux`
  container, and `make arch-test` installs them with pacman in an Arch Linux VM. Not published on
  the AUR: no Arch kernel is in `scripts/supported-kernels` yet, so DKMS builds nothing on Arch,
  and `linux-lts` (6.18) is not ported.
- **RPM packages for Fedora and openSUSE, proposed and built locally, not published** (ADR-0056,
  journal 0355). `packaging/rpm/moobfs.spec` builds `moobfs-dkms` and `moobfs-tools` with the
  same DKMS gate as the `.deb`; `scripts/build-rpms.sh` builds them from a tag in pinned
  containers, byte-identical twice; `make rpm-test` installs them in Fedora 45 and Tumbleweed VMs
  under Secure Boot and SELinux enforcing. No Fedora or openSUSE kernel is in the matrix, so DKMS
  builds nothing there yet. The layer does not build on openSUSE Leap 16.0's kernel (recorded,
  not ported).
- **The apt repository's signing key changed; hosts that use it must replace the key**
  (ADR-0055, journal 0352). The passphrase of the key of 2026-11-17
  (`35E6 715F 0D27 D8FA CD84  56C2 9491 8AEE 2850 F202`) is lost, so it can no longer sign; it is
  retired, not known to be compromised. A new key, fingerprint `9E7C 26DD B007 8065 631E  1C12 A5AC 86C1 E837 AE98`, is held only
  as the secret `APT_SIGNING_KEY` of the `github-pages` environment, and the site's deploy signs
  the index (`InRelease`, no longer committed) after rebuilding every package from its tag and
  finding it equal to the committed `site/apt/expected` and the index; it fails closed otherwise.
  Fetch the key again as `docs/operations.md` says, check its fingerprint against `SECURITY.md`,
  then `apt update`.
- The packages of `0.7.0`, built from `v0.7.0-experimental`, join those of `0.6.2` in the apt
  repository (expected hashes from two independent builds that agree); published by the first
  deploy after this change is merged, the first signed with the new key.
- Documentation (journal 0353): the 72-hour syzkaller campaign of 2026-12-17 (journal 0327) does
  not count for a tag of `main`, whose `layer/` changed after its snapshot (the Linux 7.4 port's
  type alias and the version string, the same code on 6.12, 7.0 and 7.3); the stage-3 tag waits for
  one new campaign after roadmap item E14 (ADR-0054). `ROADMAP.md` states the state of E1 to E14
  and the order agreed on 2026-12-18; journals 0308 and 0321 to 0348 whose status line had gone
  stale carry dated notes; `docs/testing.md` states the KASAN runs of the E3 and E4 steps.

## v0.7.0-experimental — 2026-12-18

A release of stage 2 (technical preview), named `v0.6.3-experimental` by the maintainer on
2026-12-13 (journal 0334), renumbered `0.7.0` for `QUERY3` and cut on 2026-12-18 (journal 0351); not the stage-3 tag. It carries the fix batch of
journal 0334: four checks the layer made on its own inode now go to the lower inode, with the
advisories GHSA-vv68-5wvq-3c3q (removal of file capabilities after an owner change behind the
layer) and GHSA-hprj-f5m6-vr5j (truncation the lower denies, and three bypasses of its
append-only flag), both severity low, each fix with a regression test and a negative round. It
also carries the rest of batch b55 (journals 0326 to 0350): the index's scheduling point inside
one name and names longer than a page (journal 0335), `stat`'s size from the lower's `getattr`
(journal 0331), the build on Linux 7.4 (E9, journal 0338), the continuous 72-hour syzkaller
campaign that ended with no crash (ADR-0051, journal 0327) and the work on roadmap items E1 to E14
as those journals record it, and every change since `v0.6.2-experimental` listed below, `QUERY3`
(journal 0318) and the fixes of GHSA-59qj-q6gj-8p72 (journal 0312) among them. E14, ADR-0054, is
accepted and not implemented. The
on-disk conventions did not change; the UAPI header gained `MOOB_IOC_QUERY3` and its structures,
leaving the earlier commands unchanged; the module version is `0.7.0`. Only `main` is supported
(`SECURITY.md`); this tag is a recorded exception, as `v0.6.1-experimental` was. Its source
archive is signed with Sigstore and carries SLSA provenance, as before (verified, journal 0351); no binaries are
attached, and its packages are a separate decision. No independent human review of the kernel
code.

- ADR-0054 accepted on 2026-12-15 (journal 0347), not implemented: ADR-0053's option E designed;
  implementation is the first kernel feature after v0.7.0-experimental.
  A request flag (`MOOB_QUERY2_F_SCOPED`) would let `QUERY2`, `QUERY2_BATCH` and `QUERY3` run on
  a directory below a domain directory. It would answer only for files below it, with paths
  relative to it, for a caller who may also traverse the domain directory. Each result would be
  proven by a lookup from the scope, so mounts inside the scope would hide what they cover.
  Estimated effort M. No change to `layer/`, `include/` or the UAPI; references §92.
- New VM step `hidingmount` (hypothesis H4, journal 0350): pins today's behavior of hiding
  mounts as a passing step. On ext4, btrfs and XFS, in a private mount namespace, a tmpfs and a
  read-only mode-000 bind (a stand-in for `InaccessiblePaths=`) over a subdirectory of a domain
  make its files unopenable, yet `QUERY2`, `QUERY2_BATCH` and `QUERY3` of the homogeneous domain
  name them with their values (recorded exception R1); in fallback both mounts leave them out; a
  tmpfs over the domain directory gives `ENOTTY`, one above it leaves no domain to open, and a
  domain of its own hidden by a tmpfs is hidden while its neighbor answers whole. The opt-in
  step `mounthide` is unchanged. Run under KASAN on s390x, Linux 7.3.4, with two negative
  rounds. No change to `layer/` or the UAPI.
- New VM step `pathlsm` (hypothesis H5, journal 0349): pins on the kernel interface that
  path-based security modules do not filter query answers. On ext4, btrfs and XFS, a process
  that Landlock confines to `pub/` of a domain, after opening the domain directory, can neither
  list nor read `sec/` (`EACCES`), yet `QUERY2`, `QUERY2_BATCH` and `QUERY3` on its descriptor
  name `sec/s0`, `sec/s1` and `sec/deep/s2` with their values, as unconfined, in a homogeneous
  domain and in fallback; mode `000` on `sec/deep` does remove `s2`. Helper mode
  `tests/sandbox_run.c landlock-query`. Run under KASAN on s390x, Linux 7.3.4, with three negative
  rounds; AppArmor not run (no AppArmor in that guest kernel). No change to `layer/` or the UAPI.
- ADR-0053 accepted on 2026-12-15 (journal 0346): queries under path-based security modules
  (Landlock, AppArmor, TOMOYO) keep their behavior, now documented for sandbox authors as one
  rule (`docs/container-integration.md` section 6, `docs/client-contract.md` section 3, FAQ
  question 6): a process that may open a domain directory learns from a query the names,
  matches and indexed values of the whole domain, as listing and `getxattr` would. Hiding is
  done by a mount over the domain directory or above it, by not granting Landlock `READ_DIR` on
  it, or by refusing the query ioctls with seccomp or TOMOYO; a mount inside a homogeneous
  domain does not hide files from queries (recorded exception R1). A query bounded by a
  directory the caller opened (option E) is the next kernel-feature candidate after the freeze,
  with its own ADR; Landlock's metadata right (D) is tracked; B2 and C are rejected. No change
  to `layer/`, `include/` or the UAPI.
- New VM step `sandboxquery` and helper `tests/sandbox_run.c` (journal 0346): asserts that
  behavior (Landlock, hiding mounts in a homogeneous domain and in fallback, a tmpfs over the
  domain, and a seccomp filter refusing `QUERY2`, `QUERY2_BATCH` and `QUERY3` with `EPERM`,
  compared on the command's low 32 bits). Run under KASAN on s390x, Linux 7.3.4; not yet in a
  full `make vm-test`.
- The E9, `PT_FADVISE`, E11 step 2, security property, E10 plan and agent-trials branches merged
  into the batch, locally, for its full run after the syzkaller campaign (journal 0345). Roadmap
  E11 marks steps 1 and 2 done and step 3 next; new item E13, the agent-tool trials (path A done,
  journal 0344; path B and x86_64 pending).
- `python/tests/forms_equal.py` has a reduced mode for sanitizer runs (40 expressions, no limit 1,
  one scan of the lower per expression; the oracle comparison, the uid refusals and paged ordered
  runs kept), chosen by `MOOBFS_FORMS_MODE` or a sanitizer in the kernel's config and set by
  `vm/suite.sh` under the KASAN harness; the full run took about 2.5 hours there. A unit check of
  its coverage, `python/tests/test_forms_equal.py`. Not yet run in a VM (journal 0341 addendum).
- Agent-tool trials (journal 0344, proposed as roadmap E13): `bench/agent-trials/` drives
  `moobfs.mcp` and the reference MCP filesystem server with a scripted MCP client as two uids,
  maps Letta Code's memory layout to typed attributes, and runs the server and `QUERY2` inside
  the bubblewrap, seccomp and Landlock shapes of Claude Code's and Codex's sandboxes, in a
  virtme-ng guest on s390x. No LLM and no key. No change to `layer/` or the UAPI.
- `moobfs.mcp` fixes found by those trials (journal 0344): a directory the server makes in a
  domain the caller does not own is now group- and world-searchable and readable, as the index's
  homogeneity rule requires, so its files are no longer left out of query answers; and the
  server opens the root with `O_PATH`, so a root the agent may traverse but not list no longer
  fails every tool. Each has a regression test with a negative round.
- The agent-tool trials' results are published (journal 0344): `docs/agent-trials-results.md`
  and the site page `agent-trials.html` (English and Portuguese, with a journey milestone), with
  the test conditions (one slow s390x host, 2 shared vCPUs, nested KVM, 20 repetitions at 100
  files and 5 at 1,000). The attack table's column "Escaped" is renamed "Successful attacks" in
  journal 0344, with a dated note: those attacks were stopped by the MCP servers' checks and by
  ordinary Linux permissions, not by the module. FAQ 6 notes the Landlock limit found again with
  an agent sandbox's ruleset. README, status, testing and the docs index point to the page.
- Correction to the agent-trials results (journal 0344, dated note of 2026-12-15): a tmpfs or a
  `/dev/null` bind inside a domain hid files from `QUERY2`/`QUERY3` in that trial only because
  its fixture left the domain in fallback (per-result checks); in a homogeneous domain such a
  mount does not filter the answer (recorded exception R1). Only a mount over the domain
  directory or above it hides a domain; to hide part of one, refuse the query ioctls. Fixed in
  the journal, `docs/agent-trials-results.md` and both `agent-trials.html` pages.
- Roadmap item E10 prepared, not run (journal 0343): `docs/e10-fuse-comparison-plan.md` fixes the
  hypotheses, the +10 % margin and what would make ADR-0052 wrong; `bench/e10/` holds a FUSE opponent
  (`e10fs`: libfuse low-level, passthrough, io_uring, the layer's index design and four ways to
  authorize an answer), its query client, a multi-user property test against an oracle on the lower,
  and a driver with `--dry-run` and `--smoke` modes (`make e10-tools`); a one-trip query channel
  (one `getxattr`, falling back above 64 KiB) as a separate configuration. E10 runs on a 7.3.y
  kernel with the layer measured again on it, after an outside review of the opponent.
  Smoke-tested on a test host for function only; no number measured.
- Roadmap item E12: tests that pin the security property's hypotheses H3 (changes behind the
  layer), H4 (a mount hiding part of a domain) and H5 (path-based LSMs), H3 first (journal 0342).
- `docs/security-property.md`: the query interface's security property in one statement (every
  file a `QUERY2`, `QUERY2_BATCH` or `QUERY3` answer names is one the caller could list, open and
  read with `getxattr` through the layer when the call began; every projected value is one
  `getxattr` would give it), with hypotheses H1 to H7, what it does not promise, the evidence for
  each part (tested, model-checked or argued) and what would falsify it. Nothing in the module
  changes. The README in both languages, `site/index.html` and the FAQ now state the narrower
  claim and link it; the broader wordings are in `docs/retired-claims.txt` (journal 0342).

- `Domain.find` after an independent AI review (journal 0341, addendum of 2026-12-15): residual
  terms and `Not` are checked on `QUERY3`'s values exactly as returned, also on a result flagged
  `MOOB_RES_VALUES_INCOMPLETE`, so the answer no longer depends on which four terms went to the
  kernel; a value read from a file (a fifth name, a module without `QUERY3`) is read through a
  descriptor whose inode is the kernel's; a result without a path whose check needs such a value
  raises `forms.PathUnknown` (a `QueryRefused`) instead of being dropped or kept on a value never
  read. The cursor is `None` exactly when nothing follows (no empty last page); a cursor without
  an order, and a crafted cursor, are `ValueError`; `In(name, "rule")` is a `TypeError`. A stream
  restarted from its start reads 4 096-result pages until past the last answer. Each fix has an
  offline test that fails without it.
- Query forms in the Python library (roadmap E11 step 2, journal 0341): `Domain.find` takes
  `In(name, values)`, `Or(...)` of conjunctions, more than four ANDed terms and `Not(term)`, over
  `QUERY2_BATCH` and `QUERY3`. With an order it merges one ordered stream per conjunction and
  returns a page and a cursor of its own, so "first N by `updated_at` where `kind` is one of a, b,
  c" is exact and pageable. Terms past the four the kernel takes, and `Not`, filter the kernel's
  results with the index's values; every result is one the kernel returned. New tests:
  `python/tests/test_forms.py` and `python/tests/forms_equal.py` (a brute-force oracle on a mounted
  layer for root, the owner, a team member and another uid, in the `pylib` step), with negative
  rounds. No change to `layer/` or the UAPI.
- The `PT_FADVISE` check of `tests/passthrough.c` gives `POSIX_FADV_DONTNEED` again, up to 40
  times 50 ms apart, until at most a tenth of the pages stay cached, and prints the tries
  (journal 0339). On a two-CPU s390x KASAN guest one advice left whole large folios cached and
  the check failed once in five runs (journal 0338); without the layer's forwarding every try
  still leaves all the pages.
- Known upstream report (journal 0339): on 7.3.4 on s390x, `PT_SWAPFLAG`'s `swapon` on the btrfs
  lower raises a lockdep circular-locking report in btrfs (`btrfs_swap_activate()` calls
  `sysfs_notify()` under `i_mmap_lock`), in three runs out of three, with no layer frame. The
  suite keeps failing on it rather than filtering lockdep; already reported on linux-btrfs.
- The layer module builds on Linux 7.4 (roadmap item E9, journal 0338). 7.4 hands filesystems a
  `const struct mnt_idmap *` in every inode operation and in the xattr `->set`; `moobl_idmap`
  in `layer/moobl_compat.h` is that type from 7.4 on and the old one before, as OpenZFS's
  `MNTIDMAP_CONST`. Checked against v7.4-rc6; on 6.12.116, 7.0.14 and 7.3.4 the module's code
  and data sections are the same, byte for byte, as before. 7.4 is not a supported kernel:
  `make install` and DKMS still refuse it.
- `stat` through the layer reports the size the lower's own `getattr` reports, as overlayfs
  does: over XFS a directory showed the size it had when its inode was set up, since XFS keeps a
  directory's size in `i_disk_size` (journal 0331; the `multimode` step on XFS is its regression
  test; passes in a VM, and its negative round fails on XFS).
- Documentation fixes (journal 0326): `docs/architecture-overview.md` §4 no longer says an index
  record holds a pointer to the cached layer inode (removed by ADR-0038); `vm/fstests/README.md`
  counts the 17 tests of `exclude-quick.txt` (`generic/798` was added on 2026-11-11).
- ADR-0052: the technical grounds for a kernel module rather than FUSE (the caller's full
  credentials in permission decisions, no privileged daemon acting for others, a metadata workload
  that FUSE passthrough does not cover), and what would make them wrong: a measured comparison,
  roadmap item E10 (journal 0336).
- Roadmap item E11, step 1 (journal 0340): the 32 structured queries read in six memory systems,
  classed against today's interface: 22 need nothing it lacks, IN/OR (reachable through
  `QUERY2_BATCH`) is the largest gap, more than four terms appears twice; no UAPI change proposed.
- Roadmap item E11: measure how expressive real clients' queries need to be, and meet OR across
  attributes, more terms and a second sort key in the Python library over `QUERY2_BATCH` before any
  UAPI change, and count how many values one field needs (tags) before any list type (journal 0337).
- `copy_file_range(2)` and `FICLONE` through the layer follow an earlier `F_SETFL` on either
  file, as reads and writes do; new step `setflcopy` (journal 0334; passes in a VM, negative round fails as required).
- Open, truncation and shared mappings through the layer follow the lower inode's current
  append-only flag (security, [GHSA-hprj-f5m6-vr5j](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-hprj-f5m6-vr5j), severity low; journal 0334; passes in a VM, negative round fails as required).
- A write with `RWF_NOAPPEND` (`pwritev2(2)`, Linux AIO, io_uring) through an `O_APPEND` open
  follows the lower inode's current append-only flag, as Linux 19b18e01d036 does for backing
  files, on kernels without its backport too (security, [GHSA-hprj-f5m6-vr5j](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-hprj-f5m6-vr5j); journal 0334; passes in a VM, negative round fails as required).
- A size change through the layer takes write access to the lower inode, as overlayfs does, so
  the lower's write denial applies (security, [GHSA-hprj-f5m6-vr5j](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-hprj-f5m6-vr5j); journal 0334; passes in a VM, negative round fails as required).
- The layer leaves the removal of file capabilities to the lower inode as it is now: a removal
  asked through the layer runs with the caller's credentials, and the removal the kernel makes
  when a file changes is made by the lower's own setattr (security, [GHSA-vv68-5wvq-3c3q](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-vv68-5wvq-3c3q), severity low;
  journal 0334; passes in a VM, negative round fails as required).
- `domain_drop()` gives the CPU away between the entries of one index name, not only between
  names: a domain whose files all carry the same name (300,000 entries) held a real-time probe
  off 262.5 ms during its release by the shrinker (V2 of journal 0332). New optional step
  `walkname` (`WALKNAME_PASS`); passes in a VM, negative round fails as required (journal 0335).
- A write through the layer keeps the name of a file whose path below the mount is longer than a
  page: the write path built it in one page and dropped it, while a build records names of any
  length, so the same file was answered with its name after a build and with none after a write
  (V3 of journal 0332). The path is now tried again in a larger buffer, up to 1 MiB
  (`ix_dentry_path()`). New step `longpath` (`LONG_PATH_NAME_PASS`) in the suite; passes in a VM,
  negative round fails as required (journal 0335).
- Stage 3's syzkaller criterion is one continuous 72-hour campaign with no open report and a
  coverage plateau, replacing four weekly rounds (ADR-0051, journal 0327); it runs on the
  dedicated host since 2026-12-14 (restarted after a power loss, and again with kmemleak off in the syzkaller kernel, whose leak scans cut fuzzing tenfold), and between campaigns the round runs every night at 23:00.
- ADR-0050 accepted (journal 0326): a requirements registry tied to the suite markers
  (`docs/requirements/requirements.yaml`, `scripts/check-requirements.sh`), entries in the form of
  the kernel's `Documentation/ABI` for the ioctls and `user.moob.*` (`docs/abi/`), a proposal
  template derived from the Kubernetes KEP, and the kernel's "Adding New Filesystems"
  expectations mapped to MoobFS's evidence. `make lint` runs the registry's check.
- A weekly build canary against the newest mainline tag, release or -rc (`mainline-canary.yml`,
  `vm/mainline-canary.sh`, journal 0326). It builds and runs nothing; building is not support.
  Its first run, on 2026-12-12, failed on 7.4-rc6 (`const struct mnt_idmap *` in the inode
  operations); the port is roadmap item E9, after the 72-hour campaign.
- kmemleak in the KASAN kernel (journal 0326): the guest clears what boot left and, after the
  suite, fails on any unreferenced object the layer allocated (`KMEMLEAK_PASS`). The overbudget
  race step gives 30 seconds when kmemleak is on, as under KMSAN.
- `CONTRIBUTING.md`: the rules for AI tools follow the kernel's `coding-assistants.rst` and
  `generated-content.rst` (only a person signs; an agent never submits; disclosure in the pull
  request; credit for tools that find bugs; a reproducer for bug reports) (journal 0326).
- New suite step `behindchange` (ROADMAP E12, journal 0348): pins hypothesis H3 of the
  security property, changes made on the lower behind the layer (ADR-0011 non-promise 2). On
  ext4, btrfs and XFS, after a `chmod 600` and a new value set directly on the lower in a built
  domain, another user's `QUERY2` still names the private file (it cannot open it) and `QUERY3`
  still returns the old value, until a remount builds the domain again; a later `chmod 644`
  behind the layer stays out of the answer until a directory rename in the domain. `moobfs-check`
  does not read the index: it exits 0 and names the file only in `left_out`. Passed under the
  KASAN/lockdep harness on s390x; two negative rounds with throwaway layer patches fail it. No
  change to `layer/`.
- Kernel upgrade with DKMS in a VM (ADR-0049 item 4, journal 0325): `make package-test` has a
  phase 2. With the package and the layer's data in place, apt installs a listed kernel
  (6.12.113 to 6.12.115) and Debian's newest; DKMS builds and signs the module for the listed
  one by itself and skips the unlisted one without failing apt. After a reboot under Secure Boot
  the module loads and the data equals the oracle. A negative round with DKMS's `AUTOINSTALL`
  off fails the step. `docs/operations.md` says how to upgrade the kernel. Debian 13 only.
- The package test on Debian 14's row and Ubuntu 26.04 (ADR-0049 item 3, journal 0325):
  `MOOB_DISTRO=sid|ubuntu2604 make package-test` runs it on that distribution's cloud image, with
  Secure Boot and the kernel upgrade (sid 7.3.3 to 7.3.4, Ubuntu 7.0.0-43 to 7.0.0-44); the same
  `.deb` pair passes on both. The test finds the GRUB entry and DKMS's signing certificate
  (Ubuntu signs with shim-signed's MOK) instead of assuming Debian's. `moobfs-dkms` recommends
  `linux-headers-amd64 | linux-headers-generic`.
- The weekly syzkaller round moved to a snapshot of `main` at `32057c0`, which holds R1
  (journal 0325).
- Security roadmap S11 done (journal 0324): one entry per surface M3 and M4 added (`QUERY2` and
  its cursor, `QUERY2_BATCH`, `QUERY3`, the tracepoints, the yield of ADR-0048, the client
  library and the MCP adapter), each with its tests or the reason for none. New test:
  `SELINUX_QUERY3_PASS`, `QUERY3` as a confined client under SELinux, with a negative round. The
  surfaces S11 planned in advance (handles, revisions, LLM content policy) did not arrive. No
  change to `layer/`.
- The four reopened exceptions to criterion (2) (journal 0323): M7 (`SELINUX_ADMIN_NOAUDIT_PASS`
  in the SELinux harness) and M8.3 (step `fuseflush`, a FUSE lower that logs the flush uid) have
  regression tests with negative rounds; M8.2 is closed by ADR-0040; 0114 item 3 has a renewed
  reason, which the maintainer accepted on 2026-12-09.
- Independent review of `QUERY3`, the fallback chunk and ADR-0048 (journal 0323), by a Claude
  Code subagent started without the authors' notes; no high or medium finding. Fixed: the
  equality plan's shortest-run walk and the v1 partition hop now yield the index lock (R1);
  `ixyield` covers `QUERY2`, `QUERY3` and the equality plan (R4); `q3check` requires
  `incomplete=0` (R3). This `layer/` change restarts the syzkaller count of ADR-0049.
- Stage 3 audited (journal 0323): every precondition of `docs/distribution-strategy.md` §8
  checked against the evidence. ADR-0049 (accepted) defines what §8 left open: the syzkaller
  period, the matrix, the DKMS upgrade step, S11, the support window and the scale statement. It
  also makes up the per-feature AI-assisted review that `QUERY3` and ADR-0048 lacked. `ROADMAP.md`
  item 1 no longer names a human review as a stage-3 precondition, which ADR-0042 had removed.
- `QUERY3` in the user-space clients (journal 0322): `moobfs query --values NAME[,NAME...]`
  prints up to four attributes' values with each result (tab-separated, or a typed object per
  name with `--json`), and the Python library's `Domain.query(..., values=[...])` returns
  `Valued` answers. The values are the index's; on a module without `QUERY3`, after the
  mount-wide `QUERY`, in the library's directory walk and for a value the kernel flags as
  uncertain they are read with `getxattr`. No kernel or UAPI change.
- `scripts/bench-evidence-release.sh --target` resolves an abbreviated commit to its full SHA,
  which GitHub requires (journal 0322).
- Index lock under mixed load (ADR-0048, journal 0321): a query chunk now ends early, every 64
  entries visited, when a writer waits for the index lock or the CPU is wanted, and the query
  resumes from the last entry it handled, as btrfs does with `commit_root_sem`. Answers, order,
  cursors and the UAPI are unchanged.
  - Measured on the test host (W8, ext4, S3, 30 repetitions, `main` and the change in one
    session): the attribute set p50 fell from 506 to 197 µs at 10 processes (−61.0 %) and from
    11.4 to 4.6 ms at 100 (−59.7 %), which meets the ADR's rule; uncontended queries moved by
    less than 1 %. At 100 processes the selective queries took up to 5.3 times as long and
    the whole-mount ones 9 to 14 % more.
  - The `moobfs_query_chunk` tracepoint gains `yielded`; new suite step `ixyield`
    (`IXYIELD_PASS`), with a negative round, and under KASAN/lockdep.
- Raw benchmark archives (journal 0320): the `bench-evidence` release became immutable, so each
  new campaign gets its own pre-release, `bench-evidence-<campaign>`, created and verified by
  `scripts/bench-evidence-release.sh campaign`. `bench/evidence-release.md` remains the manifest
  of every archive. The archive of journal 0319 is the first one published this way.
- Checked query chunks (journal 0319): with per-result permission checks (a domain in fallback,
  or an inode-labelling LSM), a query chunk gathered 256 candidates before the limit applied. It
  now gathers the results still missing plus one, as without checks, and doubles after a chunk
  in which the checks refused a candidate, up to 256. Answers, order and cursors are unchanged.
  - Measured on the test host (M4-A, ext4, S6, 30 repetitions, `main` and the correction in
    one session): the ordered top-20 shapes in fallback took 562 → 59 µs and 2 473 → 173 µs
    (−89.5 % and −93.0 %), now +89 % and +18.5 % over the homogeneous domain; the unordered
    shapes are unchanged.
  - New tracepoint `moobfs_query_chunk` (root only) and suite step `fbchunk`
    (`FALLBACK_CHUNK_PASS`), with a negative round. The full suite and KASAN/lockdep passed.
- Projection (journal 0318; ADR-0014, ADR-0046, ADR-0047): new ioctl `MOOB_IOC_QUERY3`
  (`'M'`, 5).
  - What it returns: QUERY2's results, plus the index's values of up to four named attributes
    of each result, packed in a caller buffer of up to 1 MiB.
  - Absent values: an absent value has type 0. A result flag, `MOOB_RES_VALUES_INCOMPLETE`,
    marks absent values that are not certain.
  - Paging: a buffer that is too small ends the page, or gives `ERANGE` when the first result
    does not fit. Cursors are shared with QUERY2.
  - Versions 1 and 2, and `QUERY2_BATCH`, are unchanged.
  - The SQLite extension asks for up to four columns the statement uses (`colUsed`) and reads
    the rest with `getxattr`.
  - Measured on the test host (profile 8, S6, 253 results, 30 repetitions): the query with four
    values took 1.57 to 1.75 times the query alone. Reading the same values with `getxattr`
    after the query took 16.8 to 21.5 times as long as the query with values.
  - Tests: `tests/proj.c` in the VM suite on ext4, btrfs and XFS, with a negative round. The
    full suite and KASAN/lockdep passed.
- M4 complete (journal 0317, accepted 2026-12-02; harness in journal 0316): ADR-0045's final
  campaign on module `main` 6c8f24f, one host (Debian 6.12.111, bare metal), 30 repetitions with
  bootstrap intervals. `QUERY2` answered faster than SQLite in three cache settings and than the
  user-space per-domain index on every shape, lower (ext4, btrfs, XFS) and profile (6, 8, 16) at
  60 000 files: 0.27 to 0.58 of the best SQLite setting's time at profile 8. Where it loses: a
  domain in per-result-check fallback is slower than SQLite on every shape (+227 to +406 %, the
  ordered top-20 18 to 19 times as long), and under 100 processes mixing long whole-mount queries with
  writes an attribute change waits for the index lock (10.4 ms p50 against 18 µs alone; 11 to 20 µs
  without the queries). Per operation the layer adds about 3 µs to a read and 3 to 21 µs to an
  attribute change; durable creates and device writes are unchanged on ext4 and XFS (btrfs writes
  5.2 % more on creation). Mount 3 ms warm, 0.3 s cold; cold first query at 60 000 files p95 2.4 s
  (ext4), 1.3 s (XFS), 0.34 s (btrfs); index about 620 bytes per file. Rules applied:
  `QUERY2_BATCH` kept (-0.4 %), projection resumes as the next kernel feature (attribute reads
  cost 34 to 68 times the query; ADR-0046, accepted 2026-12-02), index persistence not opened.
  New drivers: `bench/m4-*.sh`, `bench/m4-*-summary.py`, `bench/readcost --term`,
  `bench/load --batch`, `bench/sqlclient --setting`, `vm/m4-order-host.sh` (the ordering check on
  Debian 7.3.4 and Ubuntu 7.0 under virtme-ng: the layer was faster in 79 of 80 comparisons and
  slower in none, 7 exploratory repetitions). Evidence: `bench/results/2026-12-01-macmini-m4/`
  and `2026-12-01-macmini-m4-raw.tgz` on the `bench-evidence` release.
- G6 passed (journal 0314, ADR-0044): the integrated LangGraph `BaseStore` scenario met every
  bound of protocol section 15.3 in three gate runs (gate1c, gate2c, gate3d) on commit 70d5073,
  each in a fresh clone, alone on the dedicated host under virtme-ng: live freshness p99 0.15 to
  0.23 s (bound 1 s), recovery 18 to 20 s (60 s), warm Q1 p95 0.09 s (0.5 s) and Q3 p95 1.0 s
  (2.5 s), cold first query 0.44 s (10 s), peak memory about 1.2 GB (2 GiB), fusion all@10
  0.845. The plain-files path's timings are descriptive (it was faster on these runs); no speed
  winner is claimed. Two runs were void and are recorded: one overlapped the weekly syzkaller
  round, one was cut by a host power loss. One host, one kernel, one data sample.
- ADR-0045 (journal 0315), accepted on 2026-11-30: M4 is completed by a new campaign on the
  current module (series M4-Q, M4-A, M4-B, M4-S, M4-P, M4-W, M4-C on the reference host, 30
  repetitions), not by relabelling the pilot report of journal 0088. Decision rules set before any
  number: `QUERY2_BATCH` is kept if no slower than single requests; projection gets its own ADR if
  reading attributes takes at least as long as the query; a persistence format ADR is opened if
  the cold first `QUERY2` at scale S6 has p95 above 10 s or the default budget refuses before S6.
  (Ran and reported on 2026-12-02, entry above.)
- Issue #68 (journal 0313): Marcelo Jorge Vieira's run on a second machine showed steady-state
  `QUERY2` on `main` 15 to 76 % slower than module 0.3.0. The reference host confirmed it and
  measured the module of every merge since: two steps, the memory-cgroup accounting of each
  result's transient copies (journal 0180) and the inode-cache lookup that names each result
  (ADR-0038). Fixed: a query copies its candidates into one accounted buffer, and a result in a
  domain is named by its recorded path when the domain's names are fresh. `main` is now 14 to
  25 % faster than 0.3.0 in p50 on the filtered shapes (30 repetitions); the two-equality p99
  stays 38 % above it.
- Stage 3's two independent AI-assisted reviews of the credential paths and the `QUERY2`
  authorization (ADR-0042; Claude Code and Codex, journal 0312; [GHSA-59qj-q6gj-8p72](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-59qj-q6gj-8p72)). Fixed, each with a regression
  test that failed before its fix: the `domain_records` and `selfcheck_counts` module parameters
  are root-only; with domains on, `GET_INFO` gives `MOOB_FLAG_PATHS_STALE` to administrators
  only; a `QUERY2` answer gives no name outside the queried domain, also inside a rename's
  window; under SELinux or Smack, a checked result also needs `getxattr` permission on each
  attribute the query reads; a query refused by the build admission (`EDQUOT`) leaves no domain
  record. Recorded exceptions: mount-namespace hiding does not filter homogeneous answers, the
  `E2BIG` of the build allowance counts entries the caller cannot list, and the admission is per
  uid, subordinate uids included.
- Finding 1 of the first independent reproduction (issue #195) is explained and fixed (journal
  0310, ADR-0043, accepted): a domain whose first query raced with directory renames could be
  refused with `E2BIG`, "too large", although it fitted `index_build_work`; the rescans of the
  renamed directories had spent the build's allowance. Such a build now returns `EAGAIN`, which
  callers retry; `E2BIG` is left to a build that reaches the allowance in its first walk. The
  allowance itself is unchanged. The `buildrace` step gains a check under the smallest
  allowance, which failed on Debian 7.3.4 under KVM before the fix.
- The first independent reproduction of stage 2: Marcelo Jorge Vieira ran Parts A, B and C of
  issue #195's route at `v0.6.1-experimental` on his own KVM host (journal 0306); the maintainer
  counts it as the reproduction ADR-0039 left pending. Fixed from his findings: Docker-based steps
  give root-owned build products back to the caller (`vm/run.sh`, `vm/install-test/run.sh`); the
  `lowerro` freeze check judges its dmesg with `kdiag`, so a KCSAN report of the kernel alone no
  longer fails it (with his capture as a test); `pkgconf` in the fstests package list; the
  regenerated `vm/syzkaller/moobfs.txt.const`; a note on the W^X warning of Debian 6.12.117 host
  kernels in fstests runs. Open: `buildrace` gets `E2BIG` on Debian 7.3 under a fast KVM guest.
  AGENTS.md: outside people may be credited by name when they ask for it publicly.
- ADR-0042 (accepted 2026-11-18, journal 0305): stage 3 (public release) no longer requires an
  independent human review; in its place, two independent AI-assisted reviews of the credential
  paths and the `QUERY2` authorization, made with different tools, every finding reproduced with
  a regression test. There is still no independent human review of the kernel code, and the
  surfaces keep saying so; one remains welcome. The kernel freeze of ADR-0022 ends: a kernel, UAPI
  or format feature enters one at a time, each by its own ADR accepted by the maintainer. The four
  recorded exceptions to ADR-0030's criterion (2) are reopened. G6 is the current roadmap item.
- Security roadmap S8 is complete: the full layer suite passed under KMSAN (6.12.116, Clang
  19.1.7, `vm/kmsan.config`, `KCC=clang sh vm/kasan-local.sh`) on the test host, with no report
  whose use or memory is the module's (journal 0304). `vm/kdiag.sh` judges KMSAN reports as it
  judges KCSAN's, tested by `tests/kdiag/run.sh` in `make test`. `vm/kasan-local.sh` and the
  `KASAN and lockdep` and `KCSAN` workflows now also judge the whole guest console, since the
  guest's dmesg ring buffer can lose early reports.
- Packages: `moobfs-dkms` and `moobfs-tools` `0.6.2` are published in the project's signed apt
  repository, `https://studiomoob.github.io/llmoobfs/apt/`, suite `experimental` (ADR-0041,
  journal 0302). The index is signed by the maintainer's offline Ed25519 key, fingerprint
  `35E6 715F 0D27 D8FA CD84  56C2 9491 8AEE 2850 F202` (`SECURITY.md`); the packages were built
  twice from `v0.6.2-experimental`, on the test host and in CI, with identical results, and the
  site builds them again at each deploy. `docs/operations.md` gives the user's steps.
- `v0.6.2-experimental` is tagged on `9a7384e` (2026-11-17) and its release is published and
  verified (journal 0302).
- G6 decisions of 2026-11-18, protocol section 15.5 (journal 0309): the bounds of 2026-10-31
  stand; the searcher is restarted on both paths after a mutation; the runs are made in a KVM
  guest on the test host, after a new guest preflight; no speed-winner claim (the paired
  comparison is deferred); integration burden is reported without a pass condition. G6 is
  still not run.
- G6 preparation (journal 0308, in progress): the offline checker now pins the
  ordered G5 sample and caller coverage and
  requires per-stage inventory plus acknowledgment-to-usable observations;
  synthetic negative fixtures pass, while no mounted G6 gate has run.
  An opt-in per-caller inventory command now compares readable files with
  G5 SQLite rows, hashes and vectors and retains discrepancy receipts for
  smoke snapshots; only small offline fixtures have run.
  The exploratory smoke now records monotonic acknowledgment and validated
  usable observations for all seven stages; these include sequential
  validation overhead and are not G6 gate latency measurements.
  The checker now requires raw inventory files and recomputes their five
  difference counts from hashed manifests; missing or inconsistent evidence
  fails closed. This path has only offline fixtures, not a mounted gate run.
  A guest-side libvirt launcher
  now defaults to read-only preflight and requires `--execute` for the
  exploratory smoke. Its read-only preflight passed in the isolated Debian
  guest on 2026-11-02 with pinned G5 assets; `--execute` was not used. The G5
  searcher can optionally
  include hashes of the bytes it re-opened, and its file-reading oracle can
  include the corresponding hashes. An offline G6 checker rejects missing
  episode stages, incomplete LongMemEval samples, differing top-10 keys or
  content hashes, absent resource/freshness observations and breached bounds.
  Snapshot helpers collect both uid/path answers with fresh searcher processes
  and expose adapter update, revocation and deletion steps. A non-gating VM
  smoke runner now wires the seven episode stages with fresh output paths.
  A cgroup v2 collector keeps one `memory.peak` descriptor across reset and
  read; an opt-in launcher joins the watcher/searcher cgroup before dropping
  uid. The smoke runner now places watchers and searchers in separate uid/path
  groups and records an index-cold peak window. Synthetic fixtures and a
  Linux container check of the uid drop passed; the mounted smoke, real
  cgroup calibration and full G6 runs have not run. A guarded virtme-ng host/
  guest launcher is ready; its no-concurrent-QEMU refusal was observed.
- G6's integrated reference-client protocol and numerical bounds were accepted on
  2026-10-31 before implementation or measurement (journal 0307, protocol §15).
  It compares the same LangGraph `BaseStore` workflow over MoobFS and plain ext4
  with a scalar SQLite replica; both retain FTS5, vectors and the watcher.
  G6 remains unrun. Documentation only.

## v0.6.2-experimental — 2026-11-17

A patch release of stage 2 (technical preview), decided on 2026-11-17 (journal 0301), with the
kernel code of `v0.6.1-experimental` (only the module version changes, to `0.6.2`). It carries the
packaging and scripts of the signed apt repository of ADR-0041; its packages are to be the first
published there, after the tag, with the maintainer's offline key. The UAPI header and the on-disk
conventions did not change. Issue #195's route stays pinned to `v0.6.1-experimental`. Its source
archive is signed with Sigstore and carries SLSA provenance, as before. No binaries are attached.
No independent human review of the kernel code.

- Packages: a signed apt repository on the project's site, prepared and tested, not yet
  published (ADR-0041, journal 0301). `scripts/apt-debs.sh` builds a tag's packages
  reproducibly, with the Debian archive pinned to a `snapshot.debian.org` time;
  `scripts/apt-index.sh` makes the index; `scripts/apt-sign.sh` is the maintainer's offline
  signature; `scripts/apt-site.sh` builds the published versions again at each deploy of the site
  and serves them only if they equal the signed hashes; the `apt packages build` workflow is the
  CI build. `make apt-test` installs, upgrades and rolls back from such a repository in a Debian 13
  VM, and checks that apt refuses another key, a changed package and a source without
  `Signed-By`. The procedure is `docs/apt-repository.md`.
- The package description and changelog no longer say "not published"; the packages of
  `v0.6.1-experimental` still do, which is why the first published version is `0.6.2`.
- `v0.6.1-experimental` is tagged on `ead5475` (2026-11-17) and its release is published and
  verified; GHSA-w7w8-m49c-vrvr names it as the patched version (journal 0300).

## v0.6.1-experimental — 2026-11-17

A patch release of stage 2 (technical preview), decided on 2026-11-17 (journal 0300). It carries
the fix of GHSA-w7w8-m49c-vrvr (severity low, ADR-0040, a fifth narrow exception to the kernel
freeze), the S12 tests under SELinux and Smack and the tag checklist. A patch version: the kernel
changed only by that fix, and the UAPI header and the on-disk conventions did not change; the
module version is `0.6.1`. Issue #195's route is pinned to this tag. Its source archive is signed
with Sigstore and carries SLSA provenance, as before. No binaries are attached. No independent
human review of the kernel code.

- Security (GHSA-w7w8-m49c-vrvr, severity low; journal 0299, ADR-0040, a fifth freeze
  exception): `stat` through the layer now asks the lower's security hook as the caller. Through
  a layer mounted by a Smack-labelled mounter without `CAP_MAC_ADMIN`, a reader allowed the
  mounter's label could `stat` a lower file the lower refuses it (mode, owner, size, times);
  reads, writes and opens were already refused. Every tag from `v0.4.0-experimental` to
  `v0.6.0-experimental` has the defect. The Smack run checks it again (the check held back in
  journal 0298), and `vm/smack-local.sh` builds and boots on an s390x host.
- `v0.6.0-experimental` is tagged on `b40e3b6` (2026-11-16) and its release is published: the
  source archive, its SHA-256, the Sigstore bundle and the SLSA provenance, verified on the test
  host with the commands of `docs/security-operations.md` §4 (journal 0297).
- `docs/tag-checklist.md`: the steps before, at and after a tag. The access table of
  `docs/security-operations.md` §1 was re-read after `v0.6.0-experimental`, not before it, and
  had not changed (journal 0297).
- Security roadmap S12, tests only (journal 0298): the SELinux run compares shared mappings
  (read, write, and a type the client may open but not map), attribute writes, hard links and
  renames directly and through the layer, each change made once per view; the Smack run adds
  shared mappings, `SMACK64MMAP`, exec (refused through the layer, which is `SB_I_NOEXEC`), a
  refused unprivileged mount and a labelled mounter with `CAP_SYS_ADMIN` only. New static helper
  `tests/mmapfile.c`.

## v0.6.0-experimental — 2026-11-15

Seventh source pre-release, and the first of stage 2 (technical preview) of
`docs/distribution-strategy.md` §8, declared on 2026-11-15 with the third-party reproduction
still pending (ADR-0039, journal 0297; issue #195 asks for it, pinned to this tag). A minor
version, as decided on 2026-11-11 (journal 0284): the UAPI header changed only in comments and
the on-disk conventions did not, but the release adds functionality. Its source archive is signed
with Sigstore and carries SLSA provenance, as before. No binaries are attached; the experimental
`.deb` packages are a separate step. No independent human review of the kernel code.

- **Kernel (four narrow exceptions to the freeze):** the S16 self-check, a test-only parameter
  (ADR-0033); adaptations to Linux 7.3 and Ubuntu's 7.0 series (ADR-0034, ADR-0036); lower files
  opened under the mounter's credentials, as overlayfs does (ADR-0037); the index keeps no
  pointer to layer inodes, which closes issue #117 (ADR-0038).
- **Fixed:** fair shares of the index budget, the rest of F2 (ADR-0027); the scan fallback's
  walk by path (GHSA-f769-xjf5-54wc); permission-change accounting through a hard-link alias in
  an unbuilt domain; issues #167 and #168.
- **Kernels:** Debian 6.12.115, 7.3.3 and 7.3.4 and Ubuntu's 7.0 series join 6.12.111 and
  6.12.113 in the matrix (the 7.x kernels for the layer module only); upstream 6.12.116 for
  KASAN; `make layer` refuses a kernel outside the matrix. One page of matrix and limits
  (`docs/matrix-and-limits.md`).
- **User space:** the workspace commands of the `moobfs` CLI (ADR-0035); experimental DKMS and
  Debian packages, reproducible and tested in VMs (ADR-0028), not published.
- **Testing:** security roadmap S3 and S14 to S21 done (syzkaller, mutants, KCSAN,
  permission-sequence campaigns, TLA+, fstests `auto`); SELinux, AppArmor and Smack runs; the
  container, package, backup and restore acceptance steps; a first exploratory run on s390x.

The entries below are the detail.

- Recoll's source decodes MoobFS typed attributes when built with `-Dmoobfs=true` (off by
  default), from the project's merge request !57 rewritten by Recoll's maintainer (journal 0296).
  `docs/client-contract.md` §4 notes it; packaged Recoll still sees the stored bytes.
- The index keeps no pointer to layer inodes (issue #117, journal 0295, ADR-0038, a fourth
  exception to the kernel freeze). Eviction of a layer inode no longer takes the mount-wide index
  lock, and instantiation takes it only to drop a removed file's record; since journal 0223 an
  inode with an index record still took it on both, which a reclaimer waited on behind any
  index writer. A query names a result in memory by looking its inode up by number in the inode
  cache, which is now keyed by the lower inode number. Records are freed after an RCU grace
  period and are 8 bytes larger. The step `ixlock` now also measures inodes with a record; on
  the old code they waited 6.7 s.
- The KASAN harness checks the ext4 lower with `e2fsck -fy` after the fault-injection step
  (journal 0293): the injected faults reach ext4 under the layer, which records them as errors,
  and the next step mounted that lower with the record still set. The check fails on damage
  e2fsck cannot repair; in its first run it repaired one inode that `ext4_evict_inode()` had
  left allocated when its journal start failed, as ext4 does by design.
- The Ubuntu 7.0.0-43 guest of `vm/run.sh` gets 1 GiB instead of 512 MiB (journal 0292): it
  panicked at boot, out of memory before the module loaded, in 3 of 13 recent CI runs and 2 of
  10 rounds on the test host; 40 rounds at 1 GiB booted. `MOOB_VM_MEM` overrides the guest
  memory. Debian guests keep 512 MiB. No change to `layer/`.
- Regression tests for two recorded exceptions of ADR-0030 (journal 0289), no change to
  `layer/`. V8: `tests/passthrough.c` case `swapflag` (every lower in the suite) checks that a
  layer inode made while its lower file is an active swap area does not keep `S_SWAPFILE` after
  `swapoff`. 0114 item 6: the opt-in suite step `walklatency` (`tests/walklatency.c`,
  `MOOB_WALKLAT`) measures, with a real-time probe pinned to the walk's CPU, that releasing a
  built domain and unmounting give the CPU away. Both fail with their fixes reverted (KASAN
  negative rounds). V8 and item 6 leave the exceptions; four remain (0114 item 3, M7, M8.2,
  M8.3), confirmed by the maintainer on 2026-11-13. 0114 item 3 was re-assessed and keeps its
  reason.
- AppArmor ran for the first time (journal 0290): `vm/apparmor-local.sh` boots a guest of the
  host's Debian kernel, where AppArmor is the default LSM, with test profiles loaded in the guest
  only. A confined process is checked by the layer path, the mounter by the lower path; a reader
  needs rules on the layer paths only, the mounter on the lower paths. Negative round without
  ADR-0037's `override_creds()`: a confined reader's append through a confined mounter's layer
  is refused on the lower path (`MOOBFS_APPARMOR_FAIL`). A deny rule on a lower path does not
  cover the layer path, as with overlayfs and bind mounts (`docs/when-not-to-use.md`).
- Smack ran for the first time (journal 0294): `vm/smack-local.sh` builds the KASAN kernel pin
  with Smack as the only major LSM (`vm/smack.config`) and runs a labelled subject, uid 1000 with
  no capabilities, directly and through the layer. Labels, decisions, labels of new files
  (transmuting directory included), `QUERY2` and relabelling agree with the lower. Negative round
  without journal 0104's label read with the mounter's credentials: a confined first caller
  leaves the inode with the default label, and a `stat` Smack refuses directly is allowed through
  the layer. A `QUERY2` caller needs write access to the domain's label, because Smack checks
  `_IOWR` ioctls as writes (`docs/when-not-to-use.md`).
- The release workflow was rehearsed in the maintainer's fork with immutable releases on
  (journal 0288): a tag produced a published, immutable pre-release with the four assets, which
  `sha256sum -c`, `sigstore verify github` and `slsa-verifier verify-artifact` accepted; a tag
  whose release had a fifth asset was left as a draft, and deleting that draft did not burn the
  tag name.
- PR 198 (journal 0287, Debian 7.3.4) merged on 2026-11-12.
- Debian's `7.3.4+deb14-amd64` is a supported kernel, layer module only (journal 0287), next to
  `7.3.3+deb14-amd64`, which sid replaced with it on 2026-11-12. Both come from
  snapshot.debian.org at a fixed time. CI gains "Native Linux VM (Debian 7.3.4)" and the KASAN
  leg "Layer suite under KASAN/lockdep (7.3.4)" (upstream 7.3.4); `MOOB_DEBIAN_KERNEL=7.3.4
  make vm-test` and `MOOB_KASAN_KERNEL=7.3.4 sh vm/kasan-local.sh` run them locally.
  Announcement under rule 3 of `docs/compatibility.md`: `7.3.3+deb14-amd64` and its KASAN leg
  are planned for removal in the release after the next one.
- apt retries and a fallback Ubuntu mirror (journal 0285): `vm/apt-install.sh` installs with
  `Acquire::Retries` and, on Ubuntu, switches once to `mirrors.edge.kernel.org` (archive and
  security, signatures still checked) when the image's own sources fail. Used by `vm/Dockerfile`,
  `vm/fstests-ubuntu/Dockerfile`, `vm/ubuntu-drift.sh` and the Lint job, after Canonical's
  nameservers stopped answering over IPv4 on 2026-11-11 and four attempts of the post-merge CI
  of `d96b0db` failed on DNS.
- Linux 7.0, Ubuntu 26.04 LTS's series (and 24.04's HWE kernel), for the layer module
  (ADR-0034, journal 0281). The 7.3 forms start at 7.0 (`MOOBL_VFS_70`); `.create` keeps `excl`
  until 7.3 (`MOOBL_CREATE_73`, with a `static_assert` on the type of `->create`); 6.13 to 6.19,
  7.1 and 7.2 stay refused at build time. The 6.12 and 7.3 builds are unchanged. On Ubuntu's
  kernels the build prints a frame-size warning for `query2_exec()` (1248 bytes against
  Ubuntu's 1024-byte threshold), accepted by the maintainer with no code change.
- `scripts/supported-kernels` admits a series entry whose `*` is Ubuntu's ABI number
  (`7.0.0-*-generic`, ADR-0036); `make install`, `moobfs mount` and DKMS's
  `BUILD_EXCLUSIVE_KERNEL` read it alike. Debian entries stay exact releases.
- Harness: `MOOB_UBUNTU_KERNEL=7.0.0-43 make vm-test` runs the suite on Ubuntu's
  `7.0.0-43-generic` (zstd modules, built-in ext4, loop and dm-mod handled by the new
  `vm/stage-modules.py`); `MOOB_KASAN_KERNEL=7.0 sh vm/kasan-local.sh` runs upstream 7.0.14;
  `vm/fstests-ubuntu.sh` runs fstests on Ubuntu's own kernel from another distribution's host.
  CI gains "Native Linux VM (Ubuntu 7.0.0-43)", the KASAN leg "Layer suite under KASAN/lockdep
  (7.0.14)" and a weekly build against the newest Ubuntu 26.04 kernel
  (`.github/workflows/ubuntu-drift.yml`).
- PR 193 (journal 0280) merged on 2026-11-10 (journal 0281).
- `docs/matrix-and-limits.md`: the one page that stage 2 of `docs/distribution-strategy.md` §8
  asks for: supported and exploratory kernels, lowers, which suites ran where, and the known
  limitations, one line each with a link. `scripts/check-matrix-page.sh`, run in CI, keeps its
  releases equal to `scripts/supported-kernels` and the KASAN pins, checks its links and its
  length; the retired-claims check reads it (journal 0282).
- `docs/when-not-to-use.md` and `SECURITY.md` no longer say that issue 118 is open; it was closed on
  2026-10-27 with the slow-lower run of journal 0210 (PR 160). The old wordings are retired claims
  (journal 0282).
- Stage-2 decisions of 2026-11-11 (journal 0283; `docs/distribution-strategy.md` §8 and ADR-0030
  amended, earlier text kept): the remainder of issue 117 (an inode with an index record takes
  the index lock for writing on instantiation and eviction) is a documented limit of the
  technical preview, listed in `docs/when-not-to-use.md` §3, with the issue open until the
  kernel freeze is reviewed after `v0.6.0`; acceptance step 5 now states what the module does
  through a bind of a domain directory (`QUERY2` answers, `GET_INFO` and the v1 `QUERY` return
  `ENOTTY`); GHSA-756j-cgwq-gvwm, fixed and published, is not an open known leak; Part B of
  `docs/review-findings.md` stays informative, outside the review criterion.
- `.github/workflows/release.yml` works with immutable releases: the release is created as a
  draft, the archive, its SHA-256, the Sigstore bundle and the SLSA provenance are attached to
  the draft, and a last job publishes it; the generator no longer uploads (journal 0284).
- Release decisions of 2026-11-11 (journal 0284): `v0.6.0-experimental`, a minor version for the
  7.3 and Ubuntu 7.0 ports and the workspace CLI, is tagged only when stage 2 is declared; "a
  third party reproduces everything" means Parts A and B of the route of issue #195; a
  reproduction at `d96b0db` counts if `layer/` does not change; packages stay unpublished until
  then.
- Six Part A findings (0114 items 3 and 6, V8, M7, M8.2, M8.3) are recorded exceptions to
  criterion (2) of ADR-0030, by the maintainer's decision of 2026-11-11, each with its reason
  (ADR-0030 amendment, journal 0284). Finding 0114 item 8 got a test in the SELinux harness,
  which could not work and was reverted; it is a seventh recorded exception (ADR-0030, amendment
  of about 21:30).
- SELinux: the layer opens lower files under the mounter's credentials, as overlayfs does
  (ADR-0037, the third exception to the kernel freeze; journal 0286). Before, it opened them as
  the caller and read them as the mounter, so a confined mounter needed `fd use` on the domain
  of every process that read through it and got `EACCES` on directory reads without it (found
  on 2026-11-11, journal 0284). New SELinux step `SELINUX_MOUNTER_PASS`, which fails on the old
  code. The same step gives finding 0114 item 8 its test, `SELINUX_DIRREAD_PASS`, which fails
  when directory reads run with the caller's credentials; item 8 leaves the recorded exceptions
  of ADR-0030, and six remain.
- `tests/passthrough.c` pins the accepted limits V2 and V1 (`PT_LIMITS_PASS`) and the errnos of
  `SB_I_NOEXEC` and `SB_I_NODEV` (`PT_NOEXEC_PASS`); `docs/review-findings.md` is no longer a
  draft: every Part A finding is tested or listed for the maintainer's decision (journal 0284).
- Issue #195 asks for an independent reproduction of the stage-2 test evidence on another KVM
  host, pinned to `d96b0db`; `docs/help-wanted.md`, both READMEs, the FAQ, the site and both
  status pages point to it. `docs/matrix-and-limits.md` states issue 117 as a documented stage-2
  limit and GHSA-756j-cgwq-gvwm as fixed (journal 0283).
- Regression tests for Part B findings that had none (journal 0283): `fallbackfault` in the KASAN
  harness (0083 E: a chmod whose per-domain note cannot be stored still turns per-result checks
  on, `FALLBACK_FAULT_PASS`; written, its VM run pending), `scripts/test-steps-filter.sh` in
  `make lint` (0211-1), `make image-setup-unit` (0211-3; not run yet), and `tests/tools-uid.sh`
  and `tests/tools-uapi.sh` in `make hostile-test` (0213-2 and 0213-3, the latter through an
  `LD_PRELOAD` stand-in for `QUERY2`). 0083 A has no test: one that fails without its fix needs a
  kernel change.
- Python library: `layer_mounted()` reads `struct statfs`'s `f_type` with the width of the ABI,
  32-bit on s390x and a native `long` elsewhere; on s390x it was False on every mount, so
  `Domain` never used the kernel backend. Unit tests in `make pylib-test` decode fixed s390x and
  x86-64 buffers on any host (journal 0280).
- `vm/kasan.config` builds Landlock (`CONFIG_SECURITY=y`, `CONFIG_SECURITY_LANDLOCK=y`,
  `CONFIG_LSM="landlock"`): the step `landlock` had been skipped in every KASAN guest, the
  workflow's two legs included (journal 0280).
- Known limitation, recorded by the maintainer's decision: on a debug kernel much slower than the
  x86-64 KASAN guests, large domains' builds stop at the module's 10 s CPU bound and the
  `overbudget` and `ixlock` steps miss their time thresholds (`docs/testing.md`, journal 0280).
- PR 190 (journals 0275, 0277) and PR 191 (journal 0276) merged on 2026-11-09; journals 0272,
  0275 and 0277 closed. `vm/kasan-local.sh` runs the KASAN workflow's 7.3 leg with
  `MOOB_KASAN_KERNEL=7.3` (journal 0279).
- Review finding V-c of journal 0114 has a test of its own: suite step `dirstall`
  (`tests/dirstall.c`) stalls root's `getdents64` of a checked domain's directory on a
  userfaultfd fault in its buffer, with a creation queued behind it, on ext4, btrfs and XFS; the
  query whose per-result check walks that directory waits, and a query of another domain by
  another user still answers. A negative round with `query_sem` held across the checks, as before
  journal 0116, fails the step. `vm/kasan.config` gains `CONFIG_USERFAULTFD=y` so the KASAN guest
  runs it (journal 0278).
- A first run of the modules on a big-endian kernel (journal 0280, exploratory, one host):
  `MOOB_ARCH=s390x make vm-test` on an s390x host builds the same Docker/QEMU flow for Debian's
  `6.12.111+deb13-s390x` (the same Debian source version as the amd64 default) and boots it on
  the `s390-ccw-virtio` machine; disks are found by serial there, since CCW probing does not keep
  the command-line order. Under KVM on an IBM z17 instance the full suite passed twice
  (`MOOBFS_VM_PASS`, `MOOBFS_LAYER_PASS`, `MOOBFS_ACCEPTANCE_PASS`; 839 s), with no endianness
  mismatch; one suite check (the T2 cursor patch) assumes a little-endian inode field and is
  recorded, not changed. s390x is not a supported architecture; amd64 runs are unchanged;
  `layer/` is unchanged. Second round (journal 0280): the T2 cursor check patches the inode's
  high byte on either byte order; `vm/cross-machine.sh` and the step `crossmachine`
  (`MOOB_CROSS`) check that ext4, btrfs and XFS trees and an M1 image written by x86-64 user
  space read the same on s390x (passed, with a negative round); `vm/kasan-local.sh` builds and
  boots on an s390x host (`vm/kasan-s390x.config`: `CONFIG_KVM=n` for the guest kernel). Under
  KASAN/UBSAN/lockdep on s390x the ext4, btrfs and XFS steps passed; the full KASAN run stopped at
  `release`, whose 500-file build exceeds the module's 10 s CPU bound on that debug kernel.
  Third round: the later steps by name under KASAN on s390x, 15 passed (fault injection
  included), 1 skipped, 7 failed, with no kernel diagnostic; the failures are the same build bound
  and two timing thresholds of tests, and one defect of the Python library on s390x:
  `layer_mounted()` reads `struct statfs`'s 32-bit `f_type` as a `long` there, so the kernel
  backend is never used (recorded, not fixed; journal 0280).
- Regression tests for five review findings that had none in a gate, all in the full
  `make vm-test`: steps `deeptree` (R2-1) and `samedir` (R2-2) run the reproducers of journal
  0153 on ext4, btrfs and XFS; `tests/layer.c behind` in `run_lower` checks names changed on the
  lower behind the layer (V4/M5); step `attrlist` checks on btrfs and XFS that a file with an
  attribute list over 64 KiB is reported by `moobfs-check` and left out of the index (R2-12);
  step `limits` checks that a repeated build failure is logged once (M8.7). Each fails in a
  negative round without its fix (journal 0276). Tests only; `layer/` is unchanged.
- Debian's `6.12.115+deb13.1-amd64` (trixie-security) and `7.3.3+deb14-amd64` (sid; layer module
  only, the M1 module stays on 6.12) are supported kernels: listed in `scripts/supported-kernels`,
  so accepted by `make install` and built by DKMS, with a native CI job each; the KASAN workflow
  gains a 7.3.3 leg, and the 6.12 leg keeps its required-check name. `generic/301` is excluded on
  btrfs in fstests `quick` as in `auto`. `docs/compatibility.md` rule 2 is amended: `make install`
  and DKMS refuse by exact release, `make layer` by API series (journal 0277). PR 190, merged on 2026-11-09 (`b35dbf9`); the three
  new CI jobs passed on their first run.
- The layer builds on Linux 7.3.3 as well as 6.12 (ADR-0034): the changed kernel interfaces are
  adapted in `layer/moobl_compat.h`, keyed on the kernel version, with overlayfs 7.3.3 as the
  model; the 6.12.116 object code is unchanged. On 7.3.3 the full suite (Debian's
  `7.3.3+deb14`), KASAN/UBSAN/lockdep and fstests `quick` on ext4, btrfs and xfs (631 tests each)
  passed; 7.3.3 became a supported kernel the same day (journals 0275 and 0277).
- The upstream test kernel (KASAN, KCSAN, coverage, interop, arm64 KASAN, static analysis and the
  checkpatch tag) moves from 6.12.112 to 6.12.116; the full KASAN/UBSAN/lockdep suite passed on it
  (journal 0272).
- ADR-0034: a second narrow exception to the kernel freeze, for adaptations to newer kernel
  interfaces only; a compile-only probe found the module builds on 6.12.116 and needs a port for
  7.3 (journal 0272).
- ADR-0035 (accepted 2026-11-09): the workspace layout for `domain_depth=2` (`<ns>`, `<ns>/shared` with a
  base-only default ACL, `<ns>/<agent>`) and the `moobfs` commands that make it. Implemented
  locally in user space (`tools/moobfs-workspace.c`, `tools/workspace.h`): `moobfs mount`
  (supported-kernels list, a lower out of reach of other users, default depth 2), `moobfs status`
  (module version and `srcversion`, then `info`), `moobfs workspace create`, `grant`, `revoke`
  and `list`. Unit tests `workspace_test` in `make test`; VM acceptance `make workspace-test`
  passes. `make install` and the `moobfs-tools` package now install the
  supported-kernels list under `share/moobfs/` (journal 0273, in progress).
- Stage 2 acceptance step 3: `make package-test` backs up the lower with `rsync -aHAX`, restores
  it onto ext4, XFS and btrfs, compares names, owners, modes, attributes, ACLs and contents, and
  mounts the layer on each restored copy; passes (journal 0273).
- ADR-0035 corrected after its first VM run: files that fail the homogeneity rule are left out
  of `QUERY2`, not answered with per-result checks as the ADR said, so shared files (`0660`)
  were never found. The shared area's default ACL is now `u::rwx,g::rwx,o::r-x` (files `0664`,
  in the partition) and `grant ro` no longer touches it (journal 0273).
- PR 186 merged (`26d18a8`): S18 done; every post-merge check passed (journal 0270).
- S15 done: the longer permission-churn profile passed under KASAN/UBSAN/lockdep in each of the
  seven S18 campaigns, 1,741,824 `QUERY2` checks with zero mismatches (journal 0270).
- ADR-0033: a narrow exception to the kernel freeze lets S16 add its self-check, a test-only
  module parameter, off by default, that only reads and warns (journal 0270).
- S16 done: the module parameter `selfcheck` (tests only, off by default) reads each file again
  from the lower after every update and every build reading and compares its record; the suite
  step `selfcheck` and `MOOB_SELFCHECK=1` for the whole suite. The full suite ran with it on with
  no difference; three S14 mutants make it warn (journal 0271).
- The test host's S18 schedule runs weekly instead of nightly (journal 0270).
- `actions/setup-java` 6.1.0 → 6.2.0 in `tla.yml` (Dependabot PR 185), pinned by commit.

- S21 done: PR 183 merged (`d6ce35e`); the first GitHub run of `tla.yml` checked all eight
  configurations of the model as expected, and every post-merge check passed (journal 0267).

- S21: a TLA+ model of the index loader and the update hooks (`formal/`), checked by a pinned
  TLC with `make tla-check` and in CI (`tla.yml`). It found two completeness defects, both
  corrected: a rename during a domain's first build could leave a record with part of the
  file's attributes when the build ended before the rename's hook ran (F1), and an unlink
  that left other names called no hook, so a build could record the removed name (F2). New
  regression step `hookrace` (`tests/hookrace.c`) with the test-only module parameter
  `rename_hook_delay_us`; passes on ext4, btrfs and XFS with the corrections and fails without
  each. S18 counts again from the corrected code (journal 0266; full native and KASAN/UBSAN/lockdep
  suites passed).
- ADR-0028 (DKMS and Debian packages, item C6) accepted by the maintainer as implemented;
  publishing the packages still waits for stage 2 (journal 0269).
- `hookrace` gains the mode `renameover`: the rename path of finding F2, a file renamed over
  one of two names during its reading. It passes on ext4, btrfs and XFS, and fails without
  the rename's hook call (journal 0268).
- S18 done: seven complete syzkaller campaigns on the corrected code (c01–c07) passed all
  phases, with zero crashes and complete corpus replays. Campaigns on the test
  host run one at a time, since its CPUs 4–7 are hyperthread siblings of 0–3 (journal 0248).

- S20 done: `tests/coldmove.c`, written by a second model from the specification only
  (receipt in `docs/s20/coldmove/`), runs in the `permgaps` suite step; it passes with
  correction 4f17fb4 and, without it, the step fails on the kernel warnings the test
  triggers (journal 0265).

- Python library test: the racing-swap scan test checks that the walk finds the file after
  the race instead of during it, which depended on scheduling; its security assertions are
  unchanged (journal 0264).

- Keep cursor-tampering fixtures private and readable by the test uid after the 0600
  output change; add an actual cursor-mode assertion. Passed in a native VM and under
  KASAN/UBSAN/lockdep on ext4, btrfs and XFS, and in the full native and KASAN suites of
  the follow-up unit (journal 0263).

- Verify existing first scheduled userspace-fuzzing and weekly benchmark artifacts,
  including ZIP digests, raw records and regenerated reports (journal 0262);
  no additional S18 campaign or reference performance claim.

- Reconcile completed G2/S3, fstests reruns, first scheduled fuzzing and static-analysis
  runs across current summaries; preserve dated checkpoints and distinguish published main
  from the local correction. S20 remains partial after evidence review (journal 0261).

- The VM test client creates new cursor files with mode0600 before umask and reports
  buffered cursor-write failures. Existing-file overwrite behavior is unchanged; no kernel
  or UAPI change. Userspace negative/positive controls passed (journal 0261).

- Allow explicit S18 campaign deadlines and fuzzing-duration caps outside the default
  nightly calendar, with five passing offline orchestration controls (journal 0248).

- Fix permission-change accounting through a hard-link alias in an unbuilt domain:
  invalidate the old domain and drop its record instead of charging a missing partition.
  An independent functional fixture reproduces the warning on old code; focused ext4,
  btrfs and XFS KASAN/UBSAN/lockdep validation and both full native/KASAN batch gates
  passed locally (journal 0259); long corrected campaigns remain pending.

- S18 acceptance requires seven complete, audited campaigns with comparable workload,
  runnable by day or night and on coordinated hosts in parallel (maintainer amendment,
  2026-11-02); calendar nights are no longer a gate. No pending result is approved by this change.

- CI jobs for S14 and S17 (journal 0247):
  `.github/workflows/mutation.yml` runs the mutant catalogue of the homogeneity rule
  (`scripts/mutants.py run`, Debian 6.12.113 VM under KVM) in four shards plus a baseline job on
  the unmutated tree, weekly, on demand and on pull requests touching the catalogue, the script
  or `layer/index.c`, and fails when a mutant survives; `.github/workflows/coverage.yml` builds
  the upstream test kernel with `vm/gcov.config` and the layer with `GCOV_PROFILE=y`, runs the
  suite in virtme-ng (`vm/gcov-guest.sh`) and keeps an lcov branch report of `layer/` as an
  artifact, weekly and on demand. Neither is a required check. Checked offline: actionlint,
  shellcheck, `check-pins.sh --offline` (with a negative round), retired claims. First CI:
  mutation baseline and all 23 mutants passed; coverage suite passed but LCOV rejected a
  negative counter. The coverage-only module build now uses atomic profile updates and
  preserves compiler notes/configuration and build hashes. Its next suite passed but the
  distro LCOV 2.0 failed on macro branch merging; the same saved counters produce a valid
  report with LCOV 2.6. That release is pinned by SHA-256. CI run 41357772643 passed on 1071845:
  2,250/3,120 branches (72.1%); report/HTML, suite markers and artifact hashes checked.
- S15 permission-sequence harness (journal 0250, validation in progress): the default
  `permchurn` suite step runs seeded chmod, chown, access-ACL, rename, link and unlink
  sequences against the lower kernel as nine identities, including delayed builds.
  `MOOB_PERMCHURN=SEEDS,STEPS[,FIRST]` selects a longer campaign.
- Long-test harnesses (journal 0248, validation in progress): `make fstests-auto`
  applies the exclusion lists, per-call KCOV corpus replay implements ADR-0032,
  and a restartable nightly runner retains permission/fuzzing/replay reports.
  The real three-seed replay smoke and both full integration suites passed; the nightly
  schedule was installed on 2026-10-31. The ext4 exclusion-list rerun passed with
  229 pass, 549 notrun and zero fail; XFS also passed with 372 pass, 406 notrun and
  zero fail. Btrfs passed with 339 pass, 436 notrun and zero fail on 2026-11-01,
  completing the three exclusion-list reruns locally. The first nightly report records incomplete permissions
  and replay phases; corrected replay deadline/accounting passed bounded and resumed guest
  controls and were installed for the next night. The longer permission profile passed
  on all three lowers under KASAN/UBSAN/lockdep in a focused daytime run (248,832 checks);
  The full 1,261-program corpus replay passed on 2026-11-01: zero failed/unreached,
  688/781 call sites (88.1%), source hashes and cache union verified. A complete nightly
  report remains pending; the separate daytime continuation does not rewrite the first night.
  The second night passed long permissions (72 seeds, 248,832 checks) and fuzzing, but
  saved an incomplete replay (259/1,116, zero failed, 857 pending). The next daytime
  continuation completed 1,116/1,116 on 2026-11-02 (857 new, 259 reused, zero failed/unreached;
  689/781 call sites, 88.2%), with source/binary/cache checks passed. Both original night
  reports remain incomplete; zero of seven complete nights accepted.

- S3 done (journal 0245, ADR-0032): its coverage threshold counts the handlers' KCOV call
  sites, 781 on the current module, instead of the manager's 809 PCs, 28 of which cannot be
  covered. The handlers reach 688 of 781 (88.1 %); the value stays 85 %. Documentation only.
- G2 (predictable shared operation) is done: the maintainer accepted its diagnostics, deployment
  recipe and VM runs on 2026-10-30 (journal 0243).
- Roadmap: a planned applicability track for corporate directory identities, D1 to D3 (journal
  0244; planned, nothing run).
- Repository settings (journal 0240; no code change): releases are immutable, commits made in
  the GitHub web interface must be signed off, and the `main` ruleset blocks a merge that adds a
  CodeQL alert of high or critical security severity or of error severity.
- Review categories and the stage-2 review criterion (journal 0240, ADR-0030; documentation
  only). The external reviewer's private reports (F15, F16, GHSA-756j-cgwq-gvwm, and in user space
  GHSA-4gr9-rvgr-44qj, GHSA-3wx4-fh9w-2v66 and the pointer behind GHSA-f769-xjf5-54wc) were
  AI-assisted: the reviewer chose where to look, reproduced the defects and wrote or checked the
  fixes. Documents now use three categories: automated tools, AI-assisted reviews (those reports
  and the source reviews of journals 0111 and 0114) and independent human review, of which there
  has been none; wordings that presented the reports as partial human review are retired.
  ADR-0030: stage 2 (technical preview) requires strong automated coverage, every AI-assisted
  finding reproduced with a regression test, and S14 to S21 done, with no human review; stage 3
  (public release) requires a hand-read human review of the credential paths and the `QUERY2`
  authorization by a volunteer who knows the VFS.
- The `QUERY2` domain-build deadline counts the builder's CPU time (ADR-0031, accepted; journal
  0241). The ten-second deadline of ADR-0019 counted elapsed time, so a slow lower alone could
  refuse with `ETIMEDOUT` a build that fits `index_build_work`, and every retry with it: the cold
  first `QUERY2` of a 7,459-file domain on an `O_DIRECT` disk (journal 0238), a lower slowed to
  400 ms per I/O (journal 0210). The ten seconds now count `se.sum_exec_runtime` of the building
  task, the clock of `RLIMIT_CPU`; a 120 s elapsed backstop (the hung-task default) bounds how
  long a build holds its domain. Same errno, no partial answer, no interface change; only builds
  refused before can now succeed. Test-only `scan_spin_us` module parameter; the opt-in
  `buildtime` step checks a 12 s sleeping build completes, a 12 s spinning build and a 126 s
  sleeping build are refused. `make checkpatch`, `make lint` and the retired-claims check ran
  locally. On the dedicated host (2026-10-30, journal 0241): `MOOB_ONLY=buildtime make vm-test`
  passed (`BUILD_TIME_PASS`), main's module failed it at `bt-sleep-refused`, and `buildtime`,
  `buildlimit`, `buildwork` and `buildmoved` passed under KASAN/UBSAN/lockdep. Journal 0238's
  case (`O_DIRECT` lower on the host's rotating disk, other guests running) still refused the
  cold first `QUERY2` of `ns3`, now at the 120 s backstop; the query after it completed.
- Kernel static analysis (security roadmap S5 and S19, journal 0242; tests and CI only, no
  kernel, UAPI or format change). `make static` runs `W=1` with gcc and with clang, `sparse`,
  `smatch`, Coccinelle (`coccicheck`), the clang analyzer (`clang-analyzer`) and `kernel-doc` on
  `layer/`, `kernel/` and `include/` in a pinned image (`tests/static/Dockerfile`), and the new
  `.github/workflows/static.yml` runs the same command on every push and pull request (not yet
  run on GitHub; not a required check). Findings are compared with `tests/static/baseline.txt`,
  where the six current ones (four of the clang analyzer, two of Coccinelle, all in
  `layer/index.c`) are justified as not defects; a new finding, a stale entry or a checker that
  misses the known defect of the canary module `tests/static/canary` fails the run. sparse,
  smatch, `W=1` and kernel-doc report nothing.
- Mutants of the homogeneity rule (security roadmap S14, journal 0242).
  `tests/mutation/homogeneity.mut` lists 23 mutants of `reach_ok()`, `target_ok()`, `ext_acl()`,
  `place_dentry_above()`, `index_load()` and the scan's and the rename's `inner_ok`, each with
  the suite steps expected to fail it; `make mutants-check` proves that each applies, builds and
  changes the object code (no equivalent mutant). `python3 scripts/mutants.py run` runs them in
  the VM. On the dedicated host (2026-10-30) the first run killed 16 of 23; M02 and M21 were
  killed by a step their steps line left out (completed), and M11, M16, M19, M22 and M23
  survived even the full default suite. New checks in the `ext4`/`btrfs`/`xfs`, `minacl` and
  `permmatrix` steps (a directory with attributes below a private directory, read by the build
  or moved there during it; an ACL the lower cannot read, in a rename; a path deeper than 64
  levels) kill them, and a run of the whole catalogue killed all 23.
- `docs/security-roadmap.md` gives S14 to S21 a plan, an effort and a done check each, and
  `CONTRIBUTING.md` the S20 checklist item for changes to the permission rule or the index
  protocol (journal 0242).
- G2's user-visible diagnostics and deployment recipe (journal 0243; user space only, no kernel,
  UAPI or format change). New `moobfs diagnose [--json] <path>`: read-only report of what bounds
  a query by the caller (domain role of the path, index on/off, budget and build work, the
  memory cgroup of the process and the smallest `memory.max` above it with its usage and how
  often it was reached, `RLIMIT_NOFILE`, test-only module parameters left set, and for root the
  index's use of its budget and the tracepoints); warnings exit 2. `moobfs query` now says, after
  an `ENOMEM`, whether a memory cgroup's own limit was reached during the query (its local `max`
  or `oom` count in `memory.events.local` grew) or the index budget or the uid's share refused
  it; the `E2BIG` and `EDQUOT` messages name the bound. `docs/operations.md` §5 gains "Limits for
  a shared mount": the three bounds, the `user-.slice.d` drop-in setting `MemoryMax=`, per-user
  overrides, sizing, services and `sudo -u` outside user slices; §8 gains the exit-75 and
  OOM-kill rows and the tracepoints (`err=` of `moobfs_domain_build`). Tests: `tests/diag_test.c`
  in `make test` (portable; two negative variants fail it), `moobfs diagnose` usage and no-layer
  exit in `tests/tools-json.sh`, new VM suite step `diag` and a `MEMORY_LIMIT` check in
  `make install-test`. On the dedicated host (2026-10-30): `MOOB_ONLY="limits diag" make vm-test`
  and `make install-test` passed, and both negative rounds failed where expected; G2 waits for
  the maintainer.
- `moobfs-check` and `moobfs-index` walk by directory descriptor (journal 0232, issue #168).
  They walked with `nftw()` and read attributes, ACLs and the directories between by path, so
  another writer of the tree who swapped a directory for a symbolic link while root ran them
  could make them list a directory outside the root and report its files, with their
  attributes, under names inside it. `tools/walk.h` now opens every entry relative to its
  directory's descriptor with `O_NOFOLLOW` and judges and reads it through that descriptor
  (`fstat`, `fgetxattr`, `flistxattr`); entries the caller cannot open for reading, and FIFOs,
  sockets and devices, are read through an `O_PATH` descriptor and `/proc/self/fd/N`. At most 32
  directories are held open; deeper ones are reopened by name with an identity check. Output is
  byte for byte the old one on unchanging trees (5 229 comparisons as a user and 5 249 as root
  on hostile trees). New `tests/tools-walk.sh` in `make hostile-test`, with `hostile swap`
  (`renameat2(RENAME_EXCHANGE)`): the old tools answered from outside the root in about 78% of
  rounds, the new ones in none. `docs/tools.md` states the guarantee and its limits.
- `bench/userspace/udx.h` applies the homogeneity rule of ADR-0025 (journal 0232, issue #168):
  an intermediate directory needs read and search for every class the domain lets traverse,
  every class is judged (it looked at the others' bits only), and only an extended ACL counts
  (`tools/ext-acl.h`, as the oracle; an ACL read that fails because the path was just renamed is
  judged on the `lstat` already taken). `bench/userspace/test.sh` gained a `0711` and a `0705`
  directory, on which the old rule differed from the oracle (6 of 296 comparisons).
- Test gaps of issue #168 closed in the suite (journal 0233; tests only, no kernel, UAPI or
  format change). The set-user-ID check of GHSA-6xf4-r246-92r6 (`tests/layer.c`) now also
  writes through the layer with `splice(2)` from a pipe and with `sendfile(2)`, the layer's
  `->splice_write` path; the bit is cleared on ext4, btrfs and XFS, and a module whose splice
  path keeps the mounter's credentials fails it. The `permmatrix` step runs on btrfs and XFS as
  well as ext4. The `rootpath` step starts its waiting query once the part outside the domain is
  built instead of after a fixed 100 ms, and an inconclusive attempt plants twice the files for
  the next (up to four attempts), so it concludes under KVM, where it stopped twice at
  `rootpath-race-inconclusive-btrfs`.
- Documentation and manual workflows of issue #168 (journal 0234). `docs/when-not-to-use.md` and
  `docs/compatibility.md` state that the inode-generation check of journal 0216 needs a lower that
  sets `i_generation` (the NFS client leaves it 0, FUSE takes the server's) and that on ext4
  without `metadata_csum` an inode's owner can set it with `EXT4_IOC_SETVERSION` on the lower.
  `docs/security-roadmap.md` and `docs/adoption-risks.md` gain a marked current-state section that
  `scripts/check-retired-claims.sh` now reads (and fails without), with dated notes on S12's
  SELinux sentence, S9's mount-time scan and risk 7. The manual KCSAN and arm64 KASAN workflows
  ran on `main`: KCSAN passed (run 40873505079, no race in the module); arm64 KASAN failed once
  when the guest's own `wc`, run from virtio-fs under emulation, died with SIGSEGV and no kernel
  report (run 40873509652, the fault class of journal 0137), and passed on a second dispatch (run
  40877439822).
- S9's remaining limits tested when hit and measured (journal 0235, ADR-0029 proposed; no
- S9's remaining limits tested when hit and measured (journal 0235, ADR-0029 accepted; no
  kernel change). New suite step `limits` (full suite): on a 1 MiB `index_budget` a domain
  larger than the whole budget is refused with `ENOMEM` to its uid, nothing released, another
  uid's domain kept; in a 16 MiB memory cgroup, retained `QUERY2` buffers (about 2 MiB each)
  fill it until a query fails with `ENOMEM` while another uid is answered; in a 4 MiB cgroup a
  6,000-file build fails with `ENOMEM` and builds nothing. New optional step `mountscale`
  (`tests/mount-scale.c`): the mount reads nothing of the lower, 0.4 to 1.5 ms cold and about
  80 µs warm from 100 to 200,100 files, with and without `noindex`; the first query of a domain
  over `index_build_work` is refused with `E2BIG` in about 0.5 s at 50,100 and 200,100 files.
  `tests/memcg-query.c` gains the `hold` and `build` modes.
- Reproducible build of the module and the packages (journal 0236; security roadmap S10, its
  second item). `make repro-test` (`scripts/repro-ko.sh`) builds the unsigned
  `layer/moobfs_layer.ko` for each listed kernel in two fresh `debian:trixie-slim` containers,
  pinned by digest, that differ in build path, uid, host name, time zone, umask and time, and
  requires byte-identical modules (marker `MOOBFS_REPRO_PASS: <sha256>`); each container also
  builds with the DKMS package's `MAKE` line, which must give the same module, and the two `.deb`
  packages must be byte-identical too. The build path reached the module through `__FILE__`
  (`WARN_ON`) and the debug information: `make layer` and the DKMS `MAKE` line now pass
  `KCFLAGS=-ffile-prefix-map=<source root>/=`, as `Documentation/kbuild/reproducible-builds.rst`
  asks for out-of-tree builds. `scripts/build-debs.sh` dates the changelog from
  `SOURCE_DATE_EPOCH` when it is set. A signed module is the reproducible one plus a signature
  that depends on the host's key. No change to the module's C code.
- Longer fuzzing and runtime hardening (journal 0237; security roadmap S7 and S8). Two new
  libFuzzer targets: `tests/fuzz_image.c` over the image parser `common/format.c` (shared by
  the M1 module and `fsck.moobfs`; the target writes the checksums an input's fields ask for so
  mutations reach the checks behind them) and `tests/fuzz_tools.c` over the query terms of
  `tools/query-common.h` and the ACL value of `tools/ext-acl.h`. `make fuzz` runs all three
  targets (`FUZZ_TARGETS`), `FUZZ_TIME` seconds each, and no longer writes new inputs into
  `tests/fuzz-corpus`. New workflow `fuzz.yml` (on demand and twice a week, not yet run on
  GitHub) fuzzes each target 45 minutes with its corpus kept in the Actions cache. Locally, no
  crash: 258 million executions of `attr` in 30 minutes, 1.6 million of `image` in 60 minutes
  (all lines of `common/format.c`), 66 million of `tools` in 30 minutes. `vm/kasan.config`
  adds `FORTIFY_SOURCE`, `HARDENED_USERCOPY`, `SLAB_FREELIST_HARDENED`/`_RANDOM`,
  `BUG_ON_DATA_CORRUPTION`, KFENCE, `SCHED_STACK_END_CHECK` and `DEBUG_OBJECTS` (`_FREE`,
  `_RCU_HEAD`); the full local KASAN suite passed with them (`MOOBFS_KASAN_PASS`).
- Weekly benchmark workflow (journal 0238; suggested by the external reviewer).
  `.github/workflows/bench.yml` runs the on-demand index benchmark of issue #68
  (`bench/ondemand.sh`, 60 000 memories of profile 8) every Monday, on demand and on pull
  requests touching its harness, in the disposable Debian 13 VM of `make install-test` under KVM
  on GitHub's `ubuntu-24.04` runner, one matrix job per lower filesystem (ext4, btrfs, XFS),
  and writes a table against the Mac mini reference to the job summary
  (`bench/ondemand-summary.py`). It fails on a harness failure or on counts different from the
  reference's, never on a timing. `make bench-test` (`MOOB_TEST=bench`, `MOOB_BENCH_FS`,
  `vm/bench-test/guest.sh`) runs the same locally. A trend monitor on shared virtual hardware,
  not a reference measurement; issue #68, a run on other physical hardware, stays open. amd64
  only: arm64 runners have no KVM. `make bench-tools` now also builds `build/host/query`, which
  `bench/ondemand.sh` and the other bench scripts call as `$BIN/query`; the steps of issue #68
  had no line that built it. `bench/ondemand.sh` predates the build limits of ADR-0019 and
  ADR-0020: its mount-wide `QUERY` of 60 000 memories is now refused (`E2BIG` or `ETIMEDOUT`)
  and stopped the script; the refusal is now recorded in `times.txt` and the script goes on.
  In the VM the lower's disk image stays in the host's page cache (`MOOB_BENCH_CACHE=host`), so
  its "cold" rows are cold in the guest only: with O_DIRECT the cold first `QUERY2` of a
  7 459-file domain exceeded the ten-second build deadline and was refused with `ETIMEDOUT`.
- fstests `auto` group over the layer, once on ext4, btrfs and XFS, Debian 6.12.113 (journal
  0239, security roadmap S2). Of 779 tests per lower, 229, 339 and 372 passed, 549, 436 and 406
  were not run, and 1, 4 and 1 failed, with no kernel diagnostic. None is a layer defect:
  generic/631 mounts overlayfs with the layer as upper, which overlayfs refuses (no `O_TMPFILE`,
  no `RENAME_WHITEOUT`); generic/186, 187 and 301 are skipped by fstests on btrfs by `FSTYP`,
  which the layer hides (baseline on plain btrfs; they pass over the layer on XFS). New
  `vm/fstests/exclude-auto.txt` and `exclude-auto-btrfs.txt`, per-test results in
  `vm/fstests/results-*-auto-6.12.113.txt`. The run with the lists has not been repeated.
- syzkaller, a sixth six-hour round (journal 0239, S3): 386 844 executions, no report, on the KASAN
  kernel with the S8 hardening options. `moobl_xattr_get()` is covered in the report (3 of 18 PCs),
  and a replay of the read seeds reaches all four of its coverage call sites. Every handler
  function is exercised; the handlers are at 684 of 809 PCs (84.5 %), below the 85 % threshold.
  New seed `xattr-get-security`. Harness knobs with unchanged defaults: `MOOB_FSTESTS_CPUS`,
  `MOOB_FSTESTS_MEM`, `SYZ_VMS`, `SYZ_CACHE`; the syzkaller summary now reads the manager's
  counter line, which the earlier pattern never matched.
- syzkaller, a seventh six-hour round (journal 0239, S3), with the same threshold and counting:
  seeds `query-long-path`, `query-moved` and `xattr-count`, written after a per-PC replay of the
  sixth run's corpus; the run kept that corpus. 301 716 executions, no report; the handlers at
  687 of 809 PCs (84.9 %), one PC below the 85 % threshold.
- Experimental Debian packages (journal 0229, ADR-0028; roadmap C6, security roadmap S10).
  `make deb` (`scripts/build-debs.sh`, `packaging/debian/`) builds `moobfs-dkms`, the module's
  sources with a `dkms.conf` whose `BUILD_EXCLUSIVE_KERNEL` is `scripts/supported-kernels`, and
  `moobfs-tools`, the four tools with their manual pages in `/usr/bin`. DKMS signs the module with
  the host's own key (`/var/lib/dkms/mok.key`); the project has no signing key. `moobfs-dkms`
  refuses to install next to a `make install` copy. `make package-test` installs them in a
  disposable Debian 13 VM under UEFI Secure Boot: an unlisted kernel is refused (DKMS exit 77), the
  module is refused until its key is in the MokList and loads after, an unsigned build is refused,
  and upgrade and roll back keep the query and `moobfs-check` equal to the oracle. The VM harness
  runs QEMU under KVM inside its container when the host has `/dev/kvm`. Not published.
- `moobfs query` and `moobfs info` work without `/proc/self/mountinfo` (issue #167, journal
  0230). Under a sandbox that denies reading it (Landlock without `READ_FILE` on `/proc`) the CLI
  stopped with exit 1 before issuing `QUERY2`. It now recognises the layer by `statfs`, issues
  `QUERY2`, learns the domain depth from `GET_INFO` when the directory is the mount root (so the
  mount-wide `QUERY` fallback is kept), and `info` finds the mount root by walking up the device;
  only `index_build_work` and `index_idle` (`null` in `info --json`) and the domain depth in
  one error message are then unknown. `docs/tools.md` states what the CLI reads.
  `tests/landlock_run.c` is now built by `vm/build-tests.sh`; new suite step `landlock`, which
  failed with the CLI before the change.
- The Python library's scan fallback walks through directory descriptors (journal 0231,
  ADR-0023 note; pointed out by the external reviewer after journal 0227). It listed, stat'ed
  and read every entry by path, so a member of a shared domain who swapped a directory or a
  file for a symbolic link during the walk could make it list a directory outside the domain or
  report a file outside it with that file's attributes. Every entry is now opened relative to
  its directory with `O_NOFOLLOW` (`O_NONBLOCK` for files) and judged and read through that
  descriptor; a directory reopened to descend must still be the inode that was judged. Answers
  for a tree that does not change during the walk are unchanged. Three new Linux tests fail on
  the old walk. `v0.5.0-experimental` has the defect; earlier tags have no scan fallback
  ([GHSA-f769-xjf5-54wc](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-f769-xjf5-54wc), severity low).
- Fair shares of the index budget (journal 0228, ADR-0027; security roadmap S9, the rest of
  finding F2). Each domain counts the bytes of its partition, and a build that does not fit
  releases the builder's own domains first and then, while the builder holds less than its
  share (`index_budget` over the uids with a built domain), the least recently queried domain of
  a uid holding more. A uid within its share keeps its domains against every other uid's build;
  one uid alone may still use the whole budget. **Behaviour change:** where ADR-0021 returned
  `ENOMEM` to a second uid while the first held the budget, that second uid now gets the room
  back if the first is above its share. New suite step `fairshare`; `buildcostevict` and
  `bench/client/g2_share.py` follow the amended property of protocol §9. Both failed on the
  module before the change.
- G2 latency ceiling (journal 0228, protocol §14, registered before measuring): beside a noisy
  neighbour a warm query's p99 at most twice its p99 alone, the neighbour's building queries'
  p99 at most 10 s, no partial answer. `bench/client/g2_contention.py` met it in 3 of 3 runs on
  the dedicated host (ratios 1.07 to 1.11).
- Dependencies (Dependabot): setuptools 84.2.1 for `python/`, virtme-ng 1.42 and certifi
  2026.10.23 for `vm/`.

## v0.5.0-experimental — 2026-10-28

Sixth source pre-release, the one to use instead of `v0.4.1-experimental`, which carries every
defect listed below. Findings F1 to F17 of ADR-0011 are fixed except the fair-shares part of F2
(S9). A minor version because the UAPI contract changed: the reserved byte of a query term must
be zero (ADR-0026) and two lookup errnos changed; sizes, offsets, command numbers and on-disk
conventions did not. The first tag whose source archive is signed with Sigstore and carries SLSA
provenance (`docs/security-operations.md`). No binaries, no packaging, no support; no
independent human review of the whole kernel code. Journal 0226.

- **Fixed (security):** F15, search-only directories (GHSA-95h9-j7c2-gcw6); records answered for
  a reused inode number (GHSA-756j-cgwq-gvwm); F16, a set-user-ID bit kept through a write
  (GHSA-6xf4-r246-92r6); F17, a minimal ACL that refuses the caller (GHSA-82w5-ph62-47wf); F13
  and the review findings of journals 0144, 0151 and 0155 (R1, R2, issues 110 to 117 and 119);
  domain records kept until unmount (issue 113); in user space, the MCP adapter's paths
  (GHSA-4gr9-rvgr-44qj) and the LangGraph store's batched labels (GHSA-3wx4-fh9w-2v66).
- **Behaviour changes:** a casefolded lower directory gives `EREMOTE`, and a name in a directory
  casefolded behind the layer `ESTALE`; a query term with a nonzero reserved byte gives `EINVAL`.
- **Passthrough:** `posix_fadvise`, `readahead`, the lower's `statx` fields and `O_NOATIME` by
  `F_SETFL` reach the lower (issue 115).
- **User space:** the `moobfs` command-line tool, the Python library `moobfs` with a LangGraph
  store and an MCP adapter, a container recipe (roadmap C1 to C5 and C7).
- **Testing:** Debian 6.12.113 in CI, a full VM run that can use KVM, the client packages G1, G3, G4
  and G5 and their measurements.

The entries below are the detail.

- GHSA-4gr9-rvgr-44qj and GHSA-3wx4-fh9w-2v66 (journal 0227, reported privately by an
  external reviewer with the fixes, credited in the advisories; user space, no kernel change).
  The MCP adapter opens every component of a path relative to the one before with `O_NOFOLLOW`
  and works on those descriptors (`moobfs.publish` takes a `dir_fd`), so a member of a shared
  domain who swaps a directory for a symbolic link between the check and the use is refused
  instead of followed outside `--root`; `read` opens with `O_NONBLOCK`, so a FIFO no longer holds
  the server; the server refuses a saved uid or gid that differs, a saved uid of 0 and any
  effective capability. `MoobStore.batch()` checks every operation's namespace labels with
  LangGraph's rule before any runs, so `.` and `..` cannot leave the store root.

- OpenSSF Scorecard (journal 0225): `certifi` in `vm/kasan-requirements.txt` moves from
  2026.10.18 to 2026.10.19 (PYSEC-2026-4320); Dependabot also watches the hash-pinned Python
  requirements of `vm/` and `python/`; CodeQL runs on every pull request and push to `main`, not
  only those touching user-space C, so that every commit has a SAST run. A repository ruleset repeats
  the protection of `main` (readable by Scorecard without an admin token), and
  `.github/workflows/release.yml` signs future tags' source archives with Sigstore and attaches
  SLSA provenance.

- GHSA-82w5-ph62-47wf (journal 0222, finding F17 of ADR-0011, found by the maintainer's team):
  `QUERY2` answered a file whose minimal access ACL, written outside the VFS, refuses the caller,
  because the kernel judged an ACL extended by its entry count. It now asks
  `posix_acl_equiv_mode()` and compares the bits with the mode; `moobfs-index`, `moobfs-check` and
  the Python scan follow. New suite step `minacl`; it fails on the module before the fix.

- Issue 119, M4 and M8 (journal 0221). **Behaviour change:** a casefolded lower directory, which
  `readdir` lists, is refused by lookup with `EREMOTE` instead of `EOPNOTSUPP`, and every name in
  a directory casefolded on the lower after the layer entered it with `ESTALE`: overlayfs's
  errnos for the same cases. A btrfs subvolume below the root stays `EXDEV`, now checked by the
  suite. The log says a casefolded directory was refused once per module load instead of on
  every lookup, and the two index warnings a user can cause at will (a failed update, a failed
  build) are printed once; the errnos and tracepoints report each occurrence. `getattr` honours
  `AT_GETATTR_NOSEC` as ecryptfs and overlayfs do (no change on Linux 6.12, where every VFS call
  carries it); `flush` runs with the mounter's credentials, as `ovl_flush()`; a build-time
  assertion names the `backing_file_open()` signature the module needs. `fileattr_set` already
  had the lower `i_rwsem` (taken by `vfs_fileattr_set()`), and `scan_delay_us` stays in the
  shipped module so the suite tests the installed binary; both recorded, not changed.
  `docs/when-not-to-use.md` states that nothing runs from the layer and device nodes in it
  cannot be opened (`SB_I_NOEXEC`, `SB_I_NODEV`).

- Issue #119 M6, M7 and the definition of an extended ACL (journal 0222, ADR-0026). The one byte
  of implicit tail padding of `struct moob_query_term` is now `pad[3]` and must be zero
  (`EINVAL`); sizes, offsets and command numbers do not change, a caller that zeroes the request
  is unaffected, one that left garbage there is refused. The ioctl magic stays `'M'`. The three
  privilege tests of the index are one, `CAP_SYS_ADMIN` in the initial namespace without an audit
  record on denial (who may query is unchanged). An access ACL is extended when it may decide
  otherwise than the mode bits (`posix_acl_equiv_mode()` and the bits): the kernel counted
  entries, so a minimal ACL refusing others on a `0644` file, written outside the VFS, let
  `QUERY2` answer it to users who could not read it; `moobfs-index` and `moobfs-check` took any
  stored ACL for an extended one and now follow the kernel, as does the Python scan.
  `moobfs-check` says "has an extended access ACL". New suite step `minacl` (debugfs is staged
  in both harnesses); `buildlimit` checks root's exemption from the admission.

- Passthrough gaps of issue #115 (journal 0224, V1, V3, V5 and V7 of journal 0155):
  `posix_fadvise` and `readahead(2)` on a layer file now act on the lower file's page cache;
  `statx` reports the lower's `STATX_DIOALIGN`, `STATX_WRITE_ATOMIC`, `STATX_SUBVOL` and
  encrypted, verity and DAX attributes; a file removed behind the layer frees its space once the
  layer drops its name, instead of at memory reclaim; `O_NOATIME` set with `F_SETFL` after open
  reaches the lower file. New `tests/passthrough.c` (`PASSTHROUGH_PASS`) in the ext4, btrfs and
  XFS steps. `cachestat(2)` still reads the layer's empty mapping (no hook).

- Issue #117 (journal 0223, finding M2 of journal 0155): instantiating or evicting a layer inode
  took the mount-wide index lock for writing even when the inode had no index record, so memory
  reclaim could wait behind a domain build. Both paths now test for a record without the lock
  and return when there is none; inodes with a record keep the old path. New suite step
  `ixlock` (`IXLOCK_PASS`) with the test-only module parameter `scan_hold_us`: during builds that
  hold the lock, 8 inodes without a record are instantiated and evicted in 0 ms, against about
  6.7 s each on the old code.

- Prior-art search repeated (journal 0220): `docs/research-originality.md` §10 adds KiwiFS,
  OpenViking, LSFS, macOS `searchfs()` and others, and records the YoloFS paper as read; nothing
  found combines what MoobFS does. New FAQ question 21, "Why a kernel module and not a
  service?". `QUERY2` under Landlock measured: it returns files the process cannot open, as
  `getxattr` already reveals their attributes there; documented in FAQ question 6 and the
  security roadmap. The CLI's failure under Landlock is issue 167.

- Security batch 2 checks (journal 0219): full `make vm-test` and KASAN/UBSAN/lockdep suite
  passed on the branch of journals 0215, 0216 and 0218. Two suite defects found on the way are
  fixed: `pm-mv` and `buildmoved` no longer need `mountpoint`, and `tr_on()` turns `tracing_on`
  on. `MOOB_VM_KVM=1 make vm-test` runs the guest under KVM; the hung-guest guard is 3600 s.

- GHSA-6xf4-r246-92r6 (journal 0218, finding F16 of ADR-0011, reported privately by an external
  reviewer who also wrote the fix, credited in the [advisory](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-6xf4-r246-92r6)): a file given set-user-ID or
  set-group-ID on the lower, behind the layer, kept the bit after an ordinary user wrote to it
  through the layer (a write, `fallocate`, a clone or `copy_file_range`), where the same write on
  the lower clears it. The write credentials carried the mounter's `CAP_FSETID`, and the layer's
  own check judged a mode its inode may hold from before the change, then skipped it once
  `S_NOSEC` was set. The credentials now carry `CAP_FSETID` only when the writer has it in the
  initial user namespace, so the lower decides as for the writer directly. `tests/layer.c` covers
  the four operations with and without an earlier write; the check fails on the module before the
  fix.

- GHSA-756j-cgwq-gvwm (journal 0216, reported privately by an external reviewer, credited in the
  [advisory](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-756j-cgwq-gvwm)): a domain
  directory removed on the lower, behind the layer, and a new directory given its inode number
  (ext4, XFS) were answered from the removed directory's index, and a new file given a removed
  file's number took over its record and values. Domain and file records now also keep the lower
  inode's `i_generation`; a domain record whose generation differs is built again, a file record
  is dropped. New suite step `domainreuse`; each of its three cases fails without its fix.

- GHSA-95h9-j7c2-gcw6, search-only directories (journal 0215, ADR-0025, finding F15 of ADR-0011,
  reported privately by an external reviewer, credited in the [advisory](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-95h9-j7c2-gcw6)):
  an intermediate
  directory must grant read as well as search for the files under it to be answered. Before,
  `QUERY2` named files under a `0711` directory of a domain to users who could not list it, and
  confirmed their values. The homogeneity rule, the per-result check (`MAY_READ` on every
  directory between the queried directory and the result), `moobfs-index`, `moobfs-check` and
  the Python scan change together; files below such a directory become heterogeneous. No format
  or UAPI change. `tests/permmatrix.c` now lists each directory in its oracle and runs in
  fallback mode too; its new cases fail on the module before the fix.

- Branch practice (journal 0217): branches are rebased on `main` before they are pushed and
  `main` is not merged into them; pull requests still enter with a merge commit. A forced push
  with `--force-with-lease` is allowed only on our own open, unmerged pull request branch.

- Outside review of the scripts, tools and Python library (journal 0214): pull requests 161 to
  163 reviewed and merged, with small follow-ups at merge (a locale-independent `steps` filter, a
  bound at the copy of a term payload). The public surfaces then said there was no outside human
  review of the kernel code yet and named the contributor's review; since security batch 2 they
  say there is no independent human review of the whole kernel code and name the external
  reviewer's three reports.

- Tool output (journal 0213): `moobfs-check` escapes every string of its JSON document, not only
  paths; an invalid attribute name or a directory name inside a `left_out` reason could forge
  problem entries or break the document. `moobfs-index --uid` refuses a non-numeric uid and, as
  root, drops supplementary groups (so does the test client `tests/query.c`). `moobfs query` and
  the SQLite table refuse a result count above the request's limit and treat a path without its
  terminator as unknown.

- Python library input checks (journal 0212): a `Term` validates any `Value`, including one
  built by hand, before its payload is copied into the request (a wrong-sized payload wrote past
  the term's 1024-byte field); integers and times outside 64 bits raise `ValueError` instead of
  `struct.error`; `publish()` and `layer_mounted()` no longer start `ldconfig` or a compiler to
  find the C library; the scan judges the directory itself, not a symbolic link to it.

- Harness hygiene (journal 0211): the manual KCSAN and arm64 KASAN runs refuse a `steps` input
  that is not a list of suite step names, since it is quoted inside the guest's command line;
  `make uninstall` removes each installed path as one word, so a `PREFIX` or `DESTDIR` with a
  space no longer removes other files; the syzkaller image is mounted with `nosymfollow` while
  root writes into it.

- Security batch 1 (journal 0210). Issue #113 fixed: a domain record and a fallback mark are
  dropped when their directory is removed (reference-counted records freed with RCU, removal
  with tried locks), and `QUERY2` or a chmod through a removed directory's descriptor records
  nothing (`ENOENT` for the query). New suite step `domainrecs`; its regression test fails
  without the fix (200 records after 200 domains on btrfs). Issue #118 closed: over a lower
  slowed by `dm-delay` the build completes up to 200 ms per I/O and stops at the deadline with
  `ETIMEDOUT` and no partial answer at 400 ms (`bench/client/issue118_slow_lower.py`).

- Faster check cycle (journal 0209): a kernel correction runs `checkpatch`, the suite steps it
  touches and its negative round, plus KASAN on those steps when it touches locking or lifetime;
  the full `make vm-test` and full KASAN run once per batch (`AGENTS.md`). The KASAN job now runs
  only for kernel-side paths and caches the built kernel.

- MCP adapter (roadmap C7, ADR-0024, journal 0208): `python -m moobfs.mcp --root <dir>` serves
  `info`, `query`, `read`, `write` and `delete` over stdio, as the agent's own uid; it refuses
  root and setuid, has no network transport, and refuses absolute paths, `..` and symbolic
  links. On the dedicated host, through stdio servers started as two users, its answers equal
  the library's for 143 random requests per domain, each user is refused on the other's domain,
  a shared domain works both ways, and a start as root is refused.

- Python client library, phase 2 (roadmap C5 done, journal 0207): `moobfs.langgraph.MoobStore`,
  a LangGraph store on the library with the files of the G1 adapter (either reads the other's).
  `bench/client/g1_mounted.py --store package` runs G1's mounted gate on it; it passed three
  times on the dedicated host. By a protocol amendment accepted before the run, the no-module
  case expects `salary.json` absent for uid 1002 as well, as `QUERY2` does. `Domain.stats` counts
  `QUERY2` calls and walks.

- Security operations (roadmap S22, journal 0205), from the OSTIF best-practices guide:
  a safe-harbor section in `SECURITY.md`; `security.txt` under the project site, checked by
  `scripts/check-site.py` (fails once it expires) and published with hidden files on; and
  `docs/security-operations.md` with access read from the GitHub API, an incident procedure,
  advisory sources, third-party components and the SBOM export. Dependabot
  security-update pull requests enabled for this repository. Nothing changed at
  organization level.

- Debian 6.12.113 supported (issue 142, journal 0206): fstests `quick` with the exclusion list
  passed on ext4, btrfs and XFS (631 tests each, 0 failures, no kernel diagnostic) with that
  kernel booted in the guest by the new `MOOB_KVER` of `vm/fstests-local.sh`.
  `scripts/supported-kernels` lists it, so `make install` accepts a fresh Debian 13 install
  from the 2026-10-21 cloud image as it is; `make install-test` now installs on the image's own
  kernel and checks the refusal with an unlisted release.

- Python client library, phase 1 (roadmap C5, ADR-0023, journal 0204): package `moobfs` in
  `python/`, LGPL-2.1-or-later, standard library only, installable with `pip`, not on PyPI.
  Typed attributes with the layer's validation, publishing by the contract's write sequence
  (an existing name refused unless `replace=True`), and `Domain.query`/`batch` through `QUERY2`
  or, without the module, a walk that applies the kernel's matching and homogeneity rules. In
  the suite's new `pylib` step (KASAN job) the two backends gave equal answers for 400 random
  requests and 60 batches on the dedicated host; `make pylib-test` runs in CI. The LangGraph
  store and G1's gate move onto it in phase 2.

- CI: every `github/codeql-action` step moves to v4.39.1 together (replaces
  Dependabot PRs 131 to 133, which bumped one step each and so failed CodeQL's
  same-version check). Dependabot now groups those actions in one PR.

- G5 hybrid-retrieval package (journal 0201): `bench/client/g5_retrieval.py`
  and `g5_mounted.py` filter with `QUERY2`, then rank with exact
  `all-MiniLM-L6-v2`, SQLite FTS5 BM25 and reciprocal rank fusion, against
  the same engines over plain files with a metadata table and an oracle that
  reads no index. The mounted gate passed on the dedicated host: identical
  top 10 on both paths and the oracle, 0 results outside the eligible set, 0
  revoked turns returned, fusion `recall_all@10` 0.845 against lexical's
  0.809, Q1 p95 at most 0.135 s and Q3 p95 at most 1.525 s in 3 runs. A
  25,000-file domain needs `index_build_work=65536`. No change to the layer,
  the UAPI or the G1 adapter.

- G5 protocol amendment (journal 0200, protocol section 13), accepted as
  written: LongMemEval labels (110 instances, one file per turn), exact
  `all-MiniLM-L6-v2`, SQLite FTS5 BM25 and reciprocal rank fusion, the
  MoobFS path against the same engines over plain files with a metadata
  table, and bounds for identical answers, authorization, a relative
  relevance floor and latency.

- Debian 6.12.113 test infrastructure (issue 142, journal 0203): `make vm-test`
  accepts `MOOB_DEBIAN_KERNEL=6.12.113`, with image and headers pinned to
  `6.12.113-1`. A separate CI job runs the same suite while the existing
  `Native Linux VM` check keeps 6.12.111 as its default. The suite passed on
  6.12.113 in PR 148's CI; the fstests runs are pending, so 6.12.113 is not yet
  supported or accepted by `make install`.

- Tool JSON schema (issue #7, journal 0202): `moobfs-index --json` emits one
  document with `dir`, `count` and ordered `{ino, path}` results; its default
  tab-separated output is unchanged. `docs/tools.md` records the fields and
  experimental stability of this document and the existing `moobfs-check` JSON.
  A Linux host test validates both documents and their required types.

- Container recipe (roadmap C3, journal 0199): `docs/container-integration.md`
  gives each Docker or Podman container a bind mount of its agent's domain
  directory under the owner's uid; `QUERY2` answers through it, `GET_INFO`
  does not. A read-only bind of the whole root, a remapped user namespace,
  Podman's `:idmap` (the kernel refuses the idmapping; Podman falls back to a
  plain bind with no translation) and rootless Podman with `--userns=keep-id`
  were tested with `make container-test`, a new target that reuses the
  install-test VM; `MOOB_HOST_QEMU=1` runs either test under KVM on a Linux
  host. The not-implemented lists no longer name a CLI (C4 shipped one).

- `moobfs` command-line tool (roadmap C4, journal 0198): `moobfs info`,
  `moobfs query` (QUERY2 with the cursor followed, or the mount-wide QUERY
  without domains; text or JSON; paths sorted like `moobfs-index` without
  `--order`) and `moobfs check`, with an explicit message and a sysexits(3)
  status for each refusal. Installed by `make install`; tested in the VM
  suite as two users against the oracle (`CLI_PASS`, `CLI_E2BIG_PASS`) and
  in `make install-test` (`CLI_QUERY`). User space only; no new ioctl.

- First contact and installation (roadmap C1 and C2, journal 0197): the
  READMEs open with a short warning, "Is it for you?" and "Ways to try it";
  the status detail moved to `docs/status.md` (and its Portuguese mirror).
  New `docs/operations.md`, `sudo make install` / `make uninstall` (refuse
  kernels outside `scripts/supported-kernels`, never overwrite without
  `FORCE=1`) and `make install-test`, which followed the guide in a
  disposable Debian 13 VM and ended in `MOOBFS_INSTALL_PASS`. Finding: a
  fresh Debian 13 runs 6.12.113, outside the kernel list (issue 142). The site
  guide gains "Install on a dedicated test host"; "never load the modules on
  your host" became "on a machine used for anything else". Before merge,
  `install.sh` was corrected: it replaced a dangling link, wrote through a
  pre-existing fixed temporary name and could replace an entry created after
  its check. It now refuses any existing entry without `FORCE=1`, copies to a
  `mktemp` name and links into place; new `make install-unit` test in CI.
  No module change.

- Roadmap: a user-space "Consumable path" (items C1–C7: first contact,
  install and mount, container recipe, `moobfs` CLI, client library, DKMS
  and packages prepared in VMs, optional agent adapter) and ADR-0022, which
  keeps the kernel, UAPI and format freeze and lets these items proceed one
  by one. Packages are not published before the stage 2 gates (journal
  0196). Documentation only.

- G4 protocol amendment proposed (journal 0194, protocol section 12): a
  per-uid derived index (one vector per memory, SHA-256 content version,
  deterministic stand-in model) in a `0700` cache outside the data
  directory, kept by a state-based inotify watcher with full passes at
  start and on queue overflow. Eleven scenarios and proposed bounds:
  inventory equal to a fresh scan, nothing obsolete served, revocation and
  cache protection, live freshness p99 at most 1 s, recovery within 60 s.
  Accepted by the maintainer the same day.

- G4 derived-index package (journal 0195): `bench/client/g4_derived.py`
  (watcher, reconciler, exact derived search) and `bench/client/g4_mounted.py`.
  On the dedicated Debian host, ext4, three runs passed every bound of
  protocol section 12.6: inventories equal to a fresh scan after each of
  E1–E11, nothing obsolete served, revocation and cache protection held,
  live freshness p99 0.098–0.444 s (max 0.454 s), recovery after restart,
  queue overflow, model change and lower-tree writes in 0.77–1.08 s. No
  change to the layer, the UAPI or the G1 adapter. G5 not started.

- Merged per-mount `index_build_work` policy (PR 138, ADR-0020,
  journals 0187 and 0193):
  retain the 32,768-unit default; let a mounter choose 1,024–65,536
  cumulative work units. A dedicated VM opt-in test admitted a valid
  17,000-file attributed domain at the upper bound while the default
  refused it. The complete native VM and KASAN/UBSAN/lockdep suites
  passed locally; all twelve PR checks passed, including Native Linux VM
  and KASAN/lockdep. The deadline and admission limits are unchanged;
  issue 118 stays open for broader evidence.

- Budget release (journal 0192, ADR-0021): a build that does not fit
  `index_budget` may release only a domain last built by the same filesystem
  uid. On the dedicated Debian host, ext4 and `index_budget=1M`, uid 1002's
  search of a second 2 000-file domain returned `ENOMEM` and left uid 1001's
  domain built (`domain_builds` stayed 1, `domain_releases` stayed 0).
  Uid 1001's following search did not rebuild. Two domains of the same uid
  still released one another. The same script exited 2 on the previous
  module, which did release across uids. A first filter keyed on the real
  uid did too, because the harness keeps real uid 0. The opt-in native-KVM
  step `buildcostevict` then passed on the dedicated host
  (`BUILD_COST_CROSS_USER_HELD`, budget 1762216) and failed on the
  pre-filter module. The steps `release`, `overbudget` and `buildcostevict`
  then passed under KASAN, UBSAN and lockdep (`MOOBFS_KASAN_ONLY_PASS`).
  The complete `vm/kasan-local.sh` run of this change then exited 0
  (`MOOBFS_KASAN_PASS`, `MOOBFS_LAYER_PASS`, `MOOBFS_ACCEPTANCE_PASS`,
  `FAULT_INJECTION_PASS`), with `RELEASE_PASS` and `OVERBUDGET_PASS` on
  ext4, btrfs and XFS. The complete native-KVM suite was not run. No reserved per-user fraction and
  no latency ceiling. G2 stays open. The shrinker can still drop any idle
  domain.

- Baseline (journal 0191): on the module recorded that day, ext4 and `index_budget=1M`,
  a second domain of 2 000 files released the first. The same release happened
  between uid 1001 and uid 1002 and between two domains of one uid. Each search
  still returned its files, and only one domain stayed built. This does not
  implement fair shares and does not pass G2. No latency ceiling was set.

- Restore drill (journal 0190): `bench/client/g3_restore.py` copies a lower
  tree with `rsync -aHAX --numeric-ids` and refuses a destination that already
  has entries. On the dedicated Debian host the G1 ext4 corpus restored with
  matching bytes, typed attributes and numeric identity. `moobfs-check` exited
  0, `QUERY2` answers matched, an illegal type byte made `moobfs-check` exit 2,
  and `user.moob.format` set to 2 refused the mount. A second run did not write.
  No new archive format and no kernel change. btrfs, XFS and a non-identity
  UID map were not part of this run.

- Adapter (journal 0189): the LangGraph store package publishes a file the
  homogeneity rule can index. A publisher who is not the domain owner cannot
  chown the file to that owner, so the mode gains other-read (`0664` on the
  root-owned `2770` domain). The first mounted run returned zero `team` hits
  with `0660` and was not a pass. The second run, on the dedicated Debian host
  (kernel 6.12.111, ext4), printed `G1_MOUNTED_PASS`: twelve shapes against
  `InMemoryStore`, two `QUERY2` pages on 5 000 files, client pages, confined
  search, `salary.json` omitted for both uids and root, plain-ext4 fallback,
  and `ENOMEM` from a separate `index_budget=1M` mount of 5 000 files. After
  the searches, `GET_INFO` reported `index_used=2883508` and `index_inodes=7000`
  inside the default 128 MiB budget. No latency claim, no VM and no KASAN in
  this run. No kernel or UAPI change. G3 is not started.

- Documentation (journal 0188): write the G6 evaluation protocol and the G1
  scope before any client package. The client is the existing LangGraph store
  adapter, with a fixed 7 000-file corpus, two OS identities, pass/fail counts
  for answer equality and integration burden, and registered bounds for the
  later G3 restore drill. No adapter, kernel, VM, benchmark or restore run was
  part of this batch. Latency, memory, freshness and relevance ceilings stay
  unset, so G2, G4, G5 and the G6 final evaluation cannot pass yet.

- Investigation (journal 0186, PR 136 merged; issue 118 open): a real
  ai-memory MCP workload wrote 2,000 requested pages in ten projects
  through the guarded layer inside a dedicated VM, with zero refused
  writes. The client created one
  additional profile page; the mirror covered all 2,001 pages and 66
  SQLite-versus-`QUERY2` comparisons passed. This bounded client shape
  does not decide the larger-domain limit; issue 118 stays open.

- Investigation (journal 0185, issue 118): dedicated native-KVM probes
  measured larger domain builds and synthetic delayed lower-device reads.
  Ten matched, alternating module pairs on cloned 17,000-file images with
  six attributes per file and a 20 ms read delay showed `E2BIG` under the
  current guard versus a full answer before the guard. The denial saved a
  paired median 17.945 ms wall and 8 KiB task reads, while using a paired
  median 13.262 ms more process CPU. The issue remains open for the
  compatibility/policy decision; no production limit changed.

- Documentation (journal 0184): reconcile the experimental issue-118 guard
  merged by PR 135 after eleven green checks, including Native Linux VM and
  KASAN/lockdep. Issue 118 remains open for the 17,000-file compatibility
  denial and residual availability limits; no additional module change.

- Documentation (journal 0183): PR 134 integrated the completed client-roadmap
  research after nine green checks, including VM and KASAN/lockdep. Its
  G-items remain proposals without implementation.

- Investigation (journal 0182, issue 118): a bounded native-KVM probe of
  unprivileged `QUERY2` on a 1,000-file ext4 domain observed a first build
  and seven post-rename rebuilds, with no build on paired warm queries.
  The first build took 14.181 ms and post-rename queries 5.818–8.868 ms
  wall time on that host; an opt-in 7,500-file probe observed 156.833 ms
  for the first build and 50.992–70.107 ms after renames. Process and
  device read counters stayed at zero until a remount-based cold-cache
  control observed 160 KiB and 1.90 MiB read on first builds of 1,000 and
  7,500 files. A two-uid probe demonstrated shared-budget eviction and
  rebuilding across private domains. The maintainer selected a resource-limit
  design; ADR-0019 adds an experimental 32,768-work-unit and ten-second
  per-build guard, plus 16 attempts per unprivileged UID and 64 per mount in
  60-second windows. Over-limit queries now return `E2BIG`, `ETIMEDOUT` or
  `EDQUOT` rather than a partial successful answer. Targeted native-KVM
  tests passed, including a negative control against the pre-limit module;
  the complete native-KVM suite and the opt-in deadline regression passed.
  The first full KASAN run exposed that the existing unprivileged fault sweep
  exceeds the new admission window; its independent fresh-domain trials now
  remount in groups of eight. The corrected complete KASAN/UBSAN/lockdep run
  passed. An opt-in fixture denied oversized builds on ext4, btrfs and XFS,
  and a synchronized directory move verified that the rescan shares the
  original work allowance. A 30-pair, order-alternated native-KVM comparison
  on a 7,500-file ext4 domain detected a +0.9% cold-query wall-median cost
  (95% bootstrap interval +0.3% to +1.8%) and unchanged median measured
  read bytes. PR 135 has since merged; issue closure remains pending. These
  are not strict CPU-time or physical-I/O-byte caps, and the
  shared index budget still has no fair per-user shares.
  A later 30-pair, fixed-frequency comparison of a cold 17,000-file query
  against the pre-limit module measured a paired median saving of 3.490 ms
  wall time, 3.370 ms process CPU and 20,480 task-attributed read bytes when
  the guarded module returned `E2BIG`; the pre-limit module completed the
  answer. This near-threshold saving is small and the legitimate denial
  remains a policy tradeoff. An opt-in VM control also completed a cold
  `QUERY2` on a 6,000-file domain with six typed attributes per file, matching
  the per-project scale of the previously measured 60,000-page client layout.
  This is a one-domain synthetic control, not a fresh end-to-end client run.
  The existing opt-in limit regression passed again after the shared fixture
  helper gained the six-attribute plant mode.
  A later bulk stage-2 client run in a KVM guest on the Mac mini completed
  60,000 pages across ten domains with the guarded module; all 60
  SQLite-versus-QUERY2 answer checks agreed. It skipped MCP writes, live
  mirroring and latency measurement. The 17,000-file denial still needs a
  compatibility decision.
  The numerical limits are still provisional.

- Documentation (journal 0183): integrate completed roadmap research from
  journals 0164–0166 after PR 130, preserving current-state records and leaving
  the proposed client packages unimplemented.

- Documentation (journal 0181): reconcile the merged PR 129, its eleven
  successful checks and closed issue 116 across current-state documentation;
  preserve the earlier publication checkpoints and the unmeasured performance
  overhead.

- Integration (journal 0179): PR 127 passed all eleven GitHub checks and
  merged the unprivileged allocation-fault test/fix and concurrent budget
  release correction. Issue 114's final T9 item was checked and the issue
  closed. Issue 116 was handled separately in journal 0180 and PR 129.

- Fix (journal 0180, issue 116): charge user-triggered index, scan and query
  allocations, including the retained `QUERY2` result buffer, to the current
  memory cgroup. Add a bounded guest regression with separate buffer and index
  assertions. The integrated full native-KVM and KASAN/UBSAN/lockdep suites
  passed locally; [PR 129](https://github.com/studiomoob/llmoobfs/pull/129)
  replaced PR 128 after its documentation commits failed the DCO sign-off
  gate. The replacement passed all eleven reported checks and merged as
  `40645e2` on 2026-10-23, closing issue 116. Controlled before/after
  performance comparison remains pending. The per-mount budget and S9 fair
  sharing remain distinct.

- Fix (journal 0179): when the least-recently-used domain is being built,
  try another eligible built domain before refusing an index-budget build.
  The native KVM concurrency test on the dedicated host failed before this
  change and passed on ext4, btrfs and XFS after it. The full reference Docker
  VM suite, full native KVM run and full local KASAN/UBSAN/lockdep run passed.
  The correction was subsequently integrated by PR 127.

- Fix/tests (journal 0178, issue 114 T9): propagate `ENOMEM` when a per-result
  permission lookup cannot decide under an injected allocation failure,
  instead of returning a successful answer that silently omits a readable
  file. Exercise unprivileged plain, ordered and batched `QUERY2` over built
  and fresh domains in the KASAN fault step. The full local KASAN and
  `make vm-test` suites passed; the correction was integrated by PR 127. An additional
  dedicated-host KVM run reproduced a separate issue 111 concurrent-budget
  failure, recorded in journal 0178 for follow-up.

- Documentation (journal 0177): reconcile the merged PR 126 and PR 75,
  closed issues 110/111 and successful pull-request checks in current-state
  roadmaps and both READMEs; preserve the dated pre-merge records.

- Documentation (journal 0176): record the locally validated issue 110/111
  correction batch in PR 126, its publication gate and the paused follow-up order in
  the roadmap and security roadmap; reconcile issue 112 as completed and keep
  issue 114's remaining T9 gap visible.

- Fix (journal 0175, issue 111, R2-7 of journal 0155): concurrent domain
  builds can no longer erase the budget-refusal signal before the failing build
  tries to release an older domain. The new `overbudget` suite step checks this
  on ext4, btrfs and XFS. Raise the emulated guest's hung-run guard to 2400 s
  after the expanded full suite reached the previous 1200 s guard.

- Fix (journal 0174, issue 110, R2-5 of journal 0155): a domain directory
  renamed between the moment a build took its name and the moment the build
  recorded the rename generation no longer leaves the domain fresh under the
  old name, which made the v1 QUERY omit its uncached files until another
  rebuild. The build records the generation sampled before the name, and
  QUERY2 reads the name from the lower dentry. New suite step `rootpath`.
- Contract/tests (journal 0173, issue 112): specify that all QUERY2_BATCH output
  must be discarded on error; there is no partial-success or rollback protocol.
  Add dedicated-VM controls for validation-before-execution, a later result-copy
  fault, a final header-copy fault and successful reuse, without module/UAPI changes.

- Tests (journal 0172, issue 114 T5/T6/T8/T10 and part of T9): make the QUERY2
  execute check decisive after a successful directory open; assert filtered
  counts and truncation; compare attributed directories with lower permissions;
  add fixed encoding expectations independent of the shared validator, and
  unprivileged checks before index release and after rebuilding. Unprivileged
  allocation-fault coverage remains deferred.

- Documentation (journal 0171, issue 114 T11): clarify QEMU verdict markers,
  explicit coverage skips, the 1200-second guard and compiled-only test programs.

- Harness (journal 0171, issue 114 T7): preserve failing producer statuses in
  logged race, buildrace and oracle checks; print race2 statistics only after
  validating the forked child. Add controlled failure and success regressions.

- Validation (journal 0170): reconcile PR 109 with current documentation and add
  VM regressions for failed rename-path allocation and removal during an index scan.
  Record its completed merge and successful published-head CI in a dated note.

- Documentation (journal 0169): add the confirmed TeleAI Awesome Agent Memory listing
  to both READMEs' external records, preserving all five existing badges.

- Documentation (journal 0168): add the Zenodo version DOI badge and full archived-snapshot
  citation to both READMEs, distinguishing commit `02381fba` from the earlier source tag.

- Documentation (journal 0167): add verified external project records to both READMEs,
  with the scope and current limits of each record; preserve the four existing badges.

- Research (journal 0166): assess established query, cache and retrieval
  algorithms against source and historical measurements; document hypotheses
  and validation plans. No algorithm adopted or implemented.

- Planning (journal 0165): add G1–G6 client integration and retrieval packages to
  ROADMAP with priorities, dependencies, effort estimates and validation gates.
  All remain planned; implementation is explicitly deferred.

- Assessment (journal 0164): evaluate client integration, derived search-index
  lifecycle, portable recovery and end-to-end validation. Recommendations only;
  native stacked architecture and the accepted roadmap sequence are unchanged.

- Coverage (journal 0154): `moobl_xattr_get` at 0 of 4 PCs in the fifth syzkaller run is explained
  by its corpus, which kept almost no attribute read inside a mounted layer. Replayed with
  per-call coverage, every such read reaches 3 of the 4 PCs. Three new seeds
  (`vm/syzkaller/seeds/xattr-get-*`) end in that read.
- Integration (journal 0153): the correction batch of review 0144 (R1, R2) and the fix of
  review 0151 (journal 0152) in one tree; every public surface states the three findings. The
  complete `make vm-test` passes. Its QEMU guard is now 1200 s; one complete run had reached
  the old 600 s under TCG on an arm64 host.
- Fix (0149): synchronize mutable file status flags with the backing open
  before delegated I/O. The clear-append regression fails without the fix and
  passes with it; clear- and set-append assertions pass in the integrated VM
  suite on ext4, btrfs and XFS.
- Fix (0150): propagate operational lower `getxattr` read errors while building
  or updating the index. Injected `EIO`/`ENOMEM` tests and the full VM suite
  pass on the correction branch; the negative branch confirms the old silent
  omission. The integrated full VM suite and local KASAN/UBSAN/lockdep run pass
  at `49098aa`. That local checkpoint preceded merge; the review batch later
  merged after its required checks passed. `v0.4.1-experimental` still
  contains both defects.
- Documentation: correct stale `MOOB_ONLY` instructions in `docs/testing.md`
  and `docs/development.md` with dated notes (journal 0149).

- Process (journal 0148): add the agreed batch cadence, issue ownership,
  client-neutral scope and reference practice to `AGENTS.md`. Keep the full
  continuity and outreach rules in the local MoobFS rules file.

- Review (0144): two correctness findings in the reviewed source. Clearing
  `O_APPEND` with `F_SETFL` still appended through the layer (reproduced in an
  ext4 VM); operational `getxattr` errors could silently omit an index entry
  (confirmed in source). Corrections are recorded in 0149 and 0150; the latter
  uses injected errors, not a physical lower-filesystem I/O failure.
- Coverage (0145): the fifth run's 88.7% aggregate meets the numeric S3 threshold,
  but `moobl_xattr_get` at 0/4 leaves its per-function criterion unresolved.
- Documentation (0146): reconcile current public surfaces with implementation and
  recorded evidence, distinguish historical pilots from repeated measurements,
  and document the review's open limitations in English and Portuguese.
- Measurement analysis (0147): the existing 1–3% p50 residual survives first-cycle
  removal; much of Q1's p99 difference is associated with the first cycle.
  Reproducible analysis of existing data, not a new benchmark or a causal attribution.

- Independent review of 3627172, round 2 (journal 0155): twelve findings, two of them
  reproduced in the VM with `tests/review-3627172-vm.sh`: a directory 65 or more components
  below the mount root is placed nowhere by the write paths, so its chmod sets no fallback and
  a value change below it is not indexed (R2-1); a file renamed inside its directory while the
  scan reads it keeps the scan's listing name (R2-2). Ten more findings from reading the code
  (partial records carried across domains, a failed upper-inode creation, and lesser ones) and
  eleven test gaps, two of them high (no test exercises an ACL on the domain directory, nor a
  write under a private intermediate directory).
- syzkaller (journal 0143): a fifth six-hour run, no report; the ioctl and attribute handlers at
  88.7 % of their PCs, above the 85 % threshold of security roadmap S3. The fix of journal 0139
  confirmed with 40 repetitions: within 1 to 3 % of module 0102 on filtered queries.
- syzkaller descriptions for the weak handlers (journal 0138; first run in journal 0143): the `QUERY2` cursor
  as resources with a continuing call `ioctl$MOOB_IOC_QUERY2_NEXT`, typed query terms and
  attribute values from short lists, and six new seeds (cursor pages, long keys, value types,
  the equality plan, per-result checks, attribute flags).
- **Review finding (journal 0151, exact target `d110d4e`):** a chmod during a domain's first
  index build can leave a stale homogeneous entry, allowing later `QUERY2` results for a file
  whose read permission has been revoked. Reproduced in the disposable VM; no fix is included.
- **Fixed (journal 0152):** the finding above. The file's own homogeneity is now checked inside
  the index load, after the loader is registered and again at every repeated reading. New suite
  step in `buildrace` (`tests/chmodrace.c`) on ext4, btrfs and XFS; the negative round fails
  without the fix.

## v0.4.1-experimental — 2026-10-20

Fifth source pre-release, the one to use instead of `v0.4.0-experimental`, whose queries are
about twice as slow as they should be (journal 0139). Same findings status as v0.4.0: F1 to F12
fixed except the fair-shares part of F2. No binaries, no packaging, no support; no outside human
review. Journal 0142.

- **Fixed:** the query slowdown of v0.4.0, found by the measurement method of journal 0134 and
  bisected to one change (a buffer for the requested limit allocated on every query); a
  casefolded lower directory is now refused (issue #95).
- **Testing:** interoperability with getfattr, fselect, cshatag, Recoll and KFileMetaData;
  every refusal of a typed attribute write and the 64-attribute limit; arm64 under emulation
  (ext4, btrfs, XFS and fault injection under KASAN); a fourth six-hour syzkaller run with no
  report and richer descriptions for the weakly covered handlers.
  *Correction, 2026-10-20:* the richer descriptions were not in this tag; they were merged after
  it, with their first run (journal 0143).
- **Measured:** the on-demand index costs 7 to 12 % on filtered queries against the index built
  at mount (40 repetitions, CPU frequency held, bootstrap intervals).

The entries below are the detail.

- Tests (journal 0141): new suite marker `TYPED_LIMITS_PASS` (`tests/layer.c typed`, once per
  lower filesystem): every refusal of a typed attribute write with its errno and an unchanged
  lower, and the limit of 64 per file (the 65th gives `ENOSPC`, replacing and removing at the
  limit, what does not count). `q2invalid` and `invalid` now check each term and header rule of
  `QUERY2` and `QUERY` next to a valid request. Paths syzkaller reaches poorly (journal 0138).
- Fixed (journal 0139): since pull request 71 every `QUERY`/`QUERY2` allocated a buffer for the
  requested limit (about 1.1 MB at the maximum), which made filtered queries 1.3 to 2.5 times
  slower; the buffer is now kept with the open file and reused. Measured with the method of
  journal 0134 (40 repetitions, frequency held, bootstrap interval): the on-demand index costs
  7 to 12 % against the index built at mount, which the 2026-10-14 report could not show.
- CI, arm64 (exploratory, journal 0137): the guest boots under emulation and the suite step ext4
  passed under KASAN twice, btrfs and XFS once, and the fault-injection step once. The boot failure of journal 0124 came from virtme-ng's x86-64-only
  `virtme-ng-init`; the job now uses the bash init, a virtio-fs root, the disks in reverse order,
  and runs the test programs from a guest tmpfs (from virtio-fs they crashed at random).
- syzkaller (journal 0138): a fourth six-hour run with F2 and F4, no report; handler coverage
  78.6 % (threshold 85 %). The attribute calls now take a file opened in the layer and
  `getxattr` by path is fuzzed (`moobl_xattr_get` had never been reached); the per-function
  coverage is fetched 20 minutes before the end, since the page takes minutes to answer.
- Fixed (issue #95, journal 0136): a lower directory already casefolded (ext4 `-O casefold`) was
  not refused, though the layer's names are case-sensitive; it is now refused, with every name in
  it and as the lower root, as overlayfs refuses layers whose casefolding differs. New suite step
  `casefold`.
- Testing (journal 0140): an interoperability test, `vm/interop-guest.sh` with the on-demand
  workflow `interop.yml` (not a required check), runs getfattr/setfattr, fselect, cshatag,
  Recoll and KDE KFileMetaData through a layer mount and ends in `INTEROP_PASS` or
  `INTEROP_FAIL: <steps>`. Passed locally (arm64) and in CI on amd64 (run 39352397079, all 14
  steps).

## v0.4.0-experimental — 2026-10-19

Fourth source pre-release, the one to use instead of `v0.3.0-experimental`, which predates the
fixes below. Every finding of ADR-0011 (F1 to F12) is fixed in it except the fair-shares part of
F2 (security roadmap S9, not started). No binaries, no packaging, no support; no outside human
review. Journal 0135.

- **Security fixes** (private advisories, journals 0116 and 0117): F9, a query could return a
  file to members of its group when only "others" could read it; F10, a query waiting on a FUSE
  mount could stall every other user's queries; F11, changes through the layer ignored a
  read-only or frozen lower; F12, an idmapped lower mount was accepted and its mapping ignored.
- **F2 (ADR-0016):** a failed index update now rebuilds its domain on the next query instead of
  leaving answers silently incomplete until remount.
- **F4 completed:** writes carry the writer's fsuid and groups, so ext4's reserved blocks go only
  to whom ext4 would grant them directly, with the default reserve owner too.
- **Index on demand (ADR-0012):** built per domain by its first query, released under the budget
  and memory pressure. UAPI: `struct moob_info` keeps its size; three counters take reserved
  space and `MOOB_FLAG_ON_DEMAND` is new; older binaries keep working.
- Six medium and low items of the second source review (journal 0120).
- **Testing:** KASAN, UBSAN and lockdep on every module change, with KVM; KCSAN weekly and on
  demand; three six-hour syzkaller runs; negative rounds showing each fix's test fails without
  the fix (journal 0131); a measurement method with tests and intervals (journal 0134).
- Still open: fair shares of the index budget (S9); issue #95 (a lower directory already
  casefolded is not refused; not reproduced yet); arm64 is exploratory (its guest panics in
  the kernel's 9p read path before the module loads); one kernel series (6.12), x86-64, in a VM.

The entries below are the detail.

- Measurement method (journal 0134, after an outside review): a difference is reported only with
  a test and a confidence interval (`bench/compare.py`: bootstrap interval, Mann-Whitney U, ECDF),
  30 repetitions, the CPU frequency held still (`bench/cpu-freq.sh`), SQLite's missing permission
  check and its cache settings stated. The 8 to 15 % of 2026-10-14 is not claimed.
- syzkaller: a third six-hour run on `main` at bf1a34b (the layer code of `main` before F2), 720 747
  executions, no report (journal 0133).
- Fixed (journal 0132, finding F4 completed): an ordinary user writing through the layer could spend
  ext4's reserved blocks with the default reserve owner; writes now run with the writer's fsuid
  and groups.
- Fixed (journal 0130, ADR-0016): an index update that failed after the lower
  write (budget full) left queries answering without the file until remount, flagged only in
  `GET_INFO`; now only that domain is built again by its next query.
- Negative rounds (journal 0131): the tests of journal 0120's items 9, 7 and 5 and the KCSAN filter
  each fail with their fix undone (or, for the filter, with a race added to the module).
- `vm/build-tests.sh` is the one list of test programs for every VM harness and workflow; the
  arm64 workflow had drifted and missed two programs (issue #72, journal 0129).
- Shell scripts in `vm/` and `scripts/` pass shellcheck at every severity, which `make lint` and CI
  now enforce (issue #5, journal 0128).
- CI (journal 0127): KCSAN over the stress steps runs on GitHub with KVM (`kcsan.yml`, on demand and
  weekly), so it no longer needs the benchmark host.
- Issues #6, #8, #9, #12, #13, #14 and #15 closed (journal 0125): tool --help and exit status
  (docs/tools.md), manual pages, fuzz seeds, site accessibility checks, compiler matrix, pin
  checker, SPDX on every source.
- Documentation audit (journal 0126): every current-state document brought up to date; the FAQ page
  generated from `docs/faq.md`; claims that stopped being true are listed in
  `docs/retired-claims.txt` and checked in CI.
- Published (journals 0111 and 0114): the two independent source reviews of commit 5582e06 that led to
  the security fixes F9 to F12 and to journal 0120, with the verification of each finding. README
  (both languages) states the review status.
- Fixed (journal 0120, written, not yet run): six medium and low items of the source review of
  journal 0114. SQL conditions under a collation other than BINARY stay SQLite's (rows were lost
  with COLLATE NOCASE); a typed attribute can be set on a write-only file; the walks that free a
  domain or the index yield the CPU; directory reads run with the mounter's credentials, as
  ADR-0011 says; ref-walk revalidation reads the lower dentry under RCU; a build reads directories
  in batches of 1024 names. New suite step `bigdir`.
- KCSAN (journal 0115, security roadmap S8): the stress steps `buildrace` and `release` ran under
  the data-race detector with no race in the module; the 35 reports were the kernel's own
  (timers, virtio, the dcache, the ext4 xattr cache). The KASAN harness now judges KCSAN reports
  apart (`vm/kdiag.sh`): one fails the run only when one of its racing accesses is in
  `moobfs_layer`.
- syzkaller over the layer (journal 0109, security roadmap S3, in progress): kernel configuration,
  syzlang descriptions of the mount, ioctls and typed attributes, seed programs and a runner
  (`vm/syzkaller/`, `vm/syzkaller-local.sh`). First runs: no report; a six-hour run in progress.
- **Security fixes** (journal 0116, findings F9 and F10 of ADR-0011, found by an independent source
  review): `QUERY2` answered members of a file's group, or its owner, a file only others could
  read (mode `0604`), without a per-result check; the homogeneity rule now asks the bit of every
  class, in the kernel and in `moobfs-index` and `moobfs-check`. A query with per-result checks
  that waited on a FUSE mount inside the domain held up every query of the mount; the checks now
  run with `query_sem` released and do not leave the mount. New suite steps `permmatrix` (QUERY2
  against the lower's own permission decision) and `stall` (a FUSE daemon that never answers).
- Fixed (journal 0117, findings F11 and F12 of ADR-0011): changes through the layer now take
  write access on the lower mount, so a read-only lower mount refuses them with `EROFS` and a
  frozen lower filesystem holds them until the thaw (ext4 used to warn); an idmapped mount is
  refused as `lower=` (compatibility decision in ADR-0011). New suite step `lowerro`.
- Fixed (journal 0118): `mount -o remount,ro` of the layer failed with util-linux 2.41, which
  sends every option of the mount again through the new mount API; the layer refused them all.
  An option repeated with its current value is now accepted, and a real change is still refused
  with `EINVAL` (journal 0106). `tests/reconf.c` covers both.
- CI (journal 0124): the big-endian run passes (60 encoding checks, 9 image tests); GitHub's arm64
  runners have no KVM, so the arm64 job runs under emulation and, by default, only the step `ext4`.
- CI (journal 0123): a big-endian (s390x, QEMU user mode) run of the attribute encoding and image
  tests; an exploratory KASAN job on arm64 runners (`kasan-arm64.yml`). Research on test
  infrastructure in `docs/research-test-infrastructure.md`.
- Project rule (journal 0122): every public surface is updated together with the project's state;
  inventory in `docs/public-surfaces.md`.
- Site (ADR-0015, journal 0119): the project's journey, its status against what the
  kernel asks of a new filesystem, open research topics and how the project is made, in English
  and Portuguese (`site/pt/`), generated by `scripts/site-journey.py`.
- CI: the KASAN workflow opens `/dev/kvm` to the runner user (the udev rule of GitHub's
  2024-04-02 changelog), so QEMU can use KVM instead of emulation; aimed at the boot reports of
  issue #18 and the job's length. Confirmed on the first run of pull request 74: `KVM usable`,
  the debug kernel boots in under a second. With KVM the guest sees the host CPU and prints
  `Speculative Return Stack Overflow: WARNING: See ...` at boot, which the harnesses took for a
  kernel warning; they now match `WARNING:` only where a kernel warning puts it, at the start of
  the message.
- syzkaller over the layer (journal 0109, security roadmap S3, in progress): kernel configuration,
  syzlang descriptions of the mount, ioctls and typed attributes, seed programs and a runner
  (`vm/syzkaller/`, `vm/syzkaller-local.sh`). First runs: no report; a six-hour run in progress.
- Fixed (journal 0112): a mount that failed on an allocation kept a reference on the lower root
  (finding F8, found by syzkaller); out of memory while resolving `lower=` was reported as
  `EINVAL`; the SQLite extension could drop a condition it had declared handled, on an older
  SQLite. The fault-injection test now covers the mount and checks the log after the lower is
  unmounted.
- **SQL over a domain, without a database** (prototype, ADR-0013, journal 0108): `sqlite/`, a
  SQLite virtual table that turns conditions, IN lists and ordering on a required column into
  `QUERY2` calls and leaves OR, sorting, counts and grouping to SQLite (`make sqlite-ext`). New
  suite step `sqlext` (30 statements equal to an ordinary table). Measured: the newest 20 rows in
  0.24 ms against 2.5 ms on an ordinary SQLite table; a getxattr per row (about 10 µs) where a
  column of every row is read.
- Remount (journal 0106): an option change through the new mount API (`fsconfig`) is refused
  with `EINVAL`, as overlayfs does; through `mount(2)` options are still ignored. The suite now
  tests `remount,ro` and `remount,rw` of the layer.
- **Queries no longer copy results to user space with the query semaphore held** (journal 0105,
  finding F7 of ADR-0011): a caller whose results buffer was slow to fault could hold up the
  queries of every user of the mount. Results are gathered in a kernel buffer and copied after
  the semaphore is released; `QUERY2_BATCH` releases it between requests. v1 `QUERY` checks its
  request before building anything. Stale texts removed (`modinfo` no longer says "phase 2a").
- **SELinux** (journal 0104, security roadmap S12): first run under SELinux enforcing, in a guest
  of Debian 6.12.111 with the reference policy (`vm/selinux-local.sh`). Two defects fixed:
  `QUERY2` named files whose label hid them from the caller (finding F6 of ADR-0011; every
  result is now checked for the caller when an LSM labels inodes), and labels were read with the
  caller's credentials, which a confined first caller was refused (`security.*` is now read with
  the mounter's, as overlayfs does). The layer needs the policy rule `fs_use_xattr moobfs_layer`
  (`vm/selinux/moobfs_layer.cil`). An unused include is removed (correction to journal 0100).
- Releases measured (journal 0103, `bench/release.sh`, `bench/results/2026-10-14-macmini-release/`):
  a released domain of 7 500 files is rebuilt in about 0.14 s from the page cache and 2.3 s from
  disk; under a budget smaller than the working set, a loop over the domains rebuilds on every
  query. Steady-state `QUERY2` with releases equals the module without them; against the module
  built at mount, three shapes are 8 to 15 % slower at the median, inside the spread. The suite
  step `release` now checks that a cursor resumes across a release.
- Tracepoints for the index (journal 0102, security roadmap S13): `moobfs_domain_build`,
  `moobfs_domain_release`, `moobfs_scan_reread`, `moobfs_index_incomplete`, readable by root
  through tracefs. The test-only module parameter `scan_retries` is removed.
- **Built domains are released** (journal 0101, ADR-0012 items 3 and 4): when the build of a
  domain does not fit `index_budget`, the domains queried least recently are released until it
  does; a shrinker releases built domains under memory pressure, except those queried in the
  last `index_idle` seconds (new mount option, default 60). `GET_INFO` gains
  `domain_releases`; `domain_builds` becomes 32-bit (neither was published before). The
  mount-wide `QUERY` does not release and fails with `ENOMEM` when the domains do not all fit.
  New suite step `release`.
- A btrfs subvolume below the lower root is now recognised by the device `getattr` reports
  (`st_dev`) differing from the lower root's, as advised on linux-btrfs, instead of by inode
  number 256 (journal 0100). Behaviour is unchanged for btrfs: such a directory is not entered
  (`EXDEV`) and is left out of the index; any other directory that reports another device is
  now treated the same way.
- Correction (journal 0099): ADR-0011 and `docs/research-stacked-fs-kernel-rules.md` called
  MoobFS's credential split (name operations with the caller's credentials, data operations
  with the mounter's) "the overlayfs model". It is not: overlayfs checks every access against
  both the caller and the mounter and runs the real operation, name operations included, with
  the mounter's credentials. Dated notes added; the model itself and the code are unchanged.
- **Index built on demand** (journal 0098, ADR-0012 items 1, 2, 5 and 6): nothing is scanned
  at mount; the first query on a domain builds its part of the index while the domain stays
  writable; the mount-wide `QUERY` builds the rest. On 60 000 memories in eight domains a cold
  mount went from about 20 s to 0.3 s and the index memory with one domain in use from 36.4 MB
  to 4.5 MB; the first query on a domain of 7 459 files costs 2.7 s cold and 0.1 s warm.
  `GET_INFO` gains `MOOB_FLAG_ON_DEMAND`, `domains_built` and `domain_builds`. A directory
  renamed inside a built domain now makes the next query build that domain again, which
  replaces "names stay stale until the next mount". New suite step `buildrace`; fault
  injection covers the build. Fixed on the way: a rename racing with a write could leave the
  write out of the index (in `main` since journal 0096), and a write to a file unlinked a
  moment before left a record for ever. Releasing domains under memory pressure is not
  implemented.
- Decisions after the first answers from outside (journal 0097): nested btrfs subvolumes are
  to be detected by comparing `st_dev`, as advised on linux-btrfs, instead of by inode number
  (not implemented); two items added to the security roadmap, a run under SELinux (S12) and
  tracepoints for the index (S13); `docs/references.md` gains a section of thanks.
- Fault injection (journal 0096): `tests/failnth.c` and a block in `vm/kasan-guest.sh` fail every
  allocation made on behalf of the module in turn, with the kernel's `fail-nth`, across 17
  operations, under KASAN and lockdep. Fixed what it found: an allocation failure in the walk
  from a file to its domain was taken for a path that is too deep, so a query returned `ENOTTY`
  and a write could leave a file out of its domain without declaring the index incomplete. The
  walk no longer allocates.
- Direction (journal 0095, ADR-0012 proposed): the index stays in the kernel module; its mount
  and memory costs are to be removed by building each domain's partition on demand and releasing
  partitions under memory pressure. Not implemented.
- User-space baseline measured (journal 0094, `bench/userspace/compare.sh`): on 60 000 memories
  the layer answered five query shapes 2 to 150 times faster than the generic per-attribute
  SQLite index, writes are a tie for the writer, and the baseline's follower fell behind and
  resynchronized under the bulk load. Most of the query gap is the generic schema: a SQLite
  index written for the application's schema (journal 0047) is within 1.1 to 6 times of the layer.
- User-space baseline (journal 0092): `bench/userspace/` builds the same per-domain index with
  no kernel module (plain `user.*` attributes, one SQLite database per domain directory, an
  inotify follower) and a query tool whose output equals the oracle's on 37 query shapes. The
  journal records what it does not give (validation at write time, read-your-writes, a freshness
  a reader can verify, the layer's sharing boundary) and what it gives that the layer does not.
  No latency measured yet.
- README and landing page (journal 0093) open with the problem, the three parts, four numbers
  (one where the layer loses, one that is a cost) and a demonstration transcript taken from the
  VM test; caveats moved down, none removed.
- **M4 report** (journal 0088): the four questions of the benchmark plan answered with what was
  measured, pilot-grade, including where the layer loses. New campaigns for it: latency per
  operation on the current module (2 to 5 µs more per read, 6 to 13 µs more per attribute write,
  nothing measurable on a create with `fsync`) and `bench/synccost.c`, which shows that keeping a
  side SQLite in step costs almost nothing per write in its usual mode, so write cost is not an
  argument for the layer.
- S2 (journal 0091): with `vm/fstests/exclude-quick.txt`, the fstests `quick` group ends with no
  failure over ext4, btrfs and XFS (631 tests each; 186, 280 and 307 pass, the rest are skipped
  by fstests). No kernel diagnostic.
- Tools (journal 0090): `moobfs-check --domain-depth N` lists the files that carry typed
  attributes and that `QUERY2` leaves out, each with the reason (a directory more private than
  the domain, another owner, an ACL, a hard link, a file above every domain). The specification
  promised this list and the tool did not produce it.
- Second client (journal 0089): `bench/client/langgraph_store.py`, a LangGraph `BaseStore` on a
  layer directory, gives the same answers as LangGraph's in-memory store in five runs of 3 000 to
  6 000 random operations at domain depths 1, 2 and 3, with no change to the layer. It also
  showed how easily the homogeneity rule hides every file (one `os.makedirs` call).

## v0.3.0-experimental — 2026-10-13

Third source pre-release, and the one to use instead of `v0.2.0-experimental`: it fixes the
defects listed below, which that tag carries, all found by this project's own tests and reviews in
two days (corrected on 2026-10-13: the tagged text said three). No
binaries, no packaging, no support; nothing here has been reviewed by an outside party. Journal
0087.

Fixed, present in `v0.2.0-experimental`:

- **Security:** a write to a set-user-ID file crashed the kernel (0069); set-user-ID,
  set-group-ID and file capabilities survived `copy_file_range` and clone (0074); `GET_INFO`
  showed every user's index totals to any user (0061); delegated writes could ignore quota limits
  (0069).
- **Durability:** `syncfs` on the layer did not sync the lower filesystem (0078).
- **Availability:** an attribute write under memory pressure could hang every query and
  attribute change of the mount (0082).
- **Wrong answers:** files in a btrfs subvolume inside the tree shared index records with files
  outside it (0083); a rename over an indexed file left it in the index (0083); long names
  vanished from answers (0083); a typed attribute replaced by a raw one kept answering (0083); an
  ACL read back could be the earlier one (0076).

Changes of behaviour to know before upgrading: a btrfs subvolume inside the lower tree is not
entered (`EXDEV`); an empty or over-long `user.moob.format` marker refuses the mount; `GET_INFO`
counters are zero for callers without `CAP_SYS_ADMIN` (**UAPI change**, `MOOB_FLAG_COUNTERS`);
unmounting the layer waits for a sync of the lower; `lsattr` and `chattr` now work through the
layer.

Still open and documented: on ext4 with the default reserve owner, ordinary users writing
through the layer can use root's reserved blocks (ADR-0011 F4); one index budget is shared by
all users of a mount (F2); the layer's `atime` mount options have no effect.

- Documentation (journal 0086): `docs/security-roadmap.md` and `docs/benchmark-harness.md` are in
  English, from the translations of an outside contributor (pull requests 46 and 47), put in
  place of the originals. Nothing in the repository is in Portuguese now.
- M4 question 3 (journal 0085, `bench/q3-space.sh`): on the 60 000-file data set, whole-file
  dedupe through the layer frees 6.7 % on btrfs and 13.6 % on XFS (15 % of the files are
  copies), and a reflink copy of the tree costs 47 % of a plain copy on btrfs and 9.5 % on XFS.
  The saving is the lower filesystem's; small files limit it.
- Harness (journal 0084): `MOOB_ONLY="btrfs reserve" make vm-test` runs only the named suite
  steps (101 s against 261 s) and ends in `MOOBFS_ONLY_PASS`, which no check accepts as a
  complete run. The KASAN workflow now starts on every pull request and skips its heavy steps
  when nothing the module is built or tested from changed, so it can be a required check.
- **Fixes** (journal 0083; from an outside read-only inspection of `layer/index.c`):
  - a rename over a file with typed attributes left the replaced file in the index until
    unmount;
  - a result whose name is 256 bytes or longer was dropped when results are checked one by one,
    and `MOOB_RES_PATH_TRUNCATED` was never set; it is now returned cut and marked;
  - a typed attribute overwritten by a raw one kept answering queries with the old value;
  - a failed allocation while noting a permission change of a directory left the domain
    answering without per-result checks; it now turns the checks on for every domain;
  - a dentry reference is no longer dropped with the index lock held.
- **Behaviour change** (journal 0083): a btrfs subvolume or snapshot inside the lower tree is
  not entered (`EXDEV`) and not indexed. Its files reuse inode numbers, and two files with one
  number shared an index record: setting an attribute on one removed the other from answers.
- **Fix** (journal 0082; found from an outside inspection report): allocations made with the
  index lock held could recurse into memory reclaim, which evicts inodes and takes the same lock.
  An ordinary user setting a typed attribute under memory pressure could hang every query and
  attribute change of the mount. Sections under the lock now run in a no-filesystem-reclaim
  scope, the mount scan takes the lock per attribute, and lockdep is told about the dependency.
  Not reproduced as a hang; proved with lockdep. The layer module now has a `MODULE_VERSION`.
- Decisions (journal 0081): the second real client is the LangGraph store (`BaseStore`), through
  an adapter; outside review is requested now (community action 15).
- S6 (journal 0080): `docs/compatibility.md` proposes the policy of supported kernels and of
  compatibility for the attribute encoding, the ioctl interface, mount options and tools.
  Accepted by the maintainer on 2026-10-13.
- CodeQL (journal 0080): `cpp/path-injection` is turned off in `.github/codeql/codeql-config.yml`.
  It accounted for 21 of the 22 alerts dismissed so far and describes the interface of the
  command-line tools; the file says when to turn it back on.
- File flags (journal 0079): `lsattr`, `chattr`, `FS_IOC_FSGETXATTR` and `FS_IOC_FSSETXATTR` work
  through the layer, with the caller's credentials; `statx` reports the lower's attributes and
  creation time. fstests `generic/169` and `generic/420` pass. Changing a directory's casefold
  flag through the layer is refused.
- Review of every place where the layer uses the mounter's credentials (journal 0079): no new
  defect. The layer's inodes now carry only the four lower inode flags the VFS enforces.
- Decision (journal 0079): the layer's `atime` mount options stay without effect; documented
  as a limitation.
- **Fix** (journal 0078; found with fstests `generic/674` over btrfs): `syncfs` on the layer, and
  the sync of its unmount, returned success without syncing the lower filesystem. `fsync` and
  `sync` were not affected. The layer now delegates `sync_fs` to the lower, as overlayfs does.
- S2 (journal 0077): fstests group `quick` over btrfs (271 pass, 360 not run, 16 fail) and XFS
  (298 pass, 333 not run, 16 fail), no kernel diagnostic. The reflink and dedupe tests run and
  pass. The same 15 tests fail on the three lowers (10 by design, 1 not applicable, 4 gaps);
  `generic/674` on btrfs exposed that `syncfs` on the layer did not reach the lower.
- **Fix** (journal 0076; found with fstests `generic/318`): an ACL read through the layer right
  after it was changed could be the earlier one, until a remount. Access decisions were not
  affected; they are made on the lower.
- S2, first run (journal 0075): fstests v2026.09.22 runs over the layer through a small port
  (`vm/fstests/`, `vm/fstests-local.sh`). Group `quick` over ext4: 647 tests, 178 pass, 451 not
  run, 18 fail, of which 10 by design (no execution, no device nodes), 4 gaps, 1 fixed, 1 open.
- **Security fix** (journal 0074, ADR-0011 F5; found with fstests): `copy_file_range` and a clone
  through the layer left set-user-ID, set-group-ID and file capabilities on the target, so an
  ordinary user with write access to such a file could change its content and keep them. Also
  fixed: ordinary writes to a file with capabilities failed with `EIO`.
- S4 (journal 0073): adversarial lower trees (`tests/hostile.c`) in the VM suite on the three lower
  filesystems, under KASAN, and through the tools under sanitizers in CI (`make hostile-test`).
  **Fix:** an empty or over-long `user.moob.format` marker on the lower root was accepted as "no
  marker"; it now refuses the mount. `moobfs-check` no longer passes a null array to `qsort`.
- M3 closed (journal 0072): a batch read of content is dropped and the change cursor stays in the
  client, both with measurements. `bench/readcost.c` shows that reading the attributes of a
  query's results costs far more than the query (16 µs per file against 0.9 µs per result);
  returning chosen values with the results is proposed, not built.
- Stage 2 closed with a live mirror (journal 0071): a process that only watches files keeps the
  attributes of 2 000 pages equal to the client's database as they are written, without slowing
  its writes or waking its watcher; the scale of 20 000 pages repeated on the module with the
  fixes of journals 0061 and 0069 gives the same numbers.
- `docs/client-contract.md` (M3 phase 3a, journal 0070): what any agent-memory system must follow
  to use the layer, with no client named.
- **Security fix** (journal 0069; review of journal 0066): any user writing to or truncating a
  set-user-ID or set-group-ID file through the layer, and any `chown` of one, crashed the kernel
  (`BUG()` in `notify_change`). Regression test in `tests/layer.c`.
- **Behaviour change** (journal 0069): data operations no longer carry `CAP_SYS_RESOURCE`, so quota
  limits apply to writes through the layer. ext4's reserve with the default owner (uid 0) is still
  reachable; see the README's limitations and ADR-0011, finding F4.
- `docs/research-stacked-fs-kernel-rules.md` (journal 0066): the rules a stacked filesystem must
  follow, from kernel v6.12 sources, each with whether the layer complies.
- `docs/adoption-risks.md` (proposal; journal 0067): fifteen risks any agent-memory system takes by
  adopting the layer, each with its evidence, what exists and an answer (fix, build, contain or
  accept).
- Real-client test, stage 2 (journals 0063 to 0065): ai-memory's structured queries against `QUERY2`
  with projects as domains. Tools in `bench/client/` (workload through its MCP, mirror, comparator)
  and `bench-aimem-latency`, which runs the six shapes on SQLite and on `QUERY2` in one process,
  warm and cold. At 150 and 1 905 pages every answer is equal; warm, `QUERY2` is 1.6 to 5.8 times
  faster on the filtered shapes, equal on two and slower on the incremental traversal (0.74 to
  0.86). Small scales, one run each.
- Stage 2 at scale (journal 0068): equal answers up to 60 000 pages in ten projects. Warm,
  `QUERY2` is 5 to 6.5 times faster on a set of kinds and 1.6 to 3.8 times on a family filter,
  equal on plain ordered scans, and at 0.51 to 0.71 of SQLite's speed on long ordered traversals.
  Index memory is 530 bytes per page. The large scales are loaded by `bench/client/aimem-bulk.py`
  and the client's `reindex`, because its MCP write cost grows with the store on any filesystem.
- **UAPI change** (journal 0061, ADR-0011 F1): `GET_INFO` fills the index counters only for
  `CAP_SYS_ADMIN`, flagged by the new `MOOB_FLAG_COUNTERS`; other callers get zeros, because the
  counters sum every user's memories.
- ADR-0011 (accepted; journal 0060): threat and credential model of the layer (security roadmap S1),
  with two findings: `GET_INFO` counters cross users (F1) and one index budget for all users (F2).
- `ROADMAP.md` brought up to date, planned items in the agreed order (journal 0059).

## v0.2.0-experimental — 2026-10-12

Second source pre-release: the per-domain `QUERY2` of ADR-0009 (phases Q2a to Q2e) and its
measurements on a dedicated host, the first test with a real, unmodified memory client (and the
layer bug it found), the repository in English (ADR-0010) and verified references. No binaries, no
packaging, no support; the UAPI is experimental and changed in this release (see the entries
marked **UAPI change**). Journal 0062.

- First real-client test (journal 0054, `docs/client-test-plan.md`): ai-memory v2.6.3 unchanged on
  the layer. Stage 1a, its own test suites: 1 147 pass on plain ext4 and on the layer once the
  rename fix (journal 0057) is in. Stage 1b, LongMemEval-S retrieval (50 questions): identical
  results per question; `memory_query` p50 14 vs 15 ms in one run.
- Measurement gaps closed (journal 0055): cold cache, mount time at 60 000 files and write cost,
  `bench/q2-gaps.sh`.
- **Fix** (journal 0057): renaming a file or directory over a name whose previous file was just
  deleted failed with `EINVAL` (the atomic "write a temporary file, rename it over" pattern). Found
  by running ai-memory's own tests on the layer; regression test in `tests/layer.c`.
- `vm/kasan-local.sh` (journal 0058): the KASAN/lockdep job on a local KVM host, with the kernel
  built once and cached; 17.5 minutes per run on the benchmark host against about an hour in CI.
- `docs/references.md` (journal 0053): verified list of the papers, projects and tools MoobFS builds
  on, includes, compares against or used to decide; five citation and license errors corrected in
  the research documents, the fsx notice and `docs/ecosystem.md`.
- Phase Q2e (journal 0052): `QUERY2_RACE_PASS` races mode changes, renames, unlink and
  recreate, moves across domains and `chmod` of the domain directory against paged `QUERY2` over
  the plain, equality and ordered plans; test client `query race2`.
- Everything in the repository is in English (ADR-0010, journal 0051): 82 documents, ADRs and
  journals written in Portuguese were translated in place; `README.pt-BR.md` stays as a mirror.
- **UAPI change:** with `noindex`, `MOOB_IOC_QUERY` and `MOOB_IOC_QUERY2` return `EOPNOTSUPP`
  instead of `ENOSYS` (journal 0050). checkpatch is now clean and required in CI; the oracle no
  longer calls `qsort` on an empty answer; `bench/equiv.sh` checks the oracle's own status;
  `bench-smoke` runs under ASan and UBSan in CI; `kasan.yml` fails explicitly on failure
  markers.
- QUERY2 "N most recent" (journal 0048): without per-result checks a scan chunk gathers only the
  results still missing plus one, instead of 256 candidates; attributes are matched by name node
  inside a domain. On the Mac mini the top-20 shapes got 7 to 17 times faster and now beat the
  SQLite baseline (journal 0047).
- Phase Q2d (journal 0038): term flag `MOOB_TERM_MISSING_OK` ("missing or ...", the byte
  formerly `reserved[0]` is now `flags`) and `MOOB_IOC_QUERY2_BATCH` (up to 8 QUERY2 requests on
  one domain, one permission check, all validated before any runs). Operators ending in `?` in
  `query`, `moobfs-index` and the bench query files; `query q2batch`.
- Phase Q2c (journals 0037 and 0044): `QUERY2` without `order_by` and with two or more
  equality terms finds the shortest of their inode-ordered runs by walking them in lockstep
  and scans only that one; a first version with leapfrog seeks was measured slower whenever
  the first term's run was short and was replaced. Test client `--raw` prints the kernel's
  order. Measurements on the Mac mini host (`bench/q2-campaign.sh`, `bench/q2c-compare.sh`,
  `bench/results/2026-10-12-macmini-q2/`): QUERY2 answers v1 Q3 24 to 30 times faster and Q4
  about 7 times faster, with the same inodes.
- Phase Q2b (journal 0036): `QUERY2` orders by an attribute (`order_by`, `order`,
  `order_type`, ties by inode) and pages with an authenticated 128-byte cursor (`ESTALE` for
  a cursor from another query or mount, corrupt, or issued before a fallback). Oracle
  `--order`/`--limit`, test client paging, `bench-load --order/--limit`.
- KASAN workflow: `virtme-ng` 1.41 and its dependencies are installed from
  `vm/kasan-requirements.txt` with `pip --require-hashes` instead of a version-only pin
  (journal 0046; OpenSSF Scorecard Pinned-Dependencies).
- CodeQL triage (journal 0045): every one of the 30 open alerts has a decision. Fixed in
  `bench/`: manifest fields are copied with `memcpy` of the length already checked against the
  destination (the three `cpp/unbounded-write` alerts were false positives), and record files
  and the `bench-gen` manifest are created with mode 0644 through `bench_create_out()` instead
  of `fopen`'s 0666 (unchanged under umask 022); W6 opens `drop_caches` without `O_CREAT`.
  The 20 `cpp/path-injection` alerts and the `cpp/sql-injection` alert describe the intended
  use of command-line tools and of the benchmark harness; dismissal commands for the
  maintainer are in the journal.
- Contributor experience, batch 3 (plan `docs/dx-plan.md`, journal 0041): `README.md` and
  `README.pt-BR.md` open with one sentence, a real demonstration (domain-scoped `QUERY2` as a
  regular user, results filtered by permission, v1 refused) captured from `make vm-test`, and a
  four-command quickstart, followed by the experimental notice, now compact and dated
  2026-10-11 (UAPI v2, pilot-grade measurements only); the demonstration is a new `vm/suite.sh`
  block with assertions and the `DEMO_PASS` marker. `docs/README.md` indexes every document
  with its language. `docs/assets/social-preview.svg`/`.png` for the GitHub social preview.
  Benchmark raw archives move to one release, `bench-evidence`: `bench/evidence-release.md`
  (release text and manifest), `scripts/bench-evidence-release.sh` (dry run by default;
  `--apply` uploads, verifies size and SHA-256 through the API and the public URL, then deletes
  the per-campaign pre-releases and keeps their tags; `add` for new campaigns),
  `bench/results/README.md`, links in `bench/results/*/README.md` and
  `docs/benchmark-harness.md` §7.1. The release move itself is pending for the maintainer.
- Contributor tooling, batch 2 (plan `docs/dx-plan.md`, journal 0039): `.devcontainer/`
  (Ubuntu 24.04, docker-in-docker, host tools; not yet advertised, the Codespaces measurement
  of `make vm-test` is pending); OpenSSF Scorecard workflow and README badge; CodeQL for the
  user-space C (`tools/`, `common/`, `bench/`); `make checkpatch` (`checkpatch.pl --no-tree`
  on `layer/` and `kernel/`, script pinned to `v6.12.112` and verified by SHA-256), advisory
  in the CI `Lint` job; `area/*` labels on pull requests by path (`.github/labeler.yml`) and a
  greeting on a person's first issue and first pull request; Dependabot for the devcontainer.
- Phase Q2a of the domain-scoped QUERY (`docs/spec-query-v2.md`, journal 0035): mount option
  `domain_depth` (default 1, 0 keeps the previous behaviour); the RAM index is partitioned by
  domain and by the homogeneity rule; `MOOB_IOC_QUERY2` on a domain directory answers from its
  partition with one permission check per call; `GET_INFO` reports `domain_depth`,
  `heterogeneous` and `fallback_domains` (flag `MOOB_FLAG_DOMAINS`) in former reserved space;
  the v1 `QUERY` needs `CAP_SYS_ADMIN` while domains are on; a directory renamed across
  domains or depths gets `EXDEV`. `moobfs-index --domain`, `query q2|q2errno|q2invalid|rename`,
  `bench-load --query2 1` and `--mount-opts`, and `bench/timing-v2.sh`. **Default change:** a
  mount without `domain_depth=0` restricts the v1 QUERY to administrators.
- Contributor experience (plan `docs/dx-plan.md`, journal 0032): `make help` and `make lint`
  (the CI `Lint` job now runs `make lint`, which also covers `scripts/*.sh`); SPDX check moved
  to `scripts/check-spdx.sh`; `.github/CODEOWNERS`; `CITATION.cff`; `good first issue` and
  `help wanted` documented alongside the project's own labels.
- ADR-0009 accepted (alternative E): the attribute index stays in the kernel, partitioned by
  permission domain; `docs/spec-query-v2.md` proposes the domain-scoped QUERY (UAPI v2). Research
  behind the decision: `docs/research-metadata-search.md` and addendum,
  `docs/research-academic-survey.md`, `docs/research-client-query-patterns.md`.
- `QUERY`: results are copied to the caller one at a time instead of through a limit-sized
  kernel array, and the scan of the first term starts at the first candidate and stops after
  the last one (journal 0027). UAPI unchanged. New suite block with one attribute holding
  several types.
- Dentry revalidation now answers in RCU-walk for the plain case instead of always forcing
  ref-walk, so path walks through the layer stay lockless (journal 0028).

## v0.1.0-experimental — 2026-10-10

First pre-release tag: a source snapshot of M1, M2 (phases 2a–2e), M3 phase 3b and the M4
harness, with the community and SEO files. No binaries, no packaging, no support, no
performance numbers. Everything below was previously listed as unreleased.

- `bench/`: first slice of the M4 harness: deterministic manifest generator, loader for W1-W4
  with per-call latency records, report with percentiles and dispersion, `make bench-smoke` in
  CI. Correctness only; no performance numbers. `bench/sqlbase.sh` (SQLite baseline schema,
  composite indexes, plan gate) and `bench/equiv.sh` (kernel, SQLite and oracle must agree)
  run in the VM suite over the layer. W5, W6/W7, W8, `bench/run.sh` (campaign orchestrator)
  and `bench/sqlclient.c` (W3 through libsqlite3 for the baselines) complete the harness.
- SEO/GEO files (plan `docs/seo-geo-plan.md`, journal 0024): `README.md` reorganized into the
  planned section order (banner and "At a glance" unchanged; new "How it works", "What is
  implemented, with evidence", "Limitations", comparison, "Documentation map", "Prior work and
  positioning"), `README.pt-BR.md` mirrored; new English pages `docs/architecture-overview.md`
  (layer internals with source citations), `docs/when-not-to-use.md` (comparison with plain
  files, SQLite, FUSE systems and memory frameworks; what M4 must show) and `docs/faq.md`
  (twenty sourced answers); site updated to the current state (M1, M2 phases 2a–2e and M3
  phase 3b done with evidence, M4 pending, nothing released) with the new title and
  description, the experimental banner, `rel=canonical` and Open Graph tags on every page,
  `site/faq.html`, `site/robots.txt` and `site/sitemap.xml`; stale statements fixed (`plan.html`
  said M2 was not implemented and that `QUERY` returned file handles; `guide.html` said the QEMU
  timeout was 180 s). Documentation only; no code, test or CI changes; no release or tag.
- Community readiness (plan `docs/community-plan.md`, actions 1–14, journal 0024): Contributor
  Covenant 2.1 as `CODE_OF_CONDUCT.md`; `SECURITY.md` with scope, what to include, response
  targets (acknowledge in 7 days, assessment in 30, updates every 30), coordinated disclosure,
  CVE via GitHub, credit, no bounty; `CONTRIBUTING.md` rewritten with the experimental stage,
  language policy, DCO (`Signed-off-by` required), commit style, history and scope rules, testing
  requirements, review rule (one maintainer plus one recorded external review for `layer/`),
  no performance claims without evidence; PR template checklist; issue templates revised
  (`bug_report`, `proposal`, `config`) and added (`test_failure`, `review_request`);
  `docs/labels.md`; `docs/development.md` (new) and `docs/testing.md` restructured with a marker
  table; experimental-status banner and "At a glance" in both READMEs; `ROADMAP.md` in three
  evidence states; CI `Lint` job (shellcheck, SPDX headers, DCO check on pull requests); KASAN
  workflow now also runs on pull requests touching `layer/` or `vm/`. Documentation and
  configuration only; no code or test changes.
- `docs/project-review-2026-10-10.md`: implementation and roadmap review, static QUERY
  correctness findings, configurations requiring Linux reproduction, and a proposed
  focused benchmark and agent-memory demonstration. Analysis only; no code fixes.
- `docs/research-originality.md`: prior-art and originality audit (SFS, BFS, YoloFS, SMFS and
  others; patents described, no legal opinion); claims classified as proven, probable or
  unverified, with a list of statements to avoid in public texts.
- `docs/distribution-strategy.md`: proposed deployment model (Core, Workspace, Integration),
  DKMS packaging and kernel matrix, container bind-mount limits, incremental release plan;
  nothing implemented.
- `docs/value-assessment.md`: critical assessment of real usefulness, value proposition and
  maturity as an adoption criterion; today's recommendation for production stays SQLite or
  plain files; code findings on index term selection and budget accounting recorded.
- `docs/spec-m3.md`: M3 specification proposal (identity, isolation, provenance, change cursor,
  batch reads).
- `docs/benchmark-plan.md`: M4 benchmark methodology, baselines and the real clients used as
  workloads; M3 scope gains agent/namespace isolation, batch reads and a change cursor.
- `docs/security-roadmap.md`: proposed list of security and robustness techniques for the layer
  (threat model, fstests, syzkaller, hostile lower, static analysis, disclosure policy,
  hardening, resource limits, module signing), with current state and sources; linked from
  the roadmap. Nothing implemented yet.
- Phase 2e: acceptance with git, SQLite (WAL, concurrent processes) and an own memory client;
  power-loss replay with dm-log-writes and I/O error injection with dm-flakey. Two layer bugs
  found and fixed: stale lower dentry after unlink+recreate (lost SQLite WAL frames) and a
  concurrent `set_nlink` race on unlocked attribute copies (kernel warning on CI).
- Phase 2d: in-memory attribute index built at mount and kept current on writes; `QUERY` and
  `GET_INFO` ioctls on the mount root (UAPI v1); `moobfs-index` user-space oracle; kernel answers
  verified identical to the oracle over ext4, btrfs and XFS.
- Phase 2c: typed `user.moob.*` attributes validated in the kernel (shared encoding in
  `common/attr.c`), `moobfs-attr` and `moobfs-check` tools, host unit tests and a libFuzzer target.
- Phase 2b: rename, links, symlinks (`nolinks` option), opaque xattr pass-through, delegated
  reflink/dedupe/copy_file_range and FIEMAP; validated over ext4, btrfs and XFS in the VM.
- Phase 2a of the memory layer: `layer/moobfs_layer.ko`, a native stacked pass-through
  filesystem over a lower directory, validated in the QEMU VM over ext4 with the pass-through
  acceptance test and 23,000 `fsx` operations (vendored from xfstests).
- ADR-0007 supersedes ADR-0006: MoobFS becomes a native stacked memory layer over a mature
  filesystem; `docs/spec-m2.md` rewritten accordingly, previous version preserved. Proposal only.
- Journal 0009: differentiation analysis and the "build on mature software, innovate only in
  LLM-memory features" principle; open question whether M2 becomes a stacked filesystem.
- ADR-0006 and `docs/spec-m2.md`: M2 specified as a writable POSIX volume on jbd2 + iomap with
  shared extents via `remap_file_range`; `docs/kernel-infrastructure.md` lists the reused kernel
  infrastructure verified against v6.12. Proposal only; no code.
- `docs/research-ai-memory.md`: code-level reading of akitaonrails/ai-memory and its
  relation to MoobFS; M2 now needs POSIX writes to host a real client.
- Site: interactive plan page (`site/plan.html`) showing inputs, processing and outputs per milestone.
- `docs/ecosystem.md`: survey of free software relevant to testing, crash consistency,
  kernel data structures, BFS tooling and agent memory layers.
- ADR-0005: agent memory model (typed attributes, kernel-side attribute indexes,
  ioctl queries) with the Be File System as design reference; no code changes.
- Clarified LLM memory/context as the project goal in both READMEs and the site,
  separating future agent workflows from the implemented read-only M1.
- Native Linux read-only filesystem module, offline image creator and verifier.
- Independent file inodes can share one immutable payload; FIEMAP exposes sharing.
- Versioned M1 disk format with bounded parsing, CRC32C metadata and SHA-256 content.
- Tool tests and isolated QEMU mount tests, including malformed images and read-only enforcement.
- Project history, architecture decisions and shared Codex, Claude and Cursor rules.
- GPL-2.0-only license for the entire project.
- English/Portuguese README, contribution, governance, security and conduct policies.
- Issue/PR templates, pinned CI actions and a static GitHub Pages site with a reproduction guide.

This is an experimental milestone, not a stable release or the complete transactional MVP.
