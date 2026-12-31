# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the three shared changes of journal 0412 to the framework systems' common
body (langgraphsys._load and run_mutator, readiness.py, collector.py):

- run_mutator tells the probers of an update before the oracle's second sample, and of a
  permission change after it;
- the readiness barrier: no agent's first call before every child is ready, a child late past
  the limit does not hold the load, and the langgraph-standin and letta-standin runs count
  every child ready;
- on Linux, the collector counts a role's descendants (not another role's), and records a
  failed read of the index's counters once when there is no layer.

No root, no module:

    python3 -I bench/compare-mcp/test_shared_load.py
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, ".."))
import harness  # noqa: E402
import langgraphsys as lgs  # noqa: E402
import lettasys  # noqa: E402
import readiness  # noqa: E402
import scenario as sc  # noqa: E402


class Recorder:
    """The oracle and the probers' notifications of run_mutator, in one ordered trace."""

    def __init__(self, pol):
        self.pol, self.trace = pol, []

    def oracle_all(self, paths):
        self.trace.append("oracle")
        return {u: [self.pol.readable(u, p) for p in paths] for u in sc.UIDS}

    def notify(self, uid, ev):
        self.trace.append("notify")


class Mut:
    def apply(self, ev, pol):
        return None


def trace_of(kind, series="realistic"):
    """The trace of run_mutator for the plan's first event of this kind that tells a prober."""
    a = harness.parse(["run", "--system", "langgraph-standin", "--scale", "S0", "--overlay",
                       series, "--mut-rate", "4", "--duration", "30", "--out", "/nonexistent"])
    mems, muts, _ = lgs.plan(a)
    pol = sc.Policy(mems)
    for t_off, ev in muts:
        if ev["ev"] != kind:
            pol.apply(ev)
            continue
        rec = Recorder(pol)
        with tempfile.TemporaryDirectory() as d:
            lgs.run_mutator(Mut(), pol, rec.oracle_all, [(0, ev)], time.monotonic_ns(),
                            os.path.join(d, "m.jsonl"), rec.notify, 10**9)
            with open(os.path.join(d, "m.jsonl")) as f:
                row = json.loads(f.readline())
        if "notify" in rec.trace:
            return rec.trace, row
    raise AssertionError(f"no {kind} event that tells a prober")


class MutatorOrder(unittest.TestCase):
    def test_update_told_before_the_second_sample(self):
        trace, row = trace_of("update")
        first = trace.index("notify")
        self.assertEqual(trace[:first], ["oracle"], trace)       # pre, then notifications
        self.assertEqual(trace[-1], "oracle", trace)             # the second sample last
        self.assertLess(row["notified"], row["sampled"])
        self.assertEqual(row["update_readability_changed"], 0)

    def test_permission_change_told_after_the_second_sample(self):
        for kind in ("revoke_item", "grant_item"):
            trace, row = trace_of(kind)
            self.assertEqual(trace[:2], ["oracle", "oracle"], (kind, trace))
            self.assertTrue(all(t == "notify" for t in trace[2:]), (kind, trace))
            self.assertGreater(row["notified"], row["sampled"])
            self.assertNotIn("update_readability_changed", row)


def args_for(system, d, series="contract"):
    a = harness.parse(["run", "--system", system, "--scale", "S0", "--overlay", series,
                       "--agents", "4", "--rate", "10", "--mut-rate", "4", "--duration", "3",
                       "--probe-period-ms", "5", "--probe-window-s", "0.4", "--state",
                       os.path.join(d, "state"), "--out", os.path.join(d, "run")])
    a.gate = "stop" if series == "contract" else "report"
    return a


class Barrier(unittest.TestCase):
    def run_one(self, mod, system):
        with tempfile.TemporaryDirectory() as d:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(mod.run(args_for(system, d)), 0)
            with open(os.path.join(d, "run", "run.json")) as f:
                info = json.load(f)
            calls = []
            for name in os.listdir(os.path.join(d, "run", "agents")):
                with open(os.path.join(d, "run", "agents", name)) as f:
                    calls += [json.loads(x) for x in f]
            return info, calls, buf.getvalue()

    def test_every_child_ready_before_t0(self):
        for mod, system in ((lgs, "langgraph-standin"), (lettasys, "letta-standin")):
            info, calls, _ = self.run_one(mod, system)
            self.assertEqual(info["children_ready"], len(sc.UIDS) + 4, system)
            self.assertEqual(info["update_notified"], "before the oracle sample")
            self.assertTrue(calls)
            self.assertGreaterEqual(min(c["sched"] for c in calls), info["t0"], system)

    def test_a_late_child_does_not_hold_the_load(self):
        late, real = sc.UIDS[0], lgs.run_prober

        def slow(system, state, root, uid, *rest):
            if uid == late:
                time.sleep(4)
            return real(system, state, root, uid, *rest)
        saved = lgs.READY_TIMEOUT_S
        lgs.READY_TIMEOUT_S, lgs.run_prober = 1, slow
        try:
            info, _, out = self.run_one(lgs, "langgraph-standin")
            self.assertEqual(info["children_ready"], len(sc.UIDS) + 4 - 1)
            self.assertLess(info["children_ready_s"], 3)
            self.assertIn("children not ready after 1 s", out)
        finally:
            lgs.READY_TIMEOUT_S, lgs.run_prober = saved, real

    def test_strict_raises(self):
        r, w = os.pipe()
        os.close(w)
        with self.assertRaises(RuntimeError):
            readiness.wait_ready(r, 1, 1, strict=True)
        os.close(r)


@unittest.skipUnless(sys.platform == "linux", "reads /proc")
class Collector(unittest.TestCase):
    def test_descendants_counted_once(self):
        import collector
        a = subprocess.Popen(["sh", "-c", "sleep 30 & sleep 30 & wait"])
        b = subprocess.Popen(["sleep", "30"])
        try:
            time.sleep(0.3)
            s = collector.sample_roles({"agent1": a.pid, "prober1": b.pid,
                                        "mutator": os.getpid()})
            self.assertEqual(s["agent1"]["procs"], 3)            # sh and its two sleeps
            self.assertEqual(s["prober1"]["procs"], 1)
            self.assertNotIn("procs", s["mutator"])              # the driver alone
        finally:
            for p in (a, b):
                p.kill()
                p.wait()

    def test_counters_error_recorded_once(self):
        import collector
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.jsonl")
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(w)
                try:
                    collector.run_collector({"mutator": os.getppid()}, out, 0.05, d, r)
                finally:
                    os._exit(0)
            os.close(r)
            time.sleep(0.5)
            os.close(w)
            os.waitpid(pid, 0)
            with open(out) as f:
                recs = [json.loads(x) for x in f]
        self.assertGreater(len(recs), 3)
        self.assertEqual(sum(1 for x in recs if "moobfs" in x), 1)
        self.assertIn("err", recs[0]["moobfs"])


if __name__ == "__main__":
    unittest.main()
