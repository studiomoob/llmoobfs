# 0328 — The requirements registry grows beyond the client contract (E1)

Started: 2026-12-12, 10:54 Brasília time. Ended: 2026-12-12, 11:03 Brasília time. Status:
**done** on branch `claudiofp/b55-e1`. Written by Claude Code (an AI assistant) for the
maintainer. Effort recorded: calendar time, about 10 minutes of an assistant's session (the
roadmap estimate for E1 was M); the maintainer's review of the entries is not counted.

## Goal

Roadmap item E1, from the acceptance of [ADR-0050](../decisions/0050-requirements-and-contracts.md):
grow `docs/requirements/requirements.yaml` beyond the contract a client sees, to (a) the LSM and
permission behavior, (b) the packages (install, DKMS refusal of unlisted kernels, Secure Boot
signing, kernel upgrade, upgrade and roll back, purge) and (c) the stated limits of
`docs/matrix-and-limits.md`, `docs/when-not-to-use.md` and `docs/compatibility.md`. Each entry
comes from a statement a document already makes and names only markers a test really prints.

## Decisions

- **The check sees the package tests' markers.** The package, install and apt tests
  (`vm/package-test/guest.sh`, `vm/install-test/`, `vm/apt-test/`) print their markers through
  shell helpers, `mark "..."` and `log "..."`, which the check's pattern (`echo`, `printf`, `puts`,
  `print(`) did not see; `MOOBFS_PACKAGE_PASS`, `UNLISTED_KERNEL_REFUSED` and the like could not
  be claimed. `scripts/check-requirements.sh` now also counts a call of `mark` or `log` at the
  start of a command (after a line start, `;`, `&`, `|`, `(` or `)`), so `dmsetup ... mark "m1"`
  and `--log "$DEV"` in `vm/suite.sh` stay out. Alternative rejected: rewriting the helpers'
  callers to `echo`, which would touch test scripts for the sake of the check. The change makes
  seven more printed `*_PASS` markers visible (156 to 163).
- **Sources beyond specifications and ADRs.** The stated limits live in `README.md`
  (Limitations), `docs/when-not-to-use.md` §3, `docs/matrix-and-limits.md`, `docs/operations.md`
  and `docs/tools.md`; the registry header now says that an entry may come from any current
  document, not only a specification, an ADR or the client contract.
- **Markers that are not `*_PASS`.** The package tests prove each step with its own marker
  (`NOT_ENROLLED_REFUSED`, `SIGNED_LOADED`, `KERNEL_UPGRADE_BUILT`, `PURGED`, ...); the entries
  name those, with the final `MOOBFS_PACKAGE_PASS` or `MOOBFS_APT_PASS` beside them, because the
  final marker alone does not say which statement it proves.
- **Markers left out on purpose.** `MOUNTHIDE_PASS` (step `mounthide`) fails on the current code
  by design: R1 of journal 0312 is a recorded exception (ADR-0011, note to non-promise 3), so no
  requirement claims it. `APPARMOR_QUERY_NOTE`, which shows that `QUERY2` names a file a profile
  does not grant, is printed only when observed and never fails the run, so it is named in
  `not_covered`, not in `verified_by`. `FALLBACK_FAULT_PASS` was considered for REQ-PERM-005 and
  dropped: it proves the index stays right after a failed `xa_store` under a chmod, not that a
  per-result `ENOMEM` refuses the call.

## Changes

- `scripts/check-requirements.sh`: the printing pattern above; header comment.
- `docs/requirements/requirements.yaml`: 33 new entries (15 to 48), and the header.
  - LSM and permissions (14): REQ-LSM-001 to 008 (SELinux parity with the rule, per-result checks
    under a labelling LSM, lower files opened as the mounter, the unaudited administrator test,
    AppArmor's path semantics, Smack's labels and decisions, Smack's write check on `QUERY2`,
    the CLI under Landlock), REQ-PERM-003 to 006 (`QUERY2` against the lower's own decision and
    under permission churn, authorization on the domain directory and counts, `ENOMEM` in a
    per-result check refuses the call, cross-user counters for administrators), REQ-MOUNT-001
    (`CAP_SYS_ADMIN` in the initial namespace, user-namespace and idmapped mounts refused) and
    REQ-CLI-001 (the client's exit statuses).
  - Packages (8): REQ-PKG-001 to 008 (unlisted kernels refused by `make install` and DKMS,
    Secure Boot with the host's DKMS key, kernel upgrade by apt, upgrade and roll back, purge and
    uninstall, no package beside a `make install` copy, the signed apt repository's refusals,
    the documented `rsync -aHAX` backup).
  - Stated limits (11): REQ-LIMIT-001 to 011 (64 components, `SB_I_NOEXEC`/`SB_I_NODEV`,
    page-cache pass-through and its two gaps, btrfs subvolumes and casefolded directories, the
    index budget and fair shares, per-user memory by cgroup, bounded builds, inode reuse by
    generation, options fixed on remount, attribute lists over 64 KiB, reserved blocks).

## Evidence

- `sh scripts/check-requirements.sh`: `48 requirements, 105 distinct markers claimed, all printed
  under vm/ or tests/`.
- Unclaimed `*_PASS` markers: 142 of 156 before, with the old pattern; 149 of 163 with the new
  pattern and the same 15 entries; **83 of 163** after the new entries.
- `make lint` (shellcheck over `vm/`, `scripts/`, `formal/`; SPDX headers; the steps filter; the
  requirements check) exited 0 on macOS with the local shellcheck.
- No VM, kernel or package test was run in this unit: the registry records which markers verify
  a statement, and the check proves only that each marker is printed somewhere, not that it
  passed on a given commit (ADR-0050, Consequences).

## Statements with no test (gaps worth a roadmap note)

- `docs/compatibility.md` §4: "an unknown option refuses the mount". No step mounts with an
  unknown option; REQ-LIMIT-009 lists it under `not_covered`.
- `docs/when-not-to-use.md` §3 and ADR-0011 item 3: `QUERY2` names files an AppArmor profile does
  not grant. Observed (`APPARMOR_QUERY_NOTE`), never asserted.
- `docs/when-not-to-use.md` §3: SELinux enforcing without the `fs_use_xattr` rule makes every
  file unlabelled and confined processes refused everything. No marker asserts the stock-policy
  case.
- `docs/when-not-to-use.md` §3 and `docs/compatibility.md` §1 rule 4: on ext4 without
  `metadata_csum` the owner can set a generation with `EXT4_IOC_SETVERSION` and make stale
  records current. Documented, not tested.
- `docs/operations.md` §1: with Secure Boot on, the unsigned module of `make install` is
  refused. The package test proves it for an unsigned build beside the DKMS one
  (`UNSIGNED_REFUSED`), not for the `make install` path.
- `docs/when-not-to-use.md` §3 still says the project has "DKMS packages tested in one VM only
  (journal 0229), no published package"; `docs/matrix-and-limits.md` and `docs/operations.md`
  say the packages are published in the signed apt repository since 2026-11-17 and tested on
  three distributions (journal 0325). A stale statement on a public surface, left for the
  coordinator, who integrates the public surfaces of this batch.

## Limitations

- The registry proves that a marker exists, not that it passed; the LSM markers come from runs
  by hand outside CI (`vm/selinux-local.sh`, `vm/apparmor-local.sh`, `vm/smack-local.sh`) and the
  package markers from `make package-test` and `make apt-test`, also outside CI.
- Several opt-in markers (`BUILD_LIMIT_PASS`, `BUILD_WORK_OPTION_PASS`, `BUILD_TIME_PASS`) are
  not in the full suite; REQ-LIMIT-007 says so.
- `MOOBFS_REPRO_PASS` and `MOOBFS_REPRO_DEB_PASS` are printed by `scripts/repro-ko.sh`, outside
  `vm/` and `tests/`, so the check cannot see them and the reproducible-build statement has no
  entry yet.
- 83 printed `*_PASS` markers remain unclaimed: mostly the suite's internal regressions (races,
  fault steps, build counters) and summary markers.

## Next steps

- A later batch of entries for the internal regressions (rename and build races, fault steps,
  self-check) and the tools (`TOOLS_*`, `HOSTILE_USER_PASS`).
- Decide whether the check should also read `scripts/` for the reproducible-build markers.
- A test for an unknown mount option, and the stale packaging sentence of
  `docs/when-not-to-use.md` §3.

## CHANGELOG lines

- The requirements registry grows from 15 to 48 entries (roadmap E1, journal 0328): the LSM and
  permission behavior (SELinux, AppArmor, Smack, Landlock, `QUERY2` against the lower's own
  decision, unprivileged callers), the packages (unlisted kernels refused, Secure Boot signing,
  kernel upgrade, upgrade and roll back, purge, the signed apt repository) and the stated limits
  of `docs/matrix-and-limits.md`, `docs/when-not-to-use.md` and `docs/compatibility.md`.
  Unclaimed `*_PASS` markers fall from 149 to 83 of 163.
- `scripts/check-requirements.sh` also sees markers printed through the `mark` and `log` helpers
  of the package, install and apt tests.
