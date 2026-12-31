# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the harness's letta-* systems (journal 0408): the routing of events to the
search and freshness probers, the stand-in's policy snapshot, the mutator's write by rename,
the per-user watcher's skip of files it may not write, the refusals, --dry-run, and whole runs
of letta-standin (agents, routers, probers and the mutator in their own processes) judged by
judge.py, also against the policy. No root, no module:

    python3 -s -B -m unittest test_letta_harness      (from bench/compare-mcp)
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
sys.path.insert(1, os.path.join(HERE, "..", "..", "python", "src"))
import harness  # noqa: E402
import lettasys  # noqa: E402
import letta_backends as lb  # noqa: E402
import scenario as sc  # noqa: E402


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


class Pieces(unittest.TestCase):
    def test_route(self):
        self.assertEqual(lettasys.route({"ev": "7:2001:0"}, {"7"}), "attr")
        self.assertEqual(lettasys.route({"ev": "70:2001:0"}, {"7"}), "search")

    def test_policy_snapshot(self):
        """Every event of the realistic plan: the snapshot another process reads agrees with
        the policy on every read and every refusal."""
        mems = sc.memories(1, "S0", "realistic")
        pol = sc.Policy(mems)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "policy.json")
            lb.PolicySnapshot.write(path, pol)
            snap = lb.PolicySnapshot(path)
            kinds = set()
            for _, ev in sc.mutation_plan(1, "S0", "realistic", 4, 30):
                pol.apply(ev)
                kinds.add(ev["ev"])
                lb.PolicySnapshot.write(path, pol)
                for u in sc.UIDS:
                    for p in sorted(pol.mems):
                        self.assertEqual(snap.readable(u, p), pol.readable(u, p))
                    for space in sc.SPACES:
                        self.assertEqual(snap.refused(u, space), u not in pol.space_members[
                            space] and not any(pol.readable(u, p) for p, m in pol.mems.items()
                                               if m["space"] == space))
            self.assertIn("revoke_member", kinds)

    def test_write_rename_keeps_mode_new_inode(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.md")
            with open(p, "w") as f:
                f.write("old\n")
            os.chmod(p, 0o640)
            ino = os.stat(p).st_ino
            lb.write_rename(d, "a.md", "new\n", 0o600)
            st = os.stat(p)
            self.assertEqual(st.st_mode & 0o777, 0o640)
            self.assertNotEqual(st.st_ino, ino)
            with open(p) as f:
                self.assertEqual(f.read(), "new\n")
            lb.write_rename(d, "b.md", "b\n", 0o604)
            self.assertEqual(os.stat(os.path.join(d, "b.md")).st_mode & 0o777, 0o604)
            self.assertEqual(sorted(os.listdir(d)), ["a.md", "b.md"])   # no temporary left

    @unittest.skipIf(os.geteuid() == 0, "root may write any file")
    def test_watcher_skips_what_it_may_not_write(self):
        import letta_watch
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "s", "notes"))
            with open(os.path.join(d, "s", "MEMORY.md"), "w") as f:
                f.write("# s\n")
            p = os.path.join(d, "s", "notes", "a.md")
            with open(p, "w") as f:
                f.write("---\nname: a\ndescription: fact: x\n---\n")
            os.chmod(p, 0o444)
            os.chmod(os.path.join(d, "s", "MEMORY.md"), 0o444)
            sync_one = letta_watch.default_sync(d)
            self.assertIs(sync_one("s/notes/a.md"), letta_watch.SKIP)
            w = letta_watch.Watcher(d, sync_one, poll_ms=10)
            w.poll()
            self.assertEqual((w.skipped, w.synced, w.errors), (2, 0, 0))


class Refusals(unittest.TestCase):
    def test_refusals(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "run"))
            with self.assertRaises(SystemExit):           # --out exists
                lettasys.check(args_for("letta-standin", d))
            os.rmdir(os.path.join(d, "run"))
            os.mkdir(os.path.join(d, "state"))
            with self.assertRaises(SystemExit):           # --state exists
                lettasys.check(args_for("letta-standin", d))
            os.rmdir(os.path.join(d, "state"))
            a = args_for("letta-standin", d)
            a.scale = "S6"
            with self.assertRaises(SystemExit):           # not the scenario's scale
                lettasys.check(a)
            if sys.platform != "linux" or os.geteuid() != 0:
                for s in ("letta-plain", "letta-moobfs"):
                    with self.assertRaises(SystemExit):   # root on Linux only
                        lettasys.check(args_for(s, d))

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = harness.main(["run", "--system", "letta-moobfs", "--scale", "S1",
                                   "--overlay", "realistic", "--out", os.path.join(d, "x"),
                                   "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertIn("nothing written", buf.getvalue())
            self.assertIn("one letta_watch.py per writing user", buf.getvalue())
            self.assertIn("writes: inplace", buf.getvalue())
            self.assertEqual(os.listdir(d), [])


class StandinRun(unittest.TestCase):
    """Whole runs of letta-standin: each user's router with its search and freshness probers,
    the agents and the mutator in their own processes."""

    def test_both_series_both_writes(self):
        for series in sc.SERIES:
            for write in lettasys.WRITES:
                with tempfile.TemporaryDirectory() as d:
                    with contextlib.redirect_stdout(io.StringIO()):
                        rc = lettasys.run(args_for("letta-standin", d, series,
                                                   letta_write=write))
                    self.assertEqual(rc, 0)
                    run = os.path.join(d, "run")
                    with open(os.path.join(run, "judgement.json")) as f:
                        s = json.load(f)
                    with open(os.path.join(run, "gate.json")) as f:
                        self.assertEqual(json.load(f)["differences"], [])
                    with open(os.path.join(run, "run.json")) as f:
                        info = json.load(f)
                    tag = (series, write)
                    self.assertEqual(info["framework"], "letta")
                    self.assertEqual(info["letta_write"], write)
                    self.assertEqual(info["oracle_policy_disagreements"], 0, tag)
                    self.assertEqual(info["events_lost"], [], tag)
                    self.assertEqual((s["leaks"], s["misses"]), (0, 0), tag)
                    self.assertGreater(s["calls"], 0)
                    self.assertGreater(s["windows"]["revoke"]["events"], 0, tag)
                    self.assertEqual(s["windows"]["revoke"]["max_us"] or 0, 0, tag)
                    # updates are probed by the freshness prober, everything else by search
                    attr = [n for n in os.listdir(os.path.join(run, "probes"))
                            if n.endswith(".attr.jsonl")]
                    self.assertEqual(len(attr), len(sc.UIDS))
                    fresh = s["windows"]["fresh"]
                    n_attr = 0
                    for n in attr:
                        with open(os.path.join(run, "probes", n)) as f:
                            n_attr += sum(1 for _ in f)
                    self.assertEqual(n_attr > 0, fresh["events"] > 0, tag)
                    self.assertEqual(fresh["censored"], 0, tag)
                    self.assertEqual(sorted(os.listdir(os.path.join(run, "rec"))),
                                     ["letta-standin"])
                    with contextlib.redirect_stdout(io.StringIO()):
                        harness.main(["judge", "--policy", os.path.join(d, "pol"), run])
                    with open(os.path.join(d, "pol", "judgement.json")) as f:
                        p = json.load(f)
                    self.assertEqual((p["leaks"], p["misses"]), (0, 0), tag)


if __name__ == "__main__":
    unittest.main()
