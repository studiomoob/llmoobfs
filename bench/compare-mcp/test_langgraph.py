# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the harness's langgraph-* systems (journal 0397): the app back end's rule
with its tables in the store against the scenario's policy, the gate's expectations, the
refusals, --dry-run, and whole runs of langgraph-standin (several processes on one sqlite3
file, no LangGraph) judged by judge.py, also against the policy. No root, no module:

    python3 -I bench/compare-mcp/test_langgraph.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, ".."))
import harness  # noqa: E402
import langgraphsys as lgs  # noqa: E402
import lg_backends as lgb  # noqa: E402
import scenario as sc  # noqa: E402


class StoreAcl(unittest.TestCase):
    def check_against_policy(self, be, pol):
        for u in sc.UIDS:
            for p in sorted(pol.mems):
                self.assertEqual(be.get(u, p) is None, pol.readable(u, p), (u, p))
            reqs, want = lgs.gate_expected(pol.mems, pol, u)
            for (space, kind), (names, refused) in zip(reqs, want):
                got, err = be.query(u, {"space": space, "filter": {"kind": kind},
                                        "limit": 10**6})
                self.assertEqual((sorted(got), err is not None), (names, refused),
                                 (u, space, kind))

    def test_rule_follows_the_policy_through_the_plan(self):
        """Both series, every event of the plan: after each one, every user's get and every
        (space, kind) search equal what the policy allows."""
        for series in sc.SERIES:
            mems = sc.memories(1, "S0", series)
            be, pol = lgb.StoreAclBackend(lgb.DictStore()), sc.Policy(mems)
            be.setup(mems)
            self.check_against_policy(be, pol)
            kinds = set()
            for _, ev in sc.mutation_plan(1, "S0", series, 4, 30):
                self.assertIsNone(be.apply(ev, pol))
                pol.apply(ev)
                kinds.add(ev["ev"])
                self.check_against_policy(be, pol)
            self.assertIn("revoke_member", kinds, series)
            self.assertIn("grant_item", kinds, series)

    def test_limit_and_reserved_namespace(self):
        mems = sc.memories(1, "S0", "contract")
        be = lgb.StoreAclBackend(lgb.DictStore())
        be.setup(mems)
        got, err = be.query(2001, {"space": "team", "filter": {}, "limit": 3})
        self.assertEqual((len(got), err), (3, None))
        self.assertTrue(all(p.startswith("team/") for p in got))
        # the application's tables are not memories of any space
        got, err = be.query(2001, {"space": lgb.APP, "filter": {}, "limit": 100})
        self.assertEqual((got, err), ([], "EACCES"))

    def test_standin_is_shared_by_two_connections(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = (lgb.SqliteStandIn(os.path.join(d, "s.sqlite")) for _ in range(2))
            a.setup()
            a.put(("team",), "m1", {"kind": "fact"})
            a.put(("team", "x"), "m2", {"kind": "fact"})
            a.put(("teamx",), "m3", {"kind": "fact"})
            self.assertEqual(b.get(("team",), "m1").value, {"kind": "fact"})
            self.assertEqual(sorted(i.key for i in b.search(("team",), filter={"kind": "fact"})),
                             ["m1", "m2"])
            b.delete(("team",), "m1")
            self.assertIsNone(a.get(("team",), "m1"))
            a.close()
            b.close()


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
                lgs.check(args_for("langgraph-standin", d))
            os.rmdir(os.path.join(d, "run"))
            os.mkdir(os.path.join(d, "state"))
            with self.assertRaises(SystemExit):           # --state exists
                lgs.check(args_for("langgraph-sqlite", d))
            a = args_for("langgraph-standin", d)
            a.scale = "S6"
            with self.assertRaises(SystemExit):           # not the scenario's scale
                lgs.check(a)
            env = os.environ.pop("MEMFW_PG", None)
            try:
                with self.assertRaises(SystemExit):
                    lgs.check(args_for("langgraph-postgres", d))
            finally:
                if env is not None:
                    os.environ["MEMFW_PG"] = env
            if sys.platform != "linux" or os.geteuid() != 0:
                with self.assertRaises(SystemExit):       # root on Linux only
                    lgs.check(args_for("langgraph-moobfs", d))

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = harness.main(["run", "--system", "langgraph-moobfs", "--scale", "S1",
                                   "--overlay", "realistic", "--out", os.path.join(d, "x"),
                                   "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertIn("nothing written", buf.getvalue())
            self.assertIn("moobfs.langgraph.MoobStore", buf.getvalue())
            self.assertEqual(os.listdir(d), [])


class StandinRun(unittest.TestCase):
    """Whole runs of langgraph-standin: probers, agents and the mutator in their own
    processes, each with its own connection to one sqlite3 file."""

    def test_both_series(self):
        for series in sc.SERIES:
            with tempfile.TemporaryDirectory() as d:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(lgs.run(args_for("langgraph-standin", d, series)), 0)
                run = os.path.join(d, "run")
                with open(os.path.join(run, "judgement.json")) as f:
                    s = json.load(f)
                with open(os.path.join(run, "gate.json")) as f:
                    self.assertEqual(json.load(f)["differences"], [])
                with open(os.path.join(run, "run.json")) as f:
                    info = json.load(f)
                self.assertEqual(info["oracle_policy_disagreements"], 0)
                self.assertEqual(info["events_lost"], [])
                self.assertEqual((s["leaks"], s["misses"]), (0, 0), series)
                self.assertGreater(s["calls"], 0)
                self.assertGreater(s["probes"], 0)
                self.assertGreater(s["windows"]["revoke"]["events"], 0)
                self.assertEqual(s["windows"]["revoke"]["max_us"] or 0, 0, series)
                self.assertTrue(os.listdir(os.path.join(run, "rec", "langgraph-standin")))
                with contextlib.redirect_stdout(io.StringIO()):
                    harness.main(["judge", "--policy", os.path.join(d, "pol"), run])
                with open(os.path.join(d, "pol", "judgement.json")) as f:
                    p = json.load(f)
                self.assertEqual((p["leaks"], p["misses"]), (0, 0), series)


if __name__ == "__main__":
    unittest.main()
