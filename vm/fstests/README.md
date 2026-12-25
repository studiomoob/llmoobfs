# fstests over the layer

Security roadmap S2 (journals [0075](../../docs/history/0075-s2-fstests-first-run.md) and
[0077](../../docs/history/0077-s2-fstests-btrfs-xfs.md)).
`vm/fstests-local.sh` runs [fstests](https://git.kernel.org/pub/scm/fs/xfs/xfstests-dev.git) over
the layer in a virtme-ng guest of the host's running kernel, so that a crash stays in the guest.

## How

1. On a Debian host with KVM, as in `vm/kasan-local.sh`: the build dependencies of fstests
   (`automake libtool libtool-bin gawk indent libacl1-dev libaio-dev libattr1-dev libcap-dev
   libgdbm-dev liburing-dev pkgconf uuid-dev uuid-runtime xfslibs-dev attr acl bc dbench dump quota
   psmisc fio`; without `pkgconf`, configure fails with "possibly undefined macro: AC_DEFINE",
   issue #195, journal 0306), `busybox-static` for `vng -r`, and the headers of the running kernel.
2. `git clone --depth 1 --branch v2026.09.22
   https://git.kernel.org/pub/scm/fs/xfs/xfstests-dev.git ~/fstests && make -C ~/fstests -j8`
3. From the repository root: `sh vm/fstests-local.sh ~/fstests ext4 -g quick` (lower filesystem,
   then any arguments of `./check`). Console in `build/fstests/console-ext4.log`, fstests' own
   results in `build/fstests/tree/results/`. `MOOB_KVER=<release>` boots another installed
   kernel in the guest (image in `/boot`, modules and headers under `/lib/modules`) instead of
   the running one, and the layer is built against its headers (journal 0206).
   Use it with a kernel of the matrix (`docs/matrix-and-limits.md`) when the host runs a newer
   one: from Debian `6.12.117` on, the kernel warns once per module load in an Intel KVM guest
   (`CPA detected W^X violation`, `arch/x86/mm/pat/set_memory.c`, from the ITS thunks of
   `apply_retpolines`), fstests' loop and device-mapper tests load modules, and the console then
   ends in `MOOBFS_FSTESTS_KERNEL_DIAGNOSTIC` with no fault of the layer (reproduced without the
   layer; issue #195, journal 0306).

`moobfs_layer.patch` is the whole port: fstests learns the type in the eight places where it
already handles filesystems without a block device (virtiofs, 9p). The "devices" are two names,
`moobtest` and `moobscratch`; each is a layer mounted with `lower=` on a directory of a base
filesystem, with `domain_depth=0`. "mkfs" of the scratch filesystem is fstests' own file removal.
The guest gets the accounts fstests needs written directly into its private `/etc`.

## Result: group `quick`, three lower filesystems

fstests v2026.09.22, Debian kernel 6.12.111, 647 tests per run, no kernel diagnostic in any run.
Per test: [`results-ext4-quick.txt`](results-ext4-quick.txt),
[`results-btrfs-quick.txt`](results-btrfs-quick.txt), [`results-xfs-quick.txt`](results-xfs-quick.txt).

| | ext4 | btrfs | XFS |
| --- | --- | --- | --- |
| module of commit | 81348ee | 7b42ffe | 7b42ffe |
| guest time | 95 min | 118 min | 117 min |
| passed | 178 | 271 | 298 |
| not run | 451 | 360 | 333 |
| failed | 18 | 16 | 16 |

The ext4 run is the first one, before the fixes of journals 0074 and 0076; its two extra failures
(318, 688) pass on btrfs and XFS with the fixed module, and passed on ext4 when run alone after
each fix. The full ext4 run was not repeated.

### The failures

| Tests | What happens | Verdict |
| --- | --- | --- |
| 080, 141, 215, 446 | `xfs_io`'s `mmap` without flags asks for execute permission; the mount refuses it with `EPERM` | By design: the layer is mounted without execution (`SB_I_NOEXEC`). `mmap -rw` works |
| 099, 126, 452 | the test runs a file that lives on the filesystem | By design, same reason |
| 633, 696, 697 | `mknodat` fails with `EPERM` inside a larger test | By design: no device nodes or FIFOs through the layer |
| 503 (ext4, XFS) | mounts with `-o dax`, which the layer refuses as an unknown option, and does not skip | Does not apply. Skipped on btrfs, which has no collapse-range |
| 732 | mounts the same "export" twice and renames between the two mounts | Does not apply: two layers over one lower directory is outside the contract (ADR-0007) |
| 169, 420 | `FS_IOC_FSGETXATTR` returns `ENOTTY` | **Gap, closed** in journal 0079: the file-attribute calls (`lsattr`, `chattr`, `xfs_io lsattr`) are passed to the lower. Pass now |
| 003, 120 | `noatime`, `relatime`, `strictatime` on the layer's mount have no effect | **Limitation, by decision** (journal 0079): access times follow the lower's mount options. To be excluded |
| 674 (btrfs) | after a dedupe and a remount of the layer, free space has not grown | **Defect, fixed** in journal 0078: the dedupe is done, but `syncfs` and the unmount of the layer did not sync the lower, so btrfs had not committed. Passes now |
| 424 | `statx` did not report append-only, immutable, compressed, no-dump | Seen once 169 and 420 could run. **Closed** in journal 0079; passes now |
| 079 | one sub-test creates a device node | By design. It was skipped before journal 0079 for the missing `chattr` |
| 318 | an ACL read back right after it was changed was the earlier one, until a remount | **Defect, fixed** in journal 0076 (the VFS kept a copy the layer never dropped); passes now |
| 688 | `fallocate` by an ordinary user on a file with capabilities failed with `EPERM` | **Defect, fixed** in journal 0074; passes now |

`generic/215` also printed "No space left on device" for a 2 MiB write in the full ext4 run and
not when run alone; the cause was not found, and it did not happen on btrfs or XFS.

The same 15 tests fail on the three lowers (003, 080, 099, 120, 126, 141, 169, 215, 420, 446, 452,
633, 696, 697, 732); 503 and 674 depend on the lower as noted.

### Why tests do not run

On ext4, 451: most are features the lower ext4 or a stacked filesystem does not have, skipped by
fstests itself: reflink and dedupe (159), a block device under the filesystem (103:
device-mapper targets, a sized `mkfs`), encryption (23), quotas (23), the exchange-range call
(18), shutdown (15), swap files (13), fs-verity (10).

On btrfs and XFS no test is skipped for reflink or dedupe: 110 tests that do not run on ext4
pass on btrfs, and 120 on XFS. Everything that passes on ext4 passes on XFS. On btrfs, 16 tests
that pass on ext4 are skipped because btrfs has no collapse-range or insert-range and one
`fiemap` option.

A smaller set names what the layer does not offer and a client may meet, on any lower:
`mknod`/`mkfifo` (12), idmapped mounts (5), `O_TMPFILE` (4), NFS export (4), the `chattr` flags,
freezing (2), a maximum ACL count declared to fstests, and everything that needs a block device
or a sized `mkfs` under the filesystem.

## Not done

A run of fstests under the KASAN kernel and `make vm-test` integration. The standalone
`make fstests-auto` target and the exclusion-list reruns are validated below.

## Exclusion list

[`exclude-quick.txt`](exclude-quick.txt) lists the 17 tests that fail for a reason that is a
property of the layer (by design, a documented limitation, or not applicable), each with its
reason; one of them, `generic/607`, is listed without having been investigated. Passed to `./check` with `-E`, a `quick` run is then expected to end with no failure on
the three lower filesystems.

That run was made on 2026-10-13 (journal 0091), module of commit `db8f75b`, the same host and
guest:

| | ext4 | btrfs | XFS |
| --- | --- | --- | --- |
| ran | 631 | 631 | 631 |
| passed | 186 | 280 | 307 |
| not run | 445 | 351 | 324 |
| failed | 0 | 0 | 0 |

"Passed all 631 tests" on each, no kernel diagnostic.

## Debian 6.12.113 (issue 142, journal 0206)

The run with the exclusion list, repeated on Debian kernel `6.12.113+deb13-amd64` booted by
`MOOB_KVER` in the guest on the dedicated host (the host itself runs 6.12.111), module built from
`ca035c5` against that kernel's headers, fstests v2026.09.22, 2026-10-26:

| | ext4 | btrfs | XFS |
| --- | --- | --- | --- |
| ran | 631 | 631 | 631 |
| passed | 187 | 281 | 308 |
| not run | 444 | 350 | 323 |
| failed | 0 | 0 | 0 |
| wall time, build included | 101 min | 120 min | 121 min |

"Passed all 631 tests" on each, no kernel diagnostic; fstests' `check.log` records the guest's
kernel. Per test: [`results-ext4-quick-6.12.113.txt`](results-ext4-quick-6.12.113.txt),
[`results-btrfs-quick-6.12.113.txt`](results-btrfs-quick-6.12.113.txt),
[`results-xfs-quick-6.12.113.txt`](results-xfs-quick-6.12.113.txt). Each lower passed one test
more than the 6.12.111 run of journal 0091 and skipped one fewer; that run kept no per-test list,
so the test is not identified.

## Debian 6.12.115 and Linux 7.3.3 (journals 0272, 0275, 0277)

Since 2026-11-09 `generic/301` is excluded on btrfs in `quick` too, through
[`exclude-quick-btrfs.txt`](exclude-quick-btrfs.txt) (maintainer's decision, journal 0277): it
was in `exclude-auto-btrfs.txt` for `auto` only, and in `quick` its fragmentation count crosses
fstests' threshold in some runs and not in others, a check fstests itself skips on btrfs. A
`quick` run on btrfs is now
`-g quick -E .../exclude-quick.txt -E .../exclude-quick-btrfs.txt`; `make fstests-auto` adds the
same list on btrfs.

| Kernel | ext4 | btrfs | XFS |
| --- | --- | --- | --- |
| Debian `6.12.115+deb13.1-amd64` (`MOOB_KVER`), 2026-11-08, `exclude-quick.txt` only | 631 passed | 630 passed, `generic/301` failed (1 378 extents; three more runs of it alone: 1 425, 1 072, 1 466) | 631 passed |
| kernel.org 7.3.3 built with `vm/fstests.config` (`MOOB_KDIR`), 2026-11-09, `exclude-quick.txt` only | 631 passed | 631 passed (`generic/301` 1 159 extents) | 631 passed |
| Debian `6.12.115+deb13.1-amd64` (`MOOB_KVER`), 2026-11-09, btrfs only, `exclude-quick.txt` and `exclude-quick-btrfs.txt` | — | 630 passed, 0 failures | — |

## Linux 7.3.4 (journal 0287)

kernel.org 7.3.4 built with `vm/fstests.config` (`MOOB_KDIR`), standing for Debian's
`7.3.4+deb14-amd64` as 7.3.3 did, 2026-11-12, `exclude-quick.txt` (and `exclude-quick-btrfs.txt`
on btrfs), module from `ba32a30`:

| | ext4 | btrfs | XFS |
| --- | --- | --- | --- |
| ran | 630 | 629 | 630 |
| passed | 185 | 278 | 306 |
| not run | 445 | 351 | 324 |
| failed | 0 | 0 | 0 |

"Passed all" on each, no kernel diagnostic.

## Ubuntu 26.04's 7.0.0-43-generic (journal 0281)

`sh vm/fstests-ubuntu.sh ~/fstests <lower>` runs `vm/fstests-local.sh` in an Ubuntu 26.04 container
with `/dev/kvm` and boots Ubuntu's own kernel (`MOOB_KVER=7.0.0-43-generic`), from a host that
runs Debian. Its image carries GNU coreutils, because fstests' expected outputs are GNU's and
Ubuntu 26.04 ships the Rust ones by default. Since 2026-11-11 `generic/798` (cachestat) is in
`exclude-quick.txt`, by the maintainer's decision. Over the layer, `cachestat(2)` reports the
layer inode's page cache, which stays empty, because the data is cached in the lower's backing
file. overlayfs reports the same on its files. Debian's `xfs_io` has no `cachestat`, so the test
had never run before.

| Kernel | ext4 | btrfs | XFS |
| --- | --- | --- | --- |
| Ubuntu `7.0.0-43-generic`, 2026-11-10/11, `exclude-quick.txt` (and `exclude-quick-btrfs.txt` on btrfs), before `generic/798` was excluded | 630 passed, `generic/798` failed | 629 passed, `generic/798` failed | 630 passed, `generic/798` failed |

## Debian 6.12.122 (journal 0369)

Debian's `6.12.122+deb13-amd64` from trixie-security's snapshot of `20261222T120000Z`, booted by
`MOOB_KVER` in the guest on the dedicated host (which runs 6.12.111), module built from
`9bff71d7`, 2026-12-23, with `exclude-quick.txt` (and `exclude-quick-btrfs.txt` on btrfs). Each
run ended with `Passed all`, no failure and no kernel diagnostic; the `CPA detected W^X
violation` warning described under step 3 did not appear in any of the three consoles. Against
the per-test lists of 6.12.113, the only changes are the two exclusions decided since
(`generic/798`, and `generic/301` on btrfs). Per test:
[`results-ext4-quick-6.12.122.txt`](results-ext4-quick-6.12.122.txt),
[`results-btrfs-quick-6.12.122.txt`](results-btrfs-quick-6.12.122.txt),
[`results-xfs-quick-6.12.122.txt`](results-xfs-quick-6.12.122.txt).

| Lower | Guest time | `./check` |
| --- | --- | --- |
| ext4 | 7 832 s | Passed all 630 tests |
| btrfs | 9 126 s | Passed all 629 tests |
| XFS | 8 943 s | Passed all 630 tests |

## Group `auto`, three lower filesystems (journal 0239)

`sh vm/fstests-local.sh ~/fstests <lower> -g auto -E "$PWD/vm/fstests/exclude-quick.txt"` on
Debian kernel `6.12.113+deb13-amd64` (`MOOB_KVER`), module built from `662ba7a`, fstests
v2026.09.22, a guest of 2 vCPUs and 4 GiB (`MOOB_FSTESTS_CPUS=2`), 2026-10-29/30. The 16 tests
then in `exclude-quick.txt` (before `generic/798` was added on 2026-11-11) are in `auto` and were
not run.

| | ext4 | btrfs | XFS |
| --- | --- | --- | --- |
| ran | 779 | 779 | 779 |
| passed | 229 | 339 | 372 |
| not run | 549 | 436 | 406 |
| failed | 1 | 4 | 1 |
| guest time | 5 h 51 min | 11 h 12 min | 7 h 59 min |

No kernel diagnostic in any run. Per test:
[`results-ext4-auto-6.12.113.txt`](results-ext4-auto-6.12.113.txt),
[`results-btrfs-auto-6.12.113.txt`](results-btrfs-auto-6.12.113.txt),
[`results-xfs-auto-6.12.113.txt`](results-xfs-auto-6.12.113.txt). Everything that passes on ext4
or btrfs passes on XFS.

| Test | Lower | What happens | Verdict |
| --- | --- | --- | --- |
| 631 | all | mounts overlayfs with the layer as upperdir; overlayfs refuses it (no tmpfile, no `RENAME_WHITEOUT`) and the test does not skip | Does not apply: no `O_TMPFILE` and no whiteouts (device nodes) through the layer. [`exclude-auto.txt`](exclude-auto.txt) |
| 186, 187 | btrfs | the attempt to fragment free space ends in `ENOSPC`; the expected checksum differs | fstests skips both on btrfs by `FSTYP`, which is `moobfs_layer` over the layer. Skipped on plain btrfs (baseline, same kernel and size); pass over the layer on XFS. [`exclude-auto-btrfs.txt`](exclude-auto-btrfs.txt) |
| 301 | btrfs | "file2 badly fragmented" (1 503 extents, threshold 1 365) | fstests skips that check on btrfs by `FSTYP`; on plain btrfs the test passes (1 133 extents, unchecked); passes over the layer on XFS. `exclude-auto-btrfs.txt` |

None is a layer defect. With both lists, a run is
`-g auto -E .../exclude-quick.txt -E .../exclude-auto.txt` (plus `-E .../exclude-quick-btrfs.txt
-E .../exclude-auto-btrfs.txt` on btrfs, where `generic/301` moved to the first on 2026-11-09);
fstests' `-E` adds to the list. That run follows from the per-test results but has not
been made.


## Result: auto rerun with exclusion lists (2026-10-31/2026-11-01)

`make fstests-auto` passed on Debian 6.12.113 over all three lowers (journals 0248/0253).

| Lower | Selected | Pass | Not run | Fail |
| --- | ---: | ---: | ---: | ---: |
| ext4 | 778 | 229 | 549 | 0 |
| btrfs | 775 | 339 | 436 | 0 |
| XFS | 778 | 372 | 406 | 0 |

Per-test results: [ext4](results-ext4-auto-exclusions-6.12.113.txt),
[btrfs](results-btrfs-auto-exclusions-6.12.113.txt),
[XFS](results-xfs-auto-exclusions-6.12.113.txt). Each finished with check exit 0,
its DONE marker and no diagnostic in the saved console; the current classifier independently
reproduced the results. Skipped cases were not executed. Post-run module/harness/exclusion
hashes were checked; no pre-run manifest exists for these inherited copies. Their exact
source differences and evidence hashes are recorded in journal 0248. This validates the
quick/auto scope with justified exclusions, not every fstests group.
