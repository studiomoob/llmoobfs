# ADR-0067 — A batch check of candidates: which of these files may the caller read?

Date: 2026-12-31. Status: **accepted** on 2026-12-31 (decision below). Nothing here is implemented yet: `layer/`, `include/` (the
UAPI), the Python library and the tools are as they were. Roadmap item E19. Proposed in journal
[0406](../history/0406-memory-gaps-roadmap-and-batch-check-adr.md), at the maintainer's request
of 2026-12-31.

Estimated effort (estimates of work, not calendar time): this ADR S. If the recommendation is
accepted: step 1 (the user-space baseline in the library and its measurement) S; step 2, only if
step 1's rule asks for it, the kernel feature M (the kernel S, the specification S, the suite
step on three lowers with its negative round and KASAN/lockdep M), and the library and MCP
server S.

Would amend, if step 2 is accepted: `docs/spec-query-v2.md` (a new §4.8), `include/moobfs_ioctl.h`
(a new command), `docs/security-property.md` (a predicate for the new call), `docs/client-contract.md`.
ADR-0042 holds: one kernel feature at a time, each by its own accepted ADR.

## 1. Context

**The need.** A hybrid store keeps something the kernel cannot judge outside the files: mem0
keeps vectors in Qdrant, and any vector database (Chroma, LanceDB, Qdrant, pgvector) does the
same. Its search returns candidates ranked by similarity, with no notion of the caller's Unix
permission. The permission lives in the files, so the application must keep only the
candidates the caller may read. ADR-0064's mem0 series (phase 4, journal
[0401](../history/0401-memory-frameworks-phase4-mem0-graphiti.md)) built that hybrid and measured
two read paths:

- **`pre`**: ask `QUERY2` first for the caller's readable keys, then let mem0 rank only those.
  It inherits the homogeneity rule's misses (ADR-0063): contract 6, realistic 1366 misses by the
  kernel's own decision.
- **`post`** (the default, by the maintainer's decision of 2026-12-30): mem0 searches the whole
  space, then each candidate's file is opened and read as the caller and its metadata matched.
  No homogeneity miss (realistic: 1 by the kernel), because each candidate is checked one by one.

**The numbers, and their conditions.** In the second smoke of journal 0401 (2026-12-30, one
repetition, scale S1, 20 s per run, 8 agents, one virtme-ng guest on Linux 7.3.4 with 4 vCPUs on
the shared test host; **exploratory, not ADR-0061 §7's method**), Q2 latency from schedule,
p50 / p95:

| Read path | Contract series | Realistic series |
| --- | --- | --- |
| `post` (open and read each candidate as the caller) | 22.5 / 65.2 ms | 25.8 / 59.5 ms |
| `pre` (`QUERY2` first) | 8.0 / 28.9 ms | 5.4 / 14.5 ms |
| first smoke's `post`, which only opened each candidate (no read) | 8.9 / 28.1 ms | 8.8 / 26.3 ms |

`post`'s probers also completed fewer probes in the same time (5429 and 6835 against 11777 and
18035). Journal 0401 records the cause: `post` opens and reads every candidate up to the limit
after mem0 has searched the whole space (`top_k` 10 000), so **its cost grows with the space,
not with the answer**. One repetition at S1 cannot say how much of the difference is the open,
the read, Python's JSON parsing or the per-candidate system calls; the first smoke's open-only
row suggests that reading and parsing account for most of it at S1, the open alone adding about
1 ms (contract) and 3 ms (realistic) at p50 over `pre`. Both are hypotheses for
step 1 to measure, not findings.

**The question.** Can the kernel tell an application, for a list of candidates, which ones the
caller may read, cheaply and without telling it anything an `open()` would not, so that a hybrid
gets `post`'s completeness at nearer `pre`'s cost? The candidates are named either by a path
relative to a domain directory or by an inode identifier; both are evaluated below.

## 2. What the answer may reveal

This is the constraint every option is judged against. A caller must not learn, from the batch
call, anything about a file it may not see that it could not learn by trying to open that file
by the same name, with its own credentials, from the same directory.

What `open(path, O_RDONLY)` reveals today, as the caller: success; `EACCES` when a directory on
the way may not be searched (the walk stops there, and nothing below it is revealed) or when the
file may not be read; `ENOENT` when every directory on the way may be searched and the name does
not exist. So, below searchable directories, `open()` separates "exists but denied" from
"absent": it reveals the **existence** of a file the caller may not read (a POSIX property, not
a defect). The batch answer is therefore defined as **one bit per candidate: "readable now" or
"not"**, where "not" covers does-not-exist, denied, not a regular file, a symbolic link, a mount
crossing, a path that escapes the starting directory and a path too long. One bit
reveals strictly less than `open()`'s error codes: it never separates "exists but denied" from
"absent". What remains:

- **Timing.** A denied file deep in a searchable tree takes a longer walk than an absent name at
  the top, as with `open()`. No new channel: a caller can time `open()` the same way. Stated as
  a non-promise, as ADR-0011 F1 does for write activity.
- **A readable file in a directory the caller may search but not list.** `open()` reveals it to a
  caller who knows the name; so does the batch. `QUERY2` does not (it also requires read on the
  directories between, `caller_may_list_above()`). The batch must say which of the two semantics
  it follows (§6, decision 2).
- **Values.** If the batch also evaluates terms (§4 option B, variant B+), "matches" must only be
  reported for a candidate that is readable and whose attributes the caller may read
  (`caller_may_get_terms()` already authorizes `getxattr` of each term name, as `QUERY2`'s
  per-result check does), so that a term never reveals a value of a file the caller may not read.

## 3. Prior art, read first

In the exact sources the project builds (Linux 7.3.4, the tree of the KASAN pin on the test host,
`~/e13/kcache/linux-7.3.4`; 6.12 not re-read for this ADR), and in the project itself:

- **`faccessat2(2)`** (`fs/open.c`, `SYSCALL_DEFINE4(faccessat2, ...)`, `do_faccessat()`): the
  kernel's "may I?" for one path, by the real ids unless `AT_EACCESS`; it walks the path with
  the search checks and asks `inode_permission()`, so the LSM's `inode_permission` hook, but not
  `security_file_open()` (called from `do_dentry_open()`). One system call per candidate; it
  follows symbolic links and `..` freely, so a caller-supplied path can leave the domain unless
  user space sanitizes it. The project's walk floor already uses it
  (`python/src/moobfs/scan.py`, `os.access(..., effective_ids=...)`).
- **`openat2(2)` with `RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS | RESOLVE_NO_XDEV`**
  (`include/uapi/linux/openat2.h`; `LOOKUP_BENEATH`, `LOOKUP_NO_SYMLINKS`, `LOOKUP_NO_XDEV` in
  `include/linux/namei.h`): a real open, with `security_file_open()`, confined to the starting
  directory. The exact semantics of "could the caller open it", at the cost of a file object per
  candidate.
- **io_uring** (`IORING_OP_OPENAT2`, `IORING_OP_STATX` in `include/uapi/linux/io_uring.h`): batches
  the system calls of either loop into one submission. It removes the per-call transition, not
  the per-file walk; it can be disabled by the administrator (`kernel.io_uring_disabled`,
  `io_uring/io_uring.c`).
- **`name_to_handle_at(2)` / `open_by_handle_at(2)`** (`fs/fhandle.c`, `may_decode_fh()`): opening
  by identifier needs `CAP_DAC_READ_SEARCH`, because a handle skips the path and so the search
  permission of every directory above the file; since the relaxation for unprivileged callers,
  only directories, and only where the caller could mount or bind-mount the subtree. The kernel's
  own position: an identifier is not a permission. The MoobFS layer has no `export_operations`
  (no `s_export_op` in `layer/`), so handles of its files cannot be decoded at all.
- **XFS bulkstat** (`fs/xfs/xfs_ioctl.c`, `xfs_ioc_bulkstat()`): many inodes' metadata in one
  call, for `CAP_SYS_ADMIN` only, for the same reason; and it skips a vanished inode instead of
  failing (ADR-0065's reading of `xfs_bulkstat_one_int()`, references §121).
- **`statx(2)`**: one path per call, and it checks no read permission on the file; not a check.
- **Landlock** (`include/uapi/linux/landlock.h`, `LANDLOCK_ACCESS_FS_READ_FILE`) and path-based
  LSMs decide at open on the path; `inode_permission()` does not consult them. This is
  `docs/security-property.md` H5 for `QUERY2` already (steps `pathlsm`, `sandboxquery`): an
  in-kernel check built on `inode_permission()` inherits H5, a loop of `openat2()` does not.
- **GUFI** (references §2, ADR-0009): an index whose tree mirrors the source tree's directory
  permissions, so the operating system's own check on the index's directories filters what a
  query may see. It filters what it indexed; it does not check candidates that come from outside,
  which is this ADR's case.
- **The NFS `ACCESS` operation** (RFC 8881 §18.1): the client asks the server which of several
  access bits one file grants, a batch over permissions of one file, not over files. Noted for
  the reply's shape (a bitmap), not used.
- **MoobFS's own per-result check**, `caller_may_read()` in `layer/index.c`: for a recorded path
  relative to the domain descriptor, `vfs_path_lookup()` with `LOOKUP_NO_XDEV |
  LOOKUP_NO_SYMLINKS` under a `rename_lock` sequence retry, the inode number and lower
  generation compared, `inode_permission(MAY_READ)` on the file, `MAY_READ` on each directory
  between (`caller_may_list_above()`), and the `getxattr` authorization of each term
  (`caller_may_get_terms()`); its errors are sorted by ADR-0065 (`check_err_omits()`). It is
  exactly the per-candidate check a batch needs, already reviewed and tested (steps
  `checkerror`, `scopedquery`, the fallback steps), with one addition for paths that come from
  the caller rather than from the index: `LOOKUP_BENEATH`.

## 4. Options

Common to B, C and D: the call is made on an open descriptor of a domain directory (or, scoped,
a directory below it, ADR-0054), after the same `MAY_EXEC | MAY_READ` check on it as `QUERY2`;
the reply is one bit per candidate (§2); an error that ADR-0065 calls operational refuses the
whole call in the cases ADR-0065 refuses `QUERY2`, and otherwise leaves the candidate "not".

### A. User space: a loop of `faccessat2()` or `openat2()` (the baseline)

The library takes the candidates and asks the kernel one at a time: `faccessat2(dirfd, path,
R_OK, AT_EACCESS | AT_SYMLINK_NOFOLLOW)` after rejecting absolute paths and `..` components, or
`openat2(dirfd, path, O_RDONLY | O_CLOEXEC, RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS |
RESOLVE_NO_XDEV)` and `close()`; optionally batched through io_uring where enabled.

- *Reveals*: nothing new; the library reduces each answer to one bit.
- *Cost*: one or two system calls and one path walk per candidate; no read, no parse. Not
  measured; the first smoke's open-only `post` (§1) is the nearest number.
- *Locking*: none of the layer's.
- *Limits*: none; the caller's own loop.
- *Semantics*: `openat2()` is exactly "could open it" (with `security_file_open()` and path-based
  LSMs); `faccessat2()` is the DAC and inode-LSM answer, without the directory listing rule.
- *UAPI*: none. Library: `Domain.readable(paths)` (and the MCP server's use of it).
- *Tests*: offline against a stand-in; on Linux, equal to an oracle of `open()` as each user over
  the realistic series' tree, including denied, absent, symbolic link, `..` and mount cases.
- *Effort*: S.

### B. A new ioctl on the domain that takes relative paths

`MOOB_IOC_CHECK` (name to be decided) on the domain descriptor: a header (version, flags, count,
reserved fields that must be zero), a user pointer to `count` NUL-terminated paths of at most
`MOOB_QUERY_PATH_MAX` (256) bytes each, and a user pointer to a bitmap of `count` bits that the
kernel fills. Each path is copied in one at a time (`strncpy_from_user()`, no allocation of the
whole list) and checked with `caller_may_read()` plus `LOOKUP_BENEATH`, with permissions always
on (no homogeneity shortcut: the candidates are not the index's, so the rule's guarantee does
not cover them), and nothing of the index used.

- *Variant B+, with terms*: the request also carries up to `MOOB_QUERY_MAX_TERMS` terms of
  `struct moob_query_term`, ANDed, evaluated on each readable candidate by `getxattr` of the
  lower file after `caller_may_get_terms()`; the bit then means "readable and matching". This is
  what `post` does in user space today (it reads each file to match its metadata), and it is
  close to "`QUERY2` restricted to a candidate set, checked one by one", without the
  homogeneity misses.
- *Reveals*: one bit (§2); with B+, a match only for a readable file whose term names the
  caller may read.
- *Cost*: one system call for the batch; per candidate a path walk (usually in the dentry cache,
  under RCU), one `inode_permission()`, the directory checks, and with B+ one `getxattr` per term.
  No file object, no data read, no JSON. Expected to be well below A's `openat2()` loop and
  near `faccessat2()`'s per candidate; **not measured**, and the gain over A is the per-call
  transition and, with B+, the parse; it must be shown, not assumed (step 1).
- *Locking*: no `query_sem`, no index lock (the index is not read; `caller_may_read()` already
  asserts `query_sem` is not held). `rename_lock` sequence retries per candidate, as today;
  `cond_resched()` between candidates; `fatal_signal_pending()` ends the call with `EINTR` and
  no bitmap (ADR-0065's rule for `EINTR`).
- *Limits*: `count` at most 4096 (`MOOB_QUERY_MAX_LIMIT`, the largest answer `QUERY2` gives), so
  that one call's work is bounded like a query's; more is `EINVAL`; the caller splits.
- *UAPI*: a new command number on magic `'M'`; a versioned request; reserved fields zero;
  `GET_INFO` gains a capability flag so the library chooses B or A without a probe.
- *Semantics*: H5 holds (path-based LSMs not consulted), as for `QUERY2`; the library documents
  that a confined caller should use A's `openat2()` loop.
- *Tests*: a suite step on ext4, btrfs and XFS: equal to an `open()` oracle as each of several
  users over a tree with modes, ACLs, owners, symbolic links, `..`, absolute paths, mount points,
  names longer than 256 bytes, vanished and renamed candidates, and a rename race (as
  `scopedquery` widens one); the no-disclosure case (a denied and an absent candidate give the
  same bit and, with B+, a denied file with a matching value gives "not"); invalid inputs
  (count 0 and over the limit, reserved bits, bad pointers, unterminated paths); fault injection
  through `checkerror`'s `dm-error` set-up for ADR-0065's rules; a negative round (the step fails
  with `LOOKUP_BENEATH` removed, and with the permission check removed); KASAN and lockdep (it
  walks paths and takes references in a loop).
- *Effort*: M.

### C. A new ioctl that takes inode identifiers

The same call with `(ino, generation)` pairs, as `QUERY2`'s results carry. The kernel needs a
path to check the directories above a file: it would take the recorded path from the domain's
index (only for files the index holds, and only in a built domain) or decode the identifier on
the lower with its `export_operations` and reconnect the dentry.

- *Reveals*: nothing more than B if the check goes through the recorded path; decoding on the
  lower without the path would skip the directories' search permission, which is why
  `open_by_handle_at()` needs `CAP_DAC_READ_SEARCH` (§3), and is rejected.
- *Cost*: an index lookup by inode under `query_sem` per candidate, then B's walk.
- *Locking*: `query_sem` held for the lookups, released before the walks (as `query_run()`
  does), so more lock traffic than B.
- *Limits*: only files with typed attributes in a built domain have a record; a candidate the
  index does not hold is "not", a silent miss of the kind ADR-0063 removes elsewhere. And the
  identifier is not stable for a hybrid: `moobfs.publish` replaces a file by rename (journal
  0387), which gives it a new inode, so a vector store keyed by inode goes stale on every
  update. Applications key by path or by their own key, which is a path in MoobStore's layout.
- *UAPI*, *tests*: as B, plus stale identifiers.
- *Effort*: M, for less coverage than B.

### D. A `QUERY2` term "path IN list" or "id IN list"

A new term operator whose value is a list of paths or keys, so that `QUERY2` returns only the
listed files that match.

- *Reveals*: as `QUERY2`.
- *Cost*: `QUERY2`'s; cheap in a homogeneous domain, because there is no per-result check.
- *Limits*: it answers from the index, so it **inherits the homogeneity rule's misses**: it is
  `pre` with a filter, and `pre` missed 1366 in the realistic smoke where `post` missed 1. A
  term's value is at most 1024 bytes (`MOOB_QUERY_VALUE_MAX`), a few paths; a real list needs a
  new term layout. It is also an instance of E20's IN term, which ADR-0042 would order separately.
- *UAPI*: a new operator and a variable-length term; `QUERY2_BATCH` and `QUERY3` affected.
- *Effort*: M, and it does not answer this ADR's question until ADR-0063 feature 2 lands.

## 5. Summary

| | A (user-space loop) | B (paths) | B+ (paths and terms) | C (identifiers) | D (`QUERY2` IN term) |
| --- | --- | --- | --- | --- | --- |
| Reveals more than `open()` | no | no | no | no (through the record) | no |
| Homogeneity misses | none | none | none | files without a record | as `pre` |
| Path-based LSMs (H5) | honoured by `openat2()` | not consulted | not consulted | not consulted | not consulted |
| System calls per batch | 1–2 per candidate | 1 | 1 | 1 | 1 |
| Kernel change | none | new ioctl | new ioctl | new ioctl | new term layout |
| Effort | S | M | M | M | M |

## 6. Recommendation and decisions for the maintainer

**Recommendation: A first, measured; then B+ only if the measurement asks for it.**

1. **Step 1 (library, no kernel change, S).** `Domain.readable(paths, terms=None)` in the Python
   library: the `openat2()` loop (exact `open()` semantics, H5 honoured), a `faccessat2()` loop as
   a faster variant where the caller accepts the inode-permission answer, and, with terms, a
   `getxattr` of each term on the readable ones (no JSON parse). The mem0 hybrid's `post` path
   uses it; the series runs again with `post` on it, `post` as today and `pre`, at S1 and at the
   largest scale the test host allows, with ADR-0061 §7's method if it is the campaign, or
   labelled exploratory if not.
2. **Rule for step 2.** Write the kernel feature (B+) only if, at the larger scale, the library's
   check still costs more than a stated share of `post`'s Q2 latency (proposal: more than half
   of the gap between `post` and `pre`), and a profile shows that the share is per-call
   transitions or user-space work that B+ removes, not the path walks B+ would also do. If the
   rule does not fire, E19 closes with step 1 and this ADR records why.
3. **Not C, not D**, for the reasons in §4: identifiers are not stable for hybrids and need the
   index's coverage; an IN term inherits the homogeneity misses (D may return as part of E20 or
   after ADR-0063 feature 2).

What the maintainer must decide:

1. Whether to accept the two-step plan, or ask for B+ directly.
2. **The semantics of "readable"** for B/B+: `open()`'s (search on the directories, read on the
   file; recommended, since the caller already holds the name) or `QUERY2`'s (also read on every
   directory between, `caller_may_list_above()`). The library's A follows `open()`'s.
3. Whether the reply stays one bit (recommended), or also says "absent" for files the caller may
   see: rejected here because it would need a second, permission-aware distinction for nothing a
   hybrid uses.
4. The batch limit (4096 proposed) and the decision rule's threshold in step 2.
5. Whether the hybrid's vector store keeps paths (as the mem0 series does) as the candidates'
   names; the batch check assumes it.

## Decision (2026-12-31)

The maintainer accepted the two-step plan of §6 on 2026-12-31: step 1, `Domain.readable()` in the
library and the mem0 series measured again, first; step 2, the kernel feature B+, only if step
1's rule fires. For B/B+, "readable" has `open()`'s semantics, the reply is one bit per
candidate, the batch limit is 4096 and the rule's threshold is half of the gap between `post`
and `pre`. Question 5 (paths as the candidates' names) stays open until step 1's measurement.
The priorities of roadmap items E19 to E25 proposed in journal 0406 were accepted as written.

**Dated note (2027-01-02): step 1 implemented, not yet measured** (journal
[0413](../history/0413-adr0067-step1-domain-readable.md)). `Domain.readable(paths, terms=(),
method="open")` and `Scope.readable` in the Python library (`python/src/moobfs/readable.py`), as
§4 A and §6 step 1 describe it: the `openat2()` loop by default, the `faccessat2()` loop as
`method="access"`, terms read with `getxattr` through the opened descriptor, one bit per
candidate, at most 4096 candidates, `open()`'s semantics. No change to `layer/`, `include/` or
the UAPI. Within step 1 the journal fixed what this ADR left to the library: a name that is
absolute, has an empty, `.` or `..` component, or is longer than 255 bytes is "not" before any
system call (so both methods and a later step 2 give the same bit); terms go with
`method="open"` only; an attribute the caller may not read makes the candidate "not"; an error
that concerns one candidate makes it "not", any other refuses the call. The mem0 hybrid gained a
third read path, `check` (`post`'s order with `Domain.readable`), beside `post` and `pre`,
which are unchanged. Offline tests only, on macOS, with ten negative rounds; the Linux tests
(the `openat2()` path, an `open()` oracle, a second uid) were skipped there. The measurement of
§6 step 1, on which the rule for step 2 depends, has not been run: the test host was not
reachable. Question 5 stays open.

## 7. Non-goals

- Ranking, similarity or vectors in the kernel.
- A check for writing, or for any access other than reading.
- Making the vector store itself permission-aware: the hybrid's points (space, key, path) remain
  outside the kernel's permission, as `config-mem0.md` states.
- Replacing `QUERY2`: the batch answers "which of these", not "which files match".
