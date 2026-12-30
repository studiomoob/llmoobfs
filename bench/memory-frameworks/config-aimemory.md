# ai-memory: configuration page (ADR-0064 phase 3, journal 0398)

This page lists every choice of the ai-memory series and the document behind it, as ADR-0064
§5 asks, so that a reviewer can check the default back end against ai-memory's own
documentation. Nothing here is a measured result; the smoke is in
`bench/results/2026-12-30-macmini-memfw-aimemory-smoke/`.

## Version

| Item | Value |
| --- | --- |
| Release | ai-memory **v3.8.4** (latest on 2026-12-30), tag object `8905c370bd972316d85574203ca2e3d43cde7679`, commit `24e7e530eda0de3d43f074a70299aa71b1a61a5a` |
| Artifact | `ai-memory-linux-x86_64.tar.gz` from the GitHub release, SHA-256 `9c48ab632bf1525ff3dd9dbcfd4317542c17767c140389cf85a2715c1886fcb2` (equal to the release's `.sha256` file and to GitHub's asset digest) |
| Binary | `ai-memory` from that archive, SHA-256 `2bb10c8acc8b070d94ac11cbf3e5537fe764d389d7f0ac5c83f543513715e0dd`, dynamically linked against glibc |
| Licence | MIT |

The binary is the release's prebuilt one, not a build from source: no code of ai-memory is
changed, patched or rebuilt (ADR-0064 §4, option C: "the framework is unchanged and runs as
documented").

## How the server runs

| Choice | Document |
| --- | --- |
| `ai-memory init`, then `ai-memory serve --transport http` on the loopback address `init` chose, as one Unix user (uid 2900) that owns the data directory | `docs/install.md`; `serve --help` |
| No LLM provider configured: session pages are written heuristically, and search needs no provider | `config.default.toml`, "LLM provider" section |
| `AI_MEMORY_EMBEDDING_PROVIDER=none`: full-text, entity and graph search, no vectors (the default would download a local embedding model of about 128 MB) | `config.default.toml`, `embedding_provider = "none"  # opt out` |
| `[maintenance] enabled = false`: no scheduled lint or forget sweep while the scenario runs (journal 0065: the sweep deletes and adds pages of its own) | `config.default.toml`, `[maintenance]` |
| `AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED=true`: every project starts `restricted` | `docs/users.md`, "Per-project access" |
| The root bearer that `init` mints, for administration only | `docs/users.md`, "The four resolution rungs" |
| One human user per test user (`user add-human`), one native `aim_` API key each (`api-key add`); each agent and each writer authenticates with its own key | `docs/users.md`, sections 2 and 5 |
| Process umask 027 (directories 0750); ai-memory writes pages through the `tempfile` crate, mode 0600 whatever the umask | `crates/ai-memory-wiki/src/atomic.rs` (`write_atomic`) |

## The scenario in ai-memory's terms

| Scenario | ai-memory |
| --- | --- |
| a space | a project of the workspace `memfw` |
| a memory `<space>/<key>.json` | the page `notes/<key>.md`; `kind` is ai-memory's `kind`; `topic`, `importance` and `writer` are tags `name=value`; the body starts with the word `memfw` |
| the public space (`org`) | an `open` project, which every authenticated user reaches (`POST /admin/projects/access`, mode `open`, after its first page); no grants (the maintainer's decision of 2026-12-30) |
| a space's members | users holding a grant on the project: `write` for its writers, `read` for the other members; the creator (the space's curator, who writes first) also holds `write` |
| Q1, Q2 | `memory_query` with the project, the query `memfw` (an empty query answers nothing), `kind`, and `tag` `topic=<topic>` for Q2; the limit is clamped to 100 by the server (Q2's 1000 becomes 100; no answer at S1 is that long) |
| R | `memory_read_page` |
| create, update | `memory_write_page` (the seeding uses `memory_write_pages_batch`, 20 pages a call; the server takes at most 100) |
| forget | `memory_delete_page` |
| revoke_member, grant_member | `POST /admin/users/<name>/revoke`, `.../grant` (root); on an open project nothing (the scenario has no member event there) |
| revoke_item, grant_item, share_item, unshare_item | **nothing**: "No per-page RBAC within a project. This one is deliberate" (`docs/users.md`, Limitations). The events are logged as inexpressible and counted by the policy judgement. |

## The two back ends and option A

- **Default** (`aimemory-app`): the data directory on the guest's ext4; the agents call the
  server's MCP tools with their own keys; the server decides.
- **MoobFS, option C** (`aimemory-moobfs`): the same server, its wiki a MoobFS mount with
  `domain_depth=2` (each project directory is a domain). The grant sidecar
  (`aimemory_sidecar.py`, run as root) gives each project directory the space's Unix group,
  setgid and mode 2750, each page that group and mode 0640, and its fields as typed
  attributes (`kind` and the `name=value` tags); it polls `GET /admin/projects/grants` every
  50 ms and mirrors a member without a grant as an ACL entry `u:<uid>:---` on the project
  directory; the open project gets no ACL. The grant listing is root-only in 3.8.4, so the
  sidecar holds the root bearer. The agents read and query with moobfs.mcp's tool code (`moobfs.mcp.Memory`,
  read-only) in one process per uid. The MCP framing over stdio is not exercised (the `mcp`
  SDK is not installed on the test host).
- **Option A** (`aimemory-app-on-mount`, once): the default back end with the wiki on a
  MoobFS mount. A transparency check of the layer under ai-memory's own reads and writes, not
  a permission measurement.

The space groups: `u1`–`u4` their private groups (gid = uid), `team` 2100, `ops` 2200, `org`
the group `all` (2300), every test user's: one umask cannot give public pages 0644 and the
others 0640, and the group gives the open project's pages to every user.

## Decided by the maintainer on 2026-12-30 (journal 0398)

- The public space is an `open` project; the other spaces are `restricted`, with grants per
  project (no workspace grants).
- `embedding_provider = "none"` for the measured campaign too: the series compares metadata
  and permission, not retrieval.
- The sidecar mirrors only ai-memory's grants: no convention for a permission on one page.
- The sidecar should read only the grant listing, without the root bearer, if ai-memory's API
  allows it; 3.8.4 does not (the listing is root-only), so it is a limitation.
- One mutation a second for ai-memory, a deviation from ADR-0064 §2 (its 10/s is out of reach
  for a server whose write takes about 0.8 s).
- The MCP framing over stdio is to be exercised in the campaign, with a pinned version.

## For review

- Whether option C's sidecar should learn grant changes from a notification rather than a
  poll of `GET /admin/projects/grants` (50 ms here); the documents read for this series
  (references §128) name no such notification.
