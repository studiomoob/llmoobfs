# 0350 — Hypothesis H4 pinned: step `hidingmount`

Started: 2026-12-15, 16:01 Brasília time. Ended: 2026-12-15, 16:20 Brasília time. Status:
**completed** (test only; no change to `layer/`, `include/` or the UAPI). Written by Claude Code
(an AI assistant, a subagent of the session) for the maintainer. Effort recorded: calendar time,
about 20 minutes. Estimated effort: S.

## Goal

Roadmap E12, third and last test: pin hypothesis H4 of the security property ("no hiding mount
inside D": a homogeneous answer is judged on the layer's tree, not on what C's mount namespace
shows; under a tmpfs over a subdirectory, or systemd's `InaccessiblePaths=`, it names the files
below; per-result checks, which do not cross a mount, leave them out; to hide part of a tree,
make it a domain of its own and hide the domain directory).

## What was already pinned

- The opt-in step `mounthide` (journal 0312) asserts that a file under a hiding mount is *not*
  answered, so it fails on the current code by design
  (`mh-answer-named-a-file-under-a-hiding-mount-ext4`). It shows recorded exception R1; it does
  not pin today's behavior as a passing step, and it is not in full runs.
- The step `sandboxquery` (journal 0346) asserts, on ext4 only, through the `query` tool
  (`QUERY2` only) and in the guest's own namespace: a tmpfs over `sec/` and `/dev/null` bound
  over a file leave a homogeneous answer whole and are left out of a fallback one; a tmpfs over
  the domain directory gives `ENOTTY`.
- ADR-0053's note of 2026-12-15: only a mount over the domain directory or above it hides a
  homogeneous domain; a fallback domain hides through its per-result checks.

## What the new step pins

Step `hidingmount` of `vm/suite.sh` (in every run, after `pathlsm`, selectable with
`MOOB_ONLY`), reusing `tests/sandbox_run.c landlock-query` unconfined (`-`); no new C:

- on ext4, btrfs and XFS lowers;
- two domains of uid 1001 made on the lower before the mount (a `chmod` through the layer would
  put them in fallback, spec-query-v2 §3, the likely cause of journal 0344's result noted in
  ADR-0053): `dom` with `pub/`, `sec/` and `sec/deep/`, and `own`;
- every query runs in a private mount namespace (`unshare -m --propagation private`) where root
  mounts the hiding mount, then the helper, as uid 1001, opens the domain, tries three files and
  issues `QUERY2`, `QUERY2_BATCH` (two requests) and `QUERY3` (projecting `codename`); after
  each run the guest's namespace is checked to keep no mount below the layer;
- (1) homogeneous: a tmpfs over `dom/sec`, as the mount's first query so that the domain is
  built under it, and an empty root-owned mode-000 directory bound over `dom/sec` and made
  read-only (a stand-in for `InaccessiblePaths=`): the files of `sec/` cannot be opened
  (`ENOENT`, `EACCES`), yet all three ioctls name `sec/s0`, `sec/s1` and `sec/deep/s2` with
  their values, as without a mount;
- (2) fallback (after a `chmod` of `pub/`): both mounts leave the three files out of every ioctl;
- (3) a tmpfs over `dom` gives `ENOTTY` to the three ioctls, homogeneous and in fallback; a
  tmpfs over the layer root (above the domain) leaves no domain to open (`ENOENT`); a tmpfs over
  `own` hides `own` (`ENOTTY`) while `dom` answers whole: the documented workaround.

## Alternatives

- Change `mounthide` so that it passes: rejected; its meaning (the exception as a failure, and
  the test of a later fix) stays, as the maintainer recorded in journal 0312.
- Extend `sandboxquery`: rejected for the same reason as in journal 0349; that step is the
  documented-behavior test of ADR-0053, and this one the H4 pin with its own marker.
- A real systemd unit with `InaccessiblePaths=`: not used; the KASAN guest boots the host's root
  under virtme-ng without systemd as its init. The stand-in follows `MOUNT_INACCESSIBLE` in
  systemd's `src/core/namespace.c` (references §94).
- A negative round for part (3): the `ENOTTY` comes from the VFS (`vfs_ioctl()` on a tmpfs file,
  references §94), not from the layer, so no throwaway layer patch can make it fail.

## Evidence

Test host: IBM LinuxONE s390x VM, the cached Linux 7.3.4 KASAN build, guest under
`vm/kasan-local.sh` (KASAN, UBSAN, lockdep), the tree of commit `f88dd3dc` (`vm/suite.sh`
checked equal by sha256 to the shipped tree). Command, per round:
`MOOB_KASAN_KERNEL=7.3.4 KCACHE=<cache> MOOB_ONLY=hidingmount sh vm/kasan-local.sh`.

- Positive round, 16:06:11–16:10:52, rc=0: `HIDINGMOUNT_PASS: on ext4, btrfs and XFS, in a
  private mount namespace, a tmpfs and a read-only mode-000 bind (InaccessiblePaths=) over
  dom/sec made its files unopenable, yet QUERY2, QUERY2_BATCH and QUERY3 of the homogeneous
  domain named sec/s0, sec/s1 and sec/deep/s2 with their values (R1); in fallback both mounts
  left them out; a tmpfs over dom (homogeneous and fallback) gave ENOTTY, one over the layer
  root left no domain to open, one over the domain own hid own while dom answered whole (H4)`,
  then `MOOBFS_KASAN_ONLY_PASS: steps hidingmount under KASAN, UBSAN and lockdep with no kernel
  diagnostics (not a complete run)`.
- Negative rounds, each a throwaway patch of `layer/index.c` in the run tree only:
  - `neg-homog` (`sc.check` forced on: every domain answered with per-result checks, as a fix
    of R1 would make a domain under a hiding mount), 16:10:53–16:13:44, rc=1:
    `MOOBFS_VM_FAIL: hm-ext4-homogeneous-tmpfs-q2 (answer: pub/p0 pub/p1 )`.
  - `neg-check` (the fallback per-result check ignored, every candidate a result),
    16:13:44–16:16:38, rc=1: `MOOBFS_VM_FAIL: hm-ext4-fallback-tmpfs-q2 (answer: pub/p0 pub/p1
    sec/deep/s2 sec/s0 sec/s1 )`.
- The console's first line also holds a `mount: /tmp/moob-layer: wrong fs type` message from
  the harness before the step; journal 0349's positive round has the same line.
- `make lint` (shellcheck, SPDX, steps filter) passed on the Mac. No C was added or changed, so
  no checkpatch run applies.

## Limitations

- One kernel (7.3.4), one architecture (s390x), one run per round, under KASAN only; not in a
  full `make vm-test` nor on x86-64 yet. In the `vm-test` initramfs, `unshare` and `mount` are
  busybox's; the step uses only `-m`, `--propagation private` and `-o bind`/`remount` for that
  reason, but it has not run there.
- `InaccessiblePaths=` is emulated, not run through systemd; `/dev/null` bound over a file is
  covered by `sandboxquery`, not here.
- One user (uid 1001) owns every file; a process that opened the domain directory before the
  hiding mount is not tested here (the inherited-descriptor case of ADR-0053 is Landlock's).

## Recommendation on `mounthide`

Keep it opt-in and unchanged. It asserts the opposite of what `hidingmount` pins, so in a full
run one of the two would always fail. Its stated role is to show the limit and to test a later
fix of R1: when such a fix lands, `mounthide` should join full runs and part (1) of
`hidingmount` must change in the same commit (the `neg-homog` round shows that it fails then).

## Next steps

- The evidence table row for H4 and roadmap E12 in documents not on this branch (text given to
  the maintainer).
- Run the step in the batch's full `make vm-test` and full KASAN run.

## Addendum, 2026-12-15: integration

On the integration branch the step is linked where H4 is stated: `docs/security-property.md`
(H4's journals and its evidence row) and ROADMAP E12 (H4 done; the item's three tests are done).
The step has not yet run in the initramfs of the full `make vm-test`, whose `unshare` and `mount`
are busybox's; that run is part of the batch's validation.

## Addendum, 2026-12-16: the initramfs harness

The steps `behindchange`, `pathlsm`, `hidingmount` and `sandboxquery` were run once under
`make vm-test`'s initramfs harness, whose `unshare`, `mount` and `chmod` are busybox's, on the
LinuxONE VM: `MOOB_ARCH=s390x MOOB_VM_KVM=1 MOOB_ONLY="behindchange pathlsm hidingmount
sandboxquery pylib" make vm-test`, guest kernel Debian 6.12.111+deb13-s390x, QEMU 10.0.13, KVM,
13:05:52–13:06:23 Brasília time. The tree was a scratch merge of `main` with the public branches
of this batch only (E9, `PT_FADVISE`, E11, E13, ADR-0053, E12), not this integration branch.
Result: exit 0, `BEHINDCHANGE_PASS`, `SANDBOXQUERY_PASS` (Landlock and seccomp both active),
`PATHLSM_PASS`, `HIDINGMOUNT_PASS`, `PYLIB_SKIPPED: no python3 in this guest`,
`MOOBFS_ONLY_PASS`; no BUG, Oops, WARNING or KASAN line in the end-of-run dmesg check. No change
to any test was needed. The full `make vm-test` on the integrated tree remains part of the
batch's validation.

Later the same day, the full `make vm-test` (every default step) ran on the same kind of public
scratch tree on the LinuxONE VM: `MOOB_ARCH=s390x MOOB_VM_KVM=1 make vm-test`, Debian 6.12.111
guest, KVM, 13:33:28–13:49:56 Brasília time (988 s). Exit 0; 338 `_PASS` markers, four more than
the 334 of journal 0325's full x86 run, one for each new default step (`BEHINDCHANGE_PASS`,
`SANDBOXQUERY_PASS`, `PATHLSM_PASS`, `HIDINGMOUNT_PASS`); `MOOBFS_LAYER_PASS` and
`MOOBFS_ACCEPTANCE_PASS`; one skip, `PYLIB_SKIPPED` (no python3 in that guest, by design); no
`MOOBFS_VM_FAIL` line; the end-of-run dmesg check passed. This is evidence on s390x for the public
part of the batch, not the batch's validation on the integrated tree.

## Addendum, 2026-12-16: the full KASAN suite on s390x does not complete

The full local KASAN/lockdep suite ran once on the same kind of public scratch tree (identical to
the tree of the full run above) on the LinuxONE VM: `MOOB_KASAN_KERNEL=7.3.4 sh
vm/kasan-local.sh`, the cached 7.3.4 KASAN kernel of journal 0338 (config unchanged), 2 vCPUs,
13:58–15:32 Brasília time. Exit 1: 105 `_PASS` markers, then `MOOBFS_VM_FAIL: iy-query-v1-1` in
the `ixyield` step; the suite stops at its first failure, so the steps after `ixyield`, among them
`behindchange`, `sandboxquery`, `pathlsm`, `hidingmount` and `pylib`, did not run under KASAN in
this run. `MOOB_ONLY=ixyield` alone, 15:38–16:00, failed the same way; its dmesg has `moobfs_layer:
building the index of a domain failed (-110)`, the `-ETIMEDOUT` of ADR-0031's build limits in
`scan_check()`: the 4000-note build exceeded them under KASAN and lockdep on this 2-vCPU guest. The
same step passed under KASAN on x86-64 (journal 0323) and without KASAN on this VM. Earlier in the
run, at guest time 1756 s, lockdep printed the btrfs `PT_SWAPFLAG` cycle of journal 0339
(`btrfs_swap_activate`, `kernfs_rwsem`, `btrfs_page_mkwrite`; no `moobfs_layer` frame), the known
upstream report, which turns lockdep off for the rest of the run. No KASAN, UBSAN or kmemleak
report, BUG or Oops. Neither the test nor the limit was changed. The full KASAN suite for the batch
remains to run on the x86-64 host; this s390x run is not counted as a pass.

Decision (maintainer, 2026-12-16): the `ixyield` failure on s390x under KASAN is recorded as a
limit of this host's size (2 vCPUs), not as a layer defect: the build limits of ADR-0031 are
deliberate and stay unchanged, and `ixyield` under KASAN is judged on the x86-64 host. The full
KASAN suite is not run again on this VM; single steps under KASAN may still run here.
