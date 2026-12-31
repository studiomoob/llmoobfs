#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""A watcher that keeps the Letta adapter's attributes fresh (ADR-0064 phase 2, journal 0399).

Letta Code writes its memory files in place (writeUtf8Text: fs.writeFile, at letta-code
v0.34.130), atomic writers rename a temporary file over the name, and git's checkout unlinks the
old file and creates a new one (entry.c; journal 0399 said "by rename", corrected in journal
0408). Either way the file's typed attributes, set by
bench/agent-trials/letta_adapter.py from its front matter, are stale until someone sets them
again. This watcher does that from inotify(7): one watch per directory below ROOT, and on
IN_CLOSE_WRITE or IN_MOVED_TO of a .md file it calls the adapter's sync_file() for it. A new
directory gets its own watch and a scan; IN_Q_OVERFLOW causes a full scan. IN_ATTRIB is not
watched, so the watcher's own setxattr does not wake it. Hidden names (.git, temporary files)
are left out, as Letta leaves them out.

The time between a write and the watcher's update is a freshness window that MoobFS pays and
Letta's own selection (which reads every file) does not; the series measures it with its
probers, and the watcher logs, per update, when it read the event and when it was done.

    letta_watch.py ROOT [--as-uid UID] [--log FILE] [--poll-ms N]
                                    # until stdin closes; "ready" after a scan
    letta_watch.py probe DIR        # does inotify see a write in DIR?

ROOT holds one memory directory per space (the MoobFS mount with domain_depth=1); each space's
format is detected from its root MEMORY.md. Linux for inotify (ctypes, the C library); --poll-ms
falls back to comparing mtimes every N ms (also what the offline tests use).

One watcher per writing user (the maintainer's decision of 2026-12-30, journal 0399; driven by
bench/compare-mcp/lettasys.py, journal 0408): started as root with --as-uid UID, it imports
what it needs, becomes UID with its scenario groups, and from then on watches the directories
UID may read and updates only the files UID may write (setting a user.* attribute of a regular
file needs write permission, xattr_permission in fs/xattr.c); the others are left to their
writers' watchers and counted as skipped. Without --as-uid it runs as whoever starts it (the
phase-2 smoke ran one as root).
"""
import ctypes
import ctypes.util
import json
import os
import select
import struct
import sys
import threading
import time

IN_MODIFY, IN_ATTRIB, IN_CLOSE_WRITE = 0x2, 0x4, 0x8
IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x40, 0x80, 0x100, 0x200
IN_DELETE_SELF, IN_Q_OVERFLOW, IN_IGNORED, IN_ISDIR = 0x400, 0x4000, 0x8000, 0x40000000
IN_NONBLOCK, IN_CLOEXEC = 0o4000, 0o2000000
MASK = IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE | IN_DELETE_SELF
EVENT = struct.Struct("iIII")


def parse_events(buf):
    """[(wd, mask, cookie, name)] from a read of an inotify descriptor."""
    out, i = [], 0
    while i + EVENT.size <= len(buf):
        wd, mask, cookie, n = EVENT.unpack_from(buf, i)
        name = buf[i + EVENT.size:i + EVENT.size + n].split(b"\0", 1)[0]
        out.append((wd, mask, cookie, os.fsdecode(name)))
        i += EVENT.size + n
    return out


class Inotify:
    def __init__(self):
        self.libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
        self.fd = self.libc.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")

    def add(self, path, mask=MASK):
        wd = self.libc.inotify_add_watch(self.fd, os.fsencode(path), mask)
        if wd < 0:
            raise OSError(ctypes.get_errno(), f"inotify_add_watch {path}")
        return wd

    def read(self, timeout):
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return []
        try:
            return parse_events(os.read(self.fd, 1 << 16))
        except BlockingIOError:
            return []

    def close(self):
        os.close(self.fd)


def visible(rel):
    return not any(part.startswith(".") for part in rel.split("/"))


SKIP = "skip"


def default_sync(root):
    """sync_one(rel) with the adapter: rel is <space>/<path below the space's memory dir>.
    A file this process may not write is not synced (SKIP): its writer's watcher does it."""
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, "..", "agent-trials"))
    import letta_adapter as la
    formats = {}

    def sync_one(rel):
        space, sub = rel.split("/", 1)
        d = os.path.join(root, space)
        if space not in formats:
            formats[space] = la.detect_format(d)
        if sub == "MEMORY.md":
            formats[space] = "memfs-v2"
        if not os.access(os.path.join(d, sub), os.W_OK):
            return SKIP
        return la.sync_file(d, sub, formats[space])
    return sync_one


class Watcher:
    """Keeps sync_one(rel) called for every .md file below root whose content changed. With
    poll_ms, mtimes are compared every poll_ms instead of reading inotify."""

    def __init__(self, root, sync_one, log=None, poll_ms=None):
        self.root, self.sync_one, self.log, self.poll_ms = root, sync_one, log, poll_ms
        self.ino = None if poll_ms else Inotify()
        self.wds = {}                 # wd -> rel directory ("" for root)
        self.mtimes = {}              # rel -> (mtime_ns, ino), for polling
        self.synced = self.errors = self.overflows = self.skipped = 0
        self.stop = threading.Event()

    def _record(self, rel, t_read, err=None):
        self.synced += 1
        if err:
            self.errors += 1
        if self.log:
            self.log.write(json.dumps({"path": rel, "t_read": t_read,
                                       "t_done": time.clock_gettime_ns(time.CLOCK_MONOTONIC),
                                       "err": err}) + "\n")

    def _sync(self, rel, t_read):
        try:
            if self.sync_one(rel) is SKIP:
                self.skipped += 1
                return
            self._record(rel, t_read)
        except FileNotFoundError:
            pass                          # gone again before it was read: nothing to index
        except OSError as e:
            self._record(rel, t_read, f"{type(e).__name__}: {e}")

    def scan(self, rel_dir=""):
        """Watch rel_dir and every directory below it, and sync every .md file there."""
        t = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        top = os.path.join(self.root, rel_dir)
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            drel = os.path.relpath(dirpath, self.root)
            drel = "" if drel == "." else drel
            if self.ino:
                try:
                    self.wds[self.ino.add(dirpath)] = drel
                except OSError:
                    continue
            for f in sorted(filenames):
                rel = f"{drel}/{f}" if drel else f
                if f.endswith(".md") and visible(rel) and "/" in rel:
                    if not self.ino:
                        try:
                            st = os.stat(os.path.join(self.root, rel))
                            self.mtimes[rel] = (st.st_mtime_ns, st.st_ino)
                        except OSError:
                            continue
                    self._sync(rel, t)

    def handle(self, events):
        t = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        todo = []
        for wd, mask, _, name in events:
            if mask & IN_Q_OVERFLOW:
                self.overflows += 1
                self.scan()
                return
            if mask & (IN_IGNORED | IN_DELETE_SELF):
                self.wds.pop(wd, None)
                continue
            d = self.wds.get(wd)
            if d is None or not name:
                continue
            rel = f"{d}/{name}" if d else name
            if not visible(rel):
                continue
            if mask & IN_ISDIR:
                if mask & (IN_CREATE | IN_MOVED_TO):
                    self.scan(rel)
                continue
            if mask & (IN_CLOSE_WRITE | IN_MOVED_TO) and name.endswith(".md") and "/" in rel \
                    and rel not in todo:
                todo.append(rel)
        for rel in todo:
            self._sync(rel, t)

    def poll(self):
        t = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        seen = {}
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for f in sorted(filenames):
                rel = os.path.relpath(os.path.join(dirpath, f), self.root)
                if not (f.endswith(".md") and visible(rel) and "/" in rel):
                    continue
                try:
                    st = os.stat(os.path.join(self.root, rel))
                except OSError:
                    continue
                seen[rel] = (st.st_mtime_ns, st.st_ino)
                if self.mtimes.get(rel) != seen[rel]:
                    self._sync(rel, t)
        self.mtimes = seen

    def run(self):
        while not self.stop.is_set():
            if self.ino:
                self.handle(self.ino.read(0.1))
            else:
                self.poll()
                self.stop.wait(self.poll_ms / 1000.0)
        if self.ino:
            self.ino.close()


def become(uid):
    """Turn this process into uid with the scenario's groups (scenario.groups_of)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import scenario
    gids = scenario.groups_of(uid)
    os.setgroups(gids)
    os.setgid(gids[0])
    os.setuid(uid)
    if os.getuid() != uid or os.geteuid() != uid:
        raise SystemExit(f"letta_watch: could not become uid {uid}")


def probe(d):
    """Whether inotify on d reports a write made in d (by this process, through d)."""
    ino = Inotify()
    ino.add(d)
    p = os.path.join(d, ".letta-watch-probe.md")
    with open(p, "w") as f:
        f.write("probe\n")
    ev = ino.read(1.0)
    os.unlink(p)
    ino.close()
    seen = [(hex(m), n) for _, m, _, n in ev]
    print(json.dumps({"dir": d, "events": seen,
                      "close_write_seen": any(m & IN_CLOSE_WRITE for _, m, _, _ in ev)}))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root")
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--log")
    ap.add_argument("--poll-ms", type=float)
    ap.add_argument("--as-uid", type=int,
                    help="become UID (with the scenario's groups) after the imports")
    a = ap.parse_args(argv)
    if a.root == "probe":
        probe(a.arg)
        return
    log = open(a.log, "w", buffering=1) if a.log else None
    sync_one = default_sync(a.root)      # imports the adapter (and moobfs) while still root
    if a.as_uid is not None:
        become(a.as_uid)
    w = Watcher(a.root, sync_one, log, a.poll_ms)
    t = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    w.scan()
    print(json.dumps({"ready": True, "uid": os.geteuid(), "synced": w.synced,
                      "skipped": w.skipped, "errors": w.errors,
                      "scan_ms": (time.clock_gettime_ns(time.CLOCK_MONOTONIC) - t) / 1e6}),
          flush=True)
    t = threading.Thread(target=w.run, daemon=True)
    t.start()
    sys.stdin.read()                     # the driver closes stdin to stop the watcher
    w.stop.set()
    t.join()
    if log:
        log.close()
    print(json.dumps({"done": True, "uid": os.geteuid(), "synced": w.synced,
                      "skipped": w.skipped, "errors": w.errors, "overflows": w.overflows}),
          flush=True)


if __name__ == "__main__":
    main()
