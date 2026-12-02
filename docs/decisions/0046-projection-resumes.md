# ADR-0046 — Projection (ADR-0014) resumes as the next kernel feature

Date: 2026-12-01. Status: **proposed**, opened by the `READ_BATCH` rule of
[ADR-0045](0045-m4-final-campaign.md) (journal 0317); the maintainer accepts or rejects it.
Estimated effort: M (one to three days) for the kernel change, its tests and the SQLite
extension, as ADR-0014 estimated; plus the batch's full suite and KASAN/lockdep run.

Resumes: [ADR-0014](0014-query-value-projection.md) (accepted 2026-10-14, paused). Does not
replace it: ADR-0014's design (version 3 request, `proj[4]`, values copied after `query_sem` is
released, bounds and tests) stands as written. Follows
[ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md): kernel features enter
one at a time, each by its own accepted ADR.

## Context

ADR-0045 set, before any number existed, that projection gets its own ADR if, at profile 8 on
the `namespace AND agent` shape, reading the attributes of the results takes at least as long as
the query (interval excluding a ratio below 1). M4 measured it (journal 0316, `bench/readcost`
under `bench/m4-projection.sh`; 30 repetitions with a fresh `insmod`, S6, 253 results of 7.3
typed attributes each, uid 1001):

| Lower | Query | Attributes by path | Attributes on open descriptors | By path / query (95 %) |
|---|---|---|---|---|
| ext4 | 176 µs | 9 957 µs | 6 479 µs | 56.8 (56.3 .. 57.3) |
| btrfs | 181 µs | 12 297 µs | 8 130 µs | 67.7 (67.4 .. 68.1) |
| XFS | 159 µs | 8 704 µs | 5 354 µs | 54.7 (54.5 .. 55.2) |

A client that needs one field of each result pays 34 to 68 times the query to read them. On the
lower's files without the layer the same reads cost about as much (6.0 against 6.5 ms in the ext4
trial), so the cost is the per-file extended attribute calls, which a projection replaces with
values the index already holds.

## Decision (proposed)

1. Projection, as ADR-0014 designs it, is the next kernel feature to be built, in its own batch:
   specification revision (spec-query-v2), implementation, the tests ADR-0014 lists, the SQLite
   extension's use of `colUsed`, and the batch's full VM suite and KASAN/lockdep run.
2. Its success is measured with the same driver: the projection rule's shape and data set, the
   query with projected values against the query plus attributes by path, 30 repetitions. The
   expected outcome is a query with values that costs a small multiple of the query, not of the
   attribute reads; the result is recorded whichever way it goes.
3. Nothing else enters the kernel in the same batch.

## Alternatives

- **Leave projection paused with the numbers recorded.** What the rule prescribes when the ratio
  stays below 1; here it is 34 to 68, so the rule asks for this ADR.
- **A `READ_BATCH` over a list of inodes** (spec-m3 §4) instead of values with each result. It
  still needs a second call and a second pass over the results; ADR-0014 chose values with the
  results for that reason, and nothing measured since changes it.

## Consequences

- The fallback-chunk correction and any change to the index lock (journal 0317, "What this
  changes") are separate: the correction goes to a correction batch, the lock to its own ADR.
- `docs/references.md` already cites the prior art of ADR-0014 (PostgreSQL covering indexes,
  XFS bulk attribute ioctls).
