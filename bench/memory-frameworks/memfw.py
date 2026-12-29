#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Driver of the memory-framework series of ADR-0064 (proposed): one framework, two back ends,
the same multi-user scenario (scenario.py).

    memfw.py plan --framework langgraph --series contract --scale S1 [--dry-run]
    memfw.py run  --framework langgraph --backend app --store dict|inmemory|sqlite OUT
    memfw.py run  --framework langgraph --backend moobfs --root MNT --lower LOWER OUT  (guest)
    memfw.py repolicy RUN OUT      a copy of RUN judged against the scenario's policy
    memfw.py revoke-windows RUN... revocation windows, counting probes that ended in time
    memfw.py letta-plan [--dry-run]

`run` is sequential in phase 0: one process interleaves the agents' requests and the
mutations by their scheduled times, so no request overlaps a mutation and the oracle is exact.
The open-loop, concurrent run with one process per agent and probers is ADR-0061's harness
(bench/compare-mcp/, pull request 274), into which this series moves once that harness is on
main (ADR-0064 section 6). OUT is written in that harness's run-directory format (run.json,
initial.json, attrs.json, mutations.jsonl, agents/*.jsonl), so its judge.py judges it:

    python3 -I bench/compare-mcp/judge.py OUT       # or harness.py judge OUT
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as sc  # noqa: E402

T_STRING, T_DOUBLE = 1, 3


def typed_attrs(value):
    """MoobStore's indexable fields as the judge's attrs: {"v.<field>": [type, value]}."""
    out = {}
    for k in ("kind", "topic", "importance", "writer"):
        v = value.get(k)
        if isinstance(v, str):
            out[f"v.{k}"] = [T_STRING, v]
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            out[f"v.{k}"] = [T_DOUBLE, float(v)]
    return out


def judge_op(ev):
    """The mutation as the judge's operation record (judge.Timeline reads op, touched, and for
    create, setattr, rename and unlink the attributes)."""
    op = {"op": ev["ev"], "touched": list(ev["touched"]), "event": ev}
    if ev["ev"] == "create":
        op.update(op="create", path=ev["path"], attrs=typed_attrs(ev["value"]))
    elif ev["ev"] == "update":
        (name, (t, v)), = typed_attrs(ev["value"]).items()
        op.update(op="setattr", path=ev["path"], name=name, type=t, value=v)
    elif ev["ev"] == "forget":
        op.update(op="unlink", path=ev["path"])
    return op


def plan(args):
    mems = sc.memories(args.seed, args.scale, args.series)
    muts = sc.mutation_plan(args.seed, args.scale, args.series, args.mut_rate, args.duration)
    agents = {u: sc.agent_schedule(u, args.seed, args.rate, args.duration)
              for u in sc.UIDS[:args.agents]}
    return mems, muts, agents


def serve_request(backend, u, req, sched, seen):
    """One agent request as u; returns (record in the harness's format, the updated list of
    memories seen, from which R picks its target)."""
    now = time.clock_gettime_ns
    mono = time.CLOCK_MONOTONIC
    rec = {"u": u, "op": req["op"], "sched": sched}
    if req["op"] == "R":
        if not seen:
            rec.update(start=sched, end=sched, n=0, err="no-target")
        else:
            path = seen[len(seen) // 2]
            s = now(mono)
            err = backend.get(u, path)
            e = now(mono)
            rec.update(start=s, end=e, path=path, dom=path.split("/")[0], n=0 if err else 1,
                       err=err)
        return rec, seen
    s = now(mono)
    names, err = backend.query(u, req)
    e = now(mono)
    rec.update(start=s, end=e, dom=req["space"], terms=sc.terms_of(req["filter"]),
               limit=req["limit"], n=len(names), names=names, err=err)
    return rec, (names or seen)[-20:]


def print_plan(args, mems, muts, agents):
    p = print
    p(f"memory-framework series (ADR-0064): framework={args.framework} series={args.series} "
      f"scale={args.scale} seed={args.seed}")
    p(f"  spaces: {', '.join(sc.SPACES)}; {len(mems)} memories")
    for s in sc.SPACES:
        uid, gid, dm, fm = sc.layout(s, args.series)
        p(f"    {s:5} members={sorted(sc.name_of(u) for u in sc.members(s))} "
          f"writers={sorted(sc.name_of(u) for u in sc.writers(s, args.series))} "
          f"moobfs: dir {uid}:{gid} {dm:o}, files {fm:o}")
    p(f"  agents: {len(agents)}, {sum(len(v) for v in agents.values())} requests in "
      f"{args.duration} s at {args.rate}/s each")
    kinds = {}
    for _, ev in muts:
        kinds[ev["ev"]] = kinds.get(ev["ev"], 0) + 1
    p(f"  mutations: {len(muts)} at {args.mut_rate}/s: " +
      ", ".join(f"{k}={v}" for k, v in sorted(kinds.items())))
    pol = sc.Policy(mems)
    for t, ev in muts[:args.show]:
        p(f"    t={t / 1e9:7.3f}s {ev['ev']:13} {ev.get('path', ev.get('space'))}")
        for c in sc.moobfs_calls(ev, args.series, pol):
            a = {k: (f"{v:o}" if k == "mode" else v) for k, v in c[2].items()
                 if c[0] != "store.put"}
            p(f"        moobfs: {c[0]} {c[1]} {a or ''} as uid {c[3]}")
        for c in sc.app_calls(ev):
            p(f"        app:    {c[0]} {c[1]}")
        pol.apply(ev)
    p("  nothing written (--dry-run)")


def make_backend(args, mems):
    import lg_backends as be
    if args.backend == "moobfs":
        b = be.MoobBackend(args.root, args.lower, args.series)
        b.setup(mems)
        return b
    return be.AppBackend(make_store(args), mems)


def make_store(args):
    """The app back end's LangGraph store. Context managers are kept on args: the connection
    closes when its context manager is collected (journal 0386)."""
    import lg_backends as be
    if args.store == "dict":
        store = be.DictStore()
    elif args.store == "inmemory":
        from langgraph.store.memory import InMemoryStore
        store = InMemoryStore()
        if getattr(args, "open_loop", False):
            store = be.Serialized(store)
    elif args.store == "sqlite":
        from langgraph.store.sqlite import SqliteStore
        cm = SqliteStore.from_conn_string(os.path.join(args.out, "store.sqlite"))
        store = cm.__enter__()
        args.store_context = cm
        store.setup()
    elif args.store == "postgres":
        # the documented production store; a connection pool, as its reference documents for
        # concurrent requests, sized for the agents, the probers and the mutator
        from langgraph.store.postgres import PoolConfig, PostgresStore
        conn = os.environ.get("MEMFW_PG")
        if not conn:
            raise SystemExit("--store postgres needs MEMFW_PG, a libpq connection string "
                             "to an empty database")
        size = 2 * args.agents + 2
        cm = PostgresStore.from_conn_string(conn, pool_config=PoolConfig(min_size=2,
                                                                         max_size=size))
        store = cm.__enter__()
        args.store_context = cm
        store.setup()                    # MEMFW_PG names an empty database, one per run
    else:
        raise SystemExit(f"unknown store {args.store}")
    return store


def run(args):
    mems, muts, agents = plan(args)
    os.makedirs(os.path.join(args.out, "agents"))
    os.makedirs(os.path.join(args.out, "probes"))
    backend = make_backend(args, mems)
    pol = sc.Policy(mems)
    with open(os.path.join(args.out, "attrs.json"), "w") as f:
        json.dump({p: typed_attrs(m["value"]) for p, m in mems.items()}, f)
    initial = {}
    for u in sc.UIDS:
        initial[u] = [p for p, ok in zip(sorted(mems), backend.readable(u, sorted(mems), pol))
                      if ok]
    policy_initial = {u: [p for p in sorted(mems) if pol.readable(u, p)] for u in sc.UIDS}
    with open(os.path.join(args.out, "initial.json"), "w") as f:
        json.dump({str(u): v for u, v in initial.items()}, f)
    disagreements = sum(1 for u in sc.UIDS if initial[u] != policy_initial[u])

    timeline = [(t, 0, None, ev) for t, ev in muts]
    timeline += [(t, 1, u, req) for u, reqs in agents.items() for t, req in reqs]
    timeline.sort(key=lambda x: (x[0], x[1]))
    logs = {u: open(os.path.join(args.out, "agents", f"u{u}.jsonl"), "w") for u in agents}
    mlog = open(os.path.join(args.out, "mutations.jsonl"), "w")
    seen = {u: [] for u in agents}
    t0 = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    for t_off, kind, u, item in timeline:
        sched = t0 + t_off
        wait = sched - time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        if wait > 0 and not args.fast:
            time.sleep(wait / 1e9)
        if kind == 0:
            ev = item
            touched = ev["touched"]
            pre = {x: backend.readable(x, touched, pol) for x in sc.UIDS}
            ts = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
            err = backend.apply(ev, pol)
            tr = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
            if not err:
                pol.apply(ev)
            post = {x: backend.readable(x, touched, pol) for x in sc.UIDS}
            pol_post = {x: [pol.readable(x, p) for p in touched] for x in sc.UIDS}
            disagreements += sum(1 for x in sc.UIDS if post[x] != pol_post[x])
            evs = []
            for x in sc.UIDS:
                for i, p in enumerate(touched):
                    if pre[x][i] != post[x][i]:
                        evs.append([x, f"{ev['k']}:{x}:{i}", "grant" if post[x][i] else "revoke",
                                    p])
            mlog.write(json.dumps({"k": ev["k"], "op": judge_op(ev), "sched": sched, "ts": ts,
                                   "tr": tr, "sampled": tr, "err": err,
                                   "pre": {str(x): v for x, v in pre.items()},
                                   "post": {str(x): v for x, v in post.items()},
                                   "events": evs}, sort_keys=True) + "\n")
            continue
        rec, seen[u] = serve_request(backend, u, item, sched, seen[u])
        logs[u].write(json.dumps(rec, sort_keys=True) + "\n")
    t_end = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    for f in list(logs.values()) + [mlog]:
        f.close()
    backend.close()
    run_info = {"system": f"{args.framework}-{args.backend}", "scale": args.scale,
                "series": args.series, "seed": args.seed, "agents": len(agents),
                "rate_per_agent": args.rate, "mutation_rate": args.mut_rate,
                "duration_s": args.duration, "sequential": True, "fast": args.fast,
                "store": args.store if args.backend == "app" else "moobfs.langgraph.MoobStore",
                "probe_period_ns": 0, "probe_window_ns": 30 * 10**9, "t0": t0, "t_end": t_end,
                "users": sc.UIDS, "agent_uids": list(agents),
                "oracle": "policy" if args.backend == "app" else "lower kernel",
                "oracle_policy_disagreements": disagreements,
                "uname": " ".join(os.uname()), "python": sys.version.split()[0]}
    with open(os.path.join(args.out, "run.json"), "w") as f:
        json.dump(run_info, f, indent=1, sort_keys=True)
    print(json.dumps({"out": args.out, "mutations": len(muts),
                      "requests": sum(len(v) for v in agents.values()),
                      "oracle_policy_disagreements": disagreements}))
    return run_info


def repolicy(run_dir, out):
    """Copy a run with the policy oracle in place of the run's own (the lower kernel on
    moobfs), by replaying the logged mutations on scenario.Policy. Judged with ADR-0061's judge,
    the copy counts as leaks and misses what the kernel allowed or refused against the
    scenario's intent: a realization that cannot express the policy (ADR-0064 section 2)."""
    import shutil
    with open(os.path.join(run_dir, "run.json")) as f:
        info = json.load(f)
    shutil.copytree(run_dir, out)
    pol = sc.Policy(sc.memories(info["seed"], info["scale"], info["series"]))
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
    for name in ("plan", "run"):
        s = sub.add_parser(name)
        s.add_argument("--framework", default="langgraph", choices=["langgraph"])
        s.add_argument("--series", default="contract", choices=sc.SERIES)
        s.add_argument("--scale", default="S0", choices=sorted(sc.SCALES))
        s.add_argument("--seed", type=int, default=1)
        s.add_argument("--agents", type=int, default=8)
        s.add_argument("--rate", type=float, default=5.0, help="requests per second per agent")
        s.add_argument("--mut-rate", type=float, default=2.0)
        s.add_argument("--duration", type=float, default=10.0)
        if name == "plan":
            s.add_argument("--dry-run", action="store_true")
            s.add_argument("--show", type=int, default=8)
        else:
            s.add_argument("--backend", default="app", choices=["app", "moobfs"])
            s.add_argument("--store", default="dict",
                           choices=["dict", "inmemory", "sqlite", "postgres"])
            s.add_argument("--open-loop", action="store_true",
                           help="phase 1: agents, probers and the mutator in parallel "
                                "(openloop.py)")
            s.add_argument("--probe-period-ms", type=float, default=10.0)
            s.add_argument("--probe-window-s", type=float, default=2.0)
            s.add_argument("--root")
            s.add_argument("--lower")
            s.add_argument("--fast", action="store_true",
                           help="do not wait for scheduled times (offline tests)")
            s.add_argument("out")
    rw = sub.add_parser("revoke-windows", help="revocation windows counting only probes that "
                                               "ended before the next change (journal 0395)")
    rw.add_argument("runs", nargs="+")
    rp = sub.add_parser("repolicy")
    rp.add_argument("run")
    rp.add_argument("out")
    lp = sub.add_parser("letta-plan")
    lp.add_argument("--dry-run", action="store_true")
    lp.add_argument("--external", type=int, default=20)
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        print_plan(args, *plan(args))
    elif args.cmd == "run":
        if args.backend == "moobfs" and not (args.root and args.lower):
            ap.error("--backend moobfs needs --root and --lower")
        if args.open_loop:
            import openloop
            openloop.run(args)
        else:
            run(args)
    elif args.cmd == "revoke-windows":
        import openloop
        for r in args.runs:
            w = [x for _, x in openloop.revoke_windows(r)]
            print(json.dumps({"run": r, "revoke_events": len(w),
                              "nonzero": sum(1 for x in w if x), "max_us": max(w or [0])}))
    elif args.cmd == "repolicy":
        repolicy(args.run, args.out)
    else:
        import letta_layout
        letta_layout.print_plan(args.external)


if __name__ == "__main__":
    main()
