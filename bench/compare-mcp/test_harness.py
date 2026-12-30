# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the comparison harness (journals 0379 and 0388): overlay, schedules, mutation
plan, encodings, the judge on a synthetic run, the export to bench/compare.py, --dry-run, and the
SQL back ends' permission rule, queries and broker (phase 2). No root, no module; the per-user
follower's test runs only on Linux (inotify, user.* attributes), unprivileged:

    python3 -I bench/compare-mcp/test_harness.py
"""
import contextlib
import errno
import io
import json
import os
import random
import stat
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
import sqlfollow  # noqa: E402
import sqlindex as sx  # noqa: E402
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


def straddle_run(d, end):
    """p revoked for 2001 at [100, 110] us and granted back at [500, 510]; q granted at
    [100, 110] and revoked at [500, 510]. One probe of each event and one agent's call start
    before the second change and end at `end` (journal 0397)."""
    us = 1000
    os.makedirs(os.path.join(d, "agents"))
    os.makedirs(os.path.join(d, "probes"))
    p, q = "ns7/a01/m1.md", "ns7/a01/m2.md"
    for name, obj in (("run.json", {"system": "floor", "scale": "S1", "agents": 1,
                                    "probe_window_ns": 2000 * us, "t_end": 3000 * us}),
                      ("initial.json", {"2001": [p]}),
                      ("attrs.json", {p: {"kind": [1, "note"]}, q: {"kind": [1, "note"]}})):
        with open(os.path.join(d, name), "w") as f:
            json.dump(obj, f)

    def mut(k, ts, ok_p, ok_q, events):
        return {"k": k, "op": {"op": "chmod", "path": p, "mode": 0o600, "touched": [p, q]},
                "sched": ts * us, "ts": ts * us, "tr": (ts + 10) * us, "err": None,
                "pre": {"2001": [not ok_p, not ok_q]}, "post": {"2001": [ok_p, ok_q]},
                "events": events}
    muts = [mut(0, 100, False, True, [[2001, "0:2001:0", "revoke", p],
                                      [2001, "0:2001:1", "grant", q]]),
            mut(1, 500, True, False, [[2001, "1:2001:0", "grant", p],
                                      [2001, "1:2001:1", "revoke", q]])]
    with open(os.path.join(d, "mutations.jsonl"), "w") as f:
        for m in muts:
            f.write(json.dumps(m) + "\n")
    probes = [{"ev": "0:2001:0", "u": 2001, "p": p, "s": s * us, "e": e * us, "named": n,
               "err": None} for s, e, n in ((120, 125, False), (490, end, True))]
    probes += [{"ev": "0:2001:1", "u": 2001, "p": q, "s": s * us, "e": e * us, "named": n,
                "err": None} for s, e, n in ((120, 125, False), (200, 205, True),
                                             (490, end, False))]
    with open(os.path.join(d, "probes", "2001.jsonl"), "w") as f:
        for pr in probes:
            f.write(json.dumps(pr) + "\n")
    call = {"u": 2001, "op": "Q1", "dom": "ns7", "sched": 495 * us, "start": 495 * us,
            "end": (end + 2) * us, "names": [p], "n": 1, "err": None,
            "terms": [["kind", "==", "s", "note"]], "limit": 100}
    with open(os.path.join(d, "agents", "2001.jsonl"), "w") as f:
        f.write(json.dumps(call) + "\n")
    return p, q


class JudgeStraddle(unittest.TestCase):
    """A probe or a call that starts before a file's next change and ends after it is not
    counted in the window of the earlier change (journal 0397)."""

    def windows(self, end):
        with tempfile.TemporaryDirectory() as d:
            straddle_run(d, end)
            s = judge.judge(d)
            rows = common.read_jsonl(os.path.join(d, "windows.jsonl"))
            return s, {x["ev"]: x for x in rows}

    def test_straddling_probe_and_call_are_left_out(self):
        s, w = self.windows(520)
        rv, gr = w["0:2001:0"], w["0:2001:1"]
        self.assertEqual(rv["window_us"], 0)              # not 385 (the call at 495)
        self.assertFalse(rv["censored"])
        self.assertEqual(rv["straddling"], 1)
        self.assertEqual(rv["probes"], 2)
        self.assertEqual(gr["window_us"], 90.0)           # named from 200 on, not censored
        self.assertFalse(gr["censored"])
        self.assertEqual(s["windows"]["revoke"]["max_us"], 0)
        self.assertEqual(s["windows"]["revoke"]["censored"], 0)

    def test_probe_and_call_that_end_before_the_change_count(self):
        s, w = self.windows(497)
        rv, gr = w["0:2001:0"], w["0:2001:1"]
        self.assertEqual(rv["window_us"], 385.0)          # the agent's call at 495, ended 499
        self.assertTrue(rv["censored"])                   # the last probe still named p
        self.assertEqual(rv["straddling"], 0)
        self.assertIsNone(gr["window_us"])                # the last probe did not name q
        self.assertTrue(gr["censored"])


class E10Channel(unittest.TestCase):
    """The FUSE opponent's query channel (e10chan.py) against bench/e10/e10.h."""
    TERMS = [["kind", "==", "s", "note"], ["tags", "prefix", "s", "proj-"],
             ["created", "exists", None, None]]

    def test_request_layout(self):
        import e10chan as ec
        self.assertEqual(ec.REQ_SIZE, 4920)
        tt = [ec.term_tuple(t) for t in self.TERMS]
        raw = ec.pack_request("ns6", tt, ["created", "time", True], 20)
        self.assertEqual(len(raw), ec.REQ_SIZE)
        self.assertEqual(struct.unpack_from("<II", raw), (ec.REQ_MAGIC, ec.REQ_QUERY))
        self.assertEqual(raw[8:11], b"ns6")
        sys.path.insert(0, os.path.join(HERE, "..", "..", "python", "src"))
        try:
            from moobfs import _uapi as u
        except Exception:           # noqa: BLE001 - ctypes or the library missing
            self.skipTest("python/src/moobfs not importable")
        import ctypes
        self.assertEqual(ctypes.sizeof(u.Query2), ec.REQ_SIZE - 264)
        q = u.Query2.from_buffer_copy(raw[264:])
        self.assertEqual((q.version, q.nterms, q.limit, q.flags), (2, 3, 20, 0))
        self.assertEqual((q.order_by, q.order, q.order_type), (b"created", 2, u.T_TIME))
        self.assertEqual((q.terms[0].name, q.terms[0].op, q.terms[0].type, q.terms[0].len),
                         (b"kind", u.OP_EQ, u.T_STRING, 4))
        self.assertEqual(bytes(q.terms[0].value[:4]), b"note")
        self.assertEqual((q.terms[1].op, bytes(q.terms[1].value[:5])), (u.OP_PREFIX, b"proj-"))
        self.assertEqual((q.terms[2].op, q.terms[2].type, q.terms[2].len), (u.OP_EXISTS, 0, 0))
        self.assertEqual(q.terms[3].name, b"")

    def test_xattr_name(self):
        import e10chan as ec
        tt = [ec.term_tuple(["kind", "==", "s", "note"])]
        self.assertEqual(ec.xattr_name("ns6", tt, None, 100),
                         "user.e10q.q/100//0/0/ns6/1/kind/1/1/0/6e6f7465")
        self.assertEqual(ec.xattr_name("ns6", [], ["created", "time", True], 20),
                         "user.e10q.q/20/created/2/5/ns6/0")
        self.assertEqual(ec.xattr_name("x", [], null=True), "user.e10q.n")
        long_ = [ec.term_tuple(["tags", "==", "s", "v" * 120])]
        self.assertIsNone(ec.xattr_name("ns6", long_, None, 100))

    def test_reply(self):
        import e10chan as ec
        recs = b"".join(struct.pack("<QH", i, len(p)) + p
                        for i, p in ((7, b"ns6/a01/m1.md"), (9, b"ns6/a02/m2.md")))
        hdr = struct.pack("<IiIIQ", ec.REP_MAGIC, 0, 2, 1, 24 + len(recs))
        self.assertEqual(ec.parse_reply(hdr + recs), (["ns6/a01/m1.md", "ns6/a02/m2.md"], True))
        self.assertEqual(ec.reply_bytes(hdr), 24 + len(recs))
        bad = struct.pack("<IiIIQ", ec.REP_MAGIC, -13, 0, 0, 24)
        with self.assertRaises(OSError) as cm:
            ec.parse_reply(bad)
        self.assertEqual(cm.exception.errno, 13)

    @unittest.skipUnless(sys.platform == "linux", "bench/e10/e10.h needs Linux headers")
    def test_same_name_as_e10h(self):
        """The Python encoder against e10_req_encode() compiled from the header itself."""
        import shutil
        import subprocess
        import e10chan as ec
        cc = shutil.which("cc")
        if not cc:
            self.skipTest("no C compiler")
        top = os.path.join(HERE, "..", "..")
        src = r"""
#include "e10.h"
int main(void) {
	struct e10_req r = {0};
	char out[256];
	r.kind = E10_REQ_QUERY; r.q.limit = 100; strcpy(r.domain, "ns6"); r.q.nterms = 2;
	strcpy(r.q.terms[0].name, "kind"); r.q.terms[0].op = 1; r.q.terms[0].type = 1;
	r.q.terms[0].len = 4; memcpy(r.q.terms[0].value, "note", 4);
	strcpy(r.q.terms[1].name, "tags"); r.q.terms[1].op = 6; r.q.terms[1].type = 1;
	r.q.terms[1].len = 5; memcpy(r.q.terms[1].value, "proj-", 5);
	if (!e10_req_encode(&r, out, sizeof out)) return 1;
	printf("%zu %s\n", sizeof(struct e10_req), out);
	return 0;
}
"""
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "t.c"), "w") as f:
                f.write(src)
            subprocess.run([cc, "-I", os.path.join(top, "include"), "-I",
                            os.path.join(top, "bench", "e10"), "-o", os.path.join(d, "t"),
                            os.path.join(d, "t.c")], check=True)
            size, name = subprocess.run([os.path.join(d, "t")], check=True, capture_output=True,
                                        text=True).stdout.split()
        tt = [ec.term_tuple(["kind", "==", "s", "note"]),
              ec.term_tuple(["tags", "prefix", "s", "proj-"])]
        self.assertEqual(int(size), ec.REQ_SIZE)
        self.assertEqual(name, ec.xattr_name("ns6", tt, None, 100))


class FuseClient(unittest.TestCase):
    """What the fuse back ends do around the opponent: offset pages, scope, the limit."""

    class FakeChannel:
        def __init__(self, names):
            self.names, self.asked = names, []

        def ask(self, domain, terms, order=None, limit=4096):
            self.asked.append(limit)
            return self.names[:limit], len(self.names) > limit

    def backend(self, names):
        from backends import FuseKernel
        be = FuseKernel.__new__(FuseKernel)
        be.ch = self.FakeChannel(names)
        return be

    def test_pages_scope_and_limit(self):
        import errno
        names = [f"ns6/{'s1' if i % 2 else 's2'}/m{i}.md" for i in range(120)]
        be = self.backend(names)
        got, cur, pages = [], None, 0
        while True:
            page, cur = be.query("ns6", [], None, 50, cur)
            got += page
            pages += 1
            if cur is None:
                break
        self.assertEqual((got, pages, be.ch.asked), (names, 3, [50, 100, 150]))
        self.assertEqual(be.query("ns6", [], scope="s1")[0], names[1::2])
        self.assertEqual(be.query("ns6", [])[0], names)
        big = self.backend([f"ns6/m{i}" for i in range(5000)])
        for kw in ({}, {"scope": "s1"}, {"limit": 50, "cursor": 4090}):
            with self.assertRaises(OSError) as cm:
                big.query("ns6", [], **kw)
            self.assertEqual(cm.exception.errno, errno.E2BIG)


class BackendTree(unittest.TestCase):
    """Every back end names the tree its agent lists and reads (agents.run_agent uses be.tree;
    the SQL back ends lacked it when phase 3 was rebased on phase 2, journal 0389)."""

    def test_sql_backends_keep_the_lower(self):
        import socket
        import backends
        with tempfile.TemporaryDirectory(dir="/tmp") as d:
            os.makedirs(os.path.join(d, "sock"))
            os.makedirs(os.path.join(d, f"u{os.getuid()}"))
            sx.open_db(os.path.join(d, f"u{os.getuid()}", "index.db"), write=True).close()
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(os.path.join(d, "sock", "broker.sock"))
            srv.listen(1)
            old = backends.STATE
            backends.configure(d)
            try:
                for cls in (backends.SqlRoot, backends.SqlUser, backends.Floor):
                    self.assertEqual(cls("/lower").tree, "/lower", cls.name)
            finally:
                backends.configure(old)
                srv.close()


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
            for system, want in (("fuse-kernel", "--authz kernel --passthrough"),
                                 ("fuse-user", "one per user (8)")):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    harness.main(["run", "--system", system, "--manifest", m, "--duration",
                                  "5", "--dry-run"])
                self.assertIn(want, buf.getvalue())
                self.assertIn("exploratory until E10's outside review", buf.getvalue())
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


# ---- the SQL back ends (phase 2, journal 0388) ---------------------------------------------
def eff_mode(perm):
    """The mode the kernel keeps once the ACL is set: its group bits become the mask, which
    acl_xattr computes as setfacl does (the group class and every named user)."""
    if not perm.acl:
        return perm.mode
    mask = (perm.mode >> 3) & 7
    for p in perm.acl.values():
        mask |= p
    return (perm.mode & ~0o070) | (mask << 3)


def model_may(uid, perm, want):
    """An independent model of the kernel's rule on the overlay's Perm objects (not the raw
    ACL), for the cases the overlays produce."""
    groups = set(common.groups_of(uid))
    mode = eff_mode(perm)
    if uid == perm.uid:
        bits = mode >> 6
    elif perm.acl and uid in perm.acl:
        bits = perm.acl[uid] & (mode >> 3)
    elif perm.gid in groups:
        bits = mode >> 3
    else:
        bits = mode
    return (bits & want) == want


def model_reach(uid, perms, path):
    parts = path.split("/")
    if not model_may(uid, perms[""], 1):
        return False
    for i in range(1, len(parts)):
        if not model_may(uid, perms["/".join(parts[:i])], 5):
            return False
    return model_may(uid, perms[path], 4)


def sql_db(entries, perms):
    conn = sx.open_db(":memory:", write=True)
    conn.execute("BEGIN")
    files = {e.path for e in entries}
    for path, p in perms.items():
        acl = ov.acl_xattr(p.mode, p.acl) if p.acl else None
        if path in files:
            continue
        sx.put_dir(conn, path, p.uid, p.gid, p.mode, acl)
    for e in entries:
        p = perms[e.path]
        raw = {n: common.encode(t, v) for n, (t, v) in e.attrs.items()}
        sx.put_file(conn, sx.file_row(e.index + 1, e.path, raw, p.uid, p.gid, eff_mode(p),
                                      ov.acl_xattr(p.mode, p.acl) if p.acl else None))
    conn.execute("COMMIT")
    return conn


class SqlRule(unittest.TestCase):
    def test_mode_bits(self):
        u1 = (2001, set(common.groups_of(2001)))
        u5 = (2005, set(common.groups_of(2005)))
        self.assertTrue(sx.may(u1, 2001, 2001, 0o600, None, 4))
        self.assertFalse(sx.may(u5, 2001, 2001, 0o600, None, 4))
        self.assertTrue(sx.may(u1, 0, 2100, 0o2770, None, 5))      # team member
        self.assertFalse(sx.may(u5, 0, 2100, 0o2770, None, 5))
        self.assertFalse(sx.may(u1, 0, 2100, 0o604, None, 4))      # a member gets group bits
        self.assertTrue(sx.may(u5, 0, 2100, 0o604, None, 4))
        self.assertFalse(sx.may(u1, 2001, 2001, 0o044, None, 4))   # the owner gets owner bits
        self.assertTrue(sx.may(u5, 0, 0, 0o711, None, 1))
        self.assertFalse(sx.may(u5, 0, 0, 0o711, None, 5))

    def test_acl(self):
        u3 = (2003, set(common.groups_of(2003)))
        deny = ov.acl_xattr(0o644, {2003: 0})
        self.assertFalse(sx.may(u3, 2007, 2007, 0o644, deny, 4))
        self.assertTrue(sx.may((2004, {2004}), 2007, 2007, 0o644, deny, 4))
        grant = ov.acl_xattr(0o600, {2003: 4})                 # mask r--: mode 0640
        self.assertTrue(sx.may(u3, 2007, 2007, 0o640, grant, 4))
        self.assertFalse(sx.may((2004, {2004}), 2007, 2007, 0o640, grant, 4))
        masked = ov.acl_xattr(0o600, {2003: 4})                # mask cut to ---
        self.assertFalse(sx.may(u3, 2007, 2007, 0o600, masked, 4))
        # mode group bits 0: the kernel skips the ACL and uses the other bits
        self.assertTrue(sx.may(u3, 2007, 2007, 0o604, deny, 4))
        self.assertEqual(sx.parse_acl(deny)[1], (sx.ACL_USER, 0, 2003))

    def test_rule_matches_model_on_realistic_overlay(self):
        entries, perms = tree(600)
        dirs = {p: (v.uid, v.gid, v.mode, ov.acl_xattr(v.mode, v.acl) if v.acl else None)
                for p, v in perms.items() if p not in {e.path for e in entries}}
        for uid in common.UIDS:
            acc = sx.Access((uid, set(common.groups_of(uid))), dirs)
            for e in entries:
                p = perms[e.path]
                row = (e.path, 0, sx.dir_of(e.path), p.uid, p.gid, eff_mode(p),
                       ov.acl_xattr(p.mode, p.acl) if p.acl else None, 0)
                self.assertEqual(acc.file_ok(row), model_reach(uid, perms, e.path),
                                 (uid, e.path, p.mode, p.acl))


class SqlQueries(unittest.TestCase):
    def setUp(self):
        self.entries, self.perms = tree(800)
        self.conn = sql_db(self.entries, self.perms)

    def tearDown(self):
        self.conn.close()

    def reference(self, uid, dom, terms, scope=None):
        prefix = f"{dom}/{scope}/" if scope else f"{dom}/"
        out = []
        for e in self.entries:
            raw = {n: common.encode(t, v) for n, (t, v) in e.attrs.items()}
            if e.path.startswith(prefix) and matches(terms, raw) and \
                    model_reach(uid, self.perms, e.path):
                out.append(e)
        return out

    def ask(self, uid, req):
        return sqlfollow.answer(self.conn, (uid, set(common.groups_of(uid))), req, {})

    def test_shapes_against_reference(self):
        for uid in (2001, 2003, 2005, 2008):
            for dom in wl.DOMAINS:
                note = [["kind", "==", "s", "note"]]
                got = self.ask(uid, {"dom": dom, "terms": note})
                if not model_may(uid, self.perms[dom], 4):
                    self.assertEqual(got, {"err": errno.EACCES})
                    continue
                ref = self.reference(uid, dom, note)
                self.assertEqual(got["names"], [e.path for e in ref])       # by inode
                q2 = [["namespace", "==", "s", dom], ["agent", "==", "s", "a03"]]
                self.assertEqual(sorted(self.ask(uid, {"dom": dom, "terms": q2})["names"]),
                                 sorted(e.path for e in self.reference(uid, dom, q2)))
                q3 = [["created", "exists", None, None]]
                ref3 = sorted(self.reference(uid, dom, q3),
                              key=lambda e: (e.attrs["created"][1], e.index + 1), reverse=True)
                got3 = self.ask(uid, {"dom": dom, "terms": q3, "order": ["created", "time", 1],
                                      "limit": 20})
                self.assertEqual(got3["names"], [e.path for e in ref3[:20]])
                for sd in sorted(k for k in self.perms if k.startswith(dom + "/")
                                 and k.count("/") == 1)[:3]:
                    sc = sd.split("/", 1)[1]
                    q4 = [["tags", "prefix", "s", "proj-"]]
                    self.assertEqual(
                        sorted(self.ask(uid, {"dom": dom, "terms": q4, "scope": sc})["names"]),
                        sorted(e.path for e in self.reference(uid, dom, q4, sc)))
                names, cur, pages = [], None, 0
                while True:
                    r = self.ask(uid, {"dom": dom, "terms": note, "limit": 7, "cursor": cur})
                    names += r["names"]
                    cur = r["cursor"]
                    pages += 1
                    self.assertLessEqual(len(r["names"]), 7)
                    if cur is None:
                        break
                self.assertEqual(names, [e.path for e in ref])
                self.assertEqual(pages, max(1, -(-len(ref) // 7)))

    def test_rule_has_teeth(self):
        """Without the broker's rule the same query names files the caller cannot read, so the
        reference comparison above would fail: the realistic overlay's ns6 for u5."""
        note = [["kind", "==", "s", "note"]]
        everything, _ = sx.run_query(self.conn, "ns6", note)
        allowed = self.ask(2005, {"dom": "ns6", "terms": note})["names"]
        self.assertLess(len(allowed), len(everything))
        self.assertEqual(allowed, [e.path for e in self.reference(2005, "ns6", note)])

    def test_typed_and_prefix_bounds(self):
        self.assertEqual(sx._upper(b"\x01proj-"), b"\x01proj.")
        self.assertEqual(sx._upper(b"\x01\xff"), b"\x02")
        self.assertIsNone(sx._upper(b"\xff"))
        self.assertEqual(sx._subtree("ns6/a03"), ("ns6/a03/", "ns6/a030"))
        with self.assertRaises(ValueError):
            sx.build("ns7", [["score", "==", "i", 1]])

    def test_gen_moves_with_directories_only(self):
        gen = self.conn.execute("SELECT v FROM meta").fetchone()[0]
        self.assertFalse(sx.put_dir(self.conn, "ns7", 0, 0, 0o755, None))
        self.assertTrue(sx.put_dir(self.conn, "ns7", 0, 0, 0o700, None))
        sx.drop(self.conn, "ns7/a01")
        self.assertEqual(self.conn.execute("SELECT v FROM meta").fetchone()[0], gen + 2)
        self.assertEqual(self.conn.execute(
            "SELECT count(*) FROM files WHERE path LIKE 'ns7/a01/%'").fetchone()[0], 0)

    def test_fanotify_parse(self):
        fh = struct.pack("=Ii", 8, 1) + b"\x01" * 8
        name = b"m1.md\0\0\0"
        info = struct.pack("=BBH", 2, 0, 4 + 8 + len(fh) + len(name)) + b"\0" * 8 + fh + name
        ev = sqlfollow.FAN_META.pack(24 + len(info), 3, 0, 24, sqlfollow.FAN_ATTRIB, -1, 7)
        dfid = struct.pack("=BBH", 3, 0, 4 + 8 + len(fh)) + b"\0" * 8 + fh
        ev2 = sqlfollow.FAN_META.pack(24 + len(dfid), 3, 0, 24,
                                      sqlfollow.FAN_ATTRIB | sqlfollow.FAN_ONDIR, -1, 7)
        got = sqlfollow.parse_fanotify(ev + info + ev2 + dfid)
        self.assertEqual(got, [(sqlfollow.FAN_ATTRIB, [(2, fh, b"m1.md")]),
                               (sqlfollow.FAN_ATTRIB | sqlfollow.FAN_ONDIR, [(3, fh, None)])])
        ino = struct.pack("=iIII", 3, sqlfollow.IN_ATTRIB, 0, 8) + b"a.md\0\0\0\0"
        self.assertEqual(sqlfollow.parse_inotify(ino), [(3, sqlfollow.IN_ATTRIB, "a.md")])


@unittest.skipUnless(sys.platform == "linux", "inotify and user.* attributes: Linux only")
class SqlUserFollower(unittest.TestCase):
    """The per-user follower's logic as the calling user, on a scratch tree: walk, then events
    for a file made unreadable, a directory made unlistable and listable again, a create."""

    def test_follow(self):
        with tempfile.TemporaryDirectory(dir=os.path.expanduser("~")) as d:
            lower = os.path.join(d, "t")
            for p in ("ns7/a01/m1.md", "ns7/a01/m2.md", "ns7/a02/m3.md"):
                full = os.path.join(lower, p)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w") as f:
                    f.write("x")
                try:
                    os.setxattr(full, "user.moob.kind", common.encode(1, "note"))
                except OSError as e:
                    self.skipTest(f"user.* attributes: {e}")
            conn = sx.open_db(os.path.join(d, "i.db"), write=True)
            fd = sqlfollow._check(sqlfollow.libc().inotify_init1(sqlfollow.IN_CLOEXEC |
                                                                  sqlfollow.IN_NONBLOCK), "init")
            ui = sqlfollow.UserIndex(lower, conn, fd)
            ui.walk("")
            note = [["kind", "==", "s", "note"]]

            def names():
                import select
                select.select([fd], [], [], 0.5)
                dirty = set()
                for wd, mask, name in sqlfollow.parse_inotify(sqlfollow._drain(fd)):
                    base = ui.wd.get(wd)
                    if base is not None and not mask & sqlfollow.IN_IGNORED:
                        dirty.add(f"{base}/{name}" if base and name else (name or base))
                for p in sorted(dirty, key=lambda p: (p.count("/"), p)):
                    ui.refresh(p)
                return sorted(sx.run_query(conn, "ns7", note)[0])
            self.assertEqual(names(), ["ns7/a01/m1.md", "ns7/a01/m2.md", "ns7/a02/m3.md"])
            if os.geteuid() == 0:
                self.skipTest("root reads everything: the rest needs an unprivileged user")
            os.chmod(os.path.join(lower, "ns7/a01/m1.md"), 0)
            self.assertEqual(names(), ["ns7/a01/m2.md", "ns7/a02/m3.md"])
            os.chmod(os.path.join(lower, "ns7/a02"), stat.S_IXUSR)
            self.assertEqual(names(), ["ns7/a01/m2.md"])
            os.chmod(os.path.join(lower, "ns7/a02"), 0o755)
            new = os.path.join(lower, "ns7/a01/c1.md")
            with open(new, "w") as f:
                f.write("y")
            os.setxattr(new, "user.moob.kind", common.encode(1, "note"))
            self.assertEqual(names(), ["ns7/a01/c1.md", "ns7/a01/m2.md", "ns7/a02/m3.md"])
            os.chmod(os.path.join(lower, "ns7/a01/m1.md"), 0o644)
            os.close(fd)


if __name__ == "__main__":
    unittest.main(verbosity=1)
