# Supported kernels and compatibility policy

Date: 2026-10-13. Status: **accepted** by the maintainer on 2026-10-13 (security roadmap S6,
journal [0080](history/0080-compatibility-policy.md)). It states what is true today and the rules
for what changes. It gathers what [spec-m2](spec-m2.md) §10, [spec-query-v2](spec-query-v2.md),
the README and [distribution-strategy](distribution-strategy.md) §6 already say. Where a rule
needs code that does not exist yet, the rule says so.

The one-page summary of the matrix and the known limitations is [matrix-and-limits.md](matrix-and-limits.md)
(journal 0282); this page keeps the rules.

There are three interfaces, each with its own version and its own rule.

## 1. Kernels

**Today.** Three series, x86-64: Debian 13's 6.12 builds, Debian's 7.3.3 (journal
[0277](history/0277-kernels-6-12-115-and-7-3-supported.md)) and 7.3.4 (journal
[0287](history/0287-debian-7-3-4.md)), Ubuntu 26.04's 7.0 series
`7.0.0-*-generic`, of which `7.0.0-43-generic` was tested (journal
[0281](history/0281-port-ubuntu-7-0.md), [ADR-0036](decisions/0036-ubuntu-abi-series-policy.md)),
and the 7.3 series of Arch Linux (`7.3.*-arch1-*`, tested on `7.3.9-arch1-1`), Fedora 45
(`7.3.*-*.fc45.x86_64`, tested on `7.3.9-300.fc45.x86_64`) and openSUSE Tumbleweed
(`7.3.*-*-default`, tested on `7.3.10-1-default` since journal
[0383](history/0383-tumbleweed-7-3-10.md), on `7.3.8-1-default` before) (journal
[0360](history/0360-matrix-arch-fedora-tumbleweed.md),
[ADR-0060](decisions/0060-rolling-distributions-7-3-series.md)).
On 7.0 and 7.3 only the layer module (`layer/`) builds and is tested; the M1 read-only module
(`kernel/`) stays 6.12-only.

| Kernel | Functional suite | KASAN, UBSAN, lockdep | fstests `quick` |
| --- | --- | --- | --- |
| Debian 6.12.111+deb13-amd64 | yes, every pull request | no (distribution kernel) | yes, three lower filesystems, by hand |
| Debian 6.12.113+deb13-amd64 | yes, every pull request (first passed in PR 148) | no (distribution kernel) | yes, three lower filesystems, on the dedicated host (journal 0206) |
| Debian 6.12.115+deb13.1-amd64 | yes, every pull request (job added in journal 0277) | no (distribution kernel) | yes, three lower filesystems, on the dedicated host (journal 0272; btrfs with `exclude-quick-btrfs.txt`, journal 0277) |
| Debian 6.12.122+deb13-amd64 | yes, every pull request (job added in journal 0369) | no (distribution kernel); upstream 6.12.122 under KASAN once, by hand (journal 0369) | yes, three lower filesystems, on the dedicated host (journal 0369) |
| Debian 7.3.3+deb14-amd64 (layer module only) | yes, every pull request (job added in journal 0277) | no (distribution kernel) | the upstream 7.3.3 build below stands for it (journal 0275) |
| Debian 7.3.4+deb14-amd64 (layer module only) | yes, every pull request (job added in journal 0287) | no (distribution kernel) | the upstream 7.3.4 build below stands for it (journal 0287) |
| Upstream 6.12.116, `vm/kasan.config` | yes, every pull request that touches `layer/` or `vm/` | yes | no |
| Upstream 7.3.3, `vm/kasan.config` | yes, every pull request that touches `layer/` or `vm/` (job added in journal 0277) | yes | yes, three lower filesystems, built with `vm/fstests.config` (journal 0275) |
| Upstream 7.3.4, `vm/kasan.config` | yes, every pull request that touches `layer/` or `vm/` (job added in journal 0287) | yes | yes, three lower filesystems, built with `vm/fstests.config` (journal 0287) |
| Ubuntu 26.04 `7.0.0-*-generic` series (layer module only; ADR-0036) | `7.0.0-43-generic`, every pull request (job added in journal 0281) | no (distribution kernel) | `7.0.0-43-generic`, three lower filesystems, Ubuntu's own build (journal 0281; `generic/798` excluded) |
| Upstream 7.0.14, `vm/kasan.config` | yes, every pull request that touches `layer/` or `vm/` (job added in journal 0281) | yes | no |
| Arch Linux `7.3.*-arch1-*` series (layer module only; ADR-0060) | `7.3.9-arch1-1`, every pull request (job added in journal 0360) | no (distribution kernel; the upstream 7.3 legs stand for it, ADR-0049 item 2) | `7.3.9-arch1-1`, three lower filesystems, Arch's own build (journal 0360) |
| Fedora 45 `7.3.*-*.fc45.x86_64` series (layer module only; ADR-0060) | `7.3.9-300.fc45.x86_64`, every pull request (job added in journal 0360) | no (distribution kernel; the upstream 7.3 legs stand for it, ADR-0049 item 2) | `7.3.9-300.fc45.x86_64`, three lower filesystems, Fedora's own build (journal 0360) |
| openSUSE Tumbleweed `7.3.*-*-default` series (layer module only; ADR-0060) | `7.3.10-1-default`, every pull request (job added in journal 0360, on 7.3.8-1; 7.3.10-1 since journal 0383) | no (distribution kernel; the upstream 7.3 legs stand for it, ADR-0049 item 2) | `7.3.8-1-default`, three lower filesystems, openSUSE's own build (journal 0360) |
| Anything else | no | no | no |

**Rules.**

1. A kernel is **supported** when the full suite (`make vm-test`) and the KASAN job pass on it in
   CI for every change to `layer/`. Everything else is unsupported, including other 6.12
   builds: the module uses in-kernel interfaces that change between versions without notice.
   *Note, 2026-11-10 ([ADR-0036](decisions/0036-ubuntu-abi-series-policy.md), journal
   [0281](history/0281-port-ubuntu-7-0.md)):* for Ubuntu kernels a whole ABI series is
   supported. `scripts/supported-kernels` lists `7.0.0-*-generic`, where `*` is one or more
   digits, and `make install`, `moobfs mount` and DKMS accept any release of it. The suite ran on
   one release, `7.0.0-43-generic`, which the documents name. A weekly job
   (`.github/workflows/ubuntu-drift.yml`) builds the layer against the newest Ubuntu 26.04
   kernel, and moving the native job to a newer ABI reruns rule 3's evidence. Debian entries stay
   exact releases.
   *Note, 2026-12-19 ([ADR-0060](decisions/0060-rolling-distributions-7-3-series.md), journal
   [0360](history/0360-matrix-arch-fedora-tumbleweed.md)):* series entries are no longer
   Ubuntu's alone. The 7.3 kernels of Arch Linux, Fedora 45 and openSUSE Tumbleweed are listed as
   `7.3.*-arch1-*`, `7.3.*-*.fc45.x86_64` and `7.3.*-*-default`; an entry may hold several `*`,
   each one or more digits. The suite ran on one release of each, which the documents name, and
   `.github/workflows/distro-drift.yml` builds weekly against each distribution's newest kernel
   and fails when it leaves its entry, as on the move to 7.4.
   *Note, 2026-12-12 (journal 0326):* a second weekly job (`.github/workflows/mainline-canary.yml`,
   `vm/mainline-canary.sh`) builds the layer against the newest mainline tag, a release or an
   -rc. It is a warning, not support: `layer/moobl_compat.h` takes any release from 7.3 on through
   the 7.3 branch, so the job tells whether the next release still builds before a distribution
   ships it.
2. The module refuses to build against a kernel outside the list instead of building with
   warnings. (Not implemented: today the build does not check the version.)
   *Note, 2026-10-25 (journal 0197):* `make install` now refuses a kernel that is not in
   `scripts/supported-kernels` unless `MOOB_ALLOW_UNSUPPORTED=1`; `make layer` itself still does
   not check. A Debian 13 system installed from the 2026-10-21 cloud image runs
   `6.12.113+deb13-amd64`, which is outside the list (issue 142).
   *Note, 2026-11-09 (journal [0277](history/0277-kernels-6-12-115-and-7-3-supported.md)):*
   the maintainer amended this rule; the refusal is split by tool. `make install`
   (`scripts/install.sh`, unless `MOOB_ALLOW_UNSUPPORTED=1`) and DKMS (`BUILD_EXCLUSIVE_KERNEL`,
   generated from `scripts/supported-kernels`) refuse every release outside the list. `make layer`
   refuses by API series only, through the `#error` of `layer/moobl_compat.h`: releases from 6.13
   up to before 7.3 do not build. A refusal by exact release in `make layer` would break the
   builds that compile the module against kernels deliberately not on the list (the upstream
   KASAN kernels 6.12.116 and 7.3.3, the KCSAN and coverage kernel 6.12.116, the static-analysis
   headers, the compile
   probes of journal 0272), about ten builds.
   *Note, 2026-11-10 (journal [0281](history/0281-port-ubuntu-7-0.md)):* the `#error` window of
   `layer/moobl_compat.h` is now 6.13 up to before 7.0, plus 7.1 and 7.2. 7.0 and 7.3 build. The
   list refusal of `make install` and DKMS reads the series entry of ADR-0036.
   *Note, 2026-12-13 (journal [0338](history/0338-e9-linux-7-4.md)):* 7.4 builds too (checked
   against v7.4-rc6); it is not on the list, so `make install` and DKMS refuse it, and it is not
   supported until rule 1's evidence exists for it.
3. A kernel is added by a pull request that adds it to CI and records one fstests `quick` run per
   lower filesystem. It is removed when its upstream series ends or when keeping it needs code the
   maintainer does not want to carry; removal is announced in the changelog one release ahead.
   *Note, 2026-10-26 (journal 0203):* the full suite passes on Debian 6.12.113 in CI (first in
   PR 148); the three fstests `quick` runs are still pending. It is not in
   `scripts/supported-kernels` and is not yet supported.
   *Note, 2026-10-27 (journal 0206):* the three runs passed (631 tests each, 0 failures, with the
   exclusion list), and 6.12.113 was added to `scripts/supported-kernels`. A fresh Debian 13
   install from the 2026-10-21 cloud image is now accepted by `make install` as it is.
   *Note, 2026-11-09 (journal [0277](history/0277-kernels-6-12-115-and-7-3-supported.md)):* two
   releases were added. Debian's `6.12.115+deb13.1-amd64` (trixie-security, which an updating
   Debian 13 host installs by itself): the full suite passed on it and fstests `quick` passed on
   ext4 and XFS (631 tests each); on btrfs only `generic/301` failed, a threshold fstests skips for
   btrfs but applies over the layer (journal 0272), and the maintainer decided to exclude it on
   btrfs in `quick` as it already was in `auto` (`vm/fstests/exclude-quick-btrfs.txt`).
   The rerun on btrfs with that list (2026-11-09, 06:49–08:55 BRT) passed all 630 tests.
   Debian's `7.3.3+deb14-amd64`, by the
   maintainer's decision after the port of ADR-0034 (journal 0275): the full suite passed on it
   (layer module only; the M1 module stays 6.12-only), the full suite passed under KASAN, UBSAN and
   lockdep on upstream 7.3.3, and fstests `quick` passed on the three lowers (631 each) over
   upstream 7.3.3 built with `vm/fstests.config`, not over Debian's build of the same release. Both
   have native CI jobs, and upstream 7.3.3 has its own leg of the KASAN workflow; their first runs
   on GitHub are the pull request of this batch.
   *Note, 2026-11-10 (journal [0281](history/0281-port-ubuntu-7-0.md)):* Ubuntu 26.04's 7.0
   series was added as `7.0.0-*-generic` (ADR-0036), by the maintainer's decision under ADR-0034
   point 3. The evidence is on the release `7.0.0-43-generic` (Ubuntu `7.0.0-43.43`, upstream
   base 7.0.14): the full suite passed on it (layer module only), the full suite passed under
   KASAN, UBSAN and lockdep on upstream 7.0.14 with `vm/kasan.config`, and fstests `quick`
   passed on the three lowers over Ubuntu's own build (`vm/fstests-ubuntu.sh`). It has a native
   CI job, a third leg of the KASAN workflow and the weekly drift build.
   *Note, 2026-11-12 (journal [0287](history/0287-debian-7-3-4.md)):* Debian's
   `7.3.4+deb14-amd64`, which replaced 7.3.3 in sid that day, was added by the maintainer's
   decision, with the evidence 7.3.3 had: the full suite passed on it (layer module only), the
   full suite passed under KASAN, UBSAN and lockdep on upstream 7.3.4, and fstests `quick` passed
   on the three lowers over upstream 7.3.4 built with `vm/fstests.config` (630, 629 and 630 tests
   with today's exclusions). It has a native CI job and a fourth leg of the KASAN workflow. 7.3.3
   stays; its removal in the release after the next one is announced in the changelog.
   *Note, 2026-12-23 (journal [0369](history/0369-debian-6-12-122-prepared.md)):* Debian's
   `6.12.122+deb13-amd64` (trixie-security since 2026-12-16, what an updating Debian 13 host
   installs by itself) was added after the tag `v0.8.0-experimental`, by the maintainer's decision
   of 2026-12-22 (journal 0366): the full suite passed on it, fstests `quick` passed on the three
   lowers over Debian's own build, and the full suite passed under KASAN, UBSAN and lockdep on
   upstream 6.12.122, run by hand; the KASAN workflow's 6.12 leg stays on 6.12.116. It has a
   native CI job, not a required check. The default kernel of `make vm-test` stays 6.12.111.
4. Lower filesystems: ext4, btrfs and XFS, on a local block device. A network or FUSE filesystem
   as the lower is unsupported.
   *Note, 2026-10-29 (journal 0234):* one reason is now part of the rule. Since journal 0216
   (GHSA-756j-cgwq-gvwm) domain and file records keep the lower inode's `i_generation` and are
   rebuilt or dropped when it differs, which detects an inode number reused after a removal
   behind the layer. A supported lower must therefore give each new inode a generation: ext4
   (random), XFS (random on v5 without `ikeep`, otherwise bumped on free) and btrfs (the creating
   transaction) do in Linux 6.12.112. The NFS client leaves it 0 for every inode, and FUSE takes
   the server's value, 0 in libfuse unless the filesystem fills it; over them a reused number is
   not detected. On ext4 without `metadata_csum` (not the `mke2fs` default) the owner of an inode
   can set its generation with `EXT4_IOC_SETVERSION` directly on the lower, which can make stale
   records current again; [when-not-to-use.md](when-not-to-use.md) §3 gives the details.
5. Architecture: x86-64 only until another one runs the same two jobs.

## 2. Attribute encoding (what is on disk)

**Today.** The only persistent format is the `user.moob.*` encoding, version 1, declared by
`user.moob.format` on the lower root (absent means version 1). The module refuses to mount a tree
that declares a version it does not know.

**Rules.**

1. A tree written by a released version stays readable by every later version. Data is never the
   price of an upgrade.
2. A change that old modules would misread needs a new format number, a specification, tests of
   invalid inputs, an offline migration tool, and an ADR (this is already in `AGENTS.md`).
3. Adding a type or relaxing a limit is such a change. Tightening a limit is not allowed for
   values an earlier version accepted.

## 3. Ioctl interface (UAPI)

**Today.** `MOOB_UAPI_VERSION` 1 (`GET_INFO`, `QUERY`), `MOOB_QUERY2_VERSION` 2 (`QUERY2`,
`QUERY2_BATCH`) and, since 2026-12-03, `MOOB_QUERY3_VERSION` 3 (`QUERY3`, projection; ADR-0047,
`docs/spec-query-v2.md` §4.6), all experimental: the README says they may change with no promise.
A module without `QUERY3` refuses it with `ENOTTY`, and a request with a version it does not know
with `EINVAL`. Since 2026-12-20 (roadmap E14, ADR-0054, `docs/spec-query-v2.md` §4.7, journal
0354), a request flag `MOOB_QUERY2_F_SCOPED` (bit 0 of `flags`, a field checked for zero until
then; `base.flags` in `QUERY3`) lets `QUERY2`, `QUERY2_BATCH` and `QUERY3` run on a directory
below the domain directory; `GET_INFO` sets `MOOB_FLAG_QUERY_SCOPED` (0x80) when the module
serves it. No structure, size, offset, command number or version number changed, and unflagged
requests mean what they meant. A module older than E14 refuses the flag: `ENOTTY` on a directory
below the domain (as any query there), `EINVAL` on the domain directory (a non-zero reserved
field). Clients tell the two apart by `GET_INFO`, not by the error. On the branch of ADR-0063
feature 1 (journal 0393, 2026-12-29; not on `main` yet), a request flag `MOOB_QUERY2_F_REPORT`
(bit 1 of `flags`) asks the reply to say, in `out_flags` (the field `reserved[0]` of `struct
moob_query2`, renamed; `reserved` keeps three elements), whether the domain holds files no answer
evaluated (`MOOB_QUERY2_OUT_UNEVALUATED`, `docs/spec-query-v2.md` §4.8); `GET_INFO` sets
`MOOB_FLAG_QUERY_REPORT` (0x100). Size, offsets, command numbers and versions are unchanged;
`out_flags` is ignored in a request and written by every reply (since 2026-12-30, review
finding F3; it had to be zero before), so a reply may be reused for the next page; an
unflagged request gets the same answer and an `out_flags` of 0. A scoped caller that may not
list the domain directory gets `MOOB_QUERY2_OUT_UNREPORTED` with `MOOB_QUERY2_OUT_UNEVALUATED`,
"not known" (review finding F2). A module older than it refuses the flag with `EINVAL`. Source code that named
`reserved[3]` of `struct moob_query2` no longer compiles. Every
request carries its version; an unknown version or a reserved field that is not zero returns
`EINVAL`; an unknown command returns `ENOTTY`. `GET_INFO` reports the versions and a capability
mask.

**Rules, from the first release that is not marked experimental.**

1. A structure, command number or meaning that shipped does not change. New behaviour is a new
   command, a new version number in the request, or a bit in a field that was reserved and
   checked for zero.
2. Clients discover features from `GET_INFO` (versions, capabilities, flags), never from the
   module or kernel version.
3. A command is removed only after one release in which it is documented as deprecated and
   `GET_INFO` says so.
4. Until that first release, the interface may change in any release; every change is listed in
   the changelog under its own heading, and the version number in the request changes when a
   request that used to be valid changes meaning.

**Experimental limit decision, 2026-10-23 (ADR-0019).** A valid `QUERY2`
or `QUERY2_BATCH` request may now fail with `EDQUOT` (unprivileged build
admission), `E2BIG` (scan work) or `ETIMEDOUT` (cooperative build deadline;
ten seconds of the builder's CPU time or 120 s elapsed since ADR-0031, accepted,
which only admits builds the elapsed deadline refused).
Since ADR-0043 (2026-11-18, accepted, journal 0310), a build whose allowance
ran out on rescans of renamed directories or on another attempt returns
`EAGAIN` instead of `E2BIG`; `E2BIG` is left to a build that reached the
allowance in its first walk.
Successful request and cursor meanings, structure layouts and command
numbers do not change, so the request versions stay 2. This is a new
resource-availability failure, not a new interpretation of a successful
request. It is nevertheless a compatibility cost for callers that assumed
every otherwise valid domain could be indexed; the changelog and query
specification state it explicitly. No disk format changes.

**Stage-3 review fixes, 2026-11-19 (journal 0312).** With domains on, `GET_INFO` sets
`MOOB_FLAG_PATHS_STALE` only for `CAP_SYS_ADMIN`; others always see it clear (with
`domain_depth=0` it is unchanged). A `QUERY2` result whose cached name is not under the queried
domain, as inside a rename's window, carries `MOOB_RES_PATH_UNKNOWN` and no path. Under a
labelling LSM, a checked result also needs `getxattr` permission on each attribute the query
reads, so a policy that grants read without `getattr` gets fewer results than before. The
module parameters `domain_records` and `selfcheck_counts` are root-only. Layouts, command
numbers and request versions do not change. No disk format changes.

**Reserved byte of the query term, 2026-10-28 (ADR-0026).** The implicit tail padding byte of
`struct moob_query_term` became `pad[3]`, checked for zero (`EINVAL`). Layouts, command numbers
and request versions do not change; a request that left a nonzero byte there, valid before, is
refused. No disk format changes.

## 4. Mount options and tools

Mount options follow the UAPI rule: an option that shipped keeps its meaning; an unknown option
refuses the mount. The command-line tools (`moobfs-attr`, `moobfs-check`, `moobfs-index`) keep
their exit statuses and the tab-separated output that scripts read; human-readable text may change.

## 5. Releases

Versions are `MAJOR.MINOR.PATCH`, with `-experimental` while §3 rule 4 applies. A fix for a
defect that affects security or durability gets a patch release of the latest version, and an
advisory when it is a vulnerability under `SECURITY.md`; older versions are not patched.

**From the first stage-3 tag ([ADR-0049](decisions/0049-stage-3-criteria-defined.md) item 6).**
The latest stage-3 tag and `main` are supported. A security fix lands on `main` and comes out as
a new tag, with no backports and no maintenance branches; an older tag is not supported once a
newer one exists.

## Open points

- Rule 1.2 (refusing to build against an unlisted kernel) needs a build-time check, which is a
  code change not made yet.
  *Note, 2026-10-28 (journal 0221):* one interface is now checked at build time:
  `layer/main.c` asserts the signature of `backing_file_open()` that the supported kernels have
  (the user file, from the 6.12 stable backport of the backing-file LSM hooks; the v6.12 tag
  takes the user path) and fails with a message naming this page. It checks the type, not the
  version, so it is not the general refusal rule 1.2 asks for.
  *Note, 2026-11-09 (journal [0277](history/0277-kernels-6-12-115-and-7-3-supported.md)):*
  closed by the amendment of rule 2 noted there: `make install` and DKMS refuse by exact release,
  `make layer` by API series (`layer/moobl_compat.h`).
- Decided on 2026-10-13, later the same day: instead of a patch release of `v0.2.0-experimental`,
  a new pre-release `v0.3.0-experimental` carries every fix (journal 0087).
- 2026-10-19: `v0.4.0-experimental` carries the fixes made since, F2 (ADR-0016) and F4 among them
  (journal 0135).
- 2026-10-20: `v0.4.1-experimental` fixes the query slowdown of `v0.4.0-experimental` (journal 0139) and
  adds the tests of journals 0140 and 0141 (journal 0142).
- 2026-10-28: `v0.5.0-experimental` carries the fixes of F13 to F17 and of review rounds 0144 and
  0155. A minor version: the reserved byte of a query term must be zero (ADR-0026) and two lookup
  errnos changed (`EREMOTE`, `ESTALE`); sizes, offsets, command numbers and the on-disk
  conventions did not (journal 0226).
- Decided on 2026-11-11 (journal 0284): the next tag is `v0.6.0-experimental`, cut when stage 2
  is declared. A minor version, not `v0.5.1`, although the UAPI header changed only in comments
  and the on-disk conventions did not: the rule of journal 0142 says when a patch is enough for
  compatibility, while the versions since `v0.5.0-experimental` add functionality, the ports to
  Linux 7.3 (ADR-0034) and to Ubuntu's 7.0 series (ADR-0036) and the workspace commands of the
  `moobfs` CLI (ADR-0035), which is what a minor version marks.
- 2026-11-15: `v0.6.0-experimental`, the first tag of stage 2 (ADR-0039, journal 0297). The UAPI
  header changed only in comments and the on-disk conventions did not; the module version is
  `0.6.0`.
- 2026-11-17: `v0.6.1-experimental`, decided that day (journal 0300). A patch version: since
  `v0.6.0-experimental` the kernel changed only by the fix of GHSA-w7w8-m49c-vrvr (ADR-0040), the
  rest is tests and documents, and the UAPI header and the on-disk conventions did not change; the
  module version is `0.6.1`.
- 2026-11-17: `v0.6.2-experimental`, decided that day (journal 0301). A patch version: the kernel
  code is that of `v0.6.1-experimental` except the module version; the release adds the packaging
  text and the scripts of the apt repository (ADR-0041), so that its packages, the first
  published, do not say they are unpublished. The UAPI header and the on-disk conventions did not
  change; the module version is `0.6.2`.
- 2026-12-18: `v0.7.0-experimental`, prepared that day (journal 0351). A minor version: the
  maintainer had named the tag `v0.6.3-experimental` on 2026-12-13 (journal 0334) and changed it
  to `0.7.0` on 2026-12-18, by journal 0284's rule, because of the addition below. It carries the fix batch of journal 0334 (GHSA-vv68-5wvq-3c3q,
  GHSA-hprj-f5m6-vr5j) and every change on `main` since `v0.6.2-experimental`. Since that tag the
  UAPI header gained `MOOB_IOC_QUERY3` and its structures (ADR-0047, journal 0318), an addition
  that leaves the earlier commands' sizes, offsets and numbers unchanged; the on-disk conventions
  did not change; the module version is `0.7.0`.
- 2026-12-25: `v0.8.0-experimental`, prepared on 2026-12-21 (journal 0365), the first stage-3 tag
  (ADR-0049), named by the maintainer on 2026-12-21 (journal 0363). A minor version by journal
  0284's rule: since `v0.7.0-experimental` the UAPI header gained the request flag
  `MOOB_QUERY2_F_SCOPED` of `QUERY2`, `QUERY2_BATCH` and `QUERY3` and the feature bit
  `MOOB_FLAG_QUERY_SCOPED` (ADR-0054, journal 0354), an addition that leaves the earlier
  commands' sizes, offsets and numbers unchanged and a request without the flag answered as
  before; the on-disk conventions did not change; the module version is `0.8.0`. From this tag
  the support rule above applies.
