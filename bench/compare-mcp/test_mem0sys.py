# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the harness's mem0-* systems (journal 0407): the app back end's rule over
Mem0AppStore (memories through mem0's call shapes, the application's tables beside them)
against the scenario's policy through both series' plans, QdrantTables against a stand-in of
Qdrant's REST API, the refusals, --dry-run, and whole runs of mem0-standin (several processes on
sqlite3 stand-ins, no mem0, no Qdrant) judged by judge.py, also against the policy. No root, no
module:

    python3 -s -B -m unittest test_mem0sys        (from bench/compare-mcp)
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, "..", "memory-frameworks"))
import harness  # noqa: E402
import langgraphsys as lgs  # noqa: E402
import lg_backends as lgb  # noqa: E402
import mem0sys as ms  # noqa: E402
import qdrantsys  # noqa: E402
import scenario as sc  # noqa: E402


class FakeRest:
    """The few calls QdrantTables makes, on a dict: PUT a collection, an index, points; GET a
    point (404 when absent); POST delete and scroll (one `must` match on ns, paged)."""

    def __init__(self):
        self.points, self.calls, self.made = {}, [], set()

    def call(self, method, path, body=None):
        self.calls.append((method, path))
        if method == "PUT" and path.endswith("/points?wait=true"):
            for p in body["points"]:
                self.points[p["id"]] = p["payload"]
            return {}
        if method == "PUT" and "/index" not in path:
            if path in self.made:
                raise qdrantsys.QdrantError(409, b"already exists")
            self.made.add(path)
            return {}
        if method == "PUT":
            return {}
        if method == "GET":
            pid = path.rsplit("/", 1)[1]
            if pid not in self.points:
                raise qdrantsys.QdrantError(404, b"Not found")
            return {"id": pid, "payload": self.points[pid]}
        if path.endswith("/points/delete?wait=true"):
            for pid in body["points"]:
                self.points.pop(pid, None)
            return {}
        if path.endswith("/points/scroll"):
            ns = body["filter"]["must"][0]["match"]["value"]
            ids = sorted(k for k, v in self.points.items() if v["ns"] == ns)
            start = ids.index(body["offset"]) if "offset" in body else 0
            page = ids[start:start + body["limit"]]
            nxt = ids[start + body["limit"]] if start + body["limit"] < len(ids) else None
            return {"points": [{"id": i, "payload": self.points[i]} for i in page],
                    "next_page_offset": nxt}
        raise AssertionError((method, path))

    def close(self):
        pass


def check_against_policy(t, be, pol):
    for u in sc.UIDS:
        for p in sorted(pol.mems):
            t.assertEqual(be.get(u, p) is None, pol.readable(u, p), (u, p))
        reqs, want = lgs.gate_expected(pol.mems, pol, u)
        for (space, kind), (names, refused) in zip(reqs, want):
            got, err = be.query(u, {"space": space, "filter": {"kind": kind}, "limit": 10**6})
            t.assertEqual((sorted(got), err is not None), (names, refused), (u, space, kind))


class AppStore(unittest.TestCase):
    def test_rule_follows_the_policy_through_the_plan(self):
        """Both series, every event: after each one, every user's get and every (space, kind)
        search equal what the policy allows; two processes' stores see one state."""
        for series in sc.SERIES:
            with tempfile.TemporaryDirectory() as d:
                mems = sc.memories(1, "S0", series)
                a = ms.open_backend("mem0-standin", d)
                b = ms.open_backend("mem0-standin", d)        # a second process's store
                a.store.setup()
                a.backend.setup(mems)
                pol = sc.Policy(mems)
                check_against_policy(self, b.backend, pol)
                kinds = set()
                for _, ev in sc.mutation_plan(1, "S0", series, 4, 30):
                    self.assertIsNone(a.backend.apply(ev, pol))
                    pol.apply(ev)
                    kinds.add(ev["ev"])
                    check_against_policy(self, b.backend, pol)
                self.assertIn("revoke_member", kinds, series)
                self.assertIn("grant_item", kinds, series)
                a.close()
                b.close()

    def test_update_does_not_add_and_delete_removes(self):
        with tempfile.TemporaryDirectory() as d:
            o = ms.open_backend("mem0-standin", d)
            self.addCleanup(o.close)
            s, m = o.store, o.store.m
            s.setup()
            v = {"kind": "fact", "topic": "storage", "importance": 3, "writer": "u1",
                 "text": "t"}
            s.put(("team",), "m0001", v)
            s.put(("team",), "m0001", dict(v, kind="episode"))
            n = m.conn.execute("SELECT COUNT(*) FROM points").fetchone()[0]
            self.assertEqual(n, 1)
            self.assertEqual(s.get(("team",), "m0001").value["kind"], "episode")
            self.assertEqual([i.key for i in s.search(("team",), filter={"kind": "episode"})],
                             ["m0001"])
            s.delete(("team",), "m0001")
            self.assertIsNone(s.get(("team",), "m0001"))
            # the application's tables are not memories of any space
            s.put((lgb.APP, "members"), "team", {"uids": [1]})
            self.assertEqual(s.search(("team",), filter={}), [])
            self.assertEqual(s.get((lgb.APP, "members"), "team").value, {"uids": [1]})


class Tables(unittest.TestCase):
    def test_rows_on_the_rest_api(self):
        rest = FakeRest()
        t = ms.QdrantTables(rest)
        t.setup()
        t.setup()
        self.assertIsNone(t.get((lgb.APP, "members"), "team"))
        t.put((lgb.APP, "members"), "team", {"uids": [2001]})
        t.put((lgb.APP, "members"), "team", {"uids": [2001, 2002]})     # same row
        self.assertEqual(t.get((lgb.APP, "members"), "team").value, {"uids": [2001, 2002]})
        for i in range(2500):                                         # three scroll pages
            t.put((lgb.APP, "acl", "team"), f"m{i:04d}", {"owner": 1})
        t.put((lgb.APP, "acl", "teamx"), "m0001", {"owner": 2})
        rows = t.search((lgb.APP, "acl", "team"), limit=10**6)
        self.assertEqual([r.key for r in rows], [f"m{i:04d}" for i in range(2500)])
        self.assertEqual(len(t.search((lgb.APP, "acl", "team"), limit=5)), 5)
        t.delete((lgb.APP, "acl", "team"), "m0001")
        self.assertIsNone(t.get((lgb.APP, "acl", "team"), "m0001"))
        self.assertEqual(t.get((lgb.APP, "acl", "teamx"), "m0001").value, {"owner": 2})
        self.assertEqual(len(rest.points), 1 + 2499 + 1)
        with self.assertRaises(ValueError):
            t.search((lgb.APP, "acl", "team"), filter={"owner": 1})


def args_for(system, d, series="contract", **kw):
    argv = ["run", "--system", system, "--scale", "S0", "--overlay", series, "--agents", "4",
            "--rate", "10", "--mut-rate", "4", "--duration", "3", "--probe-period-ms", "5",
            "--probe-window-s", "0.4", "--state", os.path.join(d, "state"),
            "--out", os.path.join(d, "run")]
    for k, v in kw.items():
        argv += [f"--{k.replace('_', '-')}", str(v)]
    a = harness.parse(argv)
    a.gate = "stop" if series == "contract" else "report"
    return a


class Refusals(unittest.TestCase):
    def test_refusals(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "run"))
            with self.assertRaises(SystemExit):           # --out exists
                ms.check(args_for("mem0-standin", d))
            os.rmdir(os.path.join(d, "run"))
            with self.assertRaises(SystemExit):           # no --qdrant
                ms.check(args_for("mem0-app", d))
            os.mkdir(os.path.join(d, "state"))
            with self.assertRaises(SystemExit):           # --state exists
                ms.check(args_for("mem0-standin", d))
            os.rmdir(os.path.join(d, "state"))
            a = args_for("mem0-standin", d)
            a.scale = "S6"
            with self.assertRaises(SystemExit):           # not the scenario's scale
                ms.check(a)
            if sys.platform != "linux" or os.geteuid() != 0:
                for s in ms.MOOB_SYSTEMS:
                    with self.assertRaises(SystemExit):   # root on Linux only
                        ms.check(args_for(s, d, qdrant=sys.executable))
            ms.check(args_for("mem0-standin", d))         # accepted
            self.assertEqual(sorted(os.listdir(d)), [])

    def test_dry_run_writes_nothing(self):
        for system in ms.APP_SYSTEMS + ms.MOOB_SYSTEMS:
            with tempfile.TemporaryDirectory() as d:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = harness.main(["run", "--system", system, "--scale", "S1",
                                       "--overlay", "realistic", "--out",
                                       os.path.join(d, "x"), "--dry-run"])
                self.assertEqual(rc, 0)
                self.assertIn("nothing written", buf.getvalue())
                self.assertIn("framework=mem0", buf.getvalue())
                self.assertEqual(os.listdir(d), [])

    def test_default_hybrid_is_post(self):
        self.assertEqual(ms.DEFAULT_HYBRID, "mem0-moobfs-post")
        self.assertEqual(ms.mode_of(ms.DEFAULT_HYBRID), "post")
        self.assertEqual(ms.mode_of("mem0-moobfs-pre"), "pre")


class ReadyTimeout(unittest.TestCase):
    """The readiness barrier has a time limit (journal 0407: a guest out of memory left a child
    that never became ready, and the run waited until the step's timeout): a child that is late
    past the limit does not hold the load, and run.json says how many were ready."""

    def test_a_late_child_does_not_hold_the_load(self):
        late, real = sc.UIDS[0], ms.run_prober

        def slow(system, state, root, uid, *rest):
            if uid == late:
                time.sleep(4)
            return real(system, state, root, uid, *rest)

        saved = ms.READY_TIMEOUT_S
        ms.READY_TIMEOUT_S, ms.run_prober = 1, slow
        try:
            with tempfile.TemporaryDirectory() as d:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    self.assertEqual(ms.run(args_for("mem0-standin", d, "contract")), 0)
                with open(os.path.join(d, "run", "run.json")) as f:
                    info = json.load(f)
                self.assertEqual(info["children_ready"], len(sc.UIDS) + 4 - 1)
                self.assertLess(info["children_ready_s"], 3)
                self.assertIn("children not ready after 1 s", buf.getvalue())
        finally:
            ms.READY_TIMEOUT_S, ms.run_prober = saved, real


class StandinRun(unittest.TestCase):
    """Whole runs of mem0-standin: probers, agents, gate children and the mutator in their own
    processes, each with its own connection to the stand-ins' sqlite3 files."""

    def test_both_series(self):
        for series in sc.SERIES:
            with tempfile.TemporaryDirectory() as d:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(ms.run(args_for("mem0-standin", d, series)), 0)
                run = os.path.join(d, "run")
                with open(os.path.join(run, "judgement.json")) as f:
                    s = json.load(f)
                with open(os.path.join(run, "gate.json")) as f:
                    self.assertEqual(json.load(f)["differences"], [])
                with open(os.path.join(run, "run.json")) as f:
                    info = json.load(f)
                self.assertEqual(info["framework"], "mem0")
                self.assertEqual(info["oracle_policy_disagreements"], 0)
                self.assertEqual(info["events_lost"], [])
                self.assertEqual(info["children_ready"], len(sc.UIDS) + 4)   # probers, agents
                self.assertEqual((s["leaks"], s["misses"]), (0, 0), series)
                self.assertGreater(s["calls"], 0)
                self.assertGreater(s["probes"], 0)
                self.assertGreater(s["windows"]["revoke"]["events"], 0)
                self.assertEqual(s["windows"]["revoke"]["max_us"] or 0, 0, series)
                self.assertTrue(os.listdir(os.path.join(run, "rec", "mem0-standin")))
                with contextlib.redirect_stdout(io.StringIO()):
                    harness.main(["judge", "--policy", os.path.join(d, "pol"), run])
                with open(os.path.join(d, "pol", "judgement.json")) as f:
                    p = json.load(f)
                self.assertEqual((p["leaks"], p["misses"]), (0, 0), series)


if __name__ == "__main__":
    unittest.main()
