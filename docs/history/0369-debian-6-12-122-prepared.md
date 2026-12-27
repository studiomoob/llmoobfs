# 0369 — Debian's 6.12.122 prepared for the matrix, to merge after the tag

Started: 2026-12-23, 07:05 Brasília time (read from `date`). Status: **done** (2026-12-24, 08:20): with M1 left out from 6.12.117, rule 3's three
runs passed on 6.12.122 and the conditional commit is **confirmed**; the pull request waits
for the tag `v0.8.0-experimental`. The first vm-test (07:31 on 2026-12-23) had failed in the M1
phase (below). Branch `claudiofp/debian-6-12-122`, from
`origin/main` at `6c787484`. Written by Claude Code (an AI assistant, a subagent of the
maintainer's session) for the maintainer. Estimated effort: S (hours of work; the runs take
about seven hours of calendar time on the shared host). Effort recorded: calendar time.

## Goal

Journal 0366 recorded the maintainer's decision of 2026-12-22: the default kernel stays
6.12.111 until the tag `v0.8.0-experimental`, and Debian's 6.12.122, what trixie-security ships
and so what an updating Debian 13 host runs today, enters the matrix as the first step after the
tag, with its own full run and KASAN. This branch prepares that step so it can merge right after
the tag. **It must not merge before the tag.**

## Decisions

- **Packages and source.** `linux-image-6.12.122+deb13-amd64=6.12.122-1` and
  `linux-headers-6.12.122+deb13-amd64=6.12.122-1` (not a `+deb13.1` rebuild), from
  trixie-security's snapshot of `20261222T120000Z`, with `check-valid-until=no`, the pattern of
  journal 0366. The snapshot API shows the headers first in `debian-security` at
  `20261216T150903Z`; `20261222T120000Z` is the first snapshot that journal 0366 found serving
  6.12.122 as the only 6.12 headers, which is what the live mirror serves today. Its
  `Valid-Until` is 2026-12-29, so without the option the build would break in a week. The
  2026-12-15 snapshot of the other three cases does not list 6.12.122; the line is per case, as
  journal 0366 kept it, so the other cases are unchanged.
- **The default kernel and the required checks are unchanged.** `Native Linux VM` stays on
  6.12.111; the new job `Native Linux VM (Debian 6.12.122)` is not a required check (the branch
  protection is the maintainer's to change).
- **No entry in `scripts/supported-kernels` before rule 3's evidence.**
  `docs/compatibility.md` §1 rule 3 needs one fstests `quick` run per lower filesystem plus the
  full suite. The entry and the surfaces that state the supported kernels go in a separate
  commit, which this journal marks as conditional on those runs passing.
- **KASAN on upstream 6.12.122, by hand.** For Debian's 6.12 builds the KASAN column of
  `docs/compatibility.md` is "no (distribution kernel)": the KASAN job runs the upstream 6.12.116
  pin, and journal 0277 added 6.12.115 with the batch's KASAN run on that pin. 6.12.122 is six
  stable releases past 6.12.116, so the run that stands for it here is `vm/kasan-local.sh` with
  the 6.12 leg's pin changed, on the host only, to `linux-6.12.122` (SHA-256 from kernel.org's
  `sha256sums.asc`, `docs/references.md` §104). The workflow's pin is not changed: it is shared
  with KCSAN, coverage, interop, `make static` and `checkpatch.sh` (`scripts/check-pins.sh`), and
  moving it, or adding a 6.12.122 leg, is the maintainer's decision.
- **fstests on Debian's own build**, as journals 0206 and 0272 did for 6.12.113 and 6.12.115:
  the image and headers are installed on the test host from the same snapshot and booted in the
  guest with `MOOB_KVER`. The host's `GRUB_DEFAULT` names 6.12.111, so the install does not
  change what the host boots.
- **M1 is left out from 6.12.117** (maintainer's decision, 2026-12-23), as it already is on 7.x:
  `vm/in-container.sh` sets `M1=0` for any `6.12.N` with `N >= 117`, so 6.12.111, .113 and .115
  still run it. M1 is the frozen image-format prototype, not packaged (DKMS builds
  `moobfs_layer` only), and the layer does not use iomap; `vm/kasan-guest.sh` loads the layer
  alone and is not affected. The fix in `moob_iomap_begin()` (report a hole past the object) is
  left for later as a kernel correction with its regression test, negative round and KASAN;
  it is tracked in issue #254. Rejected: fixing it now, which would add a kernel correction to a
  matrix step that does not need it.

## Changes

- `vm/Dockerfile`: a `6.12.122` case; the header comment names its snapshot.
- `vm/in-container.sh`: 6.12.122 maps to `6.12.122+deb13-amd64`.
- `.github/workflows/ci.yml`: job `native_122`, "Native Linux VM (Debian 6.12.122)", like
  `native_115`, artifact `native-vm-612122-evidence`.
- `docs/testing.md` (the `make vm-test` row, the pinned pairs, the CI list),
  `docs/references.md` §104 (dated addition), `CHANGELOG.md`, `docs/history/README.md`.
- `scripts/check-pins.sh` needs no change: it checks the first image/headers pair and the base
  images, not each Debian case. `vm/run.sh` gives every 6.12 case the trixie base.

## The conditional commit

The second commit of the branch adds `6.12.122+deb13-amd64` to `scripts/supported-kernels` and
brings the surfaces of `docs/public-surfaces.md` that name the supported kernels in step. **It is
conditional on the queued runs below passing** (confirmed on 2026-12-24: all passed, below); if one fails, it is to be reverted (not
rewritten) before the pull request. It changes `docs/matrix-and-limits.md` (a row; a paragraph
line joined to keep the page at 70 lines), `docs/compatibility.md` (a table row and a note under
rule 3), `README.md` and `README.pt-BR.md` (the same four places in each), `CONTRIBUTING.md`,
`SECURITY.md`, `docs/architecture-overview.md`, `docs/faq.md` (and `site/faq.html`
regenerated), `docs/operations.md`, `docs/when-not-to-use.md`, `docs/security-operations.md`,
`docs/distribution-strategy.md`, `docs/testing.md`, `site/index.html`, `site/guide.html`,
`scripts/repro-ko.sh` (the headers version, and the 2026-12-22 snapshot as a second source line,
since the 2026-12-15 one does not list 6.12.122), `CHANGELOG.md` and three old wordings in
`docs/retired-claims.txt`. Dated records (journals, the results of PR 245's CI) keep their
wording. `vm/fstests/README.md` gets the results table once the runs end. `site/journey.html`
and the status pages state no kernel list and are unchanged; packaging reads the list.

## Evidence

- Snapshot, read with `curl` on the workstation on 2026-12-23 from 07:00 (nothing installed):
  `/mr/package/linux/` lists `6.12.122-1`; `binpackages` lists
  `linux-headers-6.12.122+deb13-amd64`; `binfiles/.../?fileinfo=1` gives `debian-security`,
  `first_seen` `20261216T150903Z`, `/pool/updates/main/l/linux`.
  `dists/trixie-security/main/binary-amd64/Packages.xz` of `20261217T000000Z`,
  `20261222T120000Z` and `20261223T000000Z` list `linux-image-6.12.122+deb13-amd64` 6.12.122-1
  (source `linux-signed-amd64 (6.12.122+1)`), `linux-headers-6.12.122+deb13-amd64` 6.12.122-1,
  `linux-headers-6.12.122+deb13-common` and `linux-kbuild-6.12.122+deb13` 6.12.122-1. Its
  `InRelease` at `20261222T120000Z`: `Date` 2026-12-22 10:04 UTC, `Valid-Until` 2026-12-29
  10:04 UTC.
- Local checks on the workstation, 2026-12-23, after each commit: `make lint` exit 0 (shellcheck
  ran); `sh -n` on `vm/in-container.sh`, `scripts/repro-ko.sh` and the Dockerfile's `RUN` command
  with its continuation lines joined: no error; actionlint (via `uvx --from actionlint-py`) on
  `ci.yml`: clean; `git diff --check` clean; `sh scripts/check-pins.sh` (online): `PINS_OK`;
  `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK` (it first caught `site/guide.html`,
  then fixed); `sh scripts/check-matrix-page.sh`: `MATRIX_PAGE_OK` (70 lines);
  `python3 scripts/site-faq.py --check`: up to date.
- Host runs: see "Queued runs".

## Queued runs

Test host (KVM, CPUs 0-3 under `taskset`, each run under the shared VM lock `~/hostvm.lock`,
while the stage-3 campaign runs on CPUs 4-7), a fresh clone `~/k122` at `d2d8f077` (the first
commit; the conditional commit changes no code the runs use except `scripts/repro-ko.sh`, which
they do not run). Script `~/k122-run.sh`, summary log `~/k122.log`, queued at 07:20:40, in this
order, stopping at the first failure:

1. `MOOB_VM_KVM=1 MOOB_DEBIAN_KERNEL=6.12.122 make vm-test` (log `~/k122-vmtest.log`, console
   copied to `~/k122-vmtest-console.log`).
2. `MOOB_KVER=6.12.122+deb13-amd64 sh vm/fstests-local.sh ~/fstests <lower> -g quick -E
   vm/fstests/exclude-quick.txt` on ext4, btrfs (plus `exclude-quick-btrfs.txt`) and xfs, with
   the host's fstests tree at `v2026.09.22` (logs `~/k122-fst-<lower>.log`, consoles and results
   copied to `~/k122-fst-<lower>-console.log` and `~/k122-fst-<lower>-results`).
3. `sh vm/kasan-local.sh` with the 6.12 leg's `KERNEL_VERSION`/`KERNEL_SHA256` changed in the
   clone only to 6.12.122 and restored after (log `~/k122-kasan.log`).

For step 2, Debian's `linux-image-6.12.122+deb13-amd64` and `linux-headers-6.12.122+deb13-amd64`
6.12.122-1 were installed on the host at 07:17–07:19 from the same snapshot (script
`~/k122-kinst.sh`, log `~/k122-kinst.log`; the source file was removed afterwards). apt also
upgraded `linux-image-amd64`, `linux-libc-dev` and `linux-perf` to 6.12.122-1 and installed
`linux-headers-6.12.122+deb13-common` and `linux-kbuild-6.12.122+deb13`. `GRUB_DEFAULT` still
names 6.12.111, which the host runs.

### Result of step 1: failed

The image built (288 s for the `apt` layer): apt read the snapshot's signed index, and the
packages came at 6.12.122-1 (fetched from `deb.debian.org`'s trixie-security, which still serves
that version; the snapshot is what keeps the build working once the mirror moves on). The modules
built against the 6.12.122 headers and the guest booted. rc 2 at 07:28:07 (447 s):
`FAIL line 62: !extent(x,&ea) && !extent(y,&eb) (errno=22)`, then `MOOBFS_VM_FAIL: reads`. That
is the M1 regression (`tests/mounted.c`), before the layer suite, which therefore did not run. No
`CPA detected W^X` line in the console (journal 0306's warning from 6.12.117 on Intel guests).

Cause, read from the sources: `FS_IOC_FIEMAP` with `fm_length` `~0` on an M1 file now fails with
`EINVAL`. `moob_iomap_begin()` (`kernel/main.c`) returns `-EINVAL` for a position at or past the
object's aligned end, and `iomap_fiemap()` keeps iterating past the one extent. Until 6.12.116
`iomap_fiemap()` overwrote that error with the result of emitting the last extent; the stable
commit `512d832beec8` ("iomap: don't lose a fiemap iteration error when emitting the last
extent"), in 6.12.117 (`patch-6.12.116-117`, `fs/iomap/fiemap.c`), returns it first. So every
Debian 6.12 build from 6.12.117 fails this check, the CI job `Native Linux VM (Debian 6.12.122)`
of the first commit included; 6.12.111 to 6.12.116, the KASAN pin among them, are not affected.
This is a defect of the M1 module that the kernel change exposed: past the end of the object it
should report a hole (`IOMAP_HOLE`), as other iomap filesystems do, not an error. Not fixed
here: the M1 module is frozen, and a kernel correction needs the maintainer's decision and the
checks of `AGENTS.md`.

**Rerun with M1 left out (2026-12-23).** At `9bff71d7`, full `MOOB_VM_KVM=1
MOOB_DEBIAN_KERNEL=6.12.122 make vm-test` passed: rc 0, 11:32:10 to 11:53:17 BRT (1267 s),
`MOOBFS_LAYER_PASS` (pass-through over ext4, btrfs and xfs, typed attributes, index and QUERY
equal to the oracle, fsx, reflink, nolinks, unload) and `MOOBFS_ACCEPTANCE_PASS`. The host
script then stopped on its own gate, which looked for `MOOBFS_VM_PASS`: that marker is M1's,
absent when M1 is left out, as on 7.x. The gate was the script's error, not the run's; fstests
and KASAN were started again from a copy of the script without the vm-test step, at 12:59:23.

**fstests and KASAN (2026-12-23/24).** fstests `quick` over Debian's 6.12.122 (`MOOB_KVER`),
module from `9bff71d7`: ext4 12:59:23 to 15:09:55 BRT (7,832 s), Passed all 630 tests; btrfs
to 17:42:02 (9,126 s), Passed all 629 tests; XFS to 20:11:06 (8,943 s), Passed all 630 tests;
no failure, no `MOOBFS_FSTESTS_KERNEL_DIAGNOSTIC`, no `CPA detected W^X violation` line in any
console. Per-test lists in `vm/fstests/results-*-quick-6.12.122.txt` (made with
`vm/fstests/results.sh`); against 6.12.113's lists, the only changes are the exclusions of
`generic/798` and, on btrfs, `generic/301`, decided earlier. `sh vm/kasan-local.sh` with the
6.12 leg's pin changed on the host to kernel.org's 6.12.122: rc 0, 20:11:07 to 00:51:01 BRT
(16,794 s), `MOOBFS_LAYER_PASS`, `MOOBFS_ACCEPTANCE_PASS`, `MOOBFS_PYLIB_PASS`,
`MOOBFS_FORMS_PASS` and `MOOBFS_KASAN_PASS` (layer suite under KASAN, UBSAN and lockdep with no
kernel diagnostics). The host clone's workflow pin was restored after the run. Logs on the test
host: `~/k122.log`, `~/k122-vmtest.log`, `~/k122-fst-*-console.log`, `~/k122-kasan.log`.

## Limitations

- M1, the frozen image-format prototype, is not run on 6.12.117 and later until issue #254 is
  fixed; the layer, which the packages install, ran in full.
- *Note of 2026-12-24 (journal 0371):* issue #254 is fixed by journal 0371's branch, stacked on
  this one for the merge after the tag, and that branch's last commits remove the skip from
  `vm/in-container.sh`: M1 runs on 6.12.117 and later again, 7.x stays without M1.
- The CI job has not run on GitHub; its first run is this branch's pull request.
- KASAN ran on kernel.org's 6.12.122 with `vm/kasan.config`, not on Debian's build, and not in
  CI; the workflow's 6.12 pin (6.12.116) is unchanged.
- The Debian 6.12.122 packages stay installed on the test host for `MOOB_KVER`; its
  `GRUB_DEFAULT` still names 6.12.111.

## Next step

After the tag `v0.8.0-experimental`: rebase on `main`, sign, and open the pull request with the
maintainer's approval; merge after CI with a new approval. Later, issue #254 (M1's FIEMAP past
the end) as a kernel correction with its regression test, negative round and KASAN.

*Note of 2026-12-24:* issue #254 is fixed by journal 0371 (branch `claudiofp/m1-fiemap-hole`),
which merges after this branch; the skip of M1 from 6.12.117 is removed on top of both.
