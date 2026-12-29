# ADR-0065 — Errors while checking query results

Date: 2026-12-28. Status: **accepted (2026-12-29); implemented (journal
[0392](../history/0392-query-check-errors-correction.md), pull request 283, merged 2026-12-29)**, option E as a correction (§10, journal
[0394](../history/0394-adr-0063-0064-0065-accepted.md)). Proposed on 2026-12-28 (journal
[0390](../history/0390-errors-while-checking-query-results.md)); the text below is the proposal
as accepted, with the decisions of §10. This ADR itself changes nothing: `layer/`, `kernel/`, the
UAPI and the tools are as they were. Issue [#269](https://github.com/studiomoob/llmoobfs/issues/269).

Estimated effort (estimates of work, not calendar time): this ADR S. If the recommendation is
accepted, its implementation M: the kernel change S, the specification text S, the fault-injection
suite step on three lowers with its negative round M. The optional `GET_INFO` counter (§6,
decision 3) S more.

Would amend, if accepted: `docs/spec-query-v2.md` §4.2 (the paragraph on `ENOMEM` from the
per-result check) and `docs/spec-m3.md` (the line "Authorization failures omit the result
silently. Operational failures (`ENOMEM`, `EFAULT`) return an error."). Their texts stay as
written, with dated notes pointing here, when the change lands.

## 1. Context

- **The code.** `caller_may_read()` in `layer/index.c` (`main` at `ce149022`) re-checks a
  candidate before `query_run()` returns it. It runs when the domain is in fallback, under an
  inode-labelling LSM, for the mount-wide v1 `QUERY` (all three with permissions: `sc->check`)
  and for a scoped query (spec-query-v2 §4.7; without permissions in a homogeneous domain). It
  walks the recorded path from the descriptor (`vfs_path_lookup()` with `LOOKUP_NO_XDEV |
  LOOKUP_NO_SYMLINKS`), compares inode number and generation, then, with permissions, asks
  `inode_permission(MAY_READ)` on the file, `MAY_READ` on each directory between
  (`caller_may_list_above()`) and, with a labelling LSM, whether `getxattr` of each term and
  projected name would be allowed (`caller_may_getxattr()`).
- **The rule today.** Each of these steps turns `-ENOMEM` into a refusal of the call (journal
  0178) and every other error into "left out", the same as a denial. An unprivileged query in a
  homogeneous domain without a scope runs no per-result check at all, so it never meets these
  errors.
- **The inconsistency.** `docs/spec-m3.md` says operational failures return an error;
  `docs/spec-query-v2.md` §4.2 says only that `ENOMEM` refuses the call and that "an ordinary
  access denial or stale path still excludes that candidate", and is silent about the rest. An
  `EIO` from the lower is therefore treated as a denial: the call succeeds with fewer results and
  the caller cannot tell (issue #269, finding R3 of journal 0023, found again in journal 0381).
- **The constraint the issue names.** An error must not reveal a file the caller may not read.
  Every candidate checked here already **matched the query's terms**: what a reply says about it
  says something about a value. The project closed that kind of signal in ADR-0009 (restrict
  before computing) and keeps it closed in ADR-0063 §2.

## 2. Which errors are denials, which mean "gone", which are operational

Read in Linux 7.3.4 (`fs/namei.c`), the kernel the KASAN pin `KERNEL734_VERSION` builds; the
default test kernel, Debian 6.12.111, was not read for this ADR.

| Error | Where it comes from in the check | Meaning for the candidate |
| --- | --- | --- |
| `EACCES`, `EPERM` | `may_lookup()` on a component, `inode_permission()`, an LSM hook | denied |
| `ENOENT`, `ENOTDIR`, `ESTALE` | a component renamed, unlinked or replaced | gone (stale) |
| `ELOOP` | `LOOKUP_NO_SYMLINKS` meets a symlink (`namei.c`, `pick_link()`): a component was replaced by a link | gone (not reachable as recorded) |
| `EXDEV` | `LOOKUP_NO_XDEV` meets a mount (`namei.c`, `__traverse_mounts()`, `nd_jump_root()`, `follow_dotdot_rcu()` and `follow_dotdot()`): something was mounted over a component | gone (hidden by a mount) |
| `ENAMETOOLONG` | the recorded path is longer than the walk accepts | not reachable; a layer limit, not an I/O fault |
| `ENOMEM` | an allocation | operational (refuses the call today, journal 0178) |
| `EINTR` | a fatal signal during a killable wait | operational; the caller is exiting |
| `EIO`, `EUCLEAN` (`EFSCORRUPTED`), `EBADMSG` (`EFSBADCRC`), and any other | the lower reading a directory block, an inode, an ACL or an attribute block | operational |

The issue listed `ELOOP` among operational errors; with `LOOKUP_NO_SYMLINKS` it is the signal
that a component became a symlink, and `EXDEV` that a mount now covers one (the case step
`hidingmount` exercises): both say the recorded path no longer reaches the file as it did, so
they are classed with the stale errors here.

## 3. Prior art: per-entry errors and whole-call errors

Sources in `docs/references.md` §121, read on 2026-12-28.

- **`getdents64()`** (`fs/readdir.c`, 7.3.4): if `iterate_dir()` fails after some entries were
  copied, the call returns those entries and drops the error; the position stays at the entry
  that failed, so the next call meets the error again with nothing copied and returns it. An
  error is never per entry, and never silent for long: it comes back on the next call.
- **XFS bulkstat** (`fs/xfs/xfs_itable.c`, `xfs_bulkstat()` and `xfs_bulkstat_iwalk()`): an inode
  that is gone (`ENOENT`) or invalid (`EINVAL`) is skipped, as a stale entry; any other error
  stops the walk, and if some inodes were already formatted the call returns them with the
  cursor "directly at the inode that triggered" the error, so that the next call fails. The same
  split as §2: gone is skipped, operational is reported.
- **`BTRFS_IOC_TREE_SEARCH`** (`fs/btrfs/ioctl.c`, `search_ioctl()`): any error from the tree walk
  fails the whole call; only `EOVERFLOW` (an item too large for the buffer) is turned into a short
  answer. Root only (`CAP_SYS_ADMIN`), so no question of what an error reveals.
- **fanotify** (`fs/notify/fanotify/fanotify_user.c`): an event whose file descriptor cannot be
  opened is still delivered, with `FAN_NOFD`, or with the negative errno itself when the group
  asked `FAN_REPORT_FD_ERROR`; a pidfd error gives `FAN_NOPIDFD` or `FAN_EPIDFD`. A per-entry slot
  carries the error. Queue loss is one whole-stream signal, `FAN_Q_OVERFLOW` (inotify:
  `IN_Q_OVERFLOW`). Filesystem errors themselves reach a listener as `FAN_FS_ERROR`, fed in 7.3
  by `fserror_report()` (`fs/fserror.c`, used by ext4, XFS and f2fs): a signal about the
  filesystem, independent of any one request.
- **`statx()`** (`fs/stat.c`): `stx_mask` tells which fields were filled; a field the filesystem
  could not supply is absent from the mask, not an error. A per-reply "not evaluated" signal, for
  data the caller is entitled to.
- **POSIX.** `readdir()` returns a null pointer and sets `errno` on error (`EOVERFLOW`, `EBADF`,
  `ENOENT`); it has no per-entry error. `nftw()` makes the split of §2 in the standard's own
  words: `FTW_NS` is passed when `stat()` failed "because of lack of appropriate permission",
  "failure of `stat()` for any other reason is considered an error and `nftw()` shall return -1",
  and in general an error "other than [EACCES]" ends the walk with -1 and `errno`. A denial is
  per entry and the walk goes on; an operational error fails the call. glibc's `fts(3)` reports
  `FTS_NS`, `FTS_DNR` or `FTS_ERR` with `fts_errno` in the entry; `find(1)` prints a diagnostic,
  continues, and exits non-zero.
- **`mlocate` / `plocate`.** A path is shown only if the caller may read and search every parent
  directory, checked with `access()` and cached per directory (§16); a failing check, whatever
  its errno, hides the path. Silent, fail closed, in user space.

Reading for MoobFS. Every interface above that reports an error per entry or per call does so
to a caller who is entitled to know the entry exists: the directory's reader, the walker who
read the name, root, a fanotify listener with `CAP_SYS_ADMIN` or with read access to the object.
None of them reports an error about an entry the caller could not otherwise know of, and the one
interface that filters by the caller's rights first (`plocate`) fails closed on any error. The
split that `nftw()` and XFS bulkstat use (denied or gone is skipped, operational is reported) is
the right one for MoobFS **where the caller is already entitled**; where it is not, the prior art
fails closed.

## 4. Options

### A. Fail the whole call on every operational error

Errors outside the "denied" and "gone" rows of §2 refuse the call, as `ENOMEM` does today.
Pagination: as for `ENOMEM`, the call returns the error and no count, results or cursor (the rule
of §4.3 for batches already says an error identifies no usable prefix); the client keeps the
pages it has and resends from its last cursor, which meets the error again while it lasts.

- *Security.* **Leaks, in fallback and under a labelling LSM.** When the lookup or the
  permission check of a candidate fails with `EIO`, readability is not known: the inode was not
  read, or its ACL could not be read. If the file narrowed since it was indexed (the reason a
  domain goes into fallback) or the LSM would deny it, the refusal tells the caller that a file
  whose attribute matches its terms exists in the domain. It needs a real fault on the lower, so
  it is narrow, but it is a value disclosure of the kind ADR-0009 closed.
- *Compatibility.* No change of structure; `QUERY`, `QUERY2`, `QUERY2_BATCH` and `QUERY3` may
  return `EIO`, `EUCLEAN`, `EBADMSG` and others they did not return before. Specification text in
  §4.2 and spec-m3; invalid-input tests unchanged (no new input).
- *Clients.* A damaged file makes every query that matches it fail until the lower is repaired,
  as a damaged directory block makes `getdents` fail. The Python library and MCP server already
  raise `OSError` for any errno; nothing to change.
- *Effort.* M (with the tests of §7).

### B. Omit the candidate but report it: a flag or count in the reply

The candidate is left out; the reply carries a bit ("some result could not be checked") or a
count, in the reply field ADR-0063 option B proposes (`reserved[0]` of `struct moob_query2`,
renamed `out_flags`).

- *Security.* **Leaks as A does.** The bit is set only when a candidate that matched failed its
  check, so it says the same thing as A's errno, one bit at a time; a count says how many. One
  mechanism cannot serve both this and ADR-0063's bit: ADR-0063's bit is read from a per-domain
  counter that does not depend on the query's terms (ADR-0063 §4 B), which is what makes it safe;
  this one would depend on them. Folding check errors into ADR-0063's bit would make that bit
  value-dependent too.
- *Compatibility.* An opt-in request flag and an output field: additive, as ADR-0063 B describes;
  it would share and complicate that proposal.
- *Clients.* No failures; a client can retry or report.
- *Effort.* M in the kernel, S in user space.

### C. Keep omitting, and say so

The specification says what the code does: any error while checking a candidate other than
`ENOMEM` leaves it out (fail closed), and the answer may be incomplete on a failing lower.
`docs/spec-m3.md` is corrected to match.

- *Security.* No leak: the reply is the same as when the candidate does not match.
- *Compatibility.* Text only.
- *Clients.* Silent incompleteness, including where the caller is entitled to the file and the
  error would tell it nothing new (a scoped query in a homogeneous domain).
- *Effort.* S.

### D. Retry before deciding

On an operational error, walk again (the loop already retries up to four times under the
`rename_lock` sequence) and decide only if the error persists.

- *Security.* Neutral if bounded; the decision after the retries is still A, B or C.
- *Compatibility.* None.
- *Clients.* Added latency on a failing device (each failed read may wait for the device's own
  timeouts), with `query_sem` released but the caller waiting. Transient read errors are retried
  where the kernel retries them, in the block layer, `dm-multipath` and the drivers; a filesystem
  read that returned `EIO` has already been through them. No kernel interface read for §3 retries
  at the VFS level.
- *Effort.* S. Not a choice by itself.

### E. Decide by entitlement: report where the caller is entitled, fail closed elsewhere

The error is reported only where the caller's right to the candidate is already established
without the failing step; elsewhere the candidate is left out, as today, and the event is made
visible to the administrator, not to the caller.

1. **Denied or gone** (§2): left out, as today.
2. **`ENOMEM` and `EINTR`**: refuse the call, as today for `ENOMEM` (journal 0178) and as a first
   query already does for `EINTR` (spec-query-v2, "First query").
3. **Other errors, caller entitled**: refuse the call with the error. The caller is entitled when
   - the query is scoped and the domain is homogeneous (no per-result permissions: the
     homogeneity rule already grants every process that traverses `D` the right to read the file
     and list every directory on the way, so the caller could find and read it itself); or
   - the error comes after `inode_permission(MAY_READ)` on the file and `caller_may_list_above()`
     both passed, that is, from `caller_may_getxattr()`: `vfs_getxattr()` runs `xattr_permission()`
     and `security_inode_getxattr()` before it reads anything, so an I/O error there means the
     LSM had already allowed the read.
4. **Other errors, entitlement unknown** (an error in the lookup, in the file's permission check,
   or in a directory's, with permissions): left out, fail closed, as `plocate` does. Made visible
   only to the administrator: a tracepoint `moobfs_query_check_error(dev, domain, error, stage)`,
   and, if the maintainer chooses (§6, decision 3), a counter in `GET_INFO` filled only for
   `CAP_SYS_ADMIN` (ADR-0011 F1). No `printk` from the layer: on a system with
   `kernel.dmesg_restrict=0` a log line timed with the caller's query would be the same one-bit
   signal as B.

Pagination for case 3: as A (no count, results or cursor; resend from the last cursor).

- *Security.* No disclosure beyond what the caller may already learn: case 3 refuses only for a
  file the caller may read and reach, case 4's reply is identical to a reply where the candidate
  did not match. The tracepoint and the counter are for root. Two residual channels exist today
  and are not changed: the lower's own error message (ext4's "error reading directory block") is
  printed when the layer's lookup touches the bad block, readable by unprivileged users only
  where `dmesg_restrict=0`; and the time a failing read takes is a stronger form of the fallback
  timing that journal 0114 left "not assessed" (ADR-0063 §4 A, observation). Both are recorded
  for the security roadmap, not closed here.
- *Compatibility.* No change of structure. `QUERY2`, `QUERY2_BATCH` and `QUERY3` may return the
  lower's errors in case 3 only; v1 `QUERY` always checks with permissions, so for it case 3 is
  only the `getxattr` stage. Specification text in §4.2 and spec-m3. The optional counter takes
  half of the last `reserved` word of `struct moob_info` (a `__u32`, the other half kept
  reserved), filled only for `CAP_SYS_ADMIN`, zero otherwise: additive, older tools see zero.
- *Clients.* An entitled caller learns its answer is incomplete; it gets an `OSError`, as for
  `ENOMEM`. A caller in fallback or under an LSM keeps today's behavior on a failing lower; its
  administrator sees it. The Python library and MCP server need no change; their documentation
  gains one line.
- *Effort.* M in all: the kernel S (one classifier, a flag saying which stage failed, the
  tracepoint), the specification S, the tests M (§7).

## 5. Summary

| Option | Leak of a matched file the caller may not read | UAPI | Client impact | Effort |
| --- | --- | --- | --- | --- |
| A, fail on every operational error | yes, in fallback and under a labelling LSM (needs a real fault) | new errnos; text | queries matching a damaged file fail until repair | M |
| B, omit and report a bit or count | yes, as A (bit or count) | opt-in flag and output field; collides with ADR-0063 B | none; may retry or report | M + S |
| C, omit and document | none | text | silent incompleteness, even when entitled | S |
| D, retry | neutral; still needs A, B or C | none | latency on failing devices | S |
| **E, by entitlement** | **none beyond today's lower log and timing** | new errnos only where entitled; text; optional root-only counter | entitled callers told; others as today, admin told | **M** |

## 6. Recommendation and decisions for the maintainer

**Option E.** It follows the prior art where it applies (`nftw()` and XFS bulkstat: denied or
gone is skipped, operational is reported) and where it does not (`plocate`: fail closed when
the caller's right is not known), it fixes the silent false negative exactly where the error tells the caller
nothing it could not learn, and it keeps every reply independent of files the caller may not
read. Option C's text goes in the same change for the cases E leaves closed. A, B and D are not
recommended: A and B disclose a match, D only delays the choice.

Decisions:

1. Accept E (or choose another option).
2. Whether this is a **correction** (the code against `docs/spec-m3.md`, under AGENTS.md's process
   for kernel corrections, in a correction batch) or the next **kernel feature** under ADR-0042
   decision 3, after ADR-0063's first feature. This ADR proposes a correction: no new request or
   reply field, only an errno where the specification already promised one.
3. Whether to add the root-only `GET_INFO` counter (half of the last reserved word) or keep only
   the tracepoint. Proposed: the tracepoint now; the counter only if an operator asks.
4. Pagination of case 3: whole-call failure (proposed, as `ENOMEM`, consistent with §4.3), or the
   `getdents`/XFS pattern (return the results gathered before the failing candidate, `truncated`,
   the cursor after the last one, and the error on the next call), which `query_run()` already
   uses for `ERANGE` in `QUERY3`. Proposed: whole-call failure; the other only if a client needs
   the prefix.

## 7. Test plan (if accepted)

A new suite step `checkerror` in `vm/suite.sh`, on the three lowers where marked; regression
tests in `tests/`.

- **Fault injection.** The suite already builds `dm-flakey` and `dm-log-writes` devices
  (`CONFIG_DM_FLAKEY` in `vm/kasan.config`, `vm/kcsan.config`, `vm/kmsan.config`,
  `vm/bench.config`, `vm/fstests.config`; step `ioerror` swaps a live table with
  `dmsetup suspend/reload/resume`). The faults step uses `failslab` and `fail_page_alloc`;
  `CONFIG_FAIL_MAKE_REQUEST` is not in any config, so device-mapper is used, not
  `fail_make_request`.
  - *ext4, one file.* The lower sits on a `dm-linear` device. After the domain is built and the
    candidate's directory has been looked up once, find the block of that directory with
    `debugfs -R "blocks <dir>"` (and, for the ACL case, the external attribute block with
    `debugfs -R "stat <file>"`), reload the table live with an `error` segment over those sectors,
    and drop clean caches (`echo 3 > /proc/sys/vm/drop_caches`) so that the layer's and the lower's
    dentries and the block buffers go. Mount the lower with `errors=continue`. A control file in
    another directory still answers. A large ACL (enough entries to leave the inode) puts the
    ACL in an external block for the permission-stage case.
  - *XFS and btrfs, whole device.* `dm-flakey` with a down interval (all I/O errors; `error_reads`
    exists in 7.3.4 and is to be checked on 6.12 before use), caches dropped: every uncached lookup
    fails.
  - To confirm when implementing: that nothing in the index pins the candidate's dentries (else
    the lookup is served from the dcache and never fails); `query_run()` drops `cand[i].held`
    before the check, but other references were not audited for this ADR.
- **Cases** (each asserts the reply and the tracepoint):
  1. Scoped query, homogeneous domain, `EIO` on the candidate's directory: the call fails with
     `EIO` (case 3). Three lowers.
  2. Fallback domain (a `chmod` through the layer), same fault: the call succeeds without the
     candidate, the tracepoint fires with stage "lookup" (case 4). Three lowers.
  3. Fallback, `EIO` on the file's external ACL block (ext4): left out, stage "permission".
  4. **No disclosure.** Fallback; another user's file narrowed to `0600` through the layer, its
     directory block failing. As the unprivileged caller, a query naming its value and a query
     naming a value nothing has: identical replies (status, count, results, `truncated`), and the
     same for `QUERY2_BATCH` and `QUERY3`.
  5. Stale classes still left out without error: a component replaced by a symlink on the lower
     (`ELOOP`), a mount over a component (`EXDEV`), a rename (`ENOENT`), next to the existing
     steps `renamewin` and `hidingmount`.
  6. Labelling LSM (`pathlsm`): with the attribute block failing after the LSM allowed `getxattr`,
     case 3; where the fault cannot be placed after the hook, the step says so and the case is
     not claimed.
  7. `ENOMEM` behavior unchanged (`fallbackfault`, `faults`).
- **Negative round.** With the classifier reverted to today's `err == -ENOMEM ? err : 0`, cases 1
  and 6 must fail (the call succeeds with fewer results); with case 4 the reverted code must still
  pass (today already fails closed), which is the point of the case.
- **Under KASAN/lockdep.** The change touches error paths that `path_put()` and the `rename_lock`
  retry share: the step runs under the batch's KASAN/lockdep round; no locking change is
  expected, so no separate round.
- **Clients.** `pylib`: an `OSError` with `errno.EIO` from a scoped query on a failing lower.

## 8. Observation, not a finding

The `ENOMEM` rule of journal 0178 has the same shape that rules out A here: it refuses the call
only when a candidate that matched was being checked, readable or not. Making a lookup's
allocation fail on demand is much harder for an unprivileged caller than finding a failing
block, and it was not assessed. Recorded for the security roadmap; E does not change it.

## 9. Non-goals

- Retrying I/O in the layer (D).
- A per-reply incompleteness bit from check errors (B). A bit from a source independent of the
  query (the lower's own error count: ext4's `errors_count`, or `FAN_FS_ERROR` events from
  `fserror_report()` on 7.x) would not disclose values, and could join ADR-0063's bit later;
  it is not proposed here.
- Any change to the homogeneity rule or to ADR-0063's proposals.

## 10. Decision (2026-12-29)

The maintainer accepted this ADR on 2026-12-29 (journal 0394), answering §6:

1. **Option E**, decide by entitlement: an operational error refuses the call where the caller is
   entitled to the file without the failing step; elsewhere the candidate is left out (fail
   closed) and the event goes to the administrator.
2. **A correction, not a kernel feature:** the code is brought in line with `docs/spec-m3.md`
   under `AGENTS.md`'s process for kernel corrections, outside ADR-0042 decision 3's queue of
   kernel features.
3. **A tracepoint only,** no `GET_INFO` counter.
4. **Pagination:** the whole call fails, as for `ENOMEM`; no partial prefix.

Two more decisions were taken with the implementation and are recorded in its journal,
0392, on that pull request's branch: the tracepoint has a fifth field,
`reported`, beside the four of §4 E; and `EINTR` refuses the call, as `ENOMEM` does (§4 E, case
2). The implementation is pull request 283, merged on 2026-12-29 (journal
[0392](../history/0392-query-check-errors-correction.md)).
