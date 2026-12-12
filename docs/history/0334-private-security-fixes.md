# 0334 — Four checks the layer now leaves to the lower inode (private until disclosure)

Started: 2026-12-12, about 13:12 Brasília time. Ended: 2026-12-12, about 13:25 Brasília time.
Effort recorded: calendar time, about 15 minutes of one AI agent's session; estimate S.
Status: **in progress: fixes and regression tests pass in a VM and their negative rounds fail as required (2026-12-12); the batch's full KASAN/lockdep run and full `make vm-test` are running**. Branch
`claudiofp/private-fix-a` (private: not pushed; it holds the private reproducers of journal 0332
and must not be published before the disclosure decision of `SECURITY.md`). Written by Claude
Code (an AI assistant), as an AI agent launched by the coordinating session.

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
