# 0389 — Phase 3 of the comparison harness: `fuse-kernel` and `fuse-user`, E10's opponent wired in, exploratory before E10's outside review

Started: 2026-12-28, 12:56 Brasília time. Ended: 2026-12-28, 13:28 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Status: **phase 3 done on a branch, not pushed; exploratory, before
E10's outside review of the FUSE opponent.** Branch `claudiofp/compare-phase3-fuse`, stacked on
`claudiofp/compare-harness-phase1` (pull request 274) at `931d6032`. Written by Claude Code (an AI
assistant, a subagent of the maintainer's session); no human reviewed the code or this record yet.
Estimated effort of phase 3 (ADR-0061 §9): S (hours). Recorded: calendar time of one session,
about 32 minutes (12:56 to 13:28), of which about 10 minutes waiting for the host's shared VM
lock; that is calendar time, not effort.

## Goal

Phase 3 of ADR-0061 §9: the systems `fuse-kernel` and `fuse-user` of §5 and §6 (b), E10's FUSE
opponent `bench/e10/e10fs` unchanged, in the harness of phase 1 (journal 0379); offline tests;
an exploratory smoke at S1 in a guest, contract and realistic series, with the correctness gate.
By the maintainer's decision recorded in ADR-0061 §12.2, this phase runs before E10's outside
review of the opponent (`docs/e10-fuse-comparison-plan.md` §8, step 2); **its results are
exploratory until that review**, and none of them is a measured comparison. No measured
campaign, no public claim, no change to `layer/`, the UAPI or `python/src`.

## Changes

1. `bench/compare-mcp/e10chan.py` (new): E10's query channel (`bench/e10/e10.h`) in Python:
   `struct e10_req` packed with the standard library, the one-trip channel's attribute name (a
   port of `e10_req_encode()`), the answer's parser, and a `Channel` on the control file
   `.e10q` with the two-trip (`pwrite`, `pread`) and one-trip (`fgetxattr`, with the same
   two-trip fallbacks as `bench/e10/e10-query.c`) channels.
2. `bench/compare-mcp/backends.py`: `FuseKernel` and `FuseUser` behind phase 1's `query()`;
   every back end now says where its user sees the tree (`tree`), which `agents.py` uses for Q6
   and R (`fuse-user`: the user's own mount).
3. `bench/compare-mcp/fusesys.py` (new): starts and stops the opponent as root in the guest;
   E10's configurations `furing-kernel` and `fuser-uring` (E10 plan §3.3).
4. `bench/compare-mcp/harness.py`: `--system fuse-kernel|fuse-user`, `--e10fs`,
   `--fuse-channel rw|xattr`, `--fuse-transport uring|dev`; the daemons' processes join the
   collector; `run.json` records the channel, transport, `fuse.enable_uring`, each daemon's
   start lines, thread count and the libfuse the loader mapped; `--dry-run` describes the
   daemons.
5. `bench/compare-mcp/test_harness.py`: five new offline tests (19 in all): the request's layout
   against the library's ctypes mirror of the UAPI, the one-trip name, the answer, the name
   against `e10_req_encode()` compiled from `e10.h` itself (Linux only), and the client's
   offset pages, scope filter and 4 096-result limit; the dry run of both systems.
6. `host-smoke.sh` and `guest-smoke.sh`: `E10FS` and `LIBFUSE_LIB` copy the opponent into the
   run directory; the guest copies it where every test user can run it, turns on
   `fuse.enable_uring` and passes `--e10fs` to the FUSE systems.
7. `bench/compare-mcp/README.md`, `bench/results/2026-12-28-macmini-compare-mcp-fuse-smoke/`,
   `docs/references.md` §120, `CHANGELOG.md`, this journal and its index line.

## Decisions where the ADR leaves the choice open

Each can be changed before the first measured number; each is a candidate for the outside
review of the opponent.

1. **The opponent is not modified.** It has no cursor and no scope, so the harness's client does
   what an MCP server over it would do: Q5 pages by offset (each page asks for offset + page
   results and keeps the last page, as the floor's cursor does), Q4 asks the whole domain and
   keeps the names below the scope. An answer that needs more than 4 096 results (the
   opponent's limit, `MOOB_QUERY_MAX_LIMIT`) fails with `E2BIG` instead of being cut; at S1 and
   S3 no answer comes near it, at S6 a domain holds about 7 500 files, so Q4 and Q5 can reach it
   (open item below). Adding a cursor or a scope to `e10fs` would change the reviewed opponent,
   which ADR-0061 §6 (b) keeps "unchanged".
2. **The query channel**: two trips by default, as E10; the one-trip channel is selectable.
   §6 (b) asks for "E10's best per shape", which only a measurement chooses; the campaign runs
   both.
3. **The one-trip channel calls `fgetxattr` through ctypes** with one 64 KiB buffer, as
   `e10-query` does; Python's `os.getxattr()` tries 128 bytes first and would send each query
   twice.
4. **`fuse-user` is mounted the way `fusermount3` mounts.** The guest's root file system is the
   host's, which has libfuse's library but not the `fuse3` package and its setuid
   `fusermount3`, and nothing is installed on the host. As root, `fusesys.py` opens
   `/dev/fuse`, mounts it on `<mount>/uN` with `fd=N,rootmode=40000,user_id=U,group_id=G,
   default_permissions` and `MS_NOSUID | MS_NODEV` (what `util/fusermount.c` does, no
   `allow_other`), and starts `e10fs` as the user with its groups and the mount point
   `/dev/fd/N`, which libfuse takes as an already mounted channel. The daemon runs without root
   or capabilities, as under `fusermount3`; the mount itself is privileged in both cases.
5. **`fuse-user`'s mutations are applied on the lower directory**, behind the daemons. §3 says
   "through the system under test", but no per-user daemon can apply root's operations (`chown`,
   changes to other users' files), and a change made through one user's daemon is not seen by
   the others' anyway; so this system's main series equals its behind-the-system series.
   Alternative for the maintainer: route each operation through its file owner's daemon where
   the owner may make it, and only the rest on the lower.
6. **The FUSE build stays in the host's own directory**: libfuse 3.18.3 by
   `bench/e10/libfuse-build.sh` (SHA-256 checked; meson and ninja in a virtual environment there;
   libnuma's headers extracted from Debian's `libnuma-dev` 2.0.19-1 with `dpkg -x`, since
   libfuse builds io_uring only with libnuma), then `bench/e10/build.sh` with
   `PKG_CONFIG_LIBDIR` naming that directory. The guest kernel is the 7.3.4 of
   `bench/agent-trials/kernel-build.sh`, whose configuration has `FUSE_FS`, `FUSE_PASSTHROUGH`
   and `FUSE_IO_URING`; the E10 plan's own bench kernel (a 7.3.y on the bench host) was not
   built for this smoke.

## Tests run

All on 2026-12-28.

- **Offline, on this Mac**: `python3 -I bench/compare-mcp/test_harness.py`, 19 tests, passed
  (one skipped: the comparison with `e10.h` compiled needs Linux headers). `make lint` passed;
  `git diff --check` clean.
- **On the test host** (Linux 6.12.111, Debian 13): the same 19 tests, **passed, none skipped**:
  the Python encoder gives the same attribute name and `sizeof(struct e10_req)` (4 920) as the
  header compiled with the host's `cc`. libfuse 3.18.3 built with io_uring
  (`E10_LIBFUSE_OK version=3.18.3 io_uring=yes`; the first attempt failed on `numa.h` until
  `numa.pc` named the extracted headers); `bench/e10/build.sh` gave `E10_BUILD_OK
  libfuse=3.18.3`.
- **Smoke in a guest** (virtme-ng, Linux 7.3.4-virtme, 4 vCPUs, 6 GB, a fresh ext4 disk; CPUs
  0–3 of the host under the shared VM lock; branch at `8bcc5dc6`),
  `CMCP_ARGS="--agents 4 --rate 20 --duration 20 --probe-window-s 3 --overlay contract"` then
  `--overlay realistic`, S1, seed 1, one repetition per system and series, 20 mutations at 1/s,
  two-trip channel. Guest runs 13:19:46–13:21:47 and 13:21:47–13:23:26 Brasília time, both
  `rc=0`. In every run the opponent started with `fuse.enable_uring=Y`, `uring_requested=1`,
  `posix_acl=1` and, for `fuse-kernel`, `passthrough=1`; each daemon had 6 threads and mapped
  the pinned `libfuse3.so.3.18.3`. That io_uring carried the requests is inferred from these
  (libfuse starts one queue thread per CPU), not observed directly. No `BUG:`, `WARNING:` or
  `Oops` in the guest logs. Exploratory, before E10's outside review
  (`bench/results/2026-12-28-macmini-compare-mcp-fuse-smoke/`):

  | | contract `fuse-kernel` | contract `fuse-user` | realistic `fuse-kernel` | realistic `fuse-user` |
  | --- | --- | --- | --- | --- |
  | gate differences (308 queries × 8 users) | 0 | 0 | 0 | 0 |
  | calls / probes | 1 831 / 75 740 | 1 831 / 235 281 | 1 831 / 78 174 | 1 831 / 236 624 |
  | leaks | 0 | 0 | 0 | 0 |
  | misses (call × file) | 0 | 13, all after a change | 0 | 6, all after a change |
  | revocations, longest window | 89, 0 µs | 89, 0 µs | 104, 0 µs | 104, 0 µs |
  | grants, censored at 3 s | 34, 0 | 34, 25 | 58, 0 | 58, 17 |
  | freshness events, censored at 3 s | 32, 0 | 32, 32 | 16, 0 | 16, 16 |
  | Q1 latency from schedule p50 / p95 (µs) | 2 547 / 12 603 | 2 559 / 13 801 | 2 534 / 10 410 | 2 071 / 11 542 |
  | Q6 latency from schedule p50 (µs) | 10 299 | 25 291 | 9 189 | 23 820 |
  | daemons' CPU in the run | 15.8 s (one) | 2.2–3.2 s each (eight) | 15.8 s (one) | 2.6–3.2 s each (eight) |

  What the smoke shows about the harness: both systems ran through the gate, the load, the
  mutator, the probers and the judge. `fuse-kernel`, whose mutations pass through the daemon,
  had no leak, no miss and no censored window. `fuse-user` had no leak; its misses and censored
  grants and freshness events are what E10's hypothesis H5 predicts for a per-user daemon (an
  index that does not see the other users' changes): the contract series' 13 misses are one
  file the mutator created in `ns7` after the daemons built their index; the realistic series'
  6 are such a file (2) and a file renamed into `u1`'s private domain `ns0` (4); and every
  `setattr` stayed invisible until the window ended; its revocations are seen at once because it checks every result
  against the lower as its user. In the realistic series the opponent's gate found **no
  difference from the floor**, where phase 1's smoke of `moobfs` found 320 (journal 0379):
  `e10fs` checks every entry that fails the homogeneity rule on its own instead of leaving it
  out, which is the gap ADR-0063 (proposed) is about. Those runs are not comparable as numbers
  (other guest boots, one repetition), but the difference in the gate is categorical, not a
  timing, and the realistic series of the campaign would report it as rows MoobFS loses (§1).
  The daemon of `fuse-kernel` exited with status 1 after the harness's `SIGTERM`: libfuse stores
  the signal as its loop's error (`lib/fuse_signals.c`) and `e10fs` exits 1 for any error; the
  harness now logs it as an end by `SIGTERM` (a log message only, committed after the smoke;
  the 19 offline tests passed again at the final commit, on this Mac and on the test host).

## Limitations

- **Exploratory, before E10's outside review**: the opponent's configuration has not been
  reviewed by anyone outside the project; the results become definitive only after that review
  (ADR-0061 §12.2), and the campaign (phase 5) has not run.
- One repetition, S1, a guest, CPU frequency not held, the probers sharing 4 vCPUs with the
  agents and daemons; no number is a comparison, and none is compared here with phase 1's.
- The client's offset pages make Q5 cost more per page than a cursor would, and the 4 096-result
  limit leaves Q4 and Q5 at S6 failing with `E2BIG` where a domain's answer is larger.
- Engine level only, as phase 1: no C client, no MCP level; Q4 and Q5 are what the harness's
  client does around the opponent, which the MCP level will have to do too.
- The guest kernel is the agent trials' 7.3.4, not a kernel built for E10; the one-trip channel
  and `/dev/fuse` transport were not run in the smoke (both are options, tested offline only for
  their encodings).
- `fuse-user`'s mutations go behind the daemons (decision 5), so its main series has no
  through-the-system counterpart yet.

## Public surfaces

Left as they are on purpose: `ROADMAP.md` (E15), `docs/comparisons.md` and the site's comparisons
page say what phase 1 did; this branch is stacked on the unmerged phase 1 and other branches of
the same track (phases 2 and 4) are open in parallel, so the coordinating session updates those
surfaces once, when the branches merge. No published claim changes: nothing here is a measured
result.

## Next step

The outside review of the opponent (E10 plan §8, step 2), now with the harness's use of it as
part of what is reviewed (decisions 1, 4 and 5); the maintainer's choice on decision 5; then S3
in both series, both channels, and an answer to the 4 096-result limit before S6 (a cursor in the
opponent, after the review, or a client that splits the query). The phase-1 open items (the MCP
level, the calibration step, a lower notification delay) apply to these systems too.

## Dated note, 2026-12-29: rebased on phase 2

Started 15:59, ended 16:14 Brasília time (calendar time of one subagent session of Claude Code,
an AI assistant, about 5 minutes of it waiting for the guest; not effort). Phase 2 (journal 0388,
pull request 278) entered `main` first, so this branch was rebased on `origin/main` at `29468757`
(old head `7b94b3ab`, kept locally as `backup/p3-before-rebase`). Its six commits kept their
messages; the conflicts were resolved by keeping both phases:

- `backends.py`: the docstring lists `sql-root`, `sql-user`, `fuse-kernel` and `fuse-user`; both
  class sections stay (`STATE`, `configure`, `SqlRoot`, `SqlUser`; `FUSE`, `FuseKernel`,
  `FuseUser`); `SYSTEMS` has the six systems, and `SQL_SYSTEMS` and `FUSE_SYSTEMS` both remain.
- `harness.py`: docstring for phases 1, 2 and 3 with every option; `--system` takes floor,
  moobfs, `SQL_SYSTEMS` and `FUSE_SYSTEMS`; `--state` is required for the SQL systems, `--mount`
  for moobfs and the FUSE systems (the SQL systems read the lower, as in phase 2), `--e10fs` for
  the FUSE systems; `sqlfollow` is imported only for the SQL systems, `e10chan` always, as phase
  3 did; the SQL `daemon` and the FUSE `daemons` live side by side, each started, described and
  stopped as its phase did (`backend.json` for SQL); `_load()` takes `extra_pids`, `daemons` and
  `fuse_info`.
- `guest-smoke.sh`: `--state` for `sql-*` and `--e10fs` for `fuse-*`, both passed.
- `README.md` (phases 1, 2 and 3, every file), `docs/history/README.md` and
  `docs/references.md` (§119 then §120): both sides kept.

A semantic conflict that no textual merge showed: phase 3's `agents.run_agent()` reads the back
end's `tree` (where the user sees the tree), which phase 2's `SqlRoot` and `SqlUser` did not set.
The first smoke after the rebase (16:02–16:06) ran the SQL systems' gate but every agent died
with `AttributeError: 'SqlRoot' object has no attribute 'tree'` (likewise `SqlUser`), 0 calls.
Fixed in a new commit: both set `tree` to the root they are given (the lower, as before), and a
test, `BackendTree`, constructs `SqlRoot`, `SqlUser` and `Floor` against a scratch state
directory; without the fix the test fails, with it it passes.

Tests, at the fix commit `4fb5ad92`:

- This Mac: `python3 -I bench/compare-mcp/test_harness.py`, 29 tests (phase 1, 2 and 3's plus
  `BackendTree`), passed, 2 skipped (Linux only); `--dry-run` of the six systems printed each
  plan; `make lint` passed; `sh scripts/check-retired-claims.sh` gave `RETIRED_CLAIMS_OK`;
  `git diff --check origin/main HEAD` clean.
- Test host (Linux 6.12.111, Debian 13): the 29 tests passed, none skipped.
- Smoke in one guest (virtme-ng, Linux 7.3.4-virtme from phase 2's tree with `CONFIG_FANOTIFY=y`,
  which also has `FUSE_FS`, `FUSE_PASSTHROUGH` and `FUSE_IO_URING`; 4 vCPUs, 6 GB; CPUs 0–3 under
  the shared VM lock; phase 3's `e10fs` and libfuse 3.18.3 builds), S1, seed 1, contract
  series, `--agents 4 --rate 20 --duration 20 --probe-window-s 3`, one repetition, all six
  systems; guest 16:07–16:11 Brasília time, every step `rc=0`, `enable_uring=Y`, no traceback,
  no `BUG:`, `WARNING:` or `Oops`. Every system's gate: 308 queries x 8 users, 0 differences
  from the floor. Each system: 1 831 calls (1 692 answered, 138 `EACCES`, 1 with no target, the
  same for all six), 20 mutations without error, 0 leaks. Misses (all after a change): floor 0,
  moobfs 39, sql-root 0, sql-user 0, fuse-kernel 0, fuse-user 13. Exploratory, one repetition;
  the judgements were not copied into `bench/results/` (phases 2 and 3 keep their own smokes
  there).

Not done here: the public surfaces this journal leaves to the coordinating session (above) are
still as they were.
