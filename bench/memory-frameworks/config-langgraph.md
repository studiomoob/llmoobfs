# Configuration page: LangGraph store (ADR-0064 §5)

This page fixes how ADR-0064 configures the LangGraph store on its two back ends, and the
document behind each choice. Invitations to review link here. It is a draft for phase 1: the
versions below are what phase 0's smoke ran (journal 0386), not yet the campaign's pins.
Sources are in `docs/references.md` §117.

| Item | Choice | Why (document) |
| --- | --- | --- |
| Library | `langgraph` 1.3.6, `langgraph-checkpoint-sqlite` 3.2.0 (phase 0). Phase 1 adds `langgraph-checkpoint-postgres` 3.3.0. | Latest on PyPI on 2026-12-28. MIT. |
| Default store | `PostgresStore` for the campaign. `InMemoryStore` and `SqliteStore` also run, and are labelled as development or embedded stores. | LangGraph's store documentation names Postgres for production and in-memory for development. |
| Namespace | `(space,)`. The first label is the tenant (a user's space, a group space, or the public space). | The documented pattern `(user_id, "memories")`. One label suffices here, because each space is one tenant. |
| Identity | Taken from the authenticated process (in phase 1, the agent's process started as its user). Never a field of the request. | The `@auth.on.store` handlers of the LangGraph Agent Server take `ctx.user.identity` from authentication (`langgraph_sdk.auth`). ADR-0061 §6 excludes trusting a caller-supplied id. |
| Authorization | One function on every store call (`lg_backends.AppBackend.authorize`). It checks a membership table per space and a reader list per item, and a search is filtered by both. It runs in-process with the MIT library. | The server's handler has the same role, but the docs say it "does not apply" to the library in your own server. Running it inside `langgraph-api` (Elastic-2.0) is ADR-0064 question 2. |
| Search | `search(namespace, filter={...}, limit)`, filters by equality on `kind` and `topic`, no embeddings | The library's `BaseStore.search`. Similarity is outside ADR-0064, as in ADR-0061 §11. |
| TTL, embeddings | Not used | Not needed by the scenario. TTL is supported by the Postgres and SQLite stores, not by `InMemoryStore`. |
| MoobFS back end | `moobfs.langgraph.MoobStore(root, domain_depth=1)` on a `moobfs_layer` mount, one process per agent as its uid | ADR-0023, journal 0207. Its files: `<space>/<key>.json`, attributes `user.moob.v.<field>`. |
