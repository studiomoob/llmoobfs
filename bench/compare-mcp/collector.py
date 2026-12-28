# SPDX-License-Identifier: GPL-2.0-only
"""Resource samples (ADR-0061 section 4), once per period, in a forked process as root:
per process CPU (utime + stime from /proc/<pid>/stat, in clock ticks) and RSS and PSS
(/proc/<pid>/smaps_rollup, kB); the kernel's slab totals (/proc/meminfo); and, for moobfs,
the index's memory as GET_INFO reports it (used bytes and entries), when the library can
read it. CPU per answered query is computed by the judge from the first and last samples.
"""
import os
import time

from common import JsonLines, now_ns

MEMINFO = ("Slab", "SReclaimable", "SUnreclaim", "MemAvailable")


def proc_sample(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        out = {"utime": int(fields[11]), "stime": int(fields[12])}
    except OSError:
        return None
    try:
        with open(f"/proc/{pid}/smaps_rollup") as f:
            for line in f:
                k, _, v = line.partition(":")
                if k in ("Rss", "Pss"):
                    out[k.lower() + "_kb"] = int(v.split()[0])
    except OSError:
        pass
    return out


def meminfo():
    out = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, _, v = line.partition(":")
            if k in MEMINFO:
                out[k] = int(v.split()[0])
    return out


def run_collector(pids, out_path, period_s=1.0, mount=None, stop_fd=None):
    """Sample until stop_fd is readable (or closed). pids: {role: pid}."""
    import select
    get_info = None
    if mount:
        try:
            from moobfs import get_info
        except ImportError:
            get_info = None
    log = JsonLines(out_path)
    try:
        while True:
            rec = {"t": now_ns(), "mem": meminfo(), "procs": {}}
            for role, pid in pids.items():
                s = proc_sample(pid)
                if s:
                    rec["procs"][role] = s
            if get_info:
                try:
                    info = get_info(mount)
                    rec["moobfs"] = {k: v for k, v in info.items() if k.startswith(("index_", "domain",
                                                                               "fallback", "heterogeneous"))}
                except OSError as e:
                    rec["moobfs"] = {"err": e.errno}
            log.write(rec)
            if stop_fd is not None:
                r, _, _ = select.select([stop_fd], [], [], period_s)
                if r:
                    return
            else:
                time.sleep(period_s)
    finally:
        log.close()


CLK_TCK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
