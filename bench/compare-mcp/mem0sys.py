# SPDX-License-Identifier: GPL-2.0-only
"""The mem0 series of ADR-0064 (phase 4, journal 0401) in this harness (journal 0407), as
journal 0397 moved the LangGraph series: the scenario of bench/memory-frameworks/scenario.py,
one process per agent and prober, the scenario's events as the mutator's plan, one judge.

    harness.py run --system mem0-app --qdrant QDRANT_BIN --state NEW_DIR --out NEW_DIR ...
    harness.py run --system mem0-moobfs-post|mem0-moobfs-pre --qdrant QDRANT_BIN \\
        --state NEW_DIR --lower EMPTY --mount EMPTY --out NEW_DIR ...
    harness.py judge --policy NEW_DIR RUN     (a MoobFS run judged again against the policy)

Every run starts its own Qdrant server (--qdrant, the binary of the pinned image) on 127.0.0.1
with a fresh API key, its storage in --state (a new directory, root's only), and stops it after
the load: a fresh server and collection per run, as in journal 0401. mem0ai 2.2.1 from
bench/memory-frameworks/requirements-mem0.txt; no LLM, no network, mem0's MockEmbeddings
(mem0_backends.make_memory): which memories a filter admits is measured, ranking is not.

Systems:

- mem0-app: the app back end. Every agent, prober, gate child and the mutator open their own
  mem0 Memory on the server (its own client, its own SQLite history), with the LangGraph
  series' authorization function (lg_backends.StoreAclBackend): the identity is the agent's uid
  as the application authenticates it (these processes do not change user), and the
  application's tables (members per space; owner, private flag and extra readers per memory)
  live in the same Qdrant server, in the collection mem0fw_app (QdrantTables), as the reserved
  namespace ("_app", ...) of the LangGraph series lives in its store (the maintainer's
  decision of 2026-12-30). Only the mutator writes them. A memory's mem0 id is found by a mem0
  search on its space and key (Mem0AppStore): no process keeps a map of its own.
- mem0-moobfs-post, mem0-moobfs-pre: the hybrid of journal 0401 (mem0_helper.Hybrid). Qdrant
  holds the vector, the space (mem0's user_id), the key, and the path as mem0's text; one
  MoobFS file per memory holds its text, metadata and permission. Each agent and prober opens
  its Memory as root, then becomes its user and searches as that user (read path post, the
  default by the maintainer's decision of 2026-12-30: mem0 first, then each candidate's file
  read as the caller; or pre: QUERY2 first, then mem0 on the readable keys). The mutator makes
  each of the scenario's calls as the uid it names through mem0_backends.HybridBackend's
  helpers, which also ask the lower kernel as each user: the oracle. Root on Linux, the module.
- mem0-standin: mem0-app's pipeline on stand-ins shared by processes (SqliteMemory for mem0's
  Memory, lg_backends.SqliteStandIn for the tables), for the offline tests only; not measured.

The run directory is langgraphsys's, so judge.py judges it; the oracle is the policy on the
app back end and the lower kernel on MoobFS, where `judge --policy` gives the second judgement.
"""
import argparse
import json
import os
import secrets
import select
import sqlite3
import subprocess
import sys
import threading
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
MEMFW = os.path.join(HERE, "..", "memory-frameworks")
if MEMFW not in sys.path:
    sys.path.insert(1, MEMFW)
import langgraphsys as lgs  # noqa: E402
import lg_backends as lgb  # noqa: E402
import mem0_backends as mb  # noqa: E402
import memfw  # noqa: E402
import scenario as sc  # noqa: E402
from common import JsonLines, become, groups_of, now_ns, sleep_until  # noqa: E402

APP_SYSTEMS = ("mem0-app",)
MOOB_SYSTEMS = ("mem0-moobfs-post", "mem0-moobfs-pre")
TEST_SYSTEMS = ("mem0-standin",)
MEM0_SYSTEMS = APP_SYSTEMS + MOOB_SYSTEMS + TEST_SYSTEMS
DEFAULT_HYBRID = "mem0-moobfs-post"      # the maintainer's decision of 2026-12-30
PORT = 6333
READY_TIMEOUT_S = int(os.environ.get("MEM0FW_READY_TIMEOUT_S", "300"))  # the barrier's limit
TABLES = "mem0fw_app"                    # the application's tables, beside mem0's collection
STORES = {
    "mem0-app": "mem0.Memory on Qdrant (one Memory per process) with the LangGraph series' "
                "authorization; the application's tables in the Qdrant collection " + TABLES,
    "mem0-moobfs-post": "hybrid post: mem0 first, then each candidate's MoobFS file read as "
                        "the caller; Qdrant holds vectors, spaces, keys and paths only",
    "mem0-moobfs-pre": "hybrid pre: QUERY2 first, then mem0 on the readable keys; Qdrant "
                       "holds vectors, spaces, keys and paths only",
    "mem0-standin": "SqliteMemory and lg_backends.SqliteStandIn (offline tests only)"}


def is_app(system):
    return system not in MOOB_SYSTEMS


def mode_of(system):
    return system.rsplit("-", 1)[1]


def check(args):
    """Refuse what would write over something, or cannot run (module docstring)."""
    s = args.system
    if args.scale not in sc.SCALES:
        raise SystemExit(f"{s}: --scale is the scenario's, one of {sorted(sc.SCALES)}")
    if args.closed_loop:
        raise SystemExit(f"{s}: open loop only")
    if not args.out or os.path.exists(args.out):
        raise SystemExit("--out must name a new directory; the harness never writes over a run")
    if not args.state or os.path.exists(args.state):
        raise SystemExit(f"{s} needs --state naming a new directory (Qdrant's storage, mem0's "
                         "histories)")
    if getattr(args, "mem0_rank", None) and (s in TEST_SYSTEMS
                                             or not os.path.isdir(args.mem0_rank)):
        raise SystemExit("--mem0-rank must name the model cache of mem0_rank_fetch.py (not "
                         "for mem0-standin)")
    if s not in TEST_SYSTEMS and not (args.qdrant and os.access(args.qdrant, os.X_OK)):
        raise SystemExit(f"{s} needs --qdrant naming the Qdrant server's binary")
    if s in MOOB_SYSTEMS:
        if sys.platform != "linux" or os.geteuid() != 0:
            raise SystemExit(f"{s}: root on Linux only (use --dry-run elsewhere)")
        for d in ("lower", "mount"):
            v = getattr(args, d)
            if not v or not os.path.isdir(v) or os.listdir(v):
                raise SystemExit(f"--{d} must be an empty directory for {s}")


def print_plan(args):
    mems, muts, scheds = lgs.plan(args)
    ns = argparse.Namespace(framework="mem0", series=args.overlay, scale=args.scale,
                            seed=args.seed, duration=args.duration, rate=args.rate,
                            mut_rate=args.mut_rate, show=8)
    memfw.print_plan(ns, mems, muts, scheds)
    p = print
    p(f"  system {args.system}: {STORES[args.system]}")
    p("  Qdrant: a fresh server per run on 127.0.0.1 with a fresh API key, storage in --state; "
      + ("ranking option: fastembed bge-small (384 dimensions), BM25 and spaCy from "
         f"{args.mem0_rank}, offline" if getattr(args, "mem0_rank", None)
         else "embedder MockEmbeddings") + ", no LLM")
    p(f"  processes: {len(scheds)} agents and {len(sc.UIDS)} probers (period "
      f"{args.probe_period_ms:g} ms, window {args.probe_window_s:g} s), each with its own "
      + ("mem0 Memory, not changing user; the mutator with its own; oracle: the policy"
         if is_app(args.system) else
         "mem0 Memory, opened as root, then as its user; the mutator through one helper per "
         "uid and root (mem0_helper.py); oracle: the lower kernel"))
    p(f"  gate: every user's (space, kind) searches against the policy, {args.gate}")
    p("  would write: attrs.json initial.json gate.json run.json backend.json agents/<uid>.jsonl"
      " probes/<uid>.jsonl mutations.jsonl judgement.json leaks.jsonl misses.jsonl "
      "windows.jsonl rec/<system>/ (Linux: resources.jsonl)")
    p("  dry run: nothing written, nothing mounted, no process started")


# ---- the application's tables in Qdrant, and the stand-ins --------------------------------
class QdrantTables:
    """BaseStore's call shapes (put, get, delete, search on one exact namespace) for the
    application's tables, as points of the collection TABLES on the run's Qdrant server: one
    point per row, its id a UUID made from the namespace and the key, its payload {ns, key,
    value}, a one-dimensional vector Qdrant requires and nothing reads. Writes wait for the
    server (wait=true), so a row the mutator wrote is read by the next request."""

    def __init__(self, rest):
        self.rest = rest

    @staticmethod
    def _ns(namespace):
        return "\x1f".join(namespace)

    def _id(self, namespace, key):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "mem0fw:" + self._ns(namespace) + "\x1e"
                              + key))

    def setup(self):
        import qdrantsys
        try:
            self.rest.call("PUT", f"/collections/{TABLES}",
                           {"vectors": {"size": 1, "distance": "Dot"}})
        except qdrantsys.QdrantError as e:
            if e.status != 409:            # 409: made already (setup is idempotent)
                raise
        self.rest.call("PUT", f"/collections/{TABLES}/index?wait=true",
                       {"field_name": "ns", "field_schema": "keyword"})

    def put(self, namespace, key, value):
        self.rest.call("PUT", f"/collections/{TABLES}/points?wait=true", {"points": [
            {"id": self._id(namespace, key), "vector": [1.0],
             "payload": {"ns": self._ns(namespace), "key": key, "value": value}}]})

    def get(self, namespace, key):
        import qdrantsys
        try:
            p = self.rest.call("GET", f"/collections/{TABLES}/points/"
                               f"{self._id(namespace, key)}")
        except qdrantsys.QdrantError as e:
            if e.status == 404:
                return None
            raise
        return lgb._Item(namespace, key, p["payload"]["value"])

    def delete(self, namespace, key):
        self.rest.call("POST", f"/collections/{TABLES}/points/delete?wait=true",
                       {"points": [self._id(namespace, key)]})

    def search(self, namespace_prefix, *, filter=None, limit=10, offset=0):
        if filter:
            raise ValueError("the application's tables are searched without a filter")
        ns = self._ns(namespace_prefix)
        out, cur = [], None
        while True:
            body = {"filter": {"must": [{"key": "ns", "match": {"value": ns}}]},
                    "limit": 1024, "with_payload": True, "with_vector": False}
            if cur is not None:
                body["offset"] = cur
            r = self.rest.call("POST", f"/collections/{TABLES}/points/scroll", body)
            out += [lgb._Item(tuple(namespace_prefix), p["payload"]["key"],
                              p["payload"]["value"]) for p in r["points"]]
            cur = r.get("next_page_offset")
            if cur is None:
                break
        out.sort(key=lambda i: i.key)
        return out[offset:offset + limit]

    def close(self):
        self.rest.close()


class SqliteMemory:
    """mem0's Memory call shapes (add with infer=False, get, update, delete, search with
    filters, an in-list as "any of", close), with results shaped as mem0 2.2.1 returns them,
    over one sqlite3 file that several processes open: the offline tests' stand-in. Not mem0
    and not measured."""

    PROMOTED = ("user_id", "agent_id", "run_id", "role")

    def __init__(self, path):
        self.conn = sqlite3.connect(path, timeout=30, isolation_level=None,
                                    check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.conn.execute("CREATE TABLE IF NOT EXISTS points (id TEXT PRIMARY KEY, "
                              "user_id TEXT, data TEXT, md TEXT)")

    def add(self, text, *, user_id=None, metadata=None, infer=True):
        assert infer is False, "the series never asks mem0 to infer"
        mid = str(uuid.uuid4())
        with self.lock:
            self.conn.execute("INSERT INTO points VALUES (?, ?, ?, ?)",
                              (mid, user_id, text, json.dumps(metadata or {})))
        return {"results": [{"id": mid, "memory": text, "event": "ADD"}]}

    @staticmethod
    def _item(row):
        mid, user_id, data, md = row
        return {"id": mid, "memory": data, "user_id": user_id, "metadata": json.loads(md)}

    def get(self, mid):
        with self.lock:
            row = self.conn.execute("SELECT * FROM points WHERE id = ?", (mid,)).fetchone()
        return None if row is None else self._item(row)

    def update(self, mid, text=None, metadata=None):
        with self.lock:
            row = self.conn.execute("SELECT * FROM points WHERE id = ?", (mid,)).fetchone()
            if row is None:
                raise ValueError(mid)
            md = json.loads(row[3])
            md.update({k: v for k, v in (metadata or {}).items() if k not in self.PROMOTED})
            self.conn.execute("UPDATE points SET data = ?, md = ? WHERE id = ?",
                              (row[2] if text is None else text, json.dumps(md), mid))

    def delete(self, mid):
        with self.lock:
            self.conn.execute("DELETE FROM points WHERE id = ?", (mid,))

    def search(self, query, *, filters, top_k=20, threshold=0.1):
        assert query and "user_id" in filters
        with self.lock:
            rows = self.conn.execute("SELECT * FROM points WHERE user_id = ? ORDER BY id",
                                     (filters["user_id"],)).fetchall()
        hits = []
        for row in rows:
            it = self._item(row)
            md = it["metadata"]
            if all((md.get(k) in v) if isinstance(v, list) else md.get(k) == v
                   for k, v in filters.items() if k != "user_id"):
                hits.append(it)
        return {"results": hits[:top_k]}

    def close(self):
        self.conn.close()


class Mem0AppStore:
    """BaseStore's call shapes for lg_backends.StoreAclBackend over one process's mem0 Memory
    (the memories: namespace (space,), the space as mem0's user_id, the key in mem0's
    metadata) and its tables (namespace ("_app", ...)). A memory's mem0 id is found by a mem0
    search on its space and key, so that every process sees the same mapping without one of
    its own (mem0_backends.Mem0Store keeps it in memory, for one process)."""

    def __init__(self, memory, tables):
        self.m, self.tables = memory, tables

    def _find(self, space, key):
        r = self.m.search(key, filters={"user_id": space, "key": key}, top_k=2,
                          threshold=0.0)["results"]
        return r[0] if r else None

    def setup(self):
        if hasattr(self.tables, "setup"):
            self.tables.setup()

    def put(self, namespace, key, value):
        if namespace[0] == lgb.APP:
            return self.tables.put(namespace, key, value)
        space = namespace[0]
        cur = self._find(space, key)
        if cur is None:
            self.m.add(value.get("text") or key, user_id=space,
                       metadata=mb.metadata(key, value), infer=False)
        else:
            self.m.update(cur["id"], metadata=mb.metadata(key, value))

    def get(self, namespace, key):
        if namespace[0] == lgb.APP:
            return self.tables.get(namespace, key)
        cur = self._find(namespace[0], key)
        return None if cur is None else lgb._Item(namespace, key, mb.value_of(cur))

    def delete(self, namespace, key):
        if namespace[0] == lgb.APP:
            return self.tables.delete(namespace, key)
        cur = self._find(namespace[0], key)
        if cur is not None:
            self.m.delete(cur["id"])

    def search(self, namespace_prefix, *, filter=None, limit=10, offset=0):
        if namespace_prefix[0] == lgb.APP:
            return self.tables.search(namespace_prefix, filter=filter, limit=limit,
                                      offset=offset)
        space = namespace_prefix[0]
        flt = dict(filter or {})
        r = self.m.search(mb.query_text(flt), filters=dict(flt, user_id=space),
                          top_k=min(limit + offset, mb.QUERY_TOP), threshold=0.0)
        return [lgb._Item((space,), x["metadata"]["key"], mb.value_of(x))
                for x in r["results"]][offset:]

    def close(self):
        for x in (self.m, self.tables):
            if hasattr(x, "close"):
                x.close()


class HybridClient:
    """mem0_helper.Hybrid called in this process, which already runs as the agent's uid with
    its groups: the helper's search and get without the pipe (lg_backends.MoobClient's role)."""

    name = "moobfs"

    def __init__(self, hybrid):
        self.h = hybrid

    def query(self, uid, req, claimed=None):
        try:
            return self.h.search(req["space"], req["filter"], req["limit"]), None
        except OSError as e:
            import errno
            return [], errno.errorcode.get(e.errno, str(e.errno))

    def get(self, uid, path):
        try:
            return self.h.get(path)
        except OSError as e:
            import errno
            return errno.errorcode.get(e.errno, str(e.errno))

    def close(self):
        pass


# ---- the store of one process -------------------------------------------------------------
def endpoint():
    return f"127.0.0.1:{PORT}"


def histdir(state):
    return os.path.join(state, "hist")


def load_modules(system):
    """Import what the children need now, before any of them changes user: the test users
    cannot read the checkout or the venv. mem0's lazy imports (its NLP fallbacks) are walked
    too; no Memory is made here, so no connection crosses a fork."""
    import agents  # noqa: F401
    import judge  # noqa: F401
    import qdrantsys  # noqa: F401
    if system in TEST_SYSTEMS:
        return
    import mem0  # noqa: F401
    from mem0.embeddings.mock import MockEmbeddings  # noqa: F401
    from mem0.utils.entity_extraction import extract_entities
    from mem0.utils.lemmatization import lemmatize_for_bm25
    lemmatize_for_bm25("warm")
    extract_entities("warm")
    import mem0_helper  # noqa: F401
    if mem0_helper.IMPORT_ERROR:
        raise SystemExit(f"mem0 or moobfs not importable: {mem0_helper.IMPORT_ERROR}")


def open_backend(system, state, root=None, role="x", uid=None):
    """This process's own mem0 Memory and the back end over it. For a hybrid with uid, the
    Memory is made as root and the process then becomes uid (mem0_helper.main's order)."""
    if system in TEST_SYSTEMS:
        store = Mem0AppStore(SqliteMemory(os.path.join(state, "mem0.sqlite")),
                             lgb.SqliteStandIn(os.path.join(state, "tables.sqlite")))
        return lgs.Opened(lgb.StoreAclBackend(store), store)
    hist = os.path.join(histdir(state), f"history-{role}-{os.getpid()}.db")
    m = mb.make_memory(endpoint(), hist, os.environ.get("MEM0FW_QDRANT_KEY"))
    mb.warm(m)
    if is_app(system):
        import qdrantsys
        rest = qdrantsys.Rest("127.0.0.1", PORT, os.environ["MEM0FW_QDRANT_KEY"])
        store = Mem0AppStore(m, QdrantTables(rest))
        return lgs.Opened(lgb.StoreAclBackend(store), store)
    import mem0_helper as mh
    if uid:
        os.chown(hist, uid, groups_of(uid)[0])
        become(uid)
    return lgs.Opened(HybridClient(mh.Hybrid(root, mode_of(system), m)), m)


# ---- children ------------------------------------------------------------------------------
def signal_ready(ready_fd):
    os.write(ready_fd, b"r")
    os.close(ready_fd)


def run_agent(system, state, root, uid, schedule, t0_fd, ready_fd, out_path):
    """Forked child: the agent's open-loop schedule (latency from the scheduled start). The
    clock starts only when every child has its Memory: this one says it is ready, then reads
    t0 from t0_fd."""
    log = JsonLines(out_path)
    o = open_backend(system, state, root, f"agent{uid}", None if is_app(system) else uid)
    signal_ready(ready_fd)
    t0 = int(os.read(t0_fd, 64).decode())
    os.close(t0_fd)
    seen = []
    try:
        for t_off, req in schedule:
            sched = t0 + t_off
            sleep_until(sched)
            rec, seen = memfw.serve_request(o.backend, uid, req, sched, seen)
            log.write(rec)
    finally:
        log.close()
        o.close()


def run_prober(system, state, root, uid, cmd_fd, ready_fd, out_path, period_ns):
    """Forked child: agents.probe_loop with the scenario's narrowest search for each event,
    after saying it is ready (its Memory made)."""
    from agents import probe_loop
    log = JsonLines(out_path)
    o = open_backend(system, state, root, f"prober{uid}", None if is_app(system) else uid)
    signal_ready(ready_fd)
    try:
        probe_loop(lambda a: o.backend.query(uid, a["req"]), uid, cmd_fd, log, period_ns)
    finally:
        o.close()


def gate_as(system, state, root, uid, reqs):
    """Forked child: every (space, kind) search as uid, the whole answer."""
    o = open_backend(system, state, root, f"gate{uid}", None if is_app(system) else uid)
    try:
        out = []
        for space, kind in reqs:
            names, err = o.backend.query(uid, {"op": "Q2", "space": space,
                                               "filter": {"kind": kind}, "limit": 10**6})
            out.append([sorted(names), err])
        return out
    finally:
        o.close()


def first_memory(system, state):
    """In the harness's process, as root, before any fork: make one Memory, which creates
    mem0's collection (and its payload indexes) once, before many processes would race to, and
    imports what mem0 imports only when a Memory is made (its providers, the OpenAI and Qdrant
    clients): in the guest the checkout and the venv are read over the host's shared
    filesystem, and a child importing them itself took seconds (journal 0407). Then its
    clients are closed, so no connection crosses a fork."""
    o = open_backend(system, state, None, "setup")         # make_memory, then a search
    o.close()
    client = getattr(getattr(o.store, "vector_store", None), "client", None)
    if client is None and hasattr(o.store, "m"):
        client = getattr(getattr(o.store.m, "vector_store", None), "client", None)
    if client is not None:
        client.close()


def _app_setup(system, state, mems):
    o = open_backend(system, state, None, "setup")
    try:
        return o.backend.setup(mems)      # StoreAclBackend.setup makes the tables first
    finally:
        o.close()


# ---- the Qdrant server ---------------------------------------------------------------------
class Server:
    """The run's Qdrant server: started with a fresh key in os.environ (MEM0FW_QDRANT_KEY,
    inherited by every child and helper), its storage under --state/root (mode 0700)."""

    def __init__(self, qdrant_bin, state, say):
        import qdrantsys
        self.info = {"system": "mem0", "state": state}
        priv = os.path.join(state, "root")
        os.mkdir(priv, 0o700)
        key = secrets.token_hex(32)
        os.environ["MEM0FW_QDRANT_KEY"] = key
        out = subprocess.run([qdrant_bin, "--version"], check=True, capture_output=True,
                             text=True)
        self.info["qdrant_version"] = out.stdout.strip()
        env = {"PATH": "/usr/bin:/bin", "RUN_MODE": "production", "TZ": "Etc/UTC",
               "QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(PORT),
               "QDRANT__SERVICE__GRPC_PORT": str(PORT + 1),
               "QDRANT__SERVICE__API_KEY": key, "QDRANT__SERVICE__ENABLE_STATIC_CONTENT":
               "false", "QDRANT__TELEMETRY_DISABLED": "true",
               "QDRANT__STORAGE__STORAGE_PATH": os.path.join(priv, "storage"),
               "QDRANT__STORAGE__SNAPSHOTS_PATH": os.path.join(priv, "snapshots")}
        self.info["qdrant_env"] = {k: ("<secret>" if k.endswith("API_KEY") else v)
                                   for k, v in sorted(env.items())}
        t = now_ns()
        log = open(os.path.join(priv, "qdrant.log"), "w")
        self.proc = subprocess.Popen([qdrant_bin], cwd=priv, env=env, stdout=log, stderr=log,
                                     stdin=subprocess.DEVNULL)
        log.close()
        rest = qdrantsys.Rest("127.0.0.1", PORT, key)
        try:
            qdrantsys._wait_ready(rest, self.proc)
        except BaseException:
            self.stop()
            raise
        finally:
            rest.close()
        self.info["qdrant_ready_s"] = (now_ns() - t) / 1e9
        say(f"qdrant {self.info['qdrant_version']} ready on {endpoint()} in "
            f"{self.info['qdrant_ready_s']:.2f} s")

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.info["qdrant_exit"] = self.proc.wait(30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.info["qdrant_exit"] = self.proc.wait()
        return dict(self.info)


def versions():
    out = {}
    try:
        from importlib.metadata import version
        for p in ("mem0ai", "qdrant-client"):
            out[p] = version(p)
    except Exception:            # the offline tests run without mem0
        pass
    return out


# ---- one run -------------------------------------------------------------------------------
def run(args):
    import harness
    check(args)
    os.environ.setdefault("MEM0_TELEMETRY", "false")
    system, out, state = args.system, args.out, args.state
    if getattr(args, "mem0_rank", None):
        os.environ[mb.RANK_ENV] = os.path.abspath(args.mem0_rank)   # children, helpers
        mb.offline_env(os.environ[mb.RANK_ENV])                     # before any import
    os.makedirs(state)
    os.chmod(state, 0o755)
    os.environ.setdefault("MEM0_DIR", os.path.join(state, "mem0dir"))
    os.makedirs(histdir(state))
    os.chmod(histdir(state), 0o1777)     # SQLite's journal files next to each history
    load_modules(system)
    from judge import judge
    mems, muts, scheds = lgs.plan(args)
    os.makedirs(os.path.join(out, "agents"))
    os.makedirs(os.path.join(out, "probes"))
    log = open(os.path.join(out, "driver.log"), "a")

    def say(msg):
        line = f"{now_ns()} {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()
    server = root = mut = None
    mounted = False
    pol = sc.Policy(mems)
    try:
        if system not in TEST_SYSTEMS:
            server = Server(args.qdrant, state, say)
            t = now_ns()
            first_memory(system, state)
            say(f"mem0's collection made in {(now_ns() - t) / 1e9:.2f} s")
        if is_app(system):
            t = now_ns()
            harness.fork_json(_app_setup, system, state, mems)
            say(f"{system}: the application's tables and {len(mems)} memories stored in "
                f"{(now_ns() - t) / 1e9:.2f} s")

            def oracle_all(paths):
                return {u: [pol.readable(u, p) for p in paths] for u in sc.UIDS}
        else:
            subprocess.run(["mount", "-t", "moobfs_layer", "-o",
                            f"lower={args.lower},domain_depth=1", "none", args.mount],
                           check=True)
            mounted, root = True, args.mount
            src = os.path.join(HERE, "..", "..", "python", "src")
            os.environ["PYTHONPATH"] = os.pathsep.join(
                [src] + [x for x in [os.environ.get("PYTHONPATH")] if x])
            mut = mb.HybridBackend(root, args.lower, args.overlay, mode_of(system),
                                   endpoint(), histdir(state))       # helpers: 8 uids, root
            t = now_ns()
            mut.setup(mems)
            mut.ready()
            say(f"mounted moobfs_layer; {len(mems)} memories stored through the hybrid in "
                f"{(now_ns() - t) / 1e9:.2f} s")

            def oracle_all(paths):
                return mut.readable_all(paths, pol)
        with open(os.path.join(out, "attrs.json"), "w") as f:
            json.dump({p: memfw.typed_attrs(m["value"]) for p, m in mems.items()}, f)
        paths = sorted(mems)
        init = oracle_all(paths)
        initial = {u: [p for p, ok in zip(paths, init[u]) if ok] for u in sc.UIDS}
        with open(os.path.join(out, "initial.json"), "w") as f:
            json.dump({str(u): v for u, v in initial.items()}, f)
        disagreements = sum(1 for u in sc.UIDS
                            if initial[u] != [p for p in paths if pol.readable(u, p)])
        diffs = []
        t = now_ns()
        for u in sc.UIDS:
            reqs, want = lgs.gate_expected(mems, pol, u)
            got = harness.fork_json(gate_as, system, state, root, u, reqs)
            diffs += lgs.gate_differences(u, reqs, want, got)
        say(f"gate: {len(sc.SPACES) * len(sc.KINDS)} searches x {len(sc.UIDS)} users in "
            f"{(now_ns() - t) / 1e9:.1f} s, {len(diffs)} differ from the policy")
        with open(os.path.join(out, "gate.json"), "w") as f:
            json.dump({"differences": diffs, "mode": args.gate, "against": "policy"}, f,
                      indent=1)
        if diffs and args.gate == "stop":
            say("gate failed: no load for this system (ADR-0061 section 7); see gate.json")
            return 2
        info = _load(args, out, state, root, muts, scheds, pol, mut, oracle_all, say, harness,
                     server)
        info["oracle_policy_disagreements"] += disagreements
        with open(os.path.join(out, "run.json"), "w") as f:
            json.dump(info, f, indent=1, sort_keys=True)
    finally:
        if mut:
            mut.close()
        if mounted:
            subprocess.run(["umount", args.mount], check=False)
            say("unmounted")
        if server:
            binfo = server.stop()
            with open(os.path.join(out, "backend.json"), "w") as f:
                json.dump(binfo, f, indent=1, sort_keys=True)
            say(f"qdrant stopped, exit {binfo.get('qdrant_exit')}")
        log.close()
    s = judge(out)
    print(json.dumps({k: s[k] for k in ("system", "calls", "probes", "mutations", "leaks",
                                        "misses", "misses_by_refusal", "misses_static",
                                        "misses_after_change", "windows")}, indent=1))
    return 0


def _load(args, out, state, root, muts, scheds, pol, mut, oracle_all, say, harness, server):
    pids, pipes = {}, {}
    period = int(args.probe_period_ms * 1e6)
    window = int(args.probe_window_s * 1e9)
    system = args.system
    ready_r, ready_w = os.pipe()           # one byte from each child once its Memory is made
    for u in sc.UIDS:
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(w)
            os.close(ready_r)
            for _, ww in pipes.values():
                os.close(ww)
            harness._child(run_prober, system, state, root, u, r, ready_w,
                           os.path.join(out, "probes", f"{u}.jsonl"), period)
        os.close(r)
        pids[f"prober{u}"] = pid
        pipes[u] = (pid, w)
    agent_pids, t0_pipes = {}, {}
    for u, sched in scheds.items():
        tr, tw = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(tw)
            os.close(ready_r)
            for _, ww in pipes.values():
                os.close(ww)
            for ww in t0_pipes.values():
                os.close(ww)
            harness._child(run_agent, system, state, root, u, sched, tr, ready_w,
                           os.path.join(out, "agents", f"{u}.jsonl"))
        os.close(tr)
        agent_pids[u] = pid
        pids[f"agent{u}"] = pid
        t0_pipes[u] = tw
    os.close(ready_w)
    pids["mutator"] = os.getpid()
    if server is not None:
        pids["daemon-qdrant"] = server.proc.pid
    cpid = stop_w = None
    if sys.platform == "linux":
        from collector import run_collector
        if mut is not None:
            for u, h in mut.helpers.items():
                pids[f"helper{u}"] = h.pid
        stop_r, stop_w = os.pipe()
        cpid = os.fork()
        if cpid == 0:
            os.close(stop_w)
            harness._child(run_collector, pids, os.path.join(out, "resources.jsonl"), 1.0,
                           root, stop_r)
        os.close(stop_r)
    mo = open_backend(system, state, None, "mutator") if is_app(system) else None
    t = now_ns()
    want, got = len(sc.UIDS) + len(scheds), b""
    end = t + READY_TIMEOUT_S * 10**9
    while len(got) < want:
        left = (end - now_ns()) / 1e9
        if left <= 0 or not select.select([ready_r], [], [], left)[0]:
            say(f"children not ready after {READY_TIMEOUT_S} s")
            break                          # e.g. a child stuck or killed by the OOM killer
        b = os.read(ready_r, want)
        if not b:
            break                          # every child that was not ready has ended
        got += b
    os.close(ready_r)
    ready_s = (now_ns() - t) / 1e9
    t0 = now_ns() + 10**9
    for tw in t0_pipes.values():
        try:
            os.write(tw, str(t0).encode())
        except BrokenPipeError:            # that agent has ended
            pass
        os.close(tw)
    if len(got) < want:
        say(f"only {len(got)} of {want} children became ready; the load runs without the rest")
    say(f"load starts at t0={t0}: {len(scheds)} agents, {len(muts)} events; children ready "
        f"{ready_s:.2f} s after the forks")
    lost = []

    def notify(uid, ev):
        try:
            os.write(pipes[uid][1], (json.dumps(ev) + "\n").encode())
        except BrokenPipeError:
            lost.append(ev["ev"])
    try:
        n_events, disagreements = lgs.run_mutator(mo.backend if mo else mut, pol, oracle_all,
                                                  muts, t0,
                                                  os.path.join(out, "mutations.jsonl"),
                                                  notify, window)
    finally:
        if mo:
            mo.close()
    for u, pid in agent_pids.items():
        _, status = os.waitpid(pid, 0)
        if status:
            say(f"agent {u} exited with status {status}")
    t_end = now_ns()
    drain = window if args.drain_s is None else int(args.drain_s * 1e9)
    for u, (pid, w) in pipes.items():
        try:
            os.write(w, (json.dumps({"stop": True, "cut": t_end + drain}) + "\n").encode())
        except BrokenPipeError:
            say(f"prober of {u} had already ended")
    for u, (pid, w) in pipes.items():
        _, status = os.waitpid(pid, 0)
        if status:
            say(f"prober {u} exited with status {status}")
        os.close(w)
    if cpid:
        os.close(stop_w)
        os.waitpid(cpid, 0)
    info = {"system": system, "framework": "mem0", "store": STORES[system],
            "framework_versions": versions(),
            "embedder": mb.embedder_name() if system not in TEST_SYSTEMS
            else "none (stand-in)", "ranking": bool(mb.rank_cache()),
            "llm": "none (NoLLM)", "infer": False,
            "read_path": None if is_app(system) else mode_of(system),
            "qdrant": None if server is None else server.info.get("qdrant_version"),
            "qdrant_api_key": server is not None,
            "scale": args.scale, "series": args.overlay, "overlay": args.overlay,
            "seed": args.seed, "agents": len(scheds), "rate_per_agent": args.rate,
            "closed_loop": False, "open_loop": True, "duration_s": args.duration,
            "mutation_rate": args.mut_rate, "probe_period_ns": period,
            "probe_window_ns": window, "t0": t0, "load_end": t_end, "t_end": t_end + drain,
            "users": sc.UIDS, "agent_uids": list(scheds), "gate": args.gate,
            "requests": {str(u): len(s) for u, s in scheds.items()},
            "planned_mutations": len(muts), "probe_events": n_events, "events_lost": lost,
            "oracle": "policy" if is_app(system) else "lower kernel",
            "oracle_policy_disagreements": disagreements,
            "uname": " ".join(os.uname()), "python": sys.version.split()[0],
            "children_ready_s": ready_s, "children_ready": len(got)}
    with open(os.path.join(out, "run.json"), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
    say(f"load ended after {(t_end - t0) / 1e9:.1f} s; probers drained")
    return info
