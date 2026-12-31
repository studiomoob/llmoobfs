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

The mutator's calls are made by helper processes (letta_helper.py), one per uid. In ADR-0061's
harness (bench/compare-mcp/lettasys.py, journal 0408) each agent and prober is a process that
has become its user and calls LettaClient itself; StandinMutator and PolicySnapshot are the
offline stand-in of the harness's tests. Until journal 0408 an in-process stand-in
(InprocBackend) served letta_run.py's own open loop, which the harness replaced.
"""
import json
import os
import subprocess
import sys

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


ACL_XATTR = "system.posix_acl_access"


def write_rename(root, rel, text, mode):
    """Write a whole memory file by rename, as atomic writers do: a hidden temporary file in the
    same directory (Letta and the watcher skip hidden names), given the old file's mode and
    access ACL so that permission stays the policy's, then rename(2) over the name. The file
    gets a new inode, without the attributes of the old one until a watcher sets them: the
    freshness cost the campaign measures (the maintainer's decision of 2026-12-30, journal
    0399; journal 0408). A new file gets mode. Git's checkout writes differently (it unlinks
    the old file and creates the new one with O_EXCL, entry.c; journal 0408)."""
    p = os.path.join(root, rel)
    d, name = os.path.split(p)
    tmp = os.path.join(d, f".{name}.tmp")
    acl = None
    try:
        m = os.stat(p).st_mode & 0o7777
        if hasattr(os, "getxattr"):
            try:
                acl = os.getxattr(p, ACL_XATTR)
            except OSError:
                acl = None               # ENODATA: no ACL beyond the mode
    except FileNotFoundError:
        m = mode
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, text.encode())
        os.fchmod(fd, m)
        if acl:
            os.setxattr(fd, ACL_XATTR, acl)
    except BaseException:
        os.close(fd)
        os.unlink(tmp)
        raise
    os.close(fd)
    os.rename(tmp, p)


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

    def __init__(self, kind, root, lower, series, uids=None, write="inplace"):
        self.kind, self.series, self.write = kind, series, write
        here = os.path.dirname(os.path.abspath(__file__))
        self.helpers = {u: subprocess.Popen(
            [sys.executable, os.path.join(here, "letta_helper.py"), str(u), kind, root, lower,
             series], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            for u in (sc.UIDS + [0] if uids is None else uids)}

    def apply(self, ev, pol_before):
        for call, target, args, who in letta_calls(ev, self.series, pol_before,
                                                   value_after(ev, pol_before)):
            if call == "letta.write":
                args = dict(args, how=self.write)
            r = self._ask(who, {"do": call, "path": target, "args": args})
            if r.get("err"):
                return r["err"]
        return None


# ---- for ADR-0061's harness (bench/compare-mcp/lettasys.py, journal 0408) ----------------------
ATTR = "user.moob.description"        # the adapter's description, as moobfs.set_attr stores it


class LettaClient:
    """The calls of one agent or prober, made in this process, which already runs as the
    agent's uid with its groups (the harness's children become their user first): the helper's
    search and get without the pipe, and the freshness probe's read of one memory's
    description. kind is plain or moobfs; snapshot, for the offline stand-in only, is a
    PolicySnapshot that stands for the kernel's permission check."""

    def __init__(self, kind, root, snapshot=None):
        self.kind, self.root, self.snap = kind, root, snapshot
        import letta_helper              # imported before any change of user, by the caller
        self.helper = letta_helper

    def query(self, uid, req, claimed=None):
        if self.snap and self.snap.refused(uid, req["space"]):
            return [], "EACCES"
        try:
            names, err = self.helper.search(self.kind, self.root, req)
        except OSError as e:
            return [], self.helper.code(e)
        if self.snap:
            names = [p for p in names if self.snap.readable(uid, p)]
        return names, err

    def get(self, uid, path):
        if self.snap and not self.snap.readable(uid, path):
            return "EACCES"
        try:
            with open(os.path.join(self.root, path), "rb") as f:
                f.read()
            return None
        except OSError as e:
            return self.helper.code(e)

    def description(self, uid, path):
        """(description, err) of one memory as uid reads it: on moobfs the adapter's attribute
        (getxattr through the mount), elsewhere the file's front matter (Letta's way)."""
        if self.snap and not self.snap.readable(uid, path):
            return None, "EACCES"
        p = os.path.join(self.root, path)
        try:
            if self.kind == "moobfs":
                raw = os.getxattr(p, ATTR)
                return raw[1:].decode("utf-8", "replace"), None
            with open(p, encoding="utf-8", errors="replace") as f:
                return ls.description(f.read()), None
        except OSError as e:
            return None, self.helper.code(e)

    def close(self):
        pass


class PolicySnapshot:
    """The offline stand-in's permission: each user's readable memories and each space's
    members after the last event, in one JSON file that the stand-in's mutator replaces
    (os.replace) before its call returns and that every process reads again when it changed."""

    def __init__(self, path):
        self.path, self.key, self.data = path, None, None

    @staticmethod
    def write(path, pol):
        data = {"readable": {str(u): sorted(p for p in pol.mems if pol.readable(u, p))
                             for u in sc.UIDS},
                "members": {s: sorted(m) for s, m in pol.space_members.items()}}
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f)
        os.replace(tmp, path)

    def _load(self):
        st = os.stat(self.path)
        key = (st.st_ino, st.st_mtime_ns, st.st_size)
        if key != self.key:
            with open(self.path) as f:
                d = json.load(f)
            self.data = ({int(u): set(v) for u, v in d["readable"].items()},
                         {s: set(m) for s, m in d["members"].items()})
            self.key = key
        return self.data

    def readable(self, uid, path):
        return path in self._load()[0][uid]

    def refused(self, uid, space):
        readable, members = self._load()
        return uid not in members[space] and not any(
            p.startswith(space + "/") for p in readable[uid])


class StandinMutator:
    """The offline stand-in's mutator and set-up: the files in a directory, written as this
    process (in place or by rename), permission kept by the policy in a PolicySnapshot. No
    helpers, no change of user; for the offline tests of the harness only, not measured."""

    helpers = {}

    def __init__(self, root, snapshot_path, series, write="inplace"):
        self.root, self.snap, self.series, self.write = root, snapshot_path, series, write

    def _write(self, rel, text, mode=0o644):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if self.write == "rename":
            write_rename(self.root, rel, text, mode)
        else:
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)

    def setup(self, mems):
        for space in sc.SPACES:
            for rel, text in index_files(space).items():
                self._write(f"{space}/{rel}", text)
        for p, m in sorted(mems.items()):
            self._write(p, render(m["key"], m["value"]))
        PolicySnapshot.write(self.snap, sc.Policy(mems))

    def apply(self, ev, pol_before):
        import copy
        for call, target, args, _ in letta_calls(ev, self.series, pol_before,
                                                 value_after(ev, pol_before)):
            if call == "letta.write":
                self._write(target, args["text"], args["mode"])
            elif call == "letta.delete":
                os.unlink(os.path.join(self.root, target))
        after = copy.deepcopy(pol_before)
        after.apply(ev)
        PolicySnapshot.write(self.snap, after)
        return None

    def readable_all(self, paths, policy):
        return {u: [policy.readable(u, p) for p in paths] for u in sc.UIDS}

    def ready(self):
        pass

    def close(self):
        pass


def dump_layout(root):
    """{rel: text} of a tree, for the dry run and the tests."""
    out = {}
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            p = os.path.join(dirpath, f)
            with open(p, encoding="utf-8") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return json.loads(json.dumps(out))
