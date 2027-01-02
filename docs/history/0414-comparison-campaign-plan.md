# 0414 — The plan of the measured comparison campaign (E15 and E17, phase 5), as a proposal

Started: 2027-01-02, 09:08 Brasília time. Ended: 2027-01-02, 09:23 Brasília time (both read from
`TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session, not effort.
Estimate for this document: S (hours). The campaign it plans is estimated L (the plan's §10).

Status: **a plan written, proposed to the maintainer, not executed.** Branch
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

None taken in this unit: the plan is a proposal. The decisions it restates were the
maintainer's, each with its journal (0398, 0399, 0401, 0407, 0408, 0409, 0412). Choices made by
the author of the plan, all listed as open decisions there: the document's place
(`docs/comparison-campaign-plan.md`, beside `docs/e10-fuse-comparison-plan.md`), one plan for
both items (they share the harness, the judge, the host and the report's rules), and the
cell design.

Alternatives not taken: a `CAMPAIGN.md` in `bench/compare-mcp/` (the plan covers decisions and
claims beyond the harness's usage, and the E10 plan set the precedent in `docs/`); ADR-0061's
full factorial at 30 repetitions (10 080 runs, about 670 host hours at 4 min a run).

## Evidence

No measurement. On this Mac, before the commits: `make lint` passed (ending with
`check-signoff`, no agent marker in the range); `sh scripts/check-retired-claims.sh` printed
`RETIRED_CLAIMS_OK`; `git diff --check origin/main` was clean.

## Limitations

- Every per-run time is sized from S1 smokes (upper bounds there, since they include builds and
  several systems per guest) or from ADR-0061 §9's estimate; S3, S6 and S2 run times are
  unmeasured, so the budget may move by a large factor until the pilot (P5).
- The plan's statistics bound "no leak" only under an approximate independence of revocations.
- No surface other than ROADMAP E17's row states the plan: `docs/comparisons.md` and the site
  say the campaign has not run, which stays true. E15's row is not edited in this unit (another
  branch owns it); it may gain the same clause when the plan is accepted.

## Next steps

- The maintainer answers D1–D13 (the plan's §12); the answers are recorded as a dated note on
  the plan, and, for D11, on ADR-0061.
- Then P1–P7 for the framework campaign, the pilot, and the campaign.
