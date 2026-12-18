# 0325 — Batch b53 merged, the fuzzing snapshot moved, and the DKMS kernel-upgrade step

Started: 2026-12-11, about 13:55 Brasília time. Status: **closed**: merged on 2026-12-12 (pull request #234, merge commit `3f6fb872`); branch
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

## Item 6: implementation and runs

### Design

- `MOOB_DISTRO` (`debian13`, the default, `sid` or `ubuntu2604`) chooses the cloud image in
  `vm/install-test/in-container.sh`, pinned by checksum. The sid image is the daily
  `20261212-2690` (SHA-512); Ubuntu's is `release-20261129` (SHA-256). Images other than Debian
  13 are accepted only with `MOOB_TEST=package`.
- A phase `p` runs first on those images. It installs the listed start kernel and makes it GRUB's
  default: `7.3.3-1` from snapshot.debian.org on sid (the archive of 2026-11-10 and 2026-11-12),
  `7.0.0-43.43` on Ubuntu. Then the host reboots the guest. Phase 0 then removes the image's
  other kernels (sid's 7.3.8, Ubuntu's 7.0.0-44), so the kernel upgrade later installs a kernel
  that was not there before.
- The test no longer assumes Debian's details. It finds the GRUB entry in `grub.cfg` (the
  submenu and "with Linux <release>") and the DKMS signing certificate. On Ubuntu, DKMS signs with
  shim-signed's key, `/var/lib/shim-signed/mok/MOK.der`, not `/var/lib/dkms/mok.pub`, and that
  certificate is the one enrolled in the MokList. The signer is compared by its common name
  (`openssl x509`).
- `moobfs-dkms` recommends `linux-headers-amd64 | linux-headers-generic`. On Ubuntu that pulls
  the newest headers when the package is installed, and DKMS builds for every installed listed
  kernel with headers. So `dkms status` may show other listed kernels. The test accepts them only
  if each is the same version and passes the same checks (file, cmp with DKMS's build, signer,
  `vermagic`).

### Runs

On the dedicated host, 2026-12-12 BRT, same `.deb` pair on all three images:

| Run | Commit | Ends | Result |
| --- | --- | --- | --- |
| sid | `9dbceac` | 06:24, 949 s under KVM | `MOOBFS_PACKAGE_PASS`; 7.3.3 to 7.3.4, `KERNEL_UNLISTED_SKIPPED: 7.3.8+deb14-amd64` |
| Ubuntu, first try | `9dbceac` | 06:37 | `MOOBFS_PACKAGE_FAIL`: `dkms status` also showed 7.0.0-44, already in the image, with headers pulled by the new Recommends |
| Ubuntu, second try | `4a82daf` | 06:50 | `MOOBFS_PACKAGE_FAIL`: the module was signed by "moobfs-test Secure Boot Module Signature key" (shim-signed's) and the test looked for `/var/lib/dkms/mok.pub` |
| Ubuntu | `21cf83e` | 07:12, 1289 s | `MOOBFS_PACKAGE_PASS`; shim-signed's MOK enrolled; unsigned build refused; 7.0.0-43 to 7.0.0-44; `KERNEL_NEWEST_LISTED: 7.0.0-48-generic` built and signed |
| Debian 13, again | `21cf83e` | 07:25, 739 s | `MOOBFS_PACKAGE_PASS`; 6.12.113 to 6.12.115; 6.12.121 skipped |
| sid, again | `21cf83e` | 07:39, 837 s | `MOOBFS_PACKAGE_PASS`; `OTHER_KERNELS_REMOVED: linux-image-7.3.8+deb14-amd64`; 7.3.3 to 7.3.4; 7.3.8 skipped |
| sid, negative (`AUTOINSTALL="no"`) | `21cf83e` + the change | 07:53 | after `VERIFIED: reinstalled`, `MOOBFS_PACKAGE_FAIL: dkms status: moobfs/0.5.0~c6test1, 7.3.3+deb14-amd64, x86_64: installed`: no build for 7.3.4 |
| Ubuntu, negative | `21cf83e` + the change | 08:12 | after `VERIFIED: reinstalled`, `MOOBFS_PACKAGE_FAIL`: builds for 7.0.0-43 and 7.0.0-48 only, none for 7.0.0-44 |

The Ubuntu negative still shows a build for 7.0.0-48. The log does not say which step made it;
the likely one is the package's own install, which builds for every listed kernel with headers
(the Recommends had pulled 7.0.0-48's) whatever `AUTOINSTALL` says. The step under test is the
kernel hook, and it built nothing for 7.0.0-44.

### Changes

- `vm/install-test/in-container.sh`, `vm/install-test/run.sh`: `MOOB_DISTRO`, the images and
  phase `p`.
- `vm/package-test/guest.sh`: per-distribution kernels, `phasep()`, `mok_cert()`,
  `signer_cn()`, `boot_default()`, the removal of the image's other kernels, and `installed()`
  accepting checked builds for other listed kernels.
- `packaging/debian/control`: the headers Recommends.
- `docs/operations.md`, `docs/matrix-and-limits.md`, `docs/testing.md`, `CHANGELOG.md`,
  `docs/distribution-strategy.md` §8.

### Limits

- In VMs only, one upgrade per distribution, within one series.
- The sid daily image is removed from cloud.debian.org after some days. The run is reproducible
  from the dedicated host's cache, or with a newer image and its checksum.
- Ubuntu's archive moves. On 2026-12-12 its newest kernel was 7.0.0-48, listed by the
  `7.0.0-*-generic` pattern, so the newest-kernel check took the listed branch. A run on another
  day may build for another N.
- On Ubuntu the build for 7.0.0-44 was made by the upgrade (`built before the image, from its
  headers: no`), as on the other two.
- Ubuntu 24.04 with the HWE kernel, also named in `docs/operations.md`, was not run.

## Batch validation before publication (2026-12-12)

On the dedicated host, at commit `23a626c`, one job at a time (the later commits change only
documentation and the site):

| Run | Time (BRT) | Result |
| --- | --- | --- |
| full `MOOB_VM_KVM=1 make vm-test` (Debian 6.12.111) | 08:14–08:37 | rc 0, 334 `_PASS` markers, `MOOBFS_LAYER_PASS` and `MOOBFS_ACCEPTANCE_PASS` |
| full `vm/kasan-local.sh` (upstream 6.12.116, KASAN, UBSAN, lockdep) | 08:37–10:13 | `MOOBFS_KASAN_PASS`, no kernel diagnostic |
| preflight on a clone of the branch | 10:13–10:20 | `make lint`, `check-pins`, `check-retired-claims`, `site-faq --check`, `check-matrix-page`, `make checkpatch`, `make test`, `make test` with clang under ASan and UBSan, `make tools attr-tools bench-tools` with gcc and clang, and the same with gcc 16.2.0 in `debian:sid` plus `vm/build-tests.sh`: all rc 0 |
| `make man-lint` | 10:21 | rc 0 in a `debian:trixie` container with mandoc; the host has no mandoc, so the preflight's own run failed with "mandoc: not found" (rc 2) |

## Public surfaces brought up to date (2026-12-12)

The README's boxes, in both languages, still said "tested on one kernel series (6.12)", true
until journal 0277 (2026-11-09); they now name the three series. The README's status list, the
status pages and the site's journey had nothing on stage 3; each now says what ADR-0049 asks
and what is done and left, in both languages. The site's journey has the milestones of
2026-12-09 (ADR-0049) and 2026-12-11 (kernel upgrade with DKMS), generated by
`scripts/site-journey.py`. The old wordings of the boxes are in `docs/retired-claims.txt`;
`scripts/check-retired-claims.sh` passes.

After item 6 the same surfaces say that the package test with the kernel upgrade passes on all
three distributions, and the site's journey has the milestone of 2026-12-12. The wordings that
listed it as left are in `docs/retired-claims.txt`.

## AI review of the batch and its fixes (2026-12-12)

Reviewer: Claude Code (an AI assistant, model Claude Opus 5.5), following the procedure that
batch b55 proposes (`docs/ai-review.md`, journal 0329): a review run over `main...` this branch,
then a verifier in a separate session. No human review. The diff holds no kernel code; four
findings, all real and low, none dismissed by the verifier:

- **V1** (the verifier's): `kernel_upgrade` only printed `prebuilt=yes`. Had the archive's newest
  headers been `$KVER2`'s, the package install would have built the module for it before the
  upgrade, and `KERNEL_UPGRADE_BUILT` would have passed with DKMS's kernel hook off, so the
  `AUTOINSTALL="no"` negative round would have passed. It did not happen on the recorded runs
  (each printed `prebuilt: no`). Fixed: that build is removed with `dkms remove` before the
  upgrade, and the step fails if it stays listed.
- **F1**: `MOOBFS_PACKAGE_PASS` said "skipped an unlisted one" also on runs where Debian's newest
  kernel was listed (Ubuntu's), which print `KERNEL_NEWEST_LISTED` instead. Fixed: the line names
  both outcomes.
- **F2**: the header of `vm/install-test/in-container.sh` named only the Debian 13 image. Fixed.
- **F3**: "built before the image" in `KERNEL_UPGRADE_BUILT` was ambiguous. Reworded.

The package test is run again on the three distributions after the fix, with the negative round
on one; results below when they end.

*Results, 2026-12-12, on the dedicated host (CPUs 0-3, beside the syzkaller campaign of journal
0327).* The tree was `23a626c2f` with `vm/package-test/guest.sh` and
`vm/install-test/in-container.sh` as in `c63df373` (checked byte for byte), one run at a time:

| Run | Time | Result |
| --- | --- | --- |
| Debian 13 | 12:42-13:00 | `MOOBFS_PACKAGE_PASS`; `KERNEL_UPGRADE_BUILT: 6.12.115+deb13.1-amd64 ... removed first: no`; `KERNEL_UNLISTED_SKIPPED: 6.12.121+deb13-amd64` |
| Debian sid | 13:00-13:21 | `MOOBFS_PACKAGE_PASS`; `KERNEL_UPGRADE_BUILT: 7.3.4+deb14-amd64 ... removed first: no`; `KERNEL_UNLISTED_SKIPPED: 7.3.8+deb14-amd64` |
| Ubuntu 26.04 | 13:21-13:51 | `MOOBFS_PACKAGE_PASS`; `KERNEL_UPGRADE_BUILT: 7.0.0-44-generic ... removed first: no`; `KERNEL_NEWEST_LISTED: 7.0.0-48-generic` |
| sid, negative (`AUTOINSTALL="no"`) | 13:51-14:08 | fails as required, after `VERIFIED: reinstalled`: `MOOBFS_PACKAGE_FAIL: dkms status: moobfs/0.5.0~c6test1, 7.3.3+deb14-amd64, x86_64: installed` (no build for 7.3.4) |

No run had a build made at install for the target kernel, so the new removal did not act; the
check that it would is the code path itself, not exercised here.

## Merged (2026-12-12)

With the maintainer's approval after the required checks passed, pull request #234 was merged
with a merge commit at 17:18 Brasília time (`3f6fb872`); the checks on `main` after the merge
passed. Ended: 2026-12-12, 17:20 Brasília time (calendar time from 2026-12-11, 13:55).

## Repository setting: the labeler and first-interaction workflows (2026-12-12)

Since 2026-12-02 the `Labeler` and `First interaction` workflows had failed at startup on every
pull request and issue, with no job run. GitHub blocks `pull_request_target` in public
repositories from that date unless an Actions event policy allows it. With the maintainer's
go-ahead, a repository policy (`POST /repos/{owner}/{repo}/actions/policies`, rule
`restrict_action_events`) now allows `pull_request_target` and `issues` for those two workflow
files only (`.github/workflows/labeler.yml`, `.github/workflows/first-interaction.yml`); no other
workflow may use the event. Not yet seen working: the next pull request will show it.

