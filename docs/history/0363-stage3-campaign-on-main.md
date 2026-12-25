# 0363 — The stage-3 campaign on `main` with E14: snapshot pipeline, driver, version `0.8.0` and scoped syzkaller calls

Started: 2026-12-21, 13:43 Brasília time; this draft written by 15:05. Ended: 2026-12-25 00:55
Brasília time, when the replay finished. Status: **done**: the campaign ran from 2026-12-21 19:56 to
2026-12-25 00:55 and met stage 3's syzkaller criterion (section "Result", added 2026-12-25);
the tag is recorded in journal 0365. Branch `claudiofp/stage3-campaign-main`, from `origin/main`
at `dbf61eb1`; merged by pull request 250 as `4a01a26f` on 2026-12-21.
Written by Claude Code (an AI assistant, a subagent of the coordinating session) for the
maintainer. Effort recorded: calendar time, most of it waiting for the shared host's VM lock.
Estimated effort: S.

## Goal

Prepare, without starting it, the new 72-hour syzkaller campaign of ADR-0051 on a `layer/` with
E14 (PR 245, journal 0354), the second step of the order of journal 0353 (E14, then one new
campaign, then the stage-3 tag).

## Decisions (maintainer, 2026-12-21)

1. The stage-3 tag is `v0.8.0-experimental`. The module version string is part of `layer/`
   (journal 0353), so `MODULE_VERSION("0.8.0")` goes to `main` before the snapshot is taken; the
   rest of a release commit (changelog section, `CITATION.cff`, surfaces naming the latest tag,
   package versions of the Arch and RPM recipes, which name `0.7.0` on the matrix branch) touches
   no `layer/` file and is done at the tag, as in journal 0351.
2. A replay stopped by its deadline does not count: the replay must finish (the question left
   open by journals 0327 and 0353; dated note in ADR-0051).
3. The syzkaller description gains scoped `QUERY2` and `QUERY3` calls before the campaign
   (`vm/` only).
4. The matrix branch (Arch, Fedora, Tumbleweed packages) merges before the tag; it does not touch
   `layer/`.
5. The campaign starts from the corpus of `fix-99dc380b` (1,194 programs) plus the seeds,
   which now include the two scoped ones: `SEED_CORPUS=~/b11night/fix-99dc380b/source/build/syzkaller/workdir/corpus.db`
   on the first start, as ADR-0051 item 2's "corpus kept" reads.

Consequence: this branch becomes a pull request; the snapshot is taken from `main` after it
merges, with the script below, and only then the campaign starts.

## How the previous snapshot was made (`fix-99dc380b`)

Read on the host (`~/b11night/fix-99dc380b/prepare-fix.sh`, its logs, and the driver
`~/b11night/stage3-72h-fix2.sh`):

- **Source**: a `git archive` tarball of `99dc380b` (`source-99dc380b.tar.gz`) unpacked into
  `source/`; every file's SHA-256 recorded before and after the preparation (equal).
- **syzkaller**: a copy of the host's checkout `~/b11night/syzkaller` (commit `8fb0ae89`, 2026-10-14)
  into the snapshot; the `descriptions` step of `vm/syzkaller-local.sh` copies
  `vm/syzkaller/moobfs.txt` into it, runs `syz-extract` and rebuilds syzkaller.
- **Kernel**: 6.12.116 (the pin of `.github/workflows/kasan.yml`), configured from
  `vm/kasan.config` + `vm/syzkaller/kernel.config` (kmemleak off since the second restart of
  journal 0327), copied from the previous snapshot and rebuilt because the fragment changed.
- **Image**: a copy of the base Debian trixie image `~/b11night/syzcache/image`, into which
  `vm/syzkaller/image-setup.sh` installs the module.
- **Corpus**: none carried over. The campaign started from the 17 seed files of
  `vm/syzkaller/seeds` (manager: `corpus : 53 (36 seeds)` at 2026-12-14 07:36:50) and ended with
  1,194 programs. The weekly and nightly rounds keep their corpus from night to night inside one
  snapshot's `build/syzkaller/workdir`; a new snapshot starts from the seeds.
- **No smoke** beyond the preparation's exit 0 and the equal checksums; the campaign itself was
  the first run.
- **Driver**: holds the nightly's slot locks A and B; deadline = start + 259,200 s of fuzzing +
  3,600 s (extended-permissions step) + 1,800 s (build) + 10,800 s (replay); `NIGHT_FUZZ_S=259200`,
  `NIGHT_REPLAY_S=10800`, CPUs 4 to 7, two VMs; `resume` continues after a reboot through an
  `@reboot` cron entry.

## Is `main`'s `layer/` final for the campaign?

`git diff origin/main origin/claudiofp/e14-cli -- layer/ include/` and the same against the local
branch `claudiofp/b57-matrix` (`9128df9a`; it is not on `origin`) are empty, and neither branch
changes `vm/syzkaller*`, `vm/kasan.config` or `.github/workflows/kasan.yml`; their `Makefile`
changes are user-space targets only. `vm/kasan.config`, `vm/syzkaller/` and the syzkaller scripts
are unchanged between `99dc380b` and `dbf61eb1`. The only further change to `layer/` before the
snapshot is this branch's version string.

## Corpus

ADR-0051 item 2 speaks of "the corpus kept since the S18 campaigns", but `fix-99dc380b`'s
campaign started from the seeds, as above. Item 1 restarts the campaign on a change to `layer/`;
it says nothing about the corpus. Starting from the seeds is what the previous campaign did, and
its coverage plateau then measures this code alone; starting from the 1,194 programs of
`fix-99dc380b` would reach the old plateau sooner. The driver starts from the seeds by default
and takes `SEED_CORPUS=<corpus.db>` on its first start for the other choice. The maintainer
decided on 2026-12-21 for the old corpus plus the seeds (decision 5): a corpus is a set of input
programs and does not depend on the `layer/` it was found on, and ADR-0051 item 2 names the kept
corpus. The coverage plateau is then measured on a campaign that starts from the old plateau.

## The syzkaller description and E14

Journal 0354 wrote that the description sends `QUERY2` with `flags` zero only. Not so: since
before E14, `flags` of `QUERY2`, each `QUERY2_BATCH` request and `QUERY3`'s base are
`int32[0:1]`, and `openat$moobfs_dom` opens any path; the smoke on `dbf61eb1` below shows
`query2_scope` at 7 of 22 PCs after 600 s (14 of 22 with this branch's calls) (dated note added to journal 0354). Two real gaps:

- no seed issued a scoped request, and the manager could drop bit 0 in any mutation;
- `ioctl$MOOB_IOC_QUERY3`, described since journal 0318, was never in the manager's
  `enable_syscalls` list in `vm/syzkaller-local.sh`, so syzkaller never generated it.

Changes (decision 3):

- `vm/syzkaller/moobfs.txt`: `moob_query2_t`, `moob_query2_batch`, `moob_query3_base` and
  `moob_query3` take the `flags` type as a template parameter; the existing calls pass
  `int32[0:1]` (as before); new calls `ioctl$MOOB_IOC_QUERY2_SCOPED`, `..._NEXT_SCOPED`,
  `..._BATCH_SCOPED` and `ioctl$MOOB_IOC_QUERY3_SCOPED` pass `const[MOOB_QUERY2_F_SCOPED, int32]`.
- Seeds `scoped-query2` (a scoped `QUERY2` on a directory below the domain and on the domain
  directory, then again after a file leaves the scope by rename) and `scoped-batch` (a scoped
  batch of two requests and a scoped `QUERY3` with two projected names, below the domain).
- `vm/syzkaller-local.sh`: `QUERY3` and the four scoped calls in `enable_syscalls`.

## Version

`layer/main.c`: `MODULE_VERSION("0.8.0")` (decision 1), the only `layer/` change, as in journal
0351. `make checkpatch` passes.

## Host scripts (outside the repository, on the Mac mini)

- `~/b11night/prepare-stage3-snapshot.sh <full sha>`: the steps of `prepare-fix.sh` with the
  commit as argument, into a new `~/b11night/main-<sha8>/` (refuses an existing `source/`); copies
  the 6.12.116 tree of `fix-99dc380b`, whose configuration equals the fragment, so the kernel is
  not rebuilt (the bzImage hash stays `5203c76a...`); writes `source/REVISION` (the only file added
  to the archive, so the reports name the revision instead of `unknown`); then a smoke of 600 s
  from the seeds on CPUs 4 to 7, two VMs, holding slots A and B, whose `build/syzkaller` output
  is moved to `smoke/` so the campaign does not start from it. Run under `flock ~/hostvm.lock`.
- `~/b11night/stage3-72h-main.sh start main-<sha8>` / `resume`: modelled on
  `stage3-72h-fix2.sh` (same slot locks, `NIGHT_FUZZ_S=259200`, CPUs 4 to 7, two VMs, resume),
  results in `~/b11night/stage3-72h-main/`. For decision 2: `NIGHT_REPLAY_S=43200` (12 h; the
  previous replay ran about 14 s a program on two guests, 952 programs in 13,500 s, so 12 h is
  about 3,000 programs against 1,211 then) and the deadline is start + 259,200 + 3,600 + 1,800 +
  43,200 s. The fuzzing is capped at 72 h whatever the reserve, and the replay ends when it is
  done, so the reserve costs nothing when unused. If the replay still stops at the deadline, the
  driver runs `vm/syzkaller-replay.sh` again with the same cache (only the programs left), up to
  `REPLAY_CONT_S` (default 12 h), into `replay-cont/`; the campaign is marked done only when that
  exits 0. Not started; no cron entry added.

## Evidence

All on the Mac mini (x86-64, KVM), under `flock ~/hostvm.lock`, after another session's RPM and
file-manager VMs; times in Brasília time.

**1. Pipeline proof on `main` as it is (`dbf61eb1`, tree `8e6b6adb`), `~/b11night/main-dbf61eb1/`.**
Archive SHA-256 `da95cb91...18910e7`, equal on both ends. Lock taken 14:15:10.

- Preparation 14:15:10 to 14:25:56, `prep.done` `exit=0`; source checksums before and after
  equal. `moobfs_layer.ko` `e3acc1e2...`; bzImage `5203c76a...`, the hash of `fix-99dc380b`'s,
  so the kernel was not rebuilt; image `5d1fcea7...`.
- Smoke 14:25:56 to 14:36:00, 600 s, `rc=0`, `sources_equal=1`:
  `corpus=648 coverage=12814 exec total=40158`, `crash_dirs=0`, `layer_functions_listed=202`;
  manager at start `corpus : 53 (36 seeds)`. `query2_scope` 7 of 22 PCs, `moobl_root_ioctl`
  75 of 148.

**2. This branch (`47217f0f`: version `0.8.0` and the scoped calls), `~/b11night/trial-47217f0f/`**
(a trial directory, not a campaign snapshot; `SNAPDIR` of the same script).

- Preparation 14:36:01 to 14:45:56, `exit=0`: syz-extract, `make descriptions` and the syzkaller
  build accepted the changed description. The module reports `version=0.8.0`. The only source
  file changed by the preparation is `vm/syzkaller/moobfs.txt.const`, which gained
  `MOOB_QUERY2_F_SCOPED = amd64:1`; committed here (`a70f82bc`), so a snapshot of the merged
  branch keeps equal checksums.
- Smoke 14:45:56 to 14:56:01, 600 s, `rc=0`: `corpus=608 coverage=12812 exec total=38073`,
  `crash_dirs=0`; manager at start `corpus : 55 (36 seeds)` (the two new seeds parsed and
  loaded). In the 614 programs of the corpus after 600 s: `QUERY2_SCOPED` in 7, `QUERY2_NEXT_SCOPED`
  in 1, `QUERY2_BATCH_SCOPED` in 6, `QUERY3_SCOPED` in 14, `QUERY3` in 1. `query2_scope` 14 of 22
  PCs, `moobl_root_ioctl` 130 of 148 (`do_query3` is inlined there).

**3. Repository checks** (macOS): `make checkpatch` rc 0 (checkpatch.pl of v6.12.116 fetched from
the GitHub mirror after git.kernel.org answered 403, hashes verified; no warning); `make lint`
rc 0; `sh scripts/check-retired-claims.sh` `RETIRED_CLAIMS_OK`.

Not done: no full `make vm-test` or KASAN suite on this branch (its `layer/` change is the
version string); no negative round (no fix). The 600 s smokes say the pipeline and the
description work; they are not campaign evidence.

## Result (added 2026-12-25)

Read on the test host from `~/b11night/stage3-72h-main/` (the driver's log, `manager.log`, the
report and `replay/`) and from the snapshot `~/b11night/main-4a01a26f/`; times in Brasília time.

- **Start.** Pull request 250 merged into `main` as `4a01a26f` on 2026-12-21. The snapshot was
  prepared from it with `prepare-stage3-snapshot.sh` under the VM lock: `prep.done` `exit=0`, the
  source checksums equal before and after, and its 600 s smoke from the seeds passed. The `@reboot`
  entry of the crontab runs `stage3-72h-main.sh resume` instead of the stale `stage3-72h-fix2.sh`
  one. The driver started at 2026-12-21 19:56 with `SEED_CORPUS` set to `fix-99dc380b`'s corpus
  (decision 5); the extended-permissions step passed under KASAN by 2026-12-21 20:39, and the
  manager started with `corpus : 1239 (36 seeds)`, the old corpus and the seeds.
- **Fuzzing.** From 2026-12-21 20:41 to 2026-12-24 20:41, 72 hours, on CPUs 4 to 7 with two VMs,
  with no interruption: the host did not reboot and `resume` never ran. At the end: 2,896,341
  executions, a corpus of 1,145 programs, coverage 15,949.
- **Coverage plateau.** 24 hours before the end, coverage was 15,948: 0.0 % growth over the
  campaign's last 24 hours, under ADR-0051's 1 % limit. It last grew 7 hours before the fuzzing
  ended.
- **Reports.** No crash directory (`crash_dirs=0`) and no open report.
- **Replay** (ADR-0032). From 2026-12-24 20:41 to 2026-12-25 00:55 (4 h 14 min), in `replay/`: 1,164
  of 1,164 programs replayed, none failed; it finished within the driver's 12-hour reserve.
- **Same code as the tag.** `git diff 4a01a26f 1127c908 -- layer/ include/` is empty, `1127c908`
  being the release branch `claudiofp/v0.8.0-release` when its markers were filled (2026-12-25,
  journal 0365); the tagged merge commit is checked again there.

So ADR-0051 item 1 is met on this snapshot (72 hours of fuzzing, no open report, a coverage
plateau), and so is decision 2 above (the replay finished).

Limitations: the campaign started from `fix-99dc380b`'s corpus (decision 5), so its plateau is
measured from near the old one, as the section "Corpus" says. A campaign with no crash shows that
syzkaller found none in these hours with this description; it does not show that `layer/` has no
defect.

## What remains

1. The maintainer reviews this branch; pull request; merge into `main` (and the matrix branch).
2. On the host: `git archive` of the merged `main`, `prepare-stage3-snapshot.sh <sha>` under the
   VM lock, check `prep.done` `exit=0`, equal checksums and the smoke.
3. The `@reboot` line for the resume, in place of the stale one of `stage3-72h-fix2.sh`
   (whose campaign has `report.done`, so it exits at once):
   `@reboot sleep 240; sh "$HOME/b11night/stage3-72h-main.sh" resume >> "$HOME/b11night/stage3-72h-main.cron.log" 2>&1`;
   then the start, detached:
   `cd ~/b11night && SEED_CORPUS=$HOME/b11night/fix-99dc380b/source/build/syzkaller/workdir/corpus.db setsid nohup sh stage3-72h-main.sh start main-<sha8> >> stage3-72h-main.launch.log 2>&1 < /dev/null &`.
4. Seventy-two hours of fuzzing and the complete replay; the result in this journal, the
   surfaces, then the tag `v0.8.0-experimental` with its release commit (changelog section,
   `CITATION.cff`, the Arch and RPM recipe versions, surfaces naming the latest tag).

*Note, 2026-12-25:* items 1 to 3 are done, and so is item 4's campaign (section "Result"). The
result in the surfaces, the release commit and the tag are journal 0365's.
