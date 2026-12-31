#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One helper process of LettaBackend (letta_backends.py, ADR-0064 phase 2): started as root, it
becomes UID with its groups (scenario.groups_of) unless UID is 0, then answers JSON lines:

    {"do": "search", "space", "filter", "limit"} -> {"names": [...], "err": null|"EACCES"...}
    {"do": "get", "path"}                       -> {"err": ...}   open and read the file
    {"do": "letta.write", "path", "args"}       -> {"err": ...}   the whole file, in place, or
                                                   by rename when args["how"] is "rename"
    {"do": "letta.delete", "path"}              -> {"err": ...}
    {"do": "chmod"|"setfacl"|"setfacl-x", "path", "args"} -> {"err": ...}
    {"do": "oracle", "paths"}                   -> {"readable": [bool]}, asked of LOWER
    {"do": "setup", "mems"}                     -> root only: the spaces and the memories

    letta_helper.py UID KIND ROOT LOWER SERIES       KIND: plain or moobfs

A search on plain is Letta's way (letta_select.search_dir); on moobfs it is one QUERY2 on the
space's domain through moobfs.Domain(backend="kernel"), never a walk: a refusal is reported,
not answered another way. Linux only; imports happen before the identity switch.
"""
import errno
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import letta_backends as lb  # noqa: E402
import letta_select as ls  # noqa: E402
import scenario as sc  # noqa: E402

try:
    import moobfs  # noqa: E402
    from moobfs import Order, Term  # noqa: E402
except ImportError:                     # plain needs no module
    moobfs = None


def become(uid):
    gids = sc.groups_of(uid)
    os.setgroups(gids)
    os.setgid(gids[0])
    os.setuid(uid)
    if os.getuid() != uid or os.geteuid() != uid:
        raise SystemExit(f"could not become uid {uid}")


def code(e):
    return errno.errorcode.get(e.errno, str(e.errno)) if e.errno else type(e).__name__


def setup(root, series, mems):
    """Root only: each space's directories by scenario.layout, its index and core files owned
    as the space's directory, then every memory owned by its writer with the space's file mode."""
    for space in sc.SPACES:
        uid, gid, dmode, fmode = sc.layout(space, series)
        for d in (space, f"{space}/{lb.SUB}"):
            p = os.path.join(root, d)
            os.mkdir(p)
            os.chown(p, uid, gid)
            os.chmod(p, dmode)
        for rel, text in lb.index_files(space).items():
            write_file(root, f"{space}/{rel}", text, fmode, (uid, gid))
    for path, m in sorted(mems.items()):
        gid = sc.layout(m["space"], series)[1]
        write_file(root, path, lb.render(m["key"], m["value"]),
                   sc.layout(m["space"], series)[3], (m["owner"], gid))
    return len(mems)


def write_file(root, rel, text, mode, owner=None):
    """O_WRONLY|O_CREAT|O_TRUNC, as fs.writeFile does: in place, the mode used only on create."""
    fd = os.open(os.path.join(root, rel), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        os.write(fd, text.encode())
        if owner:
            os.fchown(fd, *owner)
            os.fchmod(fd, mode)
    finally:
        os.close(fd)


def readable(path):
    try:
        with open(path, "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def search(kind, root, msg):
    space, pre, limit = msg["space"], lb.prefix_of(msg["filter"]), msg["limit"]
    if kind == "plain":
        names, err = ls.search_dir(os.path.join(root, space), lb.SUB, pre, limit)
        return [f"{space}/{n}" for n in names], err
    d = moobfs.Domain(os.path.join(root, space), backend="kernel")
    terms = [Term("description", "prefix", pre)]
    # a limited search keeps Letta's order (newest first); a complete one needs none
    order = Order("t", "time", True) if limit < 1000 else None
    res = d.query(*terms, order=order)
    return [f"{space}/{m.path}" for m in res][:limit], None


def serve(uid, kind, root, lower, series):
    os.umask(0)
    for line in sys.stdin:
        msg = json.loads(line)
        do = msg["do"]
        r = {}
        try:
            if kind == "moobfs" and moobfs is None:
                r = {"fatal": "moobfs not importable (PYTHONPATH=python/src)"}
            elif do == "setup":
                r = {"n": setup(root, series, msg["mems"])}
            elif do == "search":
                names, err = search(kind, root, msg)
                r = {"names": names, "err": err}
            elif do == "get":
                with open(os.path.join(root, msg["path"]), "rb") as f:
                    f.read()
                r = {"err": None}
            elif do == "letta.write" and msg["args"].get("how") == "rename":
                lb.write_rename(root, msg["path"], msg["args"]["text"], msg["args"]["mode"])
            elif do == "letta.write":
                write_file(root, msg["path"], msg["args"]["text"], msg["args"]["mode"])
            elif do == "letta.delete":
                os.unlink(os.path.join(root, msg["path"]))
            elif do == "chmod":
                os.chmod(os.path.join(root, msg["path"]), msg["args"]["mode"])
            elif do in ("setfacl", "setfacl-x"):
                flag = "-m" if do == "setfacl" else "-x"
                subprocess.run(["setfacl", flag, msg["args"]["entry"],
                                os.path.join(root, msg["path"])], check=True,
                               capture_output=True)
            elif do == "oracle":
                r = {"readable": [readable(os.path.join(lower, p)) for p in msg["paths"]]}
            else:
                r = {"fatal": f"unknown request {do}"}
        except OSError as e:
            r = {"err": code(e), "names": []}
        except subprocess.CalledProcessError as e:
            r = {"err": "EPERM", "detail": e.stderr.decode(errors="replace")[:200]}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


def main():
    uid, kind, root, lower, series = (int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4],
                                      sys.argv[5])
    if uid:
        become(uid)
    serve(uid, kind, root, lower, series)


if __name__ == "__main__":
    main()
