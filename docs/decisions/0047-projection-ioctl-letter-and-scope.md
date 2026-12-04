# ADR-0047 — The projection command keeps the ioctl letter `'M'`; no version 3 batch

Date: 2026-12-03. Status: **accepted** by the maintainer on 2026-12-03 (journal 0318).
Estimated effort: S (hours); it settles two points of the projection batch of
[ADR-0046](0046-projection-resumes.md).

This ADR amends decision 4 of [ADR-0014](0014-query-value-projection.md) on one point only, the
ioctl letter of the version 3 command. Every other part of ADR-0014 stands.

## Context

ADR-0014 (2026-10-14) decided that the version 3 commands would use an ioctl letter not shared
in `Documentation/userspace-api/ioctl/ioctl-number.rst`, while the existing commands kept
`'M'`.

ADR-0026 (2026-10-28) came later. It examined the same letter `'M'`, which four in-tree users
share, and kept it. Its reasons:

- The commands are issued only on a directory of a mounted layer.
- `moobl_root_ioctl()` returns `ENOTTY` for anything else.
- Every request carries a version.
- A free, registered letter matters only for an upstream submission. One would then be chosen
  for a new UAPI version.

A letter for the version 3 command alone would leave one interface split across two letters,
for a collision that ADR-0026 found to have no effect.

ADR-0014 does not mention `QUERY2_BATCH`.

## Decision

1. **The letter.** The version 3 command is `MOOB_IOC_QUERY3`, `_IOWR('M', 5, struct
   moob_query3)`. The reasons are those of ADR-0026, decision 1. If MoobFS is proposed
   upstream, the whole interface moves to a free, registered letter together, as ADR-0026
   already provides.
2. **No version 3 batch.** The batch delivers the single command. `QUERY2_BATCH` stays at
   version 2 and refuses version 3 requests with `EINVAL`, as it refuses any version other
   than 2 today. A version 3 batch is a later decision, made if a client asks for one.

## Alternatives

- **A free letter for the version 3 command, as ADR-0014 wrote.** Not taken, for the reasons
  above. It would also have meant choosing a letter that is unused today and staying with it
  without a registration, which protects nothing.
- **A version 3 batch in the same batch.** Not taken: it means one values buffer per subquery
  and more tests, for a use that no client has asked for.

## Compatibility

Version 1 and version 2 callers are unaffected: their command numbers, structures and
behaviour do not change. Command number 5 under `'M'` was unused by this interface.
