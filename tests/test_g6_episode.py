#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline checks for G6 snapshot collection before a mounted VM smoke run."""
import importlib.util
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "bench/client/g6_episode.py"
SPEC = importlib.util.spec_from_file_location("g6_episode", SOURCE)
g6 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g6)


class FakeGate:
    def __init__(self):
        self.settles = []
        self.jobs = []

    def settled(self, uid, kind, after):
        self.settles.append((uid, kind, after))

    def job(self, uid, path, cmd, queries, name, **kwargs):
        self.jobs.append((uid, path, cmd, name, kwargs))
        return uid, path, cmd, queries

    def wait(self, job):
        uid, path, cmd, queries = job
        return {"results": {q["id"]: {"fusion": [f"{uid}-{path}-{cmd}"]} for q in queries}}


class Episode(unittest.TestCase):
    def test_team_query_from_two_uids_keeps_both_answers(self):
        gate = FakeGate()
        queries = [{"id": "same|Q1", "question": "q", "domain": "team", "filter": {}}]
        snapshot, outputs = g6.collect_snapshot(gate, "revoke", {1001: queries, 1002: queries}, 12.5)
        self.assertEqual(len(snapshot["queries"]), 2)
        self.assertEqual(set(snapshot["moob"]), {"1001:same|Q1", "1002:same|Q1"})
        self.assertNotEqual(snapshot["moob"]["1001:same|Q1"],
                            snapshot["moob"]["1002:same|Q1"])
        self.assertEqual(len(outputs), 6)
        self.assertEqual(len(gate.settles), 4)
        self.assertTrue(all(job[4] == {"content_hashes": True} for job in gate.jobs))
        self.assertEqual([job[2] for job in gate.jobs],
                         ["oracle", "search", "search"] * 2)

    def test_empty_snapshot_is_refused(self):
        with self.assertRaises(ValueError):
            g6.collect_snapshot(FakeGate(), "update", {1001: []}, 0)

    def test_selected_queries_avoids_unrelated_and_q3(self):
        queries = [{"id": f"a|{shape}"} for shape in ("Q1", "Q2", "Q3")]
        queries += [{"id": "ab|Q1"}]
        self.assertEqual([q["id"] for q in g6.selected_queries(queries, "a")],
                         ["a|Q1", "a|Q2"])


if __name__ == "__main__":
    unittest.main()
