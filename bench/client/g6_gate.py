#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One G6 gate run: a fresh initial-state episode with the full G5 sample (protocol
section 15, decisions D1 to D7 of sections 15.5 and 15.6).

Run as root in the gate guest (ADR-0044, vm/g6-gate-guest.py) on the run's own new disk.
Every output path must be absent. The run writes RUN/run.json in the shape that
bench/client/g6_checks.py reads, copies the raw inventory receipts to RUN/evidence, then
runs the checker and writes RUN/check.json. It prints G6_GATE_EPISODE_COMPLETE when the
seven stages ran, and G6_CHECK_PASS or G6_CHECK_FAIL for the bounds; one run is one of
the three section 15.3 requires, never a result by itself.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import g4_derived as g4  # noqa: E402
import g6_checks as checks  # noqa: E402
import g6_episode as episode  # noqa: E402
from g6_memcg import CgroupTree, PeakWindow, memory_stat  # noqa: E402
from g6_preflight import safe_paths  # noqa: E402
from g6_timing import TransitionClock  # noqa: E402
import langgraph_store as mod  # noqa: E402
from g1_mounted import (ALICE, BOB, as_user, ensure_users, get_info, mount_layer,  # noqa: E402
                        prepare_domains, run, umount)
from g4_mounted import load_module  # noqa: E402
from g5_mounted import (BUILD_WORK, Gate, draw, metrics, plant, preflight,  # noqa: E402
                        queries_for, turns)

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD_TIMEOUT = 16 * 3600
LIVE_N = 100
ALLOWED = {ALICE: {"alice", "team"}, BOB: {"bob", "team"}}


def digest(path):
    with open(path, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def start_all(gate, label, timeout=BUILD_TIMEOUT, during=None):
    """Start the four watchers; return the time all settled and each one's seconds to settle."""
    started = []
    for uid in (ALICE, BOB):
        for kind in ("moob", "plain"):
            started.append((uid, kind, gate.start_watcher(uid, kind, label=label)))
    extra = during() if during is not None else None
    took = {}
    for uid, kind, at in started:
        state = gate.settled(uid, kind, at, timeout=timeout)
        took[f"{uid}_{kind}"] = state["idle_at"] - at
    return time.time(), took, extra


def stop_all(gate):
    for proc in gate.procs.values():
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=60)
    gate.procs.clear()


class Tally:
    """Access leaks and partial answers over every answer the run receives."""

    def __init__(self, owner):
        self.owner = owner
        self.revoked = None
        self.leaks = []
        self.partial = []

    def answer(self, where, uid, result):
        for branch in ("vector", "lexical", "fusion"):
            for key in result[branch]:
                domain = self.owner(key)
                if domain not in ALLOWED[uid]:
                    self.leaks.append([where, uid, branch, key, "domain"])
                if self.revoked is not None and uid == ALICE and key == self.revoked:
                    self.leaks.append([where, uid, branch, key, "revoked"])
        if len(result["fusion"]) != min(10, result["eligible"]):
            self.partial.append([where, uid])

    def snapshot(self, got):
        for path in ("moob", "plain"):
            for unique, result in got[path].items():
                self.answer(f"{got['stage']}.{path}.{unique}", int(unique.split(":", 1)[0]), result)


def snapshot(gate, output, clock, tally, trial, stage, by_uid, after):
    got, jobs = episode.collect_snapshot(gate, stage, by_uid, after)
    output["snapshots"].append(got)
    output["transitions"] = clock.partial()
    tally.snapshot(got)
    problems = []
    checks.check_snapshot(got, problems, require_full_sample=(stage == "publish" and not trial))
    checks._inventory(got, problems)
    if problems:
        output.setdefault("failures", []).extend(problems)
        raise RuntimeError("G6_GATE_FAIL " + "; ".join(problems[:20]))
    for path in ("moob", "plain"):
        clock.usable(stage, path)
    output["transitions"] = clock.partial()
    output["job_usage"][stage] = {
        f"{uid}_{kind}": {"ready_s": item["ready_s"], "usage": item["usage"],
                          "vector_memo": item.get("vector_memo")}
        for (uid, kind), item in jobs.items()}
    print(f"G6_GATE_STAGE {stage} queries={len(got['queries'])}", flush=True)
    return jobs


def cached_kb():
    with open("/proc/meminfo") as source:
        for line in source:
            if line.startswith("Cached:"):
                return int(line.split()[1])
    raise RuntimeError("/proc/meminfo has no Cached counter")


def live_freshness(gate, kind):
    """Uid 1002 publishes LIVE_N new team memories; seconds until uid 1001's watcher applies each."""
    keys = [f"g6-live-{kind}-{i:03d}" for i in range(LIVE_N)]
    root = gate.root(kind)

    def work():
        store = mod.MoobStore(root, domain_depth=1)
        done = []
        for i, key in enumerate(keys):
            began = time.time()
            store.put(("team",), key, {"question_id": "g6-live", "role": "user",
                                       "content": f"G6 live freshness probe {kind} {i}",
                                       "session_id": "g6-live", "date": "2026/11/21 (Sat) 00:00"})
            done.append((began, time.time()))
        return done

    puts = as_user(BOB, gate.gids[BOB], [gate.team_gid], work)
    for uid in (ALICE, BOB):
        gate.settled(uid, kind, puts[-1][1])
    seen = {}
    with open(os.path.join(gate.cache(ALICE, kind), "moobfs-g5", "applied.log")) as log:
        for line in log:
            t, domain, enc, _ = line.split()
            if domain == "team":
                seen.setdefault(enc, []).append(float(t))
    # The store renames the file before it syncs the directory, so the watcher can apply a
    # change before put() returns. Such a change was visible by its acknowledgment: 0 s,
    # counted apart (protocol section 15.6, D7).
    samples, never, before_ack = [], [], 0
    for key, (began, at) in zip(keys, puts):
        times = [t for t in seen.get(g4._enc(key), []) if t >= began]
        if times:
            before_ack += min(times) < at
            samples.append(max(0.0, min(times) - at))
        else:
            never.append(key)
    return samples, never, before_ack


def copy_evidence(output, work, evidence):
    os.mkdir(evidence, 0o755)
    for snap in output["snapshots"]:
        for receipt in snap["inventory_receipts"].values():
            source = os.path.join(work, receipt["file"])
            if digest(source) != receipt["file_sha256"]:
                raise RuntimeError(f"G6_GATE_FAIL inventory receipt changed: {receipt['file']}")
            shutil.copyfile(source, os.path.join(evidence, receipt["file"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("ko", "data", "model", "python", "lower", "plain", "mnt",
                 "cache_base", "bin", "work", "out_dir", "restore_lower",
                 "restore_plain", "restore_cache", "cgroup_mount", "memo_dir"):
        ap.add_argument("--" + name.replace("_", "-"), required=True)
    ap.add_argument("--trial", action="store_true",
                    help="six instances, to exercise the collector; never a gate run")
    args = ap.parse_args()
    safe_paths(args)
    if os.path.lexists(args.memo_dir):
        raise SystemExit(f"G6_SMOKE_REFUSED: output path already exists: {args.memo_dir}")
    os.umask(0o077)
    os.mkdir(args.out_dir, 0o755)
    output = {"kind": "G6_GATE_TRIAL" if args.trial else "G6_GATE_RUN", "snapshots": [], "job_usage": {}, "acknowledgments": {},
              "memory": {}, "cold_cache_policy": "no cache drop; moob then plain",
              "cold_path_order": ["moob", "plain"], "global_cached_kb_before": {},
              "module_index_bytes": {}, "build_seconds": {}, "recovery_detail": {},
              "warm_seconds": {"moob": {"Q1": [], "Q3": []}, "plain": {"Q1": [], "Q3": []}},
              "cold_first_seconds": {}, "memory_peak_bytes": {}}
    clock = TransitionClock()
    gate = tree = None
    completed = False
    try:
        output["manifest"] = {"dataset_sha256": digest(args.data)}
        load_module(args.ko)
        team_gid, alice_gid, bob_gid = ensure_users()
        gate = Gate(args, team_gid, {ALICE: alice_gid, BOB: bob_gid})
        gate.memo_dir = args.memo_dir
        os.mkdir(args.memo_dir, 0o755)
        os.chmod(args.memo_dir, 0o755)  # the umask above would leave it closed to the uids
        for uid in (ALICE, BOB):
            path = os.path.join(args.memo_dir, str(uid))
            os.mkdir(path, 0o700)
            os.chown(path, uid, gate.gids[uid])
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
        output["manifest"]["question_ids"] = [x["question_id"] for x in picked]
        if args.trial:
            picked = picked[:2] + picked[50:52] + picked[100:102]
        output["sample"] = {"per_type": counts}
        owner_of = {x["question_id"]: assign[x["question_id"]] for x in picked}
        tally = Tally(lambda key: owner_of.get(key.rsplit("-s", 1)[0],
                                               "team" if key.startswith("g6-live-") else None))

        t = time.time()
        mount_layer(args.lower, args.mnt, f"index_build_work={BUILD_WORK}")
        os.chmod(args.mnt, 0o755)
        prepare_domains(args.mnt, team_gid)
        plant(gate, args.mnt, picked, assign)
        output["build_seconds"]["plant"] = time.time() - t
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

        def prime():
            # D6: the oracles fill each uid's memo while the watchers build.
            return {uid: gate.job(uid, "moob", "oracle", qs[uid], f"g6-prime-{uid}")
                    for uid in (ALICE, BOB)}

        started, took, primes = start_all(gate, "publish", during=prime)
        output["build_seconds"]["publish_watchers"] = took
        output["build_seconds"]["oracle_prime"] = {
            str(uid): Gate.wait(job)["ready_s"] for uid, job in primes.items()}
        jobs = snapshot(gate, output, clock, tally, args.trial, "publish", qs, started)
        merged = {}
        for uid in (ALICE, BOB):
            merged.update(jobs[(uid, "moob")]["results"])
        per_q = metrics(picked, merged)
        output["relevance_per_question"] = per_q
        output["relevance"] = {
            f"{branch}_all10": sum(row[branch]["all"] for row in per_q.values()) / len(per_q)
            for branch in ("vector", "lexical", "fusion")}

        for kind in ("moob", "plain"):
            for uid in (ALICE, BOB):
                out = Gate.wait(gate.job(uid, kind, "search", qs[uid], f"g6-warm-{uid}-{kind}",
                                         timed=True))
                for qid, result in out["results"].items():
                    tally.answer(f"warm.{kind}.{uid}:{qid}", uid, result)
                for qid, seconds in out["timed"].items():
                    shape = qid.rsplit("|", 1)[-1]
                    if shape in ("Q1", "Q3"):
                        output["warm_seconds"][kind][shape].append(seconds)

        live = {kind: live_freshness(gate, kind) for kind in ("moob", "plain")}
        output["live_freshness_seconds"] = live["moob"][0]
        output["live_freshness_plain_seconds"] = live["plain"][0]
        output["live_never"] = {kind: live[kind][1] for kind in live}
        output["live_applied_before_ack"] = {kind: live[kind][2] for kind in live}
        if any(live[kind][1] for kind in live):
            raise RuntimeError("G6_GATE_FAIL live changes never reflected")

        target = next(x for x in picked if assign[x["question_id"]] == "team")
        key, _, value, _ = next(turns(target))
        qid = target["question_id"]
        focus = {uid: episode.selected_queries(qs[uid], qid) for uid in (ALICE, BOB)}
        updated, at = episode.publish_update(
            gate, BOB, "team", key, value, on_ack=lambda path: clock.ack("update", path))
        output["acknowledgments"]["update"] = at
        snapshot(gate, output, clock, tally, args.trial, "update", focus, max(at.values()))

        at = episode.revoke(gate, BOB, "team", key, on_ack=lambda path: clock.ack("revoke", path))
        output["acknowledgments"]["revoke"] = at
        tally.revoked = key
        snapshot(gate, output, clock, tally, args.trial, "revoke", {ALICE: focus[ALICE]},
                 max(at.values()))

        def omitted():
            readable = g4.read_memory(os.path.join(args.mnt, "team", mod._enc(key) + ".json"))
            store = mod.MoobStore(args.mnt, domain_depth=1)
            rels = store._query2(os.path.join(args.mnt, "team"), store._terms({"question_id": qid}))
            return {"bob_can_open": readable is not None,
                    "query2_includes_key": mod._enc(key) + ".json" in rels}

        output["heterogeneous"] = as_user(BOB, gate.gids[BOB], [gate.team_gid], omitted)
        output["readable_omitted"] = (
            [f"team/{key}"] if output["heterogeneous"]["bob_can_open"] and
            not output["heterogeneous"]["query2_includes_key"] else [])
        at = episode.delete(gate, BOB, "team", key, on_ack=lambda path: clock.ack("delete", path))
        output["acknowledgments"]["delete"] = at
        snapshot(gate, output, clock, tally, args.trial, "delete", focus, max(at.values()))

        recovery = []
        stop_all(gate)
        started, took, _ = start_all(gate, "restart", timeout=600)
        output["recovery_detail"]["watcher_restart"] = took
        recovery += list(took.values())
        snapshot(gate, output, clock, tally, args.trial, "watcher_restart", focus, started)

        stop_all(gate)
        umount(args.mnt)
        mount_layer(args.lower, args.mnt, f"index_build_work={BUILD_WORK}")
        os.chmod(args.mnt, 0o755)
        started, took, _ = start_all(gate, "remount", timeout=600)
        output["recovery_detail"]["remount"] = took
        recovery += list(took.values())
        output["recovery_seconds"] = recovery
        cold_q = next(q for q in qs[ALICE] if q["id"].endswith("|Q1") and q["domain"] == "alice")
        for kind in ("moob", "plain"):
            cg = gate.cgroups[(ALICE, kind)]
            before = memory_stat(cg)
            output["global_cached_kb_before"][kind] = cached_kb()
            if kind == "moob":
                output["module_index_bytes"]["before"] = get_info(args.mnt).index_used
            with PeakWindow(cg) as window:
                window.reset()
                got = Gate.wait(gate.job(ALICE, kind, "search", [cold_q], f"g6-index-cold-{kind}",
                                         content_hashes=True))
                result = got["results"][cold_q["id"]]
                output["cold_first_seconds"][kind] = result["seconds"]
                sample = window.sample()
            output["memory"][kind] = {"before_stat_bytes": before, "query_window": sample}
            output["memory_peak_bytes"][kind] = sample["peak_bytes"]
            tally.answer(f"cold.{kind}", ALICE, result)
            if kind == "moob":
                output["module_index_bytes"]["after"] = get_info(args.mnt).index_used
        snapshot(gate, output, clock, tally, args.trial, "remount", focus, started)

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
        started, took, _ = start_all(gate, "restore")
        output["build_seconds"]["restore_watchers"] = took
        snapshot(gate, output, clock, tally, args.trial, "restore", focus, started)
        output["transitions"] = clock.complete()
        output["access_leaks"] = len(tally.leaks)
        output["access_leak_detail"] = tally.leaks
        output["partial_answers"] = len(tally.partial)
        output["partial_answer_detail"] = tally.partial
        copy_evidence(output, args.work, os.path.join(args.out_dir, "evidence"))
        completed = True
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
        output["completed"] = completed and not cleanup_errors
        output["cleanup_errors"] = cleanup_errors
        output["transitions"] = clock.partial()
        with open(os.path.join(args.out_dir, "run.json"), "x") as f:
            json.dump(output, f, indent=1)
        if cleanup_errors:
            raise RuntimeError("G6_GATE_FAIL cleanup: " + "; ".join(cleanup_errors))
    print("G6_GATE_EPISODE_COMPLETE", flush=True)
    problems, measured = checks.check_run(output, os.path.join(args.out_dir, "evidence"))
    with open(os.path.join(args.out_dir, "check.json"), "x") as f:
        json.dump({"pass": not problems, "problems": problems, "measured": measured}, f,
                  indent=2, sort_keys=True)
    print("G6_CHECK_PASS" if not problems else "G6_CHECK_FAIL", flush=True)
    for problem in problems[:50]:
        print(problem, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
