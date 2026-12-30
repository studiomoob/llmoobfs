# Testing guide

What each test in MoobFS runs, what its success markers prove and, as important,
what they do not prove. Environment setup, build commands and how to add a test
are in [development.md](development.md).

Never load `moobfs.ko` or `moobfs_layer.ko` on a machine you use for anything else. The suite
runs in a disposable QEMU guest. Installing the layer on a dedicated test host is described in
[operations.md](operations.md), and `make install-test` follows that guide in a disposable VM.

## 1. Prerequisites

| To run | You need |
| --- | --- |
| `make test` | C11 compiler, GNU Make, Python 3 (Linux or macOS) |
| `make fuzz` | LLVM clang with libFuzzer (CI uses it; Apple clang does not ship it) |
| `make vm-test` | Docker. No KVM by default (`MOOB_VM_KVM=1` passes a writable `/dev/kvm` to the container), no privileged container, no network inside the guest. The first run downloads the Debian base and kernel packages |
| KASAN/lockdep | Linux x86-64 with QEMU and `virtme-ng 1.41`, or trigger `.github/workflows/kasan.yml` |

Disk and time: `build/` grows to several GiB with the kernel tree for KASAN.
Measured wall-clock times per machine are not recorded yet; the CI timeouts are
35 minutes for the VM job and 150 minutes for KASAN, and the QEMU phase of
`make vm-test` is bounded by `timeout 3600`. On the dedicated i5 host the complete suite took
2575 s under TCG (journal 0219); `MOOB_VM_KVM=1` runs the same guest under KVM there.
On an s390x host, `MOOB_ARCH=s390x` builds the same flow for Debian's s390x 6.12.111 kernel; the
full suite took 839 s under KVM on an IBM z17 instance with two CPUs (journal 0280; exploratory,
not part of CI).

## 2. Targets

| Target | What it builds and runs | Where it writes |
| --- | --- | --- |
| `make` / `make tools` | `mkfs.moobfs`, `fsck.moobfs`, `attr_test` | `build/host/` (`BUILD=` overrides) |
| `make test` | `attr_test` (host unit tests of the typed attribute encoding), `diag_test` (the readers of `moobfs diagnose`, `tools/diag.h`, over a fake `/proc/self/cgroup` and cgroup tree: the `0::` line, the walk to the root, the smallest limit, which level's own limit was reached between two readings, module parameters; journal 0243) and `tests/test_images.py`: nine tests covering exact-byte sharing, distinct data, hash boundary sizes (0 to 65536 bytes), an independent CRC vector, deterministic images, overwrite refusal, limits, 128 objects and 15 malformed variants | `build/host/` |
| `make test BUILD=build/asan CC=clang CFLAGS=... LDFLAGS=...` | Same, under ASan and UBSan (see development.md for the exact flags) | `build/asan/` |
| `make fuzz FUZZ_TIME=30` | libFuzzer, `FUZZ_TIME` seconds per target (`FUZZ_TARGETS`, default all three): `attr` over `common/attr.c` (`tests/fuzz_attr.c`), `image` over the image parser `common/format.c` that the M1 module and `fsck.moobfs` share (`tests/fuzz_image.c`, which writes the checksums an input's fields ask for so that mutations pass them), `tools` over the query terms of `tools/query-common.h` and the ACL value of `tools/ext-acl.h` (`tests/fuzz_tools.c`); seeded by `tests/fuzz-corpus/<target>` (journal 0237) | `build/host/fuzz_<target>`, new inputs in `build/host/fuzz-corpus/<target>/`, crashes in `build/host/fuzz-crashes/` |
| `make static` and `.github/workflows/static.yml` | Security roadmap S5 and S19 (journal 0242), needs only Docker: in the image of `tests/static/Dockerfile` (Debian's 6.12.113 headers for gcc, upstream 6.12.116 configured with `LLVM=1`, smatch built from a fixed commit), `W=1` with gcc and with clang, `sparse`, `smatch -p=kernel`, Coccinelle (`make coccicheck MODE=report`), the clang analyzer (`make clang-analyzer`) and `kernel-doc -Wall` over `layer/`, `kernel/` and `include/`. `scripts/static-triage.py` fails on a finding not in `tests/static/baseline.txt` (each entry with its reason), on an entry no longer reported, and when a checker misses the known defect of the canary module `tests/static/canary`. Ends in `STATIC_OK`. Not a required check | `build/static/` (logs, `findings.txt`, `versions.txt`) |
| `make mutants-check` | Security roadmap S14 (journal 0242), needs only Docker, in the same image: each mutant of `tests/mutation/homogeneity.mut` (one check of the homogeneity rule removed or weakened) applies at exactly one place, builds against the headers, and changes the object code of `layer/index.o` (an unchanged object means an equivalent mutant). `python3 scripts/mutants.py run [M01 ...]` runs each mutant's `MOOB_ONLY` steps with `make vm-test` from a copy of `HEAD` and reports it killed or survived; on 2026-10-30 it killed all 23 (journal 0242). `.github/workflows/mutation.yml` (journal 0247) runs `run` weekly under KVM on GitHub's runner, in four shards of the catalogue, with a baseline job running the same steps on the unmutated tree; it fails when a mutant survives. Written; its first GitHub run is pending (journal 0247) | nothing kept (`check`); `build/mutation/` (`run`), Actions artifacts `mutation-shard-<n>` and `mutation-baseline` |
| `.github/workflows/coverage.yml` | Security roadmap S17 (journal 0247): the upstream 6.12.116 kernel of the KASAN job built with `vm/kasan.config` and `vm/gcov.config` (`CONFIG_GCOV_KERNEL`), the layer built with `GCOV_PROFILE=y` on the job's command line only, the full suite in virtme-ng (`vm/gcov-guest.sh` runs `vm/kasan-guest.sh`, then copies the layer's `.gcda` files out of debugfs), an `lcov` branch report of `layer/` with its totals in the job summary. A report, not a gate: it fails only when the suite fails or no counters are collected. Weekly, on demand and on pull requests touching its own files. Written; its first GitHub run is pending (journal 0247) | `build/gcov/` (`layer.info`, `summary.txt`, `files.txt`, `html/`), Actions artifact `layer-branch-coverage` |
| `make attr-tools` | Linux-only `moobfs-attr`, `moobfs-check`, `moobfs-index` | `build/host/` |
| `make hostile-test` / `make json-test` | Linux, no module (CI job "Tools and sanitizers", under ASan and UBSan): `tests/hostile-user.sh` runs `moobfs-check` and `moobfs-index` over the adversarial trees of `tests/hostile.c` (S4), `tests/tools-json.sh` checks both JSON documents and `moobfs diagnose`'s usage and no-layer exit (64, 69), and since journal 0232 `tests/tools-walk.sh` (`hostile-test` only) runs both tools while `hostile swap` exchanges a directory and a link to outside the root with `renameat2(RENAME_EXCHANGE)` (no answer may come from outside; the `nftw()` tools failed most rounds), checks that planted links and a FIFO are not followed, walks 150 levels with 64 descriptors and, as a user other than root, keeps an unreadable file reported as before. Since journal 0283 (`hostile-test` only): `tests/tools-uid.sh` (finding 0213-2, `TOOLS_UID_PASS`) checks that `moobfs-index --uid` refuses eight values that are not a decimal uid with exit 64 and, as root with `setpriv`, that root's supplementary group does not reach the walk of `--uid 1001`; `tests/tools-uapi.sh` (finding 0213-3, `TOOLS_UAPI_PASS`) preloads `tests/fake-query2.c`, which makes a directory look like a layer and answers `QUERY2` itself, and checks that `moobfs query` fails with `EPROTO` on a count above the limit and prints an unknown path for a `path_len` out of bounds or a path without its NUL (the SQLite table is not covered). Since journal 0362, `tests/tools-scoped.sh` (`TOOLS_SCOPED_PASS`) preloads the same stand-in, answering as a module would answer `MOOB_QUERY2_F_SCOPED`, and checks `moobfs query --scoped`: the flag on every request, no mount-wide fallback when domains are off, an older module told by `GET_INFO` and by the probe (and an `EINVAL` the terms caused not taken for one), a removed scope, `EAGAIN` tried five times, and a value read from the file only beneath the scope and from the result's inode. Each skips or fails cleanly where `TMPDIR` has no user extended attributes | a `mktemp -d` under `TMPDIR`, removed at exit |
| `make module` / `make layer` | `kernel/moobfs.ko` / `layer/moobfs_layer.ko` against `KDIR` | in-tree (`kernel/`, `layer/`) |
| `make vm-test` | Docker image, both modules, tests and the full guest run (M1 regression, layer suite, acceptance) on Debian **6.12.111+deb13-amd64** by default under QEMU TCG; `MOOB_DEBIAN_KERNEL=6.12.113 make vm-test` selects **6.12.113+deb13-amd64**, `6.12.115` selects **6.12.115+deb13.1-amd64**, `6.12.122` selects **6.12.122+deb13-amd64** (journal 0369), `7.3.3` selects **7.3.3+deb14-amd64** and `7.3.4` selects **7.3.4+deb14-amd64** (a sid base image, packages from snapshot.debian.org; the M1 module is not built and its phase prints `MOOBFS_VM_SKIPPED`, journal 0275); `MOOB_UBUNTU_KERNEL=7.0.0-43` selects Ubuntu 26.04's **7.0.0-43-generic** instead (an ubuntu:26.04 base image, layer suite only, journal 0281); `MOOB_DISTRO_KERNEL=arch`, `fedora45` or `tumbleweed` selects Arch's **7.3.9-arch1-1**, Fedora 45's **7.3.9-300.fc45.x86_64** or Tumbleweed's **7.3.10-1-default** (`vm/distro-kernel.sh` installs the pinned packages in the distribution's own image and builds the layer there with its compiler; the guest is staged in the ubuntu:26.04 image; layer suite only; ADR-0060, journal 0360) | `build/vm/` |
| `make install-test` | Follows [operations.md](operations.md) in a disposable Debian 13 VM (official generic cloud image of 2026-10-21, QEMU TCG): `make install` refused for an unlisted kernel release (a `KVER` override), installed on the image's own 6.12.113 kernel, mounted by hand, by `fstab` at boot and by a mount unit, two users checked, including `moobfs query` (`CLI_QUERY`), the `user-.slice.d` drop-in of section 5 setting `MemoryMax=` on each user's slice and `moobfs diagnose` reading it there, with its `no-memory-limit` warning before the drop-in (`MEMORY_LIMIT`, journal 0243), uninstalled. Ends in `MOOBFS_INSTALL_PASS`; any step prints `MOOBFS_INSTALL_FAIL: <why>`. Proves the guide's commands on that image only; not real hardware, Secure Boot or another distribution (journal 0197) | `build/install-test/` |
| `make install-unit` | `scripts/test-install.sh`, as an ordinary user in a scratch `DESTDIR` (Linux, GNU coreutils; CI job "Tools and sanitizers"): `install.sh` refuses a regular file, a dangling or live symbolic link, a FIFO and a directory at a destination without `FORCE=1`, and a directory even with it; ignores a link planted at the old fixed temporary name; does not replace an entry created after its existence check; with `FORCE=1` replaces a link itself, not its target; leaves no temporary file; `uninstall` removes only regular files. Ends in `INSTALL_UNIT_PASS`. |
| `make image-setup-unit` | `scripts/test-image-setup.sh`, as root with loop devices and e2fsprogs (a privileged container will do; not in CI) (finding 0211-3, journal 0283): `vm/syzkaller/image-setup.sh` completes on a clean 16 MiB ext4 image and installs the unit and the module there, and fails on an image whose unit file is an absolute link to a path on the host, which is not created; prints `IMAGE_SETUP_UNIT_PASS` | a scratch directory under `/tmp` |
| `make fm-test` | The file-manager integrations (ADR-0058, journal 0357), headless, needing only `python3`: `python/tests/test_desktop.py` (the core `moobfs.desktop`: display and sanitizing of each type, `file_info` off and on a layer, on a remote or FUSE filesystem, with the module absent and on every error, tags and comment, editing, the query syntax, `locate` over a fake `mountinfo` with depths 0 to 2, bind mounts and escapes, `find` filtering the kernel's answers to the folder and falling back to the walk; real xattrs on Linux) and `integrations/tests/` (the Nautilus/Nemo extension loaded against a stub `gi` and called with stub file objects, with and without the library, and `moobfs-fm` through its text interface). Not in CI | none |
| `make fm-vm-test` | The integrations in a disposable Debian 13 VM (`MOOB_TEST=fm`; `MOOB_SMP`, `MOOB_MEM` size the guest) with the distribution's Nautilus, Nemo, Dolphin, kdialog and zenity: `make fm-install` and its refusal to overwrite; a layer at depth 1 with two private domains; `vm/fm-test/checks.py` as the first user: the core, `moobfs-fm`, and the extension loaded under the real `Nautilus 4.0` and `Nemo 3.0` typelibs (columns, properties model or GTK 3 page, menu, launch of the helper), searches through the kernel, the second user's domain refused, edits through the layer, a plain directory, and after `umount` and `rmmod` the module-absent case; `vm/fm-test/screens.sh` takes screenshots under Xvfb (no verdict). Ends in `MOOBFS_FM_PASS` | `build/fm-test/` (`screens/`) |
| `make pylib-test` | The Python library (`python/`, roadmap C5) installed with `pip` into a fresh venv, setuptools pinned by hash, then `python/tests` run against the installed package (CI job "Tools and sanitizers"): encoding and validation against `common/attr.c`'s rules, ctypes layout against `include/moobfs_ioctl.h`, matching and ordering, the parsing of `QUERY3` values and the library's fallback to `getxattr` (journal 0322), publishing and the scan's homogeneity rule on a plain Linux directory, and since journal 0231 a directory or a file swapped for a symbolic link during the walk, through a hook and through a `RENAME_EXCHANGE` race (root-only cases skipped as an ordinary user). The kernel backend is the `pylib` step of the suite (journal 0204). `test_langgraph.py` (the LangGraph store against `InMemoryStore`, files shared with the G1 adapter, and since journal 0227 batched operations with invalid labels) runs only where `langgraph` is installed, not in CI; on the dedicated host it ran with G1's packages, and G1's mounted gate ran on the store with `--store package` (journal 0207). `test_mcp.py` (the MCP tools through an in-process client; since journal 0227 also a directory of the path swapped for a symbolic link while the agent reads, writes and deletes, a FIFO, and saved ids and capabilities) runs only where `mcp` is installed; `python/tests/mcp_mounted.py` is the C7 acceptance on a mounted layer, as root, through stdio servers started as two users (journal 0208). Since journal 0361, `test_scope.py` (`moobfs.Scope` against a fake `ioctl`: the scoped flag on every request, an older module detected by `GET_INFO` or by the probe, the errors of spec-query-v2 §4.7, never a query of the domain or a walk, the descriptor kept across a rename, `find`'s cursor bound to the scope) and `test_mcp_scope.py` (the MCP server's `--scope` on a plain Linux directory, without the MCP SDK; Linux only). `test_mcp.py` with its scoped case first ran on 2026-12-21, on the LinuxONE s390x host (Ubuntu 24.04, Python 3.12.3, `mcp` 2.3.0 in a throwaway venv, library from `main` at `00633fd9`): 11 tests, OK; `test_mcp_scope.py` 10, OK; all of `python/tests` installed, 118, OK with 5 skipped (journal 0361's dated note); `mcp_mounted.py` and other `mcp` versions not run | `build/host/pylib-venv/` |
| `make container-test` | Follows [container-integration.md](container-integration.md) in the VM of `make install-test` (`MOOB_TEST=container`), with Docker and Podman: read, write and `setxattr` through a bind of the agent's domain under its uid, an invalid value refused by the kernel, `QUERY2` answered inside the container, `GET_INFO` refused there (exit 69), a second agent under another uid isolated, a wrong uid refused (exit 77), the read-only bind of the whole root (`QUERY2` and `GET_INFO` work, writes refused), remapped user namespaces and idmapped binds (no translation), and rootless Podman with `--userns=keep-id` reported (journal 0199). Ends in `MOOBFS_CONTAINER_PASS`. `MOOB_HOST_QEMU=1` runs either test with QEMU on a Linux host, under KVM when available | `build/container-test/` |
| `make package-test` | Builds two versions of `moobfs-dkms` and `moobfs-tools` (`scripts/build-debs.sh`; with them `python3-moobfs`, `moobfs-file-manager`, `nautilus-moobfs`, `nemo-moobfs` and `dolphin-moobfs`, installed, upgraded, rolled back and purged alongside, with their Recommends; `fm_smoke` runs `moobfs-fm show` and `find` from the packages, checks another user's domain is refused and loads the extension under the distribution's Nautilus 4.0 typelib, `FM_PACKAGES`, ADR-0058 amendment of 2026-12-19) and installs them in the VM of `make install-test`, booted with UEFI Secure Boot (OVMF with the Microsoft keys; `MOOB_TEST=package`): DKMS refuses an unlisted kernel with exit 77, the module is refused until the guest's DKMS key is written into the firmware's MokList with `virt-fw-vars` (in place of MokManager's screen) and loads after, an unsigned build is refused, two users stay isolated, upgrade and roll back keep `moobfs query` and `moobfs-check` equal to the oracle, purge leaves the lower readable, and the package refuses a `make install` copy. Phase 2 (journal 0325): the package installed again with the layer's data, apt installs the listed kernel 6.12.115 and Debian's newest; DKMS builds and signs for the listed one and skips an unlisted one, and after a reboot into 6.12.115 the module loads and the data equals the oracle (`KERNEL_UPGRADE_BUILT`, `KERNEL_UNLISTED_SKIPPED` or `KERNEL_NEWEST_LISTED`, `KERNEL_UPGRADED`). Marker `MOOBFS_PACKAGE_PASS`; passed on 2026-10-29 in 469 s under KVM ([journal 0229](history/0229-dkms-and-debian-packages.md)), with phase 2 on 2026-12-11 in 705 s. `MOOB_DISTRO=sid` or `ubuntu2604` runs it on that cloud image (journal 0325, ADR-0049 item 3): a phase `p` installs the listed start kernel (sid 7.3.3, Ubuntu 7.0.0-43), phase 0 removes the image's other kernels, and the upgrade goes to 7.3.4 or 7.0.0-44; passed on 2026-12-12 in 949 s (sid) and 1289 s (Ubuntu) | `build/package-test/` |
| `make rpm-test` | ADR-0056 (accepted 2026-12-19), journals 0355 and 0360: builds `moobfs-dkms` and `moobfs-tools` RPM packages with `scripts/build-rpms.sh` (pinned containers; `MOOB_RPM_REV`, default `HEAD`, whose list must carry the 7.3 rows of ADR-0060) and installs them in a disposable Fedora 45 cloud VM (`MOOB_DISTRO=tumbleweed`: openSUSE Tumbleweed) under UEFI Secure Boot and SELinux enforcing. Phase `p` installs Fedora's 7.3.9 kernel (the image's 7.2 does not build), pinned by SHA-256 from Koji since journal 0367 (it left Fedora's `updates` when 7.3.10 replaced it); the guest's kernel is listed, so the package's own install has DKMS build and sign the module, with nothing overridden (`LISTED_KERNEL_BUILT_AT_INSTALL`; until journal 0360 the test overrode `BUILD_EXCLUSIVE_KERNEL` for an unlisted kernel); it is refused until its key is enrolled with `virt-fw-vars` and loads after; a layer over ext4 mounts under the shipped policy and with `vm/selinux/moobfs_layer.cil`, a typed attribute reaches the lower each time, and the AVC records of each step are printed. Then the kernel upgrade of ADR-0049 item 4 (journal 0360): a newer listed kernel of the series and an unlisted flavour of it, pinned by SHA-256 (Fedora: Koji's 7.3.10-300.fc45 and its `+debug`; Tumbleweed, since journal 0383: from the image's 7.3.9-1-default to 7.3.10-1-default and 7.3.10-1-kvmsmall of snapshot 20261226; until then 7.3.8 to 7.3.9), installed with their headers by the package manager; DKMS must build and sign the module for the first (`KERNEL_UPGRADE_BUILT`, at install on Fedora, by `dkms.service` at the first boot on Tumbleweed) and nothing for the second (`KERNEL_UNLISTED_SKIPPED`); phase 2 boots the new kernel, loads the module and mounts the layer (`KERNEL_UPGRADED`); removal leaves the lower readable. `MOOB_VM_CPUS`, `MOOB_VM_MEM` size the guest. Prints `MOOBFS_RPM_PASS`; passed on 2026-12-18 on both with the override (journal 0355) and on 2026-12-19 on both without it (journal 0360); with the kernel upgrade, passed on both on 2026-12-21, each with a negative round with `AUTOINSTALL="no"` that fails (journal 0360); on Tumbleweed from 7.3.9 to 7.3.10 on 2026-12-28 (journal 0383). On Tumbleweed the test first does the administrator's documented step, `systemctl enable dkms.service` (`ADMIN_STEP`; the package does not enable it, and without it nothing rebuilds the module for a new kernel), and the module is built at the first boot. Tumbleweed's pins do not last: its cloud image leaves download.opensuse.org when the next snapshot's ships and the history keeps a snapshot about 25 days (journal 0367). Since journal 0383 the image is Snapshot20261221 (7.3.9; gone from the mirrors by 2026-12-28, the test host's cache keeps it), its headers come from history snapshot 20261221 (gone about 2027-01-15) and the upgrade from 20261226 (about 2027-01-20) | `build/rpm-test/` |
| `make rpm-live-test` | ADR-0056 (note of 2026-12-22), journal 0368 (**implemented, not run**: the channels are created after the tag `v0.8.0-experimental`): the VM of `make rpm-test` (`MOOB_DISTRO=fedora45`, default, or `tumbleweed`) with `vm/rpm-test/guest.sh` in its channel mode (`MOOB_RPM_SOURCE=channel`), phases `p 0 1`. On Fedora 45 it enables the COPR repository `studiomoob/moobfs` (`dnf copr enable`), on Tumbleweed it adds the OBS repository `home:studiomoob:moobfs` (`zypper ar`); the channel key is imported only after its fingerprint equals `MOOB_COPR_KEY_FPR` or `MOOB_OBS_KEY_FPR` (40 hex digits, from `SECURITY.md` once published; no default, the test refuses to run without it). Both packages are installed by the package manager with its signature checks on (no `--nogpgcheck`, no `--allow-unsigned-rpm`), and no other key may be imported; the test checks their origin (`CHANNEL_ORIGIN`: dnf's `from_repo`, zypper's repository), the key ID in each header (`CHANNEL_SIGNATURE`) and `rpm -K` on a fresh download (`CHANNEL_SIGNED`); with `MOOB_RPM_EXPECTED_DIGESTS` naming a file of `<digest>  <path>` lines (`rpm -qp --dump <local moobfs-dkms.rpm> \| awk '{ print $4 "  " $1 }' \| sort` on the tag's reproducible build), the file digests of the installed `moobfs-dkms` must equal it (`CHANNEL_DIGESTS`), otherwise `CHANNEL_DIGESTS: SKIPPED`. Phase `p` on Fedora takes the newest kernel of `updates` (not `make rpm-test`'s pin) and stops with `KERNEL_NOT_LISTED` if the list does not name it; Tumbleweed keeps the image's kernel. Then as `make rpm-test`: DKMS builds and signs the module at install, it is refused before the MOK enrolment and loads after, a layer passes a typed attribute with `vm/selinux/moobfs_layer.cil`; on Tumbleweed the administrator's `systemctl enable dkms.service` (`ADMIN_STEP`); no kernel upgrade; removal of the packages and the repository. A missing repository stops before any VM boots (`CHANNEL_MISSING`). Needs the network. Prints `MOOBFS_RPMLIVE_PASS`. | `build/rpm-live-test/` |
| `make arch-test` | ADR-0057 (accepted 2026-12-19), journals 0356 and 0360: builds the Arch packages with `scripts/build-arch.sh` from the PKGBUILD's tag in the pinned `archlinux:base-devel` container and installs them with pacman in a disposable VM of the official Arch cloud image (pinned by SHA-256, Arch's own kernel). When the installed `dkms.conf` lists the guest's kernel, the dkms hook must have built the module (`ARCH_LISTED_BUILT_BY_HOOK`); with a tag older than the Arch row (`v0.7.0-experimental`) it must have skipped it, and DKMS builds it with the Arch row of the revision's `scripts/supported-kernels` added to `dkms.conf` for the test only (`ARCH_UNLISTED_SKIPPED`, `TEST_OVERRIDE`, not support). Then it loads and a layer mounts over ext4. Then the kernel upgrade of ADR-0049 item 4 (journal 0360): pacman upgrades `linux` to the Archive's 7.3.9.arch1-1 and installs `linux-zen` 7.3.9.zen1-1, both with headers and pinned by SHA-256; the dkms hook must build the module for the first in that transaction (`KERNEL_UPGRADE_BUILT`) and nothing for the second (`KERNEL_UNLISTED_SKIPPED`); after a reboot the module loads on the new kernel and the query finds the data (`KERNEL_UPGRADED`); removal leaves the lower readable. `MOOB_VM_CPUS`, `MOOB_VM_MEM` size the guest. Prints `MOOBFS_ARCH_PASS`; passed with the kernel upgrade on 2026-12-21 (negative round with the hook masked fails) | `build/arch-test/` |
| `make apt-test` | ADR-0041: builds two versions of the packages, makes four copies of an apt repository with `scripts/apt-index.sh` and signs them with throwaway keys (`scripts/apt-sign.sh`), and serves them over HTTP to the VM of `make install-test`, which installs both packages from a deb822 source with `Signed-By`, upgrades and rolls back with apt, and must refuse an index signed by another key, a package changed after signing and a source without `Signed-By`; then purges. No Secure Boot (`make package-test` covers it). Prints `MOOBFS_APT_PASS`. |
| `make apt-live-test` | ADR-0041, journal 0303: follows `docs/operations.md` in the VM of `make install-test` against the published repository, `https://studiomoob.github.io/llmoobfs/apt/`, with the project's real key; fails unless the key's fingerprint is the one in `SECURITY.md`. apt installs both packages, DKMS builds the module for the image's kernel, it loads, a layer mounts over ext4 and passes a typed attribute to the lower; purge. Needs the network. Prints `MOOBFS_APTLIVE_PASS`. |
| `make repro-test` | `scripts/repro-ko.sh` (security roadmap S10): builds the unsigned `layer/moobfs_layer.ko` for each 6.12 kernel of `scripts/supported-kernels` (7.3.3's headers need a sid image, so 7.x is left out; journal 0277) with `make layer`, and again with the `MAKE` line of the DKMS package in DKMS's build directory, in two fresh `debian:trixie-slim` containers pinned by digest that differ in build path, uid, host name, time zone, umask and time; the modules must be byte-identical, the two containers must have installed the same package versions, a copy signed with a throwaway key must give the unsigned module back once the signature is removed, and the `.deb` packages of `scripts/build-debs.sh` must be byte-identical too (`MOOB_REPRO_DEBS=0` skips them). Markers `MOOBFS_REPRO_PASS: <sha256> moobfs_layer.ko <kernel>` and `MOOBFS_REPRO_DEB_PASS`; first passed on 2026-10-29 ([journal 0236](history/0236-reproducible-module-build.md)). Needs Docker on Linux, no VM | `build/repro/` |
| `make bench-test` and `.github/workflows/bench.yml` | The on-demand index benchmark of issue #68 in the VM of `make install-test` under KVM (`MOOB_TEST=bench`, `vm/bench-test/guest.sh`; refuses to run under TCG): builds the module and `make layer bench-tools attr-tools` in the guest, makes a lower of `MOOB_BENCH_FS` (`ext4`, `btrfs` or `xfs`, default `ext4`) on a second virtual disk (a sparse raw file in the host's page cache, guest flushes ignored, so the "cold" rows are cold in the guest only; `MOOB_BENCH_CACHE=direct` opens it with O_DIRECT, under which the cold first `QUERY2` of `ns3` exceeded the ten-second build deadline on the test host and was refused with `ETIMEDOUT`; that deadline counted elapsed time, and ADR-0031, accepted, counts CPU time), mounts the layer, writes 60 000 memories of profile 8 with W1 and runs `bench/ondemand.sh` on `ns3`; `times.txt`, `environment.txt`, `system.txt` (CPU, vCPUs, memory, disk, filesystem, commit) and `bench/report.py` output are copied out. Marker `MOOBFS_BENCH_PASS`. The workflow runs it weekly, on demand and on pull requests touching the bench harness, once per lower filesystem on GitHub's `ubuntu-24.04` runner, and writes a table against the Mac mini reference to the job summary (`bench/ondemand-summary.py`); a mount-wide `QUERY` refused by the build limits of ADR-0019/ADR-0020 (`E2BIG`, `ETIMEDOUT`) is recorded by `bench/ondemand.sh`, not fatal; it fails on a harness failure or on counts different from the reference's, never on a timing. **A trend monitor on shared virtual hardware, not a reference measurement**: it does not replace a run on other physical hardware (issue #68 stays open). amd64 only: arm64 runners have no KVM (journal 0124) and the kernel list is amd64 (journal 0238) | `build/bench-test/`, Actions artifact `bench-ondemand-<fs>` |
| `bench/agent-trials/host-run.sh` | Agent-tool trials (journal 0344), by hand on a disposable Linux host prepared as [its README](../bench/agent-trials/README.md) says; not a make target and not in CI: builds the module, boots a virtme-ng guest with a fresh ext4 disk and runs scripted MCP sessions as two uids against `moobfs.mcp` and `@modelcontextprotocol/server-filesystem` (isolation against a brute-force oracle, latency, the attack classes of CVE-2025-53110 and CVE-2025-53109), Letta Code's memory layout, and the bubblewrap, seccomp and Landlock shapes of agent sandboxes. Prints `TRIAL_*` lines. Results and test conditions: [agent-trials-results.md](agent-trials-results.md). Latencies compare servers within a run; they are not a reference measurement | the output directory given to `host-run.sh` (JSON per step, `console-TAG.log`) |
| KASAN workflow | Upstream **6.12.116** and, in further legs, upstream **7.3.3** (journal 0277), **7.0.14** (journal 0281) and **7.3.4** (journal 0287), each with `vm/kasan.config` (KASAN, UBSAN, lockdep), the same `vm/suite.sh` inside virtme-ng. Runs when a pull request touches `layer/`, `vm/`, `include/`, `common/`, `tests/`, `sqlite/`, `tools/`, the `Makefile` or the workflow; not for `python/`, `bench/` or documents (journal 0209). Each built kernel is cached under its version, config and compiler, so a hit skips the build | `build/vng/`, `build/linux/` |

The five Debian kernel image/header pairs are pinned (6.12.111-1, 6.12.113-1, 6.12.115-2,
7.3.3-1 and 7.3.4-1), all from snapshot.debian.org at a fixed time: both 7.3 builds from sid's
(journals 0284 and 0287), the three 6.12 builds from trixie-security's of 2026-12-15, since
Debian's mirrors dropped them on 2026-12-22 (journal 0366). A sixth pair, 6.12.122-1, the build
trixie-security ships since 2026-12-16, comes from that suite's snapshot of 2026-12-22, 12:00 UTC;
its job `Native Linux VM (Debian 6.12.122)` is not a required check. 6.12.122 entered
`scripts/supported-kernels` after the full suite, fstests `quick` on the three lowers and KASAN on
upstream 6.12.122 passed on the test host (journal 0369). The existing `Native Linux VM` CI job retains the
6.12.111 default and its required-check name; `Native Linux VM (Debian 6.12.113)`
runs the same target on every pull request; it first passed in PR 148.
`Native Linux VM (Debian 6.12.115)` and `Native Linux VM (Debian 7.3.3)` were added in journal
0277, after the full suite passed on both on the dedicated host (journals 0272 and 0275); their
first GitHub runs are the pull request of that batch. Both kernels are listed in
`scripts/supported-kernels` by the maintainer's decision of 2026-11-09 (journal 0277); for
6.12.115, `generic/301` is excluded on btrfs in fstests `quick` (`vm/fstests/README.md`).
fstests `quick` with the exclusion list passed on 6.12.113 for ext4, btrfs
and XFS on the dedicated host (journal 0206), and the `auto` group ran once
there on the same kernel (journal 0239), so 6.12.113 is supported and
listed in `scripts/supported-kernels` ([compatibility.md](compatibility.md) §1,
rule 3; journals 0203 and 0206).

The Debian base digest and kernel packages are pinned, but auxiliary apt packages
are not fully locked: this is not a claim of bit-for-bit toolchain
reproducibility. If the pinned Debian package disappears, update image and
kernel together through a reviewed change and rerun the suite; do not substitute
host headers silently.

`MOOB_ONLY=memcg make vm-test` runs the bounded accounting regression alone in
the Debian guest. It needs cgroup v2 with `CONFIG_MEMCG=y`; the Debian harness
requires that controller and fails if it is missing. The upstream 6.12.116
KASAN kernel used here has `CONFIG_MEMCG` disabled, so its full suite prints
`MEMCG_SKIPPED` and tests memory safety, not cgroup charging.

`MOOB_ONLY=buildcost make vm-test` runs the bounded issue 118 probe on ext4:
1,000 attributed files in one domain, one first build after requesting a guest
cache drop, seven directory
renames and a built-domain query after each build. The query process drops to
uid/gid 1001. The Debian QEMU TCG guest checks build counters and prints
per-ioctl wall time, process CPU time, `/proc/self/io` read-byte deltas and
`/sys/block/vda/stat` sectors-read deltas. The device counter includes all
guest reads during the ioctl, so it is an approximate rather than a
per-process attribution.
Those numbers are exploratory; only native KVM on a dedicated host is used
for performance conclusions. In the first such run (journal 0182), the
`read_bytes` delta was zero even for the cache-dropped first build, so this
process counter is not treated as a measure of the lower-filesystem I/O. The
first sample is not claimed to have incurred physical reads.
`MOOB_ONLY=buildcostlarge` opts into the same probe with 7,500 files; it is
excluded from the full suite to keep its default run bounded.
`MOOB_ONLY=buildcostevict` is a separate opt-in probe: private domains for
uids 1001 and 1002 each fit a budget sized from one measured domain, but
not together. uid 1002's query must return `ENOMEM` without releasing uid
1001's domain, and uid 1001's following query must not rebuild
([ADR-0021](decisions/0021-budget-release-keeps-the-builders-domain.md)).
On 2026-10-25 that step passed under native KVM on the dedicated host and
printed `BUILD_COST_CROSS_USER_HELD` with budget 1762216. The same step
against the pre-filter module stopped at `bce-second-user`. It is not a
complete suite. The same morning, `release`, `overbudget` and
`buildcostevict` passed under KASAN, UBSAN and lockdep
(`MOOBFS_KASAN_ONLY_PASS`). The complete KASAN, UBSAN and lockdep suite of
this change then exited 0 (`MOOBFS_KASAN_PASS`). The complete native-KVM
suite of this change was not run. Journal
0182 recorded the older result, in which the second query released the
first domain. Journal 0192 records these rounds.
`MOOB_ONLY=buildlimit` is an opt-in and slower issue 118 regression. It
reformats the disposable ext4 test device with enough inodes, builds a
17,000-file domain that must fail with `E2BIG` without publishing output,
then exercises 16 admissions per unprivileged UID, 64 across the mount,
another UID, a fresh-domain query, a build by root that the mount-wide limit
does not refuse (`CAP_SYS_ADMIN` is outside the admission, ADR-0026) and
recovery after a real 60-second window. Its success marker is `BUILD_LIMIT_PASS`; it is not part of the
default full suite. It repeats the 17,000-file over-limit check on btrfs and
XFS. A negative control on `neg/issue118-buildlimits-0182`
uses the same guest step against the prior module and must fail.
`MOOB_ONLY=buildwork` is a separate opt-in regression for the merged
`index_build_work` mount policy (ADR-0020). It plants one 17,000-file
domain with six typed attributes per file on disposable ext4, rejects
invalid option values, checks denial under the 32,768 default and the
1,024 minimum, and checks a full answer at the 65,536 maximum. It also
checks mount-option display and same-value/new-value reconfiguration.
Its success marker is `BUILD_WORK_OPTION_PASS`; it is not a full-suite
marker or a slow-device measurement. Run this opt-in step with an ext4
test image of at least 256 MiB and 40,000 inodes; the default 64 MiB
guest image is too small for this fixture.
`MOOB_ONLY=buildtime` is a second opt-in regression (ADR-0031). With the
test-only `scan_delay_us` module parameter, a build that sleeps 12 s (as on a
slow lower) must complete: the ten-second deadline counts the builder's CPU
time. With the test-only `scan_spin_us`, a build that busy-waits 12 s must
fail with `ETIMEDOUT` and untouched outputs, and a build that sleeps 126 s
must fail the same way at the 120 s elapsed backstop; after each, the next
query builds a complete domain. Its success marker is `BUILD_TIME_PASS`; it
is not in the default suite because it deliberately waits about two and a
half minutes. Passed in a dedicated VM and under KASAN/UBSAN/lockdep for ADR-0031, and failed
with main's module at `bt-sleep-refused` (journal 0241).
`MOOB_ONLY=buildmoved` is a third opt-in regression. Function tracing waits
until a first domain build enters the file scan, then renames the scanned
subdirectory inside the same domain. The original and moved scans each fit
alone, but together must return `E2BIG` with no published answer; after the
test-only delay is cleared, a later query must rebuild successfully. Its
success marker is `QUERY_BUILD_MOVED_PASS`. This tests cumulative accounting over
the moved-directory side scan, not every possible retry path.
`MOOB_ONLY=walklatency` (journal 0289, finding 0114 item 6) formats the scratch disk, plants a
domain whose files each have attribute names no other file uses (one index entry per name),
builds it, and runs two probes from `tests/walklatency.c`: `drop_caches` (the shrinker releases
the domain through `domain_drop()`, with `index_idle=0`) and the unmount
(`moobl_index_destroy()`). Each pins itself and a `SCHED_FIFO` thread to CPU 0; the thread
sleeps 1 ms at a time and records how late it wakes up (as rt-tests' `cyclictest`). On a kernel
without forced preemption the walk gives the CPU to that thread only at its `cond_resched()`
calls. `MOOB_WALKLAT=FILES,ATTRS,LIMIT_MS,MIN_MS` (default `12000,8,50,100`, sized for the KASAN
harness; on Debian's 6.12 kernel, without KASAN, use `12000,8,10,40`: the walks are about ten
times faster, and a larger domain is refused by `index_build_work`), through `vm/run.sh` and
`vm/kasan-local.sh`. Passed, and failed with either `cond_resched()` removed, under KASAN 6.12.116
and on Debian 6.12.111 (journal 0289). Its success marker is
`WALKLATENCY_PASS`; it is opt-in because its limit is a wall-clock time of a guest that may
share its host, and it says nothing on a kernel with full or lazy preemption.
The optional step `walkname` (journal 0335) uses the same probe on the other shape: one index
name with 300,000 entries, written through the layer, freed by the shrinker's release. Its
marker is `WALKNAME_PASS`; it reads `LIMIT_MS` and `MIN_MS` from `MOOB_WALKLAT`.

`sh vm/issue118-policy-host.sh RUN_ID FILES READ_DELAY_MS [plain|six] [current|prelimit] [SEED_RUN]`
is a separate,
opt-in native-KVM probe for issue 118's numerical policy. It requires a
dedicated Linux host with matching kernel headers, KVM and virtme-ng; it
refuses an existing output directory and creates a new ext4 image under
`build/issue118-policy/RUN_ID/`. The guest plants `FILES` empty files with
exclusive creation and measures one unprivileged cold `QUERY2` on the
direct disk, then on the same disk through `dm-delay` with the specified
read delay in milliseconds (writes are not delayed). `six` plants the six
typed attributes of the earlier client-shape control on each file; the
default `plain` plants empty files. `prelimit` compiles the production
module from the pinned pre-guard commit `f283f13` inside a fresh archive
under the run directory; the current module and query helper are unchanged.
The default is `current`. The runner validates an optional `SEED_RUN` by
count and shape, copies its unmounted disk image
into a new output directory and reuses that fixture without planting new
files. This permits matched module comparisons without another worktree.
The query helper validates the complete answer or an `E2BIG`/`ETIMEDOUT`
failure with untouched output.
Its `MOOBFS_POLICY_PASS` marker covers those assertions and guest setup,
not a performance threshold, a real slow device or a strict CPU/I/O cap.
Journal 0185 records each actual run; this command is not in the default
suite.

`sh vm/issue118-policy-pairs.sh PREFIX PAIRS FILES READ_DELAY_MS SHAPE SEED_RUN`
runs that probe sequentially with alternating current/pre-limit module
order in each pair, using a fresh copy of the same seed image per VM.
It refuses previously used run IDs and leaves every console and image for
review. The caller must analyze the paired results; the script does not
declare a performance win from its success marker alone. After archiving
each pair's `console.log` and `environment.txt` under its run ID, validate
and summarize the archive with
`python3 bench/issue118-policy-pairs.py ARCHIVE PREFIX PAIRS FILES READ_DELAY_MS SHAPE SEED_RUN`.
It checks input-image hashes, settings, outcomes and alternating order,
then reports paired medians and a descriptive bootstrap interval as JSON.
Journal 0185 records the completed ten-pair run and its limitations.

`sh vm/issue118-client-mcp-host.sh RUN_ID PROJECTS PAGES_PER_PROJECT`
is an opt-in native-KVM real-client check on the dedicated Linux host. It
creates a uniquely named ext4 image, compiles the current layer and query
helper, and runs ai-memory's `memory_write_page` MCP workload through
`bench/client/stage2.sh` inside the guest. The guest requires every
requested write to succeed, mirrors typed attributes from the client's
SQLite database, and requires zero SQL-versus-`QUERY2` differences across
the six established shapes. It prints `AIMEM_MCP_PASS` only after these
checks. The runner does not report a performance threshold. Journal 0186
records the completed 2,000-write run and its limitations.

## 3. Markers and what they mean

A run is read from the console log. Success markers are printed only after the
checks they summarize; a detected failure prints `MOOBFS_VM_FAIL: <step>` and
ends the run. A full-suite marker covers the steps that ran, including any
explicitly reported skips below; it does not imply every optional case ran.
Markers come from three places: `vm/init` and `tests/mounted.c` (M1),
`vm/suite.sh` and the test binaries it calls (layer), `vm/kasan-guest.sh` (KASAN).

| Accounting marker | Proves | Does not prove |
| --- | --- | --- |
| `MEMCG_BUFFER_RESULT` | A maximum-size empty `QUERY2` result buffer is charged to the caller's cgroup while its descriptor remains open | Exact physical footprint or charge migration if the descriptor changes owner |
| `MEMCG_INDEX_RESULT` | Building a bounded attributed domain raises the calling cgroup's unreclaimable slab charge | Fair sharing of the mount-wide index budget or charges to file owners |
| `MEMCG_ACCOUNT_PASS` | Both accounting assertions passed in a guest with the memory controller enabled | Every allocation path or every kernel configuration |
| `MEMCG_SKIPPED` | The guest lacks the memory controller; no accounting assertion ran | Accounting correctness; the Debian harness treats this as a failure |

| S9 limit marker (journal 0235) | Proves | Does not prove |
| --- | --- | --- |
| `LIMITS_BUDGET_PASS` | On a 1 MiB `index_budget`, a domain larger than the whole budget is refused with `ENOMEM` to its own uid; nothing is released, the index's byte count is unchanged and another uid's domain within its share is answered without a rebuild. Since journal 0276 (M8.7), the refusal repeated twelve times adds at most one `building the index of a domain failed` line to the kernel log | Behavior with more than two uids or under the shrinker |
| `MEMCG_HOLD_CAPPED`, `MEMCG_BUILD_CAPPED`, `LIMITS_MEMCG_PASS` | In a 16 MiB cgroup, descriptors with retained `QUERY2` buffers fill it until a query fails with `ENOMEM`, request untouched, while another uid outside it gets the oracle's answer, and the buffers are freed on exit; in a 4 MiB cgroup a 6,000-file build fails with `ENOMEM` and leaves nothing built, and the same uid builds it outside the cgroup | A cap on hosts whose cgroups have no `memory.max`; the OOM-killer path (the test process is made unkillable so the cap shows as `ENOMEM`) |
| `DIAG_BUDGET_PASS` | Step `diag` (journal 0243): on a 1 MiB `index_budget`, `moobfs query` of a domain larger than the budget exits 75 with a message naming the index budget and 1 MiB and no memory cgroup; nothing is built; `moobfs diagnose` as a user exits 2 with `no-memory-limit` and `administrator-only`, the role `domain` and the budget; as root with `scan_delay_us` set it reports `test-parameter`, the index's bytes and the tracepoints | Messages under more than one cgroup level holding a limit; a cgroup reached by another process at the same moment |
| `DIAG_MEMCG_PASS`, `DIAG_MEMCG_SKIPPED` | In `/moob-dg/leaf` below a 4 MiB `memory.max` on `/moob-dg`, a 6,000-file build through `moobfs query` exits 75 with a message naming `/moob-dg` and its 4 MiB, nothing built; `moobfs diagnose` there names the same limit and `limit-reached`; the same uid outside the cgroup gets the oracle's 6,000 results. Skipped where the guest lacks the memory controller (a failure in the Debian harness) | The OOM-killer path (the test process is unkillable); a systemd slice (covered by `make install-test`'s `MEMORY_LIMIT`) |
| `LIMITS_MEMCG_SKIPPED` | The guest lacks cgroup v2 or the memory controller (the KASAN kernel); the memcg half did not run | Anything about the memcg half; the Debian harness treats this as a failure |
| `MOUNT_SCALE_RESULT`, `MOUNT_SCALE_FIRST_QUERY`, `MOUNT_SCALE_OBSERVED` | Optional step `mountscale`: wall time and Slab change of mount and unmount over 100 to 200,100 files with and without `noindex`, index bytes 0 after the mount, and the first query of a domain over `index_build_work` refused with `E2BIG` while a small domain is answered | A stable timing distribution (one guest that may share its host), other lower filesystems, a slow disk |
| `WALKLATENCY action=... max_latency_ms=...`, `WALKLATENCY_PASS` | Optional step `walklatency` (journal 0289): with 96,000 index names in one domain, a `SCHED_FIFO` probe on CPU 0 is held off less than 50 ms while the shrinker releases the domain and while the layer is unmounted, so `domain_drop()` and `moobl_index_destroy()` give the CPU away. Without either `cond_resched()` the KASAN guest held the probe off 1651 ms and 1226 ms (`wl-drop-latency`, `wl-destroy-latency`) | Anything on a kernel with full or lazy preemption; latency inside one name's entries (each name has one entry here; step `walkname` covers a name with many); a stable timing (a guest that may share its host) |
| `WALKNAME_PASS` | Optional step `walkname` (V2 of journal 0332, fixed in journal 0335): with 300,000 entries of one index name, written through the layer into a built domain, the same probe is held off less than 50 ms while the shrinker releases the domain, so `domain_drop()` gives the CPU away between the entries of one name. Before the fix: 262.5 ms, 3.1 ms in the control (`wn-drop-latency`) | Anything on a kernel with full, lazy or RT preemption (the step fails with `wn-forced-preemption`); the unmount's walk (step `walklatency`); a stable timing |

| Issue 118 probe marker | Proves | Does not prove |
| --- | --- | --- |
| `QUERY_BUILD_COST` | The helper issued one unprivileged `QUERY2` and recorded its wall, CPU, process read-byte and ext4-device sectors-read deltas | A stable performance distribution, precise per-query disk attribution or a resource limit |
| `BUILD_COST_OBSERVED` | Build counters and tracepoints saw one first build and seven post-rename rebuilds, with no extra build on the paired warm queries | Severity on other scales, lower filesystems, kernels or concurrent workloads |
| `BUILD_COST_DEVICE_CONTROL` | A raw read of the disposable ext4 device advanced its sectors-read counter | Exact attribution of all filesystem I/O to the query process |
| `BUILD_COST_CROSS_USER_EVICTION` | Two different unprivileged uids built private domains in turn; the shared budget released the older index and forced its owner to rebuild on the next query | Fairness under arbitrary concurrency or a safe production budget |

### M1 regression (`vm/init`, Debian harness only)

| Marker | Printed by | Proves | Does not prove |
| --- | --- | --- | --- |
| `SHARED: inode=A/B physical=P length=L` | `tests/mounted.c` | Two files with different inode numbers report the same physical extent through FIEMAP | Page-cache sharing; anything about writes |
| `MOUNTED_READ_TESTS_PASS` | `tests/mounted.c` | Full reads, positional reads, EOF and seek return exactly the expected fixture bytes on the mounted M1 image | Behaviour on other images or kernels |
| `WRITABLE_MOUNT_REJECTED` | `tests/mounted.c --reject-rw` | A read-write mount of the loop device is refused | Protection against writes to the backing device from outside |
| `MOOBFS_VM_PASS: ...` | `vm/init` | All of the above, remount, `remount,rw` refused, 15 malformed images refused, module unloaded, no `BUG`/`Oops`/`WARNING`/`KASAN` in `dmesg` | KASAN/lockdep (the Debian kernel has neither); performance |

### Layer suite (`vm/suite.sh`, both harnesses)

| Marker | Printed by | Proves | Does not prove |
| --- | --- | --- | --- |
| `LAYER_PASSTHROUGH_TESTS_PASS` | `tests/layer.c`, once per lower filesystem and once more with `nolinks` | Create, write, pread, append, truncate, shared and private mmap, mkdir/rmdir, readdir, chmod, unlink, rename, xattr, hard links and symlinks behave as on the lower tree, with the same inode numbers and bytes visible below; `FICLONE`/`FIDEDUPERANGE` share extents on btrfs and XFS and fail cleanly on ext4; a set-user-ID bit given on the lower behind the layer goes with the next write, `copy_file_range`, clone, `fallocate`, `splice` from a pipe or `sendfile` through it as uid 1001, also after an earlier write cached `S_NOSEC` (GHSA-6xf4-r246-92r6; splice and sendfile since journal 0233) | Full POSIX conformance (fstests' `quick` group passes with an exclusion list and its `auto` group ran once, outside the suite, `vm/fstests/`, journal 0239); other lower filesystems |
| `PASSTHROUGH_PASS` | `tests/passthrough.c`, once per lower filesystem (issue #115, journal 0224) | `posix_fadvise(DONTNEED)` on a layer descriptor empties the lower page cache (`PT_FADVISE_PASS`; since journal 0339 the advice is given again, up to 40 times 50 ms apart, until at most a tenth of the pages stay, and the line prints the tries) and `readahead(2)` fills it (`PT_READAHEAD_PASS`), counted with `mincore` on the lower file; `statx` reports the lower's `STATX_DIOALIGN`, `STATX_SUBVOL`, `STATX_WRITE_ATOMIC` and encrypted, verity and DAX attributes (`PT_STATX_PASS`); a file removed behind the layer frees its blocks once a lookup through the layer drops the name (`PT_DROP_INODE_PASS`); `O_NOATIME` set with `F_SETFL` after open keeps the lower's access time and clearing it lets a read move it (`PT_NOATIME_PASS`); since journal 0284, the two accepted limits stay as documented: after 1 MiB written through the layer, `sync_file_range(2)` on the layer descriptor returns 0 and leaves the lower's pages dirty, and `cachestat(2)` on it reports no cached page, while the lower descriptor shows the pages and its own `sync_file_range` cleans them (`PT_LIMITS_PASS`, V2 and V1); `SB_I_NOEXEC` and `SB_I_NODEV` as `docs/when-not-to-use.md` §3 states them: `execve` and `access(X_OK)` fail with `EACCES`, `mmap` with `PROT_EXEC` with `EPERM`, and a character device made on the lower cannot be opened through the layer (`EACCES`) (`PT_NOEXEC_PASS`, M8.5); since journal 0289, a layer inode made while its lower file is an active swap area does not keep `S_SWAPFILE` after `swapoff` on the lower: `fallocate`, `rename` and `unlink` through the layer then succeed, while the area is active growing the file fails with `ETXTBSY` (`PT_SWAPFLAG_PASS`, V8; with the whole `i_flags` word copied at inode creation they fail with `ETXTBSY`, `EPERM`, `EPERM`) | `PT_LIMITS_PASS` pins a limit, it guards no fix: it fails if the limit is lifted, so the documents change with it; `cachestat(2)` (no hook: it reads the layer's empty mapping); fields the three lowers of the suite do not report (atomic writes on 6.12 ext4 and XFS, encryption, verity, DAX); the space of a removed file whose layer name is never looked up again (it waits for dentry reclaim) |
| `TYPED_LIMITS_PASS` | `tests/layer.c typed`, once per lower filesystem | Every refusal of a typed attribute write through the layer, with its errno, and the lower file unchanged after each (names and values): `user.moob.format` gives `EPERM`; empty, uppercase, non-ASCII, 65-byte, edge-dot, doubled-dot and out-of-alphabet names give `EINVAL` (also on removal); an empty value, unknown types, wrong lengths of int64, time, double and bool, NaN doubles, bools outside 0/1, strings with NUL, overlong, surrogate, above U+10FFFF or cut sequences, a 1 025-byte string and a 4 097-byte raw give `EINVAL`, also as a replacement; `XATTR_CREATE` on an existing and `XATTR_REPLACE` or removal on an absent typed name give `EEXIST` and `ENODATA`. The 65th distinct typed attribute gives `ENOSPC` while an opaque attribute of the same size still fits; replacing at the limit succeeds, `XATTR_CREATE` of an existing one gives `EEXIST`, a removal frees one slot; `user.moob.format` and opaque names (`user.moob`, `user.moobx.*`, `user.other.*`) do not count. The bounds themselves (1 024-byte string, 64-byte name, +infinity, four-byte UTF-8) are accepted | Which errno `XATTR_REPLACE` on an absent name gives at the limit (the code gives `ENOSPC`, not tested); ENOMEM paths; a lower whose own xattr space holds fewer than 64 entries |
| `CLI_PASS` | `vm/suite.sh` with `tools/moobfs.c` and `tests/asuid.c`, once per lower filesystem (journal 0198) | `moobfs query` as uid 1001 and 1002 equals `moobfs-index --domain` on four domain answers, with one result per call (`--page 1`), ordered descending, limited to two, and in JSON; on a mount without domains the mount-wide `QUERY` equals the oracle; exit 77 and "permission denied" for another user's domain, 69 for the mount root, a non-domain directory, `noindex` and a path off the layer, 65 for invalid terms; `info` hides the counters from a user and shows them to root; `check` runs `moobfs-check` | Large answers across many pages under concurrent writes (the kernel's own `race2` covers the cursor), `ENOMEM`, `EDQUOT` and `ETIMEDOUT` messages (not provoked) |
| `CLI_E2BIG_PASS` | `vm/suite.sh`, ext4 only | A domain of 1100 names under `index_build_work=1024`: `moobfs query` as uid 1001 exits 75 and names `index_build_work` | The other temporary refusals |
| `HOSTILE_LOWER_PASS` | `vm/suite.sh` with `tests/hostile.c`, once per lower filesystem; 3 trees, or `HOSTILE_SEEDS` | Over trees planted directly on the lower with every rule of the attribute encoding broken, names to skip, files beyond 64 attributes and hard links: the mount succeeds, the index equals the oracle with domains off and on, changes behind the mount neither crash nor hang, a remount equals the oracle again, and only a decimal format marker this module knows is accepted | Anything about a crafted disk image of the lower filesystem; budget exhaustion (S9); syzkaller-style system call sequences (S3) |
| `QUERY_INVALID_REQUESTS_REFUSED` | `tests/query.c invalid` | Malformed `QUERY` requests (wrong version, too many terms, zero limit, unknown flags, nonzero reserved or pad bytes, invalid name alphabet, unknown operator, operator/type mismatches, wrong value length, invalid UTF-8, zero terms, a limit above 4 096, a `QUERY2` term flag, an invalid second term) return `EINVAL`; an unknown ioctl number and a `QUERY` on a directory other than the mount root return `ENOTTY` | Resistance to inputs the test does not construct (syzkaller has not been run) |
| `IDMAP_REFUSED_EINVAL` | `tests/idmap.c idmap` | `mount_setattr` with an idmapping on the layer mount is refused with `EINVAL` | Correct behaviour over an idmapped **lower** mount (untested) |
| `USERNS_MOUNT_REFUSED_EPERM` | `tests/idmap.c userns` | Mounting the layer from an unprivileged user namespace fails with `EPERM` (the filesystem does not set `FS_USERNS_MOUNT`) | Anything about containers that bind-mount an existing layer |
| `ISOLATION_PASS: <fs>` | `vm/suite.sh` | `QUERY` as uid 1001 and 1002 equals the oracle run as that uid, never reveals the other namespace in results or returned counts (response time is not covered; see journal 0030), including beyond one result chunk), ignores attribute changes as a grant, follows chmod and POSIX ACLs immediately and across remount; identity duplicates are detected by `moobfs-check`; the two mount-contract markers above; a 5-second race of chmod/rename/unlink/directory-rename against `QUERY` yields only well-formed answers and a final answer equal to the oracle | Absence of timing channels; isolation under workloads the race does not produce |
| `QUERY2_PASS: <fs>` | `vm/suite.sh` | With the default `domain_depth=1`: `MOOB_IOC_QUERY2` on three domains (two private, one shared) equals `moobfs-index --domain`, with paths relative to the domain; a uid without access to a domain cannot open or query it; subdirectory and root descriptors get `ENOTTY`; malformed requests get `EINVAL`; the v1 `QUERY` is refused to a regular user and still answers root; a stricter file mode, an extended access ACL and a second hard link exclude a file and reverting brings it back; a directory mode change inside a domain is counted in `fallback_domains` and answers stay equal to the oracle; a directory renamed across domains or depths gets `EXDEV`, inside its domain it succeeds; a file moved to another domain changes partition; a remount rebuilds the same answers and clears the fallback | Response time (the timing-channel measurement is separate, journal 0035); ordering, cursor, batch and `MISSING_OK` (later phases); concurrency under domains |
| `QUERY2_ORDER_PASS: <fs>` | `vm/suite.sh` | `QUERY2` with `order_by` equals `moobfs-index --domain --order` ascending and descending, with ties, two value types under one name, string values longer than the cursor's inline space, a range term, and the top 5; paging by cursor with limits 1 to 7 returns exactly the unlimited answer, ordered or not, also in fallback mode and after remount; a cursor is accepted with another limit and refused with `ESTALE` for another query, another order, after fallback and after remount; malformed order fields get `EINVAL`, a garbage cursor `ESTALE`, an absent order attribute an empty answer | Paging under concurrent changes; response time |
| `HOMOGENEITY_GAPS_PASS: <fs>` | `vm/suite.sh` | The two parts of the homogeneity rule round 2 found untested (journal 0155, T3 and T4): an extended ACL on the domain directory, set before the build, keeps a file the ACL's user cannot read out of that user's answers; an attributed file written, and a file renamed, under a 0700 directory inside a built domain stay out of another user's answers while `fallback_domains` is 0. Since journal 0242 (S14, mutants M16 and M19): an attributed directory below a 0700 directory, read by the build, and one renamed there after the build, stay out of 1001's answers in domain `ds14`, and a file deeper than 64 levels given an attribute is counted heterogeneous. Also in the same step: a cursor changed outside its query hash is refused by the MAC alone (T2), and `RENAME_WHITEOUT` is refused (V6). Each check has a negative round on branch `neg/homogeneity-gaps` (journal 0156) | Other ACL shapes (default ACLs, group entries); links under a private directory |
| `LAYER_BEHIND_PASS` | `tests/layer.c behind`, once per lower filesystem, in `run_lower` (V4/M5, journal 0276) | A name cached positive through the layer is looked up again when the lower name is unlinked behind it (`stat` gives `ENOENT`, although another link keeps the inode alive) or when another file is renamed over it on the lower (`stat` gives the new file's inode number and size); a name cached negative is looked up again once the lower name is created (`stat` succeeds with the lower's inode number) | Changes behind the layer under a lower with its own `d_revalidate` (none of ext4, btrfs, XFS); concurrent lookups during the change |
| `DEEP_TREE_PASS: <fs>` | step `deeptree`, `tests/review-deep-tree.c`, ext4, btrfs and XFS (R2-1, journal 0276) | In a fresh domain, uid 1001 queries `kind` before and after root makes a directory of a chain private and changes the file's value: the control (file at depth 12, private directory at depth 6) is answered before and hidden after, `open` gives `EACCES`; a file at depth 68 under a private directory at depth 66, and a file at depth 72 whose value changed, are never answered (`before=0 exists=0 eq_x=0 eq_y=0`): names beyond 64 components below the mount root are left out of the index, so nothing stale is answered there | Other `domain_depth` values; mount-wide `QUERY` (root only) |
| `BEHINDCHANGE_PASS` | step `behindchange`, ext4, btrfs and XFS (H3 of the security property, ROADMAP E12, journal 0348) | Pins today's behavior for changes made on the lower behind the layer (ADR-0011 non-promise 2): in a built domain, after root runs `chmod 600` on one file and sets a new value on another directly on the lower, uid 1001's `QUERY2` still names the private file (which uid 1001 cannot open) and `QUERY3` and a `title eq` term still see the old value, while `getxattr` and `moobfs-index --domain` see the new state; `moobfs-check --domain-depth 1` exits 0 and names the private file only in `left_out`. After a remount the answer equals the oracle; a later `chmod 644` behind the layer leaves the file out until a directory rename made through the layer in the domain builds it again. A negative round on each trigger (a layer that builds the domain at every query; a rename that no longer marks the domain stale) fails the step | Release by the budget or the shrinker as a trigger (step `release` covers the release itself); `chown`, ACLs, renames and links behind the layer; another mount of the same lower |
| `SAMEDIR_RENAME_PASS: <fs> readings_repeated=N` | step `samedir`, `tests/review-samedir-rename.c`, ext4, btrfs and XFS (R2-2, journal 0276) | A file renamed `a` → `b` within its directory 0.3 s into the scan's reading of it (`scan_delay_us=1000000`) is answered with the path `b` after the inode is evicted (`drop_caches`), the same as the control renamed after the build; the `moobfs_scan_reread` tracepoint counts at least one repeated reading, or the rename missed the window and the step fails | Renames across directories (covered by `hookrace` and `buildrace`); other timings of the rename inside the reading |
| `LONG_PATH_NAME_PASS: <fs>` | step `longpath`, `tests/longpath.c`, ext4, btrfs and XFS (V3 of journal 0332, fixed in journal 0335) | A file whose name below the mount is about 5,000 bytes (20 directories of 250 bytes; longer than a page and than `PATH_MAX`) is answered by a privileged `QUERY2` with the same line (inode, name cut to 255 bytes, `(truncated)`) after the domain's build and after a write of its attribute through the layer; before the fix the write left the name unknown (`lp-write-dropped-the-name-$fs`) | The answer of `result_path()` from the dentry cache for such a name (still one page; used when the domain's names are stale, and then the domain is built again); names longer than the 1 MiB bound of `ix_dentry_path()`; an unprivileged caller (a name over `PATH_MAX` cannot pass the per-result check) |
| `ATTRLIST_LIMIT_PASS: <fs>` | step `attrlist`, `tests/layer.c padattrs`, btrfs and XFS only (R2-12, journal 0276) | A file planted on the lower with a valid `user.moob.kind` and 300 attributes of 255-byte names (an attribute list over 64 KiB): `moobfs-check` exits 2 and reports "attribute list larger than 64 KiB: left out of the layer's index"; the first `QUERY2` of its domain succeeds, answers the control file of the same kind and leaves the big one out | ext4, which without `ea_inode` keeps a file's attributes in one block and cannot hold such a list; a list that grows past 64 KiB after the build |
| `FAULT_INJECTION_PASS` | `vm/kasan-guest.sh` (KASAN harness only: needs `fail-nth`) | `tests/failnth.c` fails the 1st, 2nd, … N-th allocation of each operation in turn; every failed call returns an error an allocation failure explains, no kernel diagnostic follows, and the index equals the oracle once injection stops. Since journal 0156, also the state a fault leaves: a name created, made or linked on the lower is visible through the layer or absent from both (R2-4); a dropped entry takes its record (R2-8); a file whose attribute replacement failed is answered in another built domain, after a rename, with the lower's value (R2-3). Since journal 0293, `e2fsck -fy` of the ext4 lower afterwards must exit 0 or 1 (`FAULTS_E2FSCK`): ext4 under the layer also gets the faults, and repairs what its own error paths leave | Faults outside allocations (I/O errors of the lower); this root-only marker does not by itself prove T9 |
| `UNPRIV_FAULT_PASS` | `tests/permission-gaps.c faults`, KASAN faults step (journal 0178) | After dropping all uid/gid slots to 1001, plain, ordered and batched QUERY2 on built and fresh domains see only the readable file or return an explained allocation error; a disarmed retry and lower `getxattr` controls verify membership. The targeted run injected 201 real faults over 207 calls; the full KASAN run injected 204 over 210 calls, with zero unexpected outcomes | Every allocation site, other identities or LSMs, I/O faults |
| `RENAMEPATH_FAULT_PASS` | `tests/renamepath-fault.c`, KASAN faults step | An uninjected rename preserves its new path after dentry eviction. A rename with a confirmed allocation failure in path recording returns the new path or `MOOB_RES_PATH_UNKNOWN`, never the old path (R2-6, journal 0170) | ext4, root, one failed allocation; not all rename failure sites |
| `DEADSCAN_PASS` | `tests/deadscan.c`, KASAN faults step | Function tracing observes the first file read after a subdirectory's listing; removing its files and then the directory leaves the domain query successful and empty (R2-10, journal 0170) | ext4, root, one synchronized removal; not every concurrent namespace operation |
| `FALLBACK_FAULT_PASS` | `tests/fallbackfault.c`, KASAN harness only, step `fallbackfault` (finding E of journal 0083, journal 0283) | On ext4, each case on a fresh mount: a domain with a readable file and one below a subdirectory, both answered to uid 1001; root changes the subdirectory to 0700. Without injection, and then with every slab allocation of the test's own task under `moobl_index_perm_changed()` failed (failslab with task and stack filters; failslab's `times` counter must show at least one injected failure, or the case fails), the chmod succeeds and uid 1001's next `QUERY2` returns the readable file and not the one below the subdirectory | That the injected failure was the `xa_store` itself rather than another allocation of that function; other lower filesystems; a chmod that fails |
| `CHECKERROR_PASS` | step `checkerror`, `vm/suite.sh` with `tests/scoped.c` and `tests/query.c` (ADR-0065, journal 0392) | On ext4 (error segments of a live `dm` table over two directory blocks and one external ACL block), XFS and, on 7.3.4, btrfs (the whole device erroring), caches dropped and the fault seen on the lower: a scoped `QUERY2` (one page and paged), `QUERY2_BATCH` and `QUERY3` on a homogeneous domain fail with `EIO`; in a fallback domain, unflagged and scoped, the call succeeds without the files it could not check; the mount-wide `QUERY` as root leaves them out (not on btrfs), and on ext4 a file whose ACL cannot be read (stage `permission`); the tracepoint `moobfs_query_check_error` says which; a query naming another uid's value in a closed directory and one naming no value reply the same; on all three lowers, before the fault, `ELOOP`, `EXDEV` and `ENOENT` leave a result out without error or tracepoint | btrfs under the fault on 6.12 (its metadata is not freed by `drop_caches`, the step says so) and case 3 on btrfs (the listing of the lower root fails first); an error after a labelling LSM's `getxattr` hook (no labelling LSM in the suite's kernels); `EUCLEAN`, `EBADMSG` and errors other than `EIO` |
| `QUERYREPORT_PASS` | step `queryreport`, `vm/suite.sh` with `tests/report.c` (ADR-0063 feature 1, spec §4.8, journal 0393) | On ext4, btrfs and XFS: `GET_INFO` sets `MOOB_FLAG_QUERY_REPORT`; 19 input, batch and cursor cases (`out_flags` set on input in `QUERY2`, `QUERY3` and both requests of a batch, ignored and overwritten; a reserved field and an unknown bit; the flag on the mount root; a batch flagging one request of two; a cursor continuing across the flag); a paging loop that reuses each reply as the next request, with the bit set; `MOOB_QUERY2_OUT_UNEVALUATED` in `QUERY2`, `QUERY2_BATCH` and `QUERY3`, as uid 1001 and as root, flagged and scoped, set exactly while the domain holds a file that fails the homogeneity rule, through `chmod`, a named-user ACL, `chown`, a second hard link, a rename across domains, `unlink` and the removal of the typed attribute, in fallback, at a team domain's first build and after a remount; unflagged replies 0 with the same results; a query naming the unreadable file's value and one naming none reply the same; a scoped caller that may search but not list the domain directory gets `MOOB_QUERY2_OUT_UNEVALUATED` and `MOOB_QUERY2_OUT_UNREPORTED` whatever the domain holds | a labelling LSM; files placed in no domain; concurrent changes during one call |
| `QUERY2_LEAPFROG_PASS: <fs>` | `vm/suite.sh` | `QUERY2` with two or three equality terms, mixed with `EXISTS` and range terms, equals `moobfs-index --domain`, including empty intersections and a type mismatch; paging with limits 1 and 2 returns the full answer, also in fallback mode; the plan check: with a non-equality first term whose values fall as inodes rise, the answer comes in rising inode order, which only the intersection produces | Speed against the plain scan (measured on the benchmark host by loading the Q2b and Q2c modules in turn) |
| `QUERY2_MISSING_BATCH_PASS: <fs>` | `vm/suite.sh` | Terms with `MOOB_TERM_MISSING_OK` (`gt?`, `le?`, `eq?`) equal `moobfs-index --domain` when combined with a plain term in either position, with `order_by` alone, across a type mismatch (not missing) and when paged; `QUERY2_BATCH` with three requests equals the oracle per request, also in fallback mode; a batch on a domain the caller cannot open, on a subdirectory, with nine requests or with one invalid request is refused; `q2invalid` covers term flags, empty and oversized batches, header fields, a batch that must not run when one request is invalid, and a bad pointer, and (journal 0141) each term check next to the valid request it differs from: `EXISTS` with a value, unknown operators, empty, unterminated and malformed names, pad bytes, an invalid second or last term, raw and unknown types, wrong lengths, NaN, bool outside 0/1, `PREFIX` on non-strings, strings longer than the value buffer or with NUL or invalid UTF-8, an "or missing" term that fails its own check, malformed order names and types | Batches under concurrent changes; response time |
| `QUERY3_PROJ_PASS: <fs>, homogeneous and in fallback; moobfs query --values equal to getxattr` | `vm/suite.sh` with `tests/proj.c`, once per lower filesystem (journal 0318) | `MOOB_IOC_QUERY3` as uid 1001: every projected value equals `getxattr` (string, int64, double, bool, time), absent for an attribute the file lacks, a raw attribute and a name no file carries; the results equal `QUERY2`'s on the plain, equality and ordered plans; a small values buffer pages; every invalid request of spec-query-v2 §4.6 is refused, including `ERANGE`, `EFAULT` and a version 3 request sent to `QUERY2_BATCH`; in a homogeneous domain and in a domain in fallback. Since journal 0322 also the CLI: `moobfs query --values` as uid 1001, paged one result per call and ordered, every field equal to `moobfs-attr get` on the lower (raw and missing empty), its `--json` form, a name given twice or five names refused (64), and on a mount without domains the values read with `getxattr` after the mount-wide `QUERY` | Values under concurrent changes; a change made behind the layer (the values are the index's); response time |
| `FALLBACK_CHUNK_PASS: the five newest in fallback gathered <n> candidates in one chunk; past 150 refusals, <m> candidates in <k> chunks` | `vm/suite.sh` step `fbchunk`, ext4 (journal 0319) | In a domain in per-result-check fallback, as uid 1001 with the `moobfs_query_chunk` tracepoint on: an ordered top 5 whose results are readable gathers at most six candidates in one chunk; when the checks refuse the 150 newest files, the first result is the newest readable one and the query takes 2 to 8 chunks of growing size | btrfs and XFS (the chunk logic does not depend on the lower); an inode-labelling LSM as the source of the checks; response time (journal 0319's measurement) |
| `IXYIELD_PASS: query <q> of 4000 notes beside <n> attribute sets had <y> of <c> chunks yield the index lock; every answer equal to the oracle` | `vm/suite.sh` step `ixyield`, ext4 (ADR-0048, journal 0321) | While four loops set an attribute on other files (each set takes the index lock for writing), a whole-mount v1 query of 4000 notes, with the `moobfs_query_chunk` tracepoint on, has at least one chunk end with `yielded=1` within 20 queries, and every answer equals `moobfs-index` | btrfs and XFS (the walk does not depend on the lower); the intersection plan (`leap_collect`), which has the same check but no step of its own; how long a writer waits (the W8 measurement, journal 0321) |
| `BATCH_RUNTIME_ERRORS_PASS` | `tests/batch-errors.c`, run by `vm/suite.sh` before and after fallback on each lower | As uid/gid 1001 with no supplementary groups: nonempty single-query baseline; invalid second request leaves all arrays/headers untouched; fault on the second result leaves a verified earlier result without its updated header; read-only headers fault after all results are copied; a reinitialized valid batch succeeds afterward | Allocation failures, concurrent changes, every possible partial-copy boundary; output from failed calls must be discarded, not consumed as a partial success (journal 0173) |
| `QUERY2_RACE_PASS: <fs>` | `vm/suite.sh`, `tests/query.c race2` | Two query processes share one open file; only the parent prints statistics after validating the child exit status (journal 0171). For 5 s, mode changes, renames, unlink and recreate, files moving to another domain and back, and `chmod` of the domain directory race paged `QUERY2` (limit 7) as uid 1001, cycling the plain, equality and ordered plans: every result is well formed (NUL-terminated, relative, length consistent) and openable unless removed, recreated or denied after the answer; `ESTALE` when the domain switches to fallback restarts paging; afterwards the domain is in fallback, and the answer, paged by 3 or not, equals `moobfs-index --domain` | Absence of all races (5 s of one interleaving per run); duplicates across pages while keys change, which keyset paging allows |
| `LAYER_LOWER_PASS: <fs> reflink=<yes|no>` | `vm/suite.sh`, once per lower filesystem | Everything in `run_lower` for that filesystem: mount contract (no `lower=`, bad `lower=`, stacking on itself all refused), pass-through tests, typed attribute tools (`moobfs-attr`, `moobfs-check` with a planted invalid encoding), index and `QUERY` equal to `moobfs-index` for ten predicates and after rename, directory rename, unlink, removexattr and remount, `noindex` and `index_budget=1M`, isolation, three `fsx` seeds (9000 operations) with the result compared to the lower copy, `nolinks` remount, clean unmount | Durability (that is the lower filesystem's), performance, behaviour with the budget exhausted on large trees |
| `DEMO_PASS: ...` and the `DEMO| ` lines before it | `vm/suite.sh`, once over ext4 after the three lower filesystems | The README demonstration ran as printed: under the default mount options, attributes written through the layer are readable on the lower tree; `QUERY2` as uid 1001 returns its own domain's file and, in a shared domain, only the file every visitor can read; another user's domain gives `EACCES` at `open`; the v1 `QUERY` gives `EPERM` to that user and answers root with all four files; `GET_INFO` counts one heterogeneous file and no fallback domain | Anything beyond those four files; the `DEMO| ` lines are a transcript, not an extra check |
| `SQLITE_RESULT <label>: rows=... integrity=... reads=... missing=[...]` and `SQLITE_VARIANTS: lower=.. alone=.. layer=.. rollback=.. excl=.. again=..` | `vm/suite.sh` | Per-variant counts are printed before any verdict: control on the lower filesystem, WAL alone, WAL with a concurrent reader (twice), rollback journal, `unix-excl` VFS; each helper status checks the final count of 200 rows; integrity and missing-row diagnostics are printed for separate inspection | Behaviour of SQLite builds or page sizes other than the Debian package in the image |
| `SQLITE_CONCURRENT_OK` | `vm/suite.sh` | The control, the WAL-alone run and both WAL-with-reader runs kept all rows (this is the regression for the phase 2e data-loss bug) | Other concurrency patterns |
| `ACCEPTANCE_CLIENTS_PASS` | `vm/suite.sh` | git (three commits, `fsck --strict`, clean status), SQLite as above and the memory-client convention (`remember`) work on the layer over ext4, and `moobfs-check` finds no problem afterwards | The same over btrfs or XFS (acceptance runs over ext4 only) |
| `POWER_LOSS_REPLAY_PASS: marks mkfs m1 m2 m4 end` | `vm/suite.sh` | With the lower ext4 on `dm-log-writes`, replaying the log to each mark on a zeroed disk, running `e2fsck -fn` and mounting the layer shows every memory synced before the mark whole and later ones absent, with `QUERY` counts matching | Crash consistency without the client's `sync` of the parent directory; other lower filesystems; barriers under real hardware |
| `CASEFOLD_REFUSED_PASS` | `vm/suite.sh`, `tests/layer.c cfsetup/cfcheck` | On an ext4 made with `-O casefold`, a casefolded lower directory and every name in it are refused through the layer with `EREMOTE` (in either case, and for `mkdir` and a creation; `EOPNOTSUPP` until journal 0221), a directory casefolded on the lower after the layer entered it refuses every name in it with `ESTALE`, ordinary directories next to it work, an index build skips it, and a casefolded lower root refuses the mount (issue #95); `CASEFOLD_SKIPPED` when the kernel or `mke2fs` cannot prepare casefolding | f2fs and tmpfs lowers |
| `LAYER_SUBVOLUME_PASS`, `NESTED_SUBVOLUME_REFUSED` | `vm/suite.sh` (`btrfs` step), `tests/layer.c svcheck` | A btrfs subvolume below the lower root is listed by `readdir`, and `stat`, `mkdir` and a creation of its name fail with `EXDEV` (journal 0221); it is not entered and not indexed (journal 0083) | Nested subvolumes deeper in the tree; snapshots |
| `STACKCVE_PRIVX_PASS` | `vm/suite.sh` step `stackcve` (`vm/suite-stackcve.sh`) with `tests/stackcve.c privx`, on ext4, btrfs and XFS, both harnesses (roadmap E3, journal 0330; passed on the Debian harness on x86-64 and s390x, 2026-12-12; passed in the full KASAN/lockdep runs of 2026-12-12 and 2026-12-17, journals 0334 and 0345, and in the four CI KASAN legs of PR #235) | The class of CVE-2021-3493 and GameOver(lay) (CVE-2023-2640, CVE-2023-32629): uid 1001 sets `security.capability`, `trusted.*` and another `security.*` name and removes `security.capability` and `trusted.*` on files it owns, once on the lower directly and once through the layer; every call is refused through the layer with the errno the lower gives, the lower files end with the same attributes, and a `user.*` control succeeds on both (ADR-0011 promise 2) | These calls are refused by the VFS on the layer's own inode before the layer's handler runs, so no change confined to `layer/` makes this marker fail: it pins the behaviour, it guards no layer check (journal 0330). Labelling LSM policies |
| `STACKCVE_STALE_PASS` | Same step, `tests/stackcve.c stale` (journal 0330; passed on the Debian harness on x86-64 and s390x, 2026-12-12; passed in the full KASAN/lockdep runs of 2026-12-12 and 2026-12-17, journals 0334 and 0345, and in the four CI KASAN legs of PR #235) | The class of CVE-2020-16120 (no check against the real file), of CVE-2023-0386 (metadata written on behalf of a user) and of CVE-2015-1328 (creation without a check), with the layer's cached inode made stale: uid 1001 holds descriptors and dentries, root changes the lower directly (`chmod 0600` of a readable file, `0644` of a writable one, `chown 0` of three files of uid 1001, `chmod 0755` of a `0777` directory); a reopen through `/proc/self/fd` and an open by path give `EACCES`, `fchmod` to set-user-ID, an access ACL and `FS_IOC_SETFLAGS` give `EPERM`, creations give `EACCES`, and the lower is unchanged. Negative rounds (journal 0330, run on s390x): `moobl_permission()` judging the layer's inode (`generic_permission`, with `-ECHILD` for `MAY_NOT_BLOCK`, since layer inodes have no `.get_inode_acl`) fails the reopens; `notify_change()`, `vfs_set_acl()` or `vfs_fileattr_set()` on the lower under the mounter's credentials fails the matching case (the `notify_change()` round on s390x, journal 0330; the `vfs_set_acl()` and `vfs_fileattr_set()` rounds on 6.12.111 and 7.3.4, journal 0402, each failing case 6 or 7 only). The creation case is isolated by a round that judges directories on the layer's inode and creates as the mounter: case 8 alone fails (journal 0402, 6.12.111 and 7.3.4). The mode judges every case before failing and names the failing ones | Changes behind the layer to ACLs and LSM labels; directories other than the creation case |
| `STACKCVE_USERNS_PASS` | Same step, `tests/stackcve.c userns` (journal 0330; passed on the Debian harness on x86-64 and s390x, 2026-12-12; passed in the full KASAN/lockdep runs of 2026-12-12 and 2026-12-17, journals 0334 and 0345, and in the four CI KASAN legs of PR #235) | The shape of CVE-2023-0386 (an owner unmapped in the caller's namespace) for the root of a user namespace mapped to uid 1001: `fsetxattr(security.capability)` on a file whose owner became uid 1002 behind the layer is refused and the lower gets no capability (negative round: the lower `vfs_setxattr()` under the mounter's credentials fails it); on its own file the layer stores at most what the lower stores directly (a v3 capability with root 1001), never a v2 one. The two outcomes on its own file are printed: the layer refuses with `EINVAL` what the lower accepts, as predicted from the 6.12 source and seen in the 2026-12-12 runs (journal 0330, open question) | Namespaces with more than one mapped uid; idmapped mounts (refused, `IDMAP_REFUSED_EINVAL`) |
| `STACKCVE_DEPTH_PASS: ... overlay: <outcome>` | Same step, once (journal 0330; passed on the Debian harness on x86-64 and s390x, 2026-12-12, with overlay "not tested"; passed in the full KASAN/lockdep runs of 2026-12-12 and 2026-12-17, journals 0334 and 0345, whose kernel has overlayfs; the overlay outcome there is not recorded) | The class of CVE-2016-1583 (stacking on procfs) under R-LOWER-3 of `docs/research-stacked-fs-kernel-rules.md`: `lower=/proc` is refused with "maximum filesystem stacking depth exceeded" (procfs sets the maximum depth); where the kernel has overlayfs, a layer over an overlay over ext4 (depth 2) is accepted and a layer over an overlay over a layer (depth 3, which the same-type check does not see) is refused with the same message; the suffix says when overlayfs was absent or could not stack on the layer. Negative round: without the depth check of `moobl_fill_super()` the step fails at `sc-proc-accepted` | sysfs and other pseudo filesystems as the lower (accepted or not, unspecified; journal 0330); the Debian guest has no overlayfs module staged, so there only `/proc` is tested |
| `STACKCVE_CAPRM_PASS` | Step `stackcve` since 2026-12-30 (journal 0402), or `stackcverm` alone when named (`MOOB_ONLY=stackcverm`), `tests/stackcve.c caprm` on ext4 (journal 0330; run on x86-64 and s390x, 2026-12-12: fails at `scrm-caprm`, as predicted; passes since the fix of journal 0334, 2026-12-12; passed on 6.12.111 and 7.3.4 on 2026-12-30, journal 0402) | Proves that the root of a user namespace mapped to 1001 cannot remove `security.capability` of a file whose owner became 1002 behind the layer, as the lower refuses it. From the 6.12 source it was predicted to fail on the layer of that day (`moobl_xattr_set()` removes `security.capability` with the mounter's credentials after a check against the layer inode's stale owner), so it was kept outside the full suite; journal 0334 fixed it (the removal now follows the lower inode as it is) and the step passed in a VM on 2026-12-12, but it still runs only when named | Anything when not named |
| `IO_ERROR_INJECTION_PASS` | `vm/suite.sh` | With `dm-flakey error_writes` under the lower ext4, write errors reach the caller, nothing crashes, and after the device heals `e2fsck` and `moobfs-check` are clean and the earlier memory is intact | Read-error paths; errors on btrfs or XFS |
| `FUSEFLUSH_PASS` | `vm/suite.sh` step `fuseflush` with `tests/fuseflush.c`, both harnesses (journal 0323) | Review item M8.3: a file of a FUSE lower that logs the uid of each `FUSE_FLUSH`, opened and closed through the layer by uid 1001; every flush must carry uid 0, the mounter's (`moobl_flush()` under `override_creds()`). Without the override (negative round, never committed) the flush carries uid 1001 and the step fails at `ff-caller-creds` | A FUSE lower is unsupported (`docs/compatibility.md` §1.4); it stands in only to observe the call. `FUSEFLUSH_SKIPPED` on a kernel without `/dev/fuse` |
| `DIRSTALL_PASS` | `vm/suite.sh` step `dirstall` with `tests/dirstall.c`, on ext4, btrfs and XFS, both harnesses (journal 0278) | Finding V-c of journal 0114: in a domain checked per result, root's `getdents64` of `D/a` stalls on a userfaultfd fault in its buffer while it holds the directory's lock, a creation in `D/a` queues behind it, and `a/f`'s dentry is dropped; a query of `D` by uid 1001 then waits on that lock (checked: still waiting), a query after a directory rename in `D` rebuilds it, and a query of `E` by uid 1002 answers within 3 s. After the release the reader, the creation and both queries of `D` finish, both with `top` and `a/f`. With `query_sem` held across the checks, as before journal 0116 (negative round, never committed), the step fails at `ds-other-user-held-up-by-a-check-waiting-on-a-directory-lock-ext4` | An unprivileged stall: the test runs as root, whose userfaultfd traps kernel faults; an ordinary user under `vm.unprivileged_userfaultfd=0` would need another blocking buffer (a FUSE-backed mapping), not exercised. That the waiting query itself is bounded: it waits as long as the reader, by design (journal 0116, Limitations) |
| `MULTIMODE_PASS: ...` | step `multimode`, `vm/suite-multimode.sh` with `tests/multimode.c`, ext4, btrfs and XFS (roadmap E4, journal 0331; first run on s390x, 2026-12-12: passed on ext4 and btrfs and failed on XFS, where the layer reported a stale size for directories; `moobl_getattr()` now reports the lower's `getattr` size (journal 0331, section "Fix"), and with that fix the step passed in the full `make vm-test` and KASAN/lockdep runs on x86-64 of 2026-12-12 and 2026-12-17, journals 0334 and 0345; the failing round is the first run, without the fix; on 2026-12-18 it passed on all three on x86-64 under KVM and under KASAN/lockdep, and its negative round, with the fix reversed, failed on XFS (journal 0358)) | One fixed script of 87 operations (create, write, append, rename and `renameat2`, link, unlink, rmdir, chmod, chown, typed and plain attributes, readdir, shared `mmap` write, truncate, `fallocate`, `mkfifo`, `O_TMPFILE`), as root, gives the same results, errno values and final tree (names, types, modes, owners, link counts, sizes, content hashes, `user.*` and `trusted.*` values) on the plain lower and through the layer, and on a read-only bind mount and through the layer over it, apart from the differences `tests/multimode.c` lists with their source (each printed as `MULTIMODE_EXPECTED`); the layer's view equals the lower's after unmount; the read-only fixtures are unchanged | Other uids; timestamps, block counts, inode numbers, `security.*`; the layer stacked on itself (refused at mount, so no mode) |
| `MOOBFS_ACCEPTANCE_PASS: ...` | `vm/suite.sh` | The whole acceptance block plus module unload and a clean `dmesg` scan | See the rows above |
| `MOOBFS_LAYER_PASS: ...` | `vm/suite.sh` | The three `LAYER_LOWER_PASS` lines, acceptance, unload, clean `dmesg` | KASAN/lockdep when printed by the Debian harness |

The binary `tests/ipc.c` (`IPC_PRIMITIVES_PASS`: fcntl locks and shared mmap
coherence between two processes) is built and staged but is not currently
invoked by `vm/suite.sh`; it was used during the phase 2e investigation
(journal 0015).

### QUERY2 against the lower's own permission decision (journals 0116, 0215)

`MOOB_ONLY=permmatrix make vm-test` runs `tests/permmatrix.c` on ext4, btrfs
and XFS (ext4 only until journal 0233); the full suite includes it too. Twelve
seeds plant random modes, owners and groups, and named-user access ACLs on some
files and directories; the oracle is the lower kernel
(`getxattr` and a listing of each directory on the way, with the identity's
credentials), not a copy of the rule.

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `PERMMATRIX_PASS identities=... mismatches=0` | For one seed, no identity gets a file the lower would refuse it, from the partition and again in fallback mode (per-result checks) after a chmod through the layer | Shapes outside the seeds; default ACLs; SELinux labels on the lower |
| `QUERY_BUILD_MOVED_PASS` | Inside this step: a search-only directory renamed during the domain's first build stays out of the partition | Other renames during a build |
| `PERMMATRIX_STEP_PASS: <fs>, ...` | On that lower: the twelve seeds, counts showing that they met cases the rules before journals 0116 and 0215 got wrong, and the three fixtures for a search-only directory made through the layer after the build, created in a built domain and renamed during the first build, and (journal 0242, mutants M22 and M23) a passing directory with an attribute and 600 files moved during the first build below a 0700 directory, kept out of 1001's answer | A complete suite by itself |

### QUERY2 while permissions change (security roadmap S15, journal 0250)

`MOOB_ONLY=permchurn make vm-test` runs `permmatrix churn` on ext4, btrfs and
XFS; the full suite includes it. Each seed plants the tree of `permmatrix`
(and a directory two levels down), then mounts the layer four times; each mount
runs a number of seeded operations through the layer (chmod, chown, setfacl,
rename, link, unlink), as root, as the owner concerned or as another identity,
and after each one sends `QUERY2` as the nine identities. The second and fourth
mounts set `scan_delay_us` while a build runs (at the mount and after a
directory rename) and land operations in it. The oracle is again the lower
kernel as that identity: every returned path must name the returned inode and
be reachable; every reachable file the rule admits must be returned, except
files whose answer depends on history the rule leaves open (a second name since
the mount, a directory above them changed or renamed, an operation during a
build), which are checked for leaks only. Multiple names are recorded before the first
build and before operations, so an unlink cannot erase that history before the check. The default run is six fixed seeds of
24 operations per mount; `MOOB_PERMCHURN=SEEDS,STEPS[,FIRST]` (passed to the
guest by `make vm-test` and `vm/kasan-local.sh`) runs a longer one.

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `PERMCHURN_PASS seed=... mismatching_steps=0` | For one seed: after every operation, no identity got a path the lower would not let it reach or a path naming another inode, and none missed a reachable homogeneous file outside the history-dependent cases; the counts say how many operations were done, by users, during builds | Operations other than the six; more than one domain; default ACLs; concurrency between users other than during a build |
| `PERMCHURN_STEP_PASS: <fs>, ...` | On that lower: every seed passed, and some operations were done by users and some during a build | A complete suite by itself |

### The index compared with the lower after every change (security roadmap S16, journal 0271)

The module parameter `selfcheck` (ADR-0033; tests only, off by default, writable by root) makes
the module read a file again from the lower filesystem after each update main.c applies to the
index (a typed attribute set or removed, a rename, a link, a chmod, chown or access ACL) and after
each file a build or an adoption reads. It compares the file's typed attributes and its
partition, computed from the lower tree alone rather than by the code that placed it, with its
record, logs `moobfs_layer: selfcheck: ...` on a difference and counts in the read-only
parameter `selfcheck_counts` (`checks=... differences=... inconclusive=...`). A reading that an
update of the same file or a rename overtakes is not conclusive; a difference counts only when
three readings in a row show it. The partition is not compared while the domain says its
placements are not current (a directory renamed since or during its build, before the build
scans it again), when no answer comes from the partition. It never changes the index.

`MOOB_ONLY=selfcheck make vm-test` runs the permchurn workload (seeds 1 to 3, 24 steps per mount)
on ext4, btrfs and XFS with it on; the full suite includes the step. `MOOB_SELFCHECK=1` (passed
by `make vm-test` and `vm/kasan-local.sh`) turns it on for the whole suite.

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `SELFCHECK_PASS: ... N self-checks, no difference, M not conclusive` | Under the permchurn workload, every record checked after an update or a build had the lower's typed attributes and a partition the rule allows, and more checks were conclusive than not | Defects inside `reach_ok()`, `target_ok()` or `ext_acl()`, which the check shares (mutant M01 passes it, journal 0271); updates it does not follow (an unlink that leaves other names); records it is not shown |
| `SELFCHECK_SUITE_PASS: ...` | The whole suite ran with the check on and found no difference | The same limits |

### Decisive permission and independent-oracle checks (journal 0172)

`MOOB_ONLY=permgaps make vm-test` runs `tests/permission-gaps.c` on ext4,
btrfs and XFS; the full suite includes it too. Child processes drop all uid/gid
slots and supplementary groups before opening query descriptors.

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `TARGET_EXEC_PASS` | uid 1001 opens a readable/non-searchable domain successfully, then QUERY2 and QUERY2_BATCH return EACCES; a searchable domain succeeds | Every ACL or namespace configuration |
| `TRUNCATED_PERMISSION_PASS` | With 70 potentially matching hidden candidates, counts and `truncated` reflect readable results only; zero, exact-limit and overflow controls in v1, QUERY2 plain/intersection/ordered asc/desc | Timing channels; arbitrary concurrent permission changes |
| `ATTRIBUTED_DIRECTORY_PASS` | Attributed directories, including a readable/non-searchable final component, agree with lower `getxattr` before and after fallback | Every directory/ACL shape |
| `INDEPENDENT_ENCODING_PASS` | 18 fixed byte/mode/owner fixtures have the expected membership without calling `common/attr.c`; both v1 and QUERY2, uid 1001 | An independent validator of every encoding or randomized hostile input |
| `PERMISSION_GAPS_PASS: <fs>` | The four checks above completed on that lower | A complete suite by itself |
| `UNPRIV_RELEASE_PASS` | The release step queries as uid 1001 before a verified shrinker release and after rebuild, comparing public/hidden controls with the lower | Allocation-fault behavior is checked separately by `UNPRIV_FAULT_PASS` in the KASAN faults step |

`HOSTILE_LOWER_PASS` retains its randomized shared-validator comparison. The
fixed independent fixtures supplement it; they do not make its oracle independent.
`FAULT_INJECTION_PASS` remains the root-only marker. The separate
`UNPRIV_FAULT_PASS` covers T9's allocation-fault cases on the dedicated host
([journal 0178](history/0178-unprivileged-allocation-fault-queries.md)); its
targeted and full KASAN runs passed. The native `make vm-test` suite passed
separately; it does not itself inject T9 allocation faults.

### Domain renamed while a build waits to start (issue 110, journal 0174)

`MOOB_ONLY=rootpath make vm-test` runs `tests/rootpath-race.c` on ext4, btrfs
and XFS; the full suite includes it too. A mount-wide QUERY holds a domain's
build mutex while a QUERY2 on that domain waits for it, and the domain
directory is renamed meanwhile. The files are planted on the lower and the
caches dropped, so the answer of the next mount-wide QUERY comes from the
names the build recorded. The waiting QUERY2 starts once the build counter
shows the part outside the domain built, not after a fixed wait (journal 0233).
Up to four attempts per lower; an attempt that misses the interleaving is
inconclusive, never a pass, and the next one plants twice the files (10 000,
then 20 000, 40 000 and 80 000) where the lower has the inodes for them (the
64 MiB ext4 image has 16 384, so ext4 stays at 10 000).

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `ROOTPATH_RACE_PASS` | After that interleaving (QUERY2 seen in `D` state while the holder builds, rename before the holder returned, a build by the waiter counted), the mount-wide QUERY returns every attributed file, under the new name, each resolving to its inode | The unwidened microsecond window, or renames of a directory above the domain |
| `ROOTPATH_PASS: <fs> (<n> files, attempt <k>)` | The check above passed on that lower, at the size and attempt named | A complete suite by itself |

The holder may fail with `EAGAIN`, the documented answer of a v1 QUERY whose
domain is taken down while it checks results (`query_repin()`).

### Concurrent index-budget refusals (issue 111, journal 0175)

`MOOB_ONLY=overbudget make vm-test` runs `tests/overbudget-race.c` on ext4,
btrfs and XFS; the full suite includes it too. The fixture alternates queries
between two domains that each fit the budget alone but cannot coexist, while
four other domains are rebuilt after renames. It makes at least 30 alternating
queries per lower, subject to a sixfold time cap.
Journal 0179 records a native KVM negative reproduction and a local correction
for a busy oldest release candidate, followed by passing complete Docker VM,
native KVM and KASAN runs. The KVM wrapper was a dedicated-host cross-check;
`make vm-test` remains the reference invocation.

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `OVERBUDGET_RACE_PASS` | At least 30 queries of the two fitting domains completed without `ENOMEM` or an unexpected error; prints `EAGAIN`, `ENOMEM` and other-error counts | Every possible thread schedule; `EAGAIN` is tolerated during concurrent rename activity |
| `OVERBUDGET_PASS: <fs>` | The fixture passed on that lower | A complete suite by itself |

### KASAN harness (`vm/kasan-guest.sh`)

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `MOOBFS_KASAN_PASS: ...` | The full `vm/suite.sh` passed on upstream 6.12.116 with KASAN (generic, inline, vmalloc), UBSAN bounds, `PROVE_LOCKING`, `DEBUG_ATOMIC_SLEEP`, `DEBUG_LIST`, `DEBUG_VM`, `PROVE_RCU`, and since journal 0237 `FORTIFY_SOURCE`, `HARDENED_USERCOPY`, `SLAB_FREELIST_HARDENED`/`_RANDOM`, `BUG_ON_DATA_CORRUPTION`, KFENCE, `SCHED_STACK_END_CHECK` and `DEBUG_OBJECTS` (`_FREE`, `_RCU_HEAD`), and `dmesg` contains none of `BUG: KASAN`, `KASAN:`, `BUG:`, `Oops:`, `WARNING:`, `possible circular/recursive locking`, `INFO: task/rcu`, `UBSAN:` | KMSAN (not enabled); `init_on_alloc`/`init_on_free` (off here on purpose, on in the Debian 6.12.113 job); data races (KCSAN runs separately, `kcsan.yml`, journal 0127); code paths the suite does not reach; other kernel versions |
| `MOOBFS_VM_FAIL: kernel diagnostics under KASAN/lockdep` | The suite passed but `dmesg` had a diagnostic; `build/vng/dmesg.txt` has it | — |
| `MOOBFS_VM_FAIL: missing <tool> on the host` / `missing disk /dev/vdX` | Environment error before the suite started | — |

### Interoperability test (`vm/interop-guest.sh`, `interop.yml`)

On demand only, never a required check (journal 0140). A plain build of the pinned 6.12.116
kernel under virtme-ng, one layer mount over ext4. Each check prints `INTEROP_OK: <step>` or
`INTEROP_CHECK_FAIL: <step>`; `INTEROP_OBSERVED:` lines record what the tools show of the typed
encoding and are not judged.

| Marker | Proves | Does not prove |
| --- | --- | --- |
| `INTEROP_PASS` | Every step below passed: `einval-plain-moob` (setfattr of a plain or empty value under `user.moob.*` fails with `EINVAL`, nothing reaches the lower), `hex-typed-write` (a value with the type byte in hex is accepted and read back by `moobfs-attr`), `hex-layer-equals-lower` and `-final` (`getfattr -e hex` prints the same attributes and bytes through the layer and on the lower), `xdg-tags-roundtrip` (set, replace and remove `user.xdg.tags`, seen identically on both sides), `fselect-has-xattr` and `fselect-xdg-value`, `cshatag-ok`, `cshatag-outdated`, `cshatag-corrupt` (content changed with the mtime restored, exit 5) and `cshatag-keeps-typed`, `recoll-moob-field` and `recoll-xdg-fields` (field searches over `[xattrtofields]` find exactly the right files), `kernel-log` (no `BUG:`, `Oops:`, `WARNING:` or panic in `dmesg`) | KFileMetaData (run and recorded when its helper builds, `INTEROP_SKIP: kfmd` otherwise); Baloo's indexer and Dolphin; numeric search of typed values; other lower filesystems; KASAN |
| `INTEROP_FAIL: <steps>` | Lists every failed step; `setup (<what>)` when the mount, the module or a required tool was missing | — |

### Failure marker

`MOOBFS_VM_FAIL: <step>` names the failing step as written in the `fail` call
(for example `query-eq-btrfs`, `iso-leak-1001-xfs`, `lw-check-m2`). Search the
step name in `vm/suite.sh` to find the exact command. `vm/init` appends the last
60 lines of `dmesg`; `vm/kasan-guest.sh` appends 80 and saves the full
`dmesg.txt`.

## 4. Reading the logs

`build/vm/` (Debian harness):

| File | Purpose |
| --- | --- |
| `console.log` | The whole guest console; search for `_PASS`, `MOOBFS_VM_FAIL:` and `SQLITE_` |
| `environment.txt` | Kernel, compiler, QEMU, package versions and SHA-256s of what was booted |
| `kernel.config` | Exact tested kernel configuration |
| `image-report.json` | `fsck.moobfs` report of the M1 fixture: inodes, shared object, offsets, hashes |
| `shared.img`, `moobfs.ko`, `moobfs_layer.ko`, `initramfs.cpio.gz` | Image, modules and guest filesystem used |

`build/vng/` (KASAN): `console.log`, `dmesg.txt`; the kernel configuration is
`build/linux/.config`. In CI both sets are uploaded as artifacts
(`native-vm-evidence` for 30 days, `kasan-evidence`).

Expected noise that is **not** a failure:

- rejection messages for the 15 malformed M1 images and for the `remount,rw`
  attempt (the test asserts they are rejected);
- `mount` failures for the three invalid layer mounts at the start of the suite
  (no `lower=`, nonexistent lower, stacking on itself);
- the lines `note: a temporary file survived the crash at <mark> (allowed)` and
  `note: writes were absorbed by the page cache before the device reported errors`;
- unsigned/out-of-tree module taint messages;
- `SQLITE_RESULT` lines for `layer-rollback` and `layer-wal-unix-excl` with a
  nonzero exit code are printed for information; the verdict uses `lower`,
  `alone`, `layer` and `again` only. Concurrent `reader error` messages are also
  informational in the current helper: its return status checks the final row count.
  Inspect the printed integrity and missing-row fields separately; a passing suite does
  not claim that every concurrent read completed without `SQLITE_BUSY` (journal 0253).

A failure is: `MOOBFS_VM_FAIL:`, a missing required final marker, QEMU exiting
nonzero (including the 3600-second timeout), or in KASAN any of the `dmesg`
patterns above. **QEMU exit 0 alone does not prove success:** `vm/init` powers
off on both failure and success. `vm/in-container.sh` requires exit 0, all three
full-run markers (`MOOBFS_VM_PASS`, `MOOBFS_LAYER_PASS`,
`MOOBFS_ACCEPTANCE_PASS`) and no `MOOBFS_VM_FAIL`; a requested partial run
requires `MOOBFS_ONLY_PASS` in place of the two layer/acceptance markers.

Read these coverage exclusions even when the aggregate marker passes:

| Console result | Coverage actually obtained |
| --- | --- |
| `CASEFOLD_SKIPPED` | No casefold-refusal test: kernel or `mke2fs` cannot prepare the fixture |
| `STALL_SKIPPED` | No stalled-FUSE test: `/dev/fuse` is unavailable; KASAN has FUSE built in |
| `DIRSTALL_SKIPPED` | No stalled-directory-reader test: the kernel has no `CONFIG_USERFAULTFD` (the KASAN fragment sets it since journal 0278; the KCSAN one does not) or the caller cannot trap kernel faults |
| `DOMAINRECS_PASS` | `MOOB_ONLY=domainrecs`: 200 domain directories created, queried and removed on btrfs and on ext4 leave no domain record (`domain_records` test counter) and each new one answers with its own files; 50 chmod-then-rmdir leave no fallback mark; `QUERY2` through a removed directory's descriptor returns `ENOENT` and records nothing (issue #113, journal 0210) |
| `DOMAINREUSE_PASS` | `MOOB_ONLY=domainreuse`: on ext4, XFS and btrfs, domains of uid 1001 removed on the lower; a new directory with a removed domain's inode number answers `QUERY2` of uid 1002 with nothing, whether `QUERY2` or the mount-wide `QUERY` comes first (the latter drops the removed file's entries), and a new file with a removed file's number in another built domain does not match the removed file's values (GHSA-756j-cgwq-gvwm, journal 0216) |
| `MINACL_PASS` | `MOOB_ONLY=minacl`: on ext4 only (debugfs plants the fixtures), two minimal access ACLs written on the unmounted filesystem, one equal to the mode `0644` and one refusing others; `QUERY2` of uid 1001 answers the first and leaves out the second and a named-user ACL, returns nothing uid 1001 cannot read, and equals `moobfs-index --domain`, `moobfs-check --domain-depth` and, when the guest has `python3` (KASAN), the Python scan (journal 0222); then (journal 0242, mutant M11) a file whose ACL debugfs wrote raw with a wrong version, so that every read of it fails with `EINVAL`, renamed through the layer into the built domain, is left out of uid 1001's answer |
| `IXLOCK_PASS` | `MOOB_ONLY=ixlock`: on ext4, while one domain build and then another hold the index lock for writing (test parameter `scan_hold_us`, 2.5 s per file, 3 files each, measured from 1 s into the build), 8 layer inodes of a third domain, which have no index record, are instantiated during the first build and evicted with `drop_caches` during the second, each in under 1 s; then, during a third and a fourth build, the same for the 8 files of a domain built first, which have a record; each build is still running when its measurement ends, and the built domain's answer is unchanged after (issue #117, journals 0223 and 0295) |
| `DCNAME_PASS` | Every run, after `ixlock`: on ext4, on a mount without domains (a linked file is left out of a domain), a file with two hard links, built once; with the layer's caches dropped and only the name the build did not record looked up through the layer, the mount-wide `QUERY` names the file by that name, from the dentry cache (journal 0295, ADR-0038) |
| `LANDLOCK_PASS` | Every run, after `ixlock`: on ext4, as uid 1001 under `tests/landlock_run.c` (directory listing beneath one tree, file reads beneath a subdirectory and the program's directory; `/proc/self/mountinfo` checked to be unreadable), `moobfs query` on a domain gives the same answer as without the sandbox and as `moobfs-index --domain`, in text and JSON; a directory that is not a domain and a path off the layer give exit 69 as without it; `moobfs info --json` on the mount root equals the unconfined output with `index_build_work` and `index_idle` `null`, and `info` from a domain directory finds the mount root; on a mount without domains the root still answers the mount-wide `QUERY` (issue #167, journal 0230) |
| `SANDBOXQUERY_PASS` | Every run, after `landlock` (ADR-0053 option A, journal 0346): documented behavior, asserted so that a change is noticed. On ext4, uid 1001's homogeneous domain with `pub/` and `sec/`: under `tests/landlock_run.c` (listing beneath the domain, file reads beneath `pub/`) `open()` of `sec/s0` fails with `EACCES`, yet `moobfs query --values` (`QUERY3`) names both files of `sec/` with their values; under `tests/sandbox_run.c`'s seccomp filter `QUERY2`, `QUERY2_BATCH` and `QUERY3` fail with `EPERM`, also with bit 32 of the command set, while both files are read; a tmpfs over `sec/` and `/dev/null` bound over `pub/p1` leave the homogeneous answer whole (recorded exception R1) and, after a `chmod` puts the domain in fallback, are left out; a tmpfs over the domain directory leaves nothing to query (`ENOTTY`). Run so far only under KASAN on s390x, Linux 7.3.4 |
| `SANDBOXQUERY_LANDLOCK_SKIPPED`, `SANDBOXQUERY_SECCOMP_SKIPPED` | That part of `sandboxquery` not tested: the kernel has no Landlock, or the helper has no architecture check for this build (x86-64, arm64, s390x and riscv64 have one) |
| `PATHLSM_PASS` | Every run, after `sandboxquery` (hypothesis H5, journal 0349): on ext4, btrfs and XFS, uid 1001's domain with `pub/` and `sec/` (`sec/s0`, `sec/s1`, `sec/deep/s2`). `tests/sandbox_run.c landlock-query` opens the domain directory, then confines itself with Landlock to `pub/` (`READ_FILE` and `READ_DIR`), so `sec/`, `sec/deep` and the domain directory cannot be opened or listed and their files cannot be read (`EACCES`); on the descriptor opened before, `QUERY2`, `QUERY2_BATCH` and `QUERY3` still name the three files of `sec/` with their `codename` values, byte for byte as unconfined, in a homogeneous domain and, after a `chmod` of `pub/`, in fallback. Then mode `000` on `sec/deep` removes `s2` from the fallback answer, confined and unconfined: the per-result check decides by mode bits, not by Landlock. Run so far only under KASAN on s390x, Linux 7.3.4 |
| `PATHLSM_SKIPPED` | No `pathlsm` test: the guest kernel has no Landlock |
| `HIDINGMOUNT_PASS` | Every run, after `pathlsm` (hypothesis H4, journal 0350): today's behavior of hiding mounts, pinned as passing (the opt-in step `mounthide` states the same exception, R1, as a failure). On ext4, btrfs and XFS, uid 1001 owns two domains made on the lower before the mount: `dom` (`pub/p0`, `pub/p1`, `sec/s0`, `sec/s1`, `sec/deep/s2`) and `own` (`own/o0`). Each query runs in a private mount namespace (`unshare -m --propagation private`) where root mounts the hiding mount, then `tests/sandbox_run.c landlock-query`, unconfined, as uid 1001, issues `QUERY2`, `QUERY2_BATCH` and `QUERY3`. A tmpfs over `dom/sec` (the mount's first query, so the domain is built under it) and an empty mode-000 directory bound read-only over `dom/sec` (a stand-in for `InaccessiblePaths=`) make the files of `sec/` unopenable (`ENOENT`, `EACCES`), yet the homogeneous answer names them with their `codename` values; after a `chmod` of `pub/` puts `dom` in fallback, both mounts leave them out. A tmpfs over `dom` gives `ENOTTY` to the three ioctls, homogeneous and in fallback; a tmpfs over the layer root leaves no domain to open; a tmpfs over `own` hides `own` while `dom` answers whole. The guest's own namespace is checked to keep no mount below the layer. Run so far only under KASAN on s390x, Linux 7.3.4 |
| `SCOPEDQUERY_PASS` | Every run, before `pylib` (roadmap E14, ADR-0054, spec §4.7, journal 0354): `MOOB_QUERY2_F_SCOPED` on ext4, btrfs and XFS (`tests/scoped.c`). 49 invalid-input, error-order and cursor cases; a scope held from before a `setuid` is refused without search on the domain directory, read on the scope, or read and search on a directory between them, and search alone on the domain directory is enough; Landlock beneath the scope; a bind mount of the scope; mounts inside the scope left out (R1 closed for scoped answers); scoped answers equal to the filtered unflagged answer on a fixed tree, homogeneous and in fallback, and to `moobfs-index --domain` on a random tree (seed printed); a `RENAME_EXCHANGE` race of the scope with a sibling gives no file of the sibling, and with caches dropped no result without a name. Run locally on the harness's Debian 6.12 guest and under the 6.12.116 KASAN kernel (journal 0354), then in PR 245's CI on Debian 6.12.111, 6.12.113, 6.12.115, 7.3.3 and 7.3.4 and Ubuntu 7.0.0-43, and under KASAN/lockdep on 6.12.116, 7.0.14, 7.3.3 and 7.3.4 (journal 0364), x86-64; s390x is exploratory. Since journal 0362 the step also checks the C tool: `moobfs query --scoped` on every scope, one result a page and with values, equals `moobfs query` on the domain filtered and re-rooted, as root and as uid 1001, homogeneous and in fallback; an unscoped query below the domain names `--scoped`; above the domain depth and with domains off the scoped one exits 69 without the mount-wide fallback. That version of the step ran first on the s390x guest (Debian 6.12.111, KVM on the LinuxONE host), with three negative rounds, and on x86-64 under KVM (journal 0362); in PR 248's CI it passed on the six native kernels above and under KASAN/lockdep on 6.12.116 (the 7.x KASAN legs were still running when journal 0364 was written) |
| `CROSS_MACHINE_PASS` | Only with `MOOB_CROSS=DIR MOOB_ONLY=crossmachine`, never in a full run: the lower disks are ext4, btrfs and XFS images written on another machine by `vm/cross-machine.sh` (with its hashes, checked first, and `CROSS_FSCK_PASS` from `vm/in-container.sh` for the M1 image's `fsck.moobfs` report); the kernel's QUERY2 and v1 answers, this machine's `moobfs-index` and `moobfs-attr list` through the layer equal the writing machine's, and the M1 image's files their hashes there (journal 0280: written on x86-64, read on s390x) |
| `LANDLOCK_SKIPPED` | No CLI-under-Landlock test: the guest kernel has no Landlock (the KASAN kernels printed it until journal 0280 enabled Landlock in `vm/kasan.config`) |
| `PYLIB_SKIPPED` | No Python library test: the guest has no `python3` (the `vm-test` initramfs); the KASAN guest boots the host's root and runs it, ending in `MOOBFS_PYLIB_PASS` (since journal 0322 also the values of `QUERY3`, raw and through `Domain.query(values=...)`, equal to `getxattr` on the lower; since journal 0361 preceded by `MOOBFS_PYLIB_SCOPED_PASS`, the scoped queries through `moobfs.Scope` and the MCP server's `--scope` against the unscoped answer below the scope, their cursors, errors and permissions); since journal 0209 the KASAN job runs only for kernel-side changes, so a change to `python/` alone is checked by `make pylib-test` and not by this step |
| `LOWERRO_PASS: ... idmapped lower: not tested ...` | Read-only/freeze checks ran, but an idmapped bind lower could not be created; only `idmapped lower: refused` proves that case |
| `ipc` binary present | Built/staged only, not invoked by the suite; no `IPC_PRIMITIVES_PASS` evidence |

`tests/notify.c` is a standalone investigation helper, not built by
`vm/build-tests.sh` or invoked by this suite; `tests/landlock_run.c` is built and
run by the step `landlock` since journal 0230, and with `tests/sandbox_run.c` by the step
`sandboxquery` since journal 0346; `tests/sandbox_run.c` also by the steps `pathlsm` since journal 0349 and `hidingmount` since journal 0350. `faults` is exclusive
to the KASAN harness; a full Debian run does not execute `failnth`,
`renamepath-fault` or `deadscan` scenarios merely because their binaries compile.

Correction dated 2026-10-21 (journal 0171, issue 114 T11): clarify the guest
poweroff verdict and optional skips; the QEMU guard has been 1200 seconds since
journal 0153. `ipc` is compiled by the shared build list, as already recorded
above; it is execution that is absent.

## 5. Running a single test

`MOOB_ONLY=<step> make vm-test` runs selected named steps of `vm/suite.sh` in a
disposable VM and stops at the first failure. It ends in `MOOBFS_ONLY_PASS`,
which is partial evidence, not a substitute for the complete suite. The step
names are checked by `vm/suite.sh` before the guest starts.

Correction dated 2026-10-20: this section previously said the switch was only
planned, although section 6 and the suite already described and implemented it.

## 6. KASAN locally and in CI

While developing, `MOOB_ONLY="btrfs powerloss" make vm-test` (or the same variable before
`sh vm/kasan-local.sh`) runs only those steps of `vm/suite.sh`; the accepted
names are listed in its `MOOB_ONLY` validation. Such a run ends in `MOOBFS_ONLY_PASS` and is not
evidence for a pull request.

The complete `ext4`, `btrfs` and `xfs` steps include `tests/fcntl-flags.c`:
after clearing `O_APPEND` with `F_SETFL`, a positional write must overwrite at
its requested offset; after setting it again, the write must append (journal
0149). `MOOB_ONLY=xattrread make vm-test` exercises injected `EIO` and `ENOMEM`
on a listed typed value during index construction, retry, adoption into a
built domain and an `ENODATA` list/get race (journal 0150). It injects the
value-read result in the module; it does not simulate a physical lower-I/O fault.

See [development.md](development.md) section 6 for the command-by-command
reproduction of `.github/workflows/kasan.yml`. The job starts on every pull
request and is a required check of `main`; it runs the suite when the pull
request touches `layer/`, `vm/`, `include/`, `common/`, `tests/`, the `Makefile`
or the workflow, and passes at once otherwise. It also runs weekly on Monday,
and on demand with `gh workflow run kasan.yml --ref <branch>`. For `layer/` or
`vm/` changes the PR must link a green run on the final revision.

On a Linux host with KVM, `sh vm/kasan-local.sh` runs the same job: the same pinned kernel
(checked against the SHA-256 in the workflow), `vm/kasan.config`, test binaries and
`vm/kasan-guest.sh`. It builds the kernel once into `~/.cache/moobfs-kasan` (rebuilt only when
`vm/kasan.config` changes), so later runs cost only the module, the tests and the suite. It
needs the packages of the workflow's install step, virtme-ng from `vm/kasan-requirements.txt`
(a virtualenv is fine) and membership in the `kvm` group. A local pass is a faster development
loop; the workflow on the pull request stays the required check.

### SQLite virtual table

`MOOB_ONLY=sqlext make vm-test` (journal 0108) runs the step that compares the `moobfs` virtual
table (`sqlite/`) with an ordinary SQLite table filled from the lower filesystem, statement by
statement, and prints each plan. Since journal 0318 the extension asks `QUERY3` for up to four
columns the statement uses (`colUsed`); a plan shows them, for example `VALUES
kind,agent,created,score`. Marker: `SQLEXT_PASS`. It is part of the complete run.

### Read-only, frozen and idmapped lower

`MOOB_ONLY=lowerro make vm-test` (journal 0117) gives the layer a read-only bind mount as lower
(every change must fail with `EROFS`, the lower unchanged), freezes the lower ext4 (a create, a
`chmod` and an attribute set must wait for the thaw with no kernel warning) and gives it an
idmapped bind mount (refused at mount when one can be created; otherwise the
marker explicitly says `idmapped lower: not tested`). Marker: `LOWERRO_PASS`.
It is part of the complete run; inspect the idmap suffix independently.

### Multi-mode comparison

`MOOB_ONLY=multimode make vm-test` (roadmap E4, journal 0331) runs the operation script of
`tests/multimode.c` on ext4, btrfs and XFS in four modes, as unionmount-testsuite runs its tests
on a plain filesystem (`--no`), an overlay (`--ov`) and a read-only lower (`--squashfs`): on the
lower directory itself, through the layer with its default options, on a read-only bind mount of
a lower directory built by the script's first phase, and through the layer over that bind mount.
Plain is compared with layer and read-only plain with read-only layer, line by line; a difference
passes only when the table in `tests/multimode.c` lists it for that pair, with the document that
states it, and is printed as `MULTIMODE_EXPECTED`. Any other is printed as `MULTIMODE_DIFF` and
fails the step. The listed differences: typed attribute names and values refused through the
layer (REQ-ATTR-001, REQ-ATTR-002), a directory renamed into another domain and, since
2026-12-30, a hard link into another domain (REQ-DOMAIN-001, journal 0393), no
`mkfifo` and no `O_TMPFILE` through the layer (journals 0075 and 0155), the operation after each
of these that finds what the refused one did not make, and, over a read-only lower, those
refusals and the VFS's own lookups on the layer's writable mount coming before the lower's `EROFS`
(R-LOWER-4 of `research-stacked-fs-kernel-rules.md`). The layer stacked on itself
(unionmount-testsuite's `--ovov`) is refused at mount (R-LOWER-3), so it is no mode. Marker:
`MULTIMODE_PASS`. It is part of the complete run. On 2026-12-12 it failed on XFS on its first run: `moobl_getattr()` reported the lower inode's `i_size`, which XFS does not keep for directories (journal 0331). It now reports the size of the lower's own `getattr`, as `ovl_getattr()` does; this step on XFS is its regression test: it failed without the fix (the first run) and passed with it in the batch's full runs of 2026-12-12 and 2026-12-17 (journals 0331, 0334 and 0345). On 2026-12-18 it passed on x86-64 under KVM and under KASAN/lockdep, and failed on XFS with the fix reversed, as required (journal 0358).

### SELinux

`sh vm/selinux-local.sh` (journal 0104) runs, on a Debian host with KVM and the module built,
a guest of the host's kernel booted with SELinux enforcing: a confined client compared with
direct access on the lower, file by file, and a `QUERY2`, under the stock policy and with
`vm/selinux/moobfs_layer.cil`. Since journal 0298 it also compares shared mappings, read and
write (`tests/mmapfile.c`), attribute writes, hard links and renames, for files the client may
read and write, only read, not touch, or open but not map (`moobtest_nomap_t`); an operation
that changes a file runs once, directly on one labelled set and through the layer on another
that is never touched directly, and what it left on the lower is checked. The script's header
lists the host packages and the one change to `/etc/selinux/semanage.conf`; SELinux is not
activated on the host. Markers: `SELINUX_MAPCHANGE_PASS`, `SELINUX_EFFECT_PASS`,
`SELINUX_MOUNTER_PASS`, `SELINUX_DIRREAD_PASS`, `SELINUX_ADMIN_NOAUDIT_PASS` (review item M7,
journal 0323: a confined root refused `sys_admin` leaves no audit record through `GET_INFO`, a
v1 query or `QUERY2`; control: `sethostname` is logged),
`SELINUX_QUERY3_PASS` (S11, journal 0324: `QUERY3` as the confined client returns exactly the
two files it may read, with complete values, and nothing of `none` or `noxattr`),
`MOOBFS_SELINUX_RESULT: <run> differ=<n> denied_directly=<n>` per run, `MOOBFS_SELINUX_FAIL`
on any failed check. Not part of `make vm-test` nor of CI.

### AppArmor

`sh vm/apparmor-local.sh` (journal 0290) runs, on a Debian host with KVM, the `apparmor` package
and the module built, a guest of the host's kernel, where AppArmor is the default LSM, and loads
the test profiles of `vm/apparmor/moobtest.profiles` in the guest only. It compares a confined
client's operations directly and through the layer with rules on both paths, the layer's only and
the lower's only; mounts the layer from a confined mounter and reads, lists, appends and creates
through it from a reader with rules on the layer paths only (the regression test of ADR-0037 for
AppArmor: without the fix the append fails); and checks deny rules on one path of a file against
the other, beside overlayfs and a bind mount. Markers: `APPARMOR_UNCONFINED_PASS`,
`APPARMOR_PARITY_PASS`, `APPARMOR_LAYERPATH_PASS`, `APPARMOR_MOUNTER_PASS`,
`APPARMOR_MOUNTER_RULES_PASS`, `APPARMOR_ALIAS_SAME_AS_OVERLAYFS`, `APPARMOR_LINK_PASS`,
`APPARMOR_SELFMOUNT_PASS`, `MOOBFS_APPARMOR_RESULT: fails=<n>`, and `MOOBFS_APPARMOR_FAIL` on any
failed check. Not part of `make vm-test` nor of CI.

### Smack

`sh vm/smack-local.sh` (journal 0294) builds the KASAN kernel pin with `vm/kasan.config` and
`vm/smack.config` (Smack the only major LSM; KASAN, UBSAN and lockdep kept) into
`~/.cache/moobfs-smack`, and boots it with virtme-ng over an ext4 lower. Needs, on a Linux host
with KVM, what `vm/kasan-local.sh` needs, `attr`, util-linux's `setpriv` and a static busybox.
The guest loads test rules through smackfs and runs a subject labelled `Sub` as uid 1000 with no
capabilities, after a self-test (it runs, may read `Rd`, may not read `Hid`). It compares labels
read through the layer after a first contact by the subject, read, append, stat, attribute
writes, listing and creation on the lower and through the layer, labels of new files (plain and
transmuting directory), `QUERY2` on a domain the subject may write (a result labelled `Hid` left
out) and on one it may not (refused by Smack's ioctl rule), and relabelling. Since journal
0298 it also compares shared mappings, read and write (`tests/mmapfile.c`; a mapped write runs
once, directly on one set and through the layer on another), mappings under `SMACK64MMAP`, exec
(allowed and refused directly, with `SMACK64EXEC`; always refused through the layer, which is
`SB_I_NOEXEC`), mounts by the unprivileged subject (refused, also in its own user namespace) and
a layer mounted by a labelled mounter with `CAP_SYS_ADMIN` only. Markers:
`SMACK_LABELS_PASS`, `SMACK_PARITY_PASS`, `SMACK_CREATE_PASS`, `SMACK_QUERY_PASS`,
`SMACK_QUERY_IOCTL_PASS`, `SMACK_RELABEL_PASS`, `SMACK_RELABEL_DENIED_PASS`, `SMACK_MMAP_PASS`,
`SMACK_MMAPLABEL_PASS`, `SMACK_EXEC_PASS`, `SMACK_UNPRIV_MOUNT_PASS`, `SMACK_MOUNTER_PASS`,
`MOOBFS_SMACK_RESULT: fails=<n>`, and `MOOBFS_SMACK_FAIL` on any failed
check; any kernel diagnostic fails the run. Not part of `make vm-test` nor of CI.

### Long runs on the test host: fstests `auto`, the corpus replay, nightly syzkaller

None of these is part of `make vm-test` or of CI; each needs a Linux host with KVM, and each
keeps the module in guests.

- **`make fstests-auto LOWER=ext4|btrfs|xfs FSTESTS=<built fstests checkout>`** (security
  roadmap S2, journal 0248): `vm/fstests-local.sh` with `-g auto` and the exclusion lists
  `vm/fstests/exclude-quick.txt` and `exclude-auto.txt`, plus `exclude-auto-btrfs.txt` on btrfs,
  then `vm/fstests/results.sh` writes one line per test to `build/fstests/results-<lower>.txt`.
  6 to 11 hours per lower at 2 vCPUs; `MOOB_KVER`, `MOOB_FSTESTS_CPUS` and `MOOB_FSTESTS_MEM`
  apply, and `taskset -c` pins it. Expected: no failure and no kernel diagnostic in
  `build/fstests/console-<lower>.log`; [vm/fstests/README.md](../vm/fstests/README.md) has the
  verdict per test.
- **`SYZ=<checkout> sh vm/syzkaller-replay.sh <out> <corpus.db or dir>...`** (ADR-0032, journal
  0248): every program once with per-call KCOV in disposable guests of the syzkaller kernel
  that `vm/syzkaller-local.sh` built (`snapshot=on`, the image's module checked against
  `layer/moobfs_layer.ko`), the module's `.text` PCs mapped to the `__sanitizer_cov_trace_pc`
  call sites of the functions in `vm/syzkaller/handlers.txt` (`vm/syzkaller/callsites.py`,
  `objdump -dr`). `<out>/callsites.txt` ends in `CALLSITES covered/total percent`, S3's
  figure; `REPLAY_GUESTS="4,5 6,7"` runs two pinned guests; results per program are cached as
  they come, so a stopped replay resumes. `python3 vm/syzkaller/callsites.py funccover
  funccover.csv` gives the manager's own count of the same functions beside it.
  Full-corpus validation on 2026-11-01 (journal 0248): 1,261/1,261 programs, zero
  failed/unreached, 688/781 call sites (88.1%); 260 earlier cache entries reused unchanged
  and the cache union verified. This daytime continuation is not a complete nightly report.
- **`vm/syzkaller-nightly.sh <reports dir>`** (S18): one night, from its start to `NIGHT_END`
  (05:00 by default): the extended S15 permission campaign under KASAN
  (`MOOB_PERMCHURN=24,96,YYYYMMDD`, at most 60 minutes), the build steps, `vm/syzkaller-local.sh ... run` with the corpus kept
  from the previous night and the seeds added, stopped an hour before the end, then the replay
  over the night's corpus and the seeds, and `report.txt` per night plus a line in
  `nights.txt`. Restartable after a power cut. The host's crontab, with `SYZ`, `GO`,
  `SYZ_CACHE` and the paths of that host (the locks keep it off CPUs a daytime run still holds):

  ```
  0 23 * * * cd $HOME/b11night/nightly-src && PATH=$HOME/.venv-vng/bin:$PATH flock -w 3600 $HOME/b11night/slotA.lock flock -w 3600 $HOME/b11night/slotB.lock env SYZ=$HOME/b11night/syzkaller GO=$HOME/syz/go/bin SYZ_CACHE=$HOME/b11night/syzcache SYZ_VMS=2 NIGHT_CPUS=4-7 REPLAY_GUESTS="4,5 6,7" sh vm/syzkaller-nightly.sh $HOME/b11night/nights >> $HOME/b11night/nightly.log 2>&1
  @reboot sleep 300; cd $HOME/b11night/nightly-src && PATH=$HOME/.venv-vng/bin:$PATH flock -w 3600 $HOME/b11night/slotA.lock flock -w 3600 $HOME/b11night/slotB.lock env NIGHT_RESUME=1 SYZ=$HOME/b11night/syzkaller GO=$HOME/syz/go/bin SYZ_CACHE=$HOME/b11night/syzcache SYZ_VMS=2 NIGHT_CPUS=4-7 REPLAY_GUESTS="4,5 6,7" sh vm/syzkaller-nightly.sh $HOME/b11night/nights >> $HOME/b11night/nightly.log 2>&1
  ```

  `vng` must be on `PATH`. The script uses GNU `timeout` to bound builds and replay
  at the end of the window (TERM, then KILL after 15 seconds). Replay guest work stops
  30 seconds earlier, with SSH/boot operations capped by that deadline, to leave time for
  cache aggregation; replay.exit retains the phase result. Interrupted or failed phases
  remain visible in the report. Offline harness controls: `python3 tests/syzkaller-replay-test.py`.

  The installed schedule uses a dedicated frozen Git clone under `nightly-src/`
  (initial snapshot `569ec2a`, corrected harness `06e4a65` installed on 2026-11-01;
  journals 0248/0253). For a copy without `.git`, put its source commit
  in `REVISION` so the reports identify it. Do not edit the source while a night runs.

## 7. Adding a lower filesystem

Each new lower filesystem widens the tested matrix and needs a journal entry; it
does not widen the project's scope without an ADR. Files to touch:

1. `vm/Dockerfile`: the user-space package (for example `f2fs-tools`).
2. `vm/in-container.sh`: the module path in the `visit(...)` list so its chain
   is extracted from `modules.dep`; a sparse image (`truncate` + `mkfs`); one
   more `-drive ... if=virtio` line.
3. `vm/init` and `vm/kasan-guest.sh`: a `DEV_<FS>` variable for the new virtio
   device (the order of `-drive`/`--disk` lines defines `/dev/vdX`).
4. `vm/suite.sh`: `run_lower <fs> "$DEV_<FS>" <reflink yes|no>` and the header
   comment.
5. `vm/kasan.config`: `CONFIG_<FS>=y` (and its ACL option).
6. `.github/workflows/kasan.yml`: the apt package, the image creation and one
   more `--disk`.
7. `docs/testing.md`: this guide and the marker tables; `README.md` matrix.

## 8. Manual mount inside your own disposable Linux VM

Use the tested kernel and matching headers; compile the module in that VM. The
following assumes the M1 image from the README has been created:

```sh
make module KDIR=/lib/modules/$(uname -r)/build
sudo insmod kernel/moobfs.ko
sudo mkdir -p /mnt/moob
sudo mount -t moobfs -o loop,ro build/demo.img /mnt/moob
ls -li /mnt/moob
cmp /mnt/moob/alpha.txt /mnt/moob/beta.txt
cat /mnt/moob/alpha.txt
sudo umount /mnt/moob
sudo rmmod moobfs
```

To install the module on a dedicated test host and mount it at boot, follow
[operations.md](operations.md). For a one-off mount: `make layer`, `insmod layer/moobfs_layer.ko`, then
`mount -t moobfs_layer -o lower=<dir>[,nolinks][,noindex][,index_budget=<n>][,index_idle=<0-86400>][,index_build_work=<1024-65536>][,domain_depth=<0-8>] none <mnt>`.
`index_idle` defaults to 60 seconds. `domain_depth` defaults to 1 (first-level directories are domains for `MOOB_IOC_QUERY2`); 0 turns
domains off and keeps the v1 `QUERY` open to every user (`docs/spec-query-v2.md`).
`index_build_work` defaults to 32,768 cumulative units per build. Raising it
can admit larger domains at a cost in synchronous work; the build deadline
(ten seconds of CPU time, 120 s elapsed, ADR-0031) and rebuild-frequency
limits still apply.
Do not alter the backing image or the lower tree from outside while mounted.
Signed-module policies of a particular VM may reject unsigned modules. Other
kernel versions are unverified.

## 9. What is not covered

The matrix and the known limitations on one page: [matrix-and-limits.md](matrix-and-limits.md).

- Linux security modules beyond the SELinux, AppArmor and Smack runs above (Landlock beyond
  the CLI run of the step `landlock`, the documented-behavior step `sandboxquery` and the
  kernel-interface step `pathlsm`; TOMOYO never; AppArmor with a denied subdirectory inside a
  domain never, ADR-0053: the KASAN guest kernel has no AppArmor, journal 0349).
- Inside `make vm-test`: fstests over the layer (only the vendored `fsx`; fstests
  runs separately, `vm/fstests/`, with `quick` passing and one `auto` run, journal
  0239), syzkaller over the ioctls and `setxattr` (run by hand, seven six-hour rounds,
  `vm/syzkaller-local.sh`), and KMSAN (run by hand with `KCONFIG=vm/kmsan.config KCC=clang`
  `sh vm/kasan-local.sh`, journal 0304): see [security-roadmap.md](security-roadmap.md) S2, S3
  and S7 to S8.
- Kernels other than Debian 6.12.111, 6.12.113, 6.12.115, 6.12.122, 7.3.3 and 7.3.4, Ubuntu 7.0.0-43, Arch
  7.3.9-arch1-1, Fedora 45 7.3.9-300.fc45, Tumbleweed 7.3.10-1-default and upstream 6.12.116, 6.12.122 (by hand),
  7.0.14, 7.3.3 and 7.3.4 (the other releases of the series entries are accepted, not tested); the M1 module on 7.3; architectures other than x86-64 in CI (arm64 runs in an
  exploratory job, journal 0137; s390x ran by hand on one host, journal 0280).
- The full suite on a debug kernel much slower than the x86-64 KASAN guests: a large domain's
  build stops at the module's 10 s CPU bound with `ETIMEDOUT`, so the steps `release`,
  `rootpath`, `bigdir`, `limits` and `diag` fail there, and `overbudget` and `ixlock` fail on
  their time thresholds (KASAN on a two-vCPU s390x guest, journal 0280). A known limitation,
  left unchanged by the maintainer's decision of 2026-11-10.
- Any performance, latency or memory measurement (M4, [benchmark-plan.md](benchmark-plan.md)).
- Acceptance over btrfs and XFS (it runs over ext4 only); `ipc` in the suite.

## 10. CI and documentation

GitHub Actions runs `Tools and sanitizers` (host tests, ASan/UBSan, 30 s of
fuzzing per libFuzzer target, site link check), `Lint` (shellcheck, SPDX headers, DCO sign-off on
pull requests) and `Native Linux VM` on pushes to `main` and on pull requests;
`Native Linux VM (Debian 6.12.113)`, `Native Linux VM (Debian 6.12.115)`,
`Native Linux VM (Debian 6.12.122)` (journal 0369, not required),
`Native Linux VM (Debian 7.3.3)` and `Native Linux VM (Debian 7.3.4)` (journal 0287) run on the same pushes and pull requests;
`KASAN and lockdep` runs on pull requests touching `layer/` or `vm/`, weekly and
on demand, in four legs: `Layer suite under KASAN/lockdep` (6.12.116, the required check),
`Layer suite under KASAN/lockdep (7.3.3)`, `Layer suite under KASAN/lockdep (7.0.14)` (journal 0281)
and `Layer suite under KASAN/lockdep (7.3.4)` (journal 0287).
`Native Linux VM (Ubuntu 7.0.0-43)` runs with the native jobs, and `Ubuntu 26.04 kernel drift`
(`ubuntu-drift.yml`) builds the layer weekly against the newest Ubuntu 26.04 kernel (ADR-0036).
`Native Linux VM (Arch 7.3.9-arch1-1)`, `(Fedora 45 7.3.9-300)` and `(Tumbleweed 7.3.10-1)` run
with them too, and `Rolling distributions' kernel drift` (`distro-drift.yml`) builds the layer
weekly against the newest kernel of Arch, Fedora 45 and Tumbleweed and fails when one leaves its
entry of `scripts/supported-kernels` (ADR-0060, journal 0360; their first runs on GitHub are the
pull request that adds them). `Mainline build canary` (`mainline-canary.yml`, journal 0326) builds it weekly against the newest mainline tag of torvalds/linux, release or -rc, and runs nothing. `Long fuzzing` (`fuzz.yml`) runs the three libFuzzer targets 45 minutes each, twice a
week and on demand, with the corpus kept in the Actions cache (journal 0237);
`Weekly benchmark` (`bench.yml`, journal 0238) runs the on-demand index benchmark
weekly, on demand and on pull requests touching its harness, as a trend monitor.
`Mutation testing` (`mutation.yml`) and `Branch coverage` (`coverage.yml`), journal 0247, run
weekly, on demand and on pull requests touching their own inputs; neither is a required check,
and neither had run on GitHub when it was added. The first mutation run passed; the first
coverage suite passed but its LCOV report failed on a negative counter. The coverage-only
module build now uses atomic profile updates and keeps notes, configuration and build hashes;
the next suite passed but LCOV 2.0 rejected macro branch merging. A saved-data recapture
passed with LCOV 2.6; that release is pinned by SHA-256. CI run 41357772643 then passed
on 1071845, with report/HTML and suite markers checked (2,250/3,120 branches, 72.1%;
dated follow-ups in journal 0247).
Logs are temporary Actions artifacts; permanent conclusions belong
in the journal with links to the run. The Pages workflow publishes only `site/`.
Preview locally with `python3 -m http.server 8080 --directory site`.

### S18 scheduling amendment (2026-11-02)

The maintainer replaced the calendar-week requirement with **seven complete campaigns**.
The nightly timer is an operational convenience: equivalent campaigns may run during idle
daytime windows and on both dedicated hosts in parallel. Preserve comparable fuzzing
workload, the extended KASAN permissions profile, complete corpus replay and audited
source/binary identities, phase exit codes, crash findings and final reports. Use isolated
outputs and corpus/cache namespaces, coordinated resource reservations and disposable
guests; never load the test module on a physical host. A resumed campaign stays one
campaign, and a replay-only continuation or worker shard is not another campaign.
The November 2 daytime campaign is eligible after its final audit. Earlier partial reports
remain preserved; joining evidence into a completed campaign requires an explicit audit
before changing the accepted count. This change does not approve any pending result.

### S18 schedule after S18 (2026-11-07)

With S18 done (journal 0248), the test host's schedule runs one campaign a week, on Sunday at
23:00 Brasília time, instead of every night; the `@reboot` resume stays. It watches for
regressions and counts toward nothing (journal 0270).

### Cold-domain hard-link permission regression (journal 0259)

The `permgaps` step first uses a fresh mount on each lower and runs
`permission-gaps coldlink LAYER LOWER`: build A alone, add a hard-link alias in never-queried
B, chmod through B, check QUERY2 exclusion, then remove the alias, restore mode and check
that A contains the original file again. GET_INFO enforces a single built domain, no
release and bounded accounting; the guest's diagnostic gate rejects kernel warnings.
The fixture was designed separately from the implementation using spec §3 and §9.
The old module triggers `part_rec` and fails the diagnostic gate; the correction passed
focused KASAN/UBSAN/lockdep on ext4, btrfs and XFS on November 3. Full batch validation
and subsequent long campaigns remain separate checks.

### Explicit S18 campaign windows

`NIGHT_DEADLINE=<epoch seconds>` overrides the default next-morning end, so an
independent report root can run a campaign started after noon without waiting for night.
`NIGHT_FUZZ_S=<positive seconds>` caps fuzzing within the available window; it never
extends the hard deadline or starts replay before fuzzing completes. Use a separate report
root per campaign and a distinct long permission seed range; resumed phases remain the
same campaign. Existing nightly defaults and identity-based replay caches are unchanged.

`python3 tests/syzkaller-nightly-test.py` runs five Linux-only orchestration controls with
fake phase tools: explicit deadline/cap, deadline without cap, invalid deadline, zero cap
and expired-window partial reporting. They do not run a VM/fuzzer and do not approve an
S18 campaign. All five passed on the dedicated host; ShellCheck and `sh -n` passed.

`SYZ_HTTP` (manager address, default `127.0.0.1:56741`) and `REPLAY_PORT` (first replay SSH
port, default 10100) let two campaigns share a host without port clashes. Sharing a host also
needs CPU sets on separate physical cores: check `lscpu -e`. On the Mac mini test host CPUs
4–7 are the hyperthread siblings of 0–3, and fuzzing on one set made every replay program on
the other time out (journal 0248), so campaigns there run one at a time.


### Cursor-file output of the VM test client (2026-11-03, journal 0261)

`tests/query.c --cursor-out` requests mode `0600` for new files before the umask,
keeps existing-file overwrite semantics, and returns failure on buffered-write errors.
It does not change an existing file's permissions or promise atomic/symlink-safe replacement;
use a private test directory. The old/new binary controls used a deterministic ioctl shim:
creation under umask000, exact 128-byte cursor roundtrip, overwrite, missing parent and
`/dev/full` error propagation. They test userspace file handling, not kernel cursor validation.
The active S18 snapshot is immutable and does not include this later test-tool change.


The per-lower cursor fixtures use a private uid1001 directory and retain that ownership
on root-made tampered copies (journal0263); they assert output mode0600 before continuing.
The ownership controls with an ioctl shim passed, but that later harness change has not yet
run in a real VM. Do not present it as validated by the earlier full native/KASAN runs.

## 11. G6 preparation (not a gate result)

*Update, 2026-12-01 ([journal 0314](history/0314-g6-launcher-and-gate-gaps.md)):* G6 passed. The
three gate runs of protocol section 15.3 (gate1c, gate2c, gate3d) ran on commit 70d5073 under
the virtme-ng launcher of [ADR-0044](decisions/0044-g6-gate-runs-under-virtme-ng.md)
(`sh vm/g6-gate-host.sh RUN_ID COMMIT gate`, in a fresh clone, alone on the Debian 6.12.111
test host), and each ended with `G6_CHECK_PASS`: live freshness p99 0.15 to 0.23 s, recovery
18 to 20 s, warm Q3 p95 1.0 s, cold first query 0.44 s, peak memory about 1.2 GB, fusion all@10
0.845. The bounds are absolute; no speed comparison between the two paths is claimed (protocol
D4). The preparation notes below are kept as they were written.

The offline G6 checker and the seven-stage smoke runner are described in
[protocol section 15](g6-evaluation-protocol.md#15-g6-integrated-evaluation-2026-10-31--accepted-before-implementation)
and journal [0308](history/0308-g6-checker-and-content-observations.md).
The checker rejects an incomplete full sample, missing measurements and
answer or content-hash differences. Its internal run JSON also requires the
pinned ordered 110 question IDs, exact caller/query coverage at publication,
zero per-uid/path inventory differences at each stage, and separate mutation
acknowledgment and usable timestamps. These are submitted observations; the
future full runner must retain their raw provenance. The smoke runner does
not emit a complete gate JSON. `bench/client/g6_smoke.py` takes six
LongMemEval instances only, requires fresh output paths in a dedicated VM
and retains its raw output. It cannot pass G6. As of 2026-10-31, its Python
unit fixtures and syntax checks have run locally, but the mounted smoke,
cgroup calibration and three full fresh gate runs have not run. The smoke
runner records a cgroup peak window for each uid/path and its cache policy,
but that path has not run in a VM. The collector and launcher need VM evidence
that the watcher, searcher and module index are charged to the intended
exclusive group before their peak can be used for the G6 bound.

The offline inventory helper (`bench/client/g6_inventory.py`) compares the
G5 SQLite rows with files readable under each caller's uid. A snapshot
retains per-path, per-uid counts and the filenames/hashes of raw manifests.
The smoke path now checks those counts, including for a caller not queried
in a focused stage. Small offline fixtures passed on 2026-11-03; the helper
has not yet been exercised under the two guest uids or against a mounted
MoobFS run. Its vector comparison recomputes embeddings, so full-run cost
must be recorded rather than included in query latency.
For a full run, `g6_checks.py` now requires `--evidence-dir` pointing at the
saved raw inventory JSON files. It checks each file's SHA-256, both manifest
digests and reconstructed difference counts against the snapshot. A missing
or inconsistent receipt fails closed; the collector's actual uid and model
execution still require mounted validation.

The exploratory smoke also records monotonic elapsed acknowledgment and
usable timestamps. Its usable observation is taken after both paths' result
and inventory comparisons, so sequential validation overhead remains in it.
It does not establish the path-specific G6 publication-to-usable bound.

The prepared host/guest entry points are `vm/g6-smoke-host.sh` and
`vm/g6-smoke-guest.sh`. On the Debian x86-64 laboratory host with the pinned
G5 assets, copy a fixed source checkout first and invoke the host script as
`sh vm/g6-smoke-host.sh RUN_ID SOURCE_COMMIT` from that checkout. It refuses
another active QEMU VM and an existing run directory, builds the module for
that host's kernel, creates a new disposable ext4 image and retains the image,
build log, environment record, console log and smoke JSON. This is an
exploratory run, never one of the three G6 gate repetitions. The launcher
has not completed a VM run as of 2026-10-31.

The separate Debian libvirt guest uses `vm/g6-libvirt-guest.py` instead of
the `virtme-ng` pair. It defaults to a read-only preflight; an operator must
explicitly pass `--execute` for the exploratory mounted smoke. The preflight
checks the full source commit and clean tracked checkout, guest identity,
ext4 data disk/label, matching kernel headers, fresh output paths, the
archived G5 dataset hash, a locally verified 36-file model manifest and a
71-package version manifest from the G5 source host. This guest script does not
start a VM or manage host resources. On 2026-11-02, the pinned dataset, all
36 model files, the G5 venv and a fixed source checkout were staged in the
dedicated guest. A checksum dry-run found no venv copy differences, all 71
package versions matched, and the launcher's default read-only preflight
passed without creating a run directory. A wrong source commit was refused.
No module was loaded or mounted smoke run; package versions and transfer
checksums do not amount to independent binary provenance for the venv.
Decision D3 of protocol section 15.5 (2026-11-18) moves the runs to a KVM guest on the test
host; that guest needs its own read-only preflight on the current module before the smoke.
