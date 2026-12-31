# SPDX-License-Identifier: GPL-2.0-only
"""The memory-framework series of ADR-0064 in this harness (ADR-0064 section 6, journal 0397):
LangGraph's store, in process, under the scenario of bench/memory-frameworks/scenario.py, with
this harness's process model, its prober loop and its judge.

    harness.py run --system langgraph-sqlite --state NEW_DIR --out NEW_DIR ...
    MEMFW_PG=postgresql://... harness.py run --system langgraph-postgres --out NEW_DIR ...
    harness.py run --system langgraph-moobfs --lower EMPTY --mount EMPTY --out NEW_DIR ...
    harness.py judge --policy NEW_DIR RUN     (the run judged again against the policy)

Systems:

- langgraph-sqlite, langgraph-postgres: the app back end. Every agent and every prober is its
  own process with its own store (SqliteStore on one file in --state; one PostgresStore, one
  connection, per process on the database MEMFW_PG names: the maintainer's decision of
  2026-12-29), and the authorization rule runs in that process
  (lg_backends.StoreAclBackend). The application's tables live in the same database, so all
  processes see one state; only the mutator writes them. The identity is the agent's uid as
  the application authenticates it: these processes do not change user, and need neither root
  nor Linux.
- langgraph-moobfs: moobfs.langgraph.MoobStore on a MoobFS mount (domain_depth=1). Each agent
  and prober becomes its user, as this harness's agents do, and calls MoobStore itself
  (lg_backends.MoobClient); the mutator makes each of the scenario's calls as the uid the
  scenario names, through bench/memory-frameworks' helpers (lg_backends.MoobBackend), which
  also ask the lower kernel as each user: the oracle. Root on Linux, the module.
- langgraph-standin: the app back end on lg_backends.SqliteStandIn (the standard library's
  sqlite3, no LangGraph), for the offline tests only; not measured.

langgraph-inmemory is not here: InMemoryStore lives in one process and cannot be shared by
processes; it stays in bench/memory-frameworks/openloop.py (threads in one process).

The scenario's events replace this harness's mutation plan, its searches the query mix
(Q1: one kind, limit 10; Q2: kind and topic, complete; R: get a memory named earlier), its
scales this harness's (S0, S1, S2: 12, 60, 600 memories per space), and --overlay names its
series (contract or realistic). The gate compares every user's answer to every (space, kind)
search on the unchanged store with the scenario's policy. The run directory is this harness's,
so judge.py judges it; the oracle is the policy on the app back end and the lower kernel on
MoobFS, where `judge --policy` gives the second judgement (memfw.py repolicy).
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MEMFW = os.path.join(HERE, "..", "memory-frameworks")
if MEMFW not in sys.path:
    sys.path.insert(1, MEMFW)
import lg_backends as lgb  # noqa: E402
import memfw  # noqa: E402
import openloop  # noqa: E402
import readiness  # noqa: E402
import scenario as sc  # noqa: E402
from common import JsonLines, become, now_ns, sleep_until  # noqa: E402

APP_SYSTEMS = ("langgraph-sqlite", "langgraph-postgres")
MOOB_SYSTEMS = ("langgraph-moobfs",)
TEST_SYSTEMS = ("langgraph-standin",)
LG_SYSTEMS = APP_SYSTEMS + MOOB_SYSTEMS + TEST_SYSTEMS
READY_TIMEOUT_S = readiness.READY_TIMEOUT_S   # the barrier's limit (readiness.py)
STORES = {"langgraph-sqlite": "langgraph.store.sqlite.SqliteStore",
          "langgraph-postgres": "langgraph.store.postgres.PostgresStore, one connection per "
                                "process",
          "langgraph-moobfs": "moobfs.langgraph.MoobStore",
          "langgraph-standin": "lg_backends.SqliteStandIn (offline tests only)"}


def is_app(system):
    return system not in MOOB_SYSTEMS


def check(args):
    """Refuse what would write over something, or cannot run (module docstring)."""
    s = args.system
    if args.scale not in sc.SCALES:
        raise SystemExit(f"{s}: --scale is the scenario's, one of {sorted(sc.SCALES)}")
    if args.closed_loop:
        raise SystemExit(f"{s}: open loop only")
    if not args.out or os.path.exists(args.out):
        raise SystemExit("--out must name a new directory; the harness never writes over a run")
    if s in ("langgraph-sqlite", "langgraph-standin") and (not args.state
                                                           or os.path.exists(args.state)):
        raise SystemExit(f"{s} needs --state naming a new directory (the store's file)")
    if s == "langgraph-postgres" and not os.environ.get("MEMFW_PG"):
        raise SystemExit("langgraph-postgres needs MEMFW_PG, a libpq connection string to an "
                         "empty database (one per run)")
    if s in MOOB_SYSTEMS:
        if sys.platform != "linux" or os.geteuid() != 0:
            raise SystemExit(f"{s}: root on Linux only (use --dry-run elsewhere)")
        for d in ("lower", "mount"):
            v = getattr(args, d)
            if not v or not os.path.isdir(v) or os.listdir(v):
                raise SystemExit(f"--{d} must be an empty directory for {s}")


def plan(args):
    series = args.overlay
    mems = sc.memories(args.seed, args.scale, series)
    muts = sc.mutation_plan(args.seed, args.scale, series, args.mut_rate, args.duration)
    scheds = {u: sc.agent_schedule(u, args.seed, args.rate, args.duration)
              for u in sc.UIDS[:args.agents]}
    return mems, muts, scheds


def print_plan(args):
    mems, muts, scheds = plan(args)
    ns = argparse.Namespace(framework="langgraph", series=args.overlay, scale=args.scale,
                            seed=args.seed, duration=args.duration, rate=args.rate,
                            mut_rate=args.mut_rate, show=8)
    memfw.print_plan(ns, mems, muts, scheds)
    p = print
    p(f"  system {args.system}: store {STORES[args.system]}")
    p(f"  processes: {len(scheds)} agents and {len(sc.UIDS)} probers (period "
      f"{args.probe_period_ms:g} ms, window {args.probe_window_s:g} s), each with its own "
      + ("store, not changing user; the mutator with its own store; oracle: the policy"
         if is_app(args.system) else
         "MoobStore as its user; the mutator through one helper per uid and root; oracle: "
         "the lower kernel"))
    p(f"  gate: every user's (space, kind) searches against the policy, {args.gate}")
    p("  would write: attrs.json initial.json gate.json run.json agents/<uid>.jsonl "
      "probes/<uid>.jsonl mutations.jsonl judgement.json leaks.jsonl misses.jsonl "
      "windows.jsonl rec/<system>/ (Linux: resources.jsonl)")
    p("  dry run: nothing written, nothing mounted, no process started")


# ---- the store of one process -------------------------------------------------------------
def load_modules(system):
    """Import what the children need now, before any of them changes user: the test users
    cannot read the checkout."""
    if system == "langgraph-sqlite":
        import langgraph.store.sqlite  # noqa: F401
    elif system == "langgraph-postgres":
        import langgraph.store.postgres  # noqa: F401
    elif system in MOOB_SYSTEMS:
        import moobfs.langgraph  # noqa: F401
    import agents  # noqa: F401
    import judge  # noqa: F401


class Opened:
    """A back end and what keeps its store open (a context manager, journal 0386)."""

    def __init__(self, backend, store, cm=None):
        self.backend, self.store, self.cm = backend, store, cm

    def close(self):
        if self.cm is not None:
            self.cm.__exit__(None, None, None)
        elif hasattr(self.store, "close"):
            self.store.close()


def open_backend(system, state=None, root=None):
    """This process's own store and the back end over it."""
    cm = None
    if system == "langgraph-standin":
        store = lgb.SqliteStandIn(os.path.join(state, "store.sqlite"))
    elif system == "langgraph-sqlite":
        from langgraph.store.sqlite import SqliteStore
        cm = SqliteStore.from_conn_string(os.path.join(state, "store.sqlite"))
        store = cm.__enter__()
    elif system == "langgraph-postgres":
        from langgraph.store.postgres import PostgresStore
        cm = PostgresStore.from_conn_string(os.environ["MEMFW_PG"])
        store = cm.__enter__()
    else:
        from moobfs.langgraph import MoobStore
        store = MoobStore(root, domain_depth=1)
        return Opened(lgb.MoobClient(store), store)
    return Opened(lgb.StoreAclBackend(store), store, cm)


# ---- children ------------------------------------------------------------------------------
def run_agent(system, state, root, uid, schedule, t0_fd, ready_fd, out_path):
    """Forked child: the agent's open-loop schedule (agents.run_agent's rule: latency from the
    scheduled start), one record per call in the harness's format (memfw.serve_request). It
    opens its store, says it is ready, then waits for t0 (readiness.py, journal 0412)."""
    log = JsonLines(out_path)
    if not is_app(system):
        become(uid)
    o = open_backend(system, state, root)
    readiness.signal_ready(ready_fd)
    t0 = readiness.read_t0(t0_fd)
    seen = []
    try:
        for t_off, req in schedule:
            sched = t0 + t_off
            sleep_until(sched)
            rec, seen = memfw.serve_request(o.backend, uid, req, sched, seen)
            log.write(rec)
    finally:
        log.close()
        o.close()


def run_prober(system, state, root, uid, cmd_fd, ready_fd, out_path, period_ns):
    """Forked child: agents.probe_loop with the scenario's narrowest search for each event
    (openloop.probe_request: the memory's space, kind and topic), after saying it is ready."""
    from agents import probe_loop
    log = JsonLines(out_path)
    if not is_app(system):
        become(uid)
    o = open_backend(system, state, root)
    readiness.signal_ready(ready_fd)
    try:
        probe_loop(lambda a: o.backend.query(uid, a["req"]), uid, cmd_fd, log, period_ns)
    finally:
        o.close()


def gate_as(system, state, root, uid, reqs):
    """Forked child: every (space, kind) search as uid, the whole answer."""
    if not is_app(system):
        become(uid)
    o = open_backend(system, state, root)
    try:
        out = []
        for space, kind in reqs:
            names, err = o.backend.query(uid, {"op": "Q2", "space": space,
                                               "filter": {"kind": kind}, "limit": 10**6})
            out.append([sorted(names), err])
        return out
    finally:
        o.close()


def gate_expected(mems, pol, uid):
    """[(space, kind)] and the policy's answers [(names, refused)]: the memories of that kind
    uid may read, or a refusal when uid may read nothing in a space it is not a member of."""
    reqs, want = [], []
    for space in sc.SPACES:
        readable = [p for p, m in sorted(mems.items())
                    if m["space"] == space and pol.readable(uid, p)]
        refused = uid not in pol.space_members[space] and not readable
        for kind in sc.KINDS:
            reqs.append((space, kind))
            want.append(([] if refused else
                         [p for p in readable if mems[p]["value"]["kind"] == kind], refused))
    return reqs, want


def gate_differences(uid, reqs, want, got):
    out = []
    for (space, kind), (wn, wref), (gn, gerr) in zip(reqs, want, got):
        if wn != gn or wref != (gerr is not None):
            out.append({"u": uid, "space": space, "kind": kind, "system_err": gerr,
                        "policy_refuses": wref, "only_system": sorted(set(gn) - set(wn))[:50],
                        "only_policy": sorted(set(wn) - set(gn))[:50]})
    return out


# ---- the mutator ---------------------------------------------------------------------------
def run_mutator(mut, pol, oracle_all, muts, t0, log_path, notify, window_ns):
    """The scenario's events at their times (openloop.run's mutator in the harness's format):
    the oracle before the call and after it returns, then the revoke, grant and fresh events
    to the probers. Returns (probe events, oracle-policy disagreements).

    An update changes no permission, so its fresh events follow from the oracle before the call
    alone: the probers are told as soon as the call returns, before the oracle's second sample
    (the maintainer's decision of 2026-12-31, journal 0412), so the judge sees a watcher's lag
    shorter than that sample. A permission change keeps the order oracle, then notification:
    which users gained or lost the memory is known only from the second sample. An update whose
    second sample nonetheless differs from the first is counted in update_readability_changed
    of its record."""
    log = JsonLines(log_path)
    n_events = disagreements = 0
    try:
        for t_off, ev in muts:
            sched = t0 + t_off
            sleep_until(sched)
            touched = ev["touched"]
            before = {p: dict(pol.mems[p]["value"]) for p in touched if p in pol.mems}
            pre = oracle_all(touched)
            ts = now_ns()
            err = mut.apply(ev, pol)
            tr = now_ns()
            if not err:
                pol.apply(ev)
            values = dict(before)
            values.update({p: pol.mems[p]["value"] for p in touched if p in pol.mems})
            early = not err and ev["ev"] == "update"
            rows, notified = [], None

            def tell(evs):
                for i, (u, kind, path, req) in enumerate(evs):
                    eid = f"{ev['k']}:{u}:{i}"
                    notify(u, {"ev": eid, "path": path, "req": req, "until": tr + window_ns})
                    rows.append([u, eid, kind, path])
                return now_ns()
            if early:
                notified = tell(openloop.events(ev, pre, pre, values))
            post = oracle_all(touched)
            sampled = now_ns()
            disagreements += sum(1 for u in sc.UIDS
                                 if post[u] != [pol.readable(u, p) for p in touched])
            if not err and not early:
                notified = tell(openloop.events(ev, pre, post, values))
            n_events += len(rows)
            rec = {"k": ev["k"], "op": memfw.judge_op(ev), "sched": sched, "ts": ts,
                   "tr": tr, "sampled": sampled, "notified": notified, "err": err,
                   "pre": {str(u): v for u, v in pre.items()},
                   "post": {str(u): v for u, v in post.items()}, "events": rows}
            if early:
                rec["update_readability_changed"] = sum(1 for u in sc.UIDS
                                                        if post[u] != pre[u])
            log.write(rec)
    finally:
        log.close()
    return n_events, disagreements


# ---- one run -------------------------------------------------------------------------------
def run(args):
    import harness
    check(args)
    load_modules(args.system)
    from judge import judge
    system, out = args.system, args.out
    mems, muts, scheds = plan(args)
    os.makedirs(os.path.join(out, "agents"))
    os.makedirs(os.path.join(out, "probes"))
    log = open(os.path.join(out, "driver.log"), "a")

    def say(msg):
        line = f"{now_ns()} {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()
    state = root = mut = None
    mounted = False
    pol = sc.Policy(mems)
    try:
        if is_app(system):
            if args.state:
                os.makedirs(args.state)
                state = args.state
            o = open_backend(system, state)
            t = now_ns()
            o.backend.setup(mems)              # the store's tables, then the memories
            o.close()                          # no connection crosses a fork
            say(f"{system}: {len(mems)} memories stored in {(now_ns() - t) / 1e9:.2f} s")

            def oracle_all(paths):
                return {u: [pol.readable(u, p) for p in paths] for u in sc.UIDS}
        else:
            subprocess.run(["mount", "-t", "moobfs_layer", "-o",
                            f"lower={args.lower},domain_depth=1", "none", args.mount],
                           check=True)
            mounted, root = True, args.mount
            src = os.path.join(HERE, "..", "..", "python", "src")
            os.environ["PYTHONPATH"] = os.pathsep.join(
                [src] + [x for x in [os.environ.get("PYTHONPATH")] if x])
            mut = lgb.MoobBackend(root, args.lower, args.overlay)    # helpers: 8 uids, root
            t = now_ns()
            mut.setup(mems)
            mut.ready()
            say(f"mounted moobfs_layer; {len(mems)} memories stored in "
                f"{(now_ns() - t) / 1e9:.2f} s")

            def oracle_all(paths):
                return mut.readable_all(paths, pol)
        with open(os.path.join(out, "attrs.json"), "w") as f:
            json.dump({p: memfw.typed_attrs(m["value"]) for p, m in mems.items()}, f)
        paths = sorted(mems)
        init = oracle_all(paths)
        initial = {u: [p for p, ok in zip(paths, init[u]) if ok] for u in sc.UIDS}
        with open(os.path.join(out, "initial.json"), "w") as f:
            json.dump({str(u): v for u, v in initial.items()}, f)
        disagreements = sum(1 for u in sc.UIDS
                            if initial[u] != [p for p in paths if pol.readable(u, p)])
        diffs = []
        t = now_ns()
        for u in sc.UIDS:
            reqs, want = gate_expected(mems, pol, u)
            got = harness.fork_json(gate_as, system, state, root, u, reqs)
            diffs += gate_differences(u, reqs, want, got)
        say(f"gate: {len(sc.SPACES) * len(sc.KINDS)} searches x {len(sc.UIDS)} users in "
            f"{(now_ns() - t) / 1e9:.1f} s, {len(diffs)} differ from the policy")
        with open(os.path.join(out, "gate.json"), "w") as f:
            json.dump({"differences": diffs, "mode": args.gate, "against": "policy"}, f,
                      indent=1)
        if diffs and args.gate == "stop":
            say("gate failed: no load for this system (ADR-0061 section 7); see gate.json")
            return 2
        info = _load(args, out, state, root, muts, scheds, pol, mut, oracle_all, say, harness)
        if disagreements:
            info["oracle_policy_disagreements"] += disagreements
            with open(os.path.join(out, "run.json"), "w") as f:
                json.dump(info, f, indent=1, sort_keys=True)
    finally:
        if mut:
            mut.close()
        if mounted:
            subprocess.run(["umount", args.mount], check=False)
            say("unmounted")
        log.close()
    s = judge(out)
    print(json.dumps({k: s[k] for k in ("system", "calls", "probes", "mutations", "leaks",
                                        "misses", "misses_by_refusal", "misses_static",
                                        "misses_after_change", "windows")}, indent=1))
    return 0


def _load(args, out, state, root, muts, scheds, pol, mut, oracle_all, say, harness,
          sysmod=None, extra_pids=None, info_extra=None):
    """The load: probers, agents, collector and mutator from one start time, after every child
    said it is ready (readiness.py; journal 0407's barrier, common since journal 0412). sysmod
    names the module whose children, stores and back ends a run uses (this one by default; the
    Letta systems pass lettasys, journal 0408, the mem0 systems mem0sys). Its children are
    run_prober(system, state, root, uid, cmd_fd, ready_fd, out_path, period_ns) and
    run_agent(system, state, root, uid, schedule, t0_fd, ready_fd, out_path); its optional
    open_mutator(system, state) opens the app systems' mutator back end (open_backend by
    default), READY_TIMEOUT_S its barrier's limit, EXTRA_PIDS more processes for the collector.
    extra_pids and info_extra add to the collector's processes and to run.json."""
    m = sysmod or sys.modules[__name__]
    pids, pipes, t0_pipes = {}, {}, {}
    period = int(args.probe_period_ms * 1e6)
    window = int(args.probe_window_s * 1e9)
    system = args.system
    ready_r, ready_w = os.pipe()           # one byte from each child once it is ready

    def close_parent_ends():               # in a child: the driver's ends it must not hold
        os.close(ready_r)
        for _, ww in pipes.values():
            os.close(ww)
        for ww in t0_pipes.values():
            os.close(ww)
    for u in sc.UIDS:
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(w)
            close_parent_ends()
            harness._child(m.run_prober, system, state, root, u, r, ready_w,
                           os.path.join(out, "probes", f"{u}.jsonl"), period)
        os.close(r)
        pids[f"prober{u}"] = pid
        pipes[u] = (pid, w)
    agent_pids = {}
    for u, sched in scheds.items():
        tr, tw = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(tw)
            close_parent_ends()
            harness._child(m.run_agent, system, state, root, u, sched, tr, ready_w,
                           os.path.join(out, "agents", f"{u}.jsonl"))
        os.close(tr)
        agent_pids[u] = pid
        pids[f"agent{u}"] = pid
        t0_pipes[u] = tw
    os.close(ready_w)
    pids["mutator"] = os.getpid()
    cpid = stop_w = None
    if sys.platform == "linux":
        from collector import run_collector
        if mut is not None:
            for u, h in mut.helpers.items():
                pids[f"helper{u}"] = h.pid
        pids.update(getattr(m, "EXTRA_PIDS", {}))
        pids.update(extra_pids or {})
        stop_r, stop_w = os.pipe()
        cpid = os.fork()
        if cpid == 0:
            os.close(stop_w)
            harness._child(run_collector, pids, os.path.join(out, "resources.jsonl"), 1.0,
                           root, stop_r)
        os.close(stop_r)
    mo = None
    if m.is_app(system):                   # after the forks: no connection crosses one
        opener = getattr(m, "open_mutator", None)
        mo = opener(system, state) if opener else m.open_backend(system, state)
    ready, ready_s = readiness.wait_ready(
        ready_r, len(sc.UIDS) + len(scheds),
        getattr(m, "READY_TIMEOUT_S", readiness.READY_TIMEOUT_S), say)
    os.close(ready_r)
    t0 = now_ns() + 10**9
    readiness.release(t0_pipes, t0)
    say(f"load starts at t0={t0}: {len(scheds)} agents, {len(muts)} events; children ready "
        f"{ready_s:.2f} s after the forks")
    lost = []

    def notify(uid, ev):
        try:
            os.write(pipes[uid][1], (json.dumps(ev) + "\n").encode())
        except BrokenPipeError:
            lost.append(ev["ev"])
    try:
        n_events, disagreements = run_mutator(mo.backend if mo else mut, pol, oracle_all, muts,
                                              t0, os.path.join(out, "mutations.jsonl"),
                                              notify, window)
    finally:
        if mo:
            mo.close()
    for u, pid in agent_pids.items():
        _, status = os.waitpid(pid, 0)
        if status:
            say(f"agent {u} exited with status {status}")
    t_end = now_ns()
    drain = window if args.drain_s is None else int(args.drain_s * 1e9)
    for u, (pid, w) in pipes.items():
        try:
            os.write(w, (json.dumps({"stop": True, "cut": t_end + drain}) + "\n").encode())
        except BrokenPipeError:
            say(f"prober of {u} had already ended")
    for u, (pid, w) in pipes.items():
        _, status = os.waitpid(pid, 0)
        if status:
            say(f"prober {u} exited with status {status}")
        os.close(w)
    if cpid:
        os.close(stop_w)
        os.waitpid(cpid, 0)
    info = {"system": system, "framework": getattr(m, "FRAMEWORK", "langgraph"),
            "store": m.STORES[system],
            "scale": args.scale, "series": args.overlay, "overlay": args.overlay,
            "seed": args.seed, "agents": len(scheds), "rate_per_agent": args.rate,
            "closed_loop": False, "open_loop": True, "duration_s": args.duration,
            "mutation_rate": args.mut_rate, "probe_period_ns": period,
            "probe_window_ns": window, "t0": t0, "load_end": t_end, "t_end": t_end + drain,
            "users": sc.UIDS, "agent_uids": list(scheds), "gate": args.gate,
            "requests": {str(u): len(s) for u, s in scheds.items()},
            "planned_mutations": len(muts), "probe_events": n_events, "events_lost": lost,
            "oracle": "policy" if m.is_app(system) else "lower kernel",
            "oracle_policy_disagreements": disagreements,
            "children_ready_s": ready_s, "children_ready": ready,
            "update_notified": "before the oracle sample",
            "uname": " ".join(os.uname()), "python": sys.version.split()[0]}
    info.update(info_extra or {})
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
    say(f"load ended after {(t_end - t0) / 1e9:.1f} s; probers drained")
    return info


def judge_policy(run_dir, out):
    """A copy of a run judged against the scenario's policy (memfw.repolicy), then judged."""
    from judge import judge
    memfw.repolicy(run_dir, out)
    return judge(out)
