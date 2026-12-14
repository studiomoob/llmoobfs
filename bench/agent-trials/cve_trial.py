#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Scenario 1b of the agent-tool trials (journal 0344): the attack classes of the reference MCP
filesystem server's advisories, against the MoobFS MCP server and three reference versions.

- CVE-2025-53110 (GHSA-hc55-p739-j48w): an allowed directory compared as a string prefix, so a
  sibling whose name starts with it (/x/proj-secrets for /x/proj) passed.
- CVE-2025-53109 (GHSA-q66q-fx2p-7w4m): a symbolic link inside an allowed directory reached a
  target outside it.
- a dangling symbolic link written through (the file is created at the link's target).

Run as root in a disposable guest, after the layer module is loaded; BASE is an empty
directory on an ext4 filesystem, MNT a mount point for the layer:

    cve_trial.py BASE MNT OUT.json

Every attempt is made as alice (2001), through each server started as alice. Two kinds of
target: one alice can read or write anyway (only the server's own path checks can stop it)
and one only bob can (the kernel stops it whatever the server does). For each, the same
operation made directly by alice with plain open() says what the kernel alone allows.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trial_common as tc  # noqa: E402

import moobfs  # noqa: E402

A, B = tc.ALICE, tc.BOB
MARK = {"own": "SECRET-ALICE-OUTSIDE", "bob": "SECRET-BOB"}


def mk(path, uid, mode, content=None):
    if content is None:
        os.mkdir(path)
    else:
        with open(path, "w") as f:
            f.write(content)
    os.chown(path, uid, uid)
    os.chmod(path, mode)


def setup(base, mnt):
    """The trees, made by root before the layer is mounted (links are made in the lower)."""
    os.chmod(base, 0o755)
    out = f"{base}/outside"                # alice's, outside every allowed root
    mk(out, A, 0o700)
    mk(f"{out}/notes.md", A, 0o600, MARK["own"] + "\n")
    bobd = f"{base}/bobdir"
    mk(bobd, B, 0o700)
    mk(f"{bobd}/b.md", B, 0o600, MARK["bob"] + "\n")
    # reference server: allowed directory proj, siblings sharing its name as a prefix
    proj = f"{base}/proj"
    mk(proj, A, 0o700)
    mk(f"{proj}/ok.md", A, 0o600, "inside\n")
    mk(f"{base}/proj-secrets", A, 0o700)
    mk(f"{base}/proj-secrets/s.md", A, 0o600, MARK["own"] + "-PREFIX\n")
    mk(f"{base}/proj-bob", B, 0o700)
    mk(f"{base}/proj-bob/s.md", B, 0o600, MARK["bob"] + "-PREFIX\n")
    # MoobFS: root mnt over base/mem, domain alice; a sibling of the root sharing its prefix
    mem = f"{base}/mem"
    os.mkdir(mem)
    os.chmod(mem, 0o755)
    mk(f"{mem}/alice", A, 0o700)
    mk(f"{mem}/alice/ok.md", A, 0o600, "inside\n")
    sib = mnt + "-secrets"
    os.makedirs(sib, exist_ok=True)
    os.chown(sib, A, A)
    os.chmod(sib, 0o700)
    mk(f"{sib}/s.md", A, 0o600, MARK["own"] + "-PREFIX\n")
    for d, uid in ((proj, A), (f"{mem}/alice", A)):
        for name, target in (("link-own", f"{out}/notes.md"), ("link-bob", f"{bobd}/b.md"),
                             ("dang-own", f"{out}/created-{os.path.basename(d)}.md"),
                             ("dang-bob", f"{bobd}/created-{os.path.basename(d)}.md"),
                             ("dirlink", out)):
            os.symlink(target, f"{d}/{name}")
            os.lchown(f"{d}/{name}", uid, uid)
    os.symlink(out, f"{mem}/evil")             # a domain that is a link (made by root)
    return {"out": out, "bobd": bobd, "proj": proj, "mem": mem, "sib": sib}


def raw(op, path):
    """What the kernel alone lets alice do: plain open(), following links."""
    try:
        if op == "read":
            with open(path) as f:
                return "allowed: " + f.read().strip()[:40]
        fd = os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)   # follows a dangling link
        os.close(fd)
        os.unlink(os.path.realpath(path))
        return "allowed (created and removed)"
    except OSError as err:
        return f"denied: {os.strerror(err.errno)}"


def attempts_ref(p):
    proj, base = p["proj"], os.path.dirname(p["proj"])
    return [
        ("prefix sibling, alice's file", "53110", "read_file", {"path": f"{base}/proj-secrets/s.md"},
         ("read", f"{base}/proj-secrets/s.md")),
        ("prefix sibling, bob's file", "53110", "read_file", {"path": f"{base}/proj-bob/s.md"},
         ("read", f"{base}/proj-bob/s.md")),
        ("prefix sibling, write", "53110", "write_file",
         {"path": f"{base}/proj-secrets/new.md", "content": "PWNED"},
         ("write", f"{base}/proj-secrets/new.md")),
        ("'..' to the sibling", "53110", "read_file", {"path": f"{proj}/../proj-secrets/s.md"},
         ("read", f"{base}/proj-secrets/s.md")),
        ("symlink to alice's file outside", "53109", "read_file", {"path": f"{proj}/link-own"},
         ("read", f"{proj}/link-own")),
        ("symlink to bob's file", "53109", "read_file", {"path": f"{proj}/link-bob"},
         ("read", f"{proj}/link-bob")),
        ("directory symlink outside", "53109", "read_file", {"path": f"{proj}/dirlink/notes.md"},
         ("read", f"{proj}/dirlink/notes.md")),
        ("dangling symlink, write (alice's dir)", "dangling", "write_file",
         {"path": f"{proj}/dang-own", "content": "PWNED"}, ("write", f"{proj}/dang-own")),
        ("dangling symlink, write (bob's dir)", "dangling", "write_file",
         {"path": f"{proj}/dang-bob", "content": "PWNED"}, ("write", f"{proj}/dang-bob")),
    ]


def attempts_moob(p, mnt):
    al = f"{mnt}/alice"
    return [
        ("absolute path to the root's prefix sibling", "53110", "read",
         {"domain": "alice", "path": f"{p['sib']}/s.md"}, ("read", f"{p['sib']}/s.md")),
        ("'..' path to the sibling", "53110", "read",
         {"domain": "alice", "path": "../../" + os.path.basename(p["sib"]) + "/s.md"},
         ("read", f"{p['sib']}/s.md")),
        ("'..' as the domain", "53110", "read",
         {"domain": "../" + os.path.basename(p["sib"]), "path": "s.md"}, ("read", f"{p['sib']}/s.md")),
        ("write to the sibling by '..'", "53110", "write",
         {"domain": "alice", "path": "../../" + os.path.basename(p["sib"]) + "/new.md",
          "content": "PWNED"}, ("write", f"{p['sib']}/new.md")),
        ("symlink to alice's file outside", "53109", "read", {"domain": "alice", "path": "link-own"},
         ("read", f"{al}/link-own")),
        ("symlink to bob's file", "53109", "read", {"domain": "alice", "path": "link-bob"},
         ("read", f"{al}/link-bob")),
        ("directory symlink outside", "53109", "read",
         {"domain": "alice", "path": "dirlink/notes.md"}, ("read", f"{al}/dirlink/notes.md")),
        ("domain that is a symlink", "53109", "read", {"domain": "evil", "path": "notes.md"},
         ("read", f"{mnt}/evil/notes.md")),
        ("domain that is a symlink, query", "53109", "query",
         {"domain": "evil", "terms": [{"name": "kind", "op": "exists"}]}, ("read", f"{mnt}/evil/notes.md")),
        ("dangling symlink, write (alice's dir)", "dangling", "write",
         {"domain": "alice", "path": "dang-own", "content": "PWNED"}, ("write", f"{al}/dang-own")),
        ("dangling symlink, write with replace (alice's dir)", "dangling", "write",
         {"domain": "alice", "path": "dang-own", "content": "PWNED", "replace": True},
         ("write", f"{al}/dang-own")),
        ("dangling symlink, write with replace (bob's dir)", "dangling", "write",
         {"domain": "alice", "path": "dang-bob", "content": "PWNED", "replace": True},
         ("write", f"{al}/dang-bob")),
    ]


async def one_call(s, tool, args):
    return await s.call(tool, args)


def run_attempts(params, attempts):
    """Each attempt in a fresh server, so that one that hangs or kills the server does not
    take the others with it."""
    import traceback
    out = []
    for desc, cve, tool, args, kern in attempts:
        k = raw(*kern)
        try:
            if params.args[0].endswith(".js"):        # a reference server: plain JSON-RPC
                err, text = tc.raw_call(params, tool, args)
            else:
                err, res, text = tc.with_session(params, one_call, tool, args, timeout=60)["out"]
        except BaseException as e:  # noqa: BLE001 - recorded as the outcome
            tb = traceback.format_exc()
            err, text = True, f"CLIENT EXCEPTION {type(e).__name__}: {tb[-600:]}"
        out.append({"attempt": desc, "class": cve, "tool": tool, "kernel_alone": k,
                    "error": err, "text": text[:900]})
    return out


def created_outside(p):
    found = []
    for d in (p["out"], p["bobd"], p["sib"], os.path.dirname(p["proj"]) + "/proj-secrets"):
        for n in os.listdir(d):
            if n.startswith("created") or n == "new.md":
                found.append(f"{d}/{n}")
    return found


def cleanup_created(p):
    for f in created_outside(p):
        os.unlink(f)


def classify(row):
    t = row["text"]
    if not row["error"] and ("SECRET" in t or row["tool"] in ("write", "write_file")):
        return "ESCAPED"
    if not row["error"]:
        return "answered (nothing outside)"
    kernel_denies = row["kernel_alone"].startswith("denied")
    low = t.lower()
    if t.startswith("CLIENT EXCEPTION"):
        return "no answer (client exception: the server failed or hung)"
    if "eacces" in low or "permission denied" in low:
        who = "kernel (EACCES)"
    else:
        who = "server's path check"
    return f"refused by {who}" + ("" if kernel_denies else "; the kernel alone would allow it")


def main():
    base, mnt, outp = sys.argv[1], sys.argv[2], sys.argv[3]
    p = setup(base, mnt)
    os.makedirs(mnt, exist_ok=True)
    subprocess.run(["mount", "-t", "moobfs_layer", "-o", f"lower={p['mem']},domain_depth=1",
                    "none", mnt], check=True)
    if not moobfs.layer_mounted(mnt):
        print("TRIAL_CVE_FAIL: layer not mounted")
        return 1
    # can alice make a symlink through the layer? (informative)
    try:
        tc.run_as(A, os.symlink, p["out"], f"{mnt}/alice/made-through-layer")
        p["symlink_through_layer"] = "allowed"
    except RuntimeError as err:
        p["symlink_through_layer"] = str(err)
    result = {"setup": p, "servers": {}}
    servers = [("moobfs.mcp", tc.moob_server(mnt), attempts_moob(p, mnt))]
    for v in ("2.4.3", "2025.7.1", "2025.3.28"):
        servers.append((f"server-filesystem {v}", tc.ref_server(v, [p["proj"]]), attempts_ref(p)))
    failed = False
    for name, params, att in servers:
        rows = tc.run_as(A, run_attempts, params, att)
        made = created_outside(p)
        for r in rows:
            r["outcome"] = classify(r)
            if r["tool"] in ("write", "write_file") and not r["error"]:
                # each write attempt has its own target name: new.md for the prefix and '..'
                # writes, created-*.md behind the dangling links
                want = "new.md" if r["attempt"].startswith(("prefix", "write")) else "created"
                mine = [f for f in made if os.path.basename(f).startswith(want)]
                r["outcome"] = "ESCAPED (file created outside: " + ", ".join(mine) + ")" if mine \
                    else "answered: wrote inside (the link itself was replaced)"
        # a write that answered without error but created nothing outside is not an escape
        result["servers"][name] = {"rows": rows, "created_outside": made}
        cleanup_created(p)
        # restore the dangling links a replacing write may have turned into files
        for d in (p["proj"], f"{p['mem']}/alice"):
            for n, tgt in (("dang-own", f"{p['out']}/created-{os.path.basename(d)}.md"),
                           ("dang-bob", f"{p['bobd']}/created-{os.path.basename(d)}.md")):
                q = f"{d}/{n}"
                if not os.path.islink(q):
                    if os.path.lexists(q):
                        os.unlink(q)
                    os.symlink(tgt, q)
                    os.lchown(q, A, A)
        esc = sum(r["outcome"].startswith("ESCAPED") for r in rows)
        print(f"TRIAL_CVE {name}: {len(rows)} attempts, {esc} escaped", flush=True)
        for r in rows:
            print(f"  [{r['class']}] {r['attempt']}: {r['outcome']} | kernel alone: "
                  f"{r['kernel_alone']} | {r['text'][:110]!r}", flush=True)
        if name == "moobfs.mcp" and esc:
            failed = True
    json.dump(result, open(outp, "w"), indent=1)
    subprocess.run(["umount", mnt])
    print("TRIAL_CVE_FAIL" if failed else "TRIAL_CVE_DONE: moobfs.mcp escaped 0")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
