# 0346 — Proposed ADR-0053: queries under path-based security modules

Started: 2026-12-15, 08:02 Brasília time. Ended: 2026-12-15, 08:09 Brasília time. Status:
**completed** (documentation only). Written by Claude Code (an AI assistant, a subagent of the
session) for the maintainer. Effort recorded: calendar time. Estimated effort: S.

## Goal

Draft a proposed ADR on whether `QUERY2`, `QUERY2_BATCH` and `QUERY3` should respect path-based
security modules (Landlock, AppArmor, TOMOYO), and how. The starting point is journal 0344: under
a Landlock ruleset that allows file reads only beneath `alice/public`, `QUERY2` still names all
ten files and `QUERY3` returns values of files whose `open()` is refused, while mount-based hiding
works. Journals 0030 and 0220 had measured the same gap before.

## Decisions

- [ADR-0053](../decisions/0053-queries-under-path-based-lsms.md), status **proposed**. Five
  options:
  - A, document;
  - B, a per-result hook call: B1 `vfs_getattr()`, B2 `dentry_open()`;
  - C, refuse confined callers;
  - D, Landlock's metadata right;
  - E, a query bounded by a directory that the caller opened `O_RDONLY`.

  It recommends A now and E as the next kernel feature candidate after the freeze, tracking D
  and pairing it with B1 when it lands. It rejects B2 and C. The decision is the maintainer's.
- The number 0053 follows the highest number on any local branch (0052). The new
  `docs/references.md` section is §91, after §90 on other branches. Both are confirmed at batch
  integration.

## Findings from the sources (Linux v7.3.4, read, not run)

- Landlock decides reads only at `open()` (`file_open`). Its ioctl hook covers device files
  only. It has no `inode_getattr`, `inode_getxattr`, `file_permission` or `path_notify` hook.
- `READ_DIR` is granted beneath a directory. So under Landlock alone, a process that may open the
  domain directory may also list all of it, and query names do not exceed what `readdir` shows.
  The exception is an inherited descriptor.
- AppArmor can deny a subdirectory inside a listable one and hooks `inode_getattr`. A query can
  therefore exceed `readdir` there. This is untested.
- TOMOYO's `file_ioctl` hook can already refuse the query ioctls by path.
- An external module cannot tell whether a process is landlocked: the helpers are static
  inline in the private header `security/landlock/cred.h`.
- `O_PATH` opens skip `security_file_open()`, and `ioctl(2)` refuses `O_PATH` descriptors. So
  the scope in option E must be an `O_RDONLY` directory descriptor, not an `O_PATH` one.
- Linux has no read-side `security_path_*` hook. A module reaches path-based read decisions only
  through `vfs_getattr()` (`inode_getattr`) or `dentry_open()` (`file_open`).
- Upstream: landlock-lsm/linux issue 11 is open. A v2 series adding `READ_METADATA` and
  `WRITE_METADATA` was posted against `-next` on 2026-10-15 and is not in 7.3.4.

## Alternatives discarded in the ADR

- B2 (`dentry_open()` per result): open side effects, `FAN_OPEN_PERM` waits and audit records
  inside a query.
- C (refuse confined callers): no kernel API can detect them, and the coarse forms disable
  queries for every stock Debian or Ubuntu kernel.

## Changes

- `docs/decisions/0053-queries-under-path-based-lsms.md`: new, proposed.
- `docs/references.md`: §91.
- `docs/security-roadmap.md`: dated note under the Landlock entry.
- `docs/history/README.md`, `CHANGELOG.md`: this entry.

No change to `layer/`, `include/` or the UAPI. FAQ question 6 and the site are unchanged,
because nothing they state changed: the ADR is a proposal.

## Tests

Documentation only. Run before the commit:

- `make lint`;
- `scripts/check-retired-claims.sh`;
- `git diff --check`.

Results: `make lint` exit 0 (shellcheck, SPDX, `STEPS_FILTER_PASS`), `RETIRED_CLAIMS_OK`, `git diff --cached --check` clean. No kernel test was run; no VM, host or remote machine was used.

## Limitations

- The Linux 6.12 and 7.0 trees of the matrix were not read; only v7.3.4.
- The upstream series status comes from the issue page and LWN's index of the posting, not from
  lore, which refuses automated reads (journal 0220).
- AppArmor with a denied subdirectory and TOMOYO were not tested.

## Next step

The maintainer decides on ADR-0053. If it is accepted as proposed:

- the documentation of option A;
- after 2026-12-17 11:21 BRT, its own ADR and specification for option E, under ADR-0042.

## Addendum, 2026-12-15: the decision, and option A

Started: 2026-12-15, 10:39 Brasília time. Ended: 2026-12-15, 11:20 Brasília time. Status:
**completed**. Written by Claude Code (an AI assistant, a subagent of the session) for the
maintainer. Effort recorded: calendar time; the VM rounds account for most of it. Estimated
effort of option A in the ADR: S.

### Decision

The maintainer accepted ADR-0053 on 2026-12-15 as recommended:

- A now: keep the behavior, document it for sandbox authors, and test the documented behavior;
- E as the next kernel-feature candidate after the `layer/` freeze (2026-12-17 11:21 BRT), with
  its own ADR under ADR-0042;
- D tracked, paired with B1 when Landlock's metadata right lands;
- B2 and C rejected.

The four open questions of the ADR stay open.

### Changes

- `docs/decisions/0053-queries-under-path-based-lsms.md`: status accepted, a section "Decision
  (2026-12-15)", the first status line kept as a quotation, and a dated note on mount hiding
  (below). The proposal text is unchanged.
- `docs/container-integration.md`: new section 6, "Agent sandboxes: what a query reveals": the
  rule, the three ways to hide (a mount over the domain directory or above it, no Landlock
  `READ_DIR` on it, a seccomp or TOMOYO refusal of the query ioctls), how a seccomp filter must
  compare the command (low 32 bits; the architecture first), and the exceptions: mounts inside a
  homogeneous domain, an inherited descriptor, AppArmor with a denied subdirectory (untested).
- `docs/client-contract.md` section 3: one paragraph with the rule and the link.
- `docs/faq.md` question 6 and `site/faq.html` (regenerated by `scripts/site-faq.py`): the rule
  replaces the earlier Landlock sentences, whose facts still hold, so nothing was added to
  `docs/retired-claims.txt`.
- `vm/suite.sh`: step `sandboxquery` (in every run and selectable with `MOOB_ONLY`), after
  `landlock`. `tests/sandbox_run.c`, built by `vm/build-tests.sh`: a seccomp filter written in
  raw BPF (no libseccomp in the static test build), a probe of the three ioctls and a probe of
  `open()` and `read()`. Landlock reuses `tests/landlock_run.c`.
- `docs/testing.md` (rows `SANDBOXQUERY_PASS` and the two skip markers, section 9),
  `docs/security-roadmap.md` (dated note), `docs/references.md` §91 (`fs/ioctl.c`, the seccomp
  UAPI, libseccomp's `SCMP_CMP_MASKED_EQ`, systemd's `InaccessiblePaths=`), `CHANGELOG.md`,
  `docs/history/README.md`.

No change to `layer/`, `include/` or the UAPI.

### Finding: mounts inside a domain hide files only from answers with per-result checks

Journal 0344 and this ADR's context said that a tmpfs or a `/dev/null` bind over a path hid it
from `QUERY2`. The first round of `sandboxquery` showed that this holds only for a domain in
fallback. In a homogeneous domain, a tmpfs over `sec/` and `/dev/null` bound over `pub/p1` leave
the answer whole: all four files are named. After a `chmod` of `pub/` puts the domain in
fallback, the same mounts leave out both. This is recorded exception R1 (journal 0312, ADR-0011
item 3), which the opt-in step `mounthide` shows from the other side. The documentation of
option A therefore says that a mount hides a domain from queries only when it covers the domain
directory or a directory above it, and that a sandbox that hides part of a domain with mounts
must also refuse the query ioctls. Journal 0344's fixture created the domain directory through
the layer and then changed its owner and mode there, which puts a domain in fallback; that is
the likely reason for its result, not rerun. The statement is in journal 0344 and in
`site/agent-trials.html` on the branch of that work, which is not merged into this one; they need
a correction when the two meet.

### Tests

- Mounted, in a VM: the IBM LinuxONE s390x host (two CPUs, shared with another session's VM),
  `git archive` of this branch at `4db20980` unpacked in `~/adr53/src`, Linux 7.3.4 with KASAN,
  UBSAN and lockdep and Landlock as the only listed LSM, the kernel build cache copied from an
  earlier session's:
  `MOOB_KASAN_KERNEL=7.3.4 KCACHE=~/adr53/kcache-734 MOOB_ONLY=sandboxquery sh vm/kasan-local.sh`.
  13:48 to 13:52 UTC. Result:
  - `SANDBOXQUERY_PASS: Landlock (list beneath the domain, read beneath pub/): open of sec/s0
    EACCES, QUERY2 and QUERY3 named sec/s0 and sec/s1 with their values; seccomp: 6 query ioctl
    calls EPERM, files read; a tmpfs over sec/ and /dev/null over pub/p1 left a homogeneous
    answer whole (R1) and hid both from a fallback one; a tmpfs over the domain left nothing to
    query (ENOTTY)`;
  - `MOOBFS_KASAN_ONLY_PASS: steps sandboxquery under KASAN, UBSAN and lockdep with no kernel
    diagnostics (not a complete run)`.
- Before the VM: `tests/sandbox_run.c` built on the same host with the suite's flags
  (`-static -O2 -Wall -Wextra -Werror`); outside the layer its filter turned the six calls from
  `ENOTTY` into `EPERM`, and `open` still worked under it.
- Negative rounds, same VM and command, 13:53 to 14:18 UTC, each on a copy of the tree with one
  change (a script outside the repository patched the copy); each ended in `MOOBFS_VM_FAIL`, as
  required:
  - Landlock left out (the commands run as uid 1001 without `landlock_run`):
    `sq-landlock-open (sec/s0 not refused, or pub/p0 refused)`;
  - the query asks only for `codename prefix string code-p`, as a kernel that filtered `sec/`
    would answer: `sq-landlock-answer-changed (sec/s0 and its value not answered)`;
  - the seccomp filter left out: `sq-seccomp-ioctls (a query ioctl not refused with EPERM)`;
  - the filter compares all 64 bits of the command (the high word must be 0):
    `sq-seccomp-ioctls`, with `QUERY2+bit32 EFAULT`, `QUERY2_BATCH+bit32 EFAULT`,
    `QUERY3+bit32 EFAULT` while the plain calls stay `EPERM`: such a filter is passed by setting
    bit 32;
  - the domain put in fallback before the first hiding mounts:
    `sq-homogeneous-answer-changed (answer under hiding mounts: pub/p0 ; R1 says a homogeneous
    answer names them)`;
  - the hiding mounts left out in fallback: `sq-fallback-mounts-not-hidden (answer under hiding
    mounts: pub/p0 pub/p1 sec/s0 sec/s1 )`;
  - the tmpfs over the domain directory left out: `sq-hidden-domain (q2 0, not ENOTTY)`.
- `ioctl` on s390x is system call 54 of its own (`arch/s390/kernel/syscalls/syscall.tbl`), not
  reached through `socketcall(2)`, so journal 0344's s390x seccomp limit does not apply; the
  positive round confirms it.
- Run before the commits: `make lint` (shellcheck, SPDX, `STEPS_FILTER_PASS`),
  `sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`), `python3 scripts/site-faq.py
  --check`, `python3 scripts/check-site.py`, `git diff --check`.
- Left on the host: `~/adr53` (the archive, the run scripts, the logs and summary, and a 7.2 GB
  copy of the kernel build cache, `kcache-734`; delete it when no longer needed).

### Limitations

- Run only on s390x (big-endian), Linux 7.3.4 with KASAN, UBSAN and lockdep, Landlock as the
  only listed LSM. Not run on x86-64, under Debian's 6.12 kernel, or in a full `make vm-test`,
  whose busybox `mount -o bind` and the step's other commands were not exercised there.
- The seccomp shape is a filter of this project's own, not one taken from a sandbox product.
- AppArmor with a denied subdirectory, TOMOYO and the inherited-descriptor case are documented
  from the sources and not tested.

### Next step

- The batch's full `make vm-test` and full KASAN run include `sandboxquery`.
- After 2026-12-17 11:21 BRT: the ADR for option E, with its specification in
  `docs/spec-query-v2.md` and a compatibility decision, under ADR-0042.
- When the agent-trials branch (journal 0344) is integrated: correct its mount-hiding sentence.

Note, 2026-12-15: the correction named above is made. On the batch integration, journal 0344,
`docs/agent-trials-results.md` and the agent-trials site pages now say that the mount hiding seen
there came from a domain in fallback, and that in a homogeneous domain only a mount over the domain
directory or above it hides it (R1); see the addendum of journal 0345.
