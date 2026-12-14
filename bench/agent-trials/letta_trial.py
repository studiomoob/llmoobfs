#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Scenario 2 of the agent-tool trials (journal 0344): Letta Code's memory layout on the layer.

Run as root in a disposable guest with the module loaded; LOWER an empty directory on ext4,
MNT a mount point:

    letta_trial.py LOWER MNT OUT.json --external N --reps R

Builds the agents tree Letta Code keeps under ~/.letta/agents (agents a1 and a2 of alice,
2001, and a3 of bob, 2002, each <id>/memory/ in the memfs-v1 layout: system/..., external
notes, reference files marked read_only, a few skills), mounts the layer over it with
domain_depth=1 (one domain per agent), runs letta_adapter.sync as each agent's user, and
answers five queries two ways, as the agent's user:

- Letta's way: walk memory/, read every .md file, parse its front matter, select by path
  prefix or field (what collectCommittedMemoryFiles does for memfs-v1, there through git);
- MoobFS: one QUERY2 (QUERY3 where values are returned) on the agent's domain.

Answers are compared with an oracle (the same walk, done once and kept); times are indicative.
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import letta_adapter as la  # noqa: E402
import trial_common as tc  # noqa: E402

import moobfs  # noqa: E402
from moobfs import Order, Term  # noqa: E402

AGENTS = {"agent-a1": tc.ALICE, "agent-a2": tc.ALICE, "agent-a3": tc.BOB}
LEADS = ["Project", "User preference", "Decision", "Reference", "Runbook", "Person"]
SUBJECTS = ["kernel build", "CI matrix", "release notes", "storage tiering", "auth tokens",
            "search ranking", "onboarding", "incident review", "API limits", "cost report"]
T0 = 1_793_000_000 * 10**9


def write(path, text, mtime_ns, mode=0o600):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    os.write(fd, text.encode())
    os.close(fd)
    os.utime(path, ns=(mtime_ns, mtime_ns))


def fm(desc, extra=""):
    return f"---\ndescription: {desc}\n{extra}---\n"


def build_agent(memory, n_external, seed):
    """As the agent's user (umask 077: directories 0700, files 0600)."""
    os.umask(0o077)
    rng = tc.seeded(seed)
    k = 0

    def t():
        nonlocal k
        k += 1
        return T0 + k * 3_600 * 10**9 + rng.randrange(10**6)
    write(f"{memory}/system/persona.md", fm("Who I am and how I work", "limit: 5000\n") +
          "I am a coding agent.\n", t())
    write(f"{memory}/system/human.md", fm("What I know about the user", "limit: 5000\n") +
          "The user prefers small commits.\n", t())
    for i in range(15):
        write(f"{memory}/system/project/p{i:02d}.md",
              fm(f"{rng.choice(LEADS)} {rng.choice(SUBJECTS)} (core {i})", "limit: 2000\n") +
              "core memory body\n", t())
    for i in range(n_external):
        sub = rng.choice(["notes", "notes/archive", "reference", "people", "projects/x"])
        ro = "read_only: true\n" if sub == "reference" else ""
        write(f"{memory}/{sub}/m{i:05d}.md",
              fm(f"{rng.choice(LEADS)} {rng.choice(SUBJECTS)} #{i}", ro) +
              " ".join(rng.choice(SUBJECTS) for _ in range(30)) + "\n", t())
    for s in ("git-bisect", "release"):
        write(f"{memory}/skills/{s}/SKILL.md", f"---\nname: {s}\ndescription: How to {s}\n---\n"
              "steps\n", t())
    return k


# ---- Letta's way -----------------------------------------------------------------------------
def letta_read_all(memory):
    """Every .md under memory with its front matter and mtime (walk + open + read)."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(memory):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for f in filenames:
            if f.endswith(".md"):
                p = os.path.join(dirpath, f)
                with open(p, encoding="utf-8") as fh:
                    text = fh.read()
                rel = os.path.relpath(p, memory)
                out[rel] = (la.front_matter(text), os.stat(p).st_mtime_ns)
    return out


QUERIES = [
    # name, Letta's selection over {rel: (fm, mtime)}, MoobFS terms, order, values, post-filter
    ("system_with_descriptions",
     lambda d: sorted((r, f.get("description", "")) for r, (f, _) in d.items()
                      if r.startswith("system/")),
     [Term("area", "==", "system")], None, ["description"], None),
    ("description_prefix_Decision",
     lambda d: sorted(r for r, (f, _) in d.items() if f.get("description", "").startswith("Decision")),
     [Term("description", "prefix", "Decision")], None, None, None),
    ("description_contains_tokens",
     lambda d: sorted(r for r, (f, _) in d.items() if "tokens" in f.get("description", "")),
     [Term("description", "exists")], None, ["description"], lambda v: "tokens" in (v or "")),
    ("recent_external_10",
     lambda d: [r for r, _ in sorted(((r, m) for r, (f, m) in d.items()
                                      if not r.startswith(("system/", "skills/"))),
                                     key=lambda x: -x[1])[:10]],
     [Term("area", "==", "external")], Order("t", "time", True), None, None),
    ("read_only",
     lambda d: sorted(r for r, (f, _) in d.items() if f.get("read_only") == "true"),
     [Term("read_only", "==", True)], None, None, None),
]


def _py(v):
    """A Valued's value is a moobfs.Value (None when absent)."""
    return None if v is None else v.python()


def moob_answer(domain, q):
    name, _, terms, order, values, post = q
    d = moobfs.Domain(domain)
    res = d.query(*terms, order=order, values=values)
    pre = "memory/"
    if values:
        rows = [(m.path[len(pre):], _py(m.values.get(values[0]))) for m in res]
        if post:
            return sorted(r for r, v in rows if post(v)), d.last_backend
        return sorted(rows), d.last_backend
    paths = [m.path[len(pre):] for m in res]
    return (paths[:10] if order else sorted(paths)), d.last_backend   # ordered: the 10 newest


def as_agent(mnt, agent, reps, other):
    domain = os.path.join(mnt, agent)
    memory = os.path.join(domain, "memory")
    t0 = time.perf_counter()
    n = la.sync(memory)
    sync_s = time.perf_counter() - t0
    oracle = letta_read_all(memory)
    out = {"files": n, "adapter_sync_s": round(sync_s, 3), "queries": {}}
    for q in QUERIES:
        want = q[1](oracle)
        if q[0] == "system_with_descriptions":
            want = [tuple(x) for x in want]
        got, backend = moob_answer(domain, q)
        got = [tuple(x) if isinstance(x, list) else x for x in got]
        lt, mt = [], []
        for _ in range(reps):
            t0 = time.perf_counter()
            q[1](letta_read_all(memory))
            lt.append(time.perf_counter() - t0)
            t0 = time.perf_counter()
            moob_answer(domain, q)
            mt.append(time.perf_counter() - t0)
        out["queries"][q[0]] = {"answers": len(want), "equal": got == want, "backend": backend,
                                "letta_way": tc.summary(lt), "moobfs": tc.summary(mt),
                                "diff": None if got == want else [str(got[:3]), str(want[:3])]}
    # the other user's agent is not reachable
    try:
        moobfs.Domain(os.path.join(mnt, other)).query(Term("area", "exists"))
        out["other_agent"] = "ANSWERED"
    except PermissionError:
        out["other_agent"] = "refused (EACCES)"
    except OSError as err:
        out["other_agent"] = f"refused ({os.strerror(err.errno)})"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lower")
    ap.add_argument("mnt")
    ap.add_argument("out")
    ap.add_argument("--external", type=int, default=200)
    ap.add_argument("--reps", type=int, default=20)
    a = ap.parse_args()
    os.chmod(a.lower, 0o755)
    for i, (agent, uid) in enumerate(AGENTS.items()):
        d = os.path.join(a.lower, agent)
        os.mkdir(d, 0o700)
        os.chown(d, uid, uid)
        tc.run_as(uid, build_agent, os.path.join(d, "memory"), a.external, 10 + i)
    os.makedirs(a.mnt, exist_ok=True)
    subprocess.run(["mount", "-t", "moobfs_layer", "-o", f"lower={a.lower},domain_depth=1",
                    "none", a.mnt], check=True)
    result = {"external": a.external, "reps": a.reps, "agents": {}}
    ok = True
    for agent, uid in AGENTS.items():
        other = "agent-a3" if uid == tc.ALICE else "agent-a1"
        r = tc.run_as(uid, as_agent, a.mnt, agent, a.reps, other)
        result["agents"][agent] = r
        for qn, q in r["queries"].items():
            ok = ok and q["equal"] and q["backend"] == "kernel"
            print(f"TRIAL_LETTA {agent} {qn}: {q['answers']} answers, equal {q['equal']}, "
                  f"backend {q['backend']}; Letta's way p50 {q['letta_way']['p50_ms']} ms, "
                  f"MoobFS p50 {q['moobfs']['p50_ms']} ms"
                  + (f" DIFF {q['diff']}" if q["diff"] else ""), flush=True)
        print(f"TRIAL_LETTA {agent}: {r['files']} files, adapter sync {r['adapter_sync_s']} s, "
              f"other user's agent: {r['other_agent']}", flush=True)
        ok = ok and r["other_agent"].startswith("refused")
    json.dump(result, open(a.out, "w"), indent=1)
    subprocess.run(["umount", a.mnt])
    print(("TRIAL_LETTA_PASS" if ok else "TRIAL_LETTA_FAIL") + f": {a.external} external files per agent")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
