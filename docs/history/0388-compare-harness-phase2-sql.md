# 0388 — Phase 2 of the comparison harness: the `sql-root` and `sql-user` back ends, the correctness gate passed in both series

Started: 2026-12-28, 12:56 Brasília time. Ended: 2026-12-28, 13:37 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Status: **phase 2 implemented on a local branch, not pushed, no pull
request**; an exploratory smoke at S1 ran in a guest on the test host; nothing is a measured
comparison. Branch `claudiofp/compare-phase2-sql`, stacked on `claudiofp/compare-harness-phase1`
(pull request 274, unmerged when this was written; the branch must be rebased on `main` once it
merges). Written by Claude Code (an AI assistant, a subagent of the maintainer's coordinating
session); no person reviewed the code or this record yet. Estimated effort of phase 2 (ADR-0061
§9): M (one to three days). Recorded: calendar time of one session, about 42 minutes (12:56 to
13:37), of which 27 minutes waiting for a guest kernel build and 4 minutes of guest runs; that
is calendar time, not effort.

## Goal

Phase 2 of ADR-0061 §9: the systems `sql-root` and `sql-user` of §5, configured as §6 (a)
describes them (follower, schema, broker), with the correctness gate of §7, in the harness of
phase 1 (journal 0379) and judged by its judge unchanged; offline tests; a smoke at S1 in a
guest, contract and realistic series, as phase 1 ran. No measured campaign, no public
performance claim (ADR-0061, Consequences: nothing public before phase 5). No change to
`layer/`, the UAPI or `python/src`.

## Changes

1. `bench/compare-mcp/sqlindex.py` (new): the index both back ends share.
   - Schema: the wide table of journal 0047, one row per file, a column per attribute of the mix
     (`namespace`, `agent`, `kind`, `tags`, `memory_id`, `created`), with composite indexes for
     Q1–Q5 (`(domain, kind, ino)` for Q1 and Q5's pages, `(domain, namespace, agent)` for Q2,
     `(domain, created, ino)` for Q3, `(domain, tags, path)` for Q4, `memory_id` for the
     probers' narrowest query); WAL, `synchronous=NORMAL`, `ANALYZE` after the initial scan,
     statements prepared once per connection by `sqlite3`'s statement cache (ADR-0061 §6 (a)).
   - String attributes are stored as their raw bytes (type byte, payload), so SQL equality is
     the kernel's typed equality and a prefix is a BLOB range beginning with the string type
     (SQLite compares BLOBs with `memcmp()`); `created` is also stored decoded, for order.
   - Answers in the floor's order: unordered by inode, paged by inode (keyset cursor); Q3 by
     `(created, inode)` descending. A page looks one permitted row ahead, so its cursor is
     empty exactly when nothing follows.
   - `may()`: the kernel's decision for a caller without capabilities, following
     `acl_permission_check()` (`fs/namei.c`) and `posix_acl_permission()` (`fs/posix_acl.c`) of
     Linux 7.3.4 line by line, including the two details a textbook reading of acl(5) misses:
     the owner gets the owner bits whatever the ACL, and the ACL is consulted only when the mode
     has group bits. `Access` applies it as the floor's walk needs: search on the root, read and
     search on every directory from the domain to the file's parent, read on the file; a domain
     is refused (`EACCES`) when the caller cannot open it, as the floor's `open()` is.
2. `bench/compare-mcp/sqlfollow.py` (new): the daemons, through `ctypes` for `fanotify_init`,
   `fanotify_mark`, `open_by_handle_at`, `inotify_init1` and `inotify_add_watch`.
   - `sql-root` follower (root): `fanotify_init(FAN_CLASS_NOTIF | FAN_REPORT_DFID_NAME)`,
     `fanotify_mark(FAN_MARK_FILESYSTEM)` on the lower with `FAN_ATTRIB`, `FAN_CREATE`,
     `FAN_DELETE`, `FAN_MOVED_FROM`, `FAN_MOVED_TO` and `FAN_ONDIR`; the mark is placed before the
     initial scan. A directory handle is turned into a path with `open_by_handle_at` and
     `/proc/self/fd`, cached until a directory moves or goes; an event on a directory itself
     comes with the directory's own handle and no name (`fanotify_alloc_event()`), and means
     "look at that directory". It stores mode, owner, group and the raw ACL of every directory
     and file; `meta.gen` grows when a directory row changes.
   - `sql-root` broker (root): a Unix socket (`0666` in a `0755` directory; the index itself in
     a `0700` directory, since it is a copy of every permission); the caller's uid and gid from
     `SO_PEERCRED`, its groups from `/proc/<pid>/status` for every request; one forked process
     per connection, each with its own read connection; directories reloaded only when
     `meta.gen` changed, read in the same transaction as the files.
   - `sql-user` follower (one per user, as that user): inotify with `udx-watch`'s mask, a watch
     added before each directory is listed; a directory is listed when the user can read and
     search it and its parent is listed, a file indexed when its parent is listed and the user
     can open it and read its attributes (what the floor and the oracle need). Its agents read
     its index directly; a domain it could not list is refused with `EACCES`.
   - Both: events are hints naming a path to look at again (journal 0092); a batch is what the
     queue holds when the follower wakes, in one transaction; a queue overflow means a full
     rescan, counted.
   - `start()` and `Daemon.stop()`: the harness starts the daemons as root after the tree is in
     place and before the gate, waits for each to say it finished its initial scan, and stops
     them with `SIGTERM` after the load; each writes its counters, collected in `backend.json`.
3. `backends.py`: the clients `SqlRoot` (one broker connection per process; the request carries
   no identity) and `SqlUser`, and `configure(state)`. `harness.py`: the two systems, `--state`
   (a new directory, on another filesystem than the lower, or the root follower would see its
   own writes), the daemons' start and stop, their pids given to the collector, `backend.json`,
   and the plan's description. `collector.py`: a role named `daemon-*` is sampled with its
   descendants (the broker's per-connection children; reaped children through `cutime` and
   `cstime`). `guest-smoke.sh`: `--state /tmp/c/state-SYSTEM` for the SQL systems, the guest's
   `/tmp` file system type in the log. `judge.py`, `agents.py`, `mutator.py`, `workload.py`
   and `overlay.py` unchanged.
4. `test_harness.py`: 9 new tests (23 in all, 14 before): the rule against cases (mode bits,
   named-user deny and grant, mask, the group-bits shortcut) and against an independent model
   on every file of the realistic overlay for all 8 users; every query shape (Q1, Q2, Q3 with
   its order, Q4 scoped, Q5 paged at 7 per page) against a reference computed from the
   manifest, `matches()` and the model, for four users in every domain, refusals included; a
   check that without the rule the answers differ; prefix bounds; `meta.gen`; the parsing of
   fanotify records (`DFID_NAME` and `DFID`) and inotify events; and, on Linux only,
   unprivileged, the per-user follower on a scratch tree (a file made unreadable, a directory
   made unlistable and listable again, a create).
5. `bench/compare-mcp/README.md`; `bench/results/2026-12-28-macmini-compare-mcp-sql-smoke/` (the
   six judgements, the four `backend.json`, a README) and its line in `bench/results/README.md`;
   `docs/references.md` §119; `CHANGELOG.md`; `ROADMAP.md` (E15's state, in its two places);
   this journal and its index line.

## Decisions where the ADR leaves the choice open

Each can be changed before the first measured number (§6 forbids changing §1, §4 or §10 after
it, not these); every one is a configuration choice the competitors' review (§6) may revisit.

1. **Python with `sqlite3` and `ctypes`, not a C extension of `udx`.** §6 (a) says the back end
   extends `udx`; its design is reused (events as hints, watch before list, overflow means a
   full pass, its inotify mask), not its C code. The harness's agents, floor and MoobFS client
   are Python too, so every engine is driven through the same interpreter; the C engine-level
   client of §2.3 remains open for all systems. A daemon written in Python is slower than one in
   C would be, which handicaps `sql-root`'s broker in latency and CPU; the review must see
   this (a C or Rust broker is the obvious alternative a reviewer may ask for).
2. **No settling delay** in the followers (`udx-watch` waits 10 ms by default): a batch is what
   the queue holds on wake-up. Shorter windows, more commits; the direction that favours the
   competitor on freshness.
3. **The indexes off the lower's file system** (`--state`; in the guest, `/tmp`, an overlayfs).
   On the same ext4 disk the filesystem mark would report every write of the index to the
   follower itself. Not on the virtual disk, so the index's writes cost less than the lower's;
   again the competitor's favour.
4. **The broker reads the groups for every request**, as E10's `fuse_req_getgroups()` does,
   not once per connection: correct if membership changes (§3's `gpasswd`, between
   repetitions), at the cost of one `/proc` read per request. A pid reused between connect and
   request would give another process's groups; not possible in the harness (the agents live
   for the whole run), and named for the review.
5. **One broker process per connection** (each agent and prober keeps one connection), rather
   than threads behind Python's global interpreter lock; per-connection read connections, as
   SQLite's WAL allows any number of readers beside one writer.
6. **The rule mirrors the floor's walk, not a stricter one**: search on the root, read and
   search on each directory from the domain down, read on the file; the domain needs read (and
   search on the root) to be opened. These are what the floor's `open()`, `scandir()` and
   `getxattr()` need and what the oracle asks; they differ from "search only on the ancestors"
   for a directory that is searchable and not readable (the realistic overlay's `0711`
   subdirectory), where the floor, the oracle and both SQL back ends all leave the files out.
7. **`sql-user`'s refusal**: a domain its follower could not list is refused with `EACCES`
   (the gate compares refusals); its follower knows nothing of other users' files, so it cannot
   tell a forbidden domain from an absent one, and need not.
8. **Default queue limits.** fanotify's queue (16 384 events) and inotify's limits as the guest
   has them (`max_queued_events` 16 384, `max_user_watches` 53 248), recorded in `backend.json`;
   `max_user_watches` is raised only if lower than one watch per directory per user. No
   `FAN_UNLIMITED_QUEUE`, so overflows can occur and are counted, as §6 (a) asks.
9. **A guest kernel with fanotify.** The guest config of `bench/agent-trials/` has
   `# CONFIG_FANOTIFY is not set`; the smoke used a copy of that 7.3.4 tree on the test host
   with `CONFIG_FANOTIFY=y` (`scripts/config --enable FANOTIFY`, `make olddefconfig`), built in
   `~/cmp-sql`; the original tree, used by other sessions, was not touched. Whether
   `bench/agent-trials/guest.config` should gain the option, or the harness its own fragment
   and build script, is left to the maintainer (below).

## Tests run

All on 2026-12-28.

- **Offline, on this Mac** (no installation; the system's Python and SQLite):
  `python3 -I bench/compare-mcp/test_harness.py`, 23 tests, **passed**, 1 skipped (the Linux
  follower test). `harness.py run --system sql-root|sql-user --scale S1 --gen <gen> --dry-run`
  printed the plan with the back end's line and wrote nothing.
- **On the test host** (Linux 6.12.111, Debian 13, Python 3.13.5, SQLite 3.46.1, as an
  unprivileged user): the same tests at `534b4ae7` (22 then; the 23rd, which only adds a check
  on data already tested, came after), **passed**, none skipped: the per-user follower's
  inotify test ran.
- **Smoke in a guest** (virtme-ng, Linux 7.3.4-virtme with `CONFIG_FANOTIFY=y`, 4 vCPUs, 6 GB, a
  fresh ext4 disk, CPUs 0–3 of the host under the shared VM lock; harness at `534b4ae7`),
  `CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3 --overlay contract"`, then
  the same with `--overlay realistic`; S1, seed 1, one repetition per system, 20 mutations at
  1/s; the gate's default (stop for contract, report for realistic). Both guests ran at the
  first attempt: 13:29–13:31 and 13:31–13:33 Brasília time. No `BUG:`, `WARNING:`, `Oops` or
  Python traceback in either guest log. Exploratory
  (`bench/results/2026-12-28-macmini-compare-mcp-sql-smoke/`):

  | Contract series | floor | sql-root | sql-user |
  | --- | --- | --- | --- |
  | gate differences (308 queries × 8 users) | — | **0** | **0** |
  | calls / probes | 1 831 / 39 107 | 1 831 / 202 352 | 1 831 / 405 265 |
  | leaks / misses | 0 / 0 | 0 / 0 | 0 / 0 |
  | revocation events, longest window | 89, 0 µs | 89, 5 437 µs (one event) | 89, 0 µs |
  | grant events, censored at 3 s | 34, 0 | 34, 0 | 34, 0 |
  | first probe after the return, median (revocation / grant) | 22 / 12 ms | 7.6 / 8.8 ms | 3.2 / 2.6 ms |
  | Q1 latency from schedule p50 / p95 (µs) | 3 904 / 21 846 | 1 536 / 12 139 | 351 / 638 |
  | Q4 service time p50 (µs) | 98 | 920 | 111 |
  | agents' CPU per answered call | 1.87 ms | 0.29 ms | 0.24 ms |
  | daemons' CPU / peak PSS | — | broker 56.9 s / 34 MB; follower 0.02 s / 4.4 MB | 0.00–0.02 s / 3.2–3.3 MB each |
  | follower counters | — | initial scan 1 261 paths in 0.16 s; 24 events, 22 batches, 0 overflows | scan 0.03–0.09 s, 66–131 watches per user; 24–28 events each, 0 overflows |

  | Realistic series | floor | sql-root | sql-user |
  | --- | --- | --- | --- |
  | gate differences | — | **0** | **0** |
  | calls / probes | 1 831 / 38 301 | 1 831 / 194 573 | 1 831 / 451 710 |
  | leaks / misses | 0 / 0 | 0 / 0 | 0 / 0 |
  | revocation events, longest window | 104, 0 µs | 104, 6 311 µs (one event) | 104, 0 µs |
  | grant events, censored | 58, 0 | 58, 0 | 58, 0 |
  | Q1 latency from schedule p50 / p95 (µs) | 4 177 / 29 942 | 1 564 / 13 947 | 361 / 791 |

  What the smoke shows about the harness and the back ends: both SQL back ends answer every
  user's Q1–Q5 on the unchanged tree exactly as the floor does, in both series (the gate), and
  ran the load with no leak and no miss. The realistic series, whose mixed owners, modes and
  ACLs the phase 1 smoke found MoobFS's homogeneity rule to leave out, is answered completely by
  both, since the broker and the per-user follower check each file. `sql-root` showed one
  non-zero revocation window per series, each a `chmod` of a file to `0600` whose first probe,
  5.4 and 6.3 ms after the call returned, still named the file: the follower had not yet
  applied the event; this is the delay §4's window exists to measure, here on 4 vCPUs shared
  with 8 probers polling every millisecond, and a window is bounded below by the first probe's
  delay (2.6 to 9 ms here), so shorter ones are not seen. `sql-user`'s revocations reached the
  index before its first probe. The broker's CPU (56.9 s in about 23 s of load and drain) is
  mostly the probers' 1 ms loop served through it. None of these numbers is a comparison: one
  repetition, S1, a guest, no held CPU frequency, Python daemons; and MoobFS did not run in
  these guests.

## Errors found and fixed

None on the test host or in the guests: the first guest run of each series passed. Offline,
the first version of the independent permission model in the tests used the overlay's nominal
mode for files with an ACL; the kernel stores the mask in the mode's group bits (so a `0600`
file with `u:X:r--` is `0640`), which the model now applies.

## Limitations

- No MCP level (§12.4's common server inside the harness is still phase 1's open item) and no C
  engine client: like phase 1, only the engine level in Python.
- The broker and followers are Python; their latency and CPU are not what a C daemon would
  show (decision 1).
- Directory renames are handled by the root follower (its handle cache is cleared) but not
  exercised (the mutator renames files only); the per-user follower's watch-to-path table does
  not follow a renamed directory.
- The resolution of the windows is the probers' notification delay (phase 1's limitation),
  2.6 to 24 ms here.
- Daemon CPU includes serving the probers; the judge's "agents' CPU per answered call" does not
  include the daemons, which the summary's per-role CPU shows separately. The judge was not
  changed.
- `ns5` not exercised with 4 agents; no S3 or S6; no overflow happened, so the rescan path ran
  only in the offline tests' logic, not under a real overflow; no "behind the system" series
  (for these back ends it is the same series, ADR-0061 §3).
- Surfaces left as they are on purpose: `docs/comparisons.md` and the site's comparisons page
  (both languages) state that phase 1 started and that nothing has been measured, which stays
  true; they change when a phase merges or the campaign runs, at the coordinating session's
  choice. ADR-0061 needs no note: phase 2 follows §6 (a) as written.

## Next step

For the maintainer: the decisions above, in particular 1 (Python daemons, to be named in the
competitors' review) and 9 (where the fanotify option of the guest kernel lives). Then, after
pull request 274 merges: rebase this branch on `main`, rerun the offline tests and one guest
smoke, and open its pull request; then S3 and S6 in both series, after phase 1's calibration
step.
