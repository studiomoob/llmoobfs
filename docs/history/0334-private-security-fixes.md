# 0334 — Four checks the layer now leaves to the lower inode (private until disclosure)

Started: 2026-12-12, about 13:12 Brasília time. Ended: 2026-12-12, about 13:25 Brasília time.
Effort recorded: calendar time, about 15 minutes of one AI agent's session; estimate S.
Status: **in progress: fixes and regression tests pass in a VM and their negative rounds fail as required (2026-12-12); the batch's full `make vm-test`, SELinux and full KASAN/UBSAN/lockdep/kmemleak runs pass on the integrated tree (2026-12-12)**. Branch
`claudiofp/private-fix-a` (private: not pushed; it holds the private reproducers of journal 0332
and must not be published before the disclosure decision of `SECURITY.md`). Written by Claude
Code (an AI assistant), as an AI agent launched by the coordinating session.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351);
the branch was published with the batch after the disclosure decision. Status, which read "in
progress ... not pushed": **done**. The advisories GHSA-vv68-5wvq-3c3q and GHSA-hprj-f5m6-vr5j were
published with `v0.7.0-experimental` (journal 0351).

## Who reviewed

No person reviewed the fixes. The code was written and checked by an AI assistant, Claude Code;
the defects were found by journal 0330 (caprm) and the E5 pilot of journal 0332 (P1, P2, V1) and
reproduced on the dedicated host under KVM on ext4, btrfs and XFS lowers before this journal.

## Goal

Fix four defects of `layer/main.c`, each a case where the layer accepts what the lower refuses
to the same caller (ADR-0011 promise 2) or refuses what the lower accepts, and give each a
regression test that passes on the fix and fails without it. `layer/index.c` was not touched
(another agent works on V2 and V3 there).

## Decisions and fixes

1. **caprm (journal 0330).** `moobl_xattr_set()` removed `security.capability` with the mounter's
   credentials, after the VFS had checked `CAP_SETFCAP` over the owner of the layer's inode, stale
   when the lower file changed owner behind the layer. The mounter's credentials existed for the
   kernel's own removal when an ordinary user changes the file (`ATTR_KILL_PRIV`, which
   `setattr_prepare()` turns into `cap_inode_killpriv()` and a call of the handler). Decision:
   `moobl_setattr()` clears `ATTR_KILL_PRIV` before its own `setattr_prepare()` and keeps it in
   the iattr of the lower's `notify_change()`, so the lower's setattr removes the markings from its
   own inode after its own checks; every removal through the handler then runs with the caller's
   credentials and the lower decides. Alternatives set aside: refreshing the layer inode's owner in
   the handler (the VFS check has already run by then) and re-checking `CAP_SETFCAP` over the
   lower's owner in the handler while keeping the mounter's credentials (it would still have to
   tell the kernel's removal from a user's, and would skip the lower's LSM checks of the caller).
   A side effect, in the right direction: a chown through the layer no longer removes the
   capability before the lower checked the chown.
2. **P1.** `truncate(2)` and `open(O_RDONLY | O_TRUNC)` through the layer took write access on the
   layer's inode only; a file the lower denies writes to (a running program, `ETXTBSY`) was
   truncated. `moobl_setattr()` now takes `get_write_access()` on the lower inode around a size
   change, as `ovl_setattr()` does on the upper. `O_TRUNC` reaches the same function through
   `handle_truncate()`; `ftruncate()` is unaffected (a file open for writing already holds write
   access to the lower through `backing_file_open()`).
3. **P2.** `may_open()`, `vfs_truncate()` and `do_mmap()` check `S_APPEND` on the layer's inode,
   whose copy an RCU-walk revalidation does not refresh. After the lower file was made
   append-only behind a cached layer inode, its owner could open it for writing without
   `O_APPEND`, truncate it, or map an `O_RDWR | O_APPEND` open shared and writable. The layer now
   repeats the three checks on the lower inode: `moobl_open()` (`EPERM`), `moobl_setattr()` for
   `ATTR_SIZE` (`EPERM`), `moobl_mmap()` for `VM_SHARED` (`EACCES`). Refreshing the layer inode's
   flags at open (`ovl_copyflags()`'s way) was not chosen alone: the VFS's checks run before
   `->open`, so the flags would be fresh only for the next caller. The opposite direction (a
   stale `S_APPEND` left on the layer after the lower cleared it, refusing more than the lower)
   is the known R6 of journal 0312 and is not changed here.
4. **V1.** `moobl_copy_file_range()` and `moobl_remap_file_range()` did not call
   `moobl_sync_flags()`, so after `F_SETFL` cleared `O_APPEND` the backing file kept it and the
   lower call failed with `EBADF`. Both now sync the input and the output file first, as
   `ovl_copyfile()` does with `ovl_real_fdget()`. Clearing `O_APPEND` on an append-only lower
   inode stays refused by `moobl_sync_flags()`.

Prior art read (cited in `docs/references.md` §82): `fs/attr.c` (`setattr_prepare()`,
`notify_change()`), `fs/inode.c` (`__remove_privs()`), `security/commoncap.c`
(`cap_inode_killpriv()`, `cap_inode_removexattr()`), `fs/overlayfs/inode.c` (`ovl_setattr()`),
`fs/overlayfs/overlayfs.h` (`ovl_copyflags()`), `fs/overlayfs/file.c` (`ovl_copyfile()`,
`ovl_real_fdget_meta()`), `fs/namei.c` (`may_open()`), `mm/mmap.c` (`do_mmap()`),
`fs/read_write.c` (`generic_file_rw_checks()`), `include/linux/fs.h` (`get_write_access()`,
`put_write_access()`), in Linux 6.12.112 and the v7.0 and v7.3 tags. The helpers used have the
same form in the three series; `vma->vm_flags` stays readable in all three.

## Changes

- `layer/main.c`: the four fixes, one commit each.
- `vm/suite-e5fix.sh` (new, private, copied to `$BIN` by `vm/build-tests.sh`): steps `e5p1` and
  `e5p2`. `vm/suite.sh`: step `setflcopy` (public) and the three names in the `MOOB_ONLY` list;
  the three run in the full suite too. `vm/suite-stackcve.sh`: `stackcverm` described as the
  regression test of the fix; it stays "only when named" until a VM run shows it passing.
- `tests/setfl-copy.c`: header comment only.
- `CHANGELOG.md` (neutral lines), `docs/references.md` §82.
- Not changed on purpose: README, status pages, `docs/testing.md`, the site and the requirements
  registry; the public surfaces wait for the disclosure decision. `docs/history/README.md` is not
  indexed for 0330 to 0334 on this branch either.

## Tests

Run here (macOS, no VM): `make checkpatch` (passes after each commit) and `make lint` (passes;
its requirements check warns, as before, that most markers are claimed by no requirement). The C
of the layer was not compiled: no Linux kernel tree on this host.

To run on the dedicated host (none run yet):

| Step (`MOOB_ONLY=`) | Marker | Negative round: revert this hunk, the step must fail with |
|---|---|---|
| `stackcverm` | `STACKCVE_CAPRM_PASS` | the `XATTR_NAME_CAPS` branch of `moobl_xattr_set()` and `ia->ia_valid &= ~ATTR_KILL_PRIV` in `moobl_setattr()` restored: `scrm-caprm` |
| `ext4 btrfs xfs` | the steps' usual markers | none; `tests/layer.c`'s file-capability block must keep passing (an ordinary write still removes the capability, now through the lower's setattr) |
| `e5p1` | `E5FIX_P1_PASS` | the `get_write_access()` block of `moobl_setattr()` and its `put_write_access()` removed: `e5p1-truncate-ext4` |
| `e5p2` | `E5FIX_P2_PASS` | the `IS_APPEND` block of `moobl_open()` and the `VM_SHARED` block of `moobl_mmap()` removed: `e5p2-wronly-ext4` (only the mmap block: `e5p2-mmap-ext4`) |
| `setflcopy` | `SETFL_COPY_PASS` | the two `moobl_sync_files()` calls removed: `sfc-layer-ext4` |
| `e5p2` (cases of 2026-12-12, afternoon) | `E5FIX_P2_PASS` | only the new `IS_APPEND(file_inode(real))` block of `moobl_write_iter()` removed: `e5p2-noappend-aio-ext4`, on a guest kernel without 19b18e01d036 (6.12 before 6.12.119) |

The caprm fix changes when file capabilities are killed on a write, so the KASAN/lockdep round
of AGENTS.md applies to `stackcverm`, `ext4` and `e5p1` (a new `get_write_access()` around the
lower's `notify_change()`), and `make vm-test` in full before publication. With SELinux, the
lower's `security_inode_setattr()` now sees `ATTR_KILL_PRIV` on a write and asks `FILE__WRITE`
of the caller on the lower file, as a write on the lower directly does; the SELinux steps should
be part of the batch's full run.

### VM runs (2026-12-12, Brasília time)

Dedicated host (Mac mini, Debian 13, KVM), guest kernel `6.12.111+deb13-amd64`, combined branch
`claudiofp/private-fixes`.

- 13:25-13:34, `MOOB_ONLY="stackcverm e5p1 e5p2 setflcopy ext4 btrfs xfs"`: rc 0;
  `STACKCVE_CAPRM_PASS`, `E5FIX_P1_PASS`, `E5FIX_P2_PASS`, `SETFL_COPY_PASS` and the usual markers
  of the three lower steps.
- Negative rounds, 14:09-14:15, each on a branch that reverts only that fix's `layer/` hunk; every
  run failed with the expected tag: caprm `scrm-caprm` (14:09-14:11), P1 `e5p1-truncate-ext4`
  ("the layer answered 0 where the lower refuses with ETXTBSY=26", 14:11-14:12), P2
  `e5p2-wronly-ext4` (14:12-14:14), V1 `sfc-layer-ext4` ("EBADF from the backing file's stale
  O_APPEND", 14:14-14:15).
- Full KASAN/lockdep run started 14:20; full `make vm-test` follows. The SELinux steps are still
  to be run for this batch.

## Upstream's fix for the same class (2026-12-12, 16:31-16:50 Brasília time)

Effort recorded: calendar time, about 20 minutes of one AI agent's session (Claude Code); no
person reviewed this addition. Prior-art notes, kept outside the repository, compared P2 with
the 7.4 changes of `fs/backing-file.c`; citations in `docs/references.md` §84.

- **What upstream did.** Linux 19b18e01d036 ("backing-file: enforce append-only and immutable
  backing inodes", Cc stable) makes `backing_file_open()`, `backing_file_write_iter()`,
  `backing_file_splice_write()` and `backing_file_mmap()` check the backing inode's
  append-only (and, at open, immutable) flag, because the inode the VFS checked (FUSE
  passthrough's, or an overlay inode whose upper changed behind it) need not carry it. Linux
  afa735786a89 ("backing-file: pass RWF_NOAPPEND to synchronous writes", Cc stable) passes
  `RWF_NOAPPEND` on the synchronous path, so the backing inode refuses it. Stable backports:
  19b18e01 in 6.12.119, 6.18.63, 7.3.4; afa73578 in 6.12.120, 6.18.66, 7.3.7. P2's open and
  mmap checks are the same expressions with the same errnos; P2's `O_TRUNC` and setattr checks
  have no upstream counterpart.
- **Why per-path checks stay the shape here.** An out-of-tree module that must build and behave
  the same on 6.12, 7.0 and 7.3 kernels without the backport cannot rely on the shared helper;
  the layer repeats each check in its own file operation, as the helper now does. On a kernel
  with the backport the layer's check runs first and the helper's is redundant, same errno.
- **Gap found and closed.** `kiocb_set_rw_flags()` clears `IOCB_APPEND` for `RWF_NOAPPEND`
  after checking the layer's (stale) inode, and `moobl_sync_flags()` sees no `F_SETFL` change.
  Without the backport, an asynchronous write (Linux AIO with `aio_rw_flags = RWF_NOAPPEND`,
  io_uring) reaches `do_backing_file_write_iter()`'s asynchronous branch with the user's flags
  and lands at its offset in an append-only lower; a synchronous `pwritev2(RWF_NOAPPEND)` loses
  the flag and appends where the lower refuses with `EPERM`. Reasoned from the v7.3 source, not
  reproduced before the fix. New hunk: `moobl_write_iter()`, after `moobl_sync_flags()`, returns
  `EPERM` when the lower file has `O_APPEND`, the kiocb has lost `IOCB_APPEND` and the lower
  inode is append-only (19b18e01's expression); it runs before both the synchronous and the
  asynchronous paths. Second hunk, upstream's splice check in `moobl_splice_write()`:
  `do_splice()` and `do_splice_direct_actor()` already refuse an `O_APPEND` output on the layer
  file's flags, so the layer's check is reached only when an `F_SETFL` races with the call (and
  then the lower would append, not overwrite); kept for parity, not tested (a race).
- **Immutable at open: not added.** `may_open()` asks `inode_permission()` of the layer inode,
  which calls `moobl_permission()`, which asks `inode_permission()` of the lower inode with
  `MAY_WRITE`; that refuses an immutable inode with `EPERM`, the errno of `backing_file_open()`.
  A check in `moobl_open()` would be redundant; the new test case shows the behavior instead.
- **New `e5p2` cases** (`tests/e5-private.c`: subcommands `appendio`, `wopen`, `setimmutable`),
  layer against lower on ext4, btrfs and XFS, the layer first while its inode is stale: on one
  `O_RDWR | O_APPEND` open, a Linux AIO write of one byte at offset 0 with
  `aio_rw_flags = RWF_NOAPPEND` (raw `io_setup`/`io_submit`/`io_getevents`, no libaio; tag
  `e5p2-noappend-aio-<fs>`), a `pwritev2(RWF_NOAPPEND)` at offset 0 (`e5p2-noappend-sync-<fs>`),
  `ftruncate()` (`e5p2-ftruncate-<fs>`, decided by P2's setattr hunk), then the content read back
  through the same descriptor (`e5p2-content-<fs>`; the lower must refuse all three with `EPERM`,
  else `e5p2-control-io-<fs>`); and a file made immutable on the lower behind a cached layer
  inode, `open(O_WRONLY)` (`e5p2-immutable-<fs>`, control `e5p2-control-immutable-<fs>`). The
  helper never stats the file: a stat through the layer refreshes its flags. The AIO case runs
  first, so that a write accepted in a negative round cannot refresh the flags before it.
- **Negative rounds depend on the guest kernel.** On a kernel with 19b18e01's backport (6.12.119
  and later, 6.18.63, 7.3.4, 7.4), reverting P2's open or mmap hunk, or the new write hunk, does
  not make `e5p2` fail: the backing-file helper refuses anyway. With afa73578 (6.12.120 and
  later) the synchronous case passes without the new hunk too. A negative round counts only on a
  kernel without the backports; the runs above used guest `6.12.111+deb13-amd64` and the KASAN
  runs `6.12.116`, both without them. Each run of these steps records its guest kernel
  (`uname -r`).
- **Checks run here (macOS):** `make checkpatch` and `make lint` pass; `tests/e5-private.c`
  builds with `gcc -static -O2 -Wall -Wextra -Werror` in a Debian bookworm container (Linux
  headers 6.1), where `appendio` on an ordinary file returns 0 for the three calls, as expected.
  The module was not compiled (no kernel tree on this host) and no VM ran the new cases.
- **To run** on the dedicated host: `MOOB_ONLY="e5p2 ext4 btrfs xfs"` must print
  `E5FIX_P2_PASS`; negative round: revert only the new block of `moobl_write_iter()` (the
  `IS_APPEND(file_inode(real))` check), on a guest kernel without 19b18e01d036; `e5p2` must fail
  with `e5p2-noappend-aio-ext4`.

## P2 extension and batch validation (2026-12-12, 17:01 to 22:26 Brasília time)

- The `e5p2` cases of the afternoon (last row of the table) ran on the dedicated host at 17:01-17:08:
  `MOOBFS_ONLY_PASS: steps e5p2 ext4 btrfs xfs`. Negative round, only the `IS_APPEND(file_inode(real))`
  block of `moobl_write_iter()` reverted, 17:08-17:10: `MOOBFS_VM_FAIL: e5p2-noappend-aio-ext4 (the
  layer answered 0, the lower 1)`, as required. The guest ran the host's kernel,
  `6.12.111+deb13-amd64`, which has neither 19b18e01d036 nor afa735786a89, so the round is
  meaningful.
- The batch's runs on the integrated tree (branch `claudiofp/private-integrated`: the b55 items, these
  fixes and journal 0331's `getattr` fix), on the dedicated host: full `make vm-test` PASS
  (18:03-18:27); SELinux steps PASS (18:27-18:29); full KASAN/UBSAN/lockdep with kmemleak PASS
  (18:55-22:26: `MOOBFS_KASAN_PASS`, `KMEMLEAK_PASS: no unreferenced object from the layer`).
- Two failures on the way, neither in the layer:
  - The first full KASAN run (on the tree before integration) failed `rootpath-race-btrfs` with
    `ETIMEDOUT`: under kmemleak the step's index build exceeded the layer's CPU budget. The step
    alone passed with and without V3; the step now starts from 5,000 files when kmemleak is on
    (journal 0326).
  - A power loss at about 17:40 killed a KASAN run and left zero-byte benchmark binaries that
    `make` took as up to date; the next run failed `bench-w1-count-ext4`. The build directory was
    removed and the run repeated (the PASS above). Lesson: after a power loss, remove the build
    directories before a run.
- The series was rebased on main `3f6fb872` (only main's three files outside `layer/` changed) and
  signed by the maintainer on 2026-12-13.

## Disclosure decisions (2026-12-13)

The maintainer decided:

- V2 (journal 0335) is announced as a plain fix note in the release notes, not as an advisory: its
  effect is latency only (one CPU held about 262 ms while a domain of 300,000 entries of one name
  is released), with no data exposure, no access and no lockup; upstream handles this class as an
  ordinary bug. The advisories are caprm, and P1 with P2 (including the `RWF_NOAPPEND` item).
- The fixes ship in a tag, `v0.6.3-experimental`, and not on `main` only: the published packages
  for three distributions are built from tags, so their users get a fix only from a new version.
  `SECURITY.md` is unchanged (only `main` is supported); this tag is a recorded exception, as
  v0.6.1 was.
- Order: the 72-hour campaign of ADR-0051 ends clean (journal 0327), then the batch's pull request
  with the maintainer's approval, the tag and packages, and the advisories published with the
  release, V2's note in its release notes.

## Limitations

- Nothing was run in a VM; every behavior above is the proposal, not the tested behavior.
  (Note, 2026-12-12: superseded by the VM runs above.)
- Not compiled against 6.12, 7.0 or 7.3 here.
- `e5p2`'s refusal of `truncate` and `O_TRUNC` checks the layer against the lower, but only the
  open and mmap halves were reproduced as defects in journal 0332's run; the setattr check is a
  defence for the same stale flag.
- `setflcopy` does not test the append-only refusal: a copy or a clone into a file whose lower
  became append-only behind the layer after `F_SETFL` cleared `O_APPEND` should fail with `EPERM`
  from `moobl_sync_flags()` (unchanged code, now also reached from these two calls); no step
  covers that case yet (`tests/fcntl-flags.c` tests `F_SETFL` on an ordinary file only).

## Next step

Run the five rows above on the dedicated host, with the negative rounds, then the KASAN/lockdep
rounds; record the results here and close the journal; then the disclosure decision of
`SECURITY.md` decides when the branch, the steps and the public surfaces are published.

2026-12-12, 16:50: also run the new `e5p2` cases and their negative round (last row of the
table) on the dedicated host with a guest kernel without 19b18e01d036, recording `uname -r`.

2026-12-13: done (section "P2 extension and batch validation"). What remains is the disclosure
decision of `SECURITY.md`; the 72-hour campaign of ADR-0051 runs on this tree (journal 0327).

*Note, 2026-12-18:* before the batch's pull request, the headers of `vm/suite-e5fix.sh`,
`vm/suite-e5repro.sh` and `tests/e5-private.c`, and the lines of `vm/suite.sh` and
`vm/build-tests.sh` that named them private, were reworded: these regression tests and
reproducers are published with the fixes and the advisories, as the disclosure decisions above
order. The "PRIVATE" markers were removed from the batch's commit messages, which changes no tree.
The two advisories were created as drafts, visible to the maintainers only: A (caprm) is
GHSA-vv68-5wvq-3c3q and B (P1, P2 and the `RWF_NOAPPEND` item) is GHSA-hprj-f5m6-vr5j, both
severity low, CVSS 3.1 as in the disclosure decisions. `SECURITY.md` (a row for
`v0.6.3-experimental` and an update paragraph) and the `CHANGELOG.md` entries name them; they are
published with the tag.

*Note, 2026-12-18:* the tag is `v0.7.0-experimental`, not `v0.6.3-experimental`: since
`v0.6.2-experimental` the UAPI gained `MOOB_IOC_QUERY3` (journal 0318), an addition of
functionality, which journal 0284's rule marks with a minor version (journal 0351). The two
advisories name `v0.7.0-experimental` as the patched version.
