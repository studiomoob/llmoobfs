#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Negative fixtures for the offline G6 result checker; no module or model needed."""
import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "bench/client/g6_checks.py"
SPEC = importlib.util.spec_from_file_location("g6_checks", SOURCE)
g6 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g6)
G5_SPEC = importlib.util.spec_from_file_location(
    "g5_retrieval", SOURCE.with_name("g5_retrieval.py"))
g5 = importlib.util.module_from_spec(G5_SPEC)
G5_SPEC.loader.exec_module(g5)
STAGES = ("publish", "update", "revoke", "delete", "watcher_restart", "remount", "restore")
SHA = "a" * 64
IDS = json.loads((SOURCE.parents[2] / "tests/data/g6-question-ids.json").read_text())
FIRST = f"1001:{IDS[0]}|Q1"


def result():
    return {"vector": ["k"], "lexical": ["k"], "fusion": ["k"],
            "eligible": 1, "unindexed": 0, "sha256": {"k": SHA}}


def run(evidence_dir):
    snapshots = []
    for stage in STAGES:
        qids = sorted(g6._expected_queries(IDS)) if stage == "publish" else [FIRST]
        receipts = {}
        for uid in (1001, 1002):
            for path in ("moob", "plain"):
                name = f"g6-{stage}-{uid}-{path}-inventory.json"
                digest = hashlib.sha256(b"[]").hexdigest()
                raw = {"counts": dict.fromkeys(g6.INVENTORY_COUNTS, 0),
                       "model_expected": "all-MiniLM-L6-v2",
                       "model_observed": "all-MiniLM-L6-v2",
                       "oracle": [], "indexed": [], "oracle_sha256": digest,
                       "indexed_sha256": digest, "differences": []}
                content = json.dumps(raw).encode()
                (Path(evidence_dir) / name).write_bytes(content)
                receipts[f"{uid}_{path}"] = {"file": name,
                                              "file_sha256": hashlib.sha256(content).hexdigest(),
                                              "oracle_sha256": digest, "indexed_sha256": digest}
        snapshots.append({"stage": stage,
                          "queries": [{"id": qid, "shape": qid.rsplit("|", 1)[1]} for qid in qids],
                          "oracle": {qid: result() for qid in qids},
                          "moob": {qid: result() for qid in qids},
                          "plain": {qid: result() for qid in qids},
                          "inventory_receipts": receipts,
                          "inventory": {path: {str(uid): {key: 0 for key in g6.INVENTORY_COUNTS}
                                               for uid in (1001, 1002)}
                                        for path in ("moob", "plain")}})
    return {
        "manifest": {"dataset_sha256": g6.DATASET_SHA256, "question_ids": IDS},
        "snapshots": snapshots,
        "transitions": {path: {stage: {"usable_seconds": i + 0.5,
                                         **({"ack_seconds": i + 0.2} if stage in
                                            ("publish", "update", "revoke", "delete") else {})}
                               for i, stage in enumerate(STAGES)}
                        for path in ("moob", "plain")},
        "warm_seconds": {"moob": {"Q1": [0.1] * 110, "Q3": [1.2] * 100},
                         "plain": {"Q1": [0.1] * 110, "Q3": [1.2] * 100}},
        "cold_first_seconds": {"moob": 2.0, "plain": 0.1},
        "memory_peak_bytes": {"moob": g6.GIB, "plain": g6.GIB},
        "live_freshness_seconds": [0.1, 0.5], "recovery_seconds": [1.0],
        "relevance": {"fusion_all10": 0.85, "vector_all10": 0.79,
                      "lexical_all10": 0.81},
        "access_leaks": 0, "partial_answers": 0, "readable_omitted": [],
    }


class CheckRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.evidence_dir = self.tmp.name

    def test_complete_observation_passes(self):
        problems, measured = g6.check_run(run(self.evidence_dir), self.evidence_dir)
        self.assertEqual(problems, [])
        self.assertEqual(measured["warm_moob_Q3_p95_s"], 1.2)

    def test_raw_inventory_receipt_is_required_and_bound_to_snapshot(self):
        data = run(self.evidence_dir)
        problems, _ = g6.check_run(data)
        self.assertTrue(any("raw evidence missing" in p for p in problems))
        name = data["snapshots"][2]["inventory_receipts"]["1001_moob"]["file"]
        (Path(self.evidence_dir) / name).write_text("{}")
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("file SHA-256 differs" in p for p in problems))
        data = run(self.evidence_dir)
        data["snapshots"][2]["inventory"]["moob"]["1001"]["extra"] = 1
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("snapshot counts differ from raw evidence" in p for p in problems))

    def test_raw_inventory_cannot_hide_difference_by_editing_its_counts(self):
        data = run(self.evidence_dir)
        receipt = data["snapshots"][2]["inventory_receipts"]["1001_plain"]
        source = Path(self.evidence_dir) / receipt["file"]
        raw = json.loads(source.read_text())
        raw["counts"]["extra"] = 1
        content = json.dumps(raw).encode()
        source.write_bytes(content)
        receipt["file_sha256"] = hashlib.sha256(content).hexdigest()
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("raw counts differ from manifests" in p for p in problems))

    def test_raw_inventory_manifest_digest_and_filename_are_checked(self):
        data = run(self.evidence_dir)
        receipt = data["snapshots"][0]["inventory_receipts"]["1001_moob"]
        source = Path(self.evidence_dir) / receipt["file"]
        raw = json.loads(source.read_text())
        raw["oracle_sha256"] = "b" * 64
        content = json.dumps(raw).encode()
        source.write_bytes(content)
        receipt["file_sha256"] = hashlib.sha256(content).hexdigest()
        receipt["oracle_sha256"] = "b" * 64
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("oracle manifest digest differs" in p for p in problems))
        data = run(self.evidence_dir)
        data["snapshots"][0]["inventory_receipts"]["1001_moob"]["file"] = "../elsewhere.json"
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("file receipt missing or invalid" in p for p in problems))

    def test_missing_raw_inventory_file_fails(self):
        data = run(self.evidence_dir)
        name = data["snapshots"][4]["inventory_receipts"]["1002_plain"]["file"]
        (Path(self.evidence_dir) / name).unlink()
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("watcher_restart.inventory_receipts.1002_plain" in p
                            for p in problems))

    def test_stale_content_with_same_key_fails(self):
        data = run(self.evidence_dir)
        data["snapshots"][1]["moob"][FIRST]["sha256"]["k"] = "b" * 64
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("content hash differs" in p for p in problems))

    def test_revoked_key_fails_even_if_the_count_matches(self):
        data = run(self.evidence_dir)
        data["snapshots"][2]["oracle"][FIRST] = {
            "vector": ["new"], "lexical": ["new"], "fusion": ["new"],
            "eligible": 1, "sha256": {"new": "b" * 64}}
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any(f"revoke.{FIRST}.moob.fusion" in p for p in problems))

    def test_missing_memory_observation_fails(self):
        data = run(self.evidence_dir)
        del data["memory_peak_bytes"]
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("memory_peak_bytes.moob" in p for p in problems))

    def test_latency_and_relevance_fail_without_changing_bounds(self):
        data = run(self.evidence_dir)
        data["warm_seconds"]["moob"]["Q3"] = [1.0] * 95 + [2.6] * 5
        data["relevance"]["fusion_all10"] = 0.78
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("warm.moob.Q3" in p for p in problems))
        self.assertTrue(any("fusion relevance" in p for p in problems))

    def test_no_partial_episode(self):
        data = run(self.evidence_dir)
        data["snapshots"] = data["snapshots"][:-1]
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("restore: snapshot missing" in p for p in problems))

    def test_fixed_sample_and_caller_coverage_required(self):
        data = run(self.evidence_dir)
        data["manifest"]["question_ids"] = list(reversed(IDS))
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("fixed G5 question sample" in p for p in problems))
        data = run(self.evidence_dir)
        team = f"1002:{IDS[100]}|Q1"
        data["snapshots"][0]["queries"] = [q for q in data["snapshots"][0]["queries"]
                                           if q["id"] != team]
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("fixed uid/domain/query coverage" in p for p in problems))
        data = run(self.evidence_dir)
        data["snapshots"][1]["queries"][0]["id"] = "1001:outside|Q1"
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("query outside fixed sample" in p for p in problems))

    def test_inventory_and_revocation_observation_required(self):
        data = run(self.evidence_dir)
        del data["snapshots"][2]["inventory"]["moob"]["1001"]
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("revoke.inventory.moob.1001" in p for p in problems))
        data = run(self.evidence_dir)
        data["snapshots"][2]["inventory"]["plain"]["1001"]["extra"] = 1
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("revoke.inventory.plain.1001.extra: 1" in p for p in problems))

    def test_acknowledgment_and_usable_transition_required(self):
        data = run(self.evidence_dir)
        del data["transitions"]["moob"]["update"]["ack_seconds"]
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("update.ack_seconds" in p for p in problems))
        data = run(self.evidence_dir)
        data["transitions"]["plain"]["delete"]["usable_seconds"] = 1
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("usable precedes acknowledgment" in p or
                            "episode time reversed" in p for p in problems))

    def test_smoke_sample_cannot_pass_as_gate(self):
        data = run(self.evidence_dir)
        data["snapshots"][0]["queries"] = data["snapshots"][0]["queries"][:3]
        keep = {q["id"] for q in data["snapshots"][0]["queries"]}
        for path in ("oracle", "moob", "plain"):
            data["snapshots"][0][path] = {qid: value for qid, value in
                                            data["snapshots"][0][path].items() if qid in keep}
        data["warm_seconds"]["moob"]["Q1"] = [0.1]
        problems, _ = g6.check_run(data, self.evidence_dir)
        self.assertTrue(any("publish: Q3" in p for p in problems))
        self.assertTrue(any("warm.moob.Q1: 1 samples" in p for p in problems))
        smoke_problems = []
        g6.check_snapshot(data["snapshots"][0], smoke_problems, require_full_sample=False)
        self.assertEqual(smoke_problems, [])

    def test_searcher_records_only_a_verified_file_hash(self):
        with tempfile.TemporaryDirectory() as root:
            domain = Path(root) / "team"
            domain.mkdir()
            path = domain / "k.json"
            path.write_text(json.dumps({"value": {"content": "current"}}))
            sha, _ = g5.g4.read_memory(path)
            searcher = g5.Searcher.__new__(g5.Searcher)
            searcher.root = root
            searcher.sha = {"k": ("team", sha)}
            stats = {"dropped_unreadable": 0, "dropped_stale": 0, "sha256": {}}
            self.assertEqual(searcher.reread(["k"], stats), ["k"])
            self.assertEqual(stats["sha256"], {"k": sha})
            path.write_text(json.dumps({"value": {"content": "changed"}}))
            stats = {"dropped_unreadable": 0, "dropped_stale": 0, "sha256": {}}
            self.assertEqual(searcher.reread(["k"], stats), [])
            self.assertEqual(stats["dropped_stale"], 1)
            self.assertEqual(stats["sha256"], {})


if __name__ == "__main__":
    unittest.main()
