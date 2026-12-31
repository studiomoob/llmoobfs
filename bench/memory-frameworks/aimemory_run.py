#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Driver of the ai-memory series of ADR-0064 (phase 3, journal 0398): the scenario of
scenario.py carried out through an unchanged, running `ai-memory serve`, in the open loop of
openloop.py (agents, one prober per user and the mutator in parallel), written in ADR-0061's
run-directory format for bench/compare-mcp/judge.py.

    aimemory_run.py plan [--series S] [--dry-run]
    aimemory_run.py run --backend app    --data-dir D --cli CMD OUT   ai-memory alone
    aimemory_run.py run --backend app    --data-dir D --cli CMD --wiki-on-mount OUT   option A
    aimemory_run.py run --backend moobfs --data-dir D --cli CMD --lower L OUT         option C
    aimemory_run.py repolicy RUN OUT      the run judged against the scenario's full policy

D is the server's data directory (its config.toml gives the URL, its auth-token the root
bearer); CMD runs ai-memory's CLI as the server's user on D (for `user add-human` and
`api-key add`). With --backend moobfs, D/wiki is a MoobFS mount (domain_depth=2) over L, and
the driver starts aimemory_sidecar.py once the memories are written.

The oracle of the run is aimemory_backends.GrantsPolicy (what ai-memory's project grants
express); on moobfs the lower kernel is also asked, as each uid, before the clock starts and
after the run once the sidecar has settled, and every disagreement is counted.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aimemory_backends as ab  # noqa: E402
import memfw  # noqa: E402
import openloop as ol  # noqa: E402
import scenario as sc  # noqa: E402

AI_MEMORY_RELEASE = "v3.8.4"


def sidecar_config(args, server):
    projects = {}
    for space in sc.SPACES:
        kind, who = sc.SPACES[space]
        gid = who if kind == "private" else sc.GID["all" if kind == "public" else who]
        projects[space] = {"gid": gid, "members": sorted(sc.members(space)),
                           "open": ab.is_open(space)}
    return {"wiki": os.path.join(args.data_dir, "wiki"), "workspace": ab.WORKSPACE,
            "url": server.url, "token_file": os.path.join(args.data_dir, "auth-token"),
            "poll_ms": args.poll_ms, "file_mode": "0640", "dir_mode": "02750",
            "grant_source": getattr(args, "grant_source", "listing"),
            "users": {sc.name_of(u): u for u in sc.UIDS}, "projects": projects}


def start_sidecar(args, server):
    cfg = os.path.join(args.out, "sidecar.json")
    with open(cfg, "w") as f:
        json.dump(sidecar_config(args, server), f, indent=1, sort_keys=True)
    here = os.path.dirname(os.path.abspath(__file__))
    out = open(os.path.join(args.out, "sidecar.out"), "w")
    proc = subprocess.Popen([sys.executable, os.path.join(here, "aimemory_sidecar.py"), cfg,
                             os.path.join(args.out, "sidecar.jsonl")], stdout=subprocess.PIPE,
                            stderr=out, text=True)
    line = proc.stdout.readline()
    if not line.startswith("SIDECAR ready"):
        proc.kill()
        raise SystemExit(f"aimemory_run: the sidecar did not start: {line!r}; see sidecar.out")
    return proc


def project_dirs(args):
    """{space: project directory name} and the workspace directory, read from the manifests
    as the sidecar reads them."""
    import aimemory_sidecar as side
    car = side.Sidecar({"wiki": os.path.join(args.data_dir, "wiki"), "workspace": ab.WORKSPACE,
                        "users": {}, "projects": {s: {} for s in sc.SPACES}}, None)
    ws = car.discover()
    return ws, {s: os.path.basename(d) for s, d in car.dirs.items()}


def backends(args, server, mems):
    writes = ab._Writes(server, args.series)
    if args.backend == "app":
        return (ab.AimApp(server, args.series), ab.AimApp(server, args.series),
                ab.AimApp(server, args.series, writes), None, None)
    side = start_sidecar(args, server)
    ws, projects = project_dirs(args)
    root = ws
    lower = os.path.join(args.lower, os.path.basename(ws))
    agents = ab.AimMoob(root, lower, projects)
    probers = ab.AimMoob(root, lower, projects)
    mut = ab.AimMoob(root, lower, projects, writes)
    for b in (agents, probers, mut):
        b.ready()
    return agents, probers, mut, side, writes


def kernel_disagreements(b_mut, pol):
    paths = sorted(pol.mems)
    k = b_mut.kernel(paths)
    rows = [(u, p) for u in sc.UIDS for p, ok in zip(paths, k[u]) if ok != pol.readable(u, p)]
    return len(rows), rows[:20]


def step(msg):
    print(f"AIMEM_RUN {time.strftime('%H:%M:%S')} {msg}", file=sys.stderr, flush=True)


def run(args):
    mems, muts, schedules = memfw.plan(args)
    os.makedirs(os.path.join(args.out, "agents"))
    os.makedirs(os.path.join(args.out, "probes"))
    server = ab.Server(args.data_dir, cli=shlex.split(args.cli))
    t_setup = time.monotonic()
    step("users and keys")
    server.make_users()
    step("seeding")
    server.seed(mems, args.series)
    setup_s = time.monotonic() - t_setup
    step(f"seeded in {setup_s:.1f} s; back ends")
    b_agents, b_probers, b_mut, side, writes = backends(args, server, mems)
    step("open loop")
    if writes is None:
        writes = b_mut.writes
    pol = ab.GrantsPolicy(mems)
    with open(os.path.join(args.out, "attrs.json"), "w") as f:
        json.dump({p: memfw.typed_attrs(m["value"]) for p, m in mems.items()}, f)
    paths = sorted(mems)
    init = b_mut.readable_all(paths, pol)
    with open(os.path.join(args.out, "initial.json"), "w") as f:
        json.dump({str(u): [p for p, ok in zip(paths, init[u]) if ok] for u in sc.UIDS}, f)
    kernel = {}
    if side is not None:
        kernel["initial"] = kernel_disagreements(b_mut, pol)

    period = int(args.probe_period_ms * 1e6)
    window = int(args.probe_window_s * 1e9)
    probers = {u: ol.Prober(b_probers, u, os.path.join(args.out, "probes", f"u{u}.jsonl"),
                            period) for u in sc.UIDS}
    for p in probers.values():
        p.start()
    t0 = ol.now_ns() + 200 * 10**6
    agents = [ol.Agent(b_agents, u, sched, t0, os.path.join(args.out, "agents", f"u{u}.jsonl"))
              for u, sched in schedules.items()]
    for a in agents:
        a.start()
    n_events = 0
    with open(os.path.join(args.out, "mutations.jsonl"), "w") as mlog:
        for t_off, ev in muts:
            sched = t0 + t_off
            ol.sleep_until(sched)
            touched = ev["touched"]
            before = {p: dict(pol.mems[p]["value"]) for p in touched if p in pol.mems}
            pre = b_mut.readable_all(touched, pol)
            ts = ol.now_ns()
            err = b_mut.apply(ev, pol)
            tr = ol.now_ns()
            if not err:
                pol.apply(ev)
            post = b_mut.readable_all(touched, pol)
            sampled = ol.now_ns()
            values = dict(before)
            values.update({p: pol.mems[p]["value"] for p in touched if p in pol.mems})
            evs = [] if err else ol.events(ev, pre, post, values)
            rows = []
            for i, (u, kind, path, req) in enumerate(evs):
                eid = f"{ev['k']}:{u}:{i}"
                probers[u].q.put({"ev": eid, "path": path, "req": req, "until": tr + window})
                rows.append([u, eid, kind, path])
            n_events += len(rows)
            mlog.write(json.dumps({"k": ev["k"], "op": memfw.judge_op(ev), "sched": sched,
                                   "ts": ts, "tr": tr, "sampled": sampled, "err": err,
                                   "inexpressible": ab.inexpressible(ev),
                                   "pre": {str(u): v for u, v in pre.items()},
                                   "post": {str(u): v for u, v in post.items()},
                                   "events": rows}, sort_keys=True) + "\n")
    for a in agents:
        a.join()
    t_end = ol.now_ns()
    for p in probers.values():
        p.q.put({"stop": True, "cut": t_end})
    for p in probers.values():
        p.join()
    errors = {f"agent u{a.uid}": a.error for a in agents if a.error}
    errors.update({f"prober u{p.uid}": p.error for p in probers.values() if p.error})
    step("loop done")
    sidecar = None
    if side is not None:
        time.sleep(args.settle_s)
        kernel["final"] = kernel_disagreements(b_mut, pol)
        side.terminate()
        out, _ = side.communicate(timeout=30)
        sidecar = next((json.loads(x[len("SIDECAR "):]) for x in out.splitlines()
                        if x.startswith("SIDECAR {")), None)
    for b in {id(x): x for x in (b_agents, b_probers, b_mut)}.values():
        b.close()
    option = {"app": "A" if args.wiki_on_mount else "default", "moobfs": "C"}[args.backend]
    run_info = {"system": f"aimemory-{args.backend}" + ("-on-mount" if args.wiki_on_mount
                                                       else ""),
                "framework": "aimemory", "ai_memory_release": AI_MEMORY_RELEASE,
                "adr_0064_option": option, "scale": args.scale, "series": args.series,
                "seed": args.seed, "agents": len(agents), "rate_per_agent": args.rate,
                "mutation_rate": args.mut_rate, "duration_s": args.duration,
                "sequential": False, "open_loop": True,
                "store": "ai-memory serve" + (" (wiki on the MoobFS mount)"
                                              if args.wiki_on_mount or side else ""),
                "reads": "moobfs.mcp as each uid" if side else "ai-memory MCP as each user",
                "probe_period_ns": period, "probe_window_ns": window, "t0": t0,
                "t_end": t_end, "users": sc.UIDS, "agent_uids": list(schedules),
                "oracle": "policy (ai-memory's grants)",
                "oracle_policy_disagreements": sum(v[0] for v in kernel.values()),
                "kernel_vs_grants": {k: {"n": v[0], "first": v[1]} for k, v in kernel.items()},
                "inexpressible_events": writes.inexpressible, "probe_events": n_events,
                "setup_s": round(setup_s, 3), "sidecar": sidecar,
                "thread_errors": errors, "uname": " ".join(os.uname()),
                "python": sys.version.split()[0]}
    with open(os.path.join(args.out, "run.json"), "w") as f:
        json.dump(run_info, f, indent=1, sort_keys=True)
    print(json.dumps({"out": args.out, "mutations": len(muts),
                      "requests": sum(len(v) for v in schedules.values()),
                      "probe_events": n_events, "inexpressible": writes.inexpressible,
                      "kernel_vs_grants": {k: v[0] for k, v in kernel.items()},
                      "setup_s": round(setup_s, 1), "thread_errors": errors}))
    if errors:
        raise SystemExit("aimemory_run: a thread failed; the run is not valid")
    return run_info


def sidecar_lag(run_dir):
    """The sidecar's lag after each mutation that it mirrors, from the mutation's return (tr)
    to the sidecar's next action on it: a page event for create and update, a grants event on
    the project for revoke_member and grant_member. Returns {kind: [ms]} and the unmatched."""
    def lines(name):
        with open(os.path.join(run_dir, name)) as f:
            return [json.loads(x) for x in f]
    side = lines("sidecar.jsonl")
    pages, grants = {}, {}
    for r in side:
        if r["what"] == "page":
            key = os.path.basename(r["path"])[:-len(".md")]
            pages.setdefault(sc.path_of(r["project"], key), []).append(r["mono"])
        elif r["what"] == "grants":
            grants.setdefault(r["project"], []).append(r["mono"])
    out, unmatched = {}, []
    for m in lines("mutations.jsonl"):
        ev = m["op"]["event"]
        if m["err"] or ev["ev"] not in ("create", "update", "revoke_member", "grant_member"):
            continue
        times = pages.get(ev["path"], []) if "path" in ev else grants.get(ev["space"], [])
        later = [t for t in times if t >= m["ts"]]
        if not later:
            unmatched.append(m["k"])
            continue
        out.setdefault(ev["ev"], []).append(round((min(later) - m["tr"]) / 1e6, 3))
    return out, unmatched


def print_plan(args):
    mems, muts, schedules = memfw.plan(args)
    print(f"ai-memory series (ADR-0064 phase 3): series={args.series} scale={args.scale} "
          f"seed={args.seed}; {len(mems)} memories, workspace {ab.WORKSPACE}")
    for space in sc.SPACES:
        g = ab.grants(space, args.series)
        print(f"  project {space:5} creator {sc.name_of(sc.curator(space))}; " +
              ("open, every user" if ab.is_open(space) else "grants " +
               ", ".join(f"{sc.name_of(u)}:{lv}" for u, lv in sorted(g.items()))))
    kinds = {}
    for _, ev in muts:
        kinds[ev["ev"]] = kinds.get(ev["ev"], 0) + 1
    n_item = sum(1 for _, ev in muts if ab.inexpressible(ev))
    print(f"  mutations: {len(muts)}: " + ", ".join(f"{k}={v}" for k, v in sorted(kinds.items()))
          + f"; {n_item} have no realization in ai-memory (no permission per page)")
    print(f"  agents: {len(schedules)}, {sum(len(v) for v in schedules.values())} requests")
    p = next(iter(sorted(mems)))
    print(f"  e.g. {p} -> page {ab.page_of(p)}: {ab.page_entry(p, mems[p]['value'])}")
    print("  nothing written (--dry-run)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run"):
        s = sub.add_parser(name)
        s.add_argument("--series", default="contract", choices=sc.SERIES)
        s.add_argument("--scale", default="S1", choices=sorted(sc.SCALES))
        s.add_argument("--seed", type=int, default=1)
        s.add_argument("--agents", type=int, default=8)
        s.add_argument("--rate", type=float, default=5.0)
        s.add_argument("--mut-rate", type=float, default=1.0)
        s.add_argument("--duration", type=float, default=60.0)
        if name == "plan":
            s.add_argument("--dry-run", action="store_true")
            continue
        s.add_argument("--backend", required=True, choices=["app", "moobfs"])
        s.add_argument("--data-dir", required=True)
        s.add_argument("--cli", required=True, help="ai-memory's CLI as the server's user")
        s.add_argument("--wiki-on-mount", action="store_true",
                       help="label an app run whose wiki is on MoobFS (option A)")
        s.add_argument("--lower", help="the mount's lower directory (option C)")
        s.add_argument("--poll-ms", type=float, default=50.0)
        s.add_argument("--grant-source", choices=["listing", "audit"], default="listing",
                       help="the sidecar reads every grant each poll, or only what the audit "
                       "log says changed (journal 0409)")
        s.add_argument("--settle-s", type=float, default=2.0)
        s.add_argument("--probe-period-ms", type=float, default=10.0)
        s.add_argument("--probe-window-s", type=float, default=2.0)
        s.add_argument("out")
    lg = sub.add_parser("lag", help="the sidecar's lag after each mirrored mutation (option C)")
    lg.add_argument("runs", nargs="+")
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
    elif args.cmd == "lag":
        for r in args.runs:
            lag, unmatched = sidecar_lag(r)
            print(json.dumps({"run": r, "unmatched": unmatched, "lag_ms": {
                k: {"n": len(v), "median": sorted(v)[len(v) // 2], "max": max(v)}
                for k, v in sorted(lag.items())}}))
    else:
        memfw.repolicy(args.run, args.out)


if __name__ == "__main__":
    main()
