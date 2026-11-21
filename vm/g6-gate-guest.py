#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Guest half of vm/g6-gate-host.sh: the G6 gate preflight under virtme-ng (ADR-0044).

Runs as root inside the virtme-ng guest. It refuses unless the guest, the source, the
disposable disk and the pinned G5 assets are exactly as a gate run requires, and records
what it checked in OUT/preflight.json. It writes nothing else outside OUT and the
disposable disk, and it never loads the module.
"""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g6_guest_checks import (check_assets, check_python, check_source,  # noqa: E402
                             digest, output)

REFUSED = "G6_GATE_REFUSED"
DISK = Path("/dev/vda")
LABEL = "moobg6gate"
BASE = Path("/tmp/moobg6-gate")
CGROUP_ROOT = Path("/sys/fs/cgroup")


def refuse(reason):
    raise RuntimeError(f"{REFUSED}: {reason}")


def check_guest():
    if sys.platform != "linux" or os.geteuid() != 0:
        refuse("root in a Linux guest required")
    if subprocess.run(["systemd-detect-virt", "--vm", "--quiet"], check=False).returncode:
        refuse("dedicated VM required")
    kernel = output("uname", "-r")
    if not (Path("/lib/modules") / kernel / "build" / "Makefile").is_file():
        refuse("exact kernel headers missing")
    if not (CGROUP_ROOT / "cgroup.controllers").is_file():
        refuse("cgroup v2 unavailable")
    return kernel


def check_disk():
    """The run's own new image: the expected label, not mounted, empty but lost+found."""
    if not DISK.exists() or not stat.S_ISBLK(DISK.stat().st_mode):
        refuse("disposable disk missing")
    if output("blkid", "-s", "LABEL", "-o", "value", str(DISK)) != LABEL:
        refuse("disposable disk label mismatch")
    if subprocess.run(["findmnt", "-n", "--source", str(DISK)],
                      capture_output=True, check=False).returncode == 0:
        refuse("disposable disk already mounted")
    if BASE.exists() or BASE.is_symlink():
        refuse("disk mount path already exists")
    BASE.mkdir(mode=0o700)
    subprocess.run(["mount", "-t", "ext4", str(DISK), str(BASE)], check=True)
    try:
        entries = sorted(p.name for p in BASE.iterdir())
        if entries != ["lost+found"]:
            refuse("disposable disk is not new")
    except BaseException:
        subprocess.run(["umount", str(BASE)], check=False)
        raise
    return BASE


def preflight(repo, run_id, commit, out):
    if not out.is_dir() or out.is_symlink():
        refuse("run directory missing")
    module = out / "moobfs_layer.ko"
    if not module.is_file():
        refuse("built module missing")
    for name in ("run", "preflight.json"):
        if (out / name).exists() or (out / name).is_symlink():
            refuse(f"output path already exists: {name}")
    if (CGROUP_ROOT / f"moobg6-{run_id}").exists():
        refuse("cgroup path already exists")
    kernel = check_guest()
    check_source(repo, commit, REFUSED)
    python = check_python(REFUSED)
    hashes = check_assets(REFUSED)
    base = check_disk()
    evidence = {
        "kind": "G6_GATE_PREFLIGHT",
        "run_id": run_id,
        "source_commit": commit,
        "kernel": kernel,
        "module_sha256": digest(module),
        "asset_sha256": hashes,
        "python_version": output(str(python), "--version"),
        "disk": {"device": str(DISK), "label": LABEL, "mount": str(base)},
        "cpus": os.cpu_count(),
        "memory_kib": int(next(line.split()[1] for line in
                               Path("/proc/meminfo").read_text().splitlines()
                               if line.startswith("MemTotal:"))),
    }
    with (out / "preflight.json").open("x") as dest:
        json.dump(evidence, dest, indent=2, sort_keys=True)
        dest.write("\n")
    return evidence


def calibrate(repo, run_id, out):
    """Protocol section 15.3's charge calibration, on the run's own disk."""
    python = "/opt/g5-0197/venv/bin/python"
    cmd = [python, str(repo / "bench/client/g6_calibrate.py"),
           "--ko", str(out / "moobfs_layer.ko"), "--python", python,
           "--lower", str(BASE / "lower"), "--mnt", "/tmp/moobg6-cal-mnt",
           "--bin", str(BASE / "bin"), "--cgroup-mount", f"/tmp/moobg6-cg-{run_id}",
           "--out", str(out / "calibration.json")]
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    return subprocess.run(cmd, env=env, check=False).returncode


def gate_run(repo, run_id, out, trial):
    """One gate run (or a trial of the collector) on the run's own disk; results in OUT/run."""
    python = "/opt/g5-0197/venv/bin/python"
    cmd = [python, str(repo / "bench/client/g6_gate.py"),
           "--ko", str(out / "moobfs_layer.ko"),
           "--data", "/opt/g5-0197/data/longmemeval_s_cleaned.json",
           "--model", "/opt/g5-0197/model", "--python", python,
           "--lower", str(BASE / "lower"), "--plain", str(BASE / "plain"),
           "--mnt", "/tmp/moobg6-gate-mnt", "--cache-base", str(BASE / "cache"),
           "--bin", str(BASE / "bin"), "--work", str(BASE / "work"),
           "--out-dir", str(out / "run"), "--restore-lower", str(BASE / "restore-lower"),
           "--restore-plain", str(BASE / "restore-plain"),
           "--restore-cache", str(BASE / "restore-cache"),
           "--cgroup-mount", f"/tmp/moobg6-cg-{run_id}", "--memo-dir", str(BASE / "memo")]
    if trial:
        cmd.append("--trial")
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="2")
    return subprocess.run(cmd, env=env, check=False).returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_id")
    ap.add_argument("source_commit")
    ap.add_argument("out", type=Path, help="the run directory shared with the host")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--calibrate", action="store_true",
                      help="after the preflight, run the cgroup calibration on the new disk")
    mode.add_argument("--gate", action="store_true",
                      help="after the preflight, run one G6 gate run (bench/client/g6_gate.py)")
    mode.add_argument("--trial", action="store_true",
                      help="after the preflight, run the collector on six instances only")
    args = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_id):
        ap.error("invalid run ID")
    if not re.fullmatch(r"[0-9a-f]{40}", args.source_commit):
        ap.error("source commit must be a full 40-character SHA-1")
    repo = Path(__file__).resolve().parent.parent
    try:
        evidence = preflight(repo, args.run_id, args.source_commit, args.out)
        print(f"G6_GATE_PREFLIGHT_OK {evidence['kernel']} {evidence['module_sha256']}",
              flush=True)
        rc = 0
        if args.calibrate:
            rc = calibrate(repo, args.run_id, args.out)
        elif args.gate or args.trial:
            rc = gate_run(repo, args.run_id, args.out, trial=args.trial)
    except RuntimeError as err:
        print(err, file=sys.stderr)
        return 1
    finally:
        if subprocess.run(["mountpoint", "-q", str(BASE)], check=False).returncode == 0:
            subprocess.run(["umount", str(BASE)], check=False)
    return rc


if __name__ == "__main__":
    sys.exit(main())
