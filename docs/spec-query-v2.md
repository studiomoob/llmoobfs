# Specification: per-domain `QUERY` (UAPI v2)

Status: **accepted specification**, 2026-10-11, following from ADR-0009 (alternative E, accepted). The four
points marked **[accepted decision]** were accepted by the maintainer on the same day, in the recommended forms:
domains by `domain_depth`, extended ACLs outside the partition in this version, v1 restricted to
`CAP_SYS_ADMIN`, and `EXDEV` for directories renamed across domains. Implementation in phases (§8).

## 1. Goal

Answer attribute queries within a permission domain without traversing entries of other
domains, without checking the path of each result and without a database engine. Closes the
timing channel of journal 0030, removes the per-result cost of journal 0028 and bounds the cost
per candidate by the size of the domain (journal 0029).

## 2. Domains

- **Definition.** A domain is a directory at a fixed depth below the root of the mount,
  given by the mount option `domain_depth=N` (default 1: each first-level directory is a
  domain; 0 turns domains off and keeps only the v1 behavior). **[accepted decision]** Alternative
  considered: marking domains with a reserved attribute; discarded because any directory owner
  could create or undo domains without the administrator.
- **Partition.** The in-RAM index now has one partition per domain (tree of attribute names
  and, per name, tree of entries ordered by type, value and inode), plus one partition for what
  lies outside any domain (above depth N). The inode-to-record map
  stays global and stores the domain of each inode.
- **Budget.** The `index_budget` still applies to the whole mount; `GET_INFO` now
  reports the number of domains. (Revision of 2026-10-12, journal 0061: the counters of `GET_INFO`, `heterogeneous` and
  `fallback_domains` included, are filled only for `CAP_SYS_ADMIN`; ADR-0011 finding F1.)

## 3. Homogeneity rule

A file only enters the partition of its domain if every process able to traverse the domain
directory can also read it. Since the kernel does not enumerate processes, the rule is checked by
sufficient conditions, evaluated over the inode of the file `f` and that of the domain directory `D`:

1. `f` grants read to every class (`a+r`: owner, group and others) and has no access ACL beyond the
   minimal one; **or**
2. `f` and `D` have the same owner and the same group, neither has an access ACL beyond the minimal one,
   and, for each class (owner, group, others), if `D` grants execute to that class, `f` grants
   read to it.

*Note, 2026-10-15 (journal 0116, finding F9 of ADR-0011):* condition 1 read "`f` grants read to
others (`o+r`)" until this date, and the kernel and the tools implemented it so. It was not a
sufficient condition: the kernel judges the owner by the owner bits and a member of the group by
the group bits, never by those of others (`acl_permission_check`, fs/namei.c), so a file `0604`
of group `staff` is unreadable by the members of `staff` who could traverse `D`. For
intermediate directories the same holds with execute in place of read. Compatibility: no format
changes; a file the old condition admitted and the new one does not becomes heterogeneous (left
out of `QUERY2`, counted and listed by `moobfs-check`) unless condition 2 admits it, which keeps
the common `0644` and `0640`-in-a-group-domain cases in the partition.

Files with an extended access ACL stay outside the partition in this version, except through condition 1.
**[accepted decision]** Handling ACLs would require comparing named entries; it is left for a revision with its own
test.

*Note, 2026-10-28 (journal 0222; implemented and tested in the VM suite):* "an access ACL beyond
the minimal one" (the extended ACL above) is an ACL that may decide otherwise than the mode bits:
one with a named user, named group or mask entry (`posix_acl_equiv_mode()` is not 0), or a
minimal one whose three entries differ from the mode bits, because `acl_permission_check()`
judges everyone but the owner by the ACL's entries. Until this date the kernel counted entries
(more than three), so a minimal ACL that refused others on a `0644` file, which a lower can hold
when it was written outside the VFS, let `QUERY2` answer that file to users who could not read
it; `moobfs-index` and `moobfs-check` took any stored ACL for an extended one. An ACL that cannot
be read counts as extended in the kernel and in the three mirrors. The kernel and the tools never
admit a file with an extended ACL by either condition; "except through condition 1" above is
wrong and kept as written.

A file that does not satisfy the rule is **heterogeneous**: it does not appear in v2 queries, is counted in
`GET_INFO` (`heterogeneous`) and listed by `moobfs-check`. The rule is re-evaluated in the same call
that changes what it uses: `setattr` (mode, owner, group), `set_acl` and creation, under the write lock
of the index. A change of mode, owner, group or ACL of `D` itself marks the partition as "to
re-evaluate"; the next query to that partition re-evaluates all entries before answering
(cost linear in the size of the domain, paid once per change).

*Note, 2026-12-29 (ADR-0063 feature 1, journal 0393; implemented on a branch and tested in the
VM suite, step `queryreport`):* a heterogeneous file still appears in no v2 answer, but a
request with `MOOB_QUERY2_F_REPORT` is told, by `MOOB_QUERY2_OUT_UNEVALUATED`, that its domain
holds such files (§4.8). Without the flag the absence stays silent, as above.

**Q2a implementation (2026-10-11, journal 0035), differences from the text above.** The
proposal remains recorded as above; the implemented behavior is this:

- A change of mode, owner, group or ACL of a **directory** at the domain depth or below
  it (`D` itself or an intermediate one) does not re-evaluate the partition: the domain starts answering
  with per-result permission checking (like v1) until the next mount, and `GET_INFO`
  counts these domains in `fallback_domains`. Reason: re-evaluating would require traversing the subtree
  under the index write lock; the fallback mode is correct, simpler and rare in normal
  use (agent directories do not change permission on every write).
- Intermediate directories between `D` and the file enter the rule through the execute bit: each one
  must let through every process that traverses `D` (condition 1 with `o+x`, or condition 2
  with execute in place of read).
  *Note, 2026-10-27 (journal 0215, ADR-0025):* execute alone was not enough. A search-only
  directory (`0711`) keeps the names under it from those who cannot read it, and `QUERY2`
  handed them out. Since this date each intermediate directory must grant read **and** execute
  (condition 1 with `a+rx`, or condition 2 with read and execute in place of read), and the
  per-result check also asks `MAY_READ` of every directory between the queried directory and
  the result. Compatibility: no format change; files below such a directory become
  heterogeneous.
- A regular file with more than one name (`nlink > 1`) is heterogeneous, because another name may be
  in another domain. When it goes back to one name, it may stay heterogeneous until the next change of
  mode, owner, group, ACL or rename, or until the next mount (fail-safe: it stays out,
  never appears in excess).
- With `domain_depth=0`, v1 keeps the previous semantics and remains open to everyone; the restriction
  to `CAP_SYS_ADMIN` (§4.5) applies when domains are on.
- `MOOB_IOC_QUERY2` with the index off (`noindex`) returns `ENOSYS`, like v1. (Revision of 2026-10-12, journal 0050: both versions now return `EOPNOTSUPP`.) The fields
  `order_by`, `order`, `cursor`, `flags`, padding, reserved fields and the `MISSING_OK` flag must
  be zero in this phase (`EINVAL`); they come in phases Q2b and Q2d.

## 4. Interface (UAPI v2)

### 4.1 `MOOB_IOC_QUERY2`

Issued on an open descriptor of the **domain directory** (not the root). Any other descriptor
returns `ENOTTY`; domains off (`domain_depth=0`), `EOPNOTSUPP`. (Since 2026-12-18, a request
with `MOOB_QUERY2_F_SCOPED` may also be issued on a directory below the domain directory: §4.7.)

New fields relative to v1:

- `version = 2`.
- Up to 4 terms with the v1 operators, plus the per-term flag `MOOB_TERM_MISSING_OK`: the term
  also matches entries that do not have the attribute (validity and expiry of the "missing or greater
  than" kind). At least one term must be without that flag, except when there is `order_by`.
- Optional `order_by`: name of an attribute of type `int64`, `time`, `double` or `string`, and
  `order` (`ASC` or `DESC`). Without `order_by`, the order is that of the scan (unspecified).
- `limit` from 1 to 4096 and an opaque 128-byte `cursor`: the response returns in `cursor` the next
  position when `truncated = 1`; resending the same query with that `cursor` continues from there. A
  cursor from another query, from another mount or after re-evaluation of the partition returns `ESTALE`.
- Results: `ino`, `flags` and path **relative to the domain directory**.

**Q2b implementation (2026-10-11, journal 0036), additions to the text above.**

- The ordering type is explicit: field `order_type` (`string`, `int64`, `double` or `time`),
  taken from the structure's padding, without changing its size. An attribute may have entries of
  different types; only those of the requested type enter the ordering. This makes "wrong type" a
  verifiable input error (`EINVAL`), while `order_by` with a valid name that no file in the
  domain has returns an empty response, not an error: the absence of an attribute is not a
  malformed request.
- Ties in value are broken by inode number, in the same direction as the order.
- The cursor is the key (type, value, inode) of the last delivered result, plus a digest of the
  query (domain, fallback state, ordering and terms; the `limit` may change between
  pages) and an authentication code, both with a random per-mount key. Corrupted,
  from another query, from another mount or issued before the domain went into fallback:
  `ESTALE`. Values of up to 96 bytes go in the cursor; larger ones are recovered from the current
  entry of the inode, which must still have the same type, size and prefix, otherwise `ESTALE`.
- Pagination is keyset-based, as in databases: entries created, removed or with a changed value
  between pages may appear twice or not appear; those that did not change appear
  exactly once.
- Without `order_by`, the cursor also works, over the scan order of the first term.

*Note, 2026-10-28 (ADR-0026, journal 0222; implemented and tested in the VM suite):* the term
(`struct moob_query_term`) had one byte of implicit tail padding after `pad[3]`. It is now
`pad[3]` of `pad[4]`, and every byte of `pad` must be zero in `QUERY`, `QUERY2` and each query of
`QUERY2_BATCH` (`EINVAL` otherwise). Size (1098 bytes), offsets and command numbers are
unchanged; a caller that zeroes the request is unaffected, one that left a nonzero byte there now
gets `EINVAL`. The ioctl magic stays `'M'`, shared with other in-tree users (ADR-0026).

### 4.2 Authorization

On receiving the call, the kernel checks `MAY_EXEC | MAY_READ` on the domain directory with the
caller's credentials (the ancestors were checked when the descriptor was opened). If
it passes, the results come from the partition without per-result checking: the homogeneity rule
guarantees that whoever traverses the domain can read each file indexed in it. Timing contract
(TOCTOU): the same as v1; a concurrent permission change takes effect from the next call.
When fallback or an inode-labeling LSM requires a per-result path/permission
check, an `ENOMEM` from that check refuses the call rather than silently
omitting a readable result (correction, 2026-10-22, journal 0178). An ordinary
access denial or stale path still excludes that candidate. The same rule
applies to the per-result checks of v1 `QUERY`.

*Note, 2026-12-29 (journal 0392, ADR-0065 option E, issue #269; implemented and tested in the
VM suite, step `checkerror`):* the paragraph above names `ENOMEM` only, and until this date every
other error of the check excluded the candidate as a denial does. The rule is now, for the
per-result checks of `QUERY`, `QUERY2`, `QUERY2_BATCH` and `QUERY3`:

- a denial or a path that no longer reaches the file as recorded (`EACCES`, `EPERM`, `ENOENT`,
  `ENOTDIR`, `ESTALE`, `ELOOP` from a component replaced by a symbolic link, `EXDEV` from a
  mount over a component, `ENAMETOOLONG`) excludes the candidate, as before;
- `ENOMEM` and `EINTR` refuse the call;
- any other error (`EIO`, `EUCLEAN`, `EBADMSG`, ...) refuses the call only where the caller is
  entitled to the file without the step that failed: a scoped query (§4.7) on a homogeneous
  domain, which checks no permission per result, or an error from `getxattr` of a term, the
  order or a projected name, which comes after the read and listing checks passed and after
  `getxattr`'s own authorization (only under an inode-labelling LSM);
- elsewhere (fallback, the v1 `QUERY`, an error in the lookup or in a permission check) the
  candidate is excluded, as a denied one is: the reply is the one the caller would get if the
  file did not match, so an error cannot tell it that a file it may not read holds its value.
  The tracepoint `moobfs_query_check_error` (tracefs, root only) gives the device, domain,
  errno, the stage (`lookup`, `permission`, `list`, `getxattr`) and whether the call was
  refused. Nothing is logged by the layer; the lower's own messages are unchanged.

A refused call returns the error with no count, results or cursor, as for `ENOMEM` (§4.3 for
batches); a paging client keeps the pages it has and resends from its last cursor, which meets
the error again while the lower fails. `docs/spec-m3.md` carries the matching note.

### 4.3 `MOOB_IOC_QUERY2_BATCH`

Up to 8 v2 queries over the same domain in one call, with concatenated results and one count
per query. Union and duplicate removal are left to the client. Covers "or" across values
(tags, types) with one call.

**Q2d implementation (2026-10-11, journal 0038), differences and additions.**

- The batch carries a vector of complete `moob_query2` requests, each with its own results
  vector, `limit`, `count`, `truncated` and `cursor`, instead of a single vector of concatenated
  results. A client that wants contiguous results points the requests at slices of
  one same vector. Reason: each request stays pageable by its own cursor, without a rule for
  splitting the limit among requests.
- All requests are validated before any execution; an invalid request refuses the whole
  batch with `EINVAL` and nothing is written back. The requests run in order, each under its
  own acquisition of the index lock: the batch is not a single snapshot.
- **Runtime errors (clarification, 2026-10-21, issue 112, journal 0173).** Only
  a zero return makes the batch's output usable. Result arrays are copied as
  requests complete; the output headers are copied after all requests succeed.
  A later execution error can therefore leave earlier results written without
  their output counts or cursors. A fault during the final header copy may also
  leave partially written headers. There is no rollback or partial-success
  protocol. On any error, discard every result, output count, truncation flag
  and cursor from that call; none identifies a usable completed prefix. After
  addressing the cause, reinitialize the output fields and retry as fresh
  requests or from cursors retained from previous successful calls. This
  clarifies existing behavior without changing the UAPI; the no-output promise
  above applies to validation failures before execution.
- `MOOB_TERM_MISSING_OK` lives in the term's flags byte (formerly `reserved[0]`, renamed
  `flags`). v1 refuses any flag (`EINVAL`). `EXISTS` with the flag is refused ("exists or
  missing" would match everything). An attribute present with another type, invalid or raw (`raw`) counts
  as present or missing according to the index: a different type is present and does not match; invalid and
  raw are not indexed and count as missing.
- In the simple scan, the kernel drives by the first term without the flag (on a copy of the terms;
  the cursor digest uses the request order). The intersection uses only `EQ` terms without the flag.

### 4.4 Execution plan in the kernel, without a planner

- With `order_by`: walks the tree of the ordering attribute in the partition, in the requested order, and
  tests the terms on each entry until the `limit` is filled.
- Without `order_by` and with two or more equality terms without `MISSING_OK`: intersection by
  leapfrog over the runs of those terms, which are already ordered by inode within
  each value; the remaining terms are tested on each inode of the intersection.
- In the other cases: scan of the first term without `MISSING_OK`, as in the corrected v1.

**Q2c implementation (2026-10-11, journal 0037).** The intersection applies to `QUERY2` without
`order_by` with two or more `EQ` terms; v1 keeps the scan of the first term, to
serve as a comparison baseline. The first `EQ` term, in request order, drives: the results
come out in inode order and the cursor stores the value of that term with the last inode. Each step is
a logarithmic search in the tree of each term, until all reach the same inode; the remaining
terms (including the `EQ` ones, for simplicity) are tested only on the inodes of the intersection.

**Revision of the equality plan (2026-10-12, journal 0044).** Measured on the host of journal 0042,
the leapfrog only won when the run of the first term was long and was 2.7 to 3.6 times
slower than the simple scan when it was short. The plan became: measure the
runs of the `EQ` terms in parallel until the first one ends and scan only that one, testing all
the terms. Resuming this plan uses only the inode. The original proposal of §4.4 remains recorded
above.

### 4.5 v1

**[accepted decision]** Proposal: `MOOB_IOC_QUERY` (v1) on the root continues to exist, with the current
semantics, but only for those with `CAP_SYS_ADMIN` in the initial user namespace (administration
tools and comparison with the oracle). For everyone else it returns `EPERM`, because it traverses all
domains and keeps the timing channel. Alternative: keep v1 open and document the channel.

### 4.6 `MOOB_IOC_QUERY3`: values with the results (projection; ADR-0014, ADR-0046, ADR-0047)

*Revision of 2026-12-03 (journal 0318).* Proposed with the projection batch. It is implemented
and tested only when journal 0318 says so. Versions 1 and 2 do not change.

`QUERY3` is `QUERY2` that also returns, with each result, the values of up to four attributes
the caller names. It is issued on the same descriptor as `QUERY2`, with the same errors for the
descriptor and the domain. It runs the same plans with the same authorization, returns the same
results and pages with the same cursors.

**Request** (`struct moob_query3`):

- `base`: a `struct moob_query2`, validated as in §4.1, with these differences:
  - `base.version` is 3;
  - `base.results` points to `struct moob_query3_result[base.limit]`.
- `nproj`, from 1 to `MOOB_PROJ_MAX` (4).
- `proj[0..nproj-1]`: attribute names as in the terms, without `user.moob.`.
  - Each name is NUL-terminated, and the rest of its slot is zero.
  - A name may appear only once.
  - The slots after `nproj` are all zero.
- `values` and `values_size`: a user buffer for the values.
  - `values_size` is at most `MOOB_QUERY3_VALUES_MAX` (1 MiB).
  - `values` may be 0 only when `values_size` is 0.
- `values_used` (output): the bytes of the buffer that were written.
- `pad` and `reserved` must be zero.

Anything else gives `EINVAL`, and nothing is written. `QUERY2_BATCH` does not take version 3
requests (ADR-0047).

**Result** (`struct moob_query3_result`):

- `ino`, `flags`, `path_len` and `path`, as in `struct moob_query_result`.
- `values_off` and `values_len`: where in the values buffer this result's values are.

**Values.** Each result has `nproj` values, packed one after the other in `proj` order with no
alignment. Each value is:

- a 4-byte head, `struct moob_value_head`:
  - `type`: a `enum moob_attr_type`, or `MOOB_VALUE_ABSENT` (0);
  - `flags`: 0;
  - `len`: the payload's length, in host byte order;
- followed by `len` bytes of payload, encoded as in an attribute after its type byte (values
  little-endian, as in the terms).

An absent value has `type` 0 and `len` 0. A value is absent when the index holds no typed
entry for that name on that file. That includes:

- an attribute the file does not have;
- a raw attribute (never indexed);
- an attribute with an invalid encoding.

One result's values take at most `MOOB_PROJ_RESULT_MAX` bytes, that is 4 × (4 + 1024).

**Paging with values.** Results are added in order while their values fit in the buffer.

- A result whose values do not fit ends the page, as the result limit does: `truncated` is 1,
  and the cursor points after the last result returned.
- If the first result of the page does not fit, the call returns `ERANGE`, as `getxattr` does
  for a buffer that is too small. A buffer of at least `MOOB_PROJ_RESULT_MAX` bytes never gives
  `ERANGE`.

The values are gathered in kernel memory while the index is read. Like the results, they are
copied out only after `query_sem` is released (finding F7).

**What a value means.** It is the value the index holds. That value is current for every change
made through the layer.

- A change made on the lower filesystem behind the layer (non-promise 2 of ADR-0011) reaches
  the index only when the domain is next built. Until then, `getxattr` reads the file's current
  value and `QUERY3` does not.
- The terms are tested against the same entries, so a result and its values agree with each
  other.

PostgreSQL states the same limit for index-only scans, which can skip the heap only while its
visibility map vouches for the entry.

**`MOOB_RES_VALUES_INCOMPLETE`** (result flag). The absent values of this result are not
certain, and `getxattr` may tell more. It is set in two cases:

- **A partial record.** The index's record of the file is not known to hold every attribute of
  the file. That happens when a write made during the domain's build created the record and a
  rename then left the file to its hook (F1, journal 0266).
- **Refused by a labelling LSM.** With an LSM that labels inodes (§4.2, finding F6), each
  projected attribute is authorized as `getxattr` would authorize it. A projected attribute the
  caller may not read is returned as absent, with this flag.

A result is never dropped because of its projection, so `QUERY3` returns the same results as
`QUERY2`.

**Authorization.** Values are returned only for results the caller already gets: from the
homogeneous partition, or after the per-result check (§4.2).

**Cursors.** The projection is not part of the query digest. A cursor from `QUERY2` continues
the same query under `QUERY3` and the reverse; only the terms and the order matter, as in §4.1.

**Required tests** (in addition to §7):

1. Every projected value is equal to `getxattr` on the same file, for every type, on the three
   lowers.
2. Absent values: an attribute the file does not have, a raw attribute and a name no file
   carries.
3. A values buffer too small for the first result gives `ERANGE`. One that fits only some
   results ends the page, and continuing from the cursor returns the rest.
4. Invalid requests: `nproj` of 0 or 5, an invalid name, a repeated name, a nonzero unused slot,
   `values_size` above the ceiling, `values` 0 with a size, nonzero `pad` or `reserved`, and a
   version 3 request in `QUERY2_BATCH`.
5. `QUERY3` and `QUERY2` return the same results, homogeneous and in fallback.

### 4.7 Scoped queries (ADR-0054)

Moved here from [ADR-0054](decisions/0054-query-scoped-to-an-opened-directory.md) section 10
when the feature was implemented (2026-12-18, journal 0354). Accepted on 2026-12-15. What was
tested, and where, is recorded in journal 0354.

`QUERY2`, `QUERY2_BATCH` and `QUERY3` requests may set `MOOB_QUERY2_F_SCOPED` (bit 0 of `flags`;
`base.flags` in `QUERY3`). Other bits of `flags` stay zero (`EINVAL`). (*Note, 2026-12-29,
journal 0393:* bit 1, `MOOB_QUERY2_F_REPORT`, is defined since, §4.8; it may go with this flag.)

- With the flag, the descriptor may be the domain directory `D` or a directory `S` below it, in
  the same domain. A descriptor that is neither, or a directory above the domain depth, gets
  `ENOTTY`. In a batch on a descriptor other than `D`, every request must carry the flag
  (`EINVAL`).
- The caller needs `MAY_EXEC | MAY_READ` on `S`, `MAY_EXEC` on `D`, and `MAY_EXEC | MAY_READ`
  on every directory strictly between `D` and `S` (`EACCES`). The last is checked once per
  call (decision of 2026-12-18, journal 0354).
- Results are those of the unscoped request on `D`, as it is computed for the same caller,
  whose single name lies below `S` and resolves from the descriptor, without crossing a mount
  or a symbolic link, to the same inode (number and generation). Paths are relative to `S`. A
  result whose name is not known, or does not resolve, is left out. `count`, `truncated` and
  the values of `QUERY3` refer to the scoped results. A scoped answer is therefore never wider
  than the unscoped answer on `D`, in a homogeneous domain or in fallback. (A caller with
  search alone on `D` gets `EACCES` for the unscoped request; the subset is that of the answer
  the unscoped request computes for its credentials.)
- The cursor digest includes the flag and the scope (lower inode number and generation). A cursor
  presented with another scope, or without the flag, gets `ESTALE`.
- `GET_INFO` sets `MOOB_FLAG_QUERY_SCOPED`.
- Everything else in §4.1 to §4.6 and §9 applies unchanged.

**Implementation details (2026-12-18, journal 0354), within the text above.**

- *Order of the checks* (accepted by the maintainer on 2026-12-18, journal 0354; pinned by the
  step `scopedquery`). On every descriptor, first: no index or domains off, `EOPNOTSUPP`; not a
  directory at or below the domain depth, `ENOTTY`.
  - On `D`, nothing changes: `MAY_EXEC | MAY_READ` on `D` (`EACCES`, §4.2) before the request
    is read; then reading it (`EFAULT`); then, for a removed `D`, `ENOENT` when flagged; then
    validation (`EINVAL`, an unknown flag bit included); a removed `D` unflagged gets `ENOENT`
    when the domain is pinned.
  - On `S`, the request must be read to know whether it carries the flag: reading it
    (`EFAULT`); without the flag, `ENOTTY`; a removed scope, `ENOENT`; then authorization
    (`EACCES`: `S`, then `D`, then the directories between them); then validation (`EINVAL`).
    So an unreadable request on `S` gives `EFAULT`, not `ENOTTY`, and a malformed unflagged
    one gives `ENOTTY`.
  - `QUERY2_BATCH`: as above, with the request replaced by the header and then the requests.
    On `S`: reading the header (`EFAULT`); a header with a wrong version, no request, more than
    `MOOB_QUERY2_BATCH_MAX` or a reserved field set (`EINVAL`); reading the requests
    (`EFAULT`); a mix of flagged and unflagged requests (`EINVAL`, on any descriptor, before
    anything runs); a readable, well-formed batch without any flagged request (`ENOTTY`); then
    `ENOENT`, `EACCES` and the validation of each request (`EINVAL`).
  - `QUERY3`: as `QUERY2`, with the projection validated with the request.
- *`GET_INFO`.* The flag is set when the index is on and `domain_depth` is not 0, where `QUERY2`
  itself is answered; with domains off, a scoped request gets `EOPNOTSUPP` as an unscoped one.
- *The proof.* Each candidate whose name passes the pre-filter (its name starts with the
  scope's name and `/`) is resolved from the descriptor with `vfs_path_lookup()` and
  `LOOKUP_NO_XDEV | LOOKUP_NO_SYMLINKS`, with the index lock and `query_sem` released, and
  retried under the `rename_lock` sequence, as the per-result check of §4.2 is. In a
  homogeneous domain it checks only that the walk stays on the descriptor's mount and reaches
  the candidate's inode: its number and the lower inode's generation, which the record keeps,
  so that a number freed and given to another file is not taken for it (review finding F1,
  journal 0354; a generation changed since, by `FS_IOC_SETVERSION`, costs completeness only).
  The walk itself asks search permission on each directory from `S` down. In fallback, or with
  an inode-labelling module, it is the per-result check of §4.2, anchored on `S`: it asks
  `MAY_READ` on the file and on the directories from `S` down. The directories between `D` and
  `S` are checked once per call, before the query runs.
  *Dated note, 2026-12-19 (journal 0354):* this paragraph first said that the directories
  between `D` and `S` were not checked, so that a caller who meets a search-only directory
  between them could be given, in fallback, a file below `S` that its unscoped answer on `D`
  leaves out. That contradicted the bullet on results above (review finding F3). The
  maintainer decided on 2026-12-18 to check them, which keeps the bullet true.
- *Directory renames.* Since every scoped query resolves its candidates with `query_sem`
  released, it can get `EAGAIN` (§9) when directories keep being renamed in the domain between
  its chunks, as a query in fallback can; an unscoped homogeneous query holds `query_sem` from
  one chunk to the next and meets `EAGAIN` only when it is first pinned (review finding F8). A scope renamed within `D` keeps its cursor valid: the digest names the scope's inode,
  not its name.
- *Candidates the pre-filter refuses* take no room in a chunk when they hold no inode or dentry
  reference to drop; they do not count toward `limit` or `truncated`.

### 4.8 Reporting files no answer evaluated (ADR-0063 feature 1)

Accepted by the maintainer on 2026-12-29 (ADR-0063 option B first, as feature 1; option C,
partitions by permission signature, only after this feature's evidence). Written with the
code, the same day, on the branch `claudiofp/adr0063-feature1` (journal 0393), not yet on
`main`; what was tested, and where, is recorded in journal 0393.

`QUERY2`, `QUERY2_BATCH` and `QUERY3` requests may set `MOOB_QUERY2_F_REPORT` (bit 1 of
`flags`; `base.flags` in `QUERY3`), alone or with `MOOB_QUERY2_F_SCOPED`. Other bits of `flags`
stay zero (`EINVAL`).

- The field `reserved[0]` of `struct moob_query2` is renamed `out_flags`; `reserved` keeps
  `reserved[1..3]` as `reserved[0..2]`. Size, offsets and command numbers are unchanged.
  `out_flags` must be zero in every request (`EINVAL`), as `reserved[0]` was, flagged or not.
  *Superseded on 2026-12-30 (review finding F3, journal 0393):* `out_flags` is ignored on
  input, like `count` and `truncated`, and every successful reply writes it (0 without the
  flag), so that a client may reuse a reply as the request for the next page. Before, such a
  loop failed with `EINVAL` on the second page only where the bit was set, which a client
  following the compatibility rule below would take for a module older than the flag.
- With the flag, a successful reply sets `MOOB_QUERY2_OUT_UNEVALUATED` (bit 0 of `out_flags`)
  when the domain held, as the call began or as it ended, at least one indexed file in its
  heterogeneous partition (§3): a file that fails the homogeneity rule, has more than one name,
  or holds a record left there until its next change (§3, Q2a notes). Such files are in no
  answer, homogeneous or in fallback, and no query evaluated them for the caller. The bit means
  "the answer may lack files the caller could read"; it is not set because of files the caller
  cannot read that the rule admits (fallback's per-result checks), and it does not say whether
  the caller could read the files it covers.
- The bit depends only on the domain: not on the terms, the order, the cursor, the projection,
  the scope or the caller's credentials. A scoped request may get it when no such file lies
  below its scope. Its cost is one counter read, O(1): no file is walked or checked for it.
- *Added on 2026-12-30 (review finding F2, journal 0393; the maintainer's decision: the code
  follows this document's audience).* The domain's state is reported only to a caller that may
  list the domain directory (`MAY_READ` on it). An unscoped request already needs that (§4.2).
  A scoped request needs only search permission on the domain directory (§4.7); when its caller
  lacks `MAY_READ` there, the reply sets `MOOB_QUERY2_OUT_UNREPORTED` (bit 1 of `out_flags`)
  together with `MOOB_QUERY2_OUT_UNEVALUATED`, whatever the domain holds, and the counter is
  not read. Both bits together mean "not known": a client that knows bit 1 reports "unknown";
  one that reads only bit 0 takes the answer as possibly incomplete, the safe reading, and
  learns nothing about the domain since the reply is constant. The permission is checked only
  when a request of the call sets the flag, once per call (a batch: once), before the domain
  is pinned, so that a security module logs no denial for a request that did not ask.
- Without the flag `out_flags` stays 0 and nothing else changes. In a batch the flag is per
  request (a batch may flag some requests and not others; the scoped flag stays all or none,
  §4.7); each request's reply carries its own bit.
- The cursor digest does not cover the flag: a cursor from a flagged request continues an
  unflagged one and the reverse, since the results are the same.
- A file outside every domain's partition (one that could not be placed, kept moving, or lies
  above every domain; §3) is counted in no domain and does not set the bit.
- A file with names in two domains has one record, counted in one of them (review finding F1,
  2026-12-30). Through the layer such names cannot be made since that date (§5: links and
  renames that would make them return `EXDEV`); a link made on the lower, behind the layer or
  before the mount, still can, and then the other domain answers without the file and without
  the bit.
- `GET_INFO` sets `MOOB_FLAG_QUERY_REPORT` (0x100) wherever it sets `MOOB_FLAG_QUERY_SCOPED`.
- Compatibility: an addition. A module older than this feature refuses the flag with `EINVAL`
  (an unknown bit of `flags`), on the domain directory and, with the scoped flag, below it; a
  client tells that apart from an invalid request by `GET_INFO` or by sending the same request
  without the flag. Older clients never set the flag, so they get the same answers, cost,
  cursors and an `out_flags` of 0. Source code that named `reserved[3]` of `struct moob_query2`
  no longer compiles (the array has three elements); binary layout is unchanged.
- The disclosure accepted by ADR-0063 (option B): a caller that may open (list) the domain
  directory can poll the bit and learn when the first file of the domain that fails the rule appears or
  the last goes, one bit per call, the kind of write-activity channel recorded as ADR-0011 F1
  and stage-3 exception R2, narrower than both. It says nothing about any file's values.
- Clients complete or flag the answer; the kernel only reports (ADR-0063 §8). The Python
  library's `Domain(unevaluated=...)` reports the bit (`last_unevaluated`) or, with `"walk"`,
  answers instead from a walk of the directory as the caller (`moobfs.scan` with
  `rule=False`); `Scope` reports only; the MCP server says `"unevaluated"` in `query`'s reply,
  with a note, and with `--complete` answers from the walk. `find()` does not set the flag.
  `MOOB_QUERY2_OUT_UNREPORTED` makes `last_unevaluated` `None` and the MCP server's
  `"unevaluated"` `null`, "not known" (since 2026-12-30). The MCP server keeps one `Domain` per
  domain directory, made again when the device under it changes, so that a module that refuses
  the flag is asked once (review finding F4).

**Implementation (2026-12-29, journal 0393), within the text above.** `struct moobl_domain`
counts the records of its heterogeneous partition (`hetero`), kept under the index lock where a
record's partition changes (`rec_set_partition()`) or a record is freed
(`inode_rec_put_if_empty()`), beside the mount-wide `hetero_count`; the outside part's record
counts what is placed in no domain. `query2_exec()` reads the count with the domain pinned
(`query_sem` held for reading) before `query_run()` and after it, since `query_run()` may yield
`query_sem` between chunks, and sets the bit if either read was nonzero. No lock is added or
held longer. Since 2026-12-30 `query2_scope()` checks `MAY_READ` on the domain directory of a
scoped request that sets the flag (`struct moobl_qtarget.unreported`), with no index lock held,
and `query2_exec()` clears `out_flags` before it writes the reply.

## 5. Rename across domains

A file renamed into another domain: its entries change partition in the same call, and the homogeneity
rule is re-evaluated at the destination. A **directory** renamed into another domain: returns
`EXDEV`, as across filesystems; `mv` then copies and deletes. **[accepted decision]** Avoids moving
whole subtrees between partitions inside a `rename`.

*Added on 2026-12-30 (review finding F1 of pull request 286, journal 0393; the maintainer's
decision; on a branch).* A **hard link** whose new name is in another domain than the existing
name returns `EXDEV`, and so does a **rename** that would carry a name of a file with more than
one name (`nlink > 1`; either name of `RENAME_EXCHANGE`) into another domain. "Another domain"
includes none: a name above every domain, at the domain depth itself, or too deep to place
(§3) is in no domain, and a link or such a rename between no domain and a domain is refused
too. Links and renames within one domain, and within no domain, are unchanged; a file with one
name still moves across domains (above). Reason: a file has one record, placed in the domain of
the name the last change came through (§3); with names in two domains it counted in one only,
so the other domain answered without it and without `MOOB_QUERY2_OUT_UNEVALUATED` (§4.8), the
silent miss the bit exists to end. XFS and ext4 refuse links and renames across project-quota
trees with `EXDEV` for the same kind of reason (`xfs_link()`, `xfs_rename()`, `ext4_link()`).
`ln` then fails and `mv` copies, which gives the destination a separate file. Compatibility: a
change of behavior through the layer only; the lower is unchanged, and a link made on the lower,
behind the layer or before the mount, can still give a file names in two domains: that case
remains a silent miss in one of them (stated in §4.8).

## 6. Tools

- `moobfs-index --domain DIR`: oracle that evaluates the same homogeneity rule and answers only
  about the domain, for comparison.
- `moobfs-check --domain-depth N`: lists the files left out of `QUERY2` answers, with the reason
  (implemented in journal 0090; until then the tool did not do it).
- `bench`: W3 shape per domain and the timing-channel experiment of journal 0030 as a test.

## 7. Required tests

1. Invalid inputs: version, terms, `MISSING_OK` flag alone without `order_by`, `order_by` on a
   nonexistent attribute or of the wrong type, `cursor` corrupted, from another query and after
   re-evaluation (`ESTALE`), descriptor that is not a domain (`ENOTTY`), `domain_depth=0`
   (`EOPNOTSUPP`), batch with more than 8 queries.
2. Equivalence with the per-domain oracle, in all W3 shapes, on the three lower filesystems.
3. Homogeneity: a `chmod` that makes a file more restricted removes it from the results on the next
   call; reverting brings it back; an extended ACL excludes it unless readable by everyone; a change in the
   mode of the domain directory triggers re-evaluation.
4. Timing channel: the latency of a query in a domain with 10 files does not vary (within noise)
   when another domain goes from 0 to 20 000 files that match the predicate.
5. Isolation: a user without access to the domain directory cannot open it or query.
6. Rename: a file across domains changes partition; a directory across domains returns `EXDEV`.
   Since 2026-12-30 (§5): a hard link across domains, and a rename of a name of a file with
   more than one name across domains, return `EXDEV` (step `queryreport`).
7. Ordering and cursor: "N most recent" equal to the ordered oracle; full pagination by cursor
   returns the same set as the query without a limit.
8. Concurrency: the race test of journal 0020 applied to v2, including `chmod` on the domain
   directory during queries.
9. KASAN and lockdep without diagnostics; v1 restricted as in 4.5.

## 8. Phases

| Phase | Content | Done-when criterion |
| --- | --- | --- |
| Q2a | Per-domain partitions, homogeneity rule, `MOOB_IOC_QUERY2` without `order_by`, v1 restriction | Tests 1, 2, 3, 4, 5, 9 |
| Q2b | `order_by`, `cursor` | Test 7 |
| Q2c | Leapfrog intersection | Equivalence and measurement against Q2a in the `namespace AND agent` shape |
| Q2d | Batch and `MISSING_OK` | Tests 1 and 2 for the new fields |
| Q2e | Rename across domains | Test 6 and 8 |

Each phase comes in through its own pull request, with a journal in `docs/history/`, the VM suite and
KASAN, and a measurement on the Azure host compared with journal 0029.

**Status note (2026-10-12, journal 0052).** Test 6 (renames across domains: `EXDEV` for directories,
repartition for files) landed with Q2a. Q2e therefore adds test 8: the `QUERY2_RACE_PASS` block of the
suite races mode changes, renames, unlink and recreate, files moving to another domain and back,
and `chmod` of the domain directory against paged `QUERY2` over the plain, equality and ordered
plans. Q2c and Q2d went in one combined pull request by the maintainer's decision, and the
measurements moved from the Azure host to the Mac mini host (journal 0042).

## 9. Building a domain on demand (ADR-0012, journal 0098)

Status: implemented and tested in the VM (journal 0098) for items 1, 2, 5 and 6 of ADR-0012;
items 3 and 4, releasing built domains, in journal 0101 (last bullets). This section
replaces "the index is built at mount" wherever earlier sections or documents say so; what a
query answers does not change.

- **Mount** reads nothing but whether the lower root answers `listxattr`. No file is scanned.
- **States.** A domain is not built, being built, or built. "Outside" (what lies above depth N,
  and everything when `domain_depth=0`) is one more unit with the same three states.
- **First query.** `MOOB_IOC_QUERY2` and `MOOB_IOC_QUERY2_BATCH` on a domain that is not built
  build it before answering, by scanning that domain's subtree with the mounter's credentials
  and the homogeneity rule of section 3. Other callers of the same domain wait (the wait can be
  interrupted by a fatal signal, `EINTR`). The authorization of section 4.2 comes first: a
  caller who may not query the domain cannot make it be built.
- **Mount-wide `MOOB_IOC_QUERY`** builds "outside" and every domain directory that exists at
  that moment, then answers. Its first use after a mount costs what the mount scan used to.
- **Writes.** A change to a file whose domain is not built does not touch the index: the build
  will read it. A file that enters a built domain from one that is not (rename, new hard link)
  has its attributes read from the lower filesystem at that moment; one that leaves the built
  part is dropped.
- **Build against concurrent writes.** The domain stays writable during the build. The scan
  announces the file it is reading, reads its attributes with no lock held, and replaces that
  file's entries under the index lock only if no write path touched the same file meanwhile,
  reading the file again otherwise. A file is absent from the index or whole in it. This is the
  online index build of Mohan and Narang (SIGMOD 1992) in its variant without a side file for
  attribute writes. Three cases need more than that:
  - a **directory renamed** during the build can carry a subtree from a part not yet scanned
    into one already scanned. The rename records the directory in a side list of the domain,
    and the build scans it again, in the order of the renames, before the domain is declared
    built;
  - a **file renamed** during the build may have a record that holds only the attributes
    written since the build began (the scan had not reached it). The rename reads the file
    whole from the lower filesystem, also when the build ends between the rename and its
    update of the index: whether a record is whole is kept with the record, not taken from the
    state of the domain (finding F1 of the TLA+ model, corrected on 2026-11-04, journal 0266);
  - an **unlink of one of several names** (or a rename over one) while the build reads the file
    through that name makes the reading be done again, so the record is not stored under the
    removed name. A record already stored under it makes the build start again, or a built
    domain be built again by its next query (finding F2, journal 0266);
  - a **write to a file that has just been unlinked** (the path was resolved before the
    unlink) is not indexed: the file has no name left.
- **Where a file is** (its depth and its domain directory) is read as one consistent view
  under the dcache's `rename_lock` sequence counter, and a write computes it again if a rename
  or a link completed meanwhile. Two separate walks let a rename between them misplace the
  write (found by `tests/buildrace.c`, journal 0098).
- **A directory renamed in a built domain makes the domain stale.** The names recorded below
  it are old, and its files now have other directories between them and the domain, so their
  homogeneity may have changed. The next query on the domain takes it down and builds it
  again. A rename of a domain directory, or of a directory above it, does the same to every
  domain. This replaces "names stay stale until the next mount" (`MOOB_FLAG_PATHS_STALE` still
  reports that a directory was renamed since mount; since 2026-11-19, with domains on, to
  `CAP_SYS_ADMIN` only, since a rename in a domain the caller cannot traverse also sets it,
  journal 0312). A result whose cached name is not under the queried domain, as between a
  rename's index hook and the VFS's move of the dentry, is given without a path
  (`MOOB_RES_PATH_UNKNOWN`). Cost: the query after such a rename pays
  the build of the whole domain.
- **A running query keeps its domain.** `QUERY2`, `QUERY2_BATCH` and `QUERY` hold a semaphore
  for reading while they run; taking a built domain down takes it for writing.
- **Errors a first query can now return**, besides those of section 4: `ENOMEM` (no memory, or
  the domain does not fit `index_budget`), `EAGAIN` (the domain kept changing: 16 readings of
  one file each overtaken by a write to that file, or directories renamed in it for 64 rounds
  or between 8 attempts to start, or, since ADR-0043, the work allowance spent on rescans of
  renamed directories or on another attempt; the caller may retry), `EINTR`, and any error
  the lower filesystem returned to the scan. After a failed build nothing of the domain is left
  in the index, and the next query tries again. A build never answers with part of a domain: an
  ACL or a name that could not be read fails it. One exception, by decision (journal 0156): a file
  whose attribute list is longer than `XATTR_LIST_MAX` (64 KiB, reachable on btrfs with many
  non-typed `user.*` names) is left out of the index, and `moobfs-check` reports it. Failing the
  build would let any user who can write such a file in a shared domain make the domain
  unanswerable for everyone.
- **`GET_INFO`.** New flag `MOOB_FLAG_ON_DEMAND` (0x40), set whenever the index is on. New
  fields in space that was reserved or padding: `domains_built` (`__u32`, "outside" included),
  `domain_builds` (`__u32`, builds completed since mount) and `domain_releases` (`__u32`, built
  domains released since mount, journal 0101; `domain_builds` was a `__u64` until then, never
  published). Like the other counters they are
  filled for `CAP_SYS_ADMIN` only, and `index_used`, `index_entries`, `index_inodes` and
  `heterogeneous` now cover the built domains only. The structure keeps its size and the
  fields already published keep their offsets; the new ones are output in what was padding and
  reserved space, which `docs/compatibility.md` (section 3) allows while the interface is
  experimental. A program that needs the whole-mount counters must first issue the mount-wide
  `QUERY`.
- **Not changed:** the attribute encoding, the `QUERY2` request and reply, cursors (a cursor is
  bound to the mount and carries a value and an inode number, not a position in memory, so it
  resumes after its domain was released and built again; argued from the code, not tested;
  note of 2026-10-14: now tested by the suite step `release`, journal 0103),
  `fallback_domains`, the budget rule for an update to a domain already built.
- **Release under the budget** (journal 0101). When the build of a domain needs more than
  `index_budget` allows, the built domain queried least recently (other than this one) is
  released, back to "not built", and the build starts again; this repeats until the domain
  fits or nothing is left to release. A single domain larger than the budget fails with
  `ENOMEM` to its own callers, and the others stay as they were. A release needs the other
  domain's build lock, which is only tried, and waits for running queries to finish. The
  mount-wide `QUERY` never releases: it needs every domain at once, and fails with `ENOMEM`
  when they do not all fit. An attribute write to a domain already built that does not fit
  makes that domain be built again by its next query (ADR-0016; before it, the write marked
  the whole index incomplete until remount).
- **Release by the shrinker** (journal 0101). Each mount registers a shrinker. Under memory
  pressure the kernel asks it for memory, and it releases built domains, least recently queried
  first, skipping any used in the last `index_idle` seconds (mount option, 0 to 86400, default
  60; shown in `/proc/mounts` when not the default). It only tries its locks and gives up if
  any is held, and does nothing for an allocation that may not enter the filesystem
  (`__GFP_FS` clear). What it reports as freeable is an estimate: the index does not count its
  memory per domain, so it shares `index_used` evenly among the built domains.
- **Queries and releases.** A released domain is built again by the next query on it, at the
  cost of a first query. The mount-wide `QUERY` returns `EAGAIN` if domains are released eight
  times while it builds the others.

### Experimental domain-build limits (ADR-0019; issue 118)

Before an absent or stale domain is built for `QUERY2`, an unprivileged caller consumes one
admission attempt. A fixed 60-second window allows 16 attempts per UID and
64 across the mount; accounting for at most 64 UIDs is stored per mount.
Exhausting either count or the UID table returns `EDQUOT`. A fresh domain
uses no admission. `CAP_SYS_ADMIN` callers bypass frequency admission, not
the per-build limits below. Every admitted attempt counts, even if its build
later fails or is interrupted. A `QUERY2_BATCH` on a fresh domain consumes
none; if it triggers one build, that build is charged once. Legacy
whole-mount `QUERY` when domains are disabled does not consume frequency
admission, although its scans still face the work and elapsed-time limits.

Each build has a cumulative 32,768-work-unit allowance across ordinary
walks, retries and rescans of renamed directories. An enumerated name,
directory visit or `index_load` attempt costs one unit. Exceeding it returns
`E2BIG`. A ten-second elapsed deadline, checked between lower operations,
returns `ETIMEDOUT`. One lower operation can itself outlast the deadline;
these limits do not promise a strict CPU-time or physical-I/O-byte cap.
ADR-0019 published these constants with no mount option; the per-mount
choice is the later note in this section. An error
drops the partially built domain. Individual `QUERY2` calls do not publish
a successful partial result; on any `QUERY2_BATCH` error, clients must
discard all outputs, including buffers copied by earlier subqueries.

*2026-11-18, ADR-0043 (accepted) and journal 0310:* `E2BIG` is returned only
when the allowance runs out in the first walk of a build's first attempt.
When it runs out after a rescan of a renamed directory, or in a later
attempt, the build returns `EAGAIN`: the domain fits, the changes made
meanwhile are what the allowance could not pay for. The allowance stays one
per build, cumulative as above.

*2026-10-29 proposal, ADR-0031 and journal 0241:* the ten-second deadline
counts the building task's CPU time (`se.sum_exec_runtime`, as `RLIMIT_CPU`)
instead of elapsed time, and a 120 s elapsed backstop is checked at the same
points. Both return `ETIMEDOUT` with the same no-partial-result contract.
Time asleep on lower I/O counts only against the backstop. The paragraph
above describes the earlier elapsed deadline.

No on-disk format or ioctl layout changes. Compatibility changes at query
time: an oversized or frequently rebuilt domain that previously answered
may now fail. The figures are initial guardrails calibrated in a bounded
ext4 VM. Opt-in denial fixtures passed on ext4, btrfs and XFS; slower devices
and varied workloads still need validation before the issue can close
(journal 0182).

*2026-10-25 proposal, ADR-0020 and journal 0187:* A per-mount
`index_build_work=<units>` option retains the 32,768 default and accepts
1,024–65,536 inclusive. The value is fixed for a mount, shown when it
differs from the default, and applies to the same cumulative work counter
across batches, retries and moved-directory rescans. The administrator
may admit larger domains by choosing a higher bound or reduce work with a
lower one; the 10-second cooperative deadline and 16-per-UID/64-per-mount
admission limits remain. An invalid value is refused at mount, and a
changed value is refused on new mount-API reconfiguration. The earlier
paragraphs describe the fixed-policy checkpoint; this note records the
proposal as written before PR 138 merged it and does not establish a
strict CPU/I/O bound.

*2026-10-25 publication, PR 138 and journal 0193:* The option described
above merged in `main` as `b7ae1b8` after twelve green PR checks. The
earlier fixed-policy paragraphs and proposal note remain dated checkpoints;
the published behavior is the 32,768 default with a 1,024–65,536
per-mount choice. Issue 118 remains open for slow lower-device and large
single-project client evidence.

*Note, 2026-11-10 (journal 0282):* issue 118 was closed on 2026-10-27 with
the slow-lower run of journal 0210 (a lower slowed by `dm-delay`); since
ADR-0031 the ten-second deadline counts the builder's CPU time. A real slow
device and a large single-project client have still not been measured.
