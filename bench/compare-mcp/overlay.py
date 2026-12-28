# SPDX-License-Identifier: GPL-2.0-only
"""The tree of a run: bench/gen's manifest, a `tags` attribute, and the seeded permission overlay
of ADR-0061 section 2.1, computed offline and applied by root on the lower directory.

Two overlays (ADR-0061 section 2.1 as amended on 2026-12-28, journal 0379):

`contract` (the main, measured series; the default): every domain follows the client contract's
deployable arrangement (docs/client-contract.md section 3): one owner and group per domain, every
directory and file of the domain with that owner and group, files granting every class that can
enter the domain the right to read, no ACL, so the homogeneity rule admits every file.
- ns0..ns3: as below (private to u1..u4).
- ns4 (root:team) and ns5 (root:ops): domain and subdirectories 2770, files 0660, all root:group.
- ns6: public and owned by one user (u7:u7), directories 0755, files 0644.
- ns7: public, root:root, directories 0755, files 0644.

`realistic` (a separate series, reported, where files the homogeneity rule leaves out count as
MoobFS's misses), decided where the ADR leaves it open:
- ns0..ns3: private to u1..u4: domain and subdirectories 0700, files 0600, owner:owner.
- ns4 (root:team) and ns5 (root:ops): domain and subdirectories 2770; each file owned by a
  member of the group, group the domain's, 0660 (70 %) or 0640 (30 %).
- ns6: public (root:root 0755). One subdirectory 0711 and one 0700, each owned by a seeded user;
  the rest 0755. Files owned by a seeded user: 10 % with an ACL (half 0644 + u:X:---, half
  0600 + u:X:r--, X another user), the others 0644 (50 %), 0640 group `all` (25 %) or 0600 (25 %).
- ns7: public and homogeneous: root:root, directories 0755, files 0644.
- `tags`: bench/gen's profile 8 has no `tags`, which Q4 needs (ADR-0061 sections 2.1, 2.2); the
  harness adds one string per file, `proj-NN` (40 %) or `misc-NN`, NN in 00..09, seeded.
"""
import os
import random
import struct

from common import (GID, GROUPS, GEN_TYPES, T_RAW, T_STRING, UIDS, XATTR_PREFIX, encode)

ACL_XATTR = "system.posix_acl_access"
PRIVATE = {f"ns{i}": 2001 + i for i in range(4)}     # ns0..ns3 -> u1..u4
GROUP_DOMAINS = {"ns4": "team", "ns5": "ops"}
PUBLIC_MIXED, PUBLIC_HOMOG = "ns6", "ns7"


class Entry:
    """One file of the manifest: path, size, content seed, duplicate source, typed attributes
    as {name: (type code, value)}."""

    __slots__ = ("index", "path", "size", "cseed", "dup", "attrs")

    def __init__(self, index, path, size, cseed, dup, attrs):
        self.index, self.path, self.size, self.cseed, self.dup, self.attrs = \
            index, path, size, cseed, dup, attrs

    @property
    def domain(self):
        return self.path.split("/", 1)[0]


def parse_manifest(lines):
    """Entries of a bench/gen manifest (format v1, bench/gen.c)."""
    out = []
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        path, size, cseed, dup, attrs = line.rstrip("\n").split("\t")
        parsed = {}
        for item in attrs.split(" "):
            name, tv = item.split("=", 1)
            t, v = tv.split(":", 1)
            code = GEN_TYPES[t]
            if code == T_RAW:
                continue                    # profile 16's raw is never indexed; not written
            if t in "it":
                v = int(v)
            elif t == "d":
                v = float(v)
            elif t == "b":
                v = v == "1"
            parsed[name] = (code, v)
        out.append(Entry(len(out), path, int(size), int(cseed), None if dup == "-" else int(dup),
                         parsed))
    return out


def add_tags(entries, seed):
    """The harness's `tags` string (module docstring), deterministic in seed and file order."""
    rng = random.Random(f"tags:{seed}")
    for e in entries:
        nn = rng.randrange(10)
        tag = f"proj-{nn:02d}" if rng.random() < 0.40 else f"misc-{nn:02d}"
        e.attrs["tags"] = (T_STRING, tag)


class Perm:
    __slots__ = ("uid", "gid", "mode", "acl")

    def __init__(self, uid, gid, mode, acl=None):
        self.uid, self.gid, self.mode, self.acl = uid, gid, mode, dict(acl or {})

    def __eq__(self, other):
        return (self.uid, self.gid, self.mode, self.acl) == \
            (other.uid, other.gid, other.mode, other.acl)

    def copy(self):
        return Perm(self.uid, self.gid, self.mode, self.acl)

    def acl_text(self):
        return ",".join(f"u:{u}:{_perm_text(p)}" for u, p in sorted(self.acl.items())) or "-"


def _perm_text(p):
    return ("r" if p & 4 else "-") + ("w" if p & 2 else "-") + ("x" if p & 1 else "-")


CONTRACT_NS6_OWNER = 2007        # u7


def compute_contract(entries):
    """{path: Perm} of the contract overlay (module docstring); no seed is needed."""
    perms = {"": Perm(0, 0, 0o755)}
    for e in entries:
        parts = e.path.split("/")
        dom = parts[0]
        if dom in PRIVATE:
            u = PRIVATE[dom]
            dmode, fperm = 0o700, Perm(u, u, 0o600)
            owner = (u, u)
        elif dom in GROUP_DOMAINS:
            g = GID[GROUP_DOMAINS[dom]]
            dmode, owner = 0o2770, (0, g)
            fperm = Perm(0, g, 0o660)
        elif dom == PUBLIC_MIXED:
            u = CONTRACT_NS6_OWNER
            dmode, owner, fperm = 0o755, (u, u), Perm(u, u, 0o644)
        else:
            dmode, owner, fperm = 0o755, (0, 0), Perm(0, 0, 0o644)
        for i in range(1, len(parts)):
            perms.setdefault("/".join(parts[:i]), Perm(owner[0], owner[1], dmode))
        perms[e.path] = fperm
    return perms


OVERLAYS = ("contract", "realistic")


def compute_overlay(kind, entries, seed):
    if kind == "contract":
        return compute_contract(entries)
    if kind == "realistic":
        return compute(entries, seed)
    raise ValueError(f"overlay is one of {', '.join(OVERLAYS)}")


def compute(entries, seed):
    """{path: Perm} of the realistic overlay for every directory (paths without a trailing
    slash, "" is the root) and every file, from the seed (module docstring)."""
    rng = random.Random(f"overlay:{seed}")
    perms = {"": Perm(0, 0, 0o755)}
    subdirs = {}
    for e in entries:
        parts = e.path.split("/")
        for i in range(1, len(parts)):
            subdirs.setdefault(parts[0], set()).add("/".join(parts[:i]))
    special = {}
    if PUBLIC_MIXED in subdirs:
        below = sorted(d for d in subdirs[PUBLIC_MIXED] if d != PUBLIC_MIXED)
        if len(below) >= 2:
            a, b = rng.sample(below, 2)
            special[a] = Perm(rng.choice(UIDS), 0, 0o711)
            special[b] = Perm(rng.choice(UIDS), 0, 0o700)
            special[a].gid, special[b].gid = special[a].uid, special[b].uid
    for dom in sorted(subdirs):
        for d in sorted(subdirs[dom]):
            if dom in PRIVATE:
                u = PRIVATE[dom]
                perms[d] = Perm(u, u, 0o700)
            elif dom in GROUP_DOMAINS:
                perms[d] = Perm(0, GID[GROUP_DOMAINS[dom]], 0o2770)
            elif d in special:
                perms[d] = special[d]
            else:
                perms[d] = Perm(0, 0, 0o755)
    for e in entries:
        dom = e.domain
        if dom in PRIVATE:
            u = PRIVATE[dom]
            perms[e.path] = Perm(u, u, 0o600)
        elif dom in GROUP_DOMAINS:
            g = GROUP_DOMAINS[dom]
            owner = rng.choice(GROUPS[g][1])
            perms[e.path] = Perm(owner, GID[g], 0o660 if rng.random() < 0.70 else 0o640)
        elif dom == PUBLIC_MIXED:
            owner = rng.choice(UIDS)
            if rng.random() < 0.10:
                other = rng.choice([u for u in UIDS if u != owner])
                if rng.random() < 0.5:
                    perms[e.path] = Perm(owner, owner, 0o644, {other: 0})
                else:
                    perms[e.path] = Perm(owner, owner, 0o600, {other: 4})
            else:
                r = rng.random()
                if r < 0.50:
                    perms[e.path] = Perm(owner, owner, 0o644)
                elif r < 0.75:
                    perms[e.path] = Perm(owner, GID["all"], 0o640)
                else:
                    perms[e.path] = Perm(owner, owner, 0o600)
        else:
            perms[e.path] = Perm(0, 0, 0o644)
    return perms


def overlay_lines(perms, files):
    """The overlay manifest kept with the run: path, d|f, uid, gid, mode, ACL."""
    yield "# moobfs compare-mcp overlay v1: path kind uid gid mode acl\n"
    for path in sorted(perms):
        p = perms[path]
        kind = "f" if path in files else "d"
        yield f"{path or '.'}\t{kind}\t{p.uid}\t{p.gid}\t{p.mode:04o}\t{p.acl_text()}\n"


# ---- POSIX ACL in its extended-attribute form (include/uapi/linux/posix_acl_xattr.h) ---------
ACL_USER_OBJ, ACL_USER, ACL_GROUP_OBJ, ACL_GROUP, ACL_MASK, ACL_OTHER = 1, 2, 4, 8, 0x10, 0x20
ACL_UNDEFINED_ID = 0xFFFFFFFF


def acl_xattr(mode, named_users):
    """system.posix_acl_access for mode plus named user entries {uid: perm}; the mask is the
    union of the group class, as setfacl(1) computes it. Entries sorted by tag, then id."""
    group_obj = (mode >> 3) & 7
    mask = group_obj
    for p in named_users.values():
        mask |= p
    ents = [(ACL_USER_OBJ, (mode >> 6) & 7, ACL_UNDEFINED_ID)]
    ents += [(ACL_USER, p, u) for u, p in sorted(named_users.items())]
    ents += [(ACL_GROUP_OBJ, group_obj, ACL_UNDEFINED_ID), (ACL_MASK, mask, ACL_UNDEFINED_ID),
             (ACL_OTHER, mode & 7, ACL_UNDEFINED_ID)]
    return struct.pack("<I", 2) + b"".join(struct.pack("<HHI", t, p, i) for t, p, i in ents)


def set_perm(path, perm):
    """Apply one Perm as root: owner, mode, then the ACL (or its removal)."""
    os.chown(path, perm.uid, perm.gid, follow_symlinks=False)
    os.chmod(path, perm.mode)
    if perm.acl:
        os.setxattr(path, ACL_XATTR, acl_xattr(perm.mode, perm.acl), follow_symlinks=False)
    else:
        try:
            os.removexattr(path, ACL_XATTR, follow_symlinks=False)
        except OSError:
            pass
        os.chmod(path, perm.mode)


# ---- materializing on the lower (root, Linux) -------------------------------------------------
def content(entries, e):
    """Deterministic bytes of a file: its seed (or its duplicate source's) repeated."""
    src = entries[e.dup] if e.dup is not None else e
    unit = f"{src.cseed:020d} moobfs compare-mcp\n".encode()
    return (unit * (e.size // len(unit) + 1))[:e.size]


def materialize(entries, perms, lower):
    """Create every file with its attributes under lower (which must be empty), then apply the
    overlay, deepest paths first so that a private directory never blocks root's own work."""
    if os.listdir(lower):
        raise SystemExit(f"{lower} is not empty; the harness never writes over a tree")
    for e in entries:
        full = os.path.join(lower, e.path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        fd = os.open(full, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, content(entries, e))
            for name, (t, v) in sorted(e.attrs.items()):
                os.setxattr(fd, XATTR_PREFIX + name, encode(t, v))
        finally:
            os.close(fd)
    for path in sorted(perms, key=lambda p: -p.count("/") if p else 1):
        set_perm(os.path.join(lower, path) if path else lower, perms[path])
