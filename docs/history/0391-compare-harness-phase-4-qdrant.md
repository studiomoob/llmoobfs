# 0391 — Phase 4 of the comparison harness: the `qdrant` back end, the correctness gate passed in both series after one fix

Started: 2026-12-29, about 08:15 Brasília time (the first command's time; not written down at the
start). Ended: 2026-12-29, 08:50 Brasília time (`TZ=America/Sao_Paulo date`). Status: **phase 4
implemented on a local branch, not pushed, no pull request**; an exploratory smoke at S1 ran in a
guest on the test host; nothing is a measured comparison. Branch
`claudiofp/compare-phase4-qdrant`, based on `main` at `eaf702b1`; phases 2 and 3 (journals 0388
and 0389) are on other unmerged branches, and this one does not depend on them. Written with
Claude Code (an AI assistant, a subagent of the maintainer's coordinating session); no person has
reviewed the code or this record yet. Estimated effort of phase 4 (ADR-0061 §9): M (one to three
days). Recorded: calendar time of one session, about 35 minutes, of which about 7 minutes of
guest runs; that is calendar time, not effort.

## Goal

Phase 4 of ADR-0061 §9: the system `qdrant` of §5, configured as §6 (c) describes it (one
collection, a root sync agent, a query broker that adds the caller's uid to every request,
Qdrant on loopback only), with the correctness gate of §7, in the harness of phase 1 (journal
0379) and judged by its judge unchanged; offline tests; a smoke at S1 in a guest, contract and
realistic series, as phases 1 and 2 ran. No measured campaign and no public performance claim
(ADR-0061, Consequences). No change to `layer/`, the UAPI or `python/src`.

## Changes

1. `bench/compare-mcp/qdrantsys.py` (new), standard library only:
   - **REST client**: `http.client`, one keep-alive connection per process, the `api-key` header
     on every request; collection `files` (vectors of size 4, `Dot`), payload indexes created
     before the data, upsert and delete by filter with `wait=true`, scroll.
   - **Points**: one per file, id = inode, vector `[1, 0, 0, 0]`, payload `path`, `dir`,
     `domain`, `anc` (every ancestor directory: Q4's subtree as a keyword match), the string
     attributes under their names, `tags_pfx` (every prefix of `tags`: Q4's prefix as a keyword
     match), `created` (decoded), `present` (the names of all attributes, for `exists`), `ino`,
     and `readers`, the uids, as keywords, that can reach and read the file. One point per
     directory too, without `readers` and with `openers` (decision 3).
   - **The rule**: `may()` and `Readers`, the kernel's permission check for a caller without
     capabilities, ported from `sql-root`'s `sqlindex.may()` and `Access` (journal 0388): search
     on the root, read and search on every directory from the domain to the parent, read on the
     file; groups from the overlay's fixed membership (`common.groups_of`), as §6 (c) asks
     ("expanded over group membership").
   - **The sync agent** (root): fanotify with `FAN_MARK_FILESYSTEM` and `FAN_REPORT_DFID_NAME`,
     marked before the initial scan; each event names a path whose points are made equal to the
     disk; a directory's event re-walks its subtree (a directory `chmod` changes every `readers`
     below it); a vanished path deletes its point and every point whose `anc` names it; a file
     upsert also deletes any older point at the same path with another inode (a rename over an
     existing name); a queue overflow deletes everything and rescans, counted.
   - **The broker** (root): a Unix socket, the caller's uid from `SO_PEERCRED`, one forked
     process per connection with its own HTTP connection; every request's filter starts with
     `must: readers = <peer uid>`, then `domain`, `entry = file`, the scope and the terms. A
     domain is refused with `ENOENT` when it has no directory point and `EACCES` when the caller
     is not among its `openers`, as the floor's `open()` refuses it. A field the request might
     carry (`uid`) is never read.
   - **Q3** (`created` descending, limit 20): `order_by` on the integer index, then every point
     with the boundary's value fetched and the ties sorted by inode, as the floor sorts them
     (Qdrant does not document how `order_by` breaks ties). **Q5** pages by scroll `offset`.
   - `start()` and `Daemon.stop()`: Qdrant started with a fresh 32-byte API key in a `0700`
     directory, `QDRANT__SERVICE__HOST=127.0.0.1`, telemetry and the web UI off, storage in the
     state directory; then the sync agent (ready after its initial scan) and the broker.
2. `backends.py`: `SYSTEMS["qdrant"] = qdrantsys.Client` (two lines and the docstring).
   `harness.py`: `--system qdrant`, `--qdrant BINARY`, `--state NEW_DIR`; the back end started
   after the tree is in place and before the gate, stopped after the load, its pids given to
   the collector, `backend.json`; the plan's description. `guest-smoke.sh`: the loopback
   interface brought up, `--state /tmp/c/state-qdrant --qdrant $CMCP_QDRANT` for `qdrant`.
   `host-smoke.sh`: `CMCP_QDRANT` passed to the guest. These edits mirror phase 2's
   (`--state`, `extra_pids`, `backend.json`) so that the later rebase stays mechanical.
3. `bench/compare-mcp/test_qdrant.py` (new), 10 tests, with a stand-in for Qdrant's REST API
   written from Qdrant's documentation (collections, indexes, upsert, delete by filter, scroll
   with `must`, `should`, `must_not`, `has_id`, `match`, `range`, `offset`, `order_by` refused
   without a range index, ties of `order_by` in a seeded random order, the API key):
   - the gate's queries (`harness.gate_requests`) for all 8 users on 1 000 files of both
     overlays, through the real REST client and `answer()`, against an independent model of
     acl(5) on the overlay's nominal permissions, with ties of `created` planted on every third
     file;
   - a negative check: without the reader condition, the realistic answers name files the
     model forbids;
   - every filter begins with the caller's uid; unknown operators, typed terms and an empty
     prefix are refused; paging at 7 per page equals the whole answer; `ENOENT`, `EACCES`,
     `EINVAL`; a wrong API key gets 401;
   - `may()` against the model on every path of the realistic overlay, every user, read, search
     and both; the payload of a point; the parsing of a fanotify `DFID_NAME` record;
   - on Linux only: the broker answers by the socket's peer, not by a `uid` in the request; the
     sync agent on a scratch tree (a file `chmod`, a directory `chmod` and back, a rename over
     an existing file, an unlink, an overflow rescan).
4. `bench/compare-mcp/README.md`; `bench/results/2026-12-29-macmini-compare-qdrant-smoke/` (four
   judgements, two `backend.json`, the first run's gate differences, a README) and its line in
   `bench/results/README.md`; `docs/references.md` §122; `CHANGELOG.md`; `ROADMAP.md` (E15's
   state, in its two places); this journal and its index line.

## Decisions where the ADR leaves the choice open

Each can be changed before the first measured number; every one is a configuration choice the
competitors' review (§6) may revisit.

1. **The server binary of the official image, run in the guest.** `docker pull
   qdrant/qdrant:v1.21.0` on the test host (digest
   `sha256:2cbc4543e574deb7df55e41eea0acfe577765ed5c3eebd850e9b6000466aeb23`), the binary
   copied out with `docker create` and `docker cp` (SHA-256
   `ca3c12b7f395853cbd44375c5cb7193333de5547ad7e1e9d56d138bf616400d9`), and run by the harness
   inside the guest on 127.0.0.1, with the guest's libraries (Debian 13's glibc, libunwind,
   liblzma; `ldd` resolved all of them). Alternatives: Docker inside the virtme-ng guest (no
   daemon there), or the container on the host, which would put a virtual network between the
   broker and Qdrant and leave "loopback only" of §6 (c). Not run: the image's `entrypoint.sh`
   (its recovery mode is off by default) and the container's isolation.
2. **REST with `http.client`, not `qdrant-client`.** No dependency; one keep-alive connection
   per broker process. gRPC (port 6334, left open on loopback) was not used; the review may ask
   for it.
3. **One point per directory besides one per file.** §6 (c) says "each point is a file". The
   floor refuses a domain the caller cannot open (`EACCES`) and the gate compares refusals, so
   the broker needs who may open each domain; directory points carry `openers` and no
   `readers`, so no query of the mix can name one.
4. **Readers as keyword strings**, as §6 (c)'s "keyword on `readers`"; point ids are inodes, so
   an unordered answer comes in the floor's order (scroll is sorted by id).
5. **Q4 by keyword lists.** Qdrant's keyword match is exact, so the subtree is `anc` (path
   components, as §6 (c) says) and the `proj-` prefix is `tags_pfx`, the prefixes of the
   string. A full-text index with a prefix tokenizer was not evaluated. Payload indexes added
   to §6 (c)'s list: `path`, `anc`, `tags_pfx`, `memory_id` (the probers' narrowest query),
   `present`, `entry`, `openers`.
6. **Q3's ties, and Q5's pages.** `order_by` gives no tie order, so the broker fetches every
   point at the boundary's value and sorts by inode; Q3 has no cursor in the mix, and an
   ordered request with one is refused (`EINVAL`). §6 (c) plans `start_from` with `must_not
   has_id` for Q5, but the mix's Q5 is unordered (`kind = note`, 50 per page), so it pages by
   the scroll `offset` that Qdrant documents for unordered scrolls.
7. **Writes**: `wait=true` on every upsert and delete (§6 (c)); a batch of events is what the
   fanotify queue holds when the agent wakes, applied as its deletes, then one upsert; no
   settling delay (as phase 2's decision 2).
8. **Defaults otherwise**: collection and HNSW defaults (similarity is out of scope, §11),
   `RUN_MODE=production`, telemetry and static content off, storage on the guest's `/tmp`, off
   the lower's filesystem (the filesystem mark would otherwise see Qdrant's writes).
9. **Python daemons**, as phase 2's decision 1: the sync agent and broker are Python; a C or
   Rust broker is the obvious alternative a reviewer may ask for.
10. **The fanotify guest kernel of journal 0388** (`~/cmp-sql/kcache/linux-7.3.4`,
    `CONFIG_FANOTIFY=y`), used read-only on the test host; where that option should live is
    phase 2's open question.
11. **Code shared with phase 2 is duplicated, not imported**: the fanotify constants and
    parser, the handle resolver and the permission rule exist in `sqlfollow.py` and
    `sqlindex.py` on phase 2's unmerged branch; this branch is based on `main`, so it carries
    its own copy. Once both are on `main`, one module should hold them.

## Tests run

All on 2026-12-29.

- **Offline, on this Mac** (no installation; the system's Python 3.15):
  `python3 -I bench/compare-mcp/test_qdrant.py`, 10 tests, **passed**, 2 skipped (the Linux
  ones); `python3 -I bench/compare-mcp/test_harness.py`, 14 tests, **passed**. `harness.py run
  --system qdrant --scale S1 --gen <gen> --dry-run` printed the plan with the back end's line
  and wrote nothing. Negative round of the tie handling: with `_ordered()` replaced by a plain
  `order_by` scroll, `Gate.test_realistic` **failed**, as it should.
- **On the test host** (Linux 6.12.111, Debian 13, Python 3.13.5, as an unprivileged user): the
  same 10 tests at `a9d529bf` and again at `07e37ea4`, **passed**, none skipped (38 s);
  `test_harness.py`, **passed**.
- **Smoke in a guest** (virtme-ng, Linux 7.3.4-virtme with `CONFIG_FANOTIFY=y`, 4 vCPUs, 6 GB, a
  fresh ext4 disk, CPUs 0–3 of the host under the shared VM lock),
  `CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3 --overlay contract"`, then
  the same with `--overlay realistic`; S1, seed 1, one repetition per system, 20 mutations at
  1/s; the gate's default (stop for contract, report for realistic).
  - First run, harness at `a9d529bf`, 08:34–08:37 Brasília time: the gate found **17**
    (contract) and **21** (realistic) differences, every one a Q3 answer of 19 files where the
    floor had 20; the contract run stopped there, as §7 requires; the realistic one ran its
    load and the judge counted 0 leaks and 22 027 misses (21 822 static), Q3's short answers
    judged as complete. Cause and fix below.
  - Second run, harness at `07e37ea4` (later commits change comments and documents only),
    08:38–08:41 Brasília time: the gate **passed** in both
    series. No `BUG:`, `WARNING:`, `Oops` or Python traceback in either guest log. Exploratory
    (`bench/results/2026-12-29-macmini-compare-qdrant-smoke/`):

  | Contract series | floor | qdrant |
  | --- | --- | --- |
  | gate differences (308 queries × 8 users) | — | **0** |
  | calls / probes | 1 831 / 40 556 | 1 831 / 34 513 |
  | leaks / misses | 0 / 0 | 0 / 0 |
  | revocation events, longest window | 89, 0 µs | 89, 46.6 ms (8 non-zero: 4.8 to 46.6 ms) |
  | grant events, censored at 3 s | 34, 0 | 34, 0 |
  | first probe after the return, median (revocation / grant) | 17.2 / 12.2 ms | 25.6 / 16.0 ms |
  | Q1 latency from schedule p50 / p95 (µs) | 3 823 / 17 503 | 6 852 / 27 545 |
  | Q3 latency from schedule p50 / p95 (µs) | 3 361 / 16 832 | 8 989 / 35 867 |
  | Q4 service time p50 (µs) | 95 | 5 467 |
  | agents' CPU per answered call | 1.64 ms | 0.30 ms |
  | back end's CPU / peak PSS | — | Qdrant 35.3 s / 57 MB; sync agent 0.04 s / 7 MB |
  | sync agent | — | initial scan 1 260 points in 0.43 s; 24 events, 22 batches, 25 points upserted, 0 overflows; Qdrant ready 2.2 s after start |

  | Realistic series | floor | qdrant |
  | --- | --- | --- |
  | gate differences | — | **0** |
  | calls / probes | 1 831 / 40 560 | 1 831 / 33 206 |
  | leaks / misses | 0 / 0 | 0 / 0 |
  | revocation events, longest window | 104, 0 µs | 104, 61.5 ms (6 non-zero: 42.4 to 61.5 ms) |
  | grant events, censored | 58, 0 | 58, 0 |
  | Q1 latency from schedule p50 / p95 (µs) | 3 942 / 22 617 | 7 535 / 27 462 |
  | Q3 latency from schedule p50 / p95 (µs) | 3 840 / 20 279 | 9 239 / 33 149 |
  | back end's CPU / peak PSS | — | Qdrant 34.9 s / 58 MB; sync agent 0.03 s / 7 MB |

  What the smoke shows about the harness and the back end: after the fix, `qdrant` answers
  every user's Q1–Q5 on the unchanged tree exactly as the floor does, in both series, and ran
  the load with no leak and no miss; the realistic series' mixed owners, modes and ACLs are
  answered completely, since `readers` is computed per file. Most revocations reached Qdrant
  before the first probe (median window 0); 8 and 6 did not, and the probes named the file for
  up to 46.6 and 61.5 ms after the call returned: the sync agent's delay (an event, a delete
  and an upsert with `wait=true`, against a Qdrant serving 8 probers every millisecond). A
  window is bounded below by the first probe's delay, 16 to 26 ms here, so shorter ones are not
  seen. Qdrant's 35 s of CPU in about 25 s of load and drain is mostly the probers' loop. None
  of these numbers is a comparison: one repetition, S1, a guest, no held CPU frequency, Python
  daemons, and the broker's own CPU not counted (limitations).

## Errors found and fixed

- **Q3 one file short** (the gate, first guest run). The broker fetched the boundary's ties with
  `range: {gte: c, lte: c}` on `created`, whose values are nanosecond times above 2^53; with
  Qdrant 1.21.0 that condition missed the boundary point, as if its bounds were 64-bit floats
  (observed, not read in Qdrant's source). The stand-in server passed, since it compared
  integers exactly; it now rounds range bounds to floats, which made `Gate.test_contract` and
  `Gate.test_realistic` fail as the guest did, and the broker now uses `match` on the integer
  index, after which both tests and both guest gates pass. Commit "qdrant's Q3 ties fetched by
  match, not range".
- **The stand-in server stalled the tests on the test host** (the first Linux run hung past 3
  minutes in the first gate test; macOS took 8 s): each response was written as headers, then
  body, in two small writes, the pattern in which Nagle's algorithm waits for the peer's
  delayed acknowledgement. The stand-in now writes a response in one buffered write with
  `TCP_NODELAY`; the real client already sends a request in one write. Amended into the tests'
  commit before anything was published.

## Limitations

- No MCP level (§12.4's common server is phase 1's open item) and no C engine client.
- The sync agent and broker are Python (decision 9). On `main` the collector samples each
  `daemon-*` process alone, so the broker's per-connection children, which do its work, are not
  counted (its 0.0 s); phase 2's collector change counts descendants and will apply after the
  rebase.
- The range rounding is inferred from Qdrant's answers, not from its source or documentation.
- Directory renames are handled (the subtree is deleted and walked again) but not exercised by
  the mutator; no queue overflow happened in the guest (the rescan ran only in the Linux test).
- The windows' resolution is the probers' notification delay (phase 1's limitation).
- `ns5` is not exercised with 4 agents; no S3 or S6; no "behind the system" series (for this
  back end it is the same series, ADR-0061 §3). Qdrant ran as root in the guest, not in a
  container; gRPC was left open on loopback and not used.
- Surfaces left as they are on purpose: `docs/comparisons.md` and the site's comparisons page
  (both languages) say that phase 1 started and nothing has been measured, which stays true;
  they change when a phase merges or the campaign runs, at the coordinating session's choice,
  as journal 0388 left them. ADR-0061 needed a note for decisions 3 and 6, which read §6 (c)
  differently from its letter; the maintainer accepted them and the note was added (below).

## Maintainer's decisions (2026-12-29)

The maintainer accepted decisions 1 (the official image's server binary, run in the guest outside
its container), 3 (one point per directory besides one per file), 6 (Q5 pages by `offset`),
9 (Python daemons, to be named in the competitors' review) and 11 (the fanotify and permission
code moves to one shared module once phases 2 and 4 are on `main`) as they stand. ADR-0061
§6 (c) gained a dated note for decisions 3 and 6.

## Next step

Rebase on
`main` (and on phase 2, if it merges first: `backends.py`, `harness.py`, `guest-smoke.sh`,
`README.md`, `ROADMAP.md`, `CHANGELOG.md` and the indexes will conflict in small, additive
hunks), rerun the offline tests and one guest smoke, open its pull request; then S3 and S6 in
both series with the other systems, after phase 1's calibration step.

## Dated note, 2026-12-29: rebased on phases 2 and 3

Started about 20:08, ended 20:35 Brasília time (calendar time of one subagent session of Claude
Code, an AI assistant, about 13 minutes of it waiting for the shared VM lock and the guests; not
effort). Phases 2 and 3 (journals 0388 and 0389, pull requests 278 and 279) entered `main` first,
so this branch was rebased on `origin/main` at `2fae2862` (old head `20b43b15`, kept locally as
`backup/p4-before-rebase`). Journal number 0391 and references §122 were still free on `main`
and on the other open branches, so neither was renumbered. The eight commits kept their
messages; the conflicts were resolved by keeping every phase:

- `backends.py`: the docstring lists every system; `sqlindex` and `qdrantsys` both imported;
  `SYSTEMS` has the seven systems (`qdrant` added after phases 2 and 3's table), with
  `SQL_SYSTEMS`, `FUSE_SYSTEMS` and a new `QDRANT_SYSTEMS`.
- `harness.py`: docstring for phases 1 to 4 with every option; `--system` takes floor, moobfs and
  the three tuples; `--state` serves the SQL systems and `qdrant`, `--qdrant` stays; `qdrant`'s
  checks sit next to the SQL ones; `qdrantsys` is imported only for `qdrant`, as `sqlfollow` for
  the SQL systems; the back end starts in an `elif` after the SQL daemons and uses the same
  `daemon` slot (stopped in the same `finally`, `backend.json`); `--dry-run` names
  `backend.json` for `qdrant` too; `_load()` keeps phase 3's signature.
- `guest-smoke.sh` and `host-smoke.sh`: `--state` for `sql-*`, `--state` and `--qdrant` for
  `qdrant`, `--e10fs` for `fuse-*`; `CMCP_QDRANT` and `E10FS`/`LIBFUSE_LIB` both documented.
- `bench/compare-mcp/README.md` (phases 1 to 4, every file and test), `bench/results/README.md`,
  `docs/history/README.md`, `CHANGELOG.md`, `docs/references.md` (§122 after §120 and §123; its
  mention of phase 2 "on an unmerged branch" now says it merged) and `ROADMAP.md` (E15 in both
  tables, phase 4 after phase 2, as phase 2 was recorded): both sides kept.

The semantic conflict journal 0389's note found for the SQL systems applied here too: phase 3's
`agents.run_agent()` reads the back end's `tree`, which `qdrantsys.Client` did not set. Fixed
before any guest run in a new commit (`ea61f201`): the client sets `tree` to the root it is given
(the lower, as before), and a test, `ClientTree` in `test_qdrant.py`, builds it against a scratch
state directory with a listening socket. Without the fix the test fails (`AttributeError`), with
it it passes.

Tests, at `ea61f201`:

- This Mac: `python3 -I bench/compare-mcp/test_harness.py`, 29 tests, passed, 2 skipped (Linux
  only); `python3 -I bench/compare-mcp/test_qdrant.py`, 11 tests, passed, 2 skipped. `--dry-run`
  of the seven systems printed each plan (and `qdrant` with `--overlay realistic`); `make lint`
  passed; `sh scripts/check-retired-claims.sh` gave `RETIRED_CLAIMS_OK`; `git diff --check
  origin/main HEAD` clean.
- Test host (Linux 6.12.111, Debian 13, Python 3.13.5): the same 29 and 11 tests passed, none
  skipped.
- Smoke in guests (virtme-ng, Linux 7.3.4-virtme from phase 2's tree with `CONFIG_FANOTIFY=y`; 4
  vCPUs, 6 GB; CPUs 0–3 under the shared VM lock; Qdrant 1.21.0 of this phase's smoke, phase 3's
  `e10fs` and libfuse 3.18.3, all used read-only), S1, seed 1, `--agents 4 --rate 20 --duration
  20 --probe-window-s 3`, one repetition, all seven systems; contract series 20:20–20:24 and
  realistic series 20:24–20:29 Brasília time, every step `rc=0`, `enable_uring=Y`, no traceback,
  no `BUG:`, `WARNING:` or `Oops`. Each system: 1 831 calls and 20 mutations, 0 leaks, except
  `moobfs` in the realistic series (1 791 calls).

  | Series | gate differences (308 queries × 8 users) | misses (after a change; static) |
  | --- | --- | --- |
  | contract | 0 for every system | floor 0, moobfs 39, sql-root 0, sql-user 0, fuse-kernel 0, fuse-user 13, qdrant 0 |
  | realistic | 0 for every system but moobfs, 320 (the homogeneity rule; the gate reports in this series) | floor 0, moobfs 116; 16 651, sql-root 0, sql-user 0, fuse-kernel 0, fuse-user 6, qdrant 0 |

  The contract series repeats journal 0389's numbers for the six older systems. With phase 2's
  collector on `main`, the broker of `qdrant` is now sampled with its per-connection children
  (`daemon-broker` with 12 processes), which closes this journal's limitation on its 0.0 s.
  Exploratory, one repetition; the judgements stay on the test host (`~/p4merge`) and were not
  copied into `bench/results/`.

Surfaces: `ROADMAP.md` E15 names phase 4 as it names phase 2. `docs/comparisons.md` and the site's
comparisons page stay at phase 1, as phases 2 and 3 left them on `main`; phase 3 is not named in
`ROADMAP.md` either. Both are left to the coordinating session. Decision 11's shared fanotify and
permission module can now be written, since phases 2 and 4 are both on this base; it is not part
of this rebase.
