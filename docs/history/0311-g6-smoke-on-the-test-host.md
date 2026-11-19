# 0311 — G6: the exploratory smoke on the test host, on the current module

Date: 2026-11-19. Work started at about 05:50 Brasília time and ended at 12:33 (calendar time,
almost all of it machine time). Status: **done; exploratory, not a G6 gate result.** Branch
`claudiofp/b42-g6`. Work done by Claude Code (an AI assistant) for the maintainer.

## Goal

The next step of journal 0309: a first mounted run of the G6 code on the module of today's
`main` (journal 0309, "Limitations": none existed), before the formal runs of protocol §15.5.

## Decision

The smoke runs on the test host itself under virtme-ng (`vm/g6-smoke-host.sh`, the host's
Debian 6.12.111 kernel), not in the libvirt guest that `vm/g6-libvirt-guest.py` expects: the
guest of decision D3 is not set up yet (hostname `moobfs-g6`, disk `moobg6data`, and the G5
assets' `manifest.json` and `venv-packages.json` missing from `/opt/g5-0197`). The smoke is
exploratory by its own marker and decides nothing for G6.

## Runs

- `make lint` at `ee914cd` on the test host: pass (05:55).
- First smoke at `ee914cd`, 05:56: failed at once, `usermod: cannot open /etc/gshadow`.
  `bench/client/g1_mounted.py` `ensure_users()` added the test users to `moobteam` with
  `usermod -aG` every time; a virtme-ng guest shares the host's `/etc`, read-only, so the write
  failed although the users were already members.
- Fix, `a89a59b`: `usermod` only when the user is not yet a member of the group.
- Second smoke at `a89a59b`, from 05:57 to 12:33: `G6_SMOKE_EPISODE_COMPLETE`,
  `G6_SMOKE_HOST_DONE`, rc 0. Module SHA-256 `d86056f8…`, Python 3.13.5, the pinned G5 dataset
  and model of `/opt/g5-0197` (their SHA-256 in the run's `environment.txt`).

## What the second smoke showed

- 3 022 memory files planted in 401 s (alice 991, bob 1 022, team 1 009); preflight queries of
  484, 506 and 504 results in under 0.1 s each.
- Seven stages: publish (20 queries), update (4), revoke (2), delete (4), watcher restart (4),
  remount (4), restore (4; `G3_RESTORE_OK` twice). In every stage and query, the MoobFS client
  and the plain client gave the oracle's vector, lexical and fused rankings and eligible counts,
  and the content hashes of what they returned matched the oracle's; neither dropped a result as
  unreadable or stale, and neither left a file unindexed.
- Median query time per stage: MoobFS 0.036 to 0.050 s, plain 0.034 to 0.042 s; cold index
  0.067 s and 0.048 s. The module's index grew from 0 to 697 742 bytes. The heterogeneous check:
  bob can open the shared file and `QUERY2` does not include its key, as specified.
- These numbers are one exploratory episode on a host that also ran other VM tests that
  morning; they are not measurements under protocol §15.

## Limitations

- Exploratory only: one episode, under virtme-ng on the host kernel, not in the D3 guest, with
  other runs sharing the host.
- The formal runs still need the D3 guest, or a launcher change recorded by its own decision.

## Next step

With the maintainer: set up the D3 guest on the test host (or decide a launcher for
virtme-ng), then the launcher's preflight, the calibration and the three gate runs of §15.
