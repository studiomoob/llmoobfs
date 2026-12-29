# 0383 — Tumbleweed re-pinned to its 7.3.10 kernel: the native job, `make rpm-test` and the RPM build

Started: 2026-12-28, 10:11 Brasília time (read from `date`). Ended: 2026-12-28, 11:15 Brasília
time. Status: **done** on branch `claudiofp/tumbleweed-7-3-10`, from `origin/main` at
`0e9edc1b`; not pushed. Written by Claude Code (an AI assistant, a subagent of the maintainer's
session) for the maintainer. Effort recorded: calendar time, about 1 h from 10:11 to 11:15, of which
about 45 min was the two host runs. Estimated effort: S (journal 0367); it fits.

## Goal

Journal 0367's note of 2026-12-23 (maintainer's decision): the Tumbleweed re-pin waits for
Tumbleweed's next kernel, and if it is a 7.3, the pins move to it. On 2026-12-28 Tumbleweed's
`oss` repository carries `kernel-default` 7.3.10-1.1, a 7.3, inside the listed
`7.3.*-*-default` row of ADR-0060. The goal is to move every Tumbleweed pin to it, as journal 0367
did for Fedora's start kernel and journal 0360 set up the upgrade phase, and to update every
surface that names the tested Tumbleweed kernel.

## What was read (2026-12-28, from 10:12 Brasília time)

- `https://download.opensuse.org/history/` (200): snapshots 20261203 to 20261226, about 25 days.
- The repository metadata of `history/<snapshot>/tumbleweed/repo/oss/` (`repomd.xml` and
  `primary.xml.zst`, 200 each): 20261221 lists `kernel-default` 7.3.9-1.1 only; 20261222 (the
  first with it), 20261225 and 20261226 list 7.3.10-1.1 only. The directory listings of 20261222
  to 20261225 still hold the 7.3.9 files outside the metadata; 20261226's does not.
- `https://download.opensuse.org/tumbleweed/appliances/` (200): the Minimal-VM Cloud image of
  Snapshot20261226 only. Its `.sha256` gives `cac971d1…cd4263`; that image carries 7.3.10 (its
  snapshot has no other `kernel-default`). `history/20261226/tumbleweed/appliances/` is 404:
  the history still keeps no images.
- The five 7.3.10-1.1 RPMs (`kernel-default`, `-devel`, the noarch `kernel-devel`,
  `kernel-kvmsmall`, `-devel`) downloaded from `history/20261226/` to a scratch directory (not
  installed) and hashed with `shasum -a 256`; their SHA-512 equal the metadata's, which is the
  same in 20261225 and 20261226. Hashes in `docs/references.md` §114 and in the code.
- The test host's cache holds the Snapshot20261221 image (7.3.9), downloaded on 2026-12-23 and
  checked then against its `.sha256` (`79fcb851…a51d5c`, journal 0367's note); its SHA-256 was
  computed again on 2026-12-28 and is the same.

## Decisions

- **The upgrade phase of `make rpm-test` needs a start kernel older than its target** (journal
  0360). The only image that can be downloaded today, Snapshot20261226, already carries 7.3.10,
  and no newer listed 7.3 exists (openSUSE's `Kernel:stable` builds 7.4, journal 0367). So the
  start is the cached **Snapshot20261221 image, kernel 7.3.9-1-default**, with its headers from
  its own history snapshot 20261221 (as before: the headers of the image's snapshot), and the
  target is **7.3.10-1-default**, with the unlisted **7.3.10-1-kvmsmall**, pinned by SHA-256
  from snapshot 20261226. This is the plan of journal 0367's note (a new image as the start, the
  next kernel as the target).
  - Discarded: the Snapshot20261226 image with 7.3.9 installed from the history and 7.3.10
    removed in phase `p`, as Fedora replaces its image's kernel. It would remove the running
    kernel's package in phase `p` and change what the phase does, for an image that also leaves
    the mirrors at the next snapshot, so it would be cache-only within days as well.
  - Discarded: 7.3.9 headers by URL from snapshot 20261225's directory (outside its metadata),
    to gain four days over snapshot 20261221: files outside the metadata are not a promise of
    openSUSE's, and the start kernel has to move at Tumbleweed's next kernel anyway.
- **The native job and the RPM build take snapshot 20261226**, the newest: `vm/distro-kernel.sh`
  installs 7.3.10-1.1 (three RPMs, SHA-256), the CI job becomes `Native Linux VM (Tumbleweed
  7.3.10-1)` with the cache key `distro-kernel-tumbleweed-7.3.10-1-default` (a new key, so the
  first CI run downloads from the history), and `scripts/build-rpms.sh`'s `TW_SNAPSHOT` moves to
  20261226. The job is not a required check (read with `gh api .../required_status_checks`:
  `Tools and sanitizers`, `Native Linux VM`, `Layer suite under KASAN/lockdep`), so its new name
  needs no change in the branch protection.
- The image digest `opensuse/tumbleweed@sha256:f04b7aa6…` stays: zypper in it takes its packages
  from the pinned snapshot.
- `scripts/check-pins.sh` gains one check, as journal 0367 added for Fedora: the Tumbleweed
  upgrade target of `make rpm-test` is `vm/distro-kernel.sh`'s release, from its snapshot,
  `scripts/build-rpms.sh` takes the same snapshot, and the files both scripts pin carry the same
  SHA-256. Negative runs: with `KREL` changed, and with one hash changed in
  `vm/rpm-test/guest.sh`, it printed `PIN MISMATCH` (both reverted).
- **ADR-0060's listing needs no change**: `7.3.*-*-default` takes `7.3.10-1-default` (each `*`
  is one or more digits); `scripts/supported-kernels` changes only in its comment.
- The 20261226 image was downloaded to the test host's cache (`~/tw7310/cache/`, checked against
  its `.sha256`), so that it can be the start image at Tumbleweed's next kernel after it leaves
  the mirrors, as the 20261221 image was kept on 2026-12-23. No pin names it yet.

## Changes

- `vm/distro-kernel.sh` (Tumbleweed: `KREL=7.3.10-1-default`, snapshot 20261226, three RPMs),
  `.github/workflows/ci.yml` (the matrix entry), `scripts/build-rpms.sh` (`TW_SNAPSHOT`),
  `vm/rpm-test/guest.sh` (`SNAP=20261221`, the upgrade to 7.3.10 and 7.3.10-kvmsmall),
  `vm/install-test/in-container.sh` (the Snapshot20261221 image and its SHA-256),
  `scripts/check-pins.sh` (the check above), `scripts/supported-kernels` (comment).
- Surfaces that name the tested Tumbleweed kernel (inventory `docs/public-surfaces.md`):
  `README.md`, `README.pt-BR.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/compatibility.md`,
  `docs/matrix-and-limits.md`, `docs/testing.md`, `docs/faq.md` (and `site/faq.html`, generated),
  `docs/when-not-to-use.md`, `docs/architecture-overview.md`, `docs/operations.md`,
  `docs/security-operations.md`, `docs/distribution-strategy.md`, `site/index.html`,
  `site/guide.html`. fstests `quick` on three lowers ran on 7.3.8-1-default only (journal 0360),
  and the pages that state it now say so. `docs/status.md`, `docs/status.pt-BR.md` and the
  generated status pages name no Tumbleweed release and are unchanged. ADR-0056 and ADR-0060
  keep their dated 7.3.8 as history.
- `docs/retired-claims.txt`: the old wordings of the 7.3.8 kernel as the tested one (each was
  checked to match the old text of `origin/main`).
- Journal 0367: a dated note that the re-pin happened here. `docs/references.md` §114 (§112 and
  §113 may be taken by other open branches), `CHANGELOG.md`, `docs/history/README.md`.

## Runs

Local (workstation): `sh -n` on the changed scripts; `sh scripts/check-pins.sh` `PINS_OK` (and
the two negatives above); `make lint` exit 0; `sh scripts/check-retired-claims.sh`
`RETIRED_CLAIMS_OK`; `python3 scripts/check-site.py .`, `sh scripts/check-matrix-page.sh` and
`python3 scripts/site-faq.py --check` pass; `git diff --check` clean. Nothing was installed on the
workstation.

On the test host (KVM), commit `c8b16f17` in a fresh clone `~/tw7310/src` from a git bundle, the
Snapshot20261221 image hard-linked from the cache of `~/drift0367`. One script
(`~/tw7310/run.sh`, log `~/tw7310/run.log`) queued both runs at 10:27:26 under the shared VM lock
(`flock ~/hostvm.lock`), each with `taskset -c 0-3` on `make`. `taskset` does not reach the
containers `dockerd` starts: the first container ran on CPUs 0-7 for about six minutes until
`docker update --cpuset-cpus 0-3` pinned it, and a watcher (`~/tw7310/pin.sh`, log
`~/tw7310/pin.log`) pinned the later ones at their start. Earlier journals' "under `taskset`"
likely had the same gap. Times are Brasília time, calendar time.

- `MOOB_VM_CPUS=2 MOOB_VM_MEM=3072 MOOB_DISTRO=tumbleweed make rpm-test`: **passed**, rc 0, 10:27:26
  to 10:41:58 (872 s; the guest's `ELAPSED: 668 s under KVM`), log `~/tw7310/rpm-tumbleweed.log`.
  The packages were built with snapshot 20261226's toolchain: `moobfs-dkms-0.8.0-1.noarch.rpm`
  SHA-256 `00e9e2a35699792d60d05eb817de17df6bf8d9c9ad57dae45bffba666dbb76be`,
  `moobfs-tools-0.8.0-1.x86_64.rpm` `c6ae219fa47172840c078f0a1846f1607a504c92a6fa2ce0c58169176d02dcdd`.
  Markers:
  `KERNEL_START: 7.3.9-1-default; the image booted 7.3.9-1-default`; `SECURE_BOOT: SecureBoot
  enabled`; `SELINUX: Enforcing, policy targeted, selinux-policy-targeted-20261215-1.1.noarch`;
  `LISTED_KERNEL_BUILT_AT_INSTALL`; `NOT_ENROLLED_REFUSED: ... Key was rejected by service`;
  `SIGNED_LOADED: ... version 0.8.0`; `AVC_load`, `AVC_shipped`, `AVC_rule`: 0 records;
  `ADMIN_STEP: systemctl enable dkms.service ... it was 'disabled'`;
  `KERNEL_UPGRADE_INSTALLED: 7.3.10-1-default, kernel-default-7.3.10-1.1.x86_64`;
  `KERNEL_UPGRADE_NOT_BUILT_AT_INSTALL: 7.3.10-1-default`; `KERNEL_UNLISTED_SKIPPED:
  7.3.10-1-kvmsmall installed with its headers, exit 0; dkms autoinstall --kernelver
  7.3.10-1-kvmsmall, dkms.service's command, exit 0; no module built for it`;
  `KERNEL_UPGRADE_BUILT: 7.3.10-1-default; dkms.service built and signed
  /usr/lib/modules/7.3.10-1-default/updates/moobfs_layer.ko.zst at the first boot of
  7.3.10-1-default`; `SIGNED_LOADED: 7.3.10-1-default`; `AVC_upgraded: 0 records`;
  `KERNEL_UPGRADED: 7.3.9-1-default to 7.3.10-1-default by the package manager`; `REMOVED`;
  `MOOBFS_RPM_PASS`. No `BUG:`, `WARNING:`, `Oops` or KASAN line in the log.
- `MOOB_VM_KVM=1 MOOB_DISTRO_KERNEL=tumbleweed make vm-test` (what the CI job runs, under KVM
  here instead of TCG): **passed**, rc 0, 10:43:13 to 11:13:28 (1815 s), log
  `~/tw7310/vm-tumbleweed.log`, console kept as `~/tw7310/vm-console.log`.
  `vm/distro-kernel.sh` installed the three pinned 7.3.10-1.1 RPMs (each checked against its
  SHA-256) and built the layer with snapshot 20261226's `gcc-16-1.2`, the kernel's own compiler
  being `gcc (SUSE Linux) 16.2.1 20261106`. `MOOBFS_LAYER_PASS` (ext4, btrfs and XFS) and
  `MOOBFS_ACCEPTANCE_PASS`, 351 `_PASS` lines (350 on 7.3.8, journal 0360). Skipped as on 7.3.8:
  the M1 module (`MOOBFS_VM_SKIPPED`, not built for 7.x), `stall` and `fuseflush` (no
  `/dev/fuse`), `pylib` (no `python3` in the guest). No `_FAIL`; the only lines matching `BUG:`,
  `WARNING:`, `Oops` or `KASAN` are the two skip messages that name the KASAN harness.
- No negative VM round: the change moves pins and adds no code path; journal 0360's negative
  (`AUTOINSTALL="no"`) still stands for what the upgrade phase can detect.

## Limitations and expiry

- Tumbleweed's `make rpm-test` still runs only on a host whose cache holds the Snapshot20261221
  image; nobody can download it any more. Its phase `p` needs history snapshot 20261221, which
  goes about **2027-01-15**; its upgrade needs snapshot 20261226, about **2027-01-20**. The
  native job and the RPM build need snapshot 20261226 (about 2027-01-20); after that the native
  job depends on the Actions cache (an entry not read for seven days is evicted).
- The dates are estimates from the history's window today (about 25 days), not openSUSE's
  promise.
- fstests `quick` was not run on 7.3.10 (journal 0360 ran it on 7.3.8); the CI job's first run on
  GitHub is the pull request of this branch.

## Next step

The maintainer's review and sign-off, the push and the pull request (its CI runs the new
Tumbleweed job). At Tumbleweed's next kernel: if a 7.3, the start moves to the cached
Snapshot20261226 image (7.3.10) and the target to that kernel; if a 7.4, the ADR-0060 decision
on listing 7.4. If nothing changes by about 2027-01-10, the pins must move again before
snapshot 20261221 goes.
