# 0360 — Arch Linux, Fedora 45 and openSUSE Tumbleweed on 7.3 join the matrix (ADR-0060); ADR-0056 and ADR-0057 accepted

Started: 2026-12-19, 06:37 Brasília time. Ended: 2026-12-21, 12:20 Brasília time (the test host
was down from about 14:20 on 2026-12-19 to 06:02 on 2026-12-21). Status: **implemented and
validated locally** on branch `claudiofp/b57-matrix`, not pushed. Written by Claude Code (an AI assistant, a subagent of the
coordinating session) for the maintainer. Effort recorded: calendar time. Estimated effort: M
(ADR-0060).

## Goal

The maintainer decided on 2026-12-19:

1. ADR-0056 (RPM packages) and ADR-0057 (Arch packages) are accepted; their publication on
   COPR, OBS and the AUR is a later step, because it needs the maintainer's accounts.
2. Three rows join the matrix, each meeting `docs/compatibility.md` rule 3: Arch's `linux` 7.3
   (`7.3.*-arch1-*`), Fedora 45's `updates` 7.3 (`7.3.*-*.fc45`) and Tumbleweed's default 7.3
   (`7.3.*-*-default`).
3. No change to `layer/`, `include/`, the UAPI or the on-disk conventions; no port to Arch's
   `linux-lts` (6.18) or to openSUSE Leap 16.0. A distribution kernel that does not build or pass
   with the unchanged layer stops the work and is reported.

This branch is `main` plus the four commits of the RPM and Arch branches (journals 0355 and
0356), whose merge conflicts were resolved here.

## Decisions

- [ADR-0060](../decisions/0060-rolling-distributions-7-3-series.md), accepted: the three entries
  are `7.3.*-arch1-*`, `7.3.*-*.fc45.x86_64` and `7.3.*-*-default`. Fedora's `uname -r` carries
  the architecture (`7.3.9-300.fc45.x86_64`), so the maintainer's `7.3.*-*.fc45` gets the
  `.x86_64` suffix; with it, the `+debug` kernels and other architectures stay out.
- An entry may hold several `*`, each one or more digits, the maximal run at its place; a `*`
  may not be followed by a digit or another `*` (`scripts/check-matrix-page.sh`). The three
  packages already turned each `*` into `[0-9]+`; `scripts/install.sh` and `tools/workspace.h`
  handled one `*` only and were generalized. Ubuntu's entry reads as before.
- Rule 3 per row, read from `docs/compatibility.md` and its precedents:
  - *CI*: a native VM job per row on the distribution's own kernel. A distribution's own user
    space is not needed for the suite; the kernel is installed from the pinned packages in the
    distribution's own image, where the layer is built with the distribution's compiler (as DKMS
    does), and the guest is staged in the Ubuntu 26.04 image of `vm/run.sh`.
  - *KASAN*: ADR-0049 item 2 lets the upstream 7.3 legs (7.3.3, 7.3.4) stand for every
    distribution kernel of the series. No new KASAN run.
  - *fstests*: rule 3 records one `quick` run per lower for the kernel added, and journals 0275,
    0281 and 0287 ran them on the release added. The upstream 7.3 runs are therefore not counted;
    nine new runs, each on the distribution's own build.
  - *weekly drift*: as `ubuntu-drift.yml` for ADR-0036's series.
- Pinned releases, the newest of each distribution on 2026-12-19: Arch `linux` 7.3.9.arch1-1
  (Arch Linux Archive, day 2026/12/18), Fedora `kernel` 7.3.9-300.fc45 (Koji; marked stable for
  Fedora 45 in Bodhi on 2026-12-16; the RPMs on Koji are unsigned, so `rpm` is told to check the
  digest only and the SHA-256 pins stand in for the signature), Tumbleweed `kernel-default`
  7.3.8-1.1 (history snapshot 20261216).
- `make rpm-test` drops its `TEST_OVERRIDE` path: with the rows listed, the package's own install
  must build the module (`LISTED_KERNEL_BUILT_AT_INSTALL`). `make arch-test` keeps it,
  conditionally: its packages come from the PKGBUILD's tag `v0.7.0-experimental`, whose list has
  no Arch entry; it expects the hook's build when the installed list names the guest kernel.
- References renumbered at integration: `§TBD-arch` became §101 and `§TBD-rpm` §102, with every
  pointer (ADR-0056, ADR-0057, journals 0355 and 0356); this journal's sources are §103. §96 to
  §99 are on `main` (journals 0359, 0354, 0361 and 0357); §100 is the C tool's scoped query
  (journal 0362, pull request 248), so the numbers move down by one if this branch is merged
  before it.
- Rebased on 2026-12-21 onto `main` with the file-manager integrations (pull request 247). Both
  branches had added a way to size the guest of `vm/install-test/`: `MOOB_SMP` and `MOOB_MEM`
  there, `MOOB_VM_CPUS` and `MOOB_VM_MEM` here (the names `vm/arch-test/` uses). The guest now
  takes `MOOB_VM_CPUS`/`MOOB_VM_MEM`, falling back to `MOOB_SMP`/`MOOB_MEM` and then to 4 and
  4096, so both spellings work; the `.PHONY` line, duplicated by the merges, is one line again,
  and an `RPM` pass line of the pre-ADR-0060 test that the merge had brought back is gone.
  Validated on 2026-12-21 on the test host with the rebased tree at `9128df9a` (a clone from a
  bundle, image cache hardlinked): `MOOB_VM_CPUS=2 MOOB_VM_MEM=3072 MOOB_DISTRO=tumbleweed make
  rpm-test`, 13:41 to 13:50 Brasília time, rc 0, `MOOBFS_RPM_PASS`, ELAPSED 381 s under KVM;
  `MOOB_SMP=2 MOOB_MEM=3072 make fm-vm-test`, 13:50 to 14:15, rc 0, `MOOBFS_FM_PASS`, ELAPSED
  1471 s under KVM. The running `qemu` was sampled with `ps` in both runs and showed `-smp 2 -m
  3072`, so both spellings reach the guest. A first attempt at 12:41 failed before any VM
  started, because the image cache of that clone was a symlink outside Docker's bind mount
  (`mkdir: cannot create directory 'build/install-test': File exists`): a setup error of the
  coordinating session, not of the scripts.

## Evidence

All runs on the Mac mini test host (Debian 13, KVM), one VM at a time under the host's lock, 2
vCPUs, from a copy of this branch with its then uncommitted changes (tree `2fbf3427` on the
host). That tree predates E14 (pull request 245) and the later merges: the runs tested the
layer before the scoped query. The branch was rebased afterwards on `main`, so the pull
request's CI job `native_distro_73` runs the suite on the three kernels with E14; the fstests
and package runs were not repeated on the rebased tree. Kernels: `7.3.9-arch1-1`, `7.3.9-300.fc45.x86_64` and
`7.3.8-1-default`, installed from the pinned packages. Times are Brasília time.

- **Native suite** (`MOOB_DISTRO_KERNEL`, the full `vm/run.sh` suite on the distribution's
  kernel and build), 2026-12-19: Arch 08:06 to 08:29, Fedora 45 09:13 to 09:33, Tumbleweed
  09:42 to 10:05, each rc 0 with `MOOBFS_LAYER_PASS` and `MOOBFS_ACCEPTANCE_PASS` (352, 350 and
  350 `_PASS` lines). Skipped as on other kernels outside the KASAN harness: `pylib` (no
  `python3` in the guest), `stall` on Fedora and Tumbleweed (no `/dev/fuse`), and the M1 module
  (`MOOBFS_VM_SKIPPED`, not built for 7.x). The consoles have no `BUG:`, `WARNING:`, `Oops` or
  KASAN report.
- **fstests `quick`** (`vm/fstests-ubuntu.sh` with `MOOB_DISTRO_KERNEL`, 2 vCPUs, 3 GiB), nine
  runs, every one rc 0, `0 fail`, no kernel diagnostic in the console:

  | Kernel | ext4 | btrfs | XFS |
  |---|---|---|---|
  | Arch 7.3.9 | 187 pass | 280 pass | 308 pass |
  | Fedora 45 7.3.9 | 187 pass | 280 pass | 308 pass |
  | Tumbleweed 7.3.8 | 187 pass | 280 pass | 308 pass |

  The other tests of the group were `notrun` (443, 349 and 322), as on the upstream runs. Arch
  and Fedora's ext4 and btrfs ran on 2026-12-19 from 10:05; the host's restart cut Fedora's XFS
  run, which ran again on 2026-12-21 06:14 to 07:41, followed by Tumbleweed's three (07:51 to
  12:02).
- **Packages**: `make rpm-test MOOB_DISTRO=fedora45` (661 s) and `tumbleweed` (352 s) on
  2026-12-19 under Secure Boot and SELinux enforcing: `MOOBFS_RPM_PASS` with
  `LISTED_KERNEL_BUILT_AT_INSTALL` (the package's own install built and signed the module,
  nothing overridden). `make arch-test` on 2026-12-21, 12:05 to 12:10 (201 s):
  `MOOBFS_ARCH_PASS` with `ARCH_UNLISTED_SKIPPED`, as expected while the PKGBUILD's tag predates
  the Arch row. Its first two attempts failed before the guest started: the host's copy lacked
  the tag `v0.7.0-experimental` (2026-12-19; the tag was fetched into it), then `curl` failed
  with an HTTP/2 stream error while downloading (2026-12-21; the rerun passed).
- **Weekly drift build** (`distro-drift.yml`'s script, run by hand on 2026-12-19):
  `DISTRO_DRIFT_PASS` against each distribution's newest kernel (the same three releases).

Not run: the new CI job `native_distro_73` and `distro-drift.yml` on GitHub (they run when the
pull request opens); KASAN on the distribution kernels (ADR-0049 item 2: the upstream 7.3 legs
stand for them); the packages' publication.

## Limitations

- The fstests runs and the native suite tested the module with two vCPUs per guest.
- Arch's `linux-lts` (6.18) and openSUSE Leap 16.0 stay unsupported.
- The Arch package test exercises the unlisted path until a tag carries the Arch row.

## Next step

Open the pull request; then publish the packages on COPR, OBS and the AUR when the maintainer's
accounts exist.
