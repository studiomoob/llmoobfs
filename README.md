# MoobFS

**An agent's memory as ordinary files that the kernel can query, with file permissions deciding who sees what.**

[Project site](https://studiomoob.github.io/llmoobfs/) · [Measurements](docs/history/0317-m4-final-report.md) · [Try it in a VM](#try-it-in-a-vm) · [Install](docs/operations.md) · [Status](docs/status.md) · [How to help](docs/help-wanted.md) · [Docs index](docs/README.md) · [FAQ](docs/faq.md) · [Roadmap](ROADMAP.md) · [Português](README.pt-BR.md)

[![CI](https://github.com/studiomoob/llmoobfs/actions/workflows/ci.yml/badge.svg)](https://github.com/studiomoob/llmoobfs/actions/workflows/ci.yml)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/studiomoob/llmoobfs/badge)](https://scorecard.dev/viewer/?uri=github.com/studiomoob/llmoobfs)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/15408/badge)](https://www.bestpractices.dev/projects/15408)
[![Zenodo DOI: experimental snapshot](https://zenodo.org/badge/DOI/10.5281/zenodo.23514721.svg)](https://doi.org/10.5281/zenodo.23514721)

> **Experimental. Not for production.** Kernel code not yet reviewed as a whole by an independent human, tested in
> VMs on three kernel series (6.12; Ubuntu's 7.0, and the 7.3 of Debian, Arch Linux, Fedora 45 and openSUSE Tumbleweed, for the layer module only). Use it only in a disposable VM or on a dedicated test host. The
> current state, what was merged since the last tag and the defects that tag still has are on the
> [status page](docs/status.md); the limits are under [Limitations](#limitations).

## The problem

An LLM agent that remembers across sessions usually keeps its memories as files and, beside them,
a database or index that records what each one is: its kind, its project, its date. The
application has to keep the two in step on every write. And which user or agent may see which
memory is decided in application code, not by the operating system that already holds the files'
permissions.

## What MoobFS is

MoobFS is an experimental Linux kernel module (GPL-2.0, no FUSE, no daemon) that stacks over a
directory of ext4, btrfs or XFS and moves those two jobs into the filesystem. It has three parts:

1. **Typed attributes on ordinary files.** A memory is a file; its fields are `user.moob.*`
   extended attributes, each with a type the kernel checks on write. Without the module the
   directory is still a plain tree that `grep`, `getfattr`, `git` and `rsync` read.
2. **An index in the kernel.** The module indexes those attributes in RAM and updates the index
   when an attribute is written. Nothing is scanned at mount: the first query on a directory
   builds that directory's part of the index, which is released again when memory is short.
3. **A query scoped by directory and authorized by file permissions.** One `ioctl` (`QUERY2`) on
   a directory answers up to four comparisons joined by AND, optionally ordered by one
   attribute. It answers only files the caller may read, as their permissions decide when the
   query runs ([security property](#security-property), with its hypotheses).

It stores and finds memories. Choosing what is relevant, embeddings, ranking and building the
prompt stay in the application.

For batch queries, use output only after success; discard every result and output
cursor on error ([client contract](docs/client-contract.md#6-writing-and-querying),
[regression scope](docs/testing.md), journal 0173).

## Security property

For every caller and every `QUERY2`, `QUERY2_BATCH` or `QUERY3` answer on a domain directory, or
on a directory below it with `MOOB_QUERY2_F_SCOPED`, each file named is one the caller could, when
the call began, list its way to from that directory, open for reading and read with `getxattr` through the layer, and each projected value
is one `getxattr` would give it. The hypotheses are part of the statement: nothing was changed
behind the layer since the domain was built; no mount inside the domain hides part of it from the
caller; path-based LSMs (AppArmor, Landlock) are not consulted; authorization holds when the call
runs, not after; root and the mounter are trusted; the layer is mounted with `CAP_SYS_ADMIN`, and
user-namespace and idmapped mounts are refused. It promises what an answer may contain, not that it
contains every readable match, and it does not cover error codes or time as channels: a count
channel through `E2BIG` and build admission by real uid are recorded exceptions. Each part is marked
as tested, model-checked in a bounded model, or argued and not tested:
[docs/security-property.md](docs/security-property.md).

## Is it for you?

**Worth trying or evaluating if** you build an agent memory system, or any program that keeps
records as files with a few fields, on Linux, and you want the operating system (owners, modes,
ACLs) to decide which user or agent sees which record, and the kernel to answer "which files in
this directory have `kind = decision`" without a second database kept in step.

**Not yet if** you need production guarantees, a kernel other than
Debian's `6.12.111+deb13-amd64`, `6.12.113+deb13-amd64`, `6.12.115+deb13.1-amd64`,
`6.12.122+deb13-amd64`, `7.3.3+deb14-amd64` or `7.3.4+deb14-amd64`, Ubuntu 26.04's `7.0.0-*-generic` series (tested on `7.0.0-43-generic`), and the 7.3 series of Arch Linux (`7.3.*-arch1-*`, tested on `7.3.9-arch1-1`), Fedora 45 (`7.3.*-*.fc45.x86_64`, tested on `7.3.9-300.fc45.x86_64`) and openSUSE Tumbleweed (`7.3.*-*-default`, tested on `7.3.10-1-default`), macOS or Windows, a rootless container that mounts by itself, semantic or
vector search, or a home for data you cannot lose. SQLite or plain files are the better choice
then ([when-not-to-use.md](docs/when-not-to-use.md)).

## Ways to try it

| Path | Needs | Where |
| --- | --- | --- |
| Watch it run in a disposable VM; nothing is installed on your machine | Docker; 7 to 8 minutes on an x86-64 runner, longer on Apple Silicon | [Try it in a VM](#try-it-in-a-vm) |
| Install it on a dedicated test host, mount it at boot, give users their directories | Debian 13 with kernel `6.12.113+deb13-amd64` (a fresh install), `6.12.122+deb13-amd64` (an updated one), `6.12.115+deb13.1-amd64` or `6.12.111+deb13-amd64`, or Debian's `7.3.4+deb14-amd64` or `7.3.3+deb14-amd64` (sid, layer module only); or Ubuntu 26.04 (or 24.04 with the HWE kernel) on a `7.0.0-*-generic` kernel, tested on `7.0.0-43-generic` (layer module only); or Arch Linux, Fedora 45 or openSUSE Tumbleweed on a 7.3 kernel of its row in [docs/matrix-and-limits.md](docs/matrix-and-limits.md) (layer module only), root, Secure Boot off (or the experimental DKMS packages from the project's signed apt repository, the module signed by a key you enrol) | [docs/operations.md](docs/operations.md) |
| Give each agent in a Docker or Podman container its own memory | A host mount; the container gets its domain directory under the owner's uid | [docs/container-integration.md](docs/container-integration.md) |
| Query it from the shell or a script | The `moobfs` command, installed by the test-host guide: `moobfs query <domain> kind eq string decision` | [docs/tools.md](docs/tools.md#moobfs) |
| Use it from your own program | Files, `setxattr` and one ioctl, or the experimental Python library `moobfs`, on PyPI since 2026-12-22 (`pip install moobfs`; ADR-0059), which falls back to the same answers without the module and adds IN, OR and more than four terms over the kernel's answers (journal 0341) | [python/README.md](python/README.md), [client-contract.md](docs/client-contract.md) |

## Four numbers

From the [M4 final report](docs/history/0317-m4-final-report.md) (journal 0317): the current
module, 30 repetitions per series with 95 % bootstrap intervals, ext4, btrfs and XFS below the
layer, synthetic data at three profiles, all on one host (a dedicated machine, Debian 13, kernel
6.12.111, CPU frequency held). Unless stated: ext4, profile 8, 60 000 files in eight domains.

| | What | Condition | Source |
| --- | --- | --- | --- |
| **0.27 to 0.58** | Time of `QUERY2` relative to SQLite with a 256 MiB cache, the best SQLite setting measured, on five query shapes in one domain | Faster in all 180 comparisons, against SQLite in three settings and a user-space per-domain index, on the three lowers and profiles 6, 8 and 16; the same counts from every system in every run | [report, question 1](docs/history/0317-m4-final-report.md) |
| **+227 to +406 %** | The three unordered queries in a domain that fell back to per-result checks (a directory whose permissions differ from its domain's, until the next mount) | Then slower than SQLite on those three shapes: 506 against 271 µs on `namespace AND agent`; the ordered top-20 shapes cost +89 % and +18.5 % and are level with or faster than SQLite | [report, question 1](docs/history/0317-m4-final-report.md), [0319](docs/history/0319-fallback-chunk.md) |
| **3 µs; 3 to 21 µs** | About what the layer adds to a read, and to an attribute change (the index update), against the bare lower | 10 000 files, 4 processes; a durable create does not move on ext4 and XFS (+1.4 % on btrfs) | [report, question 2](docs/history/0317-m4-final-report.md) |
| **2.3 s** | The first `QUERY2` on a domain of 7 459 files builds its index, cold cache (p50, ext4; 1.2 s on XFS, 0.3 s on btrfs; 107 to 192 ms warm) | The mount itself takes 3.3 ms warm and 275 to 330 ms cold | [report, question 2](docs/history/0317-m4-final-report.md) |

Two more costs: under concurrent writes, long whole-mount queries make attribute changes wait
(4.6 ms at 100 processes since a query yields the index lock to a waiting writer, 11.4 ms
before; journal 0321), and reading the results' attributes, which SQL returns in the same
call, took 34 to 68 times as long as the query itself; `QUERY3` now returns up to four of them
with the results (journal 0318). More under
[What was measured](#what-was-measured).

## See it run

Each top-level directory of the mount is a permission domain. Root tags four memory files;
Alice (uid 1001) then queries. She sees her own memory, cannot enter Bob's domain, and cannot
run the mount-wide query, which is for administrators:

```text
# (prepared on the lower ext4: alice/ uid 1001 0700, bob/ uid 1002 0700, team/ 0755)
# mount -t moobfs_layer -o lower=/lower none /mnt/layer
# moobfs-attr set /mnt/layer/alice/cache.md kind string decision
# moobfs-attr set /mnt/layer/bob/deploy.md kind string decision
# moobfs-attr set /mnt/layer/team/style.md kind string decision
# moobfs-attr set /mnt/layer/team/salary.md kind string decision
# moobfs-attr list /lower/alice/cache.md
kind	string	decision
# stat -c '%A %u %n' /mnt/layer/team/*
-rw------- 1002 /mnt/layer/team/salary.md
-rw-r--r-- 0 /mnt/layer/team/style.md
# query --uid 1001 /mnt/layer/alice q2 kind eq string decision
16	cache.md
# query --uid 1001 /mnt/layer/team q2 kind eq string decision
18	style.md
# query --uid 1001 /mnt/layer/bob q2 kind eq string decision
open: Permission denied
# query --uid 1001 /mnt/layer kind eq string decision
MOOB_IOC_QUERY: Operation not permitted
# query /mnt/layer kind eq string decision
16	alice/cache.md
17	bob/deploy.md
18	team/style.md
19	team/salary.md
```

In the shared `team/` domain she gets `style.md` only. `salary.md` is readable by Bob alone, and
a domain indexes only files that everyone who can enter it can read, so it is outside `team/`'s
index for every caller, Bob and root included; private files belong in their own domain
([spec-query-v2](docs/spec-query-v2.md) §3).

This is real output of the demonstration step of the project's VM suite (Debian 6.12.111 in
QEMU, ext4 lower): the `DEMO| ` lines of `build/vm/console.log` with the prefix removed and the
two closing `GET_INFO` calls left out. Lines starting with `#` are commands run as root. `query`
is the test client in [`tests/query.c`](tests/query.c), used by this demonstration; the user-facing CLI is `moobfs` (journal 0198). `--uid 1001`
switches to that user before the call, and the `q2` form is `MOOB_IOC_QUERY2` on a domain
directory. The script is the demonstration block of [`vm/suite.sh`](vm/suite.sh). To get it
from your own run, see [Try it in a VM](#try-it-in-a-vm).

## Status

**Experimental. Source pre-release tags only; the latest, `v0.8.0-experimental` (2026-12-25), is the
first tag of stage 3, the public release ([ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md);
its 72-hour syzkaller campaign passed on 2026-12-25: no open report, a coverage plateau and a finished replay). Stage 2, the technical preview, was opened by `v0.6.0-experimental` (2026-11-15)
before any independent reproduction
([ADR-0039](docs/decisions/0039-stage-2-declared-reproduction-pending.md)), which came on
2026-11-18: Marcelo Jorge Vieira reproduced Parts A, B and C at `v0.6.1-experimental` on his own
KVM host, with six findings ([journal 0306](docs/history/0306-first-independent-reproduction.md)). The latest tag has the fixes of
findings F1 to F17 of ADR-0011, F2's fair shares included, of GHSA-w7w8-m49c-vrvr, GHSA-59qj-q6gj-8p72, GHSA-vv68-5wvq-3c3q and
GHSA-hprj-f5m6-vr5j. Not for production.** `v0.6.2-experimental` and earlier tags have
GHSA-59qj-q6gj-8p72 (severity moderate), GHSA-vv68-5wvq-3c3q and GHSA-hprj-f5m6-vr5j (severity
low). `v0.6.0-experimental` has GHSA-w7w8-m49c-vrvr (severity low, [SECURITY.md](SECURITY.md)).
`v0.5.0-experimental` (2026-10-28) lacks F2's fair shares and the later fixes
([changelog](CHANGELOG.md)). The tag before it, `v0.4.1-experimental` (2026-10-20), had F1 to F12; later findings affect it and are fixed
from `v0.5.0-experimental` on: stale file-status flags
after `F_SETFL` and attribute-read errors taken as "no attribute" while indexing (review
[0144](docs/history/0144-independent-review.md), R1 and R2), a chmod during the first build of a
domain that could leave the file in `QUERY2` answers to users who can no longer read it (journals
[0151](docs/history/0151-review-d110d4e.md), [0152](docs/history/0152-chmod-during-build-fixed.md)),
the three private reports of 2026-10-27 listed below, and a minimal ACL written outside the VFS
that the index judged by the mode bits (F17, journal [0222](docs/history/0222-term-padding-admin-test-extended-acl.md)).
Facts as of 2026-12-27:

- **Stage 3 (public), met** *(2026-12-25, with `v0.8.0-experimental`; in progress since 2026-12-12)*: its criteria are fixed by
  [ADR-0049](docs/decisions/0049-stage-3-criteria-defined.md) (journal
  [0323](docs/history/0323-stage-3-audit.md)). Done: an independent AI-assisted review of
  `QUERY3` and ADR-0048 (one finding fixed), the four reopened exceptions, security roadmap item
  S11 ([0324](docs/history/0324-s11-m3-m4-surfaces.md)), and the package test with the kernel upgrade by DKMS, under Secure Boot, on Debian 13, sid
  (Debian 14's row, 7.3) and Ubuntu 26.04 (7.0)
  ([0325](docs/history/0325-b53-merge-and-dkms-upgrade.md)). Done on 2026-12-17: the continuous 72-hour
  syzkaller campaign ([ADR-0051](docs/decisions/0051-continuous-syzkaller-campaign.md)), from
  2026-12-14 to 2026-12-17 on the integrated tree, ended with no crash and a coverage plateau
  ([0327](docs/history/0327-stage3-syzkaller-campaign.md)). *Note, 2026-12-18:* it does not count
  for a tag of `main`, whose `layer/` changed after it (a type alias for Linux 7.4 and the version
  string); the stage-3 tag waits for a new 72-hour campaign after roadmap item E14 (ADR-0054). *Update, 2026-12-21 (journal 0363):* the stage-3 tag will be `v0.8.0-experimental`; the campaign runs on `main` after the module version `0.8.0` and the scoped calls of the syzkaller description are merged, and its replay must finish; not started. *Update, 2026-12-21 (journal 0365):* the release commit of `v0.8.0-experimental` is prepared. *Update, 2026-12-25 (journal 0363):* the stage-3 syzkaller campaign (ADR-0051) passed on snapshot `main-4a01a26f`, whose `layer/` and UAPI header equal the tag's: 72 hours of fuzzing from 2026-12-21 20:41 to 2026-12-24 20:41 Brasília time, 2,896,341 executions, no open report, coverage 15,949 with no growth in its last 7 hours, and a finished replay of 1,164 programs.
- **Kernels**, in VMs, on every pull request: Debian 6.12.111, 6.12.113, 6.12.115, 6.12.122, 7.3.3 and 7.3.4,
  Ubuntu 26.04's 7.0.0-43, Arch's 7.3.9-arch1-1, Fedora 45's 7.3.9-300 and Tumbleweed's 7.3.10-1
  in QEMU (the last three since 2026-12-19, [journal 0360](docs/history/0360-matrix-arch-fedora-tumbleweed.md); Tumbleweed's on 7.3.10 since 2026-12-28, [journal 0383](docs/history/0383-tumbleweed-7-3-10.md)), and upstream 6.12.116, 7.0.14, 7.3.3 and 7.3.4 under
  KASAN/UBSAN/lockdep; on 7.0 and 7.3 the layer module only; x86-64; lower filesystems ext4,
  btrfs and XFS only. The one-page matrix is [docs/matrix-and-limits.md](docs/matrix-and-limits.md).
  Exploratory, not supported: big-endian s390x on IBM LinuxONE Community Cloud, where the full
  suite passed under KVM ([journal 0280](docs/history/0280-first-s390x-run.md)), and arm64
  under emulation ([journal 0137](docs/history/0137-arm64-guest-boots-under-emulation.md)).
- **Tested with** fault injection inside the module, fstests' `quick` group on the three lower
  filesystems and its `auto` group with justified exclusion lists, syzkaller
  (seven six-hour runs, one defect found and fixed, then two 72-hour campaigns with no report,
  the second on the tagged code: journals 0327, 0363), KCSAN (no race in the module), and
  SELinux enforcing, including a mount made by a confined domain (journals 0091, 0096, 0104,
  0109, 0112, 0115, 0133, 0138, 0143, 0239, 0248, 0286). Every finding of the AI-assisted
  reviews has a regression test that fails without its fix, or a recorded reason why not
  ([docs/review-findings.md](docs/review-findings.md)).
- **No independent human review of the kernel code yet.** It was requested on 2026-10-13. The
  kernel code has been checked by automated tools (the suite under KASAN, UBSAN and lockdep,
  KCSAN, syzkaller, fstests, fuzzing) and by AI-assisted reviews, and by no independent human
  reviewer ([ADR-0030](docs/decisions/0030-stage-2-review-criterion.md)). An outside contributor
  reviewed the scripts, tools and Python library with an AI
  assistant (2026-10-27, pull requests 161 to 163). Two source reviews made by AI assistants ([journal 0111](docs/history/0111-review-5582e06.md),
  [journal 0114](docs/history/0114-second-inspection-of-5582e06.md)) and verified against the
  kernel found four security defects (findings F9 to F12 of ADR-0011), reported as private
  advisories and fixed in journals 0116 and 0117; our own tests and reviews found others before.
  Three private reports from an external reviewer (2026-10-27), AI-assisted and triaged by the
  reviewer, who chose where to look, reproduced each defect and wrote or checked the fix, found `QUERY2` naming files under
  a search-only directory (F15, [GHSA-95h9-j7c2-gcw6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-95h9-j7c2-gcw6)), domain and file
  records answered for a reused inode number ([GHSA-756j-cgwq-gvwm](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-756j-cgwq-gvwm)) and a
  set-user-ID bit kept through a write (F16, [GHSA-6xf4-r246-92r6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-6xf4-r246-92r6)), fixed
  on `main` in journals [0215](docs/history/0215-search-only-directories.md),
  [0216](docs/history/0216-domain-record-generation.md) and
  [0218](docs/history/0218-write-credentials-fsetid.md); the reviewer wrote the fix of F16. They
  are real defects, each reproduced, fixed and given a regression test.
  `v0.5.0-experimental` has these fixes; tags up to `v0.4.1-experimental` carry defects fixed since ([changelog](CHANGELOG.md)).
- **The measurements come from one host.** The M4 final report,
  [journal 0317](docs/history/0317-m4-final-report.md), has 30 repetitions with intervals on
  three lowers; a second physical machine has not rerun it. It is not a general speed claim,
  and it states where the layer loses.
- The index lives **in RAM only** and cannot be paged out. It is built per domain by the first
  query on it, and released again under memory pressure or to stay within its budget, least
  recently queried first; a query that needs every domain (the
  mount-wide `QUERY`) costs what the mount scan used to.
- An unprivileged build is also bounded by `index_build_work` (default
  32,768 cumulative units; a mounter may choose 1,024–65,536), a cooperative
  deadline of ten seconds of the builder's CPU time with a 120 s elapsed
  backstop, and rebuild-frequency limits. Time waiting for a slow lower does
  not count against the ten seconds
  ([ADR-0031](docs/decisions/0031-build-deadline-counts-cpu-time.md), accepted;
  the earlier elapsed deadline refused builds on a slow disk, journals 0210
  and 0238). The default denies the measured 17,000-file domain; G5's
  25,000-file domains build at 65,536
  ([ADR-0020](docs/decisions/0020-configurable-query-build-work-per-mount.md)).
- Mounting needs **`CAP_SYS_ADMIN` in the initial user namespace**.
- **The interface may change**, with no compatibility promise.

For anything beyond a disposable VM, SQLite or plain files remain the recommendation
([when-not-to-use.md](docs/when-not-to-use.md)). The full list is under
[Limitations](#limitations).

## How to help

The project has one maintainer and no independent human review of the kernel code yet; an
external reviewer's AI-assisted private reports found three kernel defects, and the reviewer wrote
the fix of one (F16), and an outside contributor reviewed the scripts, tools and Python library (pull requests 161 to 163).
What would help most, by how much kernel knowledge it takes, is in **[docs/help-wanted.md](docs/help-wanted.md)**: a review of the
credential model or of the index locking, if you know the VFS; a check of whether your memory
system fits, if you build one; a run of the tests on your machine or on another kernel (the call
[#195](https://github.com/studiomoob/llmoobfs/issues/195) got its first independent reproduction of the stage-2 evidence on 2026-11-18; more hosts and kernels still help); and
documentation or reproducibility corrections that need no kernel knowledge. Rules for changes are in
[CONTRIBUTING.md](CONTRIBUTING.md).

---

## How it works

```text
client (git, sqlite3, a script, an agent)
   │ write tmp, setxattr user.moob.*, fsync, rename        │ QUERY2 ioctl on a domain directory
   ▼                                                        ▼
Linux VFS ──► moobfs_layer.ko: validates typed attributes, keeps an in-RAM index
              partitioned by domain, checks the caller's permission on the directory,
              delegates I/O through fs/backing-file.c
   ▼
lower filesystem (ext4, btrfs or XFS): real files, real xattrs, journal, reflink
```

Writing a memory is an ordinary POSIX write plus `setxattr`; the layer validates the encoding
(type byte plus payload) before the xattr reaches the lower filesystem and updates its index.
Finding memories is one `QUERY2` call on a domain directory: up to four attribute predicates
joined by AND, answered from that domain's partition of the index after one permission check on
the directory. A file that not everyone entering the domain may read is left out of the
partition ([spec-query-v2](docs/spec-query-v2.md) §3). The client then opens the file
normally. For IN lists, OR, sorting and counts there is an optional SQLite extension
([sqlite/](sqlite/README.md), prototype): SQL over a domain with no database, every row still a
`QUERY2` answer. Unmount the layer and the lower
directory is a plain tree that `grep`, `getfattr`, `git` and `rsync` read without the module.
Details with source citations: [architecture overview](docs/architecture-overview.md); the
same flow as a diagram: [site/plan.html](https://studiomoob.github.io/llmoobfs/plan.html#flow).

**What it is.** A native Linux kernel module, `moobfs_layer.ko`, mounted as a stacked layer
over a directory of a mature filesystem (ext4, btrfs or XFS). Memories are ordinary files;
their metadata are typed extended attributes (`user.moob.*`) that the module validates on
write and indexes in RAM, partitioned by permission domain (by default, each top-level
directory). A `QUERY2` ioctl on a domain directory answers conjunctive attribute predicates from
the kernel, returning only files the caller may read ([security property](#security-property)); the older
whole-mount `QUERY` checks each result against POSIX permissions and ACLs and, with domains on
(the default since phase Q2a), is for administrators only. Everything stays readable with plain
Unix tools without the layer. A read-only M1 image format with shared physical payloads is kept
as a regression.

**What it is not.** Not FUSE and not a daemon: there is no user-space server, socket or
background process. No semantic or vector search in the kernel: ranking, embeddings and
context assembly belong to the client. Not a database replacement; for anything beyond a
disposable VM today, SQLite or plain files remain the recommendation
([value assessment](docs/value-assessment.md)). No persistence of the index, no snapshots and no
transactions of its own; durability, reflink and dedupe are the lower filesystem's.

**The goal.** MoobFS aims to provide a filesystem-level storage foundation for persistent memory
and context consumed by LLM-based agents: to retain memories such as observations, decisions and
task records across sessions, share repeated content and eventually preserve revisions that
agents can retrieve as context. The filesystem stores and exposes memory as files. The agent
application is responsible for selecting relevant material and assembling the LLM's context.
Semantic retrieval and context assembly still need to be designed and integrated; MoobFS does
not currently provide them or extend a model's context window.

**What a memory system needs to use it.** One file per memory, fields as typed attributes, and
every scope it isolates as a directory at one fixed depth:
[client-contract.md](docs/client-contract.md). The risks it takes by doing so, and what answers
each: [adoption-risks.md](docs/adoption-risks.md).

**How to check any claim here.** Run `make vm-test` and read `build/vm/console.log`
([testing guide](docs/testing.md)); set up the environment with
[docs/development.md](docs/development.md).
Require the final markers and no `MOOBFS_VM_FAIL`; QEMU exit 0 alone is insufficient.
`CASEFOLD_SKIPPED`, `STALL_SKIPPED` and an idmapped lower marked `not tested`
remain coverage exclusions. `ipc` is built but not invoked by the suite.

For targeted permission and fixed independent-encoding checks, use
`MOOB_ONLY=permgaps make vm-test` ([journal 0172](docs/history/0172-permission-test-gaps.md)).
The release step also queries as uid 1001. The KASAN fault step tests
unprivileged queries under injected allocation failures. Its targeted and
full KASAN runs and the native `make vm-test` suite passed locally, followed
by the successful PR 127 checks and merge ([journal 0178](docs/history/0178-unprivileged-allocation-fault-queries.md)).
The budget-race follow-up was reproduced before its local fix and passed in
the complete Docker VM, dedicated-host KVM and KASAN suites afterward
([journal 0179](docs/history/0179-kvm-overbudget-race-followup.md)).


## What was measured

The [M4 final report](docs/history/0317-m4-final-report.md) (journal 0317, accepted on
2026-12-02) answers the four questions of the [benchmark plan](docs/benchmark-plan.md) on the
current module (`main` at `6c8f24f`): a fresh module load per repetition, a discarded warm-up,
conditions alternated between repetitions, 30 repetitions, 95 % bootstrap intervals and
Mann-Whitney U ("differs" means the interval excludes zero and p < 0.05). The lowers are ext4,
btrfs and XFS; the data are synthetic (`bench/gen`, seed 1, profiles 6, 8 and 16, 1 000 to
60 000 files in eight domains). Everything rests on one host (Debian 13, kernel 6.12.111, CPU
frequency held); a second physical machine has not rerun these series. The report also refers
to an exploratory ordering check on other kernels, in KVM guests on the same host. The harness
and every series' tables are in [journal 0316](docs/history/0316-m4-harness.md). The pilot
report, [journal 0088](docs/history/0088-m4-report.md), stays as history.

Where the layer wins:

- **Queries in one domain.** `QUERY2` was faster than SQLite in three settings and than a
  user-space per-domain index (`udx`) in all 180 comparisons, on the three lowers and the three
  profiles. At profile 8 on ext4 (domain of 7 459 files):

  | Shape | `QUERY2` | SQLite, 256 MiB cache | `udx` |
  | --- | --- | --- | --- |
  | `namespace AND agent`, 253 results | 156 µs | 271 µs | 9 417 µs |
  | `agent` in the domain, 253 results | 96 µs | 248 µs | 345 µs |
  | `kind = note`, 3 030 results | 1 040 µs | 3 283 µs | 3 197 µs |
  | 20 most recent notes | 29 µs | 59 µs | 5 842 µs |
  | 20 most recent of an agent | 142 µs | 383 µs | 647 µs |

  btrfs, XFS and profiles 6 and 16 give the same ordering; SQLite with its default cache was
  slower still. Every system returned the same counts; for the ordered shapes the order itself
  was not compared.
- **`QUERY2_BATCH`**: three requests in one call took 0.4 % less than the same three one by one
  (interval −0.6 to −0.0 %), so the batch is kept.
- **A real client**: the LangGraph `BaseStore` reference client ran its protocol over the layer
  within every bound set before the runs (G6, [journal 0314](docs/history/0314-g6-launcher-and-gate-gaps.md));
  the same client over plain files was as fast or faster, and no speed advantage is claimed.

Where it loses or costs:

- **Domains in fallback.** A directory whose permissions differ from its domain's switches the
  domain to per-result checks until the next mount ([spec-query-v2](docs/spec-query-v2.md)). The
  same 253 results then cost +227 % (155 → 506 µs) and `kind = note` +406 % (1.0 → 5.2 ms),
  about 1.3 to 1.4 µs per result. **On these three unordered shapes a domain in fallback is
  slower than SQLite** (506 against 271 µs, 371 against 248 µs, 5.2 against 3.3 ms). The
  ordered top-20 shapes, since the checked chunk is sized to the results still missing, cost
  +89 % and +18.5 % (31 → 59 µs, 146 → 173 µs; they were 29 → 547 µs and 138 → 2 418 µs), level
  with SQLite on the first (59 against 59 µs) and faster on the second (173 against 383 µs)
  ([journal 0319](docs/history/0319-fallback-chunk.md)).
- **Long queries beside writers.** Reads scale like the bare lower's from 1 to 100 processes.
  Attribute changes do not when long whole-mount queries run beside them. Since a query yields
  the index lock to a waiting writer ([ADR-0048](docs/decisions/0048-query-yields-the-index-lock.md),
  [journal 0321](docs/history/0321-index-lock-under-mixed-load.md)), an attribute set takes
  18.5 µs at 1 process, 197 µs at 10 and 4.6 ms at 100 (p99 22.7 ms), against 506 µs and
  11.4 ms before the change in the same session, and 14 µs on the bare lower at 100. Without
  those queries (exploratory, 10 repetitions, journal 0317) they stayed at 11 to 20 µs. The
  queries pay for it at 100 processes: the selective ones took 2 to 5.3 times as long (Q4,
  15.8 → 84.2 ms), the whole-mount ones 9 to 14 % more. At 1 process nothing moved by more
  than 1 %. `QUERY2` on one domain was not measured under this mix.
- **Per operation**, against the bare lower (10 000 files, 4 processes; "no difference" means
  the interval includes zero):

  | Operation | ext4 | btrfs | XFS |
  | --- | --- | --- | --- |
  | Durable create (write, attributes, `fsync`, rename, `fsync` of the directory) | no difference (12.7 ms) | +1.4 % (14.1 → 14.3 ms) | no difference (11.1 ms) |
  | Read | +29.5 % (10.9 → 14.1 µs) | no difference (16 µs) | +27.4 % (12.3 → 15.7 µs) |
  | Attribute set | +25.6 % (11.7 → 14.7 µs) | +56.2 % (14.5 → 22.6 µs) | +35.2 % (7.7 → 10.5 µs) |
  | Attribute remove | +37.4 % (16.5 → 22.6 µs) | +64.1 % (33.0 → 54.1 µs) | +55.5 % (12.6 → 19.6 µs) |

- **Bytes written to the device**, layer against bare: no difference on ext4 and XFS; on btrfs
  **+5.2 %** on durable creates (1.052, interval 1.049 to 1.055), not explained in this
  campaign, and 0.967 on attribute changes. The index is in memory and writes nothing.
- **Mount and first query.** The mount takes 3.3 ms warm and 275 to 330 ms cold at every scale.
  The first `QUERY2` on a domain builds its index, linear in the domain's files: for 7 459
  files, cold p50 / p95 2 274 / 2 403 ms on ext4, 1 228 / 1 280 ms on XFS, 308 / 335 ms on
  btrfs; warm 107 to 192 ms (14 to 25 µs per file).
- **Memory.** The whole index of 60 000 files (437 882 entries) used 37.4 MB, about 620 bytes per
  file and 28 % of the default 128 MiB budget; it cannot be paged out. With the budget lowered so
  that the index filled 110 % of it, each build released another domain and took 188.7 ms,
  against 131.5 to 131.7 ms at 50 to 100 %. Query buffers are additional: up to about 1.1 MB is retained per open file that
  queried with the maximum result limit, until close (journal 0139).
- **Fields of the results.** `QUERY2` returns inode numbers and paths. Reading the results'
  attributes on `namespace AND agent` took 34 to 68 times as long as the query on the three
  lowers; SQL returns columns in the same call, and no comparison above counts this.
  `MOOB_IOC_QUERY3` (projection, [ADR-0014](docs/decisions/0014-query-value-projection.md),
  [journal 0318](docs/history/0318-projection.md)) now returns the index's values of up to four named attributes with the
  results. On the test host (profile 8, S6, 253 results, 30 repetitions, three lowers) the query
  with four values took 1.57 to 1.75 times the query alone, and the query plus `getxattr` of the
  same four values took 16.8 to 21.5 times as long as the query with values. The values are the
  index's: a change made behind the layer reaches them at the next build. The SQLite
  extension, `moobfs query --values` and the Python library's `Domain.query(values=...)` use
  it (journal 0322).
- **Reflink and dedupe** were not measured again: they work through the layer, but the saving is
  the lower filesystem's and small for small files: 6.7 % on btrfs and 13.6 % on XFS on a set
  where 15 % of the files are copies, none on ext4
  ([journal 0085](docs/history/0085-m4-question-3-space.md)).

Earlier measurements, kept as history and not rerun on the current module:

- **Module against module.** A comparison with 40 repetitions, held CPU frequency and 95 %
  bootstrap intervals ([method](docs/history/0134-measurement-method-review.md),
  [journal 0139](docs/history/0139-query-buffer-regression.md),
  [confirmation](docs/history/0143-syzkaller-fifth-run-threshold-met.md)) found and fixed a
  roughly 2x query regression. *Update, 2026-11-19
  ([journal 0313](docs/history/0313-query2-slower-since-0-3-0.md), issue #68):* a second
  machine, measured by an outside contributor, showed `main` 15 to 76 % slower than module 0.3.0
  in steady state; the reference host confirmed it and located it in two later merges. With
  their fixes, `main` is 14 to 25 % faster than 0.3.0 in p50 on the three filtered shapes; in
  p99 the two-equality shape stays 38 % above 0.3.0.
- **The pilot, [journal 0088](docs/history/0088-m4-report.md)** (one data-set seed, three
  repetitions at most, often one run, noise of about 20 to 25 %): with the ai-memory client,
  `QUERY2` gave answers equal to the client's SQLite from 150 to 60 000 memories, was 5 to 6.5
  times faster on one of its six shapes and 0.71 to 0.51 of SQLite's speed on its long ordered
  traversal ([journal 0068](docs/history/0068-client-stage2-scale.md)); the client's 1 147 tests
  passed on the layer (journal [0057](docs/history/0057-rename-over-deleted-name.md)). A side
  SQLite in its usual mode added almost nothing to a durable write (6.6 to 8.5 ms with the file
  alone, 6.6 to 8.7 ms with a row; 7.0 to 9.8 ms through the layer with eight attributes): the
  layer does not make writes cheaper; what it removes is the second copy of the fields. The
  first interface (v1 `QUERY`, on the mount root) was 18 times slower than SQLite at 60 000
  memories in one campaign ([journal 0029](docs/history/0029-query-scale-series.md)).
- **Agent-tool trials, [results](docs/agent-trials-results.md)** (journal
  [0344](docs/history/0344-agent-tool-trials.md); scripted MCP clients, no LLM; one slow s390x
  host with 2 vCPUs shared with another test, nested KVM, 20 repetitions at 100 files and 5 at
  1,000): two agents under two uids got no leak and no miss from the indexed query; "recent
  decisions" took 138 / 194 ms (p50, 100 / 1,000 files) through `moobfs.mcp`, against 4.4 / 33.0 s
  through the reference MCP filesystem server. Path-escape attacks were stopped by the MCP
  servers' own checks and by ordinary Linux permissions, not by the module; under Landlock,
  queries still name files the sandbox denies (FAQ 6).

Still missing: a rerun on a second physical machine, CPU per query, a comparison of the order of
ordered answers, `QUERY2` on one domain under concurrent writes, and any comparison with FUSE.
Raw results: [bench/results/](bench/results/README.md) and the `bench-evidence` releases, listed
in [bench/evidence-release.md](bench/evidence-release.md).

## Try it in a VM

Quick start. With Docker running, from the repository root. The full run takes 7 to 8 minutes on
a GitHub-hosted x86-64 runner (the CI job "Native Linux VM" runs exactly this command); on Apple
Silicon the VM runs under CPU emulation and takes longer:

```sh
git clone https://github.com/studiomoob/llmoobfs.git
cd llmoobfs
make vm-test                          # builds the tools and modules, boots a disposable QEMU VM
grep '^DEMO| ' build/vm/console.log   # the demonstration above, from your own run
```

For the demonstration alone, which is shorter:

```sh
MOOB_ONLY=demo make vm-test           # ends in MOOBFS_ONLY_PASS, which is not a complete run
grep '^DEMO| ' build/vm/console.log
```

The full run builds the Linux tools and both modules, then boots a dedicated QEMU x86-64 VM using
Debian kernel **6.12.111+deb13-amd64**. No privileged container or host module loading is
required; never load the modules on a machine you use for anything else (a dedicated test host
is covered by [docs/operations.md](docs/operations.md)). On Apple Silicon it uses CPU emulation; the
first build downloads kernel packages and takes longer. Environment setup is in
[docs/development.md](docs/development.md); what each marker proves and does not prove is in
[docs/testing.md](docs/testing.md). A successful run ends with:

```text
SHARED: inode=2/3 physical=12288 length=16384
MOUNTED_READ_TESTS_PASS
WRITABLE_MOUNT_REJECTED
MOOBFS_VM_PASS: shared extents, independent inodes, reads, readonly, remount, 15 malformed images
LAYER_LOWER_PASS: ext4 reflink=no
LAYER_LOWER_PASS: btrfs reflink=yes
LAYER_LOWER_PASS: xfs reflink=yes
DEMO_PASS: QUERY2 per domain, v1 refused to a user, heterogeneous file left out
MOOBFS_ACCEPTANCE_PASS: git, sqlite wal, memory client, dm-log-writes replay, dm-flakey
MOOBFS_LAYER_PASS: pass-through over ext4, btrfs and xfs; layer tests; typed attributes and tools; index and QUERY equal to the oracle; fsx 9000 ops each; reflink on btrfs/xfs; nolinks; unload
```

### The M1 image tools (regression)

The read-only M1 milestone validated that separate files can reference the same immutable
bytes: an offline tool creates the image and a native module serves reads through the VFS.
It demonstrates physical sharing, not an agent memory workflow. The tools need a C11 compiler,
Make and Python 3 on Linux or macOS:

```sh
make test
printf 'A memory shared by two files.\n' > build/memory.txt
build/host/mkfs.moobfs build/demo.img alpha.txt=build/memory.txt beta.txt=build/memory.txt
build/host/fsck.moobfs build/demo.img
```

The JSON report shows two inode numbers referencing the same object and physical offset. The
creator refuses to overwrite an existing image; `fsck.moobfs` checks images and does not
repair them. The VM fixture contains 12,562 logical bytes referenced by each file, stored
once; FIEMAP reports the same 16,384-byte allocation and the shared flag for both inodes.
Metadata and alignment overhead still count toward total image size.

| Component | M1 behavior |
| --- | --- |
| Native module | VFS mounting, flat directory, buffered reads via iomap, FIEMAP |
| Image creator | Deterministic offline creation, exact-byte deduplication, no overwrites |
| Verifier | Structural checks, bounds, CRC32C metadata, SHA-256 payload checks |
| Limits | 128 files/objects, 64 KiB per object, printable ASCII names up to 63 bytes |
| Validation | 9 tool tests, sanitizers for tools, actual QEMU mounts and 15 malformed images |

Images are immutable while mounted. Files have independent inodes and link count 1; this is
not hard linking. The module validates all content at mount, which adds a full scan. Disk
sharing does not guarantee page-cache sharing. The M1 module has not run under KASAN (the
KASAN harness runs the layer suite), and no benchmark exists.

## Limitations

- **The review batch passed the full integrated VM suite and local KASAN/UBSAN/lockdep.**
  `v0.4.1-experimental` contains both defects identified in
  [review 0144](docs/history/0144-independent-review.md): stale backing-file flags after
  `F_SETFL`, and lower `getxattr` errors silently skipped during indexing. R1 synchronizes
  mutable flags before delegated I/O ([0149](docs/history/0149-sync-backing-file-flags.md));
  clearing and setting append both passed on ext4, btrfs and XFS in the integrated run at
  `49098aa`. R2 propagates operational read errors and preserves the existing exclusions for
  missing, oversized and malformed attributes ([0150](docs/history/0150-propagate-index-xattr-read-errors.md));
  the same full VM run passed its injected-error regression and the acceptance/layer suites.
  A third review ([0151](docs/history/0151-review-d110d4e.md)) found that a chmod during the
  first build of a domain could leave the file in `QUERY2` answers to users who can no longer read
  it; fixed in [0152](docs/history/0152-chmod-during-build-fixed.md), with a suite test and a negative round.
  Negative rounds detected both original defects. Injecting the read result does not reproduce
  an actual lower-filesystem I/O failure. The full local sanitizer run at `49098aa`
  reported `XATTRREAD_PASS`, `MOOBFS_ACCEPTANCE_PASS`, `MOOBFS_LAYER_PASS` and
  `MOOBFS_KASAN_PASS` on Linux 6.12.112. Those corrections are on `main`; the
  required pull-request checks passed before that batch merged.
  `v0.4.1-experimental` still contains both defects; `v0.5.0-experimental` has the fixes.

- Three kernel series tested, x86-64, in a VM: 6.12 (Debian 6.12.111, 6.12.113, 6.12.115 and 6.12.122,
  upstream 6.12.116 and 6.12.122 under KASAN), 7.0 (Ubuntu 26.04's 7.0.0-43-generic, upstream 7.0.14 under
  KASAN; `make install` and DKMS accept Ubuntu's whole `7.0.0-*-generic` series, ADR-0036) and 7.3
  (Debian 7.3.3 and 7.3.4, Arch's 7.3.9-arch1-1, Fedora 45's 7.3.9-300.fc45 and Tumbleweed's
  7.3.10-1-default, upstream 7.3.3 and 7.3.4 under KASAN; `make install` and DKMS accept the 7.3
  series of those three distributions, ADR-0060); on 7.0 and 7.3 the layer module only, the M1 module
  stays 6.12-only;
  kernel APIs are version-specific and the pinned test target is not a compatibility promise. On
  another architecture the module ran in the exploratory arm64 job (emulated, three lower
  filesystems, journal 0137) and on a big-endian kernel, exploratory and not a supported kernel
  (journal 0280): in an s390x guest under KVM the full suite passed on Debian's 6.12.111, the
  ext4, btrfs and XFS steps passed under KASAN (the full KASAN run stopped at a build-time bound
  the debug kernel was too slow for), and trees written on a little-endian machine read the same;
  the user-space encoding tests also run on big-endian.
- The index is RAM only, non-pageable and bounded by `index_budget` (default 128 MiB). Each
  domain is built by a linear scan on its first query after mount, and again after it was
  released or a directory in it was renamed; the budget and the shrinker were tested on small
  trees only (journal 0101).
- `index_budget` does not cap the CPU or lower-filesystem I/O of a build.
  A bounded native-KVM probe of the current module observed 160 KiB and
  1.90 MiB of reads on first queries of 1,000- and 7,500-file ext4 domains
  ([journal 0182](docs/history/0182-query-build-resource-cost-investigation.md)).
  A later host drill stops a query from releasing a domain last built by
  another filesystem uid. If the free remainder of the shared budget is too
  small, that query returns `ENOMEM` and leaves the other domain built
  ([ADR-0021](docs/decisions/0021-budget-release-keeps-the-builders-domain.md),
  [journal 0192](docs/history/0192-same-fsuid-budget-release.md)).
  Since [ADR-0027](docs/decisions/0027-fair-shares-of-the-index-budget.md) a uid may use the
  whole budget while nobody else needs it, but a uid above its share (the budget divided by the
  uids with a built domain) lends its room back to a uid below its own; a uid within its share
  keeps its domains ([journal 0228](docs/history/0228-security-batch-5-fair-shares.md)).
  These are bounded observations, not a latency guarantee. `main` includes
  experimental work and rebuild-frequency limits
  ([ADR-0019](docs/decisions/0019-bound-query-build-work-and-frequency.md));
  they are not a strict CPU-time or I/O-byte cap. The local VM and KASAN suites
  and all eleven PR checks passed for that earlier guard. ADR-0021's host
  regression passed, and its opt-in native-KVM probe passed on the dedicated
  host. The steps `release`, `overbudget` and `buildcostevict` also passed
  there under KASAN, UBSAN and lockdep. The complete KASAN, UBSAN and lockdep
  suite of this change then exited 0 (`MOOBFS_KASAN_PASS`). The complete
  native-KVM suite of this change was not run.
  A separate Mac mini KVM guest replayed the
  60,000-page stage-2 bulk client shape in ten domains with this guard; all 60 SQLite-versus-QUERY2
  answer checks agreed. That run did not test MCP writes, a live mirror or
  latency. A valid 17,000-file domain was denied with `E2BIG` under the
  32,768-unit default. Issue 118 was closed after a slow-lower run and G5's
  larger domains (journal 0210); the limits are still not a strict CPU or I/O
  cap. Do not expose a multi-user mount to untrusted query workloads.
  The merged `index_build_work` option lets a mounter choose 1,024–65,536
  units while keeping 32,768 as the default. The measured 17,000-file
  attributed domain completed at 65,536 in a dedicated VM; see
  [ADR-0020](docs/decisions/0020-configurable-query-build-work-per-mount.md)
  and [journal 0193](docs/history/0193-merged-per-mount-build-work-policy.md).
- `QUERY2` can retain a result buffer of up to 1,114,112 bytes per open descriptor. This
  code charges that buffer and user-triggered index/query allocations to the allocating
  task's memory cgroup where supported (issue 116, journal 0180). With no `memory.max` on a
  user's cgroup nothing else caps those buffers per user: kvmalloc may take 2 MiB for each,
  so set `MemoryMax=` for the users of a shared mount: the recipe in `docs/operations.md` §5
  does it with a user-slice drop-in, and `moobfs diagnose` shows the limit that applies to a
  caller (journal 0243; checked in a dedicated VM). The suite step `limits` shows a cgroup
  limit hit as `ENOMEM` with other users answered, and `mountscale` measured a mount that
  reads nothing of the lower, 0.4 to 1.5 ms from 100 to 200,100 files (journal 0235,
  [ADR-0029](docs/decisions/0029-s9-limits-met-by-existing-bounds.md), accepted).
- Mounting needs `CAP_SYS_ADMIN` in the initial user namespace; user-namespace and idmapped
  mounts are refused, and so is an idmapped mount as `lower=`. A rootless container cannot mount
  the layer; it can use one the host mounted (Podman `--userns=keep-id`,
  [container-integration.md](docs/container-integration.md)).
- UAPI v1, v2 and v3 (`QUERY3`) may change, with no compatibility promise ([compatibility.md](docs/compatibility.md)). The `-experimental` tags are source snapshots; the packages in the signed apt repository are built from `v0.8.0-experimental` for Debian 13 (with, for the first time, `python3-moobfs` and the file-manager packages; published on 2026-12-28, journal 0380), with those of `v0.7.0-experimental` and `v0.6.2-experimental` kept for a roll back (ADR-0041; signed at deploy since 2026-12-18, ADR-0055, and the key of 2026-11-17 is retired: [operations.md](docs/operations.md)), and the latest stage-3 tag, `v0.8.0-experimental`, and `main` are supported, with no backports ([SECURITY.md](SECURITY.md)).
- The M4 final report (journal 0317) has 30 repetitions with intervals, three lowers and three
  data profiles, on one host and synthetic data; the early SQLite/client figures are pilots
  (journals 0025 to 0088). No speed or efficiency claim beyond the conditions stated in
  [What was measured](#what-was-measured) may be made from them, and no comparison with FUSE
  exists. Scale above what was measured, 60 000 files on one mount in eight domains, is not
  validated.
- No independent human review of the kernel code. Two source reviews by AI assistants (journals
  [0111](docs/history/0111-review-5582e06.md) and [0114](docs/history/0114-second-inspection-of-5582e06.md)),
  AI-assisted private reports from an external reviewer, who triaged and reproduced them (journals 0215, 0216, 0218; the reviewer wrote the fix of F16) and the project's own tests found and fixed kernel-side defects, security ones among them; the
  findings are listed in [ADR-0011](docs/decisions/0011-threat-and-credential-model.md) (F1 to F17),
  the earlier defects in journals [0015](docs/history/0015-phase-2e-investigation.md),
  [0016](docs/history/0016-kasan-lockdep-harness.md),
  [0035](docs/history/0035-phase-q2a-domain-query.md),
  [0082](docs/history/0082-index-lock-and-reclaim.md) and
  [0083](docs/history/0083-index-inspection-fixes.md). Tags up to `v0.4.1-experimental` carry
  defects fixed later; `v0.8.0-experimental` has every fix up to 2026-12-25, later ones land on `main`. fstests' `quick` group passes with an exclusion list. The initial `auto` run had 1 to 4
  failures per lower filesystem, none a layer defect; the rerun with justified exclusions
  passed on all three lowers with zero failures ([vm/fstests/](vm/fstests/README.md),
  journals 0239 and 0248). Skipped cases are not counted as executed tests. syzkaller ran for seven six-hour rounds with no open report. The last two cover every
  handler function, `moobl_xattr_get` included, and the handlers reach 88.1 % of their KCOV call
  sites, above the 85 % threshold of [security roadmap](docs/security-roadmap.md) S3, which counts
  call sites since ADR-0032 (journals 0239 and 0245); S3 is done. Two continuous 72-hour campaigns followed, with no report, the second on the tagged code (journals 0327 and 0363). SELinux enforcing was exercised once (journal
  0104), AppArmor once (journal 0290: a process is checked by the layer path, the mounter by
  the lower path), Smack in two runs (journal 0294: the lower's labels and decisions through the layer;
  a `QUERY2` caller needs write access to the domain's label). Journal 0298 added mappings,
  attribute writes, links, renames, exec and mounters under SELinux and Smack.
- `QUERY` authorization holds at query time only (TOCTOU contract). A directory rename through
  the layer makes its domain stale and the next query rebuilds it; direct lower-tree changes
  remain untracked ([spec-m3](docs/spec-m3.md) §3.1 and its correction note).
- File/metadata atomicity is a client convention; durability, reflink and dedupe are the lower
  filesystem's. Acceptance ran over ext4 only.
- Inode numbers are the lower's, and a file is identified by that number. A btrfs subvolume or
  snapshot **inside** the lower tree numbers its files from the start again, so the layer does
  not enter it (`EXDEV`) and leaves it out of the index. Keep snapshots outside the directory the
  layer covers. A casefolded lower directory is listed but refused the same way, with `EREMOTE`
  (`ESTALE` if it was casefolded behind the layer after the layer entered it; journal [0221](docs/history/0221-lookup-errnos-and-m8.md)).
- Data is written with the mounter's credentials without `CAP_SYS_RESOURCE`, so quota limits hold,
  and with the writer's fsuid and groups, so ext4's reserved blocks go only to whom ext4 grants
  them directly (finding F4, journal 0132).
- `noatime`, `relatime` and `strictatime` on the layer's mount have no effect; access times
  follow the mount options of the lower filesystem.
- `sync_file_range(2)` through the layer succeeds and writes nothing: the pages live in the
  lower file's cache, which it does not reach (V2 of journal 0155; overlayfs has the same gap).
  Use `fsync` or `fdatasync`. `cachestat(2)` on a layer descriptor reports the layer's empty
  cache for the same reason; `posix_fadvise`, `readahead`, the lower's `statx` fields and
  `O_NOATIME` set by `F_SETFL` reach the lower file (journal 0224).
- With domains on, nothing more than 64 components below the mount root is indexed or answered by
  `QUERY2`: the write paths cannot place deeper names (finding F14, journal 0156). The files are
  still read and written normally.

## What is implemented, with evidence

"Tested on" names the kernel and lower filesystems that actually ran; nothing here means
production readiness. Since [ADR-0007](docs/decisions/0007-stacked-memory-layer.md) MoobFS is
built as a native stacked layer over a mature filesystem; the M1 experiment is frozen and runs
as a regression in the same VM.

| Item | Journal | Tested on |
| --- | --- | --- |
| M1 read-only image: offline creator, verifier, native module, two inodes sharing one payload (FIEMAP), 15 malformed images rejected | [0002](docs/history/0002-native-read-milestone.md), [format](docs/format-m1.md) | Debian 6.12.111 (QEMU), loop device |
| Phase 2a–2b: stacked pass-through (`mount -t moobfs_layer -o lower=<dir>[,nolinks]`): files, directories, rename, links, xattr, mmap, fsync; delegated reflink/dedupe/`copy_file_range`, FIEMAP; `fsx` | [0011](docs/history/0011-phase-2a-stacked-passthrough.md), [0012](docs/history/0012-phase-2b-full-passthrough.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Phase 2c: typed `user.moob.*` attributes validated in the kernel; `moobfs-attr`, `moobfs-check`; host unit tests; libFuzzer target | [0013](docs/history/0013-phase-2c-typed-attributes.md) | Host tests (Linux/macOS), VM over the three lowers |
| Phase 2d: in-memory index, `QUERY` and `GET_INFO` (UAPI v1), answers identical to the `moobfs-index` oracle, also after rename, unlink, removexattr and remount; `noindex`, `index_budget` | [0014](docs/history/0014-phase-2d-index-query.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Phase 2e: acceptance with git, concurrent WAL-mode SQLite, own memory client; power-loss replay with `dm-log-writes`; I/O errors with `dm-flakey`; two layer bugs found and fixed | [0015](docs/history/0015-phase-2e-investigation.md) | Debian 6.12.111; ext4 only |
| KASAN/UBSAN/lockdep harness running the same suite; a third defect found and fixed | [0016](docs/history/0016-kasan-lockdep-harness.md) | Upstream 6.12.112, virtme-ng |
| M3 phase 3b: per-result POSIX authorization in `QUERY`; two uids, two namespaces, chmod and ACLs, remount, idmapped and user-namespace mounts refused, 5-second race of chmod/rename/unlink against `QUERY` | [0020](docs/history/0020-phase-3b-query-authorization.md), [spec-m3](docs/spec-m3.md) §3 | Debian 6.12.111 and KASAN 6.12.112; ext4, btrfs, XFS |
| Phase Q2a: domain-scoped `QUERY2` (UAPI v2) on a domain directory, index partitioned by domain and a homogeneity rule, v1 restricted to administrators while `domain_depth` is on, `EXDEV` for directories across domains; equal to `moobfs-index --domain` (measured: journals [0043](docs/history/0043-timing-channel-query2.md), [0044](docs/history/0044-q2-measured-equality-plan.md), [0047](docs/history/0047-sqlite-baseline-macmini.md)) | [0035](docs/history/0035-phase-q2a-domain-query.md), [spec-query-v2](docs/spec-query-v2.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Phase Q2b: `QUERY2` ordered by an attribute, ascending or descending, and paged by an authenticated cursor; equal to `moobfs-index --domain --order`; "N most recent" measured and optimized ([0048](docs/history/0048-recent-optimization.md)) | [0036](docs/history/0036-phase-q2b-order-cursor.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Phase Q2c: leapfrog intersection of equality terms in `QUERY2`; equal to the oracle, plan checked by result order, measured in [0044](docs/history/0044-q2-measured-equality-plan.md) | [0037](docs/history/0037-phase-q2c-leapfrog.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Phase Q2d: "missing or ..." terms and batches of up to 8 `QUERY2` requests per call; equal to the oracle | [0038](docs/history/0038-phase-q2d-missing-batch.md) | Debian 6.12.111; ext4, btrfs, XFS |
| Testing under the module: fstests `quick` group with an exclusion list, systematic allocation-failure injection inside the module; fstests `auto` rerun with justified exclusions, zero failures on all three lowers | [0091](docs/history/0091-s2-fstests-clean-with-exclusions.md), [0096](docs/history/0096-fault-injection.md), [0239](docs/history/0239-s2-auto-and-s3-round.md), [0248](docs/history/0248-nightly-fuzzing-replay-tool-fstests-auto.md) | Debian 6.12.111 and 6.12.113; KASAN 6.12.112; ext4, btrfs, XFS |
| Index built per domain by the first query, released under memory pressure or over its budget (shrinker); tracepoints | [0098](docs/history/0098-index-on-demand.md), [0101](docs/history/0101-domains-released.md), [0102](docs/history/0102-index-tracepoints.md), [ADR-0012](docs/decisions/0012-index-on-demand-and-reclaimable.md) | KASAN 6.12.112; ext4, btrfs, XFS |
| SELinux enforcing; per-result checks when an LSM labels the layer's inodes | [0104](docs/history/0104-selinux-investigation.md) | 6.12.112 with the Debian reference policy |
| SQL over a domain through a SQLite virtual table (prototype) | [0108](docs/history/0108-sqlite-virtual-table-prototype.md), [ADR-0013](docs/decisions/0013-user-space-query-library.md) | KASAN 6.12.112; ext4 |
| syzkaller descriptions of the mount, ioctls and attributes; seven six-hour runs | [0109](docs/history/0109-syzkaller-first-runs.md), [0112](docs/history/0112-mount-leak-and-sql-omit.md), [0133](docs/history/0133-syzkaller-third-run.md), [0138](docs/history/0138-syzkaller-fourth-run.md), [0143](docs/history/0143-syzkaller-fifth-run-threshold-met.md), [0239](docs/history/0239-s2-auto-and-s3-round.md) | upstream 6.12.112 with KCOV |
| Security fixes of findings F9 to F12 (homogeneity rule, checks without the query semaphore, write access on the lower mount, idmapped lower refused), each with a test and a negative round | [0116](docs/history/0116-homogeneity-classes-and-checks-without-query-sem.md), [0117](docs/history/0117-lower-mount-write-access.md) | KASAN 6.12.112; ext4, btrfs, XFS |
| Security fixes of F15, GHSA-756j-cgwq-gvwm and F16 (search-only directories, records of a reused inode number, set-user-ID kept through a write), each with a test and a negative round | [0215](docs/history/0215-search-only-directories.md), [0216](docs/history/0216-domain-record-generation.md), [0218](docs/history/0218-write-credentials-fsetid.md) | Debian 6.12.111; KASAN 6.12.112 ([0219](docs/history/0219-security-batch-checks.md)); ext4, btrfs, XFS |
| Batch 3: lookup errnos for a casefolded directory and a btrfs subvolume, the reserved byte of a query term (`EINVAL`), one privilege test, extended ACLs judged as the kernel does (F17), no index lock on instantiation or eviction of inodes without a record, and `fadvise`, `readahead`, `statx` fields, `drop_inode` and `O_NOATIME` passed to the lower; steps `casefold`, `minacl` and `ixlock`, markers `LAYER_SUBVOLUME_PASS` and `PASSTHROUGH_PASS`, each with a negative round | [0221](docs/history/0221-lookup-errnos-and-m8.md), [0222](docs/history/0222-term-padding-admin-test-extended-acl.md), [0223](docs/history/0223-index-lock-instantiation-eviction.md), [0224](docs/history/0224-passthrough-gaps-issue-115.md), [ADR-0026](docs/decisions/0026-ioctl-magic-term-padding-and-admin-test.md) | Debian 6.12.111; KASAN 6.12.112, full suite ([0225](docs/history/0225-security-batch-3.md)); ext4, btrfs, XFS (`minacl` and `ixlock` on ext4) |
| `MOOB_IOC_QUERY3`: `QUERY2`'s results plus the index's values of up to four named attributes (projection, ADR-0014; ioctl letter and scope by [ADR-0047](docs/decisions/0047-projection-ioctl-letter-and-scope.md), no version 3 batch); versions 1 and 2 and `QUERY2_BATCH` unchanged; the SQLite extension asks for up to four columns the statement uses (`colUsed`); marker `QUERY3_PROJ_PASS`, with a negative round | [0318](docs/history/0318-projection.md), [spec-query-v2 §4.6](docs/spec-query-v2.md) | Debian 6.12.111; KASAN 6.12.116 (local), full suite; ext4, btrfs, XFS |
| Query chunks with per-result checks (a domain in fallback) sized to the results still missing plus one, doubling after a chunk in which the checks refused a candidate, up to 256; answers, order and cursors unchanged; tracepoint `moobfs_query_chunk`; step `fbchunk`, marker `FALLBACK_CHUNK_PASS`, with a negative round; an ordered top 20 in fallback 562 → 59 µs | [0319](docs/history/0319-fallback-chunk.md) | Debian 6.12.111; KASAN 6.12.116 (local), full suite; ext4 (`fbchunk`) |
| `MOOB_QUERY2_F_SCOPED` (roadmap E14, [ADR-0054](docs/decisions/0054-query-scoped-to-an-opened-directory.md)): `QUERY2`, `QUERY2_BATCH` and `QUERY3` on a directory below the domain directory, answering only for files below it with paths relative to it, each proven by a lookup from it; read and search needed on the scope and every directory between it and the domain directory; `GET_INFO` flag `MOOB_FLAG_QUERY_SCOPED`; no structure or command changed; `moobfs.Scope`, the MCP server's `--scope` and `moobfs query --scoped` use it; step `scopedquery`, marker `SCOPEDQUERY_PASS`, with negative rounds | [0354](docs/history/0354-e14-scoped-query.md), [0361](docs/history/0361-e14-library-and-mcp.md), [0362](docs/history/0362-e14-cli-scoped-query.md), [spec-query-v2 §4.7](docs/spec-query-v2.md) | CI of PR 245: Debian 6.12.111, 6.12.113, 6.12.115, 7.3.3, 7.3.4, Ubuntu 7.0.0-43; KASAN 6.12.116, 7.0.14, 7.3.3, 7.3.4; ext4, btrfs, XFS |
| `MOOB_QUERY2_F_REPORT` (roadmap E16, [ADR-0063](docs/decisions/0063-heterogeneous-files-in-query-answers.md) feature 1; on a branch, not merged): `QUERY2`, `QUERY2_BATCH` and `QUERY3` say, by `MOOB_QUERY2_OUT_UNEVALUATED` in `out_flags` (formerly `reserved[0]`), that the domain holds files that fail the homogeneity rule, which no answer evaluates; O(1), independent of the terms, the scope and the caller; `GET_INFO` flag `MOOB_FLAG_QUERY_REPORT`; no size, offset or command changed; `moobfs.Domain` reports it or, with `unevaluated="walk"`, answers from a walk as the caller, and the MCP server says `"unevaluated"` (`--complete` walks); step `queryreport`, marker `QUERYREPORT_PASS`, with negative rounds | [0393](docs/history/0393-adr0063-feature1-unevaluated-signal.md), [spec-query-v2 §4.8](docs/spec-query-v2.md) | Test host (journal 0393): Debian 6.12.111, 6.12.122, 7.3.4; KASAN 6.12.116, 7.3.4; ext4, btrfs, XFS |

Not implemented: a persistent index, user-namespace or idmapped mounts, batch reads, a change
cursor, revisions, packaging, a stable UAPI, and the full xfstests suite.
The fallback chunk was corrected in [journal 0319](docs/history/0319-fallback-chunk.md), and a
query now yields the index lock to a waiting writer
([journal 0321](docs/history/0321-index-lock-under-mixed-load.md)); the attribute set still
waits 4.6 ms at 100 processes, and building result paths outside the lock (ADR-0048,
alternative G) is the option kept for the rest, by its own ADR if taken. See [ROADMAP.md](ROADMAP.md) for the planned and validation-dependent items.

## Compared with plain files, SQLite and memory frameworks

Every measured comparison, its conditions, what is not compared yet and the coming harness: [comparisons.md](docs/comparisons.md) ([site](https://studiomoob.github.io/llmoobfs/comparisons.html)).

**Plain files.** Same data model (files plus xattrs), no module, no root, total portability;
queries are `find` plus `getfattr`, a linear scan with no query call. If attribute queries are
rare, plain files win.

**SQLite next to the files.** Full SQL, composite indexes, decades of maturity, failures
contained in a process, atomic data-and-metadata transactions inside the database; the
application implements authorization and keeps the files and rows consistent. Today this is
the recommendation for anything outside a lab.

**Memory frameworks (mem0, Letta, ai-memory).** They decide what to remember and how to build
a prompt; MoobFS stores files and answers attribute predicates. They are potential clients on
top of the layer, not competitors; the M4 plan uses them as workloads.

**MoobFS.** One store, per-result authorization by the OS, no daemon, data readable without
the module; in exchange, a kernel module written mostly by one author, kernels tested in three series, a RAM-only index
and a measured
query advantage that holds on one host and disappears in a domain that falls back to per-result
checks ([What was measured](#what-was-measured)). Full comparison table and the conditions under which it may be
worth evaluating: [when-not-to-use.md](docs/when-not-to-use.md).

## Documentation map

Every document under `docs/`, with its language, is listed in the [docs index](docs/README.md).

| Question | Document | Language |
| --- | --- | --- |
| How is the layer built, with source citations? | [architecture-overview.md](docs/architecture-overview.md) | EN |
| Should I use it, compared with files, SQLite, FUSE and memory frameworks? | [when-not-to-use.md](docs/when-not-to-use.md), [value-assessment.md](docs/value-assessment.md) | EN, PT |
| Short answers | [faq.md](docs/faq.md) | EN |
| How do I build, test and read the logs? | [development.md](docs/development.md), [testing.md](docs/testing.md) | EN |
| How do I use the command-line tools? | [tools.md](docs/tools.md), manual pages in [man/](man/) (`man ./man/moobfs-attr.1`) | EN |
| What does the M2 layer specify? | [spec-m2.md](docs/spec-m2.md), [kernel-infrastructure.md](docs/kernel-infrastructure.md), [ADR-0007](docs/decisions/0007-stacked-memory-layer.md) | EN |
| What does M3 specify (identity, isolation, provenance, change cursor, batch reads)? | [spec-m3.md](docs/spec-m3.md) | EN |
| How will performance be measured? | [benchmark-plan.md](docs/benchmark-plan.md), [benchmark-harness.md](docs/benchmark-harness.md) | PT (English translation in review) |
| What does a memory system need to use the layer, and what does it risk? | [client-contract.md](docs/client-contract.md), [adoption-risks.md](docs/adoption-risks.md) | EN |
| What has been measured? | [M4 final report](docs/history/0317-m4-final-report.md) (the pilot, [0088](docs/history/0088-m4-report.md), is history); [bench/results/](bench/results/README.md); raw archives in the `bench-evidence` releases ([manifest](bench/evidence-release.md)) | EN |
| What does the domain-scoped `QUERY2` (UAPI v2) specify? | [spec-query-v2.md](docs/spec-query-v2.md) | EN |
| What is the M1 image format? | [format-m1.md](docs/format-m1.md) | EN |
| What was the original full MVP proposal? | [native-mvp.md](docs/native-mvp.md) (write interface superseded by ADR-0007) | EN |
| Why was each decision taken? | [docs/decisions/](docs/decisions/), [technical journal](docs/history/) | EN |
| Which free software is relevant around the project? | [ecosystem.md](docs/ecosystem.md) | EN |
| How is AI-assisted development governed? | [ai-workflow.md](docs/ai-workflow.md) (shared through `AGENTS.md`, `CLAUDE.md` and Cursor rules) | EN |
| Prior art, what may and may not be claimed | [research-originality.md](docs/research-originality.md) | EN |
| Which kernels are supported, and what may change between versions? | [compatibility.md](docs/compatibility.md) | EN |
| The kernel matrix and the known limitations, on one page | [matrix-and-limits.md](docs/matrix-and-limits.md) | EN |
| How can I help? | [help-wanted.md](docs/help-wanted.md) | EN |
| Changes, governance, conduct, security | [CHANGELOG.md](CHANGELOG.md), [GOVERNANCE.md](GOVERNANCE.md) (roles, continuity of access), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SECURITY.md](SECURITY.md), [assurance case](docs/assurance-case.md) | EN |

Git records exact changes; journals record concise rationale, experiments and results. Future
work must distinguish proposals from implemented and tested behavior.

## Prior work and positioning

MoobFS builds on work it acknowledges: the Semantic File System (1991) and the Be File System
(1997) for attribute queries, overlayfs and ecryptfs for the stacked-filesystem model, and
YoloFS (2026), which already demonstrates a stacked kernel module aimed at agents. The
domain-scoped `QUERY2` follows research on access-controlled search: partitioning the index by
reader set (Singh et al. 2007; GUFI, SC22) closes the leaks that filtering after the search leaves
open (Büttcher and Clarke, FAST 2005; Wang et al., S&P 2017). The project claims none of these ideas
as new; what it explores is their combination in a stacked kernel layer, and whether that has
measurable value ([research-originality.md](docs/research-originality.md) §4, §5, §9). Every work,
project and tool used is listed with verified sources in [references.md](docs/references.md).

Thank you to everyone whose published work this project stands on: the authors of those papers and
the maintainers of the kernel, of the filesystems and of the test tools named there.

## Contributing and security

Bug reports, format review, kernel review and reproducibility improvements are welcome. Read
[CONTRIBUTING.md](CONTRIBUTING.md) (DCO sign-off, testing requirements, review rules).
Questions go to GitHub Discussions or an issue. AI-assisted contributions are welcome with
human review and accurate test evidence. Do not put private vulnerability details in public
issues; use the [security contact](SECURITY.md).

## External project records

Records checked on 2026-10-20. These links describe release tracking and source discovery;
see [Status](#status) for tested behavior and limitations.

| Service | Record |
| --- | --- |
| [Anitya](https://release-monitoring.org/project/392843/) | Tracks the experimental pre-releases; no distribution package mapping. |
| [Open Hub](https://openhub.net/p/moobfs) | Public project entry; code analysis is not complete. |
| [XERJ Corpus Hub](https://hub.xerj.org/corpus/studiomoob--llmoobfs) | Source snapshot selected; license review is pending, so the corpus is not installable yet. |
| [TeleAI — Awesome Agent Memory](https://github.com/TeleAI-UAGI/Awesome-Agent-Memory) | Listed under **Emerging projects** as an experimental agent-memory storage project. |

## Citing

To cite the archived experimental source snapshot at commit
[`02381fba`](https://github.com/studiomoob/llmoobfs/commit/02381fba3f0a908623cac52180a39f24e02e98a6), use:

> Studio Moob. (2026). *MoobFS: experimental Linux filesystem layer for LLM-agent memory — source snapshot 02381fba*
> (Version `0.4.1-experimental+git.02381fba`) [Computer software]. Zenodo.
> [https://doi.org/10.5281/zenodo.23514721](https://doi.org/10.5281/zenodo.23514721)

This archive is newer than the `v0.4.1-experimental` tag. The DOI identifies that
fixed snapshot; `main` may contain later changes. The tag's citation metadata
remains in [CITATION.cff](CITATION.cff).

## License

The entire project is licensed under **GPL-2.0-only**. See [LICENSE](LICENSE).
