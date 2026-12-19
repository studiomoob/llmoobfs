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
"""
import errno
import os
import stat
import struct

from . import _uapi as u
from . import query as q
from .domain import Domain, info_of_fd

_O_PATH = getattr(os, "O_PATH", os.O_RDONLY)
_STEP_FLAGS = _O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC
_MAX_UP = 64        # the kernel stops at 64 levels below the mount root
PROBE = q.Term("moobfs_scope_probe", "exists")


def scope_supported(info):
    """True when GET_INFO's flags say the module serves scoped queries
    (MOOB_FLAG_QUERY_SCOPED: a module with E14, index on and domains on)."""
    return bool(info["flags"] & u.FLAG_QUERY_SCOPED)


def info_near(fd):
    """GET_INFO of the layer that holds the directory fd, or None when it cannot be read: the
    mount root is found by opening ".." from fd until the device changes, and GET_INFO is
    answered only there (spec-m2 section 4). None also when a directory on the way may not be
    opened (an agent that holds only its scope), when the layer is reached through a bind mount
    of a subdirectory, and on anything that is not a layer."""
    try:
        dev = os.fstat(fd).st_dev
        cur = os.dup(fd)
    except OSError:
        return None
    try:
        for _ in range(_MAX_UP):
            try:
                parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=cur)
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
            return info_of_fd(cur)
        except OSError:
            return None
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

    Raises ScopeUnsupported (a KernelUnavailable) when the module or the directory cannot
    serve a scoped query, ScopeRemoved (a FileNotFoundError) when the directory was removed,
    PermissionError (EACCES) when the caller lacks read and search on the scope or on a
    directory between the domain and the scope, or search on the domain, QueryRefused as a
    Domain. Never answers from the domain directory or from a walk."""

    scoped = True

    def __init__(self, directory, info=None):
        if isinstance(directory, bool):
            raise TypeError("directory is a path or a descriptor")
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
        # a find() cursor names the directory it was made on, as the kernel's names the scope
        self._cursor_scope = b"scope" + struct.pack("<QQ", st.st_dev, st.st_ino)
        self.backend, self.on_refusal = "kernel", "raise"
        self.last_backend = None
        self.stats = {"query2_calls": 0, "query3_calls": 0, "scans": 0}
        self.query3 = None
        self.mounted = None
        self._info = info
        self.detected = None    # how support was established: "get_info" or "probe"

    def __repr__(self):
        return f"Scope({self.path if self.path is not None else self.fd!r})"

    def fileno(self):
        return self.fd

    def close(self):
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
        if self.detected is not None:
            return
        if self.fd < 0:
            raise ValueError("the Scope is closed")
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

    def _answer(self, kernel_call, scan_call):
        # scan_call is never used: a walk of this directory is not the kernel's scoped answer,
        # and a walk or a query of the domain would widen the scope
        self.check()
        out = kernel_call(self.fd)
        self.last_backend = "kernel"
        return out

    def _open_result(self, path, flags):
        """The result at path, below this descriptor, one component at a time and never
        through a symbolic link (the kernel's answer reached it so; a name swapped since is
        refused, not followed)."""
        parts = path.split("/")
        if any(p in ("", ".", "..") for p in parts):
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), path)
        cur, opened = self.fd, []
        try:
            for part in parts[:-1]:
                cur = os.open(part, _STEP_FLAGS, dir_fd=cur)
                opened.append(cur)
            return os.open(parts[-1], flags | os.O_NOFOLLOW, dir_fd=cur)
        finally:
            for fd in opened:
                os.close(fd)

    def _getxattr(self, path, name):
        fd = self._open_result(path, _READ_FLAGS)
        try:
            return os.getxattr(fd, name)
        finally:
            os.close(fd)
