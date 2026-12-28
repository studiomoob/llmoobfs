# 0382 — The Python library with the module 0.8.0: the evidence already in the tag's KASAN run

Started: 2026-12-28, about 10:05 Brasília time (estimated). Ended: 2026-12-28, 09:55 Brasília time
(read from `TZ=America/Sao_Paulo date`). Status: **done on branch `claudiofp/pylib-0.8.0`**,
rebased on `main` after pull request 265 merged (journal 0377, item B10). Written by
Claude Code (an AI assistant) in the maintainer's session; no person reviewed it yet. Estimated
effort: S. Effort recorded: calendar time.

## Goal

Item B10 of journal 0377: `python/README.md` and the status pages said the library `moobfs`
0.1.0 was tested with the module `0.7.0` only. Journal 0365 left that sentence until the library
was tested with `0.8.0`.

## Evidence

- `git diff py-v0.1.0 origin/main -- python/src python/tests python/pyproject.toml` is empty on
  2026-12-28: the library and its tests in the tree are those of the PyPI release.
- The full `sh vm/kasan-local.sh` on `b1acb82e`, the run that counts for the tag
  `v0.8.0-experimental` (journal 0365, "tests on the tag commit"), printed on the test host
  (log `~/rel080b-kasan.log`, read again on 2026-12-28):
  `MOOBFS_PYLIB_PASS: 400 requests (255 with answers in alice) x 2 domains x pages 7 and 4096,
  60 batches: kernel = scan through the mount = scan of the lower; owner and team member agree;
  another uid re[fused] …` and `MOOBFS_FORMS_PASS: reduced mode: 40 + 40 expressions (In, Or, up
  to 7 terms, Not …)`, then `MOOBFS_KASAN_PASS`. The kernel there is upstream 6.12.116 with
  KASAN, UBSAN and lockdep, the module at the tag's version 0.8.0.
- The same run's `make vm-test` printed `PYLIB_SKIPPED`: the Debian guest of `make vm-test`
  has no `python3`; the library step runs only in the KASAN harness, as for `0.7.0` (journal
  0351, where the CI's KASAN jobs printed `MOOBFS_PYLIB_PASS`).

## Decision and changes

The library counts as tested with `0.8.0` on that run; no new run was made.
`python/README.md`, `docs/status.md` and `docs/status.pt-BR.md` now say `0.7.0` and
`0.8.0`; the old wordings of the status pages are in `docs/retired-claims.txt`.

## Limitations

- The forms test ran in its reduced mode (the KASAN harness's default, journal 0341), not the
  full one.
- The PyPI page keeps the text of 0.1.0 (`docs/public-surfaces.md`: a version already on PyPI
  keeps its text); it changes with the next library release.

## Next step

The pull request.
