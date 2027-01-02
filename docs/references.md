# References

Works, projects and tools that MoobFS builds on, includes, compares against, or used to decide.
Every entry was checked against its primary source on 2026-10-12 (DOI metadata, publisher or
USENIX page, official repository or kernel documentation); "Used for" points to where it mattered
in this repository. Code that ships in the repository keeps its own license and provenance file.

## Thanks

MoobFS exists because other people published their work. To the authors of the papers below, to
the maintainers of the Linux kernel and of its documentation, of overlayfs, eCryptfs, ext4, btrfs
and XFS, of fstests, virtme-ng, KASAN, lockdep and the fault-injection framework, of SQLite, and
to the authors of the agent-memory projects that were read and used as test clients: thank you.
To the people on the kernel mailing lists who took the time to answer this project's questions
(the first answer is recorded in journal 0097): thank you.
Errors in how this project understood or used any of it are this project's own. If your work is
used here and is missing from this list, or is described wrongly, please open an issue.

## 1. Code included or pinned in this repository

| Project | Where it comes from | License | Pinned | Used for |
| --- | --- | --- | --- | --- |
| fsx | [xfstests](https://git.kernel.org/pub/scm/fs/xfs/xfstests-dev.git) (`ltp/fsx.c`, `src/statx.h`) | GPL-2.0 (xfstests project license; the file header carries only the original NeXT copyright) | commit `57d71a8`, 2026-03-17 | random I/O exerciser on each lower filesystem (`tests/third_party/fsx/`, `vm/suite.sh`) |
| replay-log / log-writes | [xfstests](https://git.kernel.org/pub/scm/fs/xfs/xfstests-dev.git) (`src/log-writes/`) | GPL-2.0 | commit `9b56b94`, 2019-10-24 | power-loss replay test (`tests/third_party/log-writes/`, `POWER_LOSS_REPLAY_PASS`) |
| checkpatch.pl | [Linux stable](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git) `scripts/` ([docs](https://docs.kernel.org/dev-tools/checkpatch.html)) | GPL-2.0 | tag `v6.12.112`, SHA-256 per file | style check of `layer/` and `kernel/` (`scripts/checkpatch.sh`) |
| virtme-ng | [arighi/virtme-ng](https://github.com/arighi/virtme-ng) | GPL-2.0-only | `1.41`, hashes in `vm/kasan-requirements.txt` | KASAN/UBSAN/lockdep kernel runs (`.github/workflows/kasan.yml`); the G6 gate runs (ADR-0044) and M4's ordering check on distribution kernels (`vm/m4-order-host.sh`, journal 0316) |
| Linux 6.12.112 | [kernel.org](https://cdn.kernel.org/pub/linux/kernel/v6.x/) | GPL-2.0 | tarball SHA-256 | the KASAN kernel and the benchmark kernel (`bench/kernel-build.sh`) |
| fselect | [jhspetersson/fselect](https://github.com/jhspetersson/fselect), release asset `fselect-x86_64-linux-musl.gz` | Apache-2.0 (per its repository) | `0.10.3`, SHA-256 as listed by GitHub for the asset | SQL-like file search with `has_xattr`/`xattr()` through the layer (`vm/interop-guest.sh`, `.github/workflows/interop.yml`, journal 0140); not vendored |
| cshatag | [rfjakob/cshatag](https://github.com/rfjakob/cshatag), release asset `cshatag_v2.2.1_linux-static_amd64.tar.gz` | MIT | `v2.2.1`, SHA-256 computed from the official tarball (the project publishes a GPG signature only) | checksums in `user.shatag.*`, outdated and corrupt files detected through the layer (journal 0140); not vendored |
| Recoll | [recoll.org](https://www.recoll.org/), Ubuntu 24.04 package `recollcmd` | GPL-2.0-or-later | `1.36.1-1build2` (CI); 1.43.0 in the local run | `[xattrtofields]` indexing of `user.moob.*` and `user.xdg.*` through the layer (journal 0140); not vendored |
| KDE KFileMetaData | [KDE/kfilemetadata](https://invent.kde.org/frameworks/kfilemetadata), Ubuntu 24.04 package `libkf5filemetadata-dev`; `KFileMetaData::UserMetaData` | LGPL-2.1-or-later | `5.115.0-0ubuntu4` (CI); 5.116.0 in the local run | the tag, rating and comment attributes Dolphin and Baloo use, through `vm/interop-kfmd.cpp` (journal 0140); not vendored |

## 2. Research that shaped decisions

### Design basis

- David K. Gifford, Pierre Jouvelot, Mark A. Sheldon, James W. O'Toole. "Semantic File Systems".
  ACM SOSP 1991, 16-25. https://doi.org/10.1145/121132.121138 — prior art for attribute queries
  over an existing filesystem (README, `docs/research-originality.md`).
- Dominic Giampaolo. *Practical File System Design with the Be File System*. Morgan Kaufmann, 1999.
  https://shop.elsevier.com/books/practical-file-system-design/giampaolo/978-1-55860-497-1 — the
  reference design of typed attributes and per-attribute indexes (ADR-0005; ADR-0009 alternatives
  C' and D).
- Shawn Wanxiang Zhong, Junxuan Liao, Jing Liu, et al. "Don't Let AI Agents YOLO Your Files:
  Information and Control in Agent-Native Filesystems" (YoloFS). ACM SOSP 2026, 353-378.
  https://doi.org/10.1145/3830418.3843858 — the closest prior art in form, a stacked kernel module
  for agents; it bounds what MoobFS may claim (README, `docs/research-originality.md`).

### The domain-scoped query (ADR-0009, `docs/spec-query-v2.md`)

- Stefan Büttcher, Charles L. A. Clarke. "A Security Model for Full-Text File System Search in
  Multi-User Environments". USENIX FAST 2005.
  https://www.usenix.org/conference/fast-05/security-model-full-text-file-system-search-multi-user-environments
  — restrict before computing; the analog of the measured timing channel.
- Aameek Singh, Mudhakar Srivatsa, Ling Liu. "Efficient and Secure Search of Enterprise File
  Systems". IEEE ICWS 2007, 18-25. https://doi.org/10.1109/ICWS.2007.80 — the partition must be
  the reader set: origin of the homogeneity rule.
- Eirini C. Micheli, Giorgos Margaritis, Stergios V. Anastasiadis. "Lethe: Cluster-Based Indexing
  for Secure Multi-user Search". IEEE BigData Congress 2014, 323-330.
  https://doi.org/10.1109/BigData.Congress.2014.54 (journal version: "Permission-based Index
  Clustering for Secure Multi-User Search", Transactions on Data Privacy 8(1), 2015, 29-53) — how
  few permission sets real collections have.
- Liang Wang, Paul Grubbs, Jiahui Lu, et al. "Side-Channel Attacks on Shared Search Indexes". IEEE
  S&P 2017, 673-692. https://doi.org/10.1109/SP.2017.50 — count leakage under post-filtering is
  exploited in practice; only partitioning closes it.
- Peter Bailey, David Hawking, Brett Matson. "Secure Search in Enterprise Webs: Tradeoffs in
  Efficient Implementation for Document Level Security". ACM CIKM 2006.
  https://doi.org/10.1145/1183614.1183686 — the cost of per-document checks.
- Alon Halevy, Flip Korn, Natalya F. Noy, et al. "Goods: Organizing Google's Datasets". ACM SIGMOD
  2016, 795-806. https://doi.org/10.1145/2882903.2903730 — a separate "readable by everyone"
  domain.
- Ruoming Pang, Ramon Caceres, Mike Burrows, et al. "Zanzibar: Google's Consistent, Global
  Authorization System". USENIX ATC 2019, 33-46.
  https://www.usenix.org/conference/atc19/presentation/pang — the "new enemy" risk of a lagging
  external index.
- Yiduo Wang, Linghang Meng, Liang Li, Jie Wu. "Accelerating Metadata Management of DFS via
  Speculative Permission Checking" (SPMeta). IEEE ICDE 2026, 3039-3052.
  https://doi.org/10.1109/ICDE65706.2026.00226 — per-directory reachability bits.
- Brenden Kokoszka, Patrick Donnelly, Douglas Thain. "Search Should Be a System Call". University of
  Notre Dame TR-2013-03, 2013. http://ccl.cse.nd.edu/research/papers/search-tr.pdf — precedent for
  an in-kernel search call issued on a directory.
- Dominic Manno, Jason Lee, Prajwal Challa, et al. "GUFI: Fast, Secure File System Metadata Search
  for Both Privileged and Unprivileged Users". SC22, 2022. https://doi.org/10.1109/SC41404.2022.00062
  — one index per permission domain, queried with the user's own credentials.
- Aleatha Parker-Wood, Christina Strong, Ethan L. Miller, Darrell D. E. Long. "Security Aware
  Partitioning for Efficient File System Search". IEEE MSST 2010.
  https://doi.org/10.1109/MSST.2010.5496990 — one index per domain can mean many small indexes.
- Andrew W. Leung, Minglong Shao, Timothy Bisson, et al. "Spyglass: Fast, Scalable Metadata Search
  for Large-Scale Storage Systems". USENIX FAST 2009.
  https://www.usenix.org/conference/fast-09/spyglass-fast-scalable-metadata-search-large-scale-storage-systems
  — namespace partitioning as both optimization and permission boundary.

### Query plans (phase Q2c, journals 0037 and 0044)

- J. Shane Culpepper, Alistair Moffat. "Efficient Set Intersection for Inverted Indexing". ACM TOIS
  29(1), 2010. https://doi.org/10.1145/1877766.1877767
- Daniel Lemire, Leonid Boytsov, Nathan Kurz. "SIMD Compression and the Intersection of Sorted
  Integers". Software: Practice and Experience 46(6), 2016, 723-749. https://doi.org/10.1002/spe.2326

  These grounded the leapfrog (galloping) intersection of Q2c; measurement then replaced it with a
  scan of the shortest run (journal 0044).

### Checked query chunks (journal 0319)

- Linux 6.12.116, `fs/seq_file.c`, `seq_read_iter()` and `traverse()`: a buffer too small for a
  record is doubled (`m->size <<= 1`) and the record is retried. The chunk of a checked query
  grows the same way after refusals, so a long run of refusals costs a few chunks, not one per
  refusal.

### A query yields the index lock (ADR-0048, journal 0321)

- Linux 6.12.116, `fs/btrfs/block-group.c`, `load_extent_tree_free()`, and `fs/btrfs/send.c`:
  a walk under `commit_root_sem` for reading checks `need_resched() ||
  rwsem_is_contended()`, releases the semaphore, and resumes from the saved key.
- Linux 6.12.116, `fs/f2fs/node.c`, `f2fs_get_node_info()`: gives up `nat_tree_lock` and
  retries when a checkpoint waits for it (`f2fs_rwsem_is_contended()`).
- Linux 6.12.116, `include/linux/rwsem.h` (`rwsem_is_contended()`), `kernel/locking/rwsem.c`
  (waiting writers and readers), `include/linux/mmap_lock.h` (`mmap_lock_is_contended()`),
  `include/linux/sched.h` (`cond_resched_rwlock_read()`, for `rwlock_t` only) and
  `include/linux/rbtree_latch.h` (alternative C).

### The index built on demand (ADR-0012)

- C. Mohan, Inderpal Narang. "Algorithms for Creating Indexes for Very Large Tables Without
  Quiescing Updates". ACM SIGMOD 1992, 361-370. https://doi.org/10.1145/130283.130337

  The method of ADR-0012 for building a domain's partition while writes continue, implemented
  in journal 0098: without a side file for attribute writes, with a side list for directory
  renames.
  Checked on 2026-10-13 (Crossref metadata; the paper itself was not read in full).

- Theodore Johnson, Dennis Shasha. "2Q: A Low Overhead High Performance Buffer Management
  Replacement Algorithm". VLDB 1994, 439-450. https://www.vldb.org/conf/1994/P439.PDF
- Song Jiang, Xiaodong Zhang. "LIRS: An Efficient Low Inter-reference Recency Set Replacement
  Policy to Improve Buffer Cache Performance". ACM SIGMETRICS 2002; Performance Evaluation
  Review 30(1), 31-42.
- Nimrod Megiddo, Dharmendra S. Modha. "ARC: A Self-Tuning, Low Overhead Replacement Cache".
  USENIX FAST 2003.
  https://www.usenix.org/conference/fast-03/arc-self-tuning-low-overhead-replacement-cache

  Replacement policies designed against the failure of least-recently-used order on a loop
  larger than the cache, which journal 0103 measured on the release of built domains under
  `index_budget`. Not adopted. Checked on 2026-10-14: the first page of the 2Q paper and the
  USENIX page read; for LIRS only the venue was confirmed from secondary sources, and the DOI
  was left out because two different ones are given for it.

### Fault injection (journal 0096)

- Linux kernel documentation, "Fault injection capabilities infrastructure"
  (`Documentation/fault-injection/fault-injection.rst`, Linux 6.12.112): `failslab`,
  `fail_page_alloc`, the stack-trace filter that confines faults to one module, and the per-task
  `fail-nth` for systematic injection.

  The technique of journal 0096 (`tests/failnth.c`, `vm/kasan-guest.sh`), implemented. Read in the
  source tree of the kernel the tests are built with.

### Projection of values (ADR-0014)

- PostgreSQL documentation, "Index-Only Scans and Covering Indexes" (current version, read on
  2026-10-14). https://www.postgresql.org/docs/current/indexes-index-only-scans.html
- Linux 6.12.112, `fs/xfs/libxfs/xfs_fs.h`: `XFS_IOC_BULKSTAT`, `XFS_IOC_ATTRLIST_BY_HANDLE`,
  `XFS_IOC_ATTRMULTI_BY_HANDLE`.

  Returning values from the index instead of reading each file, and the caveat about trusting the
  index's copy; kernel ioctls that return metadata of many files in one call.

### Query front-ends (ADR-0013, proposed; `docs/research-query-frontends.md`)

The sources of the study are listed in its last section: SQLite's virtual table mechanism and
optimizer documentation, DuckDB's C API table functions, Apache DataFusion's `TableProvider`,
Polars' `register_io_source`, osquery's table and SDK documentation, Chroma's and Qdrant's
filtering documentation, CEL, and in Linux 6.12.112 the ftrace event filter and nftables' PIPAPO
set. Read on 2026-10-14.

### Disjunctions over index scans (ADR-0013, proposed)

- PostgreSQL documentation, "Combining Multiple Indexes" (current version, read on 2026-10-14).
  https://www.postgresql.org/docs/current/indexes-bitmap-scans.html
- MySQL 8.4 Reference Manual, "Index Merge Optimization" (read on 2026-10-14).
  https://dev.mysql.com/doc/refman/8.4/en/index-merge-optimization.html
- Oracle Database 18c SQL Tuning Guide, "Query Transformations" (OR expansion), and the Oracle
  optimizer team's article "Optimizer transformations: OR expansion".
  https://docs.oracle.com/en/database/oracle/oracle-database/18/tgsql/query-transformations.html
  https://blogs.oracle.com/optimizer/post/optimizer-transformations-or-expansion

  How databases answer OR with several index scans, and how OR expansion keeps a row from being
  returned twice. Checked on 2026-10-14: the PostgreSQL and MySQL pages read; for Oracle, the
  search results and summaries of the two pages, not the pages in full.

### syzkaller (security roadmap S3, journal 0109)

- syzkaller, https://github.com/google/syzkaller, main branch at `8fb0ae89890497b4` (2026-10-14):
  `docs/linux/setup_ubuntu-host_qemu-vm_x86-64-kernel.md`, `docs/linux/kernel_configs.md`,
  `docs/syscall_descriptions.md`, `sys/linux/filesystem.txt` (the `fs_options` types and
  `mount$tmpfs`, followed for the layer's mount), `tools/create-image.sh`.

  The fuzzer and its documentation, used as written; the layer's descriptions follow the existing
  filesystem descriptions.

### Copies to user space under a lock (journal 0105)

- Linux kernel, commit `a48b73eca4ce`, "btrfs: fix potential deadlock in the search ioctl"
  (2020), and the follow-up that probes at sub-page granularity (`fault_in_subpage_writeable()`,
  discussed on linux-kernel in 2021-2022); `search_ioctl()` and `copy_to_sk()` in
  `fs/btrfs/ioctl.c`, Linux 6.12.112.
  https://android-kvm.googlesource.com/linux/+/a48b73eca4ceb9b8a4b97f290a065335dbcd8a04
- `Documentation/admin-guide/sysctl/vm.rst`, `unprivileged_userfaultfd`, Linux 6.12.112.

  Precedent and reason for copying query results to user space only after `query_sem` is
  released. Checked on 2026-10-14: the btrfs source and the documentation read at the tag; the
  commit's description read in a mirror of the repository.

### SELinux (security roadmap S12, journal 0104)

- SELinux reference policy, release 2_20250213, `policy/modules/kernel/filesystem.te`
  (`fs_use_xattr overlay`, line 40).
  https://github.com/SELinuxProject/refpolicy/blob/RELEASE_2_20250213/policy/modules/kernel/filesystem.te
- SELinux test suite, `tests/overlay/` and `policy/test_overlayfs.te` (main branch, read on
  2026-10-14). https://github.com/SELinuxProject/selinux-testsuite

  The labelling rule of `vm/selinux/moobfs_layer.cil` follows the reference policy's rule for
  overlay; the test domain and file types of `vm/selinux/moobtest.te` follow the test suite's
  overlay policy. Also read: `security_fs_use()` (`security/selinux/ss/services.c`),
  `selinux_inode_listsecurity()` (`security/selinux/hooks.c`), `security_inode_listsecurity()`
  (`security/security.c`) and `ovl_xattr_get()` (`fs/overlayfs/xattrs.c`), Linux 6.12.112.

### Comparing two measurements (journal 0134)

- Bradley Efron. "Bootstrap Methods: Another Look at the Jackknife". The Annals of Statistics
  7(1), 1979, 1-26. https://doi.org/10.1214/aos/1176344552
- H. B. Mann, D. R. Whitney. "On a Test of Whether one of Two Random Variables is Stochastically
  Larger than the Other". The Annals of Mathematical Statistics 18(1), 1947, 50-60.
  https://doi.org/10.1214/aoms/1177730491
- Linux kernel documentation, "CPU Performance Scaling" (`Documentation/admin-guide/pm/cpufreq.rst`)
  and "intel_pstate CPU Performance Scaling Driver" (`Documentation/admin-guide/pm/intel_pstate.rst`):
  `scaling_governor`, `no_turbo`, `boost`.

  `bench/compare.py` (percentile bootstrap interval of the difference of medians; the U test with
  the normal approximation and tie correction, checked against SciPy's `mannwhitneyu` on three
  samples) and `bench/cpu-freq.sh`, implemented. Journal 0188 and
  `docs/g6-evaluation-protocol.md` reuse this method for any later G1 latency claim
  and add no source.

### Casefolded lower directories (issue #95, journal 0136)

- overlayfs, Linux v7.3-rc7: one casefold state for every layer, checked when a layer is added
  (`fs/overlayfs/params.c`, `ovl_dentry_casefolded()`) and on lookup for parent and child
  (`fs/overlayfs/namei.c`, "parent wrong casefold", "child wrong casefold").

  The rule `moobl_casefolded()` follows (refuse, do not propagate), implemented.

### Security roadmap (proposal)

- Wen Xu, Hyungon Moon, Sanidhya Kashyap, et al. "Fuzzing File Systems via Two-Dimensional Input
  Space Exploration" (Janus). IEEE S&P 2019, 818-834. https://doi.org/10.1109/SP.2019.00035
- Seulbae Kim, Meng Xu, Sanidhya Kashyap, et al. "Finding Semantic Bugs in File Systems with an
  Extensible Fuzzing Framework" (Hydra). ACM SOSP 2019, 147-161.
  https://doi.org/10.1145/3341301.3359662

  Precedents for item S3 of `docs/security-roadmap.md` (journal 0017).

## 3. Systems and kernel facilities

| Name | Reference | Used for |
| --- | --- | --- |
| overlayfs | https://docs.kernel.org/filesystems/overlayfs.html | model of the stacked layer, `override_creds`, the rule against touching the lower filesystem (ADR-0007) |
| eCryptfs | https://docs.kernel.org/filesystems/ecryptfs.html | model of a 1:1 stacked filesystem (ADR-0007) |
| eCryptfs create, mkdir, symlink and link error paths | [`fs/ecryptfs/inode.c` at v6.12.112](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/ecryptfs/inode.c?h=v6.12.112): `ecryptfs_do_create()` unlinks the lower file when the upper inode cannot be made; `ecryptfs_mkdir()`, `ecryptfs_symlink()` drop a negative upper dentry | the undo and the `d_drop()` after a failed upper inode in `layer/main.c` (R2-4, journal 0156) |
| Linux fault-injection stack filter and function tracing | [`lib/fault-inject.c`](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/lib/fault-inject.c?h=v6.12.112), [`Documentation/trace/ftrace.rst`](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Documentation/trace/ftrace.rst?h=v6.12.112), Linux v6.12.112, GPL-2.0 | Exact pinned sources consulted for the function-scoped fail-nth allocation and PID-filtered scan synchronization in the R2-6/R2-10 VM regressions (journal 0170); the issue 118 moved-scan regression reuses that synchronization technique. |
| Linux inode-cache lookup before allocation | [`fs/inode.c`, `iget5_locked()`, Linux v6.12.112](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/inode.c?h=v6.12.112), GPL-2.0 | Explains why the positive source inode in the hard-link path is reused rather than allocated; bounds the R2-4 negative evidence without adding a forced production failure hook (journal 0170). |
| backing_file helpers | [`fs/backing-file.c` at v6.12.112](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/backing-file.c?h=v6.12.112) | I/O delegation in `layer/main.c` |
| overlayfs `ovl_want_write()` | [`fs/overlayfs/util.c` at v6.12.112](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/overlayfs/util.c?h=v6.12.112), called from `ovl_create_object()` in `fs/overlayfs/dir.c` | write access on the lower mount around every change (`moobl_want_write()`, journal 0117) |
| Filesystem freezing, `mnt_want_write()`, idmapped mounts | [`fs/namespace.c` at v6.12.112](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/namespace.c?h=v6.12.112), `ext4_journal_check_start()` in `fs/ext4/ext4_jbd2.c`, https://docs.kernel.org/filesystems/idmappings.html, `fsfreeze(8)` and `X-mount.idmap` of `mount(8)` (util-linux) | the freeze and read-only lower tests and the idmapped-lower refusal (journal 0117) |
| FUSE and FUSE passthrough | https://docs.kernel.org/filesystems/fuse/index.html | the alternative rejected by ADR-0001 |
| xarray, rbtree | https://docs.kernel.org/core-api/xarray.html, https://docs.kernel.org/core-api/rbtree.html | the in-kernel index (`layer/index.c`) |
| iomap | https://docs.kernel.org/filesystems/iomap/index.html | the read-only M1 module (`kernel/main.c`) |
| dm-log-writes, dm-flakey | https://docs.kernel.org/admin-guide/device-mapper/log-writes.html, https://docs.kernel.org/admin-guide/device-mapper/dm-flakey.html | power-loss and I/O-error tests |
| Shrinker interface | `include/linux/shrinker.h` (`shrinker_alloc`, `shrinker_register`, `shrinker_free`), `mm/shrinker.c`, `Documentation/admin-guide/mm/shrinker_debugfs.rst`, Linux 6.12.112 | releases built domains under memory pressure (ADR-0012, implemented in journal 0101) |
| Memory-cgroup allocation flags | [`Documentation/core-api/memory-allocation.rst`](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Documentation/core-api/memory-allocation.rst?h=v6.12.112), `include/linux/gfp_types.h`, `mm/util.c` and `mm/vmalloc.c`, Linux 6.12.112, GPL-2.0 | `__GFP_ACCOUNT` guidance and the kvmalloc/vmalloc charge path investigated in journal 0180 |
| Memory-cgroup charge stays in the cgroup that hit the limit | [`mm/memcontrol.c` `try_charge_memcg()`](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/mm/memcontrol.c?h=v6.12.112) calls `try_to_free_mem_cgroup_pages()` on `mem_over_limit` and fails the charge when that reclaim does not make room; [`memory.max`](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Documentation/admin-guide/cgroup-v2.rst?h=v6.12.112) is that cgroup's hard limit. Linux 6.12.112, GPL-2.0 | Prior art for ADR-0021: a budget release reclaims only the builder's own domains, or the build returns `ENOMEM`. It does not take a sibling's domain. Checked against the v6.12.112 sources on 2026-10-25 |
| Kernel build-limit primitives | `include/linux/jiffies.h` (`time_after_eq`), `include/linux/uidgid.h` (`uid_eq`), `include/linux/timekeeping.h` (`ktime_get_ns`) and `include/linux/capability.h` (`capable`), exact Debian 6.12.111 build headers checked on the dedicated host, GPL-2.0 | Fixed-window admission and cooperative deadline in ADR-0019 and journal 0182; the algorithm is local to MoobFS, not claimed as a kernel-provided rate limiter |
| Device-mapper delay target | [Linux 6.12 `dm-delay` documentation](https://docs.kernel.org/6.12/admin-guide/device-mapper/delay.html), verified against `CONFIG_DM_DELAY=m` and the `dm-delay.ko.xz` file of the exact Debian 6.12.111 guest kernel | The six-argument table delays reads while leaving writes and flushes at zero delay in the issue-118 lower-I/O sensitivity probe (journal 0185); it emulates a delay, not a particular storage device. |
| Tracepoints | `Documentation/trace/tracepoints.rst`, `Documentation/trace/events.rst`, `samples/trace_events/` (the pattern for a module's own events), Linux 6.12.112 | the index's events (journal 0102) |
| `drop_caches` | `Documentation/admin-guide/sysctl/vm.rst` (`drop_caches`: writing 2 frees reclaimable slab objects through every shrinker), Linux 6.12.112 | how the suite asks the shrinker for everything (journal 0101) |
| `list_lru` | `include/linux/list_lru.h`, as used in `fs/dcache.c` and `fs/inode.c`, Linux 6.12.112 | considered for the least-recently-used order of built partitions (ADR-0012); not used, a walk of the domains was enough (journal 0101) |
| btrfs extent-map shrinker | `fs/btrfs/extent_map.c` (`btrfs_extent_map_shrinker_worker`), Linux 6.12.112 | precedent for a filesystem dropping a map of its own and rebuilding it on demand (ADR-0012) |
| Sequence counters | `include/linux/seqlock.h`; `rename_lock` in `fs/dcache.c`, Linux 6.12.112 | reading where a file is (its depth and domain directory) consistently against renames, as path lookup does (`where_is()` in `layer/index.c`, journal 0098); the same sample-then-read order for the rename generation a build records (`rename_gen()`, issue 110, journal 0174) |
| POSIX permission check | `acl_permission_check()` and `generic_permission()` in `fs/namei.c`, Linux 6.12.112 | the owner judged by the owner bits and a member of the group by the group bits, never by those of others: condition 1 of the homogeneity rule (journal 0116, finding F9) |
| Reader-writer semaphores | `rwsem_read_trylock()` and `rwsem_down_read_slowpath()` in `kernel/locking/rwsem.c`, Linux 6.12.112 | a reader queues behind a waiting writer, so one stalled reader of `query_sem` stops every query once a writer waits (journals 0105 and 0116) |
| FUSE request wait | `request_wait_answer()` in `fs/fuse/dev.c`, Linux 6.12.112 | a request the daemon has read is waited for without interruption: the stall of finding F10, and the daemon of `tests/fusestall.c` (journal 0116) |
| Path lookup flags | `LOOKUP_NO_XDEV`, `LOOKUP_NO_SYMLINKS` (`include/linux/namei.h`, `handle_mounts()` in `fs/namei.c`), the kernel side of `openat2(2)`'s `RESOLVE_NO_XDEV` and `RESOLVE_NO_SYMLINKS`, Linux 6.12.112 | the per-result check does not leave the mount nor follow links (journal 0116) |
| SQLite virtual-table collations | [`sqlite3_vtab_collation()`](https://www.sqlite.org/c3ref/vtab_collation.html); `allocateIndexInfo()` in `where.c` (SQLite 3.50.4 amalgamation) | a condition under a collation other than BINARY is not handed to the kernel; an ORDER BY with a different COLLATE never reaches `xBestIndex` (journal 0120) |
| overlayfs directory reads | `ovl_iterate()` in `fs/overlayfs/readdir.c`, Linux 6.12.112 | directory reads under the mounter's credentials (journal 0120) |
| fstests | https://git.kernel.org/pub/scm/fs/xfs/xfstests-dev.git, GPL-2.0, `v2026.09.22` | the `generic` `quick` group over the layer (`vm/fstests/`, journals 0074 and 0091); not vendored |
| KASAN, UBSAN, lockdep | https://docs.kernel.org/dev-tools/kasan.html, https://docs.kernel.org/dev-tools/ubsan.html, https://docs.kernel.org/locking/lockdep-design.html | the instrumented test kernel |
| KCSAN | https://docs.kernel.org/dev-tools/kcsan.html (`Documentation/dev-tools/kcsan.rst`, Linux 6.12.112) | the data-race runs (`vm/kcsan.config`); reading a report: plain against marked accesses, the top frame of each access, `data_race()` (journal 0115) |
| fanotify, inotify | https://man7.org/linux/man-pages/man7/fanotify.7.html | change-feed experiment (journal 0030); inotify follows changes in the user-space baseline (`bench/userspace/udx-watch.c`, journal 0092) |
| Landlock | https://docs.kernel.org/userspace-api/landlock.html | confinement experiment (journal 0030), ADR-0008 and ADR-0009 |
| idmapped mounts | https://docs.kernel.org/filesystems/idmappings.html | refused by the layer and tested |
| libmount (util-linux) | [`libmount/src/hook_mount.c`](https://github.com/util-linux/util-linux/blob/v2.41.2/libmount/src/hook_mount.c) (`hook_reconfigure_mount`, `configure_superblock`) and `libmount/src/context.c` (`mnt_context_apply_fstab`), v2.39.3 and v2.41.2 | what `mount -o remount` sends through the new mount API: every option of the mount's mountinfo line again (journal 0118) |
| NFS remount comparison | `nfs_compare_remount_data()` and `nfs_reconfigure()` in `fs/nfs/super.c`, Linux 6.12.112 | precedent for accepting an option repeated on remount with its current value and refusing a change (journal 0118) |
| SQLite | https://www.sqlite.org (public domain); [`sqlite3_busy_timeout()`](https://www.sqlite.org/c3ref/busy_timeout.html) and [`sqlite3_busy_handler()`](https://www.sqlite.org/c3ref/busy_handler.html), checked through Context7 `/websites/sqlite_docs` on 2026-10-31 | the benchmark baseline (`bench/sqlite-baseline.sh`, journal 0047), the WAL acceptance tests, the cost of a side index at write time (`bench/synccost.c`, journal 0088) and the user-space baseline of the index (`bench/userspace/`, journals 0092 and 0094; 3.46.1 on the benchmark host) |
| SQLite WAL checkpoints | [Write-Ahead Logging, "Checkpointing" and "Automatic Checkpoint"](https://www.sqlite.org/wal.html) and [`PRAGMA synchronous`](https://www.sqlite.org/pragma.html#pragma_synchronous), checked through Context7 `/websites/sqlite_docs` on 2026-11-22: the automatic checkpoint runs in the committing thread, so an occasional commit is much slower; the application can disable it and checkpoint from a separate thread, and with `synchronous=NORMAL` only the checkpoint syncs | the G5/G6 watcher's `synchronous=NORMAL`, `wal_autocheckpoint=0` and passive checkpoint thread (`bench/client/g5_retrieval.py`, journal 0314) |
| Be File System query engine (Haiku) | [`Query.cpp`](https://github.com/haiku/haiku/blob/master/src/add-ons/kernel/file_systems/bfs/Query.cpp), MIT | how BFS chooses an index (ADR-0009 C') |
| GUFI | https://github.com/mar-file-system/GUFI, BSD-3-Clause | per-permission-domain index model (ADR-0009) |
| YoloFS | https://yolofs.github.io/, https://github.com/YoloFS/YoloFS, GPL-2.0 | closest prior art (see §2) |
| Elasticsearch document-level security | [Elastic docs](https://www.elastic.co/docs/deploy-manage/users-roles/cluster-or-deployment-auth/controlling-access-at-document-field-level) | precedent for count leakage (ADR-0009); the current page states that restricted documents still count in the scoring statistics |
| LMDB, RocksDB, LevelDB | https://www.symas.com/mdb, https://rocksdb.org/, https://github.com/google/leveldb | engines weighed for a user-space index (ADR-0009) |

Review 0144 and correction 0149 also consult Linux 6.12.112's `fs/fcntl.c`
(GPL-2.0), `fs/overlayfs/file.c` (GPL-2.0-only)
(`ovl_real_fdget`, `ovl_change_flags`), `fs/backing-file.c`,
`fs/read_write.c` and `include/linux/fs.h` for synchronization of mutable
file flags and initialization of the lower synchronous I/O request. These are
the exact test-kernel sources, not a newer API substituted for the build.

Correction 0150 consults Linux 6.12.112's `fs/xattr.c` (GPL-2.0-only; `vfs_getxattr()` and
`__vfs_getxattr()`). A value read can return a negative error from permission,
security or the lower filesystem handler. `-ENODATA` means a name listed earlier
may have been removed; `-ERANGE` means the value exceeded the scan buffer.
Other failures must abort an index build or adoption.

## 4. Agent-memory clients analyzed

| Client | Repository | License | Analyzed |
| --- | --- | --- | --- |
| ai-memory | https://github.com/akitaonrails/ai-memory | MIT | source at `385b81e` and `88f8804` (`docs/research-ai-memory.md`, `docs/research-client-query-patterns.md`) |
| mem0 | https://github.com/mem0ai/mem0 | Apache-2.0 | query patterns at `b7ad69a` |
| Letta | https://github.com/letta-ai/letta | Apache-2.0 | V1 server, branch `archive` at `56ba9c2` |
| Letta Code | https://github.com/letta-ai/letta-code | Apache-2.0 | `271f119` |
| Graphiti | https://github.com/getzep/graphiti | Apache-2.0 | `964bb11` |
| LangGraph store | https://github.com/langchain-ai/langgraph | MIT | `799c2f0`; adapter and equality test against `InMemoryStore` with langgraph 1.2.15 and langgraph-checkpoint 4.3.0 from PyPI (`bench/client/langgraph_store.py`, journal 0089). Journal 0189 reuses those pins for the G1 host checks and for the mounted gate, which passed the same evening on the dedicated Debian host. |
| LangMem | https://github.com/langchain-ai/langmem | MIT | `48e3c11` |
| OpenAI Agents SDK sessions | https://github.com/openai/openai-agents-python | MIT | `125efa0` |

## 5. Public project metadata

Sources for the external-records section of both READMEs, checked on 2026-10-20
(journal 0167). These records describe release tracking and source discovery, not a
kernel review or a compatibility test.

| Source | Used for |
| --- | --- |
| [MoobFS on Anitya](https://release-monitoring.org/project/392843/) | Experimental pre-release tracking and the absence of a distribution package mapping. |
| [MoobFS on Open Hub](https://openhub.net/p/moobfs) | Public project metadata; code analysis is not complete. |
| [MoobFS candidate corpus on XERJ](https://hub.xerj.org/corpus/studiomoob--llmoobfs) | Selection of a source snapshot; license review is pending and the corpus is not installable yet. |
| [MoobFS experimental source snapshot on Zenodo](https://doi.org/10.5281/zenodo.23514721) | Citation metadata and the official version DOI badge for commit `02381fba`, archive version `0.4.1-experimental+git.02381fba` (journal 0168). |
| [TeleAI — Awesome Agent Memory](https://github.com/TeleAI-UAGI/Awesome-Agent-Memory/blob/749a08cfe25ad23dda05565d1a11b444608b7786/README.md) | Verified MoobFS entry under **Emerging projects**, described as experimental agent-memory storage; source for the discovery link in both READMEs (journal 0169, checked 2026-10-20). This listing is not a kernel review or a compatibility test. |
## Product-gap assessment sources (2026-10-20)

- Qdrant, [Filtering in Vector Search](https://qdrant.tech/documentation/search-patterns/vector-search-filtering/)
  and [Indexing](https://qdrant.tech/documentation/manage-data/indexing/).
  Official documentation consulted through the site and Context7
  `/websites/qdrant_tech`; unversioned documentation, accessed 2026-10-20.
  Used in journal 0164 for filtered vector-retrieval trade-offs, not as a selected
  dependency or a claim of inherited authorization. Thanks to its authors.

## Algorithm-fit assessment (2026-10-20, journal 0166)

Sources used to prioritize research in [research-algorithm-fit.md](research-algorithm-fit.md),
not adopted dependencies. That document records the inspected sections and limitations.
The existing entries above already credit 2Q, ARC and equality intersection.

- Linux 6.12.112: [`rbtree_augmented.h`](https://raw.githubusercontent.com/gregkh/linux/v6.12.112/include/linux/rbtree_augmented.h),
  [`shrinker.h`](https://raw.githubusercontent.com/gregkh/linux/v6.12.112/include/linux/shrinker.h),
  [`list_lru.h`](https://raw.githubusercontent.com/gregkh/linux/v6.12.112/include/linux/list_lru.h).
  Exact KASAN version; augmentation and reclaim contracts, read-only inspection.
- Yang et al., [S3-FIFO](https://www.cs.cmu.edu/~rvinayak/papers/s3-fifo-sosp-2023-fifo-queues-are-all-you-need-for-cache-eviction.pdf),
  SOSP 2023, DOI 10.1145/3600006.3613147. Candidate for domain eviction comparison.
- [SQLite FTS5 BM25](https://www.sqlite.org/fts5.html#the_bm25_function), official
  documentation accessed 2026-10-20, also via Context7 `/websites/sqlite_docs`.
  Lexical baseline; no runtime dependency/version selected.
- Cormack, Clarke and Buettcher, [Reciprocal Rank Fusion](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf),
  SIGIR 2009. Candidate user-space ranking fusion.
- Carbonell and Goldstein, [The Use of MMR](https://www.cs.cmu.edu/~jgc/publication/The_Use_MMR_Diversity_Based_LTMIR_1998.pdf),
  SIGIR 1998. Candidate client-side diversity reranking.
- Malkov and Yashunin, [HNSW](https://arxiv.org/abs/1603.09320), arXiv 1603.09320,
  revised 2018. Conditional approximate-vector candidate; introductory reading only.
- Lemire, Ssi-Yan-Kai and Kaser, [Roaring](https://arxiv.org/html/1603.06549v4),
  arXiv 1603.06549v4, 2018 revision. Conditional set-representation candidate.

Thanks to these authors and the maintainers of the underlying infrastructure.

## Not included

Works surveyed but not used in a decision (most of `docs/research-academic-survey.md` and the
originality matrix), and tools only planned (syzkaller, LTP, sqlite-vec, USearch). They stay in the
research documents. Two page ranges could not be confirmed and are omitted: Büttcher and Clarke
(FAST 2005) and the SC22 article number of GUFI.

## 6. Harness verdict regression (journal 0171)

- Linux man-pages [`wait(2)`](https://man7.org/linux/man-pages/man2/waitpid.2.html):
  child waiting and `WIFEXITED`/`WEXITSTATUS`, used by `tests/query.c` before
  printing its race2 summary.
- Linux man-pages [`ld.so(8)`](https://man7.org/linux/man-pages/man8/ld.so.8.html):
  `LD_PRELOAD` symbol interposition, used only in the disposable Linux container's
  `tests/test_harness_verdicts.py` to control ioctl replies and child exit status.
  It exercises the real fork/wait path without a module; it does not emulate
  the filesystem or prove query correctness. Thanks to the Linux man-pages maintainers.

## 7. Permission and independent-oracle regressions (journal 0172)

- Linux v6.12.112, [`fs/proc/base.c`](https://raw.githubusercontent.com/gregkh/linux/v6.12.112/fs/proc/base.c),
  GPL-2.0: exact `proc_fail_nth_write`/read handlers consulted for the child-owned
  control descriptor in the deferred unprivileged-fault candidate, preserved
  locally (journal 0172). It is not active coverage of this review batch.
- Existing specifications [spec-m2.md](spec-m2.md) §3/§8 and
  [spec-query-v2.md](spec-query-v2.md) §3/§4 define the expected fixture bytes,
  directory authorization and filtered results. `tests/permission-gaps.c` uses
  fixed expectations and lower-kernel access, without linking `common/attr.c`.

## 8. Domain renamed while a build waits to start (issue 110, journal 0174)

- Linux v6.12.112, `fs/namei.c` `vfs_rename()`, GPL-2.0: the filesystem's
  `->rename()` runs before `d_move()`/`d_exchange()` of the VFS dentries. The
  layer's rename hook therefore raises the generation after the lower rename
  and before its own dentries move, which is why the fix reads the domain's
  name from the lower dentry. Read in the source tree the KASAN harness builds.
- Linux v6.12.112, `include/linux/sched.h` (`TASK_KILLABLE`) and
  `fs/proc/array.c` (state letters), GPL-2.0: `mutex_lock_killable()` sleeps in
  `TASK_KILLABLE`, shown as `D` in `/proc/<pid>/stat`, which `tests/rootpath-race.c`
  uses to see the QUERY2 waiting; `/proc/<pid>/stack` and `wchan` gave no
  function names in the guest kernel.

## 9. G4 derived-index protocol (journal 0194, proposed)

- Linux v6.12.112, `fs/notify/notification.c` `fsnotify_insert_event()` and
  `fs/notify/inotify/inotify_user.c` (`max_queued_events`, default 16 384,
  read by `inotify_new_group()`), GPL-2.0: once a group's queue holds
  `max_events` events, one `IN_Q_OVERFLOW` event replaces further events. E8
  of protocol section 12 lowers the sysctl to cause that. Read from the
  stable tree at the tag, not built.
- [inotify(7)](https://man7.org/linux/man-pages/man7/inotify.7.html):
  overflow and the need for a rescan; with the fanotify entry above.
- Weinberger et al., [Feature Hashing for Large Scale Multitask
  Learning](https://arxiv.org/abs/0902.2206), ICML 2009. The stand-in model
  `hash64-v1` hashes tokens into a fixed number of signed components.
- [FIPS 180-4, Secure Hash Standard](https://csrc.nist.gov/pubs/fips/180-4/upd1/final),
  NIST 2015: SHA-256 as the content version, through Python's `hashlib`.
- Git, [racy-git](https://git-scm.com/docs/racy-git): why a stat comparison
  alone can miss a change made within one timestamp tick; reason the content
  version is a hash, not mtime and size.

## 10. Consumable path (ADR-0022, journal 0196)

- [OpenZFS](https://github.com/openzfs/zfs), CDDL: an out-of-tree Linux filesystem module
  distributed through DKMS (Debian's `zfs-dkms`), whose build checks a stated range of
  supported kernels. Precedent for the stage 2 shape of item C6; no code used.
- [DKMS](https://github.com/dkms-project/dkms), GPL-2.0: `dkms.conf`, including
  `BUILD_EXCLUSIVE_KERNEL`, for building a module against each installed kernel and refusing
  kernels outside a range. Proposed for C6; not used yet.
- Linux v6.12.112, `Documentation/admin-guide/module-signing.rst`, GPL-2.0: module signing,
  `CONFIG_MODULE_SIG_FORCE` and the constraints Secure Boot puts on an out-of-tree module.
  Basis of C6's signing criterion.
- [Debian official cloud images](https://cloud.debian.org/images/cloud/), trixie generic amd64
  image `20261021-2638`, checked against its `SHA512SUMS`: the clean system of
  `make install-test` (journal 0197). Configured through
  [cloud-init NoCloud](https://cloudinit.readthedocs.io/en/latest/reference/datasources/nocloud.html)
  served over HTTP.
- [Debian trixie-security package index](https://deb.debian.org/debian-security/dists/trixie-security/main/binary-amd64/Packages.xz):
  `apt-cache policy` inside the pinned `debian:trixie-slim` image reported
  `linux-image-6.12.113+deb13-amd64` and `linux-headers-6.12.113+deb13-amd64`
  at exact version `6.12.113-1` on 2026-10-26; the CI image pins that pair
  (journal 0203).
- systemd [`systemd.mount(5)`](https://www.freedesktop.org/software/systemd/man/latest/systemd.mount.html):
  `x-systemd.requires-mounts-for=` in `fstab`, `RequiresMountsFor=` and unit naming after the
  mount point, used by `docs/operations.md` section 4.
- FreeBSD [sysexits(3)](https://man.freebsd.org/cgi/man.cgi?query=sysexits&sektion=3), also
  shipped by glibc as `<sysexits.h>`: the exit codes 64, 65, 69, 75 and 77 of the `moobfs` tool
  (journal 0198), as the other tools already use 64 and 65. Defined in the tool, not included.
- Podman, [podman-run(1)](https://docs.podman.io/en/latest/markdown/podman-run.1.html): `--user`,
  `--uidmap`, `--userns=keep-id` and the `idmap` bind option, which needs rootful Podman and a
  filesystem that allows idmapped mounts. Used by `vm/container-test/guest.sh` (journal 0199).
- Docker, [docker run](https://docs.docker.com/reference/cli/docker/container/run/) `--user`
  and bind mounts, Debian's `docker.io` 26.1.5: the same recipe as Podman's.
- Linux v6.12.112, `fs/namespace.c` (`can_idmap_mount()`, which refuses a superblock whose type
  lacks `FS_ALLOW_IDMAP`) and `layer/index.c` `query2_target()` (domain from the dentry's depth,
  not the mount): why a bind of a domain directory answers `QUERY2` and an idmapped bind is
  refused (journal 0199).

## 11. G5 retrieval protocol (journal 0200)

- Wu, Wang, Yu, Zhang, Chang and Yu, [LongMemEval: Benchmarking Chat
  Assistants on Long-Term Interactive Memory](https://arxiv.org/abs/2410.10813),
  ICLR 2025; code [xiaowu0162/LongMemEval](https://github.com/xiaowu0162/LongMemEval)
  (MIT) and data
  [xiaowu0162/longmemeval-cleaned](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned)
  (MIT). The labeled questions of protocol section 13; fields as in the
  repository's README, read 2026-10-25.
- [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2),
  Apache-2.0, 384 dimensions, truncation at 256 word pieces (model card read
  2026-10-25); Reimers and Gurevych, [Sentence-BERT](https://arxiv.org/abs/1908.10084),
  EMNLP 2019. The vector branch; not yet downloaded.
- Järvelin and Kekäläinen, [Cumulated gain-based evaluation of IR
  techniques](https://doi.org/10.1145/582415.582418), ACM TOIS 2002. nDCG@10.
- SQLite FTS5 `bm25()` and reciprocal rank fusion are the entries of the
  algorithm-fit assessment above.

## 12. Python client library (ADR-0023, journal 0204)

- Python standard library: [`os` extended-attribute functions](https://docs.python.org/3/library/os.html#linux-extended-attributes)
  (`setxattr`, `listxattr`, `getxattr`, since 3.3), [`fcntl.ioctl`](https://docs.python.org/3/library/fcntl.html#fcntl.ioctl)
  and [`ctypes`](https://docs.python.org/3/library/ctypes.html). The UAPI mirror and the
  attribute calls; no third-party package.
- [PEP 621](https://peps.python.org/pep-0621/) (project metadata in `pyproject.toml`) and
  [PEP 639](https://peps.python.org/pep-0639/) (SPDX licence expression), with
  [setuptools](https://setuptools.pypa.io/) as the build backend, pinned by version and hash in
  `python/build-requirements.txt`.
- [GNU Lesser General Public License, version 2.1](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html),
  the licence of `python/` (text from Debian's `common-licenses`).
- `renameat2(2)` with `RENAME_NOREPLACE` (Linux 3.15, man-pages `rename(2)`): publishing
  without replacing an existing name.
- Considered, not used: [pyxattr](https://pypi.org/project/pyxattr/) and
  [xattr](https://pypi.org/project/xattr/) (C extensions for what `os` now offers) and
  [ctypeslib](https://github.com/trolldbois/ctypeslib) (ctypes generated from headers).

## 13. Security operations (journal 0205)

- OSTIF, [Security Best Practices Guide](https://github.com/ostif-org/best-practices-guide),
  chapters 1 to 7, read 2026-10-26 (sections on the reporting pipeline and response policies
  contributed by Least Authority). The checklist of `docs/security-operations.md` and roadmap
  item S22.
- E. Foudil and Y. Shafranovich, [RFC 9116: A File Format to Aid in Security Vulnerability
  Disclosure](https://www.rfc-editor.org/rfc/rfc9116), 2022. `site/.well-known/security.txt`:
  `Contact` and one `Expires` required, location at the domain root.
- disclose.io, [safe-harbor terms](https://github.com/disclose/dioterms/blob/master/terms/safe-harbor/en-US.md),
  CC0-1.0, read 2026-10-26. Adapted for the safe-harbor section of `SECURITY.md`.
- GitHub Docs, [Exporting a software bill of materials for your repository](https://docs.github.com/en/code-security/supply-chain-security/understanding-your-software-supply-chain/exporting-a-software-bill-of-materials-for-your-repository),
  read 2026-10-26: SPDX export of the dependency graph.
- `actions/upload-pages-artifact` v5.0.0, `action.yml` at
  `fc324d3547104276b827a68afc52ff2a11cc49c9`: files and directories starting with a dot are
  excluded unless `include-hidden-files` is `true` (`.git` and `.github` always are).
- [linux-cve-announce](https://lore.kernel.org/linux-cve-announce/), the
  [Debian security tracker for `linux`](https://security-tracker.debian.org/tracker/source-package/linux)
  and the [SQLite CVE page](https://www.sqlite.org/cves.html): the advisory sources of
  `docs/security-operations.md` §3.

## 14. MCP adapter (ADR-0024, journal 0208)

- [Model Context Protocol specification](https://modelcontextprotocol.io/specification) and the
  official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) 2.3.0 (`MCPServer`,
  the stdio transport, `Client` with `StdioServerParameters` for the tests), read through
  Context7 on 2026-10-27.
- The MCP project's reference [filesystem server](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem),
  which also confines its tools to allowed directories.

## 15. Branch updates and merges (journal 0217)

- Linux kernel documentation, [Rebasing and merging](https://docs.kernel.org/maintainer/rebasing-and-merging.html)
  (`Documentation/maintainer/rebasing-and-merging.rst`): rebase a private series before it is
  published, do not rewrite published history, and avoid merging the mainline into a topic
  branch without a reason.
- Git, [`git push --force-with-lease`](https://git-scm.com/docs/git-push#Documentation/git-push.txt---force-with-leaseltrefnamegt):
  the push is refused when the remote branch is no longer at the expected commit.

## 16. Search-only directories (ADR-0025, journal 0215)

- `may_lookup()` and `may_open()` in `fs/namei.c`, Linux 6.12.111
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/namei.c)): a path walk asks only
  `MAY_EXEC` of each directory, while opening a directory to list it is checked through
  `inode_permission()` with the access mode of the open, `MAY_READ` for a read. Knowing a name
  and learning it are separate permissions; the homogeneity rule and the per-result check now ask
  both of every directory on the way.
- plocate's `access_rx_cache.cpp` ([source](https://git.sesse.net/?p=plocate;a=blob;f=access_rx_cache.cpp)),
  read on 2026-10-27: a path from a database built as root is shown only when the caller passes
  `access(dir, R_OK | X_OK)` on every directory above it. Prior art for ADR-0025.
- `rename_lock` and `read_seqbegin()`/`read_seqretry()` (`include/linux/seqlock.h`, `fs/dcache.c`),
  already used by `where_is()`: the per-result check takes a positive answer only when no rename
  happened between its lookup and its walk of the parent directories.

## 17. Inode reuse and domain records (GHSA-756j-cgwq-gvwm, journal 0216)

- `generic_encode_ino32_fh()`, `fs/libfs.c`, Linux 6.12.112: an NFS file handle pairs the inode
  number with `i_generation` (`FILEID_INO32_GEN`), the model for `domain_fresh_for()`.
- `ovl_encode_real_fh()` (`fs/overlayfs/copy_up.c`) and `ovl_verify_fh()`
  (`fs/overlayfs/namei.c`), Linux 6.12.112: overlayfs origin and index records name a lower inode
  by its file handle, not its number.
- `exportfs_encode_fid()` in `fs/notify/fanotify/fanotify.c`, Linux 6.12.112: fanotify FIDs.
- Generation of a new inode, Linux 6.12.112: ext4 `__ext4_new_inode()` (`fs/ext4/ialloc.c`,
  random); XFS `xfs_iget_cache_miss()` (`fs/xfs/xfs_icache.c`, random on v5 without `ikeep`) and
  `xfs_inode_uninit()` (`fs/xfs/libxfs/xfs_inode_util.c`, bumped on free); btrfs
  `btrfs_create_new_inode()` (`fs/btrfs/inode.c`, the creating transaction).

## 18. Write credentials and CAP_FSETID (GHSA-6xf4-r246-92r6, journal 0218)

- `setattr_should_drop_suidgid()` and `setattr_should_drop_sgid()`, `fs/attr.c:63` and `:33`,
  Linux 6.12.111 ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/attr.c)): a regular
  file loses set-user-ID on a write unless the task has `CAP_FSETID` in the initial user
  namespace (`capable()`, `:75`); set-group-ID goes with group execute unconditionally, otherwise
  unless the task is in the group or has the capability for the inode (`in_group_or_capable()`,
  `:42`). The write credentials now carry the capability only when the writer has it, so this
  test on the lower decides as for the writer.
- `dentry_needs_remove_privs()`, `file_remove_privs_flags()` and `file_modified()`,
  `fs/inode.c:2140`, `:2172` and `:2330`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/inode.c)): `IS_NOSEC()` returns
  before any check (`:2147`, `:2179`), and `inode_has_no_xattr()` (`include/linux/fs.h:3742`)
  sets `S_NOSEC` after a check that removed nothing on an `SB_NOSEC` superblock (`:2194`). ext4
  reaches them from `ext4_write_checks()` through `file_modified()` (`fs/ext4/file.c:279`). Why
  the layer's own call cannot be relied on for a mode changed behind it.
- `backing_file_write_iter()`, `fs/backing-file.c:212`
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/backing-file.c)): the lower write
  runs under `override_creds(ctx->cred)` (`:239`) and `vfs_iter_write()` (`:243`), so the lower's
  capability tests see the credentials the layer passes.
- `ns_capable_noaudit()` and `capable()`, `kernel/capability.c:399` and `:434`
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/kernel/capability.c)): the same test
  on `init_user_ns`, the first without an audit record; used to decide whether the writer keeps
  the capability.
- `ovl_setup_cred_for_create()`, `fs/overlayfs/dir.c:556`
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/overlayfs/dir.c)): overlayfs
  prepares per-operation credentials from the mounter's (`prepare_creds()`, `:562`) and adjusts
  them for what the lower will decide; the model of the layer's write credentials (F4).

## 19. Prior art and Landlock, second search (journal 0220)

Read on 2026-10-27 and 2026-10-28 for the update of `docs/research-originality.md` (§10) and
question 21 of `docs/faq.md`. Licenses as stated by each repository.

- Shawn Wanxiang Zhong et al., YoloFS, ACM SOSP 2026
  ([arXiv 2604.13536v5](https://arxiv.org/abs/2604.13536)), already listed in §2: now read; no
  attributes, index or query, per-path access rules.
- [KiwiFS](https://github.com/kiwifs/kiwifs) (BSL-1.1): a user-space knowledge filesystem with a
  rebuildable metadata index and queries; the closest service in function.
- [OpenViking](https://github.com/volcengine/OpenViking) (AGPL-3.0), `docs/en/concepts/15-acl.md`:
  retrieval filtered by the caller's application identity; the closest service in authorization.
- Shi, Mei et al., "From Commands to Prompts: LLM-based Semantic File System for AIOS"
  (LSFS), ICLR 2025 ([arXiv 2410.11843](https://arxiv.org/abs/2410.11843)): agent file operations
  with keyword retrieval in user space.
- [RAGFS ADR-012](https://github.com/gianlucamazza/ragfs/blob/main/docs/adr/012-native-filesystem-vs-semantic-volume.md):
  a FUSE project's recorded rejection of a kernel driver.
- `searchfs()` in Apple's [HFS sources](https://github.com/apple-oss-distributions/hfs)
  (`core/hfs_search.c`, APSL): a kernel metadata query that checks the caller per result.
- `BTRFS_IOC_TREE_SEARCH_V2`, `fs/btrfs/ioctl.c`
  ([v6.12.112](https://github.com/gregkh/linux/blob/v6.12.112/fs/btrfs/ioctl.c)): a privileged
  search of filesystem trees by key.
- [Landlock documentation](https://docs.kernel.org/userspace-api/landlock.html) (warning on
  actions it cannot restrict yet, among them `stat` and xattr calls) and
  [landlock-lsm/linux issue 11](https://github.com/landlock-lsm/linux/issues/11), "File metadata
  control", which tracks the patch series for a metadata access right; `security/landlock/fs.c`
  of Linux 7.3 registers no `inode_permission` or xattr hook. Why a query under Landlock follows
  `getxattr`, and what the layer should honor when that right lands (journal 0220).

## 20. Lookup errnos, getattr, flush and build checks (issue #119 M4 and M8, journal 0221)

Read on 2026-10-28 in the upstream 6.12.112 tree the KASAN kernel is built from, unless stated.

- `Documentation/filesystems/vfs.rst`, `lookup`: an error only on a real error, since a negative
  dentry is what lets `create(2)` and `mkdir(2)` proceed; a name that exists but cannot be
  represented is such an error.
- `ovl_lookup_single()`, `fs/overlayfs/namei.c:249`, and `ovl_dentry_weird()`,
  `fs/overlayfs/util.c:201`: a lower object overlayfs does not support (automount, hashed or
  compared names) fails the lookup with `EREMOTE`, without a log line. The same function in
  Linux 7.3 ([source](https://github.com/torvalds/linux/blob/master/fs/overlayfs/namei.c),
  `:254` and `:269`): "parent wrong casefold" is `ESTALE`, "child wrong casefold" is `EREMOTE`,
  both with `pr_warn_ratelimited()`. The errnos the layer now returns; the log line, once.
- `ovl_mount_dir_check()`, `fs/overlayfs/params.c:307`: overlayfs 6.12 refuses any layer whose
  superblock has an encoding (`sb_has_encoding()`); not followed, as Linux 7.3 relaxed it to one
  casefold state per layer (§ "Casefolded lower directories" above) and the layer serves the
  ordinary directories of such a filesystem.
- `fs/namei.c:1586` (`handle_mounts()` with `LOOKUP_NO_XDEV`, `openat2(RESOLVE_NO_XDEV)`): a
  lookup that may not cross into another filesystem fails with `EXDEV`; the errno the layer keeps
  for a btrfs subvolume.
- `vfs_getattr()` and `vfs_getattr_nosec()`, `fs/stat.c:196` and `:136`; `ovl_do_getattr()`,
  `fs/overlayfs/overlayfs.h:421`; `ecryptfs_do_getattr()`, `fs/ecryptfs/inode.c:1011`: the lower
  security hook unless the call carries `AT_GETATTR_NOSEC`, which `vfs_getattr_nosec()` adds to
  every `->getattr` call (`:166`).
- `ovl_flush()`, `fs/overlayfs/file.c:582`, with `ovl_override_creds()`; `ecryptfs_flush()`,
  `fs/ecryptfs/file.c:309`, without.
- `vfs_fileattr_set()`, `fs/ioctl.c:668`, which takes `inode_lock()` on the inode it is given
  (`:681`); `ecryptfs_fileattr_set()`, `fs/ecryptfs/inode.c:1132`, and `ovl_real_fileattr_set()`,
  `fs/overlayfs/inode.c:640`, which call it on the lower dentry as the layer does.
- `include/linux/backing-file.h:22` (`const struct file *user_file` in 6.12.112) and the
  stable series that changed it,
  "[PATCH v3 stable/linux-6.12.y 2/3] lsm: add backing_file LSM hooks"
  ([LKML](https://lkml.iu.edu/2606.3/07613.html)); the v6.12 tag takes `const struct path *`
  ([source](https://github.com/torvalds/linux/blob/v6.12/include/linux/backing-file.h)).
  `static_assert()` and `__same_type()`, `include/linux/build_bug.h` and
  `include/linux/compiler.h`.
- `path_noexec()`, `fs/exec.c:112`, used by `do_open_execat()` (`:912`), `do_mmap()`
  (`mm/mmap.c:417`) and `do_faccessat()` (`fs/open.c:503`); `may_open_dev()`, `fs/namei.c:3385`;
  `SB_I_NOEXEC | SB_I_NODEV` set by binfmt_misc (`fs/binfmt_misc.c:990`) and pidfs
  (`fs/pidfs.c:404`).
- `pr_info_once()` and `pr_warn_once()`, `include/linux/printk.h`: a message a caller can cause
  at will is logged once per module load; each occurrence stays visible through the errno and the
  index's tracepoints (`moobfs_index_incomplete`, `moobfs_domain_build`, journal 0102).

## 21. Term padding, the index's privilege test and extended ACLs (ADR-0026, journal 0222)

All in the Linux 6.12.112 tree used by the KASAN build
([source](https://github.com/gregkh/linux/tree/v6.12.112)).

- `Documentation/userspace-api/ioctl/ioctl-number.rst:173-177`: magic `'M'` registered by
  `linux/soundcard.h` (all numbers), `mtd/mtd-abi.h` 01–16, `megaraid_sas.h` 01–03 and
  `fsl-diu-fb.h` 00–0F; why the magic is shared, and kept (ADR-0026 decision 1).
- `ns_capable_common()`, `ns_capable_noaudit()` and `capable()`, `kernel/capability.c:351`,
  `:399` and `:434`: the same test on the initial user namespace, `PF_SUPERPRIV` set on a grant,
  the first without an audit record on denial (`CAP_OPT_NOAUDIT`).
- `kallsyms_show_value()`, `kernel/ksyms_common.c:28`, and `cap_vm_enough_memory()`,
  `security/commoncap.c:1401`: the kernel's unaudited tests of a privilege that only widens what
  an ordinary caller gets; the precedent of `moobl_index_admin()`.
- `posix_acl_equiv_mode()`, `fs/posix_acl.c:313`: 0 when an ACL is only the three entries the
  mode bits express, 1 with a named or mask entry, `-EINVAL` for an unknown tag; its bits are
  compared with `i_mode` by the new `ext_acl()` and by `tools/ext-acl.h` and the Python scan.
- `posix_acl_permission()`, `fs/posix_acl.c:382`, and `acl_permission_check()`,
  `fs/namei.c:350`: for anyone but the owner, an inode with an ACL and group bits is judged by
  the ACL's entries, not the bits; why a minimal ACL that differs from the bits is extended.
- `posix_acl_update_mode()`, `fs/posix_acl.c:713`, called by `ext4_set_acl()`
  (`fs/ext4/acl.c:252`): an ACL equivalent to the mode is dropped on a write through the VFS, so
  a stored minimal ACL comes only from outside it.
- `struct posix_acl_xattr_header` and `struct posix_acl_xattr_entry`,
  `include/uapi/linux/posix_acl_xattr.h:29-37`, and the tags of `include/uapi/linux/posix_acl.h`:
  the form `getxattr("system.posix_acl_access")` returns, parsed by the user-space mirrors.
- e2fsprogs 1.47.2 `debugfs` (`ea_set -f`, `ea_list`; [debugfs(8)](https://man7.org/linux/man-pages/man8/debugfs.8.html)),
  which converts `system.posix_acl_access` into ext4's on-disk form: plants the minimal ACLs of
  the `minacl` suite step on an unmounted filesystem.

## 22. Index lock on instantiation and eviction (issue #117, journal 0223)

- `iget5_locked()`, `inode_insert5()`, `ilookup5_nowait()` and `iput()`, `fs/inode.c:1328`,
  `:1255`, `:1553` and `:1889`, Linux 6.12.112
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/fs/inode.c)): the insertion of a new
  inode (`:1263`) and the lookup (`:1559`) both run under `inode_hash_lock`; the final reference
  is dropped by `atomic_dec_and_lock()` (`:1895`). The ordering behind the lockless test on
  instantiation, and why a link stored by a reference holder is visible at eviction.
- `xa_load()`, `lib/xarray.c:1466`
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/lib/xarray.c)), and
  `Documentation/core-api/xarray.rst` ("The XArray uses RCU and an internal spinlock",
  "Takes RCU read lock: xa_load()"), same tree: a lookup in any context without the user's lock;
  the layer only tests its result for `NULL`.
- `Documentation/atomic_t.txt:169` (value-returning RMW operations are fully ordered) and
  `Documentation/memory-barriers.txt:474` and `:489` (ACQUIRE and RELEASE operations, among them
  LOCK and UNLOCK), same tree: the two orderings the argument uses.
- `ecryptfs_evict_inode()`, `fs/ecryptfs/super.c:119`; `ovl_destroy_inode()`,
  `fs/overlayfs/super.c:177`; `ovl_lookup_inode()`, `fs/overlayfs/inode.c:1102`, same tree
  ([source](https://github.com/gregkh/linux/tree/v6.12.112/fs)): two stacked filesystems that take
  no filesystem-wide lock on eviction, and overlayfs finding its inodes by key with `ilookup5()`
  instead of keeping pointers to them, the model of the proposal not taken in journal 0223.

## 23. Passthrough gaps of issue #115 (journal 0224)

Read on 2026-10-28 in the Linux 6.12.112 tree the KASAN harness builds
([source](https://github.com/gregkh/linux/tree/v6.12.112)).

- `ovl_fadvise()`, `fs/overlayfs/file.c:462`: overlayfs forwards `vfs_fadvise()` to the real
  file; the model of `moobl_fadvise()`. `vfs_fadvise()`, `mm/fadvise.c:180`, exported at `:187`.
  `ksys_readahead()`, `mm/readahead.c:677`, ends in `vfs_fadvise(..., POSIX_FADV_WILLNEED)`
  (`:694`), so `readahead(2)` follows the same hook; `cachestat(2)`, `mm/filemap.c:4462`, reads
  the descriptor's own `f_mapping` (`:4501`) and has no hook.
- `ovl_getattr()`, `fs/overlayfs/inode.c:156`: overlayfs starts from the real file's kstat
  (`:173`) and overwrites what the overlay owns; `struct kstat`, `include/linux/stat.h`, for the
  `dio_*`, `subvol` and `atomic_write_*` fields; `vfs_getattr_nosec()`, `fs/stat.c:136`, which
  sets `STATX_ATTR_DAX` in `attributes_mask` itself (`:159`, `:162`).
- `iput_final()`, `fs/inode.c:1837`, calls `->drop_inode` under `i_lock` (`:1846`);
  `generic_drop_inode()`, `include/linux/fs.h:3188`. overlayfs (`fs/overlayfs/super.c:265`) and
  FUSE (`fs/fuse/inode.c:1192`) use `generic_delete_inode`; ecryptfs (`ecryptfs_sops`,
  `fs/ecryptfs/super.c:177`) keeps the default.
- `OVL_SETFL_MASK` and `ovl_change_flags()`, `fs/overlayfs/file.c:62`; `ovl_open_realfile()`
  drops `O_NOATIME` when the mounter does not own the real inode (`:49`). `SETFL_MASK` and the
  `O_NOATIME` ownership check of `setfl()`, `fs/fcntl.c:37` and `:51`.

## 24. Paths on directory descriptors in the MCP server (GHSA-4gr9-rvgr-44qj, journal 0227)

- `may_open()` and `do_open()`, `fs/namei.c:3391` and `:3793`, Linux 6.12.111
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/namei.c)): without
  `LOOKUP_FOLLOW` the last component is not followed; a link then fails with `ENOTDIR` when
  `O_DIRECTORY` asks for a directory (`:3820`) and with `ELOOP` otherwise (`:3402`). The errors
  the walk of `moobfs.mcp` turns into refusals.
- `do_renameat2()`, `fs/namei.c:5119`, same tree: `RENAME_EXCHANGE` swaps two names atomically;
  the test uses it to swap a directory of the path and a link while the agent works.
- `fifo_open()`, `fs/pipe.c:1107`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/pipe.c)): a read-only open of a
  FIFO without a writer waits for one (`wait_for_partner()`, `:1162`) unless `O_NONBLOCK` is set
  (`:1157`). Why `read` opens with `O_NONBLOCK`.
- `task_cap()`, `fs/proc/array.c:311`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/proc/array.c)): the `CapEff` line
  (`:328`) that `check_identity()` reads.
- `build_open_flags()`, `fs/open.c:1221`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/open.c)): `openat2()`'s
  `RESOLVE_NO_SYMLINKS` and `RESOLVE_BENEATH` (`:1331`, `:1333`), the one-call form of the same
  walk, not taken because Python's `os` module does not offer `openat2()`.
- Python's `os` module, [paths relative to directory descriptors](https://docs.python.org/3/library/os.html#dir-fd):
  `dir_fd` on `open`, `mkdir`, `stat`, `rename` and `unlink`, which the walk and `publish()` use.

## 25. Namespace labels of batched LangGraph operations (GHSA-3wx4-fh9w-2v66, journal 0227)

- `langgraph/store/base/__init__.py` of `langgraph-checkpoint` 4.3.0
  ([PyPI](https://pypi.org/project/langgraph-checkpoint/4.3.0/)): `_validate_namespace_labels()`
  (line 1325) is the rule (strings, not empty, no period); `BaseStore.put()` (`:866`) and the
  other public methods apply it before batching, and `validate_op_namespace()` (`:1342`) asks
  stores that serialize namespaces to apply it to every operation they execute. The store's
  check repeats that rule.
- The same file in `langgraph-checkpoint` 4.1.0 and 4.2.0 has no `validate_op_namespace()`, and
  `langgraph` 1.2.0, the extra's minimum, requires `langgraph-checkpoint>=4.1.0,<5.0.0`
  ([PyPI JSON](https://pypi.org/pypi/langgraph/1.2.0/json)); why the store does not call it.
- Python's [`urllib.parse.quote()`](https://docs.python.org/3/library/urllib.parse.html#urllib.parse.quote)
  never quotes `.` (an unreserved character), so `_enc()` leaves `.` and `..` as directory names.

## 26. Fair shares of the index budget (ADR-0027, journal 0228)

- `effective_protection()`, `mm/page_counter.c:335`, Linux 6.12.112 (the tree the KASAN harness
  builds; [source](https://github.com/gregkh/linux/blob/v6.12.112/mm/page_counter.c)): memcg's
  `memory.low` protection is `min(usage, setting)`, reclaim takes only usage above it, and
  protection a group does not use stays available to its siblings ("work-conserving"). ADR-0027
  applies the same rule with an equal setting per uid and a build's release in place of reclaim.
- D. Bertsekas and R. Gallager, *Data Networks*, 2nd ed., Prentice Hall, 1992, §6.5.2 (max-min
  fairness): no user's allocation grows at the expense of a user with a smaller or equal one.
- A. Cidon, D. Rushton, S. M. Rumble and R. Stutsman, "Memshare: a Dynamic Multi-tenant
  Key-value Cache", USENIX ATC 2017
  ([paper](https://www.usenix.org/conference/atc17/technical-sessions/presentation/cidon)):
  memory a tenant does not need is given to others and taken back on demand.
- Q. Pu, H. Li, M. Zaharia, A. Ghodsi and I. Stoica, "FairRide: Near-Optimal, Fair Cache
  Sharing", NSDI 2016 ([paper](https://www.usenix.org/conference/nsdi16/technical-sessions/presentation/pu)):
  the isolation guarantee of a shared cache. Both evict per item; the index releases whole
  domains, so ADR-0027's guarantee is per domain.

## 27. DKMS, Debian packages and module signing (ADR-0028, journal 0229)

- `dkms` 3.2.2-1~deb13u1 (Debian 13; [upstream](https://github.com/dkms-project/dkms)):
  `read_conf()` in `/usr/sbin/dkms` (line 815) sets `build_exclude` when `uname -r` does not match
  `BUILD_EXCLUSIVE_KERNEL`, and the build exits 77 before any header is looked for;
  `/usr/lib/dkms/common.postinst` (line 248) treats 77 as "not built". `prepare_mok()` (line 1185)
  signs with `/var/lib/dkms/mok.key` and `mok.pub` and generates the pair once when missing.
- `dh_dkms` from `dh-dkms` 3.2.2 and `debhelper` 13.24.2: installs `debian/<package>.dkms` as
  `dkms.conf`, replaces `#MODULE_VERSION#` (`-V`), and adds the `postinst-dkms` and `prerm-dkms`
  autoscripts of `/usr/share/debhelper/autoscripts/`.
- `Documentation/admin-guide/module-signing.rst`, Linux 6.12: signature verification of modules,
  `CONFIG_MODULE_SIG`, and the refusal (`EKEYREJECTED`, "Key was rejected by service") of a module
  whose signature is missing or made by a key the kernel does not trust under enforcement.
- `Documentation/admin-guide/LSM/lockdown.rst` (kernel_lockdown(7)), Linux 6.12: the integrity
  mode, which a Debian kernel enables when it boots under UEFI Secure Boot, requires signed
  modules.
- shim 16.1 (`shim-signed` 1.51~1+deb13u1; [upstream](https://github.com/rhboot/shim)): MOK
  enrolment through `mokutil --import` and MokManager; enrolled keys live in the `MokList`
  variable with owner `SHIM_LOCK_GUID` 605dab50-e046-4300-abb6-3dd810dd8b23, and are passed to
  the kernel's machine keyring.
- `virt-fw-vars` from `python3-virt-firmware` 24.11-2
  ([upstream](https://gitlab.com/kraxel/virt-firmware)): `--add-mok GUID FILE` adds a certificate
  to the `MokList` of an edk2 variable store; how `make package-test` enrols the guest's key
  without MokManager's console.
- OVMF 2025.02-8+deb13u1 (`ovmf`): `OVMF_CODE_4M.secboot.fd` with `OVMF_VARS_4M.ms.fd`, the
  variable store with the Microsoft keys enrolled, which accept Debian's signed shim.

## 28. The moobfs CLI without the mount record (issue #167, journal 0230)

- `find_mount_point()`, `src/find-mount-point.c`, GNU coreutils v9.5
  ([source](https://github.com/coreutils/coreutils/blob/v9.5/src/find-mount-point.c), GPL-3.0):
  the mount point of a file is found without the mount table by walking up `..` while `st_dev`
  stays the same; `moobfs info` does the same on the real path when `/proc/self/mountinfo`
  cannot be read.
- [Landlock documentation](https://docs.kernel.org/userspace-api/landlock.html), already listed
  in §19: `stat` is among the actions Landlock cannot restrict yet, and
  `LANDLOCK_ACCESS_FS_IOCTL_DEV` (ABI 5) covers ioctls on device files only; `statfs` was seen
  to work under the sandbox of `tests/landlock_run.c` (journal 0230). A sandbox that may list a
  domain directory can therefore still recognise the layer and issue `QUERY2` on it.

## 29. The scan fallback walked by directory descriptor (journal 0231)

- `may_open()` and `do_open()`, `fs/namei.c:3391` and `:3793`, Linux 6.12.112 (the tree the
  KASAN harness builds; [source](https://github.com/gregkh/linux/blob/v6.12.112/fs/namei.c)): the
  same `O_NOFOLLOW` behaviour as §24, `ELOOP` for a link (`:3403`) and `ENOTDIR` with
  `O_DIRECTORY`; the errors on which the walk leaves an entry out.
- `xattr_permission()`, `fs/xattr.c:113`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/fs/xattr.c)): reading a `user.`
  attribute needs `MAY_READ` on the inode (`inode_permission()`, `:155`, from `vfs_getxattr()`
  at `:434`). So an entry the caller cannot open for reading had no readable typed attribute in
  the walk by path either, and opening every entry before reading it leaves the answers as
  they were.
- `do_faccessat()`, `fs/open.c:465`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/fs/open.c)): `faccessat(fd, ".",
  ..., AT_EACCESS)` checks the opened domain directory itself, in place of its path.
- `fifo_open()`, `fs/pipe.c:1107`, same tree: why entries are opened with `O_NONBLOCK` (§24).
- Python's [`os.scandir()`](https://docs.python.org/3/library/os.html#os.scandir), which takes
  a directory descriptor since 3.7 (entries then carry names only, and `DirEntry.is_dir()` and
  `is_file()` with `follow_symlinks=False` use the directory's descriptor), and the `dir_fd`
  parameters of `os.open` and `os.access` ([paths relative to directory descriptors](https://docs.python.org/3/library/os.html#dir-fd)).

## 30. moobfs-check and moobfs-index walked by directory descriptor (journal 0232)

- glibc's `nftw()`, `io/ftw.c` at glibc 2.41 (the C library of the dedicated host, Debian
  `2.41-12+deb13u4`; [source](https://sourceware.org/git/?p=glibc.git;a=blob;f=io/ftw.c;hb=refs/tags/glibc-2.41)):
  what the new walk keeps for a tree that does not change. The trailing slashes of the root are
  stripped before the first `lstat` (`:660`), so a link written `link/` is reported as `FTW_SL`;
  an entry that cannot be stat'ed for `EACCES` or `ENOENT` is `FTW_NS`, another error stops the
  walk (`:428`); with `FTW_MOUNT` an entry on another device is skipped, not reported (`:461`); a
  directory that cannot be opened for `EACCES` is `FTW_DNR` before any `FTW_D` (`:501`); and a
  child's path is the parent's with one `/` (`:541`). Its subdirectories are opened by the full
  path, which is where a directory swapped for a link is followed.
- `fgetxattr` and `flistxattr`, `fs/xattr.c:809` and `:883`, Linux 6.12.112
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/fs/xattr.c)): they take the file
  with `CLASS(fd)`, which is `fdget()`, and `fdget()` refuses an `O_PATH` file
  (`__fget_light(fd, FMODE_PATH)`, `fs/file.c:1135`), hence `EBADF`. `xattr_permission()`
  (`fs/xattr.c:147`) answers `ENODATA` for a `user.` attribute of a FIFO, socket or device, so
  such entries carry no typed attribute.
- `proc_fd_permission()` and `proc_fd_link()`, `fs/proc/fd.c:331` and `:175`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/fs/proc/fd.c)): `/proc/self/fd/N`
  resolves to the open file's own path (a magic link, no lookup of the names above it), and the
  process may always reach its own descriptors, also after `setuid()` (checked on the dedicated
  host: `getxattr` on `/proc/self/fd/N` after dropping from root to uid 1001 answered
  `ENODATA`, not `EACCES`). The walk reads an `O_PATH` entry's attributes this way.
- [`renameat2(2)`](https://man7.org/linux/man-pages/man2/rename.2.html) with `RENAME_EXCHANGE`:
  the atomic exchange of a directory and a symbolic link that `hostile swap` runs against the
  tools, as the Python tests of journals 0227 and 0231 do.
- The same `O_NOFOLLOW`, `ELOOP` and `ENOTDIR` behaviour of `do_open()` and `may_open()` as §29,
  and `O_NONBLOCK` for a FIFO swapped in (`fifo_open()`, §24).
## 31. Splice and sendfile in the set-user-ID check (issue #168, journal 0233)

- `do_sendfile()`, `fs/read_write.c:1315`, Linux 6.12.111 (the Debian kernel of `make vm-test`;
  [source](https://github.com/gregkh/linux/blob/v6.12.111/fs/read_write.c)): when the output is
  not a pipe, `sendfile(2)` calls `do_splice_direct()` (`:1388`), which reaches the output file's
  `->splice_write` through `direct_splice_actor()` and `do_splice_from()` (`fs/splice.c:1160` and
  `:939`, same tree; [source](https://github.com/gregkh/linux/blob/v6.12.111/fs/splice.c)).
  `splice(2)` from a pipe to a file reaches the same `do_splice_from()` from `do_splice()`
  (`:1308`, `:1357`). So both exercise `moobl_splice_write()`, which `write(2)` and
  `copy_file_range(2)` do not.
- `backing_file_splice_write()`, `fs/backing-file.c:298`, same tree
  ([source](https://github.com/gregkh/linux/blob/v6.12.111/fs/backing-file.c)): calls
  `file_remove_privs()` on the layer's file (`:312`), then writes to the lower file under the
  credentials the layer passes (`override_creds()`, `:316`); the lower's own removal of
  set-user-ID then runs under those credentials, which is what journal 0218 changed.
## 32. Lowers without inode generations and `EXT4_IOC_SETVERSION` (issue #168, journal 0234)

- `ext4_ioctl()`, `fs/ext4/ioctl.c:1250` to `:1295`, Linux 6.12.112 (the tree the KASAN harness
  builds; [source](https://github.com/gregkh/linux/blob/v6.12.112/fs/ext4/ioctl.c)):
  `EXT4_IOC_GETVERSION` returns `i_generation` to any caller with an open descriptor;
  `EXT4_IOC_SETVERSION` and `EXT4_IOC_SETVERSION_OLD` (= `FS_IOC_SETVERSION`,
  `include/uapi/linux/fs.h:226`; numbers in `include/uapi/linux/ext4.h:13` to `:16`) set it
  after `inode_owner_or_capable()` and return `ENOTTY` when the filesystem has `metadata_csum`
  (`:1263`).
- `inode_init_always_gfp()`, `fs/inode.c:184`, same tree: every new VFS inode starts with
  `i_generation` 0; `fs/nfs/inode.c` never assigns it.
- `fuse_iget()`, `fs/fuse/inode.c:500`, same tree: the generation is the one the FUSE server sent.
- `__shmem_get_inode()`, `mm/shmem.c:2898`, same tree: tmpfs gives a new inode a random
  generation (`get_random_u32()`), as ext4 does (§17).
## 33. The remaining S9 limits (ADR-0029, journal 0235)

All in Linux 6.12.112, the tree the KASAN harness builds
([source](https://github.com/gregkh/linux/tree/v6.12.112)); the Debian guest of `make vm-test`
runs 6.12.111.

- `try_charge_memcg()`, `mm/memcontrol.c:2169`
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/mm/memcontrol.c)): a charge over
  `memory.max` reclaims, calls the cgroup's OOM killer through `mem_cgroup_oom()` (`:1617`), and
  returns `-ENOMEM` when that kills nothing. `tests/memcg-query.c` (`hold`, `build`) relies on
  it: with `oom_score_adj` at −1000 the cap is seen as `ENOMEM`.
- `out_of_memory()`, `mm/oom_kill.c:1113`, and its "no killable processes" branch (`:1166`),
  which panics only for a global OOM; `oom_badness()` (`:203`), which scores a process by its
  RSS, swap entries and page tables, not by kernel memory its open files pin
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/mm/oom_kill.c)).
- `kmalloc_gfp_adjust()` and `__kvmalloc_node_noprof()`, `mm/util.c:611` and `:650`
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/mm/util.c)): a contiguous attempt
  with `__GFP_NORETRY | __GFP_NOWARN`, then `vmalloc` with the caller's flags; why the
  1,114,112-byte retained buffer takes about 2 MiB when contiguous memory is free.
- `too_many_pipe_buffers_soft()` and `pipe_user_pages_soft`, `fs/pipe.c:771` and `:60`
  ([source](https://github.com/gregkh/linux/blob/v6.12.112/fs/pipe.c)): the per-user soft limit
  past which an unprivileged user's new pipe gets one page; the alternative ADR-0029 keeps for a
  per-user count of retained query buffers.
## 34. Reproducible build of the module and the packages (S10, journal 0236)

- `Documentation/kbuild/reproducible-builds.rst`, Linux 6.12.112 (the tree the KASAN harness
  builds; [source](https://github.com/gregkh/linux/blob/v6.12.112/Documentation/kbuild/reproducible-builds.rst)):
  `KBUILD_BUILD_TIMESTAMP`, `KBUILD_BUILD_USER` and `KBUILD_BUILD_HOST` (they reach `uname`, the
  initramfs and kheaders, none of which a module has); absolute file names of an out-of-tree build
  in the debug information, to be overridden with a prefix map in `KCFLAGS`; `__DATE__` and
  `__TIME__` refused by the kernel's own flags; module signing as the part that cannot be
  reproduced without the key.
- `Makefile:1031` of the same tree: Kbuild passes `-fmacro-prefix-map=$(srctree)/=` for the kernel
  tree only, so `__FILE__` in an external module keeps its absolute path; `scripts/Makefile.extrawarn:94`
  adds `-Werror=date-time`. `scripts/Makefile.modfinal:28` compiles `<module>.mod.c` with
  `c_flags` without reading the module's own Kbuild file, which is why the prefix map goes in
  `KCFLAGS` and not in `layer/Makefile` (journal 0236).
- `include/linux/module_signature.h` of the same tree: the appended signature is the signature
  data, a 12-byte `struct module_signature` whose last field is the big-endian `sig_len`, and the
  marker `~Module signature appended~\n`; how `scripts/repro-ko.sh` removes it.
- GCC 14 manual, [`-ffile-prefix-map`](https://gcc.gnu.org/onlinedocs/gcc-14.2.0/gcc/Overall-Options.html#index-ffile-prefix-map)
  (both `-fdebug-prefix-map` and `-fmacro-prefix-map`).
- Reproducible Builds project: [build path](https://reproducible-builds.org/docs/build-path/),
  [`SOURCE_DATE_EPOCH`](https://reproducible-builds.org/docs/source-date-epoch/) and
  [diffoscope](https://diffoscope.org/) (Debian `diffoscope-minimal` 297), used to find what
  differed.
- `dpkg-buildflags(1)`, dpkg 1.22.22: the `reproducible` feature area, whose `fixfilepath`
  (on by default) adds `-ffile-prefix-map=<build dir>=.` to `CFLAGS`, and `dpkg-buildpackage(1)`,
  which sets `SOURCE_DATE_EPOCH` from the changelog date when it is not set; `dh_builddeb` and
  `dpkg-deb` clamp file times to it.
## 35. Longer fuzzing and runtime hardening (security roadmap S7 and S8, journal 0237)

- libFuzzer, LLVM ([documentation](https://llvm.org/docs/LibFuzzer.html)), as shipped by clang
  19 on Debian 13 and by the clang of the `ubuntu-24.04` runner: `-max_total_time`,
  `-max_len`, `-artifact_prefix`, `-print_final_stats` and corpus merging with `-merge=1`, used
  by `make fuzz` and `.github/workflows/fuzz.yml`. The first corpus directory is the one new
  inputs are written to, why `make fuzz` now lists `build/host/fuzz-corpus/<target>` first.
- `actions/cache` v6.1.0 ([tips and workarounds, "Update a cache"](https://github.com/actions/cache/blob/main/tips-and-workarounds.md)):
  a cache entry is immutable, so a key unique per run (`github.run_id`) with `restore-keys` on
  the prefix carries a corpus forward; the separate `restore` and `save` actions let the save
  run after a failed (crashing) fuzz step. Entries unread for seven days are evicted
  ([cache limits](https://github.com/actions/cache/blob/main/README.md#cache-limits)), why the
  workflow runs twice a week.
- OSS-Fuzz ([new project guide](https://google.github.io/oss-fuzz/getting-started/new-project-guide/))
  and ClusterFuzzLite ([documentation](https://google.github.io/clusterfuzzlite/)): what an
  integration would need (`project.yaml`, `Dockerfile`, `build.sh` with `$LIB_FUZZING_ENGINE`
  and `<target>_seed_corpus.zip`); drafted in the journal, not applied.
- Janus and Hydra (§ "Security roadmap (proposal)" above), and LFUZZ as journal 0017 names it: weighed in the journal
  for image-plus-syscall fuzzing of the lower tree; not adopted.
- Linux 6.12.112, the tree the KASAN harness builds
  ([source](https://github.com/gregkh/linux/tree/v6.12.112)): `__check_object_size()` and
  `check_heap_object()`, `mm/usercopy.c:213` and `:162` (`CONFIG_HARDENED_USERCOPY`, bounds of a
  `copy_to_user`/`copy_from_user` against the slab object, the stack frame or the vmalloc area);
  `__fortify_report()` and `__fortify_panic()`, `lib/string_helpers.c:1025` and `:1037`
  (`CONFIG_FORTIFY_SOURCE`); `__list_add_valid_or_report()`, `lib/list_debug.c:22`, which
  `CONFIG_BUG_ON_DATA_CORRUPTION` turns into a `BUG`; `refcount_warn_saturate()`,
  `lib/refcount.c:13`, the saturation warning every `refcount_t` has had since 5.x without an
  option; the Kconfig entries `security/Kconfig:162`, `:174`, `security/Kconfig.hardening:227`,
  `:240`, `:293`, `mm/Kconfig:272`, `:280`, `lib/Kconfig.debug:727`, `:752`, `:793` and
  `lib/Kconfig.kfence:28` (default sample interval 100 ms);
  `Documentation/dev-tools/kfence.rst` (KFENCE is off when `kfence.sample_interval` is 0) and
  `Documentation/core-api/debug-objects.rst`.
- Debian's kernel configuration `/boot/config-6.12.113+deb13-amd64` of the package
  `linux-image-6.12.113+deb13-amd64` 6.12.113-1, the kernel of the `Native Linux VM (Debian
  6.12.113)` job: the hardening it enables, compared option by option in the journal.
- Kernel Self Protection Project, [recommended settings](https://kspp.github.io/Recommended_Settings)
  (the list the S8 options come from).
## 36. The weekly benchmark workflow (journal 0238)

- thumbor's release workflow, `.github/workflows/release.yml`
  ([source](https://github.com/thumbor/thumbor/blob/master/.github/workflows/release.yml),
  MIT): one job definition with a `strategy.matrix` over the variants (operating system, Python
  version, platform). Suggested by the external reviewer as the pattern; `bench.yml` uses one
  axis, the lower filesystem, with `fail-fast: false`.
- GitHub, [GitHub-hosted runners reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners):
  the standard `ubuntu-24.04` runner of a public repository has 4 CPUs, 16 GB of RAM and 14 GB
  of SSD (read on 2026-10-29); the machine behind it is not fixed, which is why the workflow
  records it on every run.
- GitHub changelog, [hardware-accelerated Android virtualization on Linux runners](https://github.blog/changelog/2024-04-02-github-actions-hardware-accelerated-android-virtualization-now-available/)
  (2024-04-02): the Linux runners expose KVM, and the udev rule
  `KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"` lets an unprivileged
  QEMU use it, as `interop.yml` already does. GitHub's arm64 runners exposed no `/dev/kvm`
  (journal 0124), so arm64 is not in the matrix.
- [actionlint](https://github.com/rhysd/actionlint) 1.7.7 (MIT), run locally from the
  `rhysd/actionlint` image pinned by digest, to check the workflow; not part of CI.

## 37. fstests `auto` and the sixth and seventh syzkaller rounds (security roadmap S2 and S3, journal 0239)

- fstests, https://git.kernel.org/pub/scm/fs/xfs/xfstests-dev.git, tag `v2026.09.22` (GPL-2.0):
  `check` (repeated `-E` options add to one exclusion list), `tests/generic/631` (overlayfs over
  the filesystem under test as upper), `tests/generic/186` and `187` (`_notrun` and
  `_exclude_fs btrfs`: "can't fragment free space on btrfs"), `tests/generic/301` (the 2/3
  fragmentation threshold skipped when `FSTYP` is btrfs). Read to classify the failures.
- Linux 6.12, `fs/overlayfs/super.c` (`ovl_make_workdir()`: an upper without `O_TMPFILE` or
  `RENAME_WHITEOUT` is refused, "upper fs missing required features") and
  `security/commoncap.c` (`cap_inode_getsecurity()` reads `security.capability` through the
  filesystem's handler), for the overlayfs refusal and the new seed.
- syzkaller, https://github.com/google/syzkaller, main at `8fb0ae8` (Apache-2.0), as in §syzkaller
  above: `syz-manager` (`/funccover`), `syz-execprog -cover -coverfile`, `syz-db unpack`.
- virtme-ng and `taskset(1)` (util-linux) to pin each guest to its host CPUs.
- syzkaller `prog/rand.go` (`MaxCalls = 40`) and `pkg/manager/seeds.go` (a seed longer than that
  is skipped), which ruled out a single seed writing 65 attributes; GNU binutils `objdump -dr`
  and `addr2line`, to list the `__sanitizer_cov_trace_pc` call sites of the handlers and map
  the missing ones to source lines.

## 38. The review criterion of the technical preview (ADR-0030, journal 0240)

- OSTIF (Open Source Technology Improvement Fund), [Get an audit](https://ostif.org/get-an-audit/):
  the published range for an initial security audit of an open-source project, roughly US$30k to
  US$200k (read on 2026-10-29). Used for the paid-audit alternative of ADR-0030, rejected for lack
  of budget.
- AWS Open Source Blog, [AWS teams with OSTIF on open source security audits](https://aws.amazon.com/blogs/opensource/aws-teams-with-ostif-on-open-source-security-audits/):
  an AWS-funded program of ten audits, at an average of about US$74k each (read on 2026-10-29).

## 39. The build deadline counts CPU time (ADR-0031, journal 0241)

Upstream Linux v6.12 sources (GPL-2.0), read at the `v6.12` tag; Debian's 6.12 tree was not at
hand and carries the same code paths:

- `fs/xfs/scrub/scrub.h`, `xchk_maybe_relax()` and `xchk_should_terminate()`: XFS online scrub
  bounds its long walks by `cond_resched()` and fatal signals, with no wall-clock deadline.
- `fs/btrfs/relocation.c`, `btrfs_should_cancel_balance()`: btrfs balance and relocation stop on
  a cancel request or a fatal signal.
- `kernel/time/posix-cpu-timers.c`, `check_thread_timers()` and `task_sample_cputime()`:
  `RLIMIT_CPU` counts a task's CPU time from `p->se.sum_exec_runtime`; the model for counting
  the builder's CPU time and not its time asleep.
- `kernel/sched/core.c`, `task_sched_runtime()`: adds the not yet accounted part of the running
  slice; not exported to modules, so the module reads `se.sum_exec_runtime`
  (`include/linux/sched.h`), which lags by at most one tick.
- `kernel/hung_task.c` and `lib/Kconfig.debug` (`CONFIG_DEFAULT_HUNG_TASK_TIMEOUT`, default
  120 s): the kernel's wall-clock threshold for a stuck task; the elapsed backstop uses it.
- `include/linux/delay.h` (`udelay()`): the busy-wait of the test-only `scan_spin_us`.
- `kernel/delayacct.c` (`delayacct_on` is 0 unless the `delayacct` boot option or the
  `kernel.task_delayacct` sysctl turns it on): why I/O wait is not excluded through delay
  accounting (option G of ADR-0031).

## 40. Static analysis and mutation testing (journal 0242)

- sparse 0.6.4 (Debian package `sparse` 0.6.4-5; [kernel documentation](https://docs.kernel.org/dev-tools/sparse.html),
  MIT), run by Kbuild with `C=2 CHECK=sparse`: address spaces (`__user`), endianness types,
  locking annotations.
- smatch ([error27/smatch](https://github.com/error27/smatch), GPL-2.0), commit
  `5189e3fb018b783a26dcb45c02c114c1d1aad290` (2026-05-05), built without LLVM, run as
  `CHECK="smatch -p=kernel"`; it has no Debian package.
- Coccinelle 1.3.0 (Debian package `coccinelle` 1.3.0.deb-1+b2; [coccinelle.gitlabpages.inria.fr](https://coccinelle.gitlabpages.inria.fr/website/),
  GPL-2.0) with the kernel's own semantic patches, `scripts/coccinelle/` and `scripts/coccicheck`
  of Linux 6.12.112 ([kernel documentation](https://docs.kernel.org/dev-tools/coccinelle.html)),
  `MODE=report`; the OCaml scripts among them need `ocaml-nox`.
- The clang static analyzer through clang-tidy 19.1.7 (Debian `clang-tidy` 1:19.0-63; Apache-2.0
  with LLVM exception), run by the kernel's `clang-analyzer` target (`Makefile` of 6.12.112,
  `scripts/clang-tools/run-clang-tools.py` and `gen_compile_commands.py`), which needs a tree
  configured with `LLVM=1`; Debian's headers are configured for gcc and refuse clang
  (`-fmin-function-alignment`, `-fconserve-stack`).
- `scripts/kernel-doc` of Linux 6.12.112, `-Wall -none`; `W=1` of 6.12 also runs it on each
  compiled file (`scripts/Makefile.build`).
- Mutation testing: R. A. DeMillo, R. J. Lipton and F. G. Sayward, "Hints on test data
  selection: help for the practicing programmer", IEEE Computer 11(4), 1978 (the method: a test
  suite is judged by the faults it detects when they are seeded one at a time); Y. Jia and
  M. Harman, "An analysis and survey of the development of mutation testing", IEEE Transactions
  on Software Engineering 37(5), 2011 (deletion and negation of conditions as operators, the
  equivalent-mutant problem). Neither was re-read online in this session.
- M. Papadakis, Y. Jia, M. Harman and Y. Le Traon, "Trivial compiler equivalence: a large scale
  empirical study of a simple, fast and effective equivalent mutant detection technique", ICSE
  2015: a mutant whose compiled object equals the original's is equivalent. `scripts/mutants.py
  check` applies it to `layer/index.o`, built at one fixed path with the debug sections stripped,
  so that file names and line tables cannot make two equal programs differ. Not re-read online
  in this session.
- Mull ([mull-project/mull](https://github.com/mull-project/mull), Apache-2.0) and Dextool
  ([joakim-brannstrom/dextool](https://github.com/joakim-brannstrom/dextool), MPL-2.0), generic
  mutation tools for C, considered and not used: they mutate a whole program built for user
  space, and S14 asks for the checks of one rule in a kernel module.

## 41. User-visible diagnostics and the deployment recipe of G2 (journal 0243)

- Linux 6.12.112 ([source](https://github.com/gregkh/linux/tree/v6.12.112)):
  `memcg_memory_event()`, `include/linux/memcontrol.h:1061`, which counts an event in the
  cgroup's `memory_events_local` and in `memory_events` of it and of every ancestor below the
  root (unless `memory_localevents`); `try_charge_memcg()`, `mm/memcontrol.c:2169`, which raises
  `MEMCG_MAX` on `mem_over_limit`, the cgroup whose counter refused the charge (`:2219`). Why
  `moobfs query` compares the local `max` and `oom` counts of each level before and after a
  failed query, and why the level that counts is the one holding the limit (`user-UID.slice`),
  not the session scope the process is in. `out_of_memory()`'s cgroup branch, `mm/oom_kill.c:1180`,
  logs "Memory cgroup out of memory" when it kills.
- `Documentation/admin-guide/cgroup-v2.rst` of the same tree: `memory.events` (fields `max`,
  `oom`, `oom_kill`; hierarchical), `memory.events.local`, `memory.max`, `memory.current`, and
  the `memory_localevents` mount option; the files `moobfs diagnose` reads.
- The [Linux 6.12 cgroup v2 documentation](https://docs.kernel.org/6.12/admin-guide/cgroup-v2.html),
  `memory.peak` and `memory.stat` (`anon`, `file`, `kernel`): section 15 of the G6 protocol
  uses a dedicated cgroup's peak for the **whole** uid/path workload instead of adding
  overlapping RSS and kernel counters. Its page-cache charge depends on first touch,
  so the protocol records cache policy and alternates path order. The documented
  `memory.peak` reset applies to subsequent reads through **the same open FD**;
  `bench/client/g6_memcg.py` keeps that descriptor across the query window.
  This is a measurement
  design accepted before execution (journal 0307), not an executed memory result.
- systemd v257 manual pages ([source](https://github.com/systemd/systemd/tree/v257/man)), the
  systemd of Debian 13: `user@.service(5)`, "Controlling resources for logged-in users" (a
  drop-in for the truncated unit name `user-.slice` applies to every `user-UID.slice`; the
  default `TasksMax=33%` is set the same way), and `systemd.unit(5)`, drop-in directories (the
  name truncated after each dash is searched; drop-ins apply in lexicographic order of their
  file names, whatever their directory). The recipe of `docs/operations.md` §5 and the
  `MEMORY_LIMIT` check of `make install-test` (`systemd-run --uid --slice --pipe --wait`).
  Context7 (`/systemd/systemd/v257`) was asked first and returned the user-record and
  delegation documents, not these pages, so they were read from the source tree.
- [systemd-detect-virt(1), v257](https://www.freedesktop.org/software/systemd/man/257/systemd-detect-virt.html):
  `--vm` limits detection to hardware virtualization; `--quiet` suppresses the
  identifier; exit 0 reports a VM. The G6 smoke runner refuses a physical
  host. Context7 (`/systemd/systemd/v257`, then `/websites/systemd_io`) did
  not return the command options, so the official manual was checked.
- Prior art for a per-user report of the limit that refused an operation: `quota(1)` of the
  Linux quota tools ([project](https://sourceforge.net/projects/linuxquota/)), which prints a
  user's usage against each soft and hard limit of each filesystem, the limits behind `EDQUOT`, and
  `systemctl status`, which shows a unit's memory use beside its `MemoryMax=`. `moobfs diagnose`
  follows the same shape (usage, limit, where it is set) for the bounds of a query; unlike quota
  it changes nothing and needs no privilege.

## 42. S3's threshold on KCOV call sites (ADR-0032, journal 0245)

- `Documentation/dev-tools/kcov.rst` and `scripts/Makefile.kcov` of Linux 6.12.112: with
  `CONFIG_KCOV`, the compiler's `-fsanitize-coverage=trace-pc` inserts one call to
  `__sanitizer_cov_trace_pc` per basic block, and KCOV reports the return address of each call;
  a PC that is not such a call site is never reported, which is why ADR-0032 counts call sites.

## 43. Randomized differential test of permissions (security roadmap S15, journal 0250)

- W. M. McKeeman, "Differential testing for software", Digital Technical Journal 10(1), 1998:
  the same input given to two implementations of one behaviour, a difference being a defect of
  one of them. `permmatrix churn` compares the layer's `QUERY2` answer with the lower kernel's
  own permission decision taken as the same identity (`getxattr(2)`, `opendir(3)`,
  `faccessat(2)` with `AT_EACCESS`), not with a copy of the homogeneity rule. Not re-read online
  in this session.
- K. Claessen and J. Hughes, "QuickCheck: a lightweight tool for random testing of Haskell
  programs", ICFP 2000, and its stateful extension (random sequences of commands checked after
  each one against a model): the shape of the churn, seeded operations with a check after each.
  Not re-read online in this session.
- `ltp/fsstress.c` of xfstests (the fstests already used, §1 and the fstests row): seeded random
  sequences of filesystem operations with a seed and an operation count (`-s`, `-n`); the
  knob `MOOB_PERMCHURN=SEEDS,STEPS[,FIRST]` follows that shape. Not vendored; not re-read in this
  session.
- Prior art in the tree: `tests/buildrace.c` and `tests/chmodrace.c` (journals 0098, 0102), which
  use `scan_delay_us` to land writes and a chmod inside a domain build; `permmatrix churn` uses
  the same parameter for its build phases. Linux 6.12.112 (the KASAN kernel's tree, read on the
  test host): `fs/attr.c` `chown_ok()` and `chgrp_ok()` (without `CAP_CHOWN`, a user never gives a
  file another owner and changes its group only to one of its own groups), `fs/namei.c` `may_linkat()` and
  `safe_hardlink_source()` (with `fs.protected_hardlinks`, a user links only a file it owns or
  can read and write), `acl_permission_check()` and `may_delete()`: why many of the operations
  done as a user are refused, which the run counts as `denied`; a directory renamed to another
  depth is refused with `EXDEV` by the layer (spec §5) and counted as `refused`.

## 44. Mutation testing and branch coverage in CI (security roadmap S14 and S17, journal 0247)

- GitHub Actions, "Actions limits" ([docs.github.com/en/actions/reference/limits](https://docs.github.com/en/actions/reference/limits)),
  read through Context7 (`/websites/github_en_actions`) on 2026-10-31: each job on a
  GitHub-hosted runner may run for up to 6 hours, and a Free plan runs up to 20 standard jobs at
  once. Why `mutation.yml` splits the catalogue into four matrix jobs, each with a 180-minute
  timeout, instead of one job or one job per mutant. The matrix itself follows "Running
  variations of jobs in a workflow" of the same documentation and the per-variant jobs of §36.
- `Documentation/dev-tools/gcov.rst` of Linux 6.12.112: `CONFIG_DEBUG_FS` and
  `CONFIG_GCOV_KERNEL`; `GCOV_PROFILE := y` profiles the objects of one directory, including a
  module; the counters appear as `.gcda` files under `/sys/kernel/debug/gcov/<build path>`,
  which debugfs reports with size 0 (so `vm/gcov-guest.sh` reads them with `cat`); the data of an
  unloaded module is kept and reloaded with it unless `gcov_persist=0`.
- `kernel/gcov/fs.c` of the same tree: `gcov_persist` defaults to 1, and `save_info()` adds the
  counts of each unload to `unloaded_info`, so a suite that loads and unloads the layer many
  times reports the sum of every load. `kernel/gcov/Kconfig`: `GCOV_KERNEL` depends on
  `DEBUG_FS` and selects `CONSTRUCTORS`. `scripts/Makefile.lib`: `CFLAGS_GCOV` is added when
  `GCOV_PROFILE_<obj>.o`, `GCOV_PROFILE` or, for kernel objects, `CONFIG_GCOV_PROFILE_ALL` is
  not `n`; a `GCOV_PROFILE=y` on the make command line therefore profiles the external module
  only. Read from git.kernel.org's stable tree at tag `v6.12.112`.
- lcov ([linux-test-project/lcov](https://github.com/linux-test-project/lcov), GPL-2.0), the
  Ubuntu 24.04 package (2.0), read through Context7 (`/linux-test-project/lcov`): `lcov --capture
  --directory`, `--include`, `--summary`, `--list` and `genhtml`; branch data is collected only
  with `--rc branch_coverage=1` (default 0). gcov of GCC (the runner's gcc, the compiler of the
  kernel and the module) reads the notes and counters.


- Follow-up read on 2026-11-01: LCOV `geninfo`'s
  [negative-count guidance](https://github.com/linux-test-project/lcov/blob/master/docs/man/geninfo.rst),
  retrieved through Context7 (`/linux-test-project/lcov`), recommends rebuilding with
  `-fprofile-update=atomic` and rerunning tests/capture rather than ignoring invalid counts.
  GCC 13.3's [Instrumentation Options](https://gcc.gnu.org/onlinedocs/gcc-13.3.0/gcc/Instrumentation-Options.html)
  documents `single`, `atomic` and `prefer-atomic` and the automatic selection with `-pthread`.
  Linux 6.12.112's `Makefile` (`CFLAGS_GCOV`) and `scripts/Makefile.lib`, reread in the exact
  test-host tree, add arc instrumentation but not atomic updates. Used for the isolated
  coverage module-build correction and concurrent positive/negative control in journal 0247.


- LCOV 2.6 [official release](https://github.com/linux-test-project/lcov/releases/tag/v2.6),
  published 2026-10-03 (not marked prerelease), asset `lcov-2.6.tar.gz`, SHA-256
  `67a45db99b8ef0260c3fac9a2e3749fd8fa350a15e235dd3c29b356d97755c75`.
  Release metadata and bytes verified on 2026-11-01. The `geninfo` manual's branch
  identification/matching section, retrieved through Context7, describes matching blocks
  by signature when macros expand multiple expressions at one line. Used to replace the
  distro 2.0 parser after reproducing its trace-macro mismatch and successfully recapturing
  the same CI notes/counters with the pinned release (journal 0247). No branch exclusions.

## 45. Nightly fuzzing and per-call corpus replay (journal 0248)

- syzkaller at `8fb0ae898` (Apache-2.0, already used in §1):
  `tools/syz-execprog/execprog.go`, `dumpCallCoverage()`, and
  `pkg/cover/backend/pc.go`, `PreviousInstructionPC()` and `instructionLen()`.
  Read in the exact checkout on the dedicated host on 2026-10-31: its coverage files
  subtract five bytes on amd64 from KCOV's return PCs, so they already name the call
  instructions listed by `objdump -dr`. The replay must not subtract five again.
  Source: <https://github.com/google/syzkaller/tree/8fb0ae898>.
- Linux 6.12.112 KCOV and module coverage: see §42 and ADR-0032. The replay uses the
  built module's `.text` and checks the guest module's SHA-256 before running programs.
- Existing MoobFS harnesses: `vm/syzkaller-local.sh`, its descriptions and seeds,
  `vm/fstests-local.sh` and the exclusion lists of journal 0239; these are reused by
  the nightly runner and `make fstests-auto`. No new fuzzer or filesystem port.

- Linux 6.12.112, `fs/namespace.c:1994–2000`, `warn_mandlock()`, inspected in the exact
  syzkaller build source on 2026-11-01: `pr_warn_once` reports the deprecated and ignored
  `mand` mount option. Used to classify the retained replay-console warning, not to
  suppress a sanitizer/lockdep finding (journal 0248; pinned kernel source as in §42).

## 46. Partition-accounting permission-hook correction (journal 0259; in progress)

- Linux 6.12.112 exact build source: `lib/xarray.c:1466–1487`, `xa_load()` and its
  absent-entry behavior; `include/linux/lockdep.h:290–291`, write-lock assertions.
  Inspected locally in the pinned kernel used for validation; upstream source:
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/lib/xarray.c?h=v6.12.112>
  and <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/include/linux/lockdep.h?h=v6.12.112>.
- Existing MoobFS on-demand write semantics: `docs/spec-query-v2.md` §9,
  `moobl_index_set()` and `moobl_index_renamed()`. Reused domain-liveness/drop/invalidation
  mechanisms; no new data structure or locking algorithm.

## 47. A TLA+ model of the index loader and the update hooks (S21; formal/README.md)

- Leslie Lamport. *Specifying Systems: The TLA+ Language and Tools for Hardware and Software
  Engineers*. Addison-Wesley, 2002. ISBN 0-321-14306-X. The author's copy:
  <https://lamport.azurewebsites.net/tla/book.html>. The language of `formal/IndexLoad.tla`
  (actions, `UNCHANGED`, invariants checked as state predicates) and the style of one action
  per atomic step of the code.
- Yuan Yu, Panagiotis Manolios, Leslie Lamport. "Model Checking TLA+ Specifications". CHARME
  1999, LNCS 1703, 54–66. <https://doi.org/10.1007/3-540-48153-2_6>. TLC, the explicit-state
  model checker that explores every interleaving of the bounded configurations. Checked on
  2026-11-04 (Crossref metadata).
- tlaplus/tlaplus release `v1.7.4` (2024-08-05, not marked prerelease; TLC 2.19), asset
  `tla2tools.jar`, SHA-256
  `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`, computed from the
  downloaded asset on 2026-11-04 (GitHub lists no digest for this asset). MIT license.
  <https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4>. Pinned and verified by
  `formal/tlc.sh`; not vendored. `v1.8.0` was published on 2026-11-03 as a prerelease and was
  not used.
- `actions/setup-java` `v6.2.0` (2026-11-04, not marked prerelease), commit
  `77dd5b2ce225ea11469928ac317850245a74ae78` (the tag's commit, checked on 2026-11-07), Temurin
  17, in `.github/workflows/tla.yml`; it replaced `v6.1.0` (`b843ebf9b913146b38da2eaa7aeddf76074ae1ad`)
  on Dependabot's PR 185, whose checks, `tla.yml` included, all passed.
- Linux 6.12.112, exact sources read on 2026-11-04 for the lock claims of the model:
  `fs/dcache.c:2739–2806`, `__d_move()` (the target is unhashed and the moved dentry takes
  its name, so no hashed dentry is left under the old name); `fs/namei.c:2961–2976`,
  `lookup_one_unlocked()` (a dcache hit takes no lock; otherwise `lookup_slow()`,
  `fs/namei.c:1755–1761`, takes the directory's `i_rwsem` shared); `fs/readdir.c:85–113`,
  `iterate_dir()` (the directory's `i_rwsem` shared for one call).
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs?h=v6.12.112>.
- Mohan and Narang (SIGMOD 1992), already in "The index built on demand" above: the online
  index build whose MoobFS variant the model checks.

## 48. Debug-only consistency checks in the lower filesystems (ADR-0033)

- Linux 6.12.112, exact sources read on 2026-11-07: `fs/xfs/Kconfig` (`XFS_DEBUG`, "extra
  sanity-checking functions in various code paths", and `XFS_DEBUG_EXPENSIVE`),
  `fs/btrfs/Kconfig` (`BTRFS_DEBUG`, "additional and expensive checks", and `BTRFS_ASSERT`),
  `fs/ext4/Kconfig` (`EXT4_DEBUG`). The pattern ADR-0033 follows for S16: a check compiled
  only by a build option that production kernels leave off.
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs?h=v6.12.112>.

## 49. Building against several kernel releases (ADR-0034)

- OpenZFS, `config/kernel-*.m4`: configure-time probes that compile a small test against the
  target kernel's headers to decide each compatibility branch. Considered and not taken for
  MoobFS's exact-release matrix (ADR-0034). <https://github.com/openzfs/zfs/tree/master/config>.
- kernel.org release list and `sha256sums.asc` of `v6.x` and `v7.x`, read on 2026-11-07: longterm
  6.18.62, 6.12.116, 6.6.162, 6.1.192; stable 7.3.3. <https://www.kernel.org/releases.json>.
- Debian package pools, read on 2026-11-07: `linux-image-6.12.113+deb13-amd64` (Debian 13),
  `linux-image-7.2.12+deb13-*` (trixie-backports), `linux-image-7.3.3+deb14-amd64` (Debian 14).
  <https://deb.debian.org/debian/pool/main/l/linux-signed-amd64/>.
- kernel.org `v7.x/sha256sums.asc`, read on 2026-11-09 for the pin of the KASAN workflow's 7.3
  leg (`linux-7.3.3.tar.xz`, journal 0277); `scripts/check-pins.sh` reads it on every Lint run.
  <https://cdn.kernel.org/pub/linux/kernel/v7.x/sha256sums.asc>.
- Debian archive, read on 2026-11-08 (journals 0272 and 0275): `linux-image-6.12.115+deb13.1-amd64`
  `6.12.115-2` (trixie-security) and `linux-image-7.3.3+deb14-amd64` `7.3.3-1` (sid), the two
  releases added to `scripts/supported-kernels` (journal 0277).
  <https://security.debian.org/debian-security/pool/updates/main/l/linux-signed-amd64/>,
  <https://packages.debian.org/sid/linux-image-7.3.3+deb14-amd64>.

## 50. The workspace commands of the moobfs CLI (ADR-0035, journal 0273)

- Linux 6.12.116, exact sources read on 2026-11-08: `fs/posix_acl.c:641–681`,
  `posix_acl_create()` (a directory's default ACL is cloned and passed to
  `posix_acl_create_masq()`; when that returns 0 no access ACL is stored on the new inode, and a
  new directory inherits the default ACL); `fs/posix_acl.c:460–509`, `posix_acl_create_masq()`
  (returns 1 only for a named user, named group or mask entry; otherwise the owner, group and
  other entries simply restrict the creation mode; the umask applies only to a directory
  without a default ACL, lines 653–656);
  `fs/posix_acl.c:244–303`, `posix_acl_valid()` (the entry order and the mask required with a
  named entry, which `tools/workspace.h` checks before writing); `fs/posix_acl.c:713–729`,
  `posix_acl_update_mode()` (setting an access ACL equivalent to the mode stores none).
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/posix_acl.c?h=v6.12.116>.
  Why the shared area's default ACL holds only base entries: files written there get the
  group's write access and no extended ACL.
- shadow-utils, as Debian 13 ships it in the package `passwd` `1:4.17.4-2` (checked in a
  `debian:13` container on 2026-11-08): `groupadd --system`, `useradd --system --user-group
  --no-create-home --shell /usr/sbin/nologin`, and `gpasswd -a`/`-d`, the commands
  `moobfs workspace` runs; in that build `groupadd` refuses a 33-byte group name, hence the
  27-byte limit on a namespace (`moob-<ns>`). Manual pages groupadd(8), useradd(8) and
  gpasswd(1). <https://github.com/shadow-maint/shadow>.
- setfacl(1) of the `acl` package (<https://savannah.nongnu.org/projects/acl>): the mask it
  recomputes after a change, the union of the owning group's and every named entry's
  permissions, which `ws_acl_fix_mask()` reproduces.

## 51. The port to Linux 7.3 (ADR-0034, journal 0275)

- Linux 7.3.3, exact sources read on 2026-11-08 for the port of `layer/`:
  `Documentation/filesystems/porting.rst` (`->d_revalidate()` with the parent and the name,
  `->mkdir()` returning a dentry, `lookup_one*()` with a qstr and `lookup_noperm*()` without the
  permission check, `set_default_d_op()`, `vfs_mkdir()` consuming the dentry on error, `->setlease()`
  required, `lock_rename()` gone, `.create` without `excl`); `fs/namei.c` (`vfs_create()`,
  `vfs_mkdir()`, `vfs_rmdir()`, `lookup_one_qstr_excl()`, `__start_renaming_dentry()`,
  `start_renaming_dentry()`, `end_renaming()`); `fs/backing-file.c` and
  `include/linux/backing-file.h` (`struct backing_file_ctx`, the splice helpers with a kiocb);
  `fs/stat.c` (`vfs_getattr()`, `vfs_getattr_nosec()`); `fs/locks.c` (`kernel_setlease()`,
  `generic_setlease()`, `fcntl_setlease()`); `include/linux/fs.h` (`inode_state_read_once()`,
  `inode_generic_drop()`, `i_ino`); `include/linux/filelock.h` (`try_break_deleg()`); and
  overlayfs as the model: `fs/overlayfs/overlayfs.h` (`ovl_do_mkdir()` and the other wrappers),
  `dir.c` (`ovl_rename()`), `copy_up.c` and `super.c` (`start_renaming_dentry()`,
  `ovl_revalidate_real()`), `inode.c` (`ovl_real_getattr_nosec()`), `file.c` (the backing-file
  context, `ovl_splice_read/write()`, `.setlease`).
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/?h=v7.3.3>.
- Linux 6.12.116, the same files for the forms the module had: `fs/backing-file.c`
  (`file_remove_privs()` in the write helpers), `fs/locks.c` (`vfs_setlease()`,
  `kernel_setlease()`), `fs/stat.c` (`AT_GETATTR_NOSEC`), and the `->create()` of ext4, btrfs and
  XFS, which do not read `excl`.
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/?h=v6.12.116>.

## 52. A reader stalled inside a directory read (finding V-c of journal 0114, journal 0278)

- Linux 6.12.116, exact sources read on 2026-11-09 in the KASAN harness's kernel tree:
  `fs/readdir.c:85–116`, `iterate_dir()` (the directory's `i_rwsem` taken for reading with
  `down_read_killable()` and held across `->iterate_shared()`), and `fs/readdir.c:348–390`,
  `filldir64()` (each entry written to the caller's buffer with `unsafe_put_user()` while that
  lock is held, so a fault on the buffer waits with the lock held); `fs/namei.c:1755–1765`,
  `lookup_slow()` (a dentry-cache miss takes the parent's `i_rwsem` shared);
  `kernel/locking/rwsem.c:1006–1007`, `rwsem_down_read_slowpath()` (a reader queues when the
  semaphore is owned by readers and a writer waits); `fs/userfaultfd.c:404–405`,
  `handle_userfault()` (a kernel-mode fault is not handled by a `UFFD_USER_MODE_ONLY` context),
  and `fs/userfaultfd.c:2161–2176`, `userfaultfd_syscall_allowed()` (kernel-mode faults need
  `CAP_SYS_PTRACE` or `vm.unprivileged_userfaultfd=1`); `fs/btrfs/delayed-inode.c:1701–1702` and
  `1752–1755`, `btrfs_readdir_get_delayed_items()` and `btrfs_readdir_put_delayed_items()` (with
  delayed items pending, btrfs upgrades the directory's lock to exclusive for the read and
  downgrades it after); `mm/Kconfig`, `USERFAULTFD` (off unless a configuration selects it).
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/?h=v6.12.116>.
- `Documentation/admin-guide/mm/userfaultfd.rst` and `Documentation/admin-guide/sysctl/vm.rst`
  (`unprivileged_userfaultfd`), Linux 6.12.116: `UFFDIO_REGISTER_MODE_MISSING`, `UFFDIO_COPY`,
  and which callers may trap kernel-mode faults. The sysctl's own text names the use made here:
  stalling a kernel copy to or from user memory "may make certain vulnerabilities more difficult
  to exploit" when forbidden; holding a kernel path at a chosen copy for as long as needed is
  the known technique for widening a race window, and `tests/dirstall.c` uses it to hold a
  directory lock deterministically. Already cited in "Copies to user space under a lock"
  (journal 0105) for the same reason.
- `userfaultfd(2)` and `ioctl_userfaultfd(2)`, Linux man-pages 6.9 (the `UFFD_API` handshake,
  `uffd_msg` and `UFFD_EVENT_PAGEFAULT`).

## 53. A first run on a big-endian kernel, s390x (journal 0280)

- Debian 13's s390x kernel `linux-image-6.12.111+deb13-s390x` 6.12.111-1, with
  `linux-headers-6.12.111+deb13-s390x` 6.12.111-1: the same Debian source version as the amd64
  default of `make vm-test`. Its configuration was read for the guest: `CONFIG_CPU_BIG_ENDIAN=y`,
  `CONFIG_S390_GUEST=y` (virtio over CCW built in), `CONFIG_VIRTIO_BLK=m`, `CONFIG_SCLP_CONSOLE=y`,
  `CONFIG_MEMCG=y`. <https://packages.debian.org/trixie/linux-image-6.12.111+deb13-s390x>.
- QEMU 10.0.13 (Debian `qemu-system-s390x` 1:10.0.13+ds-0+deb13u1), machine `s390-ccw-virtio`,
  KVM on an IBM z17 host: [s390x system emulation](https://www.qemu.org/docs/master/system/target-s390x.html)
  and [virtio devices on s390x](https://www.qemu.org/docs/master/system/s390x/css.html). The
  `serial=` property is given on `-device virtio-blk`, since QEMU refuses it on `-drive`
  ([removed features](https://www.qemu.org/docs/master/about/removed-features.html): "-drive
  serial=" was removed in 3.0, replaced by `-drive if=none,id=dr` with `-device ...,drive=dr,serial=r`).
- Linux 6.12 `drivers/block/virtio_blk.c`: the `serial` attribute under `/sys/block/vdX/`
  (`serial_show()`), read by `vm/suite.sh` to find each disk; the `vdX` names follow probe
  order, which on CCW is not the order of the `-device` options.
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/block/virtio_blk.c?h=v6.12.111>.
- Docker Engine from Ubuntu 24.04's `docker.io` 29.1.3 on the s390x host, and the multi-architecture
  `debian:trixie-slim` image pinned by `vm/run.sh`, pulled for `linux/s390x`.
- Cross-machine check (`vm/cross-machine.sh`): Docker Desktop on Apple silicon running the pinned
  `debian:trixie-slim` image for `linux/amd64` (x86-64 user space under emulation; the Linux VM's
  kernel is `7.0.14-linuxkit`, arm64, little-endian), `--privileged` for loop mounts
  ([docker run, privileged](https://docs.docker.com/reference/cli/docker/container/run/#privileged));
  trixie's e2fsprogs 1.47.2-3+b12, btrfs-progs 6.14-1 and xfsprogs 6.13.0-2+deb13u1 made the
  images.
- Byte order of the guest read with `od -An -tx2` on a known two-byte value, which prints in the
  host's byte order: BusyBox 1.37.0 `od` (Debian `busybox-static` 1:1.37.0-6+b9), as GNU `od` does
  ([coreutils, od invocation](https://www.gnu.org/software/coreutils/manual/html_node/od-invocation.html)).
- virtme-ng 1.42 (`vm/kasan-requirements.txt`), `virtme/architectures.py` `Arch_s390x` (machine
  `s390-ccw-virtio`, `-cpu host` under KVM, console `ttysclp0`) and `virtme/commands/run.py`
  (`--blk-disk NAME=PATH` sets `serial=NAME`; `vng --disk PATH` passes the path as the name).
  <https://github.com/arighi/virtme-ng/tree/v1.42>.
- Linux 6.12.116 `arch/s390/kvm/kvm-s390.c` (lines 4776, 4786, 4806 call `__kvm_faultin_pfn()`,
  `KVM_PFN_ERR_NEEDS_IO` and `kvm_release_faultin_page()`, not declared in that release), the
  reason `vm/kasan-s390x.config` sets `CONFIG_KVM=n`; `arch/s390/Kconfig` for KASAN, KASAN_VMALLOC
  and KFENCE on s390. The tarball is the KASAN pin of `.github/workflows/kasan.yml`, SHA-256
  `cb3ed3dfdd47e6ade49dc933db334fd86e24cadee920da612c262b0e9b6a511b`, checked on the instance.
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/arch/s390/kvm/kvm-s390.c?h=v6.12.116>.
- glibc's s390x `struct statfs` (`/usr/include/s390x-linux-gnu/bits/statfs.h`, Ubuntu 24.04's
  glibc 2.39): `unsigned int f_type; unsigned int f_bsize;`, unlike x86-64's `__fsword_t` (long);
  the reason `layer_mounted()` in `python/src/moobfs/domain.py` misreads it on s390x
  ([statfs(2)](https://man7.org/linux/man-pages/man2/statfs.2.html), "f_type ... __fsword_t").
- Landlock in the KASAN kernels (`vm/kasan.config`): Linux 6.12.116 `security/landlock/Kconfig`
  (`SECURITY_LANDLOCK` depends on `SECURITY`, selects `SECURITY_PATH` and `SECURITY_NETWORK`) and
  `security/Kconfig` (`LSM`, the ordered list of enabled LSMs);
  [Landlock: unprivileged access control](https://docs.kernel.org/6.12/userspace-api/landlock.html).
  KASAN workflow run 42672003438 (2026-11-09, `a223da1`) printed `LANDLOCK_SKIPPED: this kernel
  has no Landlock` in both legs, 6.12.116 and 7.3.3.

## 54. The port to Ubuntu 26.04's Linux 7.0 (ADR-0034, ADR-0036, journal 0281)

- Ubuntu's kernel source for 26.04, tag `Ubuntu-7.0.0-43.43` (upstream base 7.0.14, `Makefile`),
  read on 2026-11-10: `fs/namei.c` (`vfs_create()` calling `->create(..., true)`, the `->create`
  of `lookup_open()` with `open_flag & O_EXCL`, `vfs_mkdir()`, `vfs_rmdir()`, `vfs_symlink()`,
  `lookup_one()`, `start_renaming_dentry()`), `include/linux/fs.h` (`struct inode_operations`
  `.create` with `bool`, `i_ino` as `unsigned long`), `fs/locks.c` (`kernel_setlease()` returning
  `-EINVAL` without `->setlease`), `fs/stat.c` (`vfs_getattr()` with no `AT_GETATTR_NOSEC`) and
  `include/linux/backing-file.h` (the kiocb `end_write`).
  <https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/tree/?h=Ubuntu-7.0.0-43.43>.
- Linux 7.3.3 `Documentation/filesystems/porting.rst`, the entries between 7.0.14 and 7.3.3
  (`.create` without `excl`, `lock_rename()` removed, `lookup_one_qstr_excl()` unexported).
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Documentation/filesystems/porting.rst?h=v7.3.3>.
- Linux 7.0.14, kernel.org tarball for the KASAN leg, SHA-256
  `de9999b784d2293f00d39c62d8f92a08ab8a54bc4e80ffd250a0c09cb07a0f98` in
  <https://cdn.kernel.org/pub/linux/kernel/v7.x/sha256sums.asc>.
- Ubuntu archive, read on 2026-11-10: `dists/resolute-updates` and `resolute-security`
  (`linux-generic` `7.0.0-43.43`; `linux-image-7.0.0-43-generic`, `linux-modules-7.0.0-43-generic`,
  `linux-headers-7.0.0-43-generic`, `linux-headers-7.0.0-43`), `dists/resolute-proposed`
  (`7.0.0-44.44`), `dists/noble-updates` (`linux-generic-hwe-24.04` `7.0.0-42.42~24.04.1`).
  <http://archive.ubuntu.com/ubuntu/dists/>. The kernel changelog of `7.0.0-43.43`:
  <https://changelogs.ubuntu.com/changelogs/pool/main/l/linux/linux_7.0.0-43.43/changelog>.
  Ubuntu's kernel lifecycle (HWE rolling model): <https://ubuntu.com/kernel/lifecycle>.
- The `ubuntu:26.04` image, pinned by digest
  `sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c` (Docker Hub, 2026-11-10).
- Python 3.14 `compression.zstd`, which `vm/stage-modules.py` uses for Ubuntu's `.ko.zst` modules:
  <https://docs.python.org/3.14/library/compression.zstd.html>.
- DKMS `BUILD_EXCLUSIVE_KERNEL`, a regular expression on the kernel release (`dkms(8)`), which the
  series entry `7.0.0-*-generic` becomes as `7\.0\.0-[0-9]+-generic`:
  <https://github.com/dkms-project/dkms/blob/main/dkms.8.in>.

## 55. Regression tests for Part B of the review register (journal 0283)

- Linux kernel documentation, "Fault injection capabilities infrastructure"
  (`Documentation/fault-injection/fault-injection.rst`, Linux 6.12): `failslab` with
  `probability`, `interval`, `times` (decremented on each injected failure, read back by
  `tests/fallbackfault.c` to prove a fault fired), `task-filter` with `/proc/<pid>/make-it-fail`
  (faults for the test's own task only) and the stack-trace filter `require-start`/`require-end`
  set to the address range of one function from `/proc/kallsyms`. Same document as journal 0096,
  used here in probability mode instead of `fail-nth`, because `xa_store()` retries a failed
  node allocation once (`lib/xarray.c`, `__xa_store()` and `__xas_nomem()`, Linux 6.12: a
  `GFP_NOWAIT` attempt inside the lock, then one with the caller's flags), so a single injected
  failure is absorbed. <https://www.kernel.org/doc/html/v6.12/fault-injection/fault-injection.html>,
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/lib/xarray.c?h=v6.12.111>.
- Linux man-pages [`dlsym(3)`](https://man7.org/linux/man-pages/man3/dlsym.3.html) (`RTLD_NEXT`)
  and [`ld.so(8)`](https://man7.org/linux/man-pages/man8/ld.so.8.html) (`LD_PRELOAD`): the
  interposition of `tests/fake-query2.c`, which stands in for the layer's `statfs` type and
  `QUERY2` answers so that `tests/tools-uapi.sh` can feed the CLI records the module never
  produces. Under AddressSanitizer the runtime's own interceptors reach the preloaded library
  through `RTLD_NEXT`; with GCC's shared runtime, `verify_asan_link_order=0`
  ([AddressSanitizer flags](https://github.com/google/sanitizers/wiki/AddressSanitizerFlags)).
- util-linux [`setpriv(1)`](https://man7.org/linux/man-pages/man1/setpriv.1.html) (`--groups`,
  `--reuid`, `--regid`): the supplementary group given to root and to the control run of
  `tests/tools-uid.sh`.
- e2fsprogs [`mke2fs(8)`](https://man7.org/linux/man-pages/man8/mke2fs.8.html) `-d` (populate an
  image from a directory) and [`mount(8)`](https://man7.org/linux/man-pages/man8/mount.8.html)
  `nosymfollow` (Linux 5.10 and later): the two images of `scripts/test-image-setup.sh`, as in the
  hand check of journal 0211.
- POSIX shell [`case` patterns](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html#tag_19_09_04_05)
  and bracket expressions: the filter that `scripts/test-steps-filter.sh` runs as the workflows
  have it; the explicit letter list instead of a range keeps it independent of the locale's
  collation (journal 0211, merge note).

## 56. Releases under immutable releases; the next version number (journal 0284)

- GitHub Docs, "Immutable releases" (best practices: "Create the release as a draft. Attach all
  associated assets to the draft release. Publish the draft release.") and "Managing releases in
  a repository" (with immutable releases on, "you cannot add, replace, or delete assets after a
  release is published, and you cannot move or delete its tag while the release exists"), read
  through Context7 (`/github/docs`) on 2026-11-11:
  <https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases>,
  <https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository>.
  The repository setting was read with `gh api repos/studiomoob/llmoobfs/immutable-releases`.
- slsa-github-generator v2.1.0, `.github/workflows/generator_generic_slsa3.yml` (read from the
  tag; Context7 has no entry for it): inputs `upload-assets`, `upload-tag-name`,
  `draft-release`, `provenance-name`, output `provenance-name`; the signed provenance is stored
  as a workflow artifact of that name (`actions/upload-artifact`), and its `upload-assets` job
  attaches it with `softprops/action-gh-release` v2.2.1 by tag name. The REST lookup of a release
  by tag does not return drafts; whether that action finds the draft or creates a second release
  was not established, so `release.yml` sets `upload-assets: false` and attaches the provenance
  itself.
  <https://github.com/slsa-framework/slsa-github-generator/blob/v2.1.0/.github/workflows/generator_generic_slsa3.yml>.
- `actions/download-artifact` v8.0.2 (commit `9000827ccba6bdab643e8b6fd33ac0654aef8333`), pinned
  by hash as `scripts/check-pins.sh` and Scorecard expect:
  <https://github.com/actions/download-artifact/releases/tag/v8.0.2>.
- GitHub CLI manual, `gh release create --draft --verify-tag --prerelease`, `gh release upload
  --clobber`, `gh release edit --draft=false`: <https://cli.github.com/manual/gh_release>.
- actionlint 1.7.7 (the image of journal 0211, pinned by digest), which runs shellcheck over
  each `run:` block: <https://github.com/rhysd/actionlint>.
- Semantic Versioning 2.0.0, items 6 and 7 (patch for backwards-compatible bug fixes, minor for
  new backwards-compatible functionality): the reason the next tag is `0.6.0`, not `0.5.1`, and
  that `0.6.1` and `0.6.2` are patches (journals 0300, 0301).
  <https://semver.org/spec/v2.0.0.html>.
- For the SELinux test of finding 0114 item 8 (same journal): Linux 6.12.111
  `security/selinux/hooks.c`, `selinux_file_permission()` (no check when the current SID opened
  the file) and `__file_has_perm()` (`fd { use }` from the current SID to the opener's SID before
  the object's own permission), and `flush_unauthorized_files()` (descriptors a new domain may
  not use are replaced at exec), read for this:
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/security/selinux/hooks.c?h=v6.12.111>.
  The test policy follows the structure of `policy/test_overlayfs.te` in SELinuxProject's
  selinux-testsuite, as journal 0104 did.
- For why that test could not work and the limit it found (same journal, night): the same
  `hooks.c`, `selinux_file_alloc_security()` (a file's SID is `current_sid()` at allocation, not
  the credentials passed to `dentry_open()`); Linux 6.12 `fs/overlayfs/readdir.c`
  `ovl_dir_open()` and `fs/overlayfs/file.c` `ovl_open_realfile()`, which open the real file
  under `ovl_override_creds()`:
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/overlayfs?h=v6.12.111>.

## 57. apt with retries and a fallback Ubuntu mirror (journal 0285)

- APT's sources, read through Context7 (`/debian/apt`) on 2026-11-11: `Acquire::Retries`
  (default 3 in `apt-pkg/acquire-item.cc`, retried with exponential backoff in
  `apt-pkg/acquire-worker.cc`), `Acquire::http::Timeout` (a per-I/O inactivity timeout, 30 s by
  default, `methods/http.cc`), and `APT::Update::Error-Mode` (`apt-pkg/update.cc`: with `any`, a
  transient failure to fetch an index is an error instead of a warning that keeps old indexes):
  <https://github.com/debian/apt>; the options are documented in
  [apt.conf(5)](https://manpages.debian.org/trixie/apt/apt.conf.5.en.html), and the deb822 source
  format in [sources.list(5)](https://manpages.debian.org/trixie/apt/sources.list.5.en.html).
- The kernel.org mirror of the Ubuntu archive, <http://mirrors.edge.kernel.org/ubuntu/>, checked
  on 2026-11-11: `InRelease` of `resolute`, `resolute-updates`, `resolute-security`, `noble`,
  `noble-updates` and `noble-security` answer 200, and the pool paths of the four pinned packages
  (`linux-image-7.0.0-43-generic`, from `linux-signed`; `linux-modules-7.0.0-43-generic`;
  `linux-headers-7.0.0-43-generic`; `linux-headers-7.0.0-43`, all `7.0.0-43.43`) answer 200.
  `kernel.org` is served by other nameservers (Constellix) than `ubuntu.com` (Canonical's).
  apt verifies its `InRelease` against `/usr/share/keyrings/ubuntu-archive-keyring.gpg`.
- Debian's snapshot archive, <https://snapshot.debian.org/>, and its machine API
  (`/mr/binary/<package>/`), checked on 2026-11-12 (journal 0284): sid moved from `7.3.3-1` to
  `7.3.4-1` of `linux` (<https://sources.debian.org/api/src/linux/>) and dropped
  `linux-image-7.3.3+deb14-amd64`; the snapshot of `20261110T000000Z` still serves it and its
  dependencies (`linux-binary-`, `linux-modules-`, `linux-headers-7.3.3+deb14-common`,
  `linux-kbuild-7.3.3+deb14`). The `check-valid-until=no` option of
  [sources.list(5)](https://manpages.debian.org/trixie/apt/sources.list.5.en.html) lets apt use an
  expired `InRelease`; its signature is still checked.

## 58. Lower files opened as the mounter (journal 0286, ADR-0037)

- Linux 6.12.116 `fs/overlayfs/file.c` `ovl_open_realfile()` and `fs/overlayfs/readdir.c`
  `ovl_dir_open_realfile()`, which open the real file under `ovl_override_creds()`;
  `fs/backing-file.c` `backing_file_open()`; `security/selinux/hooks.c`
  `selinux_file_alloc_security()` (`fsec->sid = current_sid()`):
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/?h=v6.12.116>.

## 59. Debian's 7.3.4 (journal 0287)

- Debian's `linux` 7.3.4-1 in sid, <https://sources.debian.org/api/src/linux/>, checked on
  2026-11-12; the snapshot archive's machine API,
  `https://snapshot.debian.org/mr/binary/linux-image-7.3.4+deb14-amd64/7.3.4-1/binfiles?fileinfo=1`,
  first saw `linux-headers-7.3.4+deb14-amd64` at `20261111T143227Z` and
  `linux-image-7.3.4+deb14-amd64` (from `linux-signed-amd64`) at `20261111T202414Z`, so the
  snapshot of `20261112T000000Z` serves both.
- kernel.org's `sha256sums.asc` for v7.x, <https://cdn.kernel.org/pub/linux/kernel/v7.x/sha256sums.asc>,
  checked on 2026-11-12: `linux-7.3.4.tar.xz`
  `b11b6df8295e8e991ff040b71aaa4994a8b55caa23b6b092907f195b5840fd1f`.

## 60. The release rehearsal (journal 0288)

- GitHub REST API, "Enable immutable releases" (`PUT /repos/{owner}/{repo}/immutable-releases`)
  and "Set GitHub Actions permissions for a repository"
  (`PUT /repos/{owner}/{repo}/actions/permissions`),
  <https://docs.github.com/en/rest/repos/repos> and
  <https://docs.github.com/en/rest/actions/permissions>, used on 2026-11-12.
- sigstore-python 4.5.1, <https://pypi.org/project/sigstore/>, `sigstore verify github`.
- slsa-verifier v2.7.1, <https://github.com/slsa-framework/slsa-verifier/releases/tag/v2.7.1>,
  binary checked against <https://github.com/slsa-framework/slsa-verifier/blob/main/SHA256SUM.md>
  (`946dbec729094195e88ef78e1734324a27869f03e2c6bd2f61cbc06bd5350339  slsa-verifier-linux-amd64`).

## 61. Tests for the recorded exceptions V8 and 0114 item 6 (journal 0289)

- Linux 6.12.116, the KASAN kernel, read for the design:
  `fs/open.c` `vfs_fallocate()` and `fs/namei.c` `may_delete()`, `vfs_unlink()` and
  `vfs_rename()` (their `IS_SWAPFILE()` checks on the inode they are given);
  `mm/swapfile.c` (`S_SWAPFILE` set by `swapon` and cleared by `swapoff`, `read_swap_header()`)
  and `include/linux/swap.h` (`union swap_header`); `mm/vmscan.c` `drop_slab()` (the shrinkers
  run in the task that writes `drop_caches`); `fs/namespace.c` (`cleanup_mnt()` as task work of
  the unmounting task); `fs/dcache.c` `d_delete()` and `dentry_free()`;
  `kernel/rcu/tree_plugin.h` `rcu_flavor_sched_clock_irq()` (a tick outside a read-side section
  reports a quiescent state under preemptible RCU):
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/?h=v6.12.116>.
- rt-tests' `cyclictest`, the model of the latency probe (a real-time thread sleeping to an
  absolute time and recording how late it wakes up):
  <https://git.kernel.org/pub/scm/utils/rt-tests/rt-tests.git/>; the Linux documentation of
  the soft-lockup detector, considered and not used:
  <https://docs.kernel.org/admin-guide/lockup-watchdogs.html>.
- The Kernel Concurrency Sanitizer (KCSAN), considered for 0114 item 3 and not used:
  <https://docs.kernel.org/dev-tools/kcsan.html>.
- `swapon(2)`, <https://man7.org/linux/man-pages/man2/swapon.2.html>.

## 62. AppArmor (journal 0290)

- Linux 6.12.116 and 6.12.112, read on the test host (the files below are the same in both):
  `security/apparmor/lsm.c` (`apparmor_file_open()`, `apparmor_file_alloc_security()`,
  `common_file_perm()`, the hook table: no xattr, `inode_permission` or backing-file hook),
  `security/apparmor/file.c` (`aa_file_perm()`, `__file_path_perm()`, `aa_path_perm()`),
  `security/apparmor/include/file.h` (`aa_map_file_to_perms()`), `security/apparmor/label.c`
  (`__aa_label_next_not_in_set()`), `security/apparmor/include/lib.h` (`path_mediated_fs()`),
  `fs/backing-file.c` (`backing_file_open()`, `backing_file_read_iter()`,
  `backing_file_write_iter()`), `fs/read_write.c` (`rw_verify_area()`), `fs/readdir.c`
  (`iterate_dir()`), `fs/overlayfs/file.c` (`ovl_open_realfile()`),
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/security/apparmor?h=v6.12.116>.
  Debian 6.12.111's `include/linux/lsm_hook_defs.h` (headers package) for the backing-file hooks.
- The kernel's AppArmor documentation, `Documentation/admin-guide/LSM/apparmor.rst`.
- AppArmor 4.1.0 (Debian 13's `apparmor` package): `apparmor_parser` (`-r`, `-K`, `-Q`), `aa-exec`,
  the profile language of `apparmor.d(5)` and the rule grammar of `parser/mount.cc` and
  `parser/parser_yacc.y`, <https://gitlab.com/apparmor/apparmor> (read through Context7,
  `/gitlab_apparmor/apparmor`, on 2026-11-12); the `abi <abi/4.0>` file of the package.
- virtme-ng (`vng -r`), as in journal 0104.

## 63. The Ubuntu guest's memory (journal 0292)

- Linux 6.12.116, `mm/oom_kill.c` (`out_of_memory()`: `Out of memory and no killable
  processes...`, then `panic("System is deadlocked on memory")`),
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/mm/oom_kill.c?h=v6.12.116>.
- QEMU's `-m` option (guest RAM size), <https://www.qemu.org/docs/master/system/invocation.html>.

## 64. The ext4 lower after fault injection (journal 0293)

- Linux 6.12.116, `fs/ext4/inode.c` (`ext4_evict_inode()`: when `ext4_journal_start()` fails it
  calls `ext4_std_error()` and skips the deletion, `goto no_delete`) and `fs/ext4/ialloc.c`
  (`__ext4_new_inode()`, the same on a failed journal start),
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/ext4?h=v6.12.116>.
- e2fsprogs 1.47.2, `e2fsck(8)`: `-f`, `-y` and the exit codes (0 no errors, 1 errors
  corrected, 4 and above left uncorrected or failed).

## 65. Smack (journal 0294)

- Linux 6.12.116, read on the test host: `security/smack/smack_lsm.c` (`smack_d_instantiate()`,
  `smk_fetch()`, `smack_inode_getsecurity()`, `smack_inode_listsecurity()`,
  `smack_inode_permission()`, `smack_file_ioctl()`, the hook table), `security/smack/Kconfig`,
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/security/smack?h=v6.12.116>.
- The kernel's Smack documentation, `Documentation/admin-guide/LSM/Smack.rst` (rules in `load2`,
  `/proc/self/attr/current`, `SMACK64TRANSMUTE`, `CAP_MAC_OVERRIDE`).
- util-linux `setpriv(1)` (`--reuid`, `--regid`, `--clear-groups`, `--inh-caps`,
  `--bounding-set`), <https://man7.org/linux/man-pages/man1/setpriv.1.html>; in the guest,
  BusyBox's shell ran its own `setpriv` applet for the bare name (journal 0294, round 1).
- virtme-ng (`vng --kconfig --config`, `vng --build`), as in journal 0104.

## 66. The index keeps no pointer to layer inodes (issue #117, journal 0295, ADR-0038)

- Linux 6.12.116, read on the test host, `fs/inode.c`: `find_inode()` (the test runs before the
  `I_FREEING` check, under RCU), `ilookup5()`, `ilookup5_nowait()`, `evict()` (`->evict_inode()`
  before `remove_inode_hash()`), `i_callback()`; the same functions in 7.0.14 and 7.3.4
  (`ilookup5_nowait()` with an `isnew` argument),
  <https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/inode.c?h=v6.12.116>.
- `fs/fuse/inode.c`, `fuse_ilookup()` and `fuse_inode_eq()`, same tree: a cached inode found by
  number with `ilookup5()` from outside the VFS.
- `fs/btrfs/inode.c`, `btrfs_iget_locked()`, `btrfs_find_actor()` and `btrfs_inode_hash()`, same
  tree: an inode hash keyed by number and subvolume root.
- `fs/overlayfs/inode.c`, `ovl_lookup_inode()`, same tree: the hash keyed by the real inode's
  address that the layer used before.
- `include/linux/rcupdate.h`, `kfree_rcu()`, and `Documentation/core-api/xarray.rst` ("Takes RCU
  read lock: xa_load()"; RCU "to avoid dereferencing freed memory"), same tree.

## 67. Recoll decodes MoobFS typed attributes (journal 0296)

- Recoll, merge request !57, <https://framagit.org/medoc92/recoll/-/merge_requests/57>, closed in
  favour of commit `76ccda94` ("Added optional support for moobfs extended attributes"),
  <https://framagit.org/medoc92/recoll/-/commit/76ccda944936fb64d400b6a24ab04cbd9544e498>:
  `src/internfile/moobfsxattrs.cpp`, `src/internfile/extrameta.cpp`, meson option `moobfs`.
  GPL-2.0-or-later; not vendored.

## 68. SELinux and Smack: mappings, changes, exec and mounters (journal 0298)

- SELinux test suite, commit `a30256ea18f7474183cfb51b5c3f98fd4620882d` (main, read on
  2026-11-16): `tests/mmap/mmap_file_shared.c` (a shared file mapping, `open(O_RDWR)` then
  `mmap(MAP_SHARED)`), `tests/link/`, `tests/rename/` and `tests/setattr/` with their policies
  `policy/test_mmap.te`, `policy/test_link.te`, `policy/test_rename.te` and
  `policy/test_setattr.te`. `tests/mmapfile.c` follows the shared-mapping test; the layer runs
  compare each operation directly and through the layer instead of against a fixed verdict.
  https://github.com/SELinuxProject/selinux-testsuite
- Linux 6.12.116, read on the test host, `security/smack/smack_lsm.c`: `smack_mmap_file()`
  (`SMACK64MMAP`: every rule of the subject with some access must be matched by the mapping
  label's), `smack_bprm_creds_for_exec()` (`SMACK64EXEC`), `smack_set_mnt_opts()` (a mounter
  without `CAP_MAC_ADMIN` gives its label to the filesystem's root and default), the root case
  of `smack_d_instantiate()`, `smack_inode_permission()`; `security/smack/smack_access.c`,
  `smk_access()`; `security/smack/smack.h`, `MAY_ANYREAD`.
- The kernel's Smack documentation, `Documentation/admin-guide/LSM/Smack.rst`, same tree
  (`SMACK64EXEC`, `SMACK64MMAP`).
- `layer/main.c`, `moobl_fill_super()` (`SB_I_NOEXEC`); `fs/super.c`,
  `mount_capable()` (`FS_USERNS_MOUNT`), Linux 6.12.116.
- util-linux `unshare(1)` (`-U -r -m`), <https://man7.org/linux/man-pages/man1/unshare.1.html>.
- util-linux `sys-utils/setpriv.c` (2.41.5 on the test host; read on GitHub, master, on
  2026-11-16): `PR_SET_KEEPCAPS` and a second `capng_apply()` keep root's effective capabilities
  across the uid change until `execvp()`, so the program setpriv starts is opened with
  `CAP_MAC_OVERRIDE` (journal 0298, round 2).
  <https://github.com/util-linux/util-linux/blob/master/sys-utils/setpriv.c>

## 69. `stat` asks the lower's security hook as the caller (journal 0299, ADR-0040)

- Linux 6.12.116, read on the s390x test host, `fs/stat.c`: `vfs_getattr()` refuses
  `AT_GETATTR_NOSEC`, runs `security_inode_getattr()`, then `vfs_getattr_nosec()`, which marks
  the call `AT_GETATTR_NOSEC`; `security/smack/smack_lsm.c`: `smack_inode_getattr()`,
  `smack_set_mnt_opts()`. Linux 7.0.14 and 7.3.4, `fs/stat.c`, `vfs_getattr()` (hook, then
  `vfs_getattr_nosec()`; no flag), read on 2026-11-16:
  https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain/fs/stat.c?h=v7.3.4
- `fs/overlayfs/inode.c`, `ovl_getattr()` and `ovl_do_getattr()`, the model M8 of journal 0221
  had followed.

## 70. A signed apt repository for the packages (journal 0301, ADR-0041)

- apt 3.0.3 on Debian 13, read on the test host: `/usr/share/apt/default-sequoia.config` (the
  Sequoia policy apt verifies signatures with) and `/usr/share/doc/apt/NEWS.Debian.gz` (2.9.24:
  `Signed-By` and deb822 sources; 2.9.19: Sequoia verification).
- Debian repository format: <https://wiki.debian.org/DebianRepository/Format>.
- `apt-ftparchive(1)`, apt-utils: <https://manpages.debian.org/trixie/apt-utils/apt-ftparchive.1.en.html>.
- `sources.list(5)`, deb822 format and `Signed-By`: <https://manpages.debian.org/trixie/apt/sources.list.5.en.html>.
- `apt-secure(8)`: <https://manpages.debian.org/trixie/apt/apt-secure.8.en.html>.
- Reproducible Builds, `SOURCE_DATE_EPOCH`: <https://reproducible-builds.org/specs/source-date-epoch/>.
- snapshot.debian.org, the Debian archive at a fixed time, which pins the build toolchain of the
  packages so that a tag rebuilds to the same bytes later: <https://snapshot.debian.org/>.
- GnuPG `gpgv` (`--keyring`, `--output`) and `gpg --clearsign`, the signature apt verifies in
  `InRelease`: <https://www.gnupg.org/documentation/manuals/gnupg/>.

## 71. S11: the surfaces of M3 and M4 (journal 0324)

- Linux 6.12.116, read on the test host: `security/selinux/hooks.c` `selinux_inode_getxattr()`
  (checks `FILE__GETATTR` on the file, whatever the attribute name) and
  `security/smack/smack_lsm.c` `smack_inode_getxattr()` (checks `MAY_READ` on the inode, whatever
  the name); `security/apparmor/` and `security/landlock/` define no `inode_getxattr` hook. Used
  to decide that no shipped LSM reaches the per-name refusal of a `QUERY3` projection.
- Linux 6.12.116, `fs/tracefs/inode.c`: `TRACEFS_DEFAULT_MODE` (0700), the access to the
  layer's tracepoints.
- SipHash, the MAC of the `QUERY2` cursor: J.-P. Aumasson and D. J. Bernstein, "SipHash: a fast
  short-input PRF", INDOCRYPT 2012, <https://www.aumasson.jp/siphash/siphash.pdf>; the kernel's
  `include/linux/siphash.h`.

## 72. Kernel upgrade with DKMS (journal 0325)

- DKMS, `dkms(8)`: `AUTOINSTALL` and `BUILD_EXCLUSIVE_KERNEL` in `dkms.conf`, and `dkms
  autoinstall`, which the kernel hook runs for a newly installed kernel:
  <https://manpages.debian.org/trixie/dkms/dkms.8.en.html>; the project:
  <https://github.com/dkms-project/dkms>.
- Debian's kernel hook directories, `/etc/kernel/postinst.d/` (where the `dkms` package installs
  its hook) and `/etc/kernel/header_postinst.d/`, run by the `linux-image-*` and
  `linux-headers-*` maintainer scripts: Debian Linux Kernel Handbook, "Packaging the kernel",
  hook scripts, <https://kernel-team.pages.debian.net/kernel-handbook/ch-packaging.html>.

## 73. kmemleak, the kernel's rules for AI tools, and the mainline build canary (journal 0326)

- kmemleak, the kernel's memory-leak detector: `CONFIG_DEBUG_KMEMLEAK`, the
  `/sys/kernel/debug/kmemleak` file and its `scan` and `clear` commands (`clear` marks the
  current suspects as seen, so later scans report only new ones), and why an object is reported
  only after it is found unreferenced in more than one scan:
  <https://docs.kernel.org/dev-tools/kmemleak.html>; source `mm/kmemleak.c` of the kernel the
  harness builds.
- The kernel's policy on AI coding assistants: `Documentation/process/coding-assistants.rst`
  (only a human adds `Signed-off-by:`; the human submitter is responsible),
  <https://docs.kernel.org/process/coding-assistants.html>, and
  `Documentation/process/generated-content.rst` (disclose tool-generated content; maintainers
  may reject it), <https://docs.kernel.org/process/generated-content.html>.
- The 2026 Maintainers Summit: the room agreed that the `Assisted-by:` requirement, in the
  documentation since 7.0, could be dropped, and suggested putting the information in the cover
  letter (LWN's summary, "not any sort of official communication from the Summit"), J. Corbet,
  "The 2026 Maintainers Summit", LWN, 2026-10-12, <https://lwn.net/Articles/1099594/>. The
  7.4-rc6 `coding-assistants.rst` no longer mentions the tag (read on 2026-12-12).
- The Linux Foundation's policy on generative AI in contributions:
  <https://www.linuxfoundation.org/legal/generative-ai>.
- bcachefs, the out-of-tree precedent for the mainline build canary: marked externally
  maintained in 6.17 and removed in 6.18, "It's now a DKMS module, making the in-kernel code
  stale" (Torvalds), LWN, 2025-09-30, <https://lwn.net/Articles/1040120/>.
- The kernel's mainline tags, read by `vm/mainline-canary.sh` with `git ls-remote`:
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git>.

## 74. Requirements and contracts (ADR-0050; journal 0326)

Read on 2026-12-12: the "Adding New Filesystems" page. The others are cited as the research
report of journal 0326 summarized them, not re-read for this entry.

- "Adding New Filesystems", `Documentation/filesystems/adding-new-filesystems.rst`, as served at
  <https://docs.kernel.org/filesystems/adding-new-filesystems.html> (sidebar 7.4.0-rc6, read on
  2026-12-12): the source of `docs/adding-new-filesystems-checklist.md`. Its origin in the
  LSFMM+BPF 2026 session: LWN, 2026-05-28, <https://lwn.net/Articles/1074557/>.
- The kernel's ABI documentation: the fields `What`, `Date`, `KernelVersion`, `Contact`,
  `Description`, `Users` and the levels `stable`, `testing`, `obsolete`, `removed`,
  <https://docs.kernel.org/admin-guide/abi.html>; the model of `docs/abi/`.
- ELISA's RFC "Add testable code specifications" (G. Paoloni, 2025-09-10),
  <https://patchew.org/linux/20250910170000.6475-1-gpaoloni@redhat.com>, and its reception on
  LKML, <https://lkml.iu.edu/2510.2/08095.html>; the reason ADR-0050 keeps requirements out of
  the source.
- ELISA's out-of-tree requirements and SPDX-based model at LPC 2026,
  <https://lpc.events/event/20/contributions/2319/> and
  <https://elisa.tech/blog/2026/12/02/elisa-at-open-source-summit-europe-2026-recap-from-prague/>;
  drift between requirement and code as the open gap,
  <https://elisa.tech/blog/2025/11/18/elisa-project-at-linux-plumbers-conference-tokyo-japan-2025/>.
- BASIL, requirement-to-test traceability and SPDX export,
  <https://basil-the-fusa-spice.readthedocs.io/en/latest/traceability_export.html>; an
  alternative not taken now.
- The Kubernetes KEP template,
  <https://raw.githubusercontent.com/kubernetes/enhancements/master/keps/NNNN-kep-template/README.md>;
  the source of `docs/proposals/TEMPLATE.md`.

## 76. The AI review pass on each pull request (roadmap E2; journal 0329)

Read on 2026-12-12 unless marked otherwise. The prompts in `tools/ai-review/` are this
project's own; no text is copied from the sources below.

- C. Mason, review-prompts, <https://github.com/masoncl/review-prompts>, MIT licence
  ("Copyright (c) 2025 Chris Mason", `LICENSE`). Read: the README, `kernel/review-core.md`
  (regression analysis that assumes the patch has bugs, a verification task, a report) and
  `kernel/false-positive-guide.md` ("If you cannot prove an issue exists with concrete evidence
  in at least one execution path, do not report it."). The source of the review prompt's shape
  and of the "prove or drop" rule.
- netdev's "NIPA AIR: Running AI Reviews Locally", the classic and Orc modes of review-prompts,
  <https://netdev-ai.bots.linux.dev/ai-local.html> (as summarized by the research notes of
  journal 0326, not re-read).
- Sashiko, <https://github.com/sashiko-dev/sashiko>, Apache-2.0: parallel specialist stages
  followed by verification stages that validate or disprove contested concerns. The source of
  the single-focus passes and the separate verifier.
- Google Cloud, "Lessons from building Sashiko, an agentic code review system", 2026-11-18,
  <https://cloud.google.com/blog/products/application-development/lessons-from-building-sashiko-an-agentic-code-review-system>:
  "Neither a bug claim nor a dismissal is accepted without concrete code proof across all call
  sites"; per-tree notes. The source of `verify.md`'s symmetric rule and of `notes.md`.
- BPF CI's AI review, `kernel-patches/vmtest`, `ci/claude/README.md`,
  <https://github.com/kernel-patches/vmtest/blob/master/ci/claude/README.md> ("a LLM must never
  make an Ack/Nack decision"; reviews posted as pull request comments), and a review's closing
  line "Please fix the bug or email reply why it's not a bug.", LKML, June 2026,
  <https://lkml.iu.edu/2606.3/01541.html> (as quoted by the research notes of journal 0326). The
  source of "fix or explain" and of "never blocking".
- S. Heelan, "How I used o3 to find CVE-2025-37899", 2025-05-22,
  <https://sean.heelan.io/2025/05/22/how-i-used-o3-to-find-cve-2025-37899/> (8 of 100 runs found
  the known bug on the small input; as summarized by the research notes of journal 0326). The
  reason a kernel change gets two review runs.
- GitHub, "Keeping your GitHub Actions and workflows secure: preventing pwn requests",
  <https://securitylab.github.com/resources/github-actions-preventing-pwn-requests/> (not
  re-read for this entry): why no workflow runs an agent holding a secret on a fork's code.

## 77. Regression tests for the CVE classes of stacked filesystems (roadmap E3, journal 0330)

Kernel sources read on 2026-12-12 from the stable tree at tag `v6.12.116`
(<https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain/?h=v6.12.116>), the
upstream kernel of the KASAN harness, to state what `tests/stackcve.c` expects:

- `fs/xattr.c`: `xattr_permission()` (no VFS restriction for `security.*`; `trusted.*` needs
  `CAP_SYS_ADMIN`) and `vfs_setxattr()`, which converts `security.capability` with
  `cap_convert_nscap()` before calling the filesystem, so the layer's handler receives a value
  already converted for the caller.
- `security/commoncap.c`: `cap_convert_nscap()` (`capable_wrt_inode_uidgid(CAP_SETFCAP)`, the v2
  shortcut for a caller privileged over the superblock's namespace, the v3 root id from the
  caller's namespace), `cap_inode_setxattr()` and `cap_inode_removexattr()`.
- `fs/posix_acl.c`: `vfs_set_acl()` and `set_posix_acl()` (the owner check);
  `fs/ioctl.c`: `vfs_fileattr_set()` (the owner check).
- `fs/proc/root.c`: `proc_fill_super()` sets `s_stack_depth = FILESYSTEM_MAX_STACK_DEPTH`, which
  refuses any stacking filesystem that honours the cap; `fs/overlayfs/super.c` (`ovl_lower_dir()`
  and the depth check of `ovl_get_lowerstack()`) and `fs/overlayfs/params.c`
  (`ovl_mount_dir_check()`) for the overlay cases of the step.

The CVEs are cited as the research of journal 0326 summarized them, not re-read for this entry:
overlayfs CVE-2015-1328, CVE-2020-16120, CVE-2021-3493 (fix: `cap_convert_nscap()` moved into
`vfs_setxattr()`, commit 7c03e2cda4a5), CVE-2023-0386, CVE-2023-2640 and CVE-2023-32629
("GameOver(lay)"); eCryptfs CVE-2016-1583 (stacking on procfs). Their pages:
<https://nvd.nist.gov/vuln/detail/CVE-2015-1328>, <https://nvd.nist.gov/vuln/detail/CVE-2020-16120>,
<https://ubuntu.com/security/CVE-2021-3493>, <https://nvd.nist.gov/vuln/detail/CVE-2023-0386>,
<https://www.wiz.io/blog/ubuntu-overlayfs-vulnerability>,
<https://nvd.nist.gov/vuln/detail/CVE-2016-1583>. The model of one regression test per CVE class
is LTP's `cve-*` tests (<https://github.com/linux-test-project/ltp>), also from that research.

## 78. Multi-mode harness (roadmap E4, journal 0331)

- unionmount-testsuite, originally by David Howells, maintained by Amir Goldstein,
  <https://github.com/amir73il/unionmount-testsuite>: the same tests run with no union (`--no`,
  a baseline on a plain filesystem), over an overlay (`--ov`), a nested overlay (`--ovov`) and a
  read-only lower (`--squashfs`). The model of `tests/multimode.c` and `vm/suite-multimode.sh`:
  plain, layer, read-only plain and layer over read-only; nested is refused by the layer.
- The overlayfs documentation, <https://docs.kernel.org/filesystems/overlayfs.html>, which names
  the testsuite and its `./run --ov --verify` invocation.
- `fs/namei.c` of Linux v6.12: `vfs_mknod()` returns `EPERM` for a directory without `->mknod`
  and `vfs_tmpfile()` returns `EOPNOTSUPP` without `->tmpfile` (the layer's `mkfifo` and
  `O_TMPFILE` answers); `filename_create()` reports `EEXIST` for a positive name before the
  `mnt_want_write()` error, and `do_unlinkat()` takes `mnt_want_write()` before the lookup of the
  last name, so a read-only mount answers `EROFS` where the layer, whose own mount is writable,
  first answers `ENOENT` (the read-only pair's expected differences).
- Read on 2026-12-12 for the XFS directory-size finding of the first run (journal 0331), from the
  stable tree at tag `v6.12.116`
  (<https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain/?h=v6.12.116>):
  `fs/xfs/xfs_iops.c` (`xfs_vn_getattr()` reports `XFS_ISIZE()`; `xfs_setup_inode()` writes the
  VFS `i_size` once), `fs/xfs/xfs_inode.h` (`XFS_ISIZE()`: `i_disk_size` for anything but a
  regular file), `fs/xfs/xfs_inode.c` (`xfs_icreate()`), `fs/xfs/xfs_icache.c`,
  `fs/xfs/libxfs/xfs_inode_util.c`, `fs/xfs/libxfs/xfs_dir2.c` and `fs/xfs/libxfs/xfs_dir2_sf.c`
  (directory changes update `i_disk_size` only), `fs/xfs/xfs_symlink.c` (a symlink's `i_size` is
  written); `fs/ext4/namei.c` (`ext4_append()`) and `fs/ext4/inode.c` (`ext4_getattr()`);
  `fs/btrfs/inode.c` (`btrfs_i_size_write()` on directory changes, `btrfs_getattr()`); the prior
  art `fs/overlayfs/inode.c` (`ovl_getattr()`, the whole answer from the real filesystem's
  `getattr`) and `fs/ecryptfs/inode.c` (`ecryptfs_getattr()`, the size from its own inode, as
  MoobFS does).
- The fix of `moobl_getattr()` (journal 0331, section "Fix"), read in the same `v6.12.116` tree:
  `ovl_getattr()` (`fs/overlayfs/inode.c:156`), whose answer is the real filesystem's `getattr`,
  size included, the model of the fix; `xfs_vn_getattr()` (`fs/xfs/xfs_iops.c:574`, size at
  line 592: `stat->size = XFS_ISIZE(ip)`, blocks at line 602 from `i_nblocks`);
  `XFS_ISIZE()` (`fs/xfs/xfs_inode.h:189-194`); `xfs_setup_inode()` (`fs/xfs/xfs_iops.c:1287`,
  `i_size_write(inode, ip->i_disk_size)` at line 1300); `vfs_getattr_nosec()` (`fs/stat.c:136-172`:
  the answer is zeroed and `STATX_BASIC_STATS`, which holds `STATX_SIZE`, is set in its result
  mask before the filesystem's `getattr` runs, whatever the caller's request mask).

## 79. E5: variant analysis of past fixes with an LLM (journal 0332)

The method of the pilot, and the kernel code its candidates were argued from. The two Project
Zero posts are cited from the assistant's knowledge, not re-read in this session; the kernel
sources were read in Linux 6.12.112 (the partial tree kept outside the repository for reviews).

- Project Zero, "Project Naptime: Evaluating Offensive Security Capabilities of Large Language
  Models" (2024-06), <https://googleprojectzero.blogspot.com/2024/06/project-naptime.html>: a
  model with tools whose findings count only when a reproducer runs.
- Project Zero and Google DeepMind, "From Naptime to Big Sleep: Using Large Language Models To
  Catch Vulnerabilities In Real-World Code" (2024-11),
  <https://googleprojectzero.blogspot.com/2024/10/from-naptime-to-big-sleep.html>: variant
  analysis, starting from fixed bugs and looking for the same pattern left elsewhere; the model
  of ROADMAP item E5.
- `generic_file_rw_checks()`, `vfs_copy_file_range()` and `do_clone_file_range()`
  (`fs/read_write.c`, `fs/remap_range.c`): the `O_APPEND` test on the output file, made by the
  VFS on the layer's file and again on the backing file (`tests/setfl-copy.c`).
- `dentry_path_raw()` (`fs/d_path.c`), whose buffer bounds the name it can build
  (`tests/longpath.c`).
- The VFS's open, attribute and permission paths (`fs/open.c`, `fs/namei.c`, `fs/attr.c`,
  `include/linux/fs.h`) and overlayfs (`fs/overlayfs/`), the stacked filesystem each candidate
  was compared with: which checks the VFS makes on the layer's own inode and which ones a
  stacked filesystem must make on the lower inode itself.

## 80. Can a commit show that an AI agent signed it off? (roadmap E6, journal 0333)

Read on 2026-12-12 by AI research subagents (Claude Code), through a fetch tool that summarizes
pages; items marked "search" were seen only in search results.

- The kernel's `Documentation/process/coding-assistants.rst` (sidebar 7.4.0-rc6): "AI agents MUST
  NOT add Signed-off-by tags", <https://docs.kernel.org/process/coding-assistants.html>; its git
  history, including commit 1e035297ffda "docs: remove Assisted-by references" (2026-10-14: the
  tag's "absence says nothing about how a patch was made"),
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/log/Documentation/process/coding-assistants.rst>.
- S. Levin, "docs: add AGENTS.md as a symlink to README", posted 2026-09-24, mainline commit
  90d9f76ccb72,
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=90d9f76ccb72ec024ef476b4229f3dd1957d7b26>;
  its test of two agents, one of which added a Signed-off-by for the user without guidance.
- The DCO GitHub App: sign-off regex, author/committer match, bot accounts skipped,
  `Co-authored-by` ignored, <https://github.com/dcoapp/app> and `lib/dco.js` in it.
- LFX EasyCLA co-author compliance (unknown co-authors fail when the check is on),
  <https://docs.linuxfoundation.org/lfx/easycla/v2-current/easycla-and-co-author-compliance-guide>.
- Tool attribution settings and markers: Claude Code `attribution` settings and child-shell
  environment, <https://code.claude.com/docs/en/settings-reference#attribution>,
  <https://code.claude.com/docs/en/env-vars>, and its self-hosted runner's git identity and
  signing, <https://code.claude.com/docs/en/self-hosted-environments-deploy>; OpenAI Codex
  attribution in source (`codex-rs/ext/git-attribution`), <https://github.com/openai/codex>;
  GitHub Copilot cloud agent, <https://docs.github.com/en/copilot/responsible-use/copilot-coding-agent>,
  <https://blog.github.com/changelog/2026-04-03-copilot-cloud-agent-signs-its-commits/>,
  <https://blog.github.com/changelog/2026-03-20-trace-any-copilot-coding-agent-commit-to-its-session-logs/>;
  Cursor's co-author trailer and opt-out (forum, no official page found),
  <https://forum.cursor.com/t/disable-auto-co-authored-by-cursor-on-agent-commits-or-make-it-opt-in/168258>;
  Aider, <https://aider.chat/docs/git.html>; Amp, <https://ampcode.com/docs/markdown/cli/settings>;
  Gemini CLI's shell environment,
  <https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/shell.md>.
- Checks other projects run: ComfyUI's `check-ai-co-authors.sh`,
  <https://raw.githubusercontent.com/Comfy-Org/ComfyUI/master/.github/scripts/check-ai-co-authors.sh>;
  the NixOS discussion and pull request,
  <https://discourse.nixos.org/t/should-we-add-ai-tool-co-authored-by-linting-to-ci/80177>,
  <https://github.com/NixOS/nixpkgs/pull/566358>; commit-check's `--ai-attribution`,
  <https://github.com/commit-check/commit-check>. Policy without a check: QEMU,
  <https://patchew.org/QEMU/20250616092241.212898-1-armbru@redhat.com/20250616092241.212898-4-armbru@redhat.com>;
  Gentoo, <https://lwn.net/Articles/970072/>.
- Measurements of disclosure: A. Nesbitt, "A year of AI disclosure in critical packages",
  2026-08-06, <https://nesbitt.io/2026/08/06/a-year-of-ai-disclosure-in-critical-packages.html>;
  "The AI Attribution Paradox", <https://arxiv.org/html/2512.00867v1>.

## 81. FUSE, as measured against the module's design (ADR-0052, journal 0336)

Read on 2026-12-12; the pull requests through mailing-list archives, the documentation on
docs.kernel.org.

- M. Szeredi, "[GIT PULL] fuse update for 6.9" (2024-03-14), passthrough mode for regular file I/O,
  <https://lkml.iu.edu/hypermail/linux/kernel/2403.1/07011.html>; the kernel's
  `Documentation/filesystems/fuse-passthrough.rst` (setup requires `CAP_SYS_ADMIN` in the daemon),
  <https://kernel.org/doc/html/v6.17/filesystems/fuse-passthrough.html>.
- M. Szeredi, "[GIT PULL] fuse update for 6.14" (2025-01-29), FUSE over io_uring by B. Schubert,
  <https://lkml.iu.edu/hypermail/linux/kernel/2501.3/05151.html>; its design document,
  <https://docs.kernel.org/7.3/filesystems/fuse/fuse-io-uring.html>.
- `struct fuse_in_header` (uid, gid, pid of the caller) in `include/uapi/linux/fuse.h` of the
  kernel used by the build.
- The kernel's `Documentation/filesystems/adding-new-filesystems.rst` ("why FUSE is not
  sufficient"), already cited in §74.

## 82. The lower decides: four checks the layer now leaves to the lower inode (journal 0334)

Kernel sources read: Linux 6.12.112 (the partial tree kept outside the repository for reviews)
and the v7.0 and v7.3 tags of the mainline tree (`raw.githubusercontent.com/torvalds/linux`),
fetched on 2026-12-12 for the functions below; they have the same form in the three series.

- `setattr_prepare()` and `notify_change()` (`fs/attr.c`): `ATTR_KILL_PRIV` ends in
  `security_inode_killpriv()`, called by the filesystem's own setattr on its own inode, with no
  permission check of its own; `__remove_privs()` (`fs/inode.c`) sends it with `ATTR_FORCE`.
- `cap_inode_killpriv()` and `cap_inode_removexattr()` (`security/commoncap.c`): the kernel's
  removal of file capabilities, and the `CAP_SETFCAP` check over the inode's owner that a
  caller's removal must pass (`capable_wrt_inode_uidgid()`).
- `ovl_xattr_set()` and `ovl_setattr()` (`fs/overlayfs/xattrs.c`, `fs/overlayfs/inode.c`):
  overlayfs removes attributes with the mounter's credentials after the VFS checked its own
  inode, whose attributes `ovl_copyattr()` keeps from the upper; the layer's inode can be stale
  (the lower may change behind it), so the layer asks the lower with the caller's credentials.
- `ovl_setattr()` (`fs/overlayfs/inode.c`, 6.12.112, v7.0, v7.3): `get_write_access()` on the
  upper inode around the size change; `vfs_truncate()` and `handle_truncate()` (`fs/open.c`,
  `fs/namei.c`) take it on the inode of the path they were given, the layer's;
  `get_write_access()`, `put_write_access()` and `exe_file_deny_write_access()`
  (`include/linux/fs.h`), the same inline helpers in the three series.
- `may_open()` (`fs/namei.c`) and `do_mmap()` (`mm/mmap.c`), 6.12.112, v7.0, v7.3: the
  append-only checks of an open for writing without `O_APPEND`, of `O_TRUNC` and of a shared
  mapping of a writable file, all made on the inode of the file opened (the layer's);
  `ovl_copyflags()` (`fs/overlayfs/overlayfs.h`) copies `S_APPEND` and `S_IMMUTABLE` from the
  real inode, which the layer does in `moobl_copy_attr()` but not on an RCU-walk revalidation,
  so the layer repeats the checks on the lower inode. `vma->vm_flags` keeps its read-only form
  in the three series (`include/linux/mm_types.h`).
- `ovl_copyfile()` and `ovl_real_fdget_meta()` (`fs/overlayfs/file.c`, 6.12.112): overlayfs
  brings each real file's flags up to date (`ovl_change_flags()`) before a copy, a clone or a
  dedupe; `generic_file_rw_checks()` (`fs/read_write.c`, v7.0, v7.3) still refuses an output
  file open with `O_APPEND`.

## 83. The index: a scheduling point inside one name, and names longer than a page (journal 0335)

Read in Linux 6.12.112: `fs/inode.c` from the partial tree kept outside the repository for
reviews, the other files from the stable tree's `v6.12.112` tag on git.kernel.org.

- `cond_resched()` (`include/linux/sched.h`) and `__cond_resched()` (`kernel/sched/core.c`): a
  scheduling point that may sleep, allowed under a semaphore, not under a spinlock or in an RCU
  read section of a non-preemptible kernel; V2's `cond_resched()` between the entries of one
  name in `domain_drop()`.
- `evict_inodes()` and `invalidate_inodes()` (`fs/inode.c`): a walk under a spinlock drops it
  before `cond_resched()`; the alternative not needed under the index's semaphore.
- `dentry_path_raw()`, `__dentry_path()` and `prepend_name()` (`fs/d_path.c`): the name is built
  from the end of the caller's buffer and `-ENAMETOOLONG` returned when it does not fit; V3's
  `ix_dentry_path()` tries again in a larger buffer.
- `tomoyo_realpath_from_path()` (`security/tomoyo/realpath.c`): the kernel's precedent for a
  path of unknown length, a buffer doubled from one page until the name fits.
- `kvmalloc()` and `__kvmalloc_node_noprof()` (`mm/util.c`): `kmalloc()` first, `vmalloc()` for
  a larger buffer when the slab allocator cannot give it, as the buffers past two pages may need.

## 84. Upstream's fix for the class of P2: backing files and append-only inodes (journal 0334)

Read on 2026-12-12 from the mainline tree's GitHub mirror (git.kernel.org was behind a bot check)
and the stable ChangeLogs on cdn.kernel.org; `fs/backing-file.c` and `include/linux/fs.h` of the
v7.3 and v7.4-rc6 tags.

- Linux commit 19b18e01d036, "backing-file: enforce append-only and immutable backing inodes"
  (2026-10-29; Fixes 4a90451bbc7f, the FUSE passthrough open; Cc stable): `backing_file_open()`
  refuses an open for writing of an immutable backing inode, or of an append-only one without
  `O_APPEND` (`EPERM`); `backing_file_write_iter()` refuses a write on a backing file open with
  `O_APPEND` whose kiocb lost `IOCB_APPEND` when the backing inode is append-only (`EPERM`);
  `backing_file_splice_write()` refuses an `O_APPEND` output on an append-only backing inode
  (`EPERM`); `backing_file_mmap()` refuses a shared mapping of one (`EACCES`). Backported to
  6.12.119, 6.18.63 and 7.3.4.
  [Commit](https://github.com/torvalds/linux/commit/19b18e01d0361ce495be153ecce80b581086ab3f).
  The layer's `moobl_write_iter()` and `moobl_splice_write()` repeat its write and splice checks
  (expression for expression), as `moobl_open()` and `moobl_mmap()` already repeated the open and
  mmap ones, so the layer behaves the same on kernels without the backport.
- Linux commit afa735786a89, "backing-file: pass RWF_NOAPPEND to synchronous writes"
  (2026-11-01; Fixes 73fa7547c70b, which added `RWF_NOAPPEND`; Cc stable): adds `RWF_NOAPPEND`
  to `BACKING_IOCB_MASK`, so that `vfs_iter_write()` on the backing file applies it and the
  backing inode's append-only flag refuses it; before it, a synchronous `pwritev2()` with
  `RWF_NOAPPEND` on an `O_APPEND` file silently appended. Backported to 6.12.120, 6.18.66 and
  7.3.7. [Commit](https://github.com/torvalds/linux/commit/afa735786a89bde4959db52f20e3579de54ec740).
- `do_backing_file_write_iter()` (`fs/backing-file.c`, v7.3, line 217): a synchronous kiocb goes
  to `vfs_iter_write()` with the flags turned back into `RWF_*`, where `RWF_NOAPPEND` has no
  `IOCB_*` bit and is lost; an asynchronous one (Linux AIO, io_uring) is cloned with
  `aio->iocb.ki_flags = flags` and sent to `vfs_iocb_iter_write()`, which does not run
  `kiocb_set_rw_flags()` again, so the write lands at its offset.
- `kiocb_set_rw_flags()` (`include/linux/fs.h`, v7.3, line 3450): `RWF_NOAPPEND` clears
  `IOCB_APPEND` after checking `IS_APPEND()` on the inode of the kiocb's file, the layer's,
  whose flags can be stale.
- `do_splice()` and `do_splice_direct_actor()` (`fs/splice.c`, v6.12): refuse an output file
  open with `O_APPEND` (`EINVAL`), on the layer file's flags; the layer's splice check is
  reached only when an `F_SETFL` races with the call.
  [Source](https://github.com/torvalds/linux/blob/v6.12/fs/splice.c).
## 85. E9: the layer on Linux 7.4, a const idmap in the callbacks (journal 0338)

- Linux v7.4-rc6 (commit `292ac9b693fa`), `Documentation/filesystems/porting.rst`, the mandatory
  entry "All struct mnt_idmap pointers handed to filesystems are const now", and
  `include/linux/fs.h` (`struct inode_operations`, `vfs_create()`, `vfs_mkdir()`),
  `include/linux/xattr.h` (`struct xattr_handler`, `->set`), `include/linux/mnt_idmapping.h`
  (`nop_mnt_idmap` const):
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/Documentation/filesystems/porting.rst?h=v7.4-rc6>.
- The series "fs: port to const struct mnt_idmap", by the VFS maintainer, merged as
  `0f30047dc83f` and pulled for 7.4 as `00b04f4495c3` ("Merge tag 'vfs-7.4-rc1.idmap'"):
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=0f30047dc83fe18fe0b0766134e9c1a67a09a431>,
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=00b04f4495c354cad82f96d41947aa70f71e2cc4>.
  The commits read for the layer: `eb50cbe14ff9` (`->create()`), `566707035a6e` (`->mkdir()`),
  `16d90b57d843` (xattr `->set`), `e2f7f94b5a25` (the `vfs_*()` helpers), `04fcaedd250e`
  (`nop_mnt_idmap` const); the conversion is bottom up, so non-const arguments still reach const
  parameters, which is why only the callbacks the layer installs broke. The in-tree model is
  the same series' change to `fs/overlayfs` and `fs/ecryptfs`: the parameter gains `const`,
  nothing else.
- OpenZFS, commit `d73c359c` "Linux: handle const mnt_idmap in VFS callbacks" (closes
  openzfs/zfs#19507): `MNTIDMAP_CONST`, `const` or empty, in every generated callback prototype,
  and the note that prototype checks spelling the old type fail on 7.4 too
  (`include/os/linux/kernel/linux/idmap_compat.h`, `config/kernel-idmap.m4`):
  <https://github.com/openzfs/zfs/commit/d73c359cd8c265a44121305aea9367ea00a41cbb>.
## 86. A retry for the `PT_FADVISE` check (journal 0339)

- Linux `mm/fadvise.c`, `generic_fadvise()`, `POSIX_FADV_DONTNEED` (one local LRU drain, one
  invalidation, one retry after `lru_add_drain_all()`), and `mm/truncate.c`,
  `mapping_evict_folio()` (a folio that is referenced, dirty, under writeback or locked is
  kept), read in v7.4-rc6 and 7.3.4 (the same `fadvise.c`):
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/mm/fadvise.c?h=v7.4-rc6>,
  <https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/mm/truncate.c?h=v7.4-rc6>.
- The model for the loop is the test's own readahead check (`tests/passthrough.c`,
  `t_fadvise()`, journal 0224), which polls `mincore` 40 times 50 ms apart for its reads.
- The btrfs lockdep report seen under `PT_SWAPFLAG` on 7.3.4: Linux `fs/btrfs/inode.c`
  `btrfs_swap_activate()` (`i_mmap_lock` held across `btrfs_exclop_start()` and
  `btrfs_exclop_finish()`) and `fs/btrfs/fs.c` `btrfs_exclop_finish()` (`sysfs_notify()`), read in
  6.12.116, 7.0.14, 7.3.4 and v7.4-rc6; the upstream report, linux-btrfs, July 2026, "Lockdep
  circular dependency: btrfs_swap_activate() calls sysfs_notify()":
  <https://ratatoskr.run/linux-btrfs/2026/07/17348489/t>.
## 87. Query forms in the Python library: OR, IN, more than four terms (journal 0341)

- Haiku, the Be File System's query evaluation, MIT:
  [`headers/private/file_systems/QueryParser.h`](https://github.com/haiku/haiku/blob/master/headers/private/file_systems/QueryParser.h)
  (`Query::Rewind` pushes both children of an OR, so each OR leaf is scanned with its own index;
  for an AND it keeps the side with the better `Score`; `Equation::GetNextMatching` checks each
  entry of the chosen index against the rest of the expression; nothing removes an entry that
  two OR branches both return, and the branches are not merged into one order) and
  `src/add-ons/kernel/file_systems/bfs/Query.cpp` (the BFS side of that template). Used for the
  shape of `moobfs.forms`: one index run per disjunct, the rest checked per result, and what it
  adds (deduplication and an ordered merge).
- D. E. Knuth, *The Art of Computer Programming*, vol. 3, *Sorting and Searching*, 2nd ed.,
  Addison-Wesley, 1998, §5.4.1 "Multiway merging and replacement selection": a k-way merge keeps
  the k heads in a priority queue (Knuth's tree of losers; here Python's `heapq`,
  <https://docs.python.org/3/library/heapq.html>, a binary heap).
- Keyset pagination ("seek method"): M. Winand, *SQL Performance Explained*, "Paging Through
  Results", <https://use-the-index-luke.com/no-offset>; the project's own `QUERY2` cursor is one
  (docs/spec-query-v2.md §4.1). The library's composite cursor applies the same rule to the
  merged stream: continue after the last (value, inode) returned.

## 88. The security property of the query interface (journal 0342)

Used on 2026-12-14 for the form of `docs/security-property.md`; the substance comes from the
project's own ADR-0011, `docs/spec-query-v2.md` and journal 0312.

- Gerwin Klein, Kevin Elphinstone, Gernot Heiser, June Andronick, David Cock, Philip Derrin,
  Dhammika Elkaduwe, Kai Engelhardt, Rafal Kolanski, Michael Norrish, Thomas Sewell, Harvey Tuch,
  Simon Winwood. "seL4: Formal Verification of an OS Kernel". *Proceedings of the 22nd ACM
  Symposium on Operating Systems Principles (SOSP '09)*, 2009, pp. 207–220,
  [doi:10.1145/1629575.1629596](https://doi.org/10.1145/1629575.1629596). Its statement of what
  the proof assumes (the compiler, the assembly code, the boot code, cache management and the
  hardware) and what it shows is the model for separating hypotheses from the property; MoobFS
  has no proof, and the document says which parts are tested, model-checked or only argued.
- The TLA+ model and its tools are those of §47; the tests cited as evidence are the project's
  own, described in `docs/testing.md`.

## 89. E10: the FUSE opponent and its measurement plan (journal 0343)

Read on 2026-12-14. Kernel sources from the mainline tree's GitHub mirror at the `v7.3` and
`v6.12` tags (`raw.githubusercontent.com/torvalds/linux`); the stable 7.3.y and 6.12.y releases of
the lab hosts were not read file by file, and the run records the exact kernel. libfuse from its
3.18.3 release tarball (SHA-256 `bcd19582c5e30f7fe45dd86a5540e998590aa01903afc7ebcbeea6c8ac5421ee`).
Context7 has no entry for libfuse's C library (only Python bindings), so its sources were read.

- `include/uapi/linux/fuse.h`, v7.3: `struct fuse_in_header` (uid, gid, pid and nothing else of
  the caller); `FUSE_PASSTHROUGH`, `FUSE_OVER_IO_URING`, `FUSE_DEV_IOC_BACKING_OPEN`, the
  `FUSE_IO_URING_CMD_*` commands, `FUSE_EXT_GROUPS`. At v6.12, `FUSE_DEV_IOC_BACKING_OPEN` is
  present and `FUSE_OVER_IO_URING` absent: passthrough without io_uring.
- `fs/fuse/backing.c`, v7.3: opening a backing file for passthrough requires `CAP_SYS_ADMIN`
  ("TODO: relax CAP_SYS_ADMIN once backing files are visible to lsof"), so a per-user daemon has
  no passthrough.
- `fs/fuse/dev_uring.c`, v7.3: the `enable_uring` module parameter, off by default, and
  `FUSE_URING_ZERO_COPY` limited to `CAP_SYS_ADMIN`; `fs/fuse/Kconfig`: `FUSE_PASSTHROUGH` and
  `FUSE_IO_URING` ("also adds request core affinity").
- `fs/fuse/dir.c`, v7.3: `get_create_supp_group()` sends at most one supplementary group, on
  creation in a set-group-ID directory; `fuse_permission()` applies `generic_permission()` with
  `default_permissions`; `fuse_allow_current_process()` and `allow_other`.
- `fs/fuse/ioctl.c`, v7.3: without `FUSE_IOCTL_UNRESTRICTED` (CUSE only) an ioctl carries the size
  encoded in its number and follows no pointer, so `QUERY2` cannot go to a daemon as one ioctl.
- `fs/fuse/acl.c`, v7.3: `__fuse_get_acl()` fails the permission check on any `getxattr` error
  other than `ENODATA` or `ENOSYS`; the opponent answers `ENODATA` for its control file.
- `fs/fuse/xattr.c` and `fs/xattr.c`, v7.3: `fuse_getxattr()` sends the name and the caller's
  buffer size and nothing of the open file; the VFS caps a value at `XATTR_SIZE_MAX` (64 KiB) and
  reports a file system's `ERANGE` at that size as `E2BIG` (lines 812 to 815), which the
  opponent's one-trip query channel treats as "answer too large".
- libfuse 3.18.3: `example/passthrough_ll.c` and `example/passthrough_hp.cc` (the structure of the
  opponent: `O_PATH` descriptors, `default_permissions`, cache timeouts, writeback cache, shared
  backing ids), `lib/fuse_lowlevel.c` (`-o io_uring`, `fuse_req_getgroups()` reading
  `/proc/<pid>/task/<pid>/status`), `lib/fuse_uring.c` (one queue per CPU, its thread pinned with
  `sched_setaffinity()`), `meson.build` (io_uring off without liburing and libnuma),
  `ChangeLog.rst` (passthrough API in 3.17, io_uring in 3.18.0 of 2025-12-18).
  <https://github.com/libfuse/libfuse/releases/tag/fuse-3.18.3>
- B. K. R. Vangoor, V. Tarasov, E. Zadok, "To FUSE or Not to FUSE: Performance of User-Space File
  Systems", FAST 2017: slowdown from imperceptible to 83 % even when optimized, relative CPU use up
  to 31 % more (the abstract's figures).
  <https://www.usenix.org/conference/fast17/technical-sessions/presentation/vangoor>
- K.-J. Cho, J. Choi, H. Kwon, J.-S. Kim, "RFUSE: Modernizing Userspace Filesystem Framework
  through Scalable Kernel-Userspace Communication", FAST 2024: per-core ring buffers between the
  kernel and the daemon, the idea upstream's io_uring transport follows.
  <https://www.usenix.org/conference/fast24/presentation/cho>
- B. Schubert, "fuse: fuse-over-io-uring" (RFC v2, 2024-05-29), as reproduced by LWN: creates per
  second 2.57 times /dev/fuse's with one thread, the gain falling to 1.21 at eight; reads 1.02 to
  3.58 times in the rows quoted. <https://lwn.net/Articles/976031/>
- D. Manno et al., "GUFI: Fast, Secure File System Metadata Search for Both Privileged and
  Unprivileged Users", SC22: "We also developed a FUSE interface for GUFI but were unable to achieve
  satisfactory query performance", and the search-bit hierarchy "requires a careful reproduction of
  the kernel-enforced file access controls by a privileged process".
  <https://zhengqmark.github.io/papers/gufi-sc22.pdf>
- `setpriv(1)` (util-linux): the callers of the property test, with groups and ambient capabilities.
## 90. Agent-tool trials: MCP, Letta Code, agent sandboxes (journal 0344)

- Model Context Protocol, official Python SDK `mcp` 2.3.0 (`Client`, `StdioServerParameters`,
  `call_tool`), the scripted client of the trials: <https://github.com/modelcontextprotocol/python-sdk>.
- The reference MCP filesystem server, `@modelcontextprotocol/server-filesystem` 2.4.3,
  2025.7.1 and 2025.3.28 from npm, read in their `dist/` (`validatePath` of 2025.3.28: a
  `startsWith` comparison, and a `catch` that answers a failed symlink check with the parent
  directory's check; 2.4.3: `resolveAllowedPath`, `MAX_WALK_ENTRIES`, no delete tool):
  <https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem>.
- GHSA-hc55-p739-j48w (CVE-2025-53110, path prefix comparison) and GHSA-q66q-fx2p-7w4m
  (CVE-2025-53109, symbolic links), patched in 0.6.3 and 2025.7.1:
  <https://github.com/modelcontextprotocol/servers/security/advisories/GHSA-hc55-p739-j48w>,
  <https://github.com/modelcontextprotocol/servers/security/advisories/GHSA-q66q-fx2p-7w4m>.
- Letta Code (letta-ai/letta-code, commit `fdd5a40`, 2026-12-14): `src/memory-frontmatter.ts`
  (front matter keys of memfs-v1 and memfs-v2), `src/agent/memory-filesystem.ts`
  (`~/.letta/agents/<id>/memory`), `src/agent/memory-format.ts` (`isCoreMemoryPath`, the
  `system/` prefix), `src/backend/local/system-prompt-compilation.ts`
  (`collectCommittedMemoryFiles`, every file read through `git show` in memfs-v1),
  `src/utils/local-backend-paths.ts`: <https://github.com/letta-ai/letta-code>.
- Claude Code's sandbox runtime (anthropic-experimental/sandbox-runtime, commit `0bbebed`,
  2026-11-12): `src/sandbox/linux-sandbox-utils.ts` (bubblewrap arguments: `--ro-bind / /`,
  writable binds, `--tmpfs` over a denied directory, `--unshare-net/pid/user`,
  `--cap-drop ALL`, `--disable-userns`), `README.md` (the AF_UNIX seccomp filter, x64 and arm64
  only): <https://github.com/anthropic-experimental/sandbox-runtime>. Claude Code's
  documentation, through Context7 (`/websites/code_claude`), pages "Sandboxing" and "Choose a
  sandbox environment": the sandbox covers Bash commands; file tools, MCP servers and hooks run
  outside it unless the whole process is started under `srt`:
  <https://code.claude.com/docs/en/sandboxing>, <https://code.claude.com/docs/en/sandbox-environments>.
- Codex CLI (openai/codex, commit `815ab53`, 2026-12-14): `codex-rs/linux-sandbox/README.md`
  and `src/bwrap.rs` (bubblewrap is the default filesystem sandbox), `src/seccomp.rs` (the
  network filter, and `install_filesystem_landlock_rules_on_current_thread`, the legacy
  Landlock rules: ABI 5, read on `/`, write on `/dev/null` and the writable roots):
  <https://github.com/openai/codex>.
- Landlock: the kernel's `Documentation/userspace-api/landlock.rst` and
  `include/uapi/linux/landlock.h` of 7.3.4 (access rights up to ABI 5, `LANDLOCK_ACCESS_FS_IOCTL_DEV`
  applies to device files only, so an `ioctl` on a directory is not filtered).
- bubblewrap 0.9.0 (`bwrap(1)`): <https://github.com/containers/bubblewrap>; libseccomp's Python
  binding (`python3-seccomp`): <https://github.com/seccomp/libseccomp>.

## 91. Queries under path-based security modules (journal 0346, ADR-0053)

Read on 2026-12-15 for the proposed ADR-0053; sources read, not run. Section number confirmed
at batch integration (other local branches use §73 to §90).

- Linux v7.3.4 (<https://github.com/gregkh/linux/tree/v7.3.4>):
  `security/landlock/fs.c` (the `landlock_hooks[]` list: `file_open`, `file_ioctl` limited to
  device files, path hooks for changes only; no `inode_permission`, `inode_getattr`,
  `inode_getxattr`, `file_permission` or `path_notify` hook), `security/landlock/cred.h`
  (`landlocked()` and `landlock_get_current_domain()`, static inline in a private header) and
  `security/landlock/cred.c`, `include/uapi/linux/landlock.h` (access rights up to
  `LANDLOCK_ACCESS_FS_RESOLVE_UNIX`, the "beneath" scope of `READ_DIR`, and the warning on
  actions not yet restrictable), `security/apparmor/lsm.c` (`inode_getattr`, `file_open`,
  `getselfattr`; no `inode_getxattr`), `security/tomoyo/tomoyo.c` (`inode_getattr`, `file_open`,
  `file_ioctl` by path and command), `security/security.c` (which `security_path_*` hooks are
  exported), `fs/open.c` (`O_PATH` returns before `security_file_open()`; `dentry_open()`
  exported), `fs/ioctl.c` (`ioctl(2)` refuses `O_PATH` descriptors), `fs/stat.c`
  (`vfs_getattr()` calls `security_inode_getattr()`), `fs/xattr.c`, `fs/readdir.c`,
  `fs/notify/fanotify/fanotify_user.c` and `fs/notify/inotify/inotify_user.c`
  (`path_permission()` and `security_path_notify()` at mark time).
- [landlock-lsm/linux issue 11](https://github.com/landlock-lsm/linux/issues/11), "File metadata
  control": open on 2026-12-15, with series of 2022, April 2026 and September 2026.
- Cai Xinchen, "[PATCH v2 -next 00/18] landlock: Add READ_METADATA and WRITE_METADATA access
  rights", 2026-10-15, as indexed by LWN: <https://lwn.net/Articles/1100842/>. Scope of
  `READ_METADATA` (stat, xattr and ACL reads, `FS_IOC_GETFLAGS`, `FS_IOC_FSGETXATTR`,
  `file_getattr(2)`) and the rename of `inode_getattr` to `path_getattr`; not merged.
- Jeffrey Bencteux, "landlock: Add support for chmod and chown system calls families", April
  2026: <https://kernsec.org/pipermail/linux-security-module-archive/2026-April/056811.html>
  (listed from the issue and a search; not read in full).
- Journal 0344's sandbox trial (`bench/agent-trials/sbx_exec.py`, the `landlock-subtree` shape),
  the measurement this ADR starts from.
- Added for option A (journal 0346, after the decision), read on 2026-12-15:
  - Linux v7.3.4 `fs/ioctl.c`: `SYSCALL_DEFINE3(ioctl, unsigned int, fd, unsigned int, cmd,
    unsigned long, arg)`, so the command is truncated to 32 bits after a seccomp filter has seen
    the full 64-bit register; `include/uapi/linux/seccomp.h` (`struct seccomp_data`, 64-bit
    `args[6]`, `SECCOMP_RET_ERRNO`, `SECCOMP_RET_KILL_PROCESS`); `include/uapi/linux/filter.h`
    and `include/uapi/linux/audit.h` (`AUDIT_ARCH_*`); `arch/s390/kernel/syscalls/syscall.tbl`
    (`ioctl` is system call 54 of its own; `socketcall` is 102). The filter of
    `tests/sandbox_run.c` is written from these and from `seccomp(2)` and
    `Documentation/userspace-api/seccomp_filter.rst` (architecture check first).
  - libseccomp v2.5.6, `include/seccomp.h.in`: `SCMP_CMP_MASKED_EQ` tests
    `(arg & datum_a) == datum_b`; `SCMP_CMP32` masks only the data, not the argument
    (<https://github.com/seccomp/libseccomp>, through Context7).
  - systemd, `man/systemd.exec.xml` (`InaccessiblePaths=`: the paths and everything below them
    are made inaccessible in the unit's mount namespace) and `src/core/namespace.c`
    (`MOUNT_INACCESSIBLE` overmounts the path with an inaccessible node)
    (<https://github.com/systemd/systemd>, main branch, through Context7).

## 92. A query scoped to a directory the caller opened (journal 0347, ADR-0054)

Read on 2026-12-15 for the proposed ADR-0054; sources read, not run. Section number confirmed
at batch integration (§93 onwards is reserved for parallel work).

- Linux v7.3.4 (<https://github.com/gregkh/linux/tree/v7.3.4>):
  - `include/uapi/linux/openat2.h` (`RESOLVE_BENEATH`, `RESOLVE_IN_ROOT`, `RESOLVE_NO_XDEV`) and
    `fs/namei.c`: `nd_jump_root()` and `follow_dotdot()` refuse to leave the start under
    `LOOKUP_BENEATH`; `handle_dots()` returns `EAGAIN` for a scoped walk when `rename_lock` or
    `mount_lock` moved; `path_connected()` uses `is_subdir()` against a bind mount's root;
    `vfs_path_lookup()` passes the given directory as the walk's root to `filename_lookup()`.
  - `fs/dcache.c`: `is_subdir()` (lockless `d_ancestor()` under a `rename_lock` sequence, then
    with the lock held; exported), `d_ancestor()`, and `path_has_submounts()` (a `d_walk()` of
    the cached subtree under `mount_lock`; exported).
  - `fs/namespace.c`: `path_is_under()` and `is_path_reachable()` (exported), and
    `has_locked_children()`.
  - `fs/fhandle.c`: `may_decode_fh()`, `subtree_unobstructed()` and `vfs_dentry_acceptable()`
    (`HANDLE_CHECK_SUBTREE`: a `dget_parent()` walk to the mount descriptor's root, described in
    the source as racy and an approximation; refusal when a locked mount lies below).
  - `fs/notify/fanotify/fanotify_user.c`: only `FAN_MARK_INODE` without `CAP_SYS_ADMIN` in the
    group's user namespace; mount, filesystem and mount-namespace marks need it; no subtree mark.
  - `security/landlock/fs.c`: `get_inode_object()` ties rules to inodes;
    `is_access_to_paths_allowed()` walks `dget_parent()` up to the real root, crossing mounts
    with `follow_up()`.
- The layer on this branch: `moobl_rename()` in `layer/main.c` (lower `vfs_rename()`, then the
  index hook, then the VFS's move of the layer dentries after it returns; the test parameter
  `rename_end_delay_us`), and in `layer/index.c` `query2_target()`, `add_candidate()`,
  `result_path()`, `caller_may_read()`, `query_hash()` and `moobl_rename_crosses_domain()`.
- Recoll, `src/rcldb/rcldb.cpp` (`pathelt_prefix = "XP"`) and `src/rcldb/searchdatatox.cpp`
  (`SearchDataClausePath::toNativeQuery()`: a `dir:` clause as a phrase query over path-element
  terms), at commit `33b12bcdfa1b3a437a7c87a6846ee8bbd6246188` of
  <https://framagit.org/medoc92/recoll>. Prior art for an index partitioned by subtree.
- plocate's per-result `access()` filter, already in §16 (read on 2026-10-27; its host refused a
  connection on 2026-12-15, so it was not read again). Prior art for filtering a whole scan per
  result.
- Added on 2026-12-15 (ADR-0054, section "Sources checked in 6.12 and 7.0"; journal 0347
  addendum): the same interfaces in the other series of the matrix, read, not run, and compared
  function by function with 7.3.4. Tarballs from cdn.kernel.org, SHA-256 equal to the pins of
  `.github/workflows/kasan.yml`:
  - Linux 6.12.116 (<https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.116.tar.xz>,
    `cb3ed3dfdd47e6ade49dc933db334fd86e24cadee920da612c262b0e9b6a511b`);
  - Linux 7.0.14 (<https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.0.14.tar.xz>,
    `de9999b784d2293f00d39c62d8f92a08ab8a54bc4e80ffd250a0c09cb07a0f98`);
  - Linux 7.3.4 again, as the baseline
    (`b11b6df8295e8e991ff040b71aaa4994a8b55caa23b6b092907f195b5840fd1f`).

  Files: `fs/namei.c` (`vfs_path_lookup()`, `filename_lookup()`, `path_init()`,
  `handle_dots()`, `follow_dotdot()`, `follow_dotdot_rcu()`, `nd_jump_root()`,
  `path_connected()`, `handle_mounts()`, `__traverse_mounts()`, `may_lookup()`,
  `lookup_inode_permission_may_exec()` in 7.x, `inode_permission()`, `vfs_rename()`),
  `include/linux/namei.h` (`LOOKUP_*` flags, `lookup_one*()`, `lock_rename()`,
  `start_renaming_dentry()`), `fs/dcache.c` (`is_subdir()`, `d_ancestor()`,
  `path_has_submounts()`, `d_move()`, `d_exchange()`), `fs/namespace.c` (`path_is_under()`,
  `is_path_reachable()`), `fs/fhandle.c` (`may_decode_fh()`, `vfs_dentry_acceptable()`),
  `fs/notify/fanotify/fanotify_user.c` (mark permissions), `security/landlock/fs.c`
  (`get_inode_object()`, `is_access_to_paths_allowed()`, hook list), `fs/open.c`
  (`do_dentry_open()` and `O_PATH`), `fs/ioctl.c`, and `include/linux/fs.h` (`IOP_FASTPERM*`,
  `FS_ALLOW_IDMAP`).
## 93. Hypothesis H5 pinned on the kernel interface (journal 0349)

Read on 2026-12-15 for the step `pathlsm`. Section number confirmed at batch integration (other
local branches may use §92).

- Linux v7.3.4 (<https://github.com/gregkh/linux/tree/v7.3.4>), from the cached build of the
  test host: `Documentation/userspace-api/landlock.rst`, section "Rights associated with file
  descriptors" (rights are checked at `open(2)`; a process keeps the descriptors it opened before
  the ruleset was enforced) and section "IOCTL support" (`LANDLOCK_ACCESS_FS_IOCTL_DEV` applies
  to newly opened device files only); `security/landlock/fs.c` (`landlock_hooks[]`: `file_open`,
  `file_ioctl` and path hooks for changes; nothing a query reaches). The step's helper opens the
  domain directory before it confines itself, as that section describes, so that the queries
  run while the domain directory itself is refused.
- The guest's `.config` of the same build (`# CONFIG_SECURITY_APPARMOR is not set`,
  `CONFIG_LSM="landlock"`, from `vm/kasan.config`): why the AppArmor part was not run.

## 94. Hypothesis H4 pinned: hiding mounts and queries (journal 0350)

Read on 2026-12-15 for the step `hidingmount`. Section number confirmed at batch integration
(other local branches may use another number).

- Linux v7.3.4 (<https://github.com/gregkh/linux/tree/v7.3.4>), from the cached build of the
  test host: `Documentation/filesystems/sharedsubtree.rst` (a private mount neither forwards nor
  receives propagation: the step's hiding mounts, made after `unshare -m --propagation private`,
  stay in the step's namespace, which the step also checks in `/proc/self/mountinfo`);
  `fs/ioctl.c`, `vfs_ioctl()` (`-ENOTTY` when the file has no `unlocked_ioctl`: a descriptor of
  a tmpfs mounted over the domain directory is not on the layer, so the three query ioctls give
  `ENOTTY`).
- util-linux `unshare(1)`, option `--propagation private`, and `mount_namespaces(7)` (man-pages):
  the tool and semantics the step uses for a namespace of its own, as the opt-in step
  `mounthide` already did.
- systemd, `src/core/namespace.c` (`MOUNT_INACCESSIBLE`: everything below the path is unmounted,
  then the path is overmounted with an inaccessible node of its file type)
  (<https://github.com/systemd/systemd>, main branch, through Context7, already cited in §91).
  The step's stand-in is an empty mode-000 directory bound over the subdirectory and made
  read-only; systemd itself is not run in the guest.

## 95. The apt index signed at deploy with an environment secret (journal 0352, ADR-0055)

- GitHub Actions, deployment environments and environment secrets: a job gets an environment's
  secrets only when it names the environment and its protection rules (deployment branches,
  reviewers) have passed. "Deployments and environments",
  <https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments>,
  and "Managing environments for deployment",
  <https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments>
  (read through Context7 on 2026-12-18).
- GnuPG 2.4: `gpg --batch --import`, `--show-keys --with-colons`, `--clearsign` with
  `--local-user <fingerprint>!` and `--pinentry-mode loopback`, and `gpgconf --kill`, already
  cited in §70: <https://www.gnupg.org/documentation/manuals/gnupg/>.

## 96. The Python library on PyPI (journal 0359, ADR-0059)

The section number is given when the batch is integrated (other local branches add sections).

- PyPI Trusted Publishing: configuring a publisher (owner, repository, workflow file name,
  optional environment) and the "pending" publisher that creates a project on first use and
  does **not** reserve its name (another user creating the project invalidates it).
  <https://docs.pypi.org/trusted-publishers/>, and the Warehouse sources,
  `docs/user/trusted-publishers/creating-a-project-through-oidc.md` and
  `warehouse/templates/manage/account/publishing.html` (<https://github.com/pypi/warehouse>),
  read through Context7 on 2026-12-18.
- `pypa/gh-action-pypi-publish` v1.14.3, commit `7245906fb61fa33a13554f9d5fb856fe61758086`
  (<https://github.com/pypa/gh-action-pypi-publish>): `id-token: write` on the job, the
  environment `pypi` PyPI's documentation recommends, inputs `attestations` (default `true`),
  `verify-metadata` and `print-hash`, read from its `action.yml` at that commit and through
  Context7 on 2026-12-18.
- PEP 740, "Index support for digital attestations" (<https://peps.python.org/pep-0740/>), and
  PyPI's publish attestation and its verification (`docs/user/attestations/publish/v1.md`,
  `docs/dev/security/attestation-internals.md` in Warehouse; `pypi-attestations verify pypi`,
  <https://github.com/pypi/pypi-attestations>), read through Context7 on 2026-12-18.
- MCP registry, package types: ownership of a PyPI package is shown by an `mcp-name:
  <server name>` string in the README (an HTML comment is accepted), followed by a boundary; with
  GitHub authentication the name starts `io.github.<owner>/`.
  <https://github.com/modelcontextprotocol/registry>, `docs/modelcontextprotocol-io/package-types.mdx`
  and `quickstart.mdx`, read through Context7 on 2026-12-18.
- `build` 1.6.1 (<https://github.com/pypa/build>), `python -m build --no-isolation`; `twine`
  7.0.0 (<https://github.com/pypa/twine>), `twine check --strict`; `pip-tools`
  (<https://github.com/jazzband/pip-tools>), `pip-compile --generate-hashes`, which made
  `python/release-requirements.txt`; pip's hash-checking mode (`--require-hashes`).
- `SOURCE_DATE_EPOCH` (<https://reproducible-builds.org/specs/source-date-epoch/>), honoured by
  setuptools 84.2.1 for the wheel's member times; the sdist's times, owner and gzip header are
  set by `scripts/sdist-normalize.py` with Python's `tarfile` (PAX format) and `gzip`
  (`GzipFile(mtime=...)`) modules (<https://docs.python.org/3/library/tarfile.html>,
  <https://docs.python.org/3/library/gzip.html>). Prior art for the same normalization: the
  `--sort=name --mtime --owner=0 --group=0` tar options and `gzip -n` of the Reproducible Builds
  "Archive metadata" page (<https://reproducible-builds.org/docs/archives/>).
- PyPI's yank (PEP 592, <https://peps.python.org/pep-0592/>) and its rule that a file name or
  version once deleted cannot be uploaded again (<https://pypi.org/help/#file-name-reuse>), for
  the incident steps of ADR-0059.

## 97. The scoped query implemented (roadmap E14, journal 0354, ADR-0054)

Read on 2026-12-18, before and while implementing ADR-0054; sources read, not run on their own.
The design's prior art is §92; this section lists what the implementation itself rests on.

- Linux 6.12.116 (the KASAN pin of `.github/workflows/kasan.yml`, the tree cached by
  `vm/kasan-local.sh`), `fs/namei.c`: `vfs_path_lookup()` builds a `struct path root` from the
  given dentry and mount and calls `filename_lookup()` with it, so `path_init()` marks the walk
  `ND_ROOT_PRESET` and a `..` cannot climb above the scope; the walk samples
  `rename_lock.seqcount` (`nd->r_seq`) itself, but only scoped walks act on it, so the layer's
  own `read_seqbegin(&rename_lock)` / `read_seqretry()` around the lookup, already used by
  `caller_may_read()`, is what makes "reached by walking down from the scope at one moment"
  hold. `include/linux/namei.h`: `LOOKUP_NO_XDEV` (0x040000) and `LOOKUP_NO_SYMLINKS`
  (0x010000) in this series (`BIT()` values in 7.x, §92).
- Same tree, `fs/dcache.c`: `is_subdir()` (a `d_ancestor()` walk under a `rename_lock`
  sequence, retried with the lock held). Read to confirm the alternative ADR-0054 rejected (an
  ancestor walk on cached dentries); not used.
- The layer: `where_is()` in `layer/index.c` (the depth and the ancestor at the domain depth in
  one walk under `rename_lock`, journals 0096 and 0098) gives the scope's domain directory with
  a reference; `moobl_rename_crosses_domain()` (`EXDEV` for a directory rename that changes
  depth or domain, spec-query-v2 §5) keeps that ancestor the scope's domain directory while the
  scope exists.
- `rename(2)`/`renameat2(2)` with `RENAME_EXCHANGE` (man-pages): the swap `tests/scoped.c race`
  makes of the scope and a sibling; `ioctl(2)` on an `O_PATH` descriptor fails with `EBADF`
  (`open(2)`, `O_PATH`), the test's expectation for an `O_PATH` scope.
- After the review of 2026-12-18 (journal 0354): the proof's identity is (inode number,
  `i_generation`), the pairing of an NFS file handle (`generic_encode_ino32_fh()`, §17's entry
  above for `domain_fresh_for()`); the layer copies the lower generation into its inode
  (`moobl_inode_set()`, `layer/main.c`). The check of the directories between the domain
  directory and the scope walks `dget_parent()` under a `rename_lock` read sequence, the walk of
  `caller_may_list_above()` and `where_is()`. ext4's `find_inode_bit()` (`fs/ext4/ialloc.c`,
  Linux 6.12.116) takes the next free bit of the group's inode bitmap and, with a journal, does
  not skip recently deleted inodes, which is why a number freed behind the layer is usually
  given to the next file made in the same directory: the shape of the step's test of the
  generation (it requires the reuse on ext4 and records whether XFS and btrfs reused it).

## 98. The scoped query in the Python library and the MCP server (journal 0361, ADR-0054)

Read on 2026-12-19, while adding `moobfs.Scope` and `moobfs.mcp --scope`. The kernel contract is §97 and spec-query-v2 §4.7.

- Robert N. M. Watson, Jonathan Anderson, Ben Laurie, Kris Kennaway, "Capsicum: practical
  capabilities for UNIX", USENIX Security 2010
  (<https://www.usenix.org/conference/usenixsecurity10/tech/full_papers/Watson.pdf>): a file
  descriptor as the authority for what it names, and lookups relative to it that cannot climb
  out. Prior art for the choice that a `Scope` is its descriptor, opened once, not its path,
  and that the MCP server opens its scope at start and never again by name; not used as code.
- The layer's dispatch, `moobl_root_ioctl()` in `layer/index.c` (this branch): `GET_INFO` is
  answered only on the mount root (`ENOTTY` elsewhere), so a client holding only its scope may
  not read it; the reason `Scope` falls back to one probe query, and why `info_near()` looks for
  the root by opening `..` until the device changes.
- path_resolution(7) and open(2) (man-pages 6.9): `..` at the root of a mount resolves in the
  parent mount (so the device changes there), and at the process's root stays at the root;
  `O_PATH` descriptors serve `openat()`'s `dir_fd` and `fstat()` but not `ioctl()` (`EBADF`),
  so the MCP server holds the domain as `O_PATH` (for its mode) and the scope opened for
  reading (for the query).
- Python 3.13 standard library documentation, `os` (<https://docs.python.org/3/library/os.html>):
  `os.open(..., dir_fd=)` and `os.O_NOFOLLOW` for the walk below a scope, one component at a
  time, as §29 (journal 0231) does for the scan: Python offers no `openat2()`;
  `os.dup()` returns a non-inheritable descriptor, so `Scope(fd)` keeps its own copy.
- MCP Python SDK 2.3.0 documentation, read through Context7 (library
  `/modelcontextprotocol/python-sdk`) on 2026-12-19: a client's `list_tools()` gives each
  tool's `name` and `input_schema`, which `test_mcp.py` reads to check that the scoped tools
  take no `domain` argument.

## 99. File-manager integrations (journal 0357, ADR-0058)

- nautilus-python 4, reference for 4.2.0 and "Migrating to Nautilus API 4.0" (`MenuProvider`
  without the window argument, `PropertyPageProvider` and `LocationWidgetProvider` removed,
  `PropertiesModelProvider`, GTK 4 or a separate program for dialogs), and the overview
  (extension directories): <https://gnome.pages.gitlab.gnome.org/nautilus-python/>,
  <https://gnome.pages.gitlab.gnome.org/nautilus-python/nautilus-python-migrating-to-4.html>
  (read on 2026-12-18). The examples shipped by Debian 13's `python3-nautilus 4.0.1-2`
  (`md5sum-properties-model.py`, `block-size-column.py`, `submenu.py`,
  `update-file-info-async.py`) and its `README.Debian`, read in a `debian:trixie` container;
  `nautilus 48.3-2`, typelib `Nautilus-4.0`. GPL-2.0-or-later; not vendored.
- Nemo and nemo-python 6.4.0 (Debian 13), Caja and python3-caja 1.26: the Nautilus 3 family of
  providers; package versions from `apt-cache policy` in the same container. Nemo's typelib
  `Nemo-3.0` is exercised by `make fm-vm-test`.
- Thunar, "Part V. Providers" (`ThunarxMenuProvider`, `ThunarxPropertyPageProvider`,
  `ThunarxPreferencesProvider`, `ThunarxRenamerProvider`; no column provider):
  <https://developer.xfce.org/thunar/thunarx-providers.html>; thunarx-python 0.5.2 examples
  (<https://sources.debian.org/src/thunarx-python/0.5.2-3/>) and Thunar's custom actions
  (`~/.config/Thunar/uca.xml`).
- KDE, "Creating Dolphin service menus" (KF6 locations `~/.local/share/kio/servicemenus` and
  `/usr/share/kio/servicemenus`, executable files, `X-KDE-Submenu`, `X-KDE-Protocols`,
  `X-KDE-RequiredNumberOfUrls`, `%u`/`%U`, `KAbstractFileItemActionPlugin` for dynamic menus):
  <https://develop.kde.org/docs/apps/dolphin/service-menus/> (read on 2026-12-18).
- KFileMetaData, `src/properties.h` (the fixed `Property` enum) and `src/usermetadata.h`
  (`attribute`, `hasAttribute` since 6.2, `queryAttributes`):
  <https://invent.kde.org/frameworks/kfilemetadata> (master, read on 2026-12-18); Debian 13 has
  `libkf6filemetadata-dev 6.13.0`. Journal 0140 already observed `UserMetaData` on the layer.
- KDE bug 473808 (Dolphin and more `user.xdg.*` attributes), as reported by the connections
  research; not read for this ADR.
- freedesktop.org, "Common Extended Attributes" (`user.xdg.comment`, `user.xdg.origin.url`;
  the page defines no `user.xdg.tags` and no rating):
  <https://wiki.freedesktop.org/CommonExtendedAttributes/> (read on 2026-12-18). The
  comma-separated `user.xdg.tags` and `user.baloo.rating` are KDE's usage, written by
  KFileMetaData (journal 0140).
- `org.freedesktop.FileManager1` D-Bus interface (`ShowFolders`, `ShowItems`,
  `ShowItemProperties`); the page lists Nautilus 3.4 and Dolphin 15.08 as implementations:
  <https://wiki.freedesktop.org/Specifications/file-manager-interface/> (read on 2026-12-18).
  Nemo, Thunar and Caja are said to serve it too; not checked from their sources here.
- GNOME Shell extensions site, about page ("find and install GNOME Shell extensions"; no Nautilus
  extensions): <https://extensions.gnome.org/about/> (read on 2026-12-18).
- zenity 4.1.90 and kdialog 25.04 (Debian 13), the helper's dialogs; Xvfb, ImageMagick `import`
  and xdotool for the VM test's screenshots.
- Linux `include/uapi/linux/magic.h`: the `statfs` magic numbers of the remote and FUSE
  filesystems the core does not read for a view (NFS `0x6969`, SMB2 `0xfe534d42`, CIFS
  `0xff534d42`, FUSE `0x65735546`, Ceph `0x00c36400`, 9p `0x01021997`, AFS `0x5346414f` and
  `0x6b414653`, Coda `0x73757245`, NCP `0x564c`).
- KDE Store, category "Dolphin Service Menus" (installed from Dolphin's "Download New Services"):
  <https://store.kde.org/browse/cat/102/>; the upload path from Dolphin's "Contribute" button,
  <https://discuss.kde.org/t/how-to-upload-to-kde-store/36690> (search results read on
  2026-12-18; the upload form itself not read).
- Nemo, `libnemo-extension/nemo-column.c`, tag 6.4.5 (Debian 13's `libnemo-extension1
  6.4.5-1`): `nemo_column_finalize()` calls `g_free (column->details)` on the struct that
  `nemo_column_init()` takes from `G_TYPE_INSTANCE_GET_PRIVATE`, so the last unref of a
  `Nemo.Column` aborts ("free(): double free detected in tcache 2"); the `master` branch no
  longer has that line (<https://github.com/linuxmint/nemo>, both read on 2026-12-18). Found by
  the VM test of journal 0357. nemo-python 6.4.0 loads extensions only from
  `/usr/share/nemo-python/extensions` and the user's data directory (strings of
  `libnemo-python.so` in Debian 13), unlike nautilus-python, which follows `$XDG_DATA_DIRS`.
- Debian Python Policy, §2 (module packages named `python3-<module>`, installed in
  `/usr/lib/python3/dist-packages`) — <https://www.debian.org/doc/packaging-manuals/python-policy/>;
  `dh_python3(1)` from `dh-python` (interpreter dependency `${python3:Depends}`, byte-compilation
  at install time, shebang rewriting), as installed in Debian 13. Used by the packaging amendment
  of ADR-0058 (2026-12-19).
- Debian Policy §7.2 (Recommends are installed by default, Suggests are not; `Enhances`) —
  <https://www.debian.org/doc/debian-policy/ch-relationships.html>. Source package
  `nextcloud-desktop` in Debian 13, whose binaries include `nautilus-nextcloud`,
  `nemo-nextcloud`, `caja-nextcloud` and `dolphin-nextcloud` (`apt-cache showsrc`, read on
  2026-12-19): the precedent for one integration package per file manager.
- `lintian` (Debian 13) tags `executable-not-elf-or-script` (overridden for the Dolphin service
  menus, which KF6 runs only when executable), `no-manual-page` and
  `copyright-without-copyright-notice` (both open, journal 0357).

## 100. The scoped query in the C tool (journal 0362, ADR-0054)

Read on 2026-12-21, while adding `moobfs query --scoped`. The kernel contract is §97 and
spec-query-v2 §4.7; the behaviour copied is the Python library's `moobfs.Scope` (§98, journal
0361).

- `include/uapi/linux/openat2.h` (`struct open_how`; `RESOLVE_NO_XDEV` 0x01, `RESOLVE_NO_SYMLINKS`
  0x04, `RESOLVE_BENEATH` 0x08) and `__NR_openat2` 437 in `asm-generic/unistd.h` and s390x's
  `unistd_64.h`, read in the Ubuntu 24.04 headers of the LinuxONE host (Linux 6.8 UAPI; the
  values are fixed since 5.6): the tool declares the structure and the constants itself, so it
  builds against older headers, and opens a result's file beneath the scope for a value it
  reads with `getxattr`. Where `openat2` is missing (`ENOSYS`, or `EPERM` from a seccomp filter)
  it walks one component at a time with `O_NOFOLLOW` and a device check, as §29 and §98 do.
- `tests/fake-query2.c` (journal 0283), an `LD_PRELOAD` stand-in for the kernel, extended to
  answer as a module that serves (or predates) `MOOB_QUERY2_F_SCOPED`; dlsym(3) `RTLD_NEXT`.

## 101. Arch Linux packages for the AUR (journal 0356, ADR-0057)

Numbered at integration (journal 0360); written as `§TBD-arch` on its branch.

- Arch Linux developer manual, "DKMS package guidelines",
  <https://manual.archlinux.page/package-guidelines/dkms/> (the ArchWiki's
  `DKMS_package_guidelines` redirects there), read on 2026-12-18: the `-dkms` name, `dkms` as the
  only dependency and no headers package, sources under `/usr/src/PACKAGE_NAME-PACKAGE_VERSION`,
  no `dkms` call and no module loading in `.install`.
- ArchWiki, "AUR submission guidelines", <https://wiki.archlinux.org/title/AUR_submission_guidelines>
  (wikitext read through `index.php?action=raw` on 2026-12-18): x86_64 support, the `-git` and
  `-bin` suffixes, the maintainer comment line, the package-source licence (0BSD encouraged),
  SSH authentication as user `aur`, `git clone ssh://aur@aur.archlinux.org/<pkgbase>.git`,
  `makepkg --printsrcinfo > .SRCINFO`, pushes to `master` only, automated updates at the
  maintainer's risk.
- The `dkms` package of Arch, 3.5.1-1, <https://gitlab.archlinux.org/archlinux/packaging/packages/dkms>
  (cloned 2026-12-18): `hook.install` and `hook.remove` (triggers on `usr/src/*/dkms.conf`,
  `usr/lib/modules/*/build/include/` and `modules.order`), `hook.sh` (`check_buildexclusive()`
  drops a kernel that does not match `BUILD_EXCLUSIVE_KERNEL` with no message; missing headers
  give "Missing ... kernel headers"), and the `optdepends` on each kernel's headers.
- Example packages, cloned 2026-12-18: `v4l2loopback` (official, split `pkgbase` with a `-dkms`
  package of `arch=(any)`), <https://gitlab.archlinux.org/archlinux/packaging/packages/v4l2loopback>;
  `zfs-dkms` (AUR, release tarball pinned by SHA-256 and BLAKE2, `validpgpkeys`),
  <https://aur.archlinux.org/packages/zfs-dkms>; `xone-dkms` (AUR, git tag source, `arch=(any)`),
  <https://aur.archlinux.org/packages/xone-dkms>.
- namcap 3.6.0 (Arch `extra`), <https://gitlab.archlinux.org/pacman/namcap>: the checks run by
  `scripts/build-arch.sh` on the PKGBUILD and the packages.
- pacman and makepkg 7.1.0 (`makepkg(8)`, `PKGBUILD(5)`), <https://gitlab.archlinux.org/pacman/pacman>:
  split packages, `SOURCE_DATE_EPOCH`, `options=(!debug)`, OpenPGP-only source verification.
- The Arch Linux Archive, <https://archive.archlinux.org/> (`repos/<YYYY>/<MM>/<DD>/` snapshots
  and `packages/`): the build container's and the test guest's pacman read the snapshot of one
  day, so both see fixed package versions.
- The `archlinux` container image, <https://hub.docker.com/_/archlinux>, tag `base-devel`, pinned
  by digest; the Arch Linux cloud image of 2026-12-15 (`Arch-Linux-x86_64-cloudimg-20261215.640028.qcow2`,
  built by arch-boxes, <https://gitlab.archlinux.org/archlinux/arch-boxes>), from
  <https://geo.mirror.pkgbuild.com/images/>, pinned by its published SHA-256.
- Arch package search API, <https://archlinux.org/packages/search/json/>, and the AUR RPC
  (`/rpc/v5/info`), read on 2026-12-18: the versions of `linux`, `linux-lts`, `dkms`, `namcap`,
  `pacman`, and that the names `moobfs`, `moobfs-dkms` and `moobfs-tools` are free.

## 102. RPM packages for Fedora and openSUSE (journal 0355, ADR-0056)

Numbered at integration (journal 0360); written as `§TBD-rpm` on its branch.

- DKMS in Fedora: `dkms` 3.4.3-2.fc45 (Fedora 45's release repository; 3.5.1-1.fc45 in its
  updates), read in the pinned `fedora:45` image on 2026-12-18: it requires
  `kernel-devel-matched` for each installed kernel flavour, ships `/usr/lib/dkms/common.postinst`
  (builds for the running and the newest kernel and reports exit 77, a kernel outside
  `BUILD_EXCLUSIVE_KERNEL`, as not built), `/usr/lib/kernel/install.d/40-dkms.install` (a build at
  each kernel install) and `prepare_mok()` with `/var/lib/dkms/mok.key` and `mok.pub` as defaults;
  `--rpm_safe_upgrade` (`/usr/sbin/dkms`, lines 1241 and 2322) skips a removal during an RPM
  upgrade of the same version. Upstream: <https://github.com/dkms-project/dkms>.
- DKMS in openSUSE: `dkms` 3.4.5-1.1 in Tumbleweed's OSS repository and 3.1.7-bp160.1.3 in Leap
  16.0's OSS repository (directory listings of download.opensuse.org, 2026-12-18).
- OpenZFS, `rpm/generic/zfs-dkms.spec.in` (master branch, read on 2026-12-18,
  <https://github.com/openzfs/zfs/blob/master/rpm/generic/zfs-dkms.spec.in>): the reference DKMS
  spec; `dkms add --rpm_safe_upgrade` and `dkms install` in `%post`, `dkms remove --all
  --rpm_safe_upgrade` in `%preun` on erase.
- RPM Fusion, `v4l2loopback-kmod.spec` (<https://github.com/rpmfusion/v4l2loopback-kmod>, master,
  read on 2026-12-18): akmods and kmodtool, `%global buildforkernels akmod` and the `kmodtool`
  expansion; needs RPM Fusion's `kmodtool` and `buildsys-build-rpmfusion-kerneldevpkgs-*`.
- openSUSE Factory, `v4l2loopback.spec` (OBS `openSUSE:Factory/v4l2loopback`, read through the
  public API on 2026-12-18): the KMP route, `%kernel_module_package -p preamble`, `BuildRequires:
  %{kernel_module_package_buildreqs}`, and on SUSE products `# needssslcertforbuild` with `-c
  %_sourcedir/_projectcert.crt`, the OBS project's certificate that signs the modules.
- RPM 6.1.0 (Fedora 45) and 4.20.1 (Tumbleweed), macros read in the pinned images:
  `%_pkgverify_level` is `all` on Fedora 45 (a package must carry a valid signature unless the
  caller relaxes it) and `digest` on Tumbleweed; `source_date_epoch_from_changelog`,
  `use_source_date_epoch_as_buildtime`, `clamp_mtime_to_source_date_epoch` and `_buildhost` are
  the reproducibility controls `scripts/build-rpms.sh` sets
  (<https://rpm-software-management.github.io/rpm/manual/>, "Reproducible builds").
- Copr (<https://github.com/fedora-copr/copr>, documentation read through Context7 on
  2026-12-18): `copr-cli create <project> --chroot <chroot>`, `copr-cli build <project> <srpm>`,
  the API token in `~/.config/copr` from a Fedora account (FAS); packages signed with a key per
  project that copr-keygen generates and obs-signd uses, kept by Copr (`keygen/docs/README.rst`).
- openSUSE Build Service tutorial (<https://en.opensuse.org/openSUSE:Build_Service_Tutorial>,
  read through Context7 on 2026-12-18): `osc meta prj -e home:<user>` to add a repository,
  `osc meta pkg -e`, `osc co`, `osc add`, `osc commit`; a commit triggers the build.
- Fedora cloud image `Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2` (SHA-256 from
  `Fedora-Cloud-45-1.4-x86_64-CHECKSUM`) and openSUSE
  `openSUSE-Tumbleweed-Minimal-VM.x86_64-1.0.0-Cloud-Snapshot20261216.qcow2` (SHA-256 from its
  `.sha256`), read on 2026-12-18; Tumbleweed's dated repositories under
  <https://download.opensuse.org/history/>.
- SELinux `fs_use_xattr`, already cited in §2 for journal 0104 (the reference policy's
  `fs_use_xattr overlay`, `security_fs_use()` in `security/selinux/ss/services.c`): the rule of
  `vm/selinux/moobfs_layer.cil` the Fedora test loads.

## 103. The 7.3 series of Arch Linux, Fedora 45 and openSUSE Tumbleweed (journal 0360, ADR-0060)

- Arch Linux Archive, <https://archive.archlinux.org/>: `repos/2026/12/18/` (the day the
  distribution kernel bundle and its toolchain are read from) and
  `packages/l/linux/linux-7.3.9.arch1-1-x86_64.pkg.tar.zst` and
  `packages/l/linux-headers/linux-headers-7.3.9.arch1-1-x86_64.pkg.tar.zst`, pinned by the SHA-256
  in `vm/distro-kernel.sh`; the Arch package search API,
  <https://archlinux.org/packages/search/json/?name=linux>, read on 2026-12-19: `linux`
  7.3.9.arch1-1 in `core`, `linux-lts` 6.18 (not ported, out of this decision).
- Fedora's Koji, <https://koji.fedoraproject.org/koji/>, build `kernel-7.3.9-300.fc45`, read from
  <https://kojipkgs.fedoraproject.org/packages/kernel/7.3.9/300.fc45/x86_64/> (the build's RPMs `kernel-core`, `kernel-modules-core`,
  `kernel-modules`, `kernel-modules-extra`, `kernel-modules-internal` and `kernel-devel`, unsigned
  copies, pinned by SHA-256), and Bodhi, <https://bodhi.fedoraproject.org/>, where the update
  carrying that build was marked stable for Fedora 45 on 2026-12-16; read on 2026-12-19.
- openSUSE Tumbleweed's history repository, <https://download.opensuse.org/history/> (snapshot
  `20261216`, `kernel-default-7.3.8-1.1`, `kernel-default-devel` and the noarch `kernel-devel`,
  pinned by SHA-256); on 2026-12-19 the history held the snapshots from 20261123 to 20261216, so a
  pinned snapshot expires in about three weeks (ADR-0060 decision 7).
- `kernel.release` forms read from the packages themselves: `7.3.9-arch1-1`,
  `7.3.9-300.fc45.x86_64` (Fedora's release carries the architecture) and `7.3.8-1-default`.
- virtme-ng 1.42, `virtme_ng/mkinitramfs.py`, <https://github.com/arighi/virtme-ng> (the version
  pinned in `vm/kasan-requirements.txt`): it decompresses `.ko.zst` modules only, so the bundle for
  Fedora, whose modules are `.ko.xz`, decompresses them for `vm/fstests-ubuntu.sh`.
- DKMS `BUILD_EXCLUSIVE_KERNEL`, already cited in §101 and §102: the regular expression each
  package builds from `scripts/supported-kernels`, now with several `*` per entry.
- The kernel upgrade step (2026-12-21): Koji's build `kernel-7.3.10-300.fc45`,
  <https://kojipkgs.fedoraproject.org/packages/kernel/7.3.10/300.fc45/x86_64/> (`kernel`,
  `kernel-core`, `kernel-modules`, `kernel-modules-core`, `kernel-devel`, `kernel-debug-core`,
  `kernel-debug-modules-core`, `kernel-debug-devel`; not in Fedora 45's `updates` that day);
  Tumbleweed's history snapshot `20261218`, <https://download.opensuse.org/history/20261218/tumbleweed/repo/oss/>
  (`kernel-default`, `kernel-default-devel`, `kernel-devel` 7.3.9-1.1, `kernel-kvmsmall` and its
  `-devel`); the Arch Linux Archive's `linux-zen` and `linux-zen-headers` 7.3.9.zen1-1, with the
  `linux` pin above; each pinned by SHA-256 in `vm/rpm-test/guest.sh` and `vm/arch-test/guest.sh`.
- Arch's dkms hook, `hook.sh` of the `dkms` package,
  <https://gitlab.archlinux.org/archlinux/packaging/packages/dkms> (read on 2026-12-21): it builds
  for each kernel with headers and a modules tree whose release matches `BUILD_EXCLUSIVE_KERNEL`,
  and does not read `AUTOINSTALL`; `alpm-hooks(5)`: a hook is disabled by a link to `/dev/null`
  of the same name in `/etc/pacman.d/hooks`.
- openSUSE's `dkms` 3.4.5 (`/usr/lib/kernel/install.d/40-dkms.install`, `dkms.service`) and
  `suse-module-tools-scriptlets` 16.1.7 (`kernel-scriptlets/rpm-script`), snapshot 20261216, read
  on 2026-12-21: the kernel's `post` runs `weak-modules2` and the boot loader update, and calls
  `sdbootutil` only on systemd-boot systems, never `kernel-install`.
- openSUSE's systemd preset policy, read on 2026-12-21 in the packages of snapshot 20261216:
  `systemd-rpm-macros` 26, `/usr/lib/rpm/macros.d/macros.systemd` (`%service_add_post` calls
  `systemd-update-helper install-system-units`) and `systemd` 262.2's
  `/usr/lib/systemd/systemd-update-helper` (`install-system-units` runs `systemctl --no-reload
  preset` on a first install); `systemd-presets-common-SUSE` 15 (`95-default-SUSE.preset`,
  `99-default-disable.preset`: `disable *`) and `systemd-presets-branding-openSUSE` 12.2
  (`90-default-openSUSE.preset`), none naming `dkms.service`; openSUSE's `dkms` 3.4.5 scriptlets
  (`%service_add_pre`/`%service_add_post dkms.service`). The wiki pages
  <https://en.opensuse.org/openSUSE:Systemd_packaging_guidelines> (named as `systemd-rpm-macros`'
  URL) and <https://en.opensuse.org/openSUSE:Packaging_Conventions_RPM_Macros> answered automated
  requests with a proof-of-work challenge and were not read. Basis of the decision that
  `moobfs-dkms` does not enable `dkms.service` (journal 0360, ADR-0056 note).
- The weekly drift job follows `ubuntu-drift.yml` (ADR-0036, journal 0281), which builds the layer
  against the newest Ubuntu 26.04 kernel and fails when it leaves the list.

## 104. Debian's 6.12 kernels from the security archive's snapshot (journal 0366)

- Debian's security archive as a snapshot, <https://snapshot.debian.org/archive/debian-security/>,
  and the snapshot machine API (`/mr/package/linux/<version>/binfiles/<package>/<version>?fileinfo=1`;
  the service of §57), read on 2026-12-22. `linux-headers-6.12.111+deb13-amd64` 6.12.111-1 was
  first seen in `debian-security` at `20260929T095154Z`, `6.12.113+deb13` 6.12.113-1 at
  `20261016T133910Z`, `6.12.115+deb13.1` 6.12.115-2 at `20261102T161514Z`; none of the three was
  ever listed in `trixie` itself (its `Packages` at five times from 2026-10-15 to 2026-12-15 list
  6.12.94, 6.12.107 and 6.12.117 only). `dists/trixie-security/main/binary-amd64/Packages.xz` and
  `binary-s390x/Packages.xz` of `20261215T000000Z` (its `Release`: `Date` 2026-12-14 21:28 UTC,
  `Valid-Until` 2026-12-21 21:28 UTC) list `linux-image-` and `linux-headers-` of all three at
  the pinned versions, with `linux-headers-<release>-common` and `linux-kbuild-<release>`. The
  live `trixie-security` index lists only 6.12.122 since the snapshot of `20261222T120000Z`;
  that of `20261222T000000Z` still listed the three. The expired `Valid-Until` is why the source
  line carries `check-valid-until=no` ([sources.list(5)](https://manpages.debian.org/trixie/apt/sources.list.5.en.html)).
- *Added 2026-12-23 (journal 0369):* the same API for Debian's 6.12.122:
  `/mr/package/linux/` lists source `6.12.122-1`; `linux-headers-6.12.122+deb13-amd64` 6.12.122-1
  was first seen in `debian-security` at `20261216T150903Z` (`pool/updates/main/l/linux`). The
  signed `linux-image-6.12.122+deb13-amd64` 6.12.122-1 comes from source `linux-signed-amd64`
  (6.12.122+1). `dists/trixie-security/main/binary-amd64/Packages.xz` of `20261222T120000Z`
  lists both at 6.12.122-1, with `linux-headers-6.12.122+deb13-common` and
  `linux-kbuild-6.12.122+deb13` (the headers' dependencies); its `InRelease` says `Date`
  2026-12-22 10:04 UTC and `Valid-Until` 2026-12-29 10:04 UTC, so the line carries
  `check-valid-until=no` too, or the build would fail from 2026-12-29 on. The upstream tarball for
  a KASAN run on the same release: `linux-6.12.122.tar.xz`, SHA-256 `9996dbb2…18f3a` in
  kernel.org's <https://cdn.kernel.org/pub/linux/kernel/v6.x/sha256sums.asc> (read on 2026-12-23;
  the file's signature was not checked on the workstation).
- *Added 2026-12-23 (journal 0369):* the stable commit `512d832beec8` of `linux-6.12.y`, "iomap:
  don't lose a fiemap iteration error when emitting the last extent"
  (<https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/commit/?h=linux-6.12.y&id=512d832beec8d2487e058befb90258e2bce89319>),
  in kernel.org's `incr/patch-6.12.116-117.xz` (`fs/iomap/fiemap.c`): from 6.12.117
  `iomap_fiemap()` returns an iteration error before emitting the last extent, which makes the
  M1 module's `FS_IOC_FIEMAP` fail with `EINVAL`.

## 105. The distribution package tests' pins, read again (journal 0367)

Follows §104 (journal 0366); the services are those of §102 and §103.

- Fedora 45's `updates`, <https://dl.fedoraproject.org/pub/fedora/linux/updates/45/Everything/x86_64/Packages/k/>,
  read on 2026-12-22: `kernel`, `kernel-core`, `-modules`, `-modules-core`, `-devel` and the
  debug flavour at 7.3.10-300.fc45 only; 7.3.9-300.fc45 is no longer there. Koji,
  <https://kojipkgs.fedoraproject.org/packages/kernel/7.3.9/300.fc45/x86_64/>, still serves the
  build; `kernel-7.3.9-300.fc45.x86_64.rpm` has SHA-256
  `0d4d02c8fcae394235d4b3895ad96e88aa7c3acd6e643a12d2c3d262561c5c44`, and the four files
  `vm/distro-kernel.sh` also pins match its pins. Fedora's archive of releases past their end of
  life, <https://archives.fedoraproject.org/pub/archive/fedora/linux/releases/>.
- openSUSE's history, <https://download.opensuse.org/history/>, read on 2026-12-22: snapshots
  20261127 to 20261221 (about 25 days); `history/20261216/tumbleweed/` serves `repo/`, not
  `appliances/` (404). <https://download.opensuse.org/tumbleweed/appliances/> lists the
  Minimal-VM Cloud image of Snapshot20261221 only.
- Arch Linux's image directory, <https://geo.mirror.pkgbuild.com/images/>, read on 2026-12-22:
  six builds, v20261001.604814 to v20261215.640028; <https://archive.archlinux.org/> holds
  `iso/`, `packages/` and `repos/`, no images.
- Docker Hub's registry API (`/v2/<repository>/manifests/<digest>`), read on 2026-12-22 for the
  pinned `fedora:45`, `opensuse/tumbleweed`, `archlinux:base-devel`, `debian:trixie-slim` and
  `ubuntu:26.04` digests: each 200.

## 106. A hole past the end in the M1 module's `iomap_begin` (journal 0371, issue 254)

- `iomap_fiemap()` in `fs/iomap/fiemap.c` of Linux 6.12.116 and 6.12.122 (the release tarballs
  from cdn.kernel.org kept on the test host for the KASAN builds), GPL-2.0. In 6.12.116 the
  emission of the last extent (`ret = iomap_to_fiemap(fi, &prev, FIEMAP_EXTENT_LAST)`) overwrote
  the error `iomap_iter()` had returned; in 6.12.122 the check `if (ret < 0 && ret != -ENOENT)`
  comes first, so an `iomap_begin` error past the end now reaches FIEMAP. That is stable commit
  `512d832beec8` ("iomap: don't lose a fiemap iteration error when emitting the last extent"),
  first in 6.12.117 as issue 254 records. Linux 7.3.4's `iomap_fiemap()` has the same order.
- `iomap_fiemap_iter()` in the same file skips an `IOMAP_HOLE` mapping without emitting an
  extent, and `iomap_iter_done()` in `fs/iomap/iter.c` (6.12.122) warns when a mapping starts
  after `pos`, has length 0 or ends at or before `pos`: a hole of `offset = pos`,
  `length = length` meets all three.
- Prior art: `zonefs_read_iomap_begin()` in `fs/zonefs/file.c` of Linux 6.12.122 and 7.3.4
  ("If reading past EOF, act as if there is a hole up to the file maximum size"): past the end
  it returns `IOMAP_HOLE` with `addr = IOMAP_NULL_ADDR` and the requested length instead of an
  error. `kernel/main.c`'s `moob_iomap_begin()` now does the same past the object's aligned end.

## 107. Installing from the COPR and OBS channels in a VM (journal 0368, ADR-0056)

Numbered when rebased onto journal 0367's branch (journal 0368); written as `§TBD-rpmlive` before.
Renumbered §107 on 2026-12-24, when stacked after journal 0371's §106 for the merge after the tag.

- DNF5 documentation (<https://github.com/rpm-software-management/dnf5>, `doc/commands/repoquery.8.rst`
  and `doc/dnf5_plugins/copr.8.rst`, read through Context7 on 2026-12-22): `repoquery --installed
  --queryformat` with the tag `from_repo`, the id of the repository a package was installed from;
  the `copr` plugin's `enable <project>`, which writes `/etc/yum.repos.d/*.repo`, and `remove
  <project>`, which deletes it. Whether the plugin is in the Fedora 45 cloud image or needs
  `dnf5-plugins` was not checked; the guest installs `dnf5-plugins` when `dnf copr` is missing.
- Copr's per-project key, `https://download.copr.fedorainfracloud.org/results/<owner>/<project>/pubkey.gpg`,
  and its repository layout `results/<owner>/<project>/<chroot>/repodata/repomd.xml`, read on
  `@copr/copr` on 2026-12-22 (HTTP 200); the `.repo` file of `dnf copr enable` sets `gpgcheck=1`
  and `repo_gpgcheck=0` (ADR-0056, note of 2026-12-22).
- The openSUSE Build Service's published repositories,
  `https://download.opensuse.org/repositories/<project with :/>/<repository>/`, with the signing
  key at `repodata/repomd.xml.key` and the signature at `repodata/repomd.xml.asc`, read on the
  project `filesystems`, `openSUSE_Tumbleweed`, on 2026-12-22 (HTTP 200).
- RPM's query options (<https://rpm-software-management.github.io/rpm/man/rpm.8>): `--dump`
  (path, size, mtime, digest, mode, ...; the digest is the fourth field), `-K` (`--checksig`), the
  `Signature` line of `-qi`, and `gpg-pubkey` pseudo-packages for the imported keys. The
  comparison of file digests, not bytes, is ADR-0056's note of 2026-12-22.
- `make apt-live-test` (`vm/apt-test/live.sh`, journal 0303) is the model: the key's fingerprint
  checked with `gpg --show-keys --with-colons` before it is trusted.
## 108. A use-driven comparison harness: agents through MCP, several users on one tree (ADR-0061, journal 0372, proposed)

Numbered 108 because §105 to §107 are taken on branches not yet merged on 2026-12-25.
Sources the design of ADR-0061 relies on; nothing here was measured. Earlier sections it reuses:
§2 (GUFI; the bootstrap and Mann-Whitney U of `bench/compare.py`), §3 (fanotify, inotify, FUSE),
§81 and §89 (FUSE passthrough, io_uring, libfuse 3.18.3, E10's opponent), §90 (the MCP SDK, the
reference filesystem server and CVE-2025-53110 and CVE-2025-53109).

- Qdrant documentation (unversioned; read through Context7, library `/websites/qdrant_tech`, on
  2026-12-25): [Multitenancy](https://qdrant.tech/documentation/manage-data/multitenancy/)
  (partition by payload; a keyword or uuid payload index with `is_tenant`, from v1.11.0, for one
  tenant field per point); [Indexing](https://qdrant.tech/documentation/manage-data/indexing/);
  [Points](https://qdrant.tech/documentation/manage-data/points/) (scroll with `order_by` needs a
  payload index supporting range conditions on that field and disables offset pagination; pages
  continue with `start_from` and a `must_not` `has_id` filter);
  [Optimizer](https://qdrant.tech/documentation/ops-optimization/optimizer/) (`wait=true` returns
  after the update is applied and visible to search; REST, Go and Rust default to `false`,
  Python, TypeScript, .NET and Java to `true`). Basis of competitor (c)'s configuration.
- [fanotify_init(2)](https://man7.org/linux/man-pages/man2/fanotify_init.2.html), read on
  2026-12-25: since Linux 5.13 an unprivileged caller may use fanotify only with file-handle
  reporting (for example `FAN_REPORT_FID`), inode marks only (no mount or filesystem marks), no
  permission classes and no unlimited queue; `FAN_UNLIMITED_QUEUE` needs `CAP_SYS_ADMIN`. Why
  `sql-root` needs `CAP_SYS_ADMIN` and `sql-user` uses inotify.
- [inotify(7)](https://man7.org/linux/man-pages/man7/inotify.7.html), read on 2026-12-25:
  `IN_Q_OVERFLOW` and lost events; watches are not recursive; `IN_ATTRIB` covers permissions,
  ownership, extended attributes and link count; the `IN_MOVED_FROM`/`IN_MOVED_TO` pair is
  matched by a cookie and the match is "inherently racy"; changes through `mmap` are not reported.
- ClickBench, <https://github.com/ClickHouse/ClickBench>, README read on 2026-12-25: "The goal of
  the benchmark is to produce numbers. You need to interpret them by your own."; default settings
  preferred, tuned results reported apart from vanilla ones, corrections by pull request. The
  model for ADR-0061 §6 and §8 (review and separate reporting of competitor configurations).
- M. Raasveldt, P. Holanda, T. Gubner, H. Mühleisen, "Fair Benchmarking Considered Difficult:
  Common Pitfalls in Database Performance Testing", DBTest 2018, doi:10.1145/3209950.3209955,
  <https://ir.cwi.nl/pub/27862>: the pitfalls list checked for each competitor (ADR-0061 §8).
- B. Schroeder, A. Wierman, M. Harchol-Balter, "Open Versus Closed: A Cautionary Tale", NSDI
  2006, <https://www.usenix.org/node/144154>: why ADR-0061 §2.3 measures latency under an open
  arrival schedule, from the scheduled start.
- [unix(7)](https://man7.org/linux/man-pages/man7/unix.7.html), `SO_PEERCRED`: how a broker for a
  shared daemon learns the caller's pid, uid and gid from the socket rather than from the request.

## 109. The comparisons page (journal 0373)

`docs/comparisons.md` and the site's comparisons page collect comparisons already recorded; their
sources are cited in the sections of those journals (SQLite, Mann-Whitney U, the bootstrap,
GUFI, Recoll, Tracker, Baloo, `plocate`, Qdrant, the reference MCP filesystem server). One
system is named there for the first time, as not compared yet, and is cited here; it was named,
not read or measured, in this work.

- pgvector, vector similarity search for PostgreSQL, <https://github.com/pgvector/pgvector>, with
  PostgreSQL's row security policies,
  <https://www.postgresql.org/docs/current/ddl-rowsecurity.html>: the "pgvector with row-level
  security" candidate the maintainer placed in a later round of the comparison harness
  (ADR-0061, proposed; journal 0372).

## 110. The OpenSSF Best Practices silver criteria: roles, continuity, roadmap and assurance case (journal 0374)

- OpenSSF Best Practices badge, criteria for the silver level, <https://www.bestpractices.dev/en/criteria/1>,
  and the criteria's source, `criteria/criteria.yml` and `config/locales/en.yml` of
  <https://github.com/coreinfrastructure/best-practices-badge>, read on 2026-12-25: the criteria
  `roles_responsibilities`, `access_continuity`, `documentation_roadmap` and `assurance_case`
  answered by `GOVERNANCE.md`, `ROADMAP.md` and `docs/assurance-case.md`. The project's entry:
  <https://www.bestpractices.dev/projects/15408>.
- J. H. Saltzer and M. D. Schroeder, "The Protection of Information in Computer Systems",
  Proceedings of the IEEE 63(9), 1278–1308, 1975, doi:10.1109/PROC.1975.9939; the design
  principles of its section I.A.3 (economy of mechanism, fail-safe defaults, complete mediation,
  open design, separation of privilege, least privilege, least common mechanism, psychological
  acceptability), as mapped in `docs/assurance-case.md` §4.
- MITRE, Common Weakness Enumeration, the entries cited in `docs/assurance-case.md` §5:
  <https://cwe.mitre.org/data/definitions/20.html>, `200`, `269`, `284`, `362`, `367`, `400`,
  `416`, `125`, `494`, `770`, `787`, `829`, `862` and `908` (same URL form, `<id>.html`).

## 111. Release provenance after the archiving of slsa-github-generator (ADR-0062, journal 0375, proposed)

- slsa-github-generator, <https://github.com/slsa-framework/slsa-github-generator>, README read on
  2026-12-25 (archived; recommends GitHub artifact attestations, `gh attestation verify`,
  slsa-framework/verifier and slsa-framework/actions); repository state from the GitHub API
  (`archived: true`).
- slsa-framework/actions, <https://github.com/slsa-framework/actions>: README, `attest/actions/README.md`,
  `docs/migration.md` and `docs/migration-generator.md` ("Pinning and versions", "Where the
  provenance ends up"), read on 2026-12-25; releases v0.1.0 to v0.2.3, not immutable.
- GitHub artifact attestations: <https://docs.github.com/en/actions/concepts/security/artifact-attestations>
  (SLSA v1.0 Build Level 2 by default; Level 3 with a reusable workflow), read on 2026-12-25;
  `actions/attest` (<https://github.com/actions/attest>, README through Context7
  `/actions/attest`: permissions `id-token`, `attestations`, `artifact-metadata`; input
  `subject-path`; output `bundle-path`) and `actions/attest-build-provenance`
  (<https://github.com/actions/attest-build-provenance>), latest releases v4.2.2, immutable.
- GitHub CLI 2.89.0, `gh attestation verify --help` (`--repo`, `--signer-workflow`,
  `--source-ref`, `--bundle`) and `gh release verify`; manual
  <https://cli.github.com/manual/gh_attestation_verify>.
- OpenSSF Scorecard, <https://github.com/ossf/scorecard>, at `main` `c138c5e6` and release v5.7.0,
  read on 2026-12-25: `checks/raw/pinned_dependencies.go` (a Dockerfile `FROM` is pinned when it
  matches `@sha256:<64 hex>` after replacing `${NAME}` with the value of an earlier `ARG NAME=`;
  the unbraced `$NAME` is not replaced), `probes/releasesHaveProvenance/impl.go` (provenance
  assets end in `.intoto.jsonl`), `probes/releasesAreImmutable/impl.go` and
  `checks/evaluation/signed_releases.go` (10 per release with provenance or immutable, 8 with a
  signature only); documentation <https://github.com/ossf/scorecard/blob/main/docs/checks.md>.
- Dockerfile reference, variable substitution (`$variable_name` and `${variable_name}` are
  equivalent), <https://docs.docker.com/reference/dockerfile/#environment-replacement>.

## 115. Release provenance by GitHub artifact attestations (ADR-0062 accepted, journal 0384)

Sections 112 to 114 may be taken by branches open on 2026-12-28; this one was numbered 115 so
as not to collide with them.

- `actions/attest` v4.2.2, <https://github.com/actions/attest/releases/tag/v4.2.2>, an immutable
  release (GitHub API `immutable: true`, published 2026-08-04); tag commit
  `1e69f48acb82d1966a394da916b4c1698aa569d6` from `gh api repos/actions/attest/commits/v4.2.2`
  (the tag ref points straight at that commit). `README.md` and `action.yml` at that commit, read
  on 2026-12-28 through `gh api` and Context7 (`/actions/attest`): attestation modes (provenance
  when no predicate or SBOM input), permissions `id-token`, `attestations`, `artifact-metadata`
  ("necessary to create the artifact storage record"), `create-storage-record` requiring
  `push-to-registry`, input `subject-path` (a literal path must resolve to a file), output
  `bundle-path` (a JSON Sigstore bundle).
- `actions/attest-build-provenance` v4.2.2, <https://github.com/actions/attest-build-provenance>,
  immutable release of 2026-08-06, commit `4d101475d8b20a2381f78447822ac1eab6504dd8`; `README.md`
  ("As of version 4, `actions/attest-build-provenance` is simply a wrapper on top of
  `actions/attest`"; new implementations should use `actions/attest`) and `action.yml` (calls
  `actions/attest@508db95d…` v4.2.1), read on 2026-12-28.
- GitHub CLI 2.89.0: `gh attestation verify --help` (`--bundle`, `--repo`, `--signer-workflow`,
  `--source-ref`, `--cert-identity`, `--predicate-type`, default `https://slsa.dev/provenance/v1`,
  `--deny-self-hosted-runners`), `gh attestation download`, `gh release verify` and
  `gh release verify-asset`; manual <https://cli.github.com/manual/gh_attestation_verify>.
- Test material for the command forms (journal 0384): the release `v2.108.0` of `cli/cli`, asset
  `gh_2.108.0_linux_arm64.tar.gz`, whose provenance is made by `cli/cli`'s
  `.github/workflows/deployment.yml`; and the assets of this repository's
  `v0.8.0-experimental` (provenance by slsa-github-generator v2.1.0, SLSA v0.2 predicate in a
  Sigstore bundle v0.3).
- sigstore-python 4.6.0 (<https://pypi.org/project/sigstore/4.6.0/>) and slsa-verifier v2.7.1
  (binary SHA-256 as in §60's entry), in a `python:3.13-slim` container pinned by digest
  `sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`.
- `jq` 1.7 manual, `-c` (compact output, one JSON value per line),
  <https://jqlang.org/manual/v1.7/>. GitHub's `ubuntu-24.04` runner image lists jq 1.7.1 and
  GitHub CLI 2.106.0 (read on 2026-12-28 from
  <https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md>), so the
  release workflow installs neither.
## 116. Heterogeneous files in query answers (ADR-0063, journal 0385, accepted 2026-12-29)

Numbered 116 because §112 to §115 may be taken on branches not yet merged on 2026-12-28. Read on
2026-12-28 for ADR-0063; nothing here was measured. Already cited and reused: §2 "The
domain-scoped query" (Büttcher and Clarke; Singh, Srivatsa and Liu; Lethe; Wang et al.; Bailey,
Hawking and Matson; Goods; GUFI; Parker-Wood et al.) and §16 (plocate's per-directory check).

- Linux 6.12.112, `fs/namei.c` (`acl_permission_check()`, `check_acl()`, `generic_permission()`,
  `inode_permission()`) and `fs/posix_acl.c` (`posix_acl_permission()`), read in a local copy of
  the tag; `kernel/groups.c` (`groups_search()`, `in_group_p()` on `current_cred()->group_info`),
  [source](https://github.com/gregkh/linux/blob/v6.12.112/kernel/groups.c): the discretionary
  verdict is a function of owner, group, mode and ACL entries and of the caller's credentials;
  group membership belongs to a credential, not to a uid. Basis of option C's per-signature
  decision and of option E's rejection. 7.3 not read.
- S. Büttcher, C. L. A. Clarke, FAST 2005, the paper's text,
  <https://www.usenix.org/legacy/events/fast05/tech/full_papers/buettcher/buettcher_html/index.html>:
  the score and rank-order attacks on post-filtering, and the per-query set of searchable files
  applied to each posting list before ranking.
- A. Singh, M. Srivatsa, L. Liu, technical report GIT-CERCS-07-07 (the ICWS 2007 paper's long
  form), <https://cercs.gatech.edu/www.cercs.gatech.edu/tech-reports/tr2007/git-cercs-07-07.pdf>:
  access control barrels, one per searchability credential (the file's ACL with the path's
  directories), minimal without duplication; a query searches only the barrels the user's
  credentials dominate, with no per-result check.
- GUFI documentation, `docs/latex/sections/rollup.tex` and `xattrs.tex`,
  <https://github.com/mar-file-system/GUFI> (main at `824e88d`): rollup conditions, and extended
  attributes that fail the "roll-in" conditions kept in per-uid or per-gid databases beside the
  directory's, guarded by those databases' own file permissions.
- Microsoft, "Search Security" (SharePoint Server 2007 Enterprise Search),
  <https://learn.microsoft.com/en-us/previous-versions/office/developer/sharepoint-2007/aa981314(v=office.12)>:
  each item's security descriptor stored in the index, an access check per result at query time,
  results cached "for each unique security descriptor".
- Microsoft, Indexing Service, "Deferring Nonindexed Trimming",
  <https://learn.microsoft.com/en-us/previous-versions/windows/desktop/indexsrv/deferring-nonindexed-trimming>:
  security trimming after retrieval, so an answer may hold fewer results than the limit.
- Elastic, "Controlling access at the document and field level",
  <https://www.elastic.co/docs/deploy-manage/users-roles/cluster-or-deployment-auth/controlling-access-at-document-field-level>:
  role queries filter documents; scores are computed without them, and aggregations and counts
  can still reveal inaccessible documents.
- Apache ManifoldCF, "Concepts" (release 2.27),
  <https://manifoldcf.apache.org/release/release-2.27/en_US/concepts.html>: allow and deny access
  tokens stored with each document at index time and turned into a query filter from the user's
  tokens (early binding).
- plocate(1), <https://manpages.debian.org/unstable/plocate/plocate.1.en.html>: files are shown
  when the caller has read and execute on every parent directory; the file itself is not checked.
- Two sources consulted only through abstracts or search summaries, not relied on: Zerr et al.,
  "Zerber: r-Confidential Indexing for Distributed Documents" (EDBT 2008), on bounding what an
  index leaks about unreadable documents; and the per-user stores of GNOME Tracker/LocalSearch
  (<https://tracker.gnome.org/faq/>). No primary statement was found on how Spotlight, Windows
  Search or Robinhood filter results by permission today.
## 113. The comparison harness, phase 1 (ADR-0061, journal 0379)

Numbered 113 because another open branch may take §112 on 2026-12-28. The design's sources are
in §108; this section adds what the implementation of phase 1 read. Reused from the repository:
`bench/gen.c` (the manifest), `bench/compare.py` and `bench/report.py` (records, bootstrap,
Mann-Whitney U), `bench/e10/e10-oracle.c` and `tests/permmatrix.c` (what the oracle asks), the
Python library's `QUERY2`, scoped queries and `GET_INFO` (`python/src/moobfs`), and the guest
of `bench/agent-trials/` (virtme-ng with the kernel of `kernel-build.sh`, §90).

- Linux 7.3.4, `include/uapi/linux/posix_acl_xattr.h` and `include/uapi/linux/posix_acl.h`
  (the guest kernel's tree on the test host, read on 2026-12-28): the extended-attribute form
  of an access ACL (`a_version` 2, then `e_tag`, `e_perm`, `e_id` little-endian; tags
  `ACL_USER_OBJ` 0x01 to `ACL_OTHER` 0x20; `ACL_UNDEFINED_ID` -1), which `overlay.acl_xattr()`
  writes instead of running `setfacl`; the mask is the union of the group class, as setfacl(1)
  computes it, <https://man7.org/linux/man-pages/man1/setfacl.1.html>.
- [proc_pid_stat(5)](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html) (`utime` and
  `stime`, fields 14 and 15, in clock ticks) and
  [proc_pid_smaps(5)](https://man7.org/linux/man-pages/man5/proc_pid_smaps.5.html)
  (`smaps_rollup`, `Rss` and `Pss`), read on 2026-12-28: the collector's samples.
- Python 3 `time.clock_gettime_ns(time.CLOCK_MONOTONIC)`,
  <https://docs.python.org/3/library/time.html#time.clock_gettime_ns>, and the `-I` option
  (isolated mode ignores `PYTHON*` variables and does not add the script's directory to
  `sys.path`), <https://docs.python.org/3/using/cmdline.html#cmdoption-I>: the shared clock, and
  why the harness inserts its own directory and `python/src` itself.

## 118. Keeping permissions when a file is replaced by rename (journal 0387)

Sections 112 to 117 may be taken by branches open on 2026-12-28; this one was numbered 118 so
as not to collide with them.

- GNU sed, `-i` (in-place editing writes a temporary file and renames it): its `NEWS` records
  "-i option tries to set the owner and group to the same as the input file", "preserve
  permissions of in-place edited files" and "will correctly replace ACLs when using -i"; sed 4.9
  links the libacl calls `acl_get_fd` and `acl_set_fd` (read on Debian 13's `sed` 4.9,
  `/usr/share/doc/sed/NEWS.gz`, 2026-12-28). The library goes further: where sed only tries,
  `publish` refuses when the owner cannot be kept.
- Python `shutil.copystat` (CPython 3.13 `Lib/shutil.py`): copies the extended attributes,
  `system.posix_acl_access` among them, through `_copyxattr` before `chmod`, the same order as
  `publish` (ACL, then mode), read on 2026-12-28.
- rsync, `--perms`, `--acls`, `--owner`, `--group` (rsync(1)): permissions, ACL, owner and group
  of the destination taken from the source, owner only when the receiver is the superuser.
- Vim, `'backupcopy'` (`:help 'backupcopy'`): with `auto`, Vim renames only when it sees no side
  effect (attributes can be passed on, the file is not a link) and writes in place otherwise.
- Linux 6.12, `fs/posix_acl.c`, `__posix_acl_chmod()`: `chmod` on a file with an access ACL
  rewrites the owner, mask (or owning group when there is no mask) and other entries from the
  mode, leaving named entries and the owning group under the mask; `posix_acl_xattr` layout in
  `include/uapi/linux/posix_acl_xattr.h` (version 2, entries of tag, permission and id), used by
  `python/tests/test_replace.py` to set ACLs without `setfacl`.
- Linux, `Documentation/filesystems/proc.rst`, `/proc/<pid>/fd`: each entry resolves to the
  open file itself, which lets `getxattr` read the ACL of the inode held by an `O_PATH`
  descriptor; `fgetxattr` on that descriptor returned `EBADF` on the test host's 6.12.111.
## 114. Tumbleweed's 7.3.10 for the distribution package tests (journal 0383)

Numbered 114 because other open branches may take §112 and §113. Follows §103 and §105; the
services are the same.

- openSUSE's history, <https://download.opensuse.org/history/>, read on 2026-12-28 (HTTP 200):
  snapshots 20261203 to 20261226. The repository metadata
  (`history/<snapshot>/tumbleweed/repo/oss/repodata/repomd.xml` and its `primary.xml.zst`) lists
  `kernel-default` 7.3.9-1.1 in 20261221 and 7.3.10-1.1 in 20261222, 20261225 and 20261226
  (20261223 and 20261224: metadata not read), one release each; the directory listings of
  20261222 to 20261225 still hold the 7.3.9 files (20261222 also 7.3.8), outside the metadata. In 20261225 and 20261226 the metadata gives the same SHA-512 for
  `kernel-default`, `kernel-default-devel`, `kernel-devel`, `kernel-kvmsmall` and
  `kernel-kvmsmall-devel` 7.3.10-1.1. Their SHA-256, computed with `shasum -a 256` on files
  downloaded from `history/20261226/tumbleweed/repo/oss/` (their SHA-512 equal the metadata's):
  `kernel-default` `20fd50d551b4dc5be8bf9f78b2fa2e8a7f979c1c92fcffb8196c01f7751a20c0`,
  `kernel-default-devel` `28d7e3b00c689f379d0b64992802cc80e3c86c0892a47db2c7eca104aa1eb4c6`,
  `kernel-devel` `a8ad12ff68c753ce7b7eacfd86cfdd6d5e7d9cfb1ebfff5100d766906cb776fc`,
  `kernel-kvmsmall` `701f6ae5a0731d66e7248bedadadc5d9173ce2705ec7e764e0ea2b01ae1c34cd`,
  `kernel-kvmsmall-devel` `ab37ec9c48d739f5b34dc33eaf77ca62d993d90944e72be2d5f63470324e741f`.
- <https://download.opensuse.org/tumbleweed/appliances/>, read on 2026-12-28 (HTTP 200): the
  Minimal-VM Cloud image of Snapshot20261226 only,
  `openSUSE-Tumbleweed-Minimal-VM.x86_64-1.0.0-Cloud-Snapshot20261226.qcow2`, SHA-256
  `cac971d16f4ba03d2b5a27272399842811bc9bd5081ee09f721405a418cd4263` from its `.sha256` file
  (the download checked against it); `history/20261226/tumbleweed/appliances/` is 404. The
  Snapshot20261221 image (7.3.9) is no longer listed; its SHA-256
  `79fcb851cb84e67f644559b48cede7806fa35de3ca29bda75f800080d3a51d5c` was read from its `.sha256`
  file on 2026-12-23 (journal 0367's note).
## 121. Errors while checking query results (ADR-0065, journal 0390, accepted 2026-12-29)

Numbered 121 because §112 to §120 may be taken on branches not yet merged on 2026-12-28. Read on
2026-12-28 for ADR-0065 (issue #269); nothing here was measured. Kernel sources: Linux 7.3.4, the
tree the KASAN pin `KERNEL734_VERSION` builds, read on the test host; the default test kernel
(Debian 6.12.111) was not read for this section. Already cited and reused: §16 (plocate's
per-directory check) and §116 (the restrict-before-computing rule behind ADR-0063).

- Linux 7.3.4, `fs/readdir.c` (`getdents()`, `getdents64()`): an error after some entries were
  copied is dropped and the copied entries returned; the position stays, so the next call returns
  the error. [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/readdir.c?h=v7.3.4)
- Linux 7.3.4, `fs/xfs/xfs_itable.c` (`xfs_bulkstat_one_int()`, `xfs_bulkstat_iwalk()`,
  `xfs_bulkstat()`): `ENOENT` and `EINVAL` from `xfs_iget()` skip the inode; any other error ends
  the walk, inodes already formatted are returned and the cursor left at the failing inode, so
  the next call fails. [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/xfs/xfs_itable.c?h=v7.3.4)
- Linux 7.3.4, `fs/btrfs/ioctl.c` (`search_ioctl()`, `btrfs_ioctl_tree_search()`): errors fail the
  whole call; `EOVERFLOW` alone becomes a short answer; `CAP_SYS_ADMIN` only.
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/btrfs/ioctl.c?h=v7.3.4)
- Linux 7.3.4, `fs/notify/fanotify/fanotify_user.c` (`copy_event_to_user()`): `FAN_NOFD`, or the
  errno itself with `FAN_REPORT_FD_ERROR`, in the event's descriptor field; `FAN_NOPIDFD` and
  `FAN_EPIDFD`; `fs/notify/inotify/inotify_user.c`, `IN_Q_OVERFLOW`; `fs/fserror.c`
  (`fserror_report()`, Darrick J. Wong, 2025): filesystem errors passed to fsnotify
  (`FAN_FS_ERROR`), used by ext4, XFS and f2fs in 7.3.4.
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/fserror.c?h=v7.3.4)
- Linux 7.3.4, `fs/stat.c` (`cp_statx()`, `stx_mask` from `result_mask`): fields not supplied
  are absent from the mask, not an error.
- Linux 7.3.4, `fs/namei.c`: `LOOKUP_NO_SYMLINKS` gives `ELOOP` in `pick_link()`;
  `LOOKUP_NO_XDEV` gives `EXDEV` in `__traverse_mounts()`, `nd_jump_root()` and the
  `follow_dotdot*()` helpers. Basis of ADR-0065 §2's classing of both as "gone".
- Linux 7.3.4, `Documentation/admin-guide/device-mapper/dm-flakey.rst`: the down interval fails
  all I/O; `error_reads`, `drop_writes`, `error_writes`. Basis of the test plan (ADR-0065 §7),
  next to the `dm-flakey` use already in `vm/suite.sh` step `ioerror`.
- The Open Group Base Specifications Issue 8 (POSIX.1-2024), `readdir()`,
  <https://pubs.opengroup.org/onlinepubs/9799919799/functions/readdir.html>: a null pointer and
  `errno` on error (`EOVERFLOW`, `EBADF`, `ENOENT`), no per-entry error.
- The Open Group Base Specifications Issue 8, `nftw()`,
  <https://pubs.opengroup.org/onlinepubs/9799919799/functions/nftw.html>: `FTW_NS` and `FTW_DNR`
  for lack of permission, the walk going on; an error "other than [EACCES]" ends it with -1.
  The split ADR-0065 recommends where the caller is entitled.
- fts(3), Linux man-pages, <https://manpages.debian.org/unstable/manpages-dev/fts.3.en.html>:
  `FTS_NS`, `FTS_DNR`, `FTS_ERR` with `fts_errno` in the entry.
## 119. The comparison harness, phase 2: the SQL back ends (ADR-0061, journal 0388)

Numbered 119 because other open branches take §112 to §118, §120 and §121 on 2026-12-28. The
design's sources are in §108 and §113; this section adds what the implementation of `sql-root`
and `sql-user` read. Reused from the repository: the design of `bench/userspace/udx-watch.c`
(journal 0092: events are hints that name a path to look at again; a watch is added before its
directory is read; an overflow means a full pass; its inotify mask), not its code; the wide
table with composite indexes of journal 0047.

- Linux 7.3.4 (the guest kernel's tree on the test host, read on 2026-12-28):
  `include/uapi/linux/fanotify.h` (event and mark flags, `FAN_REPORT_DFID_NAME`, the info
  records `FAN_EVENT_INFO_TYPE_FID`, `_DFID_NAME` and `_DFID`, `struct
  fanotify_event_metadata`, `struct fanotify_event_info_fid` with its `struct file_handle` and,
  for `_DFID_NAME`, a null-terminated name); `fs/notify/fanotify/fanotify.c`,
  `fanotify_alloc_event()` (an event on a directory itself that is not a directory-entry event
  is reported with the directory's own handle and no name, which the follower takes as "look at
  that directory"); `fs/notify/inotify/inotify_user.c` (`inotify_add_watch()` needs read
  permission on the directory, so a user's follower cannot watch what it cannot list);
  `fs/namei.c`, `acl_permission_check()`, and `fs/posix_acl.c`, `posix_acl_permission()` (the
  owner gets the owner bits whatever the ACL; the ACL is consulted only when the mode has group
  bits; named users and group entries are masked; a matching group entry that does not grant
  denies), which `sqlindex.may()` follows line by line for a caller without capabilities. The
  guest config of `bench/agent-trials/` has `# CONFIG_FANOTIFY is not set`.
- Manual pages, read on 2026-12-28 in the test host's Debian 13 `manpages-dev` 6.9.1:
  [fanotify(7)](https://man7.org/linux/man-pages/man7/fanotify.7.html),
  [fanotify_init(2)](https://man7.org/linux/man-pages/man2/fanotify_init.2.html) and
  [fanotify_mark(2)](https://man7.org/linux/man-pages/man2/fanotify_mark.2.html)
  (`FAN_MARK_FILESYSTEM` needs `CAP_SYS_ADMIN`; since Linux 5.13 a group without it has
  limited functionality: file handles only, no unlimited queue, and inode marks only);
  [open_by_handle_at(2)](https://man7.org/linux/man-pages/man2/open_by_handle_at.2.html)
  (`CAP_DAC_READ_SEARCH`; how the follower turns a directory handle into a path, through
  `/proc/self/fd`); [inotify(7)](https://man7.org/linux/man-pages/man7/inotify.7.html) ("not
  recursive"; `IN_ATTRIB` for a directory and for the entries in it; `IN_Q_OVERFLOW`;
  `max_user_watches`, `max_queued_events`); [unix(7)](https://man7.org/linux/man-pages/man7/unix.7.html)
  (`SO_PEERCRED`: the peer's pid, uid and gid at connect time) and
  [proc_pid_status(5)](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html) (the
  `Groups:` line); [proc_pid_stat(5)](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html)
  (`ppid`, `cutime` and `cstime`, fields 4, 16 and 17: the collector's process trees).
- SQLite (3.46.1 on the test host), read on 2026-12-28 through Context7
  (`/websites/sqlite_docs`): [Datatypes, §4.1 sort
  order](https://www.sqlite.org/datatype3.html) (two BLOBs compare by `memcmp()`, which makes
  the typed values' equality and a string prefix a range on raw bytes) and the [file
  format's record sort order](https://www.sqlite.org/fileformat.html) (BLOBs sort last, by
  `memcmp()`, in an index). Cited for the features used, not read again in this session (their
  use is checked by the offline tests on SQLite 3.46.1 and the system's SQLite of the
  development machine): [Write-Ahead Logging](https://www.sqlite.org/wal.html) (readers and one
  writer concurrently), [row values](https://www.sqlite.org/rowvalue.html) (the
  `(created, ino) < (?, ?)` keyset cursor), [PRAGMA](https://www.sqlite.org/pragma.html)
  (`journal_mode=WAL`, `synchronous=NORMAL`, `query_only`) and
  [ANALYZE](https://www.sqlite.org/lang_analyze.html).
- Python 3.13, cited for the interfaces used, not read again: [`sqlite3`](https://docs.python.org/3/library/sqlite3.html) (`isolation_level=None`
  for explicit transactions; the per-connection statement cache, `cached_statements`) and
  [`ctypes`](https://docs.python.org/3/library/ctypes.html) (`CDLL(None, use_errno=True)`,
  `get_errno()`), for the system calls without a binding.
## 117. Agent memory frameworks on two back ends (ADR-0064, journal 0386, accepted 2026-12-29)

Numbers 112 to 116 are taken by other open branches (among them journal 0379's harness, §113,
ADR-0062's attestations, §115, and ADR-0063, §116); this section is 117 so that they do not
collide. Every page below was read on 2026-12-28, through the GitHub API, PyPI's JSON API,
Context7 or the page itself.

- LangGraph, <https://github.com/langchain-ai/langgraph> (MIT): `libs/checkpoint/langgraph/store/base/__init__.py`
  (`BaseStore`, abstract `batch` and `abatch`; `search` with `namespace_prefix`, `filter`
  operators `$eq`, `$ne`, `$gt`, `$gte`, `$lt`, `$lte`, `limit`, `offset`; `TTLConfig`;
  `IndexConfig.embed` taking a function), `libs/checkpoint/tests/embed_test_utils.py`
  (`CharacterEmbeddings`), `libs/checkpoint-sqlite/langgraph/store/sqlite`,
  `libs/sdk-py/langgraph_sdk/auth/__init__.py` (`@auth.on.store`). Docs:
  <https://docs.langchain.com/oss/python/langgraph/stores>,
  <https://docs.langchain.com/langsmith/custom-auth> (custom auth "does not apply to isolated
  usage of the LangGraph open source library in your own custom server"). PyPI: `langgraph`
  1.3.6, `langgraph-checkpoint-sqlite` 3.2.0, `langgraph-checkpoint-postgres` 3.3.0 (MIT);
  `langgraph-api` 0.20.7 (Elastic-2.0), <https://pypi.org/project/langgraph-api/>. Installed
  and run in a venv on the test host: `langgraph` 1.3.6, `langgraph-checkpoint` 4.4.2,
  `langgraph-checkpoint-sqlite` 3.2.0 (`InMemoryStore`, `SqliteStore.from_conn_string`).
- Letta: <https://github.com/letta-ai/letta> (README: the source now lives in letta-code; the
  `archive` branch holds the retired V1 API server, last commit 2026-08-14, last release
  0.16.8 of 2026-05-14; `letta/schemas/block.py`, `passage.py`, `identity.py` on `archive`);
  <https://github.com/letta-ai/letta-code> (Apache-2.0; v0.34.127 of 2026-12-28; local mode
  without sign-in, Ollama through `OLLAMA_BASE_URL`); MemFS,
  <https://docs.letta.com/letta-code/memfs>; self-hosting,
  <https://docs.letta.com/letta-code/selfhosting> ("The open source Docker image is no longer
  supported as a backend for Letta Code"); Postgres guide of the old server,
  <https://docs.letta.com/guides/selfhosting/postgres>. PyPI `letta` 0.34.12 (Apache-2.0).
  Journal 0344 read memfs-v1 at letta-code `fdd5a40`.
- ai-memory, <https://github.com/akitaonrails/ai-memory> (MIT; repository pushed 2026-12-27):
  README sections "It works for a team" and "Teams and multiple machines" (multi-user auth,
  per-project and workspace grants, audit log; "one server per data directory, never two");
  issue 290, <https://github.com/akitaonrails/ai-memory/issues/290> (pluggable content storage
  closed as not planned by the owner: Markdown in git stays canonical, an external tool may be
  a companion sync or export), and issue 2343,
  <https://github.com/akitaonrails/ai-memory/issues/2343> (the owner's guidance: an external
  adapter over public MCP reads and writes, no core fork; per-project authorization shipped,
  `docs/design-per-project-authz.md`); `docs/client-test-plan.md` and `docs/research-ai-memory.md` here.
- mem0, <https://github.com/mem0ai/mem0> (Apache-2.0; `mem0ai` 2.2.1 of 2026-09-25):
  `mem0/memory/main.py` (`add(..., infer=True)` and the `infer=False` path; `filters` with
  `user_id`, `agent_id`, `run_id`, AND, OR, NOT), `mem0/vector_stores/base.py`
  (`VectorStoreBase`), `mem0/vector_stores/configs.py` (default `qdrant`), `mem0/utils/factory.py`
  (no registration of new vector stores), `mem0/embeddings/mock.py` (`MockEmbeddings`),
  `mem0/configs/base.py` (`history_db_path`), `mem0/memory/telemetry.py` (`MEM0_TELEMETRY`),
  `docs/migration/oss-v2-to-v3.mdx` (graph memory removed from open source),
  `docs/platform/platform-vs-oss.mdx`; its code of conduct's line on fabricated benchmark
  numbers was relayed by the maintainer's session and not read here.
- Zep and Graphiti: Zep Community Edition deprecation,
  <https://www.getzep.com/blog/announcing-a-new-direction-for-zeps-open-source-strategy/> and
  <https://help.getzep.com/ce-deprecation-notice>; <https://github.com/getzep/zep> (now Zep Cloud
  examples); <https://github.com/getzep/graphiti> (Apache-2.0; `graphiti-core` 1.0.1 of
  2026-12-17): README (drivers Neo4j, FalkorDB, Neptune, Relate; reference servers let "any
  caller" use any `group_id`), `graphiti_core/driver/driver.py` (`GraphDriver`),
  `graphiti_core/graphiti.py` (`add_episode`, `add_triplet`), `graphiti_core/embedder/client.py`
  (`EmbedderClient`), commit `3a8a78c9` (Kuzu driver removed, 2026-11-15); namespacing,
  <https://help.getzep.com/graphiti/core-concepts/graph-namespacing> ("your application must
  authorize each group_id").
- Inside the project: `python/src/moobfs/langgraph.py` and `python/src/moobfs/publish.py`
  (`file_mode_for`, used on replace); spec-query-v2 §3 (the homogeneity rule);
  `bench/compare-mcp/judge.py` of pull request 274 at `9a37d271`, the judge the series writes
  for.

## 123. Reporting errors of a query's per-result check (ADR-0065 implemented, journal 0392)

Numbered 123 because §117 to §122 may be taken on branches not yet merged on 2026-12-29. The
prior art of the decision is in ADR-0065 §3 and in §121 (on the ADR's branch): POSIX `nftw()`,
XFS bulkstat, `getdents()`, `plocate` (§16). Read on 2026-12-29 for the implementation and its
test, in Linux 6.12.116 (the tree the KASAN pin `KERNEL_VERSION` builds, on the test host); the
default test kernel's headers (Debian 6.12.111) carry no sources.

- Linux 6.12.116, `fs/namei.c`, `acl_permission_check()` and `generic_permission()`: an error of
  `check_acl()` other than `-EAGAIN` (an access ACL that cannot be read) is returned before the
  capability overrides, so `inode_permission()` gives `EIO` even to root; why the permission
  stage of the check is not an entitlement and why case 3 of the step expects the file left out
  of the mount-wide `QUERY` run as root.
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/namei.c?h=v6.12.116)
- Linux 6.12.116, `fs/xattr.c`, `vfs_getxattr()`: `xattr_permission()` and
  `security_inode_getxattr()` run before the handler reads anything; basis of "an error from
  `getxattr` comes after authorization" (ADR-0065 option E, case 3).
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/xattr.c?h=v6.12.116)
- Linux 6.12.116, `fs/ext4/namei.c`, `ext4_lookup()`: an error reading the directory block
  (`ext4_lookup_entry()`) is returned as the lookup's error (`ERR_CAST(bh)`), which is what the
  step's error segment over a directory block produces.
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/ext4/namei.c?h=v6.12.116)
- Linux 6.12.116, `drivers/md/dm-target.c`, the `error` target (`io_err_ctr()`, `io_err_map()`):
  every I/O to its segment fails; the step reloads a live table with `dmsetup suspend --nolockfs`,
  `reload` and `resume`, as step `ioerror` does with `dm-flakey`.
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/md/dm-target.c?h=v6.12.116)
- Linux 6.12.116, `Documentation/admin-guide/sysctl/vm.rst`, `drop_caches`: only clean caches
  and reclaimable objects are dropped. Found in the step's first runs on 6.12.111: on ext4 a
  directory block written in the same mount was still read from memory after `drop_caches`
  while a direct read of it failed (most likely held by jbd2's checkpoint list until written
  back; not traced), so the step mounts every lower again before the fault; on btrfs the
  extent buffers were not freed at all (the `btrfs_extent_buffer` slab kept its count across
  `drop_caches`), so there the fault does not reach a lookup (on 7.3.4 it does).
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Documentation/admin-guide/sysctl/vm.rst?h=v6.12.116)
- Linux 7.3.4, `fs/btrfs/inode.c`, `btrfs_opendir()` → `btrfs_get_dir_last_index()`: the first
  open of a directory whose index count is not known reads it from the tree, so under a fault
  that open fails; the step holds the control directories open before the fault.
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/fs/btrfs/inode.c?h=v7.3.4)
- Linux 6.12.116, `samples/trace_events/trace-events-sample.h`: `TRACE_DEFINE_ENUM()` exports
  the enum values `__print_symbolic()` prints, so that user-space tools parse the stage of
  `moobfs_query_check_error`.
  [source](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/samples/trace_events/trace-events-sample.h?h=v6.12.116)
- debugfs(8), e2fsprogs 1.47.2 (the guest's), `blocks` and `stat` ("File ACL:"): the blocks of a
  directory and the external attribute block of a file, used to place the error segments.

## 120. The comparison harness, phase 3: the FUSE back ends (ADR-0061, journal 0389)

Numbered 120 because other open branches take §112 to §119 and §121 on 2026-12-28. The FUSE
opponent's own sources (libfuse's examples, `fs/fuse/`, the passthrough and io_uring work) are
in §81 and §89; this section adds what phase 3 read to wire that opponent, unchanged, into the
harness. Everything was read on 2026-12-28.

- libfuse 3.18.3, the release pinned by SHA-256 in `bench/e10/libfuse-build.sh`,
  <https://github.com/libfuse/libfuse/releases/tag/fuse-3.18.3>, from its source tree:
  `lib/fuse_lowlevel.c` (`fuse_session_mount()` takes a mount point of the form `/dev/fd/N` as
  an already mounted channel, via `fuse_mnt_parse_fuse_fd()` of `lib/mount_util.c`), the reason
  `fusesys.py` can start a per-user daemon on a mount made for it; `util/fusermount.c` (the
  setuid helper mounts with `MS_NOSUID | MS_NODEV` and
  `fd=%i,rootmode=%o,user_id=%u,group_id=%u`), what `fusesys.py` does in its place where the
  guest has no `fusermount3`; and `meson.build` and `lib/meson.build` (io_uring is built only
  when both liburing and libnuma are found, and `lib/fuse_uring.c` includes `numa.h`), why the
  build needs libnuma's headers.
- Debian 13's `libnuma-dev` 2.0.19-1, <https://packages.debian.org/trixie/libnuma-dev>: its
  headers and `numa.pc`, extracted with `dpkg -x` into the build directory, not installed.
- Linux 7.3.4 (the guest kernel's tree on the test host): `fs/fuse/inode.c` (the mount
  parameters `fd`, `rootmode`, `user_id`, `group_id`, `default_permissions`),
  `fs/fuse/dev_uring.c` (the `enable_uring` parameter of the `fuse` module, mode 0644, so root
  turns it on at run time), and `Documentation/filesystems/fuse/fuse.rst`, `fuse-io-uring.rst`
  and `fuse-passthrough.rst`.
- Python 3 `subprocess.Popen` (`user`, `group`, `extra_groups` since 3.9; `pass_fds`),
  <https://docs.python.org/3/library/subprocess.html#subprocess.Popen>, and `ctypes`,
  <https://docs.python.org/3/library/ctypes.html>: the per-user daemons started as their users
  with the `/dev/fuse` descriptor, and `mount(2)`, `umount2(2)` and `fgetxattr(2)` called
  directly; CPython's `os.getxattr()` (`Modules/posixmodule.c`) tries a 128-byte buffer before
  `XATTR_SIZE_MAX` and would send a one-trip query twice, so `e10chan.py` calls `fgetxattr`
  with one 64 KiB buffer, as `bench/e10/e10-query.c` does.
- [mount(2)](https://man7.org/linux/man-pages/man2/mount.2.html) and
  [umount2(2)](https://man7.org/linux/man-pages/man2/umount.2.html).
## 125. Agent memory frameworks, phase 1: LangGraph's stores in an open-loop run (ADR-0064, journal 0395)

Numbers 122 and 123 are taken by other open branches (journal 0391's Qdrant back end, journal
0392's correction), and 124 is left to a branch in progress; this section is 125 so that they
do not collide. Read on 2026-12-29, through Context7, PyPI or the pinned sources installed on
the test host.

- `PostgresStore` and `PoolConfig`,
  <https://reference.langchain.com/python/langgraph.store.postgres/base/PostgresStore> and
  <https://reference.langchain.com/python/langgraph.store.postgres/base/PoolConfig>
  (`from_conn_string(conn_string, pool_config=...)`, "a connection pool ... for concurrent
  requests"; `setup()` runs the migrations). Read in the pinned sources
  (`langgraph-checkpoint-postgres` 3.3.1, `langgraph/store/postgres/base.py`, `_cursor`): every
  cursor of the synchronous store takes the store's one lock, with a single connection or a
  pool, so its calls do not overlap within one process. `langgraph-checkpoint-sqlite` 3.2.0,
  `langgraph/store/sqlite/base.py`: one connection opened with `check_same_thread=False` and a
  lock. `langgraph-checkpoint` 4.4.2, `langgraph/store/memory/__init__.py`: `InMemoryStore`
  keeps a `defaultdict` per namespace and iterates it in Python, with no lock.
- psycopg 3, <https://www.psycopg.org/psycopg3/> (LGPL-3.0; `psycopg` 3.3.11, `psycopg-binary`
  3.3.11) and psycopg-pool, <https://www.psycopg.org/psycopg3/docs/advanced/pool.html>
  (LGPL-3.0; 3.3.4), the driver and pool `PostgresStore` uses.
- PostgreSQL 17.12, the Docker official image `postgres:17`, <https://hub.docker.com/_/postgres>,
  run by digest `sha256:00bac32e99d4924150fa2a55aa5ae7ef0cea493b04f9484af55219ca20152a57`
  (PostgreSQL License).
- pip-tools 7.7.0, <https://github.com/jazzband/pip-tools> (BSD-3-Clause), `pip-compile
  --generate-hashes`, run in `python:3.13-slim` by digest
  `sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f`; pip's hash-checking
  mode, <https://pip.pypa.io/en/stable/topics/secure-installs/>.
- Inside the project: ADR-0061's harness, `bench/compare-mcp/agents.py` (open-loop agents,
  probers) and `mutator.py` (oracle before and after each call, events revoke, grant and fresh),
  whose design `bench/memory-frameworks/openloop.py` follows without importing them, and
  `judge.py`, used unchanged from `main` at `5c8187a1`.

## 122. The comparison harness, phase 4: the Qdrant back end (ADR-0061, journal 0391)

Numbered 122 because other open branches take §112 to §121 on 2026-12-29. The design's sources
are in §108 and §113; this section adds what the implementation of `qdrant` read. Reused from
the repository: the design of `sql-root`'s follower and broker (journal 0388, on an unmerged
branch when this section was written; on `main` since pull request 278): fanotify with a filesystem mark and directory handles resolved by
`open_by_handle_at`, events as hints that name a path to look at again (journal 0092), a broker
that learns the caller from `SO_PEERCRED`, and its port of the kernel's permission check
(`acl_permission_check()` in `fs/namei.c` and `posix_acl_permission()` in `fs/posix_acl.c` of
Linux 7.3.4, which journal 0388 read line by line; ported here, not read again).

- Qdrant documentation, read on 2026-12-29 through Context7 (`/websites/qdrant_tech`):
  [Points](https://qdrant.tech/documentation/manage-data/points/) (scroll returns points sorted
  by id, `offset` and `next_page_offset` page an unordered scroll; `order_by` needs a payload
  index that supports range conditions, disables offset pagination and pages with `start_from`
  and a `must_not` `has_id` filter instead; delete by filter);
  [Payload](https://qdrant.tech/documentation/manage-data/payload/) and
  [Indexing](https://qdrant.tech/documentation/manage-data/indexing/) (`PUT
  /collections/{name}/index` with `field_schema` `keyword` or `integer`; indexes created before
  the data is loaded); [filtering pitfalls](https://qdrant.tech/documentation/search-design/vector-search-filtering/)
  (a field with several values matches when any value does; floats need `range`, not `match`;
  ordering needs a range index). Cited for features used, not read again in this session:
  [security](https://qdrant.tech/documentation/guides/security/) (the `api-key` header and
  `QDRANT__SERVICE__API_KEY`), [configuration](https://qdrant.tech/documentation/guides/configuration/)
  (`QDRANT__SECTION__KEY` environment variables: `service.host`, `http_port`, `grpc_port`,
  `storage.storage_path`, `telemetry_disabled`) and
  [multitenancy](https://qdrant.tech/documentation/guides/multiple-partitions/) (`is_tenant`, one
  tenant value per point: why ADR-0061 records it as not applicable to a reader list).
- Qdrant 1.21.0, <https://github.com/qdrant/qdrant/releases/tag/v1.21.0>, the newest release on
  2026-12-29; its official image `qdrant/qdrant:v1.21.0`, digest
  `sha256:2cbc4543e574deb7df55e41eea0acfe577765ed5c3eebd850e9b6000466aeb23` (`docker image
  inspect` on the test host), whose `config/config.yaml` and `config/production.yaml` were read
  for the defaults (HTTP 6333, gRPC 6334, `./storage`, telemetry on by default).
- Behaviour observed, not read in Qdrant's source: a `range` condition `gte = lte = c` on an
  integer index missed points whose value `c` (a nanosecond time, above 2^53) it should have
  matched, as if its bounds were 64-bit floats; `match` on the same integer index matched them.
- Python 3.13, cited for the interfaces used, not read again: [`http.client`](https://docs.python.org/3/library/http.client.html)
  (one keep-alive connection; a request's headers and body are sent in one write) and
  [`http.server`](https://docs.python.org/3/library/http.server.html) with
  [`socketserver.StreamRequestHandler`](https://docs.python.org/3/library/socketserver.html)
  (`wbufsize`, `disable_nagle_algorithm`), for the tests' stand-in server.
- Nagle's algorithm, [RFC 896](https://www.rfc-editor.org/rfc/rfc896), and delayed
  acknowledgement, [RFC 1122 §4.2.3.2](https://www.rfc-editor.org/rfc/rfc1122#section-4.2.3.2):
  the likely reason why the first version of the tests' stand-in server, which wrote each
  response as headers and then body in two small writes, made the tests stall on the test
  host's loopback (Linux) and not on the development machine (macOS).

## 127. The judge's straddling probes and LangGraph's stores in the comparison harness (ADR-0061, ADR-0064, journal 0397)

Number 126 is left to other branches in progress; this section is 127 so that they do not
collide. Read on 2026-12-30 through Context7 (`/langchain-ai/langgraph`, the sources on
`main`), not in the pinned sources:

- `langgraph-checkpoint-postgres`, `AsyncPostgresStore.from_conn_string` and `_cursor`
  (<https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-postgres/langgraph/store/postgres/aio.py>,
  `.../checkpoint/postgres/aio.py`): without `pool_config` the store opens one connection, and
  a shared connection's cursors are serialized by the store's lock; with a pool each call takes
  its own connection. Behind the choice of one `PostgresStore`, one connection, per agent
  process (the maintainer's decision of 2026-12-29), which keeps that lock out of the way of
  other agents.
- `langgraph-checkpoint-sqlite`, `from_conn_string`
  (<https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-sqlite/langgraph/checkpoint/sqlite/__init__.py>):
  `sqlite3.connect(..., check_same_thread=False)` with the store's own lock; several processes
  each open their own connection on one file, with SQLite's default locking and busy timeout
  (Python's `sqlite3`, <https://docs.python.org/3/library/sqlite3.html>, 5 s).
- Inside the project: `bench/memory-frameworks/openloop.py`'s `revoke_windows()` (journal 0395),
  whose rule (a probe counts only when it ended before the next change) the judge now applies.
## 131. Agent memory frameworks, phase 2: Letta Code's memfs-v2 on plain ext4 and on MoobFS (ADR-0064, journal 0399)

Numbered 131 because the branches running at the same time take the numbers before it
(127 is the judge branch's); renumber at rebase if needed. Read on 2026-12-30.

- Letta Code, <https://github.com/letta-ai/letta-code> (Apache-2.0), release **v0.34.130** of
  2026-12-29, commit `02d303efe664c57042e80932614488447a5b8761` (the tag points at it, and the
  npm package `@letta-ai/letta-code@0.34.130` names it as its `gitHead`; npm integrity
  `sha512-YRTGWbFjR2heqEWiQtltsS1osHFm5Jr4HRQdOwYAOI+LV/+Q9WqskPoBSfNQ/xIsz+30m59e77GyvuO0VFDrNA==`).
  Read, not run, from a shallow clone of the tag; the SHA-256 of each file is in
  `bench/memory-frameworks/letta_select.py` (`PIN`):
  - `src/agent/memory-format.ts`: `detectMemoryFormat` (a root `MEMORY.md` makes memfs-v2),
    `isCoreMemoryPath` (memfs-v2: the root files), `isProjectedMemoryPath` (every ancestor has
    a `MEMORY.md`; `skills/` never);
  - `src/memory-frontmatter.ts`: `validateMemoryFileFrontmatter` (memfs-v2: `name` and
    `description` only, neither empty, no duplicates; `MEMORY.md` without front matter);
  - `src/utils/frontmatter.ts`: `parseFrontmatter` (flat keys, lists, `|` and `>` block
    scalars with chomping);
  - `src/backend/local/system-prompt-compilation.ts`: `collectCommittedMemoryFiles` (from the
    committed tree through `git ls-tree` and `git show`; memfs-v2 reads only the root files and
    first-level directory indexes) and `renderRootMemoryProjection` (`<deferred-memory>`);
  - `src/tools/impl/memory.ts` (`renderDirectory`: the Memory tool's listing, 10 entries newest
    first, descriptions from front matter or a directory's index), `memory-last-edited.ts`
    (`memoryEditTimes` from `git log`, else `latestMemoryMtime`), `truncation.ts`
    (`MEMORY_MAX_ENTRIES` 10);
  - `src/tools/impl/write.ts` with `src/utils/text-files.ts` (`writeUtf8Text`: `fs.writeFile`, a
    write in place), why the watcher reacts to `IN_CLOSE_WRITE`;
  - `src/skills/builtin/letta/managing-shared-memory/SKILL.md` (shared memory: repositories on
    Letta Cloud, one clone per agent next to its memory directory, permissions kept by the cloud,
    "Detach (leaves the local mount directory in place)"), `src/agent/attached-repositories.ts`
    (`GET /v1/agents/<id>/repositories`, a `permissions` field per repository),
    `src/permissions/cross-agent-guard.ts` (an agent's tools refused another agent's directory,
    an application check within one user's agents).
- inotify(7), <https://man7.org/linux/man-pages/man7/inotify.7.html>: `IN_CLOSE_WRITE`,
  `IN_MOVED_TO`, `IN_Q_OVERFLOW` and the advice to rescan after an overflow; watches are not
  recursive. In the guest kernel's sources (Linux 7.3.4): `fs/notify/inotify/inotify_user.c`
  (`max_queued_events`, 16384 on the test host), `fs/file_table.c` (`__fput` calls
  `fsnotify_close` on the user's file, so a write through the MoobFS mount is reported on the
  mount's inode), `fs/backing-file.c` (the layer's backing files, as overlayfs's).
  `letta_watch.py probe` confirmed `IN_CREATE` and `IN_CLOSE_WRITE` on the mount in the guest.
- Prior art for a user-space watcher that keeps an index fresh: Watchman,
  <https://facebook.github.io/watchman/> (MIT; inotify on Linux, a full "recrawl" after an
  overflow), and Git's file-system monitor hook, <https://git-scm.com/docs/githooks#_fsmonitor_watchman>;
  the watcher here follows the same pattern (a watch per directory, a scan of a new directory, a
  full scan on overflow), at a much smaller scale.
- Letta Code's `parseFrontmatter` (`src/utils/frontmatter.ts`, above) is also what the adapter
  uses since the maintainer's decision of 2026-12-30, through its port in `letta_select.py`; YAML
  block scalars as YAML 1.2 defines them, <https://yaml.org/spec/1.2.2/#81-block-scalar-styles>
  (literal `|`, folded `>`, chomping `-` and `+`), of which Letta implements the subset ported.
- Linux `xattr_permission` (`fs/xattr.c`): a `user.*` attribute of a regular file needs write
  permission on it, why one watcher per writing user can update only the files that user may
  write (the configuration page's choice, `bench/memory-frameworks/config-letta.md`).
- Python's `ctypes`, <https://docs.python.org/3/library/ctypes.html>, to call `inotify_init1`
  and `inotify_add_watch` from the C library without a third-party package.
- Inside the project: `bench/agent-trials/letta_adapter.py` (journal 0344, memfs-v1 at
  letta-code `fdd5a40`), extended here; `bench/memory-frameworks/openloop.py` (journal 0395),
  whose agents, probers and events the Letta driver reuses; `bench/compare-mcp/judge.py`,
  unchanged from `main` at `aef9086d`.

## 128. Agent memory frameworks, phase 3: ai-memory by option C and option A (ADR-0064, journal 0398)

Numbered 128 on 2026-12-30: §127 is the judge's (journal 0397) and §131 the Letta Code
branch's (journal 0399). Read on 2026-12-30 from the pinned release, its tag's sources and the
binary run on the test host.

- ai-memory, <https://github.com/akitaonrails/ai-memory> (MIT), release
  [v3.8.4](https://github.com/akitaonrails/ai-memory/releases/tag/v3.8.4), commit
  `24e7e530eda0de3d43f074a70299aa71b1a61a5a`; the asset `ai-memory-linux-x86_64.tar.gz`, SHA-256
  `9c48ab632bf1525ff3dd9dbcfd4317542c17767c140389cf85a2715c1886fcb2`, its binary SHA-256
  `2bb10c8acc8b070d94ac11cbf3e5537fe764d389d7f0ac5c83f543513715e0dd`. Read at that tag:
  `docs/users.md` (the four resolution rungs, human users and `aim_` API keys, "Per-project
  access": `restricted` projects, `read` and `write` grants, the creator, workspace grants,
  "Gates entry, never rows", and the limitation "No per-page RBAC within a project. This one is
  deliberate"), `docs/design-per-project-authz.md` (the `authorize_project` choke point,
  `project_grants`, `access_mode`, the `readable_repository_sql` filter before `LIMIT`),
  `crates/ai-memory-cli/templates/config.default.toml` (`embedding_provider = "none"`,
  `[maintenance]`, `[auth] new_projects_restricted`), `crates/ai-memory-mcp/src/server.rs`
  (`QueryArgs`, `WritePageArgs`, `memory_write_pages_batch` and its limit of 100, the limit of
  `memory_query` clamped to 1..100, its optional `kind` and `tag` filters),
  `crates/ai-memory-store/src/reader.rs` (`search_pages`: FTS5 `MATCH`, an empty query answers
  nothing) and `crates/ai-memory-wiki/src/atomic.rs` (`write_atomic`: a `tempfile` in the same
  directory, then a rename over the page).
- The `tempfile` crate, <https://docs.rs/tempfile> (MIT or Apache-2.0): `NamedTempFile` creates
  its file with mode 0600 on Unix, which is why every page that ai-memory writes is 0600 whatever
  its umask, and why the sidecar sets the space's mode after each write.
- The Model Context Protocol, Streamable HTTP transport,
  <https://modelcontextprotocol.io/specification/2025-06-18/basic/transports> (session header
  `Mcp-Session-Id`, JSON or server-sent events in answer to a POST); ai-memory 3.8.4 runs it
  stateless (`stateful=false` in its log), so `aimemory_client.py` sends `tools/call` alone.
- Linux `inotify(7)` (`IN_CLOSE_WRITE`, `IN_MOVED_TO`, `IN_CREATE`, `IN_Q_OVERFLOW`),
  `acl(5)` and `setfacl(1)` (`--set`, `-b`; acl 2.3.2 on the test host), and `setpriv(1)`
  (util-linux 2.41, `--reuid`, `--regid`, `--clear-groups`), used by the sidecar and the guest
  script.
- Inside the project: `bench/client/aimem-sidecar.py` and `aimem-workload.py` (journals 0063 and
  0071: the live front-matter mirror and the MCP writes this series extends to grants and
  several users); `python/src/moobfs/mcp.py` (`Memory`, the tool code of ADR-0024's server,
  called in process); `bench/memory-frameworks/openloop.py` (journal 0395: `Prober`, `Agent`,
  `events`), `memfw.py` (`plan`, `judge_op`, `typed_attrs`, `repolicy`) and
  `bench/compare-mcp/judge.py`, all used unchanged from `main` at `aef9086d`.

## 133. Agent memory frameworks, phase 4: mem0 hybrid, and Graphiti's add_triplet (ADR-0064, journal 0401)

Number 133 was given to this branch so that it does not collide with §124 to §132 on other open
branches of 2026-12-30. Read on 2026-12-30 in the pinned sources installed on the test host
(`requirements-mem0.txt`, `requirements-graphiti.txt`) unless a link says otherwise.

- mem0, `mem0ai` 2.2.1, <https://github.com/mem0ai/mem0> (Apache-2.0), read in the installed
  package: `mem0/memory/main.py` (`Memory.__init__`: the embedder, vector store and LLM built
  from the configuration, the SQLite history; `add` with `infer=False` storing each message as
  given through `_create_memory`; `search` requiring `user_id`, `agent_id` or `run_id` in
  `filters`, `threshold` 0.1 by default, an over-fetch of `max(4 × top_k, 60)`, then
  `score_and_rank`, skipping a candidate whose payload `data` is empty; `get`, `get_all`,
  `update` with `metadata` keeping identity keys, `delete`; `_create_memory` and
  `_update_memory` writing the text as `data`, its MD5 `hash` and `text_lemmatized` into the
  payload and the history, which is why the hybrid passes the path as mem0's text since the
  maintainer's decision of 2026-12-30),
  `mem0/vector_stores/qdrant.py` (`_create_filter`: equality, a list as `MatchAny`, operators
  `in`, `nin`, `gt` and others; payload indexes on `user_id`, `agent_id`, `run_id`, `actor_id`
  for a server only; BM25 through fastembed when installed), `mem0/utils/factory.py` (the fixed
  provider lists of `EmbedderFactory` and `LlmFactory`, `register_provider` for LLMs only),
  `mem0/embeddings/configs.py` and `mem0/llms/configs.py` (provider names validated against
  those lists), `mem0/embeddings/mock.py` (`MockEmbeddings`, a constant 10-dimensional vector),
  `mem0/llms/lmstudio.py` and `mem0/embeddings/lmstudio.py` (an OpenAI client on a base URL,
  no network at construction), `mem0/memory/setup.py` (`MEM0_DIR`, created at import),
  `mem0/memory/storage.py` (`SQLiteManager` and its lock), `mem0/utils/spacy_models.py`,
  `lemmatization.py`, `entity_extraction.py` (spaCy optional, a fallback when it is absent),
  `mem0/utils/scoring.py` (`score_and_rank`: the threshold gates the semantic score).
- `qdrant-client` 1.21.0, <https://github.com/qdrant/qdrant-client> (Apache-2.0), used through
  mem0's provider (`QdrantClient(host, port, api_key, https)`), not read further. The Qdrant
  server binary and its image are §122's (journal 0391), the same digest and SHA-256.
- Graphiti, `graphiti-core` 1.0.1, <https://github.com/getzep/graphiti> (Apache-2.0), read in the
  installed package: `graphiti_core/graphiti.py` (`Graphiti.__init__`: a default
  `OpenAIClient`, which refuses to start without credentials, when no `llm_runtime` is given;
  `add_triplet`: name embeddings, `resolve_extracted_nodes` for a node whose uuid is not in the
  group, `gather_edge_candidates`, `resolve_extracted_edge`, then `add_nodes_and_edges_bulk`),
  `graphiti_core/utils/maintenance/edge_operations.py` (`_dedupe_extracted_edge`: with no
  related and no invalidation candidate, only `_extract_edge_timestamps`, which returns early
  when `valid_at` is set; otherwise `decide_edge_against_candidates`, whose only path without a
  model call is a candidate with the same endpoints and the same normalized fact, and which
  calls the prompt `dedupe_edges.resolve_edge` in every other case; `gather_edge_candidates`:
  two hybrid searches, BM25 and cosine, in the edge's group),
  `graphiti_core/utils/maintenance/node_operations.py` (`resolve_nodes_with_candidates`:
  identity rule, similarity rule, then the LLM for the nodes left), `graphiti_core/llm_client/`
  (`LLMClient._generate_response`, `LLMRuntime`, `LLMTransport.model`), `embedder/client.py`
  and `cross_encoder/client.py` (the abstract clients), `search/search_filters.py`
  (`SearchFilters`: node labels, edge types, dates, uuids; no filter on an edge's own
  attributes), `search/search_config_recipes.py` (`EDGE_HYBRID_SEARCH_RRF`),
  `driver/falkordb_driver.py` (`FalkorDriver(host, port, database)`),
  `telemetry/telemetry.py` (`GRAPHITI_TELEMETRY_ENABLED`).
- FalkorDB, <https://github.com/FalkorDB/FalkorDB> (the server's licence was not read in this
  session; the Python client is `falkordb` 1.8.2): the image `falkordb/falkordb:latest` of
  2026-12-30, digest
  `sha256:3a6c93812690b582ce53557111b00511f678c7a00537c2b3743d11635b1e86e6` (graph module
  version 60402, Valkey 9.2.2, from `MODULE LIST` and `redis-server --version` in the
  container), run on the test host's loopback for `graphiti_probe.py` only.
- pip-tools 7.7.0, <https://github.com/jazzband/pip-tools> (BSD-3-Clause): `pip-compile
  --generate-hashes --strip-extras --allow-unsafe`, as for §125's LangGraph requirements.

## 129. E3's last negative rounds and E5's cost (journal 0402)

Numbered 129 because other open branches take the sections before it on 2026-12-30. The classes,
the kernel paths of the stale-inode cases and the reason for the `-ECHILD` line of a permission
function that judges the layer's inode are in §77 (Linux 6.12.116); this section adds what the
three rounds of journal 0402 rest on, read on the test host in the KASAN pins' trees.

- Linux 6.12.116, `fs/posix_acl.c`: `vfs_set_acl()` (line 1096) checks `may_write_xattr()` and
  calls `set_posix_acl()`, which refuses with `EPERM` unless `inode_owner_or_capable()` (line
  954) on the inode it is given; on the layer that is the layer's cached inode, then the lower's
  inode when the layer's `moobl_set_acl()` calls `vfs_set_acl()` on the lower.
- Linux 6.12.116, `fs/ioctl.c`: `vfs_fileattr_set()` (line 668) refuses with `EPERM` unless
  `inode_owner_or_capable()` (line 678), the same two-inode pattern for `FS_IOC_SETFLAGS`.
- Linux 7.3.4, `fs/posix_acl.c` (`set_posix_acl()`, the owner check at line 952) and
  `fs/file_attr.c` (`vfs_fileattr_set()`, line 268, the owner check at line 278; the file
  attributes moved out of `fs/ioctl.c`): the same checks.
- `fs/namei.c`, `may_o_create()` (6.12.116 line 3502, 7.3.4 line 4315): an `O_CREAT` open asks
  `inode_permission()` of the parent's inode, the layer's directory, before `->create`; with
  `moobl_permission()` that is the lower directory's answer, which is the first of the two
  guards the isolating creation round removes.
- Journals 0332, 0334, 0335 and 0358 for E5's count and cost; no new source.

## 136. The memory-framework gaps and a batch check of candidates (ADR-0067, journal 0406)

Numbered 136 because other open branches take the sections before it on 2026-12-31. Read on the
test host in the tree of the KASAN pin, Linux 7.3.4 (`~/e13/kcache/linux-7.3.4`); the 6.12 tree
was not re-read for this ADR.

- `fs/open.c`: `SYSCALL_DEFINE4(faccessat2, ...)` (line 539) and `do_faccessat()` (line 463),
  with `access_need_override_creds()` and `AT_EACCESS`; `security_file_open()` (line 973), called
  at open and not by an access check.
- `fs/namei.c`: `inode_permission()` (line 628), which ends in `security_inode_permission()`;
  `include/linux/namei.h`: `LOOKUP_NO_SYMLINKS`, `LOOKUP_NO_XDEV`, `LOOKUP_BENEATH`;
  `include/uapi/linux/openat2.h`: `RESOLVE_NO_XDEV`, `RESOLVE_NO_SYMLINKS`, `RESOLVE_BENEATH`.
- `fs/fhandle.c`: `may_decode_fh()` (line 317): `open_by_handle_at()` needs
  `CAP_DAC_READ_SEARCH`; the relaxed path admits only directories (`O_DIRECTORY`), where the
  caller could mount or bind-mount an unobstructed subtree.
- `fs/xfs/xfs_ioctl.c`: `xfs_ioc_bulkstat()` (line 264) refuses without `CAP_SYS_ADMIN`.
- `include/uapi/linux/io_uring.h`: `IORING_OP_OPENAT`, `IORING_OP_STATX`, `IORING_OP_OPENAT2`;
  `io_uring/io_uring.c`: the `io_uring_disabled` sysctl.
- `include/linux/stat.h` and `fs/stat.c` (lines 108 and 710): `STATX_CHANGE_COOKIE`, filled
  from `i_version` where the filesystem keeps it, and "kernel-only for now", masked out of the
  reply to user space; `include/linux/iversion.h`: `inode_query_iversion()`,
  `inode_maybe_inc_iversion()`.
- `include/uapi/linux/fanotify.h`: `FAN_REPORT_FID`, `FAN_ATTRIB`, `FAN_MODIFY`;
  `include/uapi/linux/landlock.h`: `LANDLOCK_ACCESS_FS_READ_FILE`.
- The project's own: `caller_may_read()` and `check_err_omits()` in `layer/index.c` (`main` at
  `d3c0826e`); `python/src/moobfs/scan.py` (`os.access` with effective ids);
  `python/src/moobfs/publish.py`; GUFI (§2) and ADR-0009.
- RFC 8881, "Network File System (NFS) Version 4 Minor Version 1 Protocol" (2020), §18.1, the
  `ACCESS` operation: https://www.rfc-editor.org/rfc/rfc8881
- mem0 2.2.1, open-source metadata filters: the documentation
  (`docs/open-source/features/metadata-filtering.mdx` and `docs/platform/platform-vs-oss.mdx` at
  https://github.com/mem0ai/mem0/tree/v2.2.1, through Context7, library `/mem0ai/mem0/v2.2.1`)
  and `mem0/vector_stores/qdrant.py` of the pinned wheel on the test host (operators `eq`, `ne`,
  `gt`, `gte`, `lt`, `lte`, `in`, `nin`, `contains`, `icontains`; `AND`, `OR`, `NOT`).
- LangGraph's store filter: `langgraph/store/base/__init__.py` (the `search()` docstring:
  `$eq`, `$ne`, `$gt`, `$gte`, `$lt`, `$lte`) and `langgraph/store/memory/__init__.py`
  (the operator comparison at lines 579 to 590), read in `langgraph-checkpoint` 4.3.0 on the test host; the series pins
  4.4.2, which was not re-read. The documentation of `BaseStore.search`:
  https://docs.langchain.com/oss/python/langgraph/stores (through Context7).

## 138. Letta Code's memory in the comparison harness: per-user watchers, writes by rename, a freshness probe of one attribute (ADR-0061, ADR-0064, journal 0408)

Numbered 138 because the branches running at the same time take the numbers before it;
renumber at rebase if needed. Read on 2026-12-31.

- Git, <https://github.com/git/git>, `entry.c` at `master` `b8df996a24bc06948c56486b388fbc1434fcb18b`
  (GPL-2.0): `checkout_entry_ca` unlinks an existing file ("We unlink the old file, to get the
  new one with the right permissions"), then `create_file` opens the path with
  `O_WRONLY | O_CREAT | O_EXCL` and mode 0666 or 0777 (less the umask); only `to_tempfile`
  (`.merge_file_XXXXXX`, for diff tools) writes elsewhere. So a checkout or `git pull` does not
  write by rename, as journal 0399 had said: it removes the name and creates a new inode, which
  drops a per-file ACL. Why journal 0408 corrects that sentence and keeps the mode and ACL in its
  write by rename.
- rename(2), <https://man7.org/linux/man-pages/man2/rename.2.html>: replacing `newpath`
  atomically, so no process sees it missing; the write-a-temporary-file-then-rename pattern of
  atomic writers. inotify(7) (§131) reports it as `IN_MOVED_TO` on the target directory, which
  `letta_watch.py` already handled.
- acl(5), <https://man7.org/linux/man-pages/man5/acl.5.html>, and the guest kernel's
  `fs/posix_acl.c` (Linux 7.3.4): an access ACL is the `system.posix_acl_access` attribute, which
  an owner may copy onto another file with `setxattr`; how the write by rename keeps a shared
  item's ACL.
- Linux `xattr_permission` (`fs/xattr.c`, §131): reading a `user.*` attribute needs read
  permission on the file, so the freshness probe, run as the agent's uid, also fails as soon as
  the agent may not read the memory; writing one needs write permission, why each watcher skips
  (and counts) the files its user may not write. `access(2)`,
  <https://man7.org/linux/man-pages/man2/access.2.html>, for that check (real and effective
  uid are the same after the watcher's `setuid`).
- Python's `os.setgroups`, `os.setgid`, `os.setuid`, `os.getxattr`, `os.setxattr`,
  <https://docs.python.org/3/library/os.html>: the watcher's change of user after its imports
  (the test users cannot read the checkout), and the probe's and the write's attribute calls.
- Inside the project: `bench/compare-mcp/langgraphsys.py` (journal 0397), whose `_load` and
  `run_mutator` are the open-loop body the Letta systems share, `agents.probe_loop`, and
  `judge.py` with the straddling rule of journal 0397; `bench/memory-frameworks/letta_watch.py`,
  `letta_backends.py`, `letta_helper.py` and `letta_select.py` (journal 0399).

## 139. ai-memory in the comparison harness: MCP over stdio, and grant notifications (ADR-0061, ADR-0064, journal 0409)

Numbered 139 on 2026-12-31: the sections before it belong to other open branches. Read on
2026-12-31.

- The Model Context Protocol, stdio transport,
  <https://modelcontextprotocol.io/specification/2025-06-18/basic/transports> (read through
  Context7, `/websites/modelcontextprotocol_io_specification_2025-06-18`): the client launches
  the server as a subprocess; newline-delimited JSON-RPC messages that must not contain
  embedded newlines; the server may log on standard error. `aimemorysys.StdioMcp` speaks it
  (`initialize`, `notifications/initialized`, `tools/call`) with the standard library;
  protocol version `2025-06-18`, which the SDK below accepted.
- The MCP Python SDK, `mcp` 2.4.1 (MIT), <https://pypi.org/project/mcp/>, the newest release on
  2026-12-31 (`pip index versions mcp` in the image below): `mcp.server.MCPServer`, which
  `python/src/moobfs/mcp.py`'s `build_server` uses, and its stdio transport. Pinned with its 27
  dependencies in `bench/memory-frameworks/requirements-mcp.txt`.
- pip-tools 7.7.0, <https://github.com/jazzband/pip-tools> (BSD-3-Clause), and the image
  `python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f`, as
  for §125 and §133.
- ai-memory v3.8.4 (§128), read again at commit `24e7e530eda0de3d43f074a70299aa71b1a61a5a` for a
  notification of grant changes: `docs/admission-webhooks.md` and
  `crates/ai-memory-wiki/src/admission.rs` (`AdmissionOp`: `write_page`, `consolidate`,
  `delete`, `delete_event_ledger`, the purges, the moves, the handoff and message operations;
  no grant or access operation); `crates/ai-memory-store/src/grants.rs` (every grant, revocation
  and access-mode change is a row of `audit_log`: `grant_access`, `revoke_access`,
  `set_project_access` and the workspace ones); `crates/ai-memory-mcp/src/admin.rs`
  (`GET /admin/audit-log`: filters `workspace`, `project`, `op`, a keyset cursor `before_id`,
  newest first, at most 200 rows; behind `require_root_for_multiuser_admin` like every
  `/admin/*` route); `crates/ai-memory-wiki/src/watcher.rs` (the `notify` crate watching the
  wiki for ai-memory's own reindexing, inbound only). A search of `crates/ai-memory-mcp/src`
  found no MCP notification (`notifications/`, `listChanged`, subscriptions).
  For the sidecar's audit-log source (the maintainer's decision of 2026-12-31): the same
  `admin.rs`, `handle_list_project_grants` (`GET /admin/projects/grants?workspace=&project=`:
  one project's grants and its workspace's, `require_root`), and the rows' shape on the test
  host's server (`id`, `at`, `op`, `workspace`, `project`, `page_path`, `author_username`,
  `detail`; the user's id, not its name, in `detail`).

## 137. mem0 in the comparison harness, its hybrid's two-step write, and ranking without a network (ADR-0061, ADR-0064, journal 0407)

Number 137 was given to this branch so that it does not collide with the sections of the other
branches of 2026-12-31. mem0 and Qdrant are §133's and §122's (same pins); read on 2026-12-31 in
the packages installed on the test host from `requirements-mem0.txt` unless a link says
otherwise.

- mem0, `mem0ai` 2.2.1, `mem0/memory/main.py`: `Memory.search` (filters with equality, `in` and
  the other operators; at least one of `user_id`, `agent_id`, `run_id`), `get_all`, `update`
  (`text`, `metadata`, `data`), `close` (the SQLite history). Behind `Mem0AppStore`, which finds a
  memory's mem0 id by a search on its space and key instead of a map in one process.
- mem0 2.2.1, `mem0/vector_stores/qdrant.py`: `create_col` (a dense and a BM25 sparse slot) and
  `_get_bm25_encoder` (`fastembed.SparseTextEmbedding("Qdrant/bm25")`, no cache directory, so
  fastembed's default or `FASTEMBED_CACHE_PATH`); `mem0/embeddings/fastembed.py`
  (`TextEmbedding(model_name)`, the default `thenlper/gte-large`); `mem0/utils/spacy_models.py`
  (`_ensure_model_available` calls `spacy.cli.download("en_core_web_sm")` at run time when the
  model package is absent, which the ranking proposal avoids by installing the model's wheel).
  mem0's `extras` extra also pulls `sentence-transformers` and `transformers` (its METADATA), so
  the proposal names `fastembed` alone, not the extra.
- Qdrant's REST API (<https://api.qdrant.tech/api-reference>), as `qdrantsys.Rest` already
  calls it (§122): create a collection, a keyword payload index, upsert points with `wait=true`,
  retrieve a point by id (404 when absent), delete points by id, scroll with a filter and
  `next_page_offset`. Behind `QdrantTables`, the application's tables of `mem0-app` in a second
  collection of the run's server.
- Python's `uuid.uuid5` (<https://docs.python.org/3/library/uuid.html>): the tables' point ids,
  made from the namespace and the key, so that every process names a row the same way.
- FastEmbed, `fastembed` 0.10.1, <https://github.com/qdrant/fastembed> (Apache-2.0), through
  Context7 (`/qdrant/fastembed`: `cache_dir`, `FASTEMBED_CACHE_PATH`, `local_files_only`,
  `HF_HUB_OFFLINE=1` forcing it, and the Bm25 model downloaded like any other) and in the
  installed package, `fastembed/common/model_management.py`
  (`download_files_from_huggingface`: offline, `snapshot_download(local_files_only=True)` on
  the Hugging Face cache layout, `files_metadata.json` optional); the models `Qdrant/bm25`
  (revision `22b8d2af71a76161e18dd432d2cee0eefa66e412`, Apache-2.0) and
  `Qdrant/bge-small-en-v1.5-onnx-Q` (revision `aa8f8b060edb00e03bfdd08813a2949946c8ba55`,
  MIT), fetched file by file from `https://huggingface.co/<repo>/resolve/<revision>/<file>`.
- The Hugging Face cache layout (`models--<org>--<name>/refs/main`,
  `snapshots/<revision>/<file>`), huggingface_hub 2.9.0
  (<https://huggingface.co/docs/huggingface_hub/guides/manage-cache>), read through fastembed's
  code, not further.
- spaCy 3.8.21 (<https://github.com/explosion/spaCy>, MIT) and its model `en_core_web_sm` 3.8.0
  (<https://github.com/explosion/spacy-models/releases/tag/en_core_web_sm-3.8.0>, MIT), the
  wheel from that release; onnxruntime 1.32.0 (MIT), fastembed's runtime.
- util-linux `unshare(1)` (`-r -n`: a user and a network namespace, loopback only), to run the
  ranking probe with no route outside the host.
- mem0 2.2.1, `mem0/memory/main.py` (`lemmatize_for_bm25` on the text given to `add` and on the
  query, stored as `text_lemmatized`) and `mem0/vector_stores/qdrant.py` (`_encode_bm25` at
  insert): mem0's BM25 half scores the text passed to `add`, which in the hybrid is the
  memory's path (read in the ranking venv on 2026-12-31). Behind the README's note that only the
  hybrid's dense half sees the memory's text.
- pip-tools 7.7.0 `pip-compile --generate-hashes` (<https://github.com/jazzband/pip-tools>,
  BSD-3-Clause) and pip's hash-checking mode (`pip install --require-hashes --no-deps`,
  <https://pip.pypa.io/en/stable/topics/secure-installs/>), as for `requirements-mem0.txt`
  (§133): `requirements-mem0-rank.txt`, compiled in the same `python:3.13-slim` image by
  digest, with `openai` and `posthog` held at `requirements-mem0.txt`'s versions so that both
  venvs run the same mem0 stack. Python's `hashlib.sha256` and `urllib.request` for
  `mem0_rank_fetch.py`, which checks each model file before it takes its name.

## 140. The harness's shared changes: a start barrier, descendants in the resource samples, an update's early notification (ADR-0061, ADR-0064, journal 0412)

Numbered 140 after the three branches' 137 to 139. Read on 2026-12-31.

- A start barrier: every participant reports ready, the coordinator then releases all of them
  with one start time, as `pthread_barrier_wait(3p)` does for threads
  (<https://man7.org/linux/man-pages/man3/pthread_barrier_wait.3p.html>) and as load
  generators that start the clock only after warm-up do. `bench/compare-mcp/readiness.py` is the
  process form of journal 0407's barrier in `mem0sys.py`, over `pipe(2)` (one byte per child;
  end of file once every writer has closed its end, <https://man7.org/linux/man-pages/man2/pipe.2.html>)
  and `select(2)` with a time limit (<https://man7.org/linux/man-pages/man2/select.2.html>);
  a write to a pipe whose reader has gone fails with `EPIPE` (`BrokenPipeError`), which a late
  child ignores.
- proc_pid_stat(5) (<https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html>): field 4
  `ppid`, fields 14 to 17 `utime`, `stime`, `cutime`, `cstime` (the reaped children's times),
  which `collector.py` already summed for the `daemon-*` roles (journal 0388) and now sums for
  every role but the mutator, stopping at the other roles' processes.
- Inside the project: `langgraphsys._load` and `run_mutator` (journal 0397), `mem0sys.py`'s
  barrier (journal 0407), `aimemorysys.py`'s (journal 0409), `lettasys.py`'s two probing
  processes (journal 0408), `openloop.events` (journal 0395), `judge.py`'s first-probe delay.

## 142. Which of these candidates may the caller read: `Domain.readable` (ADR-0067 step 1, journal 0413)

Numbered 142 because another open branch takes 141. Read on 2027-01-02 on macOS; the kernel
sources behind ADR-0067 are §136's (Linux 7.3.4), not re-read for this step.

- openat2(2), `struct open_how` and `RESOLVE_BENEATH`, `RESOLVE_NO_XDEV`, `RESOLVE_NO_SYMLINKS`
  (Linux 5.6; <https://man7.org/linux/man-pages/man2/openat2.2.html>): the default method, as
  ADR-0067 §4 A names it, through the library's existing `moobfs.scope.openat2_beneath()`
  (journal 0361), which falls back when the call gives `ENOSYS` or `EPERM` (a seccomp filter).
- open(2) (<https://man7.org/linux/man-pages/man2/open.2.html>): `O_PATH` (a descriptor that
  needs only search on a directory, for the walk and the starting directory), `O_NOFOLLOW`,
  `O_NONBLOCK` (an open of a FIFO for reading does not wait for a writer), `O_NOCTTY`; and the
  errors that concern the named file (`ENOENT`, `ENOTDIR`, `EACCES`, `ELOOP`, `ENXIO`,
  `EWOULDBLOCK`...) against those that do not (`EMFILE`, `ENFILE`, `ENOMEM`).
- faccessat2(2) with `AT_EACCESS | AT_SYMLINK_NOFOLLOW` (Linux 5.8;
  <https://man7.org/linux/man-pages/man2/access.2.html>) and fstatat(2)
  (<https://man7.org/linux/man-pages/man2/stat.2.html>): the `access` method. Python's
  `os.access(path, mode, dir_fd=..., effective_ids=True, follow_symlinks=False)` and
  `os.stat(..., dir_fd=..., follow_symlinks=False)` call them; `os.getxattr(fd, name)` is
  fgetxattr(2). The Python documentation (`Doc/library/os.rst` at
  <https://github.com/python/cpython>, through Context7, library `/python/cpython`).
- `O_SEARCH` (POSIX.1-2008, open(); present in macOS and FreeBSD, exposed by Python as
  `os.O_SEARCH`): the walk's directory flag where `O_PATH` does not exist, so the offline tests
  on macOS see `open()`'s search-only rule as Linux does.
- The project's own: `moobfs.scope` (`_open_result()`'s component walk with `O_NOFOLLOW` and
  the device compared at each step, journal 0361), `moobfs.scan` (names opened relative to their
  directory without following links, journal 0231), `Term.matches()` and `Value.decode()` in
  `moobfs.query` and `moobfs.attrs` (the kernel's matching), ADR-0065's split of per-result
  errors into those that omit a result and those that refuse the call (the model for the
  library's `NOT_READABLE` set), and `caller_may_read()` in `layer/index.c` (the per-result
  check a step 2 would reuse; ADR-0067 §3).

## 143. The measured comparison campaign's plan: repetitions, bounds on zero counts, many rows (ADR-0061, ADR-0064, journal 0414)

Numbered 143 as reserved for this branch; the file is in order of addition. Read on 2027-01-02.
Used by `docs/comparison-campaign-plan.md` (a proposal, not executed).

- B. Efron, R. J. Tibshirani, *An Introduction to the Bootstrap*, Chapman & Hall/CRC, 1993,
  doi:10.1201/9780429246593: the percentile interval and its behaviour with few observations;
  why the plan keeps ADR-0061 §7's 30 repetitions per side for a claimed difference, with the
  percentile bootstrap (Efron 1979) and the Mann-Whitney U test (Mann and Whitney 1947) already
  cited in §2 for `bench/compare.py`.
- J. A. Hanley, A. Lippman-Hand, "If Nothing Goes Wrong, Is Everything All Right? Interpreting
  Zero Numerators", JAMA 249(13), 1983, 1743-1745, doi:10.1001/jama.1983.03330370053031: the
  "rule of three", about 3/n as the 95 % upper limit of a proportion after zero events in n
  trials; the plan's bound on "no leak" per repetition and per revocation.
- C. J. Clopper, E. S. Pearson, "The Use of Confidence or Fiducial Limits Illustrated in the
  Case of the Binomial", Biometrika 26(4), 1934, 404-413, doi:10.1093/biomet/26.4.404: the exact
  binomial limit, 1 − 0.05^(1/n) after zero events, of which the rule of three is the
  approximation.
- S. Holm, "A Simple Sequentially Rejective Multiple Test Procedure", Scandinavian Journal of
  Statistics 6(2), 1979, 65-70, <https://www.jstor.org/stable/4615733>: the step-down adjustment
  proposed as a second column of the report's summary (the plan's decision D10), since journal
  0134 applied no correction for multiple comparisons.
- Inside the project: ADR-0061 §1, §7, §9, §10 and §12; ADR-0064 §1, §2, §8, §9 and its dated
  notes; `bench/compare.py` (`rel_diff`, undefined for a zero median: the plan's decision D11);
  `bench/compare-mcp/judge.py` (`export_records`, agents' latencies only); journal 0134 (30
  repetitions resolve a 10 % shift on synthetic records); journal 0317 (M4's method); the smokes
  of `bench/results/` from 2026-12-29 to 2026-12-31 and journals 0397 to 0412 for every per-run
  time and count the plan quotes.
