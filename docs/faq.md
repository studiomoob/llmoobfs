# Frequently asked questions

Short, factual answers about MoobFS as of 2026-10-25. Each answer names the file it is taken
from; when a file and this page disagree, the file wins and this page needs a correction.
Rendered copy: [studiomoob.github.io/llmoobfs/faq.html](https://studiomoob.github.io/llmoobfs/faq.html).

## 1. What is MoobFS?
MoobFS is an experimental GPL-2.0 Linux kernel module, stacked over ext4, btrfs or XFS, that
passes POSIX operations to the lower filesystem and adds typed `user.moob.*` attributes, an
in-memory attribute index and query ioctls. It is a research project: the tags are source
pre-releases, and the latest, `v0.8.0-experimental` (2026-12-25), is a source
snapshot with every correction up to that date and the first tag of stage 3, the public
release (its 72-hour syzkaller campaign passed on 2026-12-25: no open report, a coverage plateau and a finished replay).
[`README.md`; `docs/research-originality.md` §9]

## 2. What problem does it target?

It explores storing LLM-agent memories as ordinary files while letting a program ask which
files have given attribute values, with the operating system's permissions deciding what each
caller sees. The narrow hypothesis is attribute queries with per-result POSIX authorization,
no separate database server and no second authorization policy. That hypothesis is not yet
shown to cost less than SQLite plus application-level checks.
[`docs/value-assessment.md`, "Conclusão fundamentada"; `docs/when-not-to-use.md`]

## 3. How does the stacking work?

The module mounts with `mount -t moobfs_layer -o lower=<dir> none <mount>` and delegates
file I/O to the lower directory through the kernel's backing-file helpers
(`fs/backing-file.c`), in the same family of designs as overlayfs and ecryptfs. Attributes
are real xattrs on the lower filesystem, validated by the layer on write. Layer inodes reuse
the lower inode numbers.
[`docs/decisions/0007-stacked-memory-layer.md`; `layer/main.c`; `docs/architecture-overview.md` §1-2]

## 4. What does `QUERY` do?
`QUERY2` is an ioctl on an open descriptor of a domain directory (a directory at a fixed depth
of the mount, `domain_depth=1` by default). It returns the inode number and the path relative
to that directory of files matching up to four attribute predicates joined by AND (`=`, `<`,
`<=`, `>`, `>=`, string prefix, "exists", and "missing or ..."), optionally ordered by one
attribute and paged by an authenticated cursor; `QUERY2_BATCH` sends up to eight requests in
one call. `QUERY3` returns the same results plus the index's values of up to four named
attributes of each (projection, journal 0318). The first `QUERY` on the mount root is kept for administrators. Answers are checked
against a user-space oracle (`moobfs-index`) on ext4, btrfs and XFS.
[`include/moobfs_ioctl.h`; `docs/spec-query-v2.md`; journals 0035 to 0038, 0318]

## 5. What does `QUERY` not do?
In the kernel: no OR, no aggregation, no full-text, vector or semantic search, and at most one
ordering attribute. OR, `IN` lists, counts and grouping are available in user space through the
optional SQLite virtual table over `QUERY2` (a prototype, ADR-0013). The agent application
selects relevant memories and builds the model's context; the filesystem does not extend a
context window.
[`docs/spec-query-v2.md`; `docs/decisions/0013-user-space-query-library.md`; `docs/research-originality.md` §7]

## 6. How is `QUERY` authorized?
`QUERY2` first requires read and search permission on the domain directory. A file enters its
domain's partition of the index only if everyone who can traverse the directory can also read
it (the homogeneity rule, judged from mode bits, owner, group and ACLs); such a partition is
answered without a check per result. When a permission changes inside the domain, or when a
security module labels the files (SELinux, Smack), every result is checked for the caller
instead: the path is resolved with the caller's credentials and `inode_permission(MAY_READ)` is
required, of the file and of every directory between the queried directory and it (a
search-only directory hides its names, journal 0215). Results the caller cannot read are omitted silently, and `count`/`truncated` refer only
to visible results. A test compares answers with the lower kernel's own decision for random
modes, owners and groups (journal 0116). Path-based LSMs (Landlock, AppArmor, TOMOYO) do not filter results, and the maintainer
kept this behavior on 2026-12-15 (ADR-0053, option A). The rule for sandbox authors: a process
that may open a domain directory learns from a query the names, matches and indexed values of
the whole domain, as listing its directories and `getxattr` would, and file content stays
protected by `open()` (journals 0030 and 0220). Landlock does not restrict reading xattrs either
(its documentation lists `stat` and xattr calls among what it cannot restrict yet). The
agent-tool trials found this again with the Landlock ruleset of an agent sandbox: `open()` of the
denied files was refused, while `QUERY2` named them and `QUERY3` returned their values (journal
0344). To keep part of the memory from a sandboxed process, keep the domain directory out of its
reach (a mount over it or above it, no Landlock `READ_DIR` on it), or refuse the query ioctls
(`MOOB_IOC_QUERY2`, `MOOB_IOC_QUERY2_BATCH`, `MOOB_IOC_QUERY3`) with seccomp or TOMOYO. A mount
inside a domain does not hide files from a homogeneous answer (ADR-0011 item 3). Exceptions: a
descriptor obtained before the sandbox was applied, and an AppArmor profile that denies a
subdirectory of a listable domain (read in the sources, untested). Details:
`docs/container-integration.md` section 6; the VM step `sandboxquery` asserts this behavior
(journal 0346). Once Landlock restricts metadata (a metadata access right is in progress
upstream, landlock-lsm/linux issue 11), the layer should follow it. Under AppArmor (one run, journal 0290) a process is checked by the layer path and the mounter by the lower path; a deny on a lower path does not cover the layer path, as with overlayfs. No independent human has reviewed the kernel code; an external reviewer's AI-assisted
private reports found three kernel defects, one of them F15 in this rule (journal 0215). The
whole property, with its hypotheses, what it does not promise and the evidence for each part, is
stated in `docs/security-property.md`.
[`docs/spec-query-v2.md` §3; `docs/decisions/0011-threat-and-credential-model.md`; `docs/decisions/0053-queries-under-path-based-lsms.md`; `docs/container-integration.md` §6; `docs/security-property.md`; journals 0104, 0116, 0344, 0346]

## 7. What is the TOCTOU contract?

A result is not a grant of access. Authorization is checked when the query runs; permissions
or names may change afterwards, so a client must call `open()` normally and accept `EACCES`
or `ENOENT`. There is no guarantee of the absence of a time-of-check/time-of-use window. A directory
rename through the layer marks its domain stale; the next query rebuilds it, and may fail if
concurrent changes keep preventing a stable build or if its work, time or
unprivileged rebuild-frequency limit is reached (ADR-0019). Direct writes to the lower tree bypass
this tracking and require remount for guaranteed resynchronization.
[`docs/spec-m3.md` §3.1 and its dated note; `docs/decisions/0019-bound-query-build-work-and-frequency.md`; `layer/index.c`: `moobl_index_renamed`, `query2_pin`]

## 8. What is implemented today?
A stacked pass-through layer over ext4, btrfs and XFS (`fsx`, fstests' `quick` and `auto` groups with justified exclusion lists; journal 0248), typed
attributes validated in the kernel, an index built per domain by the first query and released
under memory pressure, experimental per-build work and unprivileged frequency
limits, `QUERY2` with ordering, cursors and batches, `QUERY3` with attribute values, the first `QUERY` for
administrators, `GET_INFO`, delegated reflink and dedupe, tracepoints, and acceptance runs with
git, concurrent WAL-mode SQLite, `dm-log-writes` power-loss replay and `dm-flakey` error
injection. A SQLite virtual table over `QUERY2` exists as a prototype. Everything is tested in a
VM. The KASAN, UBSAN and lockdep suite runs for pull requests that change module or test
inputs; documentation-only changes pass the required job without executing the suite. Fault
injection and syzkaller provide additional coverage.
[`.github/workflows/kasan.yml`]
[`README.md` "What is implemented"; `ROADMAP.md`; `CHANGELOG.md`]

## 9. What is not implemented?
A persistent index (it lives in RAM and each domain's part is built by its first query),
user-namespace and idmapped mounts (both refused, as is an idmapped mount as `lower=`), batch
reads of results, a change cursor, revisions, published packages outside Debian (the Debian
packages are in a signed apt repository, ADR-0041 and ADR-0055; the RPM and Arch packages are
built and tested in VMs, not published, ADR-0056 and ADR-0057), a stable UAPI, and the full
xfstests suite.
[`docs/spec-m3.md`; `docs/distribution-strategy.md`; `ROADMAP.md`]

## 10. How does it differ from SQLite next to plain files?

SQLite offers full SQL, composite indexes and decades of maturity; MoobFS offers a single
store of files plus xattrs and authorization by the OS per result. Writes to SQLite and to
the files are two operations; MoobFS writes a file and an xattr, but file/metadata atomicity
is the client's convention. Today SQLite or plain files are the recommendation for anything
outside a lab.
[`docs/value-assessment.md` "Comparação honesta"; `docs/when-not-to-use.md` §1]

## 11. How does it differ from plain files and from FUSE-based systems?
Plain files need `find` plus `getfattr`, a linear scan, with no query call. FUSE systems run
filesystem logic in a user-space process; MoobFS is a native kernel module, which gives
different trade-offs (a kernel bug can crash the host). No comparison with FUSE has been
measured; the comparison with SQLite is in question 13.
[`AGENTS.md`; `docs/value-assessment.md`; `docs/benchmark-plan.md`]

## 12. Is it a competitor to mem0, Letta or ai-memory?

No. They are memory frameworks and potential clients; MoobFS is a possible storage layer
under them. The M4 benchmark plan treats real clients (ai-memory, mem0, Letta) as workloads.
Prior art in agent filesystems such as YoloFS (2026) is acknowledged.
[`docs/benchmark-plan.md`; `docs/research-originality.md` §3, §9]

## 13. What is proven and what is still a hypothesis?
Shown in the author's VM runs: answers equal to the oracle, isolation between users and domains
on three lower filesystems, git and SQLite acceptance, and the suite under KASAN, UBSAN and
lockdep on upstream 6.12.116, 7.0.14, 7.3.3 and 7.3.4. Measured on one host, in the M4 final report (journal 0317: the
current module, 30 repetitions with intervals, ext4, btrfs and XFS, three synthetic data
profiles): `QUERY2` on one domain took 0.27 to 0.58 of the time of SQLite with a 256 MiB cache
on five shapes at profile 8, and was faster than SQLite and a user-space per-domain index in all
180 comparisons. It loses where the report says: a domain that falls back to per-result checks
is slower than SQLite on the three unordered shapes (since journal 0319 its ordered top-20
shapes are level with or faster than SQLite); attribute changes wait behind long whole-mount queries
under concurrent writes; reading the results' attributes takes 34 to 68 times as long as the
query; `QUERY3` (projection, journal 0318) returns up to four values with the results, and on
the test host the query with four values took 1.57 to 1.75 times the query alone, while the
query plus `getxattr` of the same values took 16.8 to 21.5 times as long. The layer adds about 3 µs
to a read and 3 to 21 µs to an attribute change; btrfs writes 5.2 % more bytes on durable
creates through the layer. The whole 60 000-file index used 28 % of the default budget, and
budget saturation was measured with a lowered budget. The earlier pilot (journal 0088) is
history. Still hypotheses: results on other hardware (no second physical machine has rerun the
campaign), real workloads beyond the G6 reference client, and long-running operation. The
stage-2 test evidence was reproduced independently on 2026-11-18 (issue #195, journal 0306).
[`README.md` "What was measured"; journals 0088, 0306, 0314, 0316, 0317, 0318; ADR-0046; `docs/benchmark-plan.md`]

## 14. Which kernels are supported?
Three series. 6.12: Debian kernels 6.12.111, 6.12.113, 6.12.115 and 6.12.122 in a QEMU VM, and upstream
6.12.116 (and 6.12.122, once, by hand) with KASAN, UBSAN and lockdep. 7.0: Ubuntu 26.04's 7.0.0-43-generic in a QEMU VM and
upstream 7.0.14 with KASAN, UBSAN and lockdep. 7.3: Debian's 7.3.3 and 7.3.4, Arch Linux's
7.3.9-arch1-1, Fedora 45's 7.3.9-300.fc45 and openSUSE Tumbleweed's 7.3.10-1-default in a QEMU VM,
and upstream 7.3.3 and 7.3.4 with KASAN, UBSAN and lockdep. On 7.0 and 7.3 the layer module only (the M1 module stays on 6.12).
The five Debian kernels, Ubuntu's whole `7.0.0-*-generic` series (ADR-0036; only
7.0.0-43-generic was tested) and the 7.3 series of Arch, Fedora 45 and Tumbleweed
(`7.3.*-arch1-*`, `7.3.*-*.fc45.x86_64`, `7.3.*-*-default`, ADR-0060; only the releases named
above were tested) are accepted by `make install` and DKMS, and weekly jobs build against each
distribution's newest kernel; fstests `quick` passed on the three lower
filesystems for each series and on each of those distribution releases; the KASAN jobs run on every pull request that touches the module and
weekly. x86-64 for the module, plus an
exploratory arm64 job under emulation where the ext4, btrfs and XFS steps pass under KASAN
(journal 0137); the attribute encoding's user-space tests also run on big-endian s390x under
emulation; in an s390x guest under KVM the full suite passed on Debian's 6.12.111, the ext4,
btrfs and XFS steps passed under KASAN, and trees written on a little-endian machine read the
same (journal 0280; exploratory, s390x is not a supported architecture). Kernel
APIs change between versions; compatibility with other kernels is not promised.
[`README.md`; `docs/testing.md` §1; `docs/compatibility.md` §1; journals 0124, 0277 and 0280]

## 15. Is it production-ready? Is there a release?
It is not production-ready. It is a research project with source pre-release tags only, the latest of which,
`v0.8.0-experimental` (2026-12-25), is a source snapshot with every correction up to that date. It is
the first tag of stage 3, the public release of a research project (ADR-0049; its 72-hour syzkaller campaign passed on 2026-12-25: no open report, a coverage plateau and a finished replay); stage 2, the technical preview, was declared before any independent reproduction (ADR-0039). A module bug can cause a
kernel panic or data loss; the project's tests, two source reviews by AI assistants and AI-assisted private
reports from an external reviewer found kernel-side defects, security ones among them (findings F1 to F17 of ADR-0011, all fixed on `main` and since `v0.6.0-experimental`; the fair shares of F2 came after
`v0.5.0-experimental`). Run it only in a disposable VM with synthetic data.

The [review of 2026-10-20](https://github.com/studiomoob/llmoobfs/blob/main/docs/history/0144-independent-review.md)
found stale backing-file flags after `F_SETFL` and silently skipped lower `getxattr` errors.
Both defects remain in `v0.4.1-experimental`. Corrections are on `main` and in `v0.5.0-experimental`.
R1 synchronizes mutable flags before delegated I/O, and R2 propagates operational read errors.
The full integrated VM suite at `49098aa` passed: clearing and setting append on ext4, btrfs
and XFS, R2 injected-error regression, and acceptance/layer suites. Negative rounds detected
both original defects. The local batch KASAN/UBSAN/lockdep suite also passed on Linux 6.12.112,
and the required pull-request checks passed before that batch merged. An injected value-read error does
not establish behavior under a real lower-filesystem I/O fault.
A later review ([0151](https://github.com/studiomoob/llmoobfs/blob/main/docs/history/0151-review-d110d4e.md))
found that a chmod during the first build of a domain could leave the file in `QUERY2` answers to
users who can no longer read it; it is fixed in
[0152](https://github.com/studiomoob/llmoobfs/blob/main/docs/history/0152-chmod-during-build-fixed.md),
with a suite test that fails without the fix.
Since that tag, `main` also bounds an unprivileged domain build.
`index_build_work` defaults to 32,768 cumulative units, and a mounter may choose
1,024–65,536 ([ADR-0020](https://github.com/studiomoob/llmoobfs/blob/main/docs/decisions/0020-configurable-query-build-work-per-mount.md),
[PR 138](https://github.com/studiomoob/llmoobfs/pull/138)). The default denies the measured
17,000-file domain. The build's deadline is ten seconds of the builder's CPU time with a 120 s
elapsed backstop (ADR-0031, accepted): the earlier elapsed deadline refused builds over a slow
lower, at 400 ms per I/O (journal 0210) and on an `O_DIRECT` disk (journal 0238). It is not a
strict CPU or I/O cap.
See [R1 validation](https://github.com/studiomoob/llmoobfs/blob/main/docs/history/0149-sync-backing-file-flags.md)
and [R2 validation](https://github.com/studiomoob/llmoobfs/blob/main/docs/history/0150-propagate-index-xattr-read-errors.md).
[`SECURITY.md`; `docs/decisions/0011-threat-and-credential-model.md`; `CHANGELOG.md`; journal 0144]

## 16. How can I try it?

With Docker, `make vm-test` builds the tools and module and boots a disposable QEMU VM with
the pinned kernel; no host module loading is needed. Expect passing markers such as
`MOOBFS_LAYER_PASS` and `MOOBFS_ACCEPTANCE_PASS` in `build/vm/console.log`. Do not load the
module on a machine you care about.
[`docs/development.md` §3; `docs/testing.md` §3]

## 17. How is data read without the module ("nothing trapped")?

Memories are ordinary files and xattrs on the lower filesystem. After unmounting, `grep`,
`getfattr`, `git` and `rsync` read them directly. This follows from the design and was
exercised with git and `fsx`; reading the lower directory after a specific unmount sequence
is rated "probable" in the originality audit.
[`docs/decisions/0007-stacked-memory-layer.md`; `docs/research-originality.md` §5]

## 18. What license applies?

GPL-2.0-only for the whole project.
[`LICENSE`; `README.md`]

## 19. How do I contribute or ask a question?

Start with `CONTRIBUTING.md`: reproducible bug reports, kernel or format review and
reproducibility improvements are welcome, with a `Signed-off-by` on each commit (DCO) and a
KASAN run required for changes under `layer/` or `vm/`. Questions go to GitHub Discussions
or an issue; review requests with bounded questions are listed in the community plan.
[`CONTRIBUTING.md`; `docs/community-plan.md` §8 and §13]

## 20. How do I report a security issue?

Do not open a public issue. Use the private GitHub Security Advisory channel or the contact
in `SECURITY.md`; the stated response targets are acknowledgement in 7 days and an assessment
in 30.
[`SECURITY.md`; `docs/community-plan.md` §13]

## 21. Why a kernel module and not a service?

A service (KiwiFS, OpenViking and others, `docs/research-originality.md` §10) filters queries by
its own users and tokens, while the files stay readable from a shell beside it, so its policy and
the operating system's are two rules to keep in step. In MoobFS a query answers under the rule
that guards `cat` and `grep`: the caller's modes, groups and ACLs. There is no second permission
list and no privileged process in between, and the index changes in the same call that writes
the attribute, so it does not lag behind changes made through the layer. When unmounted, the data is ordinary files and
xattrs. The limits are the same as everywhere else in this FAQ: POSIX only separates agents that
run as different uids; writes made on the lower directory while mounted bypass the index;
path-based LSMs do not filter results (question 6); no performance advantage is shown; and a
kernel module needs root, a fixed kernel and module signing, and a defect can crash the host. A
service runs anywhere, without root, and brings SQL or vector search. For most uses today,
SQLite or a service remains the better choice.
[`docs/decisions/0009-query-role-and-user-space-index.md`; `docs/when-not-to-use.md` §4; `docs/research-originality.md` §10]
