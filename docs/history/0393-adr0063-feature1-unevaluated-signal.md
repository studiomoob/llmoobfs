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

## Review findings (2026-12-30)

Started: 2026-12-30, 07:44 Brasília time. Ended: 2026-12-30, 13:15 Brasília time (read from
`TZ=America/Sao_Paulo date`); the second round, after the maintainer's decisions on F1, ran
13:16–16:46. Effort: S estimated for the four findings; recorded: calendar time of one session,
about 5 h 30 min (07:44–13:15) and 3 h 30 min more for the second round, most of it waiting for
the shared test host's VM lock and runs; it is also the agent's labor time. Written with Claude Code (an AI assistant, a subagent
of the maintainer's coordinating session); no person reviewed the code.

**Reviewer.** An AI review (Claude Code, a subagent, following the E2 procedure of
`docs/ai-review.md`), step 1 only: one read-only pass over `origin/main...c3bc170e`; the
verifier (step 2) was not run, so each finding below was checked again by reading the code
before it was fixed. No person reviewed the findings; the maintainer decided what to do with
each.

### F1 (medium): a file hard-linked into two domains was missing from one domain's answer while that domain's bit was clear

*Finding.* `moobl_link()` refused no link across domains (only directory renames were checked,
`moobl_rename_crosses_domain()`). After `ln A/x B/x` through the layer the file's one record
(one per inode) was placed by `moobl_index_perm_changed()` at `A/x` and counted in `A` only;
`B` answered without `x` and `B`'s count was 0, so `MOOB_QUERY2_OUT_UNEVALUATED` stayed clear:
the silent miss the bit exists to end. A rename of one name of a two-name file into another
domain does the same (the moved hook places the record at the new name and the old domain
loses it); that case was found while fixing F1, not by the review.

*Decision (maintainer).* Refuse with `EXDEV` a link whose new name would be in another domain,
as directory renames across domains are. Recorded here: "another domain" includes none (a name
above every domain, at the domain depth, or too deep to place), both ways, because the record
can be in one place only; links within a domain or within no domain are unchanged. The same
rule is applied to a rename that would carry a name of a file with more than one name into
another domain (either name of `RENAME_EXCHANGE`); a file with one name still moves across
domains as §5 says. Prior art: XFS and ext4 refuse links and renames across project-quota
trees with `EXDEV` (`xfs_link()`, `xfs_rename()`, `ext4_link()`, `ext4_rename()` in 6.12.116;
`docs/references.md` §124).

*Fix, held.* Implemented and tested on a separate local branch,
`claudiofp/adr0063-feature1-f1` (on top of this branch; not pushed), not on this branch:
`moobl_link_crosses_domain()` in `layer/index.c` compares the placement domain of the two names
(`depth_and_domain()`, 0 above every domain, at the domain depth, or too deep), and
`moobl_link()` and `moobl_rename()` return `EXDEV` before touching the lower; spec §5 and §4.8,
the client contract, REQ-DOMAIN-001 and the ADR-0063 note say so; step `queryreport` gains case
(8). It is held because it breaks two existing suite steps, which the maintainer asked to hear
about before any test is changed:

- `permgaps`: `tests/permission-gaps.c` `coldlink` (T10) links `A/f` to `B/alias` through the
  layer and now fails at "cold-link alias identity (errno=18)", that is `EXDEV`;
  `tests/coldmove.c` (S20, run after it in the same step) links `A/f0` and `A/f1` into `B`
  through the layer and renames a two-name file from `B` to `A`, so it fails the same way (by
  reading; not reached in the run).
- `multimode`: `tests/multimode.c` op B42 (`link d1/f1 d2/f1.other`, "to another domain") is
  `ok` on the plain lower and `EXDEV` through the layer, and op B43 (its `unlink`) then `ok`
  against `ENOENT`: two differences not in the expected list
  (`mm-rw-unexpected-difference-ext4`); the read-only rounds were not reached.

Proposed changes, not made: in `coldlink` and `coldmove`, make the second name on the lower
(both tests already take the lower directory), which keeps their subject (a file with names in
a built and a cold domain) since a lower-made link is still possible; in `multimode`, list B42
(`ok`/`EXDEV`, and `EROFS`/`EXDEV` over a read-only lower) and B43 (`ok`/`ENOENT`) as expected
differences sourced to spec §5, and name links in REQ-PASS-001's list of differences.

*Maintainer's decisions (2026-12-30, the same day, after the runs below).* (1) The test changes
above are approved: `coldlink` and `coldmove` make the second name on the lower, `multimode`
lists B42 and B43 as expected differences sourced to spec §5, and REQ-PASS-001 names links among
its differences. (2) The rule is kept for renames too: a name of a file with more than one name
renamed into another domain returns `EXDEV`. (3) A link made on the lower across domains stays a
documented silent miss (spec §4.8).

*Fix, joined.* The test changes were made on the F1 branch as the maintainer approved:
`tests/permission-gaps.c` `coldlink` makes `B/alias` on the lower, checks that a link of `A/f` to
`B/alias2` through the layer is `EXDEV`, and drops the membership check right after the link
(the index learns of a lower-made name at the next change through the layer, the `chmod` that
follows, as for any change behind the layer); `tests/coldmove.c` `do_link()` checks the layer's
`EXDEV` and then links on the lower (its renames move names of files left with one name, which
are allowed); `tests/multimode.c` lists B42 (`ok`/`EXDEV`; `EROFS`/`EXDEV` over a read-only
lower) and B43 (`ok`/`ENOENT`); REQ-PASS-001 and `docs/testing.md` name links among the
differences. The F1 branch then joined this branch (fast-forward), and both were rebased on
`origin/main`. Evidence: "Second round" below.

### F2 (low): with a scope, the bit reached callers who may only search the domain directory

*Finding.* `query2_authorize()` asks only `MAY_EXEC` on the domain directory `D` of a scoped
request, and `domain_unevaluated()` reported on the whole of `D`; spec §4.8, ADR-0063 §B and
this journal's Limitations give the bit to callers that may open `D`.

*Decision (maintainer).* The code follows the documents. *Fix* (`222073df`): `query2_scope()`,
once per call and only when a request of it sets `MOOB_QUERY2_F_REPORT`, checks `MAY_READ` on
`D` for a scoped request, with no index lock held, and keeps the answer in
`struct moobl_qtarget.unreported`. Such a caller's reply carries
`MOOB_QUERY2_OUT_UNEVALUATED | MOOB_QUERY2_OUT_UNREPORTED` (new bit 1), whatever `D` holds; the
counter is not read. Signalling chosen so that no client is misled: a client that reads only
bit 0 takes the answer as possibly incomplete (the safe reading) and learns nothing about `D`,
since the reply is constant; one that knows bit 1 says "not known". The Python library maps it
to `last_unevaluated = None` (`Domain`, `Scope`), the MCP server to `"unevaluated": null`
(`40ad4dae`). Spec §4.8, compatibility, client contract §3, REQ-QUERY-005, the python README and
an ADR-0063 note say so (`cabb0686`).

### F3 (low): `out_flags` had to be zero on input, so reusing a reply for the next page failed with `EINVAL`

*Finding.* `query2_validate()` refused a nonzero `out_flags`; a client that pages by issuing
the same struct again (the kernel rewrites `count`, `truncated` and `cursor` in place) failed on
the second page only where the bit was set, and a client following §4.8's compatibility rule
would then take the module for one older than the flag.

*Decision (maintainer).* The kernel ignores `out_flags` on input, as `count` and `truncated`,
and always writes it. *Fix* (`222073df`): the check is gone and `query2_exec()` clears
`out_flags` before it writes the reply. XFS's bulkstat handles its output count the same way
(`xfs_bulk_ireq_setup()`, `docs/references.md` §124). Tests changed (`a85e781e`): the
`queryreport` input cases now expect success with `out_flags` overwritten (QUERY2 flagged and
not, QUERY3, both requests of a batch), a new helper `report pages` pages one result at a time
by reusing each reply and must read the whole answer with the bit set (`results=6 out=1`), and
the `out_flags` cases of `tests/query.c` (step `ext4`/`btrfs`/`xfs`) and `tests/proj.c` expect
success with `out_flags` 0.

### F4 (nit): the MCP server built a new `Domain` for every query

*Finding.* `Memory.query()` made a `Domain` per call, so the memo "the module refused the flag"
was lost and every query on an older module sent a refused ioctl and a retry.

*Decision (maintainer).* Reuse the `Domain`, safely. *Fix* (`40ad4dae`): `Memory` keeps one
`Domain` per domain directory, made again when the device under the directory changes (a mount
or unmount there may bring another module), each with a lock held while a query runs and its
`last_*` fields are read, since tool calls may run in threads; the `--scope` server's `Scope`
gets a lock the same way. Tests with the existing fakes: one `Domain` for two queries of a
directory, a second for another directory, a new one when `st_dev` changes; with the real
`Domain` and an ioctl that refuses the flag, the flag is sent once in three queries.

### Evidence

On the test host, in clones of the two branches under `~/e2fix` made from a bundle, CPUs 0-3
(`taskset`), KVM. The first runs took the shared VM lock (`flock ~/hostvm.lock`) one at a time
and waited about an hour each for other agents' runs; the rest ran as two batches, each under
one hold of the lock. Commands as above (`MOOB_VM_KVM=1 MOOB_DEBIAN_KERNEL=<version>
MOOB_ONLY="<steps>" make vm-test`; `MOOB_KASAN_KERNEL=<6.12|7.3.4> MOOB_ONLY="<steps>"
vm/kasan-local.sh`). Trees: `cabb0686` is this branch with F2, F3 and F4; `8d5f48b8` is
`claudiofp/adr0063-feature1-f1` with F1's code and test on top (its documentation commit came
after the runs and changes no code; the branch was then rebased, unpublished, on this
journal's commits, which renamed its commits; `git diff 8d5f48b8 claudiofp/adr0063-feature1-f1 --
layer tests vm include python` is empty). Negative trees carry one uncommitted change each to
`layer/`, never committed. Times are Brasília calendar time.

| Run | Kernel | Steps | Tree | Start–end | Result |
| --- | --- | --- | --- | --- | --- |
| positive | Debian 6.12.111 | `queryreport scopedquery pylib ext4 btrfs xfs` | `cabb0686` | 08:35–08:42 | `QUERYREPORT_PASS`, `SCOPEDQUERY_PASS`, `QUERY2_PASS` and `QUERY3_PROJ_PASS` on the three lowers, `MOOBFS_ONLY_PASS`, 417 s; `pylib` printed `PYLIB_SKIPPED` (no python3 in this guest; it runs under the KASAN harness below) |
| negative F3: `query2_validate()` refusing a nonzero `out_flags` again | Debian 6.12.111 | `queryreport` | `cabb0686` + change | 09:40–09:41 | failed, as expected: `qr-ext4-errors` |
| negative F2: the `MAY_READ` check of `query2_scope()` removed | Debian 6.12.111 | `queryreport` | `cabb0686` + change | 10:39–10:40 | failed, as expected: `qr-ext4-priv-u-q2 (want out=3)` |
| positive | Debian 7.3.4 | `queryreport scopedquery ext4 btrfs xfs` | `cabb0686` | 10:40–10:47 | the same markers, `MOOBFS_ONLY_PASS`, 425 s |
| positive | Debian 6.12.122 | `queryreport` | `cabb0686` | 10:47–10:49 | `QUERYREPORT_PASS`, `MOOBFS_ONLY_PASS` |
| positive F1 | Debian 6.12.111 | `queryreport` | `8d5f48b8` | 10:49–10:50 | `QUERYREPORT_PASS` (21 links and renames checked), `MOOBFS_ONLY_PASS` |
| negative F1: `moobl_link_crosses_domain()` returning false, the check in `moobl_link()` removed | Debian 6.12.111 | `queryreport` | `8d5f48b8` + change | 10:50–10:51 | failed, as expected: `qr-ext4-across (want EXDEV)` |
| positive F1 | Debian 7.3.4 | `queryreport` | `8d5f48b8` | 10:51–10:52 | `QUERYREPORT_PASS`, `MOOBFS_ONLY_PASS` |
| positive F1 | Debian 6.12.122 | `queryreport` | `8d5f48b8` | 10:52–10:53 | `QUERYREPORT_PASS`, `MOOBFS_ONLY_PASS` |
| F1 against the existing steps | Debian 6.12.111 | `permgaps` | `8d5f48b8` | 10:53–10:54 | failed: `pg-cold-link-ext4`, "cold-link alias identity (errno=18)" (above) |
| F1 against the existing steps | Debian 6.12.111 | `multimode` | `8d5f48b8` | 10:54–10:55 | failed: `mm-rw-unexpected-difference-ext4`, B42 `ok`/`EXDEV` and B43 `ok`/`ENOENT` (above) |
| F1 against the existing steps | Debian 6.12.111 | `ext4 btrfs xfs permmatrix hookrace scopedquery` | `8d5f48b8` | 10:55–11:02 | all passed: `QUERY2_PASS` and `QUERY3_PROJ_PASS` on the three lowers, 72 `PERMMATRIX_PASS`, 9 `HOOKRACE_PASS`, `SCOPEDQUERY_PASS`, `MOOBFS_ONLY_PASS` |
| KASAN, UBSAN, lockdep | 6.12.116 | `queryreport scopedquery pylib` | `cabb0686` | 11:33–11:57 | `QUERYREPORT_PASS`, `SCOPEDQUERY_PASS`, `MOOBFS_PYLIB_PASS`, `MOOBFS_PYLIB_SCOPED_PASS`, `MOOBFS_FORMS_PASS`, `MOOBFS_REPLACE_PASS`, `MOOBFS_REPORT_PYLIB_PASS` (with the 0711 case of F2), `MOOBFS_KASAN_ONLY_PASS` (no kernel diagnostic; kmemleak report empty), 1413 s |
| KASAN, UBSAN, lockdep | 7.3.4 | `queryreport scopedquery pylib` | `cabb0686` | 11:57–12:56 | the same markers, `MOOBFS_KASAN_ONLY_PASS` (no kernel diagnostic; kmemleak report empty), 3554 s |
| KASAN, UBSAN, lockdep, F1 | 6.12.116 | `queryreport` | `8d5f48b8` | 12:56–13:00 | `QUERYREPORT_PASS` (21 links and renames), `MOOBFS_KASAN_ONLY_PASS`, 248 s |
| KASAN, UBSAN, lockdep, F1 | 7.3.4 | `queryreport` | `8d5f48b8` | 13:00–13:05 | `QUERYREPORT_PASS` (21 links and renames), `MOOBFS_KASAN_ONLY_PASS` (no kernel diagnostic; kmemleak report empty), 299 s |
| `make checkpatch` | — | — | `8d5f48b8` (contains `cabb0686`) | 07:53 | `checkpatch.pl: OK`, spelling and const structs OK |

Also: the module built against the 6.12.111 headers with `W=1` without a warning on both trees,
and `tests/report.c` and `tests/query.c` with `-Wall -Wextra -Werror` (`tests/proj.c` compiled
the same; it needs `common/attr.c` to link, which the suite's build gives it). The Python
library on the test host (Debian, Python 3.13.5; `python/` and `include/` of `cabb0686` copied
to `~/e2fix/py`, `MOOBFS_TEST_DIR` set, no module mounted): `PYTHONPATH=src python3 -I -m
unittest discover -s tests`, 175 tests, OK, 21 skipped (the MCP SDK and the mounted ones), so
the Linux-only tests that failed in CI earlier ran and passed. On this Mac:
`python3 -s -B -m unittest discover -s tests` in `python/`, 175 tests, OK (57 skipped),
`make lint`, `sh scripts/check-retired-claims.sh` and `git diff --check origin/main HEAD`.

### Second round: F1 with its test changes (2026-12-30)

After the maintainer's decisions above, on this branch rebased on `origin/main` (`c7f18ca4`,
pull request 292), in fresh clones under `~/e2fix` on the test host, same commands and host rules
as above; each batch under one hold of the VM lock.

The first tree, `a71823a8`, failed `permgaps` on 6.12.111 at `pg-cold-link-ext4`: "cold-link
alias identity (errno=0)". The link made on the lower succeeded, but `stat()` through the layer
of the new name `B/alias` gave a link count of 1: the layer's inode for `A/f` (made before the
link, shared by both names) keeps the count it had until a change through the layer refreshes
it, as for any change made behind the layer. The test now reads the count on the lower and the
inode number through the layer (`2bd28c46`); this is a test fix, not a change of behaviour. The
same tree's `queryreport` passed on 6.12.122 (13:50–13:51), and its 7.3.4 run stopped at the same
`permgaps` failure.

| Run | Kernel | Steps | Tree | Start–end | Result |
| --- | --- | --- | --- | --- | --- |
| positive | Debian 6.12.111 | `queryreport permgaps multimode ext4 btrfs xfs permmatrix hookrace scopedquery` | `2bd28c46` | 14:37–14:46 | `QUERYREPORT_PASS`; `PERMISSION_GAPS_PASS` on ext4, btrfs and XFS with three `COLD_LINK_PASS` and `S20 coldmove`; `MULTIMODE_PASS` (105 differences, B42 and B43 listed on every lower, read-write and read-only); `QUERY2_PASS` and `QUERY3_PROJ_PASS` on the three lowers; 72 `PERMMATRIX_PASS`; 9 `HOOKRACE_PASS`; `SCOPEDQUERY_PASS`; `MOOBFS_ONLY_PASS`, 494 s |
| positive | Debian 7.3.4 | the same | `2bd28c46` | 14:46–14:54 | the same markers, `MOOBFS_ONLY_PASS`, 475 s |
| positive | Debian 6.12.122 | `queryreport` | `2bd28c46` | 14:54–14:55 | `QUERYREPORT_PASS`, `MOOBFS_ONLY_PASS`, 67 s |
| KASAN, UBSAN, lockdep | 6.12.116 | `queryreport permgaps multimode` | `2bd28c46` | 15:37–15:42 | `QUERYREPORT_PASS`, `PERMISSION_GAPS_PASS` on the three lowers, `MULTIMODE_PASS`, `MOOBFS_KASAN_ONLY_PASS` (no kernel diagnostic; kmemleak report empty), 288 s |
| KASAN, UBSAN, lockdep | 7.3.4 | `queryreport permgaps multimode` | `2bd28c46` | 15:42–15:47 | the same markers, `MOOBFS_KASAN_ONLY_PASS` (no kernel diagnostic; kmemleak report empty), 304 s |
| full `make vm-test` | Debian 7.3.4 | all | `2bd28c46` | 16:15–16:44 | `MOOBFS_LAYER_PASS`, `MOOBFS_ACCEPTANCE_PASS`, no failure marker and no kernel warning in the console, `make` exit 0, 1714 s; `pylib` printed `PYLIB_SKIPPED` (no python3 in this guest) |

Also on `a71823a8` (the test fix changes only `tests/permission-gaps.c`): the module built against
the 6.12.111 headers with `W=1` without a warning; `tests/permission-gaps.c`, `coldmove.c`,
`multimode.c`, `report.c` and `query.c` compiled with `-Wall -Wextra -Werror`; the Python
library on the test host, 175 tests, OK, 21 skipped; on this Mac, 175 tests, OK (57 skipped),
`make checkpatch` (OK), `make lint`, `sh scripts/check-retired-claims.sh` and
`git diff --check origin/main HEAD`.

### Limitations

- (Superseded later on 2026-12-30: F1 joined this branch.) F1 is not on this branch: until the
  maintainer decides on the two steps above, a file hard-linked into two domains through the
  layer is still answered by one domain only, without the bit in the other, as the review found.
- With F1, a link made on the lower (behind the layer or before the mount) can give
  a file names in two domains; the other domain then answers without it and without the bit
  (stated in spec §4.8 on that branch).
- F2 makes the reply depend on the caller in one case (search without read on the domain
  directory), by design; such a caller never learns the domain's state.
- The MCP server's `Domain` cache is per domain directory and device; a module replaced without
  an unmount (not possible for a mounted layer) would not be noticed.
- Not run: the full `make vm-test` and the full KASAN suite (once per batch, before
  publication), fstests, CI; `multimode` over a read-only lower with F1 (not reached).
  (Dated note, later on 2026-12-30: the second round ran `multimode` over read-only lowers with
  F1 and the full `make vm-test` once on 7.3.4; the full KASAN suite, fstests and CI were still
  not run.)

### Next steps (2026-12-30)

- (Done later on 2026-12-30, above.) The maintainer decides on the two test changes F1 needs (`permgaps`'s `coldlink` and
  `coldmove`, `multimode`'s B42 and B43); then `claudiofp/adr0063-feature1-f1` gets them, its
  `permgaps` and `multimode` steps are run again (read-only rounds too), and it joins this
  branch.
- Then, as before: sign-off and push of this branch with the findings fixed (F1 included), and
  CI with KASAN.
