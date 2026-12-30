# SPDX-License-Identifier: GPL-2.0-only
"""The Letta Code series of ADR-0064 (phase 2, journal 0399): the scenario of scenario.py as
Letta Code memfs-v2 files, and its two back ends.

Each space is one memory directory in Letta's memfs-v2 layout (letta_select.py, read at
letta-code v0.34.130):

    <space>/MEMORY.md            root index, no front matter
    <space>/persona.md, human.md core memory of a private space (an agent's own memory)
    <space>/notes/MEMORY.md      the index of a deferred directory
    <space>/notes/<key>.md       one memory: front matter name and description, then its text

A memory's fields go where memfs-v2 allows them: name is its key, and description is
"<kind>: <topic>; importance <n>; by <writer>" (memfs-v2 accepts no other front matter key).
The scenario's filters are prefixes of the description: kind ("fact: ") and kind and topic
("fact: storage;"). The judge keeps the scenario's logical attributes (v.kind, v.topic), so a
stale description on MoobFS shows as a miss or a window, not as a different question.

Private spaces are agents' own memory directories (~/.letta/agents/<id>/memory, owned by the
user). The group and public spaces are one shared directory each, with the scenario's owners,
modes and ACLs. Letta Code's own shared memory is a different thing: a repository on Letta Cloud,
cloned once per agent next to its memory directory, with permissions kept by the cloud; detaching
leaves the local clone in place (managing-shared-memory/SKILL.md at v0.34.130). It needs an
account and was not run. The shared directory here is this project's layout for several users
on one machine, the same on both back ends, and stated as such (ADR-0064 section 5).

Back ends, both with the kernel deciding permission (a local Letta agent's memory is its user's
files):

- plain: the tree on ext4; a search is Letta's way (letta_select.search_dir): list notes/, open
  and read every file as the agent's user, parse, keep the matching descriptions;
- moobfs: the same tree on the MoobFS mount (domain_depth=1, one domain per space); the
  adapter's attributes are kept fresh by letta_watch.py, and a search is one QUERY2 on the
  space's domain: description prefix, ordered by t (the file's mtime) for a limited search.

Every call is made by a helper process (letta_helper.py) running as the agent's uid.
InprocBackend is the offline stand-in: the same files in a temporary directory, permission
simulated by the policy; with index=True, searches read an attribute table kept by the
watcher's polling mode, to exercise the freshness path without Linux.
"""
import json
import os
import subprocess
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import letta_select as ls  # noqa: E402
import lg_backends  # noqa: E402
import scenario as sc  # noqa: E402

SUB = "notes"


# ---- the scenario as memfs-v2 files ---------------------------------------------------------
def md_path(path):
    """scenario.path_of's <space>/<key>.json as the Letta file <space>/notes/<key>.md."""
    space, rest = path.split("/", 1)
    return f"{space}/{SUB}/{rest[:-len('.json')]}.md"


def convert(mems, muts, agents):
    """The plan of memfw.plan with every memory path in Letta's layout."""
    mems = {md_path(p): m for p, m in mems.items()}
    out = []
    for t, ev in muts:
        ev = dict(ev)
        if "path" in ev:
            ev["path"] = md_path(ev["path"])
        ev["touched"] = [md_path(p) for p in ev["touched"]]
        out.append((t, ev))
    return mems, out, agents


def description_of(value):
    return (f"{value['kind']}: {value['topic']}; importance {value['importance']}; "
            f"by {value['writer']}")


def prefix_of(flt):
    """The description prefix of a scenario filter (kind, or kind and topic)."""
    return f"{flt['kind']}: " + (f"{flt['topic']};" if "topic" in flt else "")


def render(key, value):
    return (f"---\nname: {key}\ndescription: {description_of(value)}\n---\n"
            f"{value.get('text', '')}\n")


def index_files(space):
    """{rel: text} of a space's index and core files (no memories)."""
    kind = sc.SPACES[space][0]
    out = {"MEMORY.md": f"# {space}\n\nMemory of {space} ({kind}).\n\n- notes/: notes, "
                        "one file per memory\n",
           f"{SUB}/MEMORY.md": f"# notes\n\nNotes of {space}, one file per memory; the "
                               "description starts with the kind and the topic.\n"}
    if kind == "private":
        out["persona.md"] = ("---\nname: persona\ndescription: who the agent is and how it "
                             "works\n---\nA careful assistant.\n")
        out["human.md"] = ("---\nname: human\ndescription: what the agent knows of its "
                           "user\n---\nPrefers short answers.\n")
    return out


def letta_calls(ev, series, pol_before, value_after=None):
    """The filesystem calls that carry out an event on Letta's files: (call, path, args, uid).
    Create and update write the whole file in place, as Letta's Write and Edit tools do; forget
    removes it. Permission changes are scenario.moobfs_calls's, with the notes/ directory given
    the same search entry as the space's directory when an item is shared."""
    k = ev["ev"]
    if k in ("create", "update"):
        m = pol_before.mems.get(ev["path"])
        space = ev["space"] if k == "create" else m["space"]
        key = ev["key"] if k == "create" else m["key"]
        return [("letta.write", ev["path"],
                 {"text": render(key, value_after), "mode": sc.layout(space, series)[3]},
                 ev["as"])]
    if k == "forget":
        return [("letta.delete", ev["path"], {}, ev["as"])]
    if k == "share_item":
        m = pol_before.mems[ev["path"]]
        entry = f"u:{ev['to']}:x"
        return [("setfacl", m["space"], {"entry": entry}, m["owner"]),
                ("setfacl", f"{m['space']}/{SUB}", {"entry": entry}, m["owner"]),
                ("setfacl", ev["path"], {"entry": f"u:{ev['to']}:r"}, m["owner"])]
    return sc.moobfs_calls(ev, series, pol_before)


def value_after(ev, pol_before):
    if ev["ev"] == "create":
        return ev["value"]
    if ev["ev"] == "update":
        return dict(pol_before.mems[ev["path"]]["value"], **ev["value"])
    return None


# ---- the Linux back ends: one helper per uid --------------------------------------------------
class LettaBackend(lg_backends.MoobBackend):
    """plain or moobfs (module docstring). root is where the agents work (the ext4 directory, or
    the mount); lower is where the oracle reads (the same directory on plain)."""

    def __init__(self, kind, root, lower, series, uids=None):
        self.kind, self.series = kind, series
        here = os.path.dirname(os.path.abspath(__file__))
        self.helpers = {u: subprocess.Popen(
            [sys.executable, os.path.join(here, "letta_helper.py"), str(u), kind, root, lower,
             series], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            for u in (sc.UIDS + [0] if uids is None else uids)}

    def apply(self, ev, pol_before):
        for call, target, args, who in letta_calls(ev, self.series, pol_before,
                                                   value_after(ev, pol_before)):
            r = self._ask(who, {"do": call, "path": target, "args": args})
            if r.get("err"):
                return r["err"]
        return None


# ---- the offline stand-in ---------------------------------------------------------------------
class InprocBackend:
    """Files in a temporary directory, written and searched as this process; permission is the
    policy's (the kernel's part simulated). index=True answers searches from an attribute table
    that a polling letta_watch.Watcher keeps, as the MoobFS back end answers from the index."""

    def __init__(self, root, series, index=False, poll_ms=20):
        self.root, self.series, self.index = root, series, index
        self.lock = threading.RLock()
        self.pol = None
        self.attrs = {}
        self.watcher = None
        self.poll_ms = poll_ms

    def setup(self, mems):
        for space in sc.SPACES:
            for rel, text in index_files(space).items():
                self._write(f"{space}/{rel}", text)
        for p, m in sorted(mems.items()):
            self._write(p, render(m["key"], m["value"]))
        self.pol = sc.Policy(mems)
        if self.index:
            import letta_watch

            def sync_one(rel):
                with open(os.path.join(self.root, rel), encoding="utf-8") as f:
                    text = f.read()
                d = ls.description(text)
                with self.lock:
                    self.attrs[rel] = (d, os.stat(os.path.join(self.root, rel)).st_mtime_ns)
            self.watcher = letta_watch.Watcher(self.root, sync_one, poll_ms=self.poll_ms)
            self.watcher.scan()
            threading.Thread(target=self.watcher.run, daemon=True).start()

    def _write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def apply(self, ev, pol_before):
        with self.lock:
            for call, target, args, _ in letta_calls(ev, self.series, pol_before,
                                                     value_after(ev, pol_before)):
                if call == "letta.write":
                    self._write(target, args["text"])
                elif call == "letta.delete":
                    os.unlink(os.path.join(self.root, target))
                    self.attrs.pop(target, None)
            self.pol.apply(ev)
        return None

    def query(self, uid, req, claimed=None):
        space, pre = req["space"], prefix_of(req["filter"])
        with self.lock:
            if uid not in self.pol.space_members[space] and not any(
                    self.pol.readable(uid, p) for p, m in self.pol.mems.items()
                    if m["space"] == space):
                return [], "EACCES"
            if self.index:
                hits = sorted((-t, rel) for rel, (d, t) in self.attrs.items()
                              if rel.startswith(f"{space}/{SUB}/") and d and d.startswith(pre))
                names = [rel for _, rel in hits]
            else:
                got, err = ls.search_dir(os.path.join(self.root, space), SUB, pre, 10**6)
                names = [f"{space}/{n}" for n in got]
            names = [p for p in names if self.pol.readable(uid, p)]
        return names[:req["limit"]], None

    def get(self, uid, path):
        with self.lock:
            if not self.pol.readable(uid, path):
                return "EACCES"
        return None if os.path.exists(os.path.join(self.root, path)) else "ENOENT"

    def readable_all(self, paths, policy):
        with self.lock:
            return {u: [self.pol.readable(u, p) for p in paths] for u in sc.UIDS}

    def ready(self):
        pass

    def close(self):
        if self.watcher:
            self.watcher.stop.set()


def dump_layout(root):
    """{rel: text} of a tree, for the dry run and the tests."""
    out = {}
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            p = os.path.join(dirpath, f)
            with open(p, encoding="utf-8") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return json.loads(json.dumps(out))
