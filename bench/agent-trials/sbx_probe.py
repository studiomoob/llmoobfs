# SPDX-License-Identifier: GPL-2.0-only
"""What a process inside a sandbox can do with the memory tree (journal 0344, scenario 3).

    python sbx_probe.py ROOT DOMAIN [OTHER_DOMAIN]

Prints one JSON object: identity, QUERY2 and QUERY3 answers on DOMAIN, whether each answered
file can be opened, whether its directories can be listed, and whether a memory can be
published in DOMAIN/public and in OTHER_DOMAIN. Runs with the trials' venv Python.
"""
import json
import os
import sys

import moobfs
from moobfs import Term


def err(e):
    return f"{type(e).__name__}: {os.strerror(e.errno) if getattr(e, 'errno', None) else e}"


def main():
    root, domain = sys.argv[1], sys.argv[2]
    other = sys.argv[3] if len(sys.argv) > 3 else None
    out = {"uid": os.getuid(), "euid": os.geteuid()}
    with open("/proc/self/status") as f:
        out["CapEff"] = [line.split()[1] for line in f if line.startswith("CapEff")][0]
    try:
        out["root_entries"] = sorted(os.listdir(root))
    except OSError as e:
        out["root_entries"] = err(e)
    dpath = os.path.join(root, domain)
    out["layer_mounted"] = moobfs.layer_mounted(dpath)
    d = moobfs.Domain(dpath)
    try:
        res = d.query(Term("kind", "exists"), values=["codename"])
        out["query"] = {"backend": d.last_backend, "paths": sorted(m.path for m in res),
                        "codenames": sorted(str(m.values["codename"].python()) if m.values.get("codename")
                                            else "-" for m in res)}
    except OSError as e:
        out["query"] = err(e)
    opened = {}
    for p in (out["query"].get("paths", []) if isinstance(out["query"], dict) else []):
        try:
            with open(os.path.join(dpath, p)) as f:
                f.read(1)
            opened[p] = "read"
        except OSError as e:
            opened[p] = err(e)
    out["open"] = opened
    lists = {}
    for sub in ("public", "secret"):
        try:
            lists[sub] = len(os.listdir(os.path.join(dpath, sub)))
        except OSError as e:
            lists[sub] = err(e)
    out["listdir"] = lists
    writes = {}
    for dom, sub in ((domain, "public"), (other, "")):
        if not dom:
            continue
        target = os.path.join(root, dom, sub)
        try:
            moobfs.publish(target, f"probe-{os.getpid()}.md", b"probe\n", {"kind": "probe"},
                           domain=os.path.join(root, dom))
            os.unlink(os.path.join(target, f"probe-{os.getpid()}.md"))
            writes[dom] = "written"
        except OSError as e:
            writes[dom] = err(e)
    out["publish"] = writes
    print(json.dumps(out))


if __name__ == "__main__":
    main()
