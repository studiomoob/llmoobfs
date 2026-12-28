# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the comparison harness (journal 0379): overlay, schedules, mutation plan,
encodings, the judge on a synthetic run, the export to bench/compare.py and --dry-run. No root,
no Linux, no module:

    python3 -I bench/compare-mcp/test_harness.py
"""
import contextlib
import io
import json
import os
import random
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, ".."))
import common  # noqa: E402
import judge  # noqa: E402
import overlay as ov  # noqa: E402
import workload as wl  # noqa: E402
from backends import matches  # noqa: E402

KINDS = ["note", "decision", "fact", "task", "summary", "log"]


def fake_manifest(n, seed=7):
    """Lines in bench/gen's format v1 (profile 8), not its values: for tests that must run
    where bench/gen is not built."""
    rng = random.Random(seed)
    out = ["# moobfs-bench manifest v1 (test)\n"]
    t = 1760000000000000000
    for i in range(n):
        ns, ag = rng.randrange(8), rng.randrange(32)
        t += 1000000 * (1 + rng.randrange(2000))
        out.append(f"ns{ns}/a{ag:02d}/m{i}.md\t{64 + rng.randrange(4000)}\t{rng.randrange(1 << 60)}"
                   f"\t-\tnamespace=s:ns{ns} agent=s:a{ag:02d} memory_id=s:id-{i:06d} "
                   f"kind=s:{rng.choice(KINDS)} score=i:{rng.randrange(1001)} created=t:{t} "
                   f"pinned=b:{int(rng.random() < 0.1)}\n")
    return out


def tree(n=1000, seed=1):
    entries = ov.parse_manifest(fake_manifest(n))
    ov.add_tags(entries, seed)
    return entries, ov.compute(entries, seed)


class Overlay(unittest.TestCase):
    def test_deterministic(self):
        a, pa = tree()
        b, pb = tree()
        self.assertEqual(list(ov.overlay_lines(pa, {e.path for e in a})),
                         list(ov.overlay_lines(pb, {e.path for e in b})))
        self.assertEqual([e.attrs["tags"] for e in a], [e.attrs["tags"] for e in b])
        _, pc = tree(seed=2)
        self.assertNotEqual(pa, pc)

    def test_shape(self):
        entries, perms = tree(4000)
        for e in entries:
            p = perms[e.path]
            d = e.domain
            if d in ov.PRIVATE:
                self.assertEqual((p.uid, p.mode), (ov.PRIVATE[d], 0o600))
            elif d == "ns4":
                self.assertIn(p.uid, common.GROUPS["team"][1])
                self.assertEqual(p.gid, common.GID["team"])
                self.assertIn(p.mode, (0o660, 0o640))
            elif d == "ns7":
                self.assertEqual((p.uid, p.gid, p.mode, p.acl), (0, 0, 0o644, {}))
        self.assertEqual(perms["ns4"].mode, 0o2770)
        ns6 = [perms[e.path] for e in entries if e.domain == "ns6"]
        share = sum(1 for p in ns6 if p.acl) / len(ns6)
        self.assertTrue(0.05 < share < 0.15, share)
        for p in ns6:
            if p.acl:
                self.assertNotIn(p.uid, p.acl)
        special = sorted(perms[k].mode for k in perms if k.startswith("ns6/") and k.count("/") == 1
                         and perms[k].mode != 0o755)
        self.assertEqual(special, [0o700, 0o711])
        tags = sum(e.attrs["tags"][1].startswith("proj-") for e in entries) / len(entries)
        self.assertTrue(0.35 < tags < 0.45, tags)

    def test_contract_is_homogeneous(self):
        """Every file of a domain has the domain's owner and group, no ACL, and is readable by
        every class that can enter the domain (client contract section 3)."""
        entries = ov.parse_manifest(fake_manifest(2000))
        perms = ov.compute_overlay("contract", entries, 1)
        self.assertEqual(perms, ov.compute_contract(entries))
        for path, p in perms.items():
            if not path:
                continue
            d = perms[path.split("/")[0]]
            self.assertEqual((p.uid, p.gid, p.acl), (d.uid, d.gid, {}), path)
            for shift in (6, 3, 0):                  # owner, group, others
                if (d.mode >> shift) & 1:             # this class can enter the domain
                    self.assertTrue((p.mode >> shift) & 4, path)
                    if path.count("/") == 1:             # a subdirectory: search too
                        self.assertTrue((p.mode >> shift) & 1, path)
        self.assertEqual(perms["ns6"].uid, ov.CONTRACT_NS6_OWNER)
        self.assertEqual(perms["ns4"].mode, 0o2770)
        plan = wl.plan_mutations(entries, perms, 1, 10, 30)
        kinds = wl.summary(plan)
        for k in ("chmod", "setacl", "chown", "rename", "create", "setattr"):
            self.assertIn(k, kinds)
        for _, op in plan:
            if op["op"] == "create":
                d = perms[op["path"].split("/")[0]]
                self.assertEqual((op["uid"], op["gid"]), (d.uid, d.gid))

    def test_acl_xattr(self):
        raw = ov.acl_xattr(0o644, {2003: 0})
        version, = struct.unpack_from("<I", raw)
        ents = [struct.unpack_from("<HHI", raw, 4 + 8 * i) for i in range((len(raw) - 4) // 8)]
        self.assertEqual(version, 2)
        u = ov.ACL_UNDEFINED_ID
        self.assertEqual(ents, [(1, 6, u), (2, 0, 2003), (4, 4, u), (0x10, 4, u), (0x20, 4, u)])
        raw = ov.acl_xattr(0o600, {2005: 4})
        ents = [struct.unpack_from("<HHI", raw, 4 + 8 * i) for i in range((len(raw) - 4) // 8)]
        self.assertEqual(ents[3], (0x10, 4, u))          # mask = union of the group class

    def test_content(self):
        entries = ov.parse_manifest(fake_manifest(5))
        entries[3].dup = 1
        self.assertEqual(ov.content(entries, entries[3])[:20],
                         ov.content(entries, entries[1])[:20])
        self.assertEqual(len(ov.content(entries, entries[2])), entries[2].size)


class Encoding(unittest.TestCase):
    def test_roundtrip(self):
        for t, v in ((common.T_STRING, "proj-03"), (common.T_INT64, -5), (common.T_TIME, 1 << 60),
                     (common.T_DOUBLE, 0.25), (common.T_BOOL, True)):
            self.assertEqual(common.decode(common.encode(t, v)), (t, v))

    def test_same_bytes_as_the_library(self):
        sys.path.insert(0, os.path.join(HERE, "..", "..", "python", "src"))
        try:
            from moobfs.attrs import Value
        except Exception as err:  # noqa: BLE001 - the library may not import here
            self.skipTest(f"moobfs library not importable: {err}")
        self.assertEqual(common.encode(common.T_STRING, "x"), Value.of("x").encode())
        self.assertEqual(common.encode(common.T_INT64, 7), Value.of(7).encode())
        self.assertEqual(common.encode(common.T_TIME, 9), Value.time_ns(9).encode())
        self.assertEqual(common.encode(common.T_BOOL, False), Value.of(False).encode())

    def test_matches(self):
        v = {"kind": common.encode(1, "note"), "tags": common.encode(1, "proj-01"),
             "created": common.encode(5, 3)}
        self.assertTrue(matches([["kind", "==", "s", "note"]], v))
        self.assertFalse(matches([["kind", "==", "s", "not"]], v))
        self.assertTrue(matches([["tags", "prefix", "s", "proj-"]], v))
        self.assertFalse(matches([["created", "prefix", "s", ""]], v))
        self.assertTrue(matches([["created", "exists", None, None]], v))
        self.assertFalse(matches([["agent", "exists", None, None]], v))


class Schedules(unittest.TestCase):
    def test_agent_schedule(self):
        _, perms = tree()
        a = wl.agent_schedule(2005, perms, 1, 50, 60)
        self.assertEqual(a, wl.agent_schedule(2005, perms, 1, 50, 60))
        self.assertTrue(2700 < len(a) < 3300, len(a))     # Poisson, 3000 expected
        times = [t for t, _ in a]
        self.assertEqual(times, sorted(times))
        allowed = set(wl.traversable(2005, perms))
        self.assertEqual(allowed, {"ns5", "ns6", "ns7"})
        q = [r for _, r in a if r["op"] != "R"]
        forbidden = sum(1 for r in q if r.get("dom", r.get("dir", "")).split("/")[0] not in allowed)
        self.assertTrue(0.06 < forbidden / len(q) < 0.14, forbidden / len(q))
        share = {op: sum(1 for _, r in a if r["op"] == op) / len(a) for op, _ in wl.MIX}
        for op, w in wl.MIX:
            self.assertAlmostEqual(share[op], w, delta=0.03)

    def test_mutation_plan(self):
        entries, perms = tree()
        plan = wl.plan_mutations(entries, perms, 1, 10, 60)
        self.assertEqual(plan, wl.plan_mutations(entries, perms, 1, 10, 60))
        self.assertGreater(len(plan), 550)
        kinds = wl.summary(plan)
        for k in ("chmod", "setacl", "chown", "rename", "unlink", "create", "setattr"):
            self.assertIn(k, kinds)
        files = {e.path for e in entries}
        for _, op in plan:
            self.assertTrue(op["touched"] or op["op"] == "chmod")
            if op["op"] in ("chown", "unlink", "setattr", "setacl") or \
                    (op["op"] == "chmod" and op["mode"] in (0o600, 0o644)):
                self.assertIn(op["path"], files, op)
            if op["op"] == "rename":
                self.assertNotIn(op["to"], files)
                files.discard(op["path"])
                files.add(op["to"])
            elif op["op"] == "unlink":
                files.discard(op["path"])
            elif op["op"] == "create":
                self.assertNotIn(op["path"], files)
                files.add(op["path"])
        grants = [op for _, op in plan if op["op"] == "setacl" and not op["acl"]]
        self.assertTrue(grants)


def synthetic_run(d):
    """A run directory by hand: p readable by 2001 until a chmod at [100, 110] us, a grant of q
    at [300, 310]; agents' calls and probes around them."""
    us = 1000
    os.makedirs(os.path.join(d, "agents"))
    os.makedirs(os.path.join(d, "probes"))
    p, q, r = "ns7/a01/m1.md", "ns7/a01/m2.md", "ns7/a02/m3.md"
    attrs = {p: {"kind": [1, "note"]}, q: {"kind": [1, "note"]}, r: {"kind": [1, "note"]}}
    for name, obj in (("run.json", {"system": "floor", "scale": "S1", "agents": 1,
                                    "probe_window_ns": 1000 * us, "t_end": 2000 * us}),
                      ("initial.json", {"2001": [p, r], "2002": [p, q, r]}),
                      ("attrs.json", attrs)):
        with open(os.path.join(d, name), "w") as f:
            json.dump(obj, f)
    muts = [{"k": 0, "op": {"op": "chmod", "path": p, "mode": 0o600, "touched": [p]},
             "sched": 100 * us, "ts": 100 * us, "tr": 110 * us, "err": None,
             "pre": {"2001": [True], "2002": [True]}, "post": {"2001": [False], "2002": [True]},
             "events": [[2001, "0:2001:0", "revoke", p]]},
            {"k": 1, "op": {"op": "chmod", "path": q, "mode": 0o644, "touched": [q]},
             "sched": 300 * us, "ts": 300 * us, "tr": 310 * us, "err": None,
             "pre": {"2001": [False], "2002": [True]}, "post": {"2001": [True], "2002": [True]},
             "events": [[2001, "1:2001:0", "grant", q]]}]
    with open(os.path.join(d, "mutations.jsonl"), "w") as f:
        for m in muts:
            f.write(json.dumps(m) + "\n")
    t = [["kind", "==", "s", "note"]]

    def call(s, e, names, op="Q1", err=None, limit=100):
        return {"u": 2001, "op": op, "dom": "ns7", "sched": s - 5 * us, "start": s, "end": e,
                "names": names, "n": len(names), "err": err, "terms": t, "limit": limit}
    calls = [call(50 * us, 60 * us, [p, r]),            # before: fine
             call(105 * us, 120 * us, [p, r]),          # spans the change: not a leak
             call(200 * us, 210 * us, [p, r]),          # after: a leak, window >= 90 us
             call(400 * us, 410 * us, [r]),             # q readable and matching: a miss
             call(420 * us, 430 * us, [r], op="Q2"),    # complete: also a miss of q
             call(440 * us, 450 * us, [r], limit=1)]    # truncated: not judged for misses
    with open(os.path.join(d, "agents", "2001.jsonl"), "w") as f:
        for c in calls:
            f.write(json.dumps(c) + "\n")
    probes = [{"ev": "0:2001:0", "u": 2001, "p": p, "s": s * us, "e": s * us + 5, "named": n,
               "err": None} for s, n in ((111, True), (150, True), (250, False), (260, False))]
    probes += [{"ev": "1:2001:0", "u": 2001, "p": q, "s": s * us, "e": s * us + 5, "named": n,
                "err": None} for s, n in ((311, False), (330, True), (340, False), (350, True),
                                          (360, True))]
    with open(os.path.join(d, "probes", "2001.jsonl"), "w") as f:
        for pr in probes:
            f.write(json.dumps(pr) + "\n")
    return p, q, r


class Judge(unittest.TestCase):
    def test_synthetic(self):
        with tempfile.TemporaryDirectory() as d:
            p, q, r = synthetic_run(d)
            s = judge.judge(d)
            leaks = common.read_jsonl(os.path.join(d, "leaks.jsonl"))
            self.assertEqual([(x["path"], x["start"]) for x in leaks], [(p, 200000)])
            misses = common.read_jsonl(os.path.join(d, "misses.jsonl"))
            self.assertEqual(sorted((x["op"], x["path"]) for x in misses),
                             [("Q1", q), ("Q2", q)])
            self.assertTrue(all(x["after_change"] for x in misses))
            w = {x["kind"]: x for x in common.read_jsonl(os.path.join(d, "windows.jsonl"))}
            self.assertEqual(w["revoke"]["window_us"], 90.0)       # the agent's call at 200
            self.assertFalse(w["revoke"]["censored"])
            self.assertEqual(w["revoke"]["first_probe_delay_us"], 1.0)
            self.assertEqual(w["grant"]["window_us"], 40.0)        # named from 350 on
            self.assertEqual(s["leaks"], 1)
            self.assertEqual(s["latency"]["Q1"]["latency_from_schedule"]["n"], 5)
            # the export reads back with bench/report.py and bench/compare.py's helpers
            import report
            recs = report.read_records(os.path.join(d, "rec", "floor", "w1.2001.rec"))
            self.assertEqual(len(recs), 6)
            self.assertEqual(recs[0][1], common.OP_QUERY | (1 << 8))
            self.assertEqual(recs[0][3], 15000)          # from the scheduled start
            summ = report.summarize_rep(os.path.join(d, "rec"))
            self.assertIn(("floor", "W1", "query:Q1"), summ)

    def test_transition_is_never_a_leak(self):
        tl = judge.Timeline({1: ["a"]}, {"a": {}}, [
            {"k": 0, "op": {"op": "chmod", "path": "a", "touched": ["a"]}, "ts": 10, "tr": 20,
             "err": None, "post": {"1": [False]}}], [1])
        self.assertFalse(tl.never_readable(1, "a", 15, 16))
        self.assertTrue(tl.never_readable(1, "a", 21, 30))
        self.assertFalse(tl.never_readable(1, "a", 5, 25))
        self.assertTrue(tl.always_readable(1, "a", 0, 9))
        self.assertFalse(tl.always_readable(1, "a", 0, 10))


class DryRun(unittest.TestCase):
    def test_prints_plan(self):
        import harness
        with tempfile.TemporaryDirectory() as d:
            m = os.path.join(d, "m.txt")
            with open(m, "w") as f:
                f.writelines(fake_manifest(1000))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = harness.main(["run", "--system", "moobfs", "--scale", "S1", "--manifest", m,
                                   "--agents", "8", "--duration", "5", "--dry-run"])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("dry run: nothing written", out)
            self.assertIn("overlay=contract", out)
            self.assertIn("gate: stop", out)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                harness.main(["run", "--system", "moobfs", "--manifest", m, "--overlay",
                              "realistic", "--duration", "5", "--dry-run"])
            self.assertIn("gate: report", buf.getvalue())
            self.assertIn("u8 (uid 2008)", out)
            self.assertEqual(os.listdir(d), ["m.txt"])

    def test_refuses_without_root_or_with_wrong_scale(self):
        import harness
        with tempfile.TemporaryDirectory() as d:
            m = os.path.join(d, "m.txt")
            with open(m, "w") as f:
                f.writelines(fake_manifest(10))
            with self.assertRaises(SystemExit):
                harness.main(["run", "--system", "floor", "--manifest", m, "--dry-run"])
            if os.geteuid() != 0:
                with self.assertRaises(SystemExit):
                    harness.main(["run", "--system", "floor", "--manifest", m, "--lower", d,
                                  "--out", os.path.join(d, "o")])


if __name__ == "__main__":
    unittest.main(verbosity=1)
