# SPDX-License-Identifier: GPL-2.0-only
"""The daemons of the two SQL back ends (ADR-0061 sections 5 and 6 (a), phase 2, journal 0388),
started by the harness as root before the gate and stopped after the load. Linux only; the
system calls without a Python binding (fanotify, inotify, open_by_handle_at) go through ctypes.

sql-root: one follower, root, with fanotify on the lower's whole filesystem
(FAN_MARK_FILESYSTEM, FAN_REPORT_DFID_NAME: CAP_SYS_ADMIN; FAN_ATTRIB covers mode, owner and
extended attributes, so ACL changes), keeping mode, owner, group and ACL of every directory and
file in one SQLite index; and one query broker, root, on a Unix socket, which learns the caller
from SO_PEERCRED (uid, gid) and /proc/<pid>/status (groups, read for every query, as E10's
fuse_req_getgroups() does) and filters every answer with the POSIX rule (sqlindex.may). One
broker process per connection (a forked child with its own read connection).

sql-user: one follower per user, running as that user, with inotify, recursive by its own walk
(inotify is not), indexing only what its user can list and read, in its own SQLite index; the
user's agents read that index directly, as desktop indexers' clients do. Unprivileged fanotify
allows inode marks only (fanotify(7)), so it is not used.

Both followers treat events as hints (udx-watch, journal 0092): each names a path whose rows are
made equal to what is on disk; a batch is whatever the queue holds when the follower wakes (no
settling delay), applied in one transaction. A queue overflow triggers a full rescan, counted.
The indexes live in --state, which must be on another filesystem than the lower, or the root
follower would see its own writes.
"""
import ctypes
import errno
import json
import os
import select
import signal
import socket
import stat
import struct
import sys
import traceback

import sqlindex as sx
from common import UIDS, become, now_ns

# ---- system calls (include/uapi/linux/fanotify.h, inotify.h, fcntl.h of Linux 7.3.4) ---------
FAN_ATTRIB, FAN_MOVED_FROM, FAN_MOVED_TO = 0x4, 0x40, 0x80
FAN_CREATE, FAN_DELETE, FAN_Q_OVERFLOW, FAN_ONDIR = 0x100, 0x200, 0x4000, 0x40000000
FAN_CLOEXEC, FAN_NONBLOCK, FAN_CLASS_NOTIF, FAN_REPORT_DFID_NAME = 0x1, 0x2, 0x0, 0xC00
FAN_MARK_ADD, FAN_MARK_FILESYSTEM = 0x1, 0x100
FAN_EVENT_INFO_TYPE_FID, FAN_EVENT_INFO_TYPE_DFID_NAME, FAN_EVENT_INFO_TYPE_DFID = 1, 2, 3
FAN_MASK = FAN_ATTRIB | FAN_CREATE | FAN_DELETE | FAN_MOVED_FROM | FAN_MOVED_TO | FAN_ONDIR
AT_FDCWD = -100
O_PATH = 0o10000000
IN_ATTRIB, IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x4, 0x40, 0x80, 0x100, 0x200
IN_Q_OVERFLOW, IN_IGNORED, IN_ONLYDIR, IN_DONT_FOLLOW, IN_EXCL_UNLINK = \
    0x4000, 0x8000, 0x01000000, 0x02000000, 0x04000000
IN_CLOEXEC, IN_NONBLOCK = 0o2000000, 0o4000
# udx-watch's mask (bench/userspace/udx-watch.c)
IN_MASK = (IN_ATTRIB | IN_CREATE | IN_DELETE | IN_MOVED_FROM | IN_MOVED_TO | IN_ONLYDIR |
           IN_DONT_FOLLOW | IN_EXCL_UNLINK)
FAN_META = struct.Struct("=IBBHQii")       # struct fanotify_event_metadata
IN_EVENT = struct.Struct("=iIII")          # struct inotify_event
READ_BYTES = 1 << 20

_libc = None


def libc():
    global _libc
    if _libc is None:
        c = ctypes.CDLL(None, use_errno=True)
        c.fanotify_init.argtypes = [ctypes.c_uint, ctypes.c_uint]
        c.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int,
                                    ctypes.c_char_p]
        c.open_by_handle_at.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        c.inotify_init1.argtypes = [ctypes.c_int]
        c.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        _libc = c
    return _libc


def _check(r, what):
    if r < 0:
        e = ctypes.get_errno()
        raise OSError(e, f"{what}: {os.strerror(e)}")
    return r


class Stop(Exception):
    pass


def _on_term(signum, frame):
    raise Stop()


def _drain(fd):
    """Every byte the queue holds now (the descriptor is non-blocking)."""
    chunks = []
    while True:
        try:
            b = os.read(fd, READ_BYTES)
        except BlockingIOError:
            break
        if not b:
            break
        chunks.append(b)
    return b"".join(chunks)


def _write_stats(path, stats):
    with open(path, "w") as f:
        json.dump(stats, f, indent=1, sort_keys=True)


# ---- fanotify --------------------------------------------------------------------------------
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
    """Directory file handle -> path relative to the lower, by open_by_handle_at (needs
    CAP_DAC_READ_SEARCH) and /proc/self/fd, cached until a directory moves or goes."""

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
            self.unresolved += 1          # a directory already gone: its parent's event says so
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
            return None                   # elsewhere on the filesystem: not the tree's
        self.cache[fh] = p
        return p


def follow_root(lower, db_path, stats_path, ready):
    """Forked child, root: the sql-root follower."""
    signal.signal(signal.SIGTERM, _on_term)
    c = libc()
    stats = {"role": "follower", "events": 0, "batches": 0, "paths_refreshed": 0,
             "overflows": 0, "rescans": 0, "unresolved_handles": 0, "outside_tree": 0}
    fan = _check(c.fanotify_init(FAN_CLOEXEC | FAN_NONBLOCK | FAN_CLASS_NOTIF |
                                 FAN_REPORT_DFID_NAME, os.O_RDONLY), "fanotify_init")
    _check(c.fanotify_mark(fan, FAN_MARK_ADD | FAN_MARK_FILESYSTEM, FAN_MASK, AT_FDCWD,
                           os.fsencode(lower)), "fanotify_mark")
    conn = sx.open_db(db_path, write=True)
    res = Resolver(lower)
    try:
        t = now_ns()
        conn.execute("BEGIN")
        stats["scanned"] = sx.scan(conn, lower)
        conn.execute("COMMIT")
        conn.execute("ANALYZE")
        stats["scan_s"] = (now_ns() - t) / 1e9
        os.write(ready, b"ready\n")
        os.close(ready)
        while True:
            select.select([fan], [], [], 1.0)
            buf = _drain(fan)
            if not buf:
                continue
            dirty, overflow = set(), False
            for mask, recs in parse_fanotify(buf):
                stats["events"] += 1
                if mask & FAN_Q_OVERFLOW:
                    overflow = True
                    continue
                if mask & FAN_ONDIR and mask & (FAN_MOVED_FROM | FAN_MOVED_TO | FAN_DELETE):
                    res.cache.clear()
                for itype, fh, name in recs:
                    d = res.path(fh)
                    if d is None:
                        stats["outside_tree"] += 1
                        continue
                    if name and name != b".":
                        n = os.fsdecode(name)
                        dirty.add(f"{d}/{n}" if d else n)
                    else:
                        dirty.add(d)
            conn.execute("BEGIN")
            if overflow:
                stats["overflows"] += 1
                stats["rescans"] += 1
                stats["paths_refreshed"] += sx.rescan(conn, lower)
            for p in sorted(dirty):
                stats["paths_refreshed"] += sx.refresh_path(conn, lower, p)
            conn.execute("COMMIT")
            stats["batches"] += 1
    except Stop:
        pass
    finally:
        stats["unresolved_handles"] = res.unresolved
        _write_stats(stats_path, stats)


# ---- the broker ------------------------------------------------------------------------------
def peer_groups(pid, gid):
    """The caller's groups: its effective gid and the supplementary list of /proc/<pid>/status."""
    groups = {gid}
    with open(f"/proc/{pid}/status") as f:
        for line in f:
            if line.startswith("Groups:"):
                groups.update(int(x) for x in line.split()[1:])
                break
    return groups


def answer(db, cred, req, cache):
    """One request of a connection, as {"names", "cursor"} or {"err": errno}; cache keeps the
    directories between requests while meta.gen does not change."""
    db.execute("BEGIN")
    try:
        gen = db.execute("SELECT v FROM meta WHERE k='gen'").fetchone()[0]
        if cache.get("gen") != gen:
            cache["dirs"] = {r[0]: tuple(r[1:]) for r in
                             db.execute("SELECT path, uid, gid, mode, acl FROM dirs")}
            cache["gen"] = gen
        acc = sx.Access(cred, cache["dirs"])
        dom = req["dom"]
        if dom not in cache["dirs"]:
            return {"err": errno.ENOENT}
        if not acc.domain_open(dom):
            return {"err": errno.EACCES}
        names, nxt = sx.run_query(db, dom, req["terms"], req.get("order"), req.get("limit"),
                                  req.get("cursor"), req.get("scope"), allow=acc.file_ok)
        return {"names": names, "cursor": nxt}
    finally:
        db.execute("COMMIT")


def _serve_conn(conn, db_path):
    pid, uid, gid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                        struct.calcsize("3i")))
    db = sx.open_db(db_path)
    f = conn.makefile("rwb")
    cache = {}
    for line in f:
        try:
            resp = answer(db, (uid, peer_groups(pid, gid)), json.loads(line), cache)
        except (ValueError, KeyError) as e:
            resp = {"err": errno.EINVAL, "msg": str(e)}
        f.write(json.dumps(resp, separators=(",", ":")).encode() + b"\n")
        f.flush()


def serve_broker(db_path, sock_path, stats_path, ready):
    """Forked child, root: the broker; one forked child per connection."""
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
                    _serve_conn(conn, db_path)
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


# ---- the per-user follower -------------------------------------------------------------------
class UserIndex:
    """What one user can list and read, kept by its own walk and inotify watches (run as that
    user). A directory is listed when the user can read and search it and its parent is listed;
    a file is indexed when its parent is listed and the user can open it and read its
    attributes, which is what the floor's walk and the oracle need."""

    def __init__(self, lower, conn, ino_fd):
        self.lower, self.conn, self.fd = lower, conn, ino_fd
        self.wd = {}
        self.watches_failed = 0

    def full(self, rel):
        return os.path.join(self.lower, rel) if rel else self.lower

    def file(self, rel):
        try:
            fd = os.open(self.full(rel), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK |
                         os.O_CLOEXEC)
        except OSError:
            sx.drop(self.conn, rel)
            return
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                sx.drop(self.conn, rel)
                return
            sx.put_file(self.conn, sx.file_row(st.st_ino, rel, sx.read_attrs(fd, fd=True)))
        except OSError:
            sx.drop(self.conn, rel)
        finally:
            os.close(fd)

    def walk(self, rel):
        """Watch, then list (so no change in between is lost), every listable directory."""
        stack, n = [rel], 0
        while stack:
            d = stack.pop()
            full = self.full(d)
            if not os.access(full, os.R_OK | os.X_OK):
                continue
            w = libc().inotify_add_watch(self.fd, os.fsencode(full), IN_MASK)
            if w < 0:
                self.watches_failed += 1
            else:
                self.wd[w] = d
            try:
                it = os.scandir(full)
            except OSError:
                continue
            sx.put_dir(self.conn, d)
            n += 1
            with it:
                for ent in it:
                    p = f"{d}/{ent.name}" if d else ent.name
                    try:
                        if ent.is_dir(follow_symlinks=False):
                            stack.append(p)
                        elif ent.is_file(follow_symlinks=False):
                            self.file(p)
                            n += 1
                    except OSError:
                        continue
        return n

    def refresh(self, rel):
        if rel and not sx.has_dir(self.conn, sx.dir_of(rel)):
            sx.drop(self.conn, rel)
            return
        full = self.full(rel)
        try:
            st = os.lstat(full)
        except OSError:
            sx.drop(self.conn, rel)
            return
        if stat.S_ISDIR(st.st_mode):
            if not os.access(full, os.R_OK | os.X_OK):
                sx.drop(self.conn, rel)
            elif not sx.has_dir(self.conn, rel):
                self.walk(rel)
        elif stat.S_ISREG(st.st_mode):
            self.file(rel)
        else:
            sx.drop(self.conn, rel)

    def rescan(self):
        self.conn.execute("DELETE FROM files")
        self.conn.execute("DELETE FROM dirs")
        self.conn.execute("UPDATE meta SET v = v + 1 WHERE k='gen'")
        return self.walk("")


def parse_inotify(buf):
    """[(wd, mask, name)] of a read() buffer."""
    out, off = [], 0
    while off + IN_EVENT.size <= len(buf):
        wd, mask, _, ln = IN_EVENT.unpack_from(buf, off)
        raw = bytes(buf[off + IN_EVENT.size:off + IN_EVENT.size + ln]).split(b"\0", 1)[0]
        out.append((wd, mask, os.fsdecode(raw) if raw else ""))
        off += IN_EVENT.size + ln
    return out


def follow_user(uid, lower, db_path, stats_path, ready):
    """Forked child: become uid, then the sql-user follower of that user."""
    signal.signal(signal.SIGTERM, _on_term)
    become(uid)
    stats = {"role": f"follower{uid}", "events": 0, "batches": 0, "overflows": 0,
             "rescans": 0}
    fd = _check(libc().inotify_init1(IN_CLOEXEC | IN_NONBLOCK), "inotify_init1")
    conn = sx.open_db(db_path, write=True)
    ui = UserIndex(lower, conn, fd)
    try:
        t = now_ns()
        conn.execute("BEGIN")
        stats["scanned"] = ui.walk("")
        conn.execute("COMMIT")
        conn.execute("ANALYZE")
        stats["scan_s"] = (now_ns() - t) / 1e9
        stats["watches"] = len(ui.wd)
        os.write(ready, b"ready\n")
        os.close(ready)
        while True:
            select.select([fd], [], [], 1.0)
            buf = _drain(fd)
            if not buf:
                continue
            dirty, overflow = set(), False
            for wd, mask, name in parse_inotify(buf):
                stats["events"] += 1
                if mask & IN_Q_OVERFLOW:
                    overflow = True
                    continue
                d = ui.wd.get(wd)
                if mask & IN_IGNORED:
                    ui.wd.pop(wd, None)
                    continue
                if d is None:
                    continue
                dirty.add(f"{d}/{name}" if d and name else (name or d))
            conn.execute("BEGIN")
            if overflow:
                stats["overflows"] += 1
                stats["rescans"] += 1
                ui.rescan()
            for p in sorted(dirty, key=lambda p: (p.count("/"), p)):
                ui.refresh(p)
            conn.execute("COMMIT")
            stats["batches"] += 1
    except Stop:
        pass
    finally:
        stats["watches_failed"] = ui.watches_failed
        stats["watches_end"] = len(ui.wd)
        _write_stats(stats_path, stats)


# ---- starting and stopping (the harness, as root) --------------------------------------------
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


def _sysctl(name):
    try:
        with open(f"/proc/sys/fs/{name}") as f:
            return int(f.read())
    except OSError:
        return None


class Daemon:
    """The running daemons of one SQL back end; pids are named daemon-* so that the collector
    samples each with its descendants (the broker's per-connection children)."""

    def __init__(self, system, state):
        self.system, self.state, self.pids, self.stats_files = system, state, {}, []
        self.info = {"system": system, "state": state}

    def stop(self):
        for pid in self.pids.values():
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for pid in self.pids.values():
            try:
                os.waitpid(pid, 0)
            except ChildProcessError:
                pass
        out = dict(self.info)
        out["daemons"] = []
        for path in self.stats_files:
            try:
                with open(path) as f:
                    out["daemons"].append(json.load(f))
            except (OSError, ValueError) as e:
                out["daemons"].append({"stats": path, "error": str(e)})
        return out


def start(system, lower, state, say, uids=UIDS):
    """Create state (which must not exist), start the daemons of system and wait until each has
    finished its initial scan; returns a Daemon."""
    os.makedirs(state)
    os.chmod(state, 0o755)
    dm = Daemon(system, state)
    dm.info["fs_of_state"] = os.statvfs(state).f_fsid != os.statvfs(lower).f_fsid
    dm.info["inotify"] = {n: _sysctl(f"inotify/{n}") for n in
                          ("max_user_watches", "max_queued_events", "max_user_instances")}
    t = now_ns()
    if system == "sql-root":
        priv = os.path.join(state, "root")
        os.mkdir(priv, 0o700)            # the copy of every permission: root's only
        sock = os.path.join(state, "sock")
        os.mkdir(sock, 0o755)
        db = os.path.join(priv, "index.db")
        st = os.path.join(state, "follower.json")
        dm.pids["daemon-follower"] = _spawn(follow_root, lower, db, st)
        dm.stats_files.append(st)
        say(f"sql-root follower ready in {(now_ns() - t) / 1e9:.2f} s")
        st = os.path.join(state, "broker.json")
        dm.pids["daemon-broker"] = _spawn(serve_broker, db, os.path.join(sock, "broker.sock"),
                                          st)
        dm.stats_files.append(st)
    elif system == "sql-user":
        dirs = sum(1 for _ in os.walk(lower))
        dm.info["directories"] = dirs
        need = dirs * len(uids)
        cur = dm.info["inotify"]["max_user_watches"]
        if cur is not None and cur < need:
            with open("/proc/sys/fs/inotify/max_user_watches", "w") as f:
                f.write(str(need))
            dm.info["inotify_raised"] = {"max_user_watches": need}
        for uid in uids:
            d = os.path.join(state, f"u{uid}")
            os.mkdir(d, 0o700)
            os.chown(d, uid, uid)
            st = os.path.join(d, "follower.json")
            dm.pids[f"daemon-follower{uid}"] = _spawn(follow_user, uid, lower,
                                                       os.path.join(d, "index.db"), st)
            dm.stats_files.append(st)
    else:
        raise ValueError(system)
    dm.info["start_s"] = (now_ns() - t) / 1e9
    return dm
