# SPDX-License-Identifier: LGPL-2.1-or-later
"""Queries confined to a directory below the domain directory (roadmap E14, ADR-0054,
docs/spec-query-v2.md section 4.7).

Scope(directory) opens the directory once and issues every query on that descriptor with
MOOB_QUERY2_F_SCOPED. The kernel answers with the results of the same query on the domain
directory that lie below the scope and that it can reach by name from the descriptor without
crossing a mount or a symbolic link; their paths are relative to the scope. The caller needs
read and search on the scope and on every directory between the domain directory and the
scope, and search on the domain directory; it need not be able to list the domain.

A Scope never answers from anything else. When the module cannot serve the scoped query (an
older module, a directory that is not in a domain, domains or the index off), it raises
ScopeUnsupported; it does not query the domain directory and does not walk the directory. A
client that fell back to the domain directory would hand an agent confined to notes/ the
answers of the whole domain: a widening of the scope it was given, which is a privilege bug in
whatever enforces that confinement (an MCP server, an agent host).

The descriptor, not the path, names the scope. A path given here is resolved once, when the
Scope is made (a symbolic link in it is followed then, as for any open); after that, a rename
of the directory or of one of its parents, or a link or another directory put in place of its
old name, does not move the Scope: it keeps querying the directory it opened. A directory
renamed stays in its domain (a rename across domains is EXDEV, spec-query-v2 section 5). A
scope removed raises ScopeRemoved.

A Scope may be shared between threads: its queries and close() take one lock, so close() never
releases the descriptor while a query is using it, and a query after close() raises ValueError.

When the library itself reads a result's values from the file (a value QUERY3 did not give),
it reaches the file below the descriptor as the kernel's proof does: with openat2(2) and
RESOLVE_BENEATH | RESOLVE_NO_XDEV | RESOLVE_NO_SYMLINKS where the kernel has it, else one
component at a time with O_NOFOLLOW and the descriptor's device checked at each step (which
does not see a bind mount of the same filesystem); and it uses the file only when its device
and inode number are the result's.
"""
import ctypes
import errno
import os
import stat
import struct
import sys
import threading

from . import _uapi as u
from . import query as q
from ._libc import libc
from .domain import Domain, info_of_fd

_O_PATH = getattr(os, "O_PATH", os.O_RDONLY)
_STEP_FLAGS = _O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_MAX_UP = 64        # the kernel stops at 64 levels below the mount root
PROBE = q.Term("moobfs_scope_probe", "exists")

# openat2(2): include/uapi/linux/openat2.h; the syscall number is 437 on every architecture
_SYS_OPENAT2 = 437
RESOLVE_NO_XDEV, RESOLVE_NO_SYMLINKS, RESOLVE_BENEATH = 0x01, 0x04, 0x08
_RESOLVE = RESOLVE_BENEATH | RESOLVE_NO_XDEV | RESOLVE_NO_SYMLINKS
_openat2_works = sys.platform.startswith("linux")


class _OpenHow(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_uint64), ("mode", ctypes.c_uint64),
                ("resolve", ctypes.c_uint64)]


def openat2_beneath(dir_fd, path, flags):
    """openat2(dir_fd, path, flags) with RESOLVE_BENEATH | RESOLVE_NO_XDEV |
    RESOLVE_NO_SYMLINKS, or None when the kernel (or a seccomp filter) does not offer it."""
    global _openat2_works
    if not _openat2_works:
        return None
    how = _OpenHow(flags | os.O_CLOEXEC, 0, _RESOLVE)
    fd = libc().syscall(ctypes.c_long(_SYS_OPENAT2), ctypes.c_int(dir_fd),
                        ctypes.c_char_p(os.fsencode(path)), ctypes.byref(how),
                        ctypes.c_size_t(ctypes.sizeof(how)))
    if fd >= 0:
        return fd
    e = ctypes.get_errno()
    if e in (errno.ENOSYS, errno.EPERM):
        _openat2_works = False
        return None
    raise OSError(e, os.strerror(e), path)


def scope_supported(info):
    """True when GET_INFO's flags say the module serves scoped queries
    (MOOB_FLAG_QUERY_SCOPED: a module with E14, index on and domains on)."""
    return bool(info["flags"] & u.FLAG_QUERY_SCOPED)


def info_near(fd):
    """GET_INFO of the layer that holds the directory fd, or None when it cannot be read: the
    mount root is found by opening ".." (O_PATH, which needs only search) from fd until the
    device changes, and GET_INFO is answered only there (spec-m2 section 4), on the root opened
    for reading. None also when that root may not be read (an agent that holds only its
    scope), when the layer is reached through a bind mount of a subdirectory, and on anything
    that is not a layer."""
    try:
        dev = os.fstat(fd).st_dev
        cur = os.dup(fd)
    except OSError:
        return None
    try:
        for _ in range(_MAX_UP):
            try:
                parent = os.open("..", _O_PATH | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=cur)
            except OSError:
                return None
            pst, cst = os.fstat(parent), os.fstat(cur)
            if pst.st_dev != dev or (pst.st_dev, pst.st_ino) == (cst.st_dev, cst.st_ino):
                os.close(parent)
                break
            os.close(cur)
            cur = parent
        else:
            return None
        try:
            top = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=cur)
        except OSError:
            return None
        try:
            return info_of_fd(top)
        except OSError:
            return None
        finally:
            os.close(top)
    finally:
        os.close(cur)


class Scope(Domain):
    """A directory below a domain directory (or the domain directory itself), queried with
    MOOB_QUERY2_F_SCOPED. directory is a path, opened here once, or an open descriptor of a
    directory, duplicated (the caller keeps and closes its own). query, batch and find work
    as on a Domain, with the kernel only, and return paths relative to this directory; find's
    cursors are bound to it. Close it with close() or use it as a context manager.

    info, GET_INFO's dict (moobfs.get_info), says whether the module serves scoped queries;
    without it the Scope reads GET_INFO from the layer's root when it can, and otherwise
    sends one scoped probe query. check() runs that detection; every query runs it first.

    Raises ScopeUnsupported (an OSError, not a KernelUnavailable) when the module, the mount or
    the directory cannot serve a scoped query; ScopeRemoved (a FileNotFoundError) when the
    directory was removed; PermissionError (EACCES) when the caller lacks read and search on
    the scope or on a directory between the domain and the scope, or search on the domain;
    QueryRefused for a resource limit, or EAGAIN still met after SCOPED_EAGAIN_RETRIES fresh
    attempts. Never answers from the domain directory or from a walk."""

    scoped = True

    def __init__(self, directory, info=None, unevaluated="report"):
        if isinstance(directory, bool):
            raise TypeError("directory is a path or a descriptor")
        # a Scope never walks: "walk" would answer from something other than the kernel
        if unevaluated not in ("report", "ignore"):
            raise ValueError('a Scope takes unevaluated "report" or "ignore"')
        if isinstance(directory, int):
            self.path = None
            self.fd = os.dup(directory)
        else:
            self.path = os.path.abspath(directory)
            self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            st = os.fstat(self.fd)
            if not stat.S_ISDIR(st.st_mode):
                raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR),
                                         self.path or f"descriptor {directory}")
        except BaseException:
            os.close(self.fd)
            raise
        self._dev = st.st_dev
        # A find() cursor names the directory it was made on by its inode number, as the
        # kernel's names the scope by its lower inode: not by the device, which the layer gets
        # anew at each mount, so that after a remount the kernel's ESTALE restarts the cursor
        # as for a domain instead of refusing it. The generation is not readable from user
        # space through the layer (it serves no FS_IOC_GETVERSION); a number reused by another
        # directory is caught by the kernel's cursor (ESTALE), and the restart answers for the
        # directory this Scope holds (journal 0361, review finding R6).
        self._cursor_scope = b"scope" + struct.pack("<Q", st.st_ino)
        self.backend, self.on_refusal, self.unevaluated = "kernel", "raise", unevaluated
        self.last_backend = None
        self.last_unevaluated = None
        self.report = None
        self.stats = {"query2_calls": 0, "query3_calls": 0, "scans": 0}
        self.query3 = None
        self.mounted = None
        self._info = info
        self._lock = threading.RLock()
        self.detected = None    # how support was established: "get_info" or "probe"

    def __repr__(self):
        return f"Scope({self.path if self.path is not None else self.fd!r})"

    def fileno(self):
        return self.fd

    def close(self):
        """Release the descriptor, after any query that is using it has finished."""
        with self._lock:
            if self.fd >= 0:
                os.close(self.fd)
                self.fd = -1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def check(self):
        """Establish once that the module serves scoped queries on this directory, or raise
        ScopeUnsupported (or the probe's own error: ScopeRemoved, PermissionError)."""
        with self._lock:
            self._check()

    def _check(self):
        if self.fd < 0:
            raise ValueError("the Scope is closed")
        if self.detected is not None:
            return
        info = self._info if self._info is not None else info_near(self.fd)
        if info is not None:
            if not scope_supported(info):
                raise q.ScopeUnsupported(
                    errno.ENOTTY, "this module does not serve scoped queries (GET_INFO has no "
                    "MOOB_FLAG_QUERY_SCOPED: a module older than roadmap E14, or domains or the "
                    "index off); the domain is not queried in its place")
            self.detected = "get_info"
            return
        try:
            q.kernel_page(self.fd, [PROBE], limit=1, scoped=True)
        except OSError as err:
            # the probe is valid in every module version but for the flag: a module that
            # predates it refuses the flag on the domain directory with EINVAL
            if err.errno == errno.EINVAL:
                raise q.ScopeUnsupported(
                    errno.EINVAL, "the module refused MOOB_QUERY2_F_SCOPED as an unknown flag: "
                    "a module older than roadmap E14; the domain is not queried in its place") \
                    from err
            raise
        self.detected = "probe"

    def _answer(self, kernel_call, scan_call, walk_call=None):
        # scan_call and walk_call are never used: a walk of this directory is not the kernel's
        # scoped answer, and a walk or a query of the domain would widen the scope. The lock
        # keeps close() from releasing the descriptor (whose number another open could then
        # take) while the call uses it (journal 0361, review finding R7). last_unevaluated is
        # the domain's (spec-query-v2 section 4.8): it may be True when no such file lies below
        # the scope, and it is None when the caller may search the domain directory but not
        # list it (the kernel replies MOOB_QUERY2_OUT_UNREPORTED; review finding F2, journal
        # 0393).
        with self._lock:
            self._check()
            self.last_unevaluated = None
            out = (kernel_call(self.fd) if walk_call is None
                   else self._reported(self.fd, kernel_call))
            self.last_backend = "kernel"
            return out

    def _open_result(self, path, flags):
        """The result at path, below this descriptor, never through a symbolic link and never
        onto another mount: openat2(2) with RESOLVE_BENEATH | RESOLVE_NO_XDEV |
        RESOLVE_NO_SYMLINKS where available, else one component at a time with O_NOFOLLOW and
        the device checked at each step (EXDEV when it changes)."""
        parts = path.split("/")
        if any(p in ("", ".", "..") for p in parts):
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), path)
        if self.fd < 0:
            raise ValueError("the Scope is closed")
        fd = openat2_beneath(self.fd, path, flags | os.O_NOFOLLOW)
        if fd is not None:
            return fd
        cur, opened = self.fd, []
        try:
            for part in parts[:-1]:
                cur = os.open(part, _STEP_FLAGS, dir_fd=cur)
                opened.append(cur)
                if os.fstat(cur).st_dev != self._dev:
                    raise OSError(errno.EXDEV, os.strerror(errno.EXDEV), path)
            return os.open(parts[-1], flags | os.O_NOFOLLOW, dir_fd=cur)
        finally:
            for fd in opened:
                os.close(fd)

    def _same_file(self, st, ino):
        return st.st_dev == self._dev and st.st_ino == ino

    def _read_values(self, path, ino, names, known=None):
        """As Domain's, but a value is read only from the file whose device and inode number are
        the result's (journal 0361, review finding R5); otherwise it is absent."""
        got = dict(known or {})
        need = [n for n in names if got.get(n) is None]
        fresh = None
        if need and path is not None:
            try:
                fresh = self._file_values(path, ino, need)
            except OSError:
                fresh = None
        for n in need:
            got[n] = fresh.get(n) if fresh is not None else None
        return q.Valued(path, ino, got, False)
