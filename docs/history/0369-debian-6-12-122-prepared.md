# 0369 — Debian's 6.12.122 prepared for the matrix, to merge after the tag

Started: 2026-12-23, 07:05 Brasília time (read from `date`). Status: **in progress**: the image
case and the CI job are committed; the host runs that rule 3 needs are queued (below), and the
entry in `scripts/supported-kernels` waits for them. Branch `claudiofp/debian-6-12-122`, from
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
conditional on the queued runs below passing**; if one fails, it is to be reverted (not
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
- Local checks: see the section below, filled in when they ran.
- Host runs: see "Queued runs".

## Queued runs

To be filled in when queued.

## Limitations

- The CI job has not run on GitHub; its first run is this branch's pull request.
- KASAN ran (when it does) on kernel.org's 6.12.122 with `vm/kasan.config`, not on Debian's
  build, and not in CI.

## Next step

Let the queued runs finish; if all pass, mark the conditional commit as confirmed, and open the
pull request after the tag `v0.8.0-experimental` exists, with the maintainer's approval.
