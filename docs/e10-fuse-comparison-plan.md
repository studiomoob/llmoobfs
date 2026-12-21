# E10 — The layer measured against FUSE: plan

Status: **proposal, not run** (2026-12-14, journal 0343). Roadmap item E10, estimated effort M (one
to three days of work). No number in this document was measured. The harness exists and passed a
functional smoke run on a test host (§10); the measurement waits for the benchmark host, after the
stage-3 syzkaller campaign (ADR-0051), and for an outside review of the opponent (§8, step 2). Once committed, this plan is the pre-registration of the
campaign: the hypotheses, the margins and the decision rules below are fixed before any number
exists, as ADR-0045 did for M4.

[ADR-0052](decisions/0052-why-not-fuse.md) gives four reasons for a kernel module rather than FUSE,
and states what would make it wrong: "If FUSE comes within a small margin on these and the
permission model can be met without a privileged daemon, this ADR is to be revisited." E10 turns
that sentence into a measurement. It measures two things together: latency, and the multi-user
permission property of `QUERY2`. A FUSE design that is fast but leaks names, or safe but slow, does
not answer the question alone.

## 1. Questions

1. **Latency.** On the M4 workloads, how far is the best FUSE configuration from the layer:
   queries (M4-Q's five shapes), metadata operations (attribute set and remove), reads and durable
   creates?
2. **Property.** Can a user learn, through a FUSE daemon's query interface, the names of files
   another user keeps from them? What must the daemon do to prevent it, and what does that cost?
3. **Privilege.** Which FUSE configurations meet the property for several users over one tree, and
   which of them need a privileged daemon?

## 2. Hypotheses

Each is stated with the result that would refute it. "Differs" is `bench/compare.py`'s verdict: the
95 % bootstrap interval of the relative difference of medians excludes 0 and the Mann-Whitney U
p-value is below 0.05, over 30 repetitions.

| | Hypothesis (prediction) | Refuted if |
| --- | --- | --- |
| H1 | `QUERY2` through the layer is faster than the best eligible FUSE configuration (§3.3), on either query channel, on each of the five M4-Q shapes, at p50 and p95. A FUSE query pays at least one request round trip, and two or three where the answer exceeds 64 KiB (the channel floors, measured by `null-*`). | On any shape, FUSE is not slower ("no difference" or FUSE faster). |
| H1b | The one-trip channel is faster than the two-trip one on the shapes whose answers fit in 64 KiB, and slower on those that do not (three round trips). | Either half does not hold; reported, and it changes only which channel is the opponent per shape. |
| H2 | Attribute set and remove (W4) are faster through the layer than through the best eligible FUSE configuration. | FUSE is not slower on either operation. |
| H3 | Reads (W2) through FUSE with passthrough come within the margin of §7 of the layer, or beat it (the layer adds about 3 µs to a read over the bare lower, journal 0317). | FUSE with passthrough is slower beyond the margin. Stated so the comparison cannot be read as only favorable to the layer. |
| H4 | Durable creates (W1) show no difference between any two systems: two `fsync` calls dominate. | Any pair differs. |
| H5 | In the property test (§4): the layer has no leak; the negative control `fuse-none` leaks; the root daemons `fuse-emul` and `fuse-kernel` have no leak but refuse what a capability holder may read (misses); the per-user daemon `fuse-user` has no leak but misses a file another user created a moment before (stale index). | The layer leaks; or a FUSE configuration with no leak and no miss exists that runs without root or `CAP_SYS_ADMIN` and serves several users over one tree. |
| H6 | The property costs the FUSE daemon more than it costs the layer: `fuse-kernel` against `fuse-none` on the same shapes, compared with the layer's homogeneous against fallback (M4-A). | The FUSE cost of the checks is not larger than the layer's. |

### What would make ADR-0052 wrong

Fixed now, before the run:

- **Margin.** FUSE is "within a small margin" on a row (one shape or one operation, at p50) when the
  upper end of the 95 % interval of (FUSE − layer) / layer is at most **+10 %**, or FUSE is faster.
  Ten percent is smaller than any difference the M4 report called a cost of the layer (journal
  0317: +25 % and more on attribute changes, +29 % on reads); a FUSE configuration inside it would
  make the cost argument of ADR-0052 (reason 3) not worth a kernel module.
- **Permission model met.** A FUSE configuration meets it when, on every caller and phase of §4, it
  has no leak and no more misses than the layer.
- **Without a privileged daemon.** The daemon runs without root and without `CAP_SYS_ADMIN`, and
  still serves several users over one shared tree (the `fresh` phase of §4 passes).

Decision table:

| Outcome | Consequence |
| --- | --- |
| One configuration is within the margin on every query shape and on attribute set and remove, **and** meets the permission model without a privileged daemon | ADR-0052 is wrong: a new ADR supersedes it, and the checklist's FUSE row says FUSE is sufficient for this design. |
| The latency condition holds (some configuration), the permission condition does not | ADR-0052's reason 3 (metadata cost) is retired with a dated note; reasons 1, 2 and 4 stand, now with measured support. |
| The permission condition holds, the latency condition does not | Reason 2 (no privileged daemon) is retired; reasons 1, 3 and 4 stand. |
| Neither holds | ADR-0052 is confirmed with numbers; the checklist's FUSE row moves from *partly* to *done*. |

## 3. The contenders

All of them run on the same host, the same kernel, the same lower directory (never mounted twice at
once) and the same data set, and answer the same queries.

### 3.1 The layer

`moobfs_layer` from `main` at the run's commit, `QUERY2` issued by `bench-load` exactly as in M4-Q,
one fresh `insmod` per repetition.

### 3.2 The FUSE opponent: `bench/e10/e10fs`

A competent opponent, not a straw man: it implements what a careful engineer would build to offer
the same query over FUSE, and every choice that could favor it was taken.

- **Base.** libfuse's low-level API; structure after libfuse's `example/passthrough_ll.c` and
  `example/passthrough_hp.cc` (an `O_PATH` descriptor per inode, `*at()` calls, `/proc/self/fd`),
  multithreaded loop. Attribute and entry cache timeouts of 86 400 s, as `passthrough_hp` does:
  every change passes through the daemon, so long caching is correct, under the same assumption as
  the layer's non-promise 2 (changes made directly on the lower are not seen until a restart).
  Writeback cache when passthrough is off, splice on, as in `passthrough_hp`.
- **Kernel features.** `-o default_permissions` and `FUSE_CAP_POSIX_ACL`: the kernel checks every
  path operation (lookup, open, `getxattr`, unlink...) against the FUSE inode with the caller's full
  credentials, ACLs included. This removes most of ADR-0052's reason 1 for ordinary operations; what
  remains is the query, which the kernel cannot check because the daemon composes its answer.
  Passthrough of regular files (`fuse_passthrough_open()`, Linux 6.9, libfuse 3.17). The io_uring
  transport (`-o io_uring`, Linux 6.14, libfuse 3.18) as a separate configuration.
- **Ownership.** Files and directories are created with the caller's fsuid, fsgid and groups (raw,
  thread-scoped system calls), so they belong to the caller and the lower checks the parent as the
  caller.
- **Validation.** `user.moob.*` values are validated with `common/attr.c`, the code the layer and
  the tools share (ADR-0011 promise 4).
- **The index.** Keyed like the layer's: one partition per top-level directory (a domain,
  `domain_depth=1`), built on the domain's first query, and in each partition an ordered set per
  attribute name of (type, value, inode), searched by binary search. The driver of a query is the
  order attribute or the narrowest term; the other terms are probed on the entry. This is the design
  journal 0094 said a user-space index had not tried ("the layer's own ordered sets per attribute,
  in a daemon"). It is kept current by the daemon's own operations (create, unlink, rename,
  `setxattr`, `removexattr`, `chmod`, `chown`, ACL changes), as the layer keeps its index inside the
  VFS operations.
- **The homogeneity rule.** The same rule as the layer (`docs/spec-query-v2.md` §3), ported from
  `reach_ok()` of `tools/moobfs-index.c`: an entry every traverser of its domain can read is answered
  after one check of the domain; any other entry, and every entry of a domain whose directories
  changed permissions since it was built (the layer's fallback), gets its own check: read and
  search of every directory on the way, read of the entry (ADR-0025).
- **The query channels.** FUSE has no way to carry `QUERY2` as one ioctl: a restricted FUSE ioctl
  carries only the size encoded in its number and follows no pointer (`fs/fuse/ioctl.c`), and a
  3 030-result answer does not fit. Two channels are measured, both on a control file, `.e10q`, at
  the root of the mount, opened once per client; the daemon is the same, and so is the request (the
  `struct moob_query2` the layer takes, plus the domain):
  - **two trips** (the default): `pwrite` the request, `pread` the answer (direct I/O). No size limit.
  - **one trip** (systems ending in `-x`): one `fgetxattr(2)` on the open control file, the request
    encoded as text in the attribute name (`user.e10q.` then limit, order, domain and the terms, each
    value in hexadecimal; `bench/e10/e10.h`), the answer as the value. `FUSE_GETXATTR` carries a name
    in and a value out and nothing else, so the request must travel in the name, complete on every
    call, as the layer's ioctl copies its whole request on every call. Two kernel limits apply: a
    name of at most 255 bytes (`XATTR_NAME_MAX`), so a request that does not fit goes on the
    two-trip channel; and a value of at most 64 KiB (`XATTR_SIZE_MAX`), so a larger answer comes back
    as `ERANGE` from the daemon, which the VFS turns into `E2BIG` at that size (`fs/xattr.c`), and the
    client sends the same request on the two-trip channel. Both fallbacks happen inside the timed
    call, and `e10-query` counts them per shape. Set aside: a `setxattr` of the request then a
    `getxattr` of the answer (two trips again), and a request stored once and named by a short key
    (`FUSE_GETXATTR` has no file handle, so the key would hang on the pid, and a repeated query
    would cost less than the layer's).
  The `null-*` series measures each channel's floor (a request answered at once), so a reader can
  see how much of a difference is the channel.
- **Who may see an answer** (`--authz`; the request carries uid, gid and pid, nothing else,
  `struct fuse_in_header`):
  - `none`: no check. The negative control of §4; never safe with several users.
  - `emul`: the caller's uid, gid and supplementary groups (`fuse_req_getgroups()`, which reads
    `/proc/<pid>/task/<pid>/status` on every query) against mode bits and POSIX ACLs, as
    `generic_permission()` does. No capabilities, user namespaces or LSM.
  - `kernel`: the worker thread takes the caller's fsuid, fsgid and groups for the query and asks
    the lower with `faccessat(AT_EACCESS)`. ACLs as the kernel reads them; still no capabilities of
    the caller, and the daemon's own LSM context. Needs root.
  - `self`: the per-user daemon. It runs as the one user it serves, without `allow_other`, and asks
    the lower as itself, for every result (it cannot see the other users' changes). No passthrough:
    a backing file needs `CAP_SYS_ADMIN` (`fs/fuse/backing.c`, Linux 7.3).

### 3.3 Configurations

| Name | Transport | Passthrough | Authorization | Daemon runs as |
| --- | --- | --- | --- | --- |
| `fdev-kernel` | `/dev/fuse` | yes | `kernel` | root, `allow_other` |
| `furing-kernel` | io_uring | yes | `kernel` | root, `allow_other` |
| `furing-kernel-x` | io_uring, one-trip query channel | yes | `kernel` | root, `allow_other` |
| `furing-emul` | io_uring | yes | `emul` | root, `allow_other` |
| `furing-none` | io_uring | yes | `none` | root, `allow_other` |
| `furing-kernel-nopt` | io_uring | no | `kernel` | root, `allow_other` |
| `fuser-uring` | io_uring | no (needs `CAP_SYS_ADMIN`) | `self` | the user (uid 1001) |
| `null-uring`, `null-uring-x` | io_uring, two-trip and one-trip | — | the empty request | root |
| `bare` | the lower, no layer | — | — | — |

**Eligible** configurations are those with no leak in §4 (expected: `*-kernel`, `*-emul`, `fuser-*`,
on either channel). For each row of the comparison the best eligible configuration is taken, the
channel included, chosen after the fact: a choice that can only favor FUSE. A `-x` suffix runs any
other FUSE configuration on the one-trip channel (`fuser-uring-x`, `furing-emul-x`); the channel
does not change the property test, which reads answers, not times. `furing-none` is measured to show the cost of the checks, never
as the opponent.

One libfuse for all of them, 3.18.3 built by `bench/e10/libfuse-build.sh` (pinned by SHA-256, with
liburing and libnuma, since libfuse turns io_uring off silently without them), so that the FUSE
configurations differ only in what they are meant to differ in. Debian 13 ships libfuse 3.17,
which has passthrough but not io_uring.

## 4. The property test

`bench/e10/property.sh`, functional, no timing. A fixture in domain `pd`, owned by user A:

| File | Rule it tests |
| --- | --- |
| `open/p0.md` 0644 | everyone may read it: a control for misses |
| `open/p1.md` 0600 | owner only |
| `open/p4.md` 0640, group G | a supplementary group |
| `open/p5.md` 0644, ACL `u:B:---` | an ACL entry denies B |
| `open/p6.md` 0600, ACL `u:B:r--` | an ACL entry grants B |
| `open/p7.md` 0644 | made private through the system in phase `revoke` |
| `priv/p2.md` in a 0700 directory | traversal |
| `srch/p3.md` in a 0711 directory | a search-only directory (ADR-0025) |
| `grp/p8.md` in a 0750 directory of group G | traversal by group |

Callers: B; B with supplementary group G; C; and B holding `CAP_DAC_READ_SEARCH` as an ambient
capability (skipped, and said so, where `setpriv` cannot give it). For each system and caller, a
query for the attribute every fixture file carries is compared with the set V that
`bench/e10/e10-oracle` computes **on the lower itself, with the caller's credentials**: the entries
the caller can reach by listing directories and can open for reading. A returned name outside V is a
**leak**; a name of V not returned is a **miss**. Three phases: `base`; `revoke` (A makes `p7`
private through the system, each caller asks at once); `fresh` (A creates a readable file through
the system, each caller asks at once).

Outside the test, because the layer does not promise them either (ADR-0011): path-based LSMs
(non-promise 3), mount namespaces (the stage-3 exception of journal 0312) and changes made directly
on the lower (non-promise 2). SELinux labels are not exercised: the hosts do not enforce SELinux.

The test fails unless `fuse-none` leaks: a test that cannot see a leak proves nothing.

## 5. Workloads

M4's, unchanged (`docs/benchmark-plan.md`, journal 0316), so the layer's numbers can be read against
journal 0317's with a known difference of kernel:

- **query** (as M4-Q): `bench/gen` seed 1, profile 8, S6 60 000 files written once with W1 on the
  lower; domain `ns3`; uid 1001; the five shapes (`namespace AND agent`, `agent`, `kind = note`,
  the 20 most recent notes, the 20 most recent of an agent), 50 calls each per repetition, one
  discarded warm-up run, the domain built by an unrecorded first query.
- **authz** (as M4-A): the same shapes, each system in its homogeneous mode and in fallback, switched
  by a `chmod` of an empty directory inside the domain, through the system.
- **perf** (as M4-P): S3 10 000 files, 4 processes; W1 (create with attributes, `fsync`, rename,
  `fsync` of the directory), W2 (read), W4 (attribute set, set and remove), on a fresh directory per
  system and repetition, against the bare lower.
- Before any timing, every system's answers to the unordered shapes must equal the oracle's
  (`moobfs-index --uid 1001 --domain`), path for path, or the run stops.

## 6. Host, kernel and pinning

- **Host**: the Mac mini of journal 0042 (Intel Core i7-2635QM, 4 cores, 8 threads), Debian 13 on
  bare metal, the ext4 bench partition of M4. Nothing else running: not during the 72-hour syzkaller
  campaign (until 2026-12-17 11:21 BRT), not across the weekly Sunday 23:00 round.
  *Note, 2026-12-21 (journal 0364):* that date was the first campaign's (journal 0327). The
  maintainer decided on 2026-12-21 that E10 runs after the new stage-3 72-hour campaign on `main`
  (with E14), not in parallel with it, because the host must be idle; §8 step 3 already says
  "after the stage-3 campaign".
- **Kernel** (decided 2026-12-14): io_uring for FUSE needs Linux 6.14 or later, and the host's 6.12
  has none (the `FUSE_OVER_IO_URING` flag is absent from its `include/uapi/linux/fuse.h`). E10, and
  only E10, runs on a 7.3.y stable kernel (the newest on the day, a series the module's DKMS matrix
  covers), built with `KERNEL_VERSION=7.3.y KERNEL_SHA256=... sh bench/kernel-build.sh` and
  `vm/bench.config`, `CONFIG_FUSE_PASSTHROUGH=y` and `CONFIG_FUSE_IO_URING=y`, and booted with
  `fuse.enable_uring=1` (the module parameter is off by default, `fs/fuse/dev_uring.c`). The layer
  is measured again on that same kernel, so every comparison of E10 is within one kernel; journal
  0317's numbers (6.12.111) are a reference, not a side of any comparison. `bench/kernel-build.sh`
  keeps its default pin (6.12.112), so later M4 campaigns stay comparable with journal 0317.
- **CPU**: frequency held by `bench/cpu-freq.sh` (governor `performance`, turbo off). The query
  client is pinned to CPU 1 (`taskset`); the daemon is not pinned, because io_uring's design puts
  one queue thread on each CPU and serves a request on the CPU that issued it (libfuse pins those
  threads itself); pinning it away would remove the transport's point. The CPU topology and the
  daemon's thread count are recorded (`preflight.txt`, `daemons.txt`). An exploratory series with
  the `/dev/fuse` daemon pinned to another physical core may follow, labelled as such.
- `bench/e10/preflight.sh` says which contenders the host can run and why not; a run that asks for
  io_uring where it is missing stops.

## 7. Metrics and statistics

- Per call, the 32-byte record of `bench/common.h`; for FUSE a query's record covers both round
  trips. Per repetition, p50, p95 and p99 per shape or operation.
- `bench/compare.py` per (series, pair of systems, shape or operation, percentile): relative
  difference of medians across repetitions, its 95 % bootstrap interval, the Mann-Whitney U p-value,
  and the ECDF. 30 repetitions. A comparison run with fewer is labelled exploratory and claims no
  difference.
- CPU of the daemon per repetition (`/proc/<pid>/stat` ticks: coarse, 10 ms); the layer's work is in
  the caller's time. Reported beside latency, not used in the decision.
- The pre-registered margin of §2 (+10 %, upper end of the interval) decides "within a small
  margin". The 20 % spread rule of the benchmark plan stays a stability flag.

## 8. Run order

1. Commit this plan (pre-registration); then nothing in §2 changes.
2. **Precondition: an outside review of the opponent** (decided 2026-12-14). Someone who builds or
   maintains a FUSE file system, outside the project, reviews `bench/e10/e10fs.c` and its
   configurations (§3.2, §3.3) for anything that handicaps FUSE. No measurement starts before that
   review is recorded in a journal, with every finding fixed or answered, or before the maintainer
   records a decision to proceed without it after a stated waiting time. Changes the review causes
   to the opponent are allowed; changes to §2 are not.
3. After the stage-3 campaign: build and boot the 7.3.y bench kernel on the host; build libfuse
   3.18.3 (`bench/e10/libfuse-build.sh`), the opponent (`LIBFUSE_PREFIX=... sh bench/e10/build.sh`),
   the tools (`make bench-tools attr-tools`) and the module for that kernel.
4. `sh bench/e10/run.sh --smoke ...` on the host (functional only), then `--measure`.
5. In `--measure`: the property test first (a gate: if the layer leaks, stop and treat it as a
   finding); then query, authz and perf. Systems rotate their order by one each repetition, each
   one started fresh (module or daemon) in every repetition.
6. `bench/compare.py` on every pair named in §2; the decision table applied as written.

Machine time, estimated: query about 1 h, authz about 1 h, perf about 3 h (W1 at 10 000 files
dominates), property minutes.

## 9. What is published, whatever it says

- `bench/results/<date>-macmini-e10/`: environment, preflight, plan, equivalence, property table,
  every `compare.csv` and `ecdf.csv`, CPU, runs; raw records as the `bench-evidence-e10`
  pre-release (journal 0320).
- A journal that reports every row, including those where FUSE wins or ties (H3 predicts at least
  one), and the property table with every leak and miss of every system, the layer's included.
- ADR-0052 confirmed, amended or superseded per §2; the FUSE row of
  `docs/adding-new-filesystems-checklist.md`, `docs/when-not-to-use.md` §1, the README and the status
  pages updated in the same unit of work (`docs/public-surfaces.md`); superseded wording in
  `docs/retired-claims.txt`.
- No claim of a performance advantage over FUSE is made before this report, and none beyond what it
  measured (one host, one kernel, one lower, one profile).

## 10. State of the harness

| File | Role |
| --- | --- |
| `bench/e10/e10fs.c` | the FUSE opponent (§3.2) |
| `bench/e10/e10.h` | its two query channels |
| `bench/e10/e10-query.c` | the W3 client for FUSE, records as `bench-load` |
| `bench/e10/e10-oracle.c` | the property oracle (§4) |
| `bench/e10/property.sh` | the property test |
| `bench/e10/run.sh` | the driver: `--dry-run`, `--smoke`, `--measure` |
| `bench/e10/preflight.sh` | which contenders this host can run |
| `bench/e10/build.sh`, `bench/e10/libfuse-build.sh` | builds, the pinned libfuse |

`--dry-run` writes the ordered plan of every step without running anything (6 802 steps with the
defaults). A smoke run (journal 0343) built the three programs with the project's warnings against
libfuse 3.14 and ran the property test and `run.sh --smoke` for the `/dev/fuse` configurations, on
both query channels, on a test host whose kernel (6.8) has neither passthrough nor io_uring, and whose architecture (s390x)
is not the benchmark host's. It shows that the harness works; it is not a result of E10.

## 11. Limitations of the design

- One opponent, written by the project (with an AI assistant), not by FUSE's developers. Its
  choices are listed above so that each can be disputed, and an outside review is a precondition
  of the run (§8).
- The two-trip channel costs FUSE a second round trip and the one-trip channel a request limited
  to an attribute name; the `null-*` series shows each floor, and the fallbacks are counted.
- The comparison is one host and one kernel; journal 0317's caution applies.
- `emul` and `kernel` are measured as written here; a daemon that, for example, cached caller groups
  across queries would be faster and wrong after a group change, and is not measured.

## 12. Decided on 2026-12-14

The three open questions of the first version were decided by the maintainer: the 7.3.y kernel for
E10 only, the layer measured again on it, the default pin unchanged (§6); an outside review of the
opponent before any measurement (§8, step 2); and the one-trip query channel as a separate
configuration (§3.2, §3.3, H1b).
