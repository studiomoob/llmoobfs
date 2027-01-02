#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Driver of the mem0 series of ADR-0064 (phase 4, journal 0401): the scenario, the open loop,
the probers, the policy oracle and the run-directory format of the LangGraph series
(scenario.py, openloop.py, memfw.py), with mem0's two back ends (mem0_backends.py).

    mem0_run.py --backend app --qdrant 127.0.0.1:6333 [--series ...] OUT
    mem0_run.py --backend moobfs --hybrid post|check|pre --qdrant HOST:PORT --root MNT --lower LOWER \
        --histdir DIR [--series ...] OUT                                   (root, Linux, module)

Each run needs an empty Qdrant collection (mem0_backends.COLLECTION): a fresh Qdrant server,
or one whose collection was dropped. MEM0FW_QDRANT_KEY, if set, is Qdrant's API key. The run
is always open loop (openloop.run); its back ends are this series' (openloop.backends is
replaced for the call). Judge OUT with bench/compare-mcp/judge.py and, on moobfs, judge
memfw.py repolicy's copy too, as for LangGraph.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openloop  # noqa: E402
import scenario as sc  # noqa: E402

# the offline tests replace it with a stand-in for mem0's Memory
MEMORY_FACTORY = None


def app_memory(args):
    if MEMORY_FACTORY is not None:
        return MEMORY_FACTORY(args)
    import mem0_backends as mb
    return mb.make_memory(args.qdrant, os.path.join(args.out, "history.db"),
                          os.environ.get("MEM0FW_QDRANT_KEY"))


def backends(args, mems):
    """openloop.backends for mem0: on app one application (AppBackend, the LangGraph series'
    authorization function, over Mem0Store); on moobfs a HybridBackend per role."""
    import lg_backends as be
    import mem0_backends as mb
    if args.backend == "app":
        app = be.AppBackend(mb.Mem0Store(app_memory(args)), mems)
        return app, app, app

    def hb(uids=None):
        return mb.HybridBackend(args.root, args.lower, args.series, args.hybrid, args.qdrant,
                                args.histdir, uids=uids)
    mut = hb()
    mut.setup(mems)
    agents, probers = hb(list(sc.UIDS)), hb(list(sc.UIDS))
    agents.ready()
    probers.ready()
    return agents, probers, mut


def versions():
    out = {}
    try:
        from importlib.metadata import version
        for p in ("mem0ai", "qdrant-client"):
            out[p] = version(p)
    except Exception:            # the offline tests run without mem0
        pass
    return out


def mb_embedder():
    import mem0_backends as mb
    return mb.embedder_name()


def run(args):
    args.framework = "mem0"
    if args.rank:
        import mem0_backends as mb
        os.environ[mb.RANK_ENV] = os.path.abspath(args.rank)    # helpers inherit it
        mb.offline_env(os.environ[mb.RANK_ENV])
    args.store = "mem0.Memory (Qdrant)"
    if args.backend == "moobfs":
        os.makedirs(args.histdir, exist_ok=True)
        os.chmod(args.histdir, 0o1777)
    saved = openloop.backends
    openloop.backends = backends
    try:
        info = openloop.run(args)
    finally:
        openloop.backends = saved
    if args.backend == "moobfs":
        info["system"] = f"mem0-moobfs-{args.hybrid}"
        info["store"] = (f"hybrid {args.hybrid}: vectors, spaces and keys in mem0's Qdrant "
                         "collection, the path as mem0's text; text, metadata and permission "
                         "in one MoobFS file per memory (mem0_helper.py)")
    else:
        info["system"] = "mem0-app"
    info.update(framework_versions=versions(), qdrant=args.qdrant,
                qdrant_api_key=bool(os.environ.get("MEM0FW_QDRANT_KEY")),
                embedder=mb_embedder(), llm="none (NoLLM)",
                infer=False)
    with open(os.path.join(args.out, "run.json"), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--backend", default="app", choices=["app", "moobfs"])
    ap.add_argument("--hybrid", default="post", choices=["post", "check", "pre"])
    ap.add_argument("--qdrant", default="127.0.0.1:6333")
    ap.add_argument("--root")
    ap.add_argument("--lower")
    ap.add_argument("--histdir")
    ap.add_argument("--series", default="contract", choices=sc.SERIES)
    ap.add_argument("--scale", default="S1", choices=sorted(sc.SCALES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--agents", type=int, default=8)
    ap.add_argument("--rate", type=float, default=5.0)
    ap.add_argument("--mut-rate", type=float, default=2.0)
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--probe-period-ms", type=float, default=10.0)
    ap.add_argument("--probe-window-s", type=float, default=2.0)
    ap.add_argument("--rank", metavar="CACHE",
                    help="ranking option (journal 0407): fastembed and spaCy from a venv of "
                    "requirements-mem0-rank.txt, models from CACHE (mem0_rank_fetch.py)")
    ap.add_argument("out")
    args = ap.parse_args(argv)
    if args.backend == "moobfs" and not (args.root and args.lower and args.histdir):
        ap.error("--backend moobfs needs --root, --lower and --histdir")
    return run(args)


if __name__ == "__main__":
    main()
