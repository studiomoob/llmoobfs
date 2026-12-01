#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read one G6 workload's cgroup v2 peak without double counting.

The caller creates an exclusive non-root memory cgroup and starts the watcher
there before opening PeakWindow. Reset and read *the same memory.peak FD* around
the search interval: Linux 6.12's reset is scoped to the open file descriptor.
The file/cache/kernel breakdown is explanatory, not added to the peak.
"""
import os
from pathlib import Path
import subprocess

from g6_preflight import require_vm


def _uint(text, label):
    value = text.strip()
    if not value.isascii() or not value.isdecimal():
        raise ValueError(f"{label}: invalid unsigned counter")
    return int(value)


def memory_stat(path):
    """Read by key, since cgroup v2 does not promise a fixed field order."""
    out = {}
    for line in Path(path, "memory.stat").read_text().splitlines():
        parts = line.split()
        if len(parts) != 2 or parts[0] in out:
            raise ValueError("memory.stat: malformed or repeated field")
        out[parts[0]] = _uint(parts[1], f"memory.stat.{parts[0]}")
    missing = {"anon", "file", "kernel"} - out.keys()
    if missing:
        raise ValueError("memory.stat: missing " + ",".join(sorted(missing)))
    return {key: out[key] for key in ("anon", "file", "kernel")}


class PeakWindow:
    def __init__(self, cgroup):
        self.cgroup = Path(cgroup)
        self.fd = os.open(self.cgroup / "memory.peak", os.O_RDWR | os.O_CLOEXEC)
        self.started = False

    def reset(self):
        """Start a query window, preserving this FD for the later peak read."""
        if self.fd is None:
            raise RuntimeError("peak window closed")
        os.lseek(self.fd, 0, os.SEEK_SET)
        if os.write(self.fd, b"1") != 1:
            raise OSError("memory.peak reset was incomplete")
        self.started = True

    def sample(self):
        if self.fd is None or not self.started:
            raise RuntimeError("peak window was not reset")
        os.lseek(self.fd, 0, os.SEEK_SET)
        peak = _uint(os.read(self.fd, 64).decode("ascii"), "memory.peak")
        current = _uint((self.cgroup / "memory.current").read_text(), "memory.current")
        return {"peak_bytes": peak, "current_bytes": current,
                "stat_bytes": memory_stat(self.cgroup)}

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class CgroupTree:
    """Mount a private view of cgroup v2 inside the disposable VM.

    The caller must close every process in each leaf before leaving the
    context. Cleanup refuses a populated leaf; it never removes a tree by
    force or changes an existing cgroup.
    """

    def __init__(self, mountpoint):
        self.root = Path(mountpoint)
        self.leaves = []
        self.mounted = False

    def __enter__(self):
        require_vm()
        if self.root.exists() or not self.root.parent.is_dir():
            raise FileExistsError(f"cgroup mountpoint is not fresh: {self.root}")
        self.root.mkdir(mode=0o700)
        try:
            subprocess.run(["mount", "-t", "cgroup2", "none", str(self.root)], check=True)
            self.mounted = True
            controllers = (self.root / "cgroup.controllers").read_text().split()
            if "memory" not in controllers:
                raise RuntimeError("cgroup v2 memory controller unavailable")
            control = self.root / "cgroup.subtree_control"
            if "memory" not in control.read_text().split():
                control.write_text("+memory\n")
        except BaseException:
            self.close()
            raise
        return self

    def leaf(self, uid, kind):
        if not self.mounted or not isinstance(uid, int) or uid <= 0 or kind not in ("moob", "plain"):
            raise ValueError("invalid or unmounted G6 memory cgroup")
        path = self.root / f"u{uid}-{kind}"
        path.mkdir(mode=0o700)  # FileExistsError is intentional: never reuse a measurement.
        self.leaves.append(path)
        if not all((path / name).exists() for name in
                   ("memory.peak", "memory.current", "memory.stat", "cgroup.procs")):
            raise RuntimeError(f"cgroup measurement files missing: {path}")
        return str(path)

    def close(self):
        for path in reversed(self.leaves):
            path.rmdir()  # Populated cgroups stop cleanup and remain for inspection.
        self.leaves.clear()
        if self.mounted:
            subprocess.run(["umount", str(self.root)], check=True)
            self.mounted = False
        if self.root.exists():
            self.root.rmdir()

    def __exit__(self, *_):
        self.close()
