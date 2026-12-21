# 0355 — RPM packages for Fedora and openSUSE (ADR-0056, proposed): spec, reproducible build, VM tests under Secure Boot and SELinux

Started: 2026-12-18, 15:48 Brasília time. Ended: 2026-12-18, 22:08 Brasília time (read from `date`). Status:
**implemented locally on branch `claudiofp/b57-rpm`, not pushed, nothing published; ADR-0056
proposed.** Written by Claude Code (an AI assistant, a subagent of the coordinating session) for
the maintainer. Effort recorded: calendar time (the VM runs waited for the test host's shared VM
lock most of it). Estimated effort: M for this step (ADR-0056).

## Goal

On 2026-12-18 the maintainer decided to add RPM, Arch and openSUSE packaging, aiming later at each
distribution's channels (Fedora COPR, openSUSE OBS). This step designs and builds the RPM packages
for Fedora and openSUSE locally, from tag `v0.7.0-experimental`, and tests them in VMs. Nothing
under `layer/`, `include/` or the on-disk conventions was to change; a kernel that needs a port
or a module defect was to be recorded and stopped, not fixed.

## Decisions

ADR-0056 (proposed) records them with the alternatives:
- DKMS on both distributions, one spec (`packaging/rpm/moobfs.spec`), the same two packages as
  Debian, the same `dkms.conf` and `BUILD_EXCLUSIVE_KERNEL` generated from the same list.
  Rejected: akmods/kmodtool (needs RPM Fusion, Fedora only), KMP signed by the OBS project
  (prebuilt modules for untested kernels and a project module-signing key), one spec per
  distribution, mock.
- Targets: Fedora 45 (kernel 7.3.9 from `updates`; the release's 7.2.11 is in the `#error`
  window of `layer/moobl_compat.h`) and openSUSE Tumbleweed (7.3.8). Leap 16.0 is not a target:
  the layer does not build on its kernel (finding below).
- The matrix rule is unchanged: no Fedora or openSUSE release is in `scripts/supported-kernels`,
  so DKMS builds nothing there today; `.rpm` stays out of stage 3's deliverables (dated pointer
  note on ADR-0049 item 3; dated note in `docs/distribution-strategy.md` §8).
- Package signing is left to COPR and OBS, whose keys they generate and keep; a self-hosted dnf
  repository would follow ADR-0055 and needs its own ADR.

## Prior art

Read on 2026-12-18 and cited in `docs/references.md` §102 (the placeholder `§TBD-rpm` until journal 0360): Fedora's `dkms` 3.4.3 (in the
pinned image: `common.postinst`, the `kernel-install` hook, `kernel-devel-matched`,
`--rpm_safe_upgrade`), openSUSE's `dkms` 3.4.5 and 3.1.7, OpenZFS's `zfs-dkms.spec.in`, RPM
Fusion's `v4l2loopback-kmod.spec` (akmods), openSUSE Factory's `v4l2loopback.spec` (KMP), the rpm
macros of Fedora 45 (rpm 6.1.0) and Tumbleweed (rpm 4.20.1), and the Copr and OBS documentation
(through Context7).

## Changes

- `packaging/rpm/moobfs.spec` (new): `moobfs-dkms` (noarch) and `moobfs-tools` (x86_64).
  `%build` writes `dkms.conf` from `packaging/debian/moobfs-dkms.dkms.in` and
  `scripts/supported-kernels` with `debian/rules`' transformation and checks the result; the
  tools are built with the distribution's `%{optflags}` (with `-Werror` of the Makefile: no
  warning on GCC 16). `%pre` refuses a `make install` copy (ADR-0028 item 4); `%post` runs
  `dkms add --rpm_safe_upgrade` and DKMS's `common.postinst`; `%preun` runs `dkms remove --all
  --rpm_safe_upgrade`. No debuginfo package.
- `scripts/build-rpms.sh` (new): `sh scripts/build-rpms.sh TAG OUTDIR [fedora45|tumbleweed]...`;
  `git archive` of the tag, compressed by the pinned image's `gzip -n`; `fedora:45` and
  `opensuse/tumbleweed` pinned by digest; Fedora's `fedora` repository only, Tumbleweed's history
  snapshot 20261216; `SOURCE_DATE_EPOCH` = the tag's commit time; `rpmbuild -ba` as an
  unprivileged user with a fixed build host, the build time from `SOURCE_DATE_EPOCH` and file
  times clamped to it. Output: packages, SRPM, `packages.txt` (the toolchain) and logs;
  `MOOBFS_RPM: <sha256> <target>/<file>` lines.
- `scripts/check-pins.sh`: prints the two images and the snapshot and fails unless both images
  are pinned by a full digest.
- `vm/rpm-test/guest.sh` (new), `vm/install-test/in-container.sh` and `run.sh`,
  `Makefile` (`make rpm-test`): `MOOB_TEST=rpm` with `MOOB_DISTRO=fedora45` (default of the
  target) or `tumbleweed`. `run.sh` builds the packages first with `scripts/build-rpms.sh` from
  `MOOB_RPM_REV` (default `HEAD`) into a new directory; the guest boots under OVMF Secure Boot
  as `make package-test` does, and the DKMS certificate is enrolled with `virt-fw-vars` between
  phases 0 and 1. Fedora's cloud image is pinned by SHA-256 (45-1.4), Tumbleweed's by its dated
  snapshot file. `MOOB_VM_CPUS` and `MOOB_VM_MEM` size the guest (defaults unchanged, 4 and 4096;
  this run used 2 and 3072, the shared host's limit).
- `docs/decisions/0056-rpm-packages-fedora-opensuse.md` (new, proposed); a dated note on ADR-0049
  item 3; a dated note in `docs/distribution-strategy.md` §8; `docs/references.md` §102 (`§TBD-rpm` until journal 0360);
  `docs/testing.md` (row of `make rpm-test`); `CHANGELOG.md` (Unreleased).

## Builds and hashes

Command, on the test host (Debian 13, Docker), twice into fresh directories:

```
sh scripts/build-rpms.sh v0.7.0-experimental ~/b57rpm/repro-a
sh scripts/build-rpms.sh v0.7.0-experimental ~/b57rpm/repro-b
```

Tag `v0.7.0-experimental` = `3c30c66dc27d`, `SOURCE_DATE_EPOCH` 1797603596, spec SHA-256
`2ad0a629...6b45`. Both builds printed the same six hashes:

| Package | SHA-256 |
| --- | --- |
| fedora45/moobfs-0.7.0-1.fc45.src.rpm | `194e8465ed456addd9af551e97285e3b940323ee5084ce14f38b85591797f190` |
| fedora45/moobfs-dkms-0.7.0-1.fc45.noarch.rpm | `f0c2e48bf005ac4044f2e9fe2f10785105afe16bdbf4e1320adfbcba28da668d` |
| fedora45/moobfs-tools-0.7.0-1.fc45.x86_64.rpm | `918dd067669b4e87cdfa1e4ef2b818e2149fe85b0c4ef41b45f95a2eb16489ed` |
| tumbleweed/moobfs-0.7.0-1.src.rpm | `3231cd486d8cb69ab33dee2b886484e3f70d9ceca64330c64c6255e452756f7e` |
| tumbleweed/moobfs-dkms-0.7.0-1.noarch.rpm | `643abc8782426c2dac64cca97cef8e2006522357f1153562efde1684c6d4bd03` |
| tumbleweed/moobfs-tools-0.7.0-1.x86_64.rpm | `dac5b8ac0d57200e5010f8e7014a9dc9b4bf386ba9da30a2e79653c4c66f1f4f` |

The VM runs rebuilt the same packages with the same hashes (`make rpm-test` builds them again).
Toolchain: Fedora gcc 16.2.1-2.fc45.1, glibc 2.44-1.fc45, rpm 6.1.0-1.fc45; Tumbleweed gcc 16-1.2,
glibc 2.44-6.1, rpm 4.20.1-12.2. Packages are rpm format 4, zstd payload, build host
`moobfs-rpm-build`, build time 1797603596. A first build, with the scriptlet comments in another
place in the spec, gave other hashes; it is not the delivered spec.

## VM tests

Command, on the test host under the shared lock, 2 vCPUs and 3 GB:

```
flock ~/hostvm.lock env MOOB_RPM_REV=v0.7.0-experimental MOOB_VM_CPUS=2 MOOB_VM_MEM=3072 MOOB_DISTRO=fedora45 make rpm-test
flock ~/hostvm.lock env MOOB_RPM_REV=v0.7.0-experimental MOOB_VM_CPUS=2 MOOB_VM_MEM=3072 MOOB_DISTRO=tumbleweed make rpm-test
```

Both printed `MOOBFS_RPM_PASS` (2026-12-18, last runs ended about 22:00 Brasília time): Fedora 45
in 684 s, Tumbleweed in 364 s, under KVM. Markers of the passing runs:

| Step | Fedora 45 | openSUSE Tumbleweed (snapshot 20261216) |
| --- | --- | --- |
| Kernel | `7.3.9-300.fc45.x86_64` from `updates` (image booted `7.2.11-300.fc45`) | the image's `7.3.8-1-default` |
| Secure Boot | enabled; lockdown `integrity` | enabled; lockdown `integrity` |
| SELinux | Enforcing, `targeted`, `selinux-policy-targeted-45.23-1.fc45` | Enforcing, `targeted`, `selinux-policy-targeted-20261211-1.1` |
| Unsigned local packages | accepted by `dnf install ./*.rpm` ("skipped OpenPGP checks for 2 packages from repository: @commandline") | accepted by `zypper install --allow-unsigned-rpm` |
| DKMS after install | `moobfs/0.7.0: added`; `dkms build` exit 77 (BUILD_EXCLUSIVE) | same |
| `TEST_OVERRIDE` build | signed by "DKMS module signing key", installed as `extra/moobfs_layer.ko.xz` | same signer, `updates/moobfs_layer.ko.zst` |
| Before enrolment | `modprobe`: "Key was rejected by service" | same |
| After `virt-fw-vars --add-mok` | loaded, version 0.7.0 | same |
| Shipped policy | mounted without `seclabel`; lower `unconfined_u:object_r:default_t:s0`, through the layer `system_u:object_r:unlabeled_t:s0`; read and typed attribute OK; 0 AVC records | same |
| With `moobfs_layer.cil` | mounted with `seclabel`; the layer shows the lower's label; read and typed attribute OK; 0 AVC records | same |
| Removal | packages, DKMS tree, module and rule gone; lower readable with its attribute; dnf also removed `dkms` (unneeded) | same; `dkms` stays installed |

The AVC searches (`ausearch -m AVC,USER_AVC,SELINUX_ERR -ts <checkpoint>`) returned no record
after the module load, after the shipped-policy step and after the rule step, on both. This is
evidence for unconfined root only.

SELinux reading: without a rule for `moobfs_layer` the policy has neither `fs_use` nor `genfs`
for it, so SELinux labels every inode of the mount `unlabeled_t` and the lower's labels are not
seen through the layer; unconfined domains are allowed on `unlabeled_t`, which is why nothing was
denied. With the rule of journal 0104 the lower's labels apply through the layer. A confined
domain under the shipped policy would meet `unlabeled_t` (expected denials, not tried). No module
defect was seen: nothing to stop.

Other observations: DKMS 3.4 warns "Deprecated feature: CLEAN" for the `CLEAN` line of
`packaging/debian/moobfs-dkms.dkms.in`, which the RPM shares with the `.deb` (not changed here);
Fedora's `common.postinst` skipped the image's 7.2.11 for lack of headers and declined 7.3.9 by
`BUILD_EXCLUSIVE`, as intended.

Failed runs before the passing ones, each fixed in the test, not in the packages or the module:
1. Fedora: `docker run` in `run.sh` was missing a space between two `-e` options (Docker took
   `MOOB_BENCH_FS=ext4` as the image name).
2. Fedora: after phase p GRUB could not boot 7.3.9: "file `/boot/initramfs-7.3.9-300.fc45.x86_64.img`
   not found". Installing the kernel from `updates` had upgraded `libzstd` to 1.6.0 while the
   image's `zstd` 1.5.7 stayed, and dracut failed ("incorrect library version (expecting : 1.5.7 ;
   actual : 1.6.0)"). Phase p now upgrades `zstd` and `libzstd` first, and makes the initramfs
   with dracut if `kernel-install` did not.
3. Tumbleweed: openSUSE's DKMS installs into `updates/`, Fedora's into `extra/`, not
   `updates/dkms/` as on Debian; the path check was too strict. It now requires the module under
   `/lib/modules/<kernel>/` and equal to DKMS's own build.
4. Tumbleweed: the minimal image has no `cmp`; `diffutils` is installed in phase p.
5. Tumbleweed: the shell remembered the path of `moobfs-attr`, so `command -v` found it after
   removal; the check now asks `rpm -q` and tests the file.
6. Fedora: dnf removed `dkms` with the package, so `dkms status` was "command not found" and its
   check passed vacuously; the test now also checks that `/var/lib/dkms/moobfs` is gone. Both
   distributions were run again after this fix (the table above).

## Finding: Leap 16.0's kernel needs a port (stopped, not fixed)

- Kernel: openSUSE Leap 16.0, `kernel-default-devel-6.12.0-160000.42.1` (SUSE's 6.12 base).
- Error, building the layer of `v0.7.0-experimental` against it:
  `layer/main.c:1627: static assertion failed: "moobfs_layer needs backing_file_open(const struct
  file *, ...): see docs/compatibility.md"` and `layer/main.c:1658: passing argument 1 of
  'backing_file_open' from incompatible pointer type` (`include/linux/backing-file.h:22:
  expected 'const struct path *'`). SUSE's 6.12 keeps the signature from before the 6.12 stable
  backport of the backing-file LSM hook that the layer requires (`layer/main.c` comment above
  line 1622).
- Reproducer (Docker on any x86-64 host; `src.tar` is `git archive v0.7.0-experimental`):

  ```
  docker run --rm -v $PWD/src.tar:/src.tar:ro opensuse/leap@sha256:4aabe81160354b70500ec91944ae99f8cbc6686a1846b58691e10995baeda9f8 sh -c '
    zypper -q -n install --no-recommends kernel-default-devel gcc make tar gzip >/dev/null &&
    mkdir /b && tar -xf /src.tar -C /b &&
    make -C /usr/src/linux-*-obj/x86_64/default M=/b/layer modules'
  ```
- Not fixed: a port would change `layer/` (the coordinator decides). Leap 16.0 is not a target of
  ADR-0056.

## Checks

- `make lint` (shellcheck of every script, SPDX, step filter, requirements): passed on macOS.
- `sh scripts/check-pins.sh`: `PINS_OK`, with the kernel.org check and the two new image pins.
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `git diff --check`: clean.
- The two builds and the VM runs above, on the test host. Not run: `make vm-test`, KASAN (no
  `layer/` change), `make package-test` and the other `MOOB_TEST` modes of the shared harness
  after the edits to `run.sh` and `in-container.sh` (their defaults are unchanged; the edits add
  the `rpm` mode, move the Secure Boot setup into a block shared with it, and pass
  `MOOB_VM_CPUS`/`MOOB_VM_MEM`).

## Limitations

- No Fedora or openSUSE kernel is in the matrix: the module built and loaded in the VMs only with
  the test-only override of `BUILD_EXCLUSIVE_KERNEL` (marker `TEST_OVERRIDE`); that is not support
  and no suite or fstests ran on these kernels.
- The SELinux steps ran as unconfined root only; a confined domain, mmap, rename and link under
  the policy (security roadmap S12's open items) were not tried.
- No upgrade or roll back between two RPM versions, no kernel-upgrade step (ADR-0049 item 4 for an
  RPM row), no MokManager screen; Tumbleweed builds are repeatable only while snapshot 20261216 is
  kept (about one month); Fedora's `updates` will drop 7.3.9-300.fc45 when a newer kernel
  replaces it, and the test then needs its pin moved.
- The test host's other jobs share `vm/install-test/run.sh` and `in-container.sh` (another
  branch adds `MOOB_TEST=fm` there); the merge may need a manual join.

## Next steps

1. The maintainer accepts, amends or rejects ADR-0056, and decides whether the packages should
   ship the SELinux rule (a `moobfs-selinux` subpackage) on the findings above.
2. A Fedora or openSUSE release enters `scripts/supported-kernels` only by `docs/compatibility.md`
   rule 3; the maintainer may prefer a series rule like ADR-0036's (a separate decision).
3. The channels, with the maintainer's accounts: the steps below.
4. Leap 16.0: the coordinator decides on the port above.

## Publishing on COPR and OBS (for the maintainer; not done)

COPR (Fedora):
1. A Fedora account (FAS, <https://accounts.fedoraproject.org>); log in once at
   <https://copr.fedorainfracloud.org/>; copy the API token from
   <https://copr.fedorainfracloud.org/api/> into `~/.config/copr`.
2. `sudo dnf install copr-cli` (on a Fedora machine or container).
3. `copr-cli create moobfs --chroot fedora-45-x86_64 --chroot fedora-44-x86_64 --description
   'MoobFS (experimental): DKMS sources and tools' --instructions 'dnf copr enable <user>/moobfs'`.
4. `copr-cli build moobfs moobfs-0.7.0-1.fc45.src.rpm` (the SRPM of `scripts/build-rpms.sh`;
   COPR rebuilds it per chroot and signs with the project's key, which COPR generates).
5. Users: `sudo dnf copr enable <user>/moobfs && sudo dnf install moobfs-dkms moobfs-tools`.

OBS (openSUSE):
1. An openSUSE account (<https://idp-portal.suse.com>, used by <https://build.opensuse.org>).
2. `osc` (`zypper install osc`), then `osc meta prj -e home:<user>:moobfs` with a repository
   `openSUSE_Tumbleweed` (path `openSUSE:Factory/snapshot`, arch `x86_64`).
3. `osc meta pkg -e home:<user>:moobfs moobfs`; `osc co home:<user>:moobfs moobfs`; copy
   `packaging/rpm/moobfs.spec` and `moobfs-0.7.0.tar.gz` (from the SRPM, or `git archive
   --prefix=moobfs-0.7.0/ v0.7.0-experimental | gzip -n`) into it; `osc add *`; `osc commit`.
   OBS builds and signs with the project's key, which it keeps.
4. Users: `sudo zypper ar -f https://download.opensuse.org/repositories/home:/<user>:/moobfs/openSUSE_Tumbleweed/ moobfs`
   then `sudo zypper install moobfs-dkms moobfs-tools`, accepting the key after checking its
   fingerprint.

Either way the module builds only on a listed kernel until the matrix has a row for it.
