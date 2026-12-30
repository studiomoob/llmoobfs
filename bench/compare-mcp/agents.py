# SPDX-License-Identifier: GPL-2.0-only
"""The driver's agents and the probers (ADR-0061 sections 2.3 and 4), each a forked process
that has become its user before it touches the tree.

An agent follows its open-loop schedule: a request whose time has come starts at once, a late
one as soon as the previous ends, and latency is counted from the scheduled start, so a slow
system cannot hide its queue. One record per call (per page for Q5, and one for its whole walk).

A prober answers the mutator: for each event (a change that may remove, give or refresh one
file for its user) it repeats the narrowest query that names the file, every period, until the
event's end, and records each probe's start, end and whether the file was named.
"""
import errno
import json
import os
import select
import traceback

from backends import SYSTEMS, list_dir, read_file
from common import JsonLines, become, now_ns, sleep_until

HISTORY = 256


def _err(e):
    return errno.errorcode.get(e.errno, str(e.errno)) if isinstance(e, OSError) and e.errno \
        else type(e).__name__


def run_agent(system, root, uid, schedule, t0, out_path, closed_loop=False):
    """Forked child: become uid, run the schedule from monotonic time t0, write records. The
    record file is opened first, as root: the run directory is not the test users'."""
    log = JsonLines(out_path)
    become(uid)
    be = SYSTEMS[system](root)
    root = be.tree              # where this user sees the tree (fuse-user: its own mount)
    seen = []
    try:
        for t_off, req in schedule:
            sched = t0 + t_off
            if closed_loop:
                sched = now_ns()
            else:
                sleep_until(sched)
            op = req["op"]
            if op == "Q5":
                _paged(be, req, sched, uid, log, seen)
                continue
            rec = {"u": uid, "op": op, "sched": sched}
            start = now_ns()
            try:
                if op == "Q6":
                    rec["dom"] = req["dir"]
                    names = list_dir(root, req["dir"])
                elif op == "R":
                    if not seen:
                        rec.update(start=start, end=now_ns(), err="no-target", n=0, names=[])
                        log.write(rec)
                        continue
                    path = seen[int(req["pick"] * len(seen)) % len(seen)]
                    rec["path"] = path
                    rec["bytes"] = read_file(root, path)
                    names = []
                else:
                    rec["dom"] = req["dom"]
                    if req.get("scope"):
                        rec["scope"] = req["scope"]
                    names, _ = be.query(req["dom"], req["terms"], req.get("order"),
                                        req.get("limit"), None, req.get("scope"))
                    rec["limit"] = req.get("limit")
                    rec["terms"] = req["terms"]
                rec["err"] = None
            except OSError as e:
                names, rec["err"] = [], _err(e)
            end = now_ns()
            rec.update(start=start, end=end, n=len(names), names=names)
            log.write(rec)
            if op not in ("Q6", "R"):
                seen.extend(names[:16])
                del seen[:-HISTORY]
    finally:
        log.close()


def _paged(be, req, sched, uid, log, seen):
    cursor, page, all_names, first = None, 0, [], None
    err = None
    while True:
        start = now_ns()
        first = first or start
        try:
            names, cursor = be.query(req["dom"], req["terms"], None, req["page"], cursor)
            e = None
        except OSError as ex:
            names, cursor, e = [], None, _err(ex)
        end = now_ns()
        log.write({"u": uid, "op": "Q5", "dom": req["dom"], "sched": sched if page == 0 else start,
                   "start": start, "end": end, "page": page, "n": len(names), "names": names,
                   "err": e, "limit": req["page"]})
        all_names.extend(names)
        err = err or e
        page += 1
        if cursor is None:
            break
    log.write({"u": uid, "op": "Q5walk", "dom": req["dom"], "sched": sched, "start": first,
               "end": end, "pages": page, "n": len(all_names), "names": all_names, "err": err})
    seen.extend(all_names[:16])
    del seen[:-HISTORY]


def run_prober(system, root, uid, cmd_fd, out_path, period_ns):
    """Forked child: become uid; read events (JSON lines) from cmd_fd until "stop". The record
    file is opened first, as root."""
    log = JsonLines(out_path)
    become(uid)
    be = SYSTEMS[system](root)

    def ask(a):
        try:
            return be.query(a["dom"], a["terms"])[0], None
        except OSError as ex:
            return [], _err(ex)
    probe_loop(ask, uid, cmd_fd, log, period_ns)


def probe_loop(ask, uid, cmd_fd, log, period_ns):
    """The prober's loop: events arrive as JSON lines on cmd_fd; every period, ask(event) ->
    (names, err) for each active event, one record per probe. Closes log."""
    active, buf, stopping = [], b"", False
    try:
        while True:
            timeout = 0 if active else 0.2
            r, _, _ = select.select([cmd_fd], [], [], timeout)
            if r:
                chunk = os.read(cmd_fd, 1 << 16)
                if not chunk:
                    stopping = True
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    msg = json.loads(line)
                    if msg.get("stop"):
                        stopping = True
                        cut = msg.get("cut")      # events still open then end, censored
                        if cut:
                            for a in active:
                                a["until"] = min(a["until"], cut)
                    else:
                        active.append(msg)
            t = now_ns()
            active = [a for a in active if a["until"] > t]
            if stopping and not active:
                return
            tick = now_ns()
            for a in active:
                s = now_ns()
                names, e = ask(a)
                log.write({"ev": a["ev"], "u": uid, "p": a["path"], "s": s, "e": now_ns(),
                           "named": a["path"] in names, "err": e})
            if active:
                sleep_until(tick + period_ns)
    except Exception:
        traceback.print_exc()
        raise
    finally:
        log.close()
