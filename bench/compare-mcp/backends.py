# SPDX-License-Identifier: GPL-2.0-only
"""The systems under test at the engine level (ADR-0061 section 5), behind one interface, used
in a process that already runs as the agent's uid.

    query(domain, terms, order=None, limit=None, cursor=None, scope=None) -> (names, cursor)

names are paths relative to the tree's root ("ns6/a03/m12.md"); cursor is None when nothing
follows. A refusal raises OSError (EACCES for a domain the caller may not enter).
Terms are [name, op, type letter, value] with op "==", "prefix" or "exists"; order is
[name, "time", descending].

- floor: a walk of the directory as the caller, reading each file's attributes with getxattr
  by path, as `find` + `getfattr` would, in this process instead of two programs (decided in
  journal 0379: the same system calls and the same kernel checks without the cost of starting
  find and getfattr per query, which favours the floor). Unlistable directories and files
  whose attributes the caller cannot read are skipped, as find and getfattr report and skip
  them. Its cursor is an offset: each page walks again.
- moobfs: QUERY2 through the Python library (python/src/moobfs), the kernel only, never its
  scan fallback; Q4 is a scoped query (moobfs.Scope, E14).
- sql-root (phase 2, journal 0388): a request on the broker's Unix socket (sqlfollow.py), one
  connection per process; the broker knows the caller from SO_PEERCRED, never from the request.
- sql-user (phase 2): the caller's own index, read directly (sqlindex.py); a domain its follower
  could not list is refused with EACCES, as the floor's open() is.
- fuse-kernel and fuse-user (phase 3, journal 0389; exploratory until E10's outside review of
  the opponent, ADR-0061 section 12.2): E10's opponent bench/e10/e10fs, unchanged, asked
  through its control file (e10chan.py). fuse-kernel is one root daemon with allow_other on the
  mount; fuse-user is one daemon per user, each on its own mount below the given root
  (<root>/u1 ... <root>/u8), as that user. The opponent has no cursor and no scope, so the
  client does what an MCP server over it would do: Q5 pages by offset (each page asks for
  offset + page results and keeps the last page, as the floor's cursor does), Q4 asks the
  domain and keeps the names below the scope; an answer that would need more than 4096 results
  (MOOB_QUERY_MAX_LIMIT, the opponent's limit) fails with E2BIG rather than being cut.
- qdrant (phase 4, journal 0391): a request on the broker's Unix socket (qdrantsys.Client), one
  connection per process; the broker knows the caller from SO_PEERCRED, never from the request.
The SQL back ends find their daemons in the state directory set by configure().

Q6 (list one directory with attributes) and R (read one file) are the filesystem's own calls,
the same code for every system that keeps a tree (the mount for moobfs, the tree for floor).
"""
import errno
import json
import os
import socket
import stat

import sqlindex
import qdrantsys
from common import GEN_TYPES, XATTR_PREFIX, decode, encode

try:
    # imported here, as root, before any process becomes a test user: those users cannot read
    # the checkout (a home directory), so nothing may be imported after the switch
    import moobfs
    from moobfs import query as moobfs_query
except ImportError:          # offline, where the library or Linux is missing
    moobfs = moobfs_query = None

O_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _term_bytes(term):
    name, op, t, v = term
    if op == "exists":
        return name, op, None
    return name, op, encode(GEN_TYPES[t], v)


def matches(terms, values):
    """Typed matching as the kernel does it: == compares type and payload, prefix needs a
    string, exists needs the attribute. values: {name: raw bytes or None}."""
    for name, op, want in (_term_bytes(t) for t in terms):
        raw = values.get(name)
        if raw is None:
            return False
        if op == "exists":
            continue
        if raw[0] != want[0]:
            return False
        if op == "==" and raw != want:
            return False
        if op == "prefix" and (raw[0] != 1 or not raw[1:].startswith(want[1:])):
            return False
    return True


class Floor:
    name = "floor"

    def __init__(self, root):
        self.root = self.tree = root

    def _walk(self, rel, wanted):
        """[(name, ino, {attr: raw})] of every regular file below rel whose attributes the
        caller can read; directories the caller cannot list are skipped."""
        out = []
        stack = [rel]
        while stack:
            d = stack.pop()
            try:
                it = os.scandir(os.path.join(self.root, d))
            except OSError:
                continue
            with it:
                for ent in it:
                    p = f"{d}/{ent.name}"
                    try:
                        if ent.is_dir(follow_symlinks=False):
                            stack.append(p)
                            continue
                        if not ent.is_file(follow_symlinks=False):
                            continue
                        vals = {}
                        for n in wanted:
                            try:
                                vals[n] = os.getxattr(ent.path, XATTR_PREFIX + n,
                                                      follow_symlinks=False)
                            except OSError as err:
                                if err.errno != errno.ENODATA:
                                    raise
                                vals[n] = None
                        out.append((p, ent.inode(), vals))
                    except OSError:
                        continue          # getfattr's "Permission denied", skipped
        return out

    def query(self, domain, terms, order=None, limit=None, cursor=None, scope=None):
        rel = f"{domain}/{scope}" if scope else domain
        # the caller must be able to enter the domain, as QUERY2 requires
        os.close(os.open(os.path.join(self.root, domain), O_DIR))
        wanted = sorted({t[0] for t in terms} | ({order[0]} if order else set()))
        hits = [(p, ino, v) for p, ino, v in self._walk(rel, wanted) if matches(terms, v)]
        if order:
            desc = bool(order[2])

            def key(h):
                d = decode(h[2].get(order[0]) or b"")
                return (d[1] if d else 0, h[1])
            hits = [h for h in hits if h[2].get(order[0])]
            hits.sort(key=key, reverse=desc)
        else:
            hits.sort(key=lambda h: h[1])
        start = int(cursor or 0)
        if limit is None:
            return [h[0] for h in hits[start:]], None
        page = hits[start:start + limit]
        nxt = start + limit if start + limit < len(hits) else None
        return [h[0] for h in page], nxt


class MoobFS:
    name = "moobfs"

    def __init__(self, root):
        if moobfs is None:
            raise SystemExit("moobfs: the project's Python library (python/src) is needed")
        self.root, self.m, self.mq = root, moobfs, moobfs_query
        self.tree = root
        self._domains = {}

    def _terms(self, terms):
        out = []
        for name, op, t, v in terms:
            if op == "exists":
                out.append(self.m.Term(name, "exists"))
            elif t == "s":
                out.append(self.m.Term(name, op, v))
            else:
                raise ValueError(f"term type {t} not used by the mix")
        return out

    def query(self, domain, terms, order=None, limit=None, cursor=None, scope=None):
        ts = self._terms(terms)
        o = self.m.Order(order[0], order[1], bool(order[2])) if order else None
        if scope:
            with self.m.Scope(os.path.join(self.root, domain, scope)) as s:
                found = s.query(*ts, order=o)
            return [f"{domain}/{scope}/{x.path}" for x in found], None
        fd = os.open(os.path.join(self.root, domain), O_DIR)
        try:
            if limit is None:
                found = self.mq.kernel_query(fd, ts, o)
                nxt = None
            else:
                found, nxt = self.mq.kernel_page(fd, ts, o, cursor, limit)
        finally:
            os.close(fd)
        return [f"{domain}/{x.path}" for x in found], nxt


STATE = None


def configure(state):
    """The SQL back ends' state directory (set by the harness, as root, before any fork)."""
    global STATE
    STATE = state


class SqlRoot:
    name = "sql-root"

    def __init__(self, root):
        if STATE is None:
            raise SystemExit("sql-root: no state directory (backends.configure)")
        self.tree = root            # Q6 and R: the lower, as the floor
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(os.path.join(STATE, "sock", "broker.sock"))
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


class SqlUser:
    name = "sql-user"

    def __init__(self, root):
        if STATE is None:
            raise SystemExit("sql-user: no state directory (backends.configure)")
        self.tree = root
        self.db = sqlindex.open_db(os.path.join(STATE, f"u{os.getuid()}", "index.db"))

    def query(self, domain, terms, order=None, limit=None, cursor=None, scope=None):
        self.db.execute("BEGIN")
        try:
            if not sqlindex.has_dir(self.db, domain):
                raise OSError(errno.EACCES, os.strerror(errno.EACCES))
            return sqlindex.run_query(self.db, domain, terms, order, limit, cursor, scope)
        finally:
            self.db.execute("COMMIT")


FUSE = {"channel": "rw"}      # set by harness.py before any fork (--fuse-channel)


class FuseKernel:
    """E10's root daemon (authz kernel, allow_other) mounted on root."""
    name = "fuse-kernel"

    def __init__(self, root):
        from e10chan import Channel
        self.root = self.tree = self._mount(root)
        self.ch = Channel(self.tree, FUSE["channel"])

    @staticmethod
    def _mount(root):
        return root

    def query(self, domain, terms, order=None, limit=None, cursor=None, scope=None):
        from e10chan import MAX_LIMIT
        if scope:
            names, trunc = self.ch.ask(domain, terms, order, MAX_LIMIT)
            if trunc:
                raise OSError(errno.E2BIG, "answer over the opponent's limit")
            pre = f"{domain}/{scope}/"
            return [n for n in names if n.startswith(pre)], None
        if limit is None:
            names, trunc = self.ch.ask(domain, terms, order, MAX_LIMIT)
            if trunc:
                raise OSError(errno.E2BIG, "answer over the opponent's limit")
            return names, None
        start = int(cursor or 0)
        if start + limit > MAX_LIMIT:
            raise OSError(errno.E2BIG, "page beyond the opponent's limit")
        names, trunc = self.ch.ask(domain, terms, order, start + limit)
        page = names[start:start + limit]
        return page, (start + limit if trunc else None)


class FuseUser(FuseKernel):
    """E10's per-user daemon (authz self, no allow_other): this user's own mount."""
    name = "fuse-user"

    @staticmethod
    def _mount(root):
        from common import user_name
        return os.path.join(root, user_name(os.getuid()))


SYSTEMS = {"floor": Floor, "moobfs": MoobFS, "sql-root": SqlRoot, "sql-user": SqlUser,
           "fuse-kernel": FuseKernel, "fuse-user": FuseUser}
SQL_SYSTEMS = ("sql-root", "sql-user")
FUSE_SYSTEMS = ("fuse-kernel", "fuse-user")
SYSTEMS["qdrant"] = qdrantsys.Client         # phase 4, journal 0391
QDRANT_SYSTEMS = ("qdrant",)


def list_dir(root, rel):
    """Q6: the entries of one directory, each with its typed attributes (readdir + getxattr);
    an attribute the caller cannot read is left out. Returns the names listed."""
    out = []
    with os.scandir(os.path.join(root, rel)) as it:
        for ent in it:
            try:
                st = ent.stat(follow_symlinks=False)
                if stat.S_ISREG(st.st_mode):
                    for n in os.listxattr(ent.path, follow_symlinks=False):
                        if n.startswith(XATTR_PREFIX):
                            os.getxattr(ent.path, n, follow_symlinks=False)
            except OSError:
                pass
            out.append(f"{rel}/{ent.name}")
    return out


def read_file(root, rel, max_bytes=65536):
    """R: open and read one file, as moobfs.mcp's read does (no symbolic link, non-blocking)."""
    fd = os.open(os.path.join(root, rel), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK |
                 os.O_CLOEXEC)
    try:
        return len(os.read(fd, max_bytes))
    finally:
        os.close(fd)
