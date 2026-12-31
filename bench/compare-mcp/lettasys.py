# SPDX-License-Identifier: GPL-2.0-only
"""Letta Code's memory series of ADR-0064 in this harness (ADR-0064 section 6, journal 0408):
the scenario of bench/memory-frameworks/scenario.py as Letta Code memfs-v2 files
(letta_backends.py, read at letta-code v0.34.130, journal 0399), with this harness's process
model, prober loop, open-loop body (langgraphsys._load and run_mutator) and judge.

    harness.py run --system letta-plain  --lower EMPTY --out NEW_DIR ...
    harness.py run --system letta-moobfs --lower EMPTY --mount EMPTY --out NEW_DIR ...
    harness.py run --system letta-standin --state NEW_DIR --out NEW_DIR ...   (offline tests)
    harness.py judge --policy NEW_DIR RUN     (the run judged again against the policy)

Systems (root on Linux, except the stand-in):

- letta-plain: the tree on the lower (ext4), searched Letta's way: each agent's process lists
  <space>/notes/, opens and reads every file as its user, parses the front matter and keeps
  the matching descriptions, newest first (letta_select.search_dir).
- letta-moobfs: the same tree on a MoobFS mount (domain_depth=1); a search is one QUERY2 on
  the space's domain, never a walk. The adapter's attributes are kept by one letta_watch.py per
  writing user, each running as that user and updating only the files it may write (the
  maintainer's decision of 2026-12-30, journal 0399): no root process during the load.
- letta-standin: letta-plain's searches on a directory, permission by the policy in a shared
  snapshot (letta_backends.PolicySnapshot), no change of user; offline tests only.

Writes (--letta-write): inplace (default, the maintainer's decision of 2026-12-31: what Letta's
Write and Edit tools do, fs.writeFile, journal 0399) or rename (a measured variant: a new inode,
which on MoobFS has no attributes until a watcher sets them). Both keep the file's mode and ACL,
so permission stays the policy's.

Probes. Revocations and grants are probed with the narrowest search, every --probe-period-ms.
An update (a fresh event) is probed by reading only the changed memory's description, every
--fresh-period-ms (default 2): on MoobFS the adapter's attribute (getxattr through the mount),
elsewhere the file's front matter, as the agent's uid; the probe names the memory when that
description starts with the narrowest search's prefix. Each user's prober is a router that
hands each event to one of two probing processes (probes/<uid>.jsonl, probes/<uid>.attr.jsonl).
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
import langgraphsys as lgs  # noqa: E402
import letta_backends as lb  # noqa: E402
import letta_run  # noqa: E402
import letta_select as ls  # noqa: E402
import memfw  # noqa: E402
import readiness  # noqa: E402
import scenario as sc  # noqa: E402
from common import JsonLines, become, now_ns, sleep_until  # noqa: E402

LETTA_SYSTEMS = ("letta-plain", "letta-moobfs", "letta-standin")
FRAMEWORK = "letta"
STORES = {"letta-plain": "Letta Code memfs-v2 files on ext4, Letta's way (list, read, parse)",
          "letta-moobfs": "memfs-v2 files on MoobFS, letta_adapter attributes kept by one "
                          "letta_watch per writing user, QUERY2",
          "letta-standin": "memfs-v2 files, Letta's way, permission by a policy snapshot "
                           "(offline tests only)"}
WRITES = ("inplace", "rename")
EXTRA_PIDS = {}                       # the watchers, for the collector (langgraphsys._load)
_RUN = {"fresh_ns": 2 * 10**6, "updates": set()}   # set before the forks; children inherit it


def add_arguments(r):
    """The Letta systems' options of `harness.py run`."""
    r.add_argument("--fresh-period-ms", type=float, default=2.0,
                   help="letta-*: period of the freshness probe (one memory's description)")
    r.add_argument("--letta-write", choices=WRITES, default="inplace",
                   help="letta-*: how the mutator writes a memory file: inplace (default, as "
                   "Letta's tools write) or rename (a measured variant)")


def is_app(system):
    return False                      # the mutator is always a LettaBackend or the stand-in's


def tree_of(args):
    return {"letta-plain": args.lower, "letta-moobfs": args.mount,
            "letta-standin": os.path.join(args.state or "", "tree")}[args.system]


def check(args):
    s = args.system
    if args.scale not in sc.SCALES:
        raise SystemExit(f"{s}: --scale is the scenario's, one of {sorted(sc.SCALES)}")
    if args.closed_loop:
        raise SystemExit(f"{s}: open loop only")
    if not args.out or os.path.exists(args.out):
        raise SystemExit("--out must name a new directory; the harness never writes over a run")
    if s == "letta-standin":
        if not args.state or os.path.exists(args.state):
            raise SystemExit(f"{s} needs --state naming a new directory (the tree and policy)")
        return
    if sys.platform != "linux" or os.geteuid() != 0:
        raise SystemExit(f"{s}: root on Linux only (use --dry-run elsewhere)")
    for d in ("lower", "mount") if s == "letta-moobfs" else ("lower",):
        v = getattr(args, d)
        if not v or not os.path.isdir(v) or os.listdir(v):
            raise SystemExit(f"--{d} must be an empty directory for {s}")


def plan(args):
    return lb.convert(*lgs.plan(args))


def print_plan(args):
    ns = argparse.Namespace(framework="letta", series=args.overlay, scale=args.scale,
                            seed=args.seed, agents=args.agents, rate=args.rate,
                            mut_rate=args.mut_rate, duration=args.duration, show=8)
    letta_run.print_plan(ns)
    mems, muts, scheds = plan(args)
    p = print
    p(f"  system {args.system}: {STORES[args.system]}")
    p(f"  writes: {args.letta_write}; processes: {len(scheds)} agents and {len(sc.UIDS)} "
      f"probers, each its user; per user a search prober (period {args.probe_period_ms:g} ms) "
      f"and a freshness prober (one description, period {args.fresh_period_ms:g} ms); window "
      f"{args.probe_window_s:g} s; the mutator through one helper per uid and root")
    if args.system == "letta-moobfs":
        p(f"  watchers: one letta_watch.py per writing user, as that user: "
          f"{', '.join(str(u) for u in writers(mems, args.overlay))}")
    p(f"  gate: every user's (space, kind) searches against the policy, {args.gate}")
    p("  would write: attrs.json initial.json gate.json run.json agents/<uid>.jsonl "
      "probes/<uid>.jsonl probes/<uid>.attr.jsonl mutations.jsonl judgement.json "
      "leaks.jsonl misses.jsonl windows.jsonl rec/<system>/ (letta-moobfs: watchers/<uid>.jsonl;"
      " Linux: resources.jsonl)")
    p("  dry run: nothing written, nothing mounted, no process started")


def writers(mems, series):
    """The uids that write a memory file: every space's writers and every memory's owner."""
    out = set()
    for s in sc.SPACES:
        out |= set(sc.writers(s, series))
    return sorted(out | {m["owner"] for m in mems.values()})


# ---- the calls of one process ----------------------------------------------------------------
def open_client(system, state, root):
    if system == "letta-standin":
        return lb.LettaClient("plain", root,
                              lb.PolicySnapshot(os.path.join(state, "policy.json")))
    return lb.LettaClient("moobfs" if system == "letta-moobfs" else "plain", root)


def open_backend(system, state=None, root=None):
    """Only for the app systems of langgraphsys._load; the Letta systems have none."""
    raise NotImplementedError(system)


def _as_user(system, uid):
    if system != "letta-standin":
        become(uid)


def run_agent(system, state, root, uid, schedule, t0_fd, ready_fd, out_path):
    """Forked child: the agent's open-loop schedule, one record per call (memfw.serve_request),
    once it said it is ready and was sent t0 (readiness.py, journal 0412)."""
    log = JsonLines(out_path)
    _as_user(system, uid)
    c = open_client(system, state, root)
    readiness.signal_ready(ready_fd)
    t0 = readiness.read_t0(t0_fd)
    seen = []
    try:
        for t_off, req in schedule:
            sched = t0 + t_off
            sleep_until(sched)
            rec, seen = memfw.serve_request(c, uid, req, sched, seen)
            log.write(rec)
    finally:
        log.close()


def _probe_child(role, system, state, root, uid, fd, ready_fd, out_path, period_ns):
    from agents import probe_loop
    log = JsonLines(out_path)
    _as_user(system, uid)
    c = open_client(system, state, root)
    readiness.signal_ready(ready_fd)
    if role == "search":
        def ask(a):
            return c.query(uid, a["req"])
    else:
        def ask(a):
            d, err = c.description(uid, a["path"])
            hit = d is not None and d.startswith(lb.prefix_of(a["req"]["filter"]))
            return ([a["path"]] if hit else []), err
    probe_loop(ask, uid, fd, log, period_ns)


def route(msg, updates):
    """Which prober takes an event: the freshness prober for the events of an update."""
    return "attr" if msg["ev"].split(":", 1)[0] in updates else "search"


def run_prober(system, state, root, uid, cmd_fd, ready_fd, out_path, period_ns):
    """Forked child: the user's prober for langgraphsys._load. It forks a search prober and a
    freshness prober (both become uid) and hands each event line to one of them; a stop goes
    to both. It says it is ready once both are (readiness.py). Exits non-zero if either
    failed."""
    import harness
    pipes, kids = {}, []
    kr, kw = os.pipe()                    # one byte from each probing process once it is ready
    attr_path = out_path[:-len(".jsonl")] + ".attr.jsonl"
    for role, path, period in (("search", out_path, period_ns),
                               ("attr", attr_path, _RUN["fresh_ns"])):
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(w)
            os.close(cmd_fd)
            os.close(kr)
            os.close(ready_fd)
            for x in pipes.values():
                os.close(x)
            harness._child(_probe_child, role, system, state, root, uid, r, kw, path, period)
        os.close(r)
        pipes[role] = w
        kids.append(pid)
    os.close(kw)
    n, _ = readiness.wait_ready(kr, len(kids))
    os.close(kr)
    if n == len(kids):
        readiness.signal_ready(ready_fd)  # else the driver's limit reports this prober
    else:
        os.close(ready_fd)
    updates = _RUN["updates"]
    buf, stopped = b"", False
    try:
        while not stopped:                # the driver closes cmd_fd only after this exits
            chunk = os.read(cmd_fd, 1 << 16)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf and not stopped:
                line, buf = buf.split(b"\n", 1)
                msg = json.loads(line)
                stopped = bool(msg.get("stop"))
                for role in (pipes if stopped else (route(msg, updates),)):
                    os.write(pipes[role], line + b"\n")
    finally:
        for w in pipes.values():
            os.close(w)
        failed = [pid for pid in kids if os.waitpid(pid, 0)[1]]
    if failed:
        raise SystemExit(f"prober {uid}: {len(failed)} probing process(es) failed")


def gate_as(system, state, root, uid, reqs):
    """Forked child: every (space, kind) search as uid, the whole answer."""
    _as_user(system, uid)
    c = open_client(system, state, root)
    out = []
    for space, kind in reqs:
        names, err = c.query(uid, {"op": "Q2", "space": space, "filter": {"kind": kind},
                                   "limit": 10**6})
        out.append([sorted(names), err])
    return out


# ---- watchers --------------------------------------------------------------------------------
def start_watchers(root, out, uids, say):
    """One letta_watch.py per uid, each started as root and becoming its uid after its imports;
    returns {uid: Popen} once every one has finished its first scan."""
    os.makedirs(os.path.join(out, "watchers"))
    script = os.path.join(MEMFW, "letta_watch.py")
    procs = {u: subprocess.Popen([sys.executable, script, root, "--as-uid", str(u), "--log",
                                  os.path.join(out, "watchers", f"{u}.jsonl")],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
             for u in uids}
    ready = {}
    for u, p in procs.items():
        line = p.stdout.readline()
        r = json.loads(line) if line else {}
        if not r.get("ready") or r.get("uid") != u:
            raise SystemExit(f"letta_watch as {u}: {r or 'no answer'}")
        ready[u] = r
        EXTRA_PIDS[f"watcher{u}"] = p.pid
    say(f"watchers ready: {len(procs)} users, "
        f"{sum(r['synced'] for r in ready.values())} syncs, "
        f"{sum(r['skipped'] for r in ready.values())} skipped (not writable), "
        f"{sum(r['errors'] for r in ready.values())} errors, "
        f"slowest first scan {max(r['scan_ms'] for r in ready.values()):.0f} ms")
    return procs, ready


def stop_watchers(procs):
    final = {}
    for u, p in procs.items():
        if p.poll() is None:
            p.stdin.close()
            line = p.stdout.readline()
            final[u] = json.loads(line) if line else None
        p.wait()
    return final


# ---- one run ---------------------------------------------------------------------------------
def run(args):
    import harness
    check(args)
    import agents  # noqa: F401  (before any child changes user)
    import letta_helper  # noqa: F401
    from judge import judge
    system, out = args.system, args.out
    mems, muts, scheds = plan(args)
    _RUN["fresh_ns"] = int(args.fresh_period_ms * 1e6)
    _RUN["updates"] = {str(ev["k"]) for _, ev in muts if ev["ev"] == "update"}
    os.makedirs(os.path.join(out, "agents"))
    os.makedirs(os.path.join(out, "probes"))
    log = open(os.path.join(out, "driver.log"), "a")

    def say(msg):
        line = f"{now_ns()} {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()
    root, state = tree_of(args), args.state
    mut = None
    mounted = False
    watchers, ready = {}, {}
    pol = sc.Policy(mems)
    try:
        t = now_ns()
        if system == "letta-standin":
            os.makedirs(root)
            mut = lb.StandinMutator(root, os.path.join(state, "policy.json"), args.overlay,
                                    args.letta_write)
            mut.setup(mems)

            def oracle_all(paths):
                return {u: [pol.readable(u, p) for p in paths] for u in sc.UIDS}
        else:
            src = os.path.join(HERE, "..", "..", "python", "src")
            os.environ["PYTHONPATH"] = os.pathsep.join(
                [src] + [x for x in [os.environ.get("PYTHONPATH")] if x])
            if system == "letta-moobfs":
                subprocess.run(["mount", "-t", "moobfs_layer", "-o",
                                f"lower={args.lower},domain_depth=1", "none", args.mount],
                               check=True)
                mounted = True
            kind = "moobfs" if system == "letta-moobfs" else "plain"
            mut = lb.LettaBackend(kind, root, args.lower, args.overlay, write=args.letta_write)
            mut.setup(mems)
            mut.ready()

            def oracle_all(paths):
                return mut.readable_all(paths, pol)
        say(f"{system}: {len(mems)} memories written in {(now_ns() - t) / 1e9:.2f} s"
            + (" (mounted moobfs_layer)" if mounted else ""))
        if system == "letta-moobfs":
            watchers, ready = start_watchers(root, out, writers(mems, args.overlay), say)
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
            reqs, want = lgs.gate_expected(mems, pol, u)
            got = harness.fork_json(gate_as, system, state, root, u, reqs)
            diffs += lgs.gate_differences(u, reqs, want, got)
        say(f"gate: {len(sc.SPACES) * len(sc.KINDS)} searches x {len(sc.UIDS)} users in "
            f"{(now_ns() - t) / 1e9:.1f} s, {len(diffs)} differ from the policy")
        with open(os.path.join(out, "gate.json"), "w") as f:
            json.dump({"differences": diffs, "mode": args.gate, "against": "policy"}, f,
                      indent=1)
        if diffs and args.gate == "stop":
            say("gate failed: no load for this system (ADR-0061 section 7); see gate.json")
            return 2
        info = lgs._load(args, out, state, root, muts, scheds, pol, mut, oracle_all, say,
                         harness, sysmod=sys.modules[__name__])
        final = stop_watchers(watchers)
        info["oracle_policy_disagreements"] += disagreements
        info.update({
            "letta_code": {k: ls.PIN[k] for k in ("release", "commit", "npm_integrity")},
            "letta_write": args.letta_write, "fresh_probe_period_ns": _RUN["fresh_ns"],
            "fresh_probe": "the memory's description: " + (
                "getxattr user.moob.description through the mount" if system == "letta-moobfs"
                else "the file's front matter"),
            "watchers": {"per_user": True, "initial": {str(u): r for u, r in ready.items()},
                         "final": {str(u): r for u, r in final.items()}} if watchers else None})
        if system == "letta-standin":
            info["oracle"] = "policy (stand-in)"
        with open(os.path.join(out, "run.json"), "w") as f:
            json.dump(info, f, indent=1, sort_keys=True)
    finally:
        for p in watchers.values():
            if p.poll() is None:
                p.kill()
                p.wait()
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


def is_letta_run(run_dir):
    try:
        with open(os.path.join(run_dir, "run.json")) as f:
            return json.load(f).get("system", "") in LETTA_SYSTEMS
    except (OSError, ValueError):
        return False


def judge_policy(run_dir, out):
    """A copy of a run judged against the scenario's policy (letta_run.repolicy), then judged."""
    from judge import judge
    letta_run.repolicy(run_dir, out)
    return judge(out)
