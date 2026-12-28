# 0308 — G6 checker and verified-content observations (in progress)

Date: 2026-10-31. Work started 2026-10-31; investigation and implementation
are in progress. Estimated effort for the complete G6 implementation and
dedicated-host campaign: L (a week or more). No actual effort total or end
date is claimed yet; calendar time is separate from engineering effort.

*Note, 2026-12-28:* closed. G6 passed in journal 0314 (gate runs gate1c, gate2c and gate3d), merged
with PR 225 on 2026-12-01 (`6c8f24fe`); the gate repetitions listed as unrun at the end of this
journal ran there. Status left stale until journal 0381.

Numbering note, 2026-10-31: the parallel corporate pilot committed journal
0254 while this documentation worktree also had a local journal 0254. Before
integration, the local G6 journals were renumbered from 0254/0255 to
0255/0256 and their references corrected. No result or protocol bound changed.


Numbering note, 2026-11-01: the corporate pilot had already committed journal
0255 in its separate branch. G6 journals were therefore moved from 0255/0256
to 0256/0257 before integration, preserving their prior contents. The
earlier numbering note remains as a record of the first local adjustment.

*Note, 2026-11-18:* numbered 0256/0257 on the branch where it was written (2026-10-31 to
2026-11-03); renumbered 0307/0308 when the branch was rebased onto main, since those numbers
had been taken.

*Note, 2026-12-18:* merged with the G6 branch in PR #225 (`6c8f24fe`, 2026-12-01). Status, which
read "in progress": **closed**. What this journal left (the cgroup calibration, the mounted smoke
and the three fresh gate runs) was done in journals 0311 and 0314: G6 passed in three gate runs
(gate1c, gate2c, gate3d).

## Goal and decision

Begin implementing the accepted G6 protocol (section 15) in an isolated
worktree. First make the exact-answer and bound checks executable without
claiming that the mounted episode has run. The G5 searcher already re-opens
ranked files but previously returned only keys. Equality of keys alone
could miss stale content under an unchanged key, so G6 needs the SHA-256
of the bytes actually opened on each path and by the file-reading oracle.

The `--content-hashes` option makes that observation opt-in for the existing
G5 command. Its default output and the module/UAPI remain unchanged. The
offline checker requires the hashes, all seven episode stages, the fixed
110 Q1, 110 Q2 and 100 Q3 queries in the publication snapshot, and at least
110 Q1 and 100 Q3 warm samples per path. It refuses an omitted observation
instead of counting it as a pass. The checker is a necessary analysis piece,
not an executor or a source of measurements.

## Changes and evidence so far

- `bench/client/g5_retrieval.py`: optional verified-content hash in search
  and file-reading oracle results, taken from the bytes already read; stale
  and unreadable candidates still do not enter the result list.
- `bench/client/g6_checks.py`: one-run JSON checker for complete stage order,
  top-10 keys, content hashes, eligibility, warm Q1/Q3, index-cold query,
  cgroup peak, freshness, recovery, relevance and access/error counts. It
  reports readable-but-omitted files separately; that count does not by
  itself prove a broad corporate-directory use case.
- `tests/test_g6_checks.py`: passing fixture and negative examples for a
  same-key stale value, revocation, missing memory observation, breached
  latency/relevance, incomplete episode and smoke sample. A direct searcher
  test confirms it records a hash only after the reopened bytes match its
  index row.
- `bench/client/g5_mounted.py` adds a default-off `content_hashes` argument
  to its job helper. `bench/client/g6_episode.py` reuses that helper to take
  a fresh file-reading oracle and new searcher process on both paths after
  the watchers settle, keeps two users' identical team-question IDs distinct,
  and provides adapter update, chmod revocation and adapter deletion steps.
  `tests/test_g6_episode.py` exercises the cross-uid identity and missing-query
  cases without a model or mount.
- `bench/client/g6_smoke.py`: a non-gating, six-instance VM runner that refuses
  a physical host and pre-existing output paths, mounts an ext4-backed layer,
  records all seven episode snapshots, restarts searcher processes on both
  paths, records an index-cold query and a readable-but-omitted second-author
  case, then writes raw JSON. It keeps all generated trees and output for
  inspection; its `G6_SMOKE_EPISODE_COMPLETE` line can never pass the full
  G6 gate. The runner has **not** been executed in a VM.
- `bench/client/g6_preflight.py` separates the path/VM guard so its
  non-overwrite behavior can be tested without LangGraph or a module.
  `tests/test_g6_preflight.py` puts a marker in an existing output tree and
  checks that the preflight refuses it unchanged, before looking up the lower
  filesystem. The `systemd-detect-virt --vm --quiet` exit contract was checked
  against the v257 manual (references §41); Context7 did not return that page.
- `bench/client/g6_memcg.py` and `g6_cgexec.py`: an exclusive, fresh cgroup
  tree helper, `memory.peak` query window on one open descriptor, keyed
  `memory.stat` reader, and a launcher that joins the child cgroup before
  dropping to the caller's uid and executing the watcher/searcher. The G5
  process helper gained a default-off cgroup mapping; its oracle stays
  outside that mapping. `tests/test_g6_memcg.py` exercises descriptor reuse,
  missing fields, refusal to reuse a cgroup and join-before-uid ordering.
  No cgroup was created or measured in a VM in this round.
- `ROADMAP.md`, `docs/testing.md`, `CHANGELOG.md`, this journal and its index:
  preparation in progress; the G6 mounted evaluation is still unrun.

Commands actually run locally on macOS:

```text
python3 -m unittest tests/test_g6_checks.py tests/test_g6_episode.py tests/test_g6_preflight.py
python3 -m py_compile bench/client/g6_checks.py bench/client/g5_retrieval.py bench/client/g5_mounted.py bench/client/g6_episode.py bench/client/g6_smoke.py bench/client/g6_preflight.py
git diff --check
make lint
sh scripts/check-spdx.sh
sh scripts/check-retired-claims.sh
python3 scripts/check-site.py .
```

The unit tests passed (12 tests). Syntax compilation and the diff check
passed. `make lint` stopped before checking any source because `shellcheck`
is not installed on this macOS host. The SPDX, retired-claims and site
checks passed when run separately. No Linux module, LangGraph model,
LongMemEval corpus, cgroup or mounted filesystem was exercised by these
commands.

Second local round, 2026-10-31: read-only inventory found the pinned G5
dataset, model and venv on the earlier Debian benchmark host. Three QEMU
guests were active there; two were active on the newer Debian laboratory
host. No guest, module, dataset or measurement tree was changed on either
host. The local arm64 Docker VM budget is 8 GiB, and the complete G5 model
is an x86-64 host setup, so a local emulated smoke was not substituted for
the reserved dedicated-VM run. The active host load and the local rule to
agree a window prevented starting a new mounted workload.

The second round ran:

```text
python3 -m unittest tests/test_g6_checks.py tests/test_g6_episode.py tests/test_g6_preflight.py tests/test_g6_memcg.py
python3 -m py_compile bench/client/g6_memcg.py bench/client/g6_cgexec.py bench/client/g5_mounted.py
git diff --check
```

Sixteen tests passed after one test portability fix: the first local test
attempt errored because macOS Python has no `os.setresgid` attribute. The
mock now supplies that Linux-only attribute (`create=True`); the production
launcher still requires Linux and root. No mounted or cgroup result was
inferred from the mocked test. Linux 6.12's cgroup v2 documentation confirms
that a `memory.peak` reset is scoped to the open descriptor, so the collector
keeps it open for the subsequent read (references §41).

Third local round, 2026-10-31: `g6_smoke.py` now supplies one exclusive
cgroup per uid/path before starting the watchers. The searcher joins the
matching group; the file-reading oracle remains outside. Around the first
index-cold query it resets and reads the same `memory.peak` descriptor and
records `memory.stat` before/after, `memory.current`, `GET_INFO.index_used`
before/after the MoobFS query, the fixed MoobFS-then-plain order and
`/proc/meminfo`'s global cached value. These are observations,
not a verified charge or a gate result. It leaves the cgroup tree in place if
cleanup finds a populated leaf, and writes `smoke.json` even when cleanup
fails. The mounted path remains unexecuted.

Commands actually run in this round:

```text
python3 -m unittest tests/test_g6_checks.py tests/test_g6_episode.py tests/test_g6_preflight.py tests/test_g6_memcg.py
python3 -m py_compile bench/client/g6_smoke.py bench/client/g6_memcg.py bench/client/g6_cgexec.py bench/client/g6_preflight.py bench/client/g5_mounted.py
docker run --rm --network none -v <worktree>/bench/client:/g6:ro gcc:14 sh -c 'mkdir /tmp/cg && : > /tmp/cg/cgroup.procs && python3 /g6/g6_cgexec.py /tmp/cg 1001 1001 1003 -- /usr/bin/id -u && test -s /tmp/cg/cgroup.procs'
git diff --check
```

The 16 unit tests and syntax check passed. The Linux container printed uid
1001 and left a pid in the **regular test file** `cgroup.procs`; it verified
the wrapper's Linux credential transition, not a real cgroup join or module
memory charge. No mounted module was touched.

Fourth local round, 2026-10-31: `vm/g6-smoke-host.sh` and
`vm/g6-smoke-guest.sh` prepare a virtme-ng guest on the Debian x86-64 host
that holds the pinned G5 dataset, model and venv. The host launcher refuses
concurrent QEMU guests and an existing run directory, builds the module for
the host's exact kernel, creates a new labeled ext4 image and records source
commit, hashes and logs. The guest checks the disposable disk's label and
fresh paths before invoking the seven-stage smoke. The source checkout must
be copied to the host at a fixed commit before use; no copy or VM run was
started in this round.

`sh -n` passed for both scripts. The first ShellCheck run on the host
reported SC2015 for three chained Boolean tests; they were rewritten as
explicit `if` guards, and ShellCheck then passed for both scripts. A read-only
stdin run of the host launcher while QEMU guests were active returned 1 with
`another QEMU VM is active; G6 smoke not started`, before creating a run
directory. Invalid-argument checks returned 64 locally. This is a guard test,
not evidence that the guest, cgroup or module path works.

A later local review added a refusal for uncommitted tracked changes after
matching the checkout's HEAD against the requested source commit. This avoids
labeling a modified local build with an otherwise correct commit ID. Syntax
and whitespace checks passed; the guarded launcher still has no VM result.

Fifth local round, 2026-11-01 (start clock time not recorded; still in progress):
after the maintainer authorized preparation on the newer Debian host, a
separate libvirt guest was created there under a coordinated reservation.
The guest has its own 16 GiB root and 8 GiB ext4 data images with no backing
file, network, hostname and matching Debian kernel headers. It rebooted and
remounted its data disk by UUID. It was shut down afterward, without a MoobFS
module or mounted smoke. Full host-side setup receipts remain in the local,
non-repository `MoobFS-local/pesquisa/laboratorio/g6-host-preflight-2026-11-01.md`
and `g6-vm-2026-11-01/`; no result is claimed in this journal from those
receipts alone. Subsequent SSH to the former host address `192.168.0.161`
timed out. A read-only local-subnet TCP/22 check found no alternative Debian
candidate to validate against the previously trusted SSH fingerprint; the
Mac mini at `.17` is a different host and remains reserved to batch 11.
The current Debian host/VM state is therefore unverified until access returns.

Correction dated 2026-11-01: this round was first labeled as starting at
10h02 Brasília. That time belonged to the earlier network investigation,
not to the start of this local coding round. The exact start clock time was
not recorded; the date and work evidence above are unchanged.

The G5 result archive pins the cleaned LongMemEval JSON SHA-256
`d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`
and MiniLM-L6-v2 weight SHA-256
`53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`
(`bench/results/2026-10-25-g5-hybrid-retrieval/environment.txt`). A bounded
search of local project trees found no copy of either file. The new Debian
host's `/opt`, `/srv` and `/home/claudio` had no G5 asset directory when last
reachable. At that point, no model or corpus had been copied, and the two
hashes alone did not attest all model configuration files or the G5 venv.
Later in this round, the existing G5 source was identified on the Mac mini
at `192.168.0.17` (Debian kernel 6.12.111). Under a coordinated low-priority,
rate-limited, read-only transfer, the 277,383,467-byte dataset and 36 model
files (91,614,733 bytes) were copied to a new local directory outside Git.
The dataset hash and every model file hash matched the source; the two
archival hashes matched as well. A full 71-package name/version list was
captured from the source venv without copying the 1.4 GiB environment. Local
receipts are in `MoobFS-local/pesquisa/laboratorio/g6-assets-2026-11-01/`:
`manifest.json`, `model-source.sha256` and `venv-packages.json`. The guest
launcher pins both manifest digests and checks the entire model file set and
installed package versions. This still does not attest every venv binary;
that limitation remains before the G6 gate. The Mac mini's existing B11
QEMU processes remained present in a read-only post-transfer check; no B11
VM or job was modified.

`vm/g6-libvirt-guest.py` prepares a distinct guest-side path for this libvirt
VM. It defaults to read-only preflight and requires an explicit `--execute`
to build the module and start the non-gating smoke. It rejects the wrong
guest/hostname, source commit or modified checkout, absent exact kernel
headers, wrong or missing dedicated ext4 disk, missing cgroup v2, missing or
changed G5 data/weights, and reused output/cgroup paths. It records build,
environment and console files under a new run ID. It does not start a libvirt
domain or touch the corporate host disks. The prior virtme-ng launcher is
preserved for its earlier host; no mounted execution is inferred from this
new script. Further review and VM checks are required before any `--execute`.

The two local G6 journals were renumbered again to 0256–0257 because the
corporate worktree already owns 0255. Cross-references in the changelog,
roadmap, testing guide, protocol, references and history index were updated.
The content and accepted bounds of the protocol were preserved.

Local controls in this round:

```text
python3 -m unittest tests/test_g6_checks.py tests/test_g6_episode.py tests/test_g6_preflight.py tests/test_g6_memcg.py
python3 -m py_compile vm/g6-libvirt-guest.py bench/client/g6_smoke.py
git diff --check
sh scripts/check-spdx.sh
sh scripts/check-retired-claims.sh
python3 scripts/check-site.py .
python3 vm/g6-libvirt-guest.py invalid/slash <40-hex-commit>
python3 vm/g6-libvirt-guest.py validrun <40-hex-commit>
```

The 16 existing G6 unit tests, Python syntax, whitespace, SPDX,
retired-claim and site-link checks passed. The invalid run ID exited 2 before
preflight, and the valid ID refused this non-Linux host before any output tree
was made. These controls do not exercise the new launcher in a VM. `make lint`
remains unavailable on this macOS
host because ShellCheck is absent; the new launcher is Python. The read-only
preflight has not passed in the Debian guest because the G5 assets are absent
and SSH to the host has not recovered. No benchmark or mounted test ran.

After the asset copy and launcher manifest guards were added, syntax, SPDX,
retired-claim, site-link and whitespace checks passed again. A local digest
check matched both manifest constants in the launcher, the archived dataset
hash and all 36 model-file entries. This is a copy-integrity check, not a
guest preflight or a G6 result. The source venv's 71 package names/versions
were captured, but the 1.4 GiB venv was not transferred during the active
batch-11 jobs.

Sixth preparation round, 2026-11-02 (started and ended on this date; exact
clock start not recorded): the newer Debian host became reachable again over
its pinned SSH key. An ARP broadcast delivery problem still made direct SSH
intermittent; the already validated Mac-mini proxy was used when direct SSH
failed. No firewall, router, SSH daemon or host CPU settings were changed.
Before guest work, `virsh domstate/domblklist/dumpxml`, `qemu-img info`,
`free` and `df` confirmed that the G6 and two corporate domains were off,
G6's root/data images had no backing file and the host had room for the
8 GiB guest. Only the G6 libvirt network and guest were started, with
autostart still disabled. Corporate domains and their evidence disks were
not opened or modified.

The previously verified dataset, 36 model files and two manifests were
copied into the guest's new `/opt/g5-0197`; the dataset and every model-file
digest matched the pinned manifest there. The G5 venv was copied read-only
from its Mac-mini source to a new local directory. A checksum dry-run from
source to local reported zero differences. During local-to-guest transfer,
direct SSH lost its route and `rsync` exited 255; the partial guest copy was
not called complete. The transfer resumed with the verified SSH proxy,
copying only absent files. `rsync -aHnc --delete` in dry-run mode then
reported zero differences or extra files between the local source and guest.
The guest venv has 37,784 files, Python 3.13.5 and all 71 pinned package
names/versions. `git` was installed only in the guest for source provenance.

A complete local Git bundle of G6 commit
`80549bec3280a67a6a3683ae46cd50c8453c44bc` was SHA-256 checked before
copy and again in the guest. The new guest checkout at `/opt/moobfs-g6/source`
has that exact HEAD and no changes. The first `git bundle verify` in the
guest failed because it was run outside a repository; repeating it inside
the new checkout passed. This corrected the verification command, not the
bundle or checkout.

The guest command below passed with no `--execute` and left its run path
absent. A second invocation with an all-zero commit was refused and also
left no run path:

```text
sudo python3 /opt/moobfs-g6/source/vm/g6-libvirt-guest.py prep-20261102 80549bec3280a67a6a3683ae46cd50c8453c44bc
G6_LIBVIRT_PREFLIGHT_OK 6.12.113+deb13-amd64 /srv/moobfs-g6/runs/prep-20261102 (read-only)
```

An initial no-mount check treated `findmnt -t moobfs_layer`'s zero exit code
with empty output as a mount. Inspecting the listed filesystem types instead
showed no MoobFS mount; `lsmod` also showed no MoobFS module. The guest was
shut down by ACPI. Postcheck showed G6, app and id `shut off`, G6 autostart
off, and both G6 images still without backing files. The local non-repository
receipt `MoobFS-local/pesquisa/laboratorio/g6-vm-2026-11-01/`
`stage2-receipt-2026-11-02.json` records source, copy and host resources.
This round did not build/load the module, mount MoobFS, run smoke, calibrate
cgroup accounting, benchmark or start any G6 gate repetition. The G6 guest
network remains active with autostart disabled; the guest itself is off.
The guest source is fixed at local branch commit `80549be`; the separately
advanced `main` was not rebased or merged during VM preparation. Reconcile
history at a later safe integration point. README/status/site surfaces do
not state a G6 guest-preflight result and retain their preview status;
ROADMAP, testing and changelog now state the narrower preparation result.
After these documentation updates, the same four G6 unit-test files ran
again (16 passing tests); `git diff --check`, `check-spdx.sh`,
`check-retired-claims.sh` and `check-site.py` passed. These local checks do
not change the unrun mounted and cgroup-calibration status.

## Limitations and next step

The checker trusts that a mounted runner produced its numeric observations;
snapshot collection and seven-stage smoke orchestration exist, but neither
has run in the VM. The cgroup collector and launcher need a VM calibration
showing actual module charges, followed by integration with a full runner.
Fresh 110-instance corpus repetitions and paired comparison remain.
Rechecking an old G5 result is not a G6 run because it lacks the episode,
hashes, fresh corpus, cgroup peak and pre-registered cold measurement.
The current helper checks the absolute MoobFS bounds; a speed-winner claim
still needs section 15.4's 30 paired episodes and paired analysis.

After the security batches and an agreed exclusive G6 load window, first
calibrate module/cgroup charging in the prepared VM, then exercise the
seven-stage runner in smoke mode and correct any observed failure. The
complete collector and fresh three-run gate remain future work. Coordinate
the project's host windows; the direct SSH ARP path is not proven stable,
although a verified fallback exists. Do not infer a G6 result from the
preflight or copied G5 assets.
No push, PR or public claim is part of this unit.

## Offline contract hardening, 2026-11-03 (in progress)

Started 2026-11-03. An offline audit found that the prior checker accepted
arbitrary question IDs, had no per-uid inventory observations and did not
require acknowledgment-to-usable timestamps. The first attempt to import the
G5 sampler directly failed because the local Python lacked LangGraph; the
sampler function was then executed from its AST with only standard-library
dependencies. Its pinned dataset produced 110 distinct IDs, with ordered
sample SHA-256 `35d122410ea845e517e209d8bd912e28f3ecb675cedae7908ed64f2f033fc1cc`.

The checker now requires the pinned dataset digest and ordered sample, exact
publication coverage for both callers (including the ten shared Q1/Q2
questions each caller asks), and later queries within that sample. This
means 120 Q1 and 120 Q2 query executions, and 100 Q3 executions, for 110
distinct question identities. The older paragraph above describing 110 Q1
and Q2 queries counted identities rather than caller executions; this dated
note corrects that count. Every
settled stage requires zero missing, extra, SHA, model and vector inventory
differences for both callers and both paths. Mutation stages require separate
acknowledgment and usable elapsed times; all seven stages require usable time
in episode order. The input is a stricter **internal run-result JSON** contract:
old incomplete JSON records fail closed; no filesystem format or UAPI changes.
The sample ID fixture was generated from the pinned G5 dataset and sampler.

Negative unit fixtures cover changed sample/order, omitted shared-caller
query, absent and nonzero revocation inventory, and missing or reversed
transition observations. An initial unit invocation failed because the test
fixture used the wrong parent directory; the fixture path was corrected, then
11 checker tests passed; the full offline G6 test discovery then passed 19
tests. This checker cannot establish that counts or times
were measured: the full mounted collector must emit and retain auditable raw
inventory/timing evidence. No VM, module, mount, benchmark or G6 gate run was
started in this round. The full runner, cgroup calibration and fresh three-run
gate remain pending after the security batch and host-window gate.
This offline round ended 2026-11-03; elapsed engineering time was not
metered, so no actual effort estimate is inferred from the calendar date.

## Per-caller inventory collector, 2026-11-03 (offline integration)

Started and ended 2026-11-03; engineering time was not metered. The G4
file-versus-cache inventory and G5 SQLite schema were inspected before this
implementation. G5 has no per-row model column, so the collector compares
the watcher's recorded model identity and recomputes each readable file's
content embedding with the pinned model. Under each caller's uid, it opens
the G5 database in SQLite read-only mode, scans the files that caller can
open, and compares item presence, file/content hashes and vector bytes.
It writes sorted oracle/index manifests, their digests and a per-key
discrepancy list without copying file contents. The stage snapshot records
the raw inventory filename and its SHA-256. It inventories both callers
even when the stage asks a focused query through only one caller. The smoke
runner now rejects nonzero inventory counts and installs the new helper in
its guest-side tool directory. Its docstring was corrected: the existing
code samples an uncalibrated cgroup peak, rather than omitting one.
The standalone inventory command refuses an existing output path; the gate
precreates and chowns a fresh path for the uid worker and marks that case
explicitly. A repeated standalone invocation was rejected in the unit test.

This is an internal user-space observation path; the module, UAPI, stored
file format and existing G5 command defaults did not change. The new
`inventory` command is opt-in. Offline fixtures use a fixed encoder and
small SQLite/file trees, so they do not test the pinned model, watcher,
permissions across real uids, mounted layer or cgroup charging. A permission
revocation fixture makes an unreadable file leave an extra indexed row and
checks that the collector catches it. On 2026-11-03, 25 offline G6 unit
tests, Python compilation of the changed scripts, `git diff --check`,
SPDX, retired-claims and site checks passed. Integration with the full G6 runner,
mounted smoke and raw-evidence audit remains pending after the security gate.

## Monotonic episode timing, 2026-11-03 (offline integration)

Started and ended 2026-11-03; engineering time was not metered. The watcher
settlement path uses wall-clock timestamps, while the checker requires
elapsed stage times. A separate `TransitionClock` now records elapsed
monotonic seconds from one run start. The smoke marks each path's publication,
update, revocation and deletion acknowledgment immediately after that path's
operation returns. Once both paths' search results and per-uid inventories
have passed the existing offline comparisons, it records usable context for
each path and preserves a partial transition receipt even on failure.
The clock rejects missing acknowledgment, out-of-order stages, duplicates,
backward time and an incomplete seven-stage episode. Its complete output
was checked against the existing G6 transition validator using a fake clock.
An offline mutation fixture confirmed each callback follows its own path's
operation. The G6 offline discovery passed 29 tests; changed scripts compiled
and `git diff --check` passed.

The smoke's usable timestamp is a conservative observation after **both**
paths finish and pass validation, so it includes sequential oracle/search
and inventory work. It is not yet a clean path-specific publication-to-usable
latency measurement for the G6 bound. No VM, mount, cgroup calibration or
full runner was exercised by this change. The future full collector must
preserve path-specific raw event times and separate its measurement overhead
before a gate result can be claimed.

## Inventory receipt verification, 2026-11-03 (offline integration)

Started and ended 2026-11-03; engineering time was not metered. The previous
checker accepted a zero inventory summary without opening the raw file that
the stage collector named. It now requires an explicit evidence directory,
an exact per-stage/uid/path inventory filename and a SHA-256 match for each
raw JSON. It verifies both manifest digests and recomputes missing, extra,
file/content-hash, model and vector differences from the sorted manifests.
The oracle manifest now includes content and vector digests, making those
comparisons independently reproducible from the saved receipt. Summary
counts and discrepancy lists must equal the reconstructed values. Missing
files, changed bytes, changed digests, mismatched counts, duplicate rows and
noncanonical filenames fail the check. The internal result JSON contract is
stricter; old result files without receipts fail closed. No filesystem format
or module UAPI changed.
The G6 offline discovery passed 33 tests, including real small SQLite/file
manifests and negative receipt fixtures; Python compilation, SPDX,
retired-claims, site and `git diff --check` passed.

The raw manifests still originate from the collector under each uid; this
offline consistency check does not independently prove its uid, filesystem
access or model execution. The complete G6 runner must preserve the raw
files and bind them to a run. Mounted smoke, cgroup calibration and the
three fresh gate repetitions remain unrun under the security/order gate.
