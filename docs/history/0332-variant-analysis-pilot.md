# 0332 — E5 pilot: variant analysis of past fixes with an LLM

Started: 2026-12-12, about 10:55 Brasília time. Ended: 2026-12-12, about 11:35 Brasília time.
Status: **candidates and reproducer proposals written; nothing run**. *Note, 2026-12-18, Brasília time (journal 0358):* the five reproduced candidates (V1, V2, V3 and the private P1, P2) were first reproduced under KVM and fixed (journals 0334, 0335); on 2026-12-18 step `e5repro` reproduced all five under KASAN/UBSAN/lockdep/kmemleak on 6.12.116 on the tree before the fixes, with no kernel diagnostic, and none on the current tree. The pilot is done; its yield and cost are in journal 0358. The status line is kept as written. Branch
`claudiofp/b55-e5`, from `69664c5c`. Written by Claude Code (an AI assistant) for the maintainer.
Effort recorded: calendar time, about 40 minutes of one AI agent's session (one context
compaction in between), against the M estimate of ROADMAP item E5 for the whole pilot, which also
includes reproduction on the dedicated host.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status, which read "candidates and reproducer proposals written; nothing run": **candidates
reproduced and fixed; E5's record open**. The coordinator ran the reproducers on the dedicated host
under KVM over ext4, btrfs and XFS (journals 0334 and 0335), and the candidates were
confirmed and fixed there (V1 and the private one in journal 0334, V2 and V3 in journal 0335). Left
open: E5's count of reproduced findings and their cost recorded against this journal, and
`docs/review-findings.md` B9, which lists V2 and V3 only.

*Note, 2026-12-30 (journal 0402):* the cost of reproduction, left open by the note above, is
gathered from journals 0334, 0335 and 0358 in journal 0402, with what was never recorded (the
tokens after the search, the duration of the first reproduction under KVM, any person's time).
E5 is closed.

## Goal

ROADMAP item E5: a pilot of execution-validated bug hunting with an LLM. It starts with variant
analysis (§79 of `docs/references.md`): take the bugs this project has already fixed, state each
pattern in one line, look in `layer/` and `common/` for the same pattern left elsewhere, attack
every candidate before keeping it, and write a reproducer for each one that survives. A candidate
becomes a finding only when its reproducer fails under KASAN in a VM; this journal records the
first half, and the coordinator reproduces on the dedicated host.

## Who reviewed

The review of the code was made by an AI assistant, Claude Code, as an AI agent launched by the
coordinating session; no person reviewed the candidates yet. `layer/`, `include/` and `common/`
were read, not changed.

## Method

1. Seeds: every fixed bug of `docs/review-findings.md`, ADR-0011 (F1 to F17), the published
   advisories and the fix commits since the first release (116 non-merge commits that touch
   `layer/` or `common/`), reduced to one line per bug pattern.
2. Search: `layer/main.c` read in full, `layer/index.c` read almost in full, `common/attr.c` and
   `include/moobfs_ioctl.h`; each site that matched a pattern was recorded with its file and
   line, the argument from the code, and whether the fix of the seed covers it.
3. Adversarial check: each candidate was argued against, first from the VFS (Linux 6.12.112:
   which check the VFS already makes before the layer is called, and on which inode), then from
   ADR-0011 (a promise of the layer, or non-promise 2, changes made behind the layer), then from
   the register (already known). Only candidates that survived all three were kept.
4. Reproducers: one per survivor, as a program under `tests/` when the candidate is not a
   security matter; the others went to a private file outside the repository (`SECURITY.md`),
   with the same content.

## Seeds

30 patterns. One line each:

| Seed | Pattern |
|---|---|
| F3 | an attribute change forwarded with `ATTR_MODE` together with `ATTR_KILL_S*ID` |
| F4 | the mounter's credentials keep a capability the lower would refuse the caller |
| F5, F16 | an operation done with the mounter's credentials skips a decision the lower takes from the caller |
| F6, C1 | a per-result check asks less than the access it stands for |
| F7, F10, V-c | a wait (I/O, lock, memory) while a shared index lock is held |
| F8 | a failure path that leaks a reference |
| F11 | a write to the lower with no write access taken on the lower |
| F12 | an idmapped lower |
| F13 | a classification decided before the loader registers |
| F14, R2-1 | a walk with no depth limit |
| F9, F15, F17 | holes in the homogeneity rule of a domain |
| GHSA-756j | an inode number reused without its generation |
| R1, V7 | `F_SETFL` not carried to the backing file before an operation that reads its flags |
| V8, B4-1 | the lower's whole `i_flags` copied to the layer inode |
| R2-3, R2-8 | a partial or empty record left by a failed update |
| R2-4 | a failed instantiation that leaves the lower object |
| R2-6 | a failed recording of a path |
| R2-7 | a reset of a flag for the whole mount |
| R2-10 | `ENOENT` during a scan taken as an error |
| R2-11, C2 | records left without a bound or after their domain |
| 0114 item 3 | use after free in RCU-walk revalidation |
| 0114 item 6, H | a long walk with a lock held and no `cond_resched()` |
| A | `dput()` under the index lock |
| 1-a, M1 | allocation flags and memory-cgroup accounting |
| E | an unchecked `xa_store()` |
| R3 | an error turned into absence |
| R7, R2-2 | the window of a rename between its hook and the VFS's move |
| `a8f44c3e` | an unchecked allocation |
| GHSA-w7w8 | an LSM hook of the lower skipped |
| `3d7f9a32` | a refused build that leaves a record |

## Counts

| | Count |
|---|---|
| Seeds (patterns) | 30 |
| Candidates examined | 23 |
| Dismissed | 19 (one of them a duplicate of an item already in the register) |
| Surviving | 4: 3 public, below; 1 security-relevant, in the private file |

Two entries are in the private file: the security-relevant survivor and the duplicate, which
reaches one more path than its register entry names. Neither is described here.

## Surviving candidates (public)

### V1. copy_file_range and FICLONE after F_SETFL cleared O_APPEND (seed R1, V7)

`moobl_copy_file_range()` and `moobl_remap_file_range()` (`layer/main.c`, about lines 1813 to
1879) call the lower's operation with the backing files but do not call `moobl_sync_flags()`,
which `read_iter`, `write_iter`, `splice_read`, `splice_write` and `mmap` call. The VFS refuses
both calls with `EBADF` when the output file has `O_APPEND` (`generic_file_rw_checks()`): on the
layer's file, which `F_SETFL` changed, the check passes; on the backing file, which still has
`O_APPEND`, `vfs_copy_file_range()` / `vfs_clone_file_range()` refuse. On the lower directly the
same sequence succeeds. Not covered by the R1 fix, which listed the I/O paths only. Not a
security matter: the layer refuses what the lower allows.

Reproducer: `tests/setfl-copy.c` (new; added to `vm/build-tests.sh`). Not yet run. Proposed
use, as root, on each lower of `run_lower` (ext4, btrfs, XFS):

```sh
"$BIN/setfl-copy" "$LOWER/x"   # control: expect exit 0 (FICLONE may fail with EOPNOTSUPP on ext4)
"$BIN/setfl-copy" "$LAYER/x"   # expect exit 1 (EBADF) as the code stands, 0 once fixed
```

### V2. domain_drop() walks the entries of one name with no cond_resched() (seed 0114 item 6)

`domain_drop()` (`layer/index.c`, about lines 1199 to 1231) calls `cond_resched()` once per index
name and then frees every entry of that name in an inner loop that does not give the CPU away,
with the index lock held for writing. The step `walklatency` measured the walk with each name
holding one entry (its comment says so), so the inner loop was never long. One name with many
entries in one domain is the ordinary case of a client that tags every file with the same name.
Entries written through the layer into a built domain are bounded by `index_budget`, not by
`index_build_work`. Not a security matter (the precedent, item 6, was public).

Reproducer: `tests/walklatency.c`, new mode `plantname <dir> <files> <name>` (every file has
`user.moob.<name>`). Not yet run. Proposed suite fragment, after the existing step's mount and
build, on a kernel without forced preemption:

```sh
"$BIN/walklatency" plantname "$LAYER/d" 300000 one || fail wl-plantname   # through the layer
sync
"$BIN/walklatency" probe "$wl_limit" "$wl_min" write /proc/sys/vm/drop_caches 2; wl_rc=$?
# expect rc 1 (wl-drop-latency) as the code stands, 0 once the inner loop yields
```

The scratch disk needs inodes for the extra files (`mke2fs -N`), and the number of files must be
large enough that the walk of one name lasts more than `wl_limit` (50 ms by default); 300,000 is a
guess to be calibrated on the host.

### V3. A name longer than a page: the build records it, a write through the layer drops it (seed R2-6)

The scan of a domain build composes each record's name with `kasprintf()` and no length bound
(`scan_child()`), so it records a name of any length. `record_dentry_path()`, called by every
write through the layer that updates a record, builds the name with `dentry_path_raw()` in one
page; for a longer name it fails and the record's name is dropped (journal 0156's choice, "no name
rather than the old one"). `result_path()` then cannot take the name from the dentry cache either
(the same one-page buffer). The same file is answered with its name after a build and with an
empty name after a write through the layer, until a remount. Under a per-result check a name over
`PATH_MAX` is refused either way, so nothing is exposed; it is an inconsistency of answers, not a
security matter.

Reproducer: `tests/longpath.c` (new; added to `vm/build-tests.sh`). Not yet run. Proposed use:
`longpath "$LOWER/d" 20 250` before the mount, a privileged `query "$LAYER/d" q2 kind eq string v`
(expect the file, with a name cut to 255 bytes), then `longpath "$LAYER/d" 20 250 w` and
`query "$LAYER/d" q2 kind eq string w`: as the code stands the result has an empty name. The
remedy is a decision (bound the build's names to what the write path can record, or give the
write path a larger buffer), not only a fix.

## Dismissed (public reasons)

- Index operations keyed by inode number without generation (removal, `drop_inode`, unlink, the
  fallback marks, rename): they need changes behind the layer (non-promise 2); removal in the
  wrong direction only loses a record, and stale records are dropped when the layer inode is made.
- `fsetxattr()` through a descriptor kept after the file was removed behind the layer:
  non-promise 2.
- `dput()`/`iput()` of held candidates and `ilookup5()` waits under the index lock: only with an
  administrator's freeze of the lower; bounded.
- Unaccounted allocations in `moobl_set_lower_path()`, `moobl_file_init()` (tied to accounted
  dentries and files, as in overlayfs) and `moobl_count_typed()` (transient, 64 KiB).
- An existence oracle in `moobl_typed_check()`: it answers no more than `getxattr` does.
- Removal of `security.capability` with the mounter's credentials: requires `CAP_SETFCAP` or the
  kernel's kill-privilege path.
- `ATTR_OPEN` passed to a FUSE lower: FUSE is not a supported lower.
- `symlink`/`mkdir` failures that leave the lower object: intended (`d_drop()`, the next lookup
  finds it; R2-4).
- The window between a directory `chmod` and its fallback mark: known (journal 0271).
- Stale data in the QUERY3 buffer: every field is written.
- Unchecked allocations, `set_nlink()` races, lock order of the rename hook, the lifetime of the
  credentials of asynchronous writes, `mnt_want_write()` coverage, depth limits, cursor decode:
  each checked and found consistent.

## Tests

None run. The three programs were compiled, not run, with the suite's flags
(`gcc -static -O2 -Wall -Wextra -Werror`, Debian gcc 12.2.0 in a local container, amd64), with
no warning. `make checkpatch` and the suite were not run; no VM was used.

## Cost

About 40 minutes of calendar time and, as an estimate from the session's size, 300,000 to
400,000 tokens of context read (about 7,500 lines of `layer/`, the register, ADR-0011 and the
kernel sources), with one context compaction. The cost of reproduction on the host is not
included.

## Limitations

- A survivor is a candidate, not a finding: none has run, and the counts above are the
  assistant's judgment, not a reproduced result.
- `layer/index.c` was read almost in full, not in full; `layer/` files other than `main.c` and
  `index.c` were read only where a seed pointed.
- Only Linux 6.12.112 sources were read, and not ext4, btrfs or XFS.
- The calibration of V2 (number of files) is a guess.

## Next step

The coordinator runs the three public reproducers and the private one on the dedicated host,
under KASAN, with a negative round where a fix follows; each that fails becomes a finding in
`docs/review-findings.md` (or, for the private one, follows `SECURITY.md`). The E5 cost and hit
rate are then recorded against this journal.
