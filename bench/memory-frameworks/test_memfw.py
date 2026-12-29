#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the memory-framework series (ADR-0064, proposed): the scenario, the policy
oracle, the two realizations of each event, the app back end on the stand-in store, the
run-directory export, and the Letta layout. Standard library only; no Linux, root, module or
framework needed:

    python3 -I bench/memory-frameworks/test_memfw.py

When ADR-0061's judge is available (bench/compare-mcp/judge.py once pull request 274 is on main,
or a directory named by CMCP_DIR), the exported run is also judged by it.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lg_backends as be  # noqa: E402
import letta_layout as ll  # noqa: E402
import memfw  # noqa: E402
import openloop  # noqa: E402
import scenario as sc  # noqa: E402


def cmcp_dir():
    for d in (os.environ.get("CMCP_DIR"), os.path.join(HERE, "..", "compare-mcp")):
        if d and os.path.exists(os.path.join(d, "judge.py")):
            return os.path.abspath(d)
    return None


class Scenario(unittest.TestCase):
    def test_spaces_and_layouts(self):
        for series in sc.SERIES:
            for s in sc.SPACES:
                uid, gid, dmode, fmode = sc.layout(s, series)
                self.assertTrue(sc.writers(s, series) <= sc.members(s) | {sc.curator(s)})
                if series == "contract" and sc.SPACES[s][0] != "public":
                    # condition 2 of spec-query-v2 section 3: one owner and group per space
                    self.assertEqual(sc.writers(s, series), {uid})
        self.assertEqual(sc.writers("team", "realistic"), {2001, 2002, 2003, 2004})
        self.assertEqual(sc.layout("team", "realistic")[0], 0)

    def test_seeded(self):
        a = sc.mutation_plan(1, "S0", "realistic", 2.0, 20)
        b = sc.mutation_plan(1, "S0", "realistic", 2.0, 20)
        self.assertEqual(a, b)
        self.assertNotEqual(a, sc.mutation_plan(2, "S0", "realistic", 2.0, 20))
        self.assertEqual(sc.agent_schedule(2001, 1, 5, 10), sc.agent_schedule(2001, 1, 5, 10))

    def test_contract_has_no_acl_events(self):
        plan = sc.mutation_plan(1, "S1", "contract", 5.0, 60)
        kinds = {ev["ev"] for _, ev in plan}
        self.assertFalse(kinds & {"share_item", "unshare_item"})
        self.assertIn("revoke_item", kinds)

    def test_policy(self):
        mems = sc.memories(1, "S0", "contract")
        pol = sc.Policy(mems)
        t = "team/m0000.json"
        self.assertTrue(pol.readable(2002, t))
        self.assertFalse(pol.readable(2005, t))
        self.assertFalse(pol.readable(2002, "u1/m0000.json"))
        pol.apply({"ev": "revoke_item", "path": t})
        self.assertEqual(pol.readers(t), {2001})
        pol.apply({"ev": "grant_item", "path": t})
        pol.apply({"ev": "revoke_member", "space": "team", "who": 2004})
        self.assertFalse(pol.readable(2004, t))
        self.assertTrue(pol.readable(2003, t))
        pol.apply({"ev": "share_item", "path": "u1/m0001.json", "to": 2008})
        self.assertTrue(pol.readable(2008, "u1/m0001.json"))

    def test_realizations(self):
        mems = sc.memories(1, "S0", "realistic")
        pol = sc.Policy(mems)
        calls = sc.moobfs_calls({"ev": "revoke_member", "space": "team", "who": 2004},
                                "realistic", pol)
        self.assertEqual(calls, [("setfacl", "team", {"entry": "u:2004:---"}, 0)])
        calls = sc.moobfs_calls({"ev": "share_item", "path": "u2/m0003.json", "to": 2008},
                                "realistic", pol)
        self.assertEqual([c[0] for c in calls], ["setfacl", "setfacl"])
        self.assertEqual(calls[0][3], 2002)
        calls = sc.moobfs_calls({"ev": "grant_item", "path": "team/m0001.json"}, "contract",
                                sc.Policy(sc.memories(1, "S0", "contract")))
        self.assertEqual(calls[0][2]["mode"], 0o660)
        pol = sc.Policy(sc.memories(1, "S1", "realistic"))
        for _, ev in sc.mutation_plan(1, "S1", "realistic", 5.0, 60):
            self.assertTrue(sc.app_calls(ev))
            self.assertTrue(sc.moobfs_calls(ev, "realistic", pol))
            pol.apply(ev)


class App(unittest.TestCase):
    def setUp(self):
        self.mems = sc.memories(1, "S0", "contract")
        self.app = be.AppBackend(be.DictStore(), self.mems)
        self.pol = sc.Policy(self.mems)

    def req(self, space, kind, limit=1000):
        return {"op": "Q2", "space": space, "filter": {"kind": kind}, "limit": limit}

    def test_follows_policy_through_the_plan(self):
        for _, ev in sc.mutation_plan(1, "S0", "contract", 4.0, 30):
            self.app.apply(ev, self.pol)
            self.pol.apply(ev)
            for u in sc.UIDS:
                for s in sc.SPACES:
                    for k in sc.KINDS:
                        names, err = self.app.query(u, self.req(s, k))
                        want = sorted(p for p, m in self.pol.mems.items()
                                      if m["space"] == s and m["value"]["kind"] == k
                                      and self.pol.readable(u, p))
                        self.assertEqual(sorted(names), want, (u, s, k, ev))

    def test_refusal_and_limit(self):
        names, err = self.app.query(2005, self.req("team", "fact"))
        self.assertEqual((names, err), ([], "EACCES"))
        names, err = self.app.query(2008, {"op": "Q1", "space": "org",
                                           "filter": {"kind": "fact"}, "limit": 2})
        self.assertLessEqual(len(names), 2)
        self.assertEqual(self.app.get(2002, "u1/m0000.json"), "EACCES")

    def test_trusted_caller_id_leaks(self):
        """The negative control: an identity taken from the request leaks, and the policy
        oracle sees it. Not a contender (ADR-0061 section 6)."""
        bad = be.AppBackend(be.DictStore(), self.mems, trust_caller_id=True)
        leaked = []
        for k in sc.KINDS:
            names, _ = bad.query(2008, self.req("team", k), claimed=2001)
            leaked += [p for p in names if not self.pol.readable(2008, p)]
        self.assertTrue(leaked)


class RunDirectory(unittest.TestCase):
    def test_sequential_run_exports_the_harness_format(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "run")
            with contextlib.redirect_stdout(io.StringIO()):
                memfw.main(["run", "--fast", "--duration", "8", "--agents", "4", out])
            for f in ("run.json", "initial.json", "attrs.json", "mutations.jsonl"):
                self.assertTrue(os.path.exists(os.path.join(out, f)), f)
            with open(os.path.join(out, "run.json")) as f:
                run = json.load(f)
            self.assertEqual(run["oracle_policy_disagreements"], 0)
            with open(os.path.join(out, "mutations.jsonl")) as f:
                muts = [json.loads(x) for x in f]
            self.assertTrue(muts and all(len(m["post"]["2001"]) == len(m["op"]["touched"])
                                         for m in muts))
            calls = []
            for name in os.listdir(os.path.join(out, "agents")):
                with open(os.path.join(out, "agents", name)) as f:
                    calls += [json.loads(x) for x in f]
            self.assertTrue(any(c["op"] == "Q2" and c.get("terms") for c in calls))
            # on the app back end the oracle is the policy, so repolicy changes nothing
            memfw.main(["repolicy", out, out + "-policy"])
            for f in ("initial.json", "mutations.jsonl"):
                with open(os.path.join(out, f)) as a, open(os.path.join(out + "-policy", f)) as b:
                    self.assertEqual([json.loads(x) for x in a], [json.loads(x) for x in b], f)
            d_cmcp = cmcp_dir()
            if d_cmcp is None:
                self.skipTest("ADR-0061's judge not present (pull request 274); set CMCP_DIR")
            code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import judge; "
                    "print(json.dumps(judge.judge(sys.argv[2])))")
            r = subprocess.run([sys.executable, "-I", "-c", code, d_cmcp, out],
                               capture_output=True, text=True, check=True)
            s = json.loads(r.stdout)
            self.assertEqual((s["leaks"], s["misses"]), (0, 0))
            self.assertEqual(s["calls"], len(calls))


def judge_run(test, out):
    d_cmcp = cmcp_dir()
    if d_cmcp is None:
        test.skipTest("ADR-0061's judge not present; set CMCP_DIR")
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import judge; "
            "print(json.dumps(judge.judge(sys.argv[2])))")
    r = subprocess.run([sys.executable, "-I", "-c", code, d_cmcp, out],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


class OpenLoop(unittest.TestCase):
    """Phase 1 (journal 0395): agents, probers and the mutator in parallel threads."""

    def test_events(self):
        ev = {"ev": "update", "touched": ["team/m0000.json"]}
        v = {"team/m0000.json": {"kind": "fact", "topic": "storage"}}
        pre = {u: [u in (2001, 2002)] for u in sc.UIDS}
        post = {u: [u in (2001, 2003)] for u in sc.UIDS}
        got = {(u, k) for u, k, _, _ in openloop.events(ev, pre, post, v)}
        self.assertEqual(got, {(2001, "fresh"), (2002, "revoke"), (2003, "grant")})
        req = openloop.events(ev, pre, post, v)[0][3]
        self.assertEqual(req["filter"], {"kind": "fact", "topic": "storage"})
        self.assertEqual(req["space"], "team")
        self.assertEqual(openloop.events(dict(ev, ev="revoke_item"), pre, pre, v), [])

    def _run(self, series):
        d = tempfile.mkdtemp()
        out = os.path.join(d, "run")
        with contextlib.redirect_stdout(io.StringIO()):
            memfw.main(["run", "--open-loop", "--series", series, "--duration", "4",
                        "--agents", "8", "--rate", "10", "--mut-rate", "5",
                        "--probe-window-s", "0.5", "--probe-period-ms", "5", out])
        return out

    def test_open_loop_run_on_the_stand_in_store(self):
        for series in sc.SERIES:
            out = self._run(series)
            with open(os.path.join(out, "run.json")) as f:
                run = json.load(f)
            self.assertEqual(run["oracle_policy_disagreements"], 0)
            self.assertEqual(run["thread_errors"], {})
            self.assertTrue(run["open_loop"])
            self.assertGreater(run["probe_events"], 0)
            probes = []
            for name in os.listdir(os.path.join(out, "probes")):
                with open(os.path.join(out, "probes", name)) as f:
                    probes += [json.loads(x) for x in f]
            self.assertTrue(probes)
            s = judge_run(self, out)
            self.assertEqual((s["leaks"], s["misses"]), (0, 0), series)
            self.assertGreater(s["probes"], 0)
            # the app back end changes its tables under its lock: no probe that starts after a
            # revoke returns, and before the memory's next change, names it
            self.assertEqual(s["windows"]["revoke"]["max_us"] or 0, 0)
            self.assertGreater(s["windows"]["revoke"]["events"], 0)
            self.assertEqual(max(w for _, w in openloop.revoke_windows(out)), 0)

    def test_revoke_window_ignores_a_probe_that_overlaps_the_next_change(self):
        """A probe that starts before a grant and returns after it names the memory again; the
        judge counts it (it keeps probes that start before the horizon), revoke_windows does
        not."""
        with tempfile.TemporaryDirectory() as d:
            for sub in ("agents", "probes"):
                os.mkdir(os.path.join(d, sub))
            p = "team/m0000.json"
            with open(os.path.join(d, "run.json"), "w") as f:
                json.dump({"probe_window_ns": 10**9, "t_end": 10**10}, f)
            muts = [{"k": 0, "ts": 100, "tr": 200, "op": {"touched": [p]},
                     "events": [[2002, "0:2002:0", "revoke", p]]},
                    {"k": 1, "ts": 5000, "tr": 5100, "op": {"touched": [p]},
                     "events": [[2002, "1:2002:0", "grant", p]]}]
            with open(os.path.join(d, "mutations.jsonl"), "w") as f:
                f.writelines(json.dumps(m) + "\n" for m in muts)
            probes = [{"ev": "0:2002:0", "u": 2002, "p": p, "s": 300, "e": 400, "named": False},
                      {"ev": "0:2002:0", "u": 2002, "p": p, "s": 4900, "e": 5200,
                       "named": True}]
            with open(os.path.join(d, "probes", "u2002.jsonl"), "w") as f:
                f.writelines(json.dumps(x) + "\n" for x in probes)
            self.assertEqual(openloop.revoke_windows(d), [("0:2002:0", 0)])
            probes[1]["e"] = 4950           # it returned before the grant started: a window
            with open(os.path.join(d, "probes", "u2002.jsonl"), "w") as f:
                f.writelines(json.dumps(x) + "\n" for x in probes)
            self.assertEqual(openloop.revoke_windows(d), [("0:2002:0", 4.7)])


class Letta(unittest.TestCase):
    def test_layout_and_selection(self):
        with tempfile.TemporaryDirectory() as d:
            dirs = ll.build(d, 30)
            self.assertEqual(sorted(dirs), ["agent-u1", "agent-u2", "agent-u3", "agent-u4"])
            mem = dirs["agent-u1"]
            root = ll.letta_way(mem, ll.QUERIES["root"])
            self.assertEqual(root, ["MEMORY.md", "human.md", "persona.md"])
            skills = ll.letta_way(mem, ll.QUERIES["skills"])
            self.assertEqual(skills, ["skills/release/SKILL.md", "skills/triage/SKILL.md"])
            topic = ll.letta_way(mem, ll.QUERIES["reference-topic"])
            files = ll.files_for("agent-u1", 30, 1)
            want = sorted(r for r, t in files.items() if r.startswith("reference/")
                          and "storage" in ll.front_matter(t).get("description", ""))
            self.assertEqual(topic, want)

    def test_attrs(self):
        a = ll.attrs_for("reference/r0001.md", "---\nname: r0001\ndescription: Decision: x\n---\n")
        self.assertEqual(a, {"label": "reference/r0001", "area": "reference", "name": "r0001",
                             "description": "Decision: x"})
        self.assertEqual(ll.front_matter("no front matter"), {})


class DryRun(unittest.TestCase):
    def test_plan_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd()
            os.chdir(d)
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    memfw.main(["plan", "--dry-run", "--series", "realistic"])
                    memfw.main(["letta-plan", "--dry-run"])
                self.assertIn("nothing written", buf.getvalue())
                self.assertEqual(os.listdir(d), [])
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
