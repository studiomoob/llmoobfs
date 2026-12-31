# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the harness's aimemory-* systems (journal 0409): --dry-run, the refusals,
the stdio MCP client against a stand-in server, and whole runs of aimemory-own against
test_aimemory's stand-in of ai-memory's server (FakeAiMemory: restricted projects, grants per
project, no permission per page), several processes, judged by judge.py, also against the
full policy. No root, no module, no ai-memory, no mcp SDK:

    python3 -I bench/compare-mcp/test_aimemory_harness.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, "..", "memory-frameworks"))
import aimemorysys as ams  # noqa: E402
import aimemory_helper as helper  # noqa: E402
import harness  # noqa: E402
import scenario as sc  # noqa: E402
import test_aimemory as ta  # noqa: E402

# a stand-in MCP server on stdio: answers like the SDK's (a notification before each answer,
# structuredContent for a result, isError with text content for a tool error)
FAKE_SERVER = textwrap.dedent("""
    import json, sys
    def out(m):
        sys.stdout.write(json.dumps(m) + "\\n"); sys.stdout.flush()
    for line in sys.stdin:
        m = json.loads(line)
        if "id" not in m:
            continue
        out({"jsonrpc": "2.0", "method": "notifications/message",
             "params": {"level": "info", "data": "x"}})
        if m["method"] == "initialize":
            out({"jsonrpc": "2.0", "id": m["id"], "result": {
                "protocolVersion": m["params"]["protocolVersion"], "capabilities": {},
                "serverInfo": {"name": "moobfs", "version": "t"}}})
        elif m["params"]["arguments"].get("domain") == "secret":
            out({"jsonrpc": "2.0", "id": m["id"], "result": {"isError": True, "content": [
                {"type": "text", "text": "secret: permission denied"}]}})
        elif m["params"]["name"] == "query":
            out({"jsonrpc": "2.0", "id": m["id"], "result": {
                "content": [{"type": "text", "text": "{}"}],
                "structuredContent": {"count": 1, "matches": [
                    {"path": "notes/m0001.md", "ino": 7}, {"path": "_meta.md", "ino": 8}]}}})
        else:
            out({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601,
                                                           "message": "no such tool"}})
""")


def args_for(system, d, series="contract", **kw):
    argv = ["run", "--system", system, "--scale", "S0", "--overlay", series, "--agents", "4",
            "--rate", "8", "--mut-rate", "5", "--duration", "4", "--probe-period-ms", "5",
            "--probe-window-s", "0.5", "--state", os.path.join(d, "state"),
            "--out", os.path.join(d, "run")]
    for k, v in kw.items():
        argv += [f"--{k.replace('_', '-')}", str(v)]
    a = harness.parse(argv)
    a.gate = "stop" if series == "contract" else "report"
    return a


class DryRun(unittest.TestCase):
    def test_dry_run_writes_nothing(self):
        for system in ams.AIM_SYSTEMS:
            with tempfile.TemporaryDirectory() as d:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = harness.main(["run", "--system", system, "--scale", "S1",
                                       "--duration", "60", "--out", os.path.join(d, "x"),
                                       "--dry-run"])
                self.assertEqual(rc, 0)
                self.assertIn("nothing written", buf.getvalue())
                self.assertIn(ams.READS[system], buf.getvalue())
                self.assertIn("revoke_member=1", buf.getvalue())   # 60 s at 1/s
                self.assertEqual(os.listdir(d), [])


class Refusals(unittest.TestCase):
    def test_refusals(self):
        with tempfile.TemporaryDirectory() as d:
            aim = os.path.join(d, "ai-memory")
            open(aim, "w").close()

            def refused(system, **kw):
                a = args_for(system, d, **kw)
                a.mut_rate = kw.pop("mut_rate", 1.0)
                with self.assertRaises(SystemExit) as cm:
                    ams.check(a)
                return str(cm.exception)
            self.assertIn("--mut-rate 1", refused("aimemory-own", aim=aim, mut_rate=2.0))
            self.assertIn("--aim", refused("aimemory-own"))
            self.assertIn("--mcp-site", refused("aimemory-moobfs", aim=aim))
            os.mkdir(os.path.join(d, "state"))
            self.assertIn("--state", refused("aimemory-own", aim=aim))
            os.rmdir(os.path.join(d, "state"))
            os.mkdir(os.path.join(d, "run"))
            self.assertIn("--out", refused("aimemory-own", aim=aim))
            os.rmdir(os.path.join(d, "run"))
            if sys.platform != "linux" or os.geteuid() != 0:
                self.assertIn("root on Linux", refused("aimemory-moobfs-inproc", aim=aim))


class Framing(unittest.TestCase):
    def test_stdio_client(self):
        with tempfile.TemporaryDirectory() as d:
            srv = os.path.join(d, "server.py")
            with open(srv, "w") as f:
                f.write(FAKE_SERVER)
            c = ams.StdioMcp([sys.executable, "-I", srv], {})
            try:
                self.assertEqual(c.server_info["name"], "moobfs")
                self.assertEqual(c.protocol, c.PROTOCOL)
                res = c.call("query", {"domain": "team", "terms": []})
                self.assertEqual([m["path"] for m in res["matches"]],
                                 ["notes/m0001.md", "_meta.md"])
                with self.assertRaises(ams.McpError) as cm:
                    c.call("query", {"domain": "secret"})
                self.assertEqual(helper.error_name(cm.exception), "EACCES")
                with self.assertRaises(ams.McpError):
                    c.call("nothing", {})
                # the reader maps answers to the scenario's names and refusals to the judge's
                r = ams.MoobReader.__new__(ams.MoobReader)
                r.h, r.mcp, r.mem = helper, c, None
                r.projects = {"team": "team", "u1": "secret"}
                self.assertEqual(r.query(2001, {"space": "team", "filter": {"kind": "fact"},
                                                "limit": 10}),
                                 ([sc.path_of("team", "m0001")], None))
                self.assertEqual(r.query(2002, {"space": "u1", "filter": {"kind": "fact"},
                                                "limit": 10}), ([], "EACCES"))
            finally:
                c.close()
            self.assertIsNotNone(c.p.returncode)


class OwnRun(unittest.TestCase):
    """Whole runs of aimemory-own against the stand-in server: probers, agents and the gate in
    their own processes, each with its own HTTP client and its user's key."""

    def test_both_series(self):
        for series in sc.SERIES:
            fake = ta.FakeAiMemory()
            self.addCleanup(fake.close)
            with tempfile.TemporaryDirectory() as d:
                data = os.path.join(d, "data")
                os.mkdir(data)
                with open(os.path.join(data, "auth-token"), "w") as f:
                    f.write(ta.ROOT)
                srv = ta.FakeServer(data, url=fake.url)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(ams.run(args_for("aimemory-own", d, series), srv), 0)
                run = os.path.join(d, "run")
                with open(os.path.join(run, "judgement.json")) as f:
                    s = json.load(f)
                with open(os.path.join(run, "gate.json")) as f:
                    self.assertEqual(json.load(f)["differences"], [], series)
                with open(os.path.join(run, "run.json")) as f:
                    info = json.load(f)
                self.assertEqual(info["oracle_policy_disagreements"], 0)
                self.assertEqual(info["events_lost"], [])
                self.assertEqual(info["embedding_provider"], "none")
                self.assertGreater(info["inexpressible_events"], 0)
                self.assertEqual((s["leaks"], s["misses"]), (0, 0), series)
                self.assertGreater(s["calls"], 0)
                self.assertGreater(s["probes"], 0)
                self.assertTrue(os.listdir(os.path.join(run, "rec", "aimemory-own")))
                with contextlib.redirect_stdout(io.StringIO()):
                    harness.main(["judge", "--policy", os.path.join(d, "pol"), run])
                self.assertTrue(os.path.exists(os.path.join(d, "pol", "judgement.json")))
                # the item events ai-memory cannot express change readability by the full
                # policy where the run's oracle (the grants) left it alone
                flips = 0
                with open(os.path.join(run, "mutations.jsonl")) as a, \
                        open(os.path.join(d, "pol", "mutations.jsonl")) as b:
                    for x, y in zip(a, b):
                        flips += json.loads(x)["post"] != json.loads(y)["post"]
                self.assertGreater(flips, 0, series)


if __name__ == "__main__":
    unittest.main()
