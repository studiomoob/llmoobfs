# 0331 — Multi-mode harness (roadmap E4)

Started: 2026-12-12, morning, Brasília time. Ended (this round): 2026-12-12, about 11:10 Brasília
time. Status: **implemented, not yet run in a VM**. Branch `claudiofp/b55-e4`. *Note, 2026-12-12,
17:00 Brasília time:* first VM run on s390x; it passes on ext4 and btrfs and fails on XFS, where
the layer reports a size the lower does not have for directories, a layer defect (section "VM run,
2026-12-12"). *Note, 2026-12-12, 17:10 Brasília time:* the fix is written, not yet run in a
VM (section "Fix, 2026-12-12"). *Note, 2026-12-18, Brasília time (journal 0358):* run on x86-64 at `4c6ba877`, under KVM with the Debian 6.12.111 kernel and under KASAN/UBSAN/lockdep/kmemleak with 6.12.116: `MULTIMODE_PASS` on ext4, btrfs and XFS, 96 differences, all of them listed ones; the negative round (the `getattr` fix reversed) fails at `mm-layer-view-differs-from-lower-xfs` with the four directory sizes above. E4 is done. The status line above is kept as written. Written by Claude
Code (an AI assistant) for the maintainer. Effort recorded: calendar time, under one hour for
this round; the roadmap estimate is M.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status, which read "implemented, not yet run in a VM": **done**. The fix of section "Fix,
2026-12-12" went into the integrated tree; the step `multimode`, part of the complete run, passed
with it in the batch's full `make vm-test` and full KASAN/lockdep runs on x86-64 (2026-12-12,
journal 0334; 2026-12-17, journal 0345) and in the pull request's four KASAN legs. The failing round
is the first run without the fix (s390x, "VM run, 2026-12-12"); a separate round of the fixed tree
with the one line removed is not recorded.

## Goal

Roadmap item E4 (journal 0326): the same operations on the plain lower, through the layer and
over a read-only lower, results compared, as unionmount-testsuite does. Equal answers in every
mode, or each difference explained by a document. No change to `layer/` or `include/`.

## Decisions

- **Four modes, two pairs.** `plain` (the lower directory), `layer` (default options, so
  `domain_depth=1`), `plainro` (a read-only bind mount of a lower directory) and `layerro` (the
  layer over that bind mount). `plain` is compared with `layer` (pair rw), `plainro` with
  `layerro` (pair ro). Comparing the read-only layer with a read-only plain mount, not with the
  writable plain run, keeps `EROFS` itself out of the expected differences: only its order
  relative to other refusals remains.
- **Layer over layer is no mode.** The module refuses a lower that is a layer mount
  (`moobl_fill_super`, R-LOWER-3 of `research-stacked-fs-kernel-rules.md`), and `run_lower`
  already checks the refusal (`layer-stack-on-itself`). unionmount-testsuite's `--ovov` has no
  counterpart.
- **Phases.** Phase a builds a tree (two domains `d1`, `d2`, files with patterns, a symlink,
  six typed attributes of every type, a plain `user.*` and a `trusted.*` attribute); phase b
  operates on it. Writable modes run a then b; read-only modes have a built on the writable
  lower in both fixtures (checked equal), then run b through the read-only view.
- **Normalized results.** One line per operation, `ok` (with the data for reads) or the errno
  name; then a dump of the tree sorted by name: type, mode, owner, link count, size (directories
  included), an FNV-1a hash of the content or the link target, and every `user.*` and
  `trusted.*` attribute in hex. Not compared, on purpose: timestamps, block counts, inode and
  device numbers (R-INODE-4), `security.*` (the LSM's labels).
- **Expected differences live beside the script**, in a table of `tests/multimode.c`: the
  operation tag, the pair, the result on the plain side, the result through the layer and the
  document that states it. Each accepted difference is printed (`MULTIMODE_EXPECTED`) with that
  source; anything else is `MULTIMODE_DIFF` and fails. A difference whose operation is not in
  the table is never accepted, except the read-only rule below.
- **Convergence.** Each refused operation is followed by one that undoes it on the plain side
  (remove the attribute, move the directory back, unlink the FIFO), so the final trees must be
  equal; the follow-up's own difference is listed as "follows Bnn".
- **Extra checks.** After the writable layer run, the layer's view must equal a dump of the
  lower directory taken after unmount (the view is not stale); the read-only fixtures must be
  unchanged after both read-only runs.
- **One new step file**, `vm/suite-multimode.sh`, sourced by `vm/suite.sh` (four lines there
  plus the step name), staged by `vm/in-container.sh` as `/suite-multimode.sh` and read from
  `$REPO/vm/` under the KASAN harness.

## Expected differences and their sources

| Operation | rw: plain → layer | ro: plain → layer | Source |
| --- | --- | --- | --- |
| B10/B11 set and remove `user.moob.Bad` | ok → `EINVAL` | `EROFS` → `EINVAL` | REQ-ATTR-001, client contract §4 |
| B12 set `user.moob.text` without a type byte | ok → `EINVAL` | `EROFS` → `EINVAL` | REQ-ATTR-002 |
| B13 remove it | ok → `ENODATA` | equal | follows B12 |
| B14/B15 set and remove `user.moob.format` | ok → `EPERM` | `EROFS` → `EPERM` | REQ-ATTR-001 |
| B16 set a NaN double | ok → `EINVAL` | `EROFS` → `EINVAL` | REQ-ATTR-002 |
| B17 remove it | ok → `ENODATA` | equal | follows B16 |
| B32 rename directory `d1/sub` into domain `d2` | ok → `EXDEV` | `EROFS` → `EXDEV` | REQ-DOMAIN-001, client contract §2 |
| B33 rename it back | ok → `ENOENT` | (generic rule) | follows B32 |
| B64 `mkfifo` | ok → `EPERM` | `EROFS` → `EPERM` | journals 0075 and 0155 (no `.mknod`) |
| B65 unlink the FIFO | ok → `ENOENT` | (generic rule) | follows B64 |
| B66 `O_TMPFILE` | ok → `EOPNOTSUPP` | `EROFS` → `EOPNOTSUPP` | journal 0075 (no `.tmpfile`) |
| any operation, ro pair | — | `EROFS` → `ENOENT`, `EEXIST`, `ENOTDIR`, `EISDIR`, `EPERM` or `EINVAL` | R-LOWER-4: the layer's own mount is writable, so the VFS's lookups and checks and the layer's refusals come before the lower's `EROFS` |

The read-only ordering was checked against `fs/namei.c` of v6.12 (`filename_create()`,
`do_unlinkat()`, `vfs_mknod()`, `vfs_tmpfile()`; `docs/references.md` §78) and against
`moobl_xattr_set` and `moobl_rename`, which make their checks before `moobl_want_write`.
Which operations the generic read-only rule will actually accept is known only after the VM run.

## VM run, 2026-12-12

Run by the coordinator (Claude Code, an AI assistant, for the maintainer) on the project's IBM
LinuxONE s390x VM, guest kernel `6.12.111+deb13-s390x` under KVM, tree `5b4fb49`,
`MOOB_ONLY=multimode`, 16:33:41–16:34:08 Brasília time, rc 1. Analysis in this section by Claude
Code, from the log and the sources cited; no change to `layer/` was made.

**ext4 and btrfs: passed.** Each gave 13 `MULTIMODE_EXPECTED` in the rw pair (B10, B11, B12, B13,
B14, B15, B16, B17, B32, B33, B64, B65, B66) and 19 in the ro pair (B10, B11, B12, B14, B15, B16,
B18, B30, B32, B33, B35, B43, B44, B45, B46, B48, B64, B65, B66), 0 `MULTIMODE_DIFF`, the layer's
view equal to the lower's after unmount and the read-only fixtures unchanged. In the ro pair, B13
and B17 are equal (both sides `ENODATA`), and B18, B30, B33, B35, B43–B46, B48 and B65 were
accepted by the generic read-only rule (R-LOWER-4): the ordering the table could not check in
advance.

**XFS: failed** at `mm-layer-view-differs-from-lower-xfs`, the check that the layer's view after
the writable run equals a dump of the lower directory after unmount. Four lines differ, all
directories, and only in the size; layer's view first, lower's second:

```
dump . d 0755 0:0 nlink=4 size=0 xattrs=
dump . d 0755 0:0 nlink=4 size=26 xattrs=
dump ./d1 d 0711 0:0 nlink=3 size=0 xattrs=user.moob.dkind=01646f6d
dump ./d1 d 0711 0:0 nlink=3 size=99 xattrs=user.moob.dkind=01646f6d
dump ./d1/sub2 d 0755 0:0 nlink=2 size=0 xattrs=
dump ./d1/sub2 d 0755 0:0 nlink=2 size=15 xattrs=
dump ./d2 d 0755 0:0 nlink=2 size=0 xattrs=user.moob.dkind=016f74686572
dump ./d2 d 0755 0:0 nlink=2 size=25 xattrs=user.moob.dkind=016f74686572
```

The step stops there, so the XFS rw and ro comparisons did not run; from the cause below they
would show the same directory sizes as differences.

### Cause

The dump takes `lstat()` (`tests/multimode.c`, `dump_one()`), so the size shown through the layer
is what `moobl_getattr()` reports. `moobl_getattr()` (`layer/main.c:1301-1324`) calls the lower's
`vfs_getattr()` into `lower_stat`, then `moobl_copy_attr()` copies the lower **inode's** `i_size`
into the layer inode (`fsstack_copy_inode_size()`, `layer/main.c:60`) and `generic_fillattr()`
fills the answer from the layer inode. Of `lower_stat` it keeps blocks, block size, the statx
attributes, the birth time and what `moobl_statx_lower()` adds; it drops `lower_stat.size`.

That is right only where the lower keeps the VFS `i_size` equal to what its own `getattr`
reports. In 6.12.116:

- **XFS does not for directories.** `xfs_vn_getattr()` reports `stat->size = XFS_ISIZE(ip)`
  (`fs/xfs/xfs_iops.c:592`), and `XFS_ISIZE()` is `i_size_read()` only for regular files and
  `ip->i_disk_size` otherwise (`fs/xfs/xfs_inode.h:189-194`). The VFS `i_size` is written from
  `i_disk_size` once, in `xfs_setup_inode()` (`fs/xfs/xfs_iops.c:1300`), when the inode is created
  (`xfs_icreate()`, `fs/xfs/xfs_inode.c:597`, with `i_disk_size` still 0,
  `fs/xfs/libxfs/xfs_inode_util.c:314`) or read in (`xfs_setup_existing_inode()`,
  `fs/xfs/xfs_icache.c:836`). The directory code then changes only `i_disk_size`:
  `xfs_dir2_sf_create()` after the inode is set up (`fs/xfs/libxfs/xfs_dir2_sf.c:831`, called
  from `xfs_dir_init()`), and the short-form add, remove and inode-number conversions
  (`xfs_dir2_sf_addname_easy()` and `_hard()`, `xfs_dir2_sf_removename()`, `xfs_dir2_sf_toino4()`
  and `_toino8()`: `xfs_dir2_sf.c:490`, `580`, `972`, `1194`, `1266`), which are the forms of the
  small directories of this test. No XFS directory path calls `i_size_write()`; symlinks, by contrast, do
  (`fs/xfs/xfs_symlink.c:194`), which is why `d1/s1` showed no difference. So an XFS directory
  made in this session has VFS `i_size` 0, and one read from disk keeps the size it had when it
  was read, while `stat` on the lower gives the current size. The layer reports the stale value.
- **ext4 does.** A directory grows a block at a time in `ext4_append()`, which updates
  `inode->i_size` and `i_disksize` together (`fs/ext4/namei.c:86-87`), and `ext4_getattr()` fills
  from the inode (`generic_fillattr()`, `fs/ext4/inode.c:5759`).
- **btrfs does.** A name added to or removed from a directory changes its VFS size by twice the
  name length (`btrfs_i_size_write()`, `fs/btrfs/inode.c:6539-6540` and `4209`, `4381`), and
  `btrfs_getattr()` fills from the inode (`generic_fillattr()`, `fs/btrfs/inode.c:7878`).

The log prints only differing lines, so the ext4 and btrfs directory sizes themselves are not in
it; that they matched is shown by the passing comparison (14 lines, 0 differences), not by values.
The 6.12.116 sources were read from the stable tree at that tag; the guest ran 6.12.111, and the
lines above are not expected to differ between the two (not checked line by line).

### Prior art

- overlayfs: `ovl_getattr()` (`fs/overlayfs/inode.c:156-173` of 6.12.116) fills the whole answer
  with `ovl_do_getattr()` on the real path, the real filesystem's own `getattr`, then adjusts
  device, inode number, link count of merged directories and, for metacopy files, blocks; it never
  takes the size from an inode. Over XFS it reports XFS's directory size.
- eCryptfs: `ecryptfs_getattr()` (`fs/ecryptfs/inode.c:1019-1037`) has MoobFS's pattern
  (`fsstack_copy_attr_all()` from the lower inode, `generic_fillattr()` on its own inode, blocks
  from the lower's `getattr`), and from the source would show the same difference over XFS
  directories (inference, not run).

### Decision: (a), a layer defect; fix not implemented

Not (c): the dump through the layer runs while the layer's `getattr` asks the lower on that very
call, and the lower's `getattr` gives the right size at once (the lower dump ran after unmount,
but nothing between the two dumps writes to the tree); the layer drops it. Not (b): no document
states this difference, and the documents that apply say the contrary. REQ-PASS-001 promises the
same final tree through the layer as on the lower, and this step's tree includes directory sizes
on purpose (Decisions above); spec-m2 §1 says that what the lower does not offer is "reported,
not simulated", and here the layer reports a size the lower does not report. POSIX leaves
`st_size` unspecified for directories, so programs should not rely on it, and nothing in the
module reads it; the defect is low severity and has no security effect. It is a defect still:
two `stat` calls on the same object, one through the layer and one on the lower, disagree.

**Minimal fix (proposal, not implemented; a change to `layer/`, which restarts the stage-3
fuzzing count under ADR-0051 and needs the maintainer's decision):** in `moobl_getattr()`, after
`generic_fillattr()`, take the size from the lower's answer, `stat->size = lower_stat.size;`, as
`ovl_getattr()` does by using the real `getattr` for the whole answer. For every type and lower
seen so far this changes only XFS directories: regular files on XFS report `i_size_read()`
anyway, and ext4 and btrfs report the inode's size. Its regression test is this step on XFS; the
negative round is the same tree without the line (the step fails at
`mm-layer-view-differs-from-lower-xfs`, as in this run). Whether the layer inode's own `i_size`
should also follow for directories (for `llseek` of a directory through the layer, if any path
uses it) is to be checked when the fix is written.

**Not done, on purpose:** listing the XFS directory sizes as `MULTIMODE_EXPECTED`. That would
silence a defect. Until the fix lands, the step `multimode` fails on XFS, and since it is part of
the complete run, a full `make vm-test` of a tree with this step and without the fix fails. The
coordinator decides whether the step waits for the fix or the fix goes first.

## Fix, 2026-12-12

Started 17:08, ended 17:10 Brasília time (calendar time, the same as the effort). Written
by Claude Code (an AI assistant) for the maintainer, who approved the minimal fix proposed above.
Made in the private integration tree `claudiofp/private-integrated`, one commit on top of the b55
items and the private fixes.

**Change.** In `moobl_getattr()` (`layer/main.c`), after `generic_fillattr()`:
`stat->size = lower_stat.size` when `lower_stat.result_mask` has `STATX_SIZE`, with a comment
naming `ovl_getattr()` and the XFS reason. The layer inode's own `i_size` is unchanged: a
directory opened through the layer seeks with `moobl_dir_llseek()`, which calls `vfs_llseek()` on
the lower file, so no path reads the layer directory's `i_size` for anything but `getattr`.

**The size mask.** The request mask needs no `STATX_SIZE` added. `vfs_getattr_nosec()` of
6.12.116 (`fs/stat.c:136-172`) zeroes the answer and sets `STATX_BASIC_STATS`, which holds
`STATX_SIZE`, in its result mask before the filesystem's `getattr` runs, whatever the caller
asked; `xfs_vn_getattr()` fills `stat->size` unconditionally (`fs/xfs/xfs_iops.c:592`), as
`generic_fillattr()` does for ext4 and btrfs. So over the supported lowers the guard is always
true. It is kept because a filesystem may clear a basic bit it cannot vouch for (the VFS does for
`STATX_ATIME` on `SB_NOATIME`, `fs/stat.c:148-149`), and the 7.0 and 7.3 paths of
`moobl_lower_getattr()` were not read for this; when the bit is clear the layer keeps its earlier
answer, the lower inode's `i_size`, rather than a zeroed field. The same guard style is used for
`STATX_BTIME` in this function.

**Blocks.** Not the same defect. `stat->blocks` was already taken from the lower's answer
(`lower_stat.blocks`), and `xfs_vn_getattr()` computes it from `i_nblocks` and
`i_delayed_blks` at each call (`fs/xfs/xfs_iops.c:602`), not from a VFS field set once; the run
above showed only sizes differing. Not changed.

**Other fields.** Mode, owners, link count and times still come from the layer inode after
`moobl_copy_attr()`; XFS keeps those in the VFS inode, and the run showed no difference in them.
Not changed.

**Tests.** None run in a VM for this fix yet: the module cannot be built on the machine where it
was written (macOS). Run here: `make checkpatch`, `make lint` and
`scripts/check-retired-claims.sh`, all passing. Pending, in this order: `MOOB_ONLY=multimode`
on XFS (and ext4 and btrfs) with the fix, expecting `MULTIMODE_PASS`; the negative round, the
same tree without the one line `stat->size = lower_stat.size;`, which must fail at
`mm-layer-view-differs-from-lower-xfs` as the first run did; then x86-64 and KASAN/lockdep with
the batch. Since this changes `layer/`, it restarts the stage-3 fuzzing count under ADR-0051.

## Changes

- `tests/multimode.c` (new): the script (19 operations in phase a, 68 in phase b), the dump,
  the comparator and the table of expected differences.
- `vm/suite-multimode.sh` (new): the step; `vm/suite.sh`: step name `multimode`, its comment
  and the sourcing block after `lowerro`; `vm/in-container.sh`: stages the step file;
  `vm/build-tests.sh`: builds `multimode`.
- `docs/testing.md`: the `MULTIMODE_PASS` row in the layer suite table and a section "Multi-mode
  comparison".
- `docs/requirements/requirements.yaml`: REQ-PASS-001, operations through the layer give the
  lower's answers (spec-m2 §2 and §4, R-LOWER-4), verified by `MULTIMODE_PASS` and
  `LAYER_PASSTHROUGH_TESTS_PASS`.
- `docs/references.md` §78: unionmount-testsuite, the overlayfs documentation, `fs/namei.c`.

## Evidence

- `tests/multimode.c` builds with the flags of `vm/build-tests.sh` (`-static -O2 -Wall -Wextra
  -Werror -Iinclude`) with gcc in a `debian:trixie-slim` container.
- In that container (Docker Desktop's kernel, the container's overlayfs root, not a MoobFS
  mount), `run ab` on two directories and `compare rw` of them: 87 operations, 0 differences;
  `trusted.mm` gave `EPERM` there (no `CAP_SYS_ADMIN`), the same in both. The comparator was
  checked with doctored outputs: listed differences accepted and printed with their source, an
  unlisted one (`EXDEV` on a file rename, `EIO` on a create) fails with exit 1.
- `make lint` (shellcheck, SPDX, steps filter, `scripts/check-requirements.sh`): passes; 16
  requirements, 17 markers claimed.
- **Not yet run:** the step itself in a VM (`MOOB_ONLY=multimode make vm-test`), under KASAN,
  the full suite with it. Nothing above shows that the layer passes it. *Note, 2026-12-12:* run
  once on s390x (section "VM run, 2026-12-12"): passes on ext4 and btrfs, fails on XFS. Still not
  run: x86-64, KASAN/lockdep, the full suite with the step.

## Limitations

- Root only; other uids, user namespaces and idmapped lowers are E3's and other steps' subject.
- The read-only lower is a read-only bind mount, not a read-only filesystem (squashfs or EROFS
  as unionmount-testsuite's `--squashfs` uses); a read-only superblock is not tested.
- The table cannot be checked in advance against the kernel: the first VM run may print a
  `MULTIMODE_DIFF` that is a real finding (for example a stale directory size or link count
  through the layer, or a hard link across domains refused) or an expectation to add with its
  source. Either is recorded here, not silenced.
- `mkfifo` and `O_TMPFILE` refusals are stated only in journals (0075, 0155), not in a
  specification or the client contract.

## Proposed CHANGELOG lines (for the coordinator)

```
- Tests: roadmap E4, a multi-mode harness in the manner of unionmount-testsuite
  (`tests/multimode.c`, step `multimode`, `vm/suite-multimode.sh`): one operation script on the
  plain lower, through the layer and over a read-only lower on ext4, btrfs and XFS, results and
  final trees compared; each allowed difference names its source. Marker `MULTIMODE_PASS`;
  requirement REQ-PASS-001. Not yet run in a VM (journal 0331).
```

## Next step

*Note, 2026-12-12:* after the first run, the next step is the maintainer's decision on the
`moobl_getattr()` size fix (section "VM run, 2026-12-12"), then the step again on XFS with and
without the fix, then on x86-64 and under KASAN/lockdep. *Note, 2026-12-12, 17:10 Brasília time:* the fix is written
(section "Fix, 2026-12-12"); the VM runs with and without it are the next step. The original next step follows.

The coordinator runs `MOOB_ONLY=multimode make vm-test`, then the step under KASAN/lockdep with
the batch; every `MULTIMODE_EXPECTED` and any `MULTIMODE_DIFF` line is recorded here with the
decision taken on it. Open questions: whether `mkfifo`/`O_TMPFILE` and the read-only ordering
should be stated in a specification (README limitations or spec-m2 §4) rather than journals and
the research note.
