# MoobFS review notes (read before review.md and verify.md)

The project's own notes for an AI reviewer, in the role Sashiko's per-tree notes and the
subsystem guides of review-prompts play (docs/references.md §76). They state what the code
already relies on, with the place to check it. They are a map, not proof: a finding still cites
the code, and where a note and the code disagree, the code wins and the disagreement is itself
worth reporting.

## What the module is

`moobfs_layer` (`layer/`) is an out-of-tree stacked Linux filesystem: it passes files through to
a lower filesystem (ext4, XFS, btrfs) and keeps an in-memory index of the typed attributes
`user.moob.*` per permission domain, answered by ioctls (`include/uapi/`, `docs/spec-query-v2.md`,
`docs/spec-m3.md`). `kernel/` is the earlier native prototype. Tools in `tools/` are user space.
The kernel used by the build is the one in `scripts/supported-kernels`; check a kernel API
against that version's sources, not against memory.

## Bug classes this project has had or guards against

1. **Credentials and permission on query results.** A query must return only what the caller
   could find by walking the tree as itself. Results are filtered per caller: domains it may
   read, `caller_may_list_above()` for search-only directories (ADR-0025, journal 0215), the
   per-result checks run without `query_sem` (`layer/index.c`, comments near
   `query_run()`). Ask of every new result path: which credentials does the check use (the
   caller's `current_cred()` or the mounter's `MOOBL_SB(sb)->creds`)? Can a result reach user
   space before its check, or after a rename moved it out from under the queried directory?
   Does a count, a cursor, an error code or a timing tell the caller about an entry it may
   not see?
2. **Writes to the lower on behalf of a user.** The layer acts on the lower either as the
   caller or, under `override_creds()`, as the mounter. The mounter's credentials are only
   safe where the kernel has already authorized the caller on the layer inode (example:
   the `security.capability` removal in `moobl_xattr_set()`, `layer/main.c`). Writes of
   file data use `moobl_wcred_get()`, the caller's fsuid, fsgid and groups with the mounter's
   other credentials, and drop `CAP_FSETID` unless the caller has it. A new
   `override_creds(...->creds)` around `vfs_setxattr()`, `vfs_removexattr()`, a create, a
   rename or an open for write is a finding until the code shows the authorization that
   precedes it. Typed attributes are validated (`moobl_typed_check()`) before the lower
   write and indexed after it; the index must not record a value the lower refused.
3. **Lock order and the index lock.** As the code comments state them:
   - `dom->build` (per-domain mutex) serializes builders and is taken before any lock of the
     lower filesystem (`layer/moobl.h`, `struct moobl_domain`).
   - `ix->lock` (`rw_semaphore`) guards the index trees; it is not held across a sleeping
     lower operation (`docs/research-stacked-fs-kernel-rules.md`, R-LOCK-3). Partition
     placement, which reads ACLs, runs before `down_write(&ix->lock)`.
   - `ix->query_sem` is released while a chunk's per-result checks run and while results are
     copied to user space (`layer/index.c`, comments above the copy-out and `query_run()`).
   - The shrinker runs in reclaim and only tries locks (ADR-0012, "Lock order";
     `down_write_trylock(&ix->query_sem)`).
   - ADR-0048: a query's walk checks every `MOOBL_QUERY_YIELD_EVERY` (64) entries whether
     `need_resched() || rwsem_is_contended(&ix->lock)`, and ends the chunk early. It yields
     only after visiting at least one entry, so the resume key always moves forward. A change
     to the walk, the resume key (`struct moobl_resume`) or `leap_collect()` must keep both
     properties, and must not drop or repeat a result except as keyset paging already allows
     (`docs/spec-query-v2.md` §4.1).
   - Lower name operations take the lower parent with `inode_lock_nested(I_MUTEX_PARENT)` and
     look the child up again under it; renames use `lock_rename()` and handle `-EXDEV` and the
     trap (R-LOCK-1, R-LOCK-2).
4. **Object lifetime.** `struct moobl_domain` is reference counted and freed with RCU; a holder
   that uses it without the index lock or `query_sem` holds a reference (`layer/moobl.h`). Check
   every new `dget`/`dput`, `get_cred`/`put_cred`, `refcount_inc`/`dec`, `kfree` versus
   `kfree_rcu`, and every pointer read after the lock that protected it was dropped (the
   ADR-0048 yield and the `query_sem` release are such points). Past findings of this class:
   `docs/review-findings.md`.
5. **Error paths.** Every early return after a lock, a reference, `moobl_want_write()`,
   `override_creds()` or an allocation must undo it. `-ENOMEM` from a permission check is an
   error, not a denial (see `caller_may_list_above()`). A partial index update that fails marks
   the domain `lost` (F2) rather than leaving it silently wrong.

## Outside the kernel

- `vm/`, `scripts/`, `tests/`: POSIX `sh` (`make lint` runs shellcheck with `--shell=sh`). The
  question for a test is whether it can pass while the behavior it names is broken: a check
  that cannot fail, a marker printed whatever happened, a summary line that claims more than
  the run checked.
- `tools/`: user-space C built with ASan and clang in the preflight; parsing of on-disk and
  ioctl data is a trust boundary.
- Documents: a state change must agree on every public surface (`docs/public-surfaces.md`); a
  wording that stopped being true belongs in `docs/retired-claims.txt`.

## Not findings here

- Style that `make checkpatch` or shellcheck already reports.
- Requests for defensive checks of conditions the code shows cannot happen.
- Behavior the specification or an accepted ADR states on purpose (for example, a query that
  spans chunks is not a snapshot).
