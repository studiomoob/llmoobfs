#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Driver of the Letta Code series of ADR-0064 (phase 2, journal 0399): the same scenario,
policy oracle, probers and judge as the LangGraph series (scenario.py, openloop.py,
bench/compare-mcp/judge.py), on Letta Code's memfs-v2 files (letta_backends.py).

    letta_run.py plan [--series S] [--scale S1] [--dry-run]
    letta_run.py run --backend plain  --root DIR --series S ... OUT             (guest, root)
    letta_run.py run --backend moobfs --root MNT --lower LOWER --series S ... OUT (guest, root)
    letta_run.py run --backend inproc|inproc-index --root TMPDIR ... OUT        (anywhere)
    letta_run.py repolicy RUN OUT

The run is openloop.run's: agents on seeded Poisson schedules in their own threads, one prober
per user, the mutator asking the oracle (the kernel, through the lower on moobfs) before and
after each call. On moobfs, letta_watch.py runs beside the agents as root and keeps the adapter's
attributes fresh; the clock starts after its first full scan.
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import letta_backends as lb  # noqa: E402
import letta_select as ls  # noqa: E402
import memfw  # noqa: E402
import openloop  # noqa: E402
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


def backends(args, mems):
    """(agents', probers', mutator's back end, watcher process or None)."""
    if args.backend.startswith("inproc"):
        b = lb.InprocBackend(args.root, args.series, index=args.backend == "inproc-index",
                             poll_ms=args.poll_ms or 20)
        b.setup(mems)
        return b, b, b, None
    lower = args.lower or args.root
    mut = lb.LettaBackend(args.backend, args.root, lower, args.series)
    mut.setup(mems)
    watcher = None
    if args.backend == "moobfs":
        here = os.path.dirname(os.path.abspath(__file__))
        cmd = [sys.executable, os.path.join(here, "letta_watch.py"), args.root,
               "--log", os.path.join(args.out, "watcher.jsonl")]
        if args.poll_ms:
            cmd += ["--poll-ms", str(args.poll_ms)]
        watcher = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        ready = json.loads(watcher.stdout.readline())
        if not ready.get("ready"):
            raise SystemExit(f"letta_watch: {ready}")
        args.watcher_initial = ready
    agents = lb.LettaBackend(args.backend, args.root, lower, args.series, uids=list(sc.UIDS))
    probers = lb.LettaBackend(args.backend, args.root, lower, args.series, uids=list(sc.UIDS))
    agents.ready()
    probers.ready()
    return agents, probers, mut, watcher


def run(args):
    """openloop.run with Letta's back ends and paths (that function's body, which takes its plan
    and back ends from memfw and lg_backends)."""
    mems, muts, schedules = plan(args)
    os.makedirs(os.path.join(args.out, "agents"))
    os.makedirs(os.path.join(args.out, "probes"))
    b_agents, b_probers, b_mut, watcher = backends(args, mems)
    pol = sc.Policy(mems)
    with open(os.path.join(args.out, "attrs.json"), "w") as f:
        json.dump({p: memfw.typed_attrs(m["value"]) for p, m in mems.items()}, f)
    paths = sorted(mems)
    init = b_mut.readable_all(paths, pol)
    initial = {u: [p for p, ok in zip(paths, init[u]) if ok] for u in sc.UIDS}
    with open(os.path.join(args.out, "initial.json"), "w") as f:
        json.dump({str(u): v for u, v in initial.items()}, f)
    disagreements = sum(1 for u in sc.UIDS
                        if initial[u] != [p for p in paths if pol.readable(u, p)])
    period = int(args.probe_period_ms * 1e6)
    window = int(args.probe_window_s * 1e9)
    probers = {u: openloop.Prober(b_probers, u, os.path.join(args.out, "probes", f"u{u}.jsonl"),
                                  period) for u in sc.UIDS}
    for p in probers.values():
        p.start()
    t0 = openloop.now_ns() + 200 * 10**6
    agents = [openloop.Agent(b_agents, u, sched, t0,
                             os.path.join(args.out, "agents", f"u{u}.jsonl"))
              for u, sched in schedules.items()]
    for a in agents:
        a.start()
    n_events = 0
    with open(os.path.join(args.out, "mutations.jsonl"), "w") as mlog:
        for t_off, ev in muts:
            sched = t0 + t_off
            openloop.sleep_until(sched)
            touched = ev["touched"]
            before = {p: dict(pol.mems[p]["value"]) for p in touched if p in pol.mems}
            pre = b_mut.readable_all(touched, pol)
            ts = openloop.now_ns()
            err = b_mut.apply(ev, pol)
            tr = openloop.now_ns()
            if not err:
                pol.apply(ev)
            post = b_mut.readable_all(touched, pol)
            sampled = openloop.now_ns()
            disagreements += sum(1 for u in sc.UIDS
                                 if post[u] != [pol.readable(u, p) for p in touched])
            values = dict(before)
            values.update({p: pol.mems[p]["value"] for p in touched if p in pol.mems})
            evs = [] if err else openloop.events(ev, pre, post, values)
            rows = []
            for i, (u, kind, path, req) in enumerate(evs):
                eid = f"{ev['k']}:{u}:{i}"
                probers[u].q.put({"ev": eid, "path": path, "req": req, "until": tr + window})
                rows.append([u, eid, kind, path])
            n_events += len(rows)
            mlog.write(json.dumps({"k": ev["k"], "op": memfw.judge_op(ev), "sched": sched,
                                   "ts": ts, "tr": tr, "sampled": sampled, "err": err,
                                   "pre": {str(u): v for u, v in pre.items()},
                                   "post": {str(u): v for u, v in post.items()},
                                   "events": rows}, sort_keys=True) + "\n")
    for a in agents:
        a.join()
    t_end = openloop.now_ns()
    for p in probers.values():
        p.q.put({"stop": True, "cut": t_end})
    for p in probers.values():
        p.join()
    errors = {f"agent u{a.uid}": a.error for a in agents if a.error}
    errors.update({f"prober u{p.uid}": p.error for p in probers.values() if p.error})
    for b in {id(x): x for x in (b_agents, b_probers, b_mut)}.values():
        b.close()
    watcher_final = None
    if watcher:
        watcher.stdin.close()
        watcher_final = json.loads(watcher.stdout.readline() or "{}")
        watcher.wait()
    run_info = {"system": f"letta-{args.backend}", "scale": args.scale,
                "series": args.series, "seed": args.seed, "agents": len(agents),
                "rate_per_agent": args.rate, "mutation_rate": args.mut_rate,
                "duration_s": args.duration, "sequential": False, "open_loop": True,
                "store": {"plain": "Letta Code memfs-v2 files, Letta's way (walk, read, parse)",
                          "moobfs": "memfs-v2 files on MoobFS, letta_adapter attributes kept "
                                    "by letta_watch, QUERY2"}.get(args.backend, args.backend),
                "letta_code": {k: ls.PIN[k] for k in ("release", "commit", "npm_integrity")},
                "watcher": {"initial": getattr(args, "watcher_initial", None),
                            "final": watcher_final,
                            "mode": f"poll {args.poll_ms} ms" if args.poll_ms else "inotify"}
                if watcher else None,
                "probe_period_ns": period, "probe_window_ns": window, "t0": t0,
                "t_end": t_end, "users": sc.UIDS, "agent_uids": list(schedules),
                "oracle": "policy (simulated)" if args.backend.startswith("inproc")
                else "lower kernel",
                "oracle_policy_disagreements": disagreements, "probe_events": n_events,
                "thread_errors": errors, "uname": " ".join(os.uname()),
                "python": sys.version.split()[0]}
    with open(os.path.join(args.out, "run.json"), "w") as f:
        json.dump(run_info, f, indent=1, sort_keys=True)
    print(json.dumps({"out": args.out, "mutations": len(muts),
                      "requests": sum(len(v) for v in schedules.values()),
                      "probe_events": n_events, "oracle_policy_disagreements": disagreements,
                      "thread_errors": errors}))
    if errors:
        raise SystemExit("letta_run: a thread failed; the run is not valid")
    return run_info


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
    for name in ("plan", "run"):
        s = sub.add_parser(name)
        s.add_argument("--framework", default="letta")
        s.add_argument("--series", default="contract", choices=sc.SERIES)
        s.add_argument("--scale", default="S0", choices=sorted(sc.SCALES))
        s.add_argument("--seed", type=int, default=1)
        s.add_argument("--agents", type=int, default=8)
        s.add_argument("--rate", type=float, default=5.0)
        s.add_argument("--mut-rate", type=float, default=2.0)
        s.add_argument("--duration", type=float, default=10.0)
        if name == "plan":
            s.add_argument("--dry-run", action="store_true")
            s.add_argument("--show", type=int, default=6)
        else:
            s.add_argument("--backend", required=True,
                           choices=["plain", "moobfs", "inproc", "inproc-index"])
            s.add_argument("--root", required=True)
            s.add_argument("--lower")
            s.add_argument("--poll-ms", type=float,
                           help="watcher: poll every N ms instead of inotify")
            s.add_argument("--probe-period-ms", type=float, default=10.0)
            s.add_argument("--probe-window-s", type=float, default=2.0)
            s.add_argument("out")
    rp = sub.add_parser("repolicy")
    rp.add_argument("run")
    rp.add_argument("out")
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        print_plan(args)
    elif args.cmd == "run":
        if args.backend == "moobfs" and not args.lower:
            ap.error("--backend moobfs needs --lower")
        run(args)
    else:
        repolicy(args.run, args.out)


if __name__ == "__main__":
    main()
