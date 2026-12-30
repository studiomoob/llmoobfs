# 0398 — Agent memory frameworks, phase 3: ai-memory's own server by option C (a grant sidecar, reads through `moobfs.mcp` as each uid) and option A once, a guest smoke

Started: 2026-12-30, 06:57 Brasília time. First report: 08:38. Resumed after the maintainer's
decisions: 08:40. Ended: 2026-12-30, 10:08 Brasília time (all read from `TZ=America/Sao_Paulo
date`). Recorded: calendar time, about 1 h 40 min for the first part and 1 h 30 min for the
second, of which about 2 h 30 min were runs on the test host or waits for its shared VM lock (the two
S1 guest runs waited about 25 min and 1 h for it); that is calendar time, not effort.
The estimate of phase 3 (ADR-0064 §8) is M (one to three days); this work did the adapter, the
sidecar, the offline tests and an exploratory smoke run twice, not the campaign.

Status: **implemented on a local branch, not pushed, no pull request**. Branch
`claudiofp/memfw-aimemory`, from `origin/main` `aef9086d`, rebased on 2026-12-30 onto
`91561155` and again onto `8b93899f` (pull request 290, Letta Code). Every result is exploratory (one
repetition, S1, not ADR-0061 §7's method).

Written by Claude Code, an AI assistant working as a subagent of the maintainer's coordinating
session. No person reviewed the code or this record yet.

## Goal

ADR-0064 phase 3 as the maintainer decided it on 2026-12-29 (journal 0394, the ADR's
"Decision" section): ai-memory by option C. Its own server, unchanged and run as documented
with no LLM, writes the memory tree onto the MoobFS mount; a grant sidecar mirrors the
scenario's space permissions (ai-memory's project grants) into Unix groups and ACLs on the files
it writes; agents read and query through `moobfs.mcp` as their own uids. Option A (the one
server on the mount) runs once, as a transparency check. The scenario, the policy oracle and the
judge are the LangGraph series' (journal 0395). No change to `layer/`, `include/` or the UAPI.

## What ai-memory is today (read on 2026-12-30)

- Release **v3.8.4** (2026-12-27), the newest on the run's day, pinned by its release asset's
  SHA-256 and its binary's (`bench/memory-frameworks/config-aimemory.md`; references §128). The
  prebuilt binary runs on the test host's glibc and in the guest; nothing was built from
  source.
- Its permission model (`docs/users.md` and `docs/design-per-project-authz.md` at that tag):
  users with native `aim_` API keys; projects `open` or `restricted`; per-project grants `read`
  or `write` (and workspace grants); the creator keeps access; root manages grants through
  `/admin`. "Gates entry, never rows": **there is no permission on one page**, by design.
- Pages are written through the `tempfile` crate (mode 0600) and renamed into place
  (`write_atomic`), so every page is 0600 whatever the server's umask; every write also makes a
  git checkpoint of the wiki.
- `memory_query` is a full-text search (FTS5): an empty query answers nothing; it takes `kind`
  and one exact `tag` as filters, and its limit is clamped to 1..100.

## Decisions

- **The mapping (adapter only).** A space is a project of the workspace `memfw`; a memory
  `<space>/<key>.json` is the page `notes/<key>.md`; `kind` is ai-memory's own `kind`; `topic`,
  `importance` and `writer` are tags `name=value`; the body begins with the word `memfw`, which
  every search uses as its query text (the filters do the selection). Q2's limit of 1000 is
  sent as 100, the server's maximum; no answer at S1 is that long.
- **Every project `restricted`, grants per project.** `AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED`
  makes each project restricted from its first write, by the space's curator (its creator);
  writers get `write`, other members `read`, the creator `write` too so that the grant list is
  complete. Membership changes are `POST /admin/users/<name>/revoke|grant`. A workspace grant
  or `open` projects for the public space are left to the configuration's review.
- **Item events have no realization in ai-memory**, by its design (no per-page permission). They
  are carried out as nothing on both back ends and flagged `inexpressible` in the mutation log.
  The sidecar mirrors ai-memory's grants and nothing else, so option C cannot express them
  either: adding a per-page convention that ai-memory ignores (a front-matter field the sidecar
  turns into a mode or an ACL) would make MoobFS enforce what the framework does not, and is
  left as a question for the maintainer.
- **Two judgements per run.** The run's oracle is `GrantsPolicy`, the policy as ai-memory's
  grants express it: a space's members read all of its pages, with no per-item rule and no
  owner exception (a member removed from a project loses the pages they wrote there).
  `aimemory_run.py repolicy` (`memfw.repolicy`) judges the same run against the scenario's full
  policy, which counts the inexpressible events. On option C the lower kernel is also asked, as
  each uid, before the clock starts and after the run once the sidecar has settled; every
  disagreement with `GrantsPolicy` is counted (`kernel_vs_grants`).
- **Option C's layout.** The server runs as uid 2900 and owns every file. The sidecar (root)
  gives each project directory the space's group, setgid and mode 2750, and each page that
  group and mode 0640 after every write; the private spaces use the users' own groups (gid =
  uid), `team` and `ops` theirs, and `org` the group `all`, because one umask cannot give public
  pages 0644 and the others 0640. Files keep the owner and group of their domain directory and
  carry no ACL, so they meet the homogeneity rule (condition 2), and in the realistic series too:
  with one server writing every file, a group space written by several members is no longer a
  space of several owners.
- **Grants are mirrored by polling** `GET /admin/projects/grants` every 50 ms with the root
  bearer: a member of the space's group without a grant gets `u:<uid>:---` on the project
  directory (the realization of the LangGraph series), a user granted beyond the group would get
  `r-x` on the directory and `r--` on each page; with neither, the ACL is removed. Polling the
  documented admin route was preferred to reading ai-memory's SQLite or its audit log, which
  are internal formats; its period is part of the window charged to MoobFS.
- **Typed attributes from the front matter**, as `bench/client/aimem-sidecar.py` (journal 0071)
  did, extended to tags `name=value` (a double when numeric). The sidecar follows inotify
  (`IN_MOVED_TO`, `IN_CLOSE_WRITE`) and ignores ai-memory's temporary files.
- **Reads through `moobfs.mcp`'s tool code.** One helper per uid calls `moobfs.mcp.Memory`
  (read-only; its `query` and `read`, the code behind the MCP server's tools of ADR-0024) on
  the workspace directory, each project directory a domain (`domain_depth=2`). The JSON-RPC
  framing over stdio is not exercised: the `mcp` SDK is not installed on the test host, and
  pinning it was left out of this phase.
- **Option A** is the default back end with the wiki on a MoobFS mount: the same driver, the
  agents calling ai-memory's tools. It checks that ai-memory runs unchanged on the layer; it
  measures nothing about permission.
- **Mutation rate 1/s and 60 s per run, not phase 1's 2/s for 20 s.** A write through ai-memory
  took 1.7 to 3.3 s in the S0 guest runs and about 0.8 s at S1 (0.6 to 1 s on the host), on ext4
  and on the mount alike: at 2/s the mutator falls behind by most of the run. ADR-0064's
  scenario (§2) names 1/s and 10/s; 10/s is out of reach for this writer. At 60 s
  the seeded plan includes a membership revocation in both series (the 30-second plans at 0.5/s
  did not, which is why the first S1 runs were superseded).
- **Seeding** writes each project's first page with `memory_write_page` (creating it,
  restricted, with its curator as creator), grants, then the rest with
  `memory_write_pages_batch` (`create_only`), 20 pages a call: a batch of 59 exceeded the
  client's 60 s timeout in the first S1 guest run.
- **The server runs from a copy of the binary in the guest**, since its user cannot reach the
  host's home directory, and the CLI (`user add-human`, `api-key add`) runs with no terminal
  (the first guest attempt hung with the guest console as its standard input).

## Maintainer's decisions (2026-12-30)

Taken after the first S1 smoke, on its open questions; they replace the corresponding decisions
above where they differ, and the rerun below follows them.

- **No per-page convention.** The sidecar mirrors only ai-memory's grants; the item events stay
  logged as inexpressible.
- **The public space is an `open` project**, as ai-memory documents (every authenticated user
  reaches it); `org` is created by its curator, then set `open` by root
  (`POST /admin/projects/access`), and holds no grants. The other spaces stay `restricted`.
  A member event on an open project would be inexpressible too (the scenario has none there).
  The sidecar learns which projects are open from its configuration, since ai-memory's project
  listing does not carry the mode; it gives an open project its group (`all`) and no ACL.
- **Grants per project**, no workspace grants.
- **The sidecar should hold only the grant listing, without the root bearer, if ai-memory's API
  allows it.** It does not in 3.8.4: `GET /admin/projects/grants` calls `require_root`, and
  the authentication levels are anonymous, root and user, with no read-only tier
  (`crates/ai-memory-mcp/src/admin.rs`, `crates/ai-memory-core/src/actor.rs` at the tag). The
  sidecar keeps the root bearer; recorded as a limitation.
- **For the measured campaign:** one mutation a second for ai-memory, a deviation from ADR-0064
  §2 recorded as a dated note in the ADR; `embedding_provider = "none"` (the series compares
  metadata and permission, not retrieval); the MCP framing over stdio exercised with a pinned
  version (left to the campaign, below).

## Changes

- `bench/memory-frameworks/aimemory_client.py` (new): MCP tool calls over Streamable HTTP and the
  `/admin` routes, standard library only.
- `aimemory_backends.py` (new): the mapping, `GrantsPolicy`, `Server` (users, keys, seeding,
  grants), the writes shared by both back ends, `AimApp` (agents through ai-memory's tools) and
  `AimMoob` (option C, helpers per uid, the kernel check).
- `aimemory_helper.py` (new): one helper per uid over `moobfs.mcp.Memory`, and the lower-kernel
  oracle.
- `aimemory_sidecar.py` (new): the grant sidecar.
- `aimemory_run.py` (new): `plan --dry-run`, `run` (the open loop of `openloop.py`, its `Prober`,
  `Agent` and `events` reused unchanged), `repolicy`, `lag` (the sidecar's delay after each
  mirrored mutation).
- `aimemory-host.sh`, `aimemory-guest.sh` (new): the guest smoke.
- `test_aimemory.py` (new): ten offline tests, with a stand-in of ai-memory's server (restricted
  projects, creator, grants, no per-page permission) for an open-loop run of the app back end
  judged by ADR-0061's judge.
- `config-aimemory.md` (new): the configuration page; `README.md`: one row.
- `bench/results/2026-12-30-macmini-memfw-aimemory-smoke/`; `bench/results/README.md`.
- `docs/references.md` §128; ROADMAP E17; `docs/comparisons.md`; CHANGELOG; the history index.
- After the maintainer's decisions of 2026-12-30: the branch rebased on `main` `91561155` (pull
  request 289; conflicts only in shared documents, both sides kept); `aimemory_backends.py`
  sets `org` open (`Server.set_open`, `is_open`, `inexpressible`), `aimemory_sidecar.py` gives
  an open project no ACL, `aimemory_run.py` passes `"open"` in the sidecar's configuration;
  the stand-in of the tests knows open projects; `config-aimemory.md` records the decisions;
  ADR-0064 has a dated note on the rate; the smoke was rerun and its results replaced; `docs/comparisons.md` and the site's
  comparisons page (`scripts/site-journey.py`, both languages) state phase 3's smoke.

Nothing in `layer/`, `include/`, the UAPI, `judge.py` or the LangGraph files changed.

## Evidence

Offline, on the development machine (no package installed):
`cd bench/memory-frameworks && python3 -s -B -W ignore -m unittest test_aimemory test_memfw`: 25
tests, OK (10 of them new). `make lint` and `sh scripts/check-retired-claims.sh` pass;
`shellcheck --shell=sh` passes on the two new scripts.

On the test host, outside a guest, on a plain directory: the whole API flow (users, keys, a
restricted project, a refused write and query by a non-member, grant, query, revoke, refusal
again, update, delete) behaved as `docs/users.md` describes. A host run of the app back end at
S0 for 5 s: 225 calls, no leak, no miss.

Guest runs (`bench/results/2026-12-30-macmini-memfw-aimemory-smoke/README.md` has the table and
the settings). Two S0 runs of 5 s brought the scripts up (option C end to end: no leak, no miss,
the kernel agreeing with the grants before and after).

**First S1 run** (superseded, raw logs kept on the test host as `~/aimem/smoke/s1`): 60 s, 1
mutation/s, every space restricted, judged with the judge of `aef9086d`. By ai-memory's grants
no leak and no miss on any back end; option C's membership revocation had non-zero windows,
max 89.2 / 47.4 ms (contract / realistic), against 0 on the app back end; a write took about
0.8 s; by the full policy the back ends leaked 46 to 157 answers.

**Rerun after the maintainer's decisions** (published; `~/aimem/smoke/s2`), finished at 10:04
Brasília time: `org` open, grants per project, judged by `bench/compare-mcp/judge.py` of `main`
at `91561155`, the same settings otherwise. A host run of the app back end at S0 for 5 s first
checked the open project against the real server (225 calls, no leak, no miss).

- By ai-memory's grants, **no leak and no miss** on any back end; option C's lower kernel agreed
  with the grants at the start and at the end (0 and 0 disagreements); the sidecar mirrored 478
  and 458 page writes and 8 ACL changes, no error, no inotify overflow.
- **The loss of option C is the membership revocation**: 0 ms on the app back end (the admin
  call returns in 5 to 9 ms), on option C median 27.3 / 34.5 ms and max 62.1 / 56.3 ms
  (contract / realistic), non-zero for 43 of 58 and 59 of 59 (event, user) pairs: the sidecar's
  50 ms poll plus the ACL change (its log: 66 and 60 ms after the call started). `memfw.py
  revoke-windows` agrees. Unlinks close at 0 everywhere.
- By the scenario's full policy every back end leaks (40 to 157 answers) and the realistic
  series misses 56 and 57: the item events ai-memory does not express (15 of 53 and 36 of 60
  mutations).
- No static miss on option C in the realistic series: one server owns every file, so a group
  space written by several members meets the homogeneity rule (LangGraph's `MoobStore` had
  1309, journal 0395).
- A write through ai-memory took median 1.2 to 1.5 s (max 3.0 to 4.2 s) in this run, about 0.8 s
  in the first; the host was shared with other agents' runs. The mutator fell behind by up to
  10 s on the app back end. The sidecar mirrors a page about 1.1 s before the call returns (the
  git checkpoint follows the rename).
- Option A ran without error or leak; its refusals differ from the app run's by one Q1 to
  `team` by the member removed from it (u4), whose order against the revocation depends on the
  run's timing: ai-memory runs unchanged on the mount.
- Q1/Q2 p50 about 23 to 29 ms through ai-memory's server and about 2 ms through `moobfs.mcp`'s
  tool code; not a comparison (different paths, one repetition).

Errors met and fixed on the way: the server's user could not reach the binary in the host's
home directory (copied into the guest); `memory_write_pages_batch` needs an existing project and
`create_only` on each page (the first page is written with `memory_write_page`); the sidecar
never declared itself ready when no ACL had to change (the first poll now always records its
result); the CLI hung with the guest console as standard input (now `/dev/null`, with a
timeout); a batch of 59 pages exceeded the client's 60 s timeout at S1 (20 pages a call, 600 s).
The first `lag` reading was negative and read as an error; it is the page renamed before the
call returns, and is reported signed. The judge's windows are in microseconds; the S0 notes
that called them milliseconds were corrected before any table was written.

## Limitations

- One repetition at S1, in one guest, sharing the test host with other agents' work; nothing here
  is ADR-0061 §7's method.
- The item events have no realization in ai-memory, so this series cannot say how option C
  would hold a per-page rule; by the maintainer's decision the sidecar adds no convention for
  one.
- The reads use `moobfs.mcp`'s tool code in process, not its MCP server over stdio.
- The grant mirror polls; its period (50 ms) sets the revocation window of option C, and a
  shorter one costs root CPU on the server's admin route.
- The sidecar runs as root and holds the server's root bearer: ai-memory 3.8.4's grant listing
  is root-only, with no read-only tier (the maintainer asked for the listing alone where the
  API allows it; it does not).
- `org` is an open project in ai-memory (every authenticated user) and group `all` with mode
  0640 on the mount (every test user): the same set here, but a Unix user outside `all` would
  be refused by MoobFS where any ai-memory user is admitted.
- Which projects are open comes from the sidecar's configuration, not from ai-memory: its
  project listing does not carry the access mode.
- Prebuilt binary for x86_64 only; no build from source, no s390x.
- Rebased on 2026-12-30 onto `main` `91561155` (pull request 289, journal 0397), then onto
  `8b93899f` once the Letta branch merged (pull request 290, journal 0399); the conflicts were
  rows and sentences of shared documents, both sides kept. The smoke ran from `91561155`;
  nothing that `8b93899f` adds is used by this series.

## Next steps

- The MCP framing over stdio, with a pinned `mcp` SDK, for option C's reads in the measured
  campaign (the maintainer's decision; not added in this phase).
- The point still open on `config-aimemory.md` ("For review"): a notification of grant changes
  instead of the poll.
- ADR-0064's campaign with ADR-0061 §7's method, after phase 4 (mem0).
