# 0337 — Query expressiveness: measure first, then the client library (roadmap E11)

Started and ended 2026-12-12, 13:28-13:35 (Brasília time); effort about 10 minutes for this record.

## Goal

Decide how to treat the limits of `QUERY2` as a product limit: up to four ANDed terms
(`MOOB_QUERY_MAX_TERMS`), the operators EQ, LT, LE, GT, GE, PREFIX and EXISTS, ordering by one
attribute, 4096 results per call and result paths of 256 bytes (`include/moobfs_ioctl.h`).

## Decision

Roadmap item E11, accepted by the maintainer on 2026-12-12 (P2 / M, no `layer/`):

1. count, in the ai-memory adapter and the second client's adapter, how many terms real queries
   use and how often they need OR across attributes, more than four terms, a second sort key or
   paths longer than 256 bytes;
2. give the Python library (`python/`, ADR-0023) OR across attributes, more terms and a second sort
   key, built over `QUERY2_BATCH`, with the kernel still authorizing every result;
3. a wider UAPI only if the counts ask for it, with its own ADR (ADR-0042).

Added the same day at the maintainer's request: the attribute types (string, int64, double,
bool, time, raw) are measured in the same pass. There is no list type: a name holds one value per
file, so tags are one attribute per tag (`tag.<name>`, queried with EXISTS), counted against the 64
typed attributes per file, with names limited to `[a-z0-9_.]` and "any of these tags" spread over
`QUERY2_BATCH` (8 queries). The count says how many tags a memory carries, whether 64 suffices,
and how often a value needs nesting, more than 1024 bytes of string or a vector (vectors stay in
the client, `docs/client-contract.md` §8). A list type in the kernel only with its own ADR and a
measured cost.

Prior art comes first, before any library form or UAPI is proposed (the maintainer's rule,
restated on 2026-12-12; `AGENTS.md`): another kernel module or native mechanism that already does
it, a known algorithm or paper. For this item: the Be File System's queries (OR, several
attributes, live queries; Haiku's `bfs/Query.cpp`, already in `docs/references.md`), the
freedesktop `user.xdg.tags` convention, and desktop indexers (Baloo, Tracker, Spotlight).

## Reasons

- The limits are by design: work in the kernel runs under the index lock and is bounded
  (ADR-0018 to ADR-0020, ADR-0048); a general query engine in the kernel is what a kernel reviewer
  would refuse. What has to be in the kernel is authorization per result, without a timing channel.
- Refining results already authorized loses nothing of that guarantee, so it can live in user
  space; `docs/client-contract.md` §8 already leaves full-text, vector search, joins, aggregates and
  OR across attributes to the client.
- Where it weighs: four terms is the limit an agent's filters are most likely to reach; OR across
  attributes costs several calls and a union in the client.

## Alternatives

- Widen `QUERY2` now (more terms, OR): rejected until measured; it changes the UAPI and restarts the
  stage-3 campaign of ADR-0051.
- Leave it as a documented limit only: rejected; the client library can remove most of the friction
  without touching the kernel.

## Changes

`ROADMAP.md` E11; `CHANGELOG.md`.

## Next

E11 after the stage-3 campaign, beside E10.
