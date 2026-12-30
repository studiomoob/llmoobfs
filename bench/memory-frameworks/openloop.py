# SPDX-License-Identifier: GPL-2.0-only
"""The open-loop, concurrent run of the memory-framework series (ADR-0064 phase 1, journal 0395):

    memfw.py run --open-loop [--backend app --store inmemory|sqlite|postgres | --backend moobfs]

Phase 0's run (memfw.run) was sequential: no request overlapped a mutation, so no window could
be measured. Here, as in ADR-0061's harness (bench/compare-mcp/agents.py and mutator.py):

- each agent follows its seeded Poisson schedule in its own thread, open loop: a request whose
  time has come starts at once, a late one as soon as the previous one ends, and its latency
  counts from the scheduled start;
- the mutator applies the plan at its times, asks the oracle about the touched memories before
  the call and after it returns, and tells the prober of each user about every memory whose
  readability changed for that user (revoke, grant), or whose value changed while it stayed
  readable (fresh);
- one prober per user repeats, every probe period until the probe window ends, the narrowest
  search that names the memory: its space, filtered on the memory's kind and topic.

The run directory is ADR-0061's format plus probes/u<uid>.jsonl, so judge.py measures the
revocation, grant and freshness windows as well.

The back ends run as ADR-0064 section 3 describes them:

- app: one application process, the agents' threads calling one store with the authorization
  function on every call (the deployment of a LangGraph server's @auth.on.store handler, here in
  process with the MIT library; the maintainer decided on 2026-12-29 not to run langgraph-api);
- moobfs: MoobStore on the mount, every call made by a helper process that runs as the agent's
  uid (helper.py). The agents, the probers and the mutator each have their own helpers, so that
  no two threads share one: 8 + 8 + 9 processes.

The driver's threads are the same for both; on moobfs they only pass JSON lines to the helpers.

Moving this loop into bench/compare-mcp/ (ADR-0064 section 6) waits for that harness's
pull request 279; the change it needs there is recorded in journal 0395.
"""
import json
import os
import queue
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memfw  # noqa: E402
import scenario as sc  # noqa: E402


def now_ns():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def sleep_until(t):
    d = t - now_ns()
    if d > 0:
        time.sleep(d / 1e9)


def probe_request(path, value):
    """The narrowest search that names a memory: its space, its kind and topic, no limit."""
    return {"op": "probe", "space": path.split("/", 1)[0],
            "filter": {"kind": value["kind"], "topic": value["topic"]}, "limit": 1000}


def events(ev, pre, post, values):
    """[(uid, kind, path, request)] for the probers: revoke (could read, cannot now), grant
    (could not, can now), fresh (could read before and after, and the value changed: an
    update). values maps each touched path to its value after the event, or before it when the
    event removed it."""
    out = []
    for u in sc.UIDS:
        for i, path in enumerate(ev["touched"]):
            a, b = pre[u][i], post[u][i]
            v = values.get(path)
            if v is None:
                continue
            if a and not b:
                out.append((u, "revoke", path, probe_request(path, v)))
            elif b and not a:
                out.append((u, "grant", path, probe_request(path, v)))
            elif a and b and ev["ev"] == "update":
                out.append((u, "fresh", path, probe_request(path, v)))
    return out


class Prober(threading.Thread):
    """One user's prober: events arrive on a queue; every period, each active event's search is
    repeated, and each probe is recorded as the judge reads it (ev, u, p, s, e, named, err)."""

    def __init__(self, backend, uid, path, period_ns):
        super().__init__(daemon=True)
        self.backend, self.uid, self.path, self.period = backend, uid, path, period_ns
        self.q = queue.Queue()
        self.error = None

    def run(self):
        active, stopping, cut = [], False, None
        try:
            with open(self.path, "w") as log:
                while True:
                    try:
                        msg = self.q.get(timeout=0 if active else 0.2)
                        if msg.get("stop"):
                            stopping, cut = True, msg.get("cut")
                        else:
                            active.append(msg)
                        while True:              # drain what else is waiting
                            msg = self.q.get_nowait()
                            if msg.get("stop"):
                                stopping, cut = True, msg.get("cut")
                            else:
                                active.append(msg)
                    except queue.Empty:
                        pass
                    if cut:
                        for a in active:
                            a["until"] = min(a["until"], cut)
                    t = now_ns()
                    active = [a for a in active if a["until"] > t]
                    if stopping and not active:
                        return
                    tick = now_ns()
                    for a in active:
                        s = now_ns()
                        names, err = self.backend.query(self.uid, a["req"])
                        log.write(json.dumps({"ev": a["ev"], "u": self.uid, "p": a["path"],
                                              "s": s, "e": now_ns(),
                                              "named": a["path"] in names, "err": err}) + "\n")
                    if active:
                        sleep_until(tick + self.period)
        except Exception as e:          # reported by the driver; the run is then invalid
            self.error = repr(e)


class Agent(threading.Thread):
    def __init__(self, backend, uid, schedule, t0, path):
        super().__init__(daemon=True)
        self.backend, self.uid, self.schedule, self.t0, self.path = \
            backend, uid, schedule, t0, path
        self.error = None

    def run(self):
        seen = []
        try:
            with open(self.path, "w") as log:
                for t_off, req in self.schedule:
                    sched = self.t0 + t_off
                    sleep_until(sched)
                    rec, seen = memfw.serve_request(self.backend, self.uid, req, sched, seen)
                    log.write(json.dumps(rec, sort_keys=True) + "\n")
        except Exception as e:
            self.error = repr(e)


def revoke_windows(run_dir):
    """The revocation windows of a run, counting a probe or an agent's search only when it ended
    before the horizon (the memory's next change or the probe window's end). Until journal 0397
    ADR-0061's judge.py kept every probe that started before the horizon, so a probe that
    overlapped the next change, a grant, could name the memory again and was counted as a
    window that reached the grant (journal 0395). The judge now leaves out what ends after the
    next change; this stays as a cross-check, stricter only at the probe window's end. Returns
    [(event, window in us)]."""
    from collections import defaultdict

    def lines(path):
        with open(path) as f:
            return [json.loads(x) for x in f]
    with open(os.path.join(run_dir, "run.json")) as f:
        run = json.load(f)
    muts = lines(os.path.join(run_dir, "mutations.jsonl"))
    probes, calls = defaultdict(list), defaultdict(list)
    for name in sorted(os.listdir(os.path.join(run_dir, "probes"))):
        for p in lines(os.path.join(run_dir, "probes", name)):
            probes[p["ev"]].append(p)
    for name in sorted(os.listdir(os.path.join(run_dir, "agents"))):
        for c in lines(os.path.join(run_dir, "agents", name)):
            if c["op"] in ("Q1", "Q2"):
                for p in c.get("names") or []:
                    calls[(c["u"], p)].append((c["start"], c["end"]))
    starts = defaultdict(list)
    for m in muts:
        for p in m["op"]["touched"]:
            starts[p].append(m["ts"])
    out = []
    for m in muts:
        t0 = m["tr"]
        for u, ev, kind, path in m["events"]:
            if kind != "revoke":
                continue
            horizon = min([t0 + run["probe_window_ns"], run["t_end"]] +
                          [t for t in starts[path] if t > t0])
            named = [p["s"] for p in probes[ev] if p["named"] and p["e"] < horizon]
            named += [s for s, e in calls[(u, path)] if t0 < s and e < horizon]
            out.append((ev, max([0] + [(s - t0) / 1000.0 for s in named])))
    return out


def backends(args, mems):
    """(agents' back end, probers' back end, mutator's back end). On app the three are one
    application; on moobfs each has its own helpers."""
    import lg_backends as be
    if args.backend == "app":
        app = be.AppBackend(memfw.make_store(args), mems)
        return app, app, app
    mut = be.MoobBackend(args.root, args.lower, args.series)
    mut.setup(mems)
    agents = be.MoobBackend(args.root, args.lower, args.series, uids=list(sc.UIDS))
    probers = be.MoobBackend(args.root, args.lower, args.series, uids=list(sc.UIDS))
    agents.ready()
    probers.ready()
    return agents, probers, mut


def run(args):
    mems, muts, schedules = memfw.plan(args)
    os.makedirs(os.path.join(args.out, "agents"))
    os.makedirs(os.path.join(args.out, "probes"))
    b_agents, b_probers, b_mut = backends(args, mems)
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
    probers = {u: Prober(b_probers, u, os.path.join(args.out, "probes", f"u{u}.jsonl"), period)
               for u in sc.UIDS}
    for p in probers.values():
        p.start()
    t0 = now_ns() + 200 * 10**6           # every thread started before the first request
    agents = [Agent(b_agents, u, sched, t0, os.path.join(args.out, "agents", f"u{u}.jsonl"))
              for u, sched in schedules.items()]
    for a in agents:
        a.start()
    n_events = 0
    with open(os.path.join(args.out, "mutations.jsonl"), "w") as mlog:
        for t_off, ev in muts:
            sched = t0 + t_off
            sleep_until(sched)
            touched = ev["touched"]
            before = {p: dict(pol.mems[p]["value"]) for p in touched if p in pol.mems}
            pre = b_mut.readable_all(touched, pol)
            ts = now_ns()
            err = b_mut.apply(ev, pol)
            tr = now_ns()
            if not err:
                pol.apply(ev)
            post = b_mut.readable_all(touched, pol)
            sampled = now_ns()
            disagreements += sum(1 for u in sc.UIDS
                                 if post[u] != [pol.readable(u, p) for p in touched])
            values = dict(before)
            values.update({p: pol.mems[p]["value"] for p in touched if p in pol.mems})
            evs = [] if err else events(ev, pre, post, values)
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
    t_end = now_ns()
    for p in probers.values():
        p.q.put({"stop": True, "cut": t_end})
    for p in probers.values():
        p.join()
    errors = {f"agent u{a.uid}": a.error for a in agents if a.error}
    errors.update({f"prober u{p.uid}": p.error for p in probers.values() if p.error})
    for b in {id(x): x for x in (b_agents, b_probers, b_mut)}.values():
        b.close()
    run_info = {"system": f"{args.framework}-{args.backend}", "scale": args.scale,
                "series": args.series, "seed": args.seed, "agents": len(agents),
                "rate_per_agent": args.rate, "mutation_rate": args.mut_rate,
                "duration_s": args.duration, "sequential": False, "open_loop": True,
                "store": args.store if args.backend == "app" else "moobfs.langgraph.MoobStore",
                "probe_period_ns": period, "probe_window_ns": window, "t0": t0,
                "t_end": t_end, "users": sc.UIDS, "agent_uids": list(schedules),
                "oracle": "policy" if args.backend == "app" else "lower kernel",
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
        raise SystemExit("openloop: a thread failed; the run is not valid")
    return run_info
