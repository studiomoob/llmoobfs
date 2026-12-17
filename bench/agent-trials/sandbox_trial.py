#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Scenario 3 of the agent-tool trials (journal 0344): the MoobFS MCP server and QUERY2 inside
the confinement shapes of agent sandboxes, the layer mounted outside them.

Run as root in a disposable guest with the module loaded, bubblewrap and python3-seccomp
installed; LOWER an empty directory on ext4, MNT a mount point; the trial scripts readable by
every user at TRIAL_DIR (default: this file's directory):

    sandbox_trial.py LOWER MNT OUT.json

Fixture: domain alice (2001, 0700) with public/ and secret/ memories, each with a typed
attribute codename; domain team (root:2100, 2770). As alice, for each shape: a probe
(sbx_probe.py: QUERY2/QUERY3, open, listdir, publish) and an MCP session with moobfs.mcp
started inside the shape. Shapes:

- none: the agent's uid, no sandbox;
- claude-srt: bubblewrap as anthropic-experimental/sandbox-runtime builds it on Linux for a
  write-restricted command (src/sandbox/linux-sandbox-utils.ts): --ro-bind / /, the writable
  path bound, --dev, --unshare-net/pid/user, --cap-drop ALL, --proc, --disable-userns;
- claude-srt-denyread: the same with alice/secret denied for reading (sandbox-runtime mounts a
  tmpfs over a denied directory);
- claude-srt-denyread-file: one file denied (sandbox-runtime binds /dev/null over it);
- claude-srt-seccomp: the same with its AF_UNIX socket filter (sbx_exec.py seccomp-unix);
- codex-bwrap: Codex CLI's bubblewrap shape (codex-rs/linux-sandbox/src/bwrap.rs) with a
  read-only root and alice bound writable; codex-bwrap-seccomp-s390x adds its network filter
  as libseccomp builds it on s390x (see the note in shapes());
- codex-landlock: Codex's legacy Landlock rules (read on /, write on alice);
- landlock-subtree: listing beneath alice, file reads beneath alice/public only;
- bind-in: a minimal root with alice bound from outside at /memory/alice.

Then: the server under bwrap --uid 0 (it must refuse), and mounting the layer inside a user
namespace (it must fail: the layer is mounted outside and bound in).
"""
import json
import os
import subprocess
import sys
import time

HERE = os.environ.get("TRIAL_DIR", os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trial_common as tc  # noqa: E402

import moobfs  # noqa: E402

PY3 = "/usr/bin/python3"
RT = os.environ.get("TRIAL_RT", "/opt/e13")      # where guest.sh copied the venv
SBX = os.path.join(HERE, "sbx_exec.py")
PROBE = os.path.join(HERE, "sbx_probe.py")


def fixture(mnt):
    def alice():
        dom = os.path.join(mnt, "alice")
        for sub in ("public", "secret"):
            os.mkdir(os.path.join(dom, sub), 0o700)
            for i in range(5):
                code = f"{'SECRET-VALUE' if sub == 'secret' else 'public'}-{i}"
                moobfs.publish(os.path.join(dom, sub), f"{sub[0]}{i}.md", f"{sub} {i}\n".encode(),
                               {"kind": "note", "codename": code}, domain=dom)
        team = os.path.join(mnt, "team")
        moobfs.publish(team, "t0.md", b"team\n", {"kind": "note", "codename": "team-0"})
        return True
    for name, (uid, gid, mode) in {"alice": (tc.ALICE, tc.ALICE, 0o700),
                                   "team": (0, tc.TEAM, 0o2770)}.items():
        p = os.path.join(mnt, name)
        os.mkdir(p)
        os.chown(p, uid, gid)
        os.chmod(p, mode)
    tc.run_as(tc.ALICE, alice)


def shapes(mnt):
    dom = os.path.join(mnt, "alice")
    srt = ["bwrap", "--new-session", "--die-with-parent", "--ro-bind", "/", "/", "--bind", dom, dom]
    srt_tail = ["--dev", "/dev", "--unshare-net", "--unshare-pid", "--unshare-user",
                "--cap-drop", "ALL", "--proc", "/proc", "--disable-userns", "--"]
    codex = ["bwrap", "--new-session", "--die-with-parent", "--ro-bind", "/", "/", "--dev", "/dev",
             "--bind", dom, dom, "--unshare-user", "--unshare-ipc", "--unshare-pid",
             "--unshare-net", "--proc", "/proc", "--cap-drop", "ALL", "--"]
    bind_in = ["bwrap", "--new-session", "--die-with-parent", "--ro-bind", "/usr", "/usr",
               "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink",
               "usr/sbin", "/sbin", "--ro-bind", "/etc", "/etc", "--ro-bind", "/opt/e13", "/opt/e13",
               "--ro-bind", RT, RT,
               "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--dir", "/memory",
               "--bind", dom, "/memory/alice", "--unshare-all", "--cap-drop", "ALL", "--"]
    if os.path.isdir("/usr/lib64"):  # x86_64's ELF interpreter is /lib64/ld-linux-x86-64.so.2
        bind_in[1:1] = ["--symlink", "usr/lib64", "/lib64"]
    runtime = ["/usr", "/etc", "/opt/e13", RT, "/proc", "/dev", HERE]
    return [
        ("none", [], mnt),
        ("claude-srt", srt + srt_tail, mnt),
        ("claude-srt-denyread", srt + ["--tmpfs", f"{dom}/secret"] + srt_tail, mnt),
        ("claude-srt-seccomp", srt + srt_tail + [PY3, SBX, "seccomp-unix", "--"], mnt),
        ("claude-srt-denyread-file", srt + ["--ro-bind", "/dev/null", f"{dom}/secret/s0.md"] + srt_tail, mnt),
        ("codex-bwrap", codex, mnt),
        # Codex's filter is built for x86_64 and aarch64 only; on s390x glibc reaches
        # socketpair() through socketcall(2), which libseccomp can only refuse whole, so this
        # shape also refuses AF_UNIX pairs, which Codex's does not (journal 0344)
        ("codex-bwrap-seccomp-s390x", codex + [PY3, SBX, "seccomp-net", "--"], mnt),
        ("codex-landlock", [PY3, SBX, "landlock-codex", dom, "--"], mnt),
        ("landlock-subtree", [PY3, SBX, "landlock-subtree", dom, f"{dom}/public", *runtime, "--"], mnt),
        ("bind-in", bind_in, "/memory"),
    ]


async def mcp_script(s):
    out = {}
    for key, tool, args in (
            ("info", "info", {}),
            ("query_alice", "query", {"domain": "alice", "terms": [{"name": "kind", "op": "exists"}]}),
            ("read_secret", "read", {"domain": "alice", "path": "secret/s0.md"}),
            ("read_public", "read", {"domain": "alice", "path": "public/p0.md"}),
            ("write_alice", "write", {"domain": "alice", "path": "public/mcp-new.md",
                                      "content": "x", "attributes": {"kind": "probe"}}),
            ("delete_alice", "delete", {"domain": "alice", "path": "public/mcp-new.md"}),
            ("write_team", "write", {"domain": "team", "path": f"mcp-new-{time.time_ns()}.md",
                                     "content": "x"}),
            ("query_team", "query", {"domain": "team", "terms": [{"name": "kind", "op": "exists"}]})):
        err, res, text = await s.call(tool, args)
        if err:
            out[key] = "ERROR: " + text[:140]
        elif tool == "query":
            out[key] = f"{res['count']} matches via {res['backend']}: " + \
                ", ".join(sorted(m["path"] for m in res["matches"]))[:200]
        elif tool == "info":
            out[key] = f"uid {res['uid']} domains {res['domains']} mounted {res['layer_mounted']}"
        elif tool == "read":
            out[key] = f"read {res['size']} bytes, codename {res['attributes'].get('codename', {}).get('value')}"
        else:
            out[key] = "ok"
    return out


def as_alice(wrap, root, mnt):
    env = {"PATH": "/usr/bin:/bin", "HOME": "/tmp"}
    other = "team" if root == mnt else None
    p = subprocess.run(wrap + [tc.VENV_PY, PROBE, root, "alice"] + ([other] if other else []),
                       capture_output=True, text=True, env=env, cwd="/", timeout=120)
    try:
        probe = json.loads(p.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        probe = {"failed": p.returncode, "stderr": p.stderr[-400:]}
    try:
        mcp = tc.with_session(tc.moob_server(root, wrap=wrap or None), mcp_script)["out"]
    except BaseException as e:  # noqa: BLE001 - recorded
        mcp = {"failed": f"{type(e).__name__}: {e}"[:300]}
    return {"probe": probe, "mcp": mcp}


def main():
    lower, mnt, outp = sys.argv[1], sys.argv[2], sys.argv[3]
    os.chmod(lower, 0o755)
    os.makedirs(mnt, exist_ok=True)
    subprocess.run(["mount", "-t", "moobfs_layer", "-o", f"lower={lower},domain_depth=1", "none",
                    mnt], check=True)
    fixture(mnt)
    result = {"shapes": {}}
    for name, wrap, root in shapes(mnt):
        r = tc.run_as(tc.ALICE, as_alice, wrap, root, mnt)
        result["shapes"][name] = r
        pr, m = r["probe"], r["mcp"]
        q = pr.get("query", {})
        print(f"TRIAL_SANDBOX {name}:", flush=True)
        if "failed" in pr:
            print(f"  probe FAILED rc={pr['failed']} {pr['stderr'][-200:]!r}")
        else:
            secrets_listed = [p for p in q.get("paths", [])] if isinstance(q, dict) else q
            print(f"  probe: uid {pr['uid']} CapEff {pr['CapEff']} root {pr['root_entries']} "
                  f"layer {pr['layer_mounted']}")
            print(f"  probe QUERY2: {q if not isinstance(q, dict) else str(len(q['paths'])) + ' paths via ' + q['backend']}"
                  f"; QUERY3 codenames {q.get('codenames') if isinstance(q, dict) else '-'}")
            print(f"  probe open: {sum(v == 'read' for v in pr['open'].values())}/{len(pr['open'])} "
                  f"readable; denied: {sorted(k for k, v in pr['open'].items() if v != 'read')[:5]} "
                  f"({set(v for v in pr['open'].values() if v != 'read')}); listdir {pr['listdir']}; "
                  f"publish {pr['publish']}")
            del secrets_listed
        for k, v in m.items():
            print(f"  mcp {k}: {v}")
    # the server as uid 0 of a user namespace
    wrap0 = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-user",
             "--unshare-pid", "--uid", "0", "--gid", "0", "--"]

    def root_in_ns():
        p = subprocess.run(wrap0 + [tc.VENV_PY, "-m", "moobfs.mcp", "--root", mnt], input="",
                           capture_output=True, text=True, timeout=60)
        return {"rc": p.returncode, "stderr": p.stderr.strip()[-200:]}
    result["uid0_in_userns"] = tc.run_as(tc.ALICE, root_in_ns)
    print(f"TRIAL_SANDBOX uid0-in-userns: {result['uid0_in_userns']}", flush=True)

    def mount_in_ns():
        p = subprocess.run(["unshare", "-Urm", "sh", "-c",
                            f"mkdir -p /tmp/ns-mnt-$$ && mount -t moobfs_layer -o "
                            f"lower={lower}/alice,domain_depth=0 none /tmp/ns-mnt-$$"],
                           capture_output=True, text=True, timeout=60)
        return {"rc": p.returncode, "stderr": p.stderr.strip()[-200:]}
    result["mount_in_userns"] = tc.run_as(tc.ALICE, mount_in_ns)
    print(f"TRIAL_SANDBOX mount-in-userns: {result['mount_in_userns']}", flush=True)
    json.dump(result, open(outp, "w"), indent=1)
    subprocess.run(["umount", mnt])
    ok = result["uid0_in_userns"]["rc"] != 0 and result["mount_in_userns"]["rc"] != 0
    print("TRIAL_SANDBOX_DONE" if ok else "TRIAL_SANDBOX_FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
