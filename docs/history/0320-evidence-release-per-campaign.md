# 0320 — One evidence pre-release per campaign, since `bench-evidence` is immutable

Started: 2026-12-05, about 15:36 Brasília time; ended about 15:45. Status: **done** on branch
`claudiofp/b50-evidence-release`. Written by Claude Code (an AI assistant) for the maintainer.
Effort recorded: calendar time.

## What happened

After pull request #228 (journal 0319) was merged, the raw archive of its measurement,
`2026-12-05-macmini-fallback-chunk-raw.tgz` (689 615 bytes), was to be appended to the
`bench-evidence` release with `scripts/bench-evidence-release.sh add`, as the rule of journal
0041 says. GitHub refused it: `HTTP 422: Cannot upload assets to an immutable release`. The
release reports `immutable: true`. The M4 archive had been appended on 2026-12-03, so the
release became immutable after that; this journal does not know by which setting. Nothing was
written by the refused call.

`docs/benchmark-harness.md` §7.1 foresaw it: with immutable releases the rule had to be
revisited.

## Decision

The maintainer chose one pre-release per campaign, named `bench-evidence-<campaign>`, with
immutable releases kept on. `bench/evidence-release.md` stays the manifest of every raw archive:
its fourth column, now "Original tag or release", names the release that holds a new archive.

Alternatives set aside:

- **Turning immutable releases off** to keep appending to `bench-evidence`. It would remove the
  guarantee that a published archive is never replaced.
- **Keeping the archive on the test host only.** The measurement would have no public raw data.

## Change

- `scripts/bench-evidence-release.sh` has a `campaign FILE` command. It reads the release from
  the archive's manifest row, creates it as a draft with short notes, uploads, checks size and
  digest through the API, publishes it as a pre-release that is not "Latest", and downloads the
  archive back from its public URL to check size and SHA-256. `migrate` skips the rows of
  per-campaign releases. `add` stays, for the record.
- `bench/evidence-release.md`, `bench/results/README.md`, `docs/benchmark-harness.md` §7.1, the
  README (both languages), `docs/README.md` and the README of the campaign now describe the
  releases, not a single release.

## Result

`sh scripts/bench-evidence-release.sh --apply campaign …/2026-12-05-macmini-fallback-chunk-raw.tgz`
created and published
[`bench-evidence-2026-12-05-macmini-fallback-chunk`](https://github.com/studiomoob/llmoobfs/releases/tag/bench-evidence-2026-12-05-macmini-fallback-chunk)
(target `main` at `3f205f4`). The API reported 689 615 bytes and the manifest's digest; the
public download had the same size and SHA-256
(`ace58672910335157f5b9032519cebdfbd5a16d81f4b8572fc48a112bbb4db42`). GitHub reports the new
release as immutable, pre-release and not a draft.

## Limitations

- The release notes of `bench-evidence` can no longer be refreshed by this script; its copy of
  the manifest lags behind the repository's.
- `migrate` was not rerun: its original pre-releases were deleted in journal 0041.

## Next step

The ADR on the index lock under long queries mixed with writes (journal 0317).

*Note, 2026-12-06:* pull request #229 was merged at 06:33 (merge commit `95a61be`) after its 19
checks passed.
