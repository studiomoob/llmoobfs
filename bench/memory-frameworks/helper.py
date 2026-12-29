#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One helper process of MoobBackend (lg_backends.py): started as root, it becomes UID with its
groups (scenario.groups_of) unless UID is 0, then answers JSON lines on stdin:

    {"do": "search", "space", "filter", "limit"} -> {"names": [...], "err": null|"EACCES"...}
    {"do": "get", "path"}                       -> {"err": null|"EACCES"|"ENOENT"}
    {"do": "store.put", "path", "args"}         -> {"err": ...}  (args: value, or merge)
    {"do": "store.delete", "path"}              -> {"err": ...}
    {"do": "chmod"|"setfacl"|"setfacl-x", "path", "args"} -> {"err": ...}
    {"do": "oracle", "paths"}                   -> {"readable": [bool]}, asked of the lower
    {"do": "setup", "mems"}                     -> root only: the spaces and the memories

    helper.py UID ROOT LOWER SERIES

The store calls go through moobfs.langgraph.MoobStore on ROOT (the mount); the oracle opens and
reads each file on LOWER as UID, as ADR-0061's oracle asks the lower kernel. Linux only; imports
happen before the identity switch, since the test users cannot read the checkout.
"""
import errno
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as sc  # noqa: E402

try:
    from moobfs.langgraph import MoobStore  # noqa: E402
except ImportError as e:            # reported to the parent on the first request
    MoobStore, IMPORT_ERROR = None, str(e)


def become(uid):
    gids = sc.groups_of(uid)
    os.setgroups(gids)
    os.setgid(gids[0])
    os.setuid(uid)
    if os.getuid() != uid or os.geteuid() != uid:
        raise SystemExit(f"could not become uid {uid}")


def ns_key(path):
    space, rest = path.split("/", 1)
    return (space,), rest[:-len(".json")]


def code(e):
    return errno.errorcode.get(e.errno, str(e.errno))


def setup(root, series, mems):
    """Root only: the space directories by sc.layout, then every memory published through the
    store and given its owner, group and mode."""
    store = MoobStore(root, domain_depth=1)
    for space in sc.SPACES:
        uid, gid, dmode, _ = sc.layout(space, series)
        d = os.path.join(root, space)
        os.mkdir(d)
        os.chown(d, uid, gid)
        os.chmod(d, dmode)
    for path, m in sorted(mems.items()):
        ns, key = ns_key(path)
        store.put(ns, key, m["value"])
        uid, gid, _, fmode = sc.layout(m["space"], series)
        f = os.path.join(root, path)
        os.chown(f, m["owner"], gid)
        os.chmod(f, fmode)
    return len(mems)


def lower_readable(lower, rel):
    try:
        with open(os.path.join(lower, rel), "rb") as f:
            f.read(1)
        os.getxattr(os.path.join(lower, rel), "user.moob.lg.updated")
        return True
    except OSError:
        return False


def serve(uid, root, lower, series):
    store = MoobStore(root, domain_depth=1) if MoobStore else None
    for line in sys.stdin:
        msg = json.loads(line)
        do = msg["do"]
        r = {}
        try:
            if store is None:
                r = {"fatal": f"moobfs.langgraph not importable: {IMPORT_ERROR}"}
            elif do == "setup":
                r = {"n": setup(root, series, msg["mems"])}
            elif do == "search":
                items = store.search((msg["space"],), filter=msg["filter"], limit=msg["limit"])
                r = {"names": [sc.path_of(i.namespace[0], i.key) for i in items], "err": None}
            elif do == "get":
                ns, key = ns_key(msg["path"])
                r = {"err": None if store.get(ns, key) is not None else "ENOENT"}
            elif do == "store.put":
                ns, key = ns_key(msg["path"])
                value = msg["args"].get("value")
                if "merge" in msg["args"]:
                    value = dict(store.get(ns, key).value, **msg["args"]["merge"])
                store.put(ns, key, value)
            elif do == "store.delete":
                ns, key = ns_key(msg["path"])
                store.delete(ns, key)
            elif do == "chmod":
                os.chmod(os.path.join(root, msg["path"]), msg["args"]["mode"])
            elif do in ("setfacl", "setfacl-x"):
                flag = "-m" if do == "setfacl" else "-x"
                subprocess.run(["setfacl", flag, msg["args"]["entry"],
                                os.path.join(root, msg["path"])], check=True,
                               capture_output=True)
            elif do == "oracle":
                r = {"readable": [lower_readable(lower, p) for p in msg["paths"]]}
            else:
                r = {"fatal": f"unknown request {do}"}
        except OSError as e:
            r = {"err": code(e), "names": []}
        except subprocess.CalledProcessError as e:
            r = {"err": "EPERM", "detail": e.stderr.decode(errors="replace")[:200]}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


def main():
    uid, root, lower, series = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    if uid:
        become(uid)
    serve(uid, root, lower, series)


if __name__ == "__main__":
    main()
