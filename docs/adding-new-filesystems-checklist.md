# "Adding New Filesystems": expectations and MoobFS evidence

Status: in force under [ADR-0050](decisions/0050-requirements-and-contracts.md) (accepted 2026-12-12). MoobFS has no plan to go upstream; the kernel page is used as an outside acceptance
list. Each row is an expectation the page states, read on 2026-12-12 at
<https://docs.kernel.org/filesystems/adding-new-filesystems.html> (sidebar version 7.4.0-rc6;
source `Documentation/filesystems/adding-new-filesystems.rst`). Expectations of the upstream
submission process itself are listed last and marked "not applicable while out of tree".

Verdicts: **met** (evidence cited), **partly** (evidence and the gap), **gap**, **n/a**.

## Do you need a new in-kernel filesystem?

| Expectation (page wording, abridged) | Verdict | MoobFS evidence or gap |
| --- | --- | --- |
| Consider alternatives first; improving an existing filesystem is generally preferred | partly | MoobFS stacks on ext4, btrfs and XFS instead of replacing them (ADR-0007). No written comparison with extending overlayfs or an existing filesystem's xattr support |
| A FUSE implementation may fit a niche user base better; if kernel-level performance, reliability or integration is needed, explain who the users are, the use case, and why FUSE is not sufficient | partly | FUSE was discarded by the maintainer as a project rule (ADR-0001, AGENTS.md); [ADR-0052](decisions/0052-why-not-fuse.md) gives the technical grounds: permission decisions with the caller's full credentials, no privileged daemon acting for others, a metadata workload that FUSE passthrough does not cover, and the kernel's own mechanisms (LSM, memcg, idmapped mounts). `docs/when-not-to-use.md` §1 says no FUSE system has been benchmarked against MoobFS, and that native code is "a trade-off, not a merit in itself". The measured argument is roadmap item E10 |

## Technical requirements

| Expectation | Verdict | MoobFS evidence or gap |
| --- | --- | --- |
| Use current kernel interfaces; do not use interfaces listed in `Documentation/process/deprecated.rst` | partly | `make checkpatch` on every kernel correction (AGENTS.md); `layer/moobl_compat.h` and the weekly mainline build canary (journal 0326) track new kernels. No check runs against `deprecated.rst` itself |
| Folios rather than raw page operations; iomap rather than buffer heads | n/a | The layer keeps no data in its own page cache: its `address_space_operations` has only `direct_IO`, and mmap is delegated to the lower file (`layer/main.c`). Block mapping is the lower's |
| Block filesystems explain why iomap is infeasible; network filesystems consider netfs | n/a | Neither: a stacked filesystem over a local lower |
| A `mkfs` tool is expected | n/a for the layer, met for M1 | The layer mounts over an existing directory with `lower=`; there is nothing to format. The read-only image module (M1) has `mkfs.moobfs` (`tools/mkfs.c`, `man/mkfs.moobfs.8`) |
| A `fsck` tool is strongly recommended | partly | The layer's state is the lower's xattrs: `moobfs-check` reports malformed attributes, homogeneity exclusions and duplicate identities but does not repair; repair of the lower is its own `fsck`. M1 has `fsck.moobfs` (check only) |
| Testable in a meaningful way; fstests highly recommended; at minimum a credible, documented way to test and detect regressions | met | `docs/testing.md` (every marker, what it proves and does not); the VM suite on every PR, KASAN/lockdep, syzkaller; fstests ported to the layer (`vm/fstests/README.md`, `moobfs_layer.patch`) |
| Include a summary of which tests pass, fail or are not applicable | partly | `vm/fstests/README.md` gives passed, not run and failed counts per lower for `quick` (6.12.111) and the per-test results files, with a verdict per failure. Per-kernel results for the other kernels of the matrix, and a known-failures list per kernel (journal 0326), are not kept |
| A documentation file describing the filesystem: on-disk format, mount options, notable design decisions | met (outside `Documentation/`) | `docs/spec-m2.md` (format and encoding), `docs/spec-query-v2.md`, `docs/operations.md` and `man/` (mount options, tools), ADRs. There is no single `Documentation/filesystems/`-style file |

## Community and maintainership

| Expectation | Verdict | MoobFS evidence or gap |
| --- | --- | --- |
| A MAINTAINERS-style entry with at least one maintainer, a mailing list and a git tree | partly | `GOVERNANCE.md` names the maintainer-led project and its contact; the git tree is the GitHub repository. No mailing list |
| Two or more maintainers strongly preferred | gap | One maintainer (`GOVERNANCE.md`, "the project has a single maintainer") |
| Demonstrated commitment and track record | partly | Public journals since 2026-10-10 (`docs/history/`); no prior kernel maintenance record is stated |
| Sustained (organizational) backing | not assessed | Out of scope of this checklist; for the maintainer |
| Respond to bug reports, review feedback and VFS changes | partly | `SECURITY.md` response targets (acknowledge within 7 days, assessment within 30); kernel ports recorded per release (`docs/compatibility.md`); the mainline canary warns of breakage |
| Describe who the users are and the scale of the user base | partly | `docs/client-contract.md` (what fits), `docs/when-not-to-use.md`; one real client and one adapter (client-contract §9); scale above 60 000 files on one mount is not validated (ADR-0049 item 8) |
| Maintain out of tree for a period before requesting a merge | met | The project is out of tree by design and has no merge plan |

## Ongoing obligations

| Expectation | Verdict | MoobFS evidence or gap |
| --- | --- | --- |
| Adapt to VFS infrastructure changes (folios, iomap, mount API) | partly | The layer uses the mount API (`fs_context` in `layer/main.c`); ports per kernel series (`docs/compatibility.md`), the mainline canary |
| Keep test results current as suites evolve | partly | The VM suite runs on every PR; fstests results are from 6.12.111/6.12.113 runs and are not rerun per release |
| Handle security issues and regressions promptly, including reports from bots and fuzzers | met | `SECURITY.md`; nightly syzkaller rounds (ADR-0051); regression test and negative round per kernel correction (AGENTS.md) |
| Handle corrupted input without corrupting memory, hanging or crashing | partly | For the layer the corrupted input is the lower's xattrs: `HOSTILE_LOWER_PASS` (REQ-LOWER-001). A crafted disk image of the lower is the lower filesystem's own concern and is not tested (`docs/testing.md`); M1 images have `fuzz_image` |
| Engage with the wider filesystem community; do not develop in isolation | gap | No linux-fsdevel participation; `docs/seo-geo-plan.md` limits it to concrete technical questions |

## Submission process (not applicable while out of tree)

| Expectation | Note for MoobFS |
| --- | --- |
| Patches to linux-fsdevel, VFS maintainers in CC | Not applicable |
| A series split by topic, no single large patch | Not applicable; the project's commits are small but not shaped as an upstream series |
| Filesystem-specific ioctls in their own patches with dedicated justification; interfaces beyond the common ones get extra scrutiny | Each ioctl has an ABI-style entry (`docs/abi/testing/`) and the ADR or specification that introduced it. Five filesystem-specific ioctls exist; ADR-0026 notes the magic `'M'` would change if MoobFS were proposed upstream |
| Mark the filesystem experimental in Kconfig help for the first releases | Releases are tagged `-experimental` and the README says so |
