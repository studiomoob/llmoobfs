# Comparison and when not to use MoobFS

Current comparison, updated on 2026-10-20 from the code and journals. The original
[value assessment](value-assessment.md) remains a dated analysis. Its recommendation still holds: **today, for anything outside a laboratory, SQLite or plain
files are the recommendation.** MoobFS is an experimental kernel module with source
pre-release tags, measurements limited to the recorded hosts and workloads, and one tested kernel series; the narrow case it targets is attribute
queries over many Unix users with the operating system's permissions deciding what each
caller sees, while the data stay ordinary files.

## 1. Comparison

The comparison separates implemented behaviour from measurements. Test results apply to the
recorded configurations, not arbitrary workloads or production use.

| Criterion | Plain files | SQLite next to the files (WAL, composite indexes, `ANALYZE`) | FUSE-based filesystems | MoobFS |
| --- | --- | --- | --- | --- |
| Attribute query | `find` + `getfattr`, linear scan | Composite indexes, full SQL (mature) | Depends on the project; logic in a user-space process | Domain-scoped `QUERY2`, up to four ANDed predicates and one ordering attribute; oracle checks and measurements with intervals in journal 0317 |
| Query authorization | POSIX per file, no query call | In the application | Usually in the daemon | Domain permission check and reader-set partition; per-result checks after permission changes or with security labels (spec-query-v2 §3) |
| Read latency by path | Reference | Reference (file) | Extra user-space round trip | One extra VFS hop; about 3 µs per read on ext4 and XFS, no difference on btrfs (journal 0317) |
| Writing a memory | Reference | File plus row (two writes) | Through the daemon | File plus xattr plus RAM update; no demonstrated write-cost advantage; a durable create unchanged on ext4 and XFS, 5.2 % more bytes written on btrfs (journal 0317) |
| Recovery between sessions | Nothing to rebuild | Opens the file | Depends | Linear scan of each domain at its first query |
| Memory | None | Page cache, pageable | Process memory | Non-pageable index; about 620 bytes per file (37.4 MB for 60 000 files, journal 0317); query buffers are additional |
| Maturity | Maximal | Decades | Varies | Experimental, one maintainer, no independent human review of the kernel code |
| Failure domain | Minimal | Process | Process (the kernel survives) | Host (ring 0) |
| Installation | None | Library | FUSE library and a process; often no root | Kernel module, root, module signing |
| Portability | Total | Total | Linux, macOS and others | Linux 6.12 in a test VM |
| Reversibility | Total | High (stable file format) | Depends | Total: unmount and the lower tree is plain files (proven) |
| Observability | `ls`, `getfattr` | `EXPLAIN`, shell | Process logs | `GET_INFO`, `moobfs-check`, `dmesg`, index tracepoints |
| Atomicity of data and metadata | No | Yes, inside the database | Depends | No; a client convention |

The FUSE column is a general description of the approach, not a measurement of any product;
no FUSE system has been benchmarked against MoobFS, so no measured comparison is available ([benchmark-plan.md](benchmark-plan.md)). MoobFS is native kernel code by design
([ADR-0001](decisions/0001-native-filesystem.md)), which is a trade-off, not a merit in
itself: a defect in the module can crash the host, where a FUSE defect kills a process.

## 2. Memory frameworks are clients, not competitors

mem0, Letta, ai-memory and similar projects decide what an agent remembers, how it is
summarized, ranked and injected into a prompt. MoobFS does none of that: it stores files and
answers attribute predicates. In the M4 plan these frameworks appear as **workloads** run on
top of the layer (a file backend or data directory over a MoobFS mount), not as baselines to
beat ([benchmark-plan.md](benchmark-plan.md); [ADR-0007](decisions/0007-stacked-memory-layer.md),
note on acceptance). The ai-memory test and LangGraph adapter provide bounded compatibility
and query evidence (journals [0088](history/0088-m4-report.md) and
[0089](history/0089-second-client-langgraph-adapter.md)), not proof of a benefit to every client.

## 3. When MoobFS is probably not worth it

- **Shared trees: files that fail the homogeneity rule are not answered** (ADR-0063 option D,
  issue #272). A team domain where each member owns its files, a `0600` file in a `0755`
  domain, a file with an extended ACL or a second hard link is in no `QUERY2`, `QUERY2_BATCH`
  or `QUERY3` answer, even to a caller who can read it; a team domain cannot be made to satisfy
  the rule by layout, since the rule needs one owner. The first harness smoke (exploratory,
  ADR-0063 §1) lost 16 767 call × file answers on such a tree with no leak. Since ADR-0063
  feature 1 (journal 0393, on a branch) a client can ask whether its answer missed such files
  (`MOOB_QUERY2_F_REPORT`) and complete it by a walk as the caller, at the walk's cost;
  `moobfs-check` lists the files left out. Feature 2 (answering them from the kernel) is not
  done.
- **Deep trees with domains.** Nothing more than 64 components below the mount root is indexed
  or answered by `QUERY2`; the files themselves still work (finding F14, journal 0156). A memory
  store laid out deeper than that gets no queries for those files.
- **Round 2 of the review** ([0155](history/0155-review-3627172-round-2.md)) found further defects
  in `v0.4.1-experimental`, F14 among them. They are fixed in journal 0156 or recorded as issues;
  `v0.4.1-experimental` still carries them, `v0.5.0-experimental` does not. Of those issues, 115 and 119 are fixed in journals 0221, 0222 and
  0224, and 117 in journals 0223 and 0295 (instantiation and eviction of a layer inode no longer
  wait for the index lock; ADR-0038).

The two defects from [review 0144](history/0144-independent-review.md) remain in
`v0.4.1-experimental` (not in `v0.5.0-experimental`), and so does a third, from [review 0151](history/0151-review-d110d4e.md): a
chmod during the first build of a domain could leave the file in `QUERY2` answers to users who can
no longer read it (fixed in [0152](history/0152-chmod-during-build-fixed.md)). The review batch synchronizes backing-file flags after `F_SETFL`
([0149](history/0149-sync-backing-file-flags.md)) and propagates operational lower `getxattr`
errors ([0150](history/0150-propagate-index-xattr-read-errors.md)). Positive and negative regression
evidence exists for clearing append and for injected value-read errors, respectively.
The full integrated VM suite at `49098aa` passed, including clearing and setting append on
ext4, btrfs and XFS, the R2 injected-error regression, and the acceptance/layer suites.
The local batch KASAN/UBSAN/lockdep suite passed on Linux 6.12.112, and the
required pull-request checks passed before that batch merged. The corrections
are on `main`.
Injecting a value-read result is not a reproduction of
an actual lower-filesystem I/O fault. Keep using disposable test environments. The released
tag does not contain these corrections.

These limits update the cases discussed in the value assessment, §9.6.

- **A single process or a single agent owns the data.** There is no cross-user query to
  authorize; SQLite or files are faster to adopt and mature. The assessment rates this case
  "low probability of being worth it".
- **You need a mature database query engine.** `QUERY2` supports up to four ANDed predicates
  and ordering by one attribute. An optional SQLite virtual table provides SQL over it
  ([ADR-0013](decisions/0013-user-space-query-library.md)), but is a prototype. Full-text and
  vector retrieval belong in the client or a database.
- **The host is not Linux, or you do not have root.** Mounting requires `CAP_SYS_ADMIN` in
  the initial user namespace; user-namespace and idmapped mounts are refused. Hosted CI,
  serverless, macOS and Windows are out, and so is a rootless container on a host where nobody
  with root mounts the layer for it. A rootless Podman container can use a layer the host mounted,
  under its user's own uid ([container-integration.md](container-integration.md)).
- **The host runs SELinux enforcing and you cannot add a policy rule.** The shipped policies
  have no rule for `moobfs_layer`, so every file through the layer is unlabelled and confined
  processes are refused everything. With the rule `fs_use_xattr moobfs_layer`
  ([vm/selinux/moobfs_layer.cil](../vm/selinux/moobfs_layer.cil)) files keep their labels and
  the first test agreed with direct access; every `QUERY2` result is then checked for the
  caller, at a cost not measured ([journal 0104](history/0104-selinux-investigation.md)). One
  run, one kernel. A confined domain may mount the layer:
  it opens lower files with the mounter's credentials, so it needs no rule on the domains of
  the processes that use it (one permissive-domain run, [journal 0286](history/0286-open-lower-files-as-the-mounter.md)).
- **You rely on an AppArmor deny rule for a lower path.** AppArmor checks a process by the path
  it uses: through the layer, the layer path; the lower path is checked against the mounter's
  profile. A deny on a lower path does not cover the same file through the layer, as it does not
  through overlayfs or a bind mount; deny the layer paths too. A confined mounter needs rules on
  the lower paths and its readers only on the layer paths (one run, one kernel,
  [journal 0290](history/0290-apparmor-run.md)); `QUERY2` still names files a profile does not
  grant (ADR-0011).
- **Your clients run under Smack and may not write the label of their domain.** Smack checks
  an ioctl that passes data in both directions as a write to the file it is issued on, and
  `QUERY2` is one: a client needs write access to the label of each domain directory it
  queries. Labels and decisions through the layer otherwise follow the lower's, and `QUERY2`
  leaves out what Smack hides from the caller (one run, one kernel,
  [journal 0294](history/0294-smack-run.md)).
- **Your kernel is outside the tested matrix.** Only Debian 6.12.111, 6.12.113, 6.12.115,
  6.12.122, 7.3.3 and 7.3.4, Ubuntu 7.0.0-43-generic, Arch 7.3.9-arch1-1, Fedora 45 7.3.9-300.fc45 and
  openSUSE Tumbleweed 7.3.10-1-default (QEMU; on 7.0 and 7.3 the layer module only) and upstream
  6.12.112 (KASAN; on arm64 too, under emulation, as an exploratory job), 6.12.116, 6.12.122, 7.0.14,
  7.3.3 and 7.3.4 (KASAN, journals 0272, 0275, 0281, 0287 and 0369) have run the module. Ubuntu's other
  `7.0.0-*-generic` releases (ADR-0036) and the other 7.3 releases of Arch, Fedora 45 and
  Tumbleweed (`7.3.*-arch1-*`, `7.3.*-*.fc45.x86_64`, `7.3.*-*-default`, ADR-0060, journal 0360)
  are accepted by `make install` and DKMS but were not tested; other kernels are not promised to compile or behave
  ([compatibility.md](compatibility.md) §1).
- **The lower filesystem does not keep an inode generation, or a user can set it there.** Domain
  and file records are keyed by the lower inode number and also keep its `i_generation`; a
  record whose generation differs from the inode's is rebuilt or dropped, so a number the lower
  hands to a new inode after a removal behind the layer is not answered from the removed
  inode's entries (GHSA-756j-cgwq-gvwm, [journal 0216](history/0216-domain-record-generation.md)).
  The check needs a lower that sets the generation. In Linux 6.12.112 (the build's kernel when checked) ext4 and
  tmpfs give each new inode a random 32-bit one, XFS a random one (v5 without `ikeep`) or one
  bumped on free, and btrfs the creating transaction. The VFS starts every inode at 0
  (`inode_init_always_gfp()`, `fs/inode.c`) and the NFS client never changes it; FUSE takes it
  from the server (`fuse_iget()`, `fs/fuse/inode.c`), and libfuse sends 0 unless the filesystem
  fills it. Over such a lower a reused number is not detected, and a query may answer the new
  inode, and its owner, from the removed inode's entries; NFS and FUSE are not supported lowers
  ([compatibility.md](compatibility.md) §1, rule 4). On ext4 two narrower gaps remain: one reuse
  in 2^32 draws the same generation; and the owner of an inode may set its generation with
  `EXT4_IOC_SETVERSION` or `FS_IOC_SETVERSION` on the lower (`fs/ext4/ioctl.c`), so a user with
  direct access to the lower who read the removed inode's generation beforehand (any user who
  could open it can, with `EXT4_IOC_GETVERSION`) can give it to the inode that reuses the number
  and make the stale records current again. The layer does not pass that ioctl through, and ext4
  refuses it (`ENOTTY`) on a filesystem with `metadata_csum`, which `mke2fs` enables by default;
  on ext4 without `metadata_csum` it works. A lower directory out of ordinary users' reach (mode
  0700, owned by the mounter, as [adoption-risks.md](adoption-risks.md) risk 3 recommends) closes
  the ioctl's way; it does not help a lower without generations, where an administrator's removal
  behind the layer is enough.
- **The corpus is large.** The index is non-pageable RAM, bounded by `index_budget`
  (default 128 MiB). A failed update marks its domain for rebuilding; its next query returns
  a rebuilt answer or an explicit error
  ([ADR-0016](decisions/0016-failed-index-update-rebuilds-its-domain.md)). This recovery does not
  by itself cover lower-read errors; R2 separately corrects that path in the local batch above. A domain larger than
  the budget fails with `ENOMEM`. Users still compete for the shared budget and can force
  repeated releases and scans above their shares (ADR-0027). A query buffer can additionally
  retain about 1.1 MB per open file until close (journal 0139), outside the index budget.
- **Untrusted users share a mount.** An authorized `QUERY2` can scan its
  entire domain on first use and after directory renames. The memory budget
  does not limit that scan's CPU or lower I/O. A budget release no longer
  drops a domain last built by another filesystem uid; the query returns
  `ENOMEM` when the remainder is too small, unless that uid is above its
  share and the builder below its own, in which case the builder takes the
  room back (ADR-0027). One uid alone may still occupy the whole budget.
  Bounded native-KVM examples of the scan cost are in
  [journal 0182](history/0182-query-build-resource-cost-investigation.md);
  the host regression of the release rule is
  [journal 0192](history/0192-same-fsuid-budget-release.md)
  ([ADR-0021](decisions/0021-budget-release-keeps-the-builders-domain.md)).
  `main` includes experimental work and frequency limits
  ([ADR-0019](decisions/0019-bound-query-build-work-and-frequency.md)),
  but not a strict CPU/I/O cap (fair memory shares came with ADR-0027; per-user query
  memory is capped only by a `memory.max` on the user's cgroup, journal 0235). The 32,768-unit
  default denies the measured valid 17,000-file domain; an administrator
  can opt into up to 65,536 units per mount under the merged ADR-0020
  policy, which admitted that fixture in a dedicated VM. Issue 118 was
  closed on 2026-10-27 after a run over a lower slowed by `dm-delay`
  ([journal 0210](history/0210-security-batch-1-domain-records-and-slow-lower.md));
  no run on a real slow device or a larger real client has been made.
  The opt-in native-KVM probe
  of ADR-0021 passed on the dedicated host, and so did `release`, `overbudget`
  and `buildcostevict` under KASAN, UBSAN and lockdep. The complete KASAN,
  UBSAN and lockdep suite of this change then exited 0 (`MOOBFS_KASAN_PASS`).
  The complete native-KVM suite of this change was not run.
- **You need it in production today, or in any critical setting.** Only source pre-release tags exist; the
  module is mostly one author's code; its own tests, two source reviews by AI assistants and AI-assisted private
  reports from an external reviewer found kernel-side defects, security ones among them (findings F1 to F17 of ADR-0011); there is no
  independent human review of the kernel code (the external reviewer's reports were AI-assisted, triaged and reproduced by the reviewer, who wrote the fix of F16; ADR-0030); fstests' `quick` group passes with an exclusion list and its `auto` group ran once (journal 0239), and syzkaller ran for seven six-hour
  rounds. A module bug can mean a kernel panic or data loss.
- **The team cannot maintain an out-of-tree kernel module** across kernel updates, signing
  and DKMS; the project's DKMS packages, published in its signed apt repository since 2026-11-17,
  are tested on Debian 13, Debian sid and Ubuntu 26.04, including a kernel upgrade by apt (journal
  0325), on the kernel series of `docs/compatibility.md` §1 (6.12, 7.0 and 7.3); the RPM packages
  for Fedora 45 and Tumbleweed and the Arch packages are tested in VMs (journals 0355, 0356 and
  0360) but not published; their kernel upgrade with DKMS passes on Fedora 45 and Arch, and on
  Tumbleweed only after the administrator enables `dkms.service`, which the package does not do:
  without it the module is not rebuilt for a new kernel (journal 0360).
- **Programs or device nodes live in the store.** The layer marks its superblock `SB_I_NOEXEC`
  and `SB_I_NODEV` (overlayfs does not; binfmt_misc and pidfs do): nothing runs from it
  (`execve` fails with `EACCES`, `mmap` with `PROT_EXEC` with `EPERM`, `access(X_OK)` with
  `EACCES`) and opening a device node in it fails with `EACCES`, whatever the mount options
  (`path_noexec()`, `fs/exec.c`; `may_open_dev()`, `fs/namei.c`).
  It is meant for data files; keep executables, scripts run by path and devices elsewhere
  (journal 0221).
- **Deduplication, reflink or snapshots are the attraction.** Those come from btrfs or XFS
  and work without MoobFS; the layer only forwards the calls.

## 4. When it could be worth evaluating

Conditions from the "Casos em que o MoobFS pode vencer" paragraph and §9.4; all of them are
hypotheses to test in a disposable VM, not recommendations for deployment.

- **Several agents with distinct uids share one memory store on one Linux host** and must
  query across it while each sees only what POSIX modes, groups and ACLs allow, with no
  second authorization layer to maintain in the application.
- **The data must stay readable by git, grep, rsync and backup tools** without an export
  step, and still be queryable by attribute while the layer is mounted.
- **No database daemon per host is wanted**; this matters mainly against server databases,
  since SQLite is also in-process.
- **The host has root, a fixed kernel and a corpus inside the index budget**, and the team
  accepts the recorded costs and the possibility that its own workload will not benefit.

## 5. What has been measured, and what is still missing

The [M4 final report](history/0317-m4-final-report.md) (journal 0317, accepted 2026-12-02)
measured the current module with 30 repetitions and 95 % intervals on ext4, btrfs and XFS,
three synthetic data profiles and one host, including the losses; the pilot report,
[journal 0088](history/0088-m4-report.md), stays as history. See the
[measurement plan](benchmark-plan.md) for the method. Scale above what was measured, 60 000
files on one mount in eight domains, is not validated (ADR-0049).

| Measurement | Evidence and remaining gap |
| --- | --- |
| Query latency against SQLite | `QUERY2` on one domain took 0.27 to 0.58 of the time of SQLite with a 256 MiB cache on five shapes at profile 8, faster in all 180 comparisons (journal 0317); a domain that falls back to per-result checks is slower than SQLite on the three unordered shapes, and level with or faster than it on the two ordered top-20 shapes since journal 0319; the order of ordered answers was not compared; SQLite does not perform the same filesystem permission checks; one host |
| Durable writes and pass-through overhead | About 3 µs added to a read, 3 to 21 µs to an attribute change; a durable create unchanged on ext4 and XFS, +1.4 % on btrfs; bytes written equal on ext4 and XFS, 5.2 % more on btrfs for durable creates, unexplained (journal 0317) |
| Mount and first-query cost | Mount 3.3 ms warm, 275 to 330 ms cold; cold first `QUERY2` on a domain of 7 459 files, p95 2.4 s on ext4 at worst (journal 0317) |
| Index budget | The whole 60 000-file index used 28 % of the default budget; with a lowered budget, saturation releases another domain per build (journal 0317); small-budget recovery tested (journals 0101, 0130) |
| Concurrency | Reads scale like the bare lower's to 100 processes; attribute changes wait behind long whole-mount queries (4.6 ms at 100 processes since a query yields the index lock, 11.4 ms before, journal 0321); selective queries take up to 5.3 times as long at 100 processes; `QUERY2` on one domain under that mix not measured |
| Real clients | ai-memory acceptance and structured queries, LangGraph adapter equivalence (journals 0057, 0068, 0089); the G6 reference client met every pre-registered bound (journal 0314); no general client-performance claim |
| Authorization | Race and timing tests recorded (journals 0020, 0043, 0052, 0116); independent human review of the kernel code still missing (an external reviewer's AI-assisted private reports found F15, F16 and GHSA-756j-cgwq-gvwm) |

A run in which the layer wins none of these is a valid result and, as
[ADR-0007](decisions/0007-stacked-memory-layer.md) states, should change the project's
direction. The criteria for ever moving from experiment to dependable technology (full
xfstests, continuous KASAN and syzkaller, two kernel series in CI, twelve months without a
data-loss bug, independent reproduction, published external review, more than one maintainer)
are listed in §9.6 of the value assessment.
