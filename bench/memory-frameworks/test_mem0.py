#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of the mem0 series (ADR-0064 phase 4, journal 0401): Mem0Store's mapping onto
mem0's calls, the app back end in an open-loop run judged by ADR-0061's judge, and, where the
platform has user extended attributes (Linux), the hybrid's two read paths on a plain
directory (moobfs.Domain's scan, not the module). mem0 itself is replaced by FakeMemory, which
keeps mem0's call shapes (add with infer=False, get, update with metadata, delete, search with
filters including a list as "any of") and nothing else. Standard library only:

    python3 -I bench/memory-frameworks/test_mem0.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, "..", "..", "python", "src"))
import lg_backends as be  # noqa: E402
import mem0_backends as mb  # noqa: E402
import mem0_helper as mh  # noqa: E402
import mem0_run  # noqa: E402
import openloop  # noqa: E402
import scenario as sc  # noqa: E402
from test_memfw import judge_run  # noqa: E402

PROMOTED = ("user_id", "agent_id", "run_id", "role")


class RecordingEmbedder:
    """Stands in for MockEmbeddings: the "vector" is the text it was asked to embed."""

    def embed(self, text, memory_action=None):
        return ("vec", text)


class FakeMemory:
    """mem0's Memory call shapes over a dict; results shaped as mem0 2.2.1 returns them."""

    def __init__(self):
        self.points = {}
        self.vectors = {}
        self.calls = []
        self.embedding_model = RecordingEmbedder()

    def add(self, text, *, user_id=None, metadata=None, infer=True):
        assert infer is False, "the series never asks mem0 to infer"
        mid = str(uuid.uuid4())
        self.vectors[mid] = self.embedding_model.embed(text, "add")
        self.points[mid] = dict(metadata or {}, data=text, user_id=user_id, role="user")
        self.calls.append("add")
        return {"results": [{"id": mid, "memory": text, "event": "ADD"}]}

    def _item(self, mid):
        p = self.points[mid]
        return {"id": mid, "memory": p["data"], "user_id": p["user_id"],
                "metadata": {k: v for k, v in p.items() if k not in PROMOTED + ("data",)}}

    def get(self, mid):
        return self._item(mid) if mid in self.points else None

    def update(self, mid, text=None, metadata=None):
        if mid not in self.points:
            raise ValueError(mid)
        self.points[mid].update({k: v for k, v in (metadata or {}).items()
                                 if k not in PROMOTED})
        if text is not None:
            self.points[mid]["data"] = text
            self.vectors[mid] = self.embedding_model.embed(text, "update")
        self.calls.append("update")

    def delete(self, mid):
        if mid not in self.points:
            raise ValueError(mid)
        del self.points[mid]
        self.calls.append("delete")

    def search(self, query, *, filters, top_k=20, threshold=0.1):
        assert query and "user_id" in filters

        def ok(p):
            return all((p.get(k) in v) if isinstance(v, list) else p.get(k) == v
                       for k, v in filters.items())
        hits = [self._item(m) for m in sorted(self.points) if ok(self.points[m])]
        self.calls.append("search")
        return {"results": hits[:top_k]}


class Mapping(unittest.TestCase):
    def test_store_shapes(self):
        m = FakeMemory()
        s = mb.Mem0Store(m)
        v = {"kind": "fact", "topic": "storage", "importance": 3, "writer": "u1", "text": "t"}
        s.put(("team",), "m0001", v)
        self.assertEqual(s.get(("team",), "m0001").value, v)
        s.put(("team",), "m0001", dict(v, kind="episode"))
        self.assertEqual(s.get(("team",), "m0001").value["kind"], "episode")
        self.assertEqual(len(m.points), 1)              # an update, not a second memory
        self.assertEqual([i.key for i in s.search(("team",), filter={"kind": "episode"})],
                         ["m0001"])
        self.assertEqual(s.search(("org",), filter={"kind": "episode"}), [])
        s.delete(("team",), "m0001")
        self.assertIsNone(s.get(("team",), "m0001"))
        self.assertEqual(m.points, {})

    def test_no_llm(self):
        with self.assertRaises(RuntimeError):
            mb.NoLLM().generate_response([])

    def test_query_text_and_attrs(self):
        self.assertEqual(mb.query_text({"topic": "ci matrix", "kind": "fact"}), "fact ci matrix")
        self.assertEqual(mh.attrs_of({"kind": "fact", "importance": 3, "mem0_id": "x",
                                      "key": "m1"}),
                         {"v.kind": "fact", "v.importance": 3.0, "v.mem0_id": "x"})


class AppOpenLoop(unittest.TestCase):
    """The app back end: AppBackend's authorization over Mem0Store, open loop."""

    def setUp(self):
        mem0_run.MEMORY_FACTORY = lambda args: FakeMemory()

    def tearDown(self):
        mem0_run.MEMORY_FACTORY = None

    def test_open_loop_run(self):
        for series in sc.SERIES:
            out = os.path.join(tempfile.mkdtemp(), "run")
            with contextlib.redirect_stdout(io.StringIO()):
                info = mem0_run.main(["--series", series, "--scale", "S0", "--duration", "3",
                                      "--rate", "10", "--mut-rate", "5", "--probe-window-s",
                                      "0.5", "--probe-period-ms", "5", out])
            self.assertEqual(info["system"], "mem0-app")
            self.assertEqual(info["thread_errors"], {})
            self.assertEqual(info["oracle_policy_disagreements"], 0)
            self.assertEqual(openloop.backends.__module__, "openloop")   # put back
            s = judge_run(self, out)
            self.assertEqual((s["leaks"], s["misses"]), (0, 0), series)
            self.assertGreater(s["probes"], 0)
            self.assertEqual(max(w for _, w in openloop.revoke_windows(out)), 0)


def xattrs_work():
    if not hasattr(os, "setxattr"):
        return False
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "f")
        open(p, "w").close()
        os.setxattr(p, "user.moob.test", b"x")
        return True
    except OSError:
        return False
    finally:
        shutil.rmtree(d)


@unittest.skipUnless(xattrs_work() and mh.IMPORT_ERROR is None,
                     "needs user extended attributes (Linux) and the moobfs library")
class HybridOnADirectory(unittest.TestCase):
    """The hybrid's two read paths as one process (no identity switch, no module: Domain
    scans). Permission itself is the guest smoke's."""

    def test_pre_and_post(self):
        root = tempfile.mkdtemp()
        os.mkdir(os.path.join(root, "team"))
        m = FakeMemory()
        for mode in ("pre", "post", "check"):
            h = mh.Hybrid(root, mode, m)
            if mode == "pre":
                h.create("team/m0001.json", {"kind": "fact", "topic": "storage",
                                             "importance": 2, "writer": "u1", "text": "a"})
                h.create("team/m0002.json", {"kind": "fact", "topic": "ci matrix",
                                             "importance": 2, "writer": "u1", "text": "b"})
            got = h.search("team", {"kind": "fact", "topic": "storage"}, 10)
            self.assertEqual(got, ["team/m0001.json"], mode)
            self.assertEqual(len(h.search("team", {"kind": "fact"}, 1)), 1, mode)
            self.assertIsNone(h.get("team/m0001.json"))
        h.update("team/m0001.json", {"kind": "episode"})
        self.assertEqual(h.search("team", {"kind": "episode"}, 10), ["team/m0001.json"])
        self.assertEqual(h._read("team/m0001.json")["value"]["kind"], "episode")
        h.forget("team/m0001.json")
        self.assertEqual(h.get("team/m0001.json"), "ENOENT")
        self.assertEqual(len(m.points), 1)
        # a file gone from MoobFS hides mem0's point on both paths
        os.unlink(os.path.join(root, "team", "m0002.json"))
        for mode in ("pre", "post", "check"):
            self.assertEqual(mh.Hybrid(root, mode, m).search("team", {"kind": "fact"}, 10), [])

    def test_text_and_metadata_only_in_files(self):
        """The maintainer's decision of 2026-12-30: mem0's points (Qdrant's payloads) hold no
        text and no metadata; the vector is still computed from the text."""
        root = tempfile.mkdtemp()
        os.mkdir(os.path.join(root, "team"))
        m = FakeMemory()
        h = mh.Hybrid(root, "post", m)
        secret = "the quarterly numbers are under review"
        v = {"kind": "fact", "topic": "storage", "importance": 2, "writer": "u1", "text": secret}
        h.create("team/m0001.json", v)
        h.update("team/m0001.json", {"kind": "episode", "text": secret + " again"})
        (mid, point), = m.points.items()
        self.assertEqual(set(point), {"key", "data", "user_id", "role"})
        self.assertEqual(point["data"], "team/m0001.json")
        self.assertEqual((point["key"], point["user_id"]), ("m0001", "team"))
        self.assertNotIn("review", json.dumps(point))
        for field in ("fact", "episode", "storage", "u1"):
            self.assertNotIn(field, json.dumps(point).replace('"user_id"', ""))
        self.assertEqual(m.vectors[mid], ("vec", secret + " again"))     # the text's vector
        self.assertEqual(h.texts, {})                                    # nothing pending
        self.assertEqual(h._read("team/m0001.json")["value"]["text"], secret + " again")
        self.assertEqual(h.search("team", {"kind": "episode"}, 10), ["team/m0001.json"])
        self.assertEqual(h.search("team", {"kind": "fact"}, 10), [])


class _Match:
    def __init__(self, path):
        self.path = path


class PlainDomain:
    """Stands in for moobfs.Domain on a plain directory, where user extended attributes may not
    exist (macOS): query(*terms) names the files whose JSON value matches every v.<field> ==
    term; readable(names, terms) is the library's Domain.readable without terms, then the
    same match on the JSON. The hybrid's logic only; permission is the guest smoke's."""

    calls = []          # the candidates of each readable() call

    def __init__(self, d, backend=None):
        self.d = d

    def readable(self, names, terms=()):
        import moobfs
        names = list(names)
        PlainDomain.calls.append(names)
        bits = moobfs.Domain(self.d, backend="scan").readable(names)
        out = []
        for name, ok in zip(names, bits):
            if ok:
                with open(os.path.join(self.d, name)) as f:
                    v = json.load(f)["value"]
                ok = all(v.get(t[0][len("v."):]) == t[2] for t in terms)
            out.append(ok)
        return out

    def query(self, *terms):
        for name in sorted(os.listdir(self.d)):
            with open(os.path.join(self.d, name)) as f:
                v = json.load(f)["value"]
            if all(v.get(t[0][len("v."):]) == t[2] for t in terms):
                yield _Match(name)


def plain_publish(d, name, data, attrs, domain=None, replace=False):
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)


@contextlib.contextmanager
def file_layer(real):
    """The hybrid's file side: moobfs.publish and moobfs.Domain where user extended attributes
    work (real), plain files and PlainDomain elsewhere."""
    if real:
        yield
        return
    saved = (mh.publish, getattr(mh, "Domain", None), getattr(mh, "Term", None))
    mh.publish, mh.Domain, mh.Term = plain_publish, PlainDomain, lambda *a: a
    try:
        yield
    finally:
        mh.publish, mh.Domain, mh.Term = saved


class Crash(Exception):
    pass


class TwoStepRecovery(unittest.TestCase):
    """The hybrid's write is two steps, mem0 then the file (a forget: the file, then mem0), and
    not atomic (journal 0401, Limitations). A crash between them, or a point lost by mem0,
    leaves a vector without a file or a file without a vector; both must be invisible on both
    read paths, to search and to get, and a retried create must not name the memory twice
    (journal 0407; the duplicate was fixed in the hybrid by the maintainer's decision of
    2026-12-31, on the write side and on the read side)."""

    V = {"kind": "fact", "topic": "storage", "importance": 2, "writer": "u1"}

    def layers(self):
        out = [False]
        if xattrs_work() and mh.IMPORT_ERROR is None:
            out.append(True)
        return out

    def setup_space(self, real):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.mkdir(os.path.join(root, "team"))
        m = FakeMemory()
        with file_layer(real):
            mh.Hybrid(root, "post", m).create("team/m0002.json", dict(self.V, text="control"))
        return root, m

    def assert_invisible(self, root, m, real, path="team/m0001.json"):
        with file_layer(real):
            for mode in ("post", "check", "pre"):
                h = mh.Hybrid(root, mode, m)
                self.assertEqual(h.search("team", {"kind": "fact"}, 10), ["team/m0002.json"],
                                 (mode, real))
                self.assertEqual(h.search("team", {"kind": "fact", "topic": "storage"}, 10),
                                 ["team/m0002.json"], (mode, real))
                self.assertEqual(h.get(path), "ENOENT", (mode, real))
                self.assertIsNone(h.get("team/m0002.json"), (mode, real))

    def test_vector_without_file_after_a_crashed_create(self):
        for real in self.layers():
            root, m = self.setup_space(real)

            def crash(*a, **k):
                raise Crash()
            with file_layer(real):
                saved, mh.publish = mh.publish, crash
                try:
                    with self.assertRaises(Crash):
                        mh.Hybrid(root, "post", m).create("team/m0001.json",
                                                          dict(self.V, text="lost"))
                finally:
                    mh.publish = saved
            self.assertEqual(len(m.points), 2)                    # the point stayed
            self.assertFalse(os.path.exists(os.path.join(root, "team", "m0001.json")))
            self.assert_invisible(root, m, real)

    def test_vector_without_file_after_a_crashed_forget(self):
        for real in self.layers():
            root, m = self.setup_space(real)
            with file_layer(real):
                h = mh.Hybrid(root, "post", m)
                h.create("team/m0001.json", dict(self.V, text="gone"))

                def crash(mid):
                    raise Crash()
                saved, m.delete = m.delete, crash
                try:
                    with self.assertRaises(Crash):
                        h.forget("team/m0001.json")
                finally:
                    m.delete = saved
            self.assertEqual(len(m.points), 2)
            self.assert_invisible(root, m, real)

    def test_file_without_vector(self):
        for real in self.layers():
            root, m = self.setup_space(real)
            with file_layer(real):
                meta = mh.Hybrid(root, "post", m).create("team/m0001.json",
                                                         dict(self.V, text="orphan"))
            del m.points[meta["mem0_id"]]                         # mem0 lost the point
            self.assertTrue(os.path.exists(os.path.join(root, "team", "m0001.json")))
            self.assert_invisible(root, m, real)

    def test_retry_after_a_crashed_create_names_the_memory_once(self):
        """The write half of the fix (the maintainer's decision of 2026-12-31, journal 0407):
        a create retried after a crash deletes the orphan point of its key before adding, so
        one point per memory remains and both read paths name it once."""
        for real in self.layers():
            root, m = self.setup_space(real)
            with file_layer(real):
                saved, mh.publish = mh.publish, lambda *a, **k: (_ for _ in ()).throw(Crash())
                try:
                    with self.assertRaises(Crash):
                        mh.Hybrid(root, "post", m).create("team/m0001.json",
                                                          dict(self.V, text="x"))
                finally:
                    mh.publish = saved
                mh.Hybrid(root, "post", m).create("team/m0001.json", dict(self.V, text="x"))
                self.assertEqual(sorted(p["key"] for p in m.points.values()),
                                 ["m0001", "m0002"], real)          # the orphan is gone
                for mode in ("post", "check", "pre"):
                    got = mh.Hybrid(root, mode, m).search("team", {"kind": "fact"}, 10)
                    self.assertEqual(sorted(got), ["team/m0001.json", "team/m0002.json"],
                                     (mode, real))
                    self.assertIsNone(mh.Hybrid(root, mode, m).get("team/m0001.json"))

    def test_two_points_for_one_file_are_named_once(self):
        """The read half: whatever left two points naming one file (an orphan the write half
        did not see, a concurrent writer), each read path names the file once, and a limit
        counts files, not points."""
        for real in self.layers():
            root, m = self.setup_space(real)
            with file_layer(real):
                mh.Hybrid(root, "post", m).create("team/m0001.json", dict(self.V, text="y"))
                m.add("team/m0001.json", user_id="team", metadata={"key": "m0001"},
                      infer=False)                                   # a second point
                m.add("team/m0001.json", user_id="team", metadata={"key": "m0001"},
                      infer=False)                                   # and a third
                for mode in ("post", "check", "pre"):
                    h = mh.Hybrid(root, mode, m)
                    self.assertEqual(sorted(h.search("team", {"kind": "fact"}, 10)),
                                     ["team/m0001.json", "team/m0002.json"], (mode, real))
                    self.assertEqual(len(h.search("team", {"kind": "fact"}, 2)), 2,
                                     (mode, real))


class CheckReadPath(unittest.TestCase):
    """The check read path (ADR-0067 step 1, journal 0413): post's answers, asked of
    Domain.readable in chunks that start at the limit and double, stopping once the limit is
    met. On plain files with PlainDomain, where user extended attributes may not exist; the
    real attributes are HybridOnADirectory's and TwoStepRecovery's."""

    def test_same_answers_as_post_and_chunks(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.mkdir(os.path.join(root, "team"))
        m = FakeMemory()
        with file_layer(False):
            h = mh.Hybrid(root, "post", m)
            for i in range(40):
                h.create(f"team/m{i:04d}.json", {"kind": "fact" if i % 4 == 3 else "episode",
                                                 "topic": "storage", "importance": 2,
                                                 "writer": "u1", "text": f"t{i}"})
            os.chmod(os.path.join(root, "team", "m0003.json"), 0)   # denied (unless root)
            for flt, limit in (({"kind": "fact"}, 3), ({"kind": "fact"}, 100),
                               ({"kind": "episode", "topic": "storage"}, 5),
                               ({"kind": "none"}, 10)):
                PlainDomain.calls = []
                post = mh.Hybrid(root, "post", m).search("team", flt, limit)
                check = mh.Hybrid(root, "check", m).search("team", flt, limit)
                self.assertEqual(check, post, (flt, limit))
                sizes = [len(c) for c in PlainDomain.calls]
                want, n, left = [], min(limit, mh.READABLE_MAX), 40
                while left > 0:
                    want.append(min(n, left))
                    left, n = left - n, min(n * 2, mh.READABLE_MAX)
                self.assertEqual(sizes, want[:len(sizes)], (flt, limit))
                if len(post) < limit:
                    self.assertEqual(sum(sizes), 40, (flt, limit))   # every candidate asked

    def test_chunk_never_exceeds_the_batch_limit(self):
        self.assertEqual(mh.READABLE_MAX, 4096)


@unittest.skipUnless(os.environ.get("MEM0FW_QDRANT") and xattrs_work()
                     and mh.IMPORT_ERROR is None,
                     "needs mem0, a Qdrant server (MEM0FW_QDRANT=host:port, MEM0FW_QDRANT_KEY)"
                     " and user extended attributes")
class HybridOnQdrant(unittest.TestCase):
    """The same check on mem0 itself and a real Qdrant server: every payload of the collection,
    and mem0's SQLite history, are read back and searched for the texts and the metadata."""

    def test_payloads(self):
        root = tempfile.mkdtemp()
        os.mkdir(os.path.join(root, "team"))
        hist = os.path.join(root, "history.db")
        key = os.environ.get("MEM0FW_QDRANT_KEY")
        m = mb.make_memory(os.environ["MEM0FW_QDRANT"], hist, key)
        h = mh.Hybrid(root, "post", m)
        texts = [f"zebra-{i} quarterly secret {uuid.uuid4().hex}" for i in range(5)]
        for i, t in enumerate(texts):
            h.create(f"team/m{i:04d}.json", {"kind": "fact", "topic": "ci matrix",
                                             "importance": 2, "writer": "u1", "text": t})
        self.assertEqual(len(h.search("team", {"kind": "fact"}, 10)), 5)
        from qdrant_client import QdrantClient
        host, port = os.environ["MEM0FW_QDRANT"].rsplit(":", 1)
        c = QdrantClient(host=host, port=int(port), api_key=key, https=False)
        pts, _ = c.scroll(mb.COLLECTION, limit=1000, with_payload=True)
        mine = [p.payload for p in pts if p.payload.get("user_id") == "team"]
        self.assertEqual(len(mine), 5)
        blob = json.dumps(mine)
        for t in texts:
            self.assertNotIn(t.split()[-1], blob)
        for word in ("zebra", "secret", "ci matrix", '"kind"', '"topic"', '"writer"'):
            self.assertNotIn(word, blob)
        with open(hist, "rb") as f:
            self.assertNotIn(b"zebra", f.read())
        for p in pts:
            m.delete(str(p.id))

if __name__ == "__main__":
    unittest.main()
