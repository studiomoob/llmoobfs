# 0349 — Hypothesis H5 pinned on the kernel interface: step `pathlsm`

Started: 2026-12-15, 13:58 Brasília time. Ended: 2026-12-15, 14:28 Brasília time. Status:
**completed** (test only; no change to `layer/`, `include/` or the UAPI). Written by Claude Code
(an AI assistant, a subagent of the session) for the maintainer. Effort recorded: calendar time,
about 30 minutes. Estimated effort: S.

## Goal

Roadmap E12, next test: pin hypothesis H5 of the security property ("path-based LSMs are not
consulted": what a query names is decided by mode bits, ACLs, capabilities and labelling LSMs;
AppArmor, Landlock and other path-based policies do not filter answers, so a confined process may
be named a file it could not open). Close what the existing evidence does not pin.

## What was already pinned

- `LANDLOCK_PASS` (journal 0230): the CLI's answer under Landlock equals the unconfined one. It
  is about the CLI not needing `/proc/self/mountinfo`; its sandbox allows reads beneath a
  subdirectory, but the step does not assert that a refused file is named.
- `SANDBOXQUERY_PASS` (journal 0346): on ext4, under `tests/landlock_run.c` (listing beneath the
  domain, reads beneath `pub/`), `open()` of `sec/s0` is refused and `moobfs query --values`
  names `sec/s0` and `sec/s1` with their values. Through the CLI only, ext4 only, homogeneous
  domain only, and `sec/` stays listable.
- The AppArmor harness (journal 0290) prints `APPARMOR_QUERY_NOTE` when `QUERY2` names a file
  the profile does not grant; it is a note, not a pass/fail check, and the harness is manual.

## What the new step pins

Step `pathlsm` of `vm/suite.sh` (in every run, after `sandboxquery`, selectable with
`MOOB_ONLY`), with a new mode of the existing helper, `tests/sandbox_run.c landlock-query`:

- on ext4, btrfs and XFS lowers;
- the helper opens the domain directory, then confines itself with Landlock (`READ_FILE` and
  `READ_DIR` handled, both allowed beneath `pub/` only), so `sec/`, `sec/deep` and the domain
  directory itself can neither be opened nor listed and their files cannot be read (`EACCES`,
  asserted for each);
- on the descriptor opened before, `QUERY2`, `QUERY2_BATCH` (that request and `codename exists`)
  and `QUERY3` (projecting `codename`) are issued directly, not through the CLI, and must name
  `sec/s0`, `sec/s1` and `sec/deep/s2` with their values; the confined output must equal the
  unconfined one byte for byte;
- in a homogeneous domain and, after a `chmod` of `pub/`, in fallback: the per-result checks do
  not consult Landlock either;
- the contrast: mode `000` on `sec/deep` removes `s2` from the fallback answer, confined and
  unconfined, so the per-result check does decide by mode bits.

The step keeps its own fixtures (`$LOWER/pl`) and helper copy (`/tmp/pl-bin`) and removes them.
Without Landlock in the kernel it prints `PATHLSM_SKIPPED`.

## Alternatives

- Extend `sandboxquery` instead of a new step: rejected to keep that step the documented-behavior
  test of ADR-0053 and this one the H5 pin, with its own marker for the evidence table.
- Run the queries after `landlock_restrict_self()` through `tests/landlock_run.c`: the domain
  directory must then be granted `READ_DIR`, which also grants listing `sec/`. Opening the domain
  first (Landlock checks at `open()`, `docs/references.md` §93) lets the step deny the
  subdirectory completely, the case where a query names more than `readdir` would.
- AppArmor with a denied subtree: not run. The KASAN guest kernel of the test host
  (`vm/kasan.config`, Linux 7.3.4) has `# CONFIG_SECURITY_APPARMOR is not set` and
  `CONFIG_LSM="landlock"`; the Debian host where journal 0290 ran is not used for this task.

## Evidence

Test host: IBM LinuxONE s390x VM, the cached Linux 7.3.4 KASAN build, guest under
`vm/kasan-local.sh` (KASAN, UBSAN, lockdep), the tree of commit `4deff4b8` (`vm/suite.sh` and
`tests/sandbox_run.c` checked equal by sha256 to the shipped tree). Command, per round:
`MOOB_KASAN_KERNEL=7.3.4 KCACHE=<cache> MOOB_ONLY=pathlsm sh vm/kasan-local.sh`.

- Positive round, 14:03:27–14:07:22, rc=0: `PATHLSM_PASS: on ext4, btrfs and XFS, a process
  Landlock confines to dom/pub could neither list nor read sec/ nor open dom (EACCES), yet
  QUERY2, QUERY2_BATCH and QUERY3 on its descriptor of dom named sec/s0, sec/s1 and sec/deep/s2
  with their values, as unconfined, in a homogeneous domain and in fallback; mode 000 on
  sec/deep removed s2 from both answers (H5)`, then `MOOBFS_KASAN_ONLY_PASS: steps pathlsm under
  KASAN, UBSAN and lockdep with no kernel diagnostics (not a complete run)`.
- Negative rounds, each a throwaway patch of `layer/index.c` in the run tree only:
  - `neg-sandbox` (results under `sec/` dropped when the caller has `no_new_privs`, which the
    Landlock helper sets and the unconfined run does not: a stand-in for a filter that consults
    the sandbox), 14:13:26–14:15:49, rc=1: `MOOBFS_VM_FAIL: pl-ext4-homogeneous-q2 (answer
    changed: pub/p0 pub/p1 )`; the unconfined checks passed first.
  - `neg-filter` (results under `sec/` dropped for every caller), 14:07:41–14:10:13, rc=1:
    `MOOBFS_VM_FAIL: pl-ext4-free-q2 (answer changed: pub/p0 pub/p1 )`.
  - `neg-check` (the fallback per-result check ignored, every candidate a result),
    14:10:13–14:13:07, rc=1: `MOOBFS_VM_FAIL: pl-ext4-modebits-free-q2 (answer changed: pub/p0
    pub/p1 sec/deep/s2 sec/s0 sec/s1 )`: the mode-bit contrast is live.
- `make lint` (shellcheck, SPDX, steps filter) passed on the Mac. `make checkpatch` passed (it
  covers `layer/` only); `checkpatch.pl --no-tree -f` on `tests/sandbox_run.c` reports only the
  warnings the file had before (SPDX comment style, `ARRAY_SIZE`) and `strcpy` of user space.
  The helper compiles with `-Wall -Wextra -Werror` on s390x.

## Limitations

- One kernel (7.3.4), one architecture (s390x), one run per round, under KASAN only; not in a
  full `make vm-test` nor on x86-64 yet. The batch's full runs include the step.
- Landlock only. AppArmor with a denied subtree inside a domain, TOMOYO and other path-based
  modules not run (no AppArmor in the guest kernel).
- The negative patches stand in for a filter; no real path-based check was added to the layer.
- Uid 1001 owns every file; ACLs, capabilities and labelling LSMs are pinned by other steps
  (`minacl`, `permmatrix`, the SELinux harness), not here.

## Next steps

- The evidence table row for H5 in the security property can name `PATHLSM_PASS` (text given to
  the maintainer; that document is not on this branch).
- Run the step in the batch's full `make vm-test` and full KASAN run; an AppArmor subtree check
  where AppArmor is in the guest kernel (journal 0290's host) if the maintainer wants it.

## Addendum, 2026-12-15: integration

On the integration branch the step is linked where H5 is stated: `docs/security-property.md`
(H5's journals and its evidence row: `SANDBOXQUERY_PASS` and `PATHLSM_PASS` added) and ROADMAP E12
(H5 done, H4 next). The CHANGELOG entry first said two negative rounds; there are three.
