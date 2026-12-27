# ADR-0060 — The 7.3 kernels of Arch Linux, Fedora 45 and openSUSE Tumbleweed join the matrix as series entries

Date: 2026-12-19. Status: **accepted**. The maintainer decided the three rows and their patterns
on 2026-12-19 (journal [0360](../history/0360-matrix-arch-fedora-tumbleweed.md)); this ADR
records how they meet `docs/compatibility.md` rule 3 and what they do not cover. Estimated
effort: M (one to three days) for the list syntax, the harness that runs a rolling
distribution's kernel, the CI jobs, the drift job and the evidence; S (hours) per later move of
a pinned release, plus the fstests reruns (about three hours each on two vCPUs). Estimates, not
labor time.

Amends [ADR-0036](0036-ubuntu-abi-series-policy.md) (series entries were for Ubuntu only) and
adds target series under [ADR-0034](0034-kernel-compat-freeze-exception.md) point 3. Builds on
[ADR-0049](0049-stage-3-criteria-defined.md) item 2 (the upstream KASAN build of a series stands
for each distribution kernel of it). Nothing under `layer/`, `include/` (UAPI) or the on-disk
conventions changes.

## Context

- [ADR-0056](0056-rpm-packages-fedora-opensuse.md) and [ADR-0057](0057-arch-aur-packages.md)
  prepared RPM and Arch packages whose DKMS builds only for the releases of
  `scripts/supported-kernels`. No Arch, Fedora or openSUSE kernel was listed, so the packages
  installed and built nothing. Both left a series rule to the maintainer.
- These distributions replace their kernel inside a stable series every week or two: Arch's
  `linux` went 7.3.6.arch1-2, 7.3.7.arch1-1, 7.3.8.arch1-1 and 7.3.9.arch1-1 in December 2026;
  Fedora 45's `updates` 7.3.6-300 to 7.3.9-300 between 2026-11-27 and 2026-12-16 (Bodhi);
  Tumbleweed 7.3.4 to 7.3.8 between snapshots 20261123 and 20261216. An exact-release list would
  leave an updated host refused within days.
- Unlike Ubuntu's ABI series (ADR-0036), where one upstream base is rebuilt under new ABI
  numbers, these releases follow upstream's 7.3 stable releases. `layer/moobl_compat.h` takes
  every 7.3 release through its 7.3 branch, and its `static_assert`s turn a change of form into
  a build failure; a change of meaning without a change of type is the risk that remains.
- `uname -r` on the three: `7.3.9-arch1-1`, `7.3.9-300.fc45.x86_64`, `7.3.8-1-default`. Two
  numbers vary in each, and the one-`*` syntax of ADR-0036 cannot express that.

## Decision

1. **Three entries, 7.3 only, for the layer module only** (the M1 module stays 6.12-only):
   - `7.3.*-arch1-*`: Arch's `linux` package. Not `linux-lts` (6.18, refused by
     `layer/moobl_compat.h`; a port), not `linux-zen` or `linux-hardened`, and not an `arch2`
     rebuild, which waits for its own entry.
   - `7.3.*-*.fc45.x86_64`: Fedora 45's `kernel` from `updates`. Not Fedora 44 (7.3.9-200.fc44),
     not the `+debug` kernels, not another architecture.
   - `7.3.*-*-default`: Tumbleweed's `kernel-default`. Not Leap 16.0 (SUSE's 6.12, which needs a
     port, journal 0355), not other flavours.
2. **List syntax.** An entry may hold several `*`; each stands for one or more digits and takes
   every digit at its place, so the character after a `*` may be neither a digit nor another `*`
   (`scripts/check-matrix-page.sh` checks it in CI). `scripts/install.sh` (`kernel_matches`),
   `tools/workspace.h` (`ws_kernel_entry`, unit-tested in `tests/workspace_test.c`) and the
   `BUILD_EXCLUSIVE_KERNEL` regular expression of `packaging/debian/rules`,
   `packaging/rpm/moobfs.spec` and `packaging/arch/PKGBUILD` (each `*` becomes `[0-9]+`) read it
   the same way. Ubuntu's entry and the Debian releases keep their form.
3. **Rule 3 is met on one pinned release of each entry**, as ADR-0036 did for Ubuntu:
   - *A CI job on the distribution's kernel*: `Native Linux VM (Arch 7.3.9-arch1-1)`,
     `(Fedora 45 7.3.9-300)` and `(Tumbleweed 7.3.8-1)` in `ci.yml` run `make vm-test` with
     `MOOB_DISTRO_KERNEL`. `vm/distro-kernel.sh` installs the pinned kernel packages (SHA-256 each)
     in the distribution's own image (pinned by digest) and builds the layer there with the
     distribution's compiler, as DKMS does on a user's host; the guest is staged in the Ubuntu
     26.04 image of `vm/run.sh`.
   - *KASAN, UBSAN and lockdep*: by ADR-0049 item 2 the upstream 7.3 legs of `kasan.yml` (7.3.3
     and 7.3.4) stand for every distribution kernel of the series; no distribution ships a KASAN
     kernel.
   - *fstests `quick` on the three lowers*: on each distribution's own build of the pinned
     release, with the arguments of the earlier rows (`vm/fstests-ubuntu.sh` with
     `MOOB_DISTRO_KERNEL`); the existing 7.3 fstests runs were on upstream 7.3.3 and 7.3.4 and are
     not counted for these releases. Results: journal 0360.
4. **A weekly drift job** (`.github/workflows/distro-drift.yml`, `vm/distro-drift.sh`), as
   `ubuntu-drift.yml` does for Ubuntu: in each distribution's pinned image, with today's
   mirrors, it installs the headers of the newest kernel, checks that the list names it, and
   builds the layer. It fails when a distribution moves outside its entry (7.4, an `arch2`
   rebuild) or when a new 7.3 release no longer builds. It runs no suite.
5. **The documents name the tested release**, as ADR-0036 item 3 asks. Moving a native job's
   pinned release (for instance because Tumbleweed's history snapshot expires, item 7) is a pull
   request that reruns rule 3's fstests on the new release.
6. **When a distribution leaves 7.3**, its entry stops matching: DKMS and `make install` refuse
   the new kernel (exit 77 from DKMS), the drift job fails that week, and a 7.4 row needs its own
   decision, a 7.4 KASAN leg and rule 3's evidence. The module is never built for an unlisted
   series. The 7.3 entry is removed under rule 3 when no supported distribution ships 7.3,
   announced in the changelog one release ahead.
7. **Tumbleweed's packages expire upstream.** `download.opensuse.org/history/` kept snapshots
   from 2026-11-23 to 2026-12-16 on 2026-12-19, about three weeks. The CI job keeps the pinned
   kernel packages in the Actions cache (`actions/cache`, key by release), and the toolchain
   falls back to today's Tumbleweed when the snapshot is gone. If the cache is evicted after
   the snapshot is gone, the job fails at the download, and item 5 applies. Arch's packages
   (Arch Linux Archive) and Fedora's (Koji) stay downloadable.

## Alternatives

- **Exact releases**, as for Debian. Rejected: the list would trail each distribution by a week
  or two, and three fstests reruns per release.
- **One `*` per entry**, keeping ADR-0036's syntax. Rejected: it cannot name both varying numbers
  (`7.3.*-arch1-1` misses `7.3.6-arch1-2`).
- **`arch*` instead of `arch1`.** Wider, and Arch had no `arch2` release in 7.3; left to a later
  entry if one appears.
- **Count the upstream 7.3.3 and 7.3.4 fstests runs for these rows.** Rule 3 records fstests per
  kernel added, and the earlier precedents ran them on the release added (journals 0275, 0281,
  0287); only KASAN has a series rule (ADR-0049 item 2).
- **A KASAN build of each distribution's configuration.** Rejected in ADR-0049: the upstream
  build of the series is that check.
- **A VM of each distribution's own user space for the suite.** The installed packages are
  tested so (`make rpm-test`, `make arch-test`); the suite needs only the kernel, and staging it
  in one image keeps the harness of the other native jobs.

## Consequences

- DKMS builds the module on an updated Arch, Fedora 45 or Tumbleweed host while it runs a 7.3
  kernel; `make install` and `moobfs mount` accept those releases.
- The supported set includes releases the suite never ran on; the tested releases are named
  everywhere the list is stated, and the weekly build catches changes of form only.
- Stage 3 (ADR-0049): these rows are now in "the full matrix" (item 2: each passes the native
  suite in CI); item 3's install test exists for each (`make rpm-test` on Fedora 45 and
  Tumbleweed, `make arch-test` on Arch); item 4, the kernel upgrade with DKMS, is not done for
  them; and `.rpm` is again among stage 3's deliverables, whose channels (COPR, OBS) need the
  maintainer's accounts (ADR-0056 decision 8). The AUR package (ADR-0057 decision 6) can be
  published once a tag carries the Arch entry.
  *Note, 2026-12-21 (journal [0360](../history/0360-matrix-arch-fedora-tumbleweed.md), "Kernel
  upgrade with DKMS on the three rows"):* item 4 now runs in `make rpm-test` and `make arch-test`.
  It is met on Fedora 45 (7.3.9 to 7.3.10 by dnf, built and signed by the `kernel-install` plugin)
  and on Arch (7.3.8 to 7.3.9 by pacman, built by the dkms hook, under the test-only override
  while the tag predates the row), and on Tumbleweed (7.3.8 to 7.3.9 by zypper, built and signed
  by `dkms.service` at the first boot, after the administrator's documented step `systemctl
  enable dkms.service`: its kernel scriptlets do not call `kernel-install` on a GRUB system, and
  the package does not enable the service, by the maintainer's decision of 2026-12-21), each
  with a negative round.
- `make rpm-test` no longer overrides `BUILD_EXCLUSIVE_KERNEL`; `make arch-test` still does
  while the PKGBUILD's tag, `v0.7.0-experimental`, predates the Arch entry.

*Note, 2026-12-25:* the PKGBUILD now takes `v0.8.0-experimental`, which carries the Arch row;
`make arch-test` passed with the package's own list, without the test-only override (journal
0376).
