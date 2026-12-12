# ADR-0052 — Technical grounds for a kernel module rather than FUSE

Date: 2026-12-12. Status: **Accepted** by the maintainer on 2026-12-12 (journal 0336). Estimated
effort: S (hours) for this ADR; M (one to three days) for the measurement it asks for (roadmap
E10). Estimate, not labor time. No `layer/`, UAPI or format change.

Adds the technical reasons to [ADR-0001](0001-native-filesystem.md), which records that FUSE "was
explicitly discarded by the user" and gives no reason. ADR-0001's decision stands; this ADR does not
replace it, it states why the decision still holds for the design the project has today (a stacked
layer with an in-kernel index and per-result permission checks, ADR-0007 and ADR-0011), and what
would make it wrong.

## Context

The kernel's `Documentation/filesystems/adding-new-filesystems.rst` asks a new filesystem to explain
"why FUSE is not sufficient". `docs/adding-new-filesystems-checklist.md` marks that row *partly*:
the only reason on record was the maintainer's rule. `docs/when-not-to-use.md` §1 already says that
no FUSE system has been benchmarked against MoobFS and that native code is "a trade-off, not a merit
in itself". FUSE has also moved since 2026-10: passthrough of regular file I/O to a backing file
(Linux 6.9) and FUSE over io_uring (Linux 6.14) remove much of its data-path cost.

## Decision

MoobFS stays a kernel module. The reasons are tied to what the project promises, not to speed in
general:

1. **Permission decisions with the caller's full credentials.** ADR-0011's central promise is that
   the layer never gives a caller what the lower would refuse that caller directly, and that a query
   answers only files the caller may see. In the module, every operation and every query result is
   checked in the caller's context: uid, gid, supplementary groups, capabilities, user namespace and
   idmapping, POSIX ACLs and the LSM hooks (SELinux, Landlock) on the real inode. A FUSE request
   carries the caller's uid, gid and pid in `struct fuse_in_header` and nothing of the rest; a
   daemon would have to reimplement the kernel's permission logic, with a window between its check
   and its use. The defects found and fixed in this area (ADR-0011's F-list, journal 0330)
   show how fine-grained these rules are even with the kernel doing the checks.
2. **No privileged daemon acting for others.** To serve several users over one tree, a FUSE daemon
   must run with enough privilege to reach every user's files, and passthrough setup requires
   `CAP_SYS_ADMIN` in the daemon. A process acting for others with its own privilege is the
   confused-deputy pattern behind the CVE classes of stacked filesystems (journal 0330). The module
   acts with the caller's credentials through the VFS, as overlayfs does with the mounter's.
3. **The workload is metadata.** MoobFS's work is lookups, `getattr`, extended attributes and index
   queries, kept up to date inside the VFS operation that changes them, under the inode's locks.
   FUSE passthrough covers reads, writes and memory maps of regular files; metadata operations and
   the queries still cross to the daemon and back, one context switch pair per request (fewer, not
   none, with io_uring).
4. **The kernel's own mechanisms apply by themselves.** LSM labelling, memory-cgroup charging of the
   index (journals 0180 and 0181), and idmapped mounts are enforced by
   the kernel on the module's code paths; in FUSE each becomes the daemon's work.

## Alternatives considered

- **FUSE with passthrough and io_uring.** Rejected for the reasons above. Its advantages are real
  and stated in `docs/when-not-to-use.md`: a defect kills a process instead of the host; no root, no
  module signing, no DKMS; runs in unprivileged containers and on other systems.
- **A user-space index kept by inotify over an unchanged tree.** Built and measured as the
  alternative in journal 0094. Its queries ran as root over a database only its owner could read,
  not per result in the caller's context, and the kernel's event queue overflowed twice while it
  followed about 180 000 changes.

## What would make this decision wrong

A measured case. Roadmap item E10 builds a minimal FUSE passthrough layer over the same lower, with
the same attributes kept in a user-space index, and runs the project's benchmark workloads on both
on the dedicated host: metadata operations, reads and writes, and a query with per-result
permission checks for several users. If FUSE comes within a small margin on these and the
permission model can be met without a privileged daemon, this ADR is to be revisited. Until then
the checklist row says *partly* with these reasons, not *done*.

## Consequences

- The FUSE row of `docs/adding-new-filesystems-checklist.md` cites this ADR; the status answer of
  the site does too.
- ADR-0001 gets a dated note pointing here.
- No claim of a performance advantage over FUSE is made until E10 has run.
