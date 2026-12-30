#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the Letta Code series (ADR-0064 phase 2, journal 0399): the port of Letta's
selection (letta_select.py), the scenario as memfs-v2 files (letta_backends.py), the adapter's
memfs-v2 attributes (bench/agent-trials/letta_adapter.py), the watcher's event handling and
polling (letta_watch.py), and an open-loop run on the stand-in back end, judged by ADR-0061's
judge when bench/compare-mcp/judge.py is present. Standard library only:

    python3 -s -B -m unittest discover -s bench/memory-frameworks -p 'test_letta.py'
"""
import contextlib
import io
import json
import os
import struct
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import letta_backends as lb  # noqa: E402
import letta_run  # noqa: E402
import letta_select as ls  # noqa: E402
import letta_watch as lw  # noqa: E402
import scenario as sc  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
CMCP = os.path.join(REPO, "bench", "compare-mcp")


def tree(root, files, mtimes=None):
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        if mtimes and rel in mtimes:
            os.utime(p, ns=(mtimes[rel], mtimes[rel]))


def fm(name, desc, body="body\n"):
    return f"---\nname: {name}\ndescription: {desc}\n---\n{body}"


class Pin(unittest.TestCase):
    def test_pin(self):
        self.assertEqual(ls.PIN["release"], "v0.34.130")
        self.assertEqual(len(ls.PIN["commit"]), 40)
        self.assertTrue(ls.PIN["npm_integrity"].startswith("sha512-"))
        for path, h in ls.PIN["sources_sha256"].items():
            self.assertEqual(len(h), 64, path)
            int(h, 16)


class FrontMatter(unittest.TestCase):
    def test_flat_and_body(self):
        f, body = ls.parse_frontmatter("---\nname: a\ndescription: fact: x; y\n---\n\nhello\n")
        self.assertEqual(f, {"name": "a", "description": "fact: x; y"})
        self.assertEqual(body, "hello")

    def test_none(self):
        self.assertEqual(ls.parse_frontmatter("# title\n"), ({}, "# title\n"))
        self.assertEqual(ls.parse_frontmatter("---\n---\nbody")[0], {})

    def test_block_scalars_and_lists(self):
        f, _ = ls.parse_frontmatter("---\ndescription: |\n  one\n  two\nname: n\n---\n")
        self.assertEqual(f["description"], "one\ntwo\n")
        f, _ = ls.parse_frontmatter("---\ndescription: >-\n  one\n  two\n---\n")
        self.assertEqual(f["description"], "one two")
        f, _ = ls.parse_frontmatter("---\ntags:\n  - a\n  - b\nname: x\n---\n")
        self.assertEqual(f["tags"], ["a", "b"])
        self.assertEqual(f["name"], "x")

    def test_crlf_and_bom(self):
        f, _ = ls.parse_frontmatter("\ufeff---\r\nname: a\r\ndescription: d\r\n---\r\n")
        self.assertEqual(f, {"name": "a", "description": "d"})


class ValidateV2(unittest.TestCase):
    def test_scenario_files_are_valid_memfs_v2(self):
        mems, _, _ = letta_run.plan(argv("plan", "--scale", "S0", "--series", "realistic"))
        for p, m in mems.items():
            self.assertEqual(ls.validate_v2(p, lb.render(m["key"], m["value"])), [], p)
        for space in sc.SPACES:
            for rel, text in lb.index_files(space).items():
                self.assertEqual(ls.validate_v2(f"{space}/{rel}", text), [], rel)

    def test_refusals(self):
        self.assertTrue(ls.validate_v2("MEMORY.md", "---\nname: x\n---\n"))
        self.assertTrue(ls.validate_v2("a.md", "no front matter"))
        self.assertTrue(ls.validate_v2("a.md", "---\nname: a\n"))
        self.assertIn("unknown frontmatter key 'kind'",
                      " ".join(ls.validate_v2("a.md", "---\nname: a\ndescription: d\nkind: x\n---\n")))
        self.assertTrue(ls.validate_v2("a.md", "---\nname: a\ndescription: ''\n---\n"))
        self.assertTrue(ls.validate_v2("a.md", "---\nname: a\n---\n"))
        self.assertTrue(ls.validate_v2("a.md", "---\nname: a\nname: b\ndescription: d\n---\n"))


class Layout(unittest.TestCase):
    PATHS = ["MEMORY.md", "persona.md", "human.md", "notes/MEMORY.md", "notes/m0.md",
             "deep/x/MEMORY.md", "deep/x/y.md", "skills/MEMORY.md", "skills/s/SKILL.md",
             "orphan/a.md"]

    def test_format(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(ls.detect_format(d), "memfs-v1")
            tree(d, {"MEMORY.md": "# x\n"})
            self.assertEqual(ls.detect_format(d), "memfs-v2")

    def test_prompt_reads_and_projection(self):
        fmt, reads = ls.prompt_reads(self.PATHS)
        self.assertEqual(fmt, "memfs-v2")
        self.assertEqual(reads, ["MEMORY.md", "human.md", "notes/MEMORY.md", "persona.md"])
        p = ls.projection_v2(self.PATHS)
        self.assertEqual(p["core"], ["human", "persona"])
        self.assertEqual(p["deferred"], ["notes"])
        self.assertTrue(p["root_index"])
        self.assertFalse(ls.is_projected_path("deep/x/y.md", set(self.PATHS), "memfs-v2"))
        self.assertTrue(ls.is_projected_path("notes/m0.md", set(self.PATHS), "memfs-v2"))
        self.assertFalse(ls.is_projected_path("orphan/a.md", set(self.PATHS), "memfs-v2"))
        fmt1, reads1 = ls.prompt_reads(["system/persona.md", "notes/a.md"])
        self.assertEqual((fmt1, reads1), ("memfs-v1", ["notes/a.md", "system/persona.md"]))

    def test_scenario_space_projection(self):
        paths = sorted(lb.index_files("u1")) + ["notes/m0000.md"]
        p = ls.projection_v2(paths)
        self.assertEqual(p, {"core": ["human", "persona"], "root_index": True,
                             "deferred": ["notes"]})


class Listing(unittest.TestCase):
    def test_order_limit_and_descriptions(self):
        t = 1_700_000_000 * 10**9
        files = {f"notes/n{i:02d}.md": fm(f"n{i:02d}", f"fact: t{i}") for i in range(14)}
        files["notes/MEMORY.md"] = "# notes\n"
        files["notes/.hidden.md"] = fm("h", "hidden")
        files["notes/sub/MEMORY.md"] = "# sub\n\nA [linked](x) paragraph\nover two lines.\n"
        mt = {r: t + i for i, r in enumerate(sorted(files))}
        mt["notes/n00.md"] = mt["notes/n01.md"] = t + 100        # a tie: by name
        mt["notes/sub/MEMORY.md"] = t + 200                      # a directory: its newest file
        with tempfile.TemporaryDirectory() as d:
            tree(d, files, mt)
            out = ls.listing(d, "notes")
        self.assertEqual(len(out), ls.MEMORY_MAX_ENTRIES)
        self.assertEqual(out[0][1:], ("notes/sub", "A linked paragraph over two lines."))
        self.assertEqual(out[1], ("file", "notes/n00.md", "fact: t0"))
        self.assertEqual(out[2][1], "notes/n01.md")
        self.assertNotIn("notes/.hidden.md", [x[1] for x in out])
        self.assertNotIn("notes/MEMORY.md", [x[1] for x in out])

    def test_search_dir(self):
        t = 1_700_000_000 * 10**9
        files = {"s/notes/a.md": fm("a", "fact: storage; importance 1; by u1"),
                 "s/notes/b.md": fm("b", "fact: storage tiering; importance 1; by u1"),
                 "s/notes/c.md": fm("c", "episode: storage; importance 1; by u1"),
                 "s/notes/MEMORY.md": "# notes\n"}
        with tempfile.TemporaryDirectory() as d:
            tree(d, files, {"s/notes/a.md": t, "s/notes/b.md": t + 5})
            sd = os.path.join(d, "s")
            self.assertEqual(ls.search_dir(sd, "notes", "fact: ", 10),
                             (["notes/b.md", "notes/a.md"], None))
            self.assertEqual(ls.search_dir(sd, "notes", "fact: storage;", 10),
                             (["notes/a.md"], None))
            self.assertEqual(ls.search_dir(sd, "notes", "fact: ", 1), (["notes/b.md"], None))
            if os.geteuid() != 0:
                os.chmod(os.path.join(sd, "notes", "b.md"), 0)
                self.assertEqual(ls.search_dir(sd, "notes", "fact: ", 10),
                                 (["notes/a.md"], None))
                os.chmod(os.path.join(sd, "notes"), 0)
                self.assertEqual(ls.search_dir(sd, "notes", "fact: ", 10), ([], "EACCES"))
                os.chmod(os.path.join(sd, "notes"), 0o700)


def argv(*a):
    ap = letta_run.main.__globals__["argparse"].ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("plan")
    for k, v in (("--series", "contract"), ("--scale", "S0"), ("--seed", 1), ("--agents", 8),
                 ("--rate", 5.0), ("--mut-rate", 2.0), ("--duration", 10.0)):
        s.add_argument(k, default=v, type=type(v))
    return ap.parse_args(list(a))


class Scenario(unittest.TestCase):
    def test_convert(self):
        args = argv("plan", "--scale", "S0", "--series", "realistic", "--duration", "30")
        mems, muts, agents = letta_run.plan(args)
        self.assertTrue(all(p.endswith(".md") and "/notes/" in p for p in mems))
        for _, ev in muts:
            for p in ev["touched"] + ([ev["path"]] if "path" in ev else []):
                self.assertRegex(p, r"^[a-z0-9]+/notes/[mn]\d+\.md$")
        pol = sc.Policy(mems)
        for _, ev in muts:
            pol.apply(ev)               # every event valid on the converted paths
        self.assertEqual(lb.md_path("team/m0001.json"), "team/notes/m0001.md")

    def test_prefix_and_render(self):
        v = {"kind": "fact", "topic": "storage", "importance": 3, "writer": "u1", "text": "t"}
        self.assertTrue(lb.description_of(v).startswith(lb.prefix_of({"kind": "fact"})))
        self.assertTrue(lb.description_of(v).startswith(
            lb.prefix_of({"kind": "fact", "topic": "storage"})))
        self.assertFalse(lb.description_of(dict(v, topic="storage tiering")).startswith(
            lb.prefix_of({"kind": "fact", "topic": "storage"})))
        self.assertEqual(ls.description(lb.render("k", v)), lb.description_of(v))

    def test_calls(self):
        mems, _, _ = letta_run.plan(argv("plan", "--scale", "S0", "--series", "realistic"))
        pol = sc.Policy(mems)
        p = "u1/notes/m0001.md"
        up = {"ev": "update", "path": p, "as": 2001, "value": {"kind": "episode"}}
        (call, path, a, who), = lb.letta_calls(up, "realistic", pol, lb.value_after(up, pol))
        self.assertEqual((call, path, who, a["mode"]), ("letta.write", p, 2001, 0o600))
        self.assertIn("description: episode: ", a["text"])
        share = {"ev": "share_item", "path": p, "to": 2007}
        self.assertEqual([c[1] for c in lb.letta_calls(share, "realistic", pol)],
                         ["u1", "u1/notes", p])
        self.assertEqual(lb.letta_calls({"ev": "forget", "path": p, "as": 2001}, "realistic",
                                        pol)[0][0], "letta.delete")
        self.assertEqual(lb.letta_calls({"ev": "revoke_item", "path": "team/notes/m0001.md"},
                                        "realistic", pol)[0][0], "chmod")

    def test_dry_run(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            letta_run.main(["plan", "--series", "realistic", "--scale", "S1", "--dry-run"])
        out = buf.getvalue()
        self.assertIn("v0.34.130", out)
        self.assertIn("nothing written", out)
        self.assertIn("description: ", out)


class Adapter(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, os.path.join(REPO, "python", "src"))
        sys.path.insert(0, os.path.join(REPO, "bench", "agent-trials"))
        import letta_adapter
        self.la = letta_adapter

    def test_v2_areas_and_attrs(self):
        la = self.la
        self.assertEqual([la.area_v2(r) for r in ("MEMORY.md", "persona.md", "notes/MEMORY.md",
                                                  "notes/a.md", "skills/s/SKILL.md")],
                         ["index", "core", "index", "deferred", "skills"])
        a = la.attrs_for("notes/a.md", fm("a", "fact: storage; importance 2; by u1"), 10**18,
                         "memfs-v2")
        self.assertEqual((a["label"], a["area"], a["name"]), ("notes/a", "deferred", "a"))
        self.assertEqual(a["description"], "fact: storage; importance 2; by u1")
        v1 = la.attrs_for("system/persona.md", "---\ndescription: d\nlimit: 5\n---\n", 1)
        self.assertEqual((v1["area"], v1["limit"]), ("system", 5))
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(la.detect_format(d), "memfs-v1")
            tree(d, {"MEMORY.md": "# m\n"})
            self.assertEqual(la.detect_format(d), "memfs-v2")

    def test_block_scalars_as_letta(self):
        """Maintainer's decision (b) of 2026-12-30, journal 0399: the adapter reads front matter
        with Letta's parser, so a description written as a YAML block scalar is indexed as Letta
        shows it, not as "|" or ">"."""
        la = self.la
        folded = "---\nname: a\ndescription: >\n  fact: storage;\n  importance 2\n---\nbody\n"
        a = la.attrs_for("notes/a.md", folded, 1, "memfs-v2")
        self.assertEqual(a["description"], "fact: storage; importance 2")
        self.assertEqual(a["description"], ls.description(folded))
        literal = "---\nname: b\ndescription: |-\n  line one\n  line two\n---\n"
        self.assertEqual(la.attrs_for("notes/b.md", literal, 1, "memfs-v2")["description"],
                         "line one\nline two")
        listy = "---\nname: c\ntags:\n  - x\ndescription: d\n---\n"
        self.assertNotIn("tags", la.front_matter(listy))
        self.assertEqual(la.front_matter("no front matter"), {})

    @unittest.skipUnless(hasattr(os, "setxattr"), "user xattrs need Linux")
    def test_sync_file(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("LETTA_XATTR_DIR")) as d:
            tree(d, {"MEMORY.md": "# m\n", "notes/a.md": fm("a", "fact: x")})
            try:
                a = self.la.sync_file(d, "notes/a.md", "memfs-v2")
            except OSError as e:
                self.skipTest(f"no user xattrs here: {e}")
            self.assertEqual(a["area"], "deferred")
            self.assertTrue(os.getxattr(os.path.join(d, "notes/a.md"),
                                        "user.moob.description").endswith(b"fact: x"))


class Watch(unittest.TestCase):
    def test_parse_events(self):
        name = b"a.md\0\0\0\0"
        buf = struct.pack("iIII", 3, lw.IN_CLOSE_WRITE, 0, len(name)) + name
        buf += struct.pack("iIII", 4, lw.IN_Q_OVERFLOW, 0, 0)
        self.assertEqual(lw.parse_events(buf), [(3, lw.IN_CLOSE_WRITE, 0, "a.md"),
                                                (4, lw.IN_Q_OVERFLOW, 0, "")])

    def test_handle(self):
        got = []
        with tempfile.TemporaryDirectory() as d:
            tree(d, {"u1/notes/a.md": "x", "u1/notes/new/b.md": "y"})
            w = lw.Watcher(d, got.append, poll_ms=1000)      # no inotify: handle() only
            w.wds = {1: "u1/notes", 2: ""}
            w.handle([(1, lw.IN_CLOSE_WRITE, 0, "a.md"), (1, lw.IN_CLOSE_WRITE, 0, "a.md"),
                      (1, lw.IN_CLOSE_WRITE, 0, ".tmp.md"), (1, lw.IN_MOVED_TO, 0, "c.txt"),
                      (2, lw.IN_CLOSE_WRITE, 0, "top.md"), (9, lw.IN_CLOSE_WRITE, 0, "z.md")])
            self.assertEqual(got, ["u1/notes/a.md"])
            w.handle([(1, lw.IN_CREATE | lw.IN_ISDIR, 0, "new")])
            self.assertEqual(got[-1], "u1/notes/new/b.md")
            w.handle([(1, lw.IN_IGNORED, 0, "")])
            self.assertNotIn(1, w.wds)

    def test_poll(self):
        got = []
        with tempfile.TemporaryDirectory() as d:
            tree(d, {"s/notes/a.md": "x", "s/MEMORY.md": "#"})
            w = lw.Watcher(d, got.append, poll_ms=5)
            w.scan()
            self.assertEqual(sorted(got), ["s/MEMORY.md", "s/notes/a.md"])
            got.clear()
            w.poll()
            self.assertEqual(got, [])
            p = os.path.join(d, "s/notes/a.md")
            os.utime(p, ns=(1, 10**18))
            w.poll()
            self.assertEqual(got, ["s/notes/a.md"])


@unittest.skipUnless(os.path.exists(os.path.join(CMCP, "judge.py")), "needs ADR-0061's judge")
class OpenLoop(unittest.TestCase):
    def judge(self, run_dir):
        sys.path.insert(0, CMCP)
        import judge
        return judge.judge(run_dir)

    def run_one(self, d, backend, series):
        out = os.path.join(d, f"run-{backend}-{series}")
        with contextlib.redirect_stdout(io.StringIO()):
            letta_run.main(["run", "--backend", backend, "--root", os.path.join(d, backend +
                            series), "--series", series, "--scale", "S0", "--duration", "3",
                            "--rate", "4", "--mut-rate", "3", "--poll-ms", "30", out])
        return out

    def test_inproc_runs_are_clean(self):
        with tempfile.TemporaryDirectory() as d:
            for backend in ("inproc", "inproc-index"):
                for series in sc.SERIES:
                    out = self.run_one(d, backend, series)
                    s = self.judge(out)
                    self.assertEqual((s["leaks"], s["misses"]), (0, 0), (backend, series))
                    with open(os.path.join(out, "run.json")) as f:
                        self.assertEqual(json.load(f)["oracle_policy_disagreements"], 0)
                    rp = out + "-policy"
                    letta_run.repolicy(out, rp)
                    self.assertEqual(self.judge(rp)["leaks"], 0)
                    if backend == "inproc-index" and series == "realistic":
                        fresh = s["windows"]["fresh"]
                        self.assertGreater(fresh["events"], 0)


if __name__ == "__main__":
    t0 = time.time()
    unittest.main()
