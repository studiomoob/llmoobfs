# SPDX-License-Identifier: GPL-2.0-only
"""The ai-memory series of ADR-0064 in this harness (ADR-0064 section 6, journals 0398 and
0409): ai-memory's own server (release v3.8.4, bench/memory-frameworks/config-aimemory.md),
unchanged and run as documented, under the scenario of bench/memory-frameworks/scenario.py,
with this harness's process model, its prober loop and its judge.

    harness.py run --system aimemory-own --aim BINARY --state NEW_DIR --out NEW_DIR ...
    harness.py run --system aimemory-moobfs --aim BINARY --mcp-site DIR --state NEW_DIR \\
        --lower EMPTY --out NEW_DIR ...
    harness.py run --system aimemory-moobfs-inproc --aim BINARY --state NEW_DIR \\
        --lower EMPTY --out NEW_DIR ...
    harness.py judge --policy NEW_DIR RUN     (the run judged again against the full policy)

Systems:

- aimemory-own: ai-memory alone, its data directory in --state (the default back end). Every
  agent and every prober is its own process and calls ai-memory's MCP tools over its
  Streamable HTTP transport with its user's own key (aimemory_backends.AimApp); the server
  decides. These processes do not change user: their identity is the key.
- aimemory-moobfs: option C (journal 0398). The same server writes its wiki onto a MoobFS
  mount (--state/data/wiki over --lower, domain_depth=2: each project directory a domain); the
  grant sidecar (aimemory_sidecar.py, root, a 50 ms poll of GET /admin/projects/grants) mirrors
  the grants into groups and ACLs and the pages' fields into typed attributes. Every agent and
  every prober becomes its uid and starts its own MCP server, `python -m moobfs.mcp --root
  WORKSPACE --read-only`, with the pinned SDK (requirements-mcp.txt, copied from --mcp-site),
  and talks JSON-RPC to it over the server's stdin and stdout (StdioMcp below): one MCP server
  process per agent process, as an agent host would start it (the maintainer's decision of
  2026-12-30).
- aimemory-moobfs-inproc: option C with journal 0398's reads, moobfs.mcp's tool code
  (moobfs.mcp.Memory) called in the agent's process as its uid, no framing: the baseline that
  makes the framing's cost visible.

The server runs as uid 2900 from a copy of --aim in --state/bin (the test users and the server's
user cannot reach a home directory), with `AI_MEMORY_EMBEDDING_PROVIDER=none`,
`AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED=true`, `[maintenance] enabled = false` and umask 027,
as in journal 0398. The public space is an open project; the others are restricted, with
grants per project. The mutation rate is one a second for ai-memory (a recorded deviation from
ADR-0064 section 2; the maintainer's decision of 2026-12-30); other rates are refused.

The run's oracle is aimemory_backends.GrantsPolicy, what ai-memory's grants express (space
membership, no per-item rule); item events are inexpressible and change nothing. On option C
the lower kernel is also asked as each uid before the load and after it, once the sidecar has
settled, and every disagreement with the grants is counted (kernel_vs_grants). `judge --policy`
judges a copy against the scenario's full policy (memfw.repolicy). --mount is not used: the
mount point is the server's wiki directory.
"""
import argparse
import glob
import json
import os
import select
import shutil
import subprocess
import sys
import time
import types
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MEMFW = os.path.join(HERE, "..", "memory-frameworks")
if MEMFW not in sys.path:
    sys.path.insert(1, MEMFW)
import aimemory_backends as ab  # noqa: E402
import memfw  # noqa: E402
import scenario as sc  # noqa: E402
from common import JsonLines, become, now_ns, sleep_until  # noqa: E402

OWN_SYSTEMS = ("aimemory-own",)
MOOB_SYSTEMS = ("aimemory-moobfs", "aimemory-moobfs-inproc")
AIM_SYSTEMS = OWN_SYSTEMS + MOOB_SYSTEMS
AI_MEMORY_RELEASE = "v3.8.4"
AIM_UID = 2900
SIDECAR_POLL_MS = 50.0
SETTLE_S = 2.0
READY_TIMEOUT_S = 180
READS = {
    "aimemory-own": "ai-memory's MCP tools over Streamable HTTP, one key per user",
    "aimemory-moobfs": "moobfs.mcp's MCP server over stdio (the pinned mcp SDK), one server "
                       "process per agent and prober process, as its uid",
    "aimemory-moobfs-inproc": "moobfs.mcp's tool code in process (moobfs.mcp.Memory), as its "
                              "uid (journal 0398's reads)",
}
SRC = os.path.normpath(os.path.join(HERE, "..", "..", "python", "src"))


def is_moob(system):
    return system in MOOB_SYSTEMS


def uses_mcp(system):
    return system == "aimemory-moobfs"


def check(args):
    """Refuse what would write over something, or cannot run (module docstring)."""
    s = args.system
    if args.scale not in sc.SCALES:
        raise SystemExit(f"{s}: --scale is the scenario's, one of {sorted(sc.SCALES)}")
    if args.closed_loop:
        raise SystemExit(f"{s}: open loop only")
    if args.mut_rate != 1.0:
        raise SystemExit(f"{s}: --mut-rate 1 only (a write through ai-memory takes about a "
                         "second; the maintainer's decision of 2026-12-30, journal 0398)")
    if not args.out or os.path.exists(args.out):
        raise SystemExit("--out must name a new directory; the harness never writes over a run")
    if not args.state or os.path.exists(args.state):
        raise SystemExit(f"{s} needs --state naming a new directory (the server's data)")
    if not args.aim or not os.path.isfile(args.aim):
        raise SystemExit(f"{s} needs --aim, ai-memory's binary (config-aimemory.md)")
    if uses_mcp(s) and (not args.mcp_site or not os.path.isdir(os.path.join(args.mcp_site,
                                                                             "mcp"))):
        raise SystemExit(f"{s} needs --mcp-site, a site-packages directory with "
                         "bench/memory-frameworks/requirements-mcp.txt installed")
    if sys.platform != "linux" or os.geteuid() != 0:
        raise SystemExit(f"{s}: root on Linux only (use --dry-run elsewhere)")
    if is_moob(s):
        v = args.lower
        if not v or not os.path.isdir(v) or os.listdir(v):
            raise SystemExit(f"--lower must be an empty directory for {s}")


def plan_args(args):
    return argparse.Namespace(series=args.overlay, scale=args.scale, seed=args.seed,
                              agents=args.agents, rate=args.rate, mut_rate=args.mut_rate,
                              duration=args.duration)


def print_plan(args):
    import aimemory_run
    aimemory_run.print_plan(plan_args(args))
    p = print
    p(f"  system {args.system}: ai-memory {AI_MEMORY_RELEASE} as uid {AIM_UID}, embeddings "
      "none, maintenance off; " + ("its data directory in --state"
                                  if not is_moob(args.system) else
                                  "its wiki a MoobFS mount over --lower (domain_depth=2), the "
                                  f"grant sidecar polling every {SIDECAR_POLL_MS:g} ms, "
                                  f"from the {args.aim_grant_source} route"))
    p(f"  reads: {READS[args.system]}")
    p(f"  processes: {args.agents} agents and {len(sc.UIDS)} probers (period "
      f"{args.probe_period_ms:g} ms, window {args.probe_window_s:g} s)"
      + (", each as its uid" if is_moob(args.system) else ", each with its user's key")
      + "; the mutator through ai-memory, as each writer's key and root's bearer; oracle: "
      "ai-memory's grants" + (", the lower kernel compared before and after"
                              if is_moob(args.system) else ""))
    p(f"  gate: every user's (space, kind) searches against the grants, {args.gate}")
    p("  would write: aim-init.log aim-serve.log attrs.json initial.json gate.json run.json "
      "agents/<uid>.jsonl probes/<uid>.jsonl mutations.jsonl judgement.json leaks.jsonl "
      "misses.jsonl windows.jsonl rec/<system>/ resources.jsonl"
      + (" sidecar.json sidecar.jsonl sidecar.out mcp/ (aimemory-moobfs)"
         if is_moob(args.system) else ""))
    p("  dry run: nothing written, nothing mounted, no process started")


# ---- the MCP framing over stdio ------------------------------------------------------------
class McpError(Exception):
    """An MCP tool error or a JSON-RPC error, with the server's text."""


class StdioMcp:
    """A minimal MCP client over a server's stdin and stdout: newline-delimited JSON-RPC 2.0,
    the stdio transport of the MCP specification; initialize, notifications/initialized, then
    tools/call. Standard library only, so that the agent's own process carries no SDK; the
    server is the SDK's (moobfs.mcp.build_server)."""

    PROTOCOL = "2025-06-18"

    def __init__(self, argv, env, stderr=None):
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=stderr, env=env, close_fds=True, cwd="/")
        self.n = 0
        init = self._request("initialize", {
            "protocolVersion": self.PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "moobfs-compare-mcp", "version": "0"}})
        self.protocol = init.get("protocolVersion")
        self.server_info = init.get("serverInfo", {})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, msg):
        self.p.stdin.write((json.dumps(msg) + "\n").encode())
        self.p.stdin.flush()

    def _request(self, method, params):
        self.n += 1
        n = self.n
        self._send({"jsonrpc": "2.0", "id": n, "method": method, "params": params})
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError(f"the MCP server ended (status {self.p.poll()})")
            msg = json.loads(line)
            if "method" in msg or msg.get("id") != n:
                continue                    # a notification or a request of the server's
            if "error" in msg:
                raise McpError(msg["error"].get("message", json.dumps(msg["error"])))
            return msg.get("result", {})

    def call(self, name, arguments):
        res = self._request("tools/call", {"name": name, "arguments": arguments})
        texts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
        if res.get("isError"):
            raise McpError(" ".join(texts))
        structured = res.get("structuredContent")
        if isinstance(structured, dict):
            return structured
        return json.loads(texts[0]) if texts else {}

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            self.p.kill()
            self.p.wait()
        self.p.stdout.close()


# ---- the readers of one process ------------------------------------------------------------
class MoobReader:
    """Option C's reads as this process's uid: moobfs.mcp over stdio, or its tool code in
    process. query and get answer in the scenario's names, refusals as the judge's names."""

    def __init__(self, ctx, uid):
        import aimemory_helper as helper
        self.h, self.projects, self.mcp, self.mem = helper, ctx.projects, None, None
        if uses_mcp(ctx.system):
            env = {"PATH": "/usr/bin:/bin", "HOME": "/", "LC_ALL": "C.UTF-8",
                   "PYTHONPATH": os.pathsep.join([os.path.join(ctx.pydir, "src"),
                                                  os.path.join(ctx.pydir, "site")])}
            err = open(os.path.join(ctx.mcp_log, f"{uid}-{os.getpid()}.err"), "w")
            self.mcp = StdioMcp([sys.executable, "-s", "-B", "-m", "moobfs.mcp", "--root",
                                 ctx.ws, "--read-only"], env, stderr=err)
            err.close()
        else:
            from moobfs.mcp import Memory
            self.mem = Memory(ctx.ws, read_only=True)

    def query(self, uid, req, claimed=None):
        space = req["space"]
        terms = self.h.terms(req["filter"])
        try:
            if self.mcp:
                res = self.mcp.call("query", {"domain": self.projects[space], "terms": terms,
                                              "limit": req["limit"]})
            else:
                res = self.mem.query(self.projects[space], terms, None, req["limit"])
        except (McpError, self.h.ToolError) as e:
            return [], self.h.error_name(e)
        except OSError:
            return [], "EIO"
        names = [ab.memory_of(space, m["path"]) for m in res["matches"]]
        return [n for n in names if n], None

    def get(self, uid, path):
        space, page = ab.page_of(path)
        try:
            if self.mcp:
                self.mcp.call("read", {"domain": self.projects[space], "path": page})
            else:
                self.mem.read(self.projects[space], page)
        except (McpError, self.h.ToolError) as e:
            return self.h.error_name(e)
        except OSError:
            return "EIO"
        return None

    def close(self):
        if self.mcp:
            self.mcp.close()
        if self.mem:
            self.mem.close()


def open_reader(ctx, uid):
    """This process's read path: become uid on option C; ai-memory's tools otherwise."""
    if is_moob(ctx.system):
        become(uid)
        return MoobReader(ctx, uid)
    return ab.AimApp(ctx.server, ctx.series)


def load_modules(system):
    """Import what the children need now, before any of them changes user: the test users
    cannot read the checkout."""
    import aimemory_helper  # noqa: F401
    import agents  # noqa: F401
    import judge  # noqa: F401
    if system == "aimemory-moobfs-inproc":
        import moobfs.mcp  # noqa: F401


# ---- children ------------------------------------------------------------------------------
def _ready(w):
    os.write(w, b"R")
    os.close(w)


def run_agent(ctx, uid, schedule, ready_w, t0_r, out_path):
    """Forked child: start the read path (and its MCP server), say ready, wait for t0, then the
    open-loop schedule (latency from the scheduled start), one record per call."""
    log = JsonLines(out_path)
    o = open_reader(ctx, uid)
    seen = []
    try:
        _ready(ready_w)
        t0 = int(os.read(t0_r, 64).decode())
        os.close(t0_r)
        for t_off, req in schedule:
            sched = t0 + t_off
            sleep_until(sched)
            rec, seen = memfw.serve_request(o, uid, req, sched, seen)
            log.write(rec)
    finally:
        log.close()
        o.close()


def run_prober(ctx, uid, cmd_fd, ready_w, out_path, period_ns):
    """Forked child: agents.probe_loop with the scenario's narrowest search for each event."""
    from agents import probe_loop
    log = JsonLines(out_path)
    o = open_reader(ctx, uid)
    try:
        _ready(ready_w)
        probe_loop(lambda a: o.query(uid, a["req"]), uid, cmd_fd, log, period_ns)
    finally:
        o.close()


def gate_as(ctx, uid, reqs):
    """Forked child: every (space, kind) search as uid through the system's read path."""
    o = open_reader(ctx, uid)
    try:
        out = []
        for space, kind in reqs:
            names, err = o.query(uid, {"op": "Q2", "space": space, "filter": {"kind": kind},
                                       "limit": 10**6})
            out.append([sorted(names), err])
        return out
    finally:
        o.close()


# ---- the server ----------------------------------------------------------------------------
def _chown_tree(path, uid):
    for d, dirs, files in os.walk(path):
        os.chown(d, uid, uid)
        for f in files:
            os.chown(os.path.join(d, f), uid, uid)


def _readable_tree(path):
    for d, dirs, files in os.walk(path):
        os.chmod(d, 0o755)
        for f in files:
            p = os.path.join(d, f)
            if not os.path.islink(p):
                os.chmod(p, os.stat(p).st_mode | 0o444)


def mcp_sdk_version(site):
    found = glob.glob(os.path.join(site or "", "mcp-*.dist-info"))
    return os.path.basename(found[0])[len("mcp-"):-len(".dist-info")] if found else None


class AimServer:
    """ai-memory, initialized and served as uid 2900 on --state/data (journal 0398's guest
    script, in the harness): init, maintenance off, serve with embeddings none."""

    def __init__(self, args, out, say):
        st = args.state
        self.data, self.home = os.path.join(st, "data"), os.path.join(st, "home")
        self.wiki = os.path.join(self.data, "wiki")
        self.bin = os.path.join(st, "bin", "ai-memory")
        self.mounted, self.proc, self.say = False, None, say
        for d in (self.wiki, self.home, os.path.dirname(self.bin)):
            os.makedirs(d)
        shutil.copy(args.aim, self.bin)
        os.chmod(self.bin, 0o755)
        os.chmod(os.path.dirname(self.bin), 0o755)
        if is_moob(args.system):
            os.chown(args.lower, AIM_UID, AIM_UID)
            subprocess.run(["mount", "-t", "moobfs_layer", "-o",
                            f"lower={args.lower},domain_depth=2", "none", self.wiki], check=True)
            self.mounted = True
        _chown_tree(self.data, AIM_UID)
        _chown_tree(self.home, AIM_UID)
        os.chmod(st, 0o711)
        os.chmod(self.data, 0o711)
        self.cli = ["setpriv", f"--reuid={AIM_UID}", f"--regid={AIM_UID}", "--clear-groups",
                    "env", f"HOME={self.home}", f"AI_MEMORY_DATA_DIR={self.data}"]
        with open(os.path.join(out, "aim-init.log"), "w") as f:
            subprocess.run(self.cli + [self.bin, "init", "--data-dir", self.data], stdout=f,
                           stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=True,
                           timeout=120)
        with open(os.path.join(self.data, "config.toml"), "a") as f:
            f.write("\n[maintenance]\nenabled = false\n")
        with open(os.path.join(self.data, "config.toml")) as f:
            bind = next(line.split('"')[1] for line in f if line.startswith("bind = "))
        self.log = open(os.path.join(out, "aim-serve.log"), "w")
        self.proc = subprocess.Popen(
            self.cli + ["AI_MEMORY_EMBEDDING_PROVIDER=none",
                        "AI_MEMORY_AUTH__NEW_PROJECTS_RESTRICTED=true",
                        self.bin, "serve", "--transport", "http", "--data-dir", self.data],
            stdout=self.log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            preexec_fn=lambda: os.umask(0o027))
        deadline = time.monotonic() + 60
        while True:
            try:
                urllib.request.urlopen(f"http://{bind}/", timeout=2).close()
                break
            except urllib.error.HTTPError:
                break                       # the server answers
            except OSError:
                if self.proc.poll() is not None or time.monotonic() > deadline:
                    raise SystemExit("ai-memory serve did not start; see aim-serve.log")
                time.sleep(0.2)
        say(f"ai-memory serving on its loopback address as uid {AIM_UID}")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if self.proc:
            self.log.close()
        if self.mounted:
            subprocess.run(["umount", self.wiki], check=False)
            self.mounted = False
            self.say("unmounted")


# ---- one run -------------------------------------------------------------------------------
def run(args, _server=None):
    """One repetition. _server: a stand-in ab.Server for the offline tests (aimemory-own only;
    no binary started, no check of root)."""
    import aimemory_run
    import harness
    import langgraphsys
    if _server is None:
        check(args)
    load_modules(args.system)
    from judge import judge
    system, out = args.system, args.out
    mems, muts, scheds = memfw.plan(plan_args(args))
    os.makedirs(os.path.join(out, "agents"))
    os.makedirs(os.path.join(out, "probes"))
    log = open(os.path.join(out, "driver.log"), "a")

    def say(msg):
        line = f"{now_ns()} {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()
    aim = side = None
    pol = ab.GrantsPolicy(mems)
    ctx = types.SimpleNamespace(system=system, series=args.overlay, server=_server, ws=None,
                                projects=None, pydir=None, mcp_log=None)
    info = {}
    try:
        if _server is None:
            aim = AimServer(args, out, say)
            ctx.server = ab.Server(aim.data, cli=aim.cli + [aim.bin])
        t = time.monotonic()
        ctx.server.make_users()
        ctx.server.seed(mems, args.overlay)
        setup_s = time.monotonic() - t
        say(f"{len(mems)} memories written through ai-memory in {setup_s:.1f} s")
        kernel, sidecar = {}, None
        if is_moob(system):
            os.environ["PYTHONPATH"] = os.pathsep.join(
                [SRC] + [x for x in [os.environ.get("PYTHONPATH")] if x])
            ns = types.SimpleNamespace(out=out, data_dir=aim.data, poll_ms=SIDECAR_POLL_MS,
                                       grant_source=args.aim_grant_source)
            side = aimemory_run.start_sidecar(ns, ctx.server)
            ctx.ws, ctx.projects = aimemory_run.project_dirs(ns)
            lower_ws = os.path.join(args.lower, os.path.basename(ctx.ws))
            if uses_mcp(system):
                ctx.pydir = os.path.join(args.state, "py")
                shutil.copytree(os.path.join(SRC, "moobfs"),
                                os.path.join(ctx.pydir, "src", "moobfs"),
                                ignore=shutil.ignore_patterns("__pycache__"))
                shutil.copytree(args.mcp_site, os.path.join(ctx.pydir, "site"), symlinks=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
                _readable_tree(ctx.pydir)
                # the servers' standard error, written as each uid: not in --out, which may
                # sit in a home directory the test users cannot reach; copied to --out/mcp
                ctx.mcp_log = os.path.join(args.state, "mcp-log")
                os.makedirs(ctx.mcp_log)
                os.chmod(ctx.mcp_log, 0o1777)
            k = ab.AimMoob(ctx.ws, lower_ws, ctx.projects)
            k.ready()
            kernel["initial"] = aimemory_run.kernel_disagreements(k, pol)
            k.close()
            say(f"sidecar ready; the lower kernel disagrees with the grants on "
                f"{kernel['initial'][0]} (user, memory) pairs")
        with open(os.path.join(out, "attrs.json"), "w") as f:
            json.dump({p: memfw.typed_attrs(m["value"]) for p, m in mems.items()}, f)
        paths = sorted(mems)

        def oracle_all(ps):
            return {u: [pol.readable(u, p) for p in ps] for u in sc.UIDS}
        initial = {u: [p for p in paths if pol.readable(u, p)] for u in sc.UIDS}
        with open(os.path.join(out, "initial.json"), "w") as f:
            json.dump({str(u): v for u, v in initial.items()}, f)
        diffs = []
        t = now_ns()
        for u in sc.UIDS:
            reqs, want = langgraphsys.gate_expected(mems, pol, u)
            got = harness.fork_json(gate_as, ctx, u, reqs)
            diffs += langgraphsys.gate_differences(u, reqs, want, got)
        say(f"gate: {len(sc.SPACES) * len(sc.KINDS)} searches x {len(sc.UIDS)} users in "
            f"{(now_ns() - t) / 1e9:.1f} s, {len(diffs)} differ from the grants")
        with open(os.path.join(out, "gate.json"), "w") as f:
            json.dump({"differences": diffs, "mode": args.gate,
                       "against": "policy (ai-memory's grants)"}, f, indent=1)
        if diffs and args.gate == "stop":
            say("gate failed: no load for this system (ADR-0061 section 7); see gate.json")
            return 2
        writes = ab._Writes(ctx.server, args.overlay)
        extra = {"server": aim.proc.pid} if aim else {}
        if side:
            extra["sidecar"] = side.pid
        info = _load(args, out, ctx, muts, scheds, pol, writes, oracle_all, say, harness,
                     langgraphsys, extra)
        if side is not None:
            time.sleep(SETTLE_S)
            k = ab.AimMoob(ctx.ws, lower_ws, ctx.projects)
            k.ready()
            kernel["final"] = aimemory_run.kernel_disagreements(k, pol)
            k.close()
            side.terminate()
            sout, _ = side.communicate(timeout=30)
            sidecar = next((json.loads(x[len("SIDECAR "):]) for x in sout.splitlines()
                            if x.startswith("SIDECAR {")), None)
            side = None
        info.update({
            "setup_s": round(setup_s, 3), "sidecar": sidecar,
            "inexpressible_events": writes.inexpressible,
            "kernel_vs_grants": {k: {"n": v[0], "first": v[1]} for k, v in kernel.items()},
            "oracle_policy_disagreements": info["oracle_policy_disagreements"]
            + sum(v[0] for v in kernel.values())})
        with open(os.path.join(out, "run.json"), "w") as f:
            json.dump(info, f, indent=1, sort_keys=True)
    finally:
        if side is not None:
            side.kill()
            side.wait()
        if aim:
            aim.stop()
        if ctx.mcp_log:
            shutil.copytree(ctx.mcp_log, os.path.join(out, "mcp"))
        log.close()
    s = judge(out)
    print(json.dumps({k: s[k] for k in ("system", "calls", "probes", "mutations", "leaks",
                                        "misses", "misses_by_refusal", "misses_static",
                                        "misses_after_change", "windows")}, indent=1))
    print(json.dumps({"kernel_vs_grants": {k: v["n"] for k, v in
                                           info["kernel_vs_grants"].items()},
                      "inexpressible_events": info["inexpressible_events"],
                      "setup_s": info["setup_s"]}))
    return 0


def _wait_ready(r, n, pids):
    got, deadline = 0, time.monotonic() + READY_TIMEOUT_S
    while got < n:
        left = deadline - time.monotonic()
        ready, _, _ = select.select([r], [], [], max(0, left))
        if not ready:
            raise RuntimeError(f"{n - got} of {n} children not ready in {READY_TIMEOUT_S} s")
        b = os.read(r, n - got)
        if not b:
            raise RuntimeError(f"{n - got} of {n} children ended before they were ready")
        got += len(b)


def _load(args, out, ctx, muts, scheds, pol, writes, oracle_all, say, harness, langgraphsys,
          extra_pids):
    pids, pipes, t0_pipes = {}, {}, {}
    period = int(args.probe_period_ms * 1e6)
    window = int(args.probe_window_s * 1e9)
    system = args.system
    ready_r, ready_w = os.pipe()

    def close_parent_ends():
        for _, ww in pipes.values():
            os.close(ww)
        for ww in t0_pipes.values():
            os.close(ww)
        os.close(ready_r)
    for u in sc.UIDS:
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(w)
            close_parent_ends()
            harness._child(run_prober, ctx, u, r, ready_w,
                           os.path.join(out, "probes", f"{u}.jsonl"), period)
        os.close(r)
        pids[f"prober{u}"] = pid
        pipes[u] = (pid, w)
    agent_pids = {}
    for u, sched in scheds.items():
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(w)
            close_parent_ends()
            harness._child(run_agent, ctx, u, sched, ready_w, r,
                           os.path.join(out, "agents", f"{u}.jsonl"))
        os.close(r)
        t0_pipes[u] = w
        agent_pids[u] = pid
        pids[f"agent{u}"] = pid
    os.close(ready_w)
    t = now_ns()
    _wait_ready(ready_r, len(pipes) + len(agent_pids), pids)
    os.close(ready_r)
    ready_s = (now_ns() - t) / 1e9
    pids["mutator"] = os.getpid()
    pids.update(extra_pids)
    cpid = stop_w = None
    if sys.platform == "linux":
        from collector import run_collector
        stop_r, stop_w = os.pipe()
        cpid = os.fork()
        if cpid == 0:
            os.close(stop_w)
            harness._child(run_collector, pids, os.path.join(out, "resources.jsonl"), 1.0,
                           ctx.ws, stop_r)
        os.close(stop_r)
    t0 = now_ns() + 5 * 10**8
    for w in t0_pipes.values():
        os.write(w, str(t0).encode())
        os.close(w)
    say(f"load starts at t0={t0}: {len(scheds)} agents, {len(muts)} events; every process "
        f"ready in {ready_s:.2f} s")
    lost = []

    def notify(uid, ev):
        try:
            os.write(pipes[uid][1], (json.dumps(ev) + "\n").encode())
        except BrokenPipeError:
            lost.append(ev["ev"])
    n_events, disagreements = langgraphsys.run_mutator(
        writes, pol, oracle_all, muts, t0, os.path.join(out, "mutations.jsonl"), notify,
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
    if cpid:
        os.close(stop_w)
        os.waitpid(cpid, 0)
    info = {"system": system, "framework": "aimemory", "ai_memory_release": AI_MEMORY_RELEASE,
            "adr_0064_option": "C" if is_moob(system) else "default",
            "store": "ai-memory serve" + (" (wiki on the MoobFS mount)" if is_moob(system)
                                          else ""),
            "reads": READS[system], "embedding_provider": "none",
            "mcp_sdk": mcp_sdk_version(args.mcp_site) if uses_mcp(system) else None,
            "sidecar_poll_ms": SIDECAR_POLL_MS if is_moob(system) else None,
            "sidecar_grant_source": args.aim_grant_source if is_moob(system) else None,
            "scale": args.scale, "series": args.overlay, "overlay": args.overlay,
            "seed": args.seed, "agents": len(scheds), "rate_per_agent": args.rate,
            "closed_loop": False, "open_loop": True, "duration_s": args.duration,
            "mutation_rate": args.mut_rate, "probe_period_ns": period,
            "probe_window_ns": window, "t0": t0, "load_end": t_end, "t_end": t_end + drain,
            "children_ready_s": round(ready_s, 3),
            "users": sc.UIDS, "agent_uids": list(scheds), "gate": args.gate,
            "requests": {str(u): len(s) for u, s in scheds.items()},
            "planned_mutations": len(muts), "probe_events": n_events, "events_lost": lost,
            "oracle": "policy (ai-memory's grants)",
            "oracle_policy_disagreements": disagreements,
            "uname": " ".join(os.uname()), "python": sys.version.split()[0]}
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
    say(f"load ended after {(t_end - t0) / 1e9:.1f} s; probers drained")
    return info
