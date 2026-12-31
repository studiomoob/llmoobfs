# SPDX-License-Identifier: LGPL-2.1-or-later
"""Capability detection and the Domain object (client contract section 7).

Domain(path).query(...) asks the kernel when the directory is on a mounted layer that serves
QUERY2, and otherwise walks the directory with the kernel's rules (moobfs.scan). Both give the
same answers; the kernel is the fast path, the scan the fallback.
"""
import ctypes
import errno
import fcntl
import os
import sys

from . import _uapi as u
from ._libc import libc
from . import forms
from . import query as q
from . import scan
from .attrs import Value

BACKENDS = ("auto", "kernel", "scan")
# what to do with files the kernel did not evaluate for the caller (ADR-0063 feature 1)
UNEVALUATED = ("report", "walk", "ignore")


def _statfs_f_type(raw, machine=None, byteorder=sys.byteorder):
    """f_type from the bytes of a struct statfs that statfs(2) filled on machine (default: this
    one). glibc starts the struct with f_type, a __fsword_t (a long) on every Linux ABI but
    s390x, where f_type and f_bsize are each an unsigned int (bits/statfs.h); reading a long
    there gave f_type << 32 | f_bsize (journal 0280)."""
    if machine is None:
        machine = os.uname().machine
    if machine == "s390x":
        return int.from_bytes(raw[:4], byteorder, signed=False)
    return int.from_bytes(raw[:ctypes.sizeof(ctypes.c_long)], byteorder, signed=True)


def layer_mounted(path):
    """True when path is on a mounted moobfs_layer (statfs type 0x4d4f4f42). False on systems
    other than Linux. Does not open the mount root."""
    if not sys.platform.startswith("linux"):
        return False
    buf = ctypes.create_string_buffer(256)   # struct statfs; f_type is its first word
    if libc().statfs(os.fsencode(path), buf) != 0:
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e), path)
    return _statfs_f_type(buf.raw) == u.FS_MAGIC


def get_info(mount_root):
    """MOOB_IOC_GET_INFO on the mount root, as a dict. The index counters are zero unless the
    caller has CAP_SYS_ADMIN (flags has FLAG_COUNTERS then). flags has FLAG_QUERY_SCOPED when
    the module serves scoped queries (moobfs.Scope)."""
    fd = os.open(mount_root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        return info_of_fd(fd)
    finally:
        os.close(fd)


def info_of_fd(fd):
    """MOOB_IOC_GET_INFO on an open descriptor of the mount root, as a dict."""
    info = u.Info()
    fcntl.ioctl(fd, u.IOC_GET_INFO, info)
    out = {name: getattr(info, name) for name, _ in u.Info._fields_ if name != "reserved"}
    out["lower_fs"] = info.lower_fs.decode(errors="replace")
    return out


def usable_info(info):
    """Contract section 7 step 2: domains on, index not off, not marked incomplete (older
    modules set that flag)."""
    f = info["flags"]
    return bool(f & u.FLAG_DOMAINS) and not f & (u.FLAG_INDEX_OFF | u.FLAG_INDEX_INCOMPLETE)


class Domain:
    """A domain directory. backend is "auto" (kernel when served, else scan), "kernel" (never
    scan) or "scan" (never ask the kernel). With on_refusal="scan", a QueryRefused from the
    kernel is answered by the scan instead of raised. last_backend says which one answered;
    stats counts the QUERY2 and QUERY2_BATCH calls ("query2_calls"), the QUERY3 calls
    ("query3_calls") and the walks ("scans", the completion walks included).

    Files that fail the homogeneity rule are in no kernel answer (spec-query-v2 section 3). For
    query() and batch(), unevaluated says what to do about them (ADR-0063 feature 1, spec
    section 4.8):
      "report" (default): ask the kernel with MOOB_QUERY2_F_REPORT and keep its answer;
          last_unevaluated is True when the kernel said the domain holds such files (the answer
          may lack files the caller could read), False when it said none.
      "walk": as "report", and when the kernel says so, answer instead from a walk of the
          directory as the caller (moobfs.scan with rule=False): every file the caller can
          read, at the cost of a walk; last_backend is then "walk".
      "ignore": do not ask (the requests of a module older than the flag).
    last_unevaluated is None when the kernel did not say: the scan answered, unevaluated is
    "ignore", the kernel does not report the domain to this caller (a Scope whose caller may
    search the domain directory but not list it: MOOB_QUERY2_OUT_UNREPORTED), the module
    predates the flag (it refused it with EINVAL once; report is then
    False and the flag is not sent again), or the call was find(), which does not ask. The
    rule-applying scan leaves the same files out and does not report them.

    For a query confined to a directory below the domain directory, see moobfs.Scope."""

    scoped = False          # MOOB_QUERY2_F_SCOPED on every request (moobfs.Scope)
    _cursor_scope = b""     # what binds a find() cursor to the directory, besides the query

    def __init__(self, path, backend="auto", on_refusal="raise", unevaluated="report"):
        if backend not in BACKENDS:
            raise ValueError(f"backend is one of {', '.join(BACKENDS)}")
        if on_refusal not in ("raise", "scan"):
            raise ValueError('on_refusal is "raise" or "scan"')
        if unevaluated not in UNEVALUATED:
            raise ValueError(f"unevaluated is one of {', '.join(UNEVALUATED)}")
        self.path = os.path.abspath(path)
        self.backend, self.on_refusal, self.unevaluated = backend, on_refusal, unevaluated
        self.last_backend = None
        self.last_unevaluated = None
        self.report = None  # unknown until asked; False after the module refused the flag
        self.stats = {"query2_calls": 0, "query3_calls": 0, "scans": 0}
        self.query3 = None  # unknown until asked; False after the module refused it
        self.mounted = layer_mounted(self.path) if backend != "scan" else False

    def _kernel(self, call):
        fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            return call(fd)
        finally:
            os.close(fd)

    def _scan(self, scan_call):
        self.last_backend = "scan"
        self.stats["scans"] += 1
        return scan_call()

    def _reported(self, fd, call):
        """call(fd, report, seen) with MOOB_QUERY2_F_REPORT when unevaluated asks for it and the
        module has not refused it, setting last_unevaluated; once without it when the module
        refuses the flag (a module older than ADR-0063 feature 1)."""
        if self.unevaluated != "ignore" and self.report is not False:
            seen = {"unevaluated": False, "unreported": False}
            try:
                out = call(fd, True, seen)
            except q.ReportUnsupported:
                pass
            else:
                self.report = True
                # unreported: a scoped caller that may not list the domain directory is not
                # told (spec-query-v2 section 4.8), so the state is unknown
                self.last_unevaluated = None if seen["unreported"] else seen["unevaluated"]
                return out
            # EINVAL with the flag: the same request without it tells an older module from an
            # invalid request (which raises again)
            out = call(fd, False, None)
            self.report = False
            return out
        return call(fd, False, None)

    def _answer(self, kernel_call, scan_call, walk_call=None):
        """kernel_call(fd) answers from the kernel; with walk_call, kernel_call takes (fd,
        report, seen) instead, and walk_call() completes a reported answer (unevaluated)."""
        self.last_unevaluated = None
        if self.backend == "scan" or (self.backend == "auto" and not self.mounted):
            return self._scan(scan_call)
        try:
            if walk_call is None:
                out = self._kernel(kernel_call)
            else:
                out = self._kernel(lambda fd: self._reported(fd, kernel_call))
        except q.KernelUnavailable:
            if self.backend == "kernel":
                raise
            return self._scan(scan_call)
        except q.QueryRefused:
            if self.on_refusal != "scan":
                raise
            return self._scan(scan_call)
        self.last_backend = "kernel"
        if walk_call is not None and self.last_unevaluated and self.unevaluated == "walk":
            self.stats["scans"] += 1
            out = walk_call()
            self.last_backend = "walk"
        return out

    def query(self, *terms, order=None, values=None):
        """Every answer of the terms (all must hold), as a list of Match. Without order the
        order is unspecified.

        With values, up to 4 attribute names, each answer is a Valued that also carries those
        attributes' values (None when absent), from QUERY3 (spec-query-v2 section 4.6). The
        kernel's values are the index's; a value the kernel is not sure is absent
        (MOOB_RES_VALUES_INCOMPLETE), every value on a module without QUERY3, and every value
        of a scan are read from the file with getxattr, as the caller."""
        if values is None:
            return self._answer(
                lambda fd, report, seen: q.kernel_query(fd, terms, order, stats=self.stats,
                                                        scoped=self.scoped, report=report,
                                                        seen=seen),
                lambda: scan.scan_query(self.path, terms, order),
                lambda: self._walk_query(terms, order))
        names = q.check_projection(values)
        return self._answer(
            lambda fd, report, seen: self._kernel_valued(fd, terms, order, names, report, seen),
            lambda: [self._read_values(m.path, m.ino, names)
                     for m in scan.scan_query(self.path, terms, order)],
            lambda: [self._read_values(m.path, m.ino, names)
                     for m in self._walk_query(terms, order)])

    def _walk_query(self, terms, order):
        """The completion of a reported answer: the caller's own walk (ADR-0063 feature 1)."""
        return scan.scan_query(self.path, terms, order, rule=False)

    def _kernel_valued(self, fd, terms, order, names, report=False, seen=None):
        if self.query3 is not False:
            try:
                out = q.kernel_query3(fd, terms, names, order, stats=self.stats,
                                      scoped=self.scoped, report=report, seen=seen)
            except q.Query3Unsupported:
                pass
            else:
                self.query3 = True
                return [self._read_values(r.path, r.ino, names, r.values) if r.incomplete
                        else r for r in out]
        matches = q.kernel_query(fd, terms, order, stats=self.stats, scoped=self.scoped,
                                 report=report, seen=seen)
        if self.query3 is None:
            self.query3 = False  # QUERY2 answered what QUERY3 refused: a module without it
        return [self._read_values(m.path, m.ino, names) for m in matches]

    def _read_values(self, path, ino, names, known=None):
        """A Valued whose missing values are read from the file: absent when it has no such
        attribute, when the attribute is raw or not validly encoded (the index's rules), or
        when the path is unknown or the file is gone."""
        got = dict(known or {})
        for n in names:
            if got.get(n) is not None:
                continue
            got[n] = None
            if path is None:
                continue
            try:
                raw = self._getxattr(path, u.PREFIX + n)
            except OSError:
                continue
            v = Value.decode(raw)
            got[n] = v if v is not None and v.type != u.T_RAW else None
        return q.Valued(path, ino, got, False)

    def _getxattr(self, path, name):
        """The raw value of name on the result at path, without following a final link."""
        return os.getxattr(os.path.join(self.path, path), name, follow_symlinks=False)

    def _open_result(self, path, flags):
        """A descriptor of the result at path (relative to this directory)."""
        return os.open(os.path.join(self.path, path), flags)

    def _same_file(self, st, ino):
        """Whether st, of the file opened at a result's path, is the result's inode."""
        return st.st_ino == ino

    def _file_values(self, path, ino, names):
        """{name: Value or None} of names read from the file at path (relative to the domain),
        or None when path no longer names inode ino: renamed, replaced or removed since the
        kernel returned it. The values are read through the descriptor whose inode was
        checked, so they are that file's. Other errors are raised."""
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC
        try:
            fd = self._open_result(path, flags)
        except OSError as err:
            # EXDEV: a Scope's lookup would leave its descriptor's subtree or mount
            if err.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP, errno.ESTALE,
                             errno.EXDEV):
                return None
            raise
        try:
            if not self._same_file(os.fstat(fd), ino):
                return None
            out = {}
            for n in names:
                try:
                    raw = os.getxattr(fd, u.PREFIX + n)
                except OSError as err:
                    if err.errno not in (errno.ENODATA, errno.EOPNOTSUPP, errno.EACCES,
                                         errno.EPERM):
                        raise
                    out[n] = None     # absent, or refused as QUERY3 reports it: absent
                    continue
                v = Value.decode(raw)
                out[n] = v if v is not None and v.type != u.T_RAW else None
            return out
        finally:
            os.close(fd)

    def batch(self, requests):
        """Answers of up to 8 (terms, order) requests, one list each: "in a set" is one request
        per value, and the union is the caller's (contract section 6)."""
        requests = [(tuple(t), o) for t, o in requests]
        return self._answer(
            lambda fd, report, seen: q.kernel_batch(fd, requests, stats=self.stats,
                                                    scoped=self.scoped, report=report,
                                                    seen=seen),
            lambda: scan.scan_batch(self.path, requests),
            lambda: self._walk_batch(requests))

    def _walk_batch(self, requests):
        return scan.scan_batch(self.path, requests, rule=False)

    def find(self, *where, order=None, limit=None, cursor=None, values=None):
        """The answers of an expression the kernel cannot take in one call, as a forms.Page
        (results, cursor): Terms, forms.In ("any of these values") and forms.Not ANDed, or one
        forms.Or of such conjunctions; more than four terms are allowed (journal 0341).

        Every result is one the kernel returned (QUERY2, QUERY2_BATCH or QUERY3 on this
        directory, or the walk with the kernel's rules when the scan answers); the library only
        drops, deduplicates and orders. Without order: every answer, each inode once, in inode
        order, and cursor None. With order: in that order, at most limit of them, and a cursor
        to pass back for the next ones (None exactly when nothing follows; a cursor needs an
        order); "first N by updated_at where kind is one of a, b, c" is exact. values: as in
        query(); a value that cannot be read (a result without a path) is None and the result
        is marked incomplete. The residual terms and Nots are checked on the index's values
        (QUERY3); forms.PathUnknown, a QueryRefused, when a check needs a value from a file the
        kernel gave no path for."""
        values = forms.check_find(order, limit, values, cursor)
        conjs = forms.normalize(where, order)
        return self._answer(
            lambda fd: forms.kernel_find(self, fd, conjs, order, limit, cursor, values),
            lambda: forms.scan_find(self, scan.candidates(self.path), conjs, order, limit,
                                    cursor, values))
