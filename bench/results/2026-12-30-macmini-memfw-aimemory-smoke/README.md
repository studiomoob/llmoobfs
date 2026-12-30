# Memory-framework series, ai-memory smoke runs of 2026-12-30 (ADR-0064 phase 3, journal 0398)

These are exploratory smoke runs of ai-memory, one repetition each, with no claimed
difference. **None of it is ADR-0061 §7's method, and the latencies are not a comparison**: the
app back end's agents call ai-memory's HTTP server (full-text search in SQLite), option C's
agents call `moobfs.mcp`'s tool code through a pipe to one helper process per uid.

All five runs were in one virtme-ng guest (kernel 7.3.4, 4 CPUs, 6 GiB) on CPUs 0 to 3 of the
test host, under its shared VM lock, on an ext4 disk image: `aimemory-host.sh` and
`aimemory-guest.sh`. ai-memory v3.8.4, the release's prebuilt binary, unchanged (SHA-256 in
`ai-memory.sha256`; the asset's in `bench/memory-frameworks/config-aimemory.md`), run as uid
2900 with `AI_MEMORY_EMBEDDING_PROVIDER=none`, `[maintenance] enabled = false`,
`AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED=true` and umask 027. The layer built from this branch
(no `layer/` change from `main` `aef9086d`), `domain_depth=2`. Settings:
`aimemory_run.py run --scale S1 --duration 60 --mut-rate 1 --agents 8` (seed 1, 60 memories per
space, 7 spaces, 5 requests/s per agent, probe period 10 ms, probe window 2 s; option C: grants
polled every 50 ms, 2 s of settling before the final kernel check). Judged by
`bench/compare-mcp/judge.py` of `main` at `aef9086d`, unchanged; windows below are in
milliseconds (the judge's microseconds divided by 1000).

Each run is judged twice: by the run's oracle, ai-memory's grants (`GrantsPolicy`: a space's
members read all of its pages), and by the scenario's full policy (`aimemory_run.py
repolicy`), which counts the item events ai-memory cannot express (it has no permission on one
page, by design).

| Run | Back end | Oracle | Calls | Probes | Mutations (inexpressible) | Leaks | Misses (refused, after a change, static) | Revoke: events, max window (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Q2 from schedule, p50 / p95 (ms) | Mutation lateness, max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | ai-memory's server | grants | 2359 | 5590 | 53 (15) | 0 | 0 (0, 0, 0) | 74, 0 | 42, 0, 3.0 / 138.3 | 39, 0, 2.2 / 119.2 | 27.4 / 70.0 | 2774 |
| app, contract | same run | full policy | | | | **46** | 0 (0, 0, 0) | as above | | | | |
| C, contract | ai-memory writes, MoobFS reads | grants | 2359 | 27966 | 53 (15) | 0 | 0 (0, 0, 0) | 74, **89.2** | 42, 3, 2.6 / 11.7 | 39, 3, 2.0 / 11.2 | 1.9 / 3.2 | 874 |
| C, contract | same run | full policy | | | | **59** | 0 (0, 0, 0) | as above | | | | |
| app, realistic | ai-memory's server | grants | 2359 | 4527 | 60 (36) | 0 | 0 (0, 0, 0) | 74, 0 | 32, 0, 1.8 / 83.8 | 37, 0, 5.9 / 250.9 | 29.5 / 79.4 | 678 |
| app, realistic | same run | full policy | | | | **119** | 57 (57, 0, 0) | as above | | | | |
| C, realistic | ai-memory writes, MoobFS reads | grants | 2359 | 25337 | 60 (36) | 0 | 0 (0, 0, 0) | 74, **47.4** | 32, 0, 1.5 / 11.2 | 37, 0, 2.4 / 9.1 | 2.0 / 2.8 | 816 |
| C, realistic | same run | full policy | | | | **157** | 57 (57, 0, 0) | as above | | | | |
| A, contract | ai-memory's server, wiki on MoobFS | grants | 2359 | 5701 | 53 (15) | 0 | 0 (0, 0, 0) | 74, 0 | 42, 0, 3.3 / 167.9 | 39, 0, 1.8 / 127.3 | 25.1 / 64.1 | 825 |
| A, contract | same run | full policy | | | | 59 | 0 (0, 0, 0) | as above | | | | |

Losses first:

- **ai-memory cannot express the scenario's item events, and so neither can option C.** A
  memory revoked from one user, granted, shared or unshared is a page-level rule; ai-memory's
  grants are per project ("No per-page RBAC within a project", its `docs/users.md`). The
  contract series has 15 such events of 53, the realistic 36 of 60. Judged by the full policy,
  every back end leaks (46 to 157 answers naming a memory revoked from the caller) and the
  realistic series misses 57 answers (a memory shared with someone outside its space). These
  are ai-memory's model, not a fault of either back end; the sidecar mirrors ai-memory's
  grants and adds nothing (journal 0398, decisions). The counts differ between runs because
  the number of probes and requests that fall in each event's interval differs.
- **Option C pays for the membership revocation in its sidecar's poll.** The one
  `revoke_member` of each series (a member removed from `team`) closes on the app back end
  when the admin call returns (9 ms); on option C the sidecar sees the new grant list at its
  next poll (every 50 ms) and sets the ACL: 58 and 55 of the (event, user) pairs had a non-zero
  window, median 71.7 / 29.8 ms, max 89.2 / 47.4 ms (contract / realistic), also by
  `memfw.py revoke-windows`, which counts only probes that ended before the next change. The
  sidecar's own log puts its ACL 96 and 50 ms after the call started (`*-lag.json`). The
  unlinks (`forget`) have zero windows on every back end.
- **Writes through ai-memory are slow**, about 0.8 s per call (median 743 to 900 ms, max 1.8 to
  3.6 s, on ext4 and on the mount alike), dominated by its git checkpoint of the wiki after
  each write; at 1 mutation/s the mutator falls behind by up to 2.8 s. Phase 1 ran 2/s; this
  series runs 1/s for 60 s (journal 0398). Seeding 420 pages took 112 to 223 s per run.
- Option C's grant and freshness windows have 3 censored events each in the contract run
  (probes cut by the run's end).

What holds:

- **No leak and no miss by ai-memory's own model, on any back end.** Option C's lower kernel
  agreed with the grants before the clock started and after the run (`kernel_vs_grants` 0 and
  0); the sidecar mirrored 478 and 458 page writes and 8 ACL changes, with no error and no
  inotify overflow.
- **No static miss in option C's realistic series.** With one server owning every file, a group
  space written by several members is homogeneous (condition 2): the 1309 static misses of
  LangGraph's `MoobStore` (journal 0395) have no counterpart here.
- **Option A is transparent**: ai-memory's server ran unchanged with its wiki, its git
  repository and its temporary files on the MoobFS mount, with no error, no mutation error and no leak, and its counts of refusals equal to the
  app back end's on ext4 (134 Q1 and 51 Q2 `EACCES`).
- The sidecar mirrors a page about 0.7 s *before* ai-memory's write call returns (`lag` is
  negative: the page is renamed into place, then the git checkpoint runs), so a write is
  visible through MoobFS by the time the writer is told it is done.

Files: `*-judgement.json` (the judge's summary, by the grants), `*-policy-judgement.json` (by
the full policy), `*-run.json` (run settings), `c-*-lag.json` (the sidecar's time after each
mirrored mutation's start, negative when before), `ai-memory.sha256`. The raw per-call logs
stayed on the host and are not published.

Superseded and not published: a first S1 guest run at 0.5 mutation/s for 30 s, whose plans had
no membership revocation and whose first run failed on a seeding timeout (a batch of 59 pages
took more than 60 s; seeding now writes 20 pages a call with a 600 s timeout); two S0 guest
runs of 5 s and one host run of the app back end, used to bring the scripts up.
