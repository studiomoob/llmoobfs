# 0356 — ADR-0057: Arch Linux packages for the AUR (proposed); PKGBUILD, reproducible build and an Arch VM test

Started: 2026-12-18, 15:48 Brasília time. Ended: 2026-12-18, 19:53 Brasília time (both read
from `date`). Status: **proposal implemented locally on branch `claudiofp/b57-arch`, not pushed,
not published.** Written by Claude Code (an AI assistant, a subagent of the coordinating session)
for the maintainer. Effort recorded: calendar time. Estimated effort: M (ADR-0057).

## Goal

The maintainer decided on 2026-12-18 to package MoobFS for RPM, Arch and openSUSE through each
distribution's channel (RPM: ADR-0056, journal 0355, another branch). This journal covers Arch:
an ADR for the AUR packages, a `PKGBUILD` built reproducibly from the tag
`v0.7.0-experimental`, `namcap`, and an install test in an Arch VM. Rule for the work: no change
to `layer/`, `include/` or the on-disk conventions; a needed port or a module defect is stopped
and recorded, not fixed.

## Decisions

- [ADR-0057](../decisions/0057-arch-aur-packages.md), **proposed**: one `pkgbase` `moobfs` with
  `moobfs-dkms` (`any`) and `moobfs-tools` (`x86_64`), no `-git` and no `-bin`; source the release
  asset pinned by the SHA-256 the release publishes (Sigstore checked by the maintainer per tag,
  since makepkg verifies OpenPGP only); kernels exactly those of `scripts/supported-kernels`, which
  today names no Arch kernel; an Arch row proposed for ADR-0049 item 3 (dated note added there);
  the AUR update routine per tag; publication only after acceptance and an Arch kernel entry.
- `dkms.conf` is generated in the PKGBUILD from the tarball's own
  `packaging/debian/moobfs-dkms.dkms.in`, with the same `BUILD_EXCLUSIVE_KERNEL` expression as
  `packaging/debian/rules`, so Debian and Arch share one `MAKE` line and one kernel list.
- namcap's first run (below) gave an error and a warning that were fixed: `makedepends=(dkms)`
  (a split PKGBUILD should list its packages' depends) and `arch=(any)` for `moobfs-dkms`. The
  remaining warning, "Dependency included, but may not be needed ('dkms')", is namcap's known
  false positive for DKMS packages: the guidelines require that dependency.
- The build pins the container by digest **and** pacman's mirror to the Arch Linux Archive of
  2026-12-15, the cloud image's day, so the toolchain does not move between builds.
- The VM test keeps the package as built. To show DKMS building on Arch, it adds the guest's
  release to the *installed* `dkms.conf` by hand, marked as test-only, after checking that the
  hook built nothing for the unlisted kernel.

## Prior art

Read on 2026-12-18 and cited in `docs/references.md` §100 (the placeholder `§TBD-arch` until journal 0360): Arch's
DKMS package guidelines (developer manual), the AUR submission guidelines (ArchWiki, wikitext;
the HTML pages and the GitLab/AUR web views answered with a bot check, so git clones and
`action=raw` were used), the `dkms` 3.5.1-1 package's hooks, and the PKGBUILDs of
`v4l2loopback`, `zfs-dkms` and `xone-dkms`. Finding that shaped the test: Arch's
`hook.sh` (`check_buildexclusive()`) drops an excluded kernel silently, before `dkms add`, so
`dkms status` lists nothing.

## Changes

- `docs/decisions/0057-arch-aur-packages.md`: the ADR (proposed).
- `docs/decisions/0049-stage-3-criteria-defined.md`: dated note under item 3 pointing to it.
- `packaging/arch/PKGBUILD`, `packaging/arch/.SRCINFO`, `packaging/arch/moobfs-dkms.install`.
- `scripts/build-arch.sh TAG OUTDIR`: builds in `archlinux:base-devel@sha256:77c25013...b05b4a`,
  pacman on the Archive of 2026/12/15, `SOURCE_DATE_EPOCH` = the tag's commit time; writes the
  packages, `SHA256SUMS`, `.SRCINFO` (fails if `packaging/arch/.SRCINFO` is stale),
  `namcap.txt`; with `MOOB_ARCH_PROBE=1`, `probe.txt` (the DKMS tree compiled against that day's
  `linux-headers` and `linux-lts-headers` with `dkms.conf`'s `MAKE` line).
- `vm/arch-test/run.sh`, `in-container.sh`, `guest.sh`: `make arch-test` (2 vCPUs and 3 GiB by
  default, `MOOB_VM_CPUS`, `MOOB_VM_MEM`); cloud image
  `Arch-Linux-x86_64-cloudimg-20261215.640028.qcow2`, SHA-256
  `3de1de012f79d1a1f7b06be245563f37074f02502361016419e3dcb35e64cb29`.
- `Makefile`: `make arch`, `make arch-test`, help lines.
- `scripts/check-pins.sh`: prints the Arch pins; checks that the guest and the build read the same
  Archive day and that `.SRCINFO` carries the PKGBUILD's hash.
- `docs/references.md` (§100; `§TBD-arch` until journal 0360), `CHANGELOG.md` (Unreleased), `docs/history/README.md`.
- No public surface states Arch packages, so none changed (`docs/public-surfaces.md`): this is a
  proposal; README, status pages and the site are to be updated when the ADR is accepted and
  the packages are published.

## Commands and results

All on the test host (x86-64 Debian 13, Docker 26.1.5, KVM), under `~/b57arch`, from a copy of
this branch; the VM under `flock ~/hostvm.lock`.

1. First build, `MOOB_ARCH_PROBE=1 sh scripts/build-arch.sh v0.7.0-experimental ~/b57arch/out1`
   (15:54): built. namcap:

   ```text
   PKGBUILD (moobfs) E: Split PKGBUILD needs additional makedepends ['dkms'] to work properly
   moobfs-dkms W: No ELF files and not an "any" package
   moobfs-dkms W: Dependency included, but may not be needed ('dkms')
   ```

   Fixed as in "Decisions"; `moobfs-tools` had no finding. makepkg's flags
   (`-march=x86-64 -O2 ... -D_FORTIFY_SOURCE=3 ... -flto=auto`) compile the tools with the
   Makefile's `-Werror -Wconversion` without a warning.
2. After the fixes, two builds into `out1` and `out2` (15:58 to 16:01): both exit 0, namcap:

   ```text
   == namcap PKGBUILD
   == namcap moobfs-dkms-0.7.0-1-any.pkg.tar.zst
   moobfs-dkms W: Dependency included, but may not be needed ('dkms')
   == namcap moobfs-tools-0.7.0-1-x86_64.pkg.tar.zst
   ```

   Hashes, equal in both runs (`cmp` byte-identical), and again in the build of `make arch-test`:

   ```text
   84656b722f49f876565286289dc11b1ca1d9853490ce6e08e928bb1e3512220c  moobfs-dkms-0.7.0-1-any.pkg.tar.zst
   457b655d21794b78382b037f7de87bd701752c5ae3673979592a8e8c3fedaed6  moobfs-tools-0.7.0-1-x86_64.pkg.tar.zst
   ```

   The two builds ran on one host with the same container path and user; a build with a different
   path, user or time zone (as `make repro-test` does for Debian) was not run.
3. Probe (container, Archive of 2026-12-15):

   ```text
   PROBE 6.18.68-1-lts: failed: moobl_compat.h:49:2: error: #error "moobfs_layer is ported to Linux 6.12, 7.0, 7.3 and 7.4 only (ADR-0034): see docs/compatibility.md"
   PROBE 6.18.68-1-lts: not listed in BUILD_EXCLUSIVE_KERNEL; the dkms hook skips it
   PROBE 7.3.8-arch1-1: built 1343eedda934287077d44cbe64fee0673e57396da89748ed9acd61d476d03445
   PROBE 7.3.8-arch1-1: not listed in BUILD_EXCLUSIVE_KERNEL; the dkms hook skips it
   ```

4. `flock ~/hostvm.lock make arch-test`, first run (lock waited for another agent's KASAN run;
   VM 16:26 to 16:30): booted in about 60 s under KVM on `7.3.8-arch1-1`; headers and
   `dkms 3.5.1-1` from the Archive; pacman installed both packages (the `.install` message was
   printed; the hooks ran "Install DKMS modules" and built nothing: `ARCH_UNLISTED_SKIPPED`,
   `dkms status` empty). It then failed in the test script itself: the `sed` that added the
   release to `dkms.conf` lost the backslashes of the escaped release in its replacement text,
   so the check `could not add 7.3.8-arch1-1` stopped it. Fixed with `awk` and `substr` (no
   replacement text), checked by hand against a copy of `dkms.conf` with bash's `=~`; and since
   the hook never ran `dkms add`, the test now adds the module before `dkms install`.
5. Second run (VM about 17:56 to 18:00): failed at the query step. Before it: `ARCH_MODULE: DKMS built moobfs_layer 0.7.0 for
   7.3.8-arch1-1 (/lib/modules/7.3.8-arch1-1/updates/dkms/moobfs_layer.ko.zst); it loads; signer
   'DKMS module signing key'; taint 12288`, the mount over ext4 and the attribute on the lower
   passed. `moobfs query /mnt/layer ...` failed; the script had not captured its output or
   exit status. The likely cause, from `moobfs(1)`: the test asked on the mount root, which with
   the default `domain_depth=1` is not a domain (exit 69). That is the test's error; the third
   run, querying a domain, passed, which supports it, but the first failure's message was not
   seen. The test now writes the file in a domain directory `ns/`,
   queries `/mnt/layer/ns` and prints the command's exit status and output on failure.
6. Third run (lock waited behind other agents' VMs; VM about 19:47 to 19:51): **passed**.

   ```text
   BOOTED: after about 100 s under KVM
   ARCH_KERNEL: 7.3.8-arch1-1 (linux 7.3.8.arch1-1)
   ARCH_DEPS: linux-headers 7.3.8.arch1-1, dkms 3.5.1-1 from the archive of 2026/12/15
   ARCH_INSTALL: moobfs-dkms 0.7.0-1 moobfs-tools 0.7.0-1
   ARCH_UNLISTED_SKIPPED: 7.3.8-arch1-1 is not in BUILD_EXCLUSIVE_KERNEL; the dkms hook built nothing; dkms status lists ''
   ARCH_MODULE: DKMS built moobfs_layer 0.7.0 for 7.3.8-arch1-1 (/lib/modules/7.3.8-arch1-1/updates/dkms/moobfs_layer.ko.zst); it loads; signer 'DKMS module signing key'; taint 12288
   ARCH_MOUNT: a layer over ext4 mounted; user.moob.kind set through it is on the lower; the query found a.md
   ARCH_REMOVED: pacman removed both packages, the dkms hook removed the module, the lower is readable with its attribute
   ELAPSED: 196 s under KVM
   MOOBFS_ARCH_PASS: ...
   ```

   On removal the hook ran `dkms remove --no-depmod moobfs/0.7.0 -k 7.3.8-arch1-1` and `depmod`.
   Taint 12288 is `O` (out-of-tree) plus `E` (signed by DKMS's own key, which Arch's kernel does
   not trust); expected for any DKMS module on Arch without an enrolled key. The packages built
   inside `make arch-test` had the same two hashes as above.

## Checks

Passed on macOS on the final tree: `make lint` (shellcheck of every script including the three
new ones and `scripts/build-arch.sh`, SPDX, step filter, requirements), `sh scripts/check-pins.sh`
(`PINS_OK`, with the online kernel.org check), `sh scripts/check-retired-claims.sh`
(`RETIRED_CLAIMS_OK`), `git diff --check`. The PKGBUILD and `.install` are outside `make lint`;
shellcheck as bash flags only `cd` without `|| exit` (makepkg runs with errexit).

## Stopped (not fixed): `linux-lts` needs a port of `layer/`

- Kernel: Arch `linux-lts` 6.18.68-1 (Archive of 2026-12-15; 6.18.68-2 in `core` on 2026-12-18).
- Symptom: `layer/moobl_compat.h:49:2: error: #error "moobfs_layer is ported to Linux 6.12, 7.0,
  7.3 and 7.4 only (ADR-0034)"`. This is the designed refusal of the 6.13 to 6.19 window, not a
  defect; supporting 6.18 is a port of `layer/` under ADR-0034, which would restart the
  72-hour syzkaller campaign (ADR-0051). Not attempted.
- Reproducer: `MOOB_ARCH_PROBE=1 sh scripts/build-arch.sh v0.7.0-experimental <empty dir>` on a
  Linux host with Docker; `probe.txt` gives the line above.
- No module defect was seen on Arch's 7.3.8 kernel in the steps run (build, load, mount, one typed attribute, one query, unload).

## Limitations

- DKMS builds nothing on Arch with this package as published: no Arch kernel is listed
  (ADR-0057 decision 3). The VM test builds by editing the installed `dkms.conf`; it shows the
  package's mechanics, not support.
- One kernel (7.3.8-arch1-1), one image, BIOS boot; no Secure Boot, no kernel upgrade step
  (ADR-0049 item 4), no `linux-lts`, `-zen` or `-hardened`; the full suite was not run on the Arch
  kernel, and neither was fstests.
- Not run: `makepkg` as an AUR user would (an AUR helper, a non-pinned system), `namcap` with a
  newer release, the Sigstore check of decision 5 (the hash used is the one the release
  publishes; the release's own Sigstore and SLSA checks were recorded in journal 0351).

## Next steps

1. The maintainer accepts, changes or rejects ADR-0057.
2. If accepted: the Arch row of decision 3 (series entry, a native CI job on an Arch kernel, the
   weekly drift build), as its own unit of work with the evidence of `docs/compatibility.md`
   rule 3; then a tag carrying it.
3. Then the AUR account, key and first push as ADR-0057 decision 5 says, and the public surfaces
   (README in both languages, status pages, operations guide).
