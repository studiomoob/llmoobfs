#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Existing output data must stop G6 smoke before any mount or module operation."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest import mock


SOURCE = Path(__file__).resolve().parents[1] / "bench/client/g6_preflight.py"
SPEC = importlib.util.spec_from_file_location("g6_preflight", SOURCE)
g6 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g6)


class Preflight(unittest.TestCase):
    def test_existing_output_is_refused_without_touching_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            output = {name: str(base / name) for name in
                      ("lower", "plain", "mnt", "cache_base", "bin", "work", "out_dir",
                       "restore_lower", "restore_plain", "restore_cache")}
            inputs = {}
            for name in ("ko", "data", "model", "python"):
                path = base / (name + ".input")
                path.write_text("existing input")
                inputs[name] = str(path)
            args = SimpleNamespace(**output, **inputs)
            existing = base / "lower"
            existing.mkdir()
            marker = existing / "precious"
            marker.write_text("keep")
            with mock.patch.object(g6.sys, "platform", "linux"), \
                 mock.patch.object(g6.os, "geteuid", return_value=0), \
                 mock.patch.object(g6.subprocess, "run", return_value=SimpleNamespace(returncode=0)), \
                 mock.patch.object(g6.subprocess, "check_output", return_value="ext4\n") as findmnt:
                with self.assertRaisesRegex(SystemExit, "output path already exists"):
                    g6.safe_paths(args)
            self.assertEqual(marker.read_text(), "keep")
            findmnt.assert_not_called()


if __name__ == "__main__":
    unittest.main()
