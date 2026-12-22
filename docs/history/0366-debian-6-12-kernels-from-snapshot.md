# 0366 — Debian's 6.12.111, 6.12.113 and 6.12.115 from trixie-security's snapshot

Started: 2026-12-22, 11:10 Brasília time. Draft written by 11:50 (read from `date`). Status: **done** (ended 2026-12-22, 17:55 Brasília time): the change, its
references and documents are committed and the host runs below passed. Branch
`claudiofp/debian-snapshot-pins`, from `origin/main` at `cdc1df79`; pull request 252, opened on
2026-12-22 by the coordinating session with the maintainer's approval. Written by
Claude Code (an AI assistant, a subagent of the maintainer's session) for the maintainer. Effort
recorded: calendar time, most of it waiting for the shared host's VM lock. Estimated effort: S.

## Goal

On 2026-12-22 at 11:04 the full `make vm-test` of the release commit (journal 0365's run on the
test host) failed after 23 s with exit 2 while building the image:
`E: Unable to locate package linux-headers-6.12.111+deb13-amd64`. Debian's mirrors no longer
carry the three 6.12 kernels the VM suite pins: at 11:16 `deb.debian.org` listed
`linux-headers-6.12.107+deb13-amd64` and `6.12.117+deb13-amd64` in `trixie/main`, nothing in
`trixie-updates`, and only `6.12.122+deb13-amd64` in `trixie-security`. `make vm-test`'s default
(6.12.111, the required check `Native Linux VM`), the CI jobs on 6.12.113 and 6.12.115, the
mutation workflow (6.12.113) and the exploratory s390x case (6.12.111) all install from there.
The goal is to make those builds install the same pinned packages again without changing any
kernel version; changing the default kernel is the maintainer's decision.

## Decisions

- **The default kernel stays 6.12.111 until the tag (maintainer's decision, 2026-12-22).** The
  tag `v0.8.0-experimental` is tested on the matrix already validated, now served from the
  snapshot; moving the default to 6.12.122 (the kernel trixie-security ships today) would change
  the list of supported kernels and need new full and KASAN runs during the campaign. 6.12.122
  enters the matrix as the first step after the tag, with its own full run and KASAN.
- **The source is trixie-security, not trixie.** The snapshot API
  (`/mr/package/linux/<version>/binfiles/<package>/<version>?fileinfo=1`) shows each headers
  package first in `debian-security` (6.12.111-1 at `20260929T095154Z`, 6.12.113-1 at
  `20261016T133910Z`, 6.12.115-2 at `20261102T161514Z`) and later in the `debian` pool through
  proposed updates; `trixie`'s own `Packages` at five times from 2026-10-15 to 2026-12-15 never
  listed any of the three (6.12.94, 6.12.107, then 6.12.117). The packages were always installed
  from trixie-security (journals 0203 and 0277 say so), so the snapshot of that suite serves the
  same files.
- **One time for all three, `20261215T000000Z`.** trixie-security kept every earlier 6.12 build
  in its index until the snapshot of `20261222T000000Z`; at `20261222T120000Z` it lists 6.12.122
  only. The snapshot of 2026-12-15 lists the three at the pinned versions, so one line serves
  every case; it is still written per case, as the 7.3 cases do, so a case can move alone later.
  The s390x case of 6.12.111 has the same failure (the live s390x index lists 6.12.122 only) and
  gets the same line; the snapshot's `binary-s390x/Packages.xz` lists its pair.
- **`check-valid-until=no` is needed for trixie-security too.** The snapshot's `Release` says
  `Valid-Until: Mon, 21 Dec 2026 21:28:00 UTC`, already past; apt would refuse it otherwise. The
  signature is still checked against the keys apt trusts in the image (Debian's archive keyring),
  as for the 7.3 cases; the builds below verified it.
- **The pins are unchanged** (`name=version`); the image's own sources stay, so everything else
  still comes from the live mirror as before. `vm/apt-install.sh` needs no change: the source
  file is written by the `case` before it runs, its `apt-get update` with
  `APT::Update::Error-Mode=any` fetches the snapshot's index with the others, and its Ubuntu
  fallback does not apply to Debian.
- **Prior art:** the 7.3.3 and 7.3.4 cases (journals 0284 and 0287) and `scripts/apt-debs.sh`
  already use snapshot.debian.org this way; the service is cited in `docs/references.md` §57, and
  the security archive's facts used here in the new §104.

## Changes

- `vm/Dockerfile`: the cases `6.12.111`, `6.12.113`, `6.12.115` and `s390x:6.12.111` write
  `deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261215T000000Z/ trixie-security main`
  to `/etc/apt/sources.list.d/moob-snapshot.list`; the header comment says why.
- `docs/references.md` §104.
- `docs/testing.md` (where the five pinned pairs come from), `docs/development.md` (the image
  `make vm-test` builds), `docs/operations.md` (a dated note before the command that installs a
  listed kernel by hand, which failed the same way: it now adds the same snapshot source first).
- `CHANGELOG.md`, `docs/history/README.md`.

Second round, 2026-12-22 from 13:30, at the coordinator's request after `main`'s "Static analysis" workflow (run
51076562168, after the merge of PR 251; the CI workflow's run is 51076562535) also failed: `tests/static/Dockerfile`
installs `linux-headers-6.12.113+deb13-$arch=6.12.113-1` from the live mirror ("Unable to
locate package").

- `tests/static/Dockerfile`: the same source line, written in the first `RUN` before its
  `apt-get update` (that image calls `apt-get` directly, not `vm/apt-install.sh`); the pin and
  the rest of the command are unchanged. The snapshot's `binary-arm64/Packages.xz` lists the
  arm64 headers too, so the image still builds on arm64. `make static`, `make mutants-check`
  (`Makefile`: the same `tests/static/Dockerfile`) and `.github/workflows/static.yml` use it;
  `.github/workflows/mutation.yml` uses `make vm-test` on 6.12.113, fixed by the first round.
- The cloud-image harnesses, which install headers or kernels of the 2026-10-21 Debian 13 image
  from the live mirror: `vm/install-test/guest.sh`, `vm/workspace-test/guest.sh`,
  `vm/fm-test/guest.sh`, `vm/bench-test/guest.sh` (6.12.113 headers),
  `vm/container-test/guest.sh` (6.12.111 image and headers) and `vm/package-test/guest.sh`
  (6.12.113 headers in phase 0 and phase 1's upgrade to 6.12.115-2, which uses phase 0's
  indexes; only when `MOOB_DISTRO` is `debian13`) write the same line before their first
  `apt-get update`. `vm/apt-test/guest.sh` and `vm/apt-test/live.sh` write it before the
  headers and remove it right after, so the archive checks that follow (signatures, `Signed-By`,
  `live.sh`'s "no W: or E: line from `apt-get update`") see the image's own sources only, as
  before. `scripts/repro-ko.sh` (`make repro-test`) writes it in both of its containers before
  `apt-get update`; both runs see the same sources, so their package lists stay comparable.
  Each change is one line written before an existing `apt-get update`; none changes a pin.
- `git grep` for `linux-headers-` and `linux-image-` outside `docs/` found no other install of
  these versions: `vm/fstests-ubuntu/Dockerfile`, `vm/ubuntu-drift.sh`, `vm/arch-test` and
  `vm/distro-kernel.sh` install Ubuntu or Arch kernels; `packaging/debian/control` only
  recommends `linux-headers-amd64`.

## Evidence

- Snapshot indexes, downloaded on 2026-12-22 from 11:12: `dists/trixie-security/main/binary-amd64/Packages.xz`
  and `binary-s390x/Packages.xz` of `debian-security` at `20261215T000000Z` contain
  `linux-image-` and `linux-headers-` `6.12.111+deb13-amd64` 6.12.111-1, `6.12.113+deb13-amd64`
  6.12.113-1, `6.12.115+deb13.1-amd64` 6.12.115-2 and the same for s390x, plus
  `linux-headers-<release>-common` and `linux-kbuild-<release>` of each (the headers' dependencies).
- Negative: without the line, the image build of `make vm-test` (6.12.111) failed on the test
  host on 2026-12-22, 11:04:11 to 11:04:34 Brasília time, exit 2, with the `apt` error quoted in
  the goal (`~/rel080-vmtest.log` there, journal 0365's run).
- Local: `make lint` exit 0; `sh -n` on the Dockerfile's `RUN` command, with its continuation
  lines joined: no error; `git diff --check` clean; `sh scripts/check-retired-claims.sh`:
  `RETIRED_CLAIMS_OK`. Nothing was installed on the workstation.
- On the test host (KVM, `MOOB_VM_KVM=1`, CPUs 0-3 under `taskset`, each run under the shared
  VM lock while the stage-3 campaign ran on CPUs 4-7), commit `627e0f64`:

  Queued at 11:16:42 (`~/snap0366-run.sh`, log `~/snap0366.log`): full `MOOB_VM_KVM=1 make
  vm-test` on 6.12.111, 6.12.113 and 6.12.115, one after the other, each under the lock. Commit
  `627e0f64` (a local commit from before the branch was rebased and signed) has the same
  `vm/Dockerfile` as the branch's `de10629f`. **All three passed**, each building its image with
  the kernel and headers fetched from the snapshot: 6.12.111 rc 0, 15:03:55 to 15:36:50 (1975 s);
  6.12.113 rc 0, 16:22:03 to 16:50:22 (1699 s); 6.12.115 rc 0, 17:15:57 to 17:47:55
  (1918 s); each with `MOOBFS_VM_PASS`, `MOOBFS_ACCEPTANCE_PASS` and `MOOBFS_LAYER_PASS` and no
  `MOOBFS_VM_FAIL` (calendar time, Brasília).

  Second round, queued at 13:48:12 (`~/snap0366b-run.sh` in a second worktree `~/snap0366b` at
  commit `47228750`, before the rebase; the branch's `0a6324f5` and `b011b406`; log
  `~/snap0366b.log`): `make static` as `scripts/static-analysis.sh` does it, but with the image
  built by the legacy builder with `--cpuset-cpus 0-3` (tag `moobfs-static-0366`) and the
  container run with `--cpuset-cpus 0-3`: image build rc 0 (849 s), run rc 0 (1526 s), ending
  16:02:16; then `make workspace-test`: rc 0, 16:50:22 to 16:56:56 (394 s),
  `MOOBFS_WORKSPACE_PASS` on Debian 13 with kernel 6.12.113 from the snapshot.

- **s390x, on the IBM LinuxONE host** (s390x, 2 vCPU, 8 GB, Docker with KVM), 2026-12-22. Negative, at
  14:06 Brasília time, from the indexes: the live trixie-security s390x `Packages.xz` lists only
  `linux-{image,headers}-6.12.122+deb13-s390x`, trixie only 6.12.107 and 6.12.117, while the
  snapshot `debian-security/20261215T000000Z` lists 6.12.111 among others (no failing build was
  run). Positive, at `9c842970` of this branch: `MOOB_ARCH=s390x MOOB_VM_KVM=1 MOOB_ONLY="ext4
  btrfs xfs attrlist" sh vm/run.sh` rebuilt `moobfs-m1-test-s390x`; apt fetched
  `linux-image-6.12.111+deb13-s390x` and `linux-headers-6.12.111+deb13-s390x` 6.12.111-1, with
  `-common` and `linux-kbuild`, from the snapshot; the guest ran `6.12.111+deb13-s390x`; rc 0,
  `MOOBFS_ONLY_PASS: steps ext4 btrfs xfs attrlist (not a complete run)`, 119 PASS lines and no
  FAIL, 14:06:46 to 14:11:55 (309 s). Four steps only, without KASAN; s390x stays exploratory
  (journal 0280). Run by Claude Code for the maintainer.

- *Review, 2026-12-22:* an independent read of the diff by a fresh Claude Code subagent (no
  human reviewer) found no defect in the code: every place outside `docs/` that installs
  6.12.111, 6.12.113 or 6.12.115 adds the line before its first `apt-get update`; no file uses
  `trusted=yes` or allows unauthenticated packages, so the snapshot's signed InRelease is
  checked; the snapshot lists every pinned package for amd64, arm64 and s390x. It found five
  stale sentences in this journal, corrected the same day.

## Limitations

- Tags made before this change cannot build their Debian 6.12 images any more: `make vm-test`
  from `v0.6.1-experimental` or `v0.7.0-experimental` stops at the image build ("Unable to locate
  package"). This breaks step A2 of the reproduction call (issue #195), which pins
  `v0.6.1-experimental`; the call is to be moved to the first tag with this change.
  A note saying so was posted on the issue on 2026-12-22 with the maintainer's approval
  (<https://github.com/studiomoob/llmoobfs/issues/195#issuecomment-7963837029>); its text is
  updated when the tag `v0.8.0-experimental` exists.
- The fix depends on snapshot.debian.org being reachable, as the 7.3 cases already did. It is
  slower than the mirror; a failed fetch fails the build after `vm/apt-install.sh`'s retries.
- The hand-install command of `docs/operations.md` was not run on a Debian host; the same source
  line was exercised only by the Docker builds above.
- Of the cloud-image harnesses changed in the second round only `make workspace-test` ran on
  the test host (passed, above); install, package, apt, apt-live, fm, bench, container and repro tests
  were not run. The s390x case ran four suite steps only, without KASAN (above).
- Pull request 252's CI on `9c842970` passed the three `Native Linux VM` jobs on 6.12.111,
  6.12.113 and 6.12.115 and the static job.

## Next step

Merge pull request 252 (approved by the maintainer on 2026-12-22, after its CI). The
default kernel stays 6.12.111 until the tag `v0.8.0-experimental` (decision below); 6.12.122, the
one trixie-security ships, enters the matrix as the first step after the tag.
