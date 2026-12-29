# SPDX-License-Identifier: GPL-2.0-only
"""The query channel of E10's FUSE opponent (bench/e10/e10.h), in Python, for the harness's
fuse-kernel and fuse-user back ends (ADR-0061 section 6 (b), journal 0389).

The opponent is used unchanged: a control file, E10_CTL_NAME, at the root of its mount, opened
once per client, and two channels on it:

- "rw" (two trips, E10's default): pwrite(struct e10_req), then pread the answer.
- "xattr" (one trip): one fgetxattr(2) whose name carries the request as text
  (e10_req_encode() of e10.h, ported below) and whose value is the answer. A request whose
  name would exceed 255 bytes, or an answer larger than 64 KiB, goes on the two-trip channel
  inside the same call, as bench/e10/e10-query.c does.

fgetxattr is called through ctypes with one 64 KiB buffer, as e10-query does: Python's own
os.getxattr() first tries a 128-byte buffer and asks again on ERANGE, which would run each
query twice. Nothing here needs Linux until a channel is opened, so the offline tests check the
encodings anywhere.
"""
import ctypes
import ctypes.util
import errno
import os
import struct

from common import GEN_TYPES, T_DOUBLE, T_INT64, T_STRING, T_TIME, encode

CTL_NAME = ".e10q"
REQ_MAGIC, REP_MAGIC = 0x45313051, 0x45313052
REQ_QUERY, REQ_NULL = 1, 2
DOMAIN_MAX = 255
XATTR_PREFIX = "user.e10q."
XATTR_NAME_MAX, XATTR_VALUE_MAX = 255, 65536
NAME_MAX, VALUE_MAX, MAX_TERMS, MAX_LIMIT = 64, 1024, 4, 4096   # include/moobfs_ioctl.h
QUERY2_VERSION = 2
OP_EQ, OP_PREFIX, OP_EXISTS = 1, 6, 7
OPS = {"==": OP_EQ, "prefix": OP_PREFIX, "exists": OP_EXISTS}
ORDER_ASC, ORDER_DESC = 1, 2
ORDER_TYPES = {"string": T_STRING, "int64": T_INT64, "double": T_DOUBLE, "time": T_TIME}

# struct e10_req: magic, kind, domain[256], then struct moob_query2, little-endian, with the
# header's padding written out (offsets checked by test_harness against the library's ctypes
# mirror of the UAPI, python/src/moobfs/_uapi.py)
_HEAD = struct.Struct("<II256s")
_Q2 = struct.Struct("<IIIIQII65sBB5x128s32x")
_TERM = struct.Struct("<65sBBBH1024s4x")
REQ_SIZE = _HEAD.size + _Q2.size + MAX_TERMS * _TERM.size      # 4920
_REP = struct.Struct("<IiIIQ")                                  # struct e10_rep_hdr
_REC = struct.Struct("<QH")


def term_tuple(term):
    """(name, op code, type code, payload bytes) of a harness term [name, op, letter, value]."""
    name, op, t, v = term
    if op == "exists":
        return name, OP_EXISTS, 0, b""
    raw = encode(GEN_TYPES[t], v)
    return name, OPS[op], raw[0], raw[1:]


def _check(domain, terms, order, limit):
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit {limit} outside 1..{MAX_LIMIT}")
    if len(terms) > MAX_TERMS or not domain or "/" in domain:
        raise ValueError("bad request")
    for name, _, _, payload in terms:
        if len(name.encode()) > NAME_MAX or len(payload) > VALUE_MAX:
            raise ValueError("term too long")
    if order and len(order[0].encode()) > NAME_MAX:
        raise ValueError("order name too long")


def _order_fields(order):
    if not order:
        return b"", 0, 0
    return order[0].encode(), ORDER_DESC if order[2] else ORDER_ASC, ORDER_TYPES[order[1]]


def pack_request(domain, terms, order=None, limit=MAX_LIMIT, null=False):
    """The bytes of struct e10_req for the two-trip channel. terms: term_tuple()s."""
    _check(domain, terms, order, limit)
    ob, o, ot = _order_fields(order)
    out = [_HEAD.pack(REQ_MAGIC, REQ_NULL if null else REQ_QUERY, domain.encode()),
           _Q2.pack(QUERY2_VERSION, len(terms), limit, 0, 0, 0, 0, ob, o, ot, b"")]
    for i in range(MAX_TERMS):
        if i < len(terms):
            name, op, t, payload = terms[i]
            out.append(_TERM.pack(name.encode(), op, t, 0, len(payload), payload))
        else:
            out.append(bytes(_TERM.size))
    return b"".join(out)


def xattr_name(domain, terms, order=None, limit=MAX_LIMIT, null=False):
    """e10_req_encode() of bench/e10/e10.h: the attribute name of the one-trip channel, or
    None when it would not fit in XATTR_NAME_MAX bytes (the client then uses two trips)."""
    if null:
        return XATTR_PREFIX + "n"
    _check(domain, terms, order, limit)
    ob, o, ot = _order_fields(order)
    if "/" in ob.decode():
        return None
    s = f"q/{limit}/{ob.decode()}/{o}/{ot}/{domain}/{len(terms)}"
    for name, op, t, payload in terms:
        if "/" in name:
            return None
        s += f"/{name}/{op}/{t}/0/{payload.hex()}"
    s = XATTR_PREFIX + s
    return s if len(s.encode()) <= XATTR_NAME_MAX else None


def parse_reply(buf):
    """(names, truncated) of an answer; raises OSError for the daemon's error."""
    if len(buf) < _REP.size:
        raise OSError(errno.EIO, "short e10 answer")
    magic, err, count, truncated, nbytes = _REP.unpack_from(buf)
    if magic != REP_MAGIC:
        raise OSError(errno.EIO, "bad e10 answer")
    if err:
        raise OSError(-err, os.strerror(-err))
    names, off = [], _REP.size
    for _ in range(count):
        _, ln = _REC.unpack_from(buf, off)
        off += _REC.size
        names.append(buf[off:off + ln].decode("utf-8", "surrogateescape"))
        off += ln
    return names, bool(truncated)


def reply_bytes(buf):
    """The answer's whole size, from its header."""
    return _REP.unpack_from(buf)[4]


_libc = None


def _fgetxattr():
    global _libc
    if _libc is None:
        _libc = ctypes.CDLL(ctypes.util.find_library("c") or None, use_errno=True)
        _libc.fgetxattr.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p,
                                    ctypes.c_size_t]
        _libc.fgetxattr.restype = ctypes.c_ssize_t
    return _libc.fgetxattr


class Channel:
    """One open of the control file of a mount, as its caller."""

    def __init__(self, mount, kind="rw"):
        if kind not in ("rw", "xattr"):
            raise ValueError(kind)
        self.kind = kind
        self.fd = os.open(os.path.join(mount, CTL_NAME), os.O_RDWR | os.O_CLOEXEC)
        self.buf = ctypes.create_string_buffer(XATTR_VALUE_MAX) if kind == "xattr" else None
        self.fallbacks = 0          # one-trip requests sent on two trips (name or answer size)

    def _rw(self, domain, terms, order, limit):
        os.pwrite(self.fd, pack_request(domain, terms, order, limit), 0)
        data = os.pread(self.fd, XATTR_VALUE_MAX, 0)
        if len(data) >= _REP.size:
            want = reply_bytes(data)
            while len(data) < want:
                more = os.pread(self.fd, want - len(data), len(data))
                if not more:
                    break
                data += more
        return data

    def ask(self, domain, terms, order=None, limit=MAX_LIMIT):
        """(names, truncated). terms: harness terms; order: [name, type, descending]."""
        tt = [term_tuple(t) for t in terms]
        if self.kind == "xattr":
            name = xattr_name(domain, tt, order, limit)
            if name is not None:
                n = _fgetxattr()(self.fd, name.encode(), self.buf, XATTR_VALUE_MAX)
                if n >= 0:
                    return parse_reply(self.buf.raw[:n])
                e = ctypes.get_errno()
                # E2BIG: the VFS's word for ERANGE at XATTR_SIZE_MAX (fs/xattr.c)
                if e not in (errno.ERANGE, errno.E2BIG):
                    raise OSError(e, os.strerror(e))
            self.fallbacks += 1
        return parse_reply(self._rw(domain, tt, order, limit))

    def close(self):
        os.close(self.fd)
