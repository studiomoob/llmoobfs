# ADR-0064 — Agent memory frameworks on two back ends: permission as an application filter vs. permission from the filesystem

Date: 2026-12-28. Status: **accepted** (note of 2026-12-29: accepted by the maintainer on
2026-12-29, with the answers to §10 recorded in "Decision (2026-12-29)" below, journal
[0394](../history/0394-adr-0063-0064-0065-accepted.md); proposed on 2026-12-28, the text below
is the proposal as accepted). Estimated effort: L (a week or more) for the whole
track, split by phase in §8. This is an estimate, not labor time. No `layer/`, UAPI or on-disk
change. A change that the results call for goes through §9. Nothing in this ADR is measured.
Journal 0386 records the offline prototype and the smoke runs, under the same proposal.
Note of 2026-12-30: Graphiti is dropped from phase 4 and mem0's hybrid is fixed, in
"Decision (2026-12-30), a dated note" below (journal 0401).

Builds on [ADR-0061](0061-use-driven-comparison-harness.md) (the use-driven comparison harness
and its judge, accepted 2026-12-28, phase 1 in journal 0379 and pull request 274),
[ADR-0024](0024-mcp-agent-adapter.md) (the MCP server running as the agent's uid),
[ADR-0023](0023-python-client-library.md) and journal 0207 (the LangGraph store `moobfs.langgraph`),
journal 0344 (Letta Code's memory layout on the layer), and the ai-memory client test
(`docs/client-test-plan.md`; journals 0057, 0068, 0089). Roadmap item E17. Sources are in
`docs/references.md` §117.

## Context

The maintainer decided on 2026-12-28 to test agent memory frameworks in parallel on two back
ends each:

- their default store, where isolation is an application-level tenant filter;
- MoobFS, where permission comes from the kernel.

Both back ends run the same multi-user scenario. `docs/comparisons.md` and
`docs/when-not-to-use.md` call memory frameworks **clients, not competitors**: they decide what
an agent remembers, and MoobFS stores files and answers attribute predicates under the caller's
permission. So the question is not "MoobFS against mem0". It is **the same framework, with
permission passed as an application parameter, compared with permission taken from the
filesystem**.

What the frameworks are today was checked against primary sources on 2026-12-28 (§117 has each
link):

| Framework | Storage today | How isolation works today | Licence; self-hosting | LLM needed? |
| --- | --- | --- | --- | --- |
| **LangGraph store** (langgraph 1.3.6) | `BaseStore`: `InMemoryStore` (for development), `PostgresStore` (the documented production store), `SqliteStore`, and Redis, Mongo and others. Items are JSON values under namespace tuples. Search takes a namespace prefix, a filter (`$eq`, `$ne`, `$gt` and the like), a limit and an offset. Optional embeddings and TTL. | The library itself has none: the application chooses the namespace, typically `(user_id, "memories")`. On the LangGraph Agent Server (`langgraph-api`), an `@auth.on.store` handler takes the identity from authentication and checks or rewrites the namespace of every store call. The docs say this handler "does not apply" when the open-source library is used in your own server. | Library MIT; `langgraph-api` is **Elastic-2.0** (not OSI open source). Self-hosting needs no account. Whether custom auth on a self-hosted server needs a licence key was not confirmed. | No. Embeddings are optional and accept any function; the tests ship a deterministic `CharacterEmbeddings`. |
| **Letta** | The V1 API server (Postgres with pgvector: blocks, passages, identities) is **retired**; its code is on the `archive` branch (last release 0.16.8, 2026-05-14). The project is now **Letta Code** (letta-ai/letta-code; the `letta` package on PyPI installs it). Its memory is **MemFS**: one git-backed directory of Markdown files with YAML front matter per agent (`MEMORY.md`, `persona.md`, `human.md`, `reference/`, `skills/<name>/SKILL.md`). | A local agent's memory belongs to its user, so isolation is already the kernel's (the files' owner). Shared memory between cloud agents is mentioned, but no permission model is documented, and multi-user docs say "coming soon". The Docker server is not supported as a back end for Letta Code. | Apache-2.0. The local mode runs without signing in; cloud agents need a Letta account. | Selecting and reading memory, no. An agent session, yes: a local model through Ollama is possible, but nothing in this track needs one. |
| **ai-memory** (the first real client) | Markdown files with front matter under `<data_dir>/wiki/`, a derived SQLite index, and one server (`ai-memory serve`, which can run without an LLM) per data directory, "never two". | Application-level: multi-user accounts, per-project and workspace grants and an audit log, all checked by the one server process, which runs as one Unix user and owns every file. | MIT; self-hosted. The owner declined storage plug-ins (ai-memory issue 290) and keeps the project independent of any harness (issue 2343), so nothing here may need an upstream change. | No, in its no-LLM mode. |
| **mem0** (mem0ai 2.2.1) | Vectors in a vector store (Qdrant by default, about 25 providers), history in SQLite (`~/.mem0/history.db`). Graph memory was removed from the open-source package (now a paid platform feature). | Every call carries `user_id`, `agent_id` or `run_id`. Search and listing take them as `filters` (AND, OR, NOT): a payload filter that the library applies with whatever the application passes. The open-source code has no ACL beyond these ids. | Apache-2.0; self-hosted. Telemetry to PostHog by default (`MEM0_TELEMETRY=false` turns it off). The project's code of conduct forbids fabricated benchmark numbers. | `add(..., infer=True)` (the default) calls an LLM to extract facts. `infer=False` stores messages as given. Search needs embeddings only, and a deterministic `MockEmbeddings` exists. |
| **Zep / Graphiti** | Zep Community Edition was **deprecated** in 2025, and Zep Cloud is paid. The open-source path is **Graphiti** (graphiti-core 1.0.1), a temporal knowledge graph on Neo4j, FalkorDB, Amazon Neptune or the embedded Relate; the Kuzu driver was removed on 2026-11-15. | Every node and edge carries a `group_id`, and searches take `group_ids`. Graphiti's documentation says "your application must authorize each group_id", and its reference servers let any caller read, change or delete any `group_id`. | Apache-2.0; self-hosted. | `add_episode` needs an LLM for extraction. `add_triplet` takes nodes and edges that the caller builds, and seems not to need one, but that was not confirmed. |

So four of the five isolate users the way ADR-0061 §6 names "isolation as a parameter": a
tenant key that the application passes and the store filters on. In LangGraph's server variant
the key comes from authentication, but it is still checked by the application. The fifth,
Letta Code, is already file-based and owned by the user.

## 1. The question, and what losing means

**Question.** Take several agents, one Unix user each, sharing one memory tree. While they
write and search, who may read which memory changes: an item is made private, shared or
deleted, or a member leaves a group space. For each framework, how does its default isolation
compare with the same framework on MoobFS on:

1. leaks;
2. misses;
3. revocation and grant windows;
4. freshness;
5. latency;
6. cost to run (privilege, processes, cold start)?

The answer should also say what each back end cannot express.

**MoobFS loses a row** with ADR-0061 §1's rules, applied per framework:

- a faster default: the 95 % interval below zero with `bench/compare.py`;
- fewer leaks, fewer misses, or a shorter window;
- less unpageable memory or CPU per answer;
- less privilege;
- **an event the default can express and MoobFS cannot without breaking the homogeneity
  rule**. Such an event is counted as MoobFS's misses or refusals in the realistic series, not
  removed from the scenario.

Every row is published, losses first. Two losses are expected from reading the code, and are
stated here before any run so that they cannot be dropped later:

- **membership revocation** (§3);
- **the item restriction lost when `MoobStore.put` replaces a file** (§3, note).

## 2. The scenario

The identities are ADR-0061 §2.1's:

- users `u1`–`u8` (uids 2001–2008);
- groups `team` (u1–u4), `ops` (u5, u6) and `all`.

The memory tree has seven spaces. A space is a LangGraph namespace's first label, a Letta
agent's or shared directory, an ai-memory project, or a mem0 `user_id` or shared tag. On
MoobFS each space is one domain (`domain_depth=1`):

| Space | Members | Contract series (main, measured) | Realistic series |
| --- | --- | --- | --- |
| `u1`–`u4` | the user | `0700`, files `0600`, owner the user | the same, plus items shared with one other user by ACL |
| `team`, `ops` | the group | one curator writes: u1 or u5 owns the directory `2750` and files `0660`, group `team` or `ops` | every member writes: `root:team 2770`, files `0660` owned by their writer |
| `org` | everyone | u7 writes, `0755`, files `0644` | the same |

The contract layout meets the homogeneity rule (`docs/client-contract.md` §3; spec-query-v2
§3, condition 2 or 1) before the mutator runs. The realistic layout does not: a group space
written by several members has files of several owners, and an item shared by ACL makes its
file and directory carry an access ACL. Those files are left out of MoobFS's answers, the case
that ADR-0063 (proposed, E16) is about. They count as misses in that series, as in ADR-0061
§2.1's amendment.

**Memories.** Each memory is a JSON value with:

- the fields the frameworks filter on: `kind` (`preference`, `fact`, `episode`, `procedure`),
  `topic` (ten values), `importance` (1–5) and `writer`;
- a text.

There are 12, 60 or 600 per space (scales S0, S1, S2). They are seeded, written through each
framework's own write call, and never generated by an LLM.

**Agents** run as an open loop with a seeded Poisson schedule, as in ADR-0061 §2.3. Each
request is one of:

- **Q1**: search one space for a `kind`, limit 10. Judged as limited.
- **Q2**: `kind` and `topic`, no effective limit. Judged as complete.
- **R**: get one memory that an earlier answer named.

10 % of the searches go to a space that the agent is not a member of.

**Mutations** come from one mutator at 1/s and 10/s. On the app back end they are carried out
by the application, through the writer's authenticated identity. On MoobFS they are carried
out by the writer's uid, or by root for membership.

| Event | App back end | MoobFS |
| --- | --- | --- |
| create, update, forget a memory | the framework's put or delete | the framework's put or delete on the mount (a rename or an unlink) |
| revoke an item (owner only) / grant it back | the item's reader list | `chmod 0600` / back to the space's file mode |
| share an item with one user / unshare (realistic only) | the item's reader list | `setfacl -m u:X:r` on the file and `u:X:x` on the directory / `setfacl -x` |
| a member leaves a group space / rejoins | the membership table | `setfacl -m u:X:---` on the domain directory / `setfacl -x` |

Running processes keep the supplementary groups they started with, so `gpasswd` cannot revoke
a running agent. Its window would be the agent's lifetime, which is reported as that fact, not
measured. The ACL on the domain directory does revoke at once (QUERY2 checks the domain
directory on every call), but it also makes every file of that space fail the homogeneity rule,
so the remaining members' answers lose the space (misses) unless the domain falls back to
per-result checks. Which of the two happens is measured, not assumed.

*Note (read from the code, then seen in phase 0's smoke, journal 0386):* `MoobStore.put` of an existing key publishes a new file
with the domain's mode (`moobfs.publish.file_mode_for`). An item made private with `chmod 0600`
therefore becomes readable to the group again at its next update, while the application's
reader list keeps it private. The scenario does not avoid this: the run will count it as a
MoobFS leak, judged against the scenario's policy. The library may decide to keep a narrower
mode on replace, through §9.

*Update, 2026-12-28:* decided and fixed apart from this track, in the library 0.1.1
(journal 0387, advisory [GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj)): a replace keeps the old file's owner, group, access
ACL and a mode no wider than the old one. The smoke runs below used 0.1.0; the campaign runs
with 0.1.1, where this item is no longer a leak.

**The two oracles.** ADR-0061 §4's judge needs, after every mutation returns, the readability
of each touched memory for each user.

- On MoobFS the oracle is the lower kernel asked as each uid (open, read, getxattr), as in
  ADR-0061.
- On the app back end there is no lower: the oracle is the scenario's **policy**, the rule both
  back ends are meant to implement.

On MoobFS the policy is also computed, and each disagreement with the kernel is counted
(`oracle_policy_disagreements`). A disagreement has one of two causes:

- **a fault in the realization.** It is fixed before any number is published.
- **a policy that MoobFS cannot express.** Two such cases are known from phase 0's smoke:
  - the replace of the note above;
  - a member's removal from a space, which also takes away the member's own files there,
    because the directory refuses search.

  These are not fixed in the scenario. The run is judged a second time against the policy
  (`memfw.py repolicy`), so that they count as MoobFS's leaks or misses.

## 3. Back ends per framework

| Framework | App back end (the default, as its docs recommend for multi-tenancy) | MoobFS back end |
| --- | --- | --- |
| LangGraph | `PostgresStore` (the documented production store), namespace `(space,)`. The identity comes from the process's authentication. An authorization function with the semantics of an `@auth.on.store` handler runs on every call and checks a membership table and a per-item reader list kept beside the store. Run in-process with the MIT library; phase 4 may run the same handler inside `langgraph-api` (Elastic-2.0) if the maintainer accepts that licence. `InMemoryStore` and `SqliteStore` are also run, as cheaper defaults. | `moobfs.langgraph.MoobStore` on the mount, one process per agent running as its uid |
| Letta Code | MemFS on a plain filesystem, read Letta's way: walk, read every file, parse the front matter, select in the client. The kernel already checks permission here. | The same tree on the mount, with typed attributes set from the front matter by an adapter (`bench/agent-trials/letta_adapter.py`, extended to the memfs-v2 keys `name` and `description`), and one QUERY2 per agent domain. The adapter's lag after Letta writes is a freshness window, and MoobFS is expected to lose it. |
| ai-memory | One `ai-memory serve` with multi-user auth and per-project grants (`docs/users.md` upstream). Each agent calls it with its own credentials. | See §4: the same server for writes, and agents read the wiki through `moobfs.mcp` as their uids. A grant is a change of group or ACL that a sidecar applies from ai-memory's grants. |
| mem0 | `Memory` with Qdrant local (or FAISS), `infer=False`, `MockEmbeddings` or a seeded local embedder. Isolation by `user_id` plus a shared-space tag in `filters`, passed by an application layer that takes the identity from the process. | Hybrid: vectors stay in the vector store. One file per memory on the mount holds the metadata as typed attributes, under the permission of its space. A search asks the vector store for candidates, then keeps those whose file the caller can read. The candidates can be intersected with a QUERY2 on the same filter or checked with `open`, and both are measured. mem0 has no plug-in API for vector stores, so this is a wrapper around `Memory`, not a provider. |
| Graphiti | Graphiti on FalkorDB (or Relate, embedded). Writes through `add_triplet` with no LLM. `group_id` per space, and the application authorizes each `group_id` as the documentation requires. | Hybrid as for mem0, with one file per entity or edge for permission. This is the last and most uncertain phase (§8), and may be dropped. |

## 4. Frameworks that run as one server

ai-memory, the retired Letta server and Graphiti's reference servers run as **one server
process under one Unix user**. MoobFS cannot tell users apart behind such a process: the kernel
sees the server's uid. So before any invitation (ADR-0061 §6), "the MoobFS back end" must be
defined for them. The options:

- **A. One shared server on the mount.** The server writes and reads the tree on MoobFS as its
  own uid. Fair as a transparency test (does the framework still work?), but the permission
  decision stays the application's, so it measures nothing of the question. It is reported as
  a transparency check, not a series.
- **B. One server per Unix user over the shared tree.** Each user runs the framework as itself.
  ai-memory refuses two servers on one data directory, and Letta and Graphiti keep state
  outside the tree, so this changes how the framework is deployed beyond what its documentation
  supports. That is open to a fairness complaint, and not recommended.
- **C. Writes through the one server, reads through the kernel.** The framework's server keeps
  writing as its own uid, and its grants are mirrored into groups and ACLs by a sidecar.
  Agents read and query through `moobfs.mcp` (ADR-0024) as their own uids. The framework is
  unchanged and runs as documented. The sidecar's lag is a grant and revocation window, charged
  to MoobFS. Reads that need the framework's own logic (semantic search, ranking) stay with
  the server, and are reported as not covered.

**Recommendation: C for ai-memory, with A run once as its transparency check.** C keeps
ai-memory's wiki canonical and its core unchanged. That is the form its owner accepts:
issue 290 closed pluggable storage, and in issue 2343 the owner pointed to external adapters
over its public MCP interface, with no core fork. For mem0 and
Graphiti, which are libraries embedded in the agent's process, there is no shared server: each
agent's process runs the library as its uid, and only their vector or graph store is shared
(the hybrid of §3). The maintainer decides (§10).

## 5. Fairness

Each default is configured as its documentation recommends for several users, by ADR-0061 §6's
rules:

- the newest stable release on the run's day, pinned by version and checksum;
- every choice written down with the document behind it, in **one configuration page per
  framework** (`bench/memory-frameworks/config-<framework>.md`), which invitations to review
  will link to;
- no handicap that the project's documentation warns against;
- a configuration change after review allowed, a change to §1 or §9 after the first measured
  number not.

The identity is never taken from the agent's request. An application that trusts a
caller-supplied `user_id` would leak by construction: it is the negative control of the
offline tests, never a contender.

Where a framework documents no multi-user model, as Letta Code's shared memory, that absence
is reported, not filled in with a model invented here.

No number is published before a measured run, and every phase-0 to phase-2 result is labelled
exploratory, as ADR-0061 §7 requires.

## 6. Reuse of ADR-0061's harness: a new series, not a new harness

- **Judge.** The series writes ADR-0061's run-directory format (`run.json`, `initial.json`,
  `attrs.json`, `mutations.jsonl`, `agents/*.jsonl`), so `bench/compare-mcp/judge.py` counts
  leaks, misses (limited and complete answers, refusals, after a change), windows and latency.
  Memory paths are MoobStore's file names (`<space>/<key>.json`), and filters are the judge's
  typed terms on `user.moob.v.<field>`.
- **Statistics, host and method.** Unchanged: ADR-0061 §7's statistics, host and fresh guest
  per repetition.
- **Where the code goes.** Phase 0 keeps the scenario and the drivers in
  `bench/memory-frameworks/`, standard library only, because PR 274 is not merged. Once it is,
  the series moves under `bench/compare-mcp/` as `--series memory-<framework>`, its agents and
  probers become the harness's `agents.py` processes (open loop, one per uid), and its mutator
  becomes the harness's mutator with the events of §2.
- **End to end.** The level is ADR-0061 §12.4's common MCP server, extended by one tool, the
  framework's search, for each framework.

## 7. Threats to validity

- **Framework churn.** In the six months before this ADR:
  - Letta retired its server;
  - Zep deprecated its Community Edition;
  - mem0 removed graph memory from open source;
  - Graphiti removed a driver.

  Every run pins versions, and a framework that changes its storage model between phases is
  re-read before its phase, not carried over.
- **Licences.** `langgraph-api` is Elastic-2.0. Running it for the comparison is allowed by
  that licence (no hosted service is offered), but it is not open source, and the maintainer
  decides whether to run it at all. Every other component is MIT or Apache-2.0. Nothing needs a
  paid account or the maintainer's API keys.
- **Scripted, not LLM-driven.** No LLM chooses what to remember. mem0's `infer=True` and
  Graphiti's `add_episode` are where a real LLM would be needed, and they are out of scope.
  E13's path B stays the check of realism.
- **Our handler.** The app back end's authorization function is written by this project. A
  stricter or looser one changes the results, so it is published, listed on the configuration
  page, and offered for review.
- **The homogeneity rule shapes the scenario.** The contract series bends shared spaces to one
  writer per space to suit MoobFS. The realistic series exists so that this choice is not
  hidden.

## 8. Phases

| Phase | Content | Effort |
| --- | --- | --- |
| 0 | This ADR. The scenario, the policy oracle, the LangGraph drivers for both back ends, the Letta layout, `--dry-run` and offline tests (`bench/memory-frameworks/`). The app back end run with LangGraph's `InMemoryStore` and `SqliteStore` on the test host. A guest smoke of the MoobFS back end (journal 0386). | S–M |
| 1 | After PR 274 merges: the series moves into the harness (§6), with concurrent agents, probers, PostgresStore, and the configuration page `config-langgraph.md`. Smoke of both back ends in one guest. | M |
| 2 | Letta Code: the adapter extended to memfs-v2, a watcher for freshness, and Letta's own selection read from the pinned letta-code release. | M |
| 3 | ai-memory with option C (§4): its server in no-LLM mode, the grant sidecar, and reads through `moobfs.mcp`. | M |
| 4 | mem0 hybrid, then Graphiti hybrid (or Graphiti dropped, §10). Optionally the LangGraph handler inside `langgraph-api`. | M each |
| 5 | Invitations to review the configuration pages (outside the repository), the measured campaign with ADR-0061 §7's method, and the report journal, losses first. | M |

Phases 2 to 4 are independent once phase 1 is merged.

## 9. What results trigger

These are ADR-0061 §10's rules. In addition:

| Result | Consequence |
| --- | --- |
| A MoobFS leak in the contract series judged by the kernel oracle | Security route of `SECURITY.md`, as in ADR-0061 |
| A leak caused by a library adapter (for example the replace of §2's note) | A correction to `python/src/moobfs`, with its own journal and tests. No kernel change. |
| Misses from membership revocation or shared spaces with several writers | Evidence for ADR-0063 (E16), linked from there. A kernel feature only through its own accepted ADR (ADR-0042). |
| A framework needs a client-specific behavior | An adapter outside `layer/` (`AGENTS.md`: client-neutral module) |
| MoobFS wins a row | Stated with the framework, version, configuration and host, nothing wider |

## 10. Questions for the maintainer

1. Option C for ai-memory (§4), with A as a transparency check? *Answered on 2026-12-29:* yes.
2. Run the LangGraph handler inside `langgraph-api` (Elastic-2.0) in phase 4, or keep the
   in-process handler only? *Answered on 2026-12-29:* in-process only.
3. Keep Graphiti in phase 4, given Zep's deprecation and its LLM-bound write path, or drop it
   after mem0? *Answered on 2026-12-29:* kept, its LLM-bound writes noted as a cost.
4. Should `MoobStore.put` keep a narrower existing mode on replace (§2 note)? That is a
   library change with its own journal, independent of this track. *Answered on 2026-12-28:*
   yes, in 0.1.1 (journal 0387, [GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj)).

## Decision (2026-12-29)

The maintainer accepted this ADR on 2026-12-29 (journal 0394), with these choices:

1. **Frameworks that run as one server for one user** (ai-memory, and any other of §4's kind):
   option C. Writes go through the framework's own server, run as documented and unchanged; a
   sidecar mirrors its grants into groups and ACLs; agents read and query through `moobfs.mcp`
   as their own uids. The sidecar's lag is charged to MoobFS as a grant and revocation window.
   Option A (one server on the mount) runs once only, as a transparency check, not as a series.
   Option B is not taken.
2. **LangGraph:** the authorization handler runs in process only, with the MIT library. The
   `langgraph-api` server (Elastic-2.0 licence) is not run; phase 4's optional item is dropped.
3. **Graphiti** stays in phase 4, after mem0. Its write path that depends on an LLM is noted as
   a cost of that framework; the series writes through `add_triplet`, with no LLM, as §3 says.

## Dated note (2026-12-30): ai-memory's mutation rate

Journal [0398](../history/0398-memory-frameworks-phase3-aimemory.md) (phase 3). The maintainer
decided on 2026-12-30 that the ai-memory series runs its mutator at **1/s only**, a recorded
deviation from §2's 1/s and 10/s: a write through ai-memory 3.8.4's own server takes about
0.8 s in the test guest (its git checkpoint of the wiki after each write), so at 10/s the
mutator would fall behind by most of a run. The other frameworks keep §2's two rates. The same
decision keeps ai-memory's embeddings off (`embedding_provider = "none"`), mirrors only its
grants (no convention for a permission on one page, which ai-memory does not have), makes the
public space an `open` project with per-project grants elsewhere, and asks for the MCP framing
over stdio, pinned, in the campaign. The text above is unchanged.

## Decision (2026-12-30), a dated note

Phase 4's probe (journal [0401](../history/0401-memory-frameworks-phase4-mem0-graphiti.md))
found that `add_triplet` in graphiti-core 1.0.1 asks an LLM to deduplicate entities and edges
whenever a space already holds a related node or edge: 59 of 60 writes of one space needed it.
The context table's "seems not to need one" and §3's "with no LLM" do not hold for this
scenario. The maintainer decided on 2026-12-30:

1. **Graphiti is dropped from E17**, the exit that §8 and §10 left open. The probe's results stay
   published as a finding. The series is reopened only if Graphiti's maintainers point to a
   write path without an LLM.
2. **mem0's hybrid** keeps the memory's text and metadata only in the MoobFS files; mem0's
   vector store holds the vectors and ids (the space, the key, and the path as mem0's
   required text). The read path `post` (mem0 searches, then each candidate's file is read as
   the caller) is the hybrid's default; `pre` (QUERY2 first) stays as a measured alternative.
3. Moving the mem0 series into ADR-0061's harness, one process per agent, is a next step.

The text above is left as accepted; this note supersedes the parts on Graphiti.

## Dated note (2026-12-31): ai-memory in the campaign

Journal [0409](../history/0409-aimemory-in-the-harness.md) moved ai-memory into ADR-0061's
harness. The maintainer decided on 2026-12-31, for phase 5's campaign:

1. Option C's revocation window is measured by `aimemory-moobfs-inproc` (reads through
   `moobfs.mcp`'s tool code in process). `aimemory-moobfs` (reads over MCP on stdio) measures
   latency and the protocol's cost only: its probes, about 6 ms each, come too late after a
   revocation to resolve the window.
2. The grant sidecar reads only what changed, from ai-memory's audit log, keeping the 50 ms
   period (`grant_source: audit`), as an option: later the same day the maintainer decided to
   measure before choosing, with `listing` the default and both sources run several times,
   alternated, in the campaign; a notification is asked of ai-memory upstream (published by
   the maintainer).
3. ai-memory's runs last 60 s at one mutation a second, so that both series hold a membership
   revocation.

The text above is unchanged.

## Consequences

- Accepted on 2026-12-29: roadmap item E17 moves from proposed to planned; phase 1 is next
  (§8). No public claim is made from it before phase 5's report.
- `docs/comparisons.md` points to this ADR and keeps the "clients, not competitors"
  framing.
