# 0347 — Proposed ADR-0054: a query scoped to a directory the caller opened

Started: 2026-12-15, 13:26 Brasília time. Ended: 2026-12-15, 13:40 Brasília time. Status:
**completed** (documentation only). Written by Claude Code (an AI assistant, a subagent of the
session) for the maintainer. Effort recorded: calendar time. Estimated effort of this proposal:
S. The ADR estimates the implementation at M.

## Goal

Design option E of [ADR-0053](../decisions/0053-queries-under-path-based-lsms.md), accepted on
2026-12-15 as the next kernel-feature candidate after the `layer/` freeze. Option E is a query
bounded by a directory the caller can open, so that a process confined by path (Landlock,
AppArmor, TOMOYO, mount namespaces) can be given a queryable subtree. This is a design only: no
code, no change to `layer/`, `include/` or the UAPI, which stay frozen until 2026-12-17
11:21 BRT.

## Decisions

- [ADR-0054](../decisions/0054-query-scoped-to-an-opened-directory.md), status **proposed**. In
  short:
  - **Request shape.** The scope is the descriptor the ioctl is issued on, opted into by bit 0 of
    the request's `flags` (`MOOB_QUERY2_F_SCOPED`; `base.flags` in `QUERY3`). There is no new
    command, structure or field.
  - **Discovery.** `GET_INFO` gains a flag. A client that cannot open the mount root detects the
    feature from `ENOTTY` or `EINVAL`.
  - **Authorization.** `MAY_EXEC | MAY_READ` on the scope, plus `MAY_EXEC` on the domain
    directory. The second check keeps the homogeneity rule sound for callers who hold the scope
    without traversing the domain.
  - **Answer.** Only results whose name lies below the scope and resolves from the scope
    descriptor to the same inode. Paths are relative to the scope. Results without a known name
    are left out. The cursor digest takes the flag and the scope.
  - **Descendant test.** A name pre-filter under the index lock, then a proof by
    `vfs_path_lookup()` from the scope with the lock released, as the per-result check does
    today. As a side effect, mounts inside the scope hide what they cover (R1 closed for scoped
    answers only).
- The number 0054 follows the highest ADR number on any local branch (0053). The new
  `docs/references.md` section is §92; §93 onwards is reserved for parallel work. Both are
  confirmed at batch integration.
- `ROADMAP.md` has no item for ADR-0053 on this branch: its option E is tracked under the
  Landlock entry of `docs/security-roadmap.md`. A dated note was added there, and no roadmap
  item was created.

## Findings while designing

- **A name test alone is unsound across a rename.** `moobl_rename()` (`layer/main.c`) makes three
  steps that are not atomic together:
  1. the lower `vfs_rename()`;
  2. the index hook;
  3. after it returns, the VFS's move of the layer dentries.

  A domain rebuilt in that window records the new names while the dentry cache still shows the
  old ones. A `RENAME_EXCHANGE` of the scope with a sibling would then make the sibling's files
  pass a prefix test against the scope's cached name. No counter the query reads moves in
  between. This first draft used a name test guarded by `ix->move_gen`; the window made it
  unsound, so the ADR proposes a lookup from the scope as the proof instead. The test parameter
  `rename_end_delay_us` widens that window, and test 6 of the ADR uses it.
- **Landlock ties rules to inodes, not to names** (`get_inode_object()`,
  `is_access_to_paths_allowed()` in `security/landlock/fs.c`). The scope must therefore be
  followed as a dentry, which the lookup does.
- **Holding the scope is not enough for the homogeneity rule.** The rule speaks of processes
  that traverse the domain directory. A process that got the scope through a bind mount or
  `SCM_RIGHTS` without traversing the domain could be named a `0640` file that it cannot read.
  Hence the `MAY_EXEC` check on the domain directory. It is not a Landlock decision, since
  Landlock has no `inode_permission` hook.
- **Kernel precedents.**
  - The closest precedent is `open_by_handle_at()`'s unprivileged path (`fs/fhandle.c`). It walks
    from the decoded dentry to the mount descriptor's root, and refuses a subtree that a locked
    mount covers.
  - `openat2()`'s scoped walks refuse with `EAGAIN` rather than prove containment across a
    concurrent rename.
  - fanotify offers unprivileged callers inode marks only, with no subtree mark.
- **User-space precedents.**
  - Recoll partitions by subtree with path-element terms, at the price of reindexing what lies
    below a renamed directory.
  - plocate filters a whole scan per result.

  The ADR takes the second shape, and leaves a partition by subtree as a later proposal (L).

## Alternatives discarded in the ADR

- Accepting any subdirectory without a flag (left as open question 1).
- An anchor descriptor in a new request field.
- A new command naming an anchor descriptor.
- A path string as the scope.
- The generation-guarded name test.
- An `is_subdir()` ancestor walk on cached dentries only.
- Mount detection with `path_has_submounts()`.
- Full per-result checks for every scoped query.
- Answering callers who cannot traverse the domain directory (left as open question 4).

## Changes

- `docs/decisions/0054-query-scoped-to-an-opened-directory.md`: new, proposed. It includes the
  proposed text of `docs/spec-query-v2.md` §4.7, which is not moved into the specification
  until the ADR is accepted.
- `docs/references.md`: §92.
- `docs/security-roadmap.md`: dated note under the Landlock entry, outside the current-state
  block.
- `docs/history/README.md`, `CHANGELOG.md`: this entry.

FAQ question 6, `docs/container-integration.md` section 6, the client contract and the site are
unchanged, because nothing they state changed: the ADR is a proposal.

## Tests

Documentation only. No kernel test was run, and no VM, host or remote machine was used. Run on
macOS before the commit:

- `make lint` (shellcheck, SPDX, `STEPS_FILTER_PASS`): exit 0;
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`;
- `python3 scripts/check-site.py`: links valid;
- `git diff --cached --check`: clean.

## Limitations

- Only the Linux v7.3.4 tree was read. The 6.12 and 7.0 trees of the matrix were not, so the
  helpers named (`vfs_path_lookup()` taking the directory as root, `is_subdir()`,
  `path_has_submounts()`) must be checked there before implementation. (Dated note,
  2026-12-15: checked; see the addendum below.)
- The cost of the proof by lookup is argued from journal 0319's figures, not measured.
- plocate's source could not be fetched again (its host refused the connection); the ADR relies
  on the reading recorded in references §16.
- AppArmor with a denied subdirectory and TOMOYO stay untested, as in ADR-0053.

## Next step

The maintainer decides on ADR-0054 and its five open questions. If it is accepted, the work
after 2026-12-17 11:21 BRT, under ADR-0042, is:

- the specification text moved into `docs/spec-query-v2.md` §4.7;
- the kernel change;
- the suite step `scopedquery` with its negative rounds, and KASAN and lockdep;
- the AI-assisted review before the pull request.

## Addendum, 2026-12-15: accepted

The maintainer accepted ADR-0054 with the proposed answer to each open question: the flag is
required, paths are relative to the scope, a flagged query on the domain directory is the
documented way to get answers that respect mounts, a caller that cannot traverse the domain is
refused, and the implementation is the first kernel feature after the batch is released as
v0.6.3-experimental (ROADMAP E14). The ADR's status line, CHANGELOG and the security roadmap's
note now say accepted, not implemented. Before implementation, the 6.12 and 7.0 sources are to be
checked as the 7.3.4 ones were.

## Addendum, 2026-12-15: sources checked in 6.12 and 7.0

Started: 2026-12-15, 13:50 Brasília time. Ended: 2026-12-15, 14:10 Brasília time. Effort
recorded: calendar time. Written by Claude Code (an AI assistant, a subagent of the session) for
the maintainer. Read-only research: no code, and no change to `layer/`, `include/` or the UAPI.
The ADR's status line was not touched; its acceptance is recorded on another branch.

- **Goal.** Close the first limitation above before implementation: read, in the other series of
  the matrix, the kernel interfaces that ADR-0054 relies on.
- **Sources.** Upstream 6.12.116 and 7.0.14, the pins of `.github/workflows/kasan.yml`, with
  7.3.4 again as the baseline. The tarballs were fetched from cdn.kernel.org on the LinuxONE VM
  and their SHA-256 sums matched the pins. Only the needed files were extracted, and function
  bodies were compared with `diff`. The sources were removed from the VM afterwards. The Mac
  mini was not used. 7.4-rc was not read, because the E9 port (journal 0338) is not on this
  branch.
- **Findings.**
  - `vfs_path_lookup()`, its preset root, `LOOKUP_NO_XDEV` / `LOOKUP_NO_SYMLINKS`,
    `inode_permission()`, `rename_lock`, `dentry_path_raw()`, `dget_parent()` and `d_unlinked()`
    have the same signature and meaning in 6.12.116, 7.0.14 and 7.3.4.
  - Mount crossing gives `EXDEV` in all three; the check moved from `handle_mounts()` (6.12)
    into `__traverse_mounts()` (7.x).
  - 7.x adds a search-permission fast path (`lookup_inode_permission_may_exec()`). It does not
    apply to layer inodes, which have `->permission`.
  - `vfs_rename()` calls `->rename()` and then `d_move()` / `d_exchange()` under `rename_lock`
    in all three, so section 4's rename window has the same shape everywhere.
  - Prior-art differences only:
    - fanotify on 6.12 requires `CAP_SYS_ADMIN` in the initial user namespace for non-inode
      marks, not in the group's namespace;
    - `may_decode_fh()` open-codes `subtree_unobstructed()` on 6.12 and 7.0.
- **Decision.** No design change, and no new shim in `layer/moobl_compat.h`. The ADR gains the
  section "Sources checked in 6.12 and 7.0 (2026-12-15)" with the table, and two precisions:
  - the fanotify bullet describes 7.x;
  - "a mount in the caller's namespace" means mounts below the scope descriptor's own mount.
  `docs/references.md` §92 gains the tarballs and files as sub-items.
- **Tests.** None run: read, not run. Before the commit, on macOS: `make lint` (exit 0), `sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`), `git diff --check` (clean).
- **Limitations.**
  - The Debian 6.12.113 and 6.12.115 and Ubuntu 7.0.0-43 trees themselves were not read, only
    their upstream pins.
  - 7.4-rc was not read.
- **Next step.** Unchanged. If the maintainer has accepted ADR-0054, implement it after the
  freeze. The implementation uses the single form of each helper on all three series.
