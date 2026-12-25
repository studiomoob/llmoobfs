# ADR-0056 — RPM packages for Fedora and openSUSE: DKMS on both, built in pinned containers, published later through COPR and OBS

Date: 2026-12-18. Status: **accepted** by the maintainer on 2026-12-19 (journal
[0360](../history/0360-matrix-arch-fedora-tumbleweed.md)); proposed on 2026-12-18 (journal 0355).
*Note, 2026-12-19:* publication on COPR and OBS (decision 8) stays a later step, because it needs
the maintainer's accounts. Decision 3's series rule was taken by
[ADR-0060](0060-rolling-distributions-7-3-series.md): Fedora 45's `7.3.*-*.fc45.x86_64` and
Tumbleweed's `7.3.*-*-default` are in `scripts/supported-kernels`, so DKMS builds there, and
`make rpm-test` no longer overrides `BUILD_EXCLUSIVE_KERNEL`. The text below is kept as proposed.
Estimated effort: M (one to three days)
for the packaging, the reproducible build and the VM test of this step; L (a week or more) until a
Fedora or openSUSE kernel is in the matrix and the packages are on COPR and OBS, because that needs
the evidence of `docs/compatibility.md` rule 3 for each kernel and the maintainer's accounts. These
are estimates, not labor time.

User space and packaging only, as ADR-0028: nothing under `layer/`, the UAPI (`include/`) or the
on-disk format changes. Builds on [ADR-0028](0028-dkms-and-debian-packages.md) (DKMS, the host's
own MOK), [ADR-0041](0041-signed-apt-repository-on-pages.md) and
[ADR-0055](0055-apt-index-signed-at-deploy.md) (the apt repository and its key), and
[ADR-0049](0049-stage-3-criteria-defined.md) item 3, which it does not change.

## Context

- The project ships `.deb` packages only: `moobfs-dkms` and `moobfs-tools`, built from a tag in a
  pinned container with the Debian archive pinned to a snapshot (`scripts/apt-debs.sh`), and
  published in a signed apt repository (ADR-0041, ADR-0055).
- ADR-0049 item 3 keeps `.rpm` out of stage 3's deliverables until an RPM distribution enters the
  matrix. `docs/distribution-strategy.md` §9 proposed `packaging/rpm/moobfs.spec`.
- On 2026-12-18 the maintainer decided to add RPM, Arch and openSUSE packaging, aiming later at
  each distribution's own channels (Fedora COPR, openSUSE OBS), to reach users and contributors.
- The kernels those distributions run, read from their mirrors on 2026-12-18:

  | Distribution | Kernel of the release or image | Kernel of the updates | Builds? (`layer/moobl_compat.h`) |
  | --- | --- | --- | --- |
  | Fedora 45 | `7.2.11-300.fc45` (release repository, cloud image 45-1.4) | `7.3.9-300.fc45` | 7.2: no (`#error`); 7.3: yes |
  | Fedora 44 | `6.19.10-300.fc44` | `7.3.9-200.fc44` | 6.19: no (`#error`); 7.3: yes |
  | openSUSE Tumbleweed | `7.3.8-1-default` (snapshot 20261216) | rolling | yes |
  | openSUSE Leap 16.0 | `6.12.0-160000.42-default` (SUSE's 6.12) | same base | no: `backing_file_open()` takes a `struct path *` there (journal 0355) |

  None of these releases is in `scripts/supported-kernels`, so DKMS refuses them today
  (`BUILD_EXCLUSIVE_KERNEL`, exit 77), as it refuses any unlisted Debian or Ubuntu release.
- Prior art inspected (`docs/references.md`, §102):
  - **DKMS** is in Fedora's own repositories (`dkms` 3.4.3 in Fedora 45's release repository,
    3.5.1 in its updates) and in openSUSE's (`dkms` 3.4.5 in Tumbleweed's OSS, 3.1.7 from the
    backports in Leap 16.0's OSS). Fedora's `dkms` requires `kernel-devel-matched`, ships
    `/usr/lib/dkms/common.postinst` (the same script Debian's `dh_dkms` calls) and a
    `kernel-install` hook that builds for each new kernel, and signs with
    `/var/lib/dkms/mok.key` as on Debian. Upstream `zfs-dkms.spec` (OpenZFS) is the reference
    RPM spec: `dkms add --rpm_safe_upgrade` in `%post`, `dkms remove --all --rpm_safe_upgrade`
    in `%preun`.
  - **akmods and kmodtool** (RPM Fusion): the spec expands `kmodtool` into a `kmod-<name>`
    package per kernel, or an `akmod-<name>` source package that `akmods` rebuilds into a kernel
    RPM on the user's host at boot or on kernel install, signed with a key `kmodgenca` makes on
    the host (RPM Fusion's `v4l2loopback-kmod.spec`). It needs RPM Fusion's `akmods` and
    `kmodtool`, which Fedora does not ship.
  - **KMP** (openSUSE and SUSE, `%kernel_module_package`): OBS builds the module for each kernel
    flavour at package build time and ships it as `<name>-kmp-<flavour>`; on SUSE products OBS
    signs the modules with the project's certificate (`# needssslcertforbuild`, `-c
    %_sourcedir/_projectcert.crt`) and a `-ueficert` package carries that certificate for MOK
    enrolment (openSUSE Factory's `v4l2loopback.spec`). It ships prebuilt modules for kernels
    the project has not tested.

## Decision

1. **DKMS on both distributions, with the same two packages as Debian.** One spec,
   `packaging/rpm/moobfs.spec`, builds `moobfs-dkms` (noarch: the layer's sources under
   `/usr/src/moobfs-<version>/`, in the repository's layout) and `moobfs-tools` (x86_64: the
   four tools, their manual pages and `/usr/share/moobfs/supported-kernels`) on Fedora and
   openSUSE. Its `dkms.conf` is `packaging/debian/moobfs-dkms.dkms.in` of the same source with
   `BUILD_EXCLUSIVE_KERNEL` written from the same `scripts/supported-kernels` by the same
   transformation as `debian/rules`, so the `.deb` and the `.rpm` cannot disagree on the kernels
   DKMS builds for. `%pre` refuses a `make install` copy as the Debian `preinst` does
   (ADR-0028 item 4); `%post` runs `dkms add --rpm_safe_upgrade` and DKMS's own
   `common.postinst`, as `dh_dkms` does on Debian; `%preun` removes the tree. No `-debuginfo`,
   as no `-dbgsym` on Debian. Reasons: DKMS is in both distributions' own repositories, so a user
   adds one repository (COPR or OBS) and nothing else; the matrix gate and the signing model of
   ADR-0028 stay exactly as they are; and one spec builds for both.
2. **Targets.** Fedora 45 and openSUSE Tumbleweed, the releases whose kernels build today (7.3,
   from Fedora's updates and Tumbleweed's snapshot). Fedora 44 runs the same 7.3.9 in its updates
   and can be added to COPR as a second chroot at no cost. Leap 16.0 is not a target: the layer
   does not build against its kernel, which keeps the `backing_file_open()` signature from before
   the 6.12 stable backport the layer needs; a port would change `layer/`, and journal 0355
   records it for the coordinator.
3. **Entry into the matrix is unchanged: `docs/compatibility.md` rule 3, per kernel release.** A
   Fedora or openSUSE release enters `scripts/supported-kernels` only when the full suite passes
   on it natively and fstests `quick` passes on the three lowers; the upstream 7.3 KASAN leg
   already stands for the series (ADR-0049 item 2). Until a release is listed, the packages
   install, DKMS builds nothing for it and says so, and the module is not supported there. Both
   distributions replace their kernel every few weeks, so exact releases would leave the list
   quickly; a series rule like ADR-0036's for Ubuntu (for example `7.3.*-*.fc45.x86_64`) is a
   separate decision for the maintainer, not taken here. **`.rpm` stays outside stage 3's
   deliverables** (ADR-0049 item 3) until such a row exists; ADR-0049 gets a dated pointer note,
   its text kept.
4. **Reproducible builds in pinned containers.** `scripts/build-rpms.sh TAG OUTDIR [TARGET...]`
   builds from `git archive` of a tag with the working tree's spec (as COPR and OBS take a spec
   and a tarball), in images pinned by digest: Fedora 45 with the release repository only
   (immutable once the release ships; `updates` off), Tumbleweed with one dated snapshot of
   `download.opensuse.org/history/`. `SOURCE_DATE_EPOCH` is the tag's commit time and sets the
   build time and the files' times; the build host is a fixed name. Two builds must give the
   same SHA-256 per package (journal 0355). Mock, Fedora's chroot builder (which COPR itself
   uses), would need a privileged container or a host install; the plain container gives the
   same toolchain from the same repository.
5. **Package signing belongs to the channel, and the project holds no key for it.** Nothing is
   signed locally. COPR signs every package and the repository metadata with a key per COPR
   project that COPR generates and keeps; `dnf copr enable` imports it. OBS signs with the key of
   the OBS project (or the one it inherits from `home:<user>`), which OBS keeps; users accept it
   when they add the repository with `zypper`. Neither is a project key, as in ADR-0028 item 3
   and ADR-0055 no person keeps one. Fedora 45's rpm 6.1 verifies package signatures by default
   (`%_pkgverify_level all`), yet `dnf install ./*.rpm` took the unsigned local packages as they
   are in the Fedora 45 VM (journal 0355): dnf checks signatures of repository packages, not of
   local files, by default. A later self-hosted dnf repository on the project's Pages site would follow
   ADR-0055's custody: a key of its own held as an environment secret, packages rebuilt from
   their tags and found equal to committed expected hashes before the deploy signs. RPM differs
   from apt there: the signature goes into each package's header (`rpmsign --addsign`) as well
   as over `repomd.xml`, so the expected hashes would be those of the unsigned packages and the
   deploy would check them before signing. That repository needs its own ADR.
6. **Secure Boot and MOK: as ADR-0028.** DKMS signs the module with the host's
   `/var/lib/dkms/mok.key`, made on the host at the first build; the user enrols
   `/var/lib/dkms/mok.pub` with `mokutil --import` and confirms it in MokManager at the next boot.
   COPR's and OBS's keys sign packages, not modules. A KMP signed with an OBS project certificate
   and a `-ueficert` package is the alternative below.
7. **SELinux.** Fedora and Tumbleweed boot with SELinux enforcing. Neither distribution's policy
   names `moobfs_layer`; journal 0104 found that the layer needs the rule `fs_use_xattr
   moobfs_layer` (`vm/selinux/moobfs_layer.cil`). In the Fedora 45 and Tumbleweed VMs (journal
   0355), under the shipped policy the layer mounts without `seclabel` and every inode seen
   through it is `unlabeled_t`, whatever the lower's label; as unconfined root the mount, a read
   and a typed attribute set through it work with no AVC record. With the rule loaded the mount
   has `seclabel` and each inode shows the lower file's own label, again with no AVC record. So
   the rule is what makes the policy apply to the lower's labels through the layer; without it a
   confined domain would meet `unlabeled_t` (not tried). Shipping the rule (for example a
   `moobfs-selinux` subpackage that runs `semodule -i` on install, as Fedora's
   `%selinux_modules_install` does) is left to the maintainer's decision; it is not in this
   spec.
8. **The channels are a later step, with the maintainer's accounts.** COPR project
   `moobfs` under the maintainer's Fedora account, chroots `fedora-45-x86_64` (and
   `fedora-44-x86_64`), built from the SRPM `scripts/build-rpms.sh` makes; OBS project
   `home:<maintainer>:moobfs` (or a devel project later), repository `openSUSE_Tumbleweed`, built
   from the spec and the tarball. Neither is created by this step. Journal 0355 lists the steps.

## Alternatives rejected

- **akmods and kmodtool (RPM Fusion).** The native Fedora-family mechanism, with a key made on
  the host as DKMS does. Rejected: users would need RPM Fusion besides the project's repository,
  the spec would not build on openSUSE, and the `.deb` and `.rpm` gates would be two different
  pieces of code.
- **KMP on openSUSE (`%kernel_module_package`), signed by the OBS project.** Prebuilt modules,
  no compiler on the user's host, and Secure Boot with one enrolled certificate per project. Not
  taken now: OBS would build and sign a module for every Tumbleweed kernel, none of which the
  project has tested, which is what `BUILD_EXCLUSIVE_KERNEL` exists to prevent; the project
  certificate would be a module-signing key the project relies on, which ADR-0028 item 3 rejected
  while nothing prebuilt is published. It stays the natural route if a SUSE kernel enters the
  matrix and the maintainer wants prebuilt modules there.
- **One spec per distribution.** Clearer conditionals, but two files that must stay equal; the
  only difference today is one `Recommends`.
- **Building with `mock` on the test host.** The tool COPR uses; it needs a host install or a
  privileged container. The pinned container gives the same result with what the project already
  uses for `.deb`.

## Consequences

- `packaging/rpm/moobfs.spec`, `scripts/build-rpms.sh` and `make rpm-test` (Fedora 45, and
  Tumbleweed with `MOOB_DISTRO=tumbleweed`) exist; journal 0355 records the builds, their hashes
  and the VM results.
- DKMS puts the module where each distribution's `dkms` decides: `updates/dkms/` on Debian,
  `updates/` on openSUSE, `extra/` on Fedora (journal 0355). The `%pre` refusal of a `make
  install` copy (`updates/moobfs/`) applies on all three.
- On a Fedora or openSUSE host today the packages install, DKMS reports the module as not built
  for the unlisted kernel, and nothing loads; that is the documented behaviour until a release is
  in the matrix.
- Nothing is published and no account is created; COPR and OBS wait for the maintainer.
- Limitations: one architecture (x86-64); the tag's `scripts/supported-kernels` decides what DKMS
  builds, so a package built from `v0.7.0-experimental` cannot learn a kernel listed later; a
  Tumbleweed build can be repeated only while its snapshot is kept (about one month).
- *Note, 2026-12-21 (maintainer's decision, journal
  [0360](../history/0360-matrix-arch-fedora-tumbleweed.md)):* `moobfs-dkms` does not enable
  `dkms.service` on openSUSE, neither in `%post` nor with a preset. On openSUSE with GRUB the
  kernel's install does not run DKMS's `kernel-install` plugin, and openSUSE's presets leave
  `dkms.service` disabled (`99-default-disable.preset`, `disable *`), so after a kernel upgrade
  the module is built only if the administrator has enabled `dkms.service` (it builds at the
  first boot of the new kernel) or runs `dkms autoinstall` before rebooting;
  `docs/operations.md` says so, and `make rpm-test` does that step on Tumbleweed as the
  administrator's.
- *Note, 2026-12-22 (maintainer's decisions, journal
  [0365](../history/0365-v0-8-0-release-preparation.md)), for the first publication, after the tag
  `v0.8.0-experimental`:*
  - **What the channels serve is checked, not compared byte for byte.** COPR rebuilds the SRPM on
    its own builders and OBS builds the spec and tarball against the current Tumbleweed; both
    sign inside each package's header, so the packages they serve cannot equal decision 4's
    reproducible local build. The check instead: the SRPM uploaded to COPR, and the spec and
    tarball uploaded to OBS, are the ones `scripts/build-rpms.sh` made reproducibly from the
    tag; the files inside the served `moobfs-dkms` have the same digests as the local build's;
    `moobfs-tools` has the same file list (its binaries are compiled by the channel).
  - **Correction to decision 5:** COPR signs the packages only, not the repository metadata (its
    `.repo` files set `repo_gpgcheck=0` and it serves no `repomd.xml.asc`, read on 2026-12-22).
    OBS signs the packages and `repomd.xml`.
  - **Decision 8, narrowed:** COPR project `studiomoob/moobfs` with the chroot `fedora-45-x86_64`
    only (no kernel of the list is a Fedora 44 kernel, so a Fedora 44 package would build
    nothing), "Follow Fedora branching" and the automatic deletion of old builds turned off; OBS
    project `home:studiomoob:moobfs`, repository `openSUSE_Tumbleweed` x86_64, with rebuilds
    on changes of the base distribution turned off (`rebuild="local"`), so the channel serves the
    build that was checked.
  - **Decision 7:** the SELinux rule is not shipped in this publication; the announcement says so.
