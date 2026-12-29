# SPDX-License-Identifier: GPL-2.0-only
"""The SQLite index shared by the two SQL back ends of ADR-0061 section 6 (a), phase 2 (journal
0388): the schema, the refresh of one path from what is on disk, the translation of the
harness's queries to SQL, and the POSIX permission rule the `sql-root` broker evaluates.
Standard library only; nothing here needs Linux except refresh_path() and scan(), so the
offline tests use the rest on any machine.

Schema: the wide table of journal 0047 (one row per file, one column per attribute the mix
uses), with composite indexes written for Q1-Q5 (ADR-0061 section 6 (a)):

    files(ino PRIMARY KEY, path UNIQUE, domain, dir, uid, gid, mode, acl,
          namespace, agent, kind, tags, memory_id, created_raw, created)
    dirs(path PRIMARY KEY, uid, gid, mode, acl)        meta(k PRIMARY KEY, v)

The string attributes are stored as their raw bytes (type byte, then payload: docs/spec-m2.md),
so that SQL equality is the kernel's typed equality and a prefix is a BLOB range that starts
with the string type; `created` is also stored decoded, for ordering. uid, gid, mode and acl
(the raw system.posix_acl_access) are filled by the root follower only; the per-user index
leaves them empty and its `dirs` holds the directories its user could list. `meta.gen` grows
whenever a row of `dirs` changes, so a broker reloads the directories only then.
"""
import errno
import os
import sqlite3
import stat
import struct

from common import GEN_TYPES, T_STRING, XATTR_PREFIX, decode, encode

ACL_XATTR = "system.posix_acl_access"
STRING_ATTRS = ("namespace", "agent", "kind", "tags", "memory_id")
ATTRS = STRING_ATTRS + ("created",)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS dirs(path TEXT PRIMARY KEY, uid INTEGER, gid INTEGER, mode INTEGER,
                                acl BLOB) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS files(ino INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE,
    domain TEXT NOT NULL, dir TEXT NOT NULL, uid INTEGER, gid INTEGER, mode INTEGER, acl BLOB,
    namespace BLOB, agent BLOB, kind BLOB, tags BLOB, memory_id BLOB, created_raw BLOB,
    created INTEGER);
CREATE INDEX IF NOT EXISTS files_q1q5 ON files(domain, kind, ino);
CREATE INDEX IF NOT EXISTS files_q2 ON files(domain, namespace, agent);
CREATE INDEX IF NOT EXISTS files_q3 ON files(domain, created, ino);
CREATE INDEX IF NOT EXISTS files_q4 ON files(domain, tags, path);
CREATE INDEX IF NOT EXISTS files_probe ON files(memory_id);
INSERT OR IGNORE INTO meta VALUES ('gen', 0);
"""

PRAGMAS = ("PRAGMA journal_mode=WAL", "PRAGMA synchronous=NORMAL")


def open_db(path, write=False):
    """A connection in autocommit mode (transactions are explicit); the writer creates the
    schema. Statements are prepared once per connection by sqlite3's statement cache."""
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False,
                           cached_statements=256)
    if write:
        for p in PRAGMAS:
            conn.execute(p)
        conn.executescript(SCHEMA)
    else:
        conn.execute("PRAGMA query_only=ON")
    return conn


def domain_of(path):
    return path.split("/", 1)[0]


def dir_of(path):
    return path.rsplit("/", 1)[0] if "/" in path else ""


def _subtree(path):
    """(low, high) bounds of the paths strictly below path ('/' + 1 is '0')."""
    return path + "/", path + "0"


# ---- writing ---------------------------------------------------------------------------------
def file_row(ino, path, attrs, uid=None, gid=None, mode=None, acl=None):
    """The values of one files row; attrs is {name: raw bytes or None}."""
    raw_c = attrs.get("created")
    d = decode(raw_c) if raw_c else None
    created = (d[1] if d and isinstance(d[1], int) and not isinstance(d[1], bool) else 0) \
        if raw_c else None
    return (ino, path, domain_of(path), dir_of(path), uid, gid, mode, acl,
            *(attrs.get(n) for n in STRING_ATTRS), raw_c, created)


def put_file(conn, row):
    """Insert or replace one file (by inode or by path, either may conflict)."""
    conn.execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)


def put_dir(conn, path, uid=None, gid=None, mode=None, acl=None):
    """Insert or update one directory; True when the row changed (meta.gen is then bumped)."""
    old = conn.execute("SELECT uid, gid, mode, acl FROM dirs WHERE path=?", (path,)).fetchone()
    new = (uid, gid, mode, acl)
    if old is not None and tuple(old) == new:
        return False
    conn.execute("INSERT OR REPLACE INTO dirs VALUES (?,?,?,?,?)", (path,) + new)
    conn.execute("UPDATE meta SET v = v + 1 WHERE k='gen'")
    return True


def drop(conn, path):
    """Remove path and everything below it (a file, or a directory and its subtree)."""
    lo, hi = _subtree(path)
    conn.execute("DELETE FROM files WHERE path=? OR (path>=? AND path<?)", (path, lo, hi))
    n = conn.execute("DELETE FROM dirs WHERE path=? OR (path>=? AND path<?)",
                     (path, lo, hi)).rowcount
    if n:
        conn.execute("UPDATE meta SET v = v + 1 WHERE k='gen'")


def has_dir(conn, path):
    return conn.execute("SELECT 1 FROM dirs WHERE path=?", (path,)).fetchone() is not None


def read_attrs(target, fd=False):
    """{name: raw bytes or None} of the mix's attributes, by path (no symbolic link followed)
    or by descriptor."""
    out = {}
    for n in ATTRS:
        try:
            if fd:
                out[n] = os.getxattr(target, XATTR_PREFIX + n)
            else:
                out[n] = os.getxattr(target, XATTR_PREFIX + n, follow_symlinks=False)
        except OSError as e:
            if e.errno != errno.ENODATA:
                raise
            out[n] = None
    return out


def read_acl(full):
    try:
        return os.getxattr(full, ACL_XATTR, follow_symlinks=False)
    except OSError as e:
        if e.errno in (errno.ENODATA, errno.EOPNOTSUPP):
            return None
        raise


def refresh_path(conn, lower, rel, walk_new_dirs=True):
    """The root follower's unit of work: make the rows of rel equal to what is on disk (events
    are hints, as in udx-watch, journal 0092). Returns the number of paths looked at."""
    full = os.path.join(lower, rel) if rel else lower
    try:
        st = os.lstat(full)
    except FileNotFoundError:
        drop(conn, rel)
        return 1
    if stat.S_ISDIR(st.st_mode):
        known = has_dir(conn, rel)
        put_dir(conn, rel, st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode), read_acl(full))
        if not known and walk_new_dirs:
            return scan(conn, lower, rel)
        return 1
    if not stat.S_ISREG(st.st_mode):
        drop(conn, rel)
        return 1
    try:
        attrs = read_attrs(full)
        acl = read_acl(full)
    except FileNotFoundError:
        drop(conn, rel)
        return 1
    put_file(conn, file_row(st.st_ino, rel, attrs, st.st_uid, st.st_gid,
                            stat.S_IMODE(st.st_mode), acl))
    return 1


def scan(conn, lower, rel="", seen=None):
    """Index rel and everything below it, as root (initial scan and rescans). seen, when given,
    collects every path indexed, for a rescan's removal of what is gone."""
    n = 0
    stack = [rel]
    while stack:
        d = stack.pop()
        full = os.path.join(lower, d) if d else lower
        try:
            st = os.lstat(full)
            put_dir(conn, d, st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode), read_acl(full))
            it = os.scandir(full)
        except FileNotFoundError:
            continue
        if seen is not None:
            seen.add(d)
        with it:
            for ent in it:
                p = f"{d}/{ent.name}" if d else ent.name
                if ent.is_dir(follow_symlinks=False):
                    stack.append(p)
                elif ent.is_file(follow_symlinks=False):
                    refresh_path(conn, lower, p, walk_new_dirs=False)
                    if seen is not None:
                        seen.add(p)
                    n += 1
        n += 1
    return n


def rescan(conn, lower):
    """A full pass after an event-queue overflow: index everything, then drop what is gone."""
    seen = set()
    n = scan(conn, lower, "", seen)
    for (p,) in conn.execute("SELECT path FROM files").fetchall():
        if p not in seen:
            drop(conn, p)
    for (p,) in conn.execute("SELECT path FROM dirs").fetchall():
        if p not in seen:
            drop(conn, p)
    return n


# ---- the POSIX rule (fs/namei.c acl_permission_check, fs/posix_acl.c posix_acl_permission) --
ACL_USER_OBJ, ACL_USER, ACL_GROUP_OBJ, ACL_GROUP, ACL_MASK, ACL_OTHER = 1, 2, 4, 8, 0x10, 0x20
MAY_EXEC, MAY_READ = 1, 4


def parse_acl(raw):
    """[(tag, perm, id)] of a system.posix_acl_access value (version 2)."""
    if not raw or len(raw) < 4 or struct.unpack_from("<I", raw)[0] != 2:
        return None
    return [struct.unpack_from("<HHI", raw, off) for off in range(4, len(raw) - 7, 8)]


def may(cred, uid, gid, mode, acl, want):
    """The kernel's decision for a caller cred = (uid, set of groups) on an inode, for want
    (MAY_READ, MAY_EXEC or both), as generic_permission() takes it for a caller without
    capabilities: the owner gets the owner bits; else, when the mode has group bits and the
    inode an ACL, the ACL decides (named users and groups masked, a matching group entry that
    does not grant denies); else the group bits for a member, the other bits for the rest."""
    cuid, groups = cred
    if cuid == uid:
        return (want & ~(mode >> 6)) & 7 == 0
    ents = parse_acl(acl) if acl and mode & 0o070 else None
    if ents:
        mask = next((p for t, p, _ in ents if t == ACL_MASK), 7)
        found = False
        for t, p, i in ents:
            if t == ACL_USER and i == cuid:
                return (p & mask & want) == want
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


class Access:
    """One caller's view of the copied permissions, for one query: whether it may open a domain
    (search on the root, read on the domain, what the floor's open() needs) and whether it can
    reach a file (search on the root; read and search on every directory from the domain to the
    file's parent, which the floor's walk lists; read on the file)."""

    def __init__(self, cred, dirs):
        self.cred, self.dirs, self.memo = cred, dirs, {}

    def _may(self, d, want):
        p = self.dirs.get(d)
        return p is not None and may(self.cred, p[0], p[1], p[2], p[3], want)

    def dir_ok(self, d):
        r = self.memo.get(d)
        if r is None:
            if d == "":
                r = self._may("", MAY_EXEC)
            else:
                r = self.dir_ok(dir_of(d)) and self._may(d, MAY_READ | MAY_EXEC)
            self.memo[d] = r
        return r

    def domain_open(self, domain):
        return self._may("", MAY_EXEC) and self._may(domain, MAY_READ)

    def file_ok(self, row):
        _, _, dirpath, uid, gid, mode, acl, _ = row
        return self.dir_ok(dirpath) and may(self.cred, uid, gid, mode, acl, MAY_READ)


# ---- queries ---------------------------------------------------------------------------------
def _upper(raw):
    """The smallest byte string greater than every string that starts with raw, or None."""
    b = bytearray(raw)
    while b and b[-1] == 0xFF:
        b.pop()
    if not b:
        return None
    b[-1] += 1
    return bytes(b)


def _col(name):
    if name not in ATTRS:
        raise ValueError(f"attribute {name} is not indexed by the SQL back ends")
    return "created_raw" if name == "created" else name


def build(domain, terms, order=None, cursor=None, scope=None, with_perm=False):
    """(sql, args) of one query of the mix; rows are (path, ino, dir, uid, gid, mode, acl,
    created). Unordered answers go by inode, as the floor's, and page by inode (keyset);
    ordered ones by (created, inode)."""
    where, args = ["domain = ?"], [domain]
    if scope:
        lo, hi = _subtree(f"{domain}/{scope}")
        where += ["path >= ?", "path < ?"]
        args += [lo, hi]
    for name, op, t, v in terms:
        col = _col(name)
        if op == "exists":
            where.append(f"{'created' if name == 'created' else col} IS NOT NULL")
        elif op == "==":
            where.append(f"{col} = ?")
            args.append(encode(GEN_TYPES[t], v))
        elif op == "prefix":
            lo = encode(T_STRING, v)
            where.append(f"{col} >= ?")
            args.append(lo)
            hi = _upper(lo)
            if hi is not None:
                where.append(f"{col} < ?")
                args.append(hi)
        else:
            raise ValueError(f"operator {op}")
    if order:
        if order[0] != "created":
            raise ValueError("the SQL back ends order by created only")
        desc = bool(order[2])
        where.append("created IS NOT NULL")
        if cursor is not None:
            where.append("(created, ino) < (?, ?)" if desc else "(created, ino) > (?, ?)")
            args += list(cursor)
        tail = "ORDER BY created DESC, ino DESC" if desc else "ORDER BY created, ino"
    else:
        if cursor is not None:
            where.append("ino > ?")
            args.append(int(cursor))
        tail = "ORDER BY ino"
    cols = "path, ino, dir, uid, gid, mode, acl, created"
    return f"SELECT {cols} FROM files WHERE {' AND '.join(where)} {tail}", args


def run_query(conn, domain, terms, order=None, limit=None, cursor=None, scope=None, allow=None):
    """(names, cursor) of one query; allow(row) filters the rows (the broker's rule, rows as
    build() returns them), and a
    page looks one permitted row ahead, so its cursor is None exactly when nothing follows."""
    sql, args = build(domain, terms, order, cursor, scope)
    out, more = [], False
    for row in conn.execute(sql, args):
        if allow is not None and not allow(row):
            continue
        if limit is not None and len(out) == limit:
            more = True
            break
        out.append(row)
    nxt = None
    if more and out:
        last = out[-1]
        nxt = [last[7], last[1]] if order else last[1]
    return [r[0] for r in out], nxt
