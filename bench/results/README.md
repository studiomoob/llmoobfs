# Benchmark campaign results

One directory per campaign holds its text artifacts (report, `results.csv`, `results.json`,
environment, equivalence checks, hash manifest) and a `README.md` that says how it ran. The M4
results are in [`2026-12-01-macmini-m4`](2026-12-01-macmini-m4/README.md) (journal 0317). That
campaign ran on one bare-metal host. The earlier campaigns are pilot-grade, and the seven of
2026-10-11 ran on one cloud VM. Read the campaign README and its journal before quoting any
number.

| Campaign | What it measured | Journal |
| --- | --- | --- |
| [`2026-10-11-azure-pilot-s1`](2026-10-11-azure-pilot-s1/README.md) | Procedure check of the harness, 1000 memories | 0025 |
| [`2026-10-11-azure-pilot2-s1`](2026-10-11-azure-pilot2-s1/README.md) | Pilot after the method fixes (per-shape W3, `QUERY` as a regular user) | 0025 |
| [`2026-10-11-azure-pilot3-s1`](2026-10-11-azure-pilot3-s1/README.md) | Same pilot with the `QUERY` fast path | 0027 |
| [`2026-10-11-azure-pilot4-s1`](2026-10-11-azure-pilot4-s1/README.md) | Same pilot with RCU-walk dentry revalidation | 0028 |
| [`2026-10-11-azure-profile-q7`](2026-10-11-azure-profile-q7/README.md) | `perf` profile of one `QUERY` shape | 0028 |
| [`2026-10-11-azure-query-scale`](2026-10-11-azure-query-scale/README.md) | `QUERY` and SQLite from 1000 to 60,000 memories, ext4 | 0029 |
| [`2026-10-11-azure-remount`](2026-10-11-azure-remount/README.md) | Remount (index rebuild) time, 25,000 to 60,000 memories | 0031 |

Later campaigns ran on a dedicated host (journal 0042) and have a directory each under this one,
named `2026-10-12-macmini-*`, `2026-10-13-macmini-*` and `2026-10-14-macmini-*`, with their own `README.md`; the table
above was not extended for them.

| Campaign | What it measured | Journal |
| --- | --- | --- |
| [`2026-12-01-macmini-m4`](2026-12-01-macmini-m4/README.md) | M4 final campaign (ADR-0045): the four questions of the benchmark plan on the current module, three lowers | 0316, 0317 |
| [`2026-12-03-macmini-projection`](2026-12-03-macmini-projection/README.md) | `QUERY3` with four projected values against the query plus `getxattr`, three lowers | 0318 |
| [`2026-12-05-macmini-fallback-chunk`](2026-12-05-macmini-fallback-chunk/README.md) | M4-A before and after the fallback chunk correction, ext4 | 0319 |
| [`2026-12-06-macmini-index-lock`](2026-12-06-macmini-index-lock/README.md) | W8 (M4-C) before and after a query yields the index lock (ADR-0048), ext4 | 0321 |
| [`2026-12-28-macmini-compare-mcp-smoke`](2026-12-28-macmini-compare-mcp-smoke/README.md) | Smoke of the comparison harness (ADR-0061 phase 1), floor and MoobFS, S1, one repetition each, exploratory | 0379 |
| [`2026-12-28-macmini-compare-mcp-sql-smoke`](2026-12-28-macmini-compare-mcp-sql-smoke/README.md) | Smoke of the SQL back ends (ADR-0061 phase 2), floor, sql-root and sql-user, both series, S1, one repetition each, exploratory | 0388 |
| [`2026-12-28-macmini-memory-frameworks-smoke`](2026-12-28-macmini-memory-frameworks-smoke/README.md) | Smoke of the LangGraph store on two back ends (ADR-0064 phase 0), sequential, both series, S1, one repetition each, exploratory | 0386 |
| [`2026-12-29-macmini-memfw-langgraph-smoke`](2026-12-29-macmini-memfw-langgraph-smoke/README.md) | Smoke of the LangGraph store's default stores (in-memory, SQLite, Postgres) and MoobStore in an open-loop run with probers (ADR-0064 phase 1), both series, S1, one repetition each, exploratory | 0395 |
| [`2026-12-29-macmini-compare-qdrant-smoke`](2026-12-29-macmini-compare-qdrant-smoke/README.md) | Smoke of the Qdrant back end (ADR-0061 phase 4), floor and qdrant, both series, S1, one repetition each, exploratory | 0391 |
| [`2026-12-30-macmini-compare-langgraph-smoke`](2026-12-30-macmini-compare-langgraph-smoke/README.md) | Smoke of the harness's `langgraph-sqlite`, `langgraph-postgres` and `langgraph-moobfs` (ADR-0064 §6), both series, S1, one repetition each, exploratory | 0397 |
| [`2026-12-30-macmini-memfw-letta-smoke`](2026-12-30-macmini-memfw-letta-smoke/README.md) | Smoke of Letta Code's memfs-v2 files on plain ext4 (Letta's way) and on MoobFS with a watcher (ADR-0064 phase 2), both series, S1, one repetition each, exploratory | 0399 |
| [`2026-12-31-macmini-letta-harness-smoke`](2026-12-31-macmini-letta-harness-smoke/README.md) | Smoke of the harness's `letta-plain` and `letta-moobfs` (ADR-0064 §6): one watcher per writing user, writes in place (the default) and by rename (the variant), a freshness probe of one description every 2 ms; both series, S1, one repetition each, exploratory | 0408 |
| [`2026-12-30-macmini-memfw-aimemory-smoke`](2026-12-30-macmini-memfw-aimemory-smoke/README.md) | Smoke of ai-memory's own server (ADR-0064 phase 3): its default back end, option C (a grant sidecar, reads through `moobfs.mcp` as each uid) and option A once, both series, S1, one repetition each, exploratory | 0398 |
| [`2026-12-30-macmini-memfw-mem0-smoke`](2026-12-30-macmini-memfw-mem0-smoke/README.md) | Smoke of mem0 on its app back end and as a MoobFS hybrid (text and metadata only in the files; read paths `post`, the default, and `pre`), ADR-0064 phase 4, both series, S1, one repetition each, exploratory; the second run of the day, superseding the first (dated note) | 0401 |
| [`2026-12-31-macmini-mem0-harness-smoke`](2026-12-31-macmini-mem0-harness-smoke/README.md) | Smoke of the harness's `mem0-app`, `mem0-moobfs-post` (the default read path) and `mem0-moobfs-pre`, one process per agent, a fresh Qdrant server per run, both series, S1, one repetition each, exploratory; no leak | 0407 |
| [`2026-12-31-macmini-mem0-harness-smoke-3`](2026-12-31-macmini-mem0-harness-smoke-3/README.md) | The same smoke after the hybrid's retried-create fix (a key's orphan point deleted before `add`, duplicates dropped on read): the same losses, no leak, latency within noise; exploratory | 0407 |
| [`2026-12-31-macmini-mem0-rank-exploratory`](2026-12-31-macmini-mem0-rank-exploratory/README.md) | One run of `mem0-moobfs-post` with mem0's ranking option (fastembed bge-small, BM25, spaCy, offline) in a 12 GB guest, contract series: no leak, no miss; the load overran 4 vCPUs (Q2 service 886 ms); exploratory | 0407 |
| [`2026-12-30-macmini-memfw-graphiti-smoke`](2026-12-30-macmini-memfw-graphiti-smoke/README.md) | Not a smoke: the probe of Graphiti's `add_triplet` without an LLM (ADR-0064 phase 4), after which the maintainer dropped Graphiti from E17, exploratory | 0401 |
| [`2026-12-31-macmini-aimemory-harness-smoke`](2026-12-31-macmini-aimemory-harness-smoke/README.md) | Smoke of the harness's `aimemory-own`, `aimemory-moobfs` (option C, reads over MCP on stdio with a pinned SDK) and `aimemory-moobfs-inproc` (ADR-0064 §6), both series, S1, 60 s at one mutation a second, one repetition each, exploratory | 0409 |
| [`2026-12-31-macmini-aimemory-audit-sidecar`](2026-12-31-macmini-aimemory-audit-sidecar/README.md) | `aimemory-moobfs-inproc` again, both series, with the grant sidecar reading only what changed from ai-memory's audit log; revocation windows and sidecar lag against the `listing` runs; one repetition, exploratory | 0409 |
| [`2026-12-31-macmini-harness-integration-smoke`](2026-12-31-macmini-harness-integration-smoke/README.md) | The integrated harness after journal 0412's shared changes (one readiness barrier, the collector's descendants, an update told before the oracle's second sample): `langgraph-moobfs`, `letta-plain`, `letta-moobfs`, `aimemory-moobfs-inproc`, `mem0-moobfs-post`, S1, contract series, one repetition each, exploratory | 0412 |

The weekly benchmark workflow (`.github/workflows/bench.yml`, journal 0238) does not add
campaigns here: its results stay Actions artifacts (`bench-ondemand-<fs>`, 90 days), since they
are a trend monitor on GitHub's shared runners, not reference measurements.

## Raw archives

The raw records (`*.rec`, SQLite databases, manifests, `perf.data`) are too large for Git. They
are attached to GitHub releases. Until 2026-12-05 they went to one release,
[`bench-evidence`](https://github.com/studiomoob/llmoobfs/releases/tag/bench-evidence); that
release is immutable now, so each later campaign has its own pre-release,
`bench-evidence-<campaign>` (journal 0320). [`../evidence-release.md`](../evidence-release.md)
lists every archive with its release, size and SHA-256. Download URL pattern:

```text
https://github.com/studiomoob/llmoobfs/releases/download/<release>/<archive>
```

The first seven archives were separate pre-releases named `bench-2026-10-11-*`. Their tags
remain; journal 0041 records the move.

## Adding a campaign

1. Commit the text artifacts under `bench/results/<date>-<host>-<campaign>/` with a `README.md`.
2. Pack the raw files as `<date>-<host>-<campaign>-raw.tgz`, and add a row to the table in
   `bench/evidence-release.md` with its size and SHA-256. Use `—` in the "Original tag" column.
3. Run `scripts/bench-evidence-release.sh add <archive>`, read the dry-run output, then rerun it
   with `--apply`. The script uploads the archive, checks its size and SHA-256 through the API
   and the public URL, and refreshes the release text.

Do not create a new pre-release per campaign. The procedure is also in
[`docs/benchmark-harness.md`](../../docs/benchmark-harness.md) §7.1.
