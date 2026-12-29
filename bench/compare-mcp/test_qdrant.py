# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the `qdrant` back end (qdrantsys.py, phase 4, journal 0391), against a
stand-in for Qdrant's HTTP server written here from Qdrant's documented REST API (collections,
payload indexes, upsert, delete by filter, scroll with filter, offset and order_by). No root, no
Linux, no Qdrant; two tests need Linux (the broker's SO_PEERCRED and the sync agent on a scratch
tree) and are skipped elsewhere:

    python3 -I bench/compare-mcp/test_qdrant.py
"""
import errno
import http.server
import json
import os
import random
import socket
import struct
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402
import harness  # noqa: E402
import overlay as ov  # noqa: E402
import qdrantsys as qs  # noqa: E402
from backends import matches  # noqa: E402
from test_harness import fake_manifest  # noqa: E402

KEY = "test-key"


# ---- a stand-in for Qdrant's REST API -----------------------------------------------------------
def _cond(c, pid, pl):
    if "has_id" in c:
        return pid in c["has_id"]
    if any(k in c for k in ("must", "should", "must_not")):
        return _filter(c, pid, pl)
    v = pl.get(c["key"])
    vals = v if isinstance(v, list) else ([] if v is None else [v])
    if "match" in c:
        return c["match"]["value"] in vals
    if "range" in c:
        # bounds as 64-bit floats, so an integer above 2^53 is rounded: what Qdrant 1.21.0's
        # answers in the guest looked like (journal 0391); match on an integer stays exact
        r = {k: float(v) for k, v in c["range"].items()}
        return any(isinstance(x, (int, float)) and r.get("gte", x) <= x <= r.get("lte", x)
                   and ("gt" not in r or x > r["gt"]) and ("lt" not in r or x < r["lt"])
                   for x in vals)
    raise ValueError(f"condition {c}")


def _filter(f, pid, pl):
    if not f:
        return True
    if not all(_cond(c, pid, pl) for c in f.get("must", [])):
        return False
    if f.get("should") and not any(_cond(c, pid, pl) for c in f["should"]):
        return False
    return not any(_cond(c, pid, pl) for c in f.get("must_not", []))


class FakeQdrant:
    """Points in a dict; ties of order_by broken in a seeded random order (Qdrant does not
    document how it breaks them), so the broker's exact tie handling is tested."""

    def __init__(self):
        self.points, self.indexes, self.collection = {}, {}, None
        self.unauthorized = 0
        self.rng = random.Random(5)
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            # one segment per response: headers and body written apart stalled the tests on
            # Linux's loopback (Nagle's algorithm meeting delayed acknowledgement)
            wbufsize = 1 << 16
            disable_nagle_algorithm = True

            def log_message(self, *a):
                pass

            def _do(self):
                n = int(self.headers.get("content-length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                if self.headers.get("api-key") != KEY:
                    fake.unauthorized += 1
                    return self._send(401, {"status": {"error": "Must provide an API key"}})
                try:
                    res = fake.handle(self.command, self.path.split("?")[0], body)
                except (KeyError, ValueError) as e:
                    return self._send(400, {"status": {"error": str(e)}})
                return self._send(200, {"result": res, "status": "ok", "time": 0})

            def _send(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_PUT = do_POST = _do

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def handle(self, method, path, body):
        parts = path.strip("/").split("/")
        if parts == ["collections"]:
            return {"collections": [] if self.collection is None else [{"name": self.collection}]}
        name = parts[1]
        if len(parts) == 2 and method == "PUT":
            if body["vectors"]["size"] != 4:
                raise ValueError("vector size")
            self.collection = name
            return True
        if name != self.collection:
            raise KeyError(f"no collection {name}")
        if parts[2:] == ["index"]:
            self.indexes[body["field_name"]] = body["field_schema"]
            return {"status": "completed"}
        if parts[2:] == ["points"] and method == "PUT":
            for p in body["points"]:
                if len(p["vector"]) != 4:
                    raise ValueError("vector")
                self.points[p["id"]] = dict(p["payload"])
            return {"status": "completed"}
        if parts[2:] == ["points", "delete"]:
            for pid in [k for k, pl in self.points.items() if _filter(body["filter"], k, pl)]:
                del self.points[pid]
            return {"status": "completed"}
        if parts[2:] == ["points", "scroll"]:
            return self.scroll(body)
        raise KeyError(path)

    def scroll(self, body):
        hits = [(k, pl) for k, pl in self.points.items() if _filter(body.get("filter"), k, pl)]
        limit = body.get("limit", 10)
        ob = body.get("order_by")
        if ob:
            key = ob["key"] if isinstance(ob, dict) else ob
            if self.indexes.get(key) not in ("integer", "float", "datetime"):
                raise ValueError(f"order_by needs a range index on {key}")
            if "offset" in body:
                raise ValueError("offset with order_by")
            hits = [h for h in hits if isinstance(h[1].get(key), int)]
            tie = {k: self.rng.random() for k, _ in hits}
            desc = isinstance(ob, dict) and ob.get("direction") == "desc"
            hits.sort(key=lambda h: (-h[1][key] if desc else h[1][key], tie[h[0]]))
            page, nxt = hits[:limit], None
        else:
            hits.sort()
            if body.get("offset") is not None:
                hits = [h for h in hits if h[0] >= body["offset"]]
            page = hits[:limit]
            nxt = hits[limit][0] if len(hits) > limit else None
        want = body.get("with_payload", True)
        return {"points": [{"id": k, "payload": pl if want is True else
                            {f: pl[f] for f in want if f in pl}} for k, pl in page],
                "next_page_offset": nxt}


# ---- the tree as on disk, and an independent model of who reads what ----------------------------
def disk_perm(p):
    """(uid, gid, mode, raw ACL) of an overlay Perm as the kernel stores it: with an ACL, the
    mode's group bits are the mask."""
    if not p.acl:
        return (p.uid, p.gid, p.mode, None)
    mask = (p.mode >> 3) & 7
    for v in p.acl.values():
        mask |= v
    return (p.uid, p.gid, (p.mode & ~0o070) | (mask << 3), ov.acl_xattr(p.mode, p.acl))


def model_may(u, groups, p, want):
    """acl(5)'s access check on the overlay's nominal Perm, written apart from qdrantsys.may."""
    if u == p.uid:
        bits = (p.mode >> 6) & 7
    elif p.acl:
        mask = (p.mode >> 3) & 7
        for v in p.acl.values():
            mask |= v
        if u in p.acl:
            bits = p.acl[u] & mask
        elif p.gid in groups:
            bits = (p.mode >> 3) & 7 & mask
        else:
            bits = p.mode & 7
    elif p.gid in groups:
        bits = (p.mode >> 3) & 7
    else:
        bits = p.mode & 7
    return bits & want == want


class Model:
    def __init__(self, entries, perms):
        self.entries, self.perms = entries, perms
        self.ino = {e.path: 5000 + 3 * e.index for e in entries}

    def readable(self, u, path):
        g = set(common.groups_of(u))
        if not model_may(u, g, self.perms[""], 1):
            return False
        parts = path.split("/")
        for i in range(1, len(parts)):
            if not model_may(u, g, self.perms["/".join(parts[:i])], 5):
                return False
        return model_may(u, g, self.perms[path], 4)

    def opens(self, u, dom):
        g = set(common.groups_of(u))
        return model_may(u, g, self.perms[""], 1) and model_may(u, g, self.perms[dom], 4)

    def answer(self, u, op, dom, scope, terms, order, limit):
        if not self.opens(u, dom):
            return None
        base = f"{dom}/{scope}/" if scope else f"{dom}/"
        hits = []
        for e in self.entries:
            if not e.path.startswith(base) or not self.readable(u, e.path):
                continue
            vals = {n: common.encode(t, v) for n, (t, v) in e.attrs.items()}
            if matches(terms, vals):
                hits.append(e)
        if order:
            hits.sort(key=lambda e: (e.attrs["created"][1], self.ino[e.path]), reverse=True)
            return [e.path for e in hits[:limit]]
        return sorted(e.path for e in hits)


def load(fake, entries, perms):
    """The collection as the sync agent's scan would leave it, through the real REST client."""
    rest = qs.Rest("127.0.0.1", fake.port, KEY)
    qs.create_collection(rest)
    dirs = {d: disk_perm(p) for d, p in perms.items() if d not in {e.path for e in entries}}
    rd = qs.Readers(dirs)
    model_ino = Model(entries, perms).ino
    pts = [qs.dir_point(100 + i, d, rd) for i, d in enumerate(sorted(dirs)) if d]
    for e in entries:
        attrs = {n: common.encode(t, v) for n, (t, v) in e.attrs.items()}
        pts.append(qs.file_point(model_ino[e.path], e.path, disk_perm(perms[e.path]), attrs, rd))
    qs.upsert(rest, pts)
    return rest


def tied_tree(kind):
    entries = ov.parse_manifest(fake_manifest(1000))
    ov.add_tags(entries, 1)
    # ties of created, which order_by does not order: every third file takes its predecessor's
    for a, b in zip(entries[::3], entries[1::3]):
        b.attrs["created"] = a.attrs["created"]
    return entries, ov.compute_overlay(kind, entries, 1)


def gate_answer(rest, u, req):
    op, dom, scope, terms, order, limit = req
    if op == "Q5":
        names, cur = [], None
        while True:
            r = qs.answer(rest, u, {"dom": dom, "terms": terms, "limit": limit, "cursor": cur})
            if "err" in r:
                return None
            names += r["names"]
            cur = r["cursor"]
            if cur is None:
                return sorted(names)
    r = qs.answer(rest, u, {"dom": dom, "terms": terms, "order": order, "limit": limit,
                            "scope": scope})
    if "err" in r:
        return None
    return r["names"] if order else sorted(r["names"])


class Gate(unittest.TestCase):
    """The gate's queries (harness.gate_requests) for every user, both overlays, against the
    independent model: what the correctness gate checks against the floor in a guest."""

    def check(self, kind):
        entries, perms = tied_tree(kind)
        fake = FakeQdrant()
        try:
            rest = load(fake, entries, perms)
            m = Model(entries, perms)
            reqs = harness.gate_requests(perms)
            nonempty = refused = 0
            for u in common.UIDS:
                for req in reqs:
                    want = m.answer(u, *req) if req[0] != "Q5" else \
                        m.answer(u, "Q5", req[1], None, req[3], None, None)
                    got = gate_answer(rest, u, req)
                    self.assertEqual(got, want, (kind, u, req))
                    nonempty += bool(want)
                    refused += want is None
            self.assertGreater(nonempty, 100)
            self.assertGreater(refused, 10)
            self.assertEqual(fake.unauthorized, 0)
            rest.close()
        finally:
            fake.close()

    def test_contract(self):
        self.check("contract")

    def test_realistic(self):
        self.check("realistic")

    def test_reader_condition_is_what_keeps_answers_apart(self):
        """Without must: readers = uid the realistic answers leak (a negative check)."""
        entries, perms = tied_tree("realistic")
        fake = FakeQdrant()
        orig = qs.build_filter
        try:
            rest = load(fake, entries, perms)
            m = Model(entries, perms)

            def no_readers(uid, domain, terms, scope=None):
                f = orig(uid, domain, terms, scope)
                f["must"] = f["must"][1:]
                return f
            qs.build_filter = no_readers
            leaked = 0
            for u in common.UIDS:
                for req in harness.gate_requests(perms):
                    if req[0] != "Q1":
                        continue
                    got = gate_answer(rest, u, req) or []
                    leaked += len(set(got) - set(m.answer(u, *req) or []))
            self.assertGreater(leaked, 0)
            rest.close()
        finally:
            qs.build_filter = orig
            fake.close()

    def test_every_filter_names_the_caller_first(self):
        for terms in ([["kind", "==", "s", "note"]], [["created", "exists", None, None]],
                      [["tags", "prefix", "s", "proj-"]], []):
            f = qs.build_filter(2003, "ns4", terms, "a01")
            self.assertEqual(f["must"][0], {"key": "readers", "match": {"value": "2003"}})
            self.assertIn({"key": "domain", "match": {"value": "ns4"}}, f["must"])
        for bad in ([["kind", "prefix", "s", "no"]], [["score", "==", "i", 3]],
                    [["tags", "prefix", "s", ""]]):
            with self.assertRaises(qs.Refused):
                qs.build_filter(2003, "ns4", bad)

    def test_pages_and_errors(self):
        entries, perms = tied_tree("contract")
        fake = FakeQdrant()
        try:
            rest = load(fake, entries, perms)
            u, terms = 2007, [["kind", "==", "s", "note"]]
            whole = qs.answer(rest, u, {"dom": "ns6", "terms": terms})["names"]
            pages, cur = [], None
            while True:
                r = qs.answer(rest, u, {"dom": "ns6", "terms": terms, "limit": 7, "cursor": cur})
                self.assertLessEqual(len(r["names"]), 7)
                pages += r["names"]
                cur = r["cursor"]
                if cur is None:
                    break
            self.assertEqual(pages, whole)
            self.assertGreater(len(whole), 7)
            self.assertEqual(qs.answer(rest, u, {"dom": "nope", "terms": terms}),
                             {"err": errno.ENOENT})
            self.assertEqual(qs.answer(rest, 2002, {"dom": "ns0", "terms": terms}),
                             {"err": errno.EACCES})
            self.assertEqual(qs.answer(rest, u, {"dom": "ns6", "terms": terms,
                                                 "order": ["created", "time", True],
                                                 "limit": 5, "cursor": 3}),
                             {"err": errno.EINVAL})
            bad = qs.Rest("127.0.0.1", fake.port, "wrong")
            with self.assertRaises(qs.QdrantError) as cm:
                qs.answer(bad, u, {"dom": "ns6", "terms": terms})
            self.assertEqual(cm.exception.status, 401)
            bad.close()
            rest.close()
        finally:
            fake.close()


class Rule(unittest.TestCase):
    def test_may_against_the_model_on_the_realistic_overlay(self):
        entries, perms = tied_tree("realistic")
        n_acl = 0
        for path, p in perms.items():
            n_acl += bool(p.acl)
            for u in common.UIDS:
                g = set(common.groups_of(u))
                for want in (4, 1, 5):
                    self.assertEqual(qs.may(u, g, disk_perm(p), want),
                                     model_may(u, g, p, want), (path, u, want))
        self.assertGreater(n_acl, 3)

    def test_points(self):
        rd = qs.Readers({"": (0, 0, 0o755, None), "ns6": (0, 0, 0o755, None),
                         "ns6/a": (2001, 2001, 0o700, None)})
        attrs = {"kind": common.encode(common.T_STRING, "note"),
                 "tags": common.encode(common.T_STRING, "proj-03"),
                 "created": common.encode(common.T_TIME, 17),
                 "score": common.encode(common.T_INT64, 5)}
        pt = qs.file_point(9, "ns6/a/m.md", (2001, 2001, 0o644, None), attrs, rd)
        pl = pt["payload"]
        self.assertEqual(pt["id"], 9)
        self.assertEqual(pt["vector"], [1.0, 0.0, 0.0, 0.0])
        self.assertEqual(pl["readers"], ["2001"])
        self.assertEqual(pl["anc"], ["ns6", "ns6/a"])
        self.assertEqual(pl["tags_pfx"][:3], ["p", "pr", "pro"])
        self.assertIn("proj-03", pl["tags_pfx"])
        self.assertEqual(pl["created"], 17)
        self.assertNotIn("score", pl)          # not a string: matched only by exists
        self.assertEqual(pl["present"], ["created", "kind", "score", "tags"])
        self.assertEqual(qs.dir_point(3, "ns6", rd)["payload"]["openers"],
                         [str(u) for u in common.UIDS])


class Fanotify(unittest.TestCase):
    def test_parse(self):
        fh = struct.pack("=Ii", 8, 1) + b"ABCDEFGH"
        info = struct.pack("=BBH", 2, 0, 4 + 8 + len(fh) + 6) + b"\0" * 8 + fh + b"x.md\0\0"
        ev = struct.pack("=IBBHQii", 24 + len(info), 3, 0, 24, 0x4, -1, 77) + info
        got = qs.parse_fanotify(ev + ev)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0], (0x4, [(2, fh, b"x.md")]))


class ClientTree(unittest.TestCase):
    """The client names the tree its agent lists and reads (agents.run_agent uses be.tree since
    phase 3; phase 4 lacked it when it was rebased on phases 2 and 3, journal 0391)."""

    def test_client_keeps_the_lower(self):
        import backends
        with tempfile.TemporaryDirectory(dir="/tmp") as d:
            os.makedirs(os.path.join(d, "sock"))
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(os.path.join(d, "sock", "broker.sock"))
            srv.listen(1)
            old = qs.Client.state
            qs.configure(d)
            try:
                be = backends.SYSTEMS["qdrant"]("/lower")
                self.assertEqual(be.tree, "/lower")
                be.s.close()
            finally:
                qs.configure(old)
                srv.close()


@unittest.skipUnless(sys.platform == "linux", "SO_PEERCRED and user xattrs: Linux only")
class OnLinux(unittest.TestCase):
    def test_broker_takes_the_uid_from_the_socket(self):
        entries, perms = tied_tree("contract")
        fake = FakeQdrant()
        d = tempfile.mkdtemp()
        try:
            load(fake, entries, perms).close()
            sock = os.path.join(d, "b.sock")
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(r)
                try:
                    qs.serve_broker(("127.0.0.1", fake.port, KEY), sock,
                                    os.path.join(d, "s.json"), w)
                finally:
                    os._exit(0)
            os.close(w)
            self.assertEqual(os.read(r, 16), b"ready\n")
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(sock)
            f = s.makefile("rwb")
            # the caller (this test's uid, not one of the overlay's) claims to be u7
            f.write(json.dumps({"dom": "ns6", "terms": [], "uid": 2007}).encode() + b"\n")
            f.flush()
            self.assertEqual(json.loads(f.readline()), {"err": errno.EACCES})
            s.close()
            os.kill(pid, 15)
            os.waitpid(pid, 0)
        finally:
            fake.close()

    def test_sync_agent_on_a_scratch_tree(self):
        fake = FakeQdrant()
        lower = tempfile.mkdtemp()
        try:
            os.chmod(lower, 0o755)
            for p in ("ns6/a/one.md", "ns6/a/two.md", "ns6/b/three.md"):
                full = os.path.join(lower, p)
                os.makedirs(os.path.dirname(full), mode=0o755, exist_ok=True)
                with open(full, "w") as fh:
                    fh.write("x")
                os.chmod(full, 0o644)
                try:
                    os.setxattr(full, common.XATTR_PREFIX + "kind",
                                common.encode(common.T_STRING, "note"))
                except OSError as e:
                    self.skipTest(f"no user xattrs here: {e}")
            rest = qs.Rest("127.0.0.1", fake.port, KEY)
            qs.create_collection(rest)
            sy = qs.Sync(lower, rest)
            pts = []
            sy.walk("", pts)
            qs.upsert(rest, pts)
            everyone = [str(u) for u in common.UIDS]

            def readers(path):
                got = [pl for pl in fake.points.values() if pl["path"] == path]
                return got[0].get("readers") if got else None
            self.assertEqual(readers("ns6/a/one.md"), everyone)
            os.chmod(os.path.join(lower, "ns6/a/one.md"), 0o600)
            sy.apply({"ns6/a/one.md"})
            self.assertEqual(readers("ns6/a/one.md"), [])
            os.chmod(os.path.join(lower, "ns6/a"), 0o700)
            sy.apply({"ns6/a"})
            self.assertEqual(readers("ns6/a/two.md"), [])
            os.chmod(os.path.join(lower, "ns6/a"), 0o755)
            sy.apply({"ns6/a"})
            self.assertEqual(readers("ns6/a/two.md"), everyone)
            os.rename(os.path.join(lower, "ns6/a/two.md"), os.path.join(lower, "ns6/b/three.md"))
            sy.apply({"ns6/a/two.md", "ns6/b/three.md"})
            self.assertIsNone(readers("ns6/a/two.md"))
            self.assertEqual(sum(pl["path"] == "ns6/b/three.md" for pl in fake.points.values()),
                             1)
            os.unlink(os.path.join(lower, "ns6/b/three.md"))
            sy.apply({"ns6/b/three.md"})
            self.assertIsNone(readers("ns6/b/three.md"))
            sy.apply(set(), overflow=True)
            self.assertEqual(sorted(pl["path"] for pl in fake.points.values()),
                             ["ns6", "ns6/a", "ns6/a/one.md", "ns6/b"])
            rest.close()
        finally:
            fake.close()
            for dp, dn, fn in os.walk(lower, topdown=False):
                for n in fn:
                    os.unlink(os.path.join(dp, n))
                for n in dn:
                    os.chmod(os.path.join(dp, n), 0o700)
                    os.rmdir(os.path.join(dp, n))
            os.rmdir(lower)


if __name__ == "__main__":
    unittest.main(verbosity=1)
