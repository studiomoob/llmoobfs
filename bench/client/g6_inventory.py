#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only G6 inventory comparison, run under the caller's uid.

The file scan is the oracle. Neither the SQLite item table nor a search result
defines what the caller may currently read. Raw manifests contain keys and
hashes, never file contents, so a later auditor can inspect each discrepancy.
"""
import hashlib
import json
import os
from pathlib import Path
import sqlite3

import g4_derived as g4

COUNTS = ("missing", "extra", "sha", "model", "vector")
MODEL_ID = "all-MiniLM-L6-v2"


def _digest(rows):
    data = json.dumps(rows, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def collect(root, cache, encode, model_id=MODEL_ID):
    """Compare readable files to the uid's committed G5 SQLite cache.

    `encode` takes a content string and returns the model's float32 bytes.
    The production command supplies the pinned G5 model; tests use a fixed
    encoder. Each call opens the database read-only and leaves it unchanged.
    """
    root = os.path.abspath(root)
    cache = os.path.abspath(cache)
    dbfile = Path(cache) / "moobfs-g5" / "index.db"
    db = sqlite3.connect(dbfile.as_uri() + "?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT i.domain, i.key, i.sha, i.csha, e.vec "
                          "FROM items i LEFT JOIN emb e ON e.csha = i.csha "
                          "ORDER BY i.domain, i.key").fetchall()
        actual = {(domain, key): (sha, csha, vec)
                  for domain, key, sha, csha, vec in rows}
        if len(actual) != len(rows):
            raise ValueError("duplicate (domain, key) rows in G5 index")
        state_path = Path(cache) / "moobfs-g5" / "state.json"
        try:
            state = json.loads(state_path.read_text())
        except (OSError, ValueError):
            state = {}
        oracle = {}
        for domain in g4.domains(root):
            for name in g4.domain_files(root, domain):
                got = g4.read_memory(os.path.join(root, domain, name))
                if got is None:
                    continue
                sha, value = got
                content = str(value.get("content", ""))
                oracle[(domain, g4.key_of(name))] = (sha, content)

        counts = dict.fromkeys(COUNTS, 0)
        differences = []
        vectors = {}
        for domain, key in sorted(set(actual) | set(oracle)):
            item = (domain, key)
            expected = oracle.get(item)
            indexed = actual.get(item)
            if expected is None:
                counts["extra"] += 1
                differences.append({"domain": domain, "key": key, "kind": "extra"})
                continue
            if indexed is None:
                counts["missing"] += 1
                differences.append({"domain": domain, "key": key, "kind": "missing"})
                continue
            sha, content = expected
            got_sha, got_csha, vec = indexed
            content_sha = hashlib.sha256(content.encode()).hexdigest()
            if got_sha != sha or got_csha != content_sha:
                counts["sha"] += 1
                differences.append({"domain": domain, "key": key, "kind": "sha"})
            if state.get("model") != model_id:
                counts["model"] += 1
                differences.append({"domain": domain, "key": key, "kind": "model"})
            if content_sha not in vectors:
                vectors[content_sha] = encode(content)
            if vec is None or vec != vectors[content_sha]:
                counts["vector"] += 1
                differences.append({"domain": domain, "key": key, "kind": "vector"})
        expected_manifest = []
        for (domain, key), (sha, content) in sorted(oracle.items()):
            content_sha = hashlib.sha256(content.encode()).hexdigest()
            if content_sha not in vectors:
                vectors[content_sha] = encode(content)
            expected_manifest.append({"domain": domain, "key": key, "sha256": sha,
                                      "content_sha256": content_sha,
                                      "vector_sha256": hashlib.sha256(vectors[content_sha]).hexdigest()})
        indexed_manifest = [{"domain": d, "key": k, "sha256": v[0], "content_sha256": v[1],
                             "vector_sha256": hashlib.sha256(v[2]).hexdigest() if v[2] else None}
                            for (d, k), v in sorted(actual.items())]
        return {"counts": counts, "model_expected": model_id,
                "model_observed": state.get("model"),
                "oracle": expected_manifest, "indexed": indexed_manifest,
                "oracle_sha256": _digest(expected_manifest),
                "indexed_sha256": _digest(indexed_manifest), "differences": differences}
    finally:
        db.close()
