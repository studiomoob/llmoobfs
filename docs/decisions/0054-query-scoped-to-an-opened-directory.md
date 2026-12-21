# ADR-0054 — A query scoped to a directory the caller opened (ADR-0053 option E)

Date: 2026-12-15. Status: **accepted** on 2026-12-15 by the maintainer, with the answers to the
open questions below (journal 0347). Nothing in it is implemented or tested; implementation
waits for the batch released as v0.7.0-experimental (see "Decisions on the open questions").
The status line first read "proposed" on the same day. Estimated effort: S (hours) for this proposal; **M**
(one to three days) for the implementation, its specification and its tests, if accepted. These
are estimates, not labor time.

*Status note, 2026-12-18 (journal 0354):* **implemented locally** on the branch
`claudiofp/e14-scoped`, not yet in a pull request or on `main`, and not yet given the
AI-assisted review that ADR-0042 item 3.4 requires before the pull request. The specification
text of section 10 is now `docs/spec-query-v2.md` §4.7, with the implementation's precisions.
What was tested, the negative rounds, and the one point where the implementation is more
precise than section 3 (a search-only directory between `D` and `S` in a fallback domain) are
recorded in journal 0354. The decision text below is unchanged.

*Status note, 2026-12-19 (journal 0354):* the AI-assisted review of ADR-0042 item 3.4 was made
on 2026-12-18 (a Claude Code subagent, started without the author's notes; the same tool as the
author). It found nothing critical or high. The maintainer's decisions of 2026-12-18 on its two
questions are recorded as dated notes in sections 3 and 4 below, and the review's findings and
the changes they led to in journal 0354. Still local, not in a pull request.

*Status note, 2026-12-21 (journal 0364):* **implemented and on `main`**. The kernel part entered
in PR 245 (merge `07170030`, 2026-12-20), whose CI ran step `scopedquery` on every kernel of the
matrix, under KASAN/lockdep included; the Python library's `moobfs.Scope` and the MCP server's
`--scope` in PR 246 (`00633fd9`, 2026-12-21, journal 0361); the C tool's `moobfs query --scoped`
in PR 248 (journal 0362). Not yet in a tag: the stage-3 tag follows a new 72-hour campaign on a
`layer/` with this change. The two notes above are kept as written.

Numbering: `main` ends at ADR-0049, and other local branches use numbers up to ADR-0053, so this
proposal takes 0054. The number is confirmed when the batch is integrated.

`layer/` is frozen until 2026-12-17 11:21 BRT. This ADR changes no code, no `include/` header
and no UAPI. If it is accepted, the feature enters after the freeze under
[ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md): one kernel feature
at a time, in its own batch, with the specification text below moved into
`docs/spec-query-v2.md` in the same batch.

Follows from [ADR-0053](0053-queries-under-path-based-lsms.md), decision 2 (option E is the next
kernel-feature candidate, with its own ADR). Builds on `docs/spec-query-v2.md` §3, §4 and §9,
[ADR-0011](0011-threat-and-credential-model.md) (non-promise 3 and recorded exception R1),
[ADR-0025](0025-search-only-directories.md), [ADR-0047](0047-projection-ioctl-letter-and-scope.md)
and [ADR-0048](0048-query-yields-the-index-lock.md). It replaces none of them.

## Context

`QUERY2`, `QUERY2_BATCH` and `QUERY3` are issued on a descriptor of a **domain directory** `D`.
Any other descriptor gets `ENOTTY` (`query2_target()` in `layer/index.c`). The caller needs
`MAY_EXEC | MAY_READ` on `D`. In a homogeneous domain the answer comes from `D`'s partition
with no check per result (spec §3, §4.2). In a domain in fallback, or with an inode-labelling
module, each result is checked by `caller_may_read()`, which resolves the result's name from the
query descriptor with `LOOKUP_NO_XDEV | LOOKUP_NO_SYMLINKS`.

A process confined by path, as AI agent sandboxes are, is therefore all or nothing (ADR-0053):

- if it may open `D`, a query names every file of the domain, with matches and indexed values;
- if it may not, it cannot query at all.

This holds under Landlock, and under any confinement by mounts where only a subtree is visible.
A container that receives a bind mount of `alice/projects/x` cannot open `alice` and so cannot
query its own subtree.

ADR-0053 proposed option E: let a query run on a directory below `D` and answer only for files
below it. The open, with `O_RDONLY`, is where Landlock, AppArmor and the mount namespace already
decide. This ADR designs that option.

### Prior art (Linux v7.3.4 sources, read, not run)

Read from the upstream v7.3.4 tree (the newest pin of `.github/workflows/kasan.yml`). The 6.12
and 7.0 trees were not read. References: `docs/references.md` §92. (Dated note, 2026-12-15: the
6.12 and 7.0 trees were read afterwards; see
[Sources checked in 6.12 and 7.0](#sources-checked-in-612-and-70-2026-12-15).)

- **`openat2(2)` scoped resolution** (`fs/namei.c`, `include/uapi/linux/openat2.h`).
  - `RESOLVE_BENEATH` (`LOOKUP_BENEATH`) refuses a walk that leaves the starting directory:
    `nd_jump_root()` and `follow_dotdot()` return `EXDEV` at the root.
  - `RESOLVE_IN_ROOT` treats the descriptor as the root.
  - Both are `LOOKUP_IS_SCOPED`. After a `..`, `handle_dots()` checks `rename_lock` and
    `mount_lock`. If either moved during the walk, it returns `EAGAIN`: "userspace should retry
    or use some fallback". The kernel does not try to prove containment across a concurrent
    rename. It detects the rename and refuses.
  - `path_connected()` uses `is_subdir()` to detect a dentry renamed out of a bind mount's root.
- **`is_subdir()` and `d_ancestor()`** (`fs/dcache.c`). `is_subdir(new, old)` walks `d_parent`
  under RCU with a `rename_lock` read sequence. On a concurrent rename it walks again with the
  lock held. It is exported. `d_ancestor()` is the same walk with no locking.
- **`path_is_under()`** (`fs/namespace.c`). It is `is_subdir()` plus the climb from mount to
  parent mount (`is_path_reachable()`) under `mount_lock`. It is exported, and it is the test
  for a path that may sit on another mount.
- **`path_has_submounts()`** (`fs/dcache.c`). A `d_walk()` of the cached subtree under
  `mount_lock`. It returns true if any dentry below is a mount point *on that vfsmount*. It is
  exported, and autofs uses it. Its cost grows with the number of dentries cached below the
  directory.
- **`open_by_handle_at(2)` without `CAP_DAC_READ_SEARCH` in the initial namespace**
  (`fs/fhandle.c`).
  - `may_decode_fh()` requires `O_DIRECTORY`. It accepts the caller as privileged over the
    mount, or it requires `subtree_unobstructed()`: the mount is mounted, the caller holds
    `CAP_SYS_ADMIN` over its namespace, and `has_locked_children()` finds no locked mount below
    the descriptor's dentry.
  - `vfs_dentry_acceptable()` then walks `dget_parent()` from the decoded dentry up to the
    mount descriptor's root, with `HANDLE_CHECK_SUBTREE`. Its comment says that this is racy
    and "an approximation", because it takes no `rename_lock`.

  This is the closest kernel precedent for "answer for an object found by number, only if it
  lies below a directory the caller holds". It pairs an ancestor walk with a refusal when a
  mount could hide part of the subtree.
- **fanotify mark scope** (`fs/notify/fanotify/fanotify_user.c`). An unprivileged group may
  place only `FAN_MARK_INODE` marks. Mount, filesystem and mount-namespace marks need
  `CAP_SYS_ADMIN` in the group's user namespace. fanotify has no subtree mark: a scope wider
  than one inode and narrower than a mount is not offered to unprivileged callers, because it
  cannot be checked cheaply. It is the same cost problem as this ADR's.
- **Landlock's path walk** (`security/landlock/fs.c`, `is_access_to_paths_allowed()`).
  - Rules are tied to inode objects (`get_inode_object()` on `d_backing_inode()`), not to path
    strings.
  - An access is decided by walking `dget_parent()` from the target up to the real root,
    crossing mounts with `follow_up()`, and collecting each ancestor's rules.
  - So a grant "beneath `alice/public`" follows that directory's inode through renames. A scope
    test made on names, rather than on dentries, would not follow it.
- **The layer itself.** `moobl_rename_crosses_domain()` returns `EXDEV` for a directory rename
  that would change its depth or its domain (spec §5). So a scope directory never leaves its
  domain while it exists. `add_candidate()` already compares each result's name with the
  domain's name (`sc.prefix`, stage-3 review R7). `scope_path()` already strips a given number
  of leading components.
- **User-space indexers.**
  - Recoll indexes each path element as a positional term with the prefix `XP`
    (`src/rcldb/rcldb.cpp`). Its `dir:` filter becomes a phrase query over those terms
    (`SearchDataClausePath::toNativeQuery()`, `src/rcldb/searchdatatox.cpp`). This is the
    subtree-partition approach: the index answers a subtree directly, and a directory rename
    means reindexing what lies below it.
  - plocate (references §16) scans its whole database and shows a path only if the caller passes
    `access(R_OK | X_OK)` on each directory above it. This is the filter-per-result approach,
    with the scan cost of the whole database.

## Decision (proposed)

### 1. Request shape: the scope is the descriptor, opted into by a flag

- **New request flag** `MOOB_QUERY2_F_SCOPED` (bit 0 of `struct moob_query2.flags`, a field
  that is checked for zero today). In `QUERY3` it goes in `base.flags`.
- **With the flag**, `QUERY2`, `QUERY2_BATCH` and `QUERY3` accept a descriptor of the domain
  directory `D` or of any directory `S` below it, in the same domain. That directory is the
  **scope**.
- **Without the flag**, nothing changes: a descriptor that is not a domain directory gets
  `ENOTTY`.

No new command number, no new structure, no new field, and no second descriptor.

Why the descriptor and not a second descriptor in the request:

- The sandbox is meant to be able to deny `D`. A design that needs a descriptor of `D` plus an
  anchor descriptor would need exactly what the sandbox denies.
- The descriptor the ioctl runs on is the one the kernel already checked at `open()`. Landlock
  checks `READ_DIR` there, AppArmor its path rules, and the mount namespace decides what is
  reachable. An `O_PATH` descriptor skips `security_file_open()` (`fs/open.c`), and `ioctl(2)`
  refuses it with `EBADF` (`fs/ioctl.c`). So the scope always carries a module's open decision
  (ADR-0053, prior art).
- A descriptor number inside a request structure means an `fdget()` inside the query and a
  second object to keep alive. The descriptor of the call is already pinned for its duration.

Why a flag rather than accepting any subdirectory silently:

- A client that issues a query on a subdirectory by mistake keeps getting `ENOTTY`. It does not
  get a narrower answer that it takes for the whole domain.
- On an older module, a scoped request is refused, whichever descriptor carries it:
  - on `S`, `ENOTTY`, as today;
  - on `D`, `EINVAL`, because `flags` must be zero there.

  A client sees which one it got and can fall back.

**Batch.** Each request of a `QUERY2_BATCH` carries its own `flags`. If the descriptor is not
`D`, every request must carry the flag. A batch that mixes flagged and unflagged requests is
refused with `EINVAL` during validation, before anything runs.

**Discovery.** `GET_INFO` gains the flag `MOOB_FLAG_QUERY_SCOPED`, set when the module accepts
the request flag (compatibility rule 2). A sandboxed client may not be able to open the mount
root, where `GET_INFO` is issued. It detects the feature from the `ENOTTY` or `EINVAL` above
instead.

### 2. Authorization

On a scoped request, the kernel finds `D` by walking up from `S` (`where_is()`, as the domain is
found today) and checks, with the caller's credentials:

1. `MAY_EXEC | MAY_READ` on `S`. This is today's check, applied to the scope instead of `D`. It
   is the listing check of the scope, as `readdir` would make it.
2. `MAY_EXEC` on `D`. Without this, the scope is refused with `EACCES`.

Check 2 is what keeps the homogeneity rule sound. The rule guarantees that every process **able
to traverse `D`** can read each file in the partition, and every directory between `D` and the
file (spec §3, ADR-0025). It promises nothing to a process that holds `S` but cannot traverse
`D`.

Such a process exists. It could have received `S` through a bind mount, through `SCM_RIGHTS`,
or from before a `setuid`. Under condition 2 of the rule, a file of mode `0640` sits in a domain
of mode `0750`. A process in the "others" class that holds `S` would be named that file by a
homogeneous answer that it cannot read. So that process is refused.

Check 2 is a DAC and ACL check (`inode_permission()`). Landlock registers no `inode_permission`
hook (ADR-0053), so a landlocked agent with ordinary DAC rights passes it. Its confinement is
expressed by which `S` it could open, not by `D`.

The caller needs no `MAY_READ` on `D` and no permission on the directories between `D` and `S`.
Under the homogeneity rule, a process that traverses `D` already has read and search on all of
them.

`MAY_EXEC` on `D` is a check, not an open, so no module sees an open of `D`. That is intended:
the scope must not require what the sandbox denies.

The other limits are unchanged:

- build admission (ADR-0019);
- `index_build_work`;
- the deadline;
- the fair shares of the budget (ADR-0027).

A scoped query on a domain that is not built builds the whole domain, as an unscoped query does.
The authorization above comes first, so a caller refused here cannot make the domain be built.

### 3. What a scoped query answers

- **Results.** Exactly the results that the same request without the flag, on `D`, would return
  for the same caller, restricted to files whose single name lies strictly below `S`. "The same
  caller" means: with the same per-result checks when the domain is in fallback or a labelling
  module is active.
- **Paths are relative to `S`**, not to `D`. A client can then `openat(scope_fd, path)`,
  preferably with `RESOLVE_BENEATH`, without holding `D`. The names of the directories between
  `D` and `S` are not disclosed.
- **`count` and `truncated`** refer to scoped results only. Files outside the scope are left out
  silently and do not count, as candidates that fail a per-result check are left out today
  (spec §4.2).
- **`QUERY3`** returns values only for scoped results, under the same rules (spec §4.6).
- **A result whose name is unknown** (`MOOB_RES_PATH_UNKNOWN` today) is **left out** of a
  scoped answer. It cannot be placed inside or outside the scope. Today an unscoped answer gives
  such a result without a path. Giving it in a scoped answer would name, by inode number and
  values, a file that may lie outside the scope. This loses only completeness, which no query
  promises: answers already leave out heterogeneous files and files with several links
  (spec §3).
- **A result the scope descriptor cannot reach by its name is left out** (section 4). That
  includes a file below a mount that covers a directory inside `S` in the caller's namespace.
  So a scoped answer, unlike an unscoped one, respects mounts below the scope (section 6, R1).
- **A request flagged on `D` itself** returns the unflagged answer minus what the two rules above
  leave out: results whose name is unknown, and files the descriptor cannot reach by name, which
  in practice means files below a mount inside `D`. Its paths are relative to `D`, as today.

*Dated note, 2026-12-18 (maintainer's decision, journal 0354).* The first bullet holds as
written, in fallback too: the kernel also checks `MAY_EXEC | MAY_READ`, as for `D` in an
unflagged request, on every directory strictly between `D` and `S`, once per call, and refuses
the call with `EACCES` if one fails. Without that check, a caller that meets a search-only
directory between `D` and `S` in a domain in fallback was given files below `S` that the
unflagged answer on `D` leaves out, since section 4's per-result check asks `MAY_READ` from `S`
down only (the implementation's first reading, journal 0354, and review finding F3). Section 2's
sentence "The caller needs ... no permission on the directories between `D` and `S`" is
replaced by this note; `MAY_EXEC` alone on `D` is unchanged. The scoped answer is then always a
subset of what the unflagged request on `D` computes for the same credentials. The order of
errors on `S`, where the request is read before `ENOTTY` can be decided (`EFAULT` and a
malformed batch header's `EINVAL` come first), was accepted the same day; spec §4.7 records it.

### 4. The descendant test: a pre-filter on names, a proof by lookup

The reference meaning of "below `S`" is the layer's dentry tree, which is what the VFS and
Landlock see. Landlock follows `S`'s inode through renames (prior art). A test on names alone
would follow a name, so it cannot be the proof. Two stages:

1. **Pre-filter, under the index lock** (`add_candidate()`). At the start of the query the
   kernel takes `S`'s mount-relative name (`dentry_path_raw()`). It keeps a candidate only if
   the name that `result_path()` returns for it starts with that name followed by `/`. This is
   the comparison `add_candidate()` already makes against `D`'s name (R7). It rejects most
   candidates outside the scope for the cost of one `memcmp`. Like any other candidate, it
   then strips the leading components to get an `S`-relative name (`scope_path()`).

   A wrong verdict here costs only completeness, never soundness:
   - a candidate that is in `S` but carries a stale name is dropped;
   - a candidate that passes is not yet a result.
2. **Proof, with the index lock released**, where the per-result checks run today (ADR-0048).
   The kernel resolves the `S`-relative name from the scope descriptor with `vfs_path_lookup()`
   and `LOOKUP_NO_XDEV | LOOKUP_NO_SYMLINKS`, as `caller_may_read()` does from `D` today. The
   resolved object must:
   - be on the descriptor's mount and superblock;
   - carry the candidate's inode number.

   The answer is retried under the `rename_lock` sequence, as `caller_may_read()` retries it.
   `vfs_path_lookup()` makes the given directory the root of the walk (`fs/namei.c`), so a name
   cannot climb above `S`. A file is a result only if it was reached by walking down from `S`'s
   dentry, by name, at one moment.

   In a domain in fallback, or with a labelling module, this is the per-result check itself,
   anchored on `S` instead of `D`. `caller_may_list_above()` then asks `MAY_READ` from `S`
   down. In a homogeneous domain the proof is the lookup and the inode comparison only, with
   no permission or attribute check per result.

**Why not a name test guarded by generation counters** (a faster design, considered and
rejected here). The layer's rename makes three steps that are not atomic together
(`moobl_rename()` in `layer/main.c`):

1. `vfs_rename()` on the lower filesystem;
2. the index hook `moobl_index_renamed()`, which bumps `ix->move_gen` and marks the domain's
   recorded names stale;
3. after `moobl_rename()` returns, the VFS's `d_move()` or `d_exchange()` of the layer dentries.

A rebuild that runs between steps 1 and 3 records the names of the new tree, while the dentry
cache still shows `S` at its old name. A rebuild between 2 and 3 does the same. A
`RENAME_EXCHANGE` of `S` with another directory `X` in that window would make `X`'s files carry
`S`'s cached name. No counter read by the query moves between the moment it takes `S`'s name
and the moment it compares, so a name test would give `X`'s files to a caller bounded by `S`.
The window is narrow, but the module parameter `rename_end_delay_us` exists to widen exactly
that window in tests. The proof by lookup has no such window: the walk from `S`'s dentry sees
the dentry tree at one moment, and `vfs_rename()` serializes against it through the dentries'
sequence counts and `rename_lock`. If measurements show that the lookup costs too much, a
guarded name test is a later proposal, with that race as its first test.

**Renames racing the query.** A rename that completes before the call is reflected. One that
completes after is not. One concurrent with the call may or may not be reflected, on each
candidate separately. This is the existing time-of-check contract (spec §4.2). The proof adds
one guarantee: **no file is given unless it was below the scope's dentry at the moment of its
lookup.** A file renamed out of `S` after its lookup may still be returned. That is the same
contract as a `chmod` concurrent with a query.

A rename of `S` itself during the query is a directory rename. Directory renames across domains
return `EXDEV`, so `S` stays in `D`. The lookups follow `S`'s dentry wherever it now is. The
pre-filter keeps `S`'s old name until the query ends, so files of `S` may be dropped meanwhile:
completeness only. A scope that is already removed (`d_unlinked()`) when the call begins gets
`ENOENT`. After that point, every lookup from a removed directory fails, and the answer is
empty.

*Dated note, 2026-12-18 (journal 0354, review finding F1).* The proof compares the inode's
generation as well as its number, as section 5 already treats (number, `i_generation`) as a
file's identity: the candidate carries its record's lower generation, and the resolved inode's
lower generation must equal it. Otherwise a record of a file whose number was freed and taken by
another file at the same name (behind the layer, or in the window above) would be answered for
that other file. The directories between `D` and `S` are checked once per call (note in
section 3), not by the per-result check described above.

### 5. Cursors and paging

- The query digest (`query_hash()`) also takes the flag and the scope's identity: the lower
  inode number of `S` and its `i_generation`, as domain records already use
  (GHSA-756j-cgwq-gvwm).
- A cursor issued for one scope and presented with another gets `ESTALE`, as a cursor of
  another query does today. A flagged request and an unflagged one can differ by the files
  below mounts, so their cursors are not interchangeable either, even on `D`.
- The cursor's key stays the scan key (type, value, inode). A rename of `S` between pages does
  not invalidate the cursor: the scope is the same inode. Its effect on which files are below
  `S` follows the keyset-paging contract (spec §4.1): files that moved between pages may appear
  twice or not at all.

### 6. Unchanged rules and how they combine

- **Homogeneity.** Judged per domain, as now. A subset of a homogeneous answer stays sound for
  a caller who traverses `D` (section 2). So a scoped query on a homogeneous domain needs no
  permission check per result, only the lookup of section 4.
- **Fallback domains.** Unchanged. Per-result checks run from the scope (section 4, stage 2).
- **Files with several links.** Not in any partition (spec §3, Q2a), so every scoped candidate
  has one name. No new case.
- **Mounts below the scope (R1).** Closed for scoped answers, as a consequence of the proof by
  lookup. The walk from `S` stops at a mount (`LOOKUP_NO_XDEV`), so a file below a tmpfs, a
  `/dev/null` bind or an `InaccessiblePaths=` mount inside `S`, in the caller's namespace, is
  left out, as a fallback answer leaves it out today. Unscoped answers keep R1 as recorded.
  Nothing has to detect the mounts: no `path_has_submounts()`, no `d_walk()` per query.
- **Mounts at or above the scope.** The scope descriptor can come through a bind mount whose
  root is `S` or a directory above it. The domain is found from the layer's dentries, not from
  the mount, so the query works. This is the container case of the context. A mount over `S`
  itself makes the descriptor belong to the mounted filesystem, which does not know the command
  (`ENOTTY`).
- **Idmapped mounts.** None can carry a scope. The layer sets no `FS_ALLOW_IDMAP`, so an
  idmapped layer mount fails with `EINVAL`, and an idmapped `lower=` is refused (ADR-0011,
  "Credentials" and F12). Section 2's checks use `nop_mnt_idmap`, as today. If idmapped layer
  mounts are ever allowed (their own ADR), these checks must take `mnt_idmap()` of the scope's
  mount.
- **The v1 `QUERY`.** Unchanged, root only. It takes no flag.

### 7. What it promises to path-confined callers, and what it does not

**Promised (proposal), for a caller that passes section 2:** a scoped answer names only files
whose name lies below the scope, gives values only for them, and gives paths relative to the
scope.

**Landlock.**

- The query on `S` is possible only if the process could open `S` with `O_RDONLY`, which
  requires `READ_DIR` on `S`. A ruleset that grants `READ_FILE | READ_DIR` beneath
  `alice/public` and nothing on `alice` lets the agent query `alice/public` and nothing wider.
  Its scoped answer stays within what `readdir` and `getxattr` beneath `alice/public` give it.
- It does not separate `READ_FILE` from `READ_DIR`. A ruleset that grants `READ_DIR` on `alice`
  still lets the agent query the whole domain, as it lets it list the domain. A sandbox that
  grants read on `/` gains nothing from this ADR. The guidance of container-integration
  section 6 then becomes: grant `READ_DIR` only beneath the subtree to be queryable.
- An inherited descriptor (opened before `landlock_restrict_self()`, or received through
  `SCM_RIGHTS`) carries its scope with it. That is the same exception as today, narrowed to the
  descriptor's subtree.

**AppArmor and TOMOYO.**

- The open of `S` is checked by path. A profile can therefore bound queries to a subtree.
- A profile that allows `alice/` and denies `alice/secret/` is still not enforced inside the
  scope: that is ADR-0053's open AppArmor gap, which only B1 closes.
- TOMOYO's `file_ioctl` hook sees the scope's path. A TOMOYO policy can therefore allow the
  query ioctls on chosen subtrees only.

**Mount namespaces.**

- A process that sees only a bind mount of `S` can now query `S`, if it may traverse `D`
  (section 2).
- A mount that hides a directory inside `S`, in the caller's namespace, hides it from a scoped
  answer too (section 6). Mounts inside `D` but outside `S` do not matter: their files are not
  in the scope.

**Channels that stay.** A scoped query bounds names and values. It does not bound:

- **Time.** The scan walks `D`'s partition. The work, and so the latency, depends on matches in
  `D` outside `S`: about 1 µs per hidden match in the v1 measurement of journal 0030. Domains
  were introduced to close this channel between domains (spec §1). A scope does not close it
  inside a domain. A subtree whose size must not be inferred belongs in a domain of its own.
- **Build errors.** A build's `E2BIG` counts the entries of `D` as the mounter sees them
  (recorded exception R2). A landlocked caller learns about `D` through it, though it cannot
  list `D`.

### 8. Cost

- **Unscoped queries:** one test of `flags` and one more word in the digest. Nothing per result.
- **Candidates outside the scope:** one `memcmp` against the scope's name, on the name
  `result_path()` already returns. The candidate loop already makes this comparison against
  `D`'s name (R7).
- **Candidates in the scope:** one `vfs_path_lookup()` from `S`, with the index lock released.
  - For a file whose dentries are cached, this is a walk under RCU, one component at a time.
  - For a file not in memory, it instantiates the layer dentries and looks the names up in the
    lower filesystem, as a fallback answer does today.

  It is a subset of the per-result check of fallback mode, which adds `inode_permission()` on
  every component and `vfs_getxattr()` for the terms. So a homogeneous scoped answer should
  cost between the homogeneous answer and the fallback one. Journal 0319 (S6, medians of p50)
  measured those two at 31.2 µs and 58.9 µs for the ordered top-20, and about 1.0 ms and
  5.3 ms for large answers. Where it falls between them is to be measured (test 8), not
  assumed.
- **The scan.** The plan walks `D`'s partition, and candidates outside `S` are skipped without
  counting toward the limit. A selective scope in a large domain can therefore scan the whole
  partition to fill a page. That is the cost of a domain in fallback today. It is bounded by
  `D`'s size and by the query's chunking and yielding (ADR-0048).

**Not proposed: a partition by subtree.** An index that answers a subtree directly would remove
both the scan cost and the timing channel. Recoll does this with path-element terms. In the
layer it would mean one of two things:

- a key per directory in every entry, or
- interval labels for directories,

and every directory rename would rewrite the entries below it under the index write lock. That
is the cost the spec avoided by returning `EXDEV` for directories renamed across domains
(§5). Its effort would be L, and it changes the in-memory index in every write path. If
measurements show that scoped scans of large domains matter, it is a separate proposal.

### 9. Alternatives considered

- **E-any: accept any directory below `D` without a flag.** It is simpler, and it is ADR-0053's
  first wording. Rejected in this proposal for the two reasons of section 1. It stays an open
  question for the maintainer.
- **E-fd: an anchor descriptor in a new field of the request, issued on `D`.** It needs a
  descriptor of `D`, which the confined process is meant not to have. Rejected.
- **E-fd on any descriptor (a new command whose request names an anchor descriptor).** It gives
  nothing over the scope being the call's own descriptor, and adds an `fdget()`, a second
  object's lifetime and a new command number. Rejected.
- **A path string as the scope** ("below `public/`, relative to `D`"). It needs `D`, and it
  follows a name rather than the inode that Landlock follows. A rename of the scope racing the
  query could make the name cover another subtree. Rejected.
- **A name test guarded by generation counters, with no lookup.** Faster on cold caches, but
  unsound in the window between the lower rename and the VFS's move of the layer dentries
  (section 4). Rejected for now. It can be a later proposal if test 8 shows that the lookup
  matters.
- **An ancestor walk on cached dentries** (`is_subdir()` on the candidate's alias, as
  `path_connected()` and `vfs_dentry_acceptable()` do). It is sound for files in memory, but a
  file not in memory has no alias, and it would still need a lookup or be dropped. It also does
  not see mounts, so the same answer would name files below a mount when they are cached and
  not when they are not. Rejected in favor of one rule for every candidate.
- **Detecting mounts below the scope** (`path_has_submounts()`, as `may_decode_fh()` refuses a
  subtree with locked mounts) and refusing the query or switching it to per-result checks. The
  proof by lookup already leaves those files out, without a `d_walk()` per query. Journal 0312
  measured mount detection at 4.4 times a query on 1 000 cached files. Not needed.
- **Full per-result checks for every scoped query** (DAC, ACLs and attributes for each result,
  as in fallback). Under the homogeneity rule they add nothing for a caller who traverses `D`,
  and they cost what fallback costs. They would still not consult Landlock, which decides only
  at `open()`. Rejected.
- **Accepting a caller that cannot traverse `D`, with per-result checks** (section 2,
  check 2). It is sound for the answer, and it would serve a container that holds only a bind
  mount of `S`. But it lets a process that may not traverse `D` make `D` be built. Today a
  caller who may not query a domain cannot make it be built (spec §9). It would also enlarge
  R2's channel to callers outside `D`. Not proposed; open question 4.

### 10. Proposed specification text (for `docs/spec-query-v2.md` §4.7, when accepted)

> **§4.7 Scoped queries.** `QUERY2`, `QUERY2_BATCH` and `QUERY3` requests may set
> `MOOB_QUERY2_F_SCOPED` (bit 0 of `flags`; `base.flags` in `QUERY3`). Other bits of `flags`
> stay zero (`EINVAL`).
>
> - With the flag, the descriptor may be the domain directory `D` or a directory `S` below it,
>   in the same domain. A descriptor that is neither, or a directory above the domain depth,
>   gets `ENOTTY`. In a batch on a descriptor other than `D`, every request must carry the flag
>   (`EINVAL`).
> - The caller needs `MAY_EXEC | MAY_READ` on `S` and `MAY_EXEC` on `D` (`EACCES`).
> - Results are those of the unscoped request on `D` whose single name lies below `S` and
>   resolves from the descriptor, without crossing a mount or a symbolic link, to the same
>   inode. Paths are relative to `S`. A result whose name is not known, or does not resolve, is
>   left out. `count`, `truncated` and the values of `QUERY3` refer to the scoped results.
> - The cursor digest includes the flag and the scope (lower inode number and generation). A
>   cursor presented with another scope, or without the flag, gets `ESTALE`.
> - `GET_INFO` sets `MOOB_FLAG_QUERY_SCOPED`.
> - Everything else in §4.1 to §4.6 and §9 applies unchanged.

### 11. Compatibility decision (proposed)

- **Structures.** No structure, size, offset or command number changes.
- **Request bit.** One bit of `flags`, a field checked for zero since Q2a, takes a meaning. This
  is compatibility rule 1's "bit in a field that was reserved and checked for zero".
- **Unchanged requests.** An unflagged request is unchanged in meaning, on every descriptor.
- **Request versions.** They stay 2 and 3: no request that used to be valid changes meaning
  (rule 4).
- **Old module, new client.** `ENOTTY` (on `S`) or `EINVAL` (on `D`), as above. The client
  falls back to an unscoped query, if it may open `D`, or to no query.
- **New module, old client.** No change.
- **Formats.** No on-disk format or attribute encoding changes.
- **Changelog.** The change is listed under its own heading, as every UAPI change is while the
  interface is experimental.

### 12. Test plan (proposed)

All of it runs in the dedicated VM, under the kernel-correction rules of AGENTS.md and
ADR-0042. A new suite step, provisionally `scopedquery`, runs on ext4, btrfs and XFS.

1. **Invalid inputs.**
   - The flag on a file descriptor, on the mount root, on a directory above the domain depth,
     and on a directory of another layer mount: `ENOTTY`.
   - An unknown bit of `flags`: `EINVAL`.
   - A batch that mixes flagged and unflagged requests on `S`: `EINVAL`, and nothing written.
   - A cursor from scope `S1` presented on `S2`: `ESTALE`.
   - The flag on `S` with domains off: `EOPNOTSUPP`.
   - An `O_PATH` descriptor of `S`: `EBADF`, from `ioctl(2)` itself.
2. **Authorization.**
   - A caller with `S` but without `MAY_EXEC` on `D` (received through `SCM_RIGHTS` after
     `D`'s mode is changed): `EACCES`, and the domain is not built.
   - A caller without `MAY_READ` on `S`: `EACCES`.
3. **Equivalence.** Over random trees and the W3 shapes, the scoped answer equals the unscoped
   answer filtered by prefix and re-rooted: homogeneous, in fallback, and with `QUERY3` values.
   The oracle is `moobfs-index --domain`, filtered in user space.
4. **Landlock.** The journal 0344 shape rewritten as "`READ_FILE | READ_DIR` beneath
   `alice/public`, nothing on `alice`".
   - `open(alice)` is refused.
   - The scoped `QUERY2` on `alice/public` answers exactly the public files, and `QUERY3` their
     values.
   - An unscoped query is impossible, since there is no descriptor of `alice`.
   - The step `sandboxquery` of ADR-0053 keeps asserting the unscoped behavior.
5. **A bind mount of `S`** in a private mount namespace: a scoped query through it equals the
   scoped query through the layer's own path.
6. **Renames racing queries.**
   - Files renamed into and out of `S`, and `S` renamed within `D`, while scoped queries page.
   - `S` and a sibling directory `X` swapped with `RENAME_EXCHANGE` in a loop, with
     `rename_end_delay_us` set to widen the window between the index hook and the VFS's
     `d_exchange()`, while a scoped query runs on `S`. No result may come from the subtree of
     whichever directory is not `S`'s inode at the time of its lookup. Each file carries an
     attribute naming its home directory, so the test can tell.
   - Run also under KASAN and lockdep, since the lookups run between chunks and take dentry
     references.
7. **Mounts below `S`.** A tmpfs over `S/sub` and a `/dev/null` bind over `S/f`, in a private
   mount namespace.
   - The scoped answer leaves out `S/sub`'s files and `S/f`, homogeneous and in fallback.
   - The unscoped answer on `D` still names them in a homogeneous domain. This is R1, pinned as
     the step `sandboxquery` pins it today.
8. **Cost.** The journal 0319 shapes on the S6 host, scoped to a subtree of 1%, 10% and 100% of
   the domain, against unscoped. This is recorded, not a gate.
9. **Negative rounds.** Each on a copy of the tree with one change, each required to fail the
   step:
   - the pre-filter and the proof both removed: the scoped test sees files outside `S`;
   - the proof by lookup removed, with the pre-filter alone: the race test of 6 returns a file
     of `X`, and the mount test of 7 names the hidden files;
   - the `MAY_EXEC` check on `D` removed: the `SCM_RIGHTS` caller of 2 gets an answer;
   - the scope left out of the digest: the cursor of 1 is accepted;
   - unknown names kept: a scoped answer includes a result without a path.
10. **Batch validation.** `make checkpatch`; the touched steps with `MOOB_ONLY=...`; steps 6 and
    7 under KASAN and lockdep at once; then, once per batch, the full `make vm-test` and the full
    KASAN suite. Also an AI-assisted review of the change before its pull request (ADR-0042,
    3.4).

## Consequences

- If accepted, a path-confined process can be given a queryable subtree by granting it only
  that subtree. This works under Landlock, AppArmor, TOMOYO and mount namespaces, without the
  module guessing who is confined.
- The guidance for sandbox authors (container-integration section 6, client contract, FAQ
  question 6) gains one rule: grant read on the subtree, not on the domain, and query with the
  flag. Mounts inside the scope then hide what they cover. The guidance keeps its other
  exceptions: inherited descriptors, AppArmor's denied subdirectories, and the timing and
  build-error channels within the domain.
- The client library, the CLI and the MCP adapter would need a scoped mode. That is user-space
  work that follows the kernel feature. It is not part of this estimate.

## Open questions for the maintainer

1. **Flag or no flag.** Should the scope need `MOOB_QUERY2_F_SCOPED`, as proposed, or should any
   directory below `D` be accepted silently (ADR-0053's first wording)?
2. **Paths relative to the scope**, as proposed, or to `D` as today? Relative to `D` would keep
   one meaning for paths, but it discloses the names between `D` and `S`, and it needs `D` to
   open the results.
3. **R1 for scoped queries.** The proof by lookup closes R1 for scoped answers, as a side
   effect. A flagged query on `D` therefore differs from an unflagged one wherever a mount sits
   inside `D`. Is that acceptable, and should the documents present the flag on `D` as the way
   to get answers that respect mounts? R1 for unscoped answers stays as recorded.
4. **Callers that hold `S` but cannot traverse `D`.** Refuse them, as proposed, or answer with
   per-result checks? Answering them lets a caller outside `D` trigger `D`'s build.
5. **Order among kernel features.** Under ADR-0042 this would be the next feature after the
   freeze. Does it come before or after any feature already waiting?

## Decisions on the open questions (2026-12-15)

The maintainer accepted the proposal as written:

1. The scope needs `MOOB_QUERY2_F_SCOPED`; a directory below `D` is not accepted silently.
2. Paths are relative to the scope.
3. A flagged query on `D` respects mounts inside `D` (R1 closed for scoped answers), and the
   documents present it as the way to get such answers; unscoped answers keep R1.
4. A caller that holds `S` but cannot traverse `D` is refused.
5. Order: the first kernel feature after the current batch is released as
   v0.7.0-experimental (ADR-0042, one feature at a time). Before implementation, the 6.12 and
   7.0 sources are checked as the 7.3.4 ones were.

## Sources checked in 6.12 and 7.0 (2026-12-15)

Added after the proposal, before any implementation. The interfaces above were read again in
the two other series of the matrix, at the versions `.github/workflows/kasan.yml` pins: upstream
**6.12.116** and **7.0.14** (the base of Ubuntu 26.04's 7.0.0-43, journal 0281), against
**7.3.4**. The tarballs were fetched from cdn.kernel.org on the LinuxONE VM, their SHA-256 sums
matched the pins, and the function bodies were compared with `diff`. Read, not run. References:
`docs/references.md` §92.

7.4-rc was not read: the E9 port to 7.4 (journal 0338) is not on this branch.

| Interface the ADR relies on | 6.12.116 | 7.0.14 | Effect on the design or on `layer/moobl_compat.h` |
| --- | --- | --- | --- |
| `vfs_path_lookup(dentry, mnt, name, flags, path)`, exported; the given directory becomes the walk's preset root (`ND_ROOT_PRESET` in `path_init()`) | Same signature and behavior. It calls `getname_kernel()` and `putname()` itself where 7.x uses `CLASS(filename_kernel)`. | Identical to 7.3.4. | None. One form; no shim. |
| `..` at the root and scoped walks: `follow_dotdot()`, `follow_dotdot_rcu()`, `nd_jump_root()`, `handle_dots()`, `path_connected()` | Bodies identical, except `unlikely()` hints. `handle_dots()` takes an `int` where 7.x takes `enum last_type`. | Identical, except that `enum`. | None. The index never yields `..`, and a preset root stops it in every series. |
| `LOOKUP_NO_XDEV`, `LOOKUP_NO_SYMLINKS`, `LOOKUP_BENEATH`, `LOOKUP_IN_ROOT`, `LOOKUP_IS_SCOPED` | All present. Their values differ (`0x040000` and so on, against `BIT(26)` and so on in 7.x). | Same values as 7.3.4. | None. The layer uses the names, and the module is built per kernel. |
| Mount crossing under `LOOKUP_NO_XDEV` | `handle_mounts()` returns `EXDEV` after `traverse_mounts()` when the walk jumped onto a mount; the RCU walk drops to ref-walk first; an automount point gives `EXDEV`. | The `EXDEV` moved into `__traverse_mounts()`, where a mounted dentry is followed; same RCU and automount behavior. | None. The outcome is `EXDEV` in every series, which `caller_may_read()` and the proof treat as "not a result". |
| Search permission per component (`may_lookup()`) | `inode_permission(MAY_EXEC)`. | `lookup_inode_permission_may_exec()`: a fast path for inodes flagged `IOP_FASTPERM` or `IOP_FASTPERM_MAY_EXEC` with mode `0111` and no ACL, still calling `security_inode_permission()`; otherwise `inode_permission()`. | None. Layer inodes have `->permission` (`moobl_permission()`) and do not set `IOP_FASTPERM_MAY_EXEC`, so each component reaches the layer's check in every series. |
| `inode_permission(idmap, inode, mask)` for section 2's checks | Same signature. | Same signature. | None. |
| `rename_lock` with `read_seqbegin()` / `read_seqretry()`; `dget_parent()`, `d_unlinked()`, `dentry_path_raw(const struct dentry *, char *, int)` | Same. | Same. | None. |
| The rename sequence: `vfs_rename()` calls `->rename()`, then `d_move()` or `d_exchange()`, which take `rename_lock` for writing | Same order and locking. | Same order and locking (7.x also breaks directory delegations first). | None. The window of section 4, between the layer's `->rename()` returning and the dentry move, exists identically in all three series; the race test of section 12 applies to each. |
| How the layer locks the lower parents for a rename | `lock_rename()` and `lookup_one_len()`. | `start_renaming_dentry()` and `end_renaming()`, as on 7.3. 7.0 still exports `lock_rename()`, but `layer/moobl_compat.h` pins the 7.0/7.3 form with a `static_assert`. | None. The proof by lookup does not depend on how the lower is locked. |
| Lower lookups by component (`lookup_one*()`) | `lookup_one_len()`; `lookup_one(idmap, const char *, base, len)`. | `lookup_one(idmap, struct qstr *, base)`; `lookup_noperm()`. | None for the ADR, which resolves through `vfs_path_lookup()`. Code that looks up a component itself must use the existing `moobl_lookup_one()`. |
| `is_subdir()` and `d_ancestor()` (rejected alternative) | Bodies identical; `is_subdir()` exported. | Identical. | None. |
| `path_is_under()`, `is_path_reachable()`, `path_has_submounts()` (rejected alternatives) | Same semantics, with explicit `read_seqlock_excl(&mount_lock)` where 7.3.4 uses `guard(mount_locked_reader)`. Exported. | Identical to 7.3.4. | None. |
| `may_decode_fh()` and `vfs_dentry_acceptable()` (prior art) | `may_decode_fh()` returns `bool` and open-codes `is_mounted() && capable_wrt_mount() && !has_locked_children()`. The "racy" and "approximation" comment is there. | Returns `int`, with a `CAP_DAC_READ_SEARCH` shortcut, and the same open-coded test; 7.3.4 moves it into `subtree_unobstructed()`. | None. The precedent holds in all three series. |
| fanotify mark scope (prior art) | Mount and filesystem marks need `capable(CAP_SYS_ADMIN)` (the initial user namespace) and a group not flagged `FANOTIFY_UNPRIV`. There are no mount-namespace marks. | `ns_capable(group->user_ns, CAP_SYS_ADMIN)`, as on 7.3.4. | None. The prior-art sentence about "the group's user namespace" is true of 7.0 and 7.3 only. On 6.12 the rule is stricter. No series offers a subtree mark. |
| Landlock (prior art and section 7) | `get_inode_object(d_backing_inode())`; `is_access_to_paths_allowed()` walks `dget_parent()` and crosses mounts with `follow_up()`. `file_open` and `file_ioctl` hooks, no `inode_permission` hook. | Same. | None. Section 2's reasoning about Landlock holds in every series. |
| `O_PATH` and `ioctl(2)` | `do_dentry_open()` returns before `security_file_open()` for `O_PATH`. `ioctl(2)` gets `EBADF` from `CLASS(fd)` for an `O_PATH` descriptor. | Same. | None. Test 1's `EBADF` case holds in every series. |
| `FS_ALLOW_IDMAP` | Present (value 32) and checked when an idmapped mount is set up. | Same. | None. Section 6's "no idmapped layer mount" holds. |

**Design consequence: none.** Every helper the decision uses exists in 6.12.116 and 7.0.14 with
the same signature and the same meaning as in 7.3.4: `vfs_path_lookup()` with
`LOOKUP_NO_XDEV | LOOKUP_NO_SYMLINKS`, `inode_permission()`, `rename_lock`,
`dentry_path_raw()`, `dget_parent()` and `d_unlinked()`. So the implementation needs **no new
shim** in `layer/moobl_compat.h`. The rename window that section 4 rejects the name-only test
for has the same shape in all three series.

Two precisions to the text above, valid in every series and with no change to the decision:

- The prior-art bullet on fanotify describes 7.0 and 7.3. On 6.12, non-inode marks need
  `CAP_SYS_ADMIN` in the initial user namespace.
- "A mount inside `S` in the caller's namespace" (sections 3, 6 and 7) is, more precisely,
  a mount attached below the scope descriptor's own mount. `__traverse_mounts()` looks up
  `lookup_mnt()` children of the descriptor's mount, so it is the namespace where the descriptor
  was opened. For a descriptor received from another namespace, it is the sender's. Section 7
  already treats received descriptors as carrying their scope with them, and test 7 opens `S` in
  the namespace it tests.

Limits of this check:

- 6.12.116 was read, not the Debian 6.12.113 and 6.12.115 of the native-VM jobs.
- Upstream 7.0.14 was read, not Ubuntu's patched 7.0.0-43 tree.
- 7.4-rc was not read (see above).
- Nothing was built or run.

## Status of the evidence

- **Accepted, not implemented:** everything in the Decision section.
- **Implemented:** nothing.
- **Tested:** nothing. No VM, host or remote machine was used for this ADR.
- **Read, not run:** the Linux v7.3.4 sources listed in the prior-art section, Recoll's sources
  at commit `33b12bcd` (`master`, 2026-12-15), and the layer's `layer/index.c` and
  `include/moobfs_ioctl.h` on this branch. Added on 2026-12-15: the same interfaces in upstream
  Linux 6.12.116 and 7.0.14 (section "Sources checked in 6.12 and 7.0").
- **Measured elsewhere and cited:** journals 0030 (timing per hidden match), 0312 (mount
  detection cost, R1), 0319 (query costs), 0344 and 0346 (Landlock behavior).
