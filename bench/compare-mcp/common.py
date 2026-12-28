# SPDX-License-Identifier: GPL-2.0-only
"""Shared pieces of the use-driven comparison harness (ADR-0061, journal 0379): identities of
the permission overlay, typed-attribute encoding, the monotonic clock, JSON-lines files and the
export to bench/compare.py's record format. Standard library only; nothing here needs Linux,
root or the module, so the offline tests import it on any machine.
"""
import json
import os
import struct
import time

# ---- identities (ADR-0061 section 2.1) -----------------------------------------------------
USERS = {f"u{i}": 2000 + i for i in range(1, 9)}           # u1..u8 = uids 2001..2008
UIDS = sorted(USERS.values())
GROUPS = {                                                   # name -> (gid, member uids)
    "team": (2100, [2001, 2002, 2003, 2004]),
    "ops": (2200, [2005, 2006]),
    "all": (2300, list(UIDS)),
}
GID = {name: gid for name, (gid, _) in GROUPS.items()}


def user_name(uid):
    return f"u{uid - 2000}"


def groups_of(uid):
    """The primary group (a private group whose gid is the uid), then the supplementary ones;
    set at login and never changed during a run (ADR-0061 section 2.1)."""
    return [uid] + [gid for gid, members in GROUPS.values() if uid in members]


def become(uid):
    """Turn this process into uid with its groups, irrevocably (a forked child only)."""
    gids = groups_of(uid)
    os.setgroups(gids)
    os.setgid(gids[0])
    os.setuid(uid)
    if os.getuid() != uid or os.geteuid() != uid or 0 in os.getresuid():
        raise SystemExit(f"could not become uid {uid}")


# ---- typed attributes (docs/spec-m2.md: a type byte, then the payload) -----------------------
T_STRING, T_INT64, T_DOUBLE, T_BOOL, T_TIME, T_RAW = 1, 2, 3, 4, 5, 6
GEN_TYPES = {"s": T_STRING, "i": T_INT64, "d": T_DOUBLE, "b": T_BOOL, "t": T_TIME, "r": T_RAW}
XATTR_PREFIX = "user.moob."


def encode(type_, value):
    """The bytes stored in user.moob.<name> for a value of a type code."""
    if type_ == T_STRING:
        payload = value.encode()
    elif type_ in (T_INT64, T_TIME):
        payload = struct.pack("<q", int(value))
    elif type_ == T_DOUBLE:
        payload = struct.pack("<d", float(value))
    elif type_ == T_BOOL:
        payload = bytes([1 if value else 0])
    else:
        raise ValueError(f"type {type_} is not written by the harness")
    return bytes([type_]) + payload


def decode(raw):
    """(type code, Python value) of stored bytes, or None when they are not a typed value."""
    if not raw:
        return None
    t, p = raw[0], raw[1:]
    try:
        if t == T_STRING:
            return t, p.decode()
        if t in (T_INT64, T_TIME) and len(p) == 8:
            return t, struct.unpack("<q", p)[0]
        if t == T_DOUBLE and len(p) == 8:
            return t, struct.unpack("<d", p)[0]
        if t == T_BOOL and len(p) == 1:
            return t, bool(p[0])
    except UnicodeDecodeError:
        return None
    return None


# ---- clock and records ----------------------------------------------------------------------
def now_ns():
    """CLOCK_MONOTONIC in nanoseconds: one clock for mutator, agents and probers in one guest
    (ADR-0061 section 4)."""
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def sleep_until(t_ns):
    d = t_ns - now_ns()
    if d > 0:
        time.sleep(d / 1e9)


class JsonLines:
    """An append-only JSON-lines file; one object per line, flushed on close."""

    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")

    def write(self, obj):
        self.f.write(json.dumps(obj, separators=(",", ":"), sort_keys=True) + "\n")

    def close(self):
        self.f.close()


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ---- bench/compare.py's record format (bench/common.h: struct bench_rec) --------------------
REC = struct.Struct("=IIQQIi")      # workload, op, start, duration (ns), proc, result
OP_READ, OP_QUERY = 2, 3            # bench/report.py OPS
SHAPES = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "Q5": 5, "Q6": 6}


def rec_op(op):
    """bench/report.py's op code: QUERY with the shape in the high byte (query:Q1..Q6), READ
    for R. Q5's pages and its whole walk are Q5 and shape 7 ("Q5walk")."""
    if op == "R":
        return OP_READ
    if op == "Q5walk":
        return OP_QUERY | (7 << 8)
    return OP_QUERY | (SHAPES[op] << 8)
