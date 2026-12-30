#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One helper of the ai-memory series' option C back end (aimemory_backends.AimMoob, journal
0398): started as root, it becomes UID with its groups (scenario.groups_of), then answers JSON
lines on stdin with moobfs.mcp's own tool code (moobfs.mcp.Memory, the class behind the MCP
server's query and read tools of ADR-0024), the root being ai-memory's workspace directory on
the mount and each domain one project's directory (domain_depth=2 over the wiki):

    {"do": "search", "space", "filter", "limit"} -> {"names": [...], "err": null|"EACCES"...}
    {"do": "get", "path"}                       -> {"err": null|"EACCES"|"ENOENT"}
    {"do": "oracle", "paths"}                   -> {"readable": [bool]}, asked of the lower

    aimemory_helper.py UID CONFIG_JSON      CONFIG: {"root", "lower", "projects": {space: dir}}

The MCP framing (JSON-RPC over stdio, the `mcp` SDK) is not exercised: the tool functions are
called in process. Linux only; imports happen before the identity switch.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as sc  # noqa: E402
from aimemory_backends import memory_of, page_of  # noqa: E402

try:
    from moobfs.mcp import Memory, ToolError  # noqa: E402
except ImportError as e:            # reported to the parent on the first request
    Memory, ToolError, IMPORT_ERROR = None, Exception, str(e)


def become(uid):
    gids = sc.groups_of(uid)
    os.setgroups(gids)
    os.setgid(gids[0])
    os.setuid(uid)
    if os.getuid() != uid or os.geteuid() != uid:
        raise SystemExit(f"could not become uid {uid}")


def error_name(err):
    t = str(err).lower()
    if "permission denied" in t:
        return "EACCES"
    if "no such" in t or "no domain" in t:
        return "ENOENT"
    return "EIO"


def terms(flt):
    """The scenario's filter as moobfs.mcp terms on the attributes the sidecar sets."""
    return [{"name": f"v.{k}", "op": "==", "value": v,
             "type": "string" if isinstance(v, str) else "double"}
            for k, v in sorted(flt.items())]


def lower_readable(lower, projects, path):
    space, page = page_of(path)
    try:
        with open(os.path.join(lower, projects[space], page), "rb") as f:
            f.read(1)
        return True
    except (OSError, KeyError):
        return False


def serve(cfg):
    mem = Memory(cfg["root"], read_only=True) if Memory else None
    projects = cfg["projects"]
    for line in sys.stdin:
        msg = json.loads(line)
        do = msg["do"]
        try:
            if do == "oracle":
                r = {"readable": [lower_readable(cfg["lower"], projects, p)
                                  for p in msg["paths"]]}
            elif mem is None:
                r = {"fatal": f"moobfs.mcp not importable: {IMPORT_ERROR}"}
            elif do == "search":
                space = msg["space"]
                res = mem.query(projects[space], terms(msg["filter"]), None, msg["limit"])
                names = [memory_of(space, m["path"]) for m in res["matches"]]
                r = {"names": [n for n in names if n], "err": None}
            elif do == "get":
                space, page = page_of(msg["path"])
                mem.read(projects[space], page)
                r = {"err": None}
            else:
                r = {"fatal": f"unknown request {do}"}
        except ToolError as e:
            r = {"err": error_name(e), "names": []}
        except OSError as e:
            r = {"err": "EIO", "names": [], "detail": str(e)[:200]}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


def main():
    uid, cfg = int(sys.argv[1]), json.loads(sys.argv[2])
    if uid:
        become(uid)
    serve(cfg)


if __name__ == "__main__":
    main()
