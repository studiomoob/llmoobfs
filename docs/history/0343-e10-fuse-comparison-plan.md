# 0343 — E10 prepared: the FUSE opponent, the property test and the measurement plan

Started: 2026-12-14, 16:05 Brasília time. Ended: 16:34 (addendum 18:12 to 18:21). Effort: about 30 minutes of an AI
assistant's session (calendar time equals effort), against the M estimate of roadmap E10 for the
whole item; this journal is its preparation, not its run. Written by Claude Code (an AI assistant)
for the maintainer. Status: **plan and harness ready; nothing measured.** Branch
`claudiofp/e10-plan`.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status unchanged: **plan and harness ready; nothing measured**. Left: the outside review of `e10fs`
(or the maintainer's decision to proceed without it) and the run itself on the dedicated host.

## Goal

Prepare, without running it, the measured comparison against FUSE that ADR-0052 asks for (journal
0336): what would make ADR-0052 wrong, a competent FUSE opponent, workloads, metrics and method,
and a harness that can be checked without measuring. The competitive study of 2026-12 (outside the
repository) asked that E10 measure latency **and** the multi-user permission property, with FUSE
passthrough and FUSE over io_uring, and publish the result even if unfavorable. Measuring is not
possible now: the benchmark host runs the 72-hour syzkaller campaign until 2026-12-17 11:21 BRT.

## Decisions

- **Plan**: [`docs/e10-fuse-comparison-plan.md`](../e10-fuse-comparison-plan.md), the
  pre-registration of the campaign. Six hypotheses with their refutations; ADR-0052 is wrong if one
  FUSE configuration is within **+10 %** (upper end of the 95 % interval) of the layer on every
  query shape and on attribute set and remove, and a configuration meets the permission property
  without root or `CAP_SYS_ADMIN` while serving several users over one tree. A table says what
  happens to each of ADR-0052's reasons in the four outcomes.
- **Opponent**: `bench/e10/e10fs`, on libfuse's low-level API after `passthrough_ll` and
  `passthrough_hp`, with `default_permissions` and kernel POSIX ACLs (so the kernel checks every
  path operation with the caller's full credentials), passthrough, io_uring as a configuration,
  files created with the caller's ids, attribute validation by `common/attr.c`, and an index keyed
  like the layer's (domains, ordered sets per attribute, the homogeneity rule, fallback after a
  directory's permissions change). Four ways to decide who may see an answer: none (negative
  control), emulation of `generic_permission()` with ACLs from uid, gid and `/proc` groups, the
  caller's fsuid and groups with `faccessat()`, and a per-user daemon. The best eligible
  configuration is taken per row, a choice that can only favor FUSE.
- **Property test**: a fixture of nine files covering owner-only, supplementary group, ACL deny,
  ACL grant, a 0700 directory, a search-only directory and a group directory; four callers (one
  holding `CAP_DAC_READ_SEARCH`); an oracle that reads the lower with the caller's credentials;
  three phases (as built, a revocation through the system, a file created by another user). A leak
  is a returned name the caller could not reach; the test fails unless the negative control leaks.
- **Kernel**: the host's 6.12 has no FUSE io_uring (it came in 6.14), so the run uses a 7.3.y bench
  kernel with `fuse.enable_uring=1`, and the layer is measured again on it. `bench/kernel-build.sh`
  now fetches from the tarball directory of the release's major version, so a 7.x release can be
  pinned with `KERNEL_VERSION` and `KERNEL_SHA256`.
- **libfuse**: one pinned 3.18.3 for every FUSE configuration, built into `build/` by
  `bench/e10/libfuse-build.sh`, which fails if io_uring was left out (libfuse drops it silently
  without liburing and libnuma). Debian 13's 3.17 has passthrough but no io_uring.

## Alternatives considered

- **`passthrough_hp` unchanged plus a separate query daemon** (a socket with `SO_PEERCRED`): rejected
  as the opponent; its index would follow changes from outside the file system, which is the
  inotify baseline of journal 0094, already measured.
- **The query as one FUSE ioctl**: not possible for `QUERY2`; a restricted FUSE ioctl carries only
  the size encoded in its number and follows no pointer (`fs/fuse/ioctl.c`). The opponent writes
  the request to a control file and reads the answer (two round trips); a `null` series measures
  that floor. A one-trip `getxattr` channel was first set aside for its 64 KiB cap, below the
  largest M4 answer (reversed the same day, see the addendum).
- **Writing the daemon against `/dev/fuse` without libfuse**: rejected; a FUSE file system that
  someone would deploy uses libfuse, and libfuse carries the io_uring client.
- **Pinning the daemon away from the client**: not the primary configuration; FUSE over io_uring
  serves a request on the CPU that issued it, with one libfuse queue thread pinned per CPU. An
  exploratory series may pin the `/dev/fuse` daemon.

## Sources (references §89)

The v7.3 and v6.12 tags of `fs/fuse/` and `include/uapi/linux/fuse.h` (mainline mirror), libfuse
3.18.3's sources and examples (Context7 has only libfuse's Python bindings), Vangoor et al. (FAST
2017), RFUSE (FAST 2024), the io_uring RFC as quoted by LWN, and the GUFI paper (SC22), whose
authors built a FUSE interface and "were unable to achieve satisfactory query performance".

## Changes

- `docs/e10-fuse-comparison-plan.md` (new).
- `bench/e10/`: `e10fs.c`, `e10.h`, `e10-query.c`, `e10-oracle.c`, `property.sh`, `run.sh`
  (`--dry-run`, `--smoke`, `--measure`), `preflight.sh`, `build.sh`, `libfuse-build.sh`.
- `Makefile`: `make e10-tools` (outside every other target; it needs libfuse3's development files).
- `bench/kernel-build.sh`: the tarball's directory follows the major version.
- `ROADMAP.md` E10 row; `docs/references.md` §89; `CHANGELOG.md`.

## Evidence

- `shellcheck --shell=sh` on every new script: clean. `make lint`, `scripts/check-retired-claims.sh`: pass.
- `sh bench/e10/run.sh --dry-run ...` on the maintainer's Mac: `E10_DRYRUN_OK steps=6076`.
- **Smoke run, functional only**, on the IBM LinuxONE test host (s390x, Ubuntu 24.04, kernel
  6.8.0, gcc 13.3, libfuse 3.14 installed for the purpose with `libfuse3-dev`). Shipped there: the
  public `main` at `3f6fb87` (`git archive`) and the new `bench/e10/` files, nothing else.
  - The three programs built with `-Wall -Wextra -Werror -Wconversion -Wshadow`; passthrough and
    io_uring compiled out (libfuse 3.14, kernel 6.8), as `preflight.sh` reported.
  - `property.sh --create-users` (temporary users, removed at the end): `fuse-none` leaked 4 to 7
    names to each caller but the capability holder, who may read them all (the control works);
    `fuse-emul` and `fuse-kernel` leaked nothing and, to the capability holder, did not return the
    6 or 7 files only it may read (misses); `fuse-user` leaked nothing and missed
    the file another user had just created. The layer was not part of it: no module is loaded on
    that host.
  - `run.sh --smoke` for `fdev-kernel`, `fdev-emul`, `fdev-none`, `fuser-dev`, `null-dev` and
    `bare`: every system's answers equal to `moobfs-index --domain`, 136 record files written,
    `bench/compare.py` read them; `E10_SMOKE_PASS`. Its times are not results.
  - Two defects found and fixed before the commit: the control file answered `ENOTSUP` to the
    kernel's ACL read, which failed every open (`__fuse_get_acl()`); and `fusermount3` refuses a uid
    without a user name, hence `--create-users`.

## Limitations

- Nothing measured; the hypotheses are predictions. The smoke run's architecture, kernel and
  libfuse are not those of the run, and it had neither passthrough nor io_uring.
- The opponent was written by the project with an AI assistant; it has not been reviewed by
  someone who builds FUSE file systems.
- Not yet in the harness: the client's own CPU time (only the daemon's, from `/proc`, coarse).

## Addendum, 2026-12-14 (18:12 to 18:21 Brasília time, effort equal to calendar time): three decisions

The maintainer decided the three open questions of the first version of the plan.

- **Kernel.** E10, and only E10, runs on a 7.3.y bench kernel with `fuse.enable_uring=1`; the
  layer is measured again on that same kernel. `bench/kernel-build.sh` keeps its default pin
  (6.12.112) so that later M4 campaigns stay comparable with journal 0317 (plan §6).
- **Outside review first.** Someone outside the project who builds or maintains a FUSE file
  system reviews `e10fs` before any measurement; the run waits for that review, recorded in a
  journal, or for a decision of the maintainer to proceed without it after a stated waiting time
  (plan §8, step 2). The request for a reviewer is drafted outside the repository.
- **One-trip channel.** Added as a separate configuration (`-x` systems in `run.sh`,
  `e10-query --channel xattr`). The request is encoded as text in the attribute name of one
  `fgetxattr(2)` on the open control file, complete on every call; the answer is the value.
  Requests longer than a name (255 bytes) and answers over 64 KiB go on the two-trip channel
  inside the same timed call, and are counted per shape (`channel.txt`). Chosen over a request
  stored once and named by a short key, because `FUSE_GETXATTR` carries no file handle (the key
  would hang on the pid) and a repeated query would then cost less than the layer's, which copies
  its request on every call. The plan gains H1b (one trip faster when the answer fits, slower when
  it falls back) and the configurations `furing-kernel-x` and `null-uring-x`.

Evidence of the addendum, on the same LinuxONE test host and with the same rule for what was
shipped (`git archive main` at `3f6fb87` and the new `bench/e10/` files only), functional only:

- The one-trip channel at first returned `E2BIG` instead of falling back: the VFS turns a file
  system's `ERANGE` into `E2BIG` when the caller's buffer is `XATTR_SIZE_MAX` (`fs/xattr.c`, v7.3,
  lines 812 to 815). The client now falls back on either error.
- A domain of 2 000 files with long names, 9 of them mode 0600: both channels returned the same
  1 991 names (137 379 bytes of output) for uid 1000; the one-trip call fell back once, as it
  must. A 200-byte value fell back for a name too long. An ordered query with limit 20 did not.
- `run.sh --smoke` with `fdev-kernel`, `fdev-kernel-x`, `fdev-emul-x`, `fdev-none-x`, `fuser-dev`,
  `fuser-dev-x`, `null-dev`, `null-dev-x` (query) and `fdev-kernel`, `fdev-kernel-x` (authz):
  18 of 18 answers equal to `moobfs-index --domain`, 132 record files, no fallback at smoke scale;
  `E10_SMOKE_PASS`.
- `property.sh` with the final daemon: the same pattern as before (`fuse-none` leaks 4 to 7 names
  to each caller without the capability; `fuse-emul` and `fuse-kernel` no leak, 6 or 7 misses for
  the capability holder; `fuse-user` no leak, one miss in the fresh phase).
- `run.sh --dry-run` with the defaults: 6 802 steps. `shellcheck`, `make lint` and
  `scripts/check-retired-claims.sh`: pass.
- Test host left clean: the temporary files and users were removed; `libfuse3-dev` stays.
