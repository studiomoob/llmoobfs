# 0360 — Arch Linux, Fedora 45 and openSUSE Tumbleweed on 7.3 join the matrix (ADR-0060); ADR-0056 and ADR-0057 accepted

Started: 2026-12-19, 06:37 Brasília time. Ended: 2026-12-21, 12:20 Brasília time (the test host
was down from about 14:20 on 2026-12-19 to 06:02 on 2026-12-21); the kernel-upgrade step,
2026-12-21 13:55 to 17:20. Status: **implemented and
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
  before it. *Note, 2026-12-21:* pull request 248 entered `main` first (`192201eb`), so §101 to
  §103 stand.
- Rebased again on 2026-12-21 onto `main` at `4a01a26f` (pull requests 248, 249 and 250: E14's C
  tool, the surfaces and the access table, the module version `0.8.0` and the scoped syzkaller
  calls). Conflicts were only in documents and `scripts/site-journey.py`; the latter keeps both
  milestones in date order, and the journey pages were regenerated from it. The changed lines of
  every non-document file are the same before and after the rebase; two duplicate lines it left
  in the journal index are removed. The VM evidence above was run on the trees named there, not
  on this rebased tree; the branch's CI runs the suite on it.
- Found on 2026-12-21 while preparing the release commit (journal 0365): `main` carries
  `MODULE_VERSION("0.8.0")` since pull request 250, and `scripts/build-rpms.sh` refuses a spec
  whose `Version` differs from the revision's module version, so `make rpm-test` on the rebased
  tree stopped at that check. The CI does not build the RPMs, so it would not have shown it.
  `packaging/rpm/moobfs.spec` goes to `0.8.0` with a changelog entry, and `vm/rpm-test/guest.sh`
  expects `0.8.0`. The Arch recipe stays at `0.7.0`: it builds the published release tarball,
  pinned by SHA-256, and moves after the tag (ADR-0057 decision 5).
  Run on the test host on 2026-12-21 with this change (`692cb56e`, `build-rpms: HEAD
  (692cb56ebb2a), version 0.8.0`), under the VM lock, guest at 2 vCPUs and 3 GiB, on host CPUs
  0-3: `MOOB_DISTRO=tumbleweed make rpm-test` 17:53 to 18:06 Brasília time, ELAPSED 652 s,
  `MOOBFS_RPM_PASS` with the kernel upgrade and the administrator's step; `MOOB_DISTRO=fedora45
  make rpm-test` 18:06 to 18:27, ELAPSED 1189 s, `MOOBFS_RPM_PASS` with the kernel upgrade.
- The Lint job of pull request 251 failed on 2026-12-21 on one ShellCheck style warning, SC2002
  (useless `cat`), in the new upgrade phase of `vm/arch-test/guest.sh`; the local ShellCheck
  0.11.0 did not report it. The line reads the DKMS build log with `tail -n 40 <file>` directly,
  with `|| true` so that, under `set -eu`, a missing log still reaches `fail "dkms install"`
  as the pipeline did. `make lint` passes locally; the change touches only the diagnostic output
  of a failure path, so the Arch run was not repeated.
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

## Kernel upgrade with DKMS on the three rows (ADR-0049 item 4), 2026-12-21

Started 13:55, ended 17:20 Brasília time (calendar time; the test host was shared, and the first
run waited about 50 minutes for its lock). Written by Claude Code (an AI assistant, a subagent of
the coordinating session). The maintainer decided on 2026-12-21 that this branch merges before
the stage-3 tag, with the RPM and Arch packages tested but not published; this step adds item 4
to `make rpm-test` and `make arch-test`, as journal 0325 did for `make package-test`.

### Design

- One start kernel, one newer listed kernel of the same series and one kernel the list does not
  name, each installed with its headers by the distribution's package manager from pinned
  packages (SHA-256 in the guest scripts, sources in `docs/references.md` §103):

  | Row | Start | Listed target | Unlisted kernel |
  | --- | --- | --- | --- |
  | Fedora 45 | `7.3.9-300.fc45.x86_64` (phase `p`, from `updates`) | `7.3.10-300.fc45.x86_64`, Koji build `kernel-7.3.10-300.fc45` (`kernel`, `-core`, `-modules`, `-modules-core`, `-devel`; not yet in `updates` on 2026-12-21) | `7.3.10-300.fc45.x86_64+debug` (`kernel-debug-core`, `-debug-modules-core`, `-debug-devel`) |
  | Tumbleweed | the image's `7.3.8-1-default` | `7.3.9-1-default`, history snapshot 20261218 (`kernel-default`, `kernel-default-devel`, `kernel-devel`) | `7.3.9-1-kvmsmall` (`kernel-kvmsmall`, `-devel`) |
  | Arch | the image's `7.3.8-arch1-1` | `7.3.9-arch1-1`, Arch Linux Archive (`linux`, `linux-headers`; the pin of `vm/distro-kernel.sh`) | `7.3.9-zen1-1-zen` (`linux-zen`, `linux-zen-headers`) |

  The unlisted kernel is another flavour of the same build, so DKMS's only reason to skip it is
  `BUILD_EXCLUSIVE_KERNEL`; the test checks that its headers are installed and that the installed
  `dkms.conf` names the target and not it.
- `make rpm-test` now has phases `p 0 1 2`. Phase 1 ends with the upgrade: no build for the
  target before it; after the install, a build that is installed under the target's tree, equal
  to DKMS's copy, signed by DKMS's key and with the target's `vermagic` (`KERNEL_UPGRADE_BUILT`),
  or, on Tumbleweed only, `KERNEL_UPGRADE_NOT_BUILT_AT_INSTALL` and the same check after the
  reboot with `dkms.service`'s journal as the builder; nothing built for the unlisted kernel
  (`KERNEL_UNLISTED_SKIPPED`; on Tumbleweed, where its install runs no DKMS step, also after
  `dkms autoinstall --kernelver` for it, the command `dkms.service` runs at boot); GRUB's default
  set to the target. Phase 2 boots it under Secure Boot and SELinux, loads the module, mounts the
  layer with `moobfs_layer.cil` and passes a typed attribute (`KERNEL_UPGRADED`); the removal moved
  there and now checks that no module is left for any kernel.
- `make arch-test` now has phases 0 and 1. Phase 0 ends with `pacman -U` of the target and then
  of `linux-zen`; the pacman output must show the hook's `dkms install ... -k 7.3.9-arch1-1`.
  The guest is rebooted (GRUB boots `/boot/vmlinuz-linux`, now the target), and phase 1 loads the
  hook's build, runs the query over the data written before the upgrade and removes the packages.
- Arch's test-only override (`TEST_OVERRIDE`, needed while the PKGBUILD's tag predates the Arch
  row) now adds the Arch row of this revision's `scripts/supported-kernels` (copied into the
  guest) with the PKGBUILD's transformation, `7\.3\.[0-9]+-arch1-[0-9]+`, instead of the running
  release alone. With the release alone the hook would skip the target. What the upgrade step
  proves on Arch is therefore the behaviour of Arch's hook under the `dkms.conf` the next tag will
  carry, not the published `v0.7.0-experimental` package as it is; once a tag carries the row the
  override is not taken and nothing changes in the test.
- Negative rounds as in journal 0325, each an uncommitted edit of the guest script on the host,
  reverted after its run. Fedora: `AUTOINSTALL="no"` in the installed `dkms.conf` before the
  upgrade (DKMS's `kernel_postinst` builds only modules with `AUTOINSTALL`). Arch: Arch's hook does
  not read `AUTOINSTALL` (its `hook.sh` checks only `BUILD_EXCLUSIVE_KERNEL`, headers and the
  modules tree), so the round masks `70-dkms-install.hook` with a link to `/dev/null` in
  `/etc/pacman.d/hooks`, as `alpm-hooks(5)` documents.

Alternatives not taken: a host-side cache of the kernel packages (the guest downloads them, as
phase `p` already does; Koji and the Archive keep their files, the Tumbleweed snapshot expires in
about three weeks); the newest kernel of the day as the unlisted one, as on Debian (each of these
distributions' newest kernel on 2026-12-21 was listed: a 7.3 of the same row).

### Runs

On the test host, under its lock, 2 vCPUs, 3 GiB, tree `304aa83a` then `67989e71` (Arch path fix)
and `b1654307` (marker wording), times Brasília time:

| Run | Time | Result |
| --- | --- | --- |
| `make arch-test` | 14:06 to 15:01 (most of it waiting for the lock) | `MOOBFS_ARCH_FAIL: modinfo -k 7.3.9-arch1-1 finds /lib/modules/7.3.9-arch1-1/updates/dkms/moobfs_layer.ko.zst, not the DKMS module`: the hook had built it (`==> dkms install --no-depmod moobfs/0.7.0 -k 7.3.9-arch1-1`); the test accepted only `/usr/lib/modules`, and `/lib` is a link to it. Fixed in the test |
| `make rpm-test MOOB_DISTRO=fedora45` | 15:01 to 15:22, 1169 s | `MOOBFS_RPM_PASS`; `KERNEL_UPGRADE_BUILT: 7.3.10-300.fc45.x86_64 installed by the package manager; dkms built and signed /lib/modules/7.3.10-300.fc45.x86_64/extra/moobfs_layer.ko.xz during that install (the kernel-install plugin)`; `KERNEL_UNLISTED_SKIPPED: 7.3.10-300.fc45.x86_64+debug installed with its headers, exit 0; its install ran the kernel-install plugin; no module built for it`; `SIGNED_LOADED: 7.3.10-300.fc45.x86_64`; `KERNEL_UPGRADED: 7.3.9-300.fc45.x86_64 to 7.3.10-300.fc45.x86_64` |
| `make arch-test`, again | ends 15:30, 405 s | `MOOBFS_ARCH_PASS`; `TEST_OVERRIDE: the Arch row '7\.3\.[0-9]+-arch1-[0-9]+' ...`; `KERNEL_UPGRADE_BUILT: pacman upgraded linux 7.3.8.arch1-1 to 7.3.9.arch1-1; the dkms hook built /lib/modules/7.3.9-arch1-1/updates/dkms/moobfs_layer.ko.zst for 7.3.9-arch1-1 in that transaction`; `KERNEL_UNLISTED_SKIPPED: 7.3.9-zen1-1-zen installed by pacman with its headers, exit 0; the dkms hook built nothing for it`; `KERNEL_UPGRADED: 7.3.8-arch1-1 to 7.3.9-arch1-1 by pacman` |
| `make rpm-test MOOB_DISTRO=tumbleweed` | 15:22 to 15:43 | `MOOBFS_RPM_FAIL: dkms status for 7.3.9-1-default: moobfs/0.7.0, 7.3.8-1-default, x86_64: installed` in phase 2, after `KERNEL_UPGRADE_INSTALLED: 7.3.9-1-default, ...; dkms.service disabled`, `KERNEL_UPGRADE_NOT_BUILT_AT_INSTALL` and `KERNEL_UNLISTED_SKIPPED: 7.3.9-1-kvmsmall ...; dkms autoinstall --kernelver 7.3.9-1-kvmsmall, dkms.service's command, exit 0`. The guest booted 7.3.9-1-default; nothing had built the module for it (finding below) |
| Tumbleweed, diagnostic: `systemctl enable dkms.service` at the start of the upgrade | 15:44 to 15:56, 622 s | `MOOBFS_RPM_PASS`; `KERNEL_UPGRADE_BUILT: 7.3.9-1-default; dkms.service built and signed /usr/lib/modules/7.3.9-1-default/updates/moobfs_layer.ko.zst at the first boot of 7.3.9-1-default` (its journal: "Autoinstall of module moobfs/0.7.0 for kernel 7.3.9-1-default", signed with `/var/lib/dkms/mok.key`); `SIGNED_LOADED: 7.3.9-1-default`; `KERNEL_UPGRADED`. Not the test as committed |
| Fedora, negative (`AUTOINSTALL="no"`) | 15:56 to 16:09 | `MOOBFS_RPM_FAIL: no build for 7.3.10-300.fc45.x86_64 after its install: moobfs/0.7.0, 7.3.9-300.fc45.x86_64, x86_64: installed` (phase 1) |
| Arch, negative (`70-dkms-install.hook` masked) | 16:09 to 16:14 | `MOOBFS_ARCH_FAIL: the dkms hook did not run dkms install for 7.3.9-arch1-1` (phase 0) |

The `MOOBFS_RPM_PASS` of Fedora above also covers the unchanged phases 0 and 1 (Secure Boot,
`LISTED_KERNEL_BUILT_AT_INSTALL`, SELinux with and without the rule).

### Finding: on Tumbleweed nothing rebuilds the module after a kernel upgrade

openSUSE's `dkms` 3.4.5 installs a `kernel-install` plugin (`/usr/lib/kernel/install.d/40-dkms.install`,
`dkms kernel_postinst`) and `dkms.service` (`dkms autoinstall --kernelver %v` at boot). Read in
`suse-module-tools-scriptlets` 16.1.7 of snapshot 20261216: on a GRUB system the kernel's
`rpm-post` runs `weak-modules2`, dracut and `update-bootloader`, not `kernel-install` (only the
`sdbootutil` path uses its own tool), so the plugin is never called; and on the cloud image
`dkms.service` is disabled (`systemctl is-enabled`: `disabled`). A user who upgrades the kernel
boots a listed kernel without the module, as the failing run shows; with `dkms.service` enabled
the module is built and signed at the first boot of the new kernel, as the diagnostic run shows.
Nothing in `layer/` or in the module is involved.

**Decision (maintainer, 2026-12-21).** The RPM package does not enable `dkms.service` on openSUSE
(no `%post` enable, no preset file). `docs/operations.md` tells the administrator, on openSUSE with
GRUB, to enable `dkms.service` or to run `dkms autoinstall` for the new release before rebooting;
`make rpm-test`, on the Tumbleweed row only, does that documented step (`systemctl enable
dkms.service`) before the upgrade, marked `ADMIN_STEP` in the guest script and its output as the
administrator's step, not the package's; every surface that says DKMS rebuilds the module on a
kernel upgrade carries the Tumbleweed caveat.

Reason, from openSUSE's own packages (snapshot 20261216, read on 2026-12-21; `docs/references.md`
§103): a package's services are enabled at install only through `%service_add_post`
(`systemd-rpm-macros` 26), which calls `systemd-update-helper install-system-units`, that is
`systemctl preset`; the distribution's presets decide, and `systemd-presets-common-SUSE` 15 ends
with `99-default-disable.preset`, `disable *`, while neither its `95-default-SUSE.preset` nor
`systemd-presets-branding-openSUSE`'s `90-default-openSUSE.preset` names `dkms.service`.
openSUSE's own `dkms` package follows that path (its `%post` is `%service_add_post
dkms.service`), so `dkms.service` stays disabled. A package of ours that enabled it would bypass
the distribution's preset policy. The openSUSE wiki pages on this policy
(`openSUSE:Systemd_packaging_guidelines`, the URL `systemd-rpm-macros` names as its home, and
`openSUSE:Packaging_Conventions_RPM_Macros`) answer automated requests with a proof-of-work
challenge and could not be read; the packages above are the primary source used. Nothing found
says otherwise.

Runs after the decision, tree `1c36e53e`, same host and sizes:

| Run | Time | Result |
| --- | --- | --- |
| `make rpm-test MOOB_DISTRO=tumbleweed` | 16:41 to 16:53, 644 s | `MOOBFS_RPM_PASS`; `ADMIN_STEP: systemctl enable dkms.service, the documented administrator step on openSUSE (docs/operations.md), not done by the package; it was 'disabled'`; `KERNEL_UPGRADE_NOT_BUILT_AT_INSTALL: 7.3.9-1-default`; `KERNEL_UNLISTED_SKIPPED: 7.3.9-1-kvmsmall installed with its headers, exit 0; dkms autoinstall --kernelver 7.3.9-1-kvmsmall, dkms.service's command, exit 0`; `KERNEL_UPGRADE_BUILT: 7.3.9-1-default; dkms.service built and signed /usr/lib/modules/7.3.9-1-default/updates/moobfs_layer.ko.zst at the first boot of 7.3.9-1-default` (journal: "Autoinstall of module moobfs/0.7.0 for kernel 7.3.9-1-default", signed with `/var/lib/dkms/mok.key`); `SIGNED_LOADED: 7.3.9-1-default`; `KERNEL_UPGRADED: 7.3.8-1-default to 7.3.9-1-default` |
| Tumbleweed, negative: `AUTOINSTALL="no"` in the installed `dkms.conf` before the upgrade (uncommitted, reverted) | 16:53 to 17:06 | `MOOBFS_RPM_FAIL: dkms status for 7.3.9-1-default: moobfs/0.7.0, 7.3.8-1-default, x86_64: installed` (phase 2) |

The negative round keeps the administrator's step and removes what it relies on: `dkms.service`
runs `dkms autoinstall`, which builds only modules with `AUTOINSTALL="yes"`, so the round shows
that the build checked in phase 2 is `dkms.service`'s autoinstall of the package's tree. The
other way to make it fail, `dkms.service` left disabled, is the run of 15:22 above.

The unlisted half on Tumbleweed is weaker than on the others: its install runs no DKMS step, so
the check is `dkms autoinstall --kernelver 7.3.9-1-kvmsmall` run by hand (exit 0, nothing built),
not a boot of that kernel.

### Changes

- `vm/rpm-test/guest.sh`: the administrator's step on Tumbleweed (`ADMIN_STEP`), pins, `built_for()`, `fetch_pinned()`, `boot_default()`,
  `kernel_upgrade()`, `phase2()`, `remove_all()`; `curl` added to Tumbleweed's phase `p`.
- `vm/install-test/in-container.sh`: `MOOB_TEST=rpm` has phases `p 0 1 2`; its pass line.
- `vm/arch-test/guest.sh`, `vm/arch-test/in-container.sh`: the override takes the Arch row, the
  upgrade at the end of phase 0, the reboot and phase 1; `scripts/supported-kernels` copied in.
- ADR-0060 (dated note on its item-4 sentence), ADR-0057 (dated note on decision 4), ADR-0056
  (dated note: the package does not enable `dkms.service`),
  `docs/testing.md`, `docs/operations.md`, `docs/when-not-to-use.md`,
  `docs/distribution-strategy.md` §8, `CHANGELOG.md`, `docs/references.md` §103,
  `docs/retired-claims.txt`.

### Limits

- In VMs, one upgrade per row, within the 7.3 series, two vCPUs.
- Arch: under the test-only override, and without Secure Boot (the Arch test boots with BIOS).
- Fedora's target is a Koji build not yet in `updates`; the Tumbleweed target's snapshot expires
  from `download.opensuse.org` in about three weeks, as phase `p`'s already does.
- No negative round for the unlisted check (a listed flavour); journal 0325 ran none either.
- On Tumbleweed the module for the new kernel exists only after its first boot (dkms.service),
  and only once the administrator has enabled the service; a host where it is not enabled boots
  the new kernel without the module.

### Next step

None for item 4 on these rows: it is met on Fedora 45 and Arch and, with the documented
administrator step, on Tumbleweed. The Arch step leaves its test-only override once a tag carries
the Arch row.

## Limitations

- The fstests runs and the native suite tested the module with two vCPUs per guest.
- Arch's `linux-lts` (6.18) and openSUSE Leap 16.0 stay unsupported.
- The Arch package test exercises the unlisted path until a tag carries the Arch row.

## Next step

Open the pull request; then publish the packages on COPR, OBS and the AUR when the maintainer's
accounts exist.
