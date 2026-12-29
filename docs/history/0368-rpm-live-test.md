# 0368 — `make rpm-live-test`: the RPM packages from the COPR and OBS channels in a VM

Started: 2026-12-22, about 14:15 Brasília time (estimated, not read). Draft ended: 2026-12-22,
about 14:55 Brasília time (read from `date`). Status: **in progress — waits for the channels**:
the test is implemented and checked offline; it cannot run end to end until the COPR project
`studiomoob/moobfs` and the OBS project `home:studiomoob:moobfs` exist, which are created after the
tag `v0.8.0-experimental` (ADR-0056, note of 2026-12-22, on branch `claudiofp/v0.8.0-release`,
journal 0365). Branch `claudiofp/rpm-live-test`, from `origin/main` at `cdc1df79`; not pushed.
Written by Claude Code (an AI assistant, a subagent of the maintainer's session). Effort recorded:
calendar time, which here equals the effort. Estimated effort: S (hours) for the scripts, plus two
VM runs once the channels exist.

Numbering: `main` ends at 0364; open branches hold 0365 (`claudiofp/v0.8.0-release`) and up; the
coordinating session assigned 0368 to this unit.

## Goal

Before the RPM channels are announced, follow a user's path against them in a disposable VM, as
`make apt-live-test` does for the apt repository (ADR-0041, journal 0303): add the repository,
trust its key only after checking its fingerprint, install `moobfs-dkms` and `moobfs-tools` with
the package manager's signature checks on, and check that DKMS builds and signs the module for the
listed kernel and that the layer works. The design was prepared outside the repository on
2026-12-22 (a design note and the COPR and OBS runbooks, kept with the maintainer's local
publication drafts).

## Decisions

- **One guest script, a source switch.** `vm/rpm-test/guest.sh` gains `MOOB_RPM_SOURCE=local`
  (default, `make rpm-test`) or `channel` (`make rpm-live-test`, `MOOB_TEST=rpm-live`). Secure
  Boot, SELinux, `built_for`, the MOK refusal and enrolment, `layer_try` and `remove_all` stay one
  copy. Alternative rejected: a second guest script like `vm/apt-test/live.sh`; the RPM guest's
  checks are much larger than the apt one's and would drift.
- **No kernel upgrade in channel mode; phases `p 0 1`.** The upgrade of phase 1 and phase 2 uses
  pinned kernels and does not depend on where the packages came from; `make rpm-test` covers it.
  Phase 1 in channel mode ends with the Tumbleweed administrator's step (`systemctl enable
  dkms.service`, `ADMIN_STEP`, now a function shared with the upgrade), the removal of the
  packages and rule (`remove_all`) and the removal of the repository (`dnf copr remove`, `zypper
  rr`).
- **Phase `p` on Fedora takes the newest kernel of `updates`, not the pin.** `make rpm-test` pins
  `kernel-7.3.9-300.fc45` (`KNEVRA`), which Fedora 45's `updates` no longer carried on 2026-12-22
  (read in the design note); that pin is another unit's (branch `claudiofp/distro-pin-drift`) and
  is not changed here. In channel mode the guest runs `dnf upgrade --refresh kernel` as a user
  would and stops with `KERNEL_NOT_LISTED` if the newest release is not `7.3.*-*.fc45.x86_64`.
  Tumbleweed keeps the image's kernel and the dated snapshot for its headers, as `make rpm-test`
  does (the noarch `moobfs-dkms` needs only `dkms gcc make`).
- **The key's fingerprint has no default.** `MOOB_COPR_KEY_FPR` (Fedora) or `MOOB_OBS_KEY_FPR`
  (Tumbleweed), 40 hex digits from `SECURITY.md` once the channel is published; `run.sh` refuses
  to run without it (exit 64). Unlike `vm/apt-test/live.sh`, which pins the apt key from
  `SECURITY.md`, the channel keys are not known before the channels exist. The guest imports the
  key with `rpm --import` only after `gpg --show-keys` gives that fingerprint, records the
  `gpg-pubkey` set, and fails if the install imported any other key (dnf with `-y` would import a
  `.repo`'s `gpgkey` on its own if the packages were signed by a key not yet trusted).
- **No `--nogpgcheck`, no `--allow-unsigned-rpm`, no `--gpg-auto-import-keys`** in channel mode;
  the local-mode helper `pm_install` (which passes `--allow-unsigned-rpm` to zypper) is not used
  for the channel packages.
- **Checks:** origin (`CHANNEL_ORIGIN`: dnf5's `repoquery --installed --qf '%{name}
  %{from_repo}'` must end in `studiomoob:moobfs`; zypper's `se -s -i` repository column must be
  `moobfs`), the version `0.8.0`, the key ID (last 16 hex digits of the fingerprint) in each
  installed header's `Signature` line (`CHANNEL_SIGNATURE`), and `rpm -K` on a fresh download of
  both packages (`CHANNEL_SIGNED`).
- **File digests, optional.** ADR-0056's note of 2026-12-22 says the served packages are checked
  by file digests, not bytes. With `MOOB_RPM_EXPECTED_DIGESTS` naming a file of `<digest>  <path>`
  lines, made from the tag's reproducible local build by `rpm -qp --dump moobfs-dkms-*.rpm | awk
  '{ print $4 "  " $1 }' | sort`, the same projection of `rpm -q --dump moobfs-dkms` in the guest
  must be equal (`CHANNEL_DIGESTS`); without it the log says `CHANNEL_DIGESTS: SKIPPED (no
  MOOB_RPM_EXPECTED_DIGESTS given)`. `moobfs-tools` is compiled by the channel, so its digests are
  not compared.
- **A missing channel stops before a VM boots.** `run.sh` probes the channel's `repomd.xml`
  (COPR `results/studiomoob/moobfs/fedora-45-x86_64/`, OBS
  `repositories/home:/studiomoob:/moobfs/openSUSE_Tumbleweed/`) and prints
  `MOOBFS_RPMLIVE_FAIL: CHANNEL_MISSING: ...` unless it answers 200. The guest also fails with
  `CHANNEL_MISSING` if `dnf copr enable` or the key download fails.
- The fingerprint reaches the container through `build/rpm-live-test/key-fpr` and the digests
  through `build/rpm-live-test/expected-digests.txt`, written by `run.sh`, so the `docker run`
  line every other test uses is unchanged.

## Changes

- `Makefile`: target `rpm-live-test` (`.PHONY`, help line).
- `vm/install-test/run.sh`: the `rpm-live` block (output directory, fingerprint, digests file,
  channel probe).
- `vm/install-test/in-container.sh`: header comment, table row `rpm-live` (`NAME=RPMLIVE`, phases
  `0 1`, `p` prepended), the distro guards, staging of `rpms.tar` with `moobfs_layer.cil` and the
  optional digests, Secure Boot and MOK enrolment as for `RPM`, `GUEST_ENV` with
  `MOOB_RPM_SOURCE=channel MOOB_RPM_KEY_FPR=...`, the pass line `MOOBFS_RPMLIVE_PASS`.
- `vm/rpm-test/guest.sh`: the switch, `local_install` (the earlier install lines of phase 0, moved
  unchanged), `channel_kernel_fedora`, `channel_install`, `channel_finish`, `admin_step` (moved
  out of `kernel_upgrade`, unchanged); `fail` prints `MOOBFS_RPMLIVE_FAIL` in channel mode.
- `docs/testing.md` (new row), `docs/references.md` (§107; `§TBD-rpmlive` until the rebase below, then §106 until the stacking of 2026-12-24), `CHANGELOG.md`, this journal
  and its index line. `docs/operations.md` has no COPR or OBS section on `main` yet (its text comes
  with the publication), so it is not changed here.

## `make rpm-test` unchanged

Reviewed in the diff: with `MOOB_RPM_SOURCE` unset, `SOURCE=local` and `FAILTAG=MOOBFS_RPM_FAIL`,
so every marker and failure line is the same text; `KVER` is not reset; phase `p` takes the
`else` branches, which are the earlier commands verbatim; phase 0 calls `local_install`, whose
body is the earlier lines verbatim (its `set --` now sets the function's parameters, used only
there); `kernel_upgrade` calls `admin_step` under the same condition, with the same commands.
`in-container.sh` adds conditions only for `RPMLIVE`; the one text that changes on another path is
the refusal for `MOOB_DISTRO=fedora45|tumbleweed` with another test ("only MOOB_TEST=rpm or
rpm-live"). `run.sh`'s new block runs only for `MOOB_TEST=rpm-live`. Not run in a VM.

## Rebased onto journal 0367's branch (2026-12-22)

Dated note. Journal 0367's branch (`claudiofp/distro-pin-drift`) merges first, so this unit was
rebased onto it as the new local branch `claudiofp/rpm-live-on-drift`, by Claude Code (a subagent
of the maintainer's session); `claudiofp/rpm-live-test` is kept as it was. Conflicts, resolved by
hand:

- `vm/rpm-test/guest.sh`, Fedora's phase `p`: journal 0367 replaced the `dnf install
  kernel-$KNEVRA ...` lines with `fetch_pinned "$KBASE" "$KPKGS"` and an install of the pinned
  Koji files, and removed `KNEVRA`. The local-mode `else` branch is now journal 0367's lines
  verbatim (indented one level); the channel branch is `channel_kernel_fedora`, unchanged. The
  header comment names the Koji pin (`KPKGS`) instead of `KNEVRA`. So the bullet above that names
  `KNEVRA` describes the state before the rebase, and "the earlier commands verbatim" in
  "`make rpm-test` unchanged" means journal 0367's commands.
- `docs/testing.md`: journal 0367's `make rpm-test` row kept, this unit's `make rpm-live-test` row
  added after it.
- `docs/references.md`: journal 0367's §105 kept; this unit's section numbered §106 (§104 is taken
  by journal 0366's branch).
  *Note of 2026-12-24:* stacked for the merge after the tag behind journals 0369 and 0371,
  whose §106 comes first; this unit's section is now §107.
- `CHANGELOG.md` and `docs/history/README.md`: both entries kept, 0368's changelog entry first,
  the index in journal order.

`vm/install-test/in-container.sh` merged without conflict (the two units touch different lines);
checked by hand.

## Evidence (run 2026-12-22, on the maintainer's Mac, no VM)

- `make lint`: exit 0 (ShellCheck on the changed scripts; the marker check lists
  `MOOBFS_RPMLIVE_PASS`).
- `sh -n` on `vm/rpm-test/guest.sh`, `vm/install-test/run.sh` and `vm/install-test/in-container.sh`:
  exit 0. `git diff --check`: clean.
- `make rpm-live-test` without a fingerprint: `MOOBFS_RPMLIVE_FAIL: set MOOB_COPR_KEY_FPR ...`,
  exit 64; with a dummy fingerprint on Fedora 45 and on Tumbleweed:
  `MOOBFS_RPMLIVE_FAIL: CHANNEL_MISSING: ... answered '404'`, exit 1, before any Docker step;
  `MOOB_DISTRO=debian13`: refused; `MOOB_RPM_EXPECTED_DIGESTS=/nonexistent`: refused.
- The probe URLs' form answered 200 on existing projects (`@copr/copr`, `fedora-rawhide-x86_64`;
  OBS `filesystems`, `openSUSE_Tumbleweed`, and its `repomd.xml.key`).

## Limitations

- Nothing of the guest's channel mode has run: the channels do not exist. Unverified until the
  first run: whether the Fedora 45 cloud image has `dnf copr` (the guest installs `dnf5-plugins`
  otherwise); the `.repo` file name `dnf copr enable` writes (found by `grep -l studiomoob`);
  zypper's `se -s -i` repository column for an installed package; `zypper --pkg-cache-dir ...
  download` placing the files under the given directory; the `Signature` line's form in rpm 6.1
  (the check matches the long key ID anywhere in it, which also matches a full fingerprint).
- The COPR metadata is not signed (`repo_gpgcheck=0`, ADR-0056 note); the test checks each
  package's signature, not the metadata's freshness. Not covered either: mirrors other than the
  one reached, a MokManager screen (the firmware store is edited), confined SELinux domains, an
  upgrade from a previous published version.

## Next step

After the tag and the publication runbooks: read the channel keys' fingerprints, make the
expected digests file from the tag's reproducible build, and run
`MOOB_COPR_KEY_FPR=... MOOB_RPM_EXPECTED_DIGESTS=... make rpm-live-test` and
`MOOB_DISTRO=tumbleweed MOOB_OBS_KEY_FPR=... MOOB_RPM_EXPECTED_DIGESTS=... make rpm-live-test` on
the test host; record the results here and close this journal.
