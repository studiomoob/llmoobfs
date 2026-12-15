# ADR-0053 — Queries under path-based security modules (Landlock, AppArmor, TOMOYO)

Date: 2026-12-15. Status: **accepted** on 2026-12-15 by the maintainer, as recommended: option A
now; option E is the next kernel-feature candidate, with its own ADR; option D is tracked; B2 and
C are rejected. See [Decision](#decision-2026-12-15). The proposal below is kept as it was
written. Estimated effort: S (hours) for this proposal. The options carry their own estimates
below. These are estimates, not labor time.

*Status as first written, 2026-12-15:* "proposed. It is not accepted and nothing in it is
implemented. The decision is the maintainer's."

Numbering: `main` ends at ADR-0049 and other local branches use numbers up to ADR-0052, so this
proposal takes 0053. The number is confirmed when the batch is integrated.

`layer/` is frozen until 2026-12-17 11:21 BRT. This ADR changes no code, no `include/` header
and no UAPI. Every option that touches the kernel would enter later, under
[ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md): one kernel feature at
a time, each with its own accepted ADR.

Builds on [ADR-0008](0008-query-directory-authorization.md) (its "related gap"),
[ADR-0009](0009-query-role-and-user-space-index.md) ("Landlock is not consulted") and
[ADR-0011](0011-threat-and-credential-model.md) item 3. It replaces none of them.

## Context

### What is observed

`QUERY2`, `QUERY2_BATCH` and `QUERY3` are ioctls on an open descriptor of a domain directory
(`docs/spec-query-v2.md` §4). They check `MAY_EXEC | MAY_READ` on that directory. In a homogeneous
domain they answer from the index with no check per result. In a domain in fallback, or when an
inode-labelling module is active (SELinux, Smack; `lsm_labels()` in `layer/index.c`), each
result is checked by `caller_may_read()`, which:

- resolves the result's path from the query descriptor with the caller's credentials
  (`vfs_path_lookup()`, `LOOKUP_NO_XDEV | LOOKUP_NO_SYMLINKS`);
- requires `inode_permission(MAY_READ)` of the file and of every directory on the way;
- for terms, ordering and projection, requires `vfs_getxattr()`.

Path-based modules do not filter the answers. This was measured three times:

- **Journal 0030** (v1 `QUERY`, 6.12, Landlock ABI 6): the query returns files whose `open()`
  fails with `EACCES`, and `getxattr` of them works.
- **Journal 0220** (`QUERY2`, Debian 6.12.111): the same.
- **Journal 0344** (agent tool trials, 7.3.4 guest, ruleset shapes taken from agent sandboxes).
  The ruleset allowed listing beneath `alice` and file reads only beneath `alice/public`. Under it,
  `QUERY2` named all ten files of the domain, and `QUERY3` returned the `codename` values of the
  five files whose `open()` is refused. Mount-based hiding did hide them: a tmpfs over a
  directory, or a bind of `/dev/null` over a file. The walk does not cross into another mount.

The FAQ (question 6) and ADR-0011 item 3 document this gap. Their argument is that Landlock
restricts neither `getxattr` nor `stat`, so a query reveals what those calls already reveal, and
file content stays protected.

### Who is affected

The adversary is a process that runs as a uid allowed to read the domain, but under a
path-based policy narrower than that uid. Today this is mostly an **AI agent sandbox**:

- Codex CLI's Landlock mode;
- Claude Code's sandbox runtime, with its deny-read lists, if it is ever built on Landlock rather
  than on mounts;
- a custom ruleset written for a coding or memory agent;
- an AppArmor or TOMOYO profile around a service.

The operator expects that a file the agent cannot `open()` is also hidden from it. Through a
query, the agent still learns:

- names and inode numbers;
- whether a predicate matches, and the order of results;
- `count` and `truncated`;
- with `QUERY3`, up to four attribute values per result.

File content stays protected.

### What the kernel's own interfaces do (prior art, Linux 7.3.4 sources)

Read from the upstream v7.3.4 sources, not run (`docs/references.md` §91; the section number,
like the ADR number, is confirmed at batch integration). The 6.12 and 7.0 trees
of the matrix were not read for this ADR.

- **Landlock's hooks** (`security/landlock/fs.c`):
  - mount hooks: `sb_mount`, `move_mount`, `sb_umount`, `sb_remount`, `sb_pivotroot`;
  - path hooks for changes: `path_link`, `path_rename`, `path_mkdir`, `path_mknod`,
    `path_symlink`, `path_unlink`, `path_rmdir`, `path_truncate`, plus `unix_find`;
  - file hooks: `file_open`, `file_truncate`, `file_ioctl`, `file_ioctl_compat`,
    `file_set_fowner`.

  It registers none of these: `inode_permission`, `inode_getattr`, `inode_getxattr`,
  `inode_listxattr`, `file_permission` or `path_notify`. Reads are therefore decided only at
  `open()`, by `LANDLOCK_ACCESS_FS_READ_FILE` and `LANDLOCK_ACCESS_FS_READ_DIR`. Its ioctl hook
  restricts only device files (`LANDLOCK_ACCESS_FS_IOCTL_DEV`), so an ioctl on an already-open
  directory is never checked.
- **The scope of `READ_DIR`.** Landlock grants it "beneath" a directory: on the directory and on
  everything below it (`include/uapi/linux/landlock.h`). A process that may open a domain
  directory with `O_RDONLY` may therefore list every directory of the domain. Under Landlock
  alone, the names `QUERY2` returns are names that `readdir` would also return. The values are
  ones that `getxattr` would return. The exception is a descriptor the process got before
  `landlock_restrict_self()` or through `SCM_RIGHTS`. With that descriptor it can query the
  domain, but its `openat()` of a subdirectory is still checked by path.
- **`stat`, `getxattr`, notifications and `readdir`.**
  - `vfs_getattr()` calls `security_inode_getattr()` (`fs/stat.c`).
  - `getxattr` calls `security_inode_getxattr()` (`fs/xattr.c`).
  - `fanotify_mark` and `inotify_add_watch` call `path_permission(MAY_READ)` and
    `security_path_notify()`.
  - `iterate_dir()` calls `security_file_permission(MAY_READ)` (`fs/readdir.c`).

  Landlock hooks none of these. The UAPI header lists `stat`, `chdir`, `access` and `setxattr`,
  among others, as calls it cannot restrict yet.
- **AppArmor** (`security/apparmor/lsm.c`) registers `inode_getattr` (`AA_MAY_GETATTR`) and
  `file_open`, and no `inode_getxattr` hook. Its rules are per path and can deny a subdirectory
  that a broader rule would allow. So under AppArmor a query can name files in a directory the
  profile refuses to list, which `readdir` would not show. This was not tested. Journal 0290 ran
  AppArmor once, for the layer-path and lower-path rule.
- **TOMOYO** (`security/tomoyo/tomoyo.c`) registers `inode_getattr`, `file_open` and
  `file_ioctl`. Its ioctl hook checks the command number on the descriptor's path, so a TOMOYO
  policy can already refuse the query ioctls on a domain directory.
- **What a module can call.** Linux has no read-side `security_path_*` hook. The path hooks guard
  changes, and only `security_path_mknod`, `_mkdir`, `_unlink` and `_rename` are exported. The
  module reaches the read-side decisions only through exported VFS helpers:
  - `vfs_getattr()`, which runs `inode_getattr`;
  - `vfs_getxattr()`, which runs `inode_getxattr`;
  - `inode_permission()`, which runs `inode_permission`;
  - `dentry_open()`, which runs `file_open`.

  Only `file_open` carries Landlock's read decision today.
- **No API says whether a process is landlocked.** `landlocked()` and
  `landlock_get_current_domain()` are static inline functions in the private header
  `security/landlock/cred.h`, and nothing about the domain is exported. Landlock also implements
  no `getselfattr`; AppArmor does.
- **`O_PATH` skips the open hook.** `do_dentry_open()` returns for `O_PATH` before
  `security_file_open()` (`fs/open.c`). `ioctl(2)` refuses an `O_PATH` descriptor with `EBADF`
  (`CLASS(fd)` in `fs/ioctl.c`). An `O_PATH` descriptor is therefore never checked by Landlock,
  and cannot carry a query.
- **Upstream metadata right.** [landlock-lsm/linux issue 11](https://github.com/landlock-lsm/linux/issues/11)
  is open. Series were posted in August 2022, in April 2026 (chmod and chown rights) and in
  September 2026. A v2 of the last one was posted on 2026-10-15 against `-next`: "landlock: Add
  READ_METADATA and WRITE_METADATA access rights", 18 patches. `READ_METADATA` would cover:
  - `stat` and its relatives;
  - `getxattr`, `listxattr` and POSIX ACL reads;
  - `FS_IOC_GETFLAGS`, `FS_IOC_FSGETXATTR` and `file_getattr(2)`.

  It renames `inode_getattr` to `path_getattr`. It is not in 7.3.4: `landlock.h` there ends at
  `LANDLOCK_ACCESS_FS_RESOLVE_UNIX`. The series does not say that it would restrict listing a
  directory.

## Options

Each option is judged on:

- correctness (what it hides, and under which module);
- cost on the hot path (the homogeneous domain without per-result checks);
- complexity;
- UAPI impact;
- the tests that would prove it.

Cost figures come from journal 0319: S6, uid 1001, medians of p50. A homogeneous domain answers
the ordered top-20 shape in 31.2 µs and `kind = note` in 1 041.8 µs. The same domain in fallback
answers in 58.9 µs and 5 335.4 µs.

### A. Keep the behavior and document it (status quo, FAQ question 6)

- **Correctness.** It hides nothing new. Under Landlock alone, the answer stays within what
  `readdir` and `getxattr` give a process that may open the domain directory. The exception is
  the inherited-descriptor case above. Under AppArmor and TOMOYO, a query can go beyond what
  `readdir` shows.
- **Cost.** None.
- **Complexity.** Documentation only.
- **UAPI.** None.
- **What to document**, for sandbox authors (`docs/client-contract.md`,
  `docs/container-integration.md`, FAQ question 6):
  - a query reveals the names, matches and indexed values of a whole domain to any process that
    may open the domain directory;
  - mounts hide what a query must not name: tmpfs, a bind of `/dev/null`, `InaccessiblePaths=`;
  - a ruleset that grants `READ_DIR` on a domain grants its names;
  - a seccomp filter can refuse the query ioctl numbers;
  - TOMOYO can refuse them by path.
- **Tests.** The journal 0344 sandbox trial as a documented-behavior step: `QUERY2` names the
  refused files under the Landlock shape and hides the mounted-over ones. A seccomp shape that
  refuses `MOOB_IOC_QUERY2`, `MOOB_IOC_QUERY2_BATCH` and `MOOB_IOC_QUERY3` with `EPERM`.
- **Effort.** S.

### B. A per-result check that calls the module's own hook for each candidate

`caller_may_read()` already builds the layer path that the calling process would see, as a real
`struct path` on the query's mount. That is the path AppArmor checks for that process
(journal 0290). It also already retries against renames with the `rename_lock` sequence. The
missing piece is a call that reaches a path-based hook. Linux has no read-side `security_path_*`
hook to call, so there are two variants:

- **B1: `vfs_getattr()` on each candidate.**
  - Reaches `inode_getattr`, so AppArmor and TOMOYO.
  - Reaches nothing of Landlock today. It would reach Landlock's `READ_METADATA` through
    `path_getattr` if the series lands.
  - Costs one hook call and one `getattr` of the lower per result. The lower `getattr` is
    already asked as the caller since ADR-0040.
  - It is correct only where a hidden file is also one the module refuses to `stat`.
- **B2: `dentry_open(O_RDONLY)` of each candidate with the caller's credentials.**
  - This is the only call that carries Landlock's `READ_FILE` today.
  - Per result it allocates a `struct file`, opens the lower file and needs a deferred `fput`.
  - It emits `FS_OPEN` events and can wait on a fanotify listener's `FAN_OPEN_PERM` answer.
  - It can write an audit record for each refused candidate, and Landlock logs denials since
    ABI 7.
  - It must run outside the index lock, as checks already do since ADR-0048.

In both variants the check runs only on the per-result path. Since no API says whether a caller
is confined (see C), covering the homogeneous fast path means one of two things:

- checking every result whenever such a module is built in, as Debian and Ubuntu build Landlock
  and AppArmor. The hot path would go from 31 to 59 µs on top-20 shapes, and about 1.0 to 5.3 ms
  on large answers, before the cost of the hook itself;
- or a mount option that turns it on, which is a new administration surface.

Under Landlock, B2 would be stricter than `readdir`: it would hide names that the process may
list. That matches "results the caller could read", but it is not Landlock's own model.

- **Complexity.** Low for B1. High for B2, because of open side effects and failure modes inside
  a query (`ENFILE`, `EINTR` from a permission event).
- **UAPI.** None. Only the set of results changes, as with SELinux today.
- **Tests.**
  - B1: an AppArmor profile that denies a subdirectory of a domain; per-result checking on and
    then off; the negative round shows the name without the check.
  - B2: the journal 0344 Landlock shape gives 5 results instead of 10.
  - Both: a fanotify `FAN_OPEN_PERM` listener during a query; KASAN and lockdep; the cost table
    of journal 0319 again.
- **Effort.** B1: M. B2: L.

### C. Refuse queries when the caller is Landlock-restricted (fail closed)

- **Correctness.** It would hide everything from a confined caller and nothing from others.
- **Feasibility.**
  - In 7.3.4 an external module cannot tell: the domain is private to Landlock (see the prior-art
    section above).
  - Refusing whenever Landlock is built in disables queries for every user of the stock Debian
    and Ubuntu kernels.
  - Refusing in the client library is cooperative, so a hostile agent skips it.
  - Probing with a throwaway `dentry_open()` of the domain directory proves nothing:
    `READ_DIR` is already granted there.
- **Cost.** None, where feasible.
- **UAPI.** A new errno meaning (`EACCES` from a query on a readable domain).
- **Tests.** None possible without an upstream helper.
- **Effort.** L, and upstream-dependent: a Landlock helper or LSM attribute would first have to
  be proposed and accepted. The sandbox can fail closed today without the layer, through seccomp
  on the ioctl numbers (option A).

### D. Wait for Landlock's metadata access right and use it

- **Correctness.** When `READ_METADATA` lands, a caller denied it beneath a path would be
  refused `stat` and `getxattr` there. Once the layer calls a hook that reaches the right,
  answers would match what those calls give. That would close the "values" half for Landlock:
  - B1 (`vfs_getattr()`, `path_getattr`) on the per-result path;
  - `vfs_getxattr()`, which `caller_may_getxattr()` already calls for terms and projected names.

  The names half stays as it is, since `READ_DIR` still governs listing.
- **Limits.**
  - It needs per-result checking to be on for such callers, which raises the same fast-path
    question as B.
  - The supported kernels 6.12, 7.0 and 7.3 never receive the right.
  - The hook names and semantics may change before merge.
- **Cost.** As B1, when on.
- **UAPI.** None.
- **Tests.** A ruleset that handles `READ_METADATA` and denies it beneath `alice/secret`:
  - `QUERY3` returns no values from there, or omits those results, whichever the accepted rule
    says;
  - `getxattr` is refused the same way, as the oracle;
  - the negative round runs without the check.
- **Effort.** S to M of our own work once the right is in a release we build against, plus an
  open-ended wait upstream.

### E. Bound a query by a directory that the caller opened for reading

Let a query run on any directory inside a domain, not only on the domain directory, and answer
only results beneath it. The scope is the descriptor that the ioctl is issued on. It must be a
directory opened with `O_RDONLY`, because an `O_PATH` descriptor is checked by no module and
carries no ioctl (see the prior-art section above). Landlock's existing `READ_DIR` check at that
`open()` then bounds the query exactly as it bounds `readdir`. A sandbox can grant `READ` beneath
`alice/public` and nothing on `alice`:

- the agent can query `alice/public`;
- it cannot open `alice`, so it cannot query the whole domain.

The query stays an ioctl, so the sandbox does not have to change. With AppArmor, the open of the
scope directory is checked by path too.

- **Correctness.**
  - It bounds names and values by Landlock's own listing rule.
  - It does not separate `READ_FILE` from `READ_DIR`: a sandbox that grants `READ_DIR` on the
    domain still grants its names. The same is true of `readdir` today.
  - It does not bound an AppArmor profile that allows `alice/` and denies `alice/secret/`.
  - Homogeneity is judged per domain, so a subset of a homogeneous domain stays valid with no
    per-result check.
  - A file renamed out of scope between the index and the answer falls under the existing TOCTOU
    contract.
- **Cost.**
  - Unscoped queries: none.
  - Scoped queries: one prefix test per candidate on the path that `result_path()` already
    builds. The scan still walks the domain's partition, so the work is that of the domain and
    the answer that of the subtree.
  - A later per-directory index could remove that, but it is not proposed.
- **Complexity.** Moderate:
  - the scope check;
  - the cursor digest must include the scope;
  - `count` and `truncated` refer to scoped results;
  - `QUERY2_BATCH` applies one scope to all its requests.
- **UAPI.** A semantic extension. A descriptor other than a domain directory now returns
  `ENOTTY`. Under E it would answer for its subtree, or the extension would sit behind a request
  flag if the maintainer prefers that a caller opt in. This needs:
  - a specification in `docs/spec-query-v2.md`;
  - tests of invalid inputs (a scope outside any domain, a scope on another mount, a file
    descriptor, an `O_PATH` descriptor);
  - a compatibility decision. An old module answers `ENOTTY` to a subdirectory descriptor, which
    a client can detect and fall back from.
- **Tests.**
  - The journal 0344 Landlock shape rewritten as "`READ` beneath `alice/public`": `open(alice)`
    is refused and the scoped query answers exactly the five public files.
  - Equivalence of a scoped query with the unscoped answer filtered by prefix, over random trees.
  - Renames into and out of the scope during queries.
  - Cursor `ESTALE` when the scope changes.
  - The VM suite, KASAN and lockdep.
  - A negative round: without the scope filter, the scoped test sees the other files.
- **Effort.** M.

## Recommendation (proposed, for the maintainer to decide)

1. **Now: A.** Keep the behavior. Rewrite the guidance so a sandbox author reads it as one rule:
   a query reveals what listing and `getxattr` reveal to a process that may open the domain
   directory. Hiding is done by mounts, by not granting `READ_DIR` on the domain, or by a
   seccomp or TOMOYO refusal of the query ioctls. Add the journal 0344 shapes and a seccomp shape
   as documented-behavior tests. This touches no code under `layer/`.
2. **Next kernel feature candidate, after the freeze: E.** It makes Landlock's existing check
   bound the query in the form agent sandboxes already use, without guessing who is confined.
   It needs its own accepted ADR under ADR-0042, a UAPI specification and a compatibility
   decision.
3. **Track D, and pair it with B1 when it lands.** When `READ_METADATA` reaches a release we
   build against, a `vfs_getattr()` on the per-result path is the small change that makes
   answers follow it. Whether such callers force per-result checking is then decided with
   measurements.
4. **Not recommended: B2 and C.** B2 adds open side effects, permission-event waits and audit
   noise to every query result. C cannot be done without a new upstream interface, and its
   coarse forms disable queries for every user of stock kernels.

The AppArmor gap (a denied subdirectory inside a listable domain) is not closed by A, D or E.
Closing it needs B1 on every result for confined callers, which is an open question below.

## Decision (2026-12-15)

The maintainer accepted the recommendation on 2026-12-15:

1. **A, now.** The behavior stays. It is documented for sandbox authors as one rule, in
   [container-integration.md, section 6](../container-integration.md#6-agent-sandboxes-what-a-query-reveals),
   with one sentence in [client-contract.md](../client-contract.md) and in FAQ question 6. The
   step `sandboxquery` of `vm/suite.sh` asserts the documented behavior (journal 0346). No change
   to `layer/`, `include/` or the UAPI.
2. **E, the next kernel-feature candidate** once the `layer/` freeze ends (2026-12-17 11:21 BRT).
   It needs its own ADR under ADR-0042, with a UAPI specification and a compatibility decision.
   This ADR does not accept E's design.
3. **D, tracked.** When Landlock's `READ_METADATA` reaches a release that the project builds
   against, it is paired with B1, and whether such callers force per-result checking is decided
   then, with measurements.
4. **B2 and C, rejected**, for the reasons given in the recommendation.

The open questions below stay open.

*Note, 2026-12-15 (journal 0346):* the section "What is observed" above repeats journal 0344:
mount-based hiding hid the files. The step `sandboxquery` found that this holds only for a
domain answered with per-result checks. A homogeneous answer still names files under a tmpfs or
a `/dev/null` bind inside the domain, with their values: that is recorded exception R1 (ADR-0011
item 3, journal 0312, step `mounthide`). The likely reason for journal 0344's result, not rerun:
its fixture created the domain directory through the layer and then changed its owner and mode
there, which puts a domain in fallback until the next mount (spec-query-v2 §3, Q2a). The documentation of option A says so: a mount hides a
domain from queries only when it covers the domain directory or a directory above it.

## Open questions for the maintainer

- Should the contract promise anything about path-based modules, or only say that they do not
  filter queries?
- For E: should any descriptor inside a domain be accepted, or only with a request flag? Should
  a scope count as a new query for the cursor?
- AppArmor: is the gap above acceptable as documented, or is a mount option for per-result
  `vfs_getattr()` worth its administration cost? An AppArmor run with a denied subdirectory
  would measure the gap first.
- Should `QUERY3` drop projected values when a future `READ_METADATA` denies them while the name
  stays (as the per-name `denied` bits do for SELinux and Smack), or omit the result?

## Status of the evidence

- **Measured:** journals 0030, 0220 and 0344, Landlock only.
- **Read, not run:** the 7.3.4 sources above, and the upstream series status as of 2026-12-15.
- **Not tested:**
  - AppArmor with a denied subdirectory;
  - TOMOYO;
  - any option of this ADR.
