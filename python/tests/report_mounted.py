#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""MOOB_QUERY2_F_REPORT through the library and the MCP server on a mounted layer (ADR-0063
feature 1, docs/spec-query-v2.md section 4.8).

Run as root on a dedicated test machine or VM, with moobfs_layer mounted at MNT with
domain_depth=1 (suite step pylib):

    python3 python/tests/report_mounted.py MNT

Makes a 0755 domain "report" owned by root through the mount, with homogeneous files of
kind=note, and checks, as uid 1001: Domain reports False while every file passes the rule; a
file of uid 1001 with mode 0600 (heterogeneous) makes it report True and stay out of the
kernel's answer, while unevaluated="walk" answers from the caller's walk with that file, in
query(), query(values=...) and batch(), and never with a 0640 file of another uid and group it
cannot read; unevaluated="ignore" says nothing; a Scope reports the same; the MCP server's
query says "unevaluated" with a note, and with --complete answers from the walk. Then the files
are made homogeneous again and every report is False. Last, the domain is closed to 0711: uid
1001 may search it but not list it, and a Scope on report/sub, and an MCP server with that
--scope, say None, not known (MOOB_QUERY2_OUT_UNREPORTED, review finding F2). Prints MOOBFS_REPORT_PYLIB_PASS, or
MOOBFS_REPORT_PYLIB_FAIL and the first difference.
"""
import os
import sys

if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import moobfs  # noqa: E402
import moobfs.mcp as srv  # noqa: E402   (the Memory class; the MCP SDK is not needed)
from moobfs import Term  # noqa: E402

USER, OTHER = 1001, 1002
NOTE = Term("kind", "==", "note")


def as_uid(uid, fn):
    """fn() run as uid (gid uid, no supplementary groups) in a child; its return value or the
    error, as text."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        try:
            os.setgroups([])
            os.setgid(uid)
            os.setuid(uid)
            msg = (fn() or "ok").encode()
        except BaseException as err:              # noqa: BLE001 - reported to the parent
            msg = f"error {type(err).__name__}: {err}".encode()
        os.write(w, msg[:4000])
        os._exit(0)
    os.close(w)
    out = os.read(r, 4096).decode()
    os.close(r)
    os.waitpid(pid, 0)
    return out


def paths(found):
    return sorted(m.path for m in found)


def checks(mnt, dom, hetero):
    """Run as uid USER: what each interface says while the domain holds the 0600 file and the
    unreadable 0640 one (hetero True)."""
    want = ["a", "b", "sub/c"]
    walked = sorted(want + ["mine"]) if hetero else want
    d = moobfs.Domain(dom, backend="kernel")
    got = paths(d.query(NOTE))
    if got != want or d.last_unevaluated is not hetero or d.last_backend != "kernel":
        return f"report: {got} unevaluated={d.last_unevaluated} backend={d.last_backend}"
    w = moobfs.Domain(dom, backend="kernel", unevaluated="walk")
    got = paths(w.query(NOTE))
    backend = "walk" if hetero else "kernel"
    if got != walked or w.last_backend != backend:
        return f"walk: {got} backend={w.last_backend}"
    vals = w.query(NOTE, values=["kind"])
    if sorted(v.path for v in vals) != walked or any(v.values["kind"].python() != "note"
                                                     for v in vals):
        return f"walk values: {vals}"
    a, b = w.batch([((NOTE,), None), ((Term("kind", "exists"),), None)])
    if paths(a) != walked or paths(b) != walked or w.last_backend != backend:
        return f"walk batch: {paths(a)} {paths(b)} backend={w.last_backend}"
    i = moobfs.Domain(dom, backend="kernel", unevaluated="ignore")
    if paths(i.query(NOTE)) != want or i.last_unevaluated is not None:
        return f"ignore: unevaluated={i.last_unevaluated}"
    with moobfs.Scope(os.path.join(dom, "sub")) as sc:
        got = paths(sc.query(NOTE))
        if got != ["c"] or sc.last_unevaluated is not hetero:
            return f"scope: {got} unevaluated={sc.last_unevaluated}"
    m = srv.Memory(mnt)
    out = m.query("report", [{"name": "kind", "op": "==", "value": "note"}])
    if out["unevaluated"] is not hetero or ("note" in out) is not hetero:
        return f"mcp: {out}"
    out = srv.Memory(mnt, complete=True).query("report",
                                               [{"name": "kind", "op": "==", "value": "note"}])
    if sorted(x["path"] for x in out["matches"]) != walked or out["backend"] != backend:
        return f"mcp --complete: {out}"
    return "ok"


def main(mnt):
    dom = os.path.join(mnt, "report")
    os.mkdir(dom, 0o755)
    os.mkdir(os.path.join(dom, "sub"), 0o755)
    for d, p in ((dom, "a"), (dom, "b"), (os.path.join(dom, "sub"), "c")):
        moobfs.publish(d, p, b"", {"kind": "note"})
    mine = moobfs.publish(dom, "mine", b"", {"kind": "note"})
    theirs = moobfs.publish(dom, "theirs", b"", {"kind": "note"})
    for p in (mine, theirs):
        os.chmod(p, 0o600)
    os.chown(mine, USER, USER)
    os.chown(theirs, OTHER, OTHER)
    os.chmod(theirs, 0o640)
    why = as_uid(USER, lambda: checks(mnt, dom, True))
    if why == "ok":
        # every file passes again: the other uid's goes, the caller's opens to 0644
        os.unlink(theirs)
        os.chmod(mine, 0o644)
        why = as_uid(USER, lambda: checks_open(mnt, dom))
    if why == "ok":
        os.chmod(dom, 0o711)
        why = as_uid(USER, lambda: checks_search_only(mnt, dom))
    if why != "ok":
        print(f"MOOBFS_REPORT_PYLIB_FAIL: {why}")
        return 1
    print("MOOBFS_REPORT_PYLIB_PASS: as uid 1001, Domain (report, walk, ignore; query, values, "
          "batch), Scope and the MCP server (report and --complete) said unevaluated while the "
          "domain held a file failing the rule and not after; the walk added the caller's 0600 "
          "file and never another uid's 0640 one; with the domain at 0711, Scope and the MCP "
          "server's --scope said None (unreported)")
    return 0


def checks_open(mnt, dom):
    """The homogeneous round, where mine (now 0644) is in every answer and nothing is
    reported."""
    want = ["a", "b", "mine", "sub/c"]
    for mode in ("report", "walk"):
        d = moobfs.Domain(dom, backend="kernel", unevaluated=mode)
        got = paths(d.query(NOTE))
        if got != want or d.last_unevaluated is not False or d.last_backend != "kernel":
            return f"{mode}: {got} unevaluated={d.last_unevaluated} backend={d.last_backend}"
    with moobfs.Scope(os.path.join(dom, "sub")) as sc:
        sc.query(NOTE)
        if sc.last_unevaluated is not False:
            return f"scope: unevaluated={sc.last_unevaluated}"
    out = srv.Memory(mnt).query("report", [{"name": "kind", "op": "==", "value": "note"}])
    if out["unevaluated"] is not False or "note" in out:
        return f"mcp: {out}"
    return "ok"


def checks_search_only(mnt, dom):
    """The domain at 0711: the caller may search it, not list it, so the kernel does not
    report it to a scoped request, and the library and the MCP server say None."""
    with moobfs.Scope(os.path.join(dom, "sub")) as sc:
        got = paths(sc.query(NOTE))
        if got != ["c"] or sc.last_unevaluated is not None:
            return f"scope 0711: {got} unevaluated={sc.last_unevaluated}"
    m = srv.Memory(mnt, scope="report/sub")
    try:
        out = m.query(None, [{"name": "kind", "op": "==", "value": "note"}])
    finally:
        m.close()
    if out["unevaluated"] is not None or "note" in out or \
            [x["path"] for x in out["matches"]] != ["c"]:
        return f"mcp --scope 0711: {out}"
    return "ok"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: report_mounted.py MNT")
    sys.exit(main(sys.argv[1]))
