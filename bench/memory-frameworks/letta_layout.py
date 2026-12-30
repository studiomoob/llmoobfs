# SPDX-License-Identifier: GPL-2.0-only
"""The Letta series of ADR-0064 (proposed): Letta Code's memory filesystem (MemFS), several
Unix users, on a plain filesystem and on MoobFS.

Letta's server (the V1 API) is retired; its code is on the `archive` branch of letta-ai/letta,
and the project is now Letta Code (letta-ai/letta-code, Apache-2.0). An agent's memory is a
git-backed directory of Markdown files with YAML front matter (name, description):
MEMORY.md (the index), persona.md, human.md, reference/ (with its own MEMORY.md, kept out of
the context until needed) and skills/<name>/SKILL.md; older agents use system/
(docs.letta.com/letta-code/memfs; journal 0344 read memfs-v1 at letta-code fdd5a40). A local
agent's repository is on the user's machine, so Letta's default isolation is already the
kernel's: the files are the user's. The two back ends therefore differ not in who checks
permission but in how a selection is answered and how fresh it is:

- plain: Letta's own way, walk the memory directory as the agent's user, read every file and
  parse its front matter, select in the client;
- moobfs: the same tree on a MoobFS mount, typed attributes set from the front matter by an
  adapter (bench/agent-trials/letta_adapter.py, extended to memfs-v2), one QUERY2 per domain.

The multi-user part: agents of u1..u4 each with a private memory directory, and one shared
reference directory per group (team, ops), which the agents of its members list in their own
MEMORY.md, as Letta's shared memory between cloud agents is described without a permission
model; revocation is the same chmod or ACL as the LangGraph series. Standard library only.

Note of 2026-12-30 (journal 0399): phase 2 read memfs-v2 at letta-code v0.34.130 and found this
phase-0 layout wrong in two places: MEMORY.md files take no front matter, and only root files
are core memory (reference/ is a deferred directory only when it has its own MEMORY.md). The
series now uses letta_backends.py and letta_select.py; this module is kept for memfw.py
letta-plan and its tests.
"""
import os
import random

import scenario as sc

LEADS = ["Project", "User preference", "Decision", "Reference", "Runbook", "Person"]


def files_for(agent, n_reference, seed):
    """{relative path: text} of one agent's memory directory (memfs-v2 layout)."""
    rng = random.Random(f"letta:{seed}:{agent}")
    out = {
        "MEMORY.md": _fm("index", f"memory index of {agent}") + "- persona.md\n- human.md\n",
        "persona.md": _fm("persona", "who the agent is") + "A careful assistant.\n",
        "human.md": _fm("human", "what the agent knows of its user") + "Prefers short answers.\n",
        "reference/MEMORY.md": _fm("reference-index", "reference notes, loaded when needed"),
    }
    for i in range(n_reference):
        topic = rng.choice(sc.TOPICS)
        out[f"reference/r{i:04d}.md"] = _fm(f"r{i:04d}", f"{rng.choice(LEADS)}: {topic}") + \
            f"Notes on {topic}.\n"
    for name in ("triage", "release"):
        out[f"skills/{name}/SKILL.md"] = _fm(name, f"how to {name}")
    return out


def _fm(name, description):
    return f"---\nname: {name}\ndescription: {description}\n---\n"


def front_matter(text):
    """Flat key: value lines between the first two --- lines (no YAML block scalars, the same
    limit as letta_adapter.py)."""
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    out = {}
    for line in text[4:end].split("\n"):
        k, sep, v = line.partition(":")
        if sep and k.strip():
            out[k.strip()] = v.strip()
    return out


def area_of(rel):
    if rel.startswith("skills/"):
        return "skills"
    if rel.startswith("reference/"):
        return "reference"
    return "root"                      # loaded into the system prompt every turn


def attrs_for(rel, text):
    """The typed attributes the adapter sets (strings): label (path without .md), area, name and
    description from the front matter."""
    fm = front_matter(text)
    a = {"label": rel[:-3], "area": area_of(rel)}
    for k in ("name", "description"):
        if fm.get(k):
            a[k] = fm[k].encode()[:1024].decode("utf-8", "ignore")
    return a


def letta_way(memory_dir, predicate):
    """Letta's own selection: walk, read every .md file the caller can read, parse, filter.
    Returns sorted relative paths; unreadable files are skipped, as an error would be."""
    out = []
    for dirpath, dirnames, filenames in os.walk(memory_dir):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        for f in sorted(filenames):
            if not f.endswith(".md"):
                continue
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, memory_dir)
            try:
                with open(p, encoding="utf-8") as fh:
                    text = fh.read()
            except OSError:
                continue
            if predicate(attrs_for(rel, text)):
                out.append(rel)
    return sorted(out)


def build(root, n_reference, seed=1):
    """Write every agent's memory directory under root/<user>/agent-<user>/memory (no owners or
    modes: the guest run sets those as the LangGraph series does). Returns {agent: dir}."""
    dirs = {}
    for space, (kind, uid) in sc.SPACES.items():
        if kind != "private":
            continue
        agent = f"agent-{space}"
        mem = os.path.join(root, space, agent, "memory")
        for rel, text in files_for(agent, n_reference, seed).items():
            p = os.path.join(mem, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "x", encoding="utf-8") as f:
                f.write(text)
        dirs[agent] = mem
    return dirs


QUERIES = {
    "root": lambda a: a["area"] == "root",
    "reference-topic": lambda a: a["area"] == "reference" and "storage" in a.get("description", ""),
    "skills": lambda a: a["area"] == "skills",
}


def print_plan(n_reference):
    print(f"Letta series (ADR-0064): Letta Code MemFS, {n_reference} reference files per agent")
    for space, (kind, uid) in sc.SPACES.items():
        if kind == "private":
            print(f"  {space}/agent-{space}/memory  owner {uid}  "
                  f"{len(files_for('agent-' + space, n_reference, 1))} files")
    print("  shared reference directories: team (u1-u4), ops (u5-u6), listed in members' MEMORY.md")
    print("  queries (Letta's way: walk + read + parse; MoobFS: QUERY2 on the adapter's attributes):")
    for q in QUERIES:
        print(f"    {q}")
    print("  freshness: an edit by Letta, then the adapter's attribute update; the window between")
    print("  them is measured as ADR-0061's freshness window")
    print("  nothing written (--dry-run)")
