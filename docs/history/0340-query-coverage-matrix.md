# 0340 — Query coverage: what the six clients' queries need of today's interface (roadmap E11, step 1)

Started: 2026-12-14, about 15:35 Brasília time. Ended: about 16:00 (commit time). Effort: about 25
minutes (calendar time equals effort). Correction, same day: the first version gave 16:05 to 16:50,
which were not read from a clock. Written by Claude Code (an AI assistant) for the maintainer. Status: step 1 of E11
done from the existing source reading; no new client was read and nothing was executed.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status unchanged. The order proposed under "Decision proposed" is the one E11 already had (journal
0337) and was followed: step 2 is journal 0341; step 3 (the library's IN against a kernel IN) is
open.

## Goal

The maintainer asked how far the query interface is from competitors' and whether its limits (four
ANDed terms, the attribute types) are gaps worth closing, without adding complexity, layers or
cost. E11 (journal 0337) already says: measure first, meet the gaps in the Python library, change the
UAPI only if the counts ask for it.

## What was done

`docs/research-client-query-patterns.md` gains a last section, "Coverage by today's interface": the 32
structured queries read on 2026-10-11 in six memory systems, each classed against `main` at
`3f6fb872` (`QUERY2` with `MISSING_OK`, ordering and cursor, `QUERY2_BATCH`, `QUERY3`). The old
"Reference" section is relabelled as of its date.

## Result

- 22 of 32 need nothing the interface lacks: 15 are one call, 3 are met by structure (domain, directory,
  permission check), 4 are one call per domain.
- IN/OR is the largest gap: 5 rows, and parts of 4 more; all reachable today through `QUERY2_BATCH`
  (up to eight), at the cost of a union and, with an order, a merge in the caller.
- More than four terms: 2 rows (Letta V1 messages, Graphiti MCP facts), only when every optional
  filter of a call is set; ai-memory's vector prefilter uses exactly four.
- `NOT`/`<>`, substring and counts stay the client's (`docs/client-contract.md` §8).
- The project's own clients: 5 of the 6 ai-memory shapes are one `QUERY2`, 1 is a two-query batch.
- Types: no query needs a string over 1024 bytes; lists (tags, categories) and nested free metadata have
  no type and are met by one attribute per value and by indexing top-level scalars.

## Decision proposed (not yet taken)

Keep E11's order: the Python library first (IN/OR over `QUERY2_BATCH` with an ordered merge, a
post-filter past four terms), then measure it against a kernel IN on one term (one seek per value on
the existing per-name tree) before any ADR. No wider term count: no row asks for it.

## Alternatives

- Add IN to `QUERY2` now: deferred; it changes the UAPI during the stage-3 campaign (ADR-0051) and the
  library may make it unnecessary.
- Raise `MOOB_QUERY_MAX_TERMS`: not asked for by the rows; it grows every call's copied structure.
- A list type: deferred; the per-value attribute convention covers the two systems that need lists.

## Limitations

Frequencies are over code paths read, not over real traffic (no telemetry). Tag counts per memory were
not measured. Systems read on 2026-10-11; they may have changed. The classification was made by one
reader (an AI assistant) and not reviewed.

## Next

E11 step 2 after the stage-3 campaign: the library forms, tested against a brute-force oracle for
several users.
