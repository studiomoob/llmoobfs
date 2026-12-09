# 0324 — S11: the surfaces M3 and M4 added

Started: 2026-12-09, about 16:30 Brasília time. Ended: 2026-12-09, about 18:25. Status:
**done**. Written by Claude Code (an AI assistant) for the maintainer. The review below is the
assistant's reading of the code at branch `claudiofp/b53-stage3`, checked against the kernel
sources of the build (upstream 6.12.116); no other reviewer took part. Effort estimated S–M
(journal 0323, item 3); recorded as calendar time, about three hours.

## Goal

Item 3 of journal 0323. [ADR-0049](../decisions/0049-stage-3-criteria-defined.md) item 5 says
when security roadmap item S11 is done: one journal with one entry per surface that M3 and M4
added, each followed by its test, or by its absence and the reason. The surfaces S11 listed in
advance, before M3 and M4 were designed, are recorded as absent.

## Surfaces that arrived

### `QUERY2` and its cursor

What crosses the boundary: a request with up to eight terms, an optional order and a 128-byte
cursor in; results (inode, path relative to the domain, flags) and a new cursor out.

- **Authorization of results.** Results come from the homogeneous partition, or from the
  per-result check: path lookup from the descriptor, `inode_permission(MAY_READ)` as the caller,
  search on every directory above, and `getxattr` of every attribute the query reads (stage-3
  review #2 C1, journal 0312). Tests: `QUERY2_PASS`, `ISOLATION_PASS`,
  `TRUNCATED_PERMISSION_PASS`, `TARGET_EXEC_PASS`, `UNPRIV_FAULT_PASS`, `QUERY2_RACE_PASS`,
  the permission-change step of S15 (journal 0250), and under SELinux and Smack the F6 and C1
  checks of `vm/selinux-guest.sh` and `vm/smack-local.sh`.
- **The cursor is authenticated, not secret.** `cursor_encode()` and `cursor_decode()` in
  `layer/index.c` MAC the cursor with SipHash under a random key of the mount, over a hash of
  the query (domain, fallback state, order and terms). A cursor from another query, another
  order, another mount, a remount, or from before the domain fell back is refused with
  `ESTALE`. Tests: the `q2b-cursor-*` checks of `QUERY2_ORDER_PASS`; T2 (journal 0155) changes
  bytes of a cursor whose query hash stays valid, and the MAC alone must refuse it. Cursor files
  written by the test client are private (`0600`; journal 0261).
- **What the cursor holds.** The scan key of the last result *returned*: its inode, the type and
  the first 96 bytes of the value of the scan attribute. `put_result()` fills it only for a
  record copied to the caller, so the cursor holds nothing the answer did not already give. No
  test reads a cursor's bytes; this is by construction, and the reason is recorded here.
- **The cursor is not bound to a uid.** A cursor passed to another user only sets where that
  user's scan starts. The other user's results go through the same authorization. No test,
  because a binding would not change what anyone can see.

### `QUERY2_BATCH`

Up to eight version-2 requests in one call, each authorized as alone. Tests:
`QUERY2_MISSING_BATCH_PASS` (a batch equals its requests one by one; a domain the caller may not
open is refused with `EACCES`; nine requests or one invalid request are refused whole),
`BATCH_RUNTIME_ERRORS_PASS` (faults and invalid requests leave no partial answer that looks
complete; journal 0173), `UNPRIV_FAULT_PASS`, `TARGET_EXEC_PASS`, and the memory-cgroup charges
of the result buffers (`MEMCG_BUFFER_RESULT`, `LIMITS_MEMCG_PASS`).

### `QUERY3`

A version-3 request adds up to four projected attribute names. The values are the index's,
returned with each result.

- **Values only with the results the caller gets** (spec-query-v2 §4.6, "Authorization"). Tests:
  `QUERY3_PROJ_PASS` as uid 1001 in a homogeneous domain and in a domain in fallback, whose
  hidden subdirectory holds files with the same attributes. `proj check` compares the results
  with `QUERY2`'s and every value with the caller's own `getxattr`. New in this journal:
  `SELINUX_QUERY3_PASS`. Under the SELinux policy a confined client runs `QUERY3`. The client
  may read `rw` and `ro`, may not `getattr` `none`, and may read `noxattr` but not its
  attributes. The answer must be exactly the two readable files with complete values. A negative
  round drops the attribute check only for `QUERY3`; the step then fails.
- **A projected attribute refused by a labelling LSM** comes back absent with
  `MOOB_RES_VALUES_INCOMPLETE`. That is `caller_may_get_proj()`, in the spec since journal 0318.
  **No test, and the reason.** SELinux and Smack decide `getxattr` per file, not per name, in the
  sources of the build: `selinux_inode_getxattr()` checks `FILE__GETATTR` and
  `smack_inode_getxattr()` checks `MAY_READ` on the inode, whatever the name. AppArmor and
  Landlock have no `inode_getxattr` hook. Every query reads at least one attribute of each
  result, its term or its order, and `caller_may_get_terms()` checks it first. A file whose
  attributes such an LSM refuses is therefore dropped as a result, before its projection is
  looked at. The path is reached only by a policy that decides per attribute name, such as a BPF
  LSM program. The project has no harness for one. The code stays because the spec promises the
  flag for any LSM. Journal 0323's R3 already left this path and the partial-record path
  unexercised.
- **Malformed requests**: every case of spec-query-v2 §4.6 is refused (`PROJ_INVALID_PASS`),
  including a version-3 request sent to `QUERY2_BATCH`.

### The tracepoints

Five events, in `layer/moobl_trace.h`: `moobfs_domain_build`, `moobfs_domain_release`,
`moobfs_scan_reread`, `moobfs_index_incomplete` and `moobfs_query_chunk`. They carry device
numbers, inode numbers (the domain's directory or the file), counts, sizes, times and error
numbers. They carry no name, path, attribute value or uid. Reading them takes tracefs, which
the kernel limits to root; the layer adds no access of its own. Tests: the suite reads them in
`BUILD_COST_OBSERVED`, `FALLBACK_CHUNK_PASS`, `IXYIELD_PASS`, the build-reread and release steps.
There is no test that an unprivileged user cannot read them, because that access is decided by
tracefs, not by the layer.

### The yield of ADR-0048

A long query releases the index lock every 64 entries visited when a writer waits or the CPU is
wanted, and resumes from its key. The surface is a denial of service: before ADR-0048, one
caller's query could hold the domain's writers for its whole run. Tests: `IXYIELD_PASS` for v1,
`QUERY2`, the equality plan's lockstep walk and `QUERY3`, with its negative round and under
KASAN (journal 0323, R1). Every answer under the writers equals the oracle.

### The client library and the MCP adapter

Both run in user space, as the user who starts them, and reach the layer only through the
system calls above. They add no privilege, so their surface is the files and links they follow.
- **The Python library** (`python/`). Tests: `make pylib-test` in CI. It covers the encoding
  rules against `common/attr.c`, the ctypes layout against `include/moobfs_ioctl.h`, and a
  directory or file swapped for a symbolic link during the walk (journal 0231). The kernel
  backend is the suite's `pylib` step (`MOOBFS_PYLIB_PASS` in the KASAN guest).
- **The MCP adapter** (`moobfs.mcp`, ADR-0024) serves one agent over stdio, as the agent's uid.
  - Content policy (what an agent may store or retrieve) belongs to the client, not to the
    layer.
  - `test_mcp.py` swaps a directory of the path for a symbolic link while the agent reads,
    writes and deletes, and also checks a FIFO (journal 0227).
  - `mcp_mounted.py` is the C7 acceptance on a mounted layer, with servers started as two users
    (journal 0208).
  - Neither runs in CI, because CI does not install `mcp`.

## Surfaces that did not arrive

- **`open_by_handle_at` handles returned by a query.** No query returns a handle. Results carry
  an inode number and a path, and opening one is an ordinary `open` as the caller.
  `docs/value-assessment.md` says S11 must be checked again if this changes.
- **Revisions and snapshots.** Not built. Neither M3 nor M4 added them, and no ADR plans them.
- **Content policy for LLM clients.** It stays in the client, as S11 said in advance. The MCP
  adapter above has none.

## Changes

- `vm/selinux-local.sh` builds `tests/proj.c` statically for the guest. In
  `vm/selinux-guest.sh`, a `QUERY3` check follows the `QUERY2` checks and ends in
  `SELINUX_QUERY3_PASS`.
- `docs/security-roadmap.md`: the S11 row and section point here.
- `docs/testing.md` lists the new marker. `CHANGELOG.md` has an entry.
- Journal 0323's next step points here.

No change to `layer/`.

## Runs

On the dedicated host, 2026-12-09 BRT:

| Run | Time | Result |
| --- | --- | --- |
| `vm/selinux-local.sh`, with the check | 18:15–18:16 | `PROJ_CHECK results=2 pages=1 present=2 absent=0 incomplete=0`, `SELINUX_QUERY3_PASS`; every other `SELINUX_*_PASS` unchanged |
| the same, negative (`caller_may_get_terms()` skipped when the request projects) | 18:16–18:17 | `proj: FAIL: getxattr noxattr user.moob.kind: Permission denied`, then `MOOBFS_SELINUX_FAIL: fsuse: QUERY3 under the policy`: the answer named `noxattr` |

## Limits

- The LSM-refused projection and the partial record of `QUERY3` are not exercised. The reasons
  are above.
- The MCP and LangGraph tests run only where their packages are installed.
- The review is the assistant's own reading. ADR-0049 asks for no second reviewer for S11.

## Next step

Item 5 of journal 0323: the DKMS kernel-upgrade step in a VM.
