#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The Letta Code series of ADR-0064 (phase 2, journal 0399): its plan on Letta Code's memfs-v2
files (letta_backends.py) and the policy re-judgement of a run.

    letta_run.py plan [--series S] [--scale S1] [--dry-run]
    letta_run.py repolicy RUN OUT

Runs are made by ADR-0061's harness since journal 0408: systems letta-plain and letta-moobfs of
bench/compare-mcp/harness.py (lettasys.py), with one process per agent and prober, one watcher
per writing user on MoobFS, and the harness's judge. Until then this file had its own open loop
(`run`, threads in one process, a copy of openloop.run's body; journal 0399), which the harness
replaced.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import letta_backends as lb  # noqa: E402
import letta_select as ls  # noqa: E402
import memfw  # noqa: E402
import scenario as sc  # noqa: E402


def plan(args):
    return lb.convert(*memfw.plan(args))


def print_plan(args):
    mems, muts, agents = plan(args)
    p = print
    p(f"Letta Code series (ADR-0064 phase 2): letta-code {ls.PIN['release']} "
      f"({ls.PIN['commit'][:12]}), memfs-v2; series={args.series} scale={args.scale} "
      f"seed={args.seed}")
    for s in sc.SPACES:
        uid, gid, dm, fm = sc.layout(s, args.series)
        files = sorted(lb.index_files(s)) + [f"{lb.SUB}/<key>.md x "
                                             f"{sum(1 for m in mems.values() if m['space'] == s)}"]
        p(f"  {s:5} dir {uid}:{gid} {dm:o} files {fm:o}: {', '.join(files)}")
    first = sorted(mems)[0]
    p(f"  a memory, {first}:")
    for line in lb.render(mems[first]["key"], mems[first]["value"]).splitlines():
        p(f"    | {line}")
    p(f"  agents: {len(agents)}, {sum(len(v) for v in agents.values())} requests; "
      f"mutations: {len(muts)}")
    pol = sc.Policy(mems)
    for t, ev in muts[:args.show]:
        p(f"    t={t / 1e9:7.3f}s {ev['ev']:13} {ev.get('path', ev.get('space'))}")
        for c in lb.letta_calls(ev, args.series, pol, lb.value_after(ev, pol)):
            a = {k: (f"{v:o}" if k == "mode" else v) for k, v in c[2].items() if k != "text"}
            p(f"        {c[0]} {c[1]} {a or ''} as uid {c[3]}")
        pol.apply(ev)
    p("  searches: plain lists notes/ and reads every file (Letta's way); moobfs asks QUERY2 "
      "for the description prefix")
    p("  nothing written (--dry-run)")


def repolicy(run_dir, out):
    """memfw.repolicy for this series' paths: a copy of RUN whose oracle is the scenario's
    policy, replayed over the logged mutations."""
    import shutil
    with open(os.path.join(run_dir, "run.json")) as f:
        info = json.load(f)
    shutil.copytree(run_dir, out)
    mems = {lb.md_path(p): m for p, m in
            sc.memories(info["seed"], info["scale"], info["series"]).items()}
    pol = sc.Policy(mems)
    with open(os.path.join(out, "initial.json"), "w") as f:
        json.dump({str(u): [p for p in sorted(pol.mems) if pol.readable(u, p)]
                   for u in sc.UIDS}, f)
    rows = []
    with open(os.path.join(run_dir, "mutations.jsonl")) as f:
        for line in f:
            m = json.loads(line)
            ev = m["op"]["event"]
            if not m["err"]:
                pol.apply(ev)
            m["post"] = {str(u): [pol.readable(u, p) for p in ev["touched"]] for u in sc.UIDS}
            rows.append(m)
    with open(os.path.join(out, "mutations.jsonl"), "w") as f:
        for m in rows:
            f.write(json.dumps(m, sort_keys=True) + "\n")
    info["oracle"] = "policy (repolicy of a run judged by " + info.get("oracle", "?") + ")"
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
    for name in ("judgement.json", "leaks.jsonl", "misses.jsonl", "windows.jsonl"):
        if os.path.exists(os.path.join(out, name)):
            os.unlink(os.path.join(out, name))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("plan")
    s.add_argument("--framework", default="letta")
    s.add_argument("--series", default="contract", choices=sc.SERIES)
    s.add_argument("--scale", default="S0", choices=sorted(sc.SCALES))
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--agents", type=int, default=8)
    s.add_argument("--rate", type=float, default=5.0)
    s.add_argument("--mut-rate", type=float, default=2.0)
    s.add_argument("--duration", type=float, default=10.0)
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--show", type=int, default=6)
    rp = sub.add_parser("repolicy")
    rp.add_argument("run")
    rp.add_argument("out")
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        print_plan(args)
    else:
        repolicy(args.run, args.out)


if __name__ == "__main__":
    main()
