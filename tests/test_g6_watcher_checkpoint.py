#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The watcher's WAL checkpoints run on their own thread (journal 0314): with automatic
checkpoints off, committed pages stay in the log until the loop copies them into the
database file."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

CLIENT = Path(__file__).resolve().parents[1] / "bench/client"
sys.path.insert(0, str(CLIENT))
SPEC = importlib.util.spec_from_file_location("g5_retrieval", CLIENT / "g5_retrieval.py")
g5 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g5)


class Checkpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / "index.db")
        self.db = g5.open_db(self.path)
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA wal_autocheckpoint=0")
        self.db.execute("CREATE TABLE t(x BLOB)")
        for _ in range(300):
            self.db.execute("INSERT INTO t VALUES (?)", (b"x" * 4000,))

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def size(self):
        return Path(self.path).stat().st_size

    def test_without_the_loop_the_pages_stay_in_the_log(self):
        time.sleep(0.3)
        self.assertLess(self.size(), 100_000)

    def test_the_loop_copies_committed_pages_into_the_database(self):
        threading.Thread(target=g5.checkpoint_loop, args=(self.path, 0.05), daemon=True).start()
        deadline = time.time() + 10
        while self.size() < 1_000_000 and time.time() < deadline:
            time.sleep(0.05)
        self.assertGreaterEqual(self.size(), 1_000_000)


if __name__ == "__main__":
    unittest.main()
