#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline G6 gate checks for an integrated run (protocol section 15).

The mounted runner writes one JSON object per fresh initial-state run. This checker
accepts only explicit observations; a missing metric fails rather than becoming a
pass. It never loads a module or treats the old G5 results as a G6 run.

Input shape:
  manifest: {dataset_sha256, question_ids: [110 ordered G5 sample IDs]}
  snapshots: [{stage, queries: [{id, shape}], oracle: {id: search-result},
               moob: {id: search-result}, plain: {id: search-result},
               inventory: {moob: {"1001": counts, "1002": counts}, plain: {...}},
               inventory_receipts: {"1001_moob": {file, file_sha256,
                                    oracle_sha256, indexed_sha256}, ...}}]
  transitions: {moob: {stage: {usable_seconds, ack_seconds for mutations}},
                plain: {stage: {...}}}; seconds are monotonic elapsed from run start
  warm_seconds: {moob: {Q1: [...], Q3: [...]}, plain: {Q1: [...], Q3: [...]}}
  cold_first_seconds: {moob: number, plain: number}
  memory_peak_bytes: {moob: number, plain: number}
  live_freshness_seconds: [number, ...]
  recovery_seconds: [number, ...]
  relevance: {fusion_all10: number, vector_all10: number, lexical_all10: number}
  access_leaks: integer; partial_answers: integer; readable_omitted: [key, ...]

The oracle result is the exact file-reading answer for the contracted homogeneous
set. Readable-but-omitted files are reported separately and may not be silently
included in the equality claim. Every result object has vector, lexical, fusion
lists and eligible count; path results also have unindexed count.
The checker validates submitted observations, not their provenance or real-time
collection. The mounted runner must retain raw inventory and timing evidence.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

TOP = 10
GIB = 1024 ** 3
Q95 = {"Q1": 0.5, "Q3": 2.5}
SAMPLE_MIN = {"Q1": 110, "Q2": 110, "Q3": 100}
MAX_COLD = 10.0
MAX_MEMORY = 2 * GIB
MAX_LIVE_P99 = 1.0
MAX_LIVE = 5.0
MAX_RECOVERY = 60.0
RELEVANCE_SLACK = 0.02
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
DATASET_SHA256 = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
SAMPLE_IDS_SHA256 = "35d122410ea845e517e209d8bd912e28f3ecb675cedae7908ed64f2f033fc1cc"
STAGES = ("publish", "update", "revoke", "delete", "watcher_restart", "remount", "restore")
INVENTORY_COUNTS = ("missing", "extra", "sha", "model", "vector")


def _manifest(data, problems):
    manifest = data.get("manifest")
    if not isinstance(manifest, dict) or manifest.get("dataset_sha256") != DATASET_SHA256:
        problems.append("manifest: pinned dataset hash missing or changed")
        return None
    ids = manifest.get("question_ids")
    if not isinstance(ids, list) or len(ids) != 110 or any(
            not isinstance(qid, str) or not qid for qid in ids) or len(set(ids)) != 110:
        problems.append("manifest: 110 distinct ordered question IDs missing")
        return None
    digest = hashlib.sha256(json.dumps(ids, ensure_ascii=False,
                                       separators=(",", ":")).encode("utf-8")).hexdigest()
    if digest != SAMPLE_IDS_SHA256:
        problems.append("manifest: fixed G5 question sample or order changed")
        return None
    return ids


def _expected_queries(ids):
    expected = set()
    for i, qid in enumerate(ids):
        users = (1001, 1002) if i >= 100 else ((1001,) if i < 50 else (1002,))
        shapes = ("Q1", "Q2") if i >= 100 else ("Q1", "Q2", "Q3")
        expected.update(f"{uid}:{qid}|{shape}" for uid in users for shape in shapes)
    return expected


def _inventory(snapshot, problems):
    stage = snapshot.get("stage")
    inventory = snapshot.get("inventory")
    for path in ("moob", "plain"):
        by_uid = inventory.get(path) if isinstance(inventory, dict) else None
        for uid in ("1001", "1002"):
            counts = by_uid.get(uid) if isinstance(by_uid, dict) else None
            if not isinstance(counts, dict):
                problems.append(f"{stage}.inventory.{path}.{uid}: observation missing")
                continue
            for key in INVENTORY_COUNTS:
                value = counts.get(key)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    problems.append(f"{stage}.inventory.{path}.{uid}.{key}: count missing")
                elif value:
                    problems.append(f"{stage}.inventory.{path}.{uid}.{key}: {value} observed")


def _inventory_receipts(snapshot, evidence_dir, problems):
    """Bind each summary to its raw file and rederive its five counts."""
    stage = snapshot.get("stage")
    receipts = snapshot.get("inventory_receipts")
    if not isinstance(receipts, dict) or evidence_dir is None:
        problems.append(f"{stage}.inventory_receipts: raw evidence missing")
        return
    inventory = snapshot.get("inventory")
    for path in ("moob", "plain"):
        for uid in ("1001", "1002"):
            label = f"{stage}.inventory_receipts.{uid}_{path}"
            receipt = receipts.get(f"{uid}_{path}")
            name = f"g6-{stage}-{uid}-{path}-inventory.json"
            if not isinstance(receipt, dict) or receipt.get("file") != name or not isinstance(
                    receipt.get("file_sha256"), str) or not SHA256.fullmatch(receipt["file_sha256"]):
                problems.append(f"{label}: file receipt missing or invalid")
                continue
            source = Path(evidence_dir) / name
            try:
                if source.is_symlink():
                    raise ValueError("symlink")
                content = source.read_bytes()
                if hashlib.sha256(content).hexdigest() != receipt["file_sha256"]:
                    raise ValueError("file SHA-256 differs")
                raw = json.loads(content)
                expected = _recount_inventory(raw)
                if raw.get("counts") != expected:
                    raise ValueError("raw counts differ from manifests")
                if receipt.get("oracle_sha256") != raw.get("oracle_sha256") or \
                        receipt.get("indexed_sha256") != raw.get("indexed_sha256"):
                    raise ValueError("manifest digest receipt differs")
                summary = inventory.get(path, {}).get(uid) if isinstance(inventory, dict) else None
                if summary != expected:
                    raise ValueError("snapshot counts differ from raw evidence")
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as err:
                problems.append(f"{label}: {err}")


def _recount_inventory(raw):
    if not isinstance(raw, dict):
        raise ValueError("raw inventory is not an object")
    maps = []
    for kind in ("oracle", "indexed"):
        rows = raw.get(kind)
        if not isinstance(rows, list):
            raise ValueError(f"{kind} manifest missing")
        if hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest() != raw.get(kind + "_sha256"):
            raise ValueError(f"{kind} manifest digest differs")
        mapping = {}
        for row in rows:
            if not isinstance(row, dict) or any(not isinstance(row.get(field), str)
                                                for field in ("domain", "key")) or any(
                    not isinstance(row.get(field), str) or not SHA256.fullmatch(row[field])
                    for field in ("sha256", "content_sha256")) or (
                    kind == "oracle" and (not isinstance(row.get("vector_sha256"), str) or
                                          not SHA256.fullmatch(row["vector_sha256"]))) or (
                    kind == "indexed" and row.get("vector_sha256") is not None and
                    (not isinstance(row["vector_sha256"], str) or
                     not SHA256.fullmatch(row["vector_sha256"]))):
                raise ValueError(f"{kind} manifest has invalid row")
            identity = (row["domain"], row["key"])
            if identity in mapping:
                raise ValueError(f"{kind} manifest has duplicate item")
            mapping[identity] = row
        if list(mapping) != sorted(mapping):
            raise ValueError(f"{kind} manifest is not sorted")
        maps.append(mapping)
    oracle, indexed = maps
    if raw.get("model_expected") != "all-MiniLM-L6-v2" or not isinstance(
            raw.get("model_observed"), (str, type(None))):
        raise ValueError("model identity missing or changed")
    counts = dict.fromkeys(INVENTORY_COUNTS, 0)
    differences = []
    for domain, key in sorted(set(oracle) | set(indexed)):
        item = (domain, key)
        if item not in oracle:
            kinds = ("extra",)
        elif item not in indexed:
            kinds = ("missing",)
        else:
            e, g = oracle[item], indexed[item]
            kinds = tuple(name for name, differs in (
                ("sha", e["sha256"] != g["sha256"] or
                 e["content_sha256"] != g["content_sha256"]),
                ("model", raw["model_observed"] != raw["model_expected"]),
                ("vector", e["vector_sha256"] != g["vector_sha256"])) if differs)
        for kind in kinds:
            counts[kind] += 1
            differences.append({"domain": domain, "key": key, "kind": kind})
    if raw.get("differences") != differences:
        raise ValueError("difference list disagrees with manifests")
    return counts


def _transitions(data, problems):
    transitions = data.get("transitions")
    if not isinstance(transitions, dict):
        problems.append("transitions: observations missing")
        return
    for path in ("moob", "plain"):
        path_stages = transitions.get(path)
        if not isinstance(path_stages, dict):
            problems.append(f"transitions.{path}: observations missing")
            continue
        previous = None
        for stage in STAGES:
            observation = path_stages.get(stage)
            if not isinstance(observation, dict):
                problems.append(f"transitions.{path}.{stage}: observation missing")
                continue
            ack = None
            if stage in ("publish", "update", "revoke", "delete"):
                ack = number(observation.get("ack_seconds"),
                             f"transitions.{path}.{stage}.ack_seconds", problems)
            usable = number(observation.get("usable_seconds"),
                            f"transitions.{path}.{stage}.usable_seconds", problems)
            if ack is not None and usable is not None and usable < ack:
                problems.append(f"transitions.{path}.{stage}: usable precedes acknowledgment")
            if previous is not None and usable is not None and usable < previous:
                problems.append(f"transitions.{path}.{stage}: episode time reversed")
            if usable is not None:
                previous = usable


def number(value, label, problems):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        problems.append(f"{label}: finite number missing")
        return None
    if value < 0:
        problems.append(f"{label}: negative value")
        return None
    return float(value)


def percentile(values, p):
    """Same nearest-rank convention as g5_mounted.pctl, with a nonempty input."""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(p * len(ordered)))]


def _samples(raw, label, problems):
    if not isinstance(raw, list) or not raw:
        problems.append(f"{label}: samples missing")
        return []
    values = [number(v, f"{label}[{i}]", problems) for i, v in enumerate(raw)]
    return [v for v in values if v is not None]


def _result(result, label, problems):
    if not isinstance(result, dict):
        problems.append(f"{label}: result missing")
        return None
    for branch in ("vector", "lexical", "fusion"):
        keys = result.get(branch)
        if not isinstance(keys, list) or len(keys) > TOP or any(not isinstance(k, str) for k in keys):
            problems.append(f"{label}.{branch}: invalid top-10 list")
            return None
        if len(set(keys)) != len(keys):
            problems.append(f"{label}.{branch}: duplicate key")
    eligible = result.get("eligible")
    if isinstance(eligible, bool) or not isinstance(eligible, int) or eligible < 0:
        problems.append(f"{label}.eligible: invalid count")
        return None
    hashes = result.get("sha256")
    returned = set(result["vector"] + result["lexical"] + result["fusion"])
    if not isinstance(hashes, dict) or set(hashes) != returned or any(
            not isinstance(value, str) or not SHA256.fullmatch(value)
            for value in hashes.values()):
        problems.append(f"{label}.sha256: verified content hashes missing")
        return None
    return result


def check_snapshot(snapshot, problems, require_full_sample=True):
    if not isinstance(snapshot, dict):
        problems.append("snapshot: invalid object")
        return
    stage = snapshot.get("stage")
    queries = snapshot.get("queries")
    if not isinstance(stage, str) or not stage or not isinstance(queries, list) or not queries:
        problems.append("snapshot: stage or query list missing")
        return
    for path in ("oracle", "moob", "plain"):
        if not isinstance(snapshot.get(path), dict):
            problems.append(f"{stage}.{path}: result map missing")
            return
    query_ids = {q.get("id") for q in queries if isinstance(q, dict) and
                 isinstance(q.get("id"), str)}
    for path in ("oracle", "moob", "plain"):
        if set(snapshot[path]) != query_ids:
            problems.append(f"{stage}.{path}: result map does not match query list")
    seen = set()
    shapes = {name: 0 for name in SAMPLE_MIN}
    for q in queries:
        if not isinstance(q, dict) or not isinstance(q.get("id"), str) or not q["id"]:
            problems.append(f"{stage}: invalid query identifier")
            continue
        qid = q["id"]
        shape = q.get("shape")
        if not isinstance(shape, str) or shape not in SAMPLE_MIN or not qid.endswith("|" + shape):
            problems.append(f"{stage}.{qid}: invalid query shape")
        else:
            shapes[shape] += 1
        if qid in seen:
            problems.append(f"{stage}.{qid}: duplicate query")
        seen.add(qid)
        oracle = _result(snapshot["oracle"].get(qid), f"{stage}.{qid}.oracle", problems)
        if oracle is None:
            continue
        for path in ("moob", "plain"):
            got = _result(snapshot[path].get(qid), f"{stage}.{qid}.{path}", problems)
            if got is None:
                continue
            if got["eligible"] != oracle["eligible"]:
                problems.append(f"{stage}.{qid}.{path}: eligible count differs from oracle")
            if got.get("unindexed") != 0:
                problems.append(f"{stage}.{qid}.{path}: unindexed is not zero")
            for branch in ("vector", "lexical", "fusion"):
                if got[branch] != oracle[branch]:
                    problems.append(f"{stage}.{qid}.{path}.{branch}: top-10 differs from oracle")
            for key, sha in got["sha256"].items():
                if oracle["sha256"].get(key) != sha:
                    problems.append(f"{stage}.{qid}.{path}: content hash differs for {key}")
            if len(got["fusion"]) != min(TOP, got["eligible"]):
                problems.append(f"{stage}.{qid}.{path}: short fusion list")
    if stage == "publish" and require_full_sample:
        for shape, minimum in SAMPLE_MIN.items():
            if shapes[shape] < minimum:
                problems.append(f"publish: {shape} has {shapes[shape]} queries, needs {minimum}")


def check_run(data, evidence_dir=None):
    problems, measured = [], {}
    if not isinstance(data, dict):
        return ["run: invalid JSON object"], measured
    ids = _manifest(data, problems)
    expected = _expected_queries(ids) if ids is not None else None
    snapshots = data.get("snapshots")
    if not isinstance(snapshots, list) or not snapshots:
        problems.append("snapshots: missing")
    else:
        for snapshot in snapshots:
            check_snapshot(snapshot, problems)
            if isinstance(snapshot, dict):
                _inventory(snapshot, problems)
                _inventory_receipts(snapshot, evidence_dir, problems)
                if expected is not None and isinstance(snapshot.get("queries"), list):
                    actual = {q.get("id") for q in snapshot["queries"] if isinstance(q, dict)
                              and isinstance(q.get("id"), str)}
                    if snapshot.get("stage") == "publish" and actual != expected:
                        problems.append("publish: fixed uid/domain/query coverage differs from manifest")
                    elif actual - expected:
                        problems.append(f"{snapshot.get('stage')}: query outside fixed sample")
    stages = [x.get("stage") for x in snapshots if isinstance(x, dict)] if isinstance(snapshots, list) else []
    for required in STAGES:
        if required not in stages:
            problems.append(f"{required}: snapshot missing")
    if stages != list(STAGES):
        problems.append("snapshots: episode order or one-per-stage rule violated")
    _transitions(data, problems)

    warm = data.get("warm_seconds") or {}
    if not isinstance(warm, dict):
        problems.append("warm_seconds: invalid object")
        warm = {}
    for path in ("moob", "plain"):
        for shape in ("Q1", "Q3"):
            path_samples = warm.get(path)
            if not isinstance(path_samples, dict):
                path_samples = {}
            values = _samples(path_samples.get(shape), f"warm.{path}.{shape}", problems)
            if values:
                if len(values) < SAMPLE_MIN[shape]:
                    problems.append(f"warm.{path}.{shape}: {len(values)} samples, needs {SAMPLE_MIN[shape]}")
                p95 = percentile(values, 0.95)
                measured[f"warm_{path}_{shape}_p95_s"] = p95
                if path == "moob" and p95 > Q95[shape]:
                    problems.append(f"warm.moob.{shape}: p95 {p95:.6f}s > {Q95[shape]}s")

    for key, ceiling, label in (("cold_first_seconds", MAX_COLD, "cold_first_s"),
                                ("memory_peak_bytes", MAX_MEMORY, "memory_peak_bytes")):
        values = data.get(key) or {}
        if not isinstance(values, dict):
            problems.append(f"{key}: invalid object")
            values = {}
        for path in ("moob", "plain"):
            value = number(values.get(path), f"{key}.{path}", problems)
            if value is not None:
                measured[f"{label}_{path}"] = value
                if path == "moob" and value > ceiling:
                    problems.append(f"{key}.moob: {value:g} > {ceiling:g}")

    live = _samples(data.get("live_freshness_seconds"), "live_freshness_seconds", problems)
    if live:
        measured["live_p99_s"] = percentile(live, 0.99)
        measured["live_max_s"] = max(live)
        if measured["live_p99_s"] > MAX_LIVE_P99:
            problems.append("live freshness p99 > 1s")
        if measured["live_max_s"] > MAX_LIVE:
            problems.append("live freshness maximum > 5s")
    recovery = _samples(data.get("recovery_seconds"), "recovery_seconds", problems)
    if recovery and max(recovery) > MAX_RECOVERY:
        problems.append("recovery maximum > 60s")
    if recovery:
        measured["recovery_max_s"] = max(recovery)

    relevance = data.get("relevance") or {}
    if not isinstance(relevance, dict):
        problems.append("relevance: invalid object")
        relevance = {}
    values = {k: number(relevance.get(k), f"relevance.{k}", problems)
              for k in ("fusion_all10", "vector_all10", "lexical_all10")}
    if all(v is not None for v in values.values()):
        if any(v > 1 for v in values.values()):
            problems.append("relevance: value above one")
        else:
            measured.update(values)
            if values["fusion_all10"] < max(values["vector_all10"], values["lexical_all10"]) - RELEVANCE_SLACK:
                problems.append("fusion relevance below the G5 floor")

    for key in ("access_leaks", "partial_answers"):
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            problems.append(f"{key}: count missing")
        elif value:
            problems.append(f"{key}: {value} observed")
    omitted = data.get("readable_omitted")
    if not isinstance(omitted, list):
        problems.append("readable_omitted: separate observation missing")
    else:
        measured["readable_omitted_count"] = len(omitted)
    return problems, measured


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_json", help="one fresh integrated G6 run")
    ap.add_argument("--evidence-dir", required=True,
                    help="directory containing the raw per-stage inventory JSON files")
    ap.add_argument("--out", help="write a machine-readable check result; refuse overwrite")
    args = ap.parse_args()
    with open(args.run_json) as f:
        data = json.load(f)
    problems, measured = check_run(data, args.evidence_dir)
    out = {"pass": not problems, "problems": problems, "measured": measured}
    if args.out:
        with open(args.out, "x") as f:
            json.dump(out, f, indent=2, sort_keys=True)
    print("G6_CHECK_PASS" if not problems else "G6_CHECK_FAIL")
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(2)


if __name__ == "__main__":
    main()
