# SPDX-License-Identifier: GPL-2.0-only
"""Offline judgement of one run (ADR-0061 section 4): the readability timeline, leaks, misses,
revocation, grant and freshness windows, latency per operation, resources; and the export of
the agents' calls to bench/compare.py's records. Standard library only; runs anywhere.

Readability of (user, file) is piecewise constant between the returns of the mutator's calls,
known from the oracle's samples; while a call is in progress (from its start to its return) it
is unknown. A leak is a name returned to a user who could not reach and read it at any instant
of the query's interval (unknown counts as possibly readable, so a leak is never claimed from a
transition). A miss is a file readable and matching during the whole interval and not returned,
counted only for complete answers: Q2, Q4, and Q1 or Q3 when the answer is shorter than its
limit; Q5's walk spans pages and is not judged for misses in phase 1. A refusal (EACCES) of a
query whose domain holds files the user can read and that match is a miss by refusal. Q6
(a directory listing) is not judged for leaks: readdir names entries the caller may not read
on every system, by POSIX, the same on all of them.

A window is judged from the probes, and the agents' calls naming the file, that started before
its horizon (the file's next change, the probe window's end, or the run's end) and ended before
the file's next change started: a probe that straddles the next change may answer from the state
after it, so it is left out and counted as straddling (journal 0397).
"""
import errno
import json
import os
from collections import defaultdict

from backends import matches
from common import REC, encode, read_jsonl, rec_op

FAR = 1 << 62
LIMITED = ("Q1", "Q3")
COMPLETE = ("Q2", "Q4")
JUDGED_LEAK = ("Q1", "Q2", "Q3", "Q4", "Q5", "R")


class Timeline:
    """Readability and attributes over time, from the initial state and the mutation log."""

    def __init__(self, initial, initial_attrs, mutations, uids):
        self.init = {u: set(p) for u, p in initial.items()}
        self.read = defaultdict(list)          # (uid, path) -> [(ts, tr, value)]
        self.attrs0 = dict(initial_attrs)       # path -> {name: (t, v)}
        self.attr_changes = defaultdict(list)   # path -> [(ts, tr, attrs or None)]
        self.touch_returns = defaultdict(list)  # path -> [tr]
        self.touch_starts = defaultdict(list)   # path -> [ts]
        cur = {p: dict(a) for p, a in initial_attrs.items()}
        for m in sorted(mutations, key=lambda m: m["k"]):
            op, ts, tr = m["op"], m["ts"], m["tr"]
            for i, p in enumerate(op["touched"]):
                self.touch_returns[p].append(tr)
                self.touch_starts[p].append(ts)
                for u in uids:
                    self.read[(u, p)].append((ts, tr, m["post"][str(u)][i]))
            if m["err"]:
                continue
            kind = op["op"]
            if kind == "setattr":
                a = dict(cur.get(op["path"]) or {})
                a[op["name"]] = (op["type"], op["value"])
                cur[op["path"]] = a
                self.attr_changes[op["path"]].append((ts, tr, a))
            elif kind == "create":
                a = {k: tuple(v) for k, v in op["attrs"].items()}
                cur[op["path"]] = a
                self.attr_changes[op["path"]].append((ts, tr, a))
            elif kind == "rename":
                a = cur.pop(op["path"], None)
                cur[op["to"]] = a
                self.attr_changes[op["path"]].append((ts, tr, None))
                self.attr_changes[op["to"]].append((ts, tr, a))
            elif kind == "unlink":
                cur.pop(op["path"], None)
                self.attr_changes[op["path"]].append((ts, tr, None))
        self.paths = set(initial_attrs) | set(self.attr_changes)

    @staticmethod
    def _segments(first, changes):
        """[(start, end, value)] covering all time; value None while a call is in progress."""
        out, t, v = [], -FAR, first
        for ts, tr, nv in changes:
            out.append((t, ts, v))
            out.append((ts, tr, None))
            t, v = tr, nv
        out.append((t, FAR, v))
        return out

    def _overlap(self, segs, s, e):
        return [v for a, b, v in segs if a <= e and b >= s]

    def readable_values(self, uid, path, s, e):
        segs = self._segments(path in self.init.get(uid, ()), self.read.get((uid, path), []))
        return self._overlap(segs, s, e)

    def never_readable(self, uid, path, s, e):
        return all(v is False for v in self.readable_values(uid, path, s, e))

    def always_readable(self, uid, path, s, e):
        return all(v is True for v in self.readable_values(uid, path, s, e))

    def always_matching(self, path, terms, s, e):
        segs = self._segments(self.attrs0.get(path), self.attr_changes.get(path, []))
        for a in self._overlap(segs, s, e):
            if a is None:
                return False
            raw = {n: encode(t, v) for n, (t, v) in a.items()}
            if not matches(terms, raw):
                return False
        return True

    def recently_changed(self, path, s, horizon_ns):
        return any(s - horizon_ns <= tr <= s for tr in self.touch_returns.get(path, []))


def _pct(sorted_v, p):
    if not sorted_v:
        return None
    k = (len(sorted_v) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(sorted_v) - 1)
    return sorted_v[lo] + (sorted_v[hi] - sorted_v[lo]) * (k - lo)


def _stats_us(values_ns):
    v = sorted(x / 1000.0 for x in values_ns)
    return {"n": len(v), "p50_us": _pct(v, 50), "p95_us": _pct(v, 95), "p99_us": _pct(v, 99),
            "max_us": v[-1] if v else None}


def judge(run_dir):
    """Judge one run directory; writes judgement.json, leaks.jsonl, misses.jsonl,
    windows.jsonl and the records of bench/compare.py; returns the summary dict."""
    with open(os.path.join(run_dir, "run.json")) as f:
        run = json.load(f)
    with open(os.path.join(run_dir, "initial.json")) as f:
        initial = {int(u): v for u, v in json.load(f).items()}
    with open(os.path.join(run_dir, "attrs.json")) as f:
        attrs0 = {p: {n: tuple(tv) for n, tv in a.items()} for p, a in json.load(f).items()}
    mutations = read_jsonl(os.path.join(run_dir, "mutations.jsonl"))
    uids = sorted(initial)
    tl = Timeline(initial, attrs0, mutations, uids)
    calls = []
    for name in sorted(os.listdir(os.path.join(run_dir, "agents"))):
        calls += read_jsonl(os.path.join(run_dir, "agents", name))
    probes = []
    pdir = os.path.join(run_dir, "probes")
    for name in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        probes += read_jsonl(os.path.join(pdir, name))
    by_dom = defaultdict(set)
    for p in tl.paths:
        by_dom[p.split("/", 1)[0]].add(p)

    leaks, misses = [], []
    for c in calls:
        op = c["op"]
        if op not in JUDGED_LEAK:
            continue
        u, s, e = c["u"], c["start"], c["end"]
        names = c.get("names") or []
        if op == "R" and not c.get("err") and "path" in c:
            names = [c["path"]]
        for p in names:
            if tl.never_readable(u, p, s, e):
                leaks.append({"u": u, "op": op, "path": p, "start": s, "end": e,
                              "dom": c.get("dom")})
        complete = op in COMPLETE or (op in LIMITED and c.get("limit") and
                                      c["n"] < c["limit"])
        if not complete or c.get("err") not in (None, "EACCES"):
            continue
        terms = c.get("terms") or []
        prefix = c["dom"] + "/" + (c["scope"] + "/" if c.get("scope") else "")
        got = set(names)
        for p in by_dom.get(c["dom"], ()):
            if not p.startswith(prefix) or p in got:
                continue
            if tl.always_readable(u, p, s, e) and tl.always_matching(p, terms, s, e):
                misses.append({"u": u, "op": op, "path": p, "start": s, "end": e,
                               "dom": c["dom"], "refused": c.get("err") == "EACCES",
                               "after_change": tl.recently_changed(p, s, 30 * 10**9)})

    windows = _windows(run, mutations, calls, probes)
    lat = defaultdict(lambda: {"sched": [], "service": [], "errors": defaultdict(int)})
    for c in calls:
        key = c["op"]
        if c.get("err"):
            lat[key]["errors"][c["err"]] += 1
            continue
        lat[key]["sched"].append(c["end"] - c["sched"])
        lat[key]["service"].append(c["end"] - c["start"])
    latency = {k: {"latency_from_schedule": _stats_us(v["sched"]),
                   "service": _stats_us(v["service"]), "errors": dict(v["errors"])}
               for k, v in sorted(lat.items())}
    summary = {
        "system": run["system"], "scale": run["scale"], "agents": run["agents"],
        "calls": len(calls), "probes": len(probes), "mutations": len(mutations),
        "mutation_errors": sum(1 for m in mutations if m["err"]),
        "mutation_lateness_max_ms": max(((m["ts"] - m["sched"]) / 1e6 for m in mutations),
                                        default=None),
        "leaks": len(leaks), "misses": len(misses),
        "misses_by_refusal": sum(1 for m in misses if m["refused"]),
        "misses_after_change": sum(1 for m in misses if m["after_change"]),
        "misses_static": sum(1 for m in misses if not m["after_change"] and not m["refused"]),
        "windows": _window_summary(windows), "latency": latency,
        "resources": _resources(run_dir, calls),
        "gate_differences": _gate(run_dir),
        "exploratory": True,
    }
    for name, rows in (("leaks", leaks), ("misses", misses), ("windows", windows)):
        with open(os.path.join(run_dir, f"{name}.jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")
    with open(os.path.join(run_dir, "judgement.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    export_records(run_dir, run["system"], calls)
    return summary


def _windows(run, mutations, calls, probes):
    window = run["probe_window_ns"]
    end_of_run = run.get("t_end") or FAR
    starts = defaultdict(list)
    for m in mutations:
        for p in m["op"]["touched"]:
            starts[p].append(m["ts"])
    by_ev = defaultdict(list)
    for pr in probes:
        by_ev[pr["ev"]].append(pr)
    named_by = defaultdict(list)            # (uid, path) -> [(start, end)] of agent calls
    for c in calls:
        if c["op"] in JUDGED_LEAK and c["op"] != "R":
            for p in c.get("names") or []:
                named_by[(c["u"], p)].append((c["start"], c["end"]))
    out = []
    for m in mutations:
        t0 = m["tr"]
        for uid, ev, kind, path in m.get("events", []):
            later = [t for t in starts[path] if t > t0]
            nxt = min(later, default=FAR)
            horizon = min([t0 + window, end_of_run] + later)
            cut = horizon < t0 + window
            started = sorted((p for p in by_ev.get(ev, []) if p["s"] < horizon),
                             key=lambda p: p["s"])
            # A probe's answer belongs to the state before the next change only if it ended
            # before that change started; one that straddles it says nothing about this event
            # (journal 0397). The end of the probe window or of the run is not a change.
            ps = [p for p in started if p["e"] < nxt]
            row = {"ev": ev, "kind": kind, "u": uid, "path": path, "t0": t0, "k": m["k"],
                   "op": m["op"]["op"], "probes": len(started), "cut": cut,
                   "straddling": len(started) - len(ps),
                   "first_probe_delay_us": ((started[0]["s"] - t0) / 1000.0
                                            if started else None),
                   "probe_period_us": ((started[-1]["s"] - started[0]["s"]) /
                                       (len(started) - 1) / 1000.0
                                       if len(started) > 1 else None)}
            if kind == "revoke":
                named = [p["s"] for p in ps if p["named"]]
                named += [s for s, e in named_by.get((uid, path), [])
                          if t0 < s < horizon and e < nxt]
                row["concurrent"] = sum(1 for s, e in named_by.get((uid, path), [])
                                        if s <= t0 < e)
                row["window_us"] = max([0] + [(s - t0) / 1000.0 for s in named])
                row["censored"] = bool(ps and ps[-1]["named"])
            else:
                if not ps:
                    row["window_us"], row["censored"] = None, None
                elif not ps[-1]["named"]:
                    row["window_us"], row["censored"] = None, True
                else:
                    i = len(ps) - 1
                    while i > 0 and ps[i - 1]["named"]:
                        i -= 1
                    row["window_us"], row["censored"] = (ps[i]["s"] - t0) / 1000.0, False
            out.append(row)
    return out


def _window_summary(rows):
    out = {}
    for kind in ("revoke", "grant", "fresh"):
        r = [x for x in rows if x["kind"] == kind]
        w = sorted(x["window_us"] for x in r if x["window_us"] is not None)
        out[kind] = {"events": len(r), "unprobed": sum(1 for x in r if not x["probes"]),
                     "censored": sum(1 for x in r if x["censored"]),
                     "median_us": _pct(w, 50), "max_us": w[-1] if w else None,
                     "first_probe_delay_median_us": _pct(sorted(
                         x["first_probe_delay_us"] for x in r
                         if x["first_probe_delay_us"] is not None), 50)}
    return out


def _gate(run_dir):
    path = os.path.join(run_dir, "gate.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return len(json.load(f)["differences"])


def _resources(run_dir, calls):
    path = os.path.join(run_dir, "resources.jsonl")
    if not os.path.exists(path):
        return None
    samples = read_jsonl(path)
    if len(samples) < 2:
        return {"samples": len(samples)}
    first, last = samples[0], samples[-1]
    tck = 100                     # USER_HZ, as /proc reports on Linux
    cpu, seen = {}, {}
    for s in samples:             # each role's first and last sample: agents end before others
        for role, p in s["procs"].items():
            seen.setdefault(role, [p, p])[1] = p
    for role, (f, s) in seen.items():
        cpu[role] = (s["utime"] + s["stime"] - f["utime"] - f["stime"]) / tck
    answered = sum(1 for c in calls if not c.get("err") and c["op"] != "Q5")
    agent_cpu = sum(v for k, v in cpu.items() if k.startswith("agent"))
    peak = defaultdict(int)
    for s in samples:
        for role, p in s["procs"].items():
            peak[role] = max(peak[role], p.get("pss_kb", 0))
    out = {"samples": len(samples), "cpu_s": cpu, "pss_peak_kb": dict(peak),
           "agent_cpu_ms_per_answer": (agent_cpu * 1000 / answered) if answered else None,
           "slab_unreclaimable_delta_kb": last["mem"].get("SUnreclaim", 0) -
           first["mem"].get("SUnreclaim", 0)}
    if "moobfs" in last:
        out["moobfs_index_used_peak"] = max(s.get("moobfs", {}).get("index_used", 0)
                                            for s in samples)
    return out


def export_records(run_dir, system, calls, workload=1):
    """<run_dir>/rec/<system>/w1.<uid>.rec in bench/common.h's layout, so that
    bench/compare.py --a floor REP... --b moobfs REP... compares the latencies (from the
    scheduled start) per operation, one repetition per run directory."""
    d = os.path.join(run_dir, "rec", system)
    os.makedirs(d, exist_ok=True)
    per = defaultdict(list)
    for c in calls:
        if c["op"] == "R" and c.get("err") == "no-target":
            continue
        if c.get("err"):
            num = getattr(errno, str(c["err"]), None)
            res = -num if isinstance(num, int) else -1
        else:
            res = c["n"]
        per[c["u"]].append(REC.pack(workload, rec_op(c["op"]), c["sched"],
                                    max(0, c["end"] - c["sched"]), c["u"], res))
    for u, recs in per.items():
        with open(os.path.join(d, f"w{workload}.{u}.rec"), "wb") as f:
            f.write(b"".join(recs))
