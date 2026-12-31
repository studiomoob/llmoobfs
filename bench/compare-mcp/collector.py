# SPDX-License-Identifier: GPL-2.0-only
"""Resource samples (ADR-0061 section 4), once per period, in a forked process as root:
per process CPU (utime + stime from /proc/<pid>/stat, in clock ticks) and RSS and PSS
(/proc/<pid>/smaps_rollup, kB); the kernel's slab totals (/proc/meminfo); and, for moobfs,
the index's memory as GET_INFO reports it (used bytes and entries), when the library can
read it. CPU per answered query is computed by the judge from the first and last samples.
A role named daemon-* (the SQL back ends' daemons, journal 0388) is sampled with its descendants:
utime and stime are then the sums, over the process and every live descendant, of their own
and their reaped children's times (the broker's per-connection children), RSS and PSS the sums.
Since journal 0412 every role is sampled that way, so the processes an agent or prober starts
are counted with it (ai-memory's MCP servers over stdio, the Letta prober's search and
freshness processes); a descendant that is itself a tracked role, or the collector, is left
out of the others' sums, so nothing is counted twice. The role "mutator" is the driver's own
process, whose children are the load's, so it is sampled alone, as before. When the first read of
the index's counters fails and none has succeeded (no layer at --mount: letta-plain), the error
is recorded once and the counters are not asked for again.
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


def _stat_fields(pid):
    with open(f"/proc/{pid}/stat") as f:
        return f.read().rsplit(")", 1)[1].split()


def children_map():
    """{parent pid: [child pids]} of every live process, read once per sample."""
    kids = {}
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                kids.setdefault(int(_stat_fields(name)[1]), []).append(int(name))
            except (OSError, IndexError, ValueError):
                continue
    return kids


def tree_sample(pid, kids=None, skip=()):
    """proc_sample of pid and all its live descendants, summed (module docstring); a
    descendant in skip, and its own descendants, are left out."""
    if kids is None:
        kids = children_map()
    out = {"utime": 0, "stime": 0, "rss_kb": 0, "pss_kb": 0, "procs": 0}
    stack, found = [pid], False
    while stack:
        p = stack.pop()
        try:
            fields = _stat_fields(p)
        except OSError:
            continue
        found = True
        out["procs"] += 1
        out["utime"] += int(fields[11]) + int(fields[13])
        out["stime"] += int(fields[12]) + int(fields[14])
        s = proc_sample(p) or {}
        out["rss_kb"] += s.get("rss_kb", 0)
        out["pss_kb"] += s.get("pss_kb", 0)
        stack.extend(c for c in kids.get(p, ()) if c not in skip)
    return out if found else None


def sample_roles(pids, kids=None):
    """{role: tree_sample} for every role still alive; each role's tree stops at the other
    roles' processes."""
    if kids is None:
        kids = children_map()
    tracked = set(pids.values()) | {os.getpid()}
    out = {}
    for role, pid in pids.items():
        if role == "mutator":
            s = proc_sample(pid)
        else:
            s = tree_sample(pid, kids, tracked - {pid})
        if s:
            out[role] = s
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
    counters_read = False
    try:
        while True:
            rec = {"t": now_ns(), "mem": meminfo(), "procs": sample_roles(pids)}
            if get_info:
                try:
                    info = get_info(mount)
                    keep = ("index_", "domain", "fallback", "heterogeneous")
                    rec["moobfs"] = {k: v for k, v in info.items() if k.startswith(keep)}
                    counters_read = True
                except OSError as e:
                    rec["moobfs"] = {"err": e.errno}
                    if not counters_read:          # no layer there: say so once
                        rec["moobfs"]["counters"] = "not read again: no layer at the mount"
                        get_info = None
            log.write(rec)
            if stop_fd is not None:
                r, _, _ = select.select([stop_fd], [], [], period_s)
                if r:
                    return
            else:
                time.sleep(period_s)
    finally:
        log.close()
