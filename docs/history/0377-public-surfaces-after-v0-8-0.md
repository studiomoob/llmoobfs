# 0377 — The public surfaces after v0.8.0-experimental: an audit's corrections, and the rename limitation checked against the code

Started: 2026-12-27, 12:59 Brasília time. Ended: 2026-12-27, 13:07 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **done on a local branch** (`claudiofp/audit-corrections`,
from `claudiofp/post-stage3-docs`, pull request 263, which carries `main` at `0cbab404` plus the
comparisons area, ADR-0061 and the silver documents); not pushed, no pull request. Written by
Claude Code (an AI assistant, a subagent of the maintainer's coordinating session) for the
maintainer; no person reviewed it yet. Estimated effort: S. Effort recorded: calendar time of
one session, from 12:59 to 13:07 (the audit itself was made on 2026-12-25 outside the
repository and is not counted here).

## Goal

After the tag `v0.8.0-experimental` (2026-12-25, merge `ca430f88`, journal 0365), a read-only
audit of the public surfaces, made on 2026-12-25 by an AI assistant (Claude Code) for the
maintainer, outside the repository, on a snapshot of `ca430f88`, listed 29 items: stale release
or stage state, numbers that contradict each other, stale calls and GitHub presentation. This
batch applies, on the current base, the items that are still valid and belong in the tree, and
checks one limitation the audit flagged (directory renames) against `layer/`.

## Facts used (as of 2026-12-27)

- Merged after the tag: pull request 253 (distribution pins, journal 0367), 257 (Debian 6.12.122
  supported, the M1 module left out from 6.12.117, journal 0369) and 261 (the Arch recipe at
  0.8.0, journal 0376). Pull request 260 (M1's FIEMAP past the object's end, issue #254, journal
  0371) is open, not merged.
- Packages: the apt repository serves `0.7.0` and `0.6.2`, not `0.8.0`; `moobfs` 0.1.0 is on
  PyPI; COPR, OBS and the AUR publish nothing (the AUR does not take new accounts).
- On GitHub, outside the tree: the repository's topics changed on 2026-12-25 (`qemu` and `c`
  replaced by `mcp` and `python`), and on 2026-12-27 the maintainer removed the "Packages"
  section from the repository's home page. No document in the tree states either.
- Issue #262 (a race in the readahead test) is open.
- **Coverage of the stage-3 campaign's replay, recorded here for the first time.** Read on the
  test host on 2026-12-25 from the replay output of the campaign on snapshot `main-4a01a26f`
  (journal 0363), and given to this session by the coordinating session; not read again here:
  `CALLSITES` 857 of 983 (87.2 %), above the 85 % threshold of security-roadmap S3 (which
  counts call sites since ADR-0032); `MANAGER_HANDLERS` 852 of 992 (85.9 %). Journal 0363
  records the campaign's result (no report, coverage plateau, the replay of 1,164 programs) but
  not these two counts.

## The audit's items

| Item | Where | Result |
| --- | --- | --- |
| A1 | `site/index.html`, limitations | **Applied**: UAPI v1, v2 and v3; the latest stage-3 tag and `main` supported; apt and PyPI. Also corrected on the same line "v0.6.0-experimental has every fix up to 2026-11-15" to `v0.8.0-experimental` and 2026-12-25, as the README says |
| A2 | `docs/faq.md` §9, `site/faq.html` | **Applied**: what is not published is the packages outside Debian (RPM, Arch); regenerated with `scripts/site-faq.py` |
| A3 | `site/guide.html` §5 | **Applied**: the `make install` list now equals `scripts/supported-kernels` (6.12.122 as an updated Debian 13's kernel, the missing comma, the 7.3 series of Arch, Fedora 45 and Tumbleweed); the Debian packages are published, the RPM and Arch packages are not |
| A4 | `ROADMAP.md` | **Applied**: a dated update (step (3) done, the merges after the tag, next steps); E10's row says its precondition is met; the "Public release" row starts with "Met on 2026-12-25" |
| A5 | `docs/help-wanted.md`, `ROADMAP.md`; issue #195 | **Applied in the tree**: the route is pinned to `v0.8.0-experimental`, the first tag whose Debian 6.12 images still build (journal 0366). **Issue #195's body is left stale on purpose**: it still pins `v0.6.1-experimental`, and its text is the maintainer's to edit (a draft is outside the repository) |
| A6 | `docs/status.md`, `docs/status.pt-BR.md`, CHANGELOG | **Applied**: the PyPI install was checked on 2026-12-22 (journal 0359); the released v0.8.0 section is unchanged, corrected by a dated entry under "Unreleased" |
| A7 | issues #16, #17, Discussion #69 | **Not applied**: GitHub bodies are the maintainer's to edit |
| A8 | README, README.pt-BR, `site/index.html` | **Applied**: "Facts as of 2026-12-27", after the items below made the facts true; the bullets were read against the tree |
| A9 | `site/index.html`, `site/guide.html`, `scripts/site-journey.py` (→ `site/status.html`, `site/pt/status.html`) | **Applied**: ADR-0031 "accepted" / "aceito"; regenerated with `scripts/site-journey.py` |
| A10 | README (two places) and pt mirror, `site/index.html`, `site/guide.html`, FAQ §13 | **Applied**: the two 72-hour campaigns (journals 0327, 0363) next to the seven six-hour runs; FAQ §13 names the harness's KASAN kernels (upstream 6.12.116, 7.0.14, 7.3.3, 7.3.4). The README's evidence table row of the six-hour runs is left as it is (a list of journals) |
| B1 | `CONTRIBUTING.md` | **Applied**: UAPI v1, v2 and v3 |
| B2 | `CONTRIBUTING.md` | **Applied**: the M4 harness has its final report (journal 0317) |
| B3 | `site/plan.html` | **Applied**: three kernel series. The optional mention of E14 in the plan's status line was not made |
| B4 | `docs/help-wanted.md` | **Applied**: a kernel outside the matrix of compatibility.md §1 |
| B5 | `docs/adoption-risks.md`, current state | **Applied**: the baseline is the tag; row 1 names the 72-hour campaigns and S18 done (it said long corrected campaigns remained open; security-roadmap records S18 done, and 4f17fb4, 61ee4f7 and a1f313b are on `main`); row 6 the three series and the packages; row 9 the scoped-query flag |
| B6 | `docs/security-roadmap.md`, current state | **Applied**: the baseline is the tag, with a dated sentence for the old baseline; S3 names the two campaigns (without the coverage counts above, which are recorded only here); S10 names ADR-0055 |
| B7 | ADR-0049, `docs/distribution-strategy.md` §8 | **Applied** as dated notes. The open list was checked: only the packages of 0.8.0 and the COPR, OBS and AUR channels are named; the audit's "stage 2 repeated on Arch, Fedora 45 and Tumbleweed" was not, since §8's note of 2026-12-21 records their upgrade step passing |
| B8 | README, README.pt-BR, "Security property" | **Applied**: a directory below the domain with `MOOB_QUERY2_F_SCOPED` |
| B9 | `packaging/arch/` | **Already fixed** by pull request 261 (journal 0376) |
| B10 | `python/README.md` | **Not applied**: "tested with the module 0.7.0" stays until a test with 0.8.0 and a new library release (journal 0365's decision; the PyPI page keeps the text of 0.1.0) |
| B11 | journal 0365 and the index | **Already fixed** by pull request 256 |
| B12 | journal 0359 | **Applied**: dated notes on the status line and on the next step that was done; nothing struck |
| B13 | journals 0020, 0248, 0250, 0259, 0273 "in progress" | **Not applied**: each needs its closure verified and named; not done in this batch |
| B15 | issue #254 | **Not applied**: closes with pull request 260, which is open. *Note, 2026-12-28:* 260 merged and closed #254 |
| B16 | CHANGELOG, v0.8.0 section | **Applied** as a dated correction under "Unreleased" |
| B17 | `site/index.html` | **Applied**: cards "DONE · E14" and "DONE · STAGE 3"; the last card no longer says a public release waits; one line in "Try it in a VM" on apt and PyPI |
| B18 | GitHub topics | **Already done** by the maintainer on 2026-12-25 (`mcp`, `python`) |
| B19 | README "Citing", Zenodo | **Not applied**: whether Zenodo made a snapshot of the tag was not checked |
| B20 | Discussion #29 | **Not applied**: GitHub body, the maintainer's |

29 items: 20 applied (A5 in the tree only), 3 already fixed or done (B9, B11, B18), 6 not
applied (A7, B10, B13, B15, B19, B20).

## The rename limitation, checked against `layer/`

The phrase "false negatives after a directory rename until remount" (and "stale paths until
remount") was read against `layer/index.c` and `layer/main.c` on this base:

- A rename through the layer calls `moobl_index_renamed()` (`layer/main.c`), which sets the
  domain's `paths_stale` (and bumps `top_gen` for a domain directory or one above it).
- `domain_fresh()` treats a domain with `paths_stale` (or an old `top_gen`) as not built, so the
  next `QUERY2`, `QUERY2_BATCH` or `QUERY3` on it builds it again before answering; a finished
  build clears `paths_stale`. The mount-wide `QUERY` calls `domain_ensure_all()`, which does the
  same for every domain and for the part outside the domains, so a single-user mount
  (`domain_depth=0`) is rebuilt too.
- Until that build, `result_path()` takes a name from the dentry cache and, without one, omits
  the result; that window ends at the next query, not at remount.
- What lasts until remount is the mount-wide `paths_stale`, reported by `GET_INFO` as
  `MOOB_FLAG_PATHS_STALE` (to administrators only when domains are on, journal 0312): a report
  that a rename happened, not a degraded answer.
- The suite's build-cost step (`vm/suite.sh`, `query-build-cost`) renames a directory seven
  times and requires exactly one build after each. This batch did not run it.

So the phrase is stale for renames through the layer since ADR-0012 (journal 0098; spec-m3
already has a correction note of 2026-10-20, journal 0146, and spec-query-v2 says so). Changes
made **behind** the layer remain a limitation until remount; that is a separate statement and
is still true: ADR-0011 non-promise 2 (its line on a `chmod 600` on the lower), adoption-risks
§3 and the "lower changed while mounted" item are unchanged. ADR-0011's line on F2 is about the
budget, already superseded by ADR-0016's note; ADR-0016's lines describe the state before it.
No accepted ADR text is edited. Changed: `docs/matrix-and-limits.md` (current state),
`docs/architecture-overview.md` (current state, now naming the mount-wide `QUERY`'s rebuild and
the `GET_INFO` flag), and three dated corrections in `docs/distribution-strategy.md` (two in §2,
one in §7). Left as written: the dated research and planning documents that repeat the phrase
(`research-originality.md`, `value-assessment.md`, `community-plan.md`, `seo-geo-plan.md`, all
of 2026-10-10 to 2026-10-20) and the draft of issue #17 outside the repository, which the
maintainer edits.

## Retired claims

The wordings that stopped being true are in `docs/retired-claims.txt` under journal 0377. Two
were narrowed so that dated history in current-state files does not match: the pin of issue
#195 is retired as help-wanted worded it (ROADMAP's dated cell keeps "pinned to the tag
`v0.6.1-experimental` since 2026-11-17"), and ROADMAP's update of 2026-12-21 ("then step (3)")
is kept as history, followed by the new update.

## Checks (2026-12-27, on this branch)

- `make lint`: passed.
- `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`.
- `python3 scripts/site-faq.py --check`: `site/faq.html matches docs/faq.md`.
- `sh scripts/check-matrix-page.sh`: `MATRIX_PAGE_OK`.
- `python3 scripts/check-site.py .`: 16 pages valid.
- `sh scripts/check-pins.sh`: `PINS_OK`.
- `git diff --check claudiofp/post-stage3-docs HEAD`: no output.

Nothing under `layer/`, `include/` or the UAPI changed; no VM, KASAN or build run was needed or
made.

## Limitations

- GitHub surfaces left stale on purpose, each the maintainer's to edit: issue #195 (pin), issues
  #16 and #17 and Discussion #69 (commit under review, the stage-3 review gate), Discussion #29
  (good first issues). The tree now says #195's route is `v0.8.0-experimental` while the
  issue's body still says `v0.6.1-experimental`.
- The landing page and the README say "the M1 module on 6.12 only"; on 6.12.122 the M1 module
  is left out until pull request 260 merges (issue #254). Not changed here, to avoid wording
  that pull request 260 would revert.
  *Note, 2026-12-28:* pull requests 260 and 263 merged (`main` at `0e9edc1b`); issue #254 closed
  with 260. The M1 module runs on 6.12.122 again and is left out on 7.x only, so "the M1 module
  on 6.12 only" is right as it stands and was not changed. This branch was rebased on that `main`
  with no conflict and no change to its content.
- The coverage counts above were not read again from the host by this session.

## Next steps

- The maintainer edits issues #195, #16, #17 and Discussions #69 and #29 from the drafts.
- Close B13: verify and note where journals 0020, 0248, 0250, 0259 and 0273 closed.
- Check Zenodo for a snapshot of the tag (B19).
- After pull request 260 merges, state the M1 module's kernels precisely on the landing page and
  in the README.
