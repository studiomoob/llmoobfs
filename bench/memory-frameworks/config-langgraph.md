# Configuration page: LangGraph store (ADR-0064 §5)

This page fixes how ADR-0064 configures the LangGraph store on its two back ends, and the
document behind each choice. Invitations to review link here. The versions below are phase 1's
pins (journal 0395, `requirements-langgraph.txt`), which the campaign re-reads before it runs
(ADR-0064 §7). Sources are in `docs/references.md` §117 and §125.

| Item | Choice | Why (document) |
| --- | --- | --- |
| Library | `langgraph` 1.3.6, `langgraph-checkpoint` 4.4.2, `langgraph-checkpoint-sqlite` 3.2.0, `langgraph-checkpoint-postgres` 3.3.1, `psycopg` 3.3.11 (binary) and `psycopg-pool` 3.3.4, every dependency pinned by SHA-256 in `requirements-langgraph.txt` (phase 0 ran the same `langgraph` and SQLite store, unpinned). | Latest on PyPI on 2026-12-29. MIT; psycopg LGPL-3.0. |
| Default store | `PostgresStore` for the campaign, on PostgreSQL 17.12 (the `postgres:17` container image, pinned by digest in journal 0395). `InMemoryStore` and `SqliteStore` also run, and are labelled as development or embedded stores. | LangGraph's store documentation names Postgres for production and in-memory for development. |
| Concurrency | One application process; agents' requests in threads. `PostgresStore` with a connection pool (`PoolConfig`, 2 to 2 × agents + 2 connections); its synchronous cursors still take the store's one lock (`_cursor` in 3.3.1), so calls from one process do not overlap. `SqliteStore` as shipped (one connection with its own lock). `InMemoryStore` has no lock and iterates its dictionaries in Python, so every call to it takes one lock. | The `PostgresStore` reference: a pool "for concurrent requests". All three stores read in the pinned sources. One store per agent process, or `AsyncPostgresStore`, is the campaign's question for review. |
| Namespace | `(space,)`. The first label is the tenant (a user's space, a group space, or the public space). | The documented pattern `(user_id, "memories")`. One label suffices here, because each space is one tenant. |
| Identity | Taken from the authenticated process (in phase 1, the agent's process started as its user). Never a field of the request. | The `@auth.on.store` handlers of the LangGraph Agent Server take `ctx.user.identity` from authentication (`langgraph_sdk.auth`). ADR-0061 §6 excludes trusting a caller-supplied id. |
| Authorization | One function on every store call (`lg_backends.AppBackend.authorize`). It checks a membership table per space and a reader list per item, and a search is filtered by both. It runs in-process with the MIT library; its tables and the mutator's changes to them share one lock. | The server's handler has the same role, but the docs say it "does not apply" to the library in your own server. The maintainer decided on 2026-12-29 (ADR-0064 question 2) to keep the handler in process only, and not to run `langgraph-api` (Elastic-2.0). |
| Search | `search(namespace, filter={...}, limit)`, filters by equality on `kind` and `topic`, no embeddings | The library's `BaseStore.search`. Similarity is outside ADR-0064, as in ADR-0061 §11. |
| TTL, embeddings | Not used | Not needed by the scenario. TTL is supported by the Postgres and SQLite stores, not by `InMemoryStore`. |
| MoobFS back end | `moobfs.langgraph.MoobStore(root, domain_depth=1)` on a `moobfs_layer` mount, one process per agent as its uid | ADR-0023, journal 0207. Its files: `<space>/<key>.json`, attributes `user.moob.v.<field>`. |

Dated note, 2026-12-30 (journal 0397): the maintainer decided on 2026-12-29 that the app back
end runs one store per agent process. In ADR-0061's harness (`bench/compare-mcp/langgraphsys.py`)
each agent and prober process opens its own `PostgresStore` with one connection (no pool), or
its own `SqliteStore` on one shared file, and the authorization function's tables are kept in
the same store, in the reserved namespace `("_app", ...)`, so that every process reads one
state (`lg_backends.StoreAclBackend`). The "Concurrency" and "Authorization" rows above describe
phase 1's single-process runs (`openloop.py`), which still hold for `InMemoryStore`.

