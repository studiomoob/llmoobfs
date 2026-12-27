# ADR-0057 — Arch Linux packages for the AUR: moobfs-dkms and moobfs-tools from the release tarball

Date: 2026-12-18. Status: **accepted** by the maintainer on 2026-12-19 (journal
[0360](../history/0360-matrix-arch-fedora-tumbleweed.md)); proposed on 2026-12-18 (journal 0356).
*Note, 2026-12-19:* publication on the AUR (decisions 5 and 6) stays a later step: it needs the
maintainer's AUR account and a tag that carries the Arch entry. Decision 3's row was taken by
[ADR-0060](0060-rolling-distributions-7-3-series.md) as `7.3.*-arch1-*`, with a list syntax of
several `*` (the widening decision 3 left open). Until that tag, the PKGBUILD's
`v0.7.0-experimental` has no Arch entry, and `make arch-test` keeps its test-only override. The
text below is kept as proposed. Nothing is published. Estimated effort: M (one to three days) for this decision, the PKGBUILD, the build
script and the VM test, done in journal 0356; M again for the Arch row of decision 3 (a native CI
job on an Arch kernel and the weekly drift build), when the maintainer takes it; S per tag for the
AUR update of decision 5. Estimates, not labor time.

*Note, 2026-12-25:* the PKGBUILD now takes `v0.8.0-experimental`, which carries the Arch row;
`make arch-test` passed with the package's own list, without the test-only override (journal
0376).

User space and packaging only: nothing under `layer/`, `include/` (UAPI) or the on-disk
conventions changes. Builds on [ADR-0028](0028-dkms-and-debian-packages.md) (the Debian DKMS
packages, whose split, contents and kernel list it reuses) and
[ADR-0036](0036-ubuntu-abi-series-policy.md) (a kernel series in `scripts/supported-kernels`).
Proposes a row for [ADR-0049](0049-stage-3-criteria-defined.md) item 3. The RPM packages are
ADR-0056, on another branch.

## Context

On 2026-12-18 the maintainer decided to add RPM, Arch and openSUSE packaging, each through the
distribution's own channel, to reach users and contributors. Arch's channel for software outside
its official repositories is the AUR: a git repository per `pkgbase` holding a `PKGBUILD` and its
`.SRCINFO`, built by each user with `makepkg`.

Prior art read on 2026-12-18 (cited in `docs/references.md`, §101):

- **Arch's DKMS package guidelines** (developer manual): a DKMS package is named `<name>-dkms`,
  depends on `dkms` and on no headers package (each kernel has its own, and `dkms` lists them as
  optional dependencies), installs its sources under `/usr/src/PACKAGE_NAME-PACKAGE_VERSION`,
  and neither calls `dkms` nor loads the module from its `.install` file: the hooks of the `dkms`
  package do the build and the removal.
- **The `dkms` package's hooks** (`dkms` 3.5.1-1, `hook.install`, `hook.remove`, `hook.sh`):
  they fire on `usr/src/*/dkms.conf` and on a kernel's `build/include/` and `modules.order`, so a
  module is built when its package is installed and again when a kernel or its headers are.
  `check_buildexclusive()` matches `BUILD_EXCLUSIVE_KERNEL` against each kernel and **drops a
  kernel that does not match without a message**; a kernel without headers gets "Missing ...
  kernel headers".
- **The AUR submission guidelines** (ArchWiki): x86_64 must be supported; a package built from a
  fixed version has no suffix, one built from a VCS head has `-git`, one shipping prebuilt files
  has `-bin`; `.SRCINFO` is regenerated with `makepkg --printsrcinfo` whenever metadata changes;
  pushes go only to `master` over SSH as the user `aur`; automated updates are at the maintainer's
  own risk; the package sources should carry a licence, 0BSD encouraged.
- **Examples:** `v4l2loopback` (official repository) is a split `pkgbase` with
  `v4l2loopback-dkms` (`arch=(any)`, sources only) and `v4l2loopback-utils`; `zfs-dkms` (AUR)
  pins a release tarball by SHA-256 and BLAKE2 and checks its OpenPGP signature with
  `validpgpkeys`; `xone-dkms` (AUR) takes a git tag pinned by hash and is `arch=(any)`.
- **Arch's kernels on 2026-12-18:** `linux` 7.3.9.arch1-1 and `linux-lts` 6.18.68-2 (archlinux.org
  package search). On the Arch Linux Archive day used here, 2026-12-15, they were 7.3.8.arch1-1
  and 6.18.68-1.
- **What this project already has:** `scripts/supported-kernels` is the only kernel list; DKMS
  reads it as `BUILD_EXCLUSIVE_KERNEL` (ADR-0028 decision 2), exact releases plus Ubuntu's series
  entry, whose one `*` stands for one or more digits (ADR-0036). `layer/moobl_compat.h` builds on
  6.12, 7.0, 7.3 and 7.4 and stops with `#error` on 6.13 to 6.19 and on 7.1 and 7.2.
  `release.yml` attaches `llmoobfs-<tag>.tar.gz` (`git archive` of the tag, prefix
  `llmoobfs-<tag>/`), its `.sha256`, a Sigstore bundle and SLSA provenance to each release.
- **makepkg verifies OpenPGP signatures only** (`validpgpkeys`). The releases carry no OpenPGP
  signature; their signature is Sigstore's.

## Decision (proposed)

1. **Package split.** One `pkgbase`, `moobfs`, in `packaging/arch/PKGBUILD`, with two packages of
   the same contents as the Debian ones:
   - `moobfs-dkms`, `arch=(any)`, depends on `dkms`: `layer/*.c`, `layer/*.h`, `layer/Makefile`,
     `include/*.h`, `common/attr.c` and `dkms.conf` under `/usr/src/moobfs-<pkgver>/`, in the
     repository's layout (`layer/attr.c` includes `../common/attr.c`). `dkms.conf` is made from
     the tarball's own `packaging/debian/moobfs-dkms.dkms.in`, so the two distributions use one
     `MAKE` line (the reproducible one of journal 0236) and one kernel list. Its `.install` file
     only prints messages, as the guidelines ask, including a warning when a `make install` copy
     is present (the Debian `preinst` refuses; a pacman scriptlet cannot stop the transaction).
   - `moobfs-tools`, `x86_64`: `moobfs`, `moobfs-attr`, `moobfs-check`, `moobfs-index` with their
     manual pages, and `/usr/share/moobfs/supported-kernels`, built with makepkg's flags
     (`-Werror` holds with them, gcc of 2026-12-15).
   - No `-debug` package (`options=(!debug)`), as Debian has no `-dbgsym` (ADR-0028).
   - **No `-git` package now.** It would build `main`, which is not a release and has no install
     test, and AUR users would read it as supported. It can be added when a contributor asks,
     under the AUR's `-git` naming. No `-bin`: a prebuilt module fits one kernel release.
2. **Source.** The release asset `llmoobfs-<tag>.tar.gz`, pinned in `sha256sums` by the hash the
   release publishes in `llmoobfs-<tag>.tar.gz.sha256`; for `v0.7.0-experimental`,
   `86cecb06f0737e3dabbb3df1cd217c736bc7dfb9f1b6ca7b86a1f59c39bf6b39`. Not GitHub's generated
   `/archive/` tarball, whose bytes GitHub does not promise to keep, and not a git source, which
   would need `git` and a tag that can be moved. No `validpgpkeys`: there is no OpenPGP
   signature, and adding one would add a key to keep, which ADR-0055 avoids. The Sigstore bundle
   is checked by the maintainer at each update (decision 5) instead. `pkgver` is the module's
   `MODULE_VERSION` (`0.7.0`); `_tag` adds `-experimental`; `prepare()` fails if `layer/main.c`
   names another version.
3. **Kernels covered.** Exactly those of the tarball's `scripts/supported-kernels`, as on Debian.
   **Today that is no Arch kernel**: the package installs, the dkms hook skips the running kernel
   silently, and nothing is built. Proposed, for the maintainer to decide:
   - Arch's `linux` package only. `linux-lts` is 6.18, which `layer/moobl_compat.h` refuses: it
     needs a port of `layer/`, out of scope here (journal 0356, "Stopped"). `linux-zen` and
     `linux-hardened` are not proposed.
   - Arch's `linux` rolls about weekly inside a series (7.3.6.arch1-2, 7.3.7.arch1-1,
     7.3.8.arch1-1, 7.3.9.arch1-1 in December 2026), so exact releases would always lag. The row
     would be a series entry in the manner of ADR-0036, for example `7.3.*-arch1-1`, with the
     evidence of `docs/compatibility.md` rule 3 on one release of it: the full suite natively on
     that Arch kernel in CI, the KASAN leg of upstream 7.3 already in CI standing for it, and
     fstests `quick` through the upstream 7.3 build as for Debian's 7.3. A weekly drift build
     against the newest Arch `linux-headers`, as `ubuntu-drift.yml` does for Ubuntu, would warn
     when a new release stops building. The one-`*` syntax cannot express `archN` and `pkgrel`
     both varying; `7.3.*-arch1-1` misses `7.3.6-arch1-2`. Widening the syntax touches
     `tools/workspace.h`, `scripts/install.sh`, `packaging/debian/rules` and this PKGBUILD (user
     space), and is a separate decision.
   - When Arch's `linux` moves to 7.4 (it builds, journal 0338, but is not supported), the row
     lapses until 7.4 enters the matrix by rule 3.
4. **Entry into the matrix.** ADR-0049 item 3 gets a dated note: an Arch row enters only with
   decision 3, and its install test is `make arch-test`. Item 4 (kernel upgrade with DKMS) is a
   later step for Arch: install the next `linux` from a later Archive day, reboot, and check that
   the hook rebuilt the module. Neither is done.
   *Note, 2026-12-21 (journal [0360](../history/0360-matrix-arch-fedora-tumbleweed.md)):* both
   are done. ADR-0060 added the Arch row and `make arch-test` is its install test; the test now
   upgrades `linux` from 7.3.8.arch1-1 to the Archive's 7.3.9.arch1-1 with pacman, the hook
   builds the module, and after the reboot it loads (with the test-only override while the
   PKGBUILD's tag predates the row).
5. **AUR maintenance and the update per tag.** The maintainer owns the AUR `pkgbase` `moobfs`
   (names checked free on 2026-12-18), with an AUR account and an SSH key used only for it;
   co-maintainers may be added. For each tag, by hand, never by a bot:
   1. download `llmoobfs-<tag>.tar.gz`, its `.sha256` and `.sigstore.json` from the release, and
      verify them with the `sigstore verify github` and `slsa-verifier verify-artifact` commands
      of `docs/security-operations.md` §4 and `sha256sum -c`;
   2. in `packaging/arch/PKGBUILD` set `pkgver`, reset `pkgrel=1`, set `sha256sums` to the
      verified hash; regenerate `packaging/arch/.SRCINFO`;
   3. `sh scripts/build-arch.sh <tag> <out>` twice (same hashes, `.SRCINFO` current, namcap clean
      except the known warning) and `make arch-test`;
   4. commit in this repository; after the merge, copy `PKGBUILD`, `.SRCINFO` and
      `moobfs-dkms.install` into the AUR clone, commit and push to `master`.

   A packaging-only fix bumps `pkgrel`. The AUR copy is a replica of `packaging/arch/`, never
   edited by itself.
6. **Publication waits.** The AUR packages are pushed only after this ADR is accepted and a tag
   carries an Arch entry in `scripts/supported-kernels` (decision 3). An AUR package that
   installs and silently builds nothing would mislead the users it is meant to attract.

## Alternatives rejected

- **Publish now with no Arch kernel listed**, the module built nowhere. Honest in the package text,
  but the dkms hook prints nothing; most users would see a package that does not work.
- **A pattern for any Arch kernel written in the PKGBUILD itself.** It would make the AUR package
  build where `make install`, `moobfs mount` and the Debian package refuse, against ADR-0028
  decision 2 and `docs/compatibility.md` rule 1.
- **`-git` as the only package.** The AUR answer for software without stable releases; this one
  has tagged, signed releases.
- **Official repositories (`extra`).** Needs an Arch packager to adopt it; the AUR comes first.
- **An automatic AUR updater.** The guidelines warn against it, and decision 5 has a human check
  of the Sigstore bundle.

## Consequences

- `packaging/arch/` holds `PKGBUILD`, `.SRCINFO` and `moobfs-dkms.install`;
  `scripts/build-arch.sh` builds them reproducibly in an `archlinux:base-devel` container pinned
  by digest whose pacman reads the Arch Linux Archive of one day; `make arch` and `make arch-test`
  run them (journal 0356 has the results).
- Nothing reaches Arch users until decisions 3 and 6 are met.
- Limitations: x86_64 only; Arch's `linux` only; no Secure Boot (Arch has no signed shim by
  default; a DKMS-signed module on Arch's kernel is not checked against an enrolled key); the
  install test adds the guest's release to the installed `dkms.conf` by hand to build the module,
  so it shows the package's mechanics on Arch, not that the kernel is supported.
