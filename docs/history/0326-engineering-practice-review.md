# 0326 — Engineering practice of kernel modules: research, and the first gaps closed

Started: 2026-12-12, about 08:40 Brasília time. Status: **in progress** on branch
`claudiofp/b55-engineering`. Written by Claude Code (an AI assistant) for the maintainer. Effort
recorded: calendar time.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status, which read "in progress": **done**. The changes and tests of this journal are on `main`; the
second research round it names as next led to ADR-0050 and to the roadmap's items E1 to E8
(`ROADMAP.md`, "Engineering practice"), each tracked there.

## Goal

The maintainer asked for a broad survey of how robust kernel modules are engineered (testing,
detectors, fuzzing, static analysis, formal methods, Rust, continuous integration, review and
stable process), what is new in 2024–2026, and how AI is used on kernel code, compared with what
MoobFS does; then to implement what is missing, and to research further the engineering process
itself (requirements, use cases, specifications) and what MoobFS can borrow from modules like
it. Nothing in this batch touches `layer/` or the UAPI, so the syzkaller count of ADR-0049 item 1
is not restarted.

## Research, first round

Four research passes by AI subagents (Claude Code), one per area, then one report, written
outside the repository with the session's notes. Its conclusions that bear on the project:

- The robust subsystems share a set of cheap practices that all end in execution: fstests with
  a baseline and per-kernel known failures, a debug kernel (KASAN, lockdep, UBSAN, KFENCE,
  kmemleak) in every test VM, fault injection, crash-consistency replay, syzkaller, layered
  static analysis.
- Formal verification upstream stays in three places: the memory model (LKMM, herd7), runtime
  verification monitors and the eBPF verifier. Rust is no longer experimental (Maintainers Summit
  2025), but no VFS abstractions are in mainline.
- AI made finding bugs cheap and moved the cost to triage and review: syzbot runs an agent
  framework (`pkg/aflow`) whose patches reach the lists only through a human; vendor campaigns
  report dozens of CVEs and hundreds of exploits; an AI reviewer (Sashiko) posts on more than 47
  lists. On the Live-kBench benchmark about 74% of AI fixes stop the reproducer but about 20%
  resemble the developer's fix, which is why a negative round matters.

Checked against the repository, several "gaps" the report assumed were already closed:
systematic allocation-failure injection (`tests/failnth.c`, failslab, journal 0096),
dm-log-writes replay and dm-flakey in the acceptance, `coccicheck` in the static workflow,
KFENCE in `vm/kasan.config`, and an AI section in `CONTRIBUTING.md`. Not present: kmemleak,
KUnit, LKMM litmus tests, a known-failures list for fstests, an AI review pass per pull request.

## Changes

- **kmemleak in the KASAN kernel** (`vm/kasan.config`, `vm/kasan-guest.sh`). The guest clears
  what boot left, and after the suite scans twice and fails on any unreferenced object whose
  backtrace names the module or holds an unresolved address in module space; other reports are
  counted and kept in `build/vng/kmemleak.txt`. The automatic scan thread is off. Marker
  `KMEMLEAK_PASS`. The filter was checked on a sample report (three objects: one from a process
  named `moobfs-index` with a kernel-only backtrace, not counted; one with a bare module address
  and one naming `moobfs_layer`, counted).
- **AI rules in `CONTRIBUTING.md`**, aligned with the kernel's `coding-assistants.rst` and
  `generated-content.rst` as read on 2026-12-12 (7.4-rc6): only a person signs, an agent never
  submits, disclosure in the pull request description, credit for tools that find bugs, a
  reproducer for bug reports, short commit messages. No `Assisted-by:` trailer: the kernel's
  documentation no longer has it.
- **A mainline build canary** (`.github/workflows/mainline-canary.yml`, `vm/mainline-canary.sh`):
  weekly, the layer is built against the newest mainline tag (release or -rc) of torvalds/linux,
  from a shallow clone with `x86_64_defconfig` and `modules_prepare`. `layer/moobl_compat.h`
  takes any release from 7.3 on through its 7.3 branch, so 7.4 (rc6 at the time) builds or
  fails there; a failure is a warning that the next release needs a port, not a statement of
  support. Prior art: bcachefs, removed from the tree in 6.18 and shipped through DKMS, broke
  for users when distribution kernels moved ahead of it (research notes of this journal).
  `docs/compatibility.md` and `docs/testing.md` say so.
- `docs/references.md` §73.

- **Requirements and contracts** (ADR-0050, proposed and then accepted by the maintainer the
  same day). Drafted by an AI subagent (Claude Code) and checked here:
  - `docs/requirements/requirements.yaml`: 15 requirements (REQ-ATTR, REQ-LOWER, REQ-QUERY,
    REQ-DOMAIN, REQ-PERM, REQ-ISO, REQ-BATCH, REQ-PROJ, REQ-DUR), each from a statement the client
    contract, a spec or an ADR already makes, with the suite markers that verify it and what they
    do not cover. All are `testing`, since every interface is experimental until the first
    release not marked experimental (`docs/compatibility.md` §3).
  - `scripts/check-requirements.sh`: fails if a requirement names a marker no test prints, an
    unknown stability, a duplicate ID or a missing source file; warns about markers no requirement
    claims (142 of 156 today). It proves a marker exists, not that it passed.
  - `docs/abi/`: entries in the form of the kernel's `Documentation/ABI` (What, Date,
    KernelVersion, Contact, Description, Users) for QUERY, GET_INFO, QUERY2, QUERY2_BATCH, QUERY3
    and `user.moob.*`, under `testing/`.
  - `docs/proposals/TEMPLATE.md`, derived from the Kubernetes KEP template, for any new kernel
    feature; graduation alpha/beta/GA maps to stages 1/2/3.
  - `docs/adding-new-filesystems-checklist.md`: each expectation of the kernel's
    `Documentation/filesystems/adding-new-filesystems.rst` (read on 2026-12-12, 7.4-rc6) with
    MoobFS's evidence or the gap: one maintainer where two are preferred, no mailing list, no
    measured case against FUSE, fstests results not rerun per kernel.
  - `docs/references.md` §74.

- **ADR-0050 accepted (2026-12-12).** The maintainer accepted the decision and the three open
  points as proposed: the check joins `make lint` (and so CI's lint job) now, with unclaimed
  markers a warning; entries become `stable` with the first release not marked experimental
  (`docs/compatibility.md` §3); the registry grows, in later batches, to the LSM and permission
  behavior, the packages and the stated limits. An automatic check against agent sign-offs is a
  roadmap item to study, not a rule: nothing in a commit reliably tells an agent session apart.

## Tests

- `shellcheck` on `vm/*.sh` and `scripts/check-requirements.sh`: clean.
- `sh scripts/check-requirements.sh`: `15 requirements, 15 distinct markers claimed, all printed
  under vm/ or tests/`, exit 0. Negative round on a scratch copy of the registry (a marker no test
  prints, a bad stability, a duplicate ID, a missing source file): each reported, exit 1.
- To run on the dedicated host after batch b54's validation: the full KASAN suite with the new
  config, and a negative round (a deliberate leak in a clone of `layer/`, never committed) that
  must fail with the kmemleak message.

*Results on the dedicated host, 2026-12-12, at `7061849ef`, CPUs 0-3 (4-7 held by the syzkaller
campaign of journal 0327):*

- Full KASAN suite with kmemleak, 10:22-12:29: stopped at `MOOBFS_VM_FAIL: overbudget-race-ext4`
  after every step before it had passed. The step did not fail on what it checks:
  `24 queries of x and y, 0 EAGAIN, 0 ENOMEM, 0 other`, then
  `OVERBUDGET_RACE_FAIL: only 24 queries before the time cap`; releases of x and y by the budget
  came about 2.5 s apart. This is journal 0304's KMSAN case again: kmemleak tracks every
  allocation, and a build of x or y slows to KMSAN's pace, so 24 queries fit the 60-second cap.
  Fix (`vm/suite.sh`): the step gives 30 seconds (a 180-second cap) when the guest has
  `/sys/kernel/debug/kmemleak`, as it does under KMSAN; the pass condition is unchanged. No kernel
  diagnostic was printed. The steps after it did not run; the full suite is to be rerun.
- Negative round (a 64-byte `kmalloc` in `moobl_init` that nothing keeps, in a clone, never
  committed), `MOOB_ONLY=memcg`, 12:29-12:37: failed as required with
  `MOOBFS_VM_FAIL: kmemleak: 1 unreferenced objects allocated by the layer`.
- Mainline canary, in a Debian 13 container, 12:37-12:42: `newest mainline tag: v7.4-rc6`, and
  the layer does not build against it. 7.4 makes the `struct mnt_idmap *` argument of the inode
  operations and of the xattr handler's `set` `const` (`-Wincompatible-pointer-types` errors for
  `.mknod`, `.mkdir`, `.rename`, `.symlink` and the xattr `set` in `layer/main.c`), and the two
  version checks of `layer/moobl_compat.h` that route any release from 7.3 on through the 7.3
  branch fail their static assertions (`.create` without `excl`, journal 0281; the 7.0/7.3
  `vfs_mkdir()`, journal 0275). This is the warning the canary exists for: 7.4 needs a port
  before a distribution ships it. It is not done in this batch, since a change to `layer/`
  restarts the campaign of ADR-0051; it is a roadmap item.
  (Note, 2026-12-12, 17:10: `layer/main.c` defines no `.mknod`; the list above was written from
  a canary log that was not kept, so it is not exact. Read from the v7.4-rc6 headers, the
  `const` reaches every inode operation that takes the idmap: `.create`, `.mkdir`, `.rename`,
  `.symlink`, `.getattr`, `.setattr`, `.permission`, `.get_acl`, `.set_acl`, `.fileattr_set`
  and the xattr `set`, 13 prototypes in `main.c` and three assertions in `moobl_compat.h`.
  `vfs_create()` and `vfs_mkdir()` keep their 7.3 arguments; the assertions fail only on the
  missing `const`. The port is roadmap item E9.)

- rootpath under kmemleak (2026-12-12, 17:40 Brasília time): a later full KASAN run failed at
  `rootpath-race-btrfs` with no kernel report: B's mount-wide QUERY exited with ETIMEDOUT (status
  5120, `10 + errno % 100`), the layer's 10 s CPU budget for one build (`MOOBL_BUILD_CPU_NS`,
  `scan_check()` in `layer/index.c`) used up by a build of 10 000 btrfs files with every allocation
  tracked. The step alone under the same kernel passed twice (17:18-17:28: B took 7.6, 19.1 and
  9.4 s on ext4, btrfs and XFS). Same remedy as `overbudget-race`: under kmemleak the step starts
  from 5 000 files (`vm/suite.sh`). Not a layer change: the budget is what the step meets.

## Next

- The second research round (requirements and specification practice, peer modules, AI
  workflows) and the items it leads to.

## Documentation fixes (2026-12-12, 16:28-16:31 Brasília time, calendar time)

Two statements found stale during this review, corrected by Claude Code (an AI assistant):

- `docs/architecture-overview.md` §4 said the index's per-inode record holds "a pointer to the
  cached layer inode when one exists". Since ADR-0038 (2026-11-14) a record holds the inode's
  number and generation and no pointer; a result's name comes from `moobl_find_cached_inode()`
  (`ilookup5()` by number and generation). Checked against `struct moobl_ix_inode` in
  `layer/index.c` and `moobl_evict_inode()` in `layer/main.c`. The section now says so and
  links ADR-0038.
- `vm/fstests/README.md` said `exclude-quick.txt` lists 16 tests; it lists 17 since `generic/798`
  was added on 2026-11-11 (journal 0281). The count is corrected; the `auto` run of 2026-10-29/30
  is reworded to say its 16 were the tests then in the list. The per-test files of that run
  (`results-*-auto-6.12.113.txt`) are records of that run and are left as they are.
- Both old wordings are in `docs/retired-claims.txt`. `docs/architecture-overview.md` has no
  pt-BR twin, and no README or site page states the count.
