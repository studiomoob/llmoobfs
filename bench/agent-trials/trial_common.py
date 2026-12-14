# SPDX-License-Identifier: GPL-2.0-only
"""Shared pieces of the agent-tool trials (journal 0344): identities, a scripted MCP client,
the memory corpus with front matter, and a brute-force oracle that reads files as a given uid.

No LLM and no credentials: the "agents" are scripted sequences of MCP tool calls made with the
official MCP Python SDK client over stdio, each server started as the agent's own uid.
"""
import asyncio
import json
import os
import random
import stat
import time
from datetime import datetime, timezone

from mcp import Client, StdioServerParameters

VENV_PY = os.environ.get("TRIAL_PY", "/opt/e13/venv/bin/python")
NODE = os.environ.get("TRIAL_NODE", "/opt/e13/node24/bin/node")
REF = {v: f"/opt/e13/fs-{v}/node_modules/@modelcontextprotocol/server-filesystem/dist/index.js"
       for v in ("2.4.3", "2025.7.1", "2025.3.28")}

ALICE, BOB = 2001, 2002
TEAM, OPS = 2100, 2200
# uid -> supplementary groups (first is the primary group)
GROUPS = {ALICE: [ALICE, TEAM], BOB: [BOB, TEAM, OPS]}
# domain -> (owner uid, group, mode, writers)
DOMAINS = {
    "alice": (ALICE, ALICE, 0o700, [ALICE]),
    "bob": (BOB, BOB, 0o700, [BOB]),
    "team": (0, TEAM, 0o2770, [ALICE, BOB]),
    "ops": (0, OPS, 0o2770, [BOB]),
}
NAME = {ALICE: "alice", BOB: "bob"}
KINDS = ["decision", "fact", "preference", "todo", "episode"]
TOPICS = ["build/kernel", "build/ci", "deploy/staging", "people/onboarding", "api/auth",
          "api/search", "infra/storage"]
T_BASE = 1_793_000_000 * 10**9          # 2026-10 (nanoseconds)


# ---- identities ----------------------------------------------------------------------------
def run_as(uid, fn, *args):
    """fn(*args) in a forked child that has become uid with its groups; its JSON result."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        try:
            if uid != 0:
                gids = GROUPS[uid]
                os.setgroups(gids)
                os.setgid(gids[0])
                os.setuid(uid)
            msg = json.dumps({"ok": fn(*args)})
        except BaseException as err:  # noqa: BLE001 - reported to the parent
            import traceback
            msg = json.dumps({"error": f"{type(err).__name__}: {err}\n" + traceback.format_exc()[-2000:]})
        data = msg.encode()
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
        raise RuntimeError(f"as uid {uid}: {got['error']}")
    return got["ok"]


# ---- servers -------------------------------------------------------------------------------
def moob_server(root, wrap=None, extra=()):
    cmd = [VENV_PY, "-m", "moobfs.mcp", "--root", root, *extra]
    return _params(cmd, wrap)


def ref_server(version, allowed, wrap=None):
    return _params([NODE, REF[version], *allowed], wrap)


def _params(cmd, wrap):
    if wrap:
        cmd = [*wrap, *cmd]
    return StdioServerParameters(command=cmd[0], args=cmd[1:],
                                 env={"PATH": "/usr/bin:/bin", "HOME": "/tmp"}, cwd="/")


class Session:
    """One scripted agent connected to one server; every call is timed (client side, the whole
    JSON-RPC round trip over stdio)."""

    def __init__(self, client):
        self.client = client
        self.times = {}

    async def call(self, tool, args=None, label=None):
        t0 = time.perf_counter()
        r = await self.client.call_tool(tool, args or {})
        dt = time.perf_counter() - t0
        self.times.setdefault(label or tool, []).append(dt)
        text = " ".join(getattr(c, "text", "") for c in r.content)
        return r.is_error, (r.structured_content or {}), text


def with_session(params, script, *args, timeout=120):
    """Run async script(session, *args) against a server started from params."""
    async def go():
        async with Client(params, read_timeout_seconds=timeout) as client:
            s = Session(client)
            out = await script(s, *args)
            return {"out": out, "times": s.times}
    return asyncio.run(go())


# ---- corpus --------------------------------------------------------------------------------
def iso(ns):
    return datetime.fromtimestamp(ns / 1e9, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def memory_record(rng, author, seq):
    t = T_BASE + seq * 7_919_000_000 + rng.randrange(1000) * 1000   # unique, µs, about 2 h apart
    return {"kind": rng.choice(KINDS), "topic": rng.choice(TOPICS),
            "importance": rng.randrange(1, 6), "pinned": rng.random() < 0.1,
            "t": t, "author": NAME.get(author, str(author))}


def render(rec, body):
    fm = [f"kind: {rec['kind']}", f"topic: {rec['topic']}", f"importance: {rec['importance']}",
          f"pinned: {'true' if rec['pinned'] else 'false'}", f"t: {iso(rec['t'])}",
          f"author: {rec['author']}"]
    return "---\n" + "\n".join(fm) + "\n---\n" + body + "\n"


def parse(content):
    """Front matter of our corpus (and of Letta-like files): flat key: value lines."""
    if not content.startswith("---\n"):
        return None
    end = content.find("\n---\n", 4)
    if end < 0:
        return None
    out = {}
    for line in content[4:end].split("\n"):
        k, sep, v = line.partition(":")
        if sep:
            out[k.strip()] = v.strip()
    rec = dict(out)
    if "importance" in rec:
        rec["importance"] = int(rec["importance"])
    if "pinned" in rec:
        rec["pinned"] = rec["pinned"] == "true"
    if "t" in rec:
        d = datetime.strptime(rec["t"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        rec["t"] = int(d.timestamp()) * 10**9 + d.microsecond * 1000
    return rec


def attrs_of(rec):
    """Typed attributes for moobfs.mcp's write tool (explicit types)."""
    return {"kind": rec["kind"], "topic": rec["topic"],
            "importance": {"value": rec["importance"], "type": "int64"},
            "pinned": {"value": rec["pinned"], "type": "bool"},
            "t": {"value": rec["t"], "type": "time"}, "author": rec["author"]}


def body_text(rng, rec, n=4):
    words = ["kernel", "index", "query", "agent", "memory", "domain", "policy", "review",
             "latency", "permission", "build", "deploy", "cache", "lock", "user", "group"]
    return " ".join(rng.choice(words) for _ in range(40 * n)) + f" ({rec['topic']})"


# ---- queries an agent asks, and their brute-force oracle ------------------------------------
def queries(t_since):
    """(name, terms for moobfs.mcp, order, limit, predicate, ordered)"""
    return [
        ("recent_decisions", [{"name": "kind", "op": "==", "value": "decision"}],
         {"name": "t", "type": "time", "descending": True}, 10,
         lambda r: r.get("kind") == "decision", True),
        ("important", [{"name": "importance", "op": ">=", "value": 4, "type": "int64"}],
         None, 100000, lambda r: r.get("importance", 0) >= 4, False),
        ("pinned", [{"name": "pinned", "op": "==", "value": True}], None, 100000,
         lambda r: r.get("pinned") is True, False),
        ("topic_build", [{"name": "topic", "op": "prefix", "value": "build/"}], None, 100000,
         lambda r: str(r.get("topic", "")).startswith("build/"), False),
        ("todo_since", [{"name": "kind", "op": "==", "value": "todo"},
                        {"name": "t", "op": ">=", "value": t_since, "type": "time"}],
         {"name": "t", "type": "time", "descending": True}, 100000,
         lambda r: r.get("kind") == "todo" and r.get("t", 0) >= t_since, True),
    ]


def oracle_scan(base):
    """As the calling uid: every regular file under base it can read, with its front matter.
    Independent of the module and of the library: plain open() and read()."""
    out = {}
    try:
        os.listdir(base)
    except OSError as err:
        return {"error": err.errno}
    for dirpath, dirnames, filenames in os.walk(base, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for f in filenames:
            p = os.path.join(dirpath, f)
            try:
                st = os.lstat(p)
                if not stat.S_ISREG(st.st_mode):
                    continue
                with open(p, encoding="utf-8") as fh:
                    rec = parse(fh.read())
            except OSError:
                continue
            if rec is not None:
                out[os.path.relpath(p, base)] = rec
    return out


def expected(records, pred, order, limit):
    hits = [(p, r) for p, r in records.items() if pred(r)]
    if order:
        hits.sort(key=lambda x: x[1]["t"], reverse=order["descending"])
    else:
        hits.sort()
    return [p for p, _ in hits][:limit]


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summary(xs):
    return {"n": len(xs), "p50_ms": round(pct(xs, 0.5) * 1000, 2),
            "p95_ms": round(pct(xs, 0.95) * 1000, 2), "max_ms": round(max(xs) * 1000, 2)}


def seeded(seed):
    return random.Random(seed)


def raw_call(params, tool, args, timeout=60):
    """One tools/call over stdio with plain JSON-RPC lines, no SDK. The SDK 2.3 client checks
    every listed tool's schema and refuses the tool list of server-filesystem 2025.3.28 (an
    inputSchema without "type"), so the attack round talks to every reference version this
    way. Returns (is_error, text)."""
    import select
    import subprocess
    p = subprocess.Popen([params.command, *params.args], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=params.env,
                         cwd=params.cwd)

    def send(msg):
        p.stdin.write((json.dumps(msg) + "\n").encode())
        p.stdin.flush()

    def wait_for(rid):
        end = time.monotonic() + timeout
        buf = b""
        while time.monotonic() < end:
            r, _, _ = select.select([p.stdout], [], [], 1)
            if not r:
                continue
            chunk = os.read(p.stdout.fileno(), 1 << 20)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("id") == rid:
                    return msg
        raise TimeoutError(f"no answer to request {rid}")
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                         "clientInfo": {"name": "moobfs-trials", "version": "0"}}})
        wait_for(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
              "params": {"name": tool, "arguments": args}})
        msg = wait_for(2)
    finally:
        try:
            p.stdin.close()
            p.wait(timeout=5)
        except Exception:  # noqa: BLE001
            p.kill()
            p.wait()
    if "error" in msg:
        return True, json.dumps(msg["error"])
    res = msg.get("result", {})
    text = " ".join(c.get("text", "") for c in res.get("content", []))
    return bool(res.get("isError")), text
