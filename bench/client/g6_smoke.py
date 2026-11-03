#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Non-gating G6 episode smoke in a dedicated disposable Debian VM.

All output paths must be absent. This deliberately small run checks the seven
episode stages and writes snapshots, but cannot pass section 15: it has only
six LongMemEval instances and no three fresh full runs. It records a cgroup
peak that has not been calibrated against actual module charges. It never
deletes an output tree. Supply a pinned dataset, model, venv, module and fresh
ext4-backed paths explicitly; do not run on the shared physical host.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import g4_derived as g4
import g6_checks as checks
import g6_episode as episode
from g6_memcg import CgroupTree, PeakWindow, memory_stat
from g6_preflight import safe_paths
from g6_timing import TransitionClock
import langgraph_store as mod
from g1_mounted import (ALICE, BOB, as_user, ensure_users, get_info, mount_layer,
                        prepare_domains, run, umount)
from g4_mounted import load_module
from g5_mounted import BUILD_WORK, Gate, draw, plant, preflight, queries_for, turns

HERE = os.path.dirname(os.path.abspath(__file__))


def start_all(gate, label):
    started = []
    for uid in (ALICE, BOB):
        for kind in ("moob", "plain"):
            at = gate.start_watcher(uid, kind, label=label)
            started.append((uid, kind, at))
    for uid, kind, at in started:
        gate.settled(uid, kind, at)
    return time.time()


def stop_all(gate):
    for proc in gate.procs.values():
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=60)
    gate.procs.clear()


def snapshot(gate, output, clock, stage, by_uid, after):
    got, jobs = episode.collect_snapshot(gate, stage, by_uid, after)
    output["snapshots"].append(got)
    output["transitions"] = clock.partial()
    problems = []
    checks.check_snapshot(got, problems, require_full_sample=False)
    checks._inventory(got, problems)
    if problems:
        output.setdefault("failures", []).extend(problems)
        raise RuntimeError("G6_SMOKE_FAIL " + "; ".join(problems))
    for path in ("moob", "plain"):
        clock.usable(stage, path)
    output["transitions"] = clock.partial()
    output["job_usage"][stage] = {
        f"{uid}_{kind}": {"ready_s": item["ready_s"], "usage": item["usage"]}
        for (uid, kind), item in jobs.items()}
    print(f"G6_SMOKE_STAGE {stage} queries={len(got['queries'])}", flush=True)


def cached_kb():
    with open("/proc/meminfo") as source:
        for line in source:
            if line.startswith("Cached:"):
                return int(line.split()[1])
    raise RuntimeError("/proc/meminfo has no Cached counter")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("ko", "data", "model", "python", "lower", "plain", "mnt",
                 "cache_base", "bin", "work", "out_dir", "restore_lower",
                 "restore_plain", "restore_cache", "cgroup_mount"):
        ap.add_argument("--" + name.replace("_", "-"), required=True)
    args = ap.parse_args()
    safe_paths(args)
    os.umask(0o077)
    os.mkdir(args.out_dir, 0o700)
    output = {"kind": "G6_SMOKE_ONLY", "snapshots": [], "job_usage": {},
              "acknowledgments": {}, "index_cold_seconds": {}, "heterogeneous": {},
              "memory": {}, "cold_cache_policy": "no cache drop; moob then plain",
              "cold_path_order": ["moob", "plain"], "global_cached_kb_before": {},
              "module_index_bytes": {}}
    clock = TransitionClock()
    gate = tree = None
    episode_completed = False
    try:
        load_module(args.ko)
        team_gid, alice_gid, bob_gid = ensure_users()
        gate = Gate(args, team_gid, {ALICE: alice_gid, BOB: bob_gid})
        for path in (args.cache_base, args.bin, args.work):
            os.mkdir(path, 0o755)
            os.chmod(path, 0o755)
        for name in ("g4_derived.py", "g5_retrieval.py", "g6_inventory.py",
                     "langgraph_store.py", "g6_cgexec.py"):
            run(["install", "-m", "0644", os.path.join(HERE, name), args.bin])
        tree = CgroupTree(args.cgroup_mount)
        tree.__enter__()
        for uid in (ALICE, BOB):
            for kind in ("moob", "plain"):
                gate.cgroups[(uid, kind)] = tree.leaf(uid, kind)
        instances = json.load(open(args.data))
        picked, counts = draw(instances)
        assign = {x["question_id"]: "alice" if i < 50 else "bob" if i < 100 else "team"
                  for i, x in enumerate(picked)}
        picked = picked[:2] + picked[50:52] + picked[100:102]
        if len(picked) != 6 or len([x for x in picked if assign[x["question_id"]] == "team"]) != 2:
            raise RuntimeError("six-instance smoke sample unavailable")
        output["sample"] = {"per_type_full": counts,
                            "smoke": [[x["question_id"], assign[x["question_id"]]] for x in picked]}
        mount_layer(args.lower, args.mnt, f"index_build_work={BUILD_WORK}")
        os.chmod(args.mnt, 0o755)
        prepare_domains(args.mnt, team_gid)
        plant(gate, args.mnt, picked, assign)
        clock.ack("publish", "moob")
        preflight(gate, args.mnt, picked, assign)
        os.mkdir(args.plain, 0o755)
        os.chmod(args.plain, 0o755)
        run(["rsync", "-aHAX", "--numeric-ids", args.lower + "/", args.plain + "/"])
        clock.ack("publish", "plain")
        os.chmod(args.plain, 0o755)
        for uid in (ALICE, BOB):
            for kind in ("moob", "plain"):
                os.mkdir(gate.cache(uid, kind), 0o700)
                os.chown(gate.cache(uid, kind), uid, gate.gids[uid])
        qs = {uid: queries_for(picked, assign, uid) for uid in (ALICE, BOB)}
        started = start_all(gate, "publish")
        snapshot(gate, output, clock, "publish", qs, started)

        target = next(x for x in picked if assign[x["question_id"]] == "team")
        key, _, value, _ = next(turns(target))
        qid = target["question_id"]
        focus = {uid: episode.selected_queries(qs[uid], qid) for uid in (ALICE, BOB)}
        updated, at = episode.publish_update(
            gate, BOB, "team", key, value, on_ack=lambda path: clock.ack("update", path))
        output["acknowledgments"]["update"] = at
        snapshot(gate, output, clock, "update", focus, max(at.values()))

        at = episode.revoke(gate, BOB, "team", key,
                            on_ack=lambda path: clock.ack("revoke", path))
        output["acknowledgments"]["revoke"] = at
        snapshot(gate, output, clock, "revoke", {ALICE: focus[ALICE]}, max(at.values()))

        def omitted():
            readable = g4.read_memory(os.path.join(args.mnt, "team", mod._enc(key) + ".json"))
            store = mod.MoobStore(args.mnt, domain_depth=1)
            rels = store._query2(os.path.join(args.mnt, "team"),
                                  store._terms({"question_id": qid}))
            return {"bob_can_open": readable is not None,
                    "query2_includes_key": mod._enc(key) + ".json" in rels}

        output["heterogeneous"] = as_user(BOB, gate.gids[BOB], [gate.team_gid], omitted)
        if output["heterogeneous"] != {"bob_can_open": True, "query2_includes_key": False}:
            raise RuntimeError("G6_SMOKE_FAIL heterogeneous observation differs from contract")
        at = episode.delete(gate, BOB, "team", key,
                            on_ack=lambda path: clock.ack("delete", path))
        output["acknowledgments"]["delete"] = at
        snapshot(gate, output, clock, "delete", focus, max(at.values()))

        stop_all(gate)
        started = start_all(gate, "restart")
        snapshot(gate, output, clock, "watcher_restart", focus, started)

        stop_all(gate)
        umount(args.mnt)
        mount_layer(args.lower, args.mnt, f"index_build_work={BUILD_WORK}")
        os.chmod(args.mnt, 0o755)
        started = start_all(gate, "remount")
        cold_q = next(q for q in qs[ALICE] if q["id"].endswith("|Q1") and q["domain"] == "alice")
        for kind in ("moob", "plain"):
            cg = gate.cgroups[(ALICE, kind)]
            before = memory_stat(cg)
            output["global_cached_kb_before"][kind] = cached_kb()
            if kind == "moob":
                output["module_index_bytes"]["before"] = get_info(args.mnt).index_used
            with PeakWindow(cg) as window:
                window.reset()
                job = gate.job(ALICE, kind, "search", [cold_q], f"g6-index-cold-{kind}",
                               content_hashes=True)
                output["index_cold_seconds"][kind] = gate.wait(job)["results"][cold_q["id"]]["seconds"]
                output["memory"][kind] = {"before_stat_bytes": before, "query_window": window.sample()}
            if kind == "moob":
                output["module_index_bytes"]["after"] = get_info(args.mnt).index_used
        snapshot(gate, output, clock, "remount", focus, started)

        stop_all(gate)
        umount(args.mnt)
        run([sys.executable, os.path.join(HERE, "g3_restore.py"), args.lower, args.restore_lower])
        run([sys.executable, os.path.join(HERE, "g3_restore.py"), args.plain, args.restore_plain])
        os.chmod(args.restore_plain, 0o755)
        args.lower, args.plain, args.cache_base = (args.restore_lower, args.restore_plain,
                                                    args.restore_cache)
        mount_layer(args.lower, args.mnt, f"index_build_work={BUILD_WORK}")
        os.chmod(args.mnt, 0o755)
        os.mkdir(args.cache_base, 0o755)
        os.chmod(args.cache_base, 0o755)
        for uid in (ALICE, BOB):
            for kind in ("moob", "plain"):
                os.mkdir(gate.cache(uid, kind), 0o700)
                os.chown(gate.cache(uid, kind), uid, gate.gids[uid])
        started = start_all(gate, "restore")
        snapshot(gate, output, clock, "restore", focus, started)
        output["transitions"] = clock.complete()
        episode_completed = True
    finally:
        cleanup_errors = []
        if gate is not None:
            try:
                stop_all(gate)
            except Exception as err:
                cleanup_errors.append(f"watchers: {err}")
        if os.path.ismount(args.mnt):
            try:
                umount(args.mnt)
            except Exception as err:
                cleanup_errors.append(f"mount: {err}")
        if tree is not None:
            try:
                tree.close()
            except Exception as err:
                cleanup_errors.append(f"cgroup: {err}")
        output["completed"] = episode_completed and not cleanup_errors
        output["cleanup_errors"] = cleanup_errors
        output["transitions"] = clock.partial()
        with open(os.path.join(args.out_dir, "smoke.json"), "x") as f:
            json.dump(output, f, indent=2)
        if cleanup_errors:
            raise RuntimeError("G6_SMOKE_FAIL cleanup: " + "; ".join(cleanup_errors))
    print("G6_SMOKE_EPISODE_COMPLETE (not a G6 gate result)", flush=True)


if __name__ == "__main__":
    main()
