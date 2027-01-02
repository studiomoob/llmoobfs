# 0414 — The plan of the measured comparison campaign (E15 and E17, phase 5), accepted

Started: 2027-01-02, 09:08 Brasília time. Ended: 2027-01-02, 09:23 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session, not effort.
Estimate for this document: S (hours). The campaign it plans is estimated L (the plan's §10).
Continued from 11:15 to 11:18 Brasília time for the maintainer's decisions (the section of that name) and the
integration of ADR-0067 step 1's commits (journal 0413).

Status: **a plan written and accepted by the maintainer on 2027-01-02, not executed.** Branch
`claudiofp/campaign-plan` from `origin/main` `30b581c5`, not pushed, no pull request. Nothing
was run on the test host (it was not reachable from this session, and the plan needs none).

Written with Claude Code (an AI assistant, subagent of the maintainer's coordinating session);
no person reviewed the plan or this record.

## Goal

Write the plan of phase 5 of ADR-0061 (E15) and ADR-0064 (E17), the measured campaign, as a
proposal the maintainer can accept, change or refuse: systems and series per framework, scales,
agents and rates, repetitions and how many a claim needs, host conditions, measures and
judgements, what each result may claim, the report's shape, a time budget and the open
decisions. Record in it the maintainer's decisions already taken for the campaign, with their
sources.

## What was read

ADR-0061 and ADR-0064 with their dated notes; ROADMAP E15 and E17; journals 0397 to 0412 on the
harness (0397, 0398, 0399, 0401, 0407, 0408, 0409, 0412) and 0134 (the measurement method);
`bench/compare-mcp/README.md`, `bench/memory-frameworks/README.md` and the four
`config-*.md` pages; the smokes' READMEs in `bench/results/` from 2026-12-29 to 2026-12-31;
`docs/comparisons.md`; `bench/compare.py` and `bench/compare-mcp/judge.py` (`rel_diff`,
`export_records`) and `harness.py` (scales, agents' uids).

## The plan

[`docs/comparison-campaign-plan.md`](../comparison-campaign-plan.md). Its content, briefly:

- **Prerequisites** (P1–P9): a campaign driver (one fresh guest per repetition, rotated order,
  frequency held, under the lock), an aggregator that gives windows and resources the same
  statistics as latency, PostgreSQL inside the guest for `langgraph-postgres`, journal 0412's
  pending runs, a pilot that times each run and checks its event counts, pins re-read,
  invitations to review; for E15 also the common MCP server, the C engine client, the
  calibration and the cold-start, XFS and "behind the system" series, and E10's review for the
  FUSE rows.
- **Systems and series**: per framework, the pair that answers its question (LangGraph postgres
  against moobfs; Letta plain against moobfs, writes in place, rename as a variant; ai-memory own
  against `aimemory-moobfs-inproc` for windows and against `aimemory-moobfs` for latency end to
  end, the grant sources `listing` and `audit` alternated; mem0 app against post, `pre` as the
  alternative, and the ranking series at 0.5 requests a second per agent in a 12 GB guest against
  `MockEmbeddings` at the same rate); for E15, ADR-0061 §5's seven systems.
- **Cells**: frameworks at S1, 8 agents, 5 requests a second, 1 mutation a second, 60 s,
  30 repetitions, contract series; realistic series, 10 mutations a second and S2 exploratory;
  E15 at S3 and S6 with 1, 4 and 8 agents as decided, the claim-grade cells an open decision.
- **Statistics**: ADR-0061 §7's 30 repetitions and `bench/compare.py`'s rule kept; a bound on
  "no leak" by the rule of three and the Clopper-Pearson limit; Holm's adjustment and an absolute
  difference for windows proposed; the variants at 30 each.
- **Time**: about 61 host hours for the frameworks and 85 (or 122) for E15 with a fifth for
  reruns, about 146 (or 183) in all, against ADR-0061 §9's 30 h, which preceded §12.1's three
  agent counts and the framework series; effort L.
- **Open decisions** D1–D13, each with a recommendation.

## Decisions

At writing, none: the plan was a proposal (the maintainer's answers follow in their own
section). The decisions it restates were the
maintainer's, each with its journal (0398, 0399, 0401, 0407, 0408, 0409, 0412). Choices made by
the author of the plan, all listed as open decisions there: the document's place
(`docs/comparison-campaign-plan.md`, beside `docs/e10-fuse-comparison-plan.md`), one plan for
both items (they share the harness, the judge, the host and the report's rules), and the
cell design.

Alternatives not taken: a `CAMPAIGN.md` in `bench/compare-mcp/` (the plan covers decisions and
claims beyond the harness's usage, and the E10 plan set the precedent in `docs/`); ADR-0061's
full factorial at 30 repetitions (10 080 runs, about 670 host hours at 4 min a run).

## Maintainer's decisions (2027-01-02)

The maintainer accepted the plan on 2027-01-02 and answered its open decisions; recorded in the
plan's section "Decisions of the maintainer (2027-01-02)":

- D1: the framework campaign first, then E15 once its missing series (P8) exist.
- D3: E15's design (b): 8 agents at 30 repetitions, 1 and 4 agents at 7, exploratory; the
  campaign's budget is the plan's recommended total, about 146 host hours.
- D2, D4 to D11 and D13 as the plan recommended: reserved host blocks with the CPU frequency held;
  5 requests a second per agent with overloaded cells marked; S2 exploratory; mem0's ranking
  series with `mem0-app` and `mem0-moobfs-post`, every arm in the 12 GB guest; the ranking
  series' probe period after the pilot, its windows claimed from the `MockEmbeddings` arm only;
  ai-memory at 90 s if the pilot confirms fewer than 50 grants in 60 s; a 2 s probe window with a
  10 s follow-up; Holm's adjustment as a second column; windows compared by their absolute
  difference in milliseconds; the variants at 30 repetitions.
- D11 is recorded now as a dated note on ADR-0061 ("Dated note (2027-01-02)"), before any
  measured number, as ADR-0061 §6 requires for a change to §1.
- D12: the maintainer publishes the review invitations outside the repository; measurement
  starts two weeks after that; meanwhile the driver (P1), the aggregator (P2), PostgreSQL in the
  guest (P3) and the pilot (P5) are built.

Public surfaces: ROADMAP's E17 row and, since D1 and D3 set E15's design, E15's row state the
plan as accepted. `docs/comparisons.md` and the site still say the campaign has not run, which
stays true.

Also on this branch: the four commits of `claudiofp/adr0067-step1` (journal 0413, ADR-0067
step 1) cherry-picked in order, their conflicts additive (CHANGELOG, the history index,
references), and the row of ROADMAP's 2027 horizon table that still called ADR-0067 proposed
corrected (accepted on 2026-12-31, step 1 implemented, not measured). Its old wording is in
`docs/retired-claims.txt`.

## Evidence

No measurement. On this Mac, before the commits: `make lint` passed (ending with
`check-signoff`, no agent marker in the range); `sh scripts/check-retired-claims.sh` printed
`RETIRED_CLAIMS_OK`; `git diff --check origin/main` was clean. After the maintainer's decisions and the cherry-picks (at 11:18):
`make lint` passed, `RETIRED_CLAIMS_OK`, `git diff --check origin/main HEAD` clean,
`python3 -s -B -m unittest` 187 tests OK in `python/tests` (60 skipped: Linux or the module) and
67 OK in `bench/memory-frameworks` (5 skipped), on this Mac.

## Limitations

- Every per-run time is sized from S1 smokes (upper bounds there, since they include builds and
  several systems per guest) or from ADR-0061 §9's estimate; S3, S6 and S2 run times are
  unmeasured, so the budget may move by a large factor until the pilot (P5).
- The plan's statistics bound "no leak" only under an approximate independence of revocations.
- `docs/comparisons.md` and the site say the campaign has not run, which stays true.

## Next steps

- Build P1 (driver), P2 (aggregator, with D10's and D11's rules), P3 (PostgreSQL in the guest)
  and run P5 (the pilot) while the invitations are out; then the framework campaign.
