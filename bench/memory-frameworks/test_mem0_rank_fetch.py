# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests of mem0_rank_fetch.py (journal 0407): the pinned list parses, a fetched file is
checked against its SHA-256 before it takes its name, nothing in place is overwritten, and
--check needs no network. No network: the opener is a stand-in."""
import hashlib
import io
import os
import tempfile
import unittest

import mem0_rank_fetch as rf

REV = "0" * 40


class Opener:
    def __init__(self, files):
        self.files, self.urls = files, []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        return io.BytesIO(self.files[url.rsplit("/", 1)[1]])


def rows(files, bad=()):
    return [("Org/model", REV, name, ("f" * 64) if name in bad else
             hashlib.sha256(data).hexdigest()) for name, data in files.items()]


class Fetch(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.files = {"config.json": b"{}", "model.onnx": b"weights"}

    def test_the_pinned_list(self):
        got = rf.entries()
        self.assertTrue(got)
        for repo, rev, rel, sha in got:
            self.assertRegex(rev, r"^[0-9a-f]{40}$")
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
            self.assertIn(repo, ("Qdrant/bm25", "Qdrant/bge-small-en-v1.5-onnx-Q"))
        self.assertIn("model_optimized.onnx", [r[2] for r in got])

    def test_fetch_then_check_then_keep(self):
        op = Opener(self.files)
        self.assertEqual(rf.fetch(self.d, rows(self.files), op), (2, 0))
        self.assertEqual(op.urls[0],
                         f"https://huggingface.co/Org/model/resolve/{REV}/config.json")
        self.assertEqual(rf.check(self.d, rows(self.files)), [])
        with open(os.path.join(self.d, "models--Org--model", "refs", "main")) as f:
            self.assertEqual(f.read(), REV)
        self.assertEqual(rf.fetch(self.d, rows(self.files), Opener({})), (0, 2))

    def test_a_wrong_download_takes_no_name(self):
        with self.assertRaises(SystemExit):
            rf.fetch(self.d, rows(self.files, bad=("model.onnx",)), Opener(self.files))
        p = rf.target(self.d, "Org/model", REV, "model.onnx")
        self.assertFalse(os.path.exists(p))
        self.assertFalse(os.path.exists(p + ".part"))

    def test_nothing_in_place_is_overwritten(self):
        p = rf.target(self.d, "Org/model", REV, "config.json")
        os.makedirs(os.path.dirname(p))
        with open(p, "wb") as f:
            f.write(b"another")
        with self.assertRaises(SystemExit):
            rf.fetch(self.d, rows(self.files), Opener(self.files))
        with open(p, "rb") as f:
            self.assertEqual(f.read(), b"another")
        self.assertEqual(rf.check(self.d, rows(self.files)),
                         ["Org/model config.json", "Org/model model.onnx",
                          "Org/model refs/main"])


if __name__ == "__main__":
    unittest.main()
