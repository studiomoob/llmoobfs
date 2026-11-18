# 0309 — G6 branch rebased onto main; decisions D1 to D5 recorded

Date: 2026-11-18. Work started at 13:08 Brasília time and ended at 13:13. Estimated effort:
S (hours); actual: S; calendar time and effort were the same, under an hour.

## Goal

Bring the local G6 branch (17 commits from 2026-10-31 to 2026-11-03, base `302bff0`, never
pushed) onto the current `main` (`b2b84d9`), and record the maintainer's G6 decisions of
2026-11-18 before any G6 collection.

## Decisions

Accepted by the maintainer on 2026-11-18, about 13:10 Brasília time, recorded as protocol
section 15.5 (`docs/g6-evaluation-protocol.md`):

- D1: the bounds accepted on 2026-10-31 (section 15.3, journal 0307) stand unchanged.
- D2: after a mutation the searcher is restarted on both paths; no live refresh. Fixed
  before collection, as section 15.2 requires.
- D3: the runs are made in a KVM guest on the test host (the Mac mini, Debian 13). That guest
  needs a new read-only preflight on the current module; the preflight of 2026-11-02 (journal
  0308) was made in a libvirt guest on another host, on a commit before the rebase.
- D4: the 30-episode paired comparison of section 15.4 is deferred; G6 claims no speed winner.
- D5: integration burden is reported, with no numeric pass condition.

## Changes

- The 17 commits were rebased onto `main` in a new branch, `claudiofp/b42-g6`; the old branch
  and its worktree are unchanged. Conflicts were only in documentation (`CHANGELOG.md`,
  `ROADMAP.md`, `docs/history/README.md`, `docs/retired-claims.txt`, `docs/testing.md`), each
  resolved by keeping both sides' entries; main's facts stand where the branch's base was
  older. The net change of the branch to every file equals its change before the rebase.
- The branch's journals 0256 and 0257 are now 0307 and 0308, since `main` holds other journals
  under those numbers (0305 and 0306 are taken by other open work). Files, titles and every
  reference in the branch's changes moved; each journal carries a dated note. The old
  references are in `docs/retired-claims.txt`.
- Protocol section 15.5 (decisions above); `ROADMAP.md`'s G6 row now says only that the
  bounds are accepted (journal 0307) and the final evaluation is not run; `docs/testing.md`
  §11 notes D3; a `CHANGELOG.md` entry.

## Checks

Run in the rebased worktree on macOS (Python 3.15.2):

```text
make test                                            passed (KDIAG_TEST_PASS last)
python3 -m unittest tests/test_g6_*.py               33 tests, OK
python3 -m py_compile vm/g6-libvirt-guest.py bench/client/g6_*.py   OK
sh -n vm/g6-smoke-host.sh vm/g6-smoke-guest.sh       OK
sh scripts/check-retired-claims.sh                   RETIRED_CLAIMS_OK
python3 scripts/check-site.py                        12 pages valid
sh scripts/check-pins.sh                             PINS_OK
git diff --check main...HEAD                         clean
```

`shellcheck` is not installed on this Mac, so `make lint` was not run; it runs on the test
host or in CI before the batch's pull request. No VM, module load or G6 measurement was run.

## Limitations

- Every check above is offline. The G6 code was written against the module of 2026-11-03;
  `main` has since changed the layer (lower files opened under the mounter's credentials,
  ADR-0037; the index keeps no pointer to layer inodes, ADR-0038; fair shares of the index
  budget, ADR-0027). The UAPI header changed only in comments, so the ioctl structures the
  bench uses are unchanged, but no mounted run of the G6 code exists on the current module.
- `vm/g6-libvirt-guest.py` refuses a guest whose hostname is not `moobfs-g6` and expects the G5
  assets under `/opt/g5-0197` and an ext4 disk mounted at `/srv/moobfs-g6`; the Mac mini guest
  of D3 must be set up to match, or the launcher changed.
- The rebase changed every commit hash; a source checkout staged in a guest must be copied
  again at the new commit.

## Next step

Create the KVM guest on the Mac mini for D3 with the pinned G5 assets, copy a fixed checkout of
this branch, run `make lint` there, then the launcher's read-only preflight, and only then the
exploratory smoke (`--execute`). Push this branch with the batch it belongs to, after the
maintainer confirms.
