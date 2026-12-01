#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The oracle's vector memo (protocol section 15.6) returns stored vectors, re-encodes its
first hits, and stops on a stored vector that differs from a fresh encoding."""
import importlib.util
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

CLIENT = Path(__file__).resolve().parents[1] / "bench/client"
sys.path.insert(0, str(CLIENT))
SPEC = importlib.util.spec_from_file_location("g5_retrieval", CLIENT / "g5_retrieval.py")
g5 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g5)


class Encoder:
    def __init__(self):
        self.calls = 0

    def encode(self, text):
        self.calls += 1
        return text.encode()[::-1]


class Memo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "memo.db")
        self.model = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_store_then_hit_returns_the_same_bytes(self):
        enc = Encoder()
        memo = g5.VectorMemo(enc, self.path, self.model)
        first = memo.encode("alpha")
        memo.close()
        memo = g5.VectorMemo(enc, self.path, self.model)
        self.assertEqual(memo.encode("alpha"), first)
        self.assertEqual(memo.stats(), {"hits": 1, "verified": 1, "stored": 0})
        memo.close()

    def test_hits_beyond_the_first_are_not_all_reencoded(self):
        enc = Encoder()
        memo = g5.VectorMemo(enc, self.path, self.model)
        texts = [f"t{i}" for i in range(400)]
        for text in texts:
            memo.encode(text)
        before = enc.calls
        for text in texts:
            memo.encode(text)
        reencoded = enc.calls - before
        self.assertEqual(reencoded, memo.stats()["verified"])
        self.assertGreaterEqual(reencoded, g5.VectorMemo.VERIFY_FIRST)
        self.assertLess(reencoded, len(texts))
        memo.close()

    def test_a_stored_vector_that_differs_stops_the_process(self):
        enc = Encoder()
        memo = g5.VectorMemo(enc, self.path, self.model)
        memo.encode("alpha")
        memo.close()
        db = sqlite3.connect(self.path)
        db.execute("UPDATE memo SET vec = ?", (b"forged",))
        db.commit()
        db.close()
        memo = g5.VectorMemo(enc, self.path, self.model)
        with self.assertRaisesRegex(SystemExit, "G6_VECTOR_MEMO_MISMATCH"):
            memo.encode("alpha")

    def test_a_memo_of_another_model_is_refused(self):
        memo = g5.VectorMemo(Encoder(), self.path, self.model)
        memo.close()
        with tempfile.TemporaryDirectory() as other:
            with self.assertRaisesRegex(SystemExit, "G6_VECTOR_MEMO_REFUSED"):
                g5.VectorMemo(Encoder(), self.path, other)


if __name__ == "__main__":
    unittest.main()
