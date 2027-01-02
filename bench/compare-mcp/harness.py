# SPDX-License-Identifier: GPL-2.0-only
"""bench/compare-mcp: the use-driven comparison harness, phases 1 to 4 (ADR-0061 section 9,
journals 0379, 0388, 0389 and 0391). One repetition of one system at one scale, inside a
disposable guest, as root:

    python3 -I bench/compare-mcp/harness.py run \\
        --system floor|moobfs|sql-root|sql-user|fuse-kernel|fuse-user|qdrant \\
        --scale S1|S3|S6 --gen build/gen | --manifest FILE  --lower EMPTY_DIR [--mount DIR] \\
        [--state NEW_DIR] [--qdrant PATH] --out NEW_DIR \\
        [--agents 1|4|8] [--rate 20] [--duration 30] [--mut-rate 1] [--seed 1] \\
        [--probe-period-ms 1] [--probe-window-s 30] [--overlay contract|realistic] \\
        [--gate stop|report] [--e10fs PATH] [--fuse-channel rw|xattr] \\
        [--fuse-transport uring|dev] [--dry-run]
    python3 -I bench/compare-mcp/harness.py judge [--policy NEW_DIR] RUN_DIR

The memory-framework series of ADR-0064 runs here too (journal 0397): --system
langgraph-sqlite|langgraph-postgres|langgraph-moobfs, with the scenario of
bench/memory-frameworks in place of bench/gen's tree; see langgraphsys.py. The mem0 series too
(journal 0407): --system mem0-app|mem0-moobfs-post|mem0-moobfs-check|mem0-moobfs-pre, with --qdrant and
--state;
see mem0sys.py.
Letta Code's memory runs here too (journal 0408): --system letta-plain|letta-moobfs, the same
scenario as memfs-v2 files; see lettasys.py.
And ai-memory's (journal 0409): --system aimemory-own|aimemory-moobfs|aimemory-moobfs-inproc
--aim BINARY [--mcp-site DIR]; see aimemorysys.py.

--dry-run prints the whole plan (tree, overlay, schedules, mutations, processes, files) and
exits without writing anything; it runs on any machine, as any user. Without --dry-run the
harness refuses to run unless it is root on Linux, --out does not exist and --lower is an
empty directory: it never writes over a tree. For moobfs it mounts moobfs_layer
(lower=--lower, domain_depth=1) on --mount, which must be an empty directory, and unmounts it.
For sql-root and sql-user it starts the back end's daemons (sqlfollow.py) with their indexes in
--state, a new directory on another filesystem than the lower, after the tree is in place and
before the gate (their initial scan is not part of the load), and stops them after the load;
their counters (events, batches, overflows, rescans, scan time) go to backend.json.
For fuse-kernel and fuse-user it starts E10's opponent (--e10fs, built by bench/e10/build.sh)
on --mount, one root daemon or one daemon per user (fusesys.py), and stops it. Their results
are exploratory until E10's outside review of the opponent (ADR-0061 section 12.2).
For qdrant (phase 4, journal 0391) it starts the Qdrant server --qdrant on 127.0.0.1, the sync
agent and the broker (qdrantsys.py) with their state in --state, a new directory on another
filesystem than the lower, after the tree is in place and before the gate, and stops them after
the load; their counters go to backend.json.

Steps of a run: the manifest of bench/gen (seed, scale, profile 8) and the harness's `tags`;
the overlay (overlay.py) applied on --lower; the initial readable set of every user from the
oracle; the correctness gate (every user's answers to Q1-Q5 on the unchanged tree equal the
floor's, ADR-0061 section 7); then the load: one prober per user, the collector, the agents
(one process per user, open loop) and the mutator, all from one start time; then the judge.
Results are exploratory: one repetition, never a claimed difference (ADR-0061 section 7).
"""
import argparse
import json
import os
import subprocess
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# the project's Python library, for moobfs (python -I ignores PYTHONPATH)
sys.path.insert(1, os.path.join(HERE, "..", "..", "python", "src"))
from backends import FUSE_SYSTEMS, QDRANT_SYSTEMS, SQL_SYSTEMS  # noqa: E402
from langgraphsys import LG_SYSTEMS  # noqa: E402
from lettasys import LETTA_SYSTEMS, add_arguments as add_letta_arguments  # noqa: E402
from aimemorysys import AIM_SYSTEMS  # noqa: E402
from mem0sys import MEM0_SYSTEMS  # noqa: E402
from common import UIDS, now_ns, user_name  # noqa: E402
import overlay as ov  # noqa: E402
import workload as wl  # noqa: E402

SCALES = {"S1": 1000, "S3": 10000, "S6": 60000}
PROFILE = 8


def parse(argv):
    ap = argparse.ArgumentParser(prog="harness.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="one repetition of one system (or --dry-run)")
    r.add_argument("--system", choices=("floor", "moobfs") + SQL_SYSTEMS + FUSE_SYSTEMS
                   + QDRANT_SYSTEMS + LG_SYSTEMS + LETTA_SYSTEMS + AIM_SYSTEMS
                   + MEM0_SYSTEMS, required=True)
    r.add_argument("--scale", choices=sorted(set(SCALES) | {"S0", "S2"}), default="S1",
                   help="S1, S3, S6 (bench/gen's files); langgraph-*: the scenario's S0, S1, "
                   "S2 (12, 60, 600 memories per space)")
    src = r.add_mutually_exclusive_group()
    src.add_argument("--gen", help="bench/gen binary (built from bench/gen.c)")
    src.add_argument("--manifest", help="a manifest bench/gen already wrote")
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--agents", type=int, choices=(1, 4, 8), default=4)
    r.add_argument("--rate", type=float, default=20.0, help="requests per second per agent")
    r.add_argument("--closed-loop", action="store_true",
                   help="no schedule: each agent issues its next request at once (throughput)")
    r.add_argument("--duration", type=float, default=30.0, help="seconds of load")
    r.add_argument("--mut-rate", type=float, default=1.0, help="mutations per second (1 or 10)")
    r.add_argument("--probe-period-ms", type=float, default=1.0)
    r.add_argument("--probe-window-s", type=float, default=30.0)
    r.add_argument("--drain-s", type=float, default=None,
                   help="how long probers continue after the load (default: the window)")
    r.add_argument("--overlay", choices=ov.OVERLAYS, default="contract",
                   help="contract: the main series, every file admitted by the homogeneity "
                   "rule (default); realistic: the separate series of ADR-0061 section 2.1")
    r.add_argument("--gate", choices=("stop", "report"), default=None,
                   help="default: stop for the contract overlay, report for the realistic one")
    r.add_argument("--e10fs", help="bench/e10/e10fs, for fuse-kernel and fuse-user")
    r.add_argument("--fuse-channel", choices=("rw", "xattr"), default="rw",
                   help="E10's query channel: rw, two trips (E10's default), or xattr, one "
                   "fgetxattr with a two-trip fallback")
    r.add_argument("--fuse-transport", choices=("uring", "dev"), default="uring",
                   help="io_uring (E10's furing-kernel and fuser-uring) or /dev/fuse")
    r.add_argument("--lower")
    r.add_argument("--mount")
    r.add_argument("--state", help="sql-root, sql-user, qdrant: a new directory for the "
                   "back end's state (indexes, collection), on another filesystem than --lower")
    r.add_argument("--qdrant", help="qdrant, mem0-*: the Qdrant server's binary")
    r.add_argument("--aim", help="aimemory-*: ai-memory's binary (the pinned release)")
    r.add_argument("--aim-grant-source", choices=("listing", "audit"), default="listing",
                   help="aimemory-moobfs*: the sidecar reads every grant each poll (default, "
                   "journal 0398) or only what ai-memory's audit log says changed (journal 0409; "
                   "the default until measured runs show a gain)")
    r.add_argument("--mcp-site", help="aimemory-moobfs: a site-packages directory with "
                   "bench/memory-frameworks/requirements-mcp.txt installed")
    r.add_argument("--mem0-rank", metavar="CACHE",
                   help="mem0-*: the ranking option (journal 0407), models from CACHE")
    r.add_argument("--out")
    r.add_argument("--dry-run", action="store_true")
    add_letta_arguments(r)
    j = sub.add_parser("judge", help="judge a run directory offline")
    j.add_argument("--policy", metavar="NEW_DIR",
                   help="langgraph-*: copy the run to NEW_DIR with the scenario's policy as "
                   "the oracle (memfw.py repolicy) and judge the copy")
    j.add_argument("run_dir")
    return ap.parse_args(argv)


def manifest_lines(args):
    if args.manifest:
        with open(args.manifest) as f:
            return f.readlines()
    out = subprocess.run([args.gen, "--seed", str(args.seed), "--inodes", str(SCALES[args.scale]),
                          "--profile", str(PROFILE)], check=True, capture_output=True, text=True)
    return out.stdout.splitlines(keepends=True)


def build_plan(args, lines):
    entries = ov.parse_manifest(lines)
    if len(entries) != SCALES[args.scale]:
        raise SystemExit(f"manifest has {len(entries)} files; {args.scale} is "
                         f"{SCALES[args.scale]}")
    ov.add_tags(entries, args.seed)
    perms = ov.compute_overlay(args.overlay, entries, args.seed)
    uids = UIDS[:args.agents]
    scheds = {u: wl.agent_schedule(u, perms, args.seed, args.rate, args.duration) for u in uids}
    muts = wl.plan_mutations(entries, perms, args.seed, args.mut_rate, args.duration)
    return entries, perms, scheds, muts


def print_plan(args, entries, perms, scheds, muts):
    p = print
    p(f"compare-mcp plan (ADR-0061 phases 1-2): system={args.system} scale={args.scale} "
      f"({len(entries)} files) profile={PROFILE} seed={args.seed} overlay={args.overlay}")
    p(f"  load: {args.agents} agent(s), {'closed' if args.closed_loop else 'open'} loop, "
      f"{args.rate:g} requests/s each, {args.duration:g} s; mutations {args.mut_rate:g}/s")
    p(f"  probers: one per user ({len(UIDS)}), period {args.probe_period_ms:g} ms, window "
      f"{args.probe_window_s:g} s; gate: {args.gate}")
    if args.system == "fuse-kernel":
        p(f"  daemon: bench/e10/e10fs as root, --authz kernel --passthrough, "
          f"{args.fuse_transport}, allow_other, on the mount; channel {args.fuse_channel}; "
          "mutations through the mount; exploratory until E10's outside review")
    elif args.system == "fuse-user":
        p(f"  daemons: bench/e10/e10fs, one per user ({len(UIDS)}) as that user, --authz self, "
          f"{args.fuse_transport}, no passthrough, no allow_other, on <mount>/u1..u8; channel "
          f"{args.fuse_channel}; mutations on the lower (no daemon reaches every user's "
          "files); exploratory until E10's outside review")
    by_dom = {}
    for e in entries:
        by_dom[e.domain] = by_dom.get(e.domain, 0) + 1
    p("  tree (files per domain, file modes):")
    for d in sorted(by_dom):
        modes = {}
        acl = 0
        for e in entries:
            if e.domain == d:
                q = perms[e.path]
                modes[f"{q.mode:04o}"] = modes.get(f"{q.mode:04o}", 0) + 1
                acl += bool(q.acl)
        dp = perms[d]
        p(f"    {d}: {by_dom[d]} files, dir {dp.mode:04o} {dp.uid}:{dp.gid}, modes "
          f"{dict(sorted(modes.items()))}, ACL {acl}")
    special = [k for k, v in perms.items() if k.count("/") == 1 and v.mode in (0o711, 0o700)
               and k.startswith(ov.PUBLIC_MIXED)]
    if special:
        p(f"    special subdirectories of {ov.PUBLIC_MIXED}: "
          + ", ".join(f"{k} {perms[k].mode:04o} owner {perms[k].uid}" for k in sorted(special)))
    tags = sum(1 for e in entries if e.attrs["tags"][1].startswith("proj-"))
    p(f"    tags: proj-* on {tags} files, misc-* on {len(entries) - tags}")
    p("  agents:")
    for u, s in scheds.items():
        p(f"    {user_name(u)} (uid {u}): domains {wl.traversable(u, perms)}, {len(s)} requests "
          f"{wl.summary(s)}")
    p(f"  mutations: {len(muts)} {wl.summary(muts)}; first ones:")
    for t, m in muts[:8]:
        extra = {k: (f"{v:04o}" if k == "mode" else v) for k, v in m.items()
                 if k not in ("touched", "k", "op", "path", "attrs")}
        p(f"    t+{t / 1e9:6.2f} s  {m['op']:8} {m['path']} {extra} touches {len(m['touched'])}")
    if args.system == "sql-root":
        p("  back end: one root follower (fanotify, filesystem mark) and SQLite index, one "
          "broker (SO_PEERCRED; POSIX rule on the copied modes, owners and ACLs)")
    elif args.system == "sql-user":
        p(f"  back end: one inotify follower and SQLite index per user ({len(UIDS)}), each "
          "indexing what its user can list and read")
    elif args.system == "qdrant":
        p("  back end: Qdrant on 127.0.0.1 (one collection, one point per file and directory), "
          "a root sync agent (fanotify, filesystem mark), a broker (SO_PEERCRED; must: readers "
          "= the caller's uid)")
    p("  would write: manifest.txt overlay.tsv attrs.json initial.json gate.json run.json "
      "agents/<uid>.jsonl probes/<uid>.jsonl mutations.jsonl resources.jsonl judgement.json "
      "leaks.jsonl misses.jsonl windows.jsonl rec/<system>/w1.<uid>.rec"
      + (" backend.json" if args.system in SQL_SYSTEMS + QDRANT_SYSTEMS else ""))
    p("  dry run: nothing written, nothing mounted, no process started")


# ---- running -------------------------------------------------------------------------------
def fork_json(fn, *a):
    """fn(*a) in a forked child; its JSON result (the child may change its identity)."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        try:
            data = json.dumps({"ok": fn(*a)}).encode()
        except BaseException as err:  # noqa: BLE001 - reported to the parent
            data = json.dumps({"error": f"{type(err).__name__}: {err}"}).encode()
        while data:
            data = data[os.write(w, data):]
        os._exit(0)
    os.close(w)
    chunks = []
    while True:
        b = os.read(r, 1 << 20)
        if not b:
            break
        chunks.append(b)
    os.close(r)
    os.waitpid(pid, 0)
    got = json.loads(b"".join(chunks) or b'{"error": "no output"}')
    if "error" in got:
        raise RuntimeError(got["error"])
    return got["ok"]


def gate_requests(perms):
    """The gate's queries: Q1-Q5 in every domain, whole answers (no limit except Q3's 20)."""
    out = []
    for d in wl.DOMAINS:
        if d not in perms:
            continue
        out.append(("Q1", d, None, [["kind", "==", "s", "note"]], None, None))
        for a in range(4):
            out.append(("Q2", d, None, [["namespace", "==", "s", d], ["agent", "==", "s",
                                                                       f"a{a:02d}"]], None, None))
        out.append(("Q3", d, None, [["created", "exists", None, None]],
                    ["created", "time", True], 20))
        for sd in sorted(k for k in perms if k.startswith(d + "/") and k.count("/") == 1):
            out.append(("Q4", d, sd.split("/", 1)[1], [["tags", "prefix", "s", "proj-"]],
                        None, None))
        out.append(("Q5", d, None, [["kind", "==", "s", "note"]], None, 50))
    return out


def _gate_as(uid, system, root, lower, reqs):
    from backends import SYSTEMS, Floor
    from common import become
    become(uid)
    sut, ref = SYSTEMS[system](root), Floor(lower)
    diffs = []

    def answer(be, op, d, scope, terms, order, limit):
        try:
            if op == "Q5":
                names, cur = [], None
                while True:
                    got, cur = be.query(d, terms, None, limit, cur)
                    names += got
                    if cur is None:
                        return sorted(names), None
            got, _ = be.query(d, terms, order, limit, None, scope)
            return (got if order else sorted(got)), None
        except OSError as e:
            return [], e.errno
    for op, d, scope, terms, order, limit in reqs:
        a, ea = answer(sut, op, d, scope, terms, order, limit)
        b, eb = answer(ref, op, d, scope, terms, order, limit)
        if a != b or bool(ea) != bool(eb):
            diffs.append({"u": uid, "op": op, "dom": d, "scope": scope,
                          "system_err": ea, "floor_err": eb,
                          "only_system": sorted(set(a) - set(b))[:50],
                          "only_floor": sorted(set(b) - set(a))[:50],
                          "n_system": len(a), "n_floor": len(b)})
    return diffs


def run(args):
    if sys.platform != "linux" or os.geteuid() != 0:
        raise SystemExit("harness.py run: root on Linux only (use --dry-run elsewhere)")
    for need in ("lower", "out"):
        if not getattr(args, need):
            raise SystemExit(f"--{need} is required")
    if os.path.exists(args.out):
        raise SystemExit(f"{args.out} exists; the harness never writes over a run")
    if not os.path.isdir(args.lower) or os.listdir(args.lower):
        raise SystemExit(f"{args.lower} must be an empty directory")
    if args.system in SQL_SYSTEMS and (not args.state or os.path.exists(args.state)):
        raise SystemExit("--state must name a new directory for sql-root and sql-user")
    if args.system in QDRANT_SYSTEMS and (not args.state or os.path.exists(args.state)
                                          or not args.qdrant):
        raise SystemExit("qdrant needs --qdrant BINARY and --state naming a new directory")
    fuse = args.system in FUSE_SYSTEMS
    if (args.system == "moobfs" or fuse) and (not args.mount or not os.path.isdir(args.mount)
                                              or os.listdir(args.mount)):
        raise SystemExit(f"--mount must be an empty directory for {args.system}")
    if fuse and not (args.e10fs and os.access(args.e10fs, os.X_OK)):
        raise SystemExit("--e10fs must name the opponent's binary (bench/e10/build.sh)")
    # every module now, as root: the test users cannot read the checkout after the switch
    import agents, backends, collector, judge, mutator  # noqa: F401,E401
    if args.system in SQL_SYSTEMS:
        import sqlfollow  # noqa: F401
    if args.system in QDRANT_SYSTEMS:
        import qdrantsys  # noqa: F401
    import e10chan  # noqa: F401
    backends.FUSE["channel"] = args.fuse_channel
    lines = manifest_lines(args)
    entries, perms, scheds, muts = build_plan(args, lines)
    out = args.out
    os.makedirs(os.path.join(out, "agents"))
    os.makedirs(os.path.join(out, "probes"))
    with open(os.path.join(out, "manifest.txt"), "w") as f:
        f.writelines(lines)
    with open(os.path.join(out, "overlay.tsv"), "w") as f:
        f.writelines(ov.overlay_lines(perms, {e.path for e in entries}))
    with open(os.path.join(out, "attrs.json"), "w") as f:
        json.dump({e.path: {n: list(tv) for n, tv in e.attrs.items()} for e in entries}, f)
    log = open(os.path.join(out, "driver.log"), "a")

    def say(msg):
        line = f"{now_ns()} {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()
    say(f"materialize {len(entries)} files on the lower")
    t = now_ns()
    ov.materialize(entries, perms, args.lower)
    say(f"materialized in {(now_ns() - t) / 1e9:.1f} s")
    root = args.lower
    mounted = False
    daemon = None
    daemons = None
    fuse_info = {}
    try:
        if args.system in SQL_SYSTEMS:
            backends.configure(args.state)
            t = now_ns()
            daemon = sqlfollow.start(args.system, args.lower, args.state, say)
            say(f"{args.system} daemons ready in {(now_ns() - t) / 1e9:.2f} s: "
                + ", ".join(f"{k}={v}" for k, v in daemon.pids.items()))
        elif args.system in QDRANT_SYSTEMS:
            qdrantsys.configure(args.state)
            t = now_ns()
            daemon = qdrantsys.start(args.lower, args.state, args.qdrant, say)
            say(f"qdrant back end ready in {(now_ns() - t) / 1e9:.2f} s: "
                + ", ".join(f"{k}={v}" for k, v in daemon.pids.items()))
        if args.system == "moobfs":
            subprocess.run(["mount", "-t", "moobfs_layer", "-o",
                            f"lower={args.lower},domain_depth=1", "none", args.mount], check=True)
            mounted, root = True, args.mount
            say("mounted moobfs_layer")
        elif fuse:
            from fusesys import Daemons
            daemons = Daemons(args.system, args.e10fs, args.lower, args.mount,
                              os.path.join(out, "daemons"), UIDS, args.fuse_transport, say)
            t = now_ns()
            pids = daemons.start()
            root = args.mount
            fuse_info = daemons.describe()
            say(f"started {len(pids)} e10fs daemon(s) in {(now_ns() - t) / 1e9:.2f} s, "
                f"enable_uring={fuse_info['enable_uring']}: "
                + "; ".join(f"{n}: {' '.join(v['lines'])}" for n, v in fuse_info.items()
                            if isinstance(v, dict)))
        from mutator import Oracle, run_mutator
        oracle = Oracle(args.lower)
        initial = oracle.walk()
        with open(os.path.join(out, "initial.json"), "w") as f:
            json.dump({str(u): v for u, v in initial.items()}, f)
        say("initial readable files: " + ", ".join(f"{user_name(u)}={len(v)}"
                                                    for u, v in initial.items()))
        diffs = []
        if args.system != "floor":
            reqs = gate_requests(perms)
            t = now_ns()
            for u in UIDS:
                diffs += fork_json(_gate_as, u, args.system, root, args.lower, reqs)
            say(f"gate: {len(reqs)} queries x {len(UIDS)} users in "
                f"{(now_ns() - t) / 1e9:.1f} s, {len(diffs)} differ from the floor")
        with open(os.path.join(out, "gate.json"), "w") as f:
            json.dump({"differences": diffs, "mode": args.gate}, f, indent=1)
        if diffs and args.gate == "stop":
            say("gate failed: no load for this system (ADR-0061 section 7); see gate.json")
            oracle.close()
            return 2
        if daemons:
            fuse_info = daemons.describe()      # threads after the gate's first queries
        _load(args, out, root, entries, scheds, muts, oracle, run_mutator, say,
              daemon.pids if daemon else None, daemons, fuse_info)
        oracle.close()
    finally:
        if daemon:
            info = daemon.stop()
            with open(os.path.join(out, "backend.json"), "w") as f:
                json.dump(info, f, indent=1, sort_keys=True)
            say("daemons stopped: " + json.dumps(info["daemons"], sort_keys=True))
        if mounted:
            subprocess.run(["umount", args.mount], check=False)
            say("unmounted")
        if daemons:
            daemons.stop()
            say("e10fs daemons stopped")
        log.close()
    from judge import judge
    s = judge(out)
    print(json.dumps({k: s[k] for k in ("system", "calls", "probes", "mutations", "leaks",
                                        "misses", "misses_by_refusal", "misses_static",
                                        "misses_after_change", "windows")}, indent=1))
    return 0


def _child(fn, *a):
    """The body of a forked child: fn(*a), its traceback on stderr, never a return."""
    try:
        fn(*a)
        code = 0
    except BaseException:  # noqa: BLE001 - printed, then the child ends
        traceback.print_exc()
        code = 1
    finally:
        sys.stderr.flush()
    os._exit(code)


def _load(args, out, root, entries, scheds, muts, oracle, run_mutator, say, extra_pids=None,
          daemons=None, fuse_info=None):
    from agents import run_agent, run_prober
    from collector import run_collector
    pids, pipes = {}, {}
    period = int(args.probe_period_ms * 1e6)
    window = int(args.probe_window_s * 1e9)
    for u in UIDS:
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(w)
            for _, ww in pipes.values():
                os.close(ww)
            _child(run_prober, args.system, root, u, r,
                   os.path.join(out, "probes", f"{u}.jsonl"), period)
        os.close(r)
        pids[f"prober{u}"] = pid
        pipes[u] = (pid, w)
    t0 = now_ns() + 2 * 10**9
    agent_pids = {}
    for u, sched in scheds.items():
        pid = os.fork()
        if pid == 0:
            for _, ww in pipes.values():
                os.close(ww)
            _child(run_agent, args.system, root, u, sched, t0,
                   os.path.join(out, "agents", f"{u}.jsonl"), args.closed_loop)
        agent_pids[u] = pid
        pids[f"agent{u}"] = pid
    pids["mutator"] = os.getpid()
    pids.update(extra_pids or {})
    for u, helper in oracle.helpers.items():
        pids[f"oracle{u}"] = helper[0]
    if daemons:
        for name, (p, _, _) in daemons.procs.items():
            pids[name] = p.pid
    stop_r, stop_w = os.pipe()
    cpid = os.fork()
    if cpid == 0:
        os.close(stop_w)
        _child(run_collector, pids, os.path.join(out, "resources.jsonl"), 1.0,
               root if args.system == "moobfs" else None, stop_r)
    os.close(stop_r)
    run_info = {"system": args.system, "scale": args.scale, "files": len(entries),
                "seed": args.seed, "profile": PROFILE, "agents": args.agents,
                "rate_per_agent": args.rate, "closed_loop": args.closed_loop,
                "duration_s": args.duration, "mutation_rate": args.mut_rate,
                "probe_period_ns": period, "probe_window_ns": window, "t0": t0,
                "users": UIDS, "agent_uids": list(scheds), "gate": args.gate,
                "overlay": args.overlay,
                "requests": {str(u): len(s) for u, s in scheds.items()},
                "planned_mutations": len(muts), "uname": " ".join(os.uname()),
                "python": sys.version.split()[0]}
    if daemons:
        # fuse-user: no per-user daemon can apply root's operations or reach every user's
        # files, so the mutator works on the lower, behind the daemons (journal 0389)
        run_info["fuse"] = dict(fuse_info or {}, channel=args.fuse_channel,
                                mutations_through="lower" if args.system == "fuse-user"
                                else "mount", exploratory="before E10's outside review")
    ids = {e.path: e.attrs["memory_id"][1] for e in entries}
    say(f"load starts at t0={t0}: {len(scheds)} agents, {len(muts)} mutations")

    lost = []

    def notify(uid, ev):
        try:
            os.write(pipes[uid][1], (json.dumps(ev) + "\n").encode())
        except BrokenPipeError:            # the prober died: recorded, the run goes on
            lost.append(ev["ev"])
    mut_root = args.lower if args.system == "fuse-user" else root
    run_mutator(mut_root, oracle, muts, ids, t0, os.path.join(out, "mutations.jsonl"), notify,
                window)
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
    os.close(stop_w)
    os.waitpid(cpid, 0)
    run_info["t_end"] = t_end + drain
    run_info["events_lost"] = lost
    run_info["load_end"] = t_end
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump(run_info, f, indent=1)
    say(f"load ended after {(t_end - t0) / 1e9:.1f} s; probers drained")


def lettasys_run(run_dir):
    import lettasys
    return lettasys.is_letta_run(run_dir)


def main(argv=None):
    args = parse(argv if argv is not None else sys.argv[1:])
    if args.cmd == "run" and args.gate is None:
        args.gate = "stop" if args.overlay == "contract" else "report"
    if args.cmd == "judge":
        if args.policy and lettasys_run(args.run_dir):
            import lettasys
            s = lettasys.judge_policy(args.run_dir, args.policy)
        elif args.policy:
            import langgraphsys
            s = langgraphsys.judge_policy(args.run_dir, args.policy)
        else:
            from judge import judge
            s = judge(args.run_dir)
        print(json.dumps(s, indent=1, sort_keys=True))
        return 0
    if args.system in LETTA_SYSTEMS:
        import lettasys
        if args.dry_run:
            lettasys.print_plan(args)
            return 0
        return lettasys.run(args)
    if args.system in MEM0_SYSTEMS:
        import mem0sys
        if args.dry_run:
            mem0sys.print_plan(args)
            return 0
        return mem0sys.run(args)
    if args.system in LG_SYSTEMS:
        import langgraphsys
        if args.dry_run:
            langgraphsys.print_plan(args)
            return 0
        return langgraphsys.run(args)
    if args.system in AIM_SYSTEMS:
        import aimemorysys
        if args.dry_run:
            aimemorysys.print_plan(args)
            return 0
        return aimemorysys.run(args)
    if args.scale not in SCALES or not (args.gen or args.manifest):
        raise SystemExit(f"{args.system}: --scale is one of {sorted(SCALES)} and --gen or "
                         "--manifest is required")
    if args.dry_run:
        print_plan(args, *build_plan(args, manifest_lines(args)))
        return 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
