#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the ai-memory series (ADR-0064 phase 3, journal 0398). Standard library
only; run anywhere: python3 -s -B -m unittest test_aimemory (from this directory).

A stand-in of ai-memory's server (FakeAiMemory: its MCP tools over HTTP and the /admin grant
routes, with restricted projects, a creator, grants per project and no permission per page,
as docs/users.md describes them) lets the app back end run the open loop end to end; it is
not ai-memory and nothing measured comes from it. The sidecar's and the helper's file system
parts need Linux and the module, and run on the test host only (aimemory-guest.sh).
"""
import contextlib
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aimemory_backends as ab  # noqa: E402
import aimemory_run as ar  # noqa: E402
import aimemory_sidecar as side  # noqa: E402
import memfw  # noqa: E402
import scenario as sc  # noqa: E402

ROOT = "root-token-for-tests"

# a page as ai-memory 3.8.4 wrote it on the test host (journal 0398)
PAGE = """---
kind: procedure
tags:
- topic=kernel build
- importance=3
- writer=u1
last_modified_by:
  username: u1
tier: semantic
type: Procedure
generated:
  by: process:ai-memory/3.8.4
  at: 2026-12-30T10:03:02Z
---
memfw fact note 0 kernel build"""


class FakeAiMemory:
    """Projects in one store: {(ws, project): {"creator", "grants": {user: level},
    "pages": {path: (kind, tags, body)}, "open"}}; every project restricted from birth until
    root sets it open (POST /admin/projects/access)."""

    def __init__(self):
        self.projects = {}
        self.keys = {f"key-{sc.name_of(u)}": sc.name_of(u) for u in sc.UIDS}
        self.audit = []                 # rows of the audit log, oldest first (journal 0409)
        self.audit_queries = []         # the (limit, before_id) of every audit-log request
        self.lock = threading.Lock()
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, status, obj):
                body = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self._token() != ROOT:
                    return self._send(403, {"error": "root only"})
                path, _, query = self.path.partition("?")
                q = dict(urllib.parse.parse_qsl(query))
                with fake.lock:
                    if path == "/admin/audit-log":
                        fake.audit_queries.append((int(q.get("limit", 50)),
                                                   q.get("before_id")))
                        rows = [r for r in reversed(fake.audit)
                                if r["workspace"] == q.get("workspace", r["workspace"])
                                and r["id"] < int(q.get("before_id", 1 << 62))]
                        return self._send(200, {"events": rows[:int(q.get("limit", 50))]})
                    rows = [{"username": u, "workspace": ws, "project": p, "level": lv}
                            for (ws, p), pr in sorted(fake.projects.items())
                            if "project" not in q or (ws, p) == (q["workspace"], q["project"])
                            for u, lv in sorted(pr["grants"].items())]
                self._send(200, {"grants": rows, "workspace_grants": []})

            def _token(self):
                return self.headers.get("authorization", "")[len("Bearer "):]

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                tok = self._token()
                if self.path == "/admin/projects/access":
                    if tok != ROOT:
                        return self._send(403, {"error": "root only"})
                    with fake.lock:
                        fake.projects[(body["workspace"], body["project"])]["open"] = (
                            body["mode"] == "open")
                    return self._send(200, {"ok": True})
                if self.path.startswith("/admin/users/"):
                    if tok != ROOT:
                        return self._send(403, {"error": "root only"})
                    user, action = self.path.split("/")[3:5]
                    with fake.lock:
                        pr = fake.projects[(body["workspace"], body["project"])]
                        if action == "grant":
                            pr["grants"][user] = body["level"]
                        else:
                            pr["grants"].pop(user, None)
                        fake.log(action + "_access", body["workspace"], body["project"])
                    return self._send(200, {"ok": True})
                user = fake.keys.get(tok)
                if user is None:
                    return self._send(401, {"error": "unknown bearer"})
                p = body["params"]
                try:
                    res = fake.tool(user, p["name"], p["arguments"])
                    out = {"jsonrpc": "2.0", "id": body["id"],
                           "result": {"content": [{"type": "text", "text": json.dumps(res)}]}}
                except PermissionError as e:
                    out = {"jsonrpc": "2.0", "id": body["id"],
                           "error": {"code": -32603, "message": f"not authorized for {e}"}}
                except KeyError as e:
                    out = {"jsonrpc": "2.0", "id": body["id"],
                           "error": {"code": -32602, "message": f"page not found: {e}"}}
                self._send(200, out)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def log(self, op, ws, project):
        """One audit row, as ai-memory writes one per grant change and per page write
        (crates/ai-memory-store/src/grants.rs, ops.rs); the caller holds the lock."""
        self.audit.append({"id": len(self.audit) + 1, "op": op, "workspace": ws,
                           "project": project, "page_path": None, "author_username": None,
                           "detail": "{}"})

    def _project(self, user, ws, project, need):
        with self.lock:
            pr = self.projects.get((ws, project))
            if pr is None:
                if need != "write":
                    raise PermissionError(project)
                pr = self.projects[(ws, project)] = {"creator": user, "grants": {}, "pages": {},
                                                     "open": False}
            level = ("write" if pr["creator"] == user or pr["open"]
                     else pr["grants"].get(user))
            if level is None or (need == "write" and level != "write"):
                raise PermissionError(project)
            return pr

    def tool(self, user, name, a):
        if name == "memory_write_pages_batch":
            if (a["workspace"], a["project"]) not in self.projects:
                raise KeyError(f"workspace '{a['workspace']}'")      # as 3.8.4 answers
            pr = self._project(user, a["workspace"], a["project"], "write")
            for e in a["pages"]:
                pr["pages"][e["path"]] = (e.get("kind"), list(e.get("tags", [])), e["body"])
            return {"written": len(a["pages"])}
        if name == "memory_write_page":
            pr = self._project(user, a["workspace"], a["project"], "write")
            with self.lock:
                self.log("create_page", a["workspace"], a["project"])
            pr["pages"][a["path"]] = (a.get("kind"), list(a.get("tags", [])), a["body"])
            return {"path": a["path"]}
        if name == "memory_delete_page":
            pr = self._project(user, a["workspace"], a["project"], "write")
            del pr["pages"][a["path"]]
            return {"deleted": True}
        if name == "memory_read_page":
            pr = self._project(user, a["workspace"], a["project"], "read")
            kind, tags, body = pr["pages"][a["path"]]
            return {"path": a["path"], "body": body}
        if name == "memory_query":
            pr = self._project(user, a["workspace"], a["project"], "read")
            hits = [{"path": p} for p, (kind, tags, body) in sorted(pr["pages"].items())
                    if a["query"] in body and kind == a.get("kind", kind)
                    and (a.get("tag") is None or a["tag"] in tags)]
            return {"hits": hits[:max(1, min(a.get("limit", 10), 100))]}
        raise KeyError(name)

    def close(self):
        self.httpd.shutdown()


class FakeServer(ab.Server):
    def make_users(self):
        self.keys = {u: f"key-{sc.name_of(u)}" for u in sc.UIDS}


class Mapping(unittest.TestCase):
    def test_page_round_trip(self):
        p = sc.path_of("team", "m0007")
        self.assertEqual(ab.page_of(p), ("team", "notes/m0007.md"))
        self.assertEqual(ab.memory_of("team", "notes/m0007.md"), p)
        self.assertIsNone(ab.memory_of("team", "_meta.md"))
        self.assertIsNone(ab.memory_of("team", "decisions/m0007.md"))
        v = {"kind": "fact", "topic": "kernel build", "importance": 3, "writer": "u1",
             "text": "x"}
        e = ab.page_entry(p, v)
        self.assertEqual(e["tags"], ["topic=kernel build", "importance=3", "writer=u1"])
        self.assertIn(ab.QUERY_TEXT, e["body"])

    def test_query_args(self):
        a = ab.query_args({"space": "ops", "filter": {"kind": "fact", "topic": "storage"},
                           "limit": 1000})
        self.assertEqual((a["kind"], a["tag"], a["limit"], a["project"]),
                         ("fact", "topic=storage", 100, "ops"))
        self.assertNotIn("tag", ab.query_args({"space": "ops", "filter": {"kind": "fact"},
                                               "limit": 10}))

    def test_grants(self):
        self.assertEqual(ab.grants("team", "contract"),
                         {2001: "write", 2002: "read", 2003: "read", 2004: "read"})
        self.assertEqual(set(ab.grants("team", "realistic").values()), {"write"})
        self.assertEqual(ab.grants("org", "contract"), {})     # open: no grants
        self.assertTrue(ab.is_open("org"))
        self.assertFalse(ab.is_open("team"))
        self.assertTrue(ab.inexpressible({"ev": "revoke_member", "space": "org", "who": 2001}))
        self.assertFalse(ab.inexpressible({"ev": "revoke_member", "space": "team",
                                           "who": 2004}))

    def test_grants_policy(self):
        mems = sc.memories(1, "S0", "realistic")
        pol, full = ab.GrantsPolicy(mems), sc.Policy(mems)
        p = next(x for x, m in sorted(mems.items()) if m["space"] == "team"
                 and m["owner"] == 2004)
        for ev in ({"ev": "revoke_item", "path": p}, {"ev": "share_item", "path": p,
                                                       "to": 2007}):
            pol.apply(ev)
            full.apply(ev)
        self.assertTrue(pol.readable(2002, p))       # no permission per page in ai-memory
        self.assertFalse(full.readable(2002, p))
        self.assertFalse(pol.readable(2007, p))
        ev = {"ev": "revoke_member", "space": "team", "who": 2004}
        pol.apply(ev)
        full.apply(ev)
        self.assertFalse(pol.readable(2004, p))      # a member removed loses their own pages
        self.assertTrue(full.readable(2004, p))      # the scenario keeps them the owner's


class GrantSources(unittest.TestCase):
    """The sidecar's audit-log source (journal 0409) against the stand-in: after every grant
    change, among page writes enough to need several pages of the log, it holds what the whole
    listing holds."""

    def test_audit_source_follows_the_listing(self):
        from aimemory_client import Client
        fake = FakeAiMemory()
        self.addCleanup(fake.close)
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "auth-token"), "w") as f:
            f.write(ROOT)
        srv = FakeServer(d, url=fake.url)
        srv.make_users()
        srv.seed(sc.memories(1, "S0", "contract"), "contract")
        users = {sc.name_of(u): u for u in sc.UIDS}
        root = Client(fake.url, ROOT)
        audit = side.AuditSource(root, ab.WORKSPACE, users, page=3)
        listing = side.ListingSource(root, ab.WORKSPACE, users)
        self.assertEqual(audit.read(), listing.read())
        self.assertIsNone(audit.read())                   # nothing changed

        def idle_is_one_row():
            """An idle poll is one request for the newest row only (journal 0409)."""
            del fake.audit_queries[:]
            self.assertIsNone(audit.read())
            self.assertEqual(fake.audit_queries, [(1, None)])
        idle_is_one_row()
        steps = [("revoke", 2004, "team"), ("grant", 2007, "ops"), ("revoke", 2002, "team"),
                 ("grant", 2004, "team"), ("revoke", 2006, "ops"), ("grant", 2002, "team")]
        writer = srv.client(2001)
        for i, (what, uid, space) in enumerate(steps):
            if what == "grant":
                srv.grant(uid, space, "read")
            else:
                srv.revoke(uid, space)
            for k in range(4 + i):        # page writes after the change, past one page of rows
                writer.tool("memory_write_page", dict(
                    ab.page_entry(sc.path_of("team", f"x{i}{k}"), {"kind": "fact"}),
                    workspace=ab.WORKSPACE, project="team"))
            got = audit.read()
            self.assertIsNotNone(got, (what, uid, space))
            want = listing.read()
            self.assertEqual({p: g for p, g in got[0].items() if g},
                             {p: g for p, g in want[0].items() if g}, (what, uid, space))
            idle_is_one_row()
        self.assertGreater(audit.counts["audit_reads"], 2 * len(steps))   # it paged
        self.assertEqual(audit.counts["project_reads"], len(steps))
        self.assertEqual(audit.counts["listing_reads"], 1)


class SidecarPure(unittest.TestCase):
    def test_front_matter_and_attrs(self):
        fm = side.front_matter(PAGE)
        self.assertEqual(fm["kind"], "procedure")
        self.assertEqual(fm["tags"], ["topic=kernel build", "importance=3", "writer=u1"])
        self.assertNotIn("username", fm)
        a = side.attrs_of(fm)
        self.assertEqual(a["v.kind"], b"\x01procedure")
        self.assertEqual(a["v.topic"], b"\x01kernel build")
        self.assertEqual(a["v.importance"][:1], b"\x03")
        self.assertEqual(sorted(a), ["v.importance", "v.kind", "v.topic", "v.writer"])
        self.assertEqual(side.front_matter("no front matter"), {})
        self.assertEqual(side.front_matter("---\ntags: [a=1, 'b=x']\n---\n")["tags"],
                         ["a=1", "b=x"])
        # the judge's typed attributes of the same value
        t = memfw.typed_attrs({"kind": "procedure", "topic": "kernel build", "importance": 3,
                               "writer": "u1"})
        self.assertEqual(t["v.importance"], [3, 3.0])

    def test_acl_plan(self):
        self.assertEqual(side.acl_plan([2001, 2002, 2003, 2004], {2001, 2002, 2003}),
                         ([2004], []))
        self.assertEqual(side.acl_plan([2005, 2006], {2005, 2006, 2007}), ([], [2007]))
        self.assertEqual(side.base_acl(0o2750), "u::rwx,g::r-x,o::---")
        listing = {"grants": [{"username": "u2", "workspace": "memfw", "project": "team",
                               "level": "read"},
                              {"username": "u9", "workspace": "memfw", "project": "team",
                               "level": "read"},
                              {"username": "u3", "workspace": "other", "project": "team",
                               "level": "read"}],
                   "workspace_grants": [{"username": "u8", "workspace": "memfw",
                                         "level": "read"}]}
        g, every = side.granted_by_project(listing, "memfw", {"u2": 2002, "u3": 2003,
                                                               "u8": 2008})
        self.assertEqual((g, every), ({"team": {2002}}, {2008}))

    def test_sidecar_config(self):
        class A:
            data_dir, poll_ms = "/d", 50
        cfg = ar.sidecar_config(A, type("S", (), {"url": "http://x"})())
        self.assertEqual(cfg["projects"]["u3"], {"gid": 2003, "members": [2003],
                                                 "open": False})
        self.assertTrue(cfg["projects"]["org"]["open"])
        self.assertEqual(cfg["projects"]["team"]["gid"], sc.GID["team"])
        self.assertEqual(cfg["projects"]["org"]["gid"], sc.GID["all"])
        self.assertEqual(cfg["users"]["u8"], 2008)


def judge(out):
    d = os.path.join(HERE, "..", "compare-mcp")
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import judge; "
            "print(json.dumps(judge.judge(sys.argv[2])))")
    r = subprocess.run([sys.executable, "-s", "-B", "-c", code, d, out], capture_output=True,
                       text=True, check=True)
    return json.loads(r.stdout)


class AppOpenLoop(unittest.TestCase):
    """The app back end, end to end against the stand-in server."""

    def _run(self, series):
        fake = FakeAiMemory()
        self.addCleanup(fake.close)
        d = tempfile.mkdtemp()
        data = os.path.join(d, "data")
        os.mkdir(data)
        with open(os.path.join(data, "auth-token"), "w") as f:
            f.write(ROOT)
        orig = ab.Server
        ab.Server = lambda data_dir, cli=None: FakeServer(data_dir, cli, url=fake.url)
        self.addCleanup(setattr, ab, "Server", orig)
        out = os.path.join(d, "run")
        with contextlib.redirect_stdout(io.StringIO()):
            ar.main(["run", "--backend", "app", "--data-dir", data, "--cli", "true",
                     "--series", series, "--scale", "S0", "--duration", "4", "--rate", "8",
                     "--mut-rate", "5", "--probe-window-s", "0.5", "--probe-period-ms", "5",
                     out])
        return fake, out

    def test_both_series(self):
        for series in sc.SERIES:
            fake, out = self._run(series)
            with open(os.path.join(out, "run.json")) as f:
                run = json.load(f)
            self.assertEqual(run["thread_errors"], {})
            self.assertEqual(run["adr_0064_option"], "default")
            self.assertGreater(run["inexpressible_events"], 0, series)
            pages = {p for (_, s), pr in fake.projects.items() for p in pr["pages"]}
            self.assertTrue(pages)
            self.assertEqual(fake.projects[("memfw", "team")]["creator"], "u1")
            s = judge(out)
            # judged by ai-memory's grants, the server is exact
            self.assertEqual((s["leaks"], s["misses"]), (0, 0), series)
            self.assertGreater(s["windows"]["revoke"]["events"] + s["windows"]["grant"]["events"],
                               0, series)
            # judged by the scenario's policy, the per-item events it cannot express change
            # readability that the run's oracle left alone; their leaks are counted there
            pol = out + "-policy"
            ar.main(["repolicy", out, pol])
            judge(pol)
            flips = 0
            with open(os.path.join(out, "mutations.jsonl")) as a, \
                    open(os.path.join(pol, "mutations.jsonl")) as b:
                for x, y in zip(a, b):
                    x, y = json.loads(x), json.loads(y)
                    if x["inexpressible"] and x["post"] != y["post"]:
                        flips += 1
            self.assertGreater(flips, 0, series)

    def test_refusal_is_eacces(self):
        fake = FakeAiMemory()
        self.addCleanup(fake.close)
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "auth-token"), "w") as f:
            f.write(ROOT)
        srv = FakeServer(d, url=fake.url)
        srv.make_users()
        srv.seed(sc.memories(1, "S0", "contract"), "contract")
        app = ab.AimApp(srv, "contract")
        names, err = app.query(2002, {"space": "u1", "filter": {"kind": "fact"}, "limit": 10})
        self.assertEqual((names, err), ([], "EACCES"))
        names, err = app.query(2002, {"space": "team", "filter": {"kind": "fact"},
                                      "limit": 10})
        self.assertIsNone(err)
        self.assertTrue(all(n.startswith("team/") for n in names))
        self.assertEqual(app.get(2002, "u1/m0000.json"), "EACCES")
        w = ab._Writes(srv, "contract")
        self.assertIsNone(w.apply({"ev": "revoke_member", "space": "team", "who": 2004}, None))
        self.assertEqual(app.query(2004, {"space": "team", "filter": {"kind": "fact"},
                                          "limit": 10})[1], "EACCES")


class DryRun(unittest.TestCase):
    def test_plan_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd()
            os.chdir(d)
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    ar.main(["plan", "--dry-run", "--series", "realistic"])
                self.assertIn("no realization in ai-memory", buf.getvalue())
                self.assertEqual(os.listdir(d), [])
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
