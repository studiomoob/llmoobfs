#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One helper process of mem0_backends.HybridBackend (ADR-0064 phase 4, journal 0401): the
protocol of helper.py (search, get, store.put, store.delete, chmod, setfacl, setfacl-x, oracle,
setup), with mem0 for the vectors and one MoobFS file per memory for the metadata and the
permission.

    mem0_helper.py UID ROOT LOWER SERIES MODE QDRANT HISTDIR

MODE is post, the default since the maintainer's decision of 2026-12-30 (mem0 first, then
each candidate's file read as UID and its metadata matched), pre, kept as a measured
alternative (QUERY2 first, then mem0 on the readable keys), or check, post's order with
moobfs.Domain.readable in place of reading each file (ADR-0067 step 1, journal 0413: each
candidate opened as UID and closed, its metadata matched on its attributes, at most 4096 per
call), for step 1's measurement. QDRANT is host:port; MEM0FW_QDRANT_KEY, if set, is its API key.
HISTDIR holds mem0's SQLite history, one file per helper process. Started as root: the modules
are imported and mem0 is set up (its collection, its history file, given to UID) before the
process becomes UID with its groups. Linux only.

The file <space>/<key>.json holds {"value": {key, kind, topic, importance, writer, text,
mem0_id}, "created_at", "updated_at"}, published with moobfs.publish under the attributes
user.moob.v.<field> (importance as a double, as MoobStore writes it; not the text), so the
judge's typed terms on v.kind and v.topic name the same files as in the LangGraph series.

Text and metadata only in the files (the maintainer's decision of 2026-12-30, journal 0401):
mem0's point holds the vector, the space as mem0's user_id, the key, and as its text (mem0's
`data`, which mem0 needs non-empty) the memory's path, not its text. The vector is still
computed from the text: FileText, set as the instance's embedder, embeds the text a pending
write names instead of the path. mem0's own bookkeeping (hash, timestamps, the lemmatized
`data`, the role) is computed from the path. Since the metadata is not in Qdrant, the filter
is the file's: pre asks QUERY2, post reads each candidate's file as the caller, check asks
Domain.readable with the filter as terms.
"""
import errno
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenario as sc  # noqa: E402

try:
    from moobfs import Domain, Term, Value, publish  # noqa: E402
    import mem0_backends as mb  # noqa: E402
    IMPORT_ERROR = None
except ImportError as e:            # reported to the parent on the first request
    IMPORT_ERROR = str(e)

ATTR_FIELDS = ("kind", "topic", "importance", "writer", "mem0_id")
READABLE_MAX = 4096     # moobfs.Domain.readable's batch limit (ADR-0067's decision)


def become(uid):
    gids = sc.groups_of(uid)
    os.setgroups(gids)
    os.setgid(gids[0])
    os.setuid(uid)
    if os.getuid() != uid or os.geteuid() != uid:
        raise SystemExit(f"could not become uid {uid}")


def code(e):
    return errno.errorcode.get(e.errno, str(e.errno))


def split(path):
    space, rest = path.split("/", 1)
    return space, rest[:-len(".json")]


def attrs_of(meta):
    out = {}
    for k in ATTR_FIELDS:
        v = meta.get(k)
        if isinstance(v, bool) or v is None:
            continue
        out["v." + k] = float(v) if isinstance(v, (int, float)) else v
    return out


class FileText:
    """An embedder for mem0 that embeds, for a path a pending write names, the memory's text
    instead of the path (module docstring); anything else (a search's query) as given."""

    def __init__(self, inner, texts):
        self.inner, self.texts = inner, texts

    def embed(self, text, memory_action=None):
        return self.inner.embed(self.texts.get(text, text), memory_action)

    def __getattr__(self, name):
        return getattr(self.inner, name)


def unique(paths):
    """paths without repeats, in order: two mem0 points can name one file (an orphan left by
    a crashed write, journal 0407), and a search names each file once."""
    seen = set()
    return [p for p in paths if not (p in seen or seen.add(p))]


def terms_of(flt):
    """The filter as typed terms on the attributes publish() wrote: pre's and check's."""
    return [Term("v." + k, "==", v) for k, v in sorted(flt.items())]


def matches(value, flt):
    return all(value.get(k) == v for k, v in flt.items())


class Hybrid:
    """The hybrid store as one uid sees it. memory is a mem0 Memory (or a stand-in)."""

    def __init__(self, root, mode, memory):
        self.root, self.mode, self.m = root, mode, memory
        self.texts = {}
        if not isinstance(getattr(memory, "embedding_model", None), FileText):
            memory.embedding_model = FileText(getattr(memory, "embedding_model", None),
                                              self.texts)

    def _file(self, path):
        return os.path.join(self.root, path)

    def _read(self, path):
        with open(self._file(path), "rb") as f:
            return json.loads(f.read())

    def _publish(self, path, meta, created=None):
        space, key = split(path)
        now = datetime.now(timezone.utc).isoformat()
        doc = {"value": meta, "created_at": created or now, "updated_at": now}
        d = os.path.join(self.root, space)
        publish(d, key + ".json", json.dumps(doc).encode(), attrs_of(meta), domain=d,
                replace=True)

    # -- writes ---------------------------------------------------------------------------
    def _vector(self, path, text, call):
        """Run call (a mem0 add or update whose text is path) with the vector of text."""
        self.texts[path] = text
        try:
            return call()
        finally:
            self.texts.pop(path, None)

    def _points_of(self, space, key):
        """mem0's points that name key in space (normally none before a create)."""
        r = self.m.search(key, filters={"user_id": space, "key": key}, top_k=100,
                          threshold=0.0)
        return [x["id"] for x in r["results"]]

    def create(self, path, value):
        """mem0 first, the file last. A point already naming this key is normally an orphan of
        a create that crashed between the two steps (or of a forget that crashed after removing
        the file); it is deleted before the new point is added, so that a retried create leaves
        one point per key (the maintainer's decision of 2026-12-31, journal 0407). A live key's
        point is replaced the same way, and the file, written last, names the new one."""
        space, key = split(path)
        text = value.get("text") or key
        for mid in self._points_of(space, key):
            self.m.delete(mid)
        r = self._vector(path, text, lambda: self.m.add(
            path, user_id=space, metadata={"key": key}, infer=False))
        meta = dict(mb.metadata(key, value), text=text, mem0_id=r["results"][0]["id"])
        self._publish(path, meta)
        return meta

    def update(self, path, merge):
        doc = self._read(path)
        meta = dict(doc["value"], **merge)
        if "text" in merge:            # the scenario's updates change metadata only
            self._vector(path, meta["text"], lambda: self.m.update(meta["mem0_id"], text=path))
        self._publish(path, meta, created=doc["created_at"])

    def forget(self, path):
        doc = self._read(path)
        os.unlink(self._file(path))
        self.m.delete(doc["value"]["mem0_id"])

    # -- reads ----------------------------------------------------------------------------
    def search(self, space, flt, limit):
        d = os.path.join(self.root, space)
        if self.mode == "pre":
            keys = []
            for m in Domain(d).query(*terms_of(flt)):
                rel = m.path or ""
                if rel.endswith(".json") and "/" not in rel and not rel.startswith(".tmp."):
                    keys.append(rel[:-len(".json")])
            if not keys:
                return []
            want, top = min(limit, len(keys)), limit
            while True:
                r = self.m.search(mb.query_text(flt), filters={"user_id": space, "key": keys},
                                  top_k=top, threshold=0.0)
                out = unique([sc.path_of(space, x["metadata"]["key"]) for x in r["results"]])
                if len(out) >= want or len(r["results"]) < top or top >= mb.QUERY_TOP:
                    return out[:limit]
                top = min(top * 2, mb.QUERY_TOP)      # duplicates took places: ask for more
        fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)    # EACCES for a space the caller
        os.close(fd)                                     # may not enter, as QUERY2
        r = self.m.search(mb.query_text(flt), filters={"user_id": space},
                          top_k=mb.QUERY_TOP, threshold=0.0)
        if self.mode == "check":
            return self._checked(d, space, r["results"], flt, limit)
        out = []
        for x in r["results"]:
            p = sc.path_of(space, x["metadata"]["key"])
            if p in out:                                 # a second point for one file
                continue
            try:
                doc = self._read(p)                      # opened as the caller
            except (OSError, ValueError):
                continue
            if not matches(doc["value"], flt):
                continue
            out.append(p)
            if len(out) == limit:
                break
        return out

    def _checked(self, d, space, results, flt, limit):
        """check: mem0's candidates in its order, one file each, asked of Domain.readable in
        chunks of limit, then doubling up to READABLE_MAX, until limit of them are readable
        and match (post stops at the same point, one file at a time). The Domain is made with
        backend="scan" only to spare its statfs: readable() asks neither the module nor the
        index."""
        cands = unique([sc.path_of(space, x["metadata"]["key"]) for x in results])
        dom, terms = Domain(d, backend="scan"), terms_of(flt)
        out, i, n = [], 0, max(1, min(limit, READABLE_MAX))
        while i < len(cands) and len(out) < limit:
            chunk = cands[i:i + n]
            bits = dom.readable([split(p)[1] + ".json" for p in chunk], terms)
            out += [p for p, ok in zip(chunk, bits) if ok]
            i, n = i + n, min(n * 2, READABLE_MAX)
        return out[:limit]

    def get(self, path):
        try:
            doc = self._read(path)
        except FileNotFoundError:
            return "ENOENT"
        return None if self.m.get(doc["value"]["mem0_id"]) else "ENOENT"

    # -- setup (root) ---------------------------------------------------------------------
    def setup(self, series, mems):
        for space in sc.SPACES:
            uid, gid, dmode, _ = sc.layout(space, series)
            d = os.path.join(self.root, space)
            os.mkdir(d)
            os.chown(d, uid, gid)
            os.chmod(d, dmode)
        for path, m in sorted(mems.items()):
            self.create(path, m["value"])
            uid, gid, _, fmode = sc.layout(m["space"], series)
            os.chown(self._file(path), m["owner"], gid)
            os.chmod(self._file(path), fmode)
        return len(mems)


def lower_readable(lower, rel):
    try:
        with open(os.path.join(lower, rel), "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def serve(h, root, lower, series):
    for line in sys.stdin:
        msg = json.loads(line)
        do = msg["do"]
        r = {}
        try:
            if h is None:
                r = {"fatal": f"mem0 or moobfs not importable: {IMPORT_ERROR}"}
            elif do == "setup":
                r = {"n": h.setup(series, msg["mems"])}
            elif do == "search":
                r = {"names": h.search(msg["space"], msg["filter"], msg["limit"]), "err": None}
            elif do == "get":
                r = {"err": h.get(msg["path"])}
            elif do == "store.put":
                if "merge" in msg["args"]:
                    h.update(msg["path"], msg["args"]["merge"])
                else:
                    h.create(msg["path"], msg["args"]["value"])
            elif do == "store.delete":
                h.forget(msg["path"])
            elif do == "chmod":
                os.chmod(os.path.join(root, msg["path"]), msg["args"]["mode"])
            elif do in ("setfacl", "setfacl-x"):
                flag = "-m" if do == "setfacl" else "-x"
                subprocess.run(["setfacl", flag, msg["args"]["entry"],
                                os.path.join(root, msg["path"])], check=True,
                               capture_output=True)
            elif do == "oracle":
                r = {"readable": [lower_readable(lower, p) for p in msg["paths"]]}
            else:
                r = {"fatal": f"unknown request {do}"}
        except OSError as e:
            r = {"err": code(e), "names": []}
        except subprocess.CalledProcessError as e:
            r = {"err": "EPERM", "detail": e.stderr.decode(errors="replace")[:200]}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


def main():
    uid, root, lower, series, mode, qdrant, histdir = sys.argv[1:8]
    uid = int(uid)
    h = None
    if IMPORT_ERROR is None:
        hist = os.path.join(histdir, f"history-{uid}-{os.getpid()}.db")
        m = mb.make_memory(qdrant, hist, os.environ.get("MEM0FW_QDRANT_KEY"))
        mb.warm(m)
        if uid:
            os.chown(hist, uid, sc.groups_of(uid)[0])
        h = Hybrid(root, mode, m)
    if uid:
        become(uid)
    serve(h, root, lower, series)


if __name__ == "__main__":
    main()
