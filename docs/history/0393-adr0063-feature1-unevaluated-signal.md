# 0393 — ADR-0063 feature 1: a reply bit for files no answer evaluated, and the clients that act on it

Started: 2026-12-29, 18:02 Brasília time. Ended: 2026-12-29, 20:25 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **done on a local branch** (`claudiofp/adr0063-feature1`,
on top of `claudiofp/query-check-errors` at `44c87c73`, the branch of pull request 283, because
both change `layer/index.c`); not pushed, no pull request. Written by Claude Code (an AI
assistant, a subagent of the maintainer's coordinating session); no person reviewed the change
yet. Estimated effort (ADR-0063 §6): M in the kernel and S in user space. Recorded: calendar time
of one session, about 4 h 25 min (18:02–20:25), which is also the agent's labor time, most of it waiting for the test
host's VM runs; it does not include the maintainer's review.

## Goal

Issue [#272](https://github.com/studiomoob/llmoobfs/issues/272), roadmap E16. The homogeneity rule
leaves every file that fails it out of every `QUERY2`, `QUERY2_BATCH` and `QUERY3` answer, and
nothing tells the caller (ADR-0063 §1: the first harness smoke had 16 767 call × file misses on a
multi-user tree, with no leak). The maintainer accepted ADR-0063 on 2026-12-29: option B first, as
feature 1 (a one-bit "files not evaluated for you" signal, O(1)), and option C (partitions by
permission signature) only later, after feature 1's evidence. This journal implements feature 1
as the ADR specifies, under ADR-0042 decision 3 (one kernel feature at a time, each with an
accepted ADR). Option C is not touched.

## Decisions

Taken as the ADR wrote them (§4 B, "names are proposals"; the names were kept):

- **Request flag** `MOOB_QUERY2_F_REPORT`, bit 1 of `flags` (`base.flags` in `QUERY3`), per
  request in a batch, combinable with `MOOB_QUERY2_F_SCOPED`.
- **Reply** in `out_flags`, the former `reserved[0]` of `struct moob_query2`, bit
  `MOOB_QUERY2_OUT_UNEVALUATED`; still zero on input (`EINVAL` otherwise), as the reserved field
  was. `reserved` keeps three elements. Size, offsets, command numbers and versions unchanged.
- **`GET_INFO`** flag `MOOB_FLAG_QUERY_REPORT` (0x100), set where `MOOB_FLAG_QUERY_SCOPED` is.
- **Cost.** A per-domain count of the records in the heterogeneous partition
  (`struct moobl_domain.hetero`), kept where a record's partition changes and where a record is
  freed, beside the mount-wide `hetero_count`; one read per call. No lock added, none held
  longer, no per-file work in the query path.
- **The cursor digest does not cover the flag** (ADR: "the results are the same"); a cursor
  continues across it.

Details the ADR left open, decided conservatively here **for the maintainer to confirm**:

1. **When the count is read.** Before `query_run()` and again after it, the bit set if either
   was nonzero: `query_run()` may yield `query_sem` and the index lock between chunks, so a file
   that left the heterogeneous partition during the scan may have been passed over. Reading
   only at the end could miss it. A file that goes heterogeneous and back entirely within one
   call is not covered (as any change during a call, spec §4.2's timing contract).
2. **Files placed in no domain** (could not be placed, kept moving, above every domain, deeper
   than 64 components) count in the outside part's record and set no domain's bit. Setting
   every domain's bit for them would turn the bit into a mount-wide activity channel (other
   users' domains), wider than the one-bit-per-domain channel the ADR accepted; ADR-0063 §8
   keeps them as today.
3. **Scope.** The bit is the domain's, also for a scoped request: it may be set when no such
   file lies below the scope (a per-scope count would need a per-file walk or per-directory
   counts, which the ADR does not ask for).
4. **Fallback.** A domain in fallback reports the same bit: its heterogeneous partition is not
   scanned either; files that its per-result checks refuse are not counted (the caller cannot
   read them, so the answer did not miss them).
5. **Source compatibility.** Renaming `reserved[0]` breaks source code that named
   `reserved[3]` (now out of bounds; the project's own `tests/query.c` did, and now names
   `reserved[2]`); binary layout is unchanged. Kept, as the ADR proposed the rename; the
   alternative (a union keeping `reserved[4]`) was judged heavier for a UAPI header.
6. **Python library.** `Domain(unevaluated="report")` is the default: it sends the flag, keeps
   the kernel's answer and sets `last_unevaluated`. `"walk"` answers a reported query from a walk
   of the directory **as the caller** (a new `rule=False` mode of `moobfs.scan`: every file and
   directory the caller can open for reading, through directories it can open, on the domain's
   filesystem, a file with several names once, under its first name in byte order), not from
   the rule-applying scan, which leaves the same files out. `"ignore"` sends nothing. An older
   module is detected by `EINVAL` with the flag followed by success without it, once per
   `Domain` (the pattern of `XFS_BULK_IREQ_*`, references §124). `find()` does not set the flag
   (its answers combine several calls; `last_unevaluated` stays `None`). A `Scope` reports but
   never walks (a walk is not the kernel's scoped answer; ADR-0054's "never wider" rule).
7. **MCP server.** `query`'s reply gains `"unevaluated"` (true, false or null) and, when true
   and not completed, a `"note"` for the agent; `--complete` makes it answer such a query from
   the caller's walk (`Domain(unevaluated="walk")`). Refused with `--scope`.
8. **C tool.** ADR-0063 does not name it; `moobfs query` and `moobfs info` are unchanged.

## Changes

- `include/moobfs_ioctl.h`: `MOOB_FLAG_QUERY_REPORT`, `MOOB_QUERY2_F_REPORT`,
  `MOOB_QUERY2_OUT_UNEVALUATED`, `out_flags` and `reserved[3]` in `struct moob_query2`.
- `layer/moobl.h`: `u32 hetero` in `struct moobl_domain`.
- `layer/index.c`: `part_hetero()`; the count kept in `rec_set_partition()` and
  `inode_rec_put_if_empty()`; a `WARN_ON_ONCE` in `domain_drop()` that the count is zero once
  the domain is empty; `domain_unevaluated()`; `query2_validate()` accepts the flag and refuses
  `out_flags` on input; `query2_exec()` sets the bit; `do_get_info()` sets the feature flag.
- Tests: `tests/report.c` (new) and the suite step `queryreport` (`vm/suite.sh`,
  `vm/build-tests.sh`); `tests/query.c`, `tests/proj.c` (`out_flags` on input is `EINVAL`;
  `reserved[2]`); `tests/scoped.c` and `tests/query.c` used bit 0x2 as their unknown flag and
  now use 0x4; `python/tests/test_report.py` (new, offline: a fake ioctl), `test_scope.py` (the
  flag is expected beside `MOOB_QUERY2_F_SCOPED`), `test_linux.py` (the caller's walk on a plain
  directory), `python/tests/report_mounted.py` (new, run by step `pylib`).
- `python/src/moobfs/`: `_uapi.py`, `query.py` (`report`, `seen`, `ReportUnsupported`),
  `scan.py` (`rule=False`), `domain.py` (`unevaluated`, `last_unevaluated`, `report`),
  `scope.py`, `mcp.py` (`"unevaluated"`, `"note"`, `--complete`).
- Documentation: `docs/spec-query-v2.md` §4.8 (new) and dated notes in §3 and §4.7;
  `docs/compatibility.md` §3; `docs/client-contract.md` §3 (dated note);
  `docs/when-not-to-use.md` §3 (ADR-0063 option D's documentation, which §6 puts in this
  batch); `python/README.md`; `docs/requirements/requirements.yaml` (REQ-QUERY-005);
  `docs/testing.md` (`QUERYREPORT_PASS`); `docs/references.md` §124; `ROADMAP.md` (E16 and the
  summary line); README rows (English and Portuguese); `CHANGELOG.md`; this journal and its
  index line. ADR-0063 itself is not edited here: its status line is the subject of the separate
  acceptance pull request.

## The step `queryreport`

On ext4, btrfs and XFS, through `tests/report.c`, with a root-owned `0755` domain `dom`
(`f0`..`f5`, `sub/s0`, `0644`, `kind=note`; `f1` also `secret=xyz`), a domain `dom2` and a team
domain `team` (`root:1001 0750`, two files of uid 1002, group 1001, `0640`), written on the lower
before the mount:

1. `GET_INFO` sets the flag; 19 cases: `out_flags` set on input (with and without the flag, in
   `QUERY2`, `QUERY3` and one request of a batch, which writes nothing back), a reserved field,
   an unknown bit alone and with the flag (`EINVAL`), the flag on the mount root (`ENOTTY`), an
   unflagged reply's `out_flags` 0, a batch flagging one request of two, a cursor continuing
   from a flagged page to an unflagged one and back;
2. the bit in `QUERY2`, the flagged request of a `QUERY2_BATCH` and `QUERY3`, as uid 1001 and as
   root, flagged and scoped (`dom/sub`), clear while every file passes, set while one does not,
   for each way in and out: `chmod 600` and back, `setfacl -m u:1002:r` and `setfacl -b`,
   `chown 1002:1002` with `0640` and then `0644`, a second hard link (removed, then a `chmod`),
   a rename into `dom2` (`dom` clears, `dom2` sets, a `chmod 644` there clears it), `unlink`,
   and the removal of the file's typed attribute; the unflagged request of each batch replies 0;
   unflagged requests give the same results; the failing file is in neither uid 1001's nor
   root's answer;
3. with `f1` at `0600`, uid 1001 asks `secret=xyz` (its value) and `secret=none`: identical
   replies (`out=1 count=0`);
4. the team domain: set at its first build, nothing answered;
5. `dom/sub` closed to `0750` through the layer (fallback): clear, set by a `chmod 600`, clear
   again;
6. `dom/sub` reopened, `f1` closed, the layer mounted again: set at the rebuild, cleared by a
   `chmod 644`.

## Evidence

On the test host, under the shared VM lock (`flock ~/hostvm.lock`), CPUs 0-3 (`taskset`), KVM, in
a clone of this branch under `~/adr63f1` made from bundles. Each VM run is
`MOOB_VM_KVM=1 MOOB_DEBIAN_KERNEL=<version> MOOB_ONLY="<steps>" make vm-test`; KASAN runs are
`MOOB_KASAN_KERNEL=<6.12|7.3.4> MOOB_ONLY="<steps>" vm/kasan-local.sh` (KASAN, UBSAN, lockdep,
kmemleak). Times are Brasília calendar time.

| Run | Kernel | Steps | Tree | Start–end | Result |
| --- | --- | --- | --- | --- | --- |
| dev1 | Debian 6.12.111 | `queryreport` | `b6f20f57` | 18:19–18:21 | failed at `qr-ext4-errors`: a defect of the test helper (below) |
| dev2 | Debian 6.12.111 | `queryreport` | `7214e423` | 18:27–18:28 | `QUERYREPORT_PASS` |
| positive | Debian 6.12.111 | `queryreport scopedquery checkerror permmatrix minacl ext4 btrfs xfs` | `7214e423` | 18:29–18:36 | all passed (`QUERYREPORT_PASS`, `SCOPEDQUERY_PASS`, `CHECKERROR_PASS`, `MINACL_PASS`, 72 `PERMMATRIX_PASS`, the `QUERY2_*`, `QUERY3_PROJ_PASS` and `EQUIV_PASS` of the three lowers), `MOOBFS_ONLY_PASS`, 439 s |
| positive | Debian 7.3.4 | the same | `7214e423` | 18:36–18:44 | the same markers, `MOOBFS_ONLY_PASS`, 474 s; no `WARNING` or `BUG` in the console |
| positive | Debian 6.12.122 | `queryreport` | `7214e423` | 18:44–18:45 | `QUERYREPORT_PASS` |
| negative A: `layer/` of `44c87c73` (the module before the change), tests of this branch | Debian 6.12.111 | `queryreport` | `7214e423` + old `layer/` | 18:45–18:46 | failed, as expected: `qr-ext4-info` (`GET_INFO` lacks the flag) |
| negative A | Debian 7.3.4 | `queryreport` | the same | 18:46–18:47 | failed, as expected: `qr-ext4-info` |
| negative B: the count not decreased when a record leaves the heterogeneous partition (`rec_set_partition`) | Debian 6.12.111 | `queryreport` | `7214e423` + change | 18:48–18:49 | failed, as expected: `qr-ext4-chmod-back-u-q2 (want out=0)` |
| negative C: the count not increased when a record enters it | Debian 7.3.4 | `queryreport` | `7214e423` + change | 19:28–19:29 | failed, as expected: `qr-ext4-chmod-u-q2 (want out=1)` |
| KASAN, UBSAN, lockdep | 6.12.116 | `queryreport scopedquery pylib faults fallbackfault` | `7214e423` | 18:49–19:06 | `QUERYREPORT_PASS`, `SCOPEDQUERY_PASS`, `MOOBFS_PYLIB_PASS`, `MOOBFS_PYLIB_SCOPED_PASS`, `MOOBFS_FORMS_PASS`; then failed in `python/tests/report_mounted.py`, a defect of the test (below); no kernel diagnostic |
| KASAN, UBSAN, lockdep | 7.3.4 | the same | `7214e423` | 19:06–19:27 | the same, the same failure of the test; no kernel diagnostic |
| KASAN, UBSAN, lockdep | 6.12.116 | the same | `04019b6e` | 19:29–19:52 | all passed, `MOOBFS_REPORT_PYLIB_PASS`, `FAULT_INJECTION_PASS`, `UNPRIV_FAULT_PASS`, `FALLBACK_FAULT_PASS`, `MOOBFS_KASAN_ONLY_PASS` (no kernel diagnostic), 1385 s |
| KASAN, UBSAN, lockdep | 7.3.4 | the same | `04019b6e` | 19:52–20:20 | all passed, the same markers, `MOOBFS_KASAN_ONLY_PASS` (no kernel diagnostic), 1680 s |
| `make checkpatch` | — | — | `7214e423` | 18:32 | `checkpatch.pl: OK`, spelling and const structs OK |

Locally (this Mac): `python3 -m unittest discover -s python/tests` (171 tests, 57 skipped: the
Linux-only and MCP-SDK ones), `make lint` (shellcheck, SPDX, step filter,
`check-requirements`: 52 requirements, 113 markers), `sh scripts/check-retired-claims.sh`
and `git diff --check`, all clean at the end. On the test host, before any VM: the module built
against its own 6.12.111 headers with `W=1` without a warning, and `tests/report.c`,
`tests/query.c`, `tests/proj.c` and `tests/scoped.c` with `-Wall -Wextra -Werror`.

**Found while writing the step** (18:19, first run): the helper printed `truncated=0` for the
cursor cases because it read `q.truncated` as an argument of the same `printf` that called the
ioctl, whose evaluation order is unspecified; fixed in `7214e423` (the call first). The kernel
was not at fault. The first KASAN rounds (18:49 and 19:06) failed in
`python/tests/report_mounted.py`, which passed `sub/c` to `publish()` as a file name (it takes a
name, not a path, and refused it with `ValueError` before any query); fixed in `04019b6e`
(publish in `sub/`), and the rounds were run again on that tree. The kernel was not at fault in
either: both rounds had passed `queryreport`, `scopedquery` and the existing `pylib` checks with
no kernel diagnostic.

## Maintainer's decisions (2026-12-29)

The maintainer accepted the decisions above as recorded:
- the bit is per domain, also in a scoped query;
- it is set when the counter is non-zero before or after `query_run`;
- files without a domain set no bit;
- the fallback uses the same bit;
- the cursor does not carry the flag;
- the `reserved[3]` source break stays, as the ADR proposed;
- the library reports by default (`walk` only with `Domain`, never with `Scope`), and the MCP server gains `--complete`;
- the C tool does not change.

The maintainer approved opening the pull request before a human review of the code.

## Limitations

- The bit is per domain, not per scope, and says nothing about whether the caller could read the
  files it covers; a client that walks to complete may find nothing more.
- The disclosure the ADR accepted: polling the bit tells when the first file of a domain that
  fails the rule appears or the last goes (one bit per call, a domain the caller may open).
- Files placed in no domain set no bit (decision 2).
- Not run under an inode-labelling LSM (step `pathlsm` is about path-based modules); the bit does
  not depend on the LSM, the per-result checks do.
- The harness's realistic series (ADR-0061) was not rerun with the flag; ADR-0063's measure of
  success ("0 silent misses with the flag") is still to be taken.
- `find()` does not ask; the C tool does not show the bit.
- `docs/status.md`, `docs/status.pt-BR.md` and `site/index.html` (which list the query features
  on `main`) are left unchanged on purpose until this branch merges; the README rows say "on a
  branch".
- Not run: the full `make vm-test`, the full KASAN suite (once per batch, before publication),
  fstests, CI.

## Note (2026-12-30, CI of pull request 286)

The job "Tools and sanitizers" (`make pylib-test`) failed on pull request 286 with two Linux-only
tests that the offline run on macOS skips, both errors in the tests added by this branch, not in
the library:

- `test_linux.Plain.test_caller_walk` made the domain 0755 only after publishing `shared`, so
  `shared` kept the 0600 mode computed for the 0700 domain and the rule left it out (`[]`, not
  `["shared"]`). The test now changes the domain's mode before publishing.
- `test_mcp_scope.ScopedServer.test_query_is_scoped` still expected the flags to be exactly
  `MOOB_QUERY2_F_SCOPED`; with `Scope`'s default `unevaluated="report"` they are
  `F_SCOPED | F_REPORT`. The test now expects both.

Rerun on the Mac mini (Debian, Python 3.13, the library from `src`, no module mounted):
`python3 -I -m unittest discover -s tests`, 171 tests, OK, 21 skipped. Fixed with Claude Code.

## Next steps

- Review by the maintainer, and the decisions above confirmed or changed; then sign-off and
  push (`git rebase --signoff origin/main`) after pull request 283 merges.
- When ADR-0063's acceptance and this branch are both on `main`: ADR-0063's status line names
  this journal; issue #272 gets a comment with the link (it stays open for feature 2).
- The comparison harness reports misses as signalled or silent with the flag (ADR-0063 §9).
