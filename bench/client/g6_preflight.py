#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Non-destructive preflight for the dedicated-VM G6 smoke runner."""
import os
import subprocess
import sys


def require_vm():
    if sys.platform != "linux" or os.geteuid() != 0:
        raise SystemExit("G6_SMOKE_REFUSED: root in a Linux VM is required")
    vm = subprocess.run(["systemd-detect-virt", "--vm", "--quiet"], check=False)
    if vm.returncode:
        raise SystemExit("G6_SMOKE_REFUSED: dedicated VM required")


def safe_paths(args):
    require_vm()
    paths = (args.lower, args.plain, args.mnt, args.cache_base, args.bin,
             args.work, args.out_dir, args.restore_lower, args.restore_plain,
             args.restore_cache) + ((args.cgroup_mount,) if hasattr(args, "cgroup_mount") else ())
    real = [os.path.abspath(p) for p in paths]
    if len(set(real)) != len(real):
        raise SystemExit("G6_SMOKE_REFUSED: output paths must be distinct")
    for path in real:
        if os.path.lexists(path):
            raise SystemExit(f"G6_SMOKE_REFUSED: output path already exists: {path}")
        if not os.path.isdir(os.path.dirname(path)):
            raise SystemExit(f"G6_SMOKE_REFUSED: parent directory missing: {path}")
    for path in (args.ko, args.data, args.model, args.python):
        if not os.path.exists(path):
            raise SystemExit(f"G6_SMOKE_REFUSED: input missing: {path}")
    fs = subprocess.check_output(["findmnt", "-n", "-o", "FSTYPE", "--target",
                                  os.path.dirname(args.lower)], text=True).strip()
    if fs != "ext4":
        raise SystemExit(f"G6_SMOKE_REFUSED: lower parent must be ext4, got {fs}")
