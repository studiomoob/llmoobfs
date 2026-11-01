# 0257 — G6 checker and verified-content observations (in progress)

Date: 2026-10-31. Work started 2026-10-31; investigation and implementation
are in progress. Estimated effort for the complete G6 implementation and
dedicated-host campaign: L (a week or more). No actual effort total or end
date is claimed yet; calendar time is separate from engineering effort.

Numbering note, 2026-10-31: the parallel corporate pilot committed journal
0254 while this documentation worktree also had a local journal 0254. Before
integration, the local G6 journals were renumbered from 0254/0255 to
0255/0256 and their references corrected. No result or protocol bound changed.


Numbering note, 2026-11-01: the corporate pilot had already committed journal
0255 in its separate branch. G6 journals were therefore moved from 0255/0256
to 0256/0257 before integration, preserving their prior contents. The
earlier numbering note remains as a record of the first local adjustment.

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

After an exclusive window on the asset host, copy the fixed source checkout,
exercise the seven-stage runner in smoke mode in a dedicated VM and correct
any observed failure. Then implement the full resource collector and fresh
three-run gate. The host is shared with
another session; schedule its window before any load or module operation.
No push, PR or public claim is part of this unit.
