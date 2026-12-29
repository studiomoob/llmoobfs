# 0367 — The distribution package tests' pins against permanent archives: Fedora's start kernel from Koji

Started: 2026-12-22, about 14:25 Brasília time; draft written by 14:50 (read from `date`).
Status: **done** (ended 2026-12-22, 19:55 Brasília time): the change, its checks and documents
are committed and the host runs below passed (Fedora after one fix). Branch `claudiofp/distro-pin-drift`, from `origin/main` at `cdc1df79`;
not pushed. Written by Claude Code (an AI assistant, a subagent of the maintainer's session) for
the maintainer. Effort recorded: calendar time. Estimated effort: S.

## Goal

On 2026-12-22 Debian's mirrors dropped the 6.12 kernels the VM suite pins (journal 0366, pull
request 252). The same kind of drift threatens the distribution package tests of pull request 251
(journal 0360): `make rpm-test` (Fedora 45, openSUSE Tumbleweed), `make arch-test` and the
`native_distro_73` CI job (`vm/distro-kernel.sh`). The goal is to list every pinned package,
image and snapshot those tests fetch, check each today from where the code fetches it, and move
what is gone or going to a permanent archive, without changing which kernels are listed or what
each test checks.

## Inventory, checked on 2026-12-22 from 14:25 (HTTP `HEAD` or a directory listing)

| Pin | Used by | Fetched from | Status today |
| --- | --- | --- | --- |
| Fedora 45 start kernel `7.3.9-300.fc45` (`kernel`, `-core`, `-modules`, `-modules-core`, `-devel`) | `vm/rpm-test/guest.sh` phase `p` | Fedora 45 `updates` (by name, through dnf) | **gone**: `updates/45/Everything/x86_64/Packages/k/` lists only 7.3.10-300.fc45 (and the 7.3.3 `kernel-headers`) |
| Fedora `7.3.10-300.fc45` and its `+debug` flavour (8 RPMs, SHA-256) | `vm/rpm-test/guest.sh` phase 1 | Koji `kojipkgs.fedoraproject.org/packages/kernel/7.3.10/300.fc45/x86_64/` | 200, permanent |
| Fedora `7.3.9-300.fc45` (6 RPMs, SHA-256) | `vm/distro-kernel.sh` (`native_distro_73`) | Koji `.../kernel/7.3.9/300.fc45/x86_64/` | 200, permanent |
| Fedora cloud image `Fedora-Cloud-Base-Generic-45-1.4` (SHA-256) | `vm/install-test/in-container.sh` | `dl.fedoraproject.org/.../releases/45/` | 200; moves to `archives.fedoraproject.org` at end of life (200 for release 41 today) |
| `fedora:45` image by digest; build repository `fedora` only | `scripts/build-rpms.sh`, `vm/distro-kernel.sh` | Docker Hub; the release repository | 200; the release repository does not change |
| Tumbleweed cloud image `...Cloud-Snapshot20261216.qcow2` (SHA-256) | `vm/install-test/in-container.sh` | `download.opensuse.org/tumbleweed/appliances/` | **gone** (404; the directory now has Snapshot20261221). `history/` keeps repositories, not appliances (404). The test host's cache keeps the image |
| Tumbleweed history snapshot `20261216` (headers in phase `p`, the build toolchain, the native job's `7.3.8-1.1` RPMs) | `vm/rpm-test/guest.sh`, `scripts/build-rpms.sh`, `vm/distro-kernel.sh` | `download.opensuse.org/history/20261216/` | 200; **expires**: `history/` lists 20261127 to 20261221 today, about 25 days, so 20261216 goes around 2027-01-10 |
| Tumbleweed snapshot `20261218` (`7.3.9-1.1` default and kvmsmall, SHA-256) | `vm/rpm-test/guest.sh` phase 1 | `download.opensuse.org/history/20261218/` | 200; expires around 2027-01-12 |
| `opensuse/tumbleweed` image by digest | `scripts/build-rpms.sh`, `vm/distro-kernel.sh` | Docker Hub | 200 |
| Arch cloud image `v20261215.640028` (SHA-256) | `vm/arch-test/in-container.sh` | `geo.mirror.pkgbuild.com/images/` | 200; the directory keeps six builds, from v20261001, so about three months; the Arch Linux Archive has no images |
| Arch Linux Archive days `2026/12/15` (guest, `scripts/build-arch.sh`) and `2026/12/18` (`vm/distro-kernel.sh`) | the same | `archive.archlinux.org/repos/` | 200, permanent |
| Arch `linux`, `linux-headers` 7.3.9.arch1-1, `linux-zen` and headers 7.3.9.zen1-1, the image's `linux-headers` 7.3.8.arch1-1 | `vm/arch-test/guest.sh`, `vm/distro-kernel.sh` | `archive.archlinux.org/packages/` | 200, permanent |
| `archlinux:base-devel` by digest | `scripts/build-arch.sh`, `vm/distro-kernel.sh` | Docker Hub | 200 |
| `debian:trixie-slim` and `ubuntu:26.04` by digest | `vm/install-test/Dockerfile`, `vm/run.sh` (the distro kernels' staging image) | Docker Hub | 200 |
| `.github/workflows/distro-drift.yml`, `vm/distro-drift.sh` | weekly job | live mirrors on purpose (the newest kernel) | not a pin; only the image digests above |

`vm/install-test` itself pins no package for these distributions; for them it only fetches the
two cloud images above. `scripts/check-pins.sh` prints the pins and checks that their copies
agree.

`native_distro_73` on CI: run 51118494326 (pull request 252, 2026-12-22 17:07 UTC) passed its
three jobs, Arch, Fedora 45 and Tumbleweed. Its Fedora and Arch kernels come from Koji and the
Archive, which keep them. Tumbleweed's came from the Actions cache (`Cache hit for:
distro-kernel-tumbleweed-7.3.8-1-default`); the toolchain from history snapshot 20261216.

## Decisions

- **Fedora's start kernel comes from Koji, pinned by SHA-256**, as the upgrade target of phase 1
  and `vm/distro-kernel.sh` already take theirs (journal 0360). Same kernel, same files: the
  four files both scripts pin (`kernel-core`, `-modules`, `-modules-core`, `-devel`) were
  downloaded from Koji today and their SHA-256 equal `vm/distro-kernel.sh`'s pins of 2026-12-19;
  the fifth, the `kernel` meta package, is new
  (`0d4d02c8fcae394235d4b3895ad96e88aa7c3acd6e643a12d2c3d262561c5c44`). Phase 1 already showed
  that dnf installs Koji's unsigned files given as paths (journal 0360). The semantic of the
  test is unchanged: phase `p` boots a listed 7.3.9, phase 1 upgrades to the listed 7.3.10 and
  installs the unlisted `+debug` flavour.
- What still comes from Fedora's live `updates` is not pinned and was not: `zstd` and `libzstd`
  (upgraded together before the kernel, journal 0355) and the kernel's other dependencies and
  tools (`mokutil`, `audit` and so on). Pinning them would change what the test checks (a host
  as Fedora ships it today).
- **No permanent archive exists for Tumbleweed.** openSUSE's history keeps about 25 days of
  snapshots and no appliance images. Nothing here can make those pins permanent; the fix is a
  clear failure: phase `p` now fails with a message naming the snapshot when zypper cannot
  refresh it, and `vm/install-test/in-container.sh` fails with a marker naming the image and its
  URL when the image is neither cached nor downloadable (before, `curl` under `set -e` ended the
  run with no marker). Re-pinning to a newer snapshot changes the tested kernel and is the
  maintainer's decision (below).
- `scripts/check-pins.sh` gains one check: `make rpm-test`'s Fedora start kernel is
  `vm/distro-kernel.sh`'s release and the files both pin carry the same SHA-256 (a negative run
  with one hash changed printed `PIN MISMATCH`).
- **Arch needs no change**: its packages and days come from the Arch Linux Archive already.
- Prior art: journal 0366 (snapshot.debian.org for Debian), journal 0360 (Koji, the Archive and
  the history for the same tests); `docs/references.md` §103 cites the three services, §105 the
  facts read today.

## Changes

- `vm/rpm-test/guest.sh`: Fedora's `KBASE` and `KPKGS` (five files, SHA-256); phase `p`
  downloads and checks them with `fetch_pinned` and installs the files with dnf; the Tumbleweed
  refresh fails with a message.
- `vm/install-test/in-container.sh`: a failure marker when the image cannot be downloaded;
  comments on where the Fedora and Tumbleweed images live and how long.
- `scripts/check-pins.sh`: the check above.
- `docs/testing.md` (`make rpm-test`: where the start kernel comes from; Tumbleweed's pins do not
  last), `docs/references.md` §105, `CHANGELOG.md`, `docs/history/README.md`.

## Evidence

- The inventory above: HTTP status codes and directory listings read from the workstation on
  2026-12-22 from 14:25; Docker Hub manifests by digest through the registry API (200 each).
- The five Koji files of 7.3.9 downloaded to a scratch directory (not installed) and hashed with
  `shasum -a 256`.
- CI: run 51118494326 above (`gh run view`, read-only).
- Local: `make lint` exit 0; `sh -n` on the changed scripts; `git diff --check` clean;
  `sh scripts/check-pins.sh` `PINS_OK` (and the negative with one hash changed); nothing was
  installed on the workstation.
- On the test host (KVM, CPUs 0-3 under `taskset`, guest 2 vCPU and 3 GiB, each run under the
  shared VM lock while the stage-3 campaign runs on CPUs 4-7): commit `c09086ac` in a fresh clone
  `~/drift0367`, the two cloud images hard-linked from an earlier clone's cache (the Tumbleweed
  image cannot be downloaded any more). Queued at 14:46:39 (`~/drift0367-run.sh`, log
  `~/drift0367.log`, per-run logs `~/drift0367-fedora45.log`, `~/drift0367-tumbleweed.log`):
  `MOOB_DISTRO=fedora45 make rpm-test`, then `MOOB_DISTRO=tumbleweed make rpm-test`, then a
  negative round, `MOOB_DISTRO=fedora45 make rpm-test` at `cdc1df79` (worktree
  `~/drift0367neg`, log `~/drift0367-neg.log`), expected to fail in phase `p` at
  `dnf install kernel 7.3.9-300.fc45`. Results (calendar time, Brasília):
  - Fedora 45 at `c09086ac`: **failed**, rc 2, 16:02:16 to 16:22:03 (1187 s). Phase `p`
    installed 7.3.9 from Koji and made it the default (`KERNEL_START: 7.3.9-300.fc45.x86_64`),
    but installing `moobfs-dkms` in phase 0 also installed 7.3.10 (DKMS built the module for
    both), and phase 1 stopped: `MOOBFS_RPM_FAIL: booted 7.3.10-300.fc45.x86_64, not
    7.3.9-300.fc45.x86_64`. Cause: Fedora's `dkms` requires `kernel-devel-matched`, which the
    pins did not name, so dnf took the newest one from `updates` (7.3.10), which requires its
    own kernel. Before 2026-12-22 the newest one was 7.3.9's, which is why the test passed
    without it (journal 0360). Fix, in a later commit: `kernel-devel-matched-7.3.9-300.fc45`
    added to the Koji pins with its SHA-256 (`fcf4e2f8…`, downloaded to a scratch directory and
    hashed). Repeated at `5d5a7154`: **passed**, rc 0, 19:19:18 to 19:52:46 (2008 s),
    `MOOBFS_RPM_PASS` on Fedora 45, kernel 7.3.9-300.fc45 under Secure Boot and SELinux
    enforcing, then the upgrade to the listed 7.3.10 (log `~/drift0367-fedora45b.log`).
  - Tumbleweed at `c09086ac`: passed, rc 0, 16:56:56 to 17:15:57 (1141 s).
  - Negative, Fedora 45 at `cdc1df79`: failed as expected, rc 2, 17:47:55 to 17:52:37 (282 s),
    `MOOBFS_RPM_FAIL: dnf install kernel 7.3.9-300.fc45` in phase `p`.

## Limitations

- Tumbleweed's `make rpm-test` runs only on a host whose cache has the image, and only until
  history snapshot 20261216 goes (about 2027-01-10; 20261218 about 2027-01-12). After that date
  `native_distro_73`'s Tumbleweed job depends on the Actions cache: GitHub evicts an entry not
  read for seven days, and the job then fails at the download.
- Arch's cloud image leaves `geo.mirror.pkgbuild.com` after about three months (around March
  2027); the Archive does not keep images.
- Fedora's run still takes the kernel's dependencies from the live `updates`.

## Maintainer's decision on expiring pins (2026-12-22)

Pins that a distribution's archive keeps only for a while are moved to a newer snapshot before
they expire, rather than copied into storage the project controls (which would make the project
redistribute third-party binaries, with the source obligations and the storage that brings, for a
test). Tumbleweed first: `make rpm-test`, `scripts/build-rpms.sh` and `vm/distro-kernel.sh` move
to a newer snapshot right after the tag `v0.8.0-experimental`, before about 2027-01-10, with the
new cloud image, in the same batch as Debian 6.12.122 (journal 0366); the tested Tumbleweed kernel
changes with it, within the listed 7.3 series. Arch's cloud image moves the same way before it
leaves the mirror, by about March 2027. Estimated effort: S each.

*Note, 2026-12-23 (maintainer's decision):* the Tumbleweed re-pin waits for Tumbleweed's next
kernel. Read that morning: the newest snapshot, 20261221, and its cloud image
(`openSUSE-Tumbleweed-Minimal-VM.x86_64-1.0.0-Cloud-Snapshot20261221.qcow2`, SHA-256
`79fcb851…a51d5c`, downloaded and checked on the test host and kept in its cache) carry 7.3.9,
the newest 7.3 kernel Tumbleweed has, and openSUSE's `Kernel:stable` already builds 7.4.0. So no
newer listed 7.3 kernel exists for `make rpm-test`'s upgrade phase (journal 0360) to start from
the new image. If the next kernel is a 7.3, the pins move to it; if it is 7.4, whether to list
the 7.4 series is decided then (ADR-0060). If nothing changes by about 2027-01-05, the fallback
keeps the cached 20261216 image (7.3.8) as the start and moves the repositories to 20261221
(7.3.9 as the upgrade target), the 7.3.8 headers fetched by URL with SHA-256 pins, which lasts
until about 2027-01-15.

*Note, 2026-12-28:* Tumbleweed's next kernel was a 7.3, `kernel-default` 7.3.10-1.1 (first in
snapshot 20261222), and the re-pin happened in journal 0383: the native job and the RPM build on
7.3.10 from snapshot 20261226; `make rpm-test` from the cached Snapshot20261221 image (7.3.9) to
7.3.10. The fallback above was not needed.

## Next step

The maintainer's approval to push the branch and open its pull request; then, by the decision
above, the Tumbleweed re-pin right after the tag `v0.8.0-experimental`.
