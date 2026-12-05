# 0319 — Checked query chunks sized to the results still missing

Started: 2026-12-05, about 06:10 Brasília time; ended about 08:20. Status: **done** on branch
`claudiofp/b49-fallback-chunk`; the pull request awaits the maintainer. Written by Claude Code
(an AI assistant) for the maintainer. Effort recorded: calendar time.

## Goal

The correction that journal 0316 indicated and journal 0317 listed under "What this changes".

A query scans the index in chunks. With per-result checks (a domain in fallback, or an
inode-labelling LSM), every chunk gathered `MOOBL_QUERY_CHUNK` (256) candidates and checked
each one before the limit applied. An ordered top 20 of a domain in fallback therefore paid
for up to 256 checks. In M4-A, at 60 000 files, it took 29 → 547 µs and 138 → 2 418 µs.

Without checks, a chunk has gathered at most the results still missing, plus one, since
journal 0048.

## Change

`query_run()` in `layer/index.c`:

- **Chunk size.** A chunk's cap is now `min(256, (missing + 1) << grow)`, with or without
  checks.
- **Growth.** `grow` rises by one after each chunk in which the checks refused a candidate,
  until the cap reaches 256. A run of refusals therefore takes a few chunks of growing size,
  not one chunk per refusal: 6, 12, 24, 48, 96 and so on, for a limit of 5.
- **Unchanged.** Answers, order and cursors are the same: the scan resumes after each chunk
  from the same key as before, and only where a chunk ends moves.
- **Tracepoint.** A new `moobfs_query_chunk` event (`layer/moobl_trace.h`) records, for each
  chunk, its domain, whether it was checked, its cap, the candidates gathered and the results
  kept. It is readable by root only, like the other events of the index (journal 0102).

What was set aside:

- **A fixed smaller chunk with checks.** It would only move the cost: a long run of refusals
  would take one chunk, with its release and retaking of `query_sem`, per few candidates.
- **The limit alone, without growth.** That is the same problem at its worst.

The doubling is the usual answer to a size that is unknown in advance. The kernel's `seq_file`
doubles its buffer the same way when a record does not fit (`fs/seq_file.c` in 6.12.116;
`docs/references.md`).

## Tests

The new suite step `fbchunk` (ext4) sets up domain `df` with 300 notes, each with a time. The
150 newest are under `df/sub`. A `chmod` of the empty `df/other` after the build puts the
domain in fallback. The step then runs two cases, as uid 1001, with the tracepoint on:

1. **Readable.** The five newest must be `sub/f300.md` first. The query must gather at most six
   candidates, in one chunk.
2. **Refused.** `df/sub` is closed (0700) after the build. Its files stay in the partition and
   the checks refuse them. The five newest must start at `f150.md` and take 2 to 8 chunks.

Results, on the test host (KVM, Debian 6.12.111 guest):

- **First run.** The step passed, but the refused case proved nothing. It made the 150 newest
  files 0600, and a `chmod` of a file takes that file out of the homogeneous partition, so they
  were never candidates. The case was rewritten as above.
- **Second run.** `FALLBACK_CHUNK_PASS: the five newest in fallback gathered 6 candidates in one
  chunk; past 150 refusals, 186 candidates in 5 chunks`. The trace showed:
  - readable: `cap=6 ncand=6 results=5`;
  - refused: caps 6, 12, 24, 48 and 96, with 0, 0, 0, 0 and 5 results.

- **Negative round.** The module was built with the old cap (256 whenever checked). The step
  failed as it should, `MOOBFS_VM_FAIL: fb-readable-gathered-256-in-1-chunks`, and the trace
  showed `cap=256 ncand=256 results=5`.

- **Full suite and KASAN/lockdep.** The full `make vm-test` passed on the test host (KVM,
  Debian 6.12.111 guest), with `FALLBACK_CHUNK_PASS` among its markers. The layer suite under
  KASAN, UBSAN and lockdep (local kernel 6.12.116) passed with no kernel diagnostics
  (`MOOBFS_KASAN_PASS`). The change does not touch locking: `query_sem` is released and retaken
  between chunks as before, only more often in a run of refusals.
- **Static analysis and style.** `make checkpatch` and `make static` passed (seven tools, six
  findings, all in the baseline).

## Measurement

M4-A (`bench/m4-authz.sh`, journal 0316) ran twice in one session on the test host (Debian
13, bare metal, kernel 6.12.111, CPU frequency held): with the module of `main` (`255aa55`) and
then with the corrected one. Same data as journal 0317: ext4, S6 (60 000 files), profile 8,
domain `ns3`, uid 1001, 30 repetitions each with a fresh `insmod`, the two modes alternating.
The answers of the two modes were the same inodes in all 60 repetitions. Medians of the
per-repetition p50, with `bench/compare.py` 95 % bootstrap intervals; the evidence is in
`bench/results/2026-12-05-macmini-fallback-chunk/`.

| Shape | Homogeneous | Fallback, `main` | Fallback, corrected | Change |
| --- | --- | --- | --- | --- |
| Newest 20 notes (ordered) | 31.2 µs | 562.2 µs | 58.9 µs | −89.5 % [−89.6, −89.5] |
| Newest 20 notes of one agent (ordered) | 146.1 µs | 2 473.3 µs | 173.2 µs | −93.0 % [−93.1, −93.0] |
| `namespace` and `agent` (253 results) | 160.3 µs | 512.2 µs | 517.8 µs | +1.1 % [+0.7, +1.5] |
| `agent` | 97.6 µs | 374.9 µs | 374.3 µs | −0.1 %, no difference detected |
| `kind = note` | 1 041.8 µs | 5 307.6 µs | 5 335.4 µs | +0.5 % [+0.3, +0.7] |

- **Ordered shapes.** A domain in fallback now costs +89 % and +18.5 % over the homogeneous
  domain on the two top-20 shapes, against +1 819 % and +1 657 % in journal 0317. The p95 falls
  by the same proportion (587.6 → 60.6 µs, 2 575.3 → 180.6 µs).
- **Unordered shapes.** These gather every result anyway, so the cap does not change their work;
  the differences of about 1 % are within what two series run one after the other show.
- **Homogeneous mode.** It changed by −1.9 % to +2.1 % between the two series, with or without a
  detected difference depending on the shape. The cap was already the results still missing
  plus one there, so this is read as the drift between two series, not as an effect.
- **Against SQLite.** With a 256 MiB cache, M4-Q measured 59 and 383 µs on the ordered shapes
  (journal 0317, a separate series on the same data set). A domain in fallback is now level with
  it on the first (59 µs) and faster on the second (173 µs). It is still slower on the three
  unordered shapes, which this change does not touch.

## Limitations

- The step and the measurement used ext4 only; the chunk logic does not depend on the lower.
- Per-result checks also come from an inode-labelling LSM; that path takes the same cap but was
  not measured.
- The refused case's growth (6, 12, 24, 48, 96) was checked by the trace, not timed. A domain
  where most of the newest files are refused pays several chunks instead of one; past 256 the
  cap stops growing, as before.
- The comparison with SQLite crosses two series measured three days apart.

## Surfaces

The README (both languages), `ROADMAP.md`, `docs/adoption-risks.md`, `docs/faq.md`,
`docs/when-not-to-use.md`, the site (home, plan, journey, research and FAQ pages, both
languages where they exist) and `docs/retired-claims.txt` no longer say that a domain in fallback loses to SQLite on every
shape, nor that the correction is pending. Journal 0317 keeps its statement with a dated note; ADR-0046 and the M4 entry of
`CHANGELOG.md` keep theirs as history. The surface sync was done by a Claude Code subagent and
reviewed in this session.
`docs/testing.md` lists the new marker. `bench/evidence-release.md` lists the raw archive.

## Next step

The pull request of this batch, after the maintainer's approval. Then the ADR on the index lock
under long queries mixed with writes (journal 0317, "What this changes").

*Note, 2026-12-05:* pull request #228 was merged at 15:36 (merge commit `3f205f4`) after its 25
checks passed, with no code-scanning alert on it. The raw archive could not be appended to the
`bench-evidence` release, which had become immutable; it has its own pre-release (journal 0320).
