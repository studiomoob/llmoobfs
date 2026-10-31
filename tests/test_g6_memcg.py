#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Cgroup measurement invariants checked without mounting a controller."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


DIR = Path(__file__).resolve().parents[1] / "bench/client"
sys.path.insert(0, str(DIR))


def load(name):
    spec = importlib.util.spec_from_file_location(name, DIR / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


memcg = load("g6_memcg")
cgexec = load("g6_cgexec")


class Memcg(unittest.TestCase):
    def test_peak_reset_and_read_keep_one_file_descriptor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "memory.peak").write_text("100\n")
            (root / "memory.current").write_text("50\n")
            (root / "memory.stat").write_text("file 20\nkernel 10\nanon 30\n")
            with mock.patch.object(memcg.os, "open", wraps=os.open) as opening:
                with memcg.PeakWindow(root) as window:
                    with self.assertRaises(RuntimeError):
                        window.sample()
                    window.reset()
                    sample = window.sample()
                self.assertEqual(opening.call_count, 1)
            self.assertEqual(sample["peak_bytes"], 100)
            self.assertEqual(sample["current_bytes"], 50)
            self.assertEqual(sample["stat_bytes"], {"anon": 30, "file": 20, "kernel": 10})

    def test_missing_kernel_breakdown_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "memory.stat").write_text("anon 20\nfile 10\n")
            with self.assertRaisesRegex(ValueError, "missing kernel"):
                memcg.memory_stat(tmp)

    def test_measurement_leaf_cannot_reuse_an_existing_cgroup(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = memcg.CgroupTree(tmp)
            tree.mounted = True  # A fake cgroup directory; no mount is performed.
            existing = Path(tmp) / "u1001-moob"
            existing.mkdir()
            marker = existing / "keep"
            marker.write_text("prior observation")
            with self.assertRaises(FileExistsError):
                tree.leaf(1001, "moob")
            self.assertEqual(marker.read_text(), "prior observation")

    def test_child_joins_before_dropping_identity_or_exec(self):
        order = []
        with mock.patch.object(cgexec.sys, "argv", ["g6_cgexec", "/cg", "1001", "1001",
                                                    "1003", "--", "/bin/true"]), \
             mock.patch.object(cgexec.sys, "platform", "linux"), \
             mock.patch.object(cgexec.os, "geteuid", return_value=0), \
             mock.patch.object(cgexec.os, "getpid", return_value=42), \
             mock.patch.object(cgexec.os, "open", side_effect=lambda *a: order.append("open") or 9), \
             mock.patch.object(cgexec.os, "write", side_effect=lambda *a: order.append("join") or 2), \
             mock.patch.object(cgexec.os, "close", side_effect=lambda *a: order.append("close")), \
             mock.patch.object(cgexec.os, "setgroups", side_effect=lambda *a: order.append("groups")), \
             mock.patch.object(cgexec.os, "setresgid", create=True, side_effect=lambda *a: order.append("gid")), \
             mock.patch.object(cgexec.os, "setresuid", create=True, side_effect=lambda *a: order.append("uid")), \
             mock.patch.object(cgexec.os, "execvpe", side_effect=lambda *a: order.append("exec")):
            cgexec.main()
        self.assertEqual(order, ["open", "join", "close", "groups", "gid", "uid", "exec"])


if __name__ == "__main__":
    unittest.main()
