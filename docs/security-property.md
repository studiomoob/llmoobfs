# The security property of the query interface

Status: **statement of the current behaviour**, 2026-12-14 (journal 0342). It decides nothing
new: it restates, as one property with explicit hypotheses, what
[ADR-0011](decisions/0011-threat-and-credential-model.md) (promises, non-promises and findings),
[spec-query-v2.md](spec-query-v2.md) (§2 to §4.6 and §9),
[ADR-0040](decisions/0040-getattr-asks-the-lower-as-the-caller.md),
[ADR-0047](decisions/0047-projection-ioctl-letter-and-scope.md) and the exceptions recorded in
[journal 0312](history/0312-stage3-ai-reviews-credentials-and-query2.md) already say. Where this
text and those documents disagree, they win and this text is corrected with a dated note.

*Dated note, 2026-12-19 (journal 0354):* extended to scoped calls (`MOOB_QUERY2_F_SCOPED`,
[ADR-0054](decisions/0054-query-scoped-to-an-opened-directory.md), spec §4.7, roadmap E14),
on `main` since PR 245 (2026-12-20; this clause corrected on 2026-12-21, journal 0364): the caller, the answer,
the predicate Readable(C, f, S), the property, P1, P2, H4, H5 and the evidence below. The
sentence that every descriptor other than D gets `ENOTTY` is retired.

The form follows seL4's statement of what is assumed and what is shown (Klein et al., SOSP 2009;
[references](references.md) §88). The substance does not: seL4's property is proved by a machine-checked
proof down to the C code, and nothing here is. Each part below is marked as **tested** (a suite
step, with a negative round where one exists), **model-checked** (a bounded TLA+ model of one
mechanism), or **argued, not tested**.

## 1. Terms

- **Layer.** A `moobfs_layer` mount with domains on (`domain_depth` = N ≥ 1, the default 1),
  over a lower directory of ext4, btrfs or XFS.
- **Domain directory D.** A directory N levels below the layer's root (spec §2).
- **Scope S.** A directory below D, in D's domain, on which a request carrying
  `MOOB_QUERY2_F_SCOPED` is issued (spec §4.7). A directory renamed keeps its depth and domain
  (spec §5), so S stays below D while it exists. A flagged request may also be issued on D
  itself; it is then a call on D.
- **Caller C.** A process, with its credentials (fsuid, fsgid, supplementary groups, LSM
  label), that holds an open descriptor of D, or of a scope S, and issues `MOOB_IOC_QUERY2`,
  `MOOB_IOC_QUERY2_BATCH` or `MOOB_IOC_QUERY3` on it. A request without the flag on any
  descriptor other than D, and any request on a descriptor that is neither D nor below it, get
  `ENOTTY` (spec §4.1, §4.7).
- **Answer.** What a call that returns 0 writes back: for each result, the inode number, the
  flags and the path relative to D, or to S for a call on S (or no path, journal 0312 R7, which
  a flagged request never gives: spec §4.7); the fact that the file
  matched the terms and its place in the order; `count`, `truncated` and the cursor; with
  `QUERY3`, the projected values.
- **Readable(C, f, D).** With C's credentials, as the kernel decides through the layer:
  D grants read and search; every directory between D and the regular file f grants read and
  search; f grants read; and, when a labelling LSM is active, C may `getxattr` each attribute the
  query reads (terms and order). "As the kernel decides through the layer" means the layer's
  `permission()`, which asks the lower inode with the caller's credentials (ADR-0011,
  "Credentials"): mode bits, owner, group, POSIX access ACLs, capabilities and the hooks of a
  labelling LSM (SELinux, Smack). Informally: C could find f by listing its way down from D,
  open it for reading, and read its attributes with `getxattr`, through the layer, without the
  query. The ancestors of D are not part of it: C already holds a descriptor of D, and the call
  does not check them again (spec §4.2).
- **Readable(C, f, S)**, for a call on a scope S. As Readable(C, f, D), with two changes: D need
  grant only search, not read; and f lies below S, reached by name from S's dentry at one moment
  without crossing a mount or a symbolic link (the proof of spec §4.7). Read and search are
  still required on every directory between D and S, on S, and on every directory between S and
  f. So Readable(C, f, S) implies Readable(C, f, D) for every caller who may also read D. A
  caller with search alone on D, or one that holds S only, can never be named a file below a
  directory between D and S that it may not list (decision of 2026-12-18, journal 0354). The
  ancestors of D are not part of it.

## 2. The property

> **For every caller C, every domain directory D and every call of `QUERY2`, `QUERY2_BATCH` or
> `QUERY3` that C makes on D and that returns 0, every file the answer names is one for which
> Readable(C, f, D) held when the call began, unless a change that revoked it ran concurrently
> with the call; and every value `QUERY3` returns with it is a value C could read with
> `getxattr` on that file through the layer. For a call on a scope S below D, the same holds
> with Readable(C, f, S) in place of Readable(C, f, D). This holds under hypotheses H1 to H7
> below, except that H4 is not needed for a flagged request.**

Three parts, each with its own grounds:

- **P1 (homogeneous partition).** A domain that has not fallen back answers from its partition,
  which holds only files that every process able to traverse D can read (the homogeneity rule,
  spec §3, as corrected by journals 0116, 0215 and 0222). C passed the check of search on D: of
  read and search for a call on D (spec §4.2), of search alone for a call on S, with read and
  search on S and on every directory between D and S (spec §4.7). So C is one of those
  processes, and every directory the rule promises is one C may list. A flagged request adds a
  proof per result: the file's name, relative to the descriptor, is resolved from it without
  crossing a mount or a symbolic link and must reach the record's inode (number and
  generation). What the proof does not reach is left out, a loss of completeness only.
- **P2 (per-result checks).** A domain in fallback (a permission change of a directory inside
  it, spec §3 "Q2a implementation"), and every domain while a labelling LSM keeps labels for the
  layer's inodes (ADR-0011 F6), check each candidate for C: the path resolved with C's
  credentials, `MAY_READ` of every directory from the descriptor down and of the file (for a
  call on S, the directories between D and S are checked once per call instead, spec §4.7),
  the resolved inode's number and generation compared with the record's, and under a labelling
  LSM `getxattr` permission for each attribute the query reads (ADR-0011, note on F6). A
  candidate that fails is left out; an `ENOMEM` from the check refuses the call rather than
  leaving out a readable result (spec §4.2, journal 0178). `count` and `truncated` refer only
  to results returned ([FAQ](faq.md) §6).
  *Note, 2026-12-29 (journal 0392, ADR-0065):* "a candidate that fails is left out" and, in P1,
  "what the proof does not reach is left out" now hold for denials, vanished paths and, under
  P2, for every other error of the check, which is left out with the same reply as a file that
  does not match (fail closed; a root-only tracepoint records it). Where C is entitled to the
  file without the step that failed (a flagged request on a homogeneous domain, or an error
  from `getxattr` after the read and listing checks passed) an operational error such as `EIO`
  refuses the call instead of shortening the answer; `EINTR` refuses it as `ENOMEM` does. No
  reply depends on a file C may not read, so the statement above is unchanged.
- **P3 (projection).** `QUERY3` returns the same results as `QUERY2` under the same
  authorization, never drops or adds a result because of its projection, and returns values only
  for those results (spec §4.6, ADR-0047). A value is the one the index holds, which is current
  for every change made through the layer (H3). Under a labelling LSM each projected attribute
  is authorized as `getxattr` would be; one C may not read is returned absent, with
  `MOOB_RES_VALUES_INCOMPLETE`.

`QUERY2_BATCH` runs each of its requests as a `QUERY2` under its own hold of the index lock
(spec §4.3), so the property holds per request; the batch is not one snapshot. It takes no
version 3 request (ADR-0047).

The property is about soundness only: it says what an answer may contain, not that it contains
every readable match (§4).

## 3. Hypotheses

| # | Hypothesis | Enforced by the code, or assumed | Source |
| --- | --- | --- | --- |
| H1 | **Trusted base.** The kernel, the lower filesystem's code, the hardware and the block device are correct; root, holders of `CAP_SYS_ADMIN`, `CAP_DAC_OVERRIDE` or `CAP_DAC_READ_SEARCH` in the initial user namespace, and the mounter are trusted. The adversary is C as an unprivileged local user (ADR-0011 A1), an agent running under some user's uid included. | Assumed | ADR-0011, "Adversaries" |
| H2 | **Mount configuration.** The layer was mounted with `CAP_SYS_ADMIN` in the initial user namespace; it is not a user-namespace mount, the layer mount is not idmapped, and the lower is not an idmapped mount. | Enforced: user-namespace mounts fail with `EPERM`, an idmapped layer mount and an idmapped `lower=` with `EINVAL` | ADR-0011, "Credentials" and F12 |
| H3 | **No change behind the layer.** Since D's partition was last built, nothing has changed the lower tree below D except operations through this layer: no `chmod`, `chown`, ACL, attribute, rename or link made on the lower directly, by another mount of it, or by an ACL written outside the VFS. A change behind the layer reaches the index at D's next build (after a release by the budget or the shrinker, a directory rename, or a remount). Until then the answer may name a file made private behind the layer, to other traversers of D, and `QUERY3` may return a value `getxattr` no longer returns. | Assumed; nothing detects it: `moobfs-check` shows the lower's view (`left_out`), not the index's | ADR-0011 non-promise 2 (A2); spec §4.6 and §9 |
| H4 | **No hiding mount inside D.** In C's mount namespace no mount covers a directory below D. A homogeneous answer is judged on the layer's tree, not on what C's namespace shows: under a tmpfs over a subdirectory, or systemd's `InaccessiblePaths=`, it names the files below (per-result checks, which do not cross a mount, leave them out). To hide part of a tree from a confined process, make it a domain of its own and hide the domain directory. A flagged request (spec §4.7), on D or on a scope, does not need H4: its proof does not cross a mount, so R1 is closed for it, homogeneous and in fallback. | Assumed for unflagged requests; recorded exception R1. Not needed for flagged requests (implemented on the branch of journal 0354, not on `main`) | ADR-0011 non-promise 3 (note of 2026-11-19); ADR-0054 section 6; journals 0312, 0350, 0354 |
| H5 | **Path-based LSMs are not consulted.** Readable is decided by mode bits, ACLs, capabilities and labelling LSMs. AppArmor, Landlock and other path-based policies do not filter answers: a confined process may be named a file it could not open. For a call on a scope S, the open of S is where such a policy decides: an answer on S names only files below S, so a process confined to S is named nothing outside it. Below S, H5 holds as for D. | Assumed; recorded non-promise | ADR-0011 non-promise 3; ADR-0053; ADR-0054 section 2; journals 0030, 0290, 0346, 0349, 0354 |
| H6 | **Time of check.** Authorization holds when the call runs. A permission change that completed before the call began is reflected; one concurrent with the call may or may not be; a later one is not. A result is not a grant of access: C still opens the file, and may get `EACCES` or `ENOENT`. | Contract (TOCTOU) | spec §4.2; README "Limitations" |
| H7 | **Domains on.** The statement is made for `domain_depth` ≥ 1. With `domain_depth=0` the mount-wide v1 `QUERY` is open to every user with per-result checks and a timing channel of about 1 µs per hidden match; with domains on, v1 is refused to everyone without `CAP_SYS_ADMIN` (H1). | Configuration chosen by the mounter | ADR-0011 non-promise 4; spec §4.5 |

## 4. What the property does not promise

These are outside the statement by decision. Each is recorded where its source says.

1. **Completeness.** An answer may leave out files C can read: heterogeneous files (spec §3),
   files with more than one link, files more than 64 components below the layer's root
   (ADR-0011 F14), files changed behind the layer (H3), and whole answers refused with
   `E2BIG`, `EAGAIN`, `ETIMEDOUT` or `ENOMEM` by the build limits and the budget (spec §9,
   ADR-0019, ADR-0043).
2. **Error codes, counts and time as channels.** The build's `E2BIG` counts D's entries as the
   mounter sees them, entries C cannot list included; with write access in D, about 15 queries
   give their number (recorded exception R2, journal 0312). An `ENOMEM` from the shared budget
   is a coarser signal of the same kind. `QUERY2`'s time does not depend on other domains
   (journal 0043), but nothing is claimed about time or errors within D.
3. **Availability and fairness between users.** Build admission is keyed by the real uid, so one
   user who holds subordinate uids can take the mount's 64 build slots and 64 builds a minute
   (recorded exception R5, journal 0312); fair shares of the index budget are ADR-0027's, not
   this property's (ADR-0011 non-promise 5).
4. **Separation of agents that share an identity.** Readable is per credentials. Two agents
   that run under the same uid and groups, with no labelling LSM telling them apart, see the
   same answers; POSIX separates only different uids. An agent that abuses rights its own
   identity already has is outside what any check by the kernel can refuse.
5. **Confidentiality against trusted parties and at rest** (H1): dm-crypt or fscrypt on the
   lower serve that (ADR-0011 non-promise 1).
6. **Other surfaces.** `GET_INFO`, the module parameters and the ordinary file operations have
   their own promises in ADR-0011 (F1 and its note of 2026-11-19, promises 1 and 2); this
   statement covers the three query commands only.

## 5. Evidence

What backs each part, and what does not. "Negative round" means the test was run against the
code without the fix it guards and failed, as recorded in the journal cited.

| Part | Evidence | Kind |
| --- | --- | --- |
| P1, P2: answers never exceed Readable, for random trees and identities | `permmatrix` (`tests/permmatrix.c`): twelve seeds on ext4, btrfs and XFS, each answer compared, for every identity, with `open(2)` and `getxattr(2)` as that uid, from the partition and again in fallback; its seeds meet the cases the rules before journals 0116 and 0215 got wrong (journals 0172, 0215, 0242) | Tested, with negative rounds |
| P1, P2 under change | `permchurn` (security roadmap S15): seeded sequences of chmod, chown, setfacl, rename, link and unlink between queries, some during a build; 1,741,824 checks under KASAN, UBSAN and lockdep in seven campaigns, zero mismatches (journals 0248, 0270) | Tested |
| P1: the rule's checks are each needed | Mutation testing (S14): each of 23 mutants removes or weakens one check of the homogeneity rule; all 23 are killed by the suite, also in a weekly CI job (journals 0242, 0247) | Tested |
| P1: records agree with the lower | `selfcheck` (S16): every updated or built record re-read from the lower under the permchurn workload, 1,683,190 checks, no difference; it shares `reach_ok()` with the code it checks, so mutant M01 passes it (journal 0271) | Tested, with a known blind spot |
| P1: a build racing with a chmod stores no stale classification | TLA+ model `formal/IndexLoad.tla`, invariant `NoStaleHomogeneity`, every interleaving of one domain with one file (and once, outside CI, two files); negative controls find the defects of journals 0152 and 0266 again (journals 0266, 0267) | Model-checked, bounded |
| P1: specific shapes | Suite steps `QUERY2_PASS` (stricter mode, extended ACL, second link exclude a file), `HOMOGENEITY_GAPS_PASS`, `MINACL_PASS` (minimal ACLs written outside the VFS), `DEMO_PASS` (the README's demonstration); the fixes of F9, F13, F14, F15 and F17, each with a regression test, negative rounds as their journals record (ADR-0011) | Tested |
| P2: an allocation failure does not drop a check | `FALLBACK_FAULT_PASS` (journal 0283); `ENOMEM` refuses the call (journal 0178) | Tested (ext4) |
| P1, P2: an I/O error of the check discloses nothing and is not silent where C is entitled | `CHECKERROR_PASS` (journal 0392, ADR-0065): with a failing lower, a flagged request on a homogeneous domain fails with `EIO`; in fallback the call succeeds without the unchecked files, and a query naming another uid's value in a closed directory replies as one naming no value | Tested on ext4 and XFS, and on btrfs on 7.3.4 (on 6.12 its metadata stays cached), with a negative round |
| P2 under a labelling LSM | SELinux enforcing (journals 0104, 0298, and C1 of journal 0312: a client allowed a file's contents but not its attributes gets no answer from them); Smack (journals 0294, 0298) | Tested, one run per policy, with negative rounds where recorded |
| P3: values equal `getxattr` | `QUERY3_PROJ_PASS` (`tests/proj.c`): every projected value equals `getxattr` as uid 1001, homogeneous and in fallback, on the three lowers; results equal `QUERY2`'s (journal 0318) | Tested |
| P3 under SELinux | `SELINUX_QUERY3_PASS`: a confined client gets the values of the two files it may read and nothing of the two the policy hides (journal 0324) | Tested, with a negative round |
| P3: a refused attribute is absent with `MOOB_RES_VALUES_INCOMPLETE` | `caller_may_get_proj()` (journal 0318) | Argued, not tested |
| P2: an answer names no file of another domain during a rename | `renamewin` (R7, journal 0312) | Tested, with a negative round |
| Scoped calls: Readable(C, f, S), the proof by lookup, H4 not needed | `SCOPEDQUERY_PASS` (`tests/scoped.c`, journal 0354), on ext4, btrfs and XFS: scoped answers equal the unflagged answer on D filtered by S, homogeneous and in fallback, and `moobfs-index --domain` on a random tree; refusal without search on D, read on S, or read and search on a directory between them; Landlock beneath S; mounts inside S left out; a `RENAME_EXCHANGE` race of S with a sibling, with the window widened, gives no file of the sibling; no result without a name. Negative rounds as journal 0354 records. Implemented on a branch, not on `main` | Tested, with negative rounds |
| Scoped calls: a number reused by another file is not that file | `caller_may_read()` compares the generation as well as the number (journal 0354, review finding F1) | Argued, not tested as a race (journal 0354) |
| `QUERY2_BATCH` per request | spec §4.3; the batch runs the same code per request | Argued, not tested as a property of its own |
| Ancestors of D not re-checked (descriptor passed to C) | spec §4.2 | Argued, not tested |
| H2 | `IDMAP_REFUSED_EINVAL`, `USERNS_MOUNT_REFUSED_EPERM` (`tests/idmap.c`); `LOWERRO_PASS` with `idmapped lower: refused` when the guest can make one (journal 0117) | Tested |
| H3 (the exception it describes) | spec §4.6 and §9; `QUERY3_PROJ_PASS` states "a change made behind the layer" as not covered | Tested (the exception is shown, not closed): step `behindchange` (`BEHINDCHANGE_PASS`, journal 0348) pins the stale `QUERY2` name and `QUERY3` value after a `chmod` and a value change behind the layer, and their end at a remount or a directory rename, on ext4, btrfs and XFS; two negative rounds |
| H4 (the exception it describes) | `HIDINGMOUNT_PASS`: on ext4, btrfs and XFS, in a private mount namespace, a tmpfs and a read-only mode-000 bind (a stand-in for `InaccessiblePaths=`) over a subdirectory of a homogeneous domain make its files unopenable, yet `QUERY2`, `QUERY2_BATCH` and `QUERY3` name them with their values; in fallback they are left out; a tmpfs over the domain directory gives `ENOTTY`, one above it leaves no domain to open, and a domain of its own hidden by a tmpfs is hidden while its neighbor answers whole; two negative rounds (journal 0350). Step `mounthide`, opt-in, still fails on the current code as recorded (`mh-answer-named-a-file-under-a-hiding-mount-ext4`, journal 0312): it is the test of a later fix | Tested: the exception is pinned as today's behavior, not closed |
| H5 (the non-promise it describes) | `LANDLOCK_PASS`: under Landlock the CLI's answer equals the unconfined one (journal 0230); `SANDBOXQUERY_PASS`: through the CLI, `QUERY3` names files Landlock refuses to open, with their values (journal 0346); `PATHLSM_PASS`: on the kernel interface, on ext4, btrfs and XFS, `QUERY2`, `QUERY2_BATCH` and `QUERY3` on a descriptor opened before a Landlock ruleset that denies a subdirectory of the domain name its files with their values, as unconfined, homogeneous and in fallback, while mode bits do remove a file; three negative rounds (journal 0349); AppArmor run (journal 0290), its query check a note only | Tested |
| H6 | `ISOLATION_PASS`: a 5-second race of chmod, rename and unlink against `QUERY` gives only well-formed answers and a final answer equal to the oracle (v1, journal 0020) | Tested for v1; argued for v2 and v3 |
| No memory corruption that would void every part | KASAN, UBSAN and lockdep suites; syzkaller reaching 88.1 % of the handlers' KCOV call sites, seven rounds with no open report (journals 0239, 0245); fstests (journal 0248) | Tested (not a proof of absence) |
| Review | No independent human review of the kernel code. AI-assisted reviews (journals 0111, 0114, 0312) and an external reviewer's AI-assisted reports (journals 0215, 0216, 0218) found defects of this property (F13, F15, F17 among them), all fixed with tests | Reviewed by AI-assisted means only |

What the TLA+ model does **not** cover (formal/README.md, "What is not modeled"): queries
themselves, directories and the fallback they cause, more than one domain, failures, writes
behind the layer, labelling LSMs and values. A model of the whole property, the homogeneity rule,
the fallback and the rename window together, does not exist.

## 6. What would falsify it

The property is false if, under H1 to H7, any of these is shown:

1. A successful `QUERY2`, `QUERY2_BATCH` or `QUERY3` by C on D names a file f for which
   Readable(C, f, D) did not hold when the call began, and no concurrent change explains it: a
   `permmatrix` or `permchurn` mismatch, or a reproducer. For a call on a scope S, the same with
   Readable(C, f, S), or a file named that does not lie below S.
2. A value returned by `QUERY3` differs from what `getxattr` through the layer returns to C on
   the same file, with no change behind the layer since D was built.
3. Under a labelling LSM, an answer reveals a file, a term match or a value that C's `getxattr`
   is refused.
4. `count`, `truncated` or the cursor of an answer depends on a file not returned in it.
5. A configuration that H2 says is refused is accepted.
6. A trace of `formal/IndexLoad.tla` within its bounds that violates `NoStaleHomogeneity`.

A report goes through [SECURITY.md](../SECURITY.md). A hypothesis that turns out to be needed
and is not listed here is a defect of this statement, and is corrected with a dated note.
