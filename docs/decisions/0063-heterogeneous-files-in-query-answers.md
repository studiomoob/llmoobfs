# ADR-0063 — Heterogeneous files in query answers

Date: 2026-12-28. Status: **accepted** (note of 2026-12-29: accepted by the maintainer on
2026-12-29, path "B then C", §10, journal [0394](../history/0394-adr-0063-0064-0065-accepted.md));
feature 1 implemented (journal [0393](../history/0393-adr0063-feature1-unevaluated-signal.md)); feature 2 not started. Proposed on 2026-12-28 (journal
[0385](../history/0385-heterogeneous-files-adr.md)); the text below is the proposal as accepted,
with the decision of §10. This ADR itself changes nothing: `layer/`, `kernel/`, the UAPI and the
tools are as they were. Issue [#272](https://github.com/studiomoob/llmoobfs/issues/272).

Estimated effort (estimates of work, not calendar time): this ADR M. If the recommendation is
accepted, feature 1 (§6) M in the kernel plus S in user space, and feature 2 (§6) L. Each feature
is its own batch under [ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md)
decision 3.

Would amend, if accepted: `docs/spec-query-v2.md` §3 (the paragraph "A file that does not satisfy
the rule is heterogeneous: it does not appear in v2 queries") and §4.2, ADR-0009 adjustment 1
("the layer does not index (and flags) what violates the rule, instead of partitioning by reader
set"), and `docs/client-contract.md` §3. Their texts stay as written, with dated notes pointing
here, when a feature lands.

## 1. Context

- **The rule.** A file enters its domain's partition only if every process that can traverse the
  domain directory `D` can read it and list every directory on the way (`docs/spec-query-v2.md`
  §3). It is checked by sufficient conditions on the inodes of the file, of `D` and of the
  directories between: readable by every class, or same owner and group as `D` with no extended
  ACL and each class that may enter `D` allowed to read. A file that passes is answered with no
  per-result check (§4.2). A file that fails is **heterogeneous**: counted in `GET_INFO`
  (`heterogeneous`, for `CAP_SYS_ADMIN` only, ADR-0011 F1), listed by `moobfs-check` under
  `left_out`, and absent from every `QUERY2`, `QUERY2_BATCH` and `QUERY3` answer. Hard links,
  files that cannot be placed and files that kept moving are heterogeneous too.
- **What the kernel keeps.** Heterogeneous files are not dropped from the index: their entries
  sit in a partition of their own, keyed `(name, domain, hetero = true)`
  (`struct moobl_ix_name` in `layer/index.c`, `main` at `aab0b19a`), maintained by the same hooks
  as the homogeneous partition. `QUERY2` looks up only `(name, domain, false)`, in a homogeneous
  domain and in fallback alike (`query_run()`, `name_find(..., sc->domain, false)`).
- **The per-result check exists.** A domain in fallback (a directory's permissions changed
  through the layer) or a mount under an inode-labelling LSM checks each candidate with
  `caller_may_read()`: a lookup from the descriptor without crossing mounts or following links,
  the inode number and generation, `MAY_READ` on the file and on every directory below the
  queried one, and, with a labelling LSM, `getxattr` authorization of the terms and the
  projection. It runs with `query_sem` released. An `ENOMEM` refuses the call; every other error
  omits the candidate (issue [#269](https://github.com/studiomoob/llmoobfs/issues/269) asks
  whether `EIO` should fail the call instead).
- **The evidence.** The first smoke of the comparison harness (ADR-0061 phase 1, journal 0379 on
  the branch `claudiofp/compare-harness-phase1`, not on `main` on 2026-12-28) ran a multi-user
  tree at S1 in one guest (Linux 7.3.4, 4 agents × 20 requests/s for 20 s, one repetition).
  **Exploratory numbers, not a measurement:** MoobFS 0 leaks and a revocation window of 0, but
  16 767 misses (call × file): 15 721 in `ns4` (a team domain: every file is owned by a team
  member, not by the domain's owner, so condition 2 fails), 1 026 in `ns6` (`0640` files of
  group `all`, `0600` files, files with an extended ACL) and 20 in `ns7` (a file after a `chown`
  to one user with `0600`); `GET_INFO` counted 326 heterogeneous files at the end. The floor
  (`getxattr` by path as the caller) had 0 leaks and 0 misses on the same tree.
- **The problem.** The rule is safe by design, but on a shared tree an agent gets an incomplete
  answer and nothing tells it so. The maintainer decided on 2026-12-28 to study this, prior art
  first, before any change to `layer/`. The harness's realistic series (ADR-0061, decision of
  2026-12-28: two series) is the measure of success.

## 2. Constraints every option must meet

1. **No leak.** An answer names only files the caller may read, with every directory on the way
   listable (ADR-0011 promise 3, ADR-0025).
2. **No value-dependent timing.** ADR-0009 rests on Büttcher and Clarke's rule, *restrict before
   computing*: the work of a query must not depend on the attribute values of files the caller
   cannot read. Journal 0030 measured about 1.15 µs per invisible candidate (0.69 µs on the Mac
   mini, journal 0043), enough to test whether another user's file holds a value. The partition
   closed it across domains; an option must not reopen it inside one.
3. **Bounded lock holds.** `query_sem` and the index lock are held per chunk and yielded
   (ADR-0048); no option may hold them across a per-candidate path walk.
4. **Client-neutral and opt-in.** The layer gains no behavior for one client (AGENTS.md). A caller
   that does not ask for a new behavior keeps today's answers, cost and cursors.
5. **One feature at a time** (ADR-0042), each with its specification, invalid-input tests, a
   negative round, KASAN and lockdep when it touches locking or lifetimes, and a compatibility
   decision for any UAPI change.

## 3. Prior art

Sources are listed in `docs/references.md` §116 (read on 2026-12-28), with the earlier sections
that already cite some of them (§2 "The domain-scoped query", §16).

- **Kernel, Linux 6.12.112** (`fs/namei.c`, `fs/posix_acl.c`, `kernel/groups.c`). The
  discretionary verdict for one caller is a function of the inode's owner, group, mode bits and
  access ACL entries and of the caller's credentials: `acl_permission_check()` compares the
  fsuid with the owner, consults `check_acl()`/`posix_acl_permission()` when an ACL exists and
  group bits are set, then `in_group_p()` for the group bits; `generic_permission()` adds
  `CAP_DAC_READ_SEARCH` and `CAP_DAC_OVERRIDE`, decided by `capable_wrt_inode_uidgid()` on the
  same owner and group. After it, `inode_permission()` calls `devcgroup_inode_permission()` and
  `security_inode_permission()`, which may depend on more (an inode label). Two files with equal
  owner, group, mode and ACL get the same discretionary verdict for the same caller. The layer's
  own `permission` operation only forwards to the lower inode (`moobl_permission()` in
  `layer/main.c`); whether a lower's own `permission` operation, if it has one, depends on more
  must be checked per lower when implementing (not read in this task for btrfs or XFS, nor in
  7.3). Group membership is a property of a credential (`cred->group_info`, searched by
  `groups_search()`), not of a uid: the kernel cannot tell whether the owner of `D` belongs to a
  file's group without that owner's credentials.
- **Restrict before computing.** Büttcher and Clarke (FAST 2005) show that a search that filters
  after ranking leaks term statistics of unreadable files through scores and even through the
  ranking order alone (about ten queries by binary search), and filter each posting list by the
  set of files the user may search before ranking. Wang et al. (IEEE S&P 2017) exploited the
  count leak of post-filtering in deployed services.
- **Partition by reader set.** Singh, Srivatsa and Liu (ICWS 2007) partition an enterprise file
  system's index into "access control barrels", one per searchability credential (the ACL of the
  file combined with those of the directories on its path), prove the partition minimal, and
  search only the barrels the user's credentials dominate, with no per-result check; ADR-0009
  cites their 2 132 barrels for 339 466 files and 6.31 barrels queried per user. Lethe (Micheli
  et al., 2014–2015) found 1 475 distinct permission sets in 50 000 documents. Parker-Wood et al.
  (MSST 2010) partition a file system index along security boundaries. Goods (SIGMOD 2016)
  keeps a separate index for what everyone may read.
- **Per-result checks, and checks once per permission set.** `mlocate`/`plocate` store every
  path in a database built as root and show one only when the caller passes `access()` on each
  directory above it, cached per directory (§16). SharePoint 2007's search engine stores each
  item's security descriptor in the index, checks each result against it at query time, and
  "caches access check results for each unique security descriptor": a check per result, paid
  once per distinct permission set. Windows Indexing Service trims results after retrieval, so a
  user may get fewer than the limit. Elasticsearch's document-level security filters by a role
  query, and its documentation states that scores, aggregations and counts still reveal
  inaccessible documents. Bailey, Hawking and Matson (CIKM 2006) measured per-document checks
  and recommend batching them. Enterprise search calls the two approaches early binding (the
  reader set stored in the index, filtered at query time; ManifoldCF's allow and deny tokens in
  Solr) and late binding (a check per result).
- **GUFI's residue.** GUFI's rollup and "roll-in" conditions are the homogeneity rule in other
  words (o+r; or same owner and group with the directory granting no more). An extended
  attribute that fails them is neither dropped nor checked per result: it goes into a separate
  per-uid or per-gid database beside the directory's, whose own file permissions let the kernel
  decide who reads it. That is a partition per permission class for the residue.
- All of these except Büttcher and Clarke, Singh et al. and GUFI accept a count or timing leak
  that this project does not (constraint 2), or run in user space where the leak stays inside one
  service.

Reading of the prior art for MoobFS: the homogeneous partition is Singh et al.'s minimum for the
common case; heterogeneous files are the residue, which GUFI partitions by permission class and
SharePoint checks once per distinct descriptor. Option C below combines the two: partitions per
permission signature, each admitted by one kernel check per query, before any value is read.

## 4. Options

### A. Per-result check of heterogeneous candidates, merged with the homogeneous partition

With a new request flag, a query also scans `(name, domain, true)`, merges its candidates with the
homogeneous ones by the scan key `(type, value, ino)`, and runs `caller_may_read()` (with
permissions) on each heterogeneous candidate that matches, as fallback does.

- *Security.* No leak: the check is the one fallback and the labelling-LSM path already rely on.
  **Timing: fails constraint 2.** The check runs only on candidates that match, so the call costs
  about one lookup per matching heterogeneous file, readable or not (about 1.4 µs each on the Mac
  mini, derived from journal 0319: 253 results, 160 µs homogeneous against 512 µs in fallback). A
  caller repeats a query naming a value and learns whether another user's private file in its
  domain holds it: the journal 0030 attack, inside one domain. Checking every heterogeneous file
  before the scan, whatever it matches, removes the dependence on values but costs one lookup per
  heterogeneous file per query: in `ns4`, where every file is heterogeneous, that is the floor's
  cost.
- *Cost.* Lookups outside `query_sem`, as in fallback; a two-way merge of partitions in every plan.
- *UAPI.* One request flag bit, a `GET_INFO` flag; the cursor digest covers the flag. Additive.
- *Tests.* As option C below, without the signature cases.
- *Effort.* M–L.
- *Observation.* A domain in fallback already has this property for its homogeneous partition:
  `query_run()` checks only candidates that matched. Journal 0114 listed fallback's timing as "not
  assessed". This ADR does not measure it; it is noted for the security roadmap.

### B. A signal: "heterogeneous files were not evaluated for you"

With a new request flag, the kernel reports in the reply that the domain holds heterogeneous
files the answer did not evaluate. The client may then complete the answer itself, by a walk as
the caller (the floor of ADR-0061), or tell its user that the answer may be incomplete.

- *Security.* No result changes. The bit does not depend on the query's terms, so it says nothing
  about values. It does depend on whether some file in the domain carries typed attributes and
  fails the rule, so a caller that polls it sees, one bit at a time, when the first such file
  appears or the last goes: a write-activity channel of the kind recorded as ADR-0011 F1 and
  stage-3 exception R2, narrower than both (one bit per domain the caller may already open).
  The bit is read from a per-domain counter, so its cost does not vary.
- *Cost.* A per-domain count of heterogeneous records, kept where `rec->hetero` changes today
  (`ix->hetero_count` is its global sum); O(1) per call. No change to `query_sem` holds.
- *UAPI.* Request flag `MOOB_QUERY2_F_REPORT` (bit 1; a kernel without it refuses the bit with
  `EINVAL`, so the client knows); output in `reserved[0]` of `struct moob_query2`, renamed
  `out_flags` (still zero on input, `EINVAL` otherwise), bit `MOOB_QUERY2_OUT_UNEVALUATED`; per
  request in a batch; in `base` for `QUERY3`; `GET_INFO` flag `MOOB_FLAG_QUERY_REPORT`. Size,
  offsets and command numbers unchanged; a caller that does not set the flag sees no change. The
  cursor digest does not need the flag (the results are the same). Names are proposals.
- *Tests.* Invalid inputs (`reserved[0]` nonzero on input, the flag combined with each existing
  flag); the bit set and cleared as a file goes heterogeneous and back (`chmod`, `setfacl`,
  `chown`, a second hard link, a rename across domains), on the three lowers, in steps `ext4`,
  `btrfs`, `xfs` (`QUERY2_PASS`), `permmatrix`, `permchurn`, `minacl` and `scopedquery`; the bit
  for a domain in fallback and under a labelling LSM (`pathlsm`); the Python library and the MCP
  server pass it on (`pylib`). Negative round: the steps fail with the counter update removed. No
  locking change, so no KASAN round beyond the batch's.
- *Measure.* The harness classifies each miss as signalled or silent; success is 0 silent misses
  with the flag, and, with the client's completion, 0 misses at the floor's latency for the
  signalled domains.
- *Effort.* M in the kernel, S in user space.

### C. Heterogeneous files partitioned by permission signature, admitted once per signature

Within each domain, heterogeneous files are partitioned by a **signature**: the owner, group,
mode bits and access ACL entries of the file and of each directory between `D` and the file, in
order (Singh et al.'s searchability credential, made of the values the kernel's check reads).
Signatures are interned per domain; a record holds a signature id, and partitions are keyed
`(name, domain, signature)`, id 0 being today's homogeneous partition and a reserved id today's
"left out" (hard links, files that cannot be placed or kept moving, signatures beyond the cap).
With a new request flag, a query:

1. under the index lock, copies the domain's whole signature table (ids and one representative
   path per signature), not only the signatures that carry the queried names, and releases the
   lock;
2. decides each signature with `caller_may_read()` (with permissions) on its representative,
   trying another if the representative went stale; a signature with no usable representative is
   left out and sets the signal of option B; `ENOMEM` refuses the call (§4.2);
3. scans id 0 and the signatures the caller may read, merged by `(type, value, ino)`, with no
   per-result check; the cursor keeps that key, so it does not name signature ids.

- *Security.* No leak: by the kernel reading in §3, a file and its representative get the same
  discretionary verdict for the caller, on the file and on every directory between; the lookup
  itself asks search of each. Where the verdict may depend on more than the signature (an
  inode-labelling LSM, a domain in fallback, a lower with its own `permission` operation),
  heterogeneous files stay out and the signal is set, as in option B. **Timing: meets constraint
  2.** Step 2 costs one lookup per signature of the domain, whatever the query names; step 3
  touches only partitions the caller may read. What remains observable is the number of
  signatures (permission metadata, which changes when a file carrying typed attributes gets a new
  owner, mode or ACL combination) and the representatives' path depth; neither depends on an
  attribute value. A permission change takes effect from the next call, as in §4.2; a signature
  created after step 1 is left out of that call.
- *Cost.* Per call, one lookup per signature (about 1.4 µs each, by journal 0319), outside
  `query_sem`. Per scan, a k-way merge over 1 + r partitions (r readable signatures): O(log k) per
  entry, inside the existing chunks and yields. Memory: a signature table per domain (one tuple
  per level plus an ACL reference) and one partition node per (name, signature); a node holds its
  name inline (`MOOB_ATTR_NAME_MAX` + 1 bytes), so a domain with s signatures and n names costs
  up to s × n nodes of about 300 bytes. Both are charged to the index budget and its fair shares
  (ADR-0018, ADR-0027). A **cap** on signatures per domain (64 proposed, to be set by measurement)
  bounds the per-call lookups and the memory that one user with write access in a shared domain
  can impose on others: files that would exceed it stay out, with the signal.
- *UAPI.* One request flag bit (or option B's bit, extended), a `GET_INFO` flag, and the cursor
  digest covering the flag. Results gain no field. Additive; a caller that does not set the flag
  keeps today's answers, cost and cursors. The index is in memory only (ADR-0012), so no format
  change.
- *Tests.* Equivalence with an oracle that applies the signature rule (`moobfs-index --domain`
  gains the mode) on the three lowers; the harness's tree reduced to a suite step (team domain,
  `0640` of another group, `0600`, named-user ACLs, `0711` and `0700` subdirectories, a `chown`):
  answers equal to `getxattr` by path as each of eight uids; a signature created, merged and
  emptied by `chmod`, `setfacl`, `chown` and renames under `permchurn`-style races; the cap; a
  stale representative; ordering and cursors across signatures (spec §7 test 7); the timing test
  of spec §7 test 4 inside one domain (latency does not vary when another user's unreadable files
  that match go from 0 to 20 000 with the same signatures); scoped queries; v1 and batch
  unchanged. Negative rounds: the representative check removed (the suite must see a leak), the
  merge removed (misses). KASAN and lockdep at once, since it adds a lock-released phase and new
  objects whose lifetime follows the domain.
- *Measure.* The harness's realistic series: misses fall to the files beyond the cap or left out
  for the reasons above, all signalled; leaks stay 0; latency per query type against today's.
- *Effort.* L.

### D. Status quo, documented

Keep the rule and say more clearly that shared trees lose answers: the client contract §3 already
does; add the incompleteness to the MCP server's tool descriptions, `docs/when-not-to-use.md` and
the comparison report, with `moobfs-check` as the way to see it.

- *Security and cost.* None.
- *Weakness.* A team domain (`ns4`) cannot be made homogeneous by layout: condition 2 needs one
  owner, and a team's files have several. The agent still gets no signal at query time.
- *Effort.* S.

### E. Widen the sufficient conditions (considered, rejected)

A third condition for group domains (file group equal to `D`'s, group read granted, others denied
entry to `D`) would admit `ns4`. It is unsound unless the owner of `D` can also read every such
file, which depends on that owner's group membership, and the kernel has no such fact for a uid
(§3, `kernel/groups.c`). Restricting it to `D` owned by uid 0 would rely on capabilities a process
of uid 0 may have dropped. Rejected.

## 5. Comparison

| | Leak | Value timing | Per-call cost | `query_sem` | UAPI | Misses on `ns4` | Effort |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | none | reopened in the domain | one lookup per matching heterogeneous file | unchanged | flag | 0 | M–L |
| B | none (1-bit activity) | none | O(1) | unchanged | flag + out field | signalled, not removed | M + S |
| C | none | none | one lookup per signature, and a merge | merge inside chunks | flag | 0 under the cap | L |
| D | none | none | none | unchanged | none | silent | S |

## 6. Recommendation

Two features, in this order, each its own ADR-0042 batch, the second only after the first's
evidence:

1. **Feature 1, option B** (M + S): the signal, and in user space the Python library's and MCP
   server's choice to complete a signalled answer with a walk as the caller or to report it as
   incomplete (client-neutral: the kernel only reports). It removes the silent part of the
   problem at once, costs O(1), needs no new lock-released phase, and its bit keeps its meaning
   under feature 2 ("files this answer did not evaluate for you"). Option D's documentation goes
   in the same batch.
2. **Feature 2, option C** (L): signature partitions for heterogeneous files, decided once per
   signature before the scan. It is the only option that answers the heterogeneous files from
   the kernel while keeping restrict-before-computing; it is Singh et al.'s partition applied to
   the residue the homogeneous partition leaves, as GUFI does for its residue, with SharePoint's
   one check per distinct permission set made before the values are read, and without
   replicating the kernel's permission logic (the kernel decides on a representative inode).

Option A is not recommended: it is the smallest change, but it reopens inside a domain the
channel ADR-0009 was accepted to close.

## 7. What would make it fail

- **Feature 1.** The client's completion walk is as slow as the floor on large shared domains;
  the signal then only makes the loss visible. Agents ignore the bit. The 1-bit activity channel
  is judged unacceptable in review (then: the bit sticky until the domain is next built, which
  reduces it to one change per build).
- **Feature 2.** Real trees have many signatures per domain (Lethe's 1 475 sets in 50 000
  documents is a warning), so the per-call lookups dominate and the cap leaves much out. A lower's
  own `permission` operation, or a module on the permission hook that does not label inodes but
  decides by more than the signature, makes the verdict differ between a file and its
  representative (then that lower or configuration is excluded and signalled). Representatives go
  stale often under renames, so calls fall back to the signal. The merge makes the ordered top-N
  shapes measurably slower for callers who set the flag in purely homogeneous domains (then the
  merge is skipped when no readable signature exists).

## 8. Non-goals

- No change to answers, cost or cursors for callers that do not set a new flag.
- No change to v1 `QUERY`, to fallback's per-result checks or to their timing (the observation in
  option A goes to the security roadmap, not here).
- Not handling hard links, files above every domain, or files changed behind the layer (ADR-0011
  non-promise 2) differently from today.
- No user database in the kernel, no group-membership inference.
- No client-specific behavior in `layer/`; the completion walk lives in the clients.

## 9. Consequences if accepted

- `docs/spec-query-v2.md` §3, §4.1 and §4.2 gain the specification of feature 1 before its code,
  then of feature 2; the old texts stay with dated notes.
- `ROADMAP.md` item E16 moves from proposed to its first feature; `docs/client-contract.md` §3,
  `docs/when-not-to-use.md`, the MCP server's descriptions and the Python library's documentation
  follow each feature.
- The harness's realistic series reports misses as signalled or silent from feature 1 on.
- Issue #269 is independent: if decided as "return the error", option C's representative check
  inherits it.

## 10. Decision (2026-12-29)

The maintainer accepted the recommendation of §6, path "B then C" (journal 0394):

1. **Feature 1 is option B.** A one-bit signal in the reply, "files not evaluated for you", read
   from a per-domain counter, O(1) per call. The Python library and the MCP server complete a
   signalled answer with a walk as the caller or say that the answer is incomplete; the kernel
   only reports. Option D's documentation goes in the same batch. It is the next kernel feature
   under ADR-0042 decision 3, with its specification in `docs/spec-query-v2.md` first.
2. **Feature 2 is option C,** partitions by permission signature, and starts only after
   feature 1's evidence (the harness's misses classified as signalled or silent). It keeps its
   own batch, with KASAN and lockdep at once.
3. Options A and E are not taken.

Feature 1 started on 2026-12-29 on its own branch; nothing of it is implemented on `main` yet.

*Note, 2026-12-30 (journal 0393, review findings of pull request 286):* an AI review of the
branch (Claude Code, step 1 of `docs/ai-review.md`) found that the code reported the bit to
scoped callers who may only search the domain directory, wider than §B's "a domain the caller
may already open", and that `out_flags`, refused when nonzero on input, broke a paging loop
that reuses the reply. The maintainer decided that the code follows this document: a scoped
caller without `MAY_READ` on the domain directory gets `MOOB_QUERY2_OUT_UNREPORTED` with
`MOOB_QUERY2_OUT_UNEVALUATED`, "not known", and `out_flags` is ignored on input and always
written. §B's UAPI line above ("still zero on input") is superseded by spec-query-v2 §4.8.
The review also found that a file hard-linked into two domains through the layer counted in one
of them only, so the other answered without it and without the bit; the maintainer decided
that such links, and renames that would make such names, return `EXDEV` (spec-query-v2 §5).
