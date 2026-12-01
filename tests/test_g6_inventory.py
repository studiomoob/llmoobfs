#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Small read-only G6 inventory fixtures; no model, mount or VM needed."""
import hashlib
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench/client"))
import g6_inventory as inventory
import g6_checks as checks
import g5_retrieval as retrieval


def encode(content):
    return content.encode("utf-8")


class Inventory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / "files"
        self.cache = base / "cache"
        self.domain = self.root / "team"
        self.domain.mkdir(parents=True)
        dbdir = self.cache / "moobfs-g5"
        dbdir.mkdir(parents=True)
        self.path = self.domain / "k.json"
        self.path.write_text(json.dumps({"value": {"content": "hello"}}))
        self.sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        csha = hashlib.sha256(b"hello").hexdigest()
        self.dbpath = dbdir / "index.db"
        with closing(sqlite3.connect(self.dbpath)) as db, db:
            db.execute("CREATE TABLE items(id INTEGER PRIMARY KEY, domain TEXT, key TEXT, "
                       "sha TEXT, csha TEXT)")
            db.execute("CREATE TABLE emb(csha TEXT PRIMARY KEY, vec BLOB)")
            db.execute("INSERT INTO items VALUES (1, 'team', 'k', ?, ?)", (self.sha, csha))
            db.execute("INSERT INTO emb VALUES (?, ?)", (csha, b"hello"))
        (dbdir / "state.json").write_text(json.dumps({"model": inventory.MODEL_ID}))

    def collect(self):
        return inventory.collect(self.root, self.cache, encode)

    def test_equal_inventory_has_raw_hash_manifests_and_does_not_write_db(self):
        before = hashlib.sha256(self.dbpath.read_bytes()).hexdigest()
        got = self.collect()
        self.assertEqual(got["counts"], dict.fromkeys(inventory.COUNTS, 0))
        self.assertEqual(got["oracle"], [{"domain": "team", "key": "k", "sha256": self.sha,
                                          "content_sha256": hashlib.sha256(b"hello").hexdigest(),
                                          "vector_sha256": hashlib.sha256(b"hello").hexdigest()}])
        self.assertEqual(got["differences"], [])
        self.assertEqual(checks._recount_inventory(got), got["counts"])
        self.assertEqual(hashlib.sha256(self.dbpath.read_bytes()).hexdigest(), before)

    def test_changed_content_finds_stale_sha_and_vector(self):
        self.path.write_text(json.dumps({"value": {"content": "changed"}}))
        got = self.collect()
        self.assertEqual(got["counts"]["sha"], 1)
        self.assertEqual(got["counts"]["vector"], 1)
        self.assertEqual(checks._recount_inventory(got), got["counts"])

    def test_revoked_read_permission_leaves_extra_row(self):
        self.path.chmod(0)
        self.addCleanup(lambda: self.path.chmod(0o600))
        got = self.collect()
        self.assertEqual(got["counts"]["extra"], 1)
        self.assertEqual(got["differences"], [{"domain": "team", "key": "k", "kind": "extra"}])
        self.assertEqual(checks._recount_inventory(got), got["counts"])

    def test_wrong_model_state_and_missing_vector_fail(self):
        (self.cache / "moobfs-g5/state.json").write_text(json.dumps({"model": "other"}))
        with closing(sqlite3.connect(self.dbpath)) as db, db:
            db.execute("DELETE FROM emb")
        got = self.collect()
        self.assertEqual(got["counts"]["model"], 1)
        self.assertEqual(got["counts"]["vector"], 1)
        self.assertEqual(checks._recount_inventory(got), got["counts"])

    def test_opt_in_command_writes_inventory_receipt(self):
        out = Path(self.tmp.name) / "inventory.json"
        argv = ["g5_retrieval.py", "inventory", "--root", str(self.root),
                "--cache", str(self.cache), "--model", "fixture", "--out", str(out)]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(retrieval, "Model") as model:
            model.return_value.encode.side_effect = encode
            retrieval.main()
            with self.assertRaises(FileExistsError):
                retrieval.main()
        self.assertEqual(json.loads(out.read_text())["counts"],
                         dict.fromkeys(inventory.COUNTS, 0))


if __name__ == "__main__":
    unittest.main()
