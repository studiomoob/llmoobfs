#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""G6 mounted-run building blocks, called only by a VM runner.

Each snapshot uses a fresh file-reading oracle and a fresh searcher process on
both paths after the two watchers settle. It records each uid in the query id,
so the same team question asked by two users cannot overwrite one answer.
It also runs a read-only file-versus-SQLite inventory under each caller's uid,
including a caller omitted from a focused query snapshot.
The caller owns corpus creation, mount/remount, watcher lifetime, restore,
cgroup accounting and fixed order of the seven protocol stages.
"""
import copy
import hashlib
import os
import time


def collect_snapshot(gate, stage, by_uid, after):
    """Read settled watcher state, then collect both paths and a fresh oracle.

    `by_uid` maps each caller uid to its existing g5_mounted query list. An
    empty list is omitted, never treated as a successful oracle comparison.
    Searchers are new processes so their vector matrix sees the mutation.
    """
    active = {uid: queries for uid, queries in by_uid.items() if queries}
    if not active:
        raise ValueError("snapshot requires at least one query")
    for uid in sorted(gate.gids):
        for kind in ("moob", "plain"):
            gate.settled(uid, kind, after)
    outputs = {}
    for uid, queries in active.items():
        for kind in ("oracle", "moob", "plain"):
            cmd = "oracle" if kind == "oracle" else "search"
            path = "moob" if kind == "oracle" else kind
            job = gate.job(uid, path, cmd, queries, f"g6-{stage}-{uid}-{kind}",
                           content_hashes=True)
            outputs[(uid, kind)] = gate.wait(job)
    result = {"stage": stage, "queries": [], "oracle": {}, "moob": {}, "plain": {},
              "inventory": {"moob": {}, "plain": {}}, "inventory_receipts": {}}
    for uid, queries in active.items():
        for q in queries:
            qid = q["id"]
            unique = f"{uid}:{qid}"
            result["queries"].append({"id": unique, "shape": qid.rsplit("|", 1)[-1]})
            for kind in ("oracle", "moob", "plain"):
                result[kind][unique] = outputs[(uid, kind)]["results"][qid]
    for uid in sorted(gate.gids):
        for kind in ("moob", "plain"):
            name = f"g6-{stage}-{uid}-{kind}-inventory"
            job = gate.job(uid, kind, "inventory", [], name)
            observation = gate.wait(job)
            result["inventory"][kind][str(uid)] = observation["counts"]
            with open(job[1], "rb") as raw:
                receipt_sha256 = hashlib.file_digest(raw, "sha256").hexdigest()
            result["inventory_receipts"][f"{uid}_{kind}"] = {
                "file": os.path.basename(job[1]),
                "file_sha256": receipt_sha256,
                "oracle_sha256": observation["oracle_sha256"],
                "indexed_sha256": observation["indexed_sha256"]}
    return result, outputs


def selected_queries(queries, question_id):
    """The Q1/Q2 queries for one instance, preserving their original order."""
    return [q for q in queries if q["id"].startswith(question_id + "|")
            and q["id"].endswith(("|Q1", "|Q2"))]


def publish_update(gate, uid, domain, key, old_value, on_ack=None):
    """Update content and a scalar field via the same adapter on both paths.

    Values are copied so the caller can retain its before state for evidence.
    The change toggles role, which exercises a filtered `QUERY2`/meta answer.
    Returns the acknowledgment timestamps for the two `put` calls.
    """
    import langgraph_store as mod
    from g1_mounted import as_user
    value = copy.deepcopy(old_value)
    value["content"] = str(value.get("content", "")) + "\nG6 integrated update."
    value["role"] = "assistant" if value.get("role") != "assistant" else "user"
    times = {}
    for kind in ("moob", "plain"):
        root = gate.root(kind)

        def write(root=root):
            store = mod.MoobStore(root, domain_depth=1)
            store.put((domain,), key, value)

        as_user(uid, gate.gids[uid], [gate.team_gid], write)
        times[kind] = time.time()
        if on_ack is not None:
            on_ack(kind)
    return value, times


def revoke(gate, uid, domain, key, on_ack=None):
    """Owner makes the one shared file private, through both mounted paths."""
    import langgraph_store as mod
    from g1_mounted import as_user
    times = {}
    for kind in ("moob", "plain"):
        path = os.path.join(gate.root(kind), domain, mod._enc(key) + ".json")
        as_user(uid, gate.gids[uid], [gate.team_gid], lambda path=path: os.chmod(path, 0o600))
        times[kind] = time.time()
        if on_ack is not None:
            on_ack(kind)
    return times


def delete(gate, uid, domain, key, on_ack=None):
    """Delete through BaseStore on both paths; a second call is idempotent."""
    import langgraph_store as mod
    from g1_mounted import as_user
    times = {}
    for kind in ("moob", "plain"):
        root = gate.root(kind)

        def remove(root=root):
            mod.MoobStore(root, domain_depth=1).delete((domain,), key)

        as_user(uid, gate.gids[uid], [gate.team_gid], remove)
        times[kind] = time.time()
        if on_ack is not None:
            on_ack(kind)
    return times
