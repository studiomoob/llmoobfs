# 0325 — Batch b53 merged, the fuzzing snapshot moved, and the DKMS kernel-upgrade step

Started: 2026-12-11, about 13:55 Brasília time. Status: **in progress** on branch
`claudiofp/b54-dkms-matrix`. Written by Claude Code (an AI assistant) for the maintainer. Effort
recorded: calendar time.

## Batch b53 merged

Pull request #232 carried journals 0323 and 0324: the stage-3 audit, ADR-0049, the fix R1 to
`layer/index.c`, the four exceptions and S11. All 25 checks passed, including the four KASAN
legs (6.12, 7.0.14, 7.3.3 and 7.3.4) and the six `Native Linux VM` jobs. The maintainer
approved the merge. It entered `main` on 2026-12-11 at 13:54 BRT as merge commit `32057c0`.

## The fuzzing snapshot

R1 changed `layer/`, so by ADR-0049 item 1 the rounds on `main-982bea0` no longer count. A new
snapshot, `main-32057c0`, was prepared on the dedicated host with the same script as
`main-982bea0` (journal 0322): a source archive of `32057c0` (`git archive`), the syzkaller
kernel 6.12.116 built there, and the descriptions checked against the repository's.

On 2026-12-11 the preparation ran from 13:54 to 14:31 BRT and exited 0. The source files were
unchanged by it (`sha256sum` before and after), and the syzkaller descriptions it installed,
`moobfs.txt` and `moobfs.txt.const`, equal the repository's. A 600-second smoke run on a copy
of the snapshot ended at 14:49 with exit 0: corpus 354, coverage 10 756, 19 882 executions, no
crash. The scheduled round's script, `nightly-host.sh`, now points to `main-32057c0`; the
previous one is kept as `nightly-host-982bea0.sh`.

Journal 0323 said the count starts with the first weekly round on a snapshot that holds b53.
The snapshot was ready before the round of Sunday 2026-12-13, so that round can be the first
of the four, and the round of 2027-01-03 the fourth, if `layer/` does not change and no round
leaves an open report.

## Scope of this batch

Items 5 and 6 of journal 0323, with no change to `layer/`, so the count above is not restarted:

- item 5: the DKMS kernel-upgrade step in a VM;
- item 6: stage 2 repeated on Debian 14 (7.3) and Ubuntu 26.04 (7.0).

## Item 5: kernel upgrade with DKMS

ADR-0049 item 4 asks for one VM step for each packaged distribution: install, upgrade to a newer
kernel of the same series, reboot, and check that the module rebuilds, loads and mounts. Only
Debian 13 has packages today, so the step is Debian 13's; Debian 14 and Ubuntu 26.04 get theirs
with item 6.

### Design

`make package-test` already installed the packages under Secure Boot and turned the guest's
automatic kernel upgrades off, so that the image's 6.12.113 stayed booted (journal 0273). The
new step is a phase 2 of the same test rather than a new test, because it needs what phases 0
and 1 set up: the DKMS key enrolled in the MokList, the two users and the data whose oracle is
known.

- End of phase 1, after the purge and the `make install` check: the package installed again,
  the layer mounted and checked against the oracle, then `apt-get install` of
  `linux-image-6.12.115+deb13.1-amd64` and its headers, version `6.12.115-2`, the build that
  `vm/Dockerfile` already uses. That release is listed in `scripts/supported-kernels`, so DKMS's
  hook must build and sign the module for it; the test checks `dkms status`, the module file
  under `/lib/modules/<release>/updates/dkms/`, that it equals DKMS's build, its signer and its
  `vermagic`.
- Then `linux-image-amd64` and `linux-headers-amd64`, Debian's newest kernel at the time of the
  run. If its release is not listed, apt must still succeed and DKMS must build nothing for it
  (`KERNEL_UNLISTED_SKIPPED`); if a later list names it, the test requires a signed build
  instead (`KERNEL_NEWEST_LISTED`). The release is read from the regular expression in the
  installed `dkms.conf`, so the test follows the list without a copy of it.
- GRUB's default is set to 6.12.115, and the host reboots the guest; the MOK is not enrolled a
  second time (`vm/install-test/in-container.sh` enrols only before phase 1).
- Phase 2: booted into 6.12.115 under Secure Boot with lockdown, the DKMS build loads, and the
  layer's data gives the oracle's query, bob's refusal and the same `moobfs-check` report.

Alternative not taken: a pinned snapshot of the Debian archive for the newest kernel. The point
of that half of the step is what an administrator meets on the day, so the test takes the
archive as it is and accepts either outcome, each with its own check.

### Runs

On the dedicated host, 2026-12-11 BRT, branch `claudiofp/b54-dkms-matrix` at `bae2b77`:

| Run | Time | Result |
| --- | --- | --- |
| `make package-test` | ends 15:03, 705 s under KVM | `MOOBFS_PACKAGE_PASS`; `KERNEL_UPGRADE_BUILT: 6.12.115+deb13.1-amd64 ... moobfs_layer.ko.xz`; `KERNEL_UNLISTED_SKIPPED: 6.12.121+deb13-amd64 installed by apt, exit 0`; `SIGNED_LOADED: 6.12.115+deb13.1-amd64`; `VERIFIED: kernel-upgraded; 20 decisions equal to the oracle` |
| the same, negative (`AUTOINSTALL="no"` in `packaging/debian/moobfs-dkms.dkms.in`) | ends 15:16 | phases 0 and 1 as before up to `VERIFIED: reinstalled`, then `MOOBFS_PACKAGE_FAIL: dkms status: moobfs/0.5.0~c6test1, 6.12.113+deb13-amd64, x86_64: installed`: no build for 6.12.115 |

### Changes

- `vm/package-test/guest.sh`: `built_for()`, `kernel_upgrade()` at the end of phase 1, and
  `phase2()`.
- `vm/install-test/in-container.sh`: the package test has phases 0, 1 and 2; the MOK is enrolled
  only before phase 1.
- `docs/operations.md`, "Kernel upgrades"; `docs/testing.md`; `CHANGELOG.md`;
  `docs/distribution-strategy.md` §8 status line; `docs/references.md` §72.

### Limits

- Debian 13 only, in a VM, on one upgrade (6.12.113 to 6.12.115). Real hardware and the other
  distributions are not covered.
- The newest kernel half depends on the Debian archive of the day; on 2026-12-11 it was
  6.12.121, unlisted.
- An upgrade across series (6.12 to 7.3) is not tested: Debian 13 does not ship one.

## Item 6: stage 2 on Debian 14 and Ubuntu 26.04 (decisions)

Today only `make vm-test`, KASAN and fstests run on 7.3 and Ubuntu's 7.0, and `make vm-test`
boots the distribution's kernel under a busybox initramfs, not the distribution itself. Every VM
test that installs something is tied to the Debian 13 cloud image (`vm/install-test/`). Decided
by the maintainer on 2026-12-12:

- **Scope per distribution:** `make package-test` in full on that distribution's own cloud image
  (install, two users, package upgrade and roll back, backup and restore, Secure Boot and DKMS)
  plus its kernel-upgrade phase. This is ADR-0049 item 3 as written. The workspace and
  container tests stay Debian 13's.
- **Packages:** the same pair built on Debian 13 (`moobfs-dkms` is `Architecture: all` and its
  kernel list already names 7.3.3, 7.3.4 and `7.0.0-*-generic`), installed and tested on each
  distribution. No per-distribution build or apt suite; ADR-0041 is unchanged.
- **Debian 14:** a sid cloud image of a fixed date, with 7.3.3 and 7.3.4 from snapshot.debian.org
  as `vm/Dockerfile` uses them; the kernel upgrade is 7.3.3 to 7.3.4. Debian 14 ("forky") has no
  7.3 of its own yet.
- **Ubuntu 26.04:** the resolute cloud image with 7.0.0-43-generic; the kernel upgrade goes to a
  newer `7.0.0-N-generic`. Every such N is listed (ADR-0036), so on Ubuntu the newest-kernel
  check always takes the listed branch.

None of this touches `layer/`. Alternatives not taken: the whole of stage 2 (workspace and
container tests too) on each distribution, which ADR-0049 does not ask for; a build per
distribution; a forky image, which would install 7.3 from sid anyway.

## Public surfaces brought up to date (2026-12-12)

The README's boxes, in both languages, still said "tested on one kernel series (6.12)", true
until journal 0277 (2026-11-09); they now name the three series. The README's status list, the
status pages and the site's journey had nothing on stage 3; each now says what ADR-0049 asks
and what is done and left, in both languages. The site's journey has the milestones of
2026-12-09 (ADR-0049) and 2026-12-11 (kernel upgrade with DKMS), generated by
`scripts/site-journey.py`. The old wordings of the boxes are in `docs/retired-claims.txt`;
`scripts/check-retired-claims.sh` passes.
