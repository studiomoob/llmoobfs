#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""G6 cgroup calibration (protocol section 15.3, "Memory"): are the module's index
allocations charged to the cgroup of the process whose query builds the index?

Run as root in the gate guest (ADR-0044) on a fresh disposable disk, before any gate run.
One domain of N files is planted, then three phases run, each in a new leaf of a private
cgroup v2 tree, each one query through the mounted layer by the domain's owner:

  build-a   after a remount (empty kernel index), the query in leaf A builds the index;
  warm-b    the same query in leaf B, with the index already built (no build);
  build-b   after another remount, the query in leaf B builds the index again.

The module allocates its index with GFP_KERNEL_ACCOUNT from kmalloc caches, which
memory.stat reports as slab_unreclaimable (vmalloc for large buffers). Criterion, fixed
before the first run: in each build phase the building leaf's slab_unreclaimable+vmalloc
growth is at least 50 % of the growth of GET_INFO index_used, and every other leaf's is
under 10 % of it; in warm-b, index_used does not grow and leaf B's growth is under 10 %
of build-a's index growth. The result is G6_CALIBRATION_PASS or G6_CALIBRATION_FAIL;
an unavailable counter fails. Every output path must be new.
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from g1_mounted import (ALICE, ensure_users, get_info, mount_layer, plant,  # noqa: E402
                        prepare_domains, run, umount)
from g4_mounted import load_module  # noqa: E402
from g6_memcg import CgroupTree  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
UNRECLAIMABLE = ("slab_unreclaimable", "vmalloc")
QUERY = """import sys
sys.path.insert(0, sys.argv[1])
import langgraph_store as mod
store = mod.MoobStore(sys.argv[2], domain_depth=1)
items = store.search(("alice",), filter={"kind": "decision"}, limit=10)
if store.stats["query2_calls"] < 1 or not items:
    raise SystemExit("G6_CALIBRATION_QUERY_FAIL")
print(len(items))
"""


def stat(leaf):
    out = {}
    with open(os.path.join(leaf, "memory.stat")) as source:
        for line in source:
            key, value = line.split()
            out[key] = int(value)
    return out


def charged(before, after):
    if "slab_unreclaimable" not in after:
        raise RuntimeError("memory.stat has no slab_unreclaimable")
    return sum(after.get(k, 0) - before.get(k, 0) for k in UNRECLAIMABLE)


def phase(name, leaf, leaves, args, team_gid, gid):
    before = {path: stat(path) for path in leaves.values()}
    index_before = get_info(args.mnt).index_used
    cmd = [args.python, "-I", os.path.join(args.bin, "g6_cgexec.py"), leaf,
           str(ALICE), str(gid), str(team_gid), "--",
           args.python, "-I", os.path.join(args.bin, "g6_calquery.py"), args.bin, args.mnt]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"{name}: query failed: {done.stderr.strip()[-300:]}")
    index_after = get_info(args.mnt).index_used
    after = {path: stat(path) for path in leaves.values()}
    return {
        "phase": name,
        "leaf": os.path.basename(leaf),
        "results": int(done.stdout.strip()),
        "index_used_before": index_before,
        "index_used_after": index_after,
        "index_growth": index_after - index_before,
        "charged_growth": {os.path.basename(p): charged(before[p], after[p]) for p in leaves.values()},
        "stat_after": {os.path.basename(p): {k: after[p].get(k) for k in
                       ("kernel", "slab", "slab_reclaimable", "slab_unreclaimable", "vmalloc",
                        "anon", "file")} for p in leaves.values()},
        "vmalloc_reported": all("vmalloc" in after[p] for p in leaves.values()),
    }


def judge(phases):
    problems = []
    by = {p["phase"]: p for p in phases}
    for name, own in (("build-a", "u1001-moob"), ("build-b", "u1001-plain")):
        p = by[name]
        grow = p["index_growth"]
        if grow <= 0:
            problems.append(f"{name}: the index did not grow ({grow})")
            continue
        for leaf, got in p["charged_growth"].items():
            if leaf == own and got < 0.5 * grow:
                problems.append(f"{name}: {leaf} charged {got} < 50 % of index growth {grow}")
            if leaf != own and got >= 0.1 * grow:
                problems.append(f"{name}: {leaf} charged {got} >= 10 % of index growth {grow}")
    warm = by["warm-b"]
    ref = by["build-a"]["index_growth"]
    if warm["index_growth"] > 0:
        problems.append(f"warm-b: the index grew ({warm['index_growth']}); a build ran")
    for leaf, got in warm["charged_growth"].items():
        if ref > 0 and got >= 0.1 * ref:
            problems.append(f"warm-b: {leaf} charged {got} >= 10 % of build-a growth {ref}")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("ko", "python", "lower", "mnt", "bin", "cgroup_mount", "out"):
        ap.add_argument("--" + name.replace("_", "-"), required=True)
    ap.add_argument("--files", type=int, default=8000)
    args = ap.parse_args()
    for path in (args.lower, args.mnt, args.bin, args.cgroup_mount, args.out):
        if os.path.lexists(path):
            raise SystemExit(f"G6_CALIBRATION_REFUSED: output path exists: {path}")
    os.umask(0o022)
    load_module(args.ko)
    team_gid, alice_gid, _ = ensure_users()
    os.mkdir(args.bin, 0o755)
    for name in ("g6_cgexec.py", "langgraph_store.py"):
        run(["install", "-m", "0644", os.path.join(HERE, name), args.bin])
    with open(os.path.join(args.bin, "g6_calquery.py"), "x") as dest:
        dest.write(QUERY)
    os.chmod(os.path.join(args.bin, "g6_calquery.py"), 0o644)

    mount_layer(args.lower, args.mnt, "")
    os.chmod(args.mnt, 0o755)
    prepare_domains(args.mnt, team_gid)
    plant(args.mnt, ALICE, alice_gid, [], "alice", args.files)
    phases = []
    with CgroupTree(args.cgroup_mount) as tree:
        leaves = {"a": tree.leaf(ALICE, "moob"), "b": tree.leaf(ALICE, "plain")}
        mount_layer(args.lower, args.mnt, "")
        phases.append(phase("build-a", leaves["a"], leaves, args, team_gid, alice_gid))
        phases.append(phase("warm-b", leaves["b"], leaves, args, team_gid, alice_gid))
        mount_layer(args.lower, args.mnt, "")
        phases.append(phase("build-b", leaves["b"], leaves, args, team_gid, alice_gid))
        umount(args.mnt)
    problems = judge(phases)
    verdict = "G6_CALIBRATION_FAIL" if problems else "G6_CALIBRATION_PASS"
    with open(args.out, "x") as dest:
        json.dump({"kind": "G6_CALIBRATION", "files": args.files, "phases": phases,
                   "problems": problems, "verdict": verdict}, dest, indent=2, sort_keys=True)
        dest.write("\n")
    print(verdict, *problems, sep="\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
