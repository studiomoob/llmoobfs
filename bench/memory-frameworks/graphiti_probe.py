#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Does Graphiti's add_triplet write without an LLM? (ADR-0064 phase 4, journal 0401.)

ADR-0064 section 3 plans the Graphiti series with writes "through add_triplet with no LLM",
and its table says this "seems not to need one, but that was not confirmed". This probe
confirms or refutes it on graphiti-core 1.0.1 and FalkorDB, with no LLM reachable: the LLM
runtime is NoLLMClient, which records the prompt asked and raises, and nothing else is
configured. It writes the scenario's memories of one space (scenario.py, seed 1) as triplets,
the natural mapping of a memory: writer --[KIND]--> topic, fact = the memory's text,
valid_at set (so Graphiti need not date the fact), the two entity nodes created once and
reused by uuid (so no node needs resolving), attributes {kind, topic, importance, key}. Three
variants of what the embedder and the fact look like:

    constant  every text the same vector (as mem0's MockEmbeddings)
    hashed    a seeded pseudo-random unit vector per text (no two texts similar)
    opaque    hashed, and every fact a unique token (no word shared with another fact)

For each, the number of add_triplet calls that asked the LLM, which prompts, and how many of
the written memories a search of the space for one kind returns (Graphiti's search with
edge_types, limit 1000). Writes go to one FalkorDB graph per variant.

    graphiti_probe.py --falkordb HOST:PORT [--space team] [--scale S1] OUT.json

Linux or not, no root; needs requirements-graphiti.txt and a FalkorDB server.
"""
import argparse
import asyncio
import hashlib
import json
import math
import os
import struct
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as sc  # noqa: E402

DIMS = 64
T_VALID = datetime(2026, 12, 1, tzinfo=timezone.utc)


def unit(text, constant):
    if constant:
        return [1.0 / math.sqrt(DIMS)] * DIMS
    out, i = [], 0
    while len(out) < DIMS:
        h = hashlib.sha256(f"{i}:{text}".encode()).digest()
        out += [x / 2**31 - 1.0 for x in struct.unpack("<8I", h)]
        i += 1
    n = math.sqrt(sum(x * x for x in out[:DIMS]))
    return [x / n for x in out[:DIMS]]


def classes(constant):
    from graphiti_core.cross_encoder.client import CrossEncoderClient
    from graphiti_core.embedder.client import EmbedderClient
    from graphiti_core.llm_client.client import LLMClient
    from graphiti_core.llm_client.config import LLMConfig

    class Embedder(EmbedderClient):
        async def create(self, input_data):
            text = input_data[0] if isinstance(input_data, list) else input_data
            return unit(str(text), constant)

        async def create_batch(self, input_data_list):
            return [unit(str(t), constant) for t in input_data_list]

    class NoCrossEncoder(CrossEncoderClient):
        async def rank(self, query, passages):
            return [(p, 0.0) for p in passages]

    class NoLLMClient(LLMClient):
        asked = []

        def __init__(self):
            super().__init__(LLMConfig(model="none"))

        async def _generate_response(self, messages, *a, **k):
            NoLLMClient.asked.append(" ".join(m.content[:60] for m in messages)[:120])
            raise RuntimeError("graphiti_probe: an LLM call was attempted")

    return Embedder(), NoCrossEncoder(), NoLLMClient


async def variant(name, falkordb, space, mems):
    from graphiti_core import Graphiti
    from graphiti_core.driver.falkordb_driver import FalkorDriver
    from graphiti_core.edges import EntityEdge
    from graphiti_core.llm_client import LLMRuntime, LLMTransport
    from graphiti_core.nodes import EntityNode
    from graphiti_core.search.search_filters import SearchFilters

    host, port = falkordb.rsplit(":", 1)
    embedder, cross, NoLLM = classes(name == "constant")
    client = NoLLM()
    NoLLM.asked = []
    runtime = LLMRuntime(model=LLMTransport(client).model("none"))
    driver = FalkorDriver(host=host, port=int(port), database=f"probe_{name}")
    g = Graphiti(driver, embedder=embedder, cross_encoder=cross, llm_runtime=runtime)
    await g.build_indices_and_constraints()
    nodes = {}

    def node(label):
        if label not in nodes:
            nodes[label] = EntityNode(name=label, group_id=space, labels=["Entity"])
        return nodes[label]

    out = {"variant": name, "writes": 0, "writes_without_llm": 0, "writes_needing_llm": 0,
           "prompts": {}, "errors": {}}
    written = {}
    for path, m in sorted(mems.items()):
        v = m["value"]
        fact = (hashlib.sha256(path.encode()).hexdigest()[:24] if name == "opaque"
                else v["text"])
        edge = EntityEdge(group_id=space, source_node_uuid=node(v["writer"]).uuid,
                          target_node_uuid=node(v["topic"]).uuid, name=v["kind"].upper(),
                          fact=fact, valid_at=T_VALID, created_at=T_VALID,
                          attributes={"kind": v["kind"], "topic": v["topic"],
                                      "importance": v["importance"], "key": m["key"]})
        before = len(NoLLM.asked)
        out["writes"] += 1
        try:
            await g.add_triplet(node(v["writer"]), edge, node(v["topic"]))
            out["writes_without_llm"] += 1
            written[path] = v["kind"]
        except Exception as e:                       # the LLM refusal, or anything else
            if len(NoLLM.asked) > before:
                out["writes_needing_llm"] += 1
            else:
                out["errors"][type(e).__name__] = out["errors"].get(type(e).__name__, 0) + 1
        for p in NoLLM.asked[before:]:
            key = p[:60]
            out["prompts"][key] = out["prompts"].get(key, 0) + 1
    kind = "fact"
    want = sum(1 for k in written.values() if k == kind)
    try:
        r = await g.search(kind, group_ids=[space], limit=1000,
                           search_filters=SearchFilters(edge_types=[kind.upper()]))
        got = len(getattr(r, "edges", r) or [])
    except Exception as e:
        got = f"error {type(e).__name__}: {str(e)[:120]}"
    out["search"] = {"kind": kind, "written_of_kind": want, "returned": got}
    await driver.close()
    return out


async def main_async(args):
    mems = {p: m for p, m in sc.memories(1, args.scale, "contract").items()
            if m["space"] == args.space}
    from importlib.metadata import version
    res = {"graphiti_core": version("graphiti-core"), "falkordb_client": version("falkordb"),
           "space": args.space, "memories": len(mems), "variants": []}
    for name in ("constant", "hashed", "opaque"):
        res["variants"].append(await variant(name, args.falkordb, args.space, mems))
    with open(args.out, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    print(json.dumps(res, indent=1, sort_keys=True))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--falkordb", default="127.0.0.1:6379")
    ap.add_argument("--space", default="team")
    ap.add_argument("--scale", default="S1", choices=sorted(sc.SCALES))
    ap.add_argument("out")
    os.environ.setdefault("GRAPHITI_TELEMETRY_ENABLED", "false")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
