#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare or run the non-gating G6 smoke in its dedicated libvirt guest.

This is a guest-side launcher. The operator must reserve the host and start
the named VM separately; this program never manages host domains or networks.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys


DATA_MOUNT = Path("/srv/moobfs-g6")
ASSETS = Path("/opt/g5-0197")
EXPECTED = {
    "data/longmemeval_s_cleaned.json":
        "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442",
    "model/model.safetensors":
        "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
}


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def preflight(repo, run_id, commit):
    if sys.platform != "linux" or os.geteuid() != 0:
        raise RuntimeError("G6_LIBVIRT_REFUSED: root in a Linux guest required")
    if subprocess.run(["systemd-detect-virt", "--vm", "--quiet"], check=False).returncode:
        raise RuntimeError("G6_LIBVIRT_REFUSED: dedicated VM required")
    if output("hostname") != "moobfs-g6":
        raise RuntimeError("G6_LIBVIRT_REFUSED: unexpected guest hostname")
    if output("git", "-C", str(repo), "rev-parse", "HEAD") != commit:
        raise RuntimeError("G6_LIBVIRT_REFUSED: source commit mismatch")
    for args in (("diff", "--quiet", "--"), ("diff", "--cached", "--quiet", "--")):
        if subprocess.run(["git", "-C", str(repo), *args], check=False).returncode:
            raise RuntimeError("G6_LIBVIRT_REFUSED: tracked source modified")

    kernel = output("uname", "-r")
    if not (Path("/lib/modules") / kernel / "build" / "Makefile").is_file():
        raise RuntimeError("G6_LIBVIRT_REFUSED: exact guest kernel headers missing")
    disk = Path("/dev/vdb")
    if not disk.exists() or not stat.S_ISBLK(disk.stat().st_mode):
        raise RuntimeError("G6_LIBVIRT_REFUSED: dedicated data block device missing")
    mounted = output("findmnt", "-n", "-o", "SOURCE,FSTYPE,TARGET", "--target", str(DATA_MOUNT)).split()
    if mounted != [str(disk), "ext4", str(DATA_MOUNT)]:
        raise RuntimeError("G6_LIBVIRT_REFUSED: dedicated ext4 mount missing")
    if output("blkid", "-s", "LABEL", "-o", "value", str(disk)) != "moobg6data":
        raise RuntimeError("G6_LIBVIRT_REFUSED: data disk label mismatch")
    if not (Path("/sys/fs/cgroup") / "cgroup.controllers").is_file():
        raise RuntimeError("G6_LIBVIRT_REFUSED: cgroup v2 unavailable")

    python = ASSETS / "venv/bin/python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise RuntimeError("G6_LIBVIRT_REFUSED: pinned G5 Python unavailable")
    hashes = {}
    for rel, expected in EXPECTED.items():
        path = ASSETS / rel
        if not path.is_file():
            raise RuntimeError(f"G6_LIBVIRT_REFUSED: pinned G5 asset missing: {rel}")
        hashes[rel] = digest(path)
        if hashes[rel] != expected:
            raise RuntimeError(f"G6_LIBVIRT_REFUSED: pinned G5 asset changed: {rel}")

    run_root = DATA_MOUNT / "runs"
    target = run_root / run_id
    if target.exists() or target.is_symlink() or (run_root.exists() and run_root.is_symlink()):
        raise RuntimeError("G6_LIBVIRT_REFUSED: output path already exists or is a symlink")
    if (Path("/sys/fs/cgroup") / f"moobg6-{run_id}").exists():
        raise RuntimeError("G6_LIBVIRT_REFUSED: cgroup path already exists")
    return kernel, python, hashes, target


def run_smoke(repo, run_id, commit, kernel, python, hashes, target):
    target.parent.mkdir(mode=0o700, exist_ok=True)
    target.mkdir(mode=0o700)
    build_log = target / "build.log"
    with build_log.open("x") as log:
        subprocess.run(["make", "-C", str(repo), "layer",
                        f"KDIR=/lib/modules/{kernel}/build"],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    module = target / "moobfs_layer.ko"
    with (repo / "layer/moobfs_layer.ko").open("rb") as source, module.open("xb") as dest:
        shutil.copyfileobj(source, dest)
    evidence = {"kind": "G6_LIBVIRT_SMOKE_ENVIRONMENT", "source_commit": commit,
                "kernel": kernel, "module_sha256": digest(module), "asset_sha256": hashes,
                "python_version": output(str(python), "--version")}
    with (target / "environment.json").open("x") as dest:
        json.dump(evidence, dest, indent=2)
        dest.write("\n")

    base = target
    args = [str(python), str(repo / "bench/client/g6_smoke.py"),
            "--ko", str(module), "--data", str(ASSETS / "data/longmemeval_s_cleaned.json"),
            "--model", str(ASSETS / "model"), "--python", str(python),
            "--lower", str(base / "lower"), "--plain", str(base / "plain"),
            "--mnt", str(base / "mnt"), "--cache-base", str(base / "cache"),
            "--bin", str(base / "bin"), "--work", str(base / "work"),
            "--out-dir", str(base / "run"),
            "--restore-lower", str(base / "restore-lower"),
            "--restore-plain", str(base / "restore-plain"),
            "--restore-cache", str(base / "restore-cache"),
            "--cgroup-mount", f"/sys/fs/cgroup/moobg6-{run_id}"]
    env = os.environ.copy()
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="2")
    with (target / "console.log").open("x") as log:
        subprocess.run(args, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    if not any(line.startswith("G6_SMOKE_EPISODE_COMPLETE")
               for line in (target / "console.log").read_text().splitlines()):
        raise RuntimeError("G6_LIBVIRT_REFUSED: smoke completion marker absent")
    print(f"G6_LIBVIRT_SMOKE_DONE {target} (exploratory, not a G6 gate result)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_id")
    ap.add_argument("source_commit")
    ap.add_argument("--execute", action="store_true",
                    help="explicitly build and run the non-gating mounted smoke")
    args = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_id):
        ap.error("invalid run ID")
    if not re.fullmatch(r"[0-9a-f]{40}", args.source_commit):
        ap.error("source commit must be a full 40-character SHA-1")
    repo = Path(__file__).resolve().parent.parent
    kernel, python, hashes, target = preflight(repo, args.run_id, args.source_commit)
    if args.execute:
        run_smoke(repo, args.run_id, args.source_commit, kernel, python, hashes, target)
    else:
        print(f"G6_LIBVIRT_PREFLIGHT_OK {kernel} {target} (read-only)")


if __name__ == "__main__":
    main()
