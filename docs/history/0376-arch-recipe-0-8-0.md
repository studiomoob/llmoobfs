# 0376 — The Arch recipe at 0.8.0: PKGBUILD and .SRCINFO on the tag v0.8.0-experimental, built and installed in the Arch VM

Started: 2026-12-25, 15:50 Brasília time. Ended: 2026-12-25, 16:20 Brasília time. Status: **done
on branch `claudiofp/arch-0.8.0`; the recipe is not published** (the AUR does not accept new
accounts yet, journal 0365). Written by Claude Code (an AI assistant) in the maintainer's session.
Effort recorded: calendar time. Estimated effort: S.

## Goal

ADR-0057's update routine (decision 5) after the tag `v0.8.0-experimental`: move the Arch recipe
from 0.7.0 to 0.8.0 and check it with the same build and VM test as journal 0356.

## Changes

- `packaging/arch/PKGBUILD`: `pkgver=0.8.0`; `sha256sums` is
  `9b93b573704b33b08e1e9abd47092cfce02c6799c5790fb9d17f46553ef6fc1b`, the content of the release's
  own `llmoobfs-v0.8.0-experimental.tar.gz.sha256`, read on 2026-12-25. The archive's Sigstore
  bundle and SLSA provenance were checked at the tag by `verify-release.sh` (VERIFY_PASS, journal
  0365), as decision 5 asks of the maintainer at each update.
- `packaging/arch/.SRCINFO`: the same version, source URL and checksum. `scripts/build-arch.sh`
  compares it with `makepkg --printsrcinfo` and passed, so it matches the PKGBUILD.

## Evidence

On the test host, on a clone of this branch with the annotated tag fetched (the first attempt
stopped at once with `build-arch: tag v0.8.0-experimental not in this repository`, since the
clone came from a bundle without the tag; nothing was built):

- `make arch`: rc 0; packages `moobfs-dkms-0.8.0-1-any.pkg.tar.zst` (SHA-256 `da3a4eb1…`) and
  `moobfs-tools-0.8.0-1-x86_64.pkg.tar.zst` (`1752a613…`). namcap: the one known warning on
  `moobfs-dkms` (`Dependency included, but may not be needed ('dkms')`, as in journal 0356);
  nothing on the PKGBUILD or `moobfs-tools`.
- `make arch-test` (under the host's VM lock, CPUs 0-3): rc 0, `MOOBFS_ARCH_PASS` on the Arch
  cloud image 20261215. **The first run without the test-only override:** the tag
  `v0.8.0-experimental` carries the Arch row `7.3.*-arch1-*` (ADR-0060), so the package's own
  `BUILD_EXCLUSIVE_KERNEL` lists the guest kernel. `ARCH_LISTED_BUILT_BY_HOOK`: DKMS built
  `moobfs_layer` 0.8.0 for `7.3.8-arch1-1`, which loads (signed by the DKMS key);
  `KERNEL_UNLISTED_SKIPPED`: for `7.3.9-zen1-1-zen` the hook built nothing; `ARCH_REMOVED`:
  pacman removed both packages, the dkms hook removed the module and the lower stayed readable
  with its attribute. 447 s under KVM; the run took about 10 minutes with the build.

## Limitations

- The dkms hook builds the module only for kernels in the tag's `scripts/supported-kernels`:
  Arch's `7.3.*-arch1-*` series; other Arch kernels (zen, lts, hardened) get the tools only.
- ADR-0057 and ADR-0060 said the override stays while the PKGBUILD's tag predates the Arch
  entry; that condition is over (dated notes added there). The override code in
  `vm/arch-test/guest.sh` is kept, unused when the list has the row, for an older tag.
- Not published: the AUR still refuses new registrations.

## Next step

Publish to the AUR when registration reopens, with this recipe or a newer tag's.
