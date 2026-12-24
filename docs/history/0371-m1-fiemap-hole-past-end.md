# 0371 — M1: a hole past the object's end in `moob_iomap_begin()`, so FIEMAP works on 6.12.117 and later (issue 254)

Started: 2026-12-24, 10:39 Brasília time. Ended: 2026-12-24, 10:58 Brasília time (read from
`date`). Status: **done**: the correction, its regression test, its references and this journal are
committed on branch `claudiofp/m1-fiemap-hole` (from `origin/main` at `6c787484`); not pushed, no
pull request. Written by Claude Code (an AI assistant, a subagent of the maintainer's session) for
the maintainer. Estimated effort: S. Recorded: about 20 minutes of calendar time, most of it
waiting for the test host's VM runs.

## Goal

Issue 254: on Debian's 6.12.122 the M1 module (`kernel/`, the frozen read-only image-format
prototype, run only as a regression check, not packaged) fails the `reads` phase of
`make vm-test` with `FAIL line 62: !extent(x,&ea) && !extent(y,&eb) (errno=22)`. FIEMAP with
`fm_length = ~0` fails because `moob_iomap_begin()` returns `-EINVAL` for a `pos` past the
object's aligned end, and stable commit `512d832beec8` ("iomap: don't lose a fiemap iteration
error when emitting the last extent", 6.12.117 and later) now returns that error to the caller.
M1 is frozen; this correction is the only change to it.

## Cause, read in the exact sources

`iomap_fiemap()` in `fs/iomap/fiemap.c` iterates from `fm_start` over the range `fiemap_prep()`
clamps to the maximum file size. M1's objects are one extent each: the first `iomap_begin` call
maps `[0, moob_align(size))`; the next one starts at the aligned end, where M1 returned `-EINVAL`.
In 6.12.116 (the tarball on the test host) the emission of the last extent,
`ret = iomap_to_fiemap(fi, &prev, FIEMAP_EXTENT_LAST)`, overwrote that error, so FIEMAP over the
whole range returned 0. In 6.12.122 and 7.3.4 the `if (ret < 0 && ret != -ENOENT) return ret;`
comes first. The error was already visible on older kernels when FIEMAP starts past the extent
(`fm_start` at or beyond the aligned end): then there is no previous extent to overwrite it.

## Decision

- **Past the object's end, report a hole covering the request.** `pos >= end` now returns
  `IOMAP_HOLE` with `offset = pos`, `length = length`, `addr = IOMAP_NULL_ADDR`, no flags, the
  device set. `iomap_fiemap_iter()` skips a hole without emitting an extent, and the mapping
  meets the three checks of `iomap_iter_done()` (`fs/iomap/iter.c`): it does not start after
  `pos`, its length is not 0, it ends after `pos`. Prior art: `zonefs_read_iomap_begin()` in
  `fs/zonefs/file.c` (6.12.122 and 7.3.4) does the same past EOF ("act as if there is a hole up
  to the file maximum size"). `docs/references.md` §106.
- **Kept as before:** `IOMAP_WRITE` gives `-EROFS`; a negative `pos` still gives `-EINVAL`; the
  mapping inside the object is unchanged. Reads are not affected: they stop at `i_size`, which is
  inside the aligned extent.
- **Alternatives not taken:** returning `-ENOENT` (which `iomap_fiemap()` tolerates) would hide
  only the FIEMAP case and give no mapping to other iomap users; clamping in `moob_fiemap()`
  would duplicate `fiemap_prep()` and leave `iomap_begin` with an error other filesystems do not
  return.
- `layer/` and the UAPI are not touched; `layer/` does not use iomap.

## Regression test

The existing check (`tests/mounted.c`, `extent()` with `fm_length = ~0`, now line 73) catches the
bug only on 6.12.117 and later. So `tests/mounted.c` gains two checks that hold on every kernel:
the one extent reported over the whole range carries `FIEMAP_EXTENT_LAST`, and `extents_from()`,
FIEMAP from the end of that extent (`fe_logical + fe_length`) to the end of the range, returns 0
with no extent mapped (line 78). Without the correction the latter fails on 6.12.111 too
(below).

## Tests (test host, KVM, CPUs 0-3 under `taskset`, each run under the shared VM lock while the syzkaller campaign used CPUs 4-7)

Commit `74336734` cloned from a bundle into `~/m1hole`; the negative clones carry
`kernel/main.c` of `origin/main` (`git checkout HEAD~1 -- kernel/main.c`) with the new test kept.
All runs are `MOOB_VM_KVM=1 MOOB_DEBIAN_KERNEL=<k> MOOB_ONLY=demo make vm-test`. The M1 phase has
no step name: `vm/init` runs it before the suite in every run, `MOOB_ONLY` included, and
`vm/in-container.sh` then requires `MOOBFS_VM_PASS`; `demo` only keeps the layer part short.
Times are Brasília calendar time.

- **`main` has no 6.12.122 case.** The first try on 6.12.122 stopped in 13 s at the image build
  (`Unsupported Debian VM kernel: 6.12.122`, from `vm/Dockerfile`, then from
  `vm/in-container.sh`). The 6.12.122 runs below were made in separate clones (`~/m1hole122`,
  `~/m1holeneg122`) carrying, uncommitted, only the 6.12.122 case of `vm/Dockerfile` and the
  6.12.122 entry of `vm/in-container.sh`'s kernel `case`, copied from branch
  `claudiofp/debian-6-12-122`; that branch's M1 skip from 6.12.117 was not copied. Nothing of it
  is committed here.
- With the fix, 6.12.122: rc 0, 10:52:40 to 10:55:15 (155 s); module built against
  `linux-headers-6.12.122+deb13-amd64`; `SHARED: inode=2/3 physical=12288 length=16384`,
  `MOOBFS_VM_PASS: shared extents, independent inodes, reads, readonly, remount, 15 malformed
  images`, `MOOBFS_ONLY_PASS: steps demo`.
- With the fix, 6.12.111 (the default): rc 0, 10:47:02 to 10:49:41 (159 s); the same three lines.
- Negative, 6.12.122: rc 2, 10:55:15 to 10:57:27 (132 s);
  `FAIL line 73: !extent(x,&ea) && !extent(y,&eb) (errno=22)` (the issue's line 62, moved by the
  new helper), `MOOBFS_VM_FAIL: reads`.
- Negative, 6.12.111: rc 2, 10:50:20 to 10:52:40 (140 s);
  `FAIL line 78: extents_from(x,ea.fe_logical+ea.fe_length)==0 (errno=22)`,
  `MOOBFS_VM_FAIL: reads`: the new check fails without the fix on a kernel before 6.12.117 too.
- `make checkpatch` on the test host: `checkpatch.pl: OK`, `spelling.txt: OK`,
  `const_structs.checkpatch: OK` (45 s). `make lint` there: exit 0 (shellcheck, SPDX, step filter,
  `check-requirements: 51 requirements, 111 distinct markers claimed`).
- **KASAN: not run, it cannot run M1.** `vm/kasan-local.sh` builds and stages only
  `layer/moobfs_layer.ko` and the layer tools, and `vm/kasan-guest.sh` loads only the layer; the
  README already says the M1 module has never run under KASAN. The change touches no locking and
  no object lifetime (it fills the caller's `struct iomap` and returns).
- Not run: the full `make vm-test`, the full KASAN suite (once per batch, before publication).
  Nothing was installed on the workstation.

## Limitations and next step

- **For the coordinator:** `vm/in-container.sh` on branch `claudiofp/debian-6-12-122` (journal
  0369) leaves M1 out from 6.12.117. Once that branch and this one are both on `main`, that skip
  can be removed, and M1 runs on 6.12.122 again; it is not touched here. Issue 254 stays open
  until this branch is merged.
- The default kernel and the supported list are unchanged (6.12.111; 6.12.122 enters with branch
  `claudiofp/debian-6-12-122`).

## Stacked on journal 0369's branch: M1 runs on 6.12.117 and later again (2026-12-24)

Started 15:37 Brasília time. The four branches to merge after the tag `v0.8.0-experimental`
were stacked locally in their merge order: journal 0367's (`claudiofp/distro-pin-drift`), then
journal 0369's (`claudiofp/debian-6-12-122`), then this one, then journal 0368's. On that stack
this branch's section of `docs/references.md` is §106 (journal 0367's is §105), and this
journal's mention of it reads §106. With the hole past the end in place, the skip journal 0369
added to `vm/in-container.sh` is removed: `case "$KERNEL" in 7.*) M1=0 ;; *) M1=1 ;; esac`, as
before journal 0369, so M1 is left out on 7.x only and runs on 6.12.122. This takes the place of
the note above "for the coordinator". The full `make vm-test` on 6.12.122 that confirms it is
recorded below.

**Full `make vm-test` on Debian 6.12.122 (2026-12-24).** At `2b6a619a` (the stack's head with the
skip removed), in a new clone on the test host, `MOOB_VM_KVM=1 MOOB_DEBIAN_KERNEL=6.12.122 make
vm-test` under the shared VM lock on CPUs 0-3 (the syzkaller campaign kept CPUs 4-7): rc 0,
15:39:25 to 16:12:12 (1,967 s). The guest kernel was `6.12.122+deb13-amd64` (`environment.txt`);
the console has `MOOBFS_VM_PASS` (M1: shared extents, independent inodes, reads, readonly,
remount, 15 malformed images), `MOOBFS_LAYER_PASS` and `MOOBFS_ACCEPTANCE_PASS`, and no `_FAIL`,
`BUG:`, `WARNING:` or call trace. So M1 runs and passes on 6.12.122 with the fix. Not run on the
stack: KASAN (once per batch, before publication; it loads only the layer), fstests, CI. Local
checks on the stack: `make lint`, `sh scripts/check-retired-claims.sh`, `sh scripts/check-pins.sh`
and `git diff --check` passed. Logs on the test host: `~/stackm1.log`, `~/stackm1-vmtest.log`,
`~/stackm1-console.log`. Ended 16:15 Brasília time.
