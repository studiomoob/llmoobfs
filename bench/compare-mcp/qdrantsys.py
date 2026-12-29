# SPDX-License-Identifier: GPL-2.0-only
"""The `qdrant` back end of the comparison harness (ADR-0061 sections 5 and 6 (c), phase 4,
journal 0391): a Qdrant server on loopback, a root sync agent that follows the lower and keeps
one collection, and a query broker on a Unix socket that adds the caller's uid to every request.
Standard library only (http.client for Qdrant's REST API, ctypes for fanotify and
open_by_handle_at); nothing here needs Linux except the sync agent and start(), so the offline
tests use the rest, against a stand-in for Qdrant's HTTP server, on any machine.

The collection `files` (section 6 (c)): one point per file, its id the file's inode, a constant
4-dimensional vector (similarity is out of scope, section 11) and a payload of
    path, dir, domain, anc (every ancestor directory, "ns6", "ns6/a03", ...: Q4's subtree as a
    keyword match on path components), the string attributes under their own names (kind,
    namespace, agent, tags, memory_id), tags_pfx (every prefix of the string `tags`: Q4's
    prefix as a keyword match), created (the decoded time, for order_by), present (the names
    of every attribute the file has, for `exists`), ino, and readers: the uids, as keywords,
    that can reach and read the file, computed by the sync agent with the kernel's POSIX rule
    (as `sql-root`'s broker evaluates it, journal 0388) and expanded over group membership.
Every directory is a point too (entry "dir", no readers, so no query of the mix matches it),
whose `openers` are the uids that may open it as a domain (search on the root, read on the
directory): the broker needs it to refuse a domain with EACCES, as the floor's open() does.

Payload indexes: keyword on readers, openers, domain, kind, namespace, agent, tags, tags_pfx,
memory_id, path, anc, present, entry; integer on created, which order_by needs.

The sync agent (root) marks the lower's filesystem with fanotify (FAN_MARK_FILESYSTEM,
FAN_REPORT_DFID_NAME), then scans the tree, then treats every event as a hint naming a path
whose points are made equal to the disk (journal 0092); a directory's event recomputes its whole
subtree (a directory chmod changes the readers below it). Writes use wait=true, so an
acknowledged update is visible to the next scroll. A queue overflow is a full rescan, counted.

The broker (root) reads the caller's uid from SO_PEERCRED, never from the request, and builds
every Qdrant request itself, with `must: readers = <peer uid>` (and `domain = <dom>`) in its
filter; Qdrant listens on 127.0.0.1 only and requires an API key that only root can read.
"""
import ctypes
import errno
import http.client
import json
import os
import secrets
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
import traceback

from common import T_INT64, T_STRING, T_TIME, UIDS, XATTR_PREFIX, decode, groups_of, now_ns

COLLECTION = "files"
VECTOR = [1.0, 0.0, 0.0, 0.0]
PREFIX_ATTRS = ("tags",)
RESERVED = ("path", "dir", "domain", "anc", "readers", "openers", "entry", "ino", "present",
            "tags_pfx")
KEYWORD_INDEXES = ("readers", "openers", "domain", "kind", "namespace", "agent", "tags",
                   "tags_pfx", "memory_id", "path", "anc", "present", "entry")
INTEGER_INDEXES = ("created",)
ACL_XATTR = "system.posix_acl_access"
PAGE = 1024           # points per scroll when the caller asked for the whole answer
UPSERT_BATCH = 256


# ---- Qdrant's REST API -----------------------------------------------------------------------
class QdrantError(Exception):
    def __init__(self, status, body):
        super().__init__(f"Qdrant answered {status}: {body[:300]!r}")
        self.status = status


class Rest:
    """One keep-alive HTTP connection to Qdrant, with the API key."""

    def __init__(self, host, port, api_key, timeout=60):
        self.host, self.port, self.key, self.timeout = host, port, api_key, timeout
        self.conn = None
        self.requests = 0

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
        headers = {"api-key": self.key, "content-type": "application/json"}
        for attempt in (0, 1):
            if self.conn is None:
                self.conn = http.client.HTTPConnection(self.host, self.port,
                                                       timeout=self.timeout)
            try:
                self.conn.request(method, path, body=data, headers=headers)
                resp = self.conn.getresponse()
                raw = resp.read()
                break
            except (http.client.HTTPException, ConnectionError):
                self.conn.close()
                self.conn = None
                if attempt:
                    raise
        self.requests += 1
        if resp.status != 200:
            raise QdrantError(resp.status, raw)
        return json.loads(raw)["result"]

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None


def create_collection(rest):
    rest.call("PUT", f"/collections/{COLLECTION}",
              {"vectors": {"size": len(VECTOR), "distance": "Dot"}})
    for f in KEYWORD_INDEXES:
        rest.call("PUT", f"/collections/{COLLECTION}/index?wait=true",
                  {"field_name": f, "field_schema": "keyword"})
    for f in INTEGER_INDEXES:
        rest.call("PUT", f"/collections/{COLLECTION}/index?wait=true",
                  {"field_name": f, "field_schema": "integer"})


def upsert(rest, points):
    for i in range(0, len(points), UPSERT_BATCH):
        rest.call("PUT", f"/collections/{COLLECTION}/points?wait=true",
                  {"points": points[i:i + UPSERT_BATCH]})


def delete_where(rest, flt):
    rest.call("POST", f"/collections/{COLLECTION}/points/delete?wait=true", {"filter": flt})


def scroll(rest, flt, limit, offset=None, order_by=None, payload=("path",)):
    body = {"filter": flt, "limit": limit, "with_payload": list(payload), "with_vector": False}
    if offset is not None:
        body["offset"] = offset
    if order_by is not None:
        body["order_by"] = order_by
    r = rest.call("POST", f"/collections/{COLLECTION}/points/scroll", body)
    return r["points"], r.get("next_page_offset")


def kw(key, value):
    return {"key": key, "match": {"value": value}}


# ---- the POSIX rule (fs/namei.c acl_permission_check, fs/posix_acl.c posix_acl_permission of
# Linux 7.3.4, as sql-root's broker applies it, journal 0388) -------------------------------------
ACL_USER_OBJ, ACL_USER, ACL_GROUP_OBJ, ACL_GROUP, ACL_MASK, ACL_OTHER = 1, 2, 4, 8, 0x10, 0x20
MAY_EXEC, MAY_READ = 1, 4


def parse_acl(raw):
    """[(tag, perm, id)] of a system.posix_acl_access value (version 2), or None."""
    if not raw or len(raw) < 4 or struct.unpack_from("<I", raw)[0] != 2:
        return None
    return [struct.unpack_from("<HHI", raw, off) for off in range(4, len(raw) - 7, 8)]


def may(cuid, groups, perm, want):
    """The kernel's decision for a caller without capabilities on an inode perm = (uid, gid,
    mode, raw ACL or None): the owner gets the owner bits; else, when the mode has group bits
    and the inode an ACL, the ACL decides (named users and groups masked; a matching group entry
    that does not grant denies); else the group bits for a member, the other bits for the rest."""
    uid, gid, mode, acl = perm
    if cuid == uid:
        return (want & ~(mode >> 6)) & 7 == 0
    ents = parse_acl(acl) if acl and mode & 0o070 else None
    if ents:
        mask = next((p for t, p, _ in ents if t == ACL_MASK), 7)
        for t, p, i in ents:
            if t == ACL_USER and i == cuid:
                return (p & mask & want) == want
        found = False
        for t, p, i in ents:
            if (t == ACL_GROUP_OBJ and gid in groups) or (t == ACL_GROUP and i in groups):
                found = True
                if (p & want) == want and (mask & want) == want:
                    return True
        if found:
            return False
        other = next((p for t, p, _ in ents if t == ACL_OTHER), 0)
        return (other & want) == want
    bits = mode >> 3 if gid in groups else mode
    return (want & ~bits) & 7 == 0


def parent(path):
    return path.rsplit("/", 1)[0] if "/" in path else ""


def ancestors(path):
    """The directories from the domain down to path's parent ("ns6", "ns6/a03")."""
    parts = path.split("/")
    return ["/".join(parts[:i]) for i in range(1, len(parts))]


class Readers:
    """Who can reach what, from the copied permissions of the directories ({path: perm}, ""
    the root): a file needs search on the root, read and search on every directory from its
    domain to its parent (what the floor's walk lists), and read on itself."""

    def __init__(self, dirs, uids=UIDS):
        self.dirs, self.uids = dirs, list(uids)
        self.groups = {u: set(groups_of(u)) for u in self.uids}
        self.memo = {}

    def forget(self):
        self.memo.clear()

    def _may(self, u, d, want):
        p = self.dirs.get(d)
        return p is not None and may(u, self.groups[u], p, want)

    def dir_ok(self, u, d):
        k = (u, d)
        r = self.memo.get(k)
        if r is None:
            if d == "":
                r = self._may(u, "", MAY_EXEC)
            else:
                r = self.dir_ok(u, parent(d)) and self._may(u, d, MAY_READ | MAY_EXEC)
            self.memo[k] = r
        return r

    def of_file(self, path, perm):
        d = parent(path)
        return [str(u) for u in self.uids
                if self.dir_ok(u, d) and may(u, self.groups[u], perm, MAY_READ)]

    def openers(self, d):
        return [str(u) for u in self.uids
                if self._may(u, "", MAY_EXEC) and self._may(u, d, MAY_READ)]


def file_point(ino, path, perm, attrs, readers):
    """The point of one file; attrs is {name: raw bytes} of its user.moob.* attributes."""
    pl = {"entry": "file", "path": path, "dir": parent(path), "domain": path.split("/", 1)[0],
          "anc": ancestors(path), "ino": ino, "readers": readers.of_file(path, perm),
          "present": sorted(attrs)}
    for name, raw in attrs.items():
        if name in RESERVED:
            continue
        d = decode(raw)
        if d is None:
            continue
        t, v = d
        if t == T_STRING:
            pl[name] = v
            if name in PREFIX_ATTRS:
                pl[f"{name}_pfx"] = [v[:i] for i in range(1, len(v) + 1)]
        elif name == "created" and t in (T_TIME, T_INT64):
            pl[name] = v
    return {"id": ino, "vector": VECTOR, "payload": pl}


def dir_point(ino, path, readers):
    return {"id": ino, "vector": VECTOR,
            "payload": {"entry": "dir", "path": path, "domain": path.split("/", 1)[0],
                        "anc": ancestors(path), "ino": ino, "openers": readers.openers(path)}}


# ---- the broker's translation of the mix -------------------------------------------------------
class Refused(Exception):
    def __init__(self, err):
        super().__init__(os.strerror(err))
        self.errno = err


def build_filter(uid, domain, terms, scope=None):
    """The Qdrant filter of one query of the mix for caller uid: the caller's uid in readers is
    always the first condition (section 6 (c)); the request's terms after it."""
    must = [kw("readers", str(uid)), kw("domain", domain), kw("entry", "file")]
    if scope:
        must.append(kw("anc", f"{domain}/{scope}"))
    for name, op, t, v in terms:
        if op == "exists":
            must.append(kw("present", name))
        elif t != "s":
            raise Refused(errno.EINVAL)
        elif op == "==":
            must.append(kw(name, v))
        elif op == "prefix":
            if name not in PREFIX_ATTRS or not v:
                raise Refused(errno.EINVAL)
            must.append(kw(f"{name}_pfx", v))
        else:
            raise Refused(errno.EINVAL)
    return {"must": must}


def answer(rest, uid, req):
    """One request ({dom, terms, order, limit, cursor, scope}, never a uid) for caller uid, as
    {"names", "cursor"} or {"err": errno}. Unordered answers go by point id (the inode), as the
    floor's; Q3's order is created descending, ties by inode descending, as the floor's."""
    try:
        dom = req["dom"]
        pts, _ = scroll(rest, {"must": [kw("entry", "dir"), kw("path", dom)]}, 1,
                        payload=("openers",))
        if not pts:
            return {"err": errno.ENOENT}
        if str(uid) not in pts[0]["payload"].get("openers", []):
            return {"err": errno.EACCES}
        flt = build_filter(uid, dom, req.get("terms") or [], req.get("scope"))
        order, limit, cursor = req.get("order"), req.get("limit"), req.get("cursor")
        if order:
            if order[0] != "created" or cursor is not None or not limit:
                raise Refused(errno.EINVAL)
            return {"names": _ordered(rest, flt, bool(order[2]), int(limit)), "cursor": None}
        if limit is None:
            names, off = [], cursor
            while True:
                pts, off = scroll(rest, flt, PAGE, off)
                names += [p["payload"]["path"] for p in pts]
                if off is None:
                    return {"names": names, "cursor": None}
        pts, off = scroll(rest, flt, int(limit), cursor)
        return {"names": [p["payload"]["path"] for p in pts], "cursor": off}
    except Refused as e:
        return {"err": e.errno}


def _ordered(rest, flt, desc, limit):
    """The first limit points by (created, inode), exact at the boundary: order_by does not say
    how it breaks ties, so every point that has the boundary's value is fetched and sorted."""
    pl = ("path", "created", "ino")
    pts, _ = scroll(rest, flt, limit,
                    order_by={"key": "created", "direction": "desc" if desc else "asc"},
                    payload=pl)
    if len(pts) < limit:
        tail = pts
        head = []
    else:
        c = pts[-1]["payload"]["created"]
        head = [p for p in pts if p["payload"]["created"] != c]
        # match, not range: with Qdrant 1.21.0 a range of gte = lte = c missed points whose
        # nanosecond time c is above 2^53, as if its bounds were 64-bit floats (journal 0391);
        # match on an integer index compares integers
        tied = {"must": flt["must"] + [kw("created", c)]}
        tail, off = [], None
        while True:
            got, off = scroll(rest, tied, PAGE, off, payload=pl)
            tail += got
            if off is None:
                break
    key = lambda p: (p["payload"]["created"], p["payload"]["ino"])  # noqa: E731
    out = sorted(head, key=key, reverse=desc) + sorted(tail, key=key, reverse=desc)
    return [p["payload"]["path"] for p in out[:limit]]


# ---- the broker's socket (root) ------------------------------------------------------------------
def peer_uid(conn):
    _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                    struct.calcsize("3i")))
    return uid


def _serve_conn(conn, endpoint):
    uid = peer_uid(conn)
    rest = Rest(*endpoint)
    f = conn.makefile("rwb")
    try:
        for line in f:
            try:
                resp = answer(rest, uid, json.loads(line))
            except (ValueError, KeyError, TypeError) as e:
                resp = {"err": errno.EINVAL, "msg": str(e)}
            except QdrantError as e:
                resp = {"err": errno.EIO, "msg": str(e)}
            f.write(json.dumps(resp, separators=(",", ":")).encode() + b"\n")
            f.flush()
    finally:
        rest.close()


class Stop(Exception):
    pass


def _on_term(signum, frame):
    raise Stop()


def _write_stats(path, stats):
    with open(path, "w") as f:
        json.dump(stats, f, indent=1, sort_keys=True)


def serve_broker(endpoint, sock_path, stats_path, ready):
    """Forked child, root: the broker; one forked child per connection, each with its own HTTP
    connection to Qdrant."""
    signal.signal(signal.SIGTERM, _on_term)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(sock_path)
    os.chmod(sock_path, 0o666)
    srv.listen(128)
    os.write(ready, b"ready\n")
    os.close(ready)
    children, stats = set(), {"role": "broker", "connections": 0}
    try:
        while True:
            conn, _ = srv.accept()
            stats["connections"] += 1
            pid = os.fork()
            if pid == 0:
                signal.signal(signal.SIGTERM, signal.SIG_DFL)
                srv.close()
                try:
                    _serve_conn(conn, endpoint)
                except Exception:          # noqa: BLE001 - printed, the connection ends
                    traceback.print_exc()
                os._exit(0)
            conn.close()
            children.add(pid)
            while children:
                done, _ = os.waitpid(-1, os.WNOHANG)
                if not done:
                    break
                children.discard(done)
    except Stop:
        pass
    finally:
        for pid in children:
            try:
                os.kill(pid, signal.SIGTERM)
                os.waitpid(pid, 0)
            except (ProcessLookupError, ChildProcessError):
                pass
        _write_stats(stats_path, stats)


class Client:
    """The agents' side (backends.SYSTEMS["qdrant"]): one broker connection per process; the
    request carries no identity."""
    name = "qdrant"
    state = None

    def __init__(self, root):
        if Client.state is None:
            raise SystemExit("qdrant: no state directory (qdrantsys.configure)")
        self.tree = root            # Q6 and R: the lower, as the floor's (agents.run_agent)
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(os.path.join(Client.state, "sock", "broker.sock"))
        self.f = self.s.makefile("rwb")

    def query(self, domain, terms, order=None, limit=None, cursor=None, scope=None):
        req = {"dom": domain, "terms": terms, "order": order, "limit": limit,
               "cursor": cursor, "scope": scope}
        self.f.write(json.dumps(req, separators=(",", ":")).encode() + b"\n")
        self.f.flush()
        line = self.f.readline()
        if not line:
            raise OSError(errno.ECONNRESET, "the broker closed the connection")
        resp = json.loads(line)
        if "err" in resp:
            raise OSError(resp["err"], os.strerror(resp["err"]))
        return resp["names"], resp["cursor"]


def configure(state):
    """The state directory (set by the harness, as root, before any fork)."""
    Client.state = state


# ---- the sync agent (root, Linux) ----------------------------------------------------------------
FAN_ATTRIB, FAN_MOVED_FROM, FAN_MOVED_TO = 0x4, 0x40, 0x80
FAN_CREATE, FAN_DELETE, FAN_Q_OVERFLOW, FAN_ONDIR = 0x100, 0x200, 0x4000, 0x40000000
FAN_CLOEXEC, FAN_NONBLOCK, FAN_CLASS_NOTIF, FAN_REPORT_DFID_NAME = 0x1, 0x2, 0x0, 0xC00
FAN_MARK_ADD, FAN_MARK_FILESYSTEM = 0x1, 0x100
FAN_EVENT_INFO_TYPE_FID, FAN_EVENT_INFO_TYPE_DFID_NAME, FAN_EVENT_INFO_TYPE_DFID = 1, 2, 3
FAN_MASK = FAN_ATTRIB | FAN_CREATE | FAN_DELETE | FAN_MOVED_FROM | FAN_MOVED_TO | FAN_ONDIR
AT_FDCWD, O_PATH = -100, 0o10000000
FAN_META = struct.Struct("=IBBHQii")       # struct fanotify_event_metadata

_libc = None


def libc():
    global _libc
    if _libc is None:
        c = ctypes.CDLL(None, use_errno=True)
        c.fanotify_init.argtypes = [ctypes.c_uint, ctypes.c_uint]
        c.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int,
                                    ctypes.c_char_p]
        c.open_by_handle_at.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        _libc = c
    return _libc


def _check(r, what):
    if r < 0:
        e = ctypes.get_errno()
        raise OSError(e, f"{what}: {os.strerror(e)}")
    return r


def parse_fanotify(buf):
    """[(mask, [(info type, file handle bytes, name bytes or None)])] of a read() buffer."""
    out, off = [], 0
    while off + FAN_META.size <= len(buf):
        ev_len, _, _, mlen, mask, fd, _ = FAN_META.unpack_from(buf, off)
        if ev_len < FAN_META.size:
            break
        recs, p, end = [], off + mlen, off + ev_len
        while p + 4 <= end:
            itype, _, ilen = struct.unpack_from("=BBH", buf, p)
            if ilen == 0:
                break
            if itype in (FAN_EVENT_INFO_TYPE_FID, FAN_EVENT_INFO_TYPE_DFID_NAME,
                         FAN_EVENT_INFO_TYPE_DFID):
                hb = struct.unpack_from("=I", buf, p + 12)[0]
                fh = bytes(buf[p + 12:p + 20 + hb])     # struct file_handle, whole
                name = None
                if itype == FAN_EVENT_INFO_TYPE_DFID_NAME:
                    ns = p + 20 + hb
                    name = bytes(buf[ns:buf.index(b"\0", ns, p + ilen)])
                recs.append((itype, fh, name))
            p += ilen
        if fd >= 0:
            os.close(fd)
        out.append((mask, recs))
        off += ev_len
    return out


class Resolver:
    """Directory file handle -> path relative to the lower (open_by_handle_at, /proc/self/fd),
    cached until a directory moves or goes."""

    def __init__(self, lower):
        self.lower = os.path.realpath(lower)
        self.mount_fd = os.open(self.lower, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        self.cache, self.unresolved = {}, 0

    def path(self, fh):
        p = self.cache.get(fh)
        if p is not None:
            return p
        try:
            fd = _check(libc().open_by_handle_at(self.mount_fd, fh, O_PATH | os.O_CLOEXEC),
                        "open_by_handle_at")
        except OSError:
            self.unresolved += 1
            return None
        try:
            full = os.readlink(f"/proc/self/fd/{fd}")
        finally:
            os.close(fd)
        if full == self.lower:
            p = ""
        elif full.startswith(self.lower + "/") and not full.endswith(" (deleted)"):
            p = full[len(self.lower) + 1:]
        else:
            return None
        self.cache[fh] = p
        return p


def _perm(full, st):
    try:
        acl = os.getxattr(full, ACL_XATTR, follow_symlinks=False)
    except OSError as e:
        if e.errno not in (errno.ENODATA, errno.EOPNOTSUPP):
            raise
        acl = None
    return (st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode), acl)


def _attrs(full):
    out = {}
    for n in os.listxattr(full, follow_symlinks=False):
        if n.startswith(XATTR_PREFIX):
            try:
                out[n[len(XATTR_PREFIX):]] = os.getxattr(full, n, follow_symlinks=False)
            except OSError as e:
                if e.errno != errno.ENODATA:
                    raise
    return out


class Sync:
    """The sync agent's state: the copied directory permissions and the work of one batch."""

    def __init__(self, lower, rest):
        self.lower, self.rest = lower, rest
        self.dirs = {}
        self.readers = Readers(self.dirs)
        self.stats = {"role": "sync", "events": 0, "batches": 0, "paths_refreshed": 0,
                      "points_upserted": 0, "deletes": 0, "overflows": 0, "rescans": 0,
                      "outside_tree": 0, "requests": 0}

    def full(self, rel):
        return os.path.join(self.lower, rel) if rel else self.lower

    def walk(self, rel, points):
        """Every directory and file of rel's subtree as points (directories first, so their
        permissions are known before their files')."""
        stack = [rel]
        while stack:
            d = stack.pop()
            full = self.full(d)
            try:
                st = os.lstat(full)
                self.dirs[d] = _perm(full, st)
                self.readers.forget()
                it = os.scandir(full)
            except FileNotFoundError:
                continue
            if d:
                points.append(dir_point(st.st_ino, d, self.readers))
            files = []
            with it:
                for ent in it:
                    p = f"{d}/{ent.name}" if d else ent.name
                    if ent.is_dir(follow_symlinks=False):
                        stack.append(p)
                    elif ent.is_file(follow_symlinks=False):
                        files.append(p)
            for p in files:
                pt = self.file(p)
                if pt:
                    points.append(pt)
            self.stats["paths_refreshed"] += 1 + len(files)

    def file(self, rel):
        full = self.full(rel)
        try:
            st = os.lstat(full)
            if not stat.S_ISREG(st.st_mode):
                return None
            return file_point(st.st_ino, rel, _perm(full, st), _attrs(full), self.readers)
        except FileNotFoundError:
            return None

    def apply(self, paths, overflow=False):
        """Make the points of every path (and below each directory) equal to the disk."""
        deletes, points = [], []
        if overflow:
            self.stats["overflows"] += 1
            self.stats["rescans"] += 1
            self.dirs.clear()
            deletes.append({"should": [kw("entry", "file"), kw("entry", "dir")]})   # every point
            paths = [""]
        for p in sorted(paths, key=lambda p: (p.count("/"), p)):
            full = self.full(p)
            try:
                st = os.lstat(full)
            except FileNotFoundError:
                st = None
            if st is None or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
                for k in [k for k in self.dirs if k == p or k.startswith(p + "/")]:
                    del self.dirs[k]
                self.readers.forget()
                deletes.append({"should": [kw("path", p), kw("anc", p)]})
                self.stats["paths_refreshed"] += 1
            elif stat.S_ISDIR(st.st_mode):
                self.walk(p, points)
            else:
                pt = self.file(p)
                self.stats["paths_refreshed"] += 1
                if pt:
                    points.append(pt)
                    # a rename over an existing name leaves the old inode's point behind
                    deletes.append({"must": [kw("path", p)],
                                    "must_not": [{"has_id": [pt["id"]]}]})
        for flt in deletes:
            delete_where(self.rest, flt)
        self.stats["deletes"] += len(deletes)
        # the last version of a point wins (a directory walked twice in one batch)
        last = {pt["id"]: pt for pt in points}
        upsert(self.rest, list(last.values()))
        self.stats["points_upserted"] += len(last)


def run_sync(lower, endpoint, stats_path, ready):
    """Forked child, root: the sync agent."""
    signal.signal(signal.SIGTERM, _on_term)
    c = libc()
    fan = _check(c.fanotify_init(FAN_CLOEXEC | FAN_NONBLOCK | FAN_CLASS_NOTIF |
                                 FAN_REPORT_DFID_NAME, os.O_RDONLY), "fanotify_init")
    _check(c.fanotify_mark(fan, FAN_MARK_ADD | FAN_MARK_FILESYSTEM, FAN_MASK, AT_FDCWD,
                           os.fsencode(lower)), "fanotify_mark")
    rest = Rest(*endpoint)
    sy = Sync(lower, rest)
    res = Resolver(lower)
    try:
        create_collection(rest)
        t = now_ns()
        points = []
        sy.walk("", points)
        upsert(rest, points)
        sy.stats["scanned_points"] = len(points)
        sy.stats["scan_s"] = (now_ns() - t) / 1e9
        os.write(ready, b"ready\n")
        os.close(ready)
        while True:
            select.select([fan], [], [], 1.0)
            buf = b""
            while True:
                try:
                    b = os.read(fan, 1 << 20)
                except BlockingIOError:
                    break
                if not b:
                    break
                buf += b
            if not buf:
                continue
            dirty, overflow = set(), False
            for mask, recs in parse_fanotify(buf):
                sy.stats["events"] += 1
                if mask & FAN_Q_OVERFLOW:
                    overflow = True
                    continue
                if mask & FAN_ONDIR and mask & (FAN_MOVED_FROM | FAN_MOVED_TO | FAN_DELETE):
                    res.cache.clear()
                for _, fh, name in recs:
                    d = res.path(fh)
                    if d is None:
                        sy.stats["outside_tree"] += 1
                        continue
                    if name and name != b".":
                        n = os.fsdecode(name)
                        dirty.add(f"{d}/{n}" if d else n)
                    else:
                        dirty.add(d)
            sy.apply(dirty, overflow)
            sy.stats["batches"] += 1
    except Stop:
        pass
    finally:
        sy.stats["unresolved_handles"] = res.unresolved
        sy.stats["requests"] = rest.requests
        _write_stats(stats_path, sy.stats)


# ---- the server, starting and stopping (the harness, as root) -----------------------------------
def _spawn(fn, *a):
    """fn(*a, ready_fd) in a forked child; returns its pid once it wrote "ready"."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        code = 0
        try:
            fn(*a, w)
        except BaseException:  # noqa: BLE001 - printed, then the child ends
            traceback.print_exc()
            code = 1
        finally:
            sys.stderr.flush()
            os._exit(code)
    os.close(w)
    got = b""
    while not got.endswith(b"\n"):
        b = os.read(r, 64)
        if not b:
            break
        got += b
    os.close(r)
    if got != b"ready\n":
        os.waitpid(pid, 0)
        raise RuntimeError(f"{fn.__name__} did not start")
    return pid


def _wait_ready(rest, proc, timeout_s=60):
    t_end = time.monotonic() + timeout_s
    while time.monotonic() < t_end:
        if proc.poll() is not None:
            raise RuntimeError(f"qdrant exited with status {proc.returncode}")
        try:
            rest.call("GET", "/collections")
            return
        except (OSError, http.client.HTTPException, QdrantError):
            rest.close()
            time.sleep(0.1)
    raise RuntimeError("qdrant did not answer in time")


class Daemon:
    """The running back end: Qdrant, the sync agent and the broker, named daemon-* for the
    collector."""

    def __init__(self, state):
        self.state, self.pids, self.stats_files, self.proc = state, {}, [], None
        self.info = {"system": "qdrant", "state": state}

    def stop(self):
        for name in ("daemon-broker", "daemon-sync"):
            pid = self.pids.get(name)
            if pid:
                try:
                    os.kill(pid, signal.SIGTERM)
                    os.waitpid(pid, 0)
                except (ProcessLookupError, ChildProcessError):
                    pass
        if self.proc is not None:
            self.proc.terminate()
            try:
                self.info["qdrant_exit"] = self.proc.wait(30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.info["qdrant_exit"] = self.proc.wait()
        out = dict(self.info)
        out["daemons"] = []
        for path in self.stats_files:
            try:
                with open(path) as f:
                    out["daemons"].append(json.load(f))
            except (OSError, ValueError) as e:
                out["daemons"].append({"stats": path, "error": str(e)})
        return out


def start(lower, state, qdrant_bin, say, port=6333):
    """Create state (which must not exist), start Qdrant on 127.0.0.1 with a fresh API key, the
    sync agent (initial scan done when it returns) and the broker; returns a Daemon."""
    os.makedirs(state)
    os.chmod(state, 0o755)
    dm = Daemon(state)
    dm.info["fs_of_state"] = os.statvfs(state).f_fsid != os.statvfs(lower).f_fsid
    priv = os.path.join(state, "root")
    os.mkdir(priv, 0o700)                # the copy of every permission and the key: root's only
    sock = os.path.join(state, "sock")
    os.mkdir(sock, 0o755)
    key = secrets.token_hex(32)
    with open(os.open(os.path.join(priv, "api-key"), os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                      0o600), "w") as f:
        f.write(key)
    out = subprocess.run([qdrant_bin, "--version"], check=True, capture_output=True, text=True)
    dm.info["qdrant_version"] = out.stdout.strip()
    env = {"PATH": "/usr/bin:/bin", "RUN_MODE": "production", "TZ": "Etc/UTC",
           "QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(port),
           "QDRANT__SERVICE__GRPC_PORT": str(port + 1),
           "QDRANT__SERVICE__API_KEY": key, "QDRANT__SERVICE__ENABLE_STATIC_CONTENT": "false",
           "QDRANT__TELEMETRY_DISABLED": "true",
           "QDRANT__STORAGE__STORAGE_PATH": os.path.join(priv, "storage"),
           "QDRANT__STORAGE__SNAPSHOTS_PATH": os.path.join(priv, "snapshots")}
    dm.info["qdrant_env"] = {k: ("<secret>" if k.endswith("API_KEY") else v)
                             for k, v in sorted(env.items())}
    t = now_ns()
    log = open(os.path.join(priv, "qdrant.log"), "w")
    dm.proc = subprocess.Popen([qdrant_bin], cwd=priv, env=env, stdout=log, stderr=log,
                               stdin=subprocess.DEVNULL)
    log.close()
    dm.pids["daemon-qdrant"] = dm.proc.pid
    endpoint = ("127.0.0.1", port, key)
    rest = Rest(*endpoint)
    try:
        _wait_ready(rest, dm.proc)
    finally:
        rest.close()
    dm.info["qdrant_ready_s"] = (now_ns() - t) / 1e9
    say(f"qdrant {dm.info['qdrant_version']} ready on 127.0.0.1:{port} in "
        f"{dm.info['qdrant_ready_s']:.2f} s")
    st = os.path.join(state, "sync.json")
    dm.pids["daemon-sync"] = _spawn(run_sync, lower, endpoint, st)
    dm.stats_files.append(st)
    st = os.path.join(state, "broker.json")
    dm.pids["daemon-broker"] = _spawn(serve_broker, endpoint,
                                      os.path.join(sock, "broker.sock"), st)
    dm.stats_files.append(st)
    dm.info["start_s"] = (now_ns() - t) / 1e9
    return dm
