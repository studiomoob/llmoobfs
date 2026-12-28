# 0390 — Errors while checking query results: ADR-0065 (proposed)

Started: 2026-12-28, 12:56 Brasília time. Ended: 2026-12-28, 13:08 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **done on a local branch** (`claudiofp/eio-in-query`, from
`origin/main` at `ce149022`); not pushed, no pull request. Written by Claude Code (an AI
assistant, a subagent of the maintainer's coordinating session); no person reviewed it yet.
Estimated effort: S (the ADR; the issue estimated option 1 at M and option 2 at S). Effort
recorded: calendar time of one session, about 12 minutes; not comparable with the estimate,
which counts the maintainer's review and decision as well.

## Goal

Issue [#269](https://github.com/studiomoob/llmoobfs/issues/269): `caller_may_read()` in
`layer/index.c` turns every error other than `ENOMEM` into "left out", so an `EIO` from the lower
silently shortens an answer, while `docs/spec-m3.md` says operational failures return an error
and `docs/spec-query-v2.md` §4.2 names only `ENOMEM`. The maintainer's session asked for an
analysis and a proposed ADR, prior art first, with no change to `layer/`, `kernel/` or the UAPI.
The issue was not commented on.

## What was read

- `AGENTS.md`; issue #269; `docs/spec-query-v2.md` §4.2, §4.3, §4.7 and "First query";
  `docs/spec-m3.md` (authorization and operational failures); ADR-0042, ADR-0063 (its option B
  bit and constraints); journals 0178 (the `ENOMEM` correction), 0381 and 0385.
- `layer/index.c` at `ce149022`: `caller_may_read()`, `caller_may_list_above()`,
  `caller_may_getxattr()`, `caller_may_get_terms()`, `caller_may_get_proj()`, `query_run()` (when
  the check runs, how its result and errors reach the reply, the cursor of the last delivered
  result, the `ERANGE` partial answer of `QUERY3`), `query2_exec()` (`sc.check`), the v1 `QUERY`
  scope (`check = true`); `include/moobfs_ioctl.h` (`struct moob_info`, one reserved word left);
  `vm/suite.sh` steps `ioerror`, `hidingmount`, `renamewin`; `vm/kasan-guest.sh` steps `faults`
  and `fallbackfault`; the `CONFIG_DM_FLAKEY` and fault-injection options in `vm/*.config`.
- Kernel 7.3.4 on the test host (read-only, the tree the KASAN pin `KERNEL734_VERSION` builds):
  `fs/readdir.c`, `fs/xfs/xfs_itable.c`, `fs/btrfs/ioctl.c`, `fs/notify/fanotify/fanotify_user.c`,
  `fs/notify/inotify/inotify_user.c`, `fs/fserror.c`, `fs/stat.c`, `fs/namei.c`, the dm-flakey
  documentation. 6.12 was not read.
- POSIX.1-2024 `readdir()` and `nftw()` (The Open Group), fts(3) from Linux man-pages, fetched on
  2026-12-28. `docs/references.md` §121.

## Decisions (proposed, for the maintainer)

ADR-0065 classes the errors the check can meet (denied; gone, including `ELOOP` from
`LOOKUP_NO_SYMLINKS` and `EXDEV` from `LOOKUP_NO_XDEV`, which the issue had counted as
operational; `ENOMEM` and `EINTR`; operational) and weighs five options:

- **A**, fail the call on every operational error: rejected. Every checked candidate already
  matched the query; where readability is not yet known (fallback, labelling LSM, an error in the
  lookup or the permission check) the refusal tells the caller that a file holding its value
  exists, even one it may not read.
- **B**, omit and report a bit or count: rejected for the same reason, one bit at a time. It
  cannot share ADR-0063's bit, whose safety rests on not depending on the query's terms.
- **C**, keep omitting and document: no leak, but silent even where the caller is entitled.
- **D**, retry: only delays the choice; retries belong to the block layer.
- **E**, decide by entitlement (recommended): refuse the call where the caller's right is already
  established (a scoped query in a homogeneous domain; an error from `getxattr` after the read and
  listing checks passed, since `vfs_getxattr()` authorizes before reading); fail closed elsewhere,
  with a root-only tracepoint and, optionally, a root-only `GET_INFO` counter; no `printk`.

Prior art supporting the split: POSIX `nftw()` (an error "other than [EACCES]" ends the walk,
a denial is per entry), XFS bulkstat (`ENOENT`/`EINVAL` skipped, other errors returned, cursor at
the failing inode), `getdents` (the error comes back on the next call), and `plocate` (fail closed
when the caller's right is not known).

Questions left to the maintainer, in ADR-0065 §6: accept E; treat it as a correction (proposed)
or as the next kernel feature under ADR-0042; the counter or only the tracepoint; whole-call
failure (proposed) or the `getdents`/XFS partial answer for the reported case.

ROADMAP gains E18 (P2 / M, proposed); CHANGELOG under Unreleased; `docs/references.md` §121.

## Observations, not findings

- The `ENOMEM` rule of journal 0178 has the shape that rules out A: it refuses only when a
  matched candidate was being checked. Not assessed; for the security roadmap.
- Two channels exist today and ADR-0065 does not change them: the lower's own error message,
  readable where `kernel.dmesg_restrict=0`, and the time a failing read takes (the fallback timing
  journal 0114 left "not assessed").

## Tests

None of the module: no code changed. Checks run on this branch on 2026-12-28: `make lint` (exit
0), `sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`), `git diff --check` (clean).

## Limitations

- The test plan (ADR-0065 §7) was not run. Whether something in the index keeps the candidate's
  dentries cached (which would hide a lower fault from the lookup) was not audited.
- 6.12 sources were not read; `error_reads` of dm-flakey is to be checked there before use.
- The labelling-LSM `getxattr` case may not be constructible with a block fault after the hook.

## Next step

The maintainer's decision on ADR-0065. If E is accepted: the specification text first, then the
classifier and the tracepoint, the step `checkerror` on three lowers with its negative round, in a
correction batch with the batch's KASAN/lockdep round.
