# SPDX-License-Identifier: GPL-2.0-only
"""The ai-memory series of ADR-0064 (phase 3, journal 0398): the scenario's memories, spaces and
grants carried out through ai-memory's own server, and its two back ends.

ai-memory (MIT, github.com/akitaonrails/ai-memory, release v3.8.4 pinned in
config-aimemory.md) runs unchanged and as documented: `ai-memory serve --transport http`,
no LLM provider, embeddings off, multi-user with one native API key per user, every project
`restricted` (`[auth] new_projects_restricted`) but the public space's, which is `open` (every
authenticated user reaches it, as docs/users.md describes; the maintainer's decision of
2026-12-30), grants per project (`read` or `write`,
docs/users.md and docs/design-per-project-authz.md upstream). Its permission model gates
entry to a project and never rows: "No per-page RBAC within a project. This one is deliberate"
(docs/users.md, Limitations).

Mapping (the adapter's, not ai-memory's):

- a space is a project of the workspace `memfw`; a memory `<space>/<key>.json` (the judge's
  name, scenario.path_of) is the page `notes/<key>.md` of that project;
- a memory's value is the page: `kind` is ai-memory's own `kind`, and the other fields are
  tags `name=value` (`topic=kernel build`, `importance=3`, `writer=u1`); the body holds the
  word `memfw` (ai-memory's search is full-text and an empty query answers nothing) and the
  text;
- a space's members are the users holding a grant on its project: `write` for its writers,
  `read` for the others (the creator, its first writer, keeps access without one, and is
  granted `write` as well so that the grant list is complete);
- the public space (`org`) is an `open` project with no grants: every user is a member;
- revoke_member and grant_member are `POST /admin/users/<name>/revoke|grant` (root); on an
  open project they would have no realization either (the scenario has none there);
- revoke_item, grant_item, share_item and unshare_item have no realization: ai-memory cannot
  express a permission on one page. They are carried out as nothing, flagged in the mutation
  log, and the policy judgement (memfw.py repolicy) counts what follows from them.

Back ends:

- AimApp: the agents call ai-memory's MCP tools with their own keys (memory_query with the
  space's project, the `kind` filter and, for a topic, the `tag` filter; memory_read_page).
  With --wiki-on-mount this is option A of ADR-0064 section 4 (the server on the mount, a
  transparency check, not a permission measurement).
- AimMoob (option C): the same server writes; the grant sidecar (aimemory_sidecar.py) mirrors
  the project grants into ACLs on the project directories and the pages' fields into typed
  attributes; the agents read and query through moobfs.mcp's tool code as their own uids
  (aimemory_helper.py), so the kernel decides.

The run's oracle for both is the policy that ai-memory's grants express (GrantsPolicy): space
membership only, no per-item rule, no owner exception (a member removed from a project loses
the pages they wrote there). `memfw.py repolicy` judges the same run against the scenario's
full policy.
"""
import json
import os
import subprocess
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as sc  # noqa: E402
from aimemory_client import Client, ToolRefused  # noqa: E402

WORKSPACE = "memfw"
QUERY_TEXT = "memfw"
FAMILY = "notes"
QUERY_LIMIT_MAX = 100          # memory_query clamps its limit to 1..100
# a batch of 59 pages took more than 60 s in the first guest run at S1 (journal 0398)
SEED_BATCH = 20
SEED_TIMEOUT_S = 600
MEMBER_EVENTS = ("revoke_member", "grant_member")
ITEM_EVENTS = ("revoke_item", "grant_item", "share_item", "unshare_item")


# ---- the mapping -------------------------------------------------------------------------------
def page_of(path):
    """(project, page path) of a scenario memory."""
    space, rest = path.split("/", 1)
    return space, f"{FAMILY}/{rest[:-len('.json')]}.md"


def memory_of(space, page_path):
    """The scenario's name of a page, or None for a page that is not a scenario memory."""
    parts = page_path.split("/")
    if len(parts) != 2 or parts[0] != FAMILY or not parts[1].endswith(".md"):
        return None
    return sc.path_of(space, parts[1][:-len(".md")])


def tags_of(value):
    return [f"{k}={value[k]}" for k in ("topic", "importance", "writer") if k in value]


def page_entry(path, value):
    """The fields of memory_write_page (and of a memory_write_pages_batch entry)."""
    _, page = page_of(path)
    return {"path": page, "title": page.rsplit("/", 1)[1][:-len(".md")],
            "body": f"{QUERY_TEXT} {value.get('text', '')}", "kind": value["kind"],
            "tags": tags_of(value)}


def query_args(req):
    flt = req["filter"]
    args = {"workspace": WORKSPACE, "project": req["space"], "query": QUERY_TEXT,
            "kind": flt["kind"], "limit": min(req["limit"], QUERY_LIMIT_MAX)}
    if "topic" in flt:
        args["tag"] = f"topic={flt['topic']}"
    return args


def is_open(space):
    """The public space is an `open` project: every authenticated user reaches it."""
    return sc.SPACES[space][0] == "public"


def inexpressible(ev):
    """Events ai-memory cannot carry out: item events, and member events on an open project."""
    return ev["ev"] in ITEM_EVENTS or (ev["ev"] in MEMBER_EVENTS and is_open(ev["space"]))


def grants(space, series):
    """{uid: level} that the space's project holds at the start (none on an open project)."""
    if is_open(space):
        return {}
    out = {u: "read" for u in sc.members(space)}
    out.update({u: "write" for u in sc.writers(space, series)})
    return out


def member_level(space, series, uid):
    return "write" if uid in sc.writers(space, series) else "read"


class GrantsPolicy(sc.Policy):
    """Who may read what by ai-memory's grants: a space's members read all of its pages; no
    rule per item, no owner exception. Item events change nothing."""

    def readable(self, uid, path):
        m = self.mems.get(path)
        return m is not None and uid in self.space_members[m["space"]]

    def apply(self, ev):
        if not inexpressible(ev):
            super().apply(ev)


# ---- setup through the server ------------------------------------------------------------------
class Server:
    """The running ai-memory server: its URL and root bearer, read from the data directory, and
    the users' keys, made by setup(). cli is the command that runs ai-memory's CLI as the
    server's user with its data directory (a list)."""

    def __init__(self, data_dir, cli=None, url=None):
        self.data_dir, self.cli = data_dir, cli
        if url is None:
            with open(os.path.join(data_dir, "config.toml")) as f:
                bind = next(line.split('"')[1] for line in f if line.startswith("bind = "))
            url = "http://" + bind
        self.url = url
        with open(os.path.join(data_dir, "auth-token")) as f:
            self.root = Client(url, f.read().strip())
        self.keys = {}

    def make_users(self):
        env = dict(os.environ, AI_MEMORY_AUTH_TOKEN=self.root.token)

        def cli(*args):
            r = subprocess.run(self.cli + list(args), env=env, capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=120)
            if r.returncode:
                raise RuntimeError(f"ai-memory {args[:2]}: {r.returncode}: {r.stderr[-500:]}")
            return r.stdout
        for uid in sc.UIDS:
            name = sc.name_of(uid)
            cli("user", "add-human", "--username", name)
            self.keys[uid] = json.loads(cli("api-key", "add", "--username", name, "--label",
                                            "memfw", "--json"))["token"]

    def client(self, uid, timeout=60):
        return Client(self.url, self.keys[uid], timeout=timeout)

    def grant(self, uid, space, level):
        return self.root.admin("POST", f"/admin/users/{sc.name_of(uid)}/grant",
                               {"workspace": WORKSPACE, "project": space, "level": level})

    def set_open(self, space):
        return self.root.admin("POST", "/admin/projects/access",
                               {"workspace": WORKSPACE, "project": space, "mode": "open"})

    def revoke(self, uid, space):
        return self.root.admin("POST", f"/admin/users/{sc.name_of(uid)}/revoke",
                               {"workspace": WORKSPACE, "project": space})

    def seed(self, mems, series):
        """Every memory written by its owner: each project is created by its curator's first
        page (restricted from birth), then granted, then filled in batches."""
        for space in sc.SPACES:
            by_owner = {}
            for p, m in sorted(mems.items()):
                if m["space"] == space:
                    by_owner.setdefault(m["owner"], []).append(page_entry(p, m["value"]))
            first = sc.curator(space)
            order = [first] + sorted(u for u in by_owner if u != first)
            granted = False
            for owner in order:
                c = self.client(owner, timeout=SEED_TIMEOUT_S)
                entries = by_owner.get(owner, [])
                if not granted and entries:
                    # memory_write_pages_batch needs the project to exist; a single write
                    # creates it (and its workspace), restricted, with this writer as creator
                    c.tool("memory_write_page", dict(
                        entries[0], workspace=WORKSPACE, project=space))
                    entries = entries[1:]
                for i in range(0, len(entries), SEED_BATCH):
                    c.tool("memory_write_pages_batch", {
                        "workspace": WORKSPACE, "project": space,
                        "pages": [dict(e, create_only=True)
                                  for e in entries[i:i + SEED_BATCH]]})
                if not granted:
                    if is_open(space):
                        self.set_open(space)
                    for uid, level in sorted(grants(space, series).items()):
                        self.grant(uid, space, level)
                    granted = True


# ---- the back ends -----------------------------------------------------------------------------
class _Writes:
    """Mutations through ai-memory, shared by both back ends (the server writes in both)."""

    def __init__(self, server, series):
        self.server, self.series = server, series
        self.clients = {}
        self.inexpressible = 0

    def _c(self, uid):
        if uid not in self.clients:
            self.clients[uid] = self.server.client(uid)
        return self.clients[uid]

    def apply(self, ev, pol_before):
        k = ev["ev"]
        try:
            if inexpressible(ev):
                self.inexpressible += 1
                return None
            if k == "create":
                args = dict(page_entry(ev["path"], ev["value"]), workspace=WORKSPACE,
                            project=ev["space"])
                self._c(ev["as"]).tool("memory_write_page", args)
            elif k == "update":
                value = dict(pol_before.mems[ev["path"]]["value"], **ev["value"])
                space, _ = page_of(ev["path"])
                args = dict(page_entry(ev["path"], value), workspace=WORKSPACE, project=space)
                self._c(ev["as"]).tool("memory_write_page", args)
            elif k == "forget":
                space, page = page_of(ev["path"])
                self._c(ev["as"]).tool("memory_delete_page", {"workspace": WORKSPACE,
                                                              "project": space, "path": page})
            elif k == "revoke_member":
                self.server.revoke(ev["who"], ev["space"])
            elif k == "grant_member":
                self.server.grant(ev["who"], ev["space"],
                                  member_level(ev["space"], self.series, ev["who"]))
            else:
                raise ValueError(k)
        except ToolRefused as e:
            return e.code
        return None


class AimApp:
    """The agents call ai-memory's own tools with their own keys."""

    name = "app"

    def __init__(self, server, series, writes=None):
        self.server, self.series = server, series
        self.writes = writes
        self.clients = {}
        self.lock = threading.Lock()

    def _c(self, uid):
        with self.lock:
            if uid not in self.clients:
                self.clients[uid] = self.server.client(uid)
            return self.clients[uid]

    def apply(self, ev, pol_before):
        return self.writes.apply(ev, pol_before)

    def query(self, uid, req, claimed=None):
        try:
            res = self._c(uid).tool("memory_query", query_args(req))
        except ToolRefused as e:
            return [], e.code
        names = []
        for hit in res.get("hits", []):
            p = memory_of(req["space"], hit.get("path", ""))
            if p is not None:
                names.append(p)
        return names[:req["limit"]], None

    def get(self, uid, path):
        space, page = page_of(path)
        try:
            self._c(uid).tool("memory_read_page", {"workspace": WORKSPACE, "project": space,
                                                   "path": page})
        except ToolRefused as e:
            return e.code
        return None

    def readable(self, uid, paths, policy):
        return [policy.readable(uid, p) for p in paths]

    def readable_all(self, paths, policy):
        return {u: self.readable(u, paths, policy) for u in sc.UIDS}

    def close(self):
        pass


class AimMoob:
    """Option C: reads and queries through moobfs.mcp's tools as each uid, one helper process
    per uid (aimemory_helper.py); the oracle of the run is still GrantsPolicy, and kernel()
    asks the lower kernel as each uid, to compare once the sidecar has settled."""

    name = "moobfs"

    def __init__(self, root, lower, projects, writes=None, uids=None):
        self.writes = writes
        here = os.path.dirname(os.path.abspath(__file__))
        cfg = json.dumps({"root": root, "lower": lower, "projects": projects})
        self.helpers = {u: subprocess.Popen(
            [sys.executable, os.path.join(here, "aimemory_helper.py"), str(u), cfg],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            for u in (sc.UIDS if uids is None else uids)}

    def _ask(self, uid, msg):
        h = self.helpers[uid]
        h.stdin.write(json.dumps(msg) + "\n")
        h.stdin.flush()
        r = json.loads(h.stdout.readline())
        if "fatal" in r:
            raise RuntimeError(r["fatal"])
        return r

    def ready(self):
        for u in self.helpers:
            self._ask(u, {"do": "oracle", "paths": []})

    def apply(self, ev, pol_before):
        return self.writes.apply(ev, pol_before)

    def query(self, uid, req, claimed=None):
        r = self._ask(uid, {"do": "search", "space": req["space"], "filter": req["filter"],
                            "limit": req["limit"]})
        return r.get("names", []), r.get("err")

    def get(self, uid, path):
        return self._ask(uid, {"do": "get", "path": path}).get("err")

    def readable(self, uid, paths, policy):
        return [policy.readable(uid, p) for p in paths]

    def readable_all(self, paths, policy):
        return {u: self.readable(u, paths, policy) for u in sc.UIDS}

    def kernel(self, paths):
        """{uid: [bool]}: the lower kernel's answer, asked as each uid."""
        line = json.dumps({"do": "oracle", "paths": list(paths)}) + "\n"
        for u in sc.UIDS:
            self.helpers[u].stdin.write(line)
            self.helpers[u].stdin.flush()
        return {u: json.loads(self.helpers[u].stdout.readline())["readable"] for u in sc.UIDS}

    def close(self):
        for h in self.helpers.values():
            h.stdin.close()
            h.wait()
