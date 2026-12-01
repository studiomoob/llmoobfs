# ADR-0044 — G6 gate runs are launched with virtme-ng on the test host, not in a libvirt guest

Date: 2026-11-21. Status: **accepted** by the maintainer on 2026-11-21 (journal 0314). Amends how decision D3 of the G6 protocol (section 15.5
of [`docs/g6-evaluation-protocol.md`](../g6-evaluation-protocol.md), journal 0309) is carried
out; D3 itself ("in a KVM guest on the test host") and the bounds of section 15.3 are unchanged.
Estimated effort: M (one to three days) for the launcher and its preflight. Estimate, not labor
time.

## Context

- D3 places the gate runs in a KVM guest on the test host (the Mac mini, Debian 13, kernel
  6.12.111+deb13-amd64, 8 CPUs, 16 GiB).
- The only launcher with a gate preflight, `vm/g6-libvirt-guest.py` (journal 0308), runs inside
  a libvirt guest that the operator starts by hand. It refuses unless the guest is named
  `moobfs-g6`, a second disk `/dev/vdb` labelled `moobg6data` is mounted at `/srv/moobfs-g6`, and
  `/opt/g5-0197` holds the G5 assets with `manifest.json` and `venv-packages.json` at pinned
  digests. Its read-only preflight of 2026-11-02 ran in such a guest on another Debian host.
- No such guest exists on the test host. Every VM test there, the full suite, KASAN/lockdep and
  the SELinux run, already uses virtme-ng (`vng`) under KVM with the host kernel. The G6 smoke
  of journal 0311 ran that way too (`vm/g6-smoke-host.sh`) and completed its episode.
- On 2026-11-21 the two G5 receipts were copied from the local record of journal 0308 to
  `/opt/g5-0197` on the test host. Their SHA-256 match the digests pinned in the launcher; the
  dataset and the 36 model files match `manifest.json`; the venv's full package list matches
  `venv-packages.json`.

## Decision

1. **Launcher.** The gate runs are launched with virtme-ng on the test host: KVM, the host's
   kernel, 4 vCPUs and 8 GiB, the host root read-only, and as the only writable disk one new
   ext4 image per run, created by that run. Results leave the guest through one new run
   directory (`--rwdir`). This is the KVM guest of D3.
2. **Preflight.** A new launcher pair, `vm/g6-gate-host.sh` (host side) and a guest-side
   preflight, refuses the run before any collection. It keeps every check of
   `vm/g6-libvirt-guest.py` that does not depend on libvirt, and replaces the three that do:

   | libvirt check | under virtme-ng |
   | --- | --- |
   | root in a VM (`systemd-detect-virt --vm`) | kept |
   | source commit matches, no tracked change | kept, on the host and again in the guest |
   | exact kernel headers present | kept (the host's, which are the guest's) |
   | cgroup v2 available; cgroup and output paths not reused | kept |
   | G5 Python 3.13.5, pinned package versions, full package list, `venv-packages.json` digest | kept |
   | `manifest.json` digest, dataset and weight hashes, the full model file set | kept |
   | guest hostname `moobfs-g6` | replaced: on the host, no other QEMU process and no other test job, and the load average recorded before and after |
   | `/dev/vdb` labelled `moobg6data` at `/srv/moobfs-g6` | replaced: `/dev/vda` labelled `moobg6gate`, created by this run and empty but for `lost+found` |

3. **Exclusive host.** Nothing else runs on the test host during a gate run: no other VM, no
   benchmark, no suite. A run that finds one refuses to start; a run that overlapped one is void
   and is repeated, not filtered.
4. **The libvirt launcher stays** in the tree for a host that has such a guest; it is no longer
   the gate's launcher. Its preflight of 2026-11-02 remains a historical record and carries
   nothing over, as D3 already said.

## Alternatives considered

- **Build the libvirt guest on the test host.** It would keep the existing launcher, but it adds
  a guest image, its kernel, its packages and its own update cycle on a host where every other
  test uses virtme-ng, and the module would then be built and tested on a kernel nothing else in
  the project uses. Rejected for that cost; nothing the gate measures needs a persistent guest.
- **Run the gate on the host without a VM.** Rejected: the project tests modules only in a
  dedicated VM (`AGENTS.md`), and D3 asks for a KVM guest.

## Consequences

- The guest's kernel is the host's Debian 6.12.111, the kernel of the smoke and of the host's
  other runs; the gate result is stated for that kernel only.
- The host root is shared read-only, so the guest reads the G5 assets in place. Their integrity
  rests on the pinned hashes, which the guest-side preflight checks in every run, not on a copy. (Replaced by the amendment of 2026-11-21 below.)
- The guest has its own page cache in its own memory, so section 15.3's cold-cache policy is
  applied inside the guest; the host's cache does not enter the guest's measurements.
- The gate still needs, after this launcher: the cgroup calibration, a collector that emits
  every field `bench/client/g6_checks.py` requires, and the three fresh runs of section 15.4.

## Amendment, 2026-11-21: the assets are staged on the run's disk

The consequence above, that the guest reads the G5 assets in place and not from a copy, is
replaced. The collector trial of journal 0314 found every watcher start taking about 102 s,
with nothing to re-embed: the host root reaches the guest over 9p, and importing the venv's
packages and loading the model from there took 105 to 146 s per process, against 11.5 s from
the guest's ext4 disk. The recovery bound of 60 s (protocol section 15.4) would have measured
that transport, not the index. After the host-root checks pass, the guest preflight copies
`/opt/g5-0197` onto the run's new disk, requires the copy's tree (paths, kinds, sizes, modes,
link targets) to equal the source's, and runs the same interpreter, package and asset-hash
checks on the copy; the calibration and the gate run use only the copy. `preflight.json`
records the copy's path, its duration and its asset hashes. The copy costs about 7 minutes
per run. Integrity still rests on the pinned hashes, now checked on both trees.

## References

- virtme-ng, already cited in `docs/references.md` (`1.41` in CI, hashes in
  `vm/kasan-requirements.txt`). The test host runs virtme-ng 1.42; each gate run records the
  version it used.
- Journals 0308 (the libvirt launcher and the asset receipts), 0309 (D1 to D5), 0311 (the smoke
  under virtme-ng).
