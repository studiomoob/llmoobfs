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
`AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED=true` and umask 027; the public space `org` set `open`
after its first page, the other spaces restricted with grants per project (the maintainer's
decisions of 2026-12-30, journal 0398). The layer built from this branch
(no `layer/` change from `main` `91561155`), `domain_depth=2`. Settings:
`aimemory_run.py run --scale S1 --duration 60 --mut-rate 1 --agents 8` (seed 1, 60 memories per
space, 7 spaces, 5 requests/s per agent, probe period 10 ms, probe window 2 s; option C: grants
polled every 50 ms, 2 s of settling before the final kernel check). Judged by
`bench/compare-mcp/judge.py` of `main` at `91561155` (pull request 289: a probe that ends after
the memory's next change leaves the window), unchanged; windows below are in
milliseconds (the judge's microseconds divided by 1000).

Each run is judged twice: by the run's oracle, ai-memory's grants (`GrantsPolicy`: a space's
members read all of its pages), and by the scenario's full policy (`aimemory_run.py
repolicy`), which counts the item events ai-memory cannot express (it has no permission on one
page, by design).

| Run | Back end | Oracle | Calls | Probes | Mutations (inexpressible) | Leaks | Misses (refused, after a change, static) | Revoke: events, max window (ms) | Grant: events, censored, median / max (ms) | Fresh: events, censored, median / max (ms) | Q2 from schedule, p50 / p95 (ms) | Mutation lateness, max (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| app, contract | ai-memory's server | grants | 2359 | 6375 | 53 (15) | 0 | 0 (0, 0, 0) | 74, 0 | 42, 0, 2.3 / 113.1 | 39, 0, 2.6 / 107.2 | 23.3 / 65.7 | 10011 |
| app, contract | same run | full policy | | | | **53** | 0 (0, 0, 0) | as above | | | | |
| C, contract | ai-memory writes, MoobFS reads | grants | 2359 | 28273 | 53 (15) | 0 | 0 (0, 0, 0) | 74, **62.1** | 42, 3, 3.0 / 12.1 | 39, 3, 2.2 / 9.2 | 1.9 / 3.1 | 3309 |
| C, contract | same run | full policy | | | | **55** | 0 (0, 0, 0) | as above | | | | |
| app, realistic | ai-memory's server | grants | 2359 | 4726 | 60 (36) | 0 | 0 (0, 0, 0) | 74, 0 | 32, 0, 1.5 / 101.0 | 37, 0, 2.4 / 119.8 | 28.7 / 75.1 | 6009 |
| app, realistic | same run | full policy | | | | **115** | 56 (56, 0, 0) | as above | | | | |
| C, realistic | ai-memory writes, MoobFS reads | grants | 2359 | 25690 | 60 (36) | 0 | 0 (0, 0, 0) | 74, **56.3** | 32, 0, 2.1 / 7.1 | 37, 0, 2.4 / 9.9 | 2.0 / 3.0 | 2245 |
| C, realistic | same run | full policy | | | | **157** | 57 (57, 0, 0) | as above | | | | |
| A, contract | ai-memory's server, wiki on MoobFS | grants | 2359 | 6425 | 53 (15) | 0 | 0 (0, 0, 0) | 74, 0 | 42, 0, 1.9 / 123.9 | 39, 0, 1.8 / 92.8 | 23.6 / 65.4 | 6377 |
| A, contract | same run | full policy | | | | 40 | 0 (0, 0, 0) | as above | | | | |

Losses first:

- **ai-memory cannot express the scenario's item events, and so neither can option C.** A
  memory revoked from one user, granted, shared or unshared is a page-level rule; ai-memory's
  grants are per project ("No per-page RBAC within a project", its `docs/users.md`). The
  contract series has 15 such events of 53, the realistic 36 of 60. Judged by the full policy,
  every back end leaks (40 to 157 answers naming a memory revoked from the caller) and the
  realistic series misses 56 and 57 answers (a memory shared with someone outside its space).
  These are ai-memory's model, not a fault of either back end; the sidecar mirrors ai-memory's
  grants and adds nothing (the maintainer's decision of 2026-12-30). The counts differ between
  runs because the number of probes and requests that fall in each event's interval differs.
- **Option C pays for the membership revocation in its sidecar's poll.** The one
  `revoke_member` of each series (a member removed from `team`) closes on the app back end
  when the admin call returns (5 to 9 ms); on option C the sidecar sees the new grant list at
  its next poll (every 50 ms) and sets the ACL: 43 of 58 and 59 of 59 (event, user) pairs had a
  non-zero window, median 27.3 / 34.5 ms, max 62.1 / 56.3 ms (contract / realistic), also by
  `memfw.py revoke-windows`, which counts only probes that ended before the next change. The
  sidecar's own log puts its ACL 66 and 60 ms after the call started (`*-lag.json`). The
  unlinks (`forget`) have zero windows on every back end.
- **Writes through ai-memory are slow**: median 1.2 to 1.5 s per call, max 3.0 to 4.2 s, on ext4
  and on the mount alike, dominated by its git checkpoint of the wiki after each write; at 1
  mutation/s the mutator falls behind by up to 10 s (app, contract). The same calls took about
  0.8 s in the superseded run below; the test host was shared with other agents' work. Seeding
  420 pages took 161 to 320 s per run.
- Option C's grant and freshness windows have 3 censored events each in the contract run
  (probes cut by the run's end).

What holds:

- **No leak and no miss by ai-memory's own model, on any back end.** Option C's lower kernel
  agreed with the grants before the clock started and after the run (`kernel_vs_grants` 0 and
  0); the sidecar mirrored 478 and 458 page writes and 8 ACL changes, with no error and no
  inotify overflow. The open public space gets no ACL; every test user reads it through its
  group.
- **No static miss in option C's realistic series.** With one server owning every file, a group
  space written by several members is homogeneous (condition 2): the 1309 static misses of
  LangGraph's `MoobStore` (journal 0395) have no counterpart here.
- **Option A is transparent**: ai-memory's server ran unchanged with its wiki, its git
  repository and its temporary files on the MoobFS mount, with no error, no mutation error and
  no leak. Its refusals (133 Q1 and 51 Q2 `EACCES`) differ from the app run's (134 and 51) by
  one Q1 to `team` by its removed member, whose order against the revocation depends on the
  run's timing.
- The sidecar mirrors a page about 1.1 s *before* ai-memory's write call returns (`lag` is
  negative: the page is renamed into place, then the git checkpoint runs), so a write is
  visible through MoobFS by the time the writer is told it is done.

Files: `*-judgement.json` (the judge's summary, by the grants), `*-policy-judgement.json` (by
the full policy), `*-run.json` (run settings), `c-*-lag.json` (the sidecar's time after each
mirrored mutation's start, negative when before), `ai-memory.sha256`. The raw per-call logs
stayed on the host and are not published.

Dated note (2026-12-30): **this directory was replaced** by the rerun above, after the
maintainer's decisions of 2026-12-30 (journal 0398) and the judge of pull request 289. The run
it replaces (`~/aimem/smoke/s1` on the test host, kept there with its raw logs) had every space
restricted, `org` with a `read` or `write` grant for each user, and the judge of `aef9086d`. By
ai-memory's grants it had no leak and no miss either; option C's membership revocation had a
max window of 89.2 / 47.4 ms (contract / realistic); writes took about 0.8 s; by the full
policy the back ends leaked 46 to 157 answers and the realistic series missed 57.

Also superseded and not published: a first S1 guest run at 0.5 mutation/s for 30 s, whose plans
had no membership revocation and whose first run failed on a seeding timeout (a batch of 59
pages took more than 60 s; seeding now writes 20 pages a call with a 600 s timeout); two S0 guest
runs of 5 s and two host runs of the app back end, used to bring the scripts up.
