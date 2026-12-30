# 0402 — E3 and E5 closed: the isolating negative rounds for creation, ACLs and file flags; E5's count and cost of reproduction

Started: 2026-12-30, about 07:30 Brasília time. Ended: 2026-12-30, 14:21 Brasília time (read
from `TZ=America/Sao_Paulo date`). Recorded: calendar time of one session, most of it waiting
for the test host's shared VM lock; that is calendar time, not effort. The roadmap estimates
are M for E3 and M for the E5 pilot, for the whole items; this session did their last parts.

Status: **done on a local branch, not pushed, no pull request**. Branch
`claudiofp/e3-e5-close`, from `origin/main` `aef9086d`. Written by Claude Code (an AI
assistant, a subagent of the maintainer's coordinating session); no person reviewed the code.
No change to `layer/`, `include/` or the on-disk format.

## Goal

Roadmap E3 (journal 0330): what was left was the isolating negative round for creation (case 8
of `stackcve stale`) and the negative rounds for the ACL and file-flag cases (cases 6 and 7),
for which journal 0330 named the change but ran only the `setattr` one. Roadmap E5 (journals
0332, 0334, 0335, 0358): the row still said that the count of reproduced findings and the cost
of reproduction were to be recorded.

## E3: decisions

- **No new test case was needed.** Cases 6, 7 and 8 already exist in `tests/stackcve.c stale`
  and pass; what was missing were rounds showing that each fails when its own protection is
  gone and that no other case moves.
- **The `stale` mode now judges all nine cases before it fails** and names the failing ones by
  number (`STACKCVE_FAIL: stale case 6; first '...'`), and its per-case lines carry the number.
  Before, it stopped at the first mismatch, so a round could not show that it moved one case
  only. The pass line and the step's failure tags are unchanged.
- **The three rounds**, each a diff to `layer/main.c` of this branch applied in a throwaway clone
  on the test host, never committed (kept with the run logs outside the repository):
  - *ACL:* the lower `vfs_set_acl()` in `moobl_set_acl()` under the mounter's credentials
    (`override_creds(MOOBL_SB(...)->creds)`). Expected: case 6 only.
  - *File flags:* the lower `vfs_fileattr_set()` in `moobl_fileattr_set()` under the mounter's
    credentials. Expected: case 7 only.
  - *Creation, isolating:* as proposed in journal 0330 ("VM runs"): the directory inode
    operations get their own permission function that judges the layer's (stale) inode,
    `generic_permission(&nop_mnt_idmap, inode, mask)` after `if (mask & MAY_NOT_BLOCK) return
    -ECHILD;` (layer inodes have no `.get_inode_acl`, journal 0330), the file tables keep
    `moobl_permission()`, and `moobl_vfs_create()` in `moobl_create()` runs under the mounter's
    credentials. Expected: case 8 only; case 9 (by path) stays refused, because a path walk
    revalidates the directory and refreshes the layer's inode.
- **Why each round reaches only its case.** The VFS checks the owner on the layer's cached inode
  first (`set_posix_acl()` and `vfs_fileattr_set()`: `inode_owner_or_capable()`; an `O_CREAT`
  open: `may_o_create()`), and that inode still says uid 1001 or mode 0777; the lower's own
  check, made with the caller's credentials, is the guard. Run as the mounter, the lower call
  succeeds. Sources in `docs/references.md` §129, on 6.12.116 and 7.3.4.

## E3: runs

Test host (Mac mini, Debian 13, KVM), every guest under the shared lock (`flock
~/hostvm.lock`, `taskset -c 0-3`), in clones of a bundle of `be1d1353` under `~/e3e5`. Each run
is, from the clone's root:

```sh
MOOB_VM_KVM=1 MOOB_DEBIAN_KERNEL=<kernel> MOOB_ONLY="<steps>" sh vm/run.sh
```

Kernels: Debian `6.12.111+deb13-amd64` (the suite's default) and `7.3.4+deb14-amd64` (sid).
The negative rounds run `MOOB_ONLY=stackcve`, the step their cases are in; the module changes
touch no other step's subject that this item covers. Times are Brasília time and include the
wait for the lock (other agents' guests ran between these).

| When (12-30) | Tree | Kernel | Steps | Result |
| --- | --- | --- | --- | --- |
| 07:37–07:55 | `be1d1353` | 6.12.111 | `stackcve stackcverm` | rc 0: `STACKCVE_PRIVX_PASS`, `STACKCVE_STALE_PASS` (9 cases), `STACKCVE_USERNS_PASS` on ext4, btrfs and XFS; `STACKCVE_DEPTH_PASS ... overlay: not tested (no overlay in this kernel)`; `STACKCVE_CAPRM_PASS`; `MOOBFS_ONLY_PASS` |
| 07:55–08:35 | + ACL round | 6.12.111 | `stackcve` | rc 1 as required: `STACKCVE_FAIL: stale case 6; first 'access ACL on st/a (owner 1001 -> 0 behind)': the lower refuses it with EPERM, the layer answered ok`, `MOOBFS_VM_FAIL: sc-stale-ext4`; cases 1–5 and 7–9 as in the positive run |
| 08:35–09:40 | + file-flag round | 6.12.111 | `stackcve` | rc 1 as required: `stale case 7` (`FS_IOC_SETFLAGS nodump ... the layer answered ok`), `sc-stale-ext4`; every other case as in the positive run |
| 09:40–10:20 | + creation round | 6.12.111 | `stackcve` | rc 1 as required: `stale case 8` (`create in st/d ... through a held descriptor ... the layer answered ok`), `sc-stale-ext4`; case 9 `EACCES`, every other case as in the positive run |
| 10:20–11:03 | `be1d1353` | 7.3.4 | `stackcve stackcverm` | rc 0: the same markers as on 6.12.111 (privx, stale with 9 cases, userns on the three lowers; depth with overlay "not tested"; `STACKCVE_CAPRM_PASS`); `MOOBFS_ONLY_PASS` |
| 11:03–13:06 | + ACL round | 7.3.4 | `stackcve` | rc 1 as required: `stale case 6`, `sc-stale-ext4`; every other case as in the positive run |
| 13:06–13:36 | + file-flag round | 7.3.4 | `stackcve` | rc 1 as required: `stale case 7`, `sc-stale-ext4`; every other case as in the positive run |
| 13:36–14:18 | + creation round | 7.3.4 | `stackcve` | rc 1 as required: `stale case 8`, `sc-stale-ext4`; case 9 `EACCES`, every other case as in the positive run |

No run printed an oops, `BUG:`, `WARNING:` or a call trace (the only `warning:` in the logs is the static link's `dlopen` notice of the test build). On both kernels the userns mode printed, as before, "lower v3 rootid 1001, layer EINVAL" for the namespace root's own file (journal 0330, open question 1). Not run: these rounds under KASAN/lockdep (no
layer change is proposed and the diffs are test devices, not corrections; AGENTS.md asks KASAN
for a change that affects locking or lifetime), and on btrfs and XFS (the step stops at its
first lower, ext4, by design; the positive runs cover all three).

## E3: what stays as it was

- `STACKCVE_PRIVX_PASS` has no negative round within `layer/`: the VFS refuses those calls on
  the layer's own inode before the layer is called (journal 0330). The marker pins behaviour.
- The overlay half of `STACKCVE_DEPTH_PASS` is still not run with overlayfs present on the
  Debian harness, and its outcome under KASAN is not recorded (journal 0330's note). Its `/proc`
  half and its negative round stand (journal 0330).
- `stackcverm` passed here on both kernels. The maintainer decided on 2026-12-30 that it runs as
  part of `stackcve` from now on (`vm/suite-stackcve.sh`); naming `stackcverm` alone still runs
  only it.
- Journal 0330's two open questions (a namespace root's `setcap` through the layer gets EINVAL
  where the lower accepts; whether sysfs-like lowers are accepted) stand. The maintainer decided
  on 2026-12-30 that they are investigated after the next correction that touches which lowers
  the mount accepts, as that work changes the same code.

E3's validation ("each test fails on a build with the check removed, negative round in a
clone") is now met for every case that a change confined to `layer/` can reach: the stale cases
1–9 (journal 0330 for 1–5, this journal for 6–8, case 9 together with 8's guard), userns and
the depth check; `privx` cannot be reached from `layer/`, as stated. E3 is done.

## E5: the count of reproduced findings and the cost of reproduction

Computed from journals 0332, 0334, 0335 and 0358 only; nothing was run for this part. Journal
0358 had already recorded the count and the search's cost and called the pilot done, while the
roadmap row still said that the count and the cost of reproduction were left; this section
gathers the reproduction's cost from the journals, says what was never recorded, and closes the
row.

**Count.** 30 seed patterns, 23 candidates examined, 19 dismissed by the assistant's adversarial
check (one of them as a duplicate of a register entry reached by one more path), 4 survivors
(journal 0332). Five candidates were given reproducers: the 4 survivors and that duplicate (V1,
V2, V3, P1, P2). All 5 reproduced, first under KVM on Debian 6.12.111 (before journals 0334 and
0335), then under KASAN/UBSAN/lockdep/kmemleak on 6.12.116 on the tree before the fixes, and
none on the tree after them (journal 0358). So: 5 reproduced of 5 run, no false positive among
those run, 2 of the 5 security-relevant (low; disclosed together as one advisory, journal 0351),
all 5 fixed with a regression test and a negative round (journals 0334, 0335). The 19 dismissed
candidates were never run, so what the pilot missed is unknown.

**Cost, as recorded.** Times are Brasília calendar time; none of them is effort.

| Phase | When | Recorded cost | Source |
| --- | --- | --- | --- |
| Search: seeds, candidates, adversarial check, reproducers written | 2026-12-12, about 10:55 to 11:35 | about 40 minutes of one AI agent's session; 300,000 to 400,000 tokens of context read (an estimate from the session's size) | 0332 |
| First reproduction, under KVM (6.12.111), all five on ext4, btrfs and XFS | 2026-12-12, between 11:35 (end of 0332) and 13:12 (start of 0334) | **not recorded**: neither the run's duration nor its tokens; its logs stayed on the host | 0334, 0358 |
| Fixes and regression tests (V1, P1, P2 with the E3 finding; V2, V3) | 2026-12-12, 13:12 to 13:25 and 13:13 to 13:24 (two agents in parallel) | about 15 and 11 minutes of agent sessions; tokens not recorded | 0334, 0335 |
| Fix runs and negative rounds in a VM | 2026-12-12, 13:25 to 13:40 and 14:09 to 14:20 | about 15 and 11 minutes of VM time (both blocks include the E3 finding's step, `stackcverm`) | 0334, 0335 |
| P2's extension after upstream's fix of the same class | 2026-12-12, 16:31 to 17:10 | about 20 minutes of an agent's session and 9 minutes of VM time | 0334 |
| Confirmation under KASAN, the rule's run: the tree before the fixes | 2026-12-18, 19:47 to 20:52 | about 65 minutes of VM time for the five (KASAN kernel already built) | 0358 |
| Confirmation under KASAN: the tree with the fixes, and the KVM runs of both trees | 2026-12-18, 15:50 to 16:25, 17:55 to 19:46 and 20:52 to 21:33 | VM time shared with E4 and mostly waiting for the shared lock; one KASAN kernel rebuild (about 13 minutes); V2's part of one KASAN run lost to a harness timeout (its idle window) | 0358 |

Per reproduced finding, from the recorded numbers only: about 8 minutes and 60,000 to 80,000
tokens of search, and about 13 minutes of KASAN VM time on the tree before the fixes.

**Not recorded anywhere, so unknown:** the tokens of every session after the search (first
reproduction, fixes, the KASAN round); the duration of the first reproduction under KVM; the
VM time of the KVM runs net of the wait for the shared lock; any person's time (no person
reviewed the candidates or the fixes, journals 0332, 0334 and 0335 say so); money (the sessions
were not billed per token in any record).

E5's validation ("candidates, reproduced findings and cost recorded") is met with these
unknowns stated; the row is closed. A second pilot seeded with the fixes made since is a new
item, not part of E5 (journal 0358, next steps).

## Changes

- `tests/stackcve.c`: `stale` judges every case before failing, numbers its lines and names the
  failing cases.
- `ROADMAP.md`: rows E3 and E5 only.
- `docs/testing.md`: the `STACKCVE_STALE_PASS` row (its negative rounds).
- `docs/assurance-case.md` C1: the evidence sentence said "each with a negative round"; it now
  says which.
- Journal 0330: a dated note; journal 0332: a dated note.
- `CHANGELOG.md`, `docs/references.md` §129, this journal and its index line;
  `docs/retired-claims.txt`.

## Checks

KASAN, `make checkpatch` (no C change under `layer/` or `kernel/` is committed), the full suite
and the s390x guest were not run. Locally: `make lint` exit 0 (`check-requirements: 51 requirements, 112 distinct markers claimed`), `sh scripts/check-retired-claims.sh` `RETIRED_CLAIMS_OK` (four old wordings added), `git diff --check` clean. The changed test program was built by the guests' `vm/build-tests.sh` (static, `-Werror`) on both kernels' images.

## Limitations

- The negative rounds ran on ext4 only (the step's first lower); a round that passed ext4 would
  have gone on to btrfs and XFS.
- The isolating creation round replaces the directories' permission function as a test device;
  it is not a change anyone proposes.
- E5's cost has the unknowns listed above; they cannot be recovered from the records.

## Next steps

- The maintainer approved the sign-off, push, pull request and merge after CI on 2026-12-30; no
  person has reviewed the change line by line. E3 and E5 leave the roadmap's open list.
- Journal 0330's two questions: an investigation after the lower-acceptance correction.
- Host clean-up: `~/e3e5` on the test host (clones, diffs, logs) once this is merged.
