# SPDX-License-Identifier: LGPL-2.1-or-later
"""Queries: terms, ordering, and MOOB_IOC_QUERY2 / QUERY2_BATCH / QUERY3 on a domain directory
(docs/spec-query-v2.md section 4).

The matching rules here are the kernel's (layer/index.c: term_check, entry_matches,
value_cmp), so that the scan of moobfs.scan and the kernel give the same answers.
"""
import ctypes
import errno
import fcntl
import os
import struct
from collections import namedtuple

from . import _uapi as u
from .attrs import TYPE_NAMES, Value, check_name, validate

OPS = {"==": u.OP_EQ, "<": u.OP_LT, "<=": u.OP_LE, ">": u.OP_GT, ">=": u.OP_GE,
       "prefix": u.OP_PREFIX, "exists": u.OP_EXISTS}
ORDER_TYPES = {"string": u.T_STRING, "int64": u.T_INT64, "double": u.T_DOUBLE, "time": u.T_TIME}
# EAGAIN: the domain kept changing while the call ran (spec-query-v2 sections 4.7 and 9)
RESOURCE_ERRNO = frozenset({errno.ENOMEM, errno.E2BIG, errno.ETIMEDOUT, errno.EDQUOT,
                            errno.EAGAIN})
UNAVAILABLE_ERRNO = frozenset({errno.ENOTTY, errno.ENODEV, errno.EOPNOTSUPP})
# A scoped call resolves its candidates with the domain's lock released, so directories renamed
# between its chunks give EAGAIN more often than to an unscoped one (spec-query-v2 section 4.7,
# "Directory renames"): it is sent again, fresh, up to this many times, then QueryRefused.
SCOPED_EAGAIN_RETRIES = 4

Match = namedtuple("Match", "path ino")
Match.__doc__ = """One answer: path relative to the directory the query was issued on, the domain
directory or, for a scoped query, the scope (None when the kernel had no name for the inode or
the name was longer than 256 bytes; a scoped query leaves such a result out instead), and inode
number."""


Valued = namedtuple("Valued", "path ino values incomplete")
Valued.__doc__ = """One answer of a query with values (QUERY3, spec-query-v2 section 4.6): path
and ino as in Match; values, a dict from each requested name to its Value or None when absent;
incomplete, True when the kernel was not sure of the absent ones (MOOB_RES_VALUES_INCOMPLETE)."""


class QueryRefused(OSError):
    """The kernel refused the query for a resource limit (ENOMEM, E2BIG, ETIMEDOUT, EDQUOT), or
    because the domain kept changing while it ran (EAGAIN). No result of that call is returned.
    For a Domain, the scan gives the same answer at a higher cost; a Scope never scans."""


class KernelUnavailable(OSError):
    """The descriptor does not serve QUERY2: not on a layer (ENOTTY, ENODEV), or domains or
    the index are off (EOPNOTSUPP)."""


class ScopeUnsupported(OSError):
    """A scoped query (spec-query-v2 section 4.7, ADR-0054) cannot be issued on this directory:
    the module predates scoped queries (GET_INFO lacks MOOB_FLAG_QUERY_SCOPED, or a probe was
    refused as an unknown flag), the directory is not the domain directory or a directory below
    it on a mounted layer (ENOTTY, ENODEV), or domains or the index are off (EOPNOTSUPP). The
    library never answers such a query from the whole domain or from a walk instead: that would
    widen what the caller asked for.

    Deliberately not a KernelUnavailable: code that catches KernelUnavailable to fall back to a
    Domain or a scan must not catch this (journal 0361, review finding R1)."""


class ReportUnsupported(Exception):
    """The module refused MOOB_QUERY2_F_REPORT (EINVAL): a module older than ADR-0063 feature 1,
    or a request invalid for another reason. Sending the same request without the flag tells
    which (moobfs.Domain does)."""


class ScopeRemoved(FileNotFoundError):
    """The scope directory was removed (ENOENT from a scoped query, spec-query-v2 section 4.7).
    The descriptor stays open but no longer names a directory of the domain."""


class Term:
    """One condition. op is one of ==, <, <=, >, >=, prefix, exists. missing_ok also accepts
    files without the attribute (MOOB_TERM_MISSING_OK); it cannot go with exists."""

    __slots__ = ("name", "op", "value", "missing_ok")

    def __init__(self, name, op, value=None, missing_ok=False):
        check_name(name)
        if op not in OPS:
            raise ValueError(f"unknown operator {op!r}")
        self.name, self.op, self.missing_ok = name, op, bool(missing_ok)
        if op == "exists":
            if value is not None or missing_ok:
                raise ValueError("exists takes no value and no missing_ok")
            self.value = None
            return
        v = Value.of(value)
        if v.type == u.T_RAW:
            raise ValueError("raw values are not indexed and cannot be queried")
        if op == "prefix" and v.type != u.T_STRING:
            raise ValueError("prefix needs a string")
        # a Value built by hand is checked too: _fill copies its payload into a fixed field
        reason = validate(v.encode())
        if reason:
            raise ValueError(f"term {name!r}: {reason}")
        self.value = v

    def matches(self, stored):
        """entry_matches: stored is the file's Value for this name, or None when absent."""
        if stored is None:
            return self.missing_ok
        if self.op == "exists":
            return True
        v = self.value
        if stored.type != v.type:
            return False
        if self.op == "prefix":
            return stored.payload.startswith(v.payload)
        a, b = sort_key(stored), sort_key(v)
        return {"==": a == b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[self.op]

    def __repr__(self):
        extra = ", missing_ok=True" if self.missing_ok else ""
        return f"Term({self.name!r}, {self.op!r}, {self.value!r}{extra})"


class Order:
    """Order by one attribute: only entries of this type take part; ties by inode number, in
    the same direction."""

    __slots__ = ("name", "type", "descending")

    def __init__(self, name, type_, descending=False):
        check_name(name)
        if type_ not in ORDER_TYPES:
            raise ValueError(f"order type is one of {', '.join(ORDER_TYPES)}")
        self.name, self.type, self.descending = name, ORDER_TYPES[type_], bool(descending)


def sort_key(v):
    """value_cmp within one type: signed integers, IEEE 754 order for doubles (double_key: -0.0
    sorts before 0.0 and is not equal to it), bytes for strings."""
    if v.type in (u.T_INT64, u.T_TIME):
        return struct.unpack("<q", v.payload)[0]
    if v.type == u.T_DOUBLE:
        bits = struct.unpack("<Q", v.payload)[0]
        return (~bits & 0xFFFFFFFFFFFFFFFF) if bits >> 63 else bits | (1 << 63)
    if v.type == u.T_BOOL:
        return v.payload[0]
    return v.payload


def check_request(terms, order):
    if len(terms) > u.MAX_TERMS:
        raise ValueError("at most 4 terms")
    if not terms and order is None:
        raise ValueError("a query needs a term or an order")
    if terms and order is None and all(t.missing_ok for t in terms):
        raise ValueError("at least one term must be without missing_ok, unless ordered")


def check_projection(names):
    """The names whose values come with the results: 1 to 4, distinct, valid names."""
    names = list(names)
    if not 0 < len(names) <= u.PROJ_MAX:
        raise ValueError(f"values of 1 to {u.PROJ_MAX} attributes")
    if len(set(names)) != len(names):
        raise ValueError("an attribute is named twice in values")
    for n in names:
        check_name(n)
    return names


def _fill(q, terms, order, limit, results, scoped=False, report=False):
    q.version, q.nterms, q.limit, q.results = u.QUERY2_VERSION, len(terms), limit, results
    q.flags = (u.QUERY2_F_SCOPED if scoped else 0) | (u.QUERY2_F_REPORT if report else 0)
    for i, t in enumerate(terms):
        c = q.terms[i]
        c.name, c.op = t.name.encode(), OPS[t.op]
        c.flags = u.TERM_MISSING_OK if t.missing_ok else 0
        if t.value is not None:
            # Term checked the value, but its payload can be replaced afterwards
            if len(t.value.payload) > u.VALUE_MAX:
                raise ValueError(f"term {t.name!r}: value longer than {u.VALUE_MAX} bytes")
            c.type, c.len = t.value.type, len(t.value.payload)
            ctypes.memmove(c.value, t.value.payload, len(t.value.payload))
    if order is not None:
        q.order_by = order.name.encode()
        q.order = u.ORDER_DESC if order.descending else u.ORDER_ASC
        q.order_type = order.type


def _matches(buf, count):
    out = []
    for r in buf[:count]:
        known = not r.flags & (u.RES_PATH_UNKNOWN | u.RES_PATH_TRUNCATED)
        out.append(Match(os.fsdecode(r.path[:r.path_len]) if known else None, r.ino))
    return out


def _ioctl_error(err, what="QUERY2", scoped=False):
    if scoped and err.errno in (errno.ENOTTY, errno.ENODEV):
        raise ScopeUnsupported(err.errno, f"scoped {what} not served on this directory: not the "
                               "domain directory or one below it on a mounted layer, or a module "
                               "that predates scoped queries") from err
    if scoped and err.errno == errno.EOPNOTSUPP:
        raise ScopeUnsupported(err.errno, f"scoped {what} not served: domains or the index are "
                               "off on this mount") from err
    if scoped and err.errno == errno.ENOENT:
        raise ScopeRemoved(err.errno, f"scoped {what}: the scope directory was removed") from err
    if err.errno in RESOURCE_ERRNO:
        raise QueryRefused(err.errno, f"{what} refused: {os.strerror(err.errno)}") from err
    if err.errno in UNAVAILABLE_ERRNO:
        raise KernelUnavailable(err.errno, f"{what} not served: {os.strerror(err.errno)}") from err
    raise err


def _run(fd, request, build, scoped=False, what="QUERY2", on_error=None):
    """Issue the ioctl on the first item of what build() returns, and return all of it. A
    scoped call refused with EAGAIN is built afresh and sent again, up to SCOPED_EAGAIN_RETRIES
    times (nothing of a refused call is used, spec-query-v2 section 4.3). on_error sees any
    other error first; then it is mapped by _ioctl_error."""
    for attempt in range(SCOPED_EAGAIN_RETRIES + 1):
        built = build()
        try:
            fcntl.ioctl(fd, request, built[0])
            return built
        except OSError as err:
            if err.errno == errno.EAGAIN and scoped and attempt < SCOPED_EAGAIN_RETRIES:
                continue
            if on_error is not None:
                on_error(err)
            _ioctl_error(err, what, scoped)
    raise AssertionError("unreachable")


def _report_error(report):
    """on_error for a call that set MOOB_QUERY2_F_REPORT: EINVAL is ReportUnsupported."""
    def check(err):
        if report and err.errno == errno.EINVAL:
            raise ReportUnsupported() from err
    return check


def _note(seen, q):
    """Record the reply's MOOB_QUERY2_OUT_UNEVALUATED in seen["unevaluated"] and its
    MOOB_QUERY2_OUT_UNREPORTED (the kernel did not report the domain to this caller, which may
    not list the domain directory: unknown) in seen["unreported"], each ORed over calls."""
    if seen is not None:
        seen["unevaluated"] = bool(seen.get("unevaluated")) or \
            bool(q.out_flags & u.QUERY2_OUT_UNEVALUATED)
        seen["unreported"] = bool(seen.get("unreported")) or \
            bool(q.out_flags & u.QUERY2_OUT_UNREPORTED)


def kernel_page(fd, terms, order=None, cursor=None, limit=u.MAX_LIMIT, stats=None, scoped=False,
                report=False, seen=None):
    """One QUERY2 call from cursor (None: the start): (list of Match, the cursor of the next
    page, or None when this was the last). Raises as kernel_query; a cursor the kernel no longer
    accepts raises OSError ESTALE. scoped sets MOOB_QUERY2_F_SCOPED (spec-query-v2 section
    4.7): fd may then be a directory below the domain directory, the paths are relative to it,
    and the cursor is bound to it (ESTALE on another scope or without the flag); a refusal
    raises ScopeUnsupported (ENOTTY) or ScopeRemoved (ENOENT), EACCES a PermissionError.
    report sets MOOB_QUERY2_F_REPORT (spec-query-v2 section 4.8): the reply's
    MOOB_QUERY2_OUT_UNEVALUATED is ORed into seen["unevaluated"]; a module that refuses the flag
    (EINVAL) raises ReportUnsupported."""
    terms = list(terms)
    check_request(terms, order)

    def build():
        q = u.Query2()
        buf = (u.Result * limit)()
        _fill(q, terms, order, limit, ctypes.addressof(buf), scoped, report)
        if cursor:
            ctypes.memmove(q.cursor, cursor, u.CURSOR)
        return q, buf
    q, buf = _run(fd, u.IOC_QUERY2, build, scoped, on_error=_report_error(report))
    _note(seen, q)
    if stats is not None:
        stats["query2_calls"] = stats.get("query2_calls", 0) + 1
    return _matches(buf, q.count), (bytes(q.cursor) if q.truncated else None)


def kernel_query(fd, terms, order=None, page=u.MAX_LIMIT, stats=None, scoped=False, report=False,
                 seen=None):
    """Every answer of one QUERY2 on an open domain directory (or, scoped, a directory below
    it), all pages followed. Raises QueryRefused or KernelUnavailable with no partial list.
    stats, a dict, counts the ioctl calls in "query2_calls". report and seen: as kernel_page,
    over every page."""
    out, cursor = [], None
    while True:
        got, cursor = kernel_page(fd, terms, order, cursor, page, stats, scoped, report, seen)
        out.extend(got)
        if cursor is None:
            return out


class Query3Unsupported(Exception):
    """The module refused QUERY3 as unknown (ENOTTY, or EINVAL for version 3): a module older
    than the projection, or a descriptor that serves no query at all; QUERY2 tells which."""


def _values(buf, r, names):
    """The values of one QUERY3 result, as {name: Value or None}."""
    raw = bytes(buf[r.values_off:r.values_off + r.values_len])
    if r.values_off + r.values_len > len(buf) or len(raw) != r.values_len:
        raise OSError(errno.EPROTO, "QUERY3 values outside the buffer")
    out, pos = {}, 0
    for name in names:
        if len(raw) - pos < ctypes.sizeof(u.ValueHead):
            raise OSError(errno.EPROTO, "QUERY3 values shorter than their heads")
        h = u.ValueHead.from_buffer_copy(raw, pos)
        pos += ctypes.sizeof(u.ValueHead)
        if h.len > u.VALUE_MAX or len(raw) - pos < h.len:
            raise OSError(errno.EPROTO, "QUERY3 value longer than its record")
        out[name] = None if h.type == u.VALUE_ABSENT else Value(h.type, raw[pos:pos + h.len])
        pos += h.len
    return out


def kernel_page3(fd, terms, names, order=None, cursor=None, limit=u.MAX_LIMIT, stats=None,
                 scoped=False, report=False, seen=None):
    """One QUERY3 call from cursor (None: the start): (list of Valued, the cursor of the next
    page, or None when this was the last). Raises as kernel_query3."""
    terms, names = list(terms), check_projection(names)
    check_request(terms, order)
    size = min(u.QUERY3_VALUES_MAX, limit * len(names) * (4 + u.VALUE_MAX))

    def build():
        q3 = u.Query3()
        buf = (u.Result3 * limit)()
        vals = (ctypes.c_uint8 * size)()
        _fill(q3.base, terms, order, limit, ctypes.addressof(buf), scoped, report)
        q3.base.version = u.QUERY3_VERSION
        if cursor:
            ctypes.memmove(q3.base.cursor, cursor, u.CURSOR)
        q3.values, q3.values_size, q3.nproj = ctypes.addressof(vals), size, len(names)
        for i, n in enumerate(names):
            q3.proj[i].value = n.encode()
        return q3, buf, vals

    def unsupported(err):
        # every module that serves the report flag knows QUERY3: EINVAL is the flag's first
        _report_error(report)(err)
        # scoped: a module that serves scoped queries knows QUERY3, so ENOTTY is the
        # descriptor's (ScopeUnsupported), not an older module's
        if err.errno == errno.EINVAL or (err.errno == errno.ENOTTY and not scoped):
            raise Query3Unsupported() from err
    q3, buf, vals = _run(fd, u.IOC_QUERY3, build, scoped, "QUERY3", unsupported)
    _note(seen, q3.base)
    if stats is not None:
        stats["query3_calls"] = stats.get("query3_calls", 0) + 1
    if q3.base.count > q3.base.limit or q3.values_used > q3.values_size:
        raise OSError(errno.EPROTO, "QUERY3 returned more than it was given room for")
    out = []
    for r in buf[:q3.base.count]:
        known = not r.flags & (u.RES_PATH_UNKNOWN | u.RES_PATH_TRUNCATED)
        out.append(Valued(os.fsdecode(r.path[:r.path_len]) if known else None, r.ino,
                          _values(vals, r, names), bool(r.flags & u.RES_VALUES_INCOMPLETE)))
    return out, (bytes(q3.base.cursor) if q3.base.truncated else None)


def kernel_query3(fd, terms, names, order=None, page=u.MAX_LIMIT, stats=None, scoped=False,
                  report=False, seen=None):
    """Every answer of one QUERY3 on an open domain directory, as Valued, all pages followed.
    The values are the index's (spec-query-v2 section 4.6). Raises Query3Unsupported when the
    module does not know QUERY3, else as kernel_query. stats counts "query3_calls"."""
    out, cursor = [], None
    while True:
        got, cursor = kernel_page3(fd, terms, names, order, cursor, page, stats, scoped, report,
                                   seen)
        out.extend(got)
        if cursor is None:
            return out


def kernel_batch(fd, requests, page=u.MAX_LIMIT, stats=None, scoped=False, report=False,
                 seen=None):
    """Answers of up to 8 (terms, order) requests in QUERY2_BATCH calls, all pages followed.
    Only a zero return is used: on any error every output of that call is dropped, and the
    error is raised (spec-query-v2 section 4.3). scoped flags every request of the batch, never
    some of them (a mixed batch is EINVAL, spec-query-v2 section 4.7). report sets
    MOOB_QUERY2_F_REPORT on every request; seen["unevaluated"] ORs their replies."""
    requests = [(list(t), o) for t, o in requests]
    if not 0 < len(requests) <= u.BATCH_MAX:
        raise ValueError("a batch holds 1 to 8 requests")
    for t, o in requests:
        check_request(t, o)
    answers = [[] for _ in requests]
    cursors = [bytes(u.CURSOR)] * len(requests)
    pending = list(range(len(requests)))
    while pending:
        def build():
            qs = (u.Query2 * len(pending))()
            bufs = [(u.Result * page)() for _ in pending]
            for slot, i in enumerate(pending):
                _fill(qs[slot], requests[i][0], requests[i][1], page,
                      ctypes.addressof(bufs[slot]), scoped, report)
                ctypes.memmove(qs[slot].cursor, cursors[i], u.CURSOR)
            b = u.Query2Batch(version=u.QUERY2_VERSION, nqueries=len(pending),
                              queries=ctypes.addressof(qs))
            return b, qs, bufs
        _, qs, bufs = _run(fd, u.IOC_QUERY2_BATCH, build, scoped,
                           on_error=_report_error(report))
        if stats is not None:
            stats["query2_calls"] = stats.get("query2_calls", 0) + 1
        nxt = []
        for slot, i in enumerate(pending):
            _note(seen, qs[slot])
            answers[i].extend(_matches(bufs[slot], qs[slot].count))
            if qs[slot].truncated:
                cursors[i] = bytes(qs[slot].cursor)
                nxt.append(i)
        pending = nxt
    return answers


def describe(terms, order=None):
    """A one-line text of a request, for logs and errors."""
    parts = [f"{t.name} {t.op}" + ("" if t.value is None else f" {t.value.python()!r}")
             + (" (or missing)" if t.missing_ok else "") for t in terms]
    if order is not None:
        parts.append(f"order by {order.name} {TYPE_NAMES[order.type]}"
                     + (" desc" if order.descending else ""))
    return "; ".join(parts)
