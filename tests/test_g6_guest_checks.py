#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The G6 guest checks refuse changed G5 assets and reused outputs (ADR-0044)."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

VM = Path(__file__).resolve().parents[1] / "vm"
sys.path.insert(0, str(VM))
import g6_guest_checks as checks  # noqa: E402

SPEC = importlib.util.spec_from_file_location("g6_gate_guest", VM / "g6-gate-guest.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Assets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / "model/sub").mkdir(parents=True)
        files = {"data/longmemeval_s_cleaned.json": b"dataset",
                 "model/model.safetensors": b"weights",
                 "model/sub/config.json": b"{}"}
        for rel, data in files.items():
            (self.root / rel).write_bytes(data)
        self.expected = {"data/longmemeval_s_cleaned.json": sha(b"dataset"),
                         "model/model.safetensors": sha(b"weights")}
        manifest = {"dataset": {"sha256": sha(b"dataset")},
                    "model_files": {"model.safetensors": {"sha256": sha(b"weights")},
                                    "sub/config.json": {"sha256": sha(b"{}")}}}
        raw = json.dumps(manifest).encode()
        (self.root / "manifest.json").write_bytes(raw)
        self.manifest_sha = sha(raw)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self):
        return checks.check_assets("REFUSED", assets=self.root,
                                   manifest_sha256=self.manifest_sha, expected=self.expected)

    def test_unchanged_assets_pass(self):
        self.assertEqual(self.check(), self.expected)

    def test_changed_model_file_is_refused(self):
        (self.root / "model/sub/config.json").write_bytes(b"{ }")
        with self.assertRaisesRegex(RuntimeError, "REFUSED: G5 model file changed"):
            self.check()

    def test_extra_model_file_is_refused(self):
        (self.root / "model/extra.bin").write_bytes(b"x")
        with self.assertRaisesRegex(RuntimeError, "model file set changed"):
            self.check()

    def test_changed_manifest_is_refused(self):
        (self.root / "manifest.json").write_bytes(b"{}")
        with self.assertRaisesRegex(RuntimeError, "manifest missing or changed"):
            self.check()

    def test_changed_dataset_is_refused(self):
        (self.root / "data/longmemeval_s_cleaned.json").write_bytes(b"other")
        with self.assertRaisesRegex(RuntimeError, "pinned G5 asset changed"):
            self.check()


class GatePreflight(unittest.TestCase):
    def test_reused_output_is_refused_before_any_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "moobfs_layer.ko").write_bytes(b"ko")
            (out / "preflight.json").write_text("{}")
            with mock.patch.object(gate, "check_guest") as guest, \
                    mock.patch.object(gate, "check_disk") as disk:
                with self.assertRaisesRegex(RuntimeError, "G6_GATE_REFUSED: output path"):
                    gate.preflight(Path(tmp), "r1", "0" * 40, out)
            guest.assert_not_called()
            disk.assert_not_called()
            self.assertEqual((out / "preflight.json").read_text(), "{}")

    def test_missing_module_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "built module missing"):
                gate.preflight(Path(tmp), "r1", "0" * 40, Path(tmp))


if __name__ == "__main__":
    unittest.main()
