# 0346 — Proposed ADR-0053: queries under path-based security modules

Started: 2026-12-15, 08:02 Brasília time. Ended: 2026-12-15, 08:09 Brasília time. Status:
**completed** (documentation only). Written by Claude Code (an AI assistant, a subagent of the
session) for the maintainer. Effort recorded: calendar time. Estimated effort: S.

## Goal

Draft a proposed ADR on whether `QUERY2`, `QUERY2_BATCH` and `QUERY3` should respect path-based
security modules (Landlock, AppArmor, TOMOYO), and how. The starting point is journal 0344: under
a Landlock ruleset that allows file reads only beneath `alice/public`, `QUERY2` still names all
ten files and `QUERY3` returns values of files whose `open()` is refused, while mount-based hiding
works. Journals 0030 and 0220 had measured the same gap before.

## Decisions

- [ADR-0053](../decisions/0053-queries-under-path-based-lsms.md), status **proposed**. Five
  options:
  - A, document;
  - B, a per-result hook call: B1 `vfs_getattr()`, B2 `dentry_open()`;
  - C, refuse confined callers;
  - D, Landlock's metadata right;
  - E, a query bounded by a directory that the caller opened `O_RDONLY`.

  It recommends A now and E as the next kernel feature candidate after the freeze, tracking D
  and pairing it with B1 when it lands. It rejects B2 and C. The decision is the maintainer's.
- The number 0053 follows the highest number on any local branch (0052). The new
  `docs/references.md` section is §91, after §90 on other branches. Both are confirmed at batch
  integration.

## Findings from the sources (Linux v7.3.4, read, not run)

- Landlock decides reads only at `open()` (`file_open`). Its ioctl hook covers device files
  only. It has no `inode_getattr`, `inode_getxattr`, `file_permission` or `path_notify` hook.
- `READ_DIR` is granted beneath a directory. So under Landlock alone, a process that may open the
  domain directory may also list all of it, and query names do not exceed what `readdir` shows.
  The exception is an inherited descriptor.
- AppArmor can deny a subdirectory inside a listable one and hooks `inode_getattr`. A query can
  therefore exceed `readdir` there. This is untested.
- TOMOYO's `file_ioctl` hook can already refuse the query ioctls by path.
- An external module cannot tell whether a process is landlocked: the helpers are static
  inline in the private header `security/landlock/cred.h`.
- `O_PATH` opens skip `security_file_open()`, and `ioctl(2)` refuses `O_PATH` descriptors. So
  the scope in option E must be an `O_RDONLY` directory descriptor, not an `O_PATH` one.
- Linux has no read-side `security_path_*` hook. A module reaches path-based read decisions only
  through `vfs_getattr()` (`inode_getattr`) or `dentry_open()` (`file_open`).
- Upstream: landlock-lsm/linux issue 11 is open. A v2 series adding `READ_METADATA` and
  `WRITE_METADATA` was posted against `-next` on 2026-10-15 and is not in 7.3.4.

## Alternatives discarded in the ADR

- B2 (`dentry_open()` per result): open side effects, `FAN_OPEN_PERM` waits and audit records
  inside a query.
- C (refuse confined callers): no kernel API can detect them, and the coarse forms disable
  queries for every stock Debian or Ubuntu kernel.

## Changes

- `docs/decisions/0053-queries-under-path-based-lsms.md`: new, proposed.
- `docs/references.md`: §91.
- `docs/security-roadmap.md`: dated note under the Landlock entry.
- `docs/history/README.md`, `CHANGELOG.md`: this entry.

No change to `layer/`, `include/` or the UAPI. FAQ question 6 and the site are unchanged,
because nothing they state changed: the ADR is a proposal.

## Tests

Documentation only. Run before the commit:

- `make lint`;
- `scripts/check-retired-claims.sh`;
- `git diff --check`.

Results: `make lint` exit 0 (shellcheck, SPDX, `STEPS_FILTER_PASS`), `RETIRED_CLAIMS_OK`, `git diff --cached --check` clean. No kernel test was run; no VM, host or remote machine was used.

## Limitations

- The Linux 6.12 and 7.0 trees of the matrix were not read; only v7.3.4.
- The upstream series status comes from the issue page and LWN's index of the posting, not from
  lore, which refuses automated reads (journal 0220).
- AppArmor with a denied subdirectory and TOMOYO were not tested.

## Next step

The maintainer decides on ADR-0053. If it is accepted as proposed:

- the documentation of option A;
- after 2026-12-17 11:21 BRT, its own ADR and specification for option E, under ADR-0042.
