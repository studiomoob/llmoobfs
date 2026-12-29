# 0392 — Errors while checking query results: ADR-0065 option E, a kernel correction and the suite step `checkerror`

Started: 2026-12-29, 11:04 Brasília time. Ended: 2026-12-29, 12:50 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **done on a local branch** (`claudiofp/query-check-errors`,
from `origin/main` at `ce54f0b7`); not pushed, no pull request. Written by Claude Code (an AI
assistant, a subagent of the maintainer's coordinating session); no person reviewed the change
yet. Estimated effort (ADR-0065): M in all, the kernel S, the specification S, the tests M.
Recorded: calendar time of one session, about 1 h 45 min, most of it waiting for the test host's VM
runs; it is also the agent's labor time and does not include the maintainer's review.

## Goal

Issue [#269](https://github.com/studiomoob/llmoobfs/issues/269), finding R3 of journal 0023 (the
part journal 0178 left open): `caller_may_read()` in `layer/index.c` turned every error of a
query's per-result check other than `ENOMEM` into "left out", so an `EIO` from the lower silently
shortened an answer, while `docs/spec-m3.md` says operational failures return an error. ADR-0065
(journal 0390, on the branch of pull request 277, not yet on `main`) weighed five options; the
maintainer accepted on 2026-12-29 option E with every proposed choice: handled as a **correction**
(the code against `docs/spec-m3.md`, under AGENTS.md's process for kernel corrections), the
root-only tracepoint only (no `GET_INFO` counter), and whole-call failure for the refused case,
as for `ENOMEM`. ADR-0065 itself is not copied here; its status line and ROADMAP item E18 live on
that branch.

## Decisions

- **Classifier** (`check_err_omits()`, ADR-0065 §2): `EACCES`, `EPERM` (denied), `ENOENT`,
  `ENOTDIR`, `ESTALE`, `ELOOP` (a component replaced by a symbolic link, under
  `LOOKUP_NO_SYMLINKS`), `EXDEV` (a mount over a component, under `LOOKUP_NO_XDEV`) and
  `ENAMETOOLONG` leave the candidate out, as before. Every other error goes back to the caller of
  `caller_may_read()` with the stage it came from (`lookup`, `permission`, `list` for a directory
  between, `getxattr` for a term, the order or a projected name).
- **Decision by entitlement** (`query_check_error()`, ADR-0065 option E): `ENOMEM` and `EINTR`
  refuse the call (as `ENOMEM` already did, journal 0178; `EINTR` was left out before). Any other
  error refuses the call only when the caller is entitled to the file without the failing step:
  `!sc->check` (a scoped query on a homogeneous domain: no per-result permission is checked, the
  homogeneity rule already grants the file) or the `getxattr` stage (reached only after
  `MAY_READ` on the file and every directory between passed, and `vfs_getxattr()` authorizes
  before it reads: `xattr_permission()` and `security_inode_getxattr()` first, read in 6.12.116
  `fs/xattr.c`). Elsewhere the candidate is left out (fail closed). The permission stage is not
  an entitlement: `generic_permission()` returns a `check_acl()` error before any capability
  override (6.12.116 `fs/namei.c`), so an unreadable ACL says nothing about the caller's right.
- **Renames.** A positive answer already held only if no rename happened during the check
  (`rename_lock`); an operational error now does too: it is decided again on a rename, and left
  out after four tries. `ENOMEM` and `EINTR` refuse at once, as before.
- **Tracepoint** `moobfs_query_check_error(dev, domain, err, stage, reported)` in
  `layer/moobl_trace.h` (tracefs, root only, like the other index tracepoints; the stage printed
  with `__print_symbolic()`, its enum exported with `TRACE_DEFINE_ENUM()`). It fires for every
  operational error but `ENOMEM` and `EINTR`, reported or left out. `reported` was added to the
  ADR's four fields so that an administrator tells the two apart without the reply. Nothing is
  printed by the layer (ADR-0065: a log line timed with the query would be the same signal as a
  refusal where `dmesg` is readable by all).
- **Pagination.** Nothing changes in `query_run()`: an error stops the chunk loop and the call
  returns it with no count, results or cursor, the path `ENOMEM` already took (spec §4.3 for
  batches).
- **No UAPI change.** No structure, flag or field changes; the call may return errnos it did not
  return before, where the specification already promised an error.
- **Alternatives** are those of ADR-0065 (A, fail on every error; B, a reply bit; C, document
  only; D, retry), not taken by the maintainer's decision. Not done here either: retrying I/O in
  the layer, the optional `GET_INFO` counter.

## Changes

- `layer/index.c`: `check_err_omits()` (new, before `caller_may_list_above()`);
  `caller_may_list_above()` and `caller_may_getxattr()` return the operational error instead of
  0; `caller_may_read()` takes `enum moobl_check_stage *stage`, records the stage, returns the
  error (the lookup error through the rename check, label `decided`); `query_check_error()`
  (new, after `struct moobl_qscope`); the call in `query_run()` passes the stage and maps the
  error through `query_check_error()`. About 100 lines changed, most of them comments.
- `layer/moobl_trace.h`: `enum moobl_check_stage`, its `TRACE_DEFINE_ENUM()`s and the event.
- `tests/scoped.c`: `ename()` names `EIO`.
- `vm/suite.sh`: step `checkerror` (in `MOOB_ONLY`'s list and the header), described below.
- Documentation: dated notes in `docs/spec-query-v2.md` §4.2 and `docs/spec-m3.md`;
  `docs/security-property.md` (note to P1 and P2, an evidence row); `docs/assurance-case.md`
  (fail-safe defaults); `docs/review-findings.md` (R3 fixed, gap 15 noted);
  `docs/requirements/requirements.yaml` (REQ-PERM-005: statement, `CHECKERROR_PASS`,
  `not_covered`); `docs/testing.md` (marker row); `python/README.md` (one line on the errno);
  `docs/retired-claims.txt`; `docs/references.md` §123; `CHANGELOG.md`; this journal and its
  index line. The status pages (`docs/status.md`, `docs/status.pt-BR.md`, the READMEs, the
  site) do not state this behavior and are not changed.

## The step `checkerror` (ADR-0065 §7)

On each lower the tree has two domains: `domh` (homogeneous: `bad/t0`, `ok/c0`) and `domf`
(`bad/t0`, `bad/sec/t9` of uid 1002 with `secret=xyz`, `ok/c0` with `secret=ctl`, and four files
of kind `stale`); `domf` is built and then `bad/sec` closed to 0700 through the layer, which puts
the domain in fallback and leaves `t9` in its partition. On ext4 also `acl/a/t1` with sixty
named ACL entries (an external attribute block) and the control `acl/ok/c1`. The lower is a
`dm-linear` device (ext4 on the scratch disk with `errors=continue`; btrfs and XFS on their
prepared disks), mounted `noatime`, written, then mounted again; the layer is mounted with
`index_idle=86400` so that the shrinker `drop_caches` runs releases no domain (checked with the
tracepoint `moobfs_domain_release`). Uid 1001 queries through `tests/scoped.c`, root through
`tests/query.c`:

1. before the fault, the whole answers; case 5: a component replaced by a symbolic link on the
   lower, a tmpfs over a component, a rename on the lower: the three files are left out, no
   error, no tracepoint;
2. the fault: the domain directories, the control files and their directories are held open, the table is reloaded
   live (ext4: `error` segments over the blocks of `domh/bad` and `domf/bad` and the ACL block,
   from `debugfs`; btrfs and XFS: the whole device), caches dropped until the lower itself can
   no longer read both directories (up to ten tries);
3. case 1: a scoped query on `domh` (one page, and paged one result at a time) gives `EIO` for
   `QUERY2`, `QUERY2_BATCH` and `QUERY3`, the tracepoint `stage=lookup reported=1`; the scoped
   query on `domh/ok` answers `c0`;
4. case 2: on `domf`, unflagged and scoped, the answer is `ok/c0` with no error, the tracepoint
   `stage=lookup reported=0` and no `reported=1`; case 4: `secret=xyz` and `secret=none` give
   identical replies (they also did before the fault);
5. case 3 (not on btrfs, below): the mount-wide `QUERY` as root answers only the control files; on ext4 the tracepoint
   has a `stage=permission` line for `t1`, whose ACL cannot be read.

Case 6 of the ADR (a labelling LSM, the error after its `getxattr` hook) is not run: the suite's
kernels have no labelling LSM, and the step says so in its comment. Case 7 (`ENOMEM` unchanged)
is the KASAN steps `faults` and `fallbackfault`, run below.

**Found while writing the step** (first runs on 6.12.111, 11:12 to 11:24): on ext4 a directory
block written in the same mount was still read from memory after `drop_caches` while a direct
read of the same block failed (most likely held by jbd2's checkpoint list; not traced), hence the
remount; XFS needed a second `drop_caches` in one run (reclaimable inodes and buffers go over
several passes), hence the loop; **on 6.12 btrfs's metadata is not freed by `drop_caches` at
all**: the `btrfs_extent_buffer` slab kept 221 objects across it and the directory stayed
listable while `dd iflag=direct` of the device failed, so on btrfs the fault never reaches a
lookup. The step then runs case 5 there and says "the fault did not reach the lookups (metadata
cached), cases 1 to 4 not run there" in its marker; on ext4 and XFS a fault that does not reach
the lower fails the step.

**Found on 7.3.4** (11:29 to 12:24): there btrfs frees its extent buffers and the fault reaches
the lookups, which showed two faults of the step itself, not of the layer. The control's scoped
query (`domh/ok`) failed with `EIO` in its own `open()` (btrfs reads a directory's last index on
the first open, `btrfs_opendir()` → `btrfs_get_dir_last_index()` in 7.3.4 `fs/btrfs/inode.c`,
and the step held only `c0`), so the step holds `domh/ok` and `domf/ok` open too; and the
mount-wide `QUERY` (case 3) failed with `EIO` before checking any result, because it lists the
lower root on every call to find the domains (`domain_ensure_all()`), which a whole-device
fault breaks (on XFS that root directory is short form, inside its inode, which stays cached).
That refusal is the rule of the specification for an operational failure outside the per-result
check, unchanged by this correction; case 3 is not run on btrfs, and the marker says so. A first
attempt that moved the btrfs filler files out of the layer's lower directory changed nothing and
was dropped.

## Evidence

All on the test host, under the shared VM lock (`flock ~/hostvm.lock`), CPUs 0-3 (`taskset`),
KVM, in clones of this branch under `~/qerr*` made from bundles. Times are Brasília calendar time.

Each VM run is `MOOB_ONLY="<steps>" vm/run-in-container.sh` with `MOOB_DEBIAN_KERNEL=<version>`
(the suite's kernels: Debian 6.12.111 and 6.12.122, and 7.3.4), driven by a script that logs
`== <tag> <kernel> [<steps>] start … rev … dirty=N` and `rc=` lines; the KASAN runs are
`MOOB_ONLY="<steps>" vm/kasan-local.sh` (KASAN, UBSAN, lockdep, kmemleak).

| When (12-29) | Tree | Kernel | Command | Result |
| --- | --- | --- | --- | --- |
| before 11:26 | `4cce6aac` | — | `make checkpatch` | `checkpatch.pl`, `spelling.txt`, `const_structs.checkpatch`: OK (19 s) |
| 12:31 | `5e4254d9` (same `layer/`) | — | `make checkpatch` | the same three OK (22 s) |
| 11:26–11:28 | `4cce6aac` | 6.12.111 | `MOOB_ONLY="checkerror scopedquery pathlsm hidingmount renamewin permgaps fbchunk sandboxquery"` | rc 0, 110 s: `CHECKERROR_PASS`, `SCOPEDQUERY_PASS`, `PATHLSM_PASS`, `HIDINGMOUNT_PASS`, `RENAMEWIN_PASS`, `PERMISSION_GAPS_PASS` ×3, `FALLBACK_CHUNK_PASS`, `SANDBOXQUERY_PASS`, `MOOBFS_ONLY_PASS` |
| 11:28–11:29 | `4cce6aac`, `layer/` of `ce54f0b7` | 6.12.111 | negative round, `MOOB_ONLY=checkerror` | rc 2: `MOOBFS_VM_FAIL: ce-ext4-h1-q2 (no EIO: the error was left out)`; the old module answered `ok/c0` for every call of case 1 |
| 11:29–11:36 | `4cce6aac` | 7.3.4 | the eight steps above | rc 2: every other step passed; `checkerror` passed ext4 and failed on btrfs, `ce-btrfs-hc-q2` (the control's `open()` failed, above) |
| 11:36–11:37 | `4cce6aac`, `layer/` of `ce54f0b7` | 7.3.4 | negative round, `MOOB_ONLY=checkerror` | rc 2: `MOOBFS_VM_FAIL: ce-ext4-h1-q2 (no EIO: the error was left out)` |
| 11:37–11:39 | `4cce6aac` | 6.12.122 | `MOOB_ONLY=checkerror` | rc 0, 93 s, `CHECKERROR_PASS` |
| 11:39–11:41 | `4cce6aac`, old `layer/`, case 1 and tracepoint assertions replaced by `:` | 6.12.111 | `MOOB_ONLY=checkerror` | rc 0: cases 2, 4 and 3 hold on the old module too (they test fail-closed, which the old code already did); the tracepoint counts are 0 |
| 11:41–11:59 | `5810e5a0` | 6.12.116 KASAN | `MOOB_ONLY="checkerror faults fallbackfault scopedquery" vm/kasan-local.sh` | rc 0, 1083 s: `CHECKERROR_PASS`, `FAULT_INJECTION_PASS` (22 operations, 309 faults, unexpected 0), `UNPRIV_FAULT_PASS` (387 faults, unexpected 0), `RENAMEPATH_FAULT_PASS`, `DEADSCAN_PASS`, `FALLBACK_FAULT_PASS`, `SCOPEDQUERY_PASS`, `KMEMLEAK_PASS`, `MOOBFS_KASAN_ONLY_PASS`; no `KASAN:`, `BUG:`, `WARNING:` or lockdep report in the console |
| 11:59–12:15 | `5810e5a0` | 7.3.4 KASAN | the same | rc 1: `ce-btrfs-hc-q2`, the step's fault found above (fixed in `5e4254d9`); no kernel diagnostic before it |
| 12:18–12:22 | debugging copies, btrfs only | 7.3.4 | `MOOB_ONLY=checkerror` | with the control directories held, cases 1, 2 and 4 passed on btrfs and case 3 failed `EIO` in `domain_ensure_all()` (traced); moving the filler files changed nothing |
| 12:25–12:26 | `5e4254d9` | 7.3.4 | `MOOB_ONLY=checkerror` | rc 0, 66 s: ext4, btrfs and XFS each "case 1 refused with EIO, tracepoint: 6 lookup errors reported", "cases 2 and 4 answered ok/c0, tracepoint: 23 lookup errors left out, 0 reported"; case 3 on ext4 `acl/ok/c1 domf/ok/c0 domh/ok/c0` with 3 lookup and 1 permission errors left out, on XFS `domf/ok/c0 domh/ok/c0`; `CHECKERROR_PASS` |
| 12:26–12:27 | `5e4254d9` | 6.12.111 | `MOOB_ONLY=checkerror` | rc 0, 73 s, `CHECKERROR_PASS` (btrfs: the fault not reached) |
| 12:27–12:28 | `5e4254d9` | 6.12.122 | `MOOB_ONLY=checkerror` | rc 0, 88 s, `CHECKERROR_PASS` (btrfs: the fault not reached) |
| 12:28–12:30 | `5e4254d9`, old `layer/`, case 1 and tracepoint assertions replaced by `:` | 7.3.4 | `MOOB_ONLY=checkerror` | rc 0: cases 2 and 4 hold on the old module on all three lowers, btrfs included; tracepoint counts 0 (the step's "case 1 refused" line is printed unconditionally and is not an assertion in this variant) |
| 12:30–12:45 | `5e4254d9` | 7.3.4 KASAN | `MOOB_ONLY="checkerror faults fallbackfault scopedquery" vm/kasan-local.sh` | rc 0, 932 s: `CHECKERROR_PASS` (btrfs included), `FAULT_INJECTION_PASS` (313 faults, unexpected 0), `UNPRIV_FAULT_PASS` (385 faults, unexpected 0), `RENAMEPATH_FAULT_PASS`, `DEADSCAN_PASS`, `FALLBACK_FAULT_PASS`, `SCOPEDQUERY_PASS`, `KMEMLEAK_PASS`, `MOOBFS_KASAN_ONLY_PASS`; no `KASAN:`, `UBSAN:`, `BUG:`, `WARNING:` or lockdep report |
| 12:45–12:47 | `5e4254d9`, `layer/` of `ce54f0b7` | 7.3.4 | negative round, `MOOB_ONLY=checkerror` | rc 2: `MOOBFS_VM_FAIL: ce-ext4-h1-q2 (no EIO: the error was left out)` |
| 12:47–12:48 | `5e4254d9`, `layer/` of `ce54f0b7` | 6.12.111 | negative round, `MOOB_ONLY=checkerror` | rc 2: the same failure |

The KASAN run on 6.12.116 was at `5810e5a0`, before the step's last change (`5e4254d9`: two more
directories held open, case 3 skipped on btrfs where the fault reaches it, which it does not on
6.12); `layer/` is the same in both. The eight query steps ran at `4cce6aac` (same `layer/`); on
7.3.4 every one but `checkerror` passed then, and `checkerror` passed at `5e4254d9`.

Locally: `make lint` (shellcheck, `check-requirements`: 51 requirements, 112 markers),
`sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`) and `git diff --check origin/main
HEAD`, all clean at the end.

The negative rounds show what the regression test catches: case 1 (an entitled caller gets
`EIO`) fails without the correction on 6.12.111 and 7.3.4; cases 2 to 4 pass without it, as they
should, since they test that nothing is revealed, which the old code also did by omitting.

## Maintainer's decisions (2026-12-29)

- The tracepoint keeps the fifth field, `reported`, beside ADR-0065's four.
- `EINTR` refuses the call, as `ENOMEM` does, instead of leaving the result out.
- The maintainer approved the sign-off, the push and the pull request. Whether a person read the
  code line by line is not recorded here.

## Limitations

- btrfs: on 6.12 cases 1 to 4 are not tested, its metadata stays cached (above); on 7.3.4
  cases 1, 2 and 4 are, case 3 is not (the root listing fails first). The code path is the
  filesystem-independent `caller_may_read()`.
- Only `EIO` is injected. `EUCLEAN`, `EBADMSG` and other operational errors take the same branch
  (anything outside the classifier) and are not produced by the step.
- The `getxattr` stage (an error after a labelling LSM allowed the read) is argued from
  `vfs_getxattr()`'s order, not tested; the `list` stage (an unreadable ACL on a directory
  between) is not tested either.
- The Python library raises `OSError` with the errno for such an error (`_ioctl_error()` in
  `python/src/moobfs/query.py` re-raises errnos it does not map, read for this journal); the
  ADR's client test (`pylib`, an `EIO` from a scoped query on a failing lower) was not written.
- ADR-0065's residual channels are unchanged: the lower's own error messages and the time a
  failing read takes (recorded there for the security roadmap).
- Not run: the full `make vm-test`, the full KASAN suite (once per batch, before publication),
  fstests, CI.

## Next steps

- Review by the maintainer; sign-off and push after review (`git rebase --signoff origin/main`).
- When pull request 277 (ADR-0065) and this branch are both on `main`: ADR-0065's status line
  "accepted, implemented (journal 0392)", ROADMAP E18 done, and issue #269 closed with a link to
  both. Not done here, since those lines exist only on that branch.
- A labelling-LSM case under `vm/smack-local.sh` or `vm/selinux-local.sh` (ADR-0065 case 6) and
  the `pylib` case, if wanted.
