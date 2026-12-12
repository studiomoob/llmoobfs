# 0331 — Multi-mode harness (roadmap E4)

Started: 2026-12-12, morning, Brasília time. Ended (this round): 2026-12-12, about 11:10 Brasília
time. Status: **implemented, not yet run in a VM**. Branch `claudiofp/b55-e4`. Written by Claude
Code (an AI assistant) for the maintainer. Effort recorded: calendar time, under one hour for
this round; the roadmap estimate is M.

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
  the full suite with it. Nothing above shows that the layer passes it.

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

The coordinator runs `MOOB_ONLY=multimode make vm-test`, then the step under KASAN/lockdep with
the batch; every `MULTIMODE_EXPECTED` and any `MULTIMODE_DIFF` line is recorded here with the
decision taken on it. Open questions: whether `mkfifo`/`O_TMPFILE` and the read-only ordering
should be stated in a specification (README limitations or spec-m2 §4) rather than journals and
the research note.
