# Graphiti series: stopped before the smoke, add_triplet needs an LLM (ADR-0064 phase 4, journal 0401)

**Exploratory. No smoke of the Graphiti series was run, on either back end.** ADR-0064 §3
planned Graphiti's writes "through `add_triplet` with no LLM", and its table recorded that this
"seems not to need" an LLM, "but that was not confirmed". This directory holds the check
that refutes it for the scenario, `bench/memory-frameworks/graphiti_probe.py`, run once on
2026-12-30 on the test host (no guest): `graphiti-core` 1.0.1 from `requirements-graphiti.txt`
(installed with `--require-hashes`), FalkorDB from `falkordb/falkordb:latest` by digest
`sha256:3a6c93812690b582ce53557111b00511f678c7a00537c2b3743d11635b1e86e6` (graph module 60402,
Valkey 9.2.2) in a container on the host's loopback, removed afterwards. The LLM runtime was a
client that records each prompt and raises; no LLM, API key or account was reachable.

The probe writes the 60 memories of the space `team` (scenario seed 1, S1, contract) as
triplets `writer --[KIND]--> topic`, the fact being the memory's text, `valid_at` set (so
Graphiti need not date the fact), the writer and topic nodes created once and reused by uuid.
Raw result: [`add-triplet-probe.json`](add-triplet-probe.json).

| Variant | Embedder, facts | Writes without the LLM | Writes that asked it | Prompts asked (calls) | Search of one kind: written / returned |
| --- | --- | --- | --- | --- | --- |
| constant | one vector for every text (as mem0's `MockEmbeddings`); the scenario's texts | **1 of 60** | 59 | entity dedupe 56, fact dedupe 3 | 0 / 0 |
| hashed | a seeded pseudo-random unit vector per text; the scenario's texts | **1 of 60** | 59 | fact dedupe 46, entity dedupe 13 | 0 / 0 |
| opaque | hashed, and each fact a unique 24-hex token | **22 of 60** | 38 | fact dedupe 25, entity dedupe 13 | 3 / 3 |

Losses first, as the rows show:

- **Only the first triplet of a group is written without an LLM.** From the second on, the
  edge's hybrid search (BM25 and cosine, in the group) finds candidates, and
  `decide_edge_against_candidates` asks the model `dedupe_edges.resolve_edge` unless a
  candidate has the same endpoints and the same normalized fact. A new entity node whose name
  search finds candidates that the identity and similarity rules do not resolve asks the
  entity dedupe prompt. With the scenario's texts, under either embedder, 59 of 60 writes
  needed the model.
- **Even facts made deliberately unlike each other** (the opaque variant) left 38 of 60 writes
  needing it. Read from the code, not traced call by call: memories with the same writer and
  topic are same-pair candidates of each other, and a topic node whose first write was refused
  is still new at its next write.
- A refused write leaves nothing behind, so the searches above see only the writes that
  succeeded.

Consequence: the Graphiti series stops here, at mem0. Graphiti's
write path is bound to an LLM in this scenario, which ADR-0064's decision of 2026-12-29 already
names as a cost of that framework; running it would mean an LLM (out of scope: no API key,
no account), a stand-in that answers the dedupe prompts (a model of our own making, not
Graphiti's behaviour), or writing nodes and edges through the driver's `save()` and skipping
`add_triplet`'s resolution altogether (not Graphiti's documented write path). Journal 0401
lists these for the maintainer.

*Dated note, 2026-12-30: the maintainer dropped Graphiti from E17 (ADR-0064's dated note of
that day). This probe stays published as the finding; the series is reopened only if
Graphiti's maintainers point to a write path without an LLM.*

Limitations: one run, one space, at S1; the probe's stderr shows `ConnectionError` on index
creation tasks that `FalkorDriver` starts in the background, when each variant closed its
driver (four tasks); the writes and searches above completed.
