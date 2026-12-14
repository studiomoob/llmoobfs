# 0343 — E10 prepared: the FUSE opponent, the property test and the measurement plan

Started: 2026-12-14, 16:05 Brasília time. Ended: 16:34. Effort: about 30 minutes of an AI
assistant's session (calendar time equals effort), against the M estimate of roadmap E10 for the
whole item; this journal is its preparation, not its run. Written by Claude Code (an AI assistant)
for the maintainer. Status: **plan and harness ready; nothing measured.** Branch
`claudiofp/e10-plan`.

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
  that floor. A one-trip `getxattr` channel was set aside: 64 KiB cap, below the largest M4 answer.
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

## Next

After the stage-3 campaign: an outside review of `e10fs` if one can be had in time; the 7.3.y bench
kernel; then `run.sh --smoke` and `--measure` on the host, the report, and ADR-0052 confirmed,
amended or superseded under the plan's table.
