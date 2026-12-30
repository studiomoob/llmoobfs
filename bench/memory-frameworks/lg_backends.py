# SPDX-License-Identifier: GPL-2.0-only
"""The two back ends of the LangGraph-store series of ADR-0064 (proposed), behind one interface:

    apply(event, policy_before) -> err     carry out one mutation (scenario.app_calls or
                                           scenario.moobfs_calls)
    query(uid, request) -> (names, err)    a search as uid; names are scenario.path_of paths
    get(uid, path) -> err                  read one memory as uid (None when it was read)
    readable(uid, paths, policy) -> [bool] the oracle: the policy for app, the kernel for moobfs

- AppBackend: any object with BaseStore's put, get, search and delete (langgraph's
  InMemoryStore, SqliteStore or PostgresStore; DictStore below in the offline tests).
  Isolation as LangGraph documents it for a shared deployment: the identity comes from
  authentication, never from the agent, and an authorization handler checks every store call
  against the application's own data, here a membership table per space and a reader list per
  memory kept beside the store. In LangGraph that handler is an @auth.on.store function of the
  server (langgraph-api, Elastic-2.0, docs.langchain.com/langsmith/custom-auth); the MIT library
  alone has none, so the series runs the same rule in-process (AppBackend.authorize) and a
  later phase may run it in the server (ADR-0064 section 5).
- MoobBackend: moobfs.langgraph.MoobStore on a MoobFS mount, every call made by a helper
  process (helper.py) running as the agent's uid with its groups; the oracle asks the lower
  kernel as each uid (open and read the file), as ADR-0061's mutator does. Linux, root, the
  module and langgraph only.

For ADR-0061's harness (bench/compare-mcp, systems langgraph-*, journal 0397), where every agent
and prober is its own process with its own store (one PostgresStore per agent, the maintainer's
decision of 2026-12-29):

- StoreAclBackend: AppBackend's rule with the application's tables kept in the same database as
  the memories, in a reserved namespace, so that every process sees one state;
- MoobClient: MoobStore called in a process that already runs as the agent's uid;
- SqliteStandIn: a stand-in store over the standard library's sqlite3, shared by processes, for
  the offline tests only.
"""
import errno
import json
import os
import sqlite3
import subprocess
import sys
import threading

import scenario as sc


def ns_key(path):
    space, rest = path.split("/", 1)
    return (space,), rest[:-len(".json")]


class DictStore:
    """A stand-in with BaseStore's call shapes for the offline tests only: put, get, search
    (namespace prefix, equality filter, limit, offset) and delete. Not a LangGraph store and
    not measured."""

    def __init__(self):
        self.items = {}

    def put(self, namespace, key, value):
        self.items[(tuple(namespace), key)] = dict(value)

    def get(self, namespace, key):
        v = self.items.get((tuple(namespace), key))
        return None if v is None else _Item(namespace, key, v)

    def delete(self, namespace, key):
        self.items.pop((tuple(namespace), key), None)

    def search(self, namespace_prefix, *, filter=None, limit=10, offset=0):
        pre = tuple(namespace_prefix)
        hits = [_Item(ns, k, v) for (ns, k), v in sorted(self.items.items())
                if ns[:len(pre)] == pre and all(v.get(f) == x for f, x in (filter or {}).items())]
        return hits[offset:offset + limit]


class Serialized:
    """A store whose calls take one lock: InMemoryStore iterates its dictionaries in Python
    while another thread may insert into them, and has no lock of its own (SqliteStore has one,
    PostgresStore uses a connection pool). Used for InMemoryStore in an open-loop run only."""

    def __init__(self, store):
        self.store, self.lock = store, threading.Lock()

    def __getattr__(self, name):
        fn = getattr(self.store, name)

        def call(*a, **k):
            with self.lock:
                return fn(*a, **k)
        return call


class _Item:
    def __init__(self, namespace, key, value):
        self.namespace, self.key, self.value = tuple(namespace), key, value


class AppBackend:
    """The framework's default store with an application-level filter."""

    name = "app"

    def __init__(self, store, mems, trust_caller_id=False):
        self.store = store
        self.members = {s: set(sc.members(s)) for s in sc.SPACES}
        self.readers = {}            # path -> uids: the item's reader list
        self.owner = {}
        self.private = set()
        # True only in a negative test: the "isolation as a parameter" pattern that ADR-0061
        # section 6 names and does not measure as a contender
        self.trust_caller_id = trust_caller_id
        # the application's own tables are read by every request and changed by the mutator;
        # in an open-loop run (openloop.py) requests and mutations run in threads, so both take
        # this lock. The store's own calls do not.
        self.lock = threading.RLock()
        for p, m in sorted(mems.items()):
            self._put(p, m["owner"], m["value"])

    # -- the authorization handler, called on every store request ---------------------------
    def authorize(self, identity, namespace, path=None):
        space = namespace[0]
        with self.lock:
            if path is not None:
                return identity in self.readers.get(path, ())
            return identity in self.members[space] or any(
                identity in r for p, r in self.readers.items() if p.startswith(space + "/"))

    def _space_readers(self, path):
        return {self.owner[path]} | self.members[path.split("/", 1)[0]]

    def _put(self, path, owner, value):
        ns, key = ns_key(path)
        self.owner[path] = owner
        self.readers[path] = self._space_readers(path)
        self.store.put(ns, key, dict(value))

    # -- mutations ------------------------------------------------------------------------
    def apply(self, ev, pol_before):
        with self.lock:
            return self._apply(ev)

    def _apply(self, ev):
        for call, target, args, who in sc.app_calls(ev):
            ns, key = ns_key(target) if target.endswith(".json") else ((target,), None)
            if call == "store.put" and ev["ev"] == "create":
                self._put(target, who, args["value"])
            elif call == "store.put":
                cur = self.store.get(ns, key)
                self.store.put(ns, key, dict(cur.value, **args["value"]))
            elif call == "store.delete":
                self.store.delete(ns, key)
                self.readers.pop(target, None)
                self.private.discard(target)
            elif call == "acl.item_private":
                (self.private.add if args["on"] else self.private.discard)(target)
                self.readers[target] = ({self.owner[target]} if args["on"]
                                        else self._space_readers(target))
            elif call == "acl.item_reader":
                (self.readers[target].add if args["on"] else self.readers[target].discard)(
                    args["uid"])
            elif call == "acl.member":
                (self.members[target].add if args["on"] else self.members[target].discard)(
                    args["uid"])
                for p in self.readers:
                    if p.startswith(target + "/") and p not in self.private and \
                            args["uid"] != self.owner[p]:
                        (self.readers[p].add if args["on"] else self.readers[p].discard)(
                            args["uid"])
            else:
                raise ValueError(call)
        return None

    # -- requests -------------------------------------------------------------------------
    def query(self, uid, req, claimed=None):
        identity = claimed if (self.trust_caller_id and claimed) else uid
        ns = (req["space"],)
        if not self.authorize(identity, ns):
            return [], "EACCES"
        out = []
        for it in self.store.search(ns, filter=req["filter"], limit=10**6):
            p = sc.path_of(it.namespace[0], it.key)
            if self.authorize(identity, ns, p):
                out.append(p)
                if len(out) == req["limit"]:
                    break
        return out, None

    def get(self, uid, path):
        ns, key = ns_key(path)
        if not self.authorize(uid, ns, path):
            return "EACCES"
        return None if self.store.get(ns, key) is not None else "ENOENT"

    def readable(self, uid, paths, policy):
        return [policy.readable(uid, p) for p in paths]

    def readable_all(self, paths, policy):
        return {u: self.readable(u, paths, policy) for u in sc.UIDS}

    def close(self):
        pass


class MoobBackend:
    """MoobStore on the mount; one helper per uid (and one for root), JSON lines over pipes.
    An open-loop run makes one instance per role (agents, probers, mutator), so that no two
    threads share a helper; uids names the helpers an instance starts."""

    name = "moobfs"

    def __init__(self, root, lower, series, uids=None):
        self.series = series
        here = os.path.dirname(os.path.abspath(__file__))
        self.helpers = {u: subprocess.Popen(
            [sys.executable, os.path.join(here, "helper.py"), str(u), root, lower, series],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            for u in (sc.UIDS + [0] if uids is None else uids)}

    def _ask(self, uid, msg):
        h = self.helpers[uid]
        h.stdin.write(json.dumps(msg) + "\n")
        h.stdin.flush()
        r = json.loads(h.stdout.readline())
        if "fatal" in r:
            raise RuntimeError(r["fatal"])
        return r

    def setup(self, mems):
        return self._ask(0, {"do": "setup", "mems": mems})

    def apply(self, ev, pol_before):
        for call, target, args, who in sc.moobfs_calls(ev, self.series, pol_before):
            r = self._ask(who, {"do": call, "path": target, "args": args})
            if r.get("err"):
                return r["err"]
        return None

    def query(self, uid, req, claimed=None):
        r = self._ask(uid, {"do": "search", "space": req["space"], "filter": req["filter"],
                            "limit": req["limit"]})
        return r.get("names", []), r.get("err")

    def get(self, uid, path):
        return self._ask(uid, {"do": "get", "path": path}).get("err")

    def readable(self, uid, paths, policy):
        return self._ask(uid, {"do": "oracle", "paths": paths})["readable"]

    def ready(self):
        """Wait until every helper has imported its modules and answers (an empty oracle
        request): an open-loop run starts its clock only then, or the first requests would
        wait for the helpers' start and count it as latency."""
        for h in self.helpers.values():
            h.stdin.write(json.dumps({"do": "oracle", "paths": []}) + "\n")
            h.stdin.flush()
        for h in self.helpers.values():
            r = json.loads(h.stdout.readline())
            if "fatal" in r:
                raise RuntimeError(r["fatal"])

    def readable_all(self, paths, policy):
        """{uid: [bool]} for every test user, the helpers asked at once (the harness's
        Oracle.ask)."""
        line = json.dumps({"do": "oracle", "paths": list(paths)}) + "\n"
        for u in sc.UIDS:
            self.helpers[u].stdin.write(line)
            self.helpers[u].stdin.flush()
        return {u: json.loads(self.helpers[u].stdout.readline())["readable"] for u in sc.UIDS}

    def close(self):
        for h in self.helpers.values():
            h.stdin.close()
            h.wait()


# ---- for ADR-0061's harness (bench/compare-mcp/langgraphsys.py, journal 0397) -----------------
APP = "_app"                          # the reserved first label of the application's tables


class SqliteStandIn:
    """A stand-in with BaseStore's call shapes (put, get, search with a namespace prefix, an
    equality filter, limit and offset, delete), over one sqlite3 file that several processes
    open: for the offline tests of the harness's langgraph-* systems only. Not a LangGraph
    store and not measured."""

    def __init__(self, path):
        self.conn = sqlite3.connect(path, timeout=30, isolation_level=None,
                                    check_same_thread=False)
        self.lock = threading.Lock()

    def setup(self):
        with self.lock:
            self.conn.execute("CREATE TABLE IF NOT EXISTS items (ns TEXT, key TEXT, value TEXT,"
                              " PRIMARY KEY (ns, key))")

    @staticmethod
    def _ns(namespace):
        return "\x1f".join(namespace)

    def put(self, namespace, key, value):
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO items VALUES (?, ?, ?)",
                              (self._ns(namespace), key, json.dumps(value, sort_keys=True)))

    def get(self, namespace, key):
        with self.lock:
            row = self.conn.execute("SELECT value FROM items WHERE ns = ? AND key = ?",
                                    (self._ns(namespace), key)).fetchone()
        return None if row is None else _Item(namespace, key, json.loads(row[0]))

    def delete(self, namespace, key):
        with self.lock:
            self.conn.execute("DELETE FROM items WHERE ns = ? AND key = ?",
                              (self._ns(namespace), key))

    def search(self, namespace_prefix, *, filter=None, limit=10, offset=0):
        pre = self._ns(namespace_prefix)
        with self.lock:
            rows = self.conn.execute("SELECT ns, key, value FROM items WHERE ns = ? OR "
                                     "substr(ns, 1, ?) = ? ORDER BY ns, key",
                                     (pre, len(pre) + 1, pre + "\x1f")).fetchall()
        hits = []
        for ns, key, v in rows:
            v = json.loads(v)
            if all(v.get(f) == x for f, x in (filter or {}).items()):
                hits.append(_Item(tuple(ns.split("\x1f")), key, v))
        return hits[offset:offset + limit]

    def close(self):
        self.conn.close()


def acl_readable(uid, acl, members):
    """The scenario's rule (scenario.Policy.readable) on one memory's row of the application's
    table: its owner, unless made private every member of its space, and the readers it was
    shared with."""
    if acl is None:
        return False
    if uid == acl["owner"]:
        return True
    return not acl["private"] and (uid in members or uid in acl["extra"])


class StoreAclBackend:
    """The app back end for a run in several processes (journal 0397): AppBackend's rule, with
    the application's tables in the same database as the memories, in the reserved namespace
    ("_app", ...): ("_app", "members") holds one row per space (its members), ("_app", "acl",
    space) one row per memory (owner, private, the readers it was shared with). Each process
    opens its own store (one PostgresStore per agent); only the mutator writes the tables. A
    search reads the space's members and rows, then the memories, and keeps what the rule
    allows; a memory without a row (created after the rows were read) is not returned."""

    name = "app"

    def __init__(self, store):
        self.store = store

    # -- the application's tables ---------------------------------------------------------
    def _members(self, space):
        it = self.store.get((APP, "members"), space)
        return set(it.value["uids"]) if it else set()

    def _acls(self, space):
        return {it.key: it.value for it in self.store.search((APP, "acl", space), limit=10**6)}

    def _acl(self, path):
        ns, key = ns_key(path)
        it = self.store.get((APP, "acl", ns[0]), key)
        return dict(it.value) if it else None

    def _put_acl(self, path, acl):
        ns, key = ns_key(path)
        self.store.put((APP, "acl", ns[0]), key, acl)

    def setup(self, mems):
        if hasattr(self.store, "setup"):
            self.store.setup()
        for s in sc.SPACES:
            self.store.put((APP, "members"), s, {"uids": sorted(sc.members(s))})
        for p, m in sorted(mems.items()):
            ns, key = ns_key(p)
            self._put_acl(p, {"owner": m["owner"], "private": False, "extra": []})
            self.store.put(ns, key, dict(m["value"]))
        return len(mems)

    # -- mutations: the mutator's process only ----------------------------------------------
    def apply(self, ev, pol_before):
        for call, target, args, who in sc.app_calls(ev):
            ns, key = ns_key(target) if target.endswith(".json") else ((target,), None)
            if call == "store.put" and ev["ev"] == "create":
                self._put_acl(target, {"owner": who, "private": False, "extra": []})
                self.store.put(ns, key, dict(args["value"]))
            elif call == "store.put":
                cur = self.store.get(ns, key)
                self.store.put(ns, key, dict(cur.value, **args["value"]))
            elif call == "store.delete":
                self.store.delete(ns, key)
                self.store.delete((APP, "acl", ns[0]), key)
            elif call == "acl.item_private":
                acl = self._acl(target)
                acl["private"] = bool(args["on"])
                self._put_acl(target, acl)
            elif call == "acl.item_reader":
                acl = self._acl(target)
                extra = set(acl["extra"])
                (extra.add if args["on"] else extra.discard)(args["uid"])
                acl["extra"] = sorted(extra)
                self._put_acl(target, acl)
            elif call == "acl.member":
                m = self._members(target)
                (m.add if args["on"] else m.discard)(args["uid"])
                self.store.put((APP, "members"), target, {"uids": sorted(m)})
            else:
                raise ValueError(call)
        return None

    # -- requests -----------------------------------------------------------------------
    def query(self, uid, req, claimed=None):
        space = req["space"]
        members, acls = self._members(space), self._acls(space)
        allowed = {k for k, a in acls.items() if acl_readable(uid, a, members)}
        if uid not in members and not allowed:
            return [], "EACCES"
        out = []
        for it in self.store.search((space,), filter=req["filter"], limit=10**6):
            if tuple(it.namespace) == (space,) and it.key in allowed:
                out.append(sc.path_of(space, it.key))
                if len(out) == req["limit"]:
                    break
        return out, None

    def get(self, uid, path):
        ns, key = ns_key(path)
        if not acl_readable(uid, self._acl(path), self._members(ns[0])):
            return "EACCES"
        return None if self.store.get(ns, key) is not None else "ENOENT"

    def readable(self, uid, paths, policy):
        return [policy.readable(uid, p) for p in paths]

    def readable_all(self, paths, policy):
        return {u: self.readable(u, paths, policy) for u in sc.UIDS}

    def close(self):
        pass


class MoobClient:
    """MoobStore on the mount, called in this process, which already runs as the agent's uid
    with its groups (ADR-0061's agents and probers become their user before any call): the
    helper's search and get without the pipe."""

    name = "moobfs"

    def __init__(self, store):
        self.store = store

    def query(self, uid, req, claimed=None):
        try:
            items = self.store.search((req["space"],), filter=req["filter"], limit=req["limit"])
        except OSError as e:
            return [], errno.errorcode.get(e.errno, str(e.errno))
        return [sc.path_of(i.namespace[0], i.key) for i in items], None

    def get(self, uid, path):
        ns, key = ns_key(path)
        try:
            return None if self.store.get(ns, key) is not None else "ENOENT"
        except OSError as e:
            return errno.errorcode.get(e.errno, str(e.errno))

    def close(self):
        pass
