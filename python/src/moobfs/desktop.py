# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a file-manager integration needs, without any toolkit (ADR-0058, journal 0357).

The adapters under integrations/ (Nautilus, Nemo, Dolphin, Thunar) are thin: they call this
module and draw. Everything here runs as the calling user and uses only what the kernel answers
that user: getxattr and setxattr on a file, and the queries of moobfs.domain on the directory
the file belongs to. Nothing is cached across files except whether a device is a layer.

- file_info(path): everything a view shows for one file, on a layer or not, never raising:
  the typed user.moob.* attributes, the other user.* attributes as text, and the freedesktop
  user.xdg.tags, user.xdg.comment and user.baloo.rating. Remote and FUSE filesystems are not
  read, so a slow server cannot hang a view.
- locate(path): the layer mount that holds path, its domain directory and the path inside it.
- file_attributes(path): the typed attributes of one file, as text a window can show.
- set_tags / set_comment: the freedesktop tags and comment, on any filesystem with user xattrs.
- parse_value / set_attribute / remove_attribute: editing through the layer.
- parse_query / find: "files here where kind = note and score >= 3".
"""
import errno
import os
import re
import shlex
import struct
import unicodedata
from collections import namedtuple
from datetime import datetime, timezone

from . import _uapi as u
from ._libc import libc
from .attrs import TYPE_NAMES, Value, check_name, get_attrs, remove_attr, set_attr
from .domain import Domain, _statfs_f_type
from .query import KernelUnavailable, QueryRefused, Term

Attr = namedtuple("Attr", "name type text value")
Attr.__doc__ = """One typed attribute of a file: name (without user.moob.), type name (string,
int64, double, bool, time, raw), text (sanitized, for display) and the Value."""

Place = namedtuple("Place", "mount depth domain inside")
Place.__doc__ = """Where a path sits on a layer: mount (the mount point, or None when
/proc/self/mountinfo could not tell), depth (domain_depth, None when unknown), domain (the domain
directory as a path this process can open, or None: domains off, the path above every domain, or
the domain above a bind mount's root) and inside (the path relative to domain, '' for the
domain itself, None without a domain)."""

Found = namedtuple("Found", "paths backend scope truncated")
Found.__doc__ = """Answer of find(): absolute paths, the backend that answered ("kernel" or
"scan"), the directory that was asked (the domain, or the browsed directory for a scan), and
truncated, True when more than limit files matched."""

DISPLAY_MAX = 200
PLAIN_MAX = 4096    # a plain user.* value longer than this is shown by its size only
_fs_dev = {}        # st_dev -> statfs f_type, read once per device
# Filesystems whose getxattr may wait on a network or a user-space server: not read for a view
# (linux/magic.h: NFS, SMB2, CIFS, FUSE, Ceph, 9p, AFS, Coda, NCP).
REMOTE_TYPES = frozenset({0x6969, 0xFE534D42, 0xFF534D42, 0x65735546, 0x00C36400, 0x01021997,
                          0x5346414F, 0x6B414653, 0x73757245, 0x564C})
XDG_TAGS, XDG_COMMENT, BALOO_RATING = "user.xdg.tags", "user.xdg.comment", "user.baloo.rating"


def fs_type(path):
    """statfs f_type of the filesystem that holds path, cached per device; None on error or
    off Linux."""
    try:
        dev = os.stat(path).st_dev
    except OSError:
        return None
    if dev not in _fs_dev:
        if not os.uname().sysname == "Linux":
            return None
        import ctypes
        buf = ctypes.create_string_buffer(256)
        if libc().statfs(os.fsencode(path), buf) != 0:
            return None
        _fs_dev[dev] = _statfs_f_type(buf.raw)
    return _fs_dev[dev]


def on_layer(path):
    """True when path is on a mounted moobfs_layer. Cheap enough for every file of a view: one
    stat, and one statfs per device the first time it is seen. False when the module is not
    loaded, off Linux, and on any error."""
    return fs_type(path) == u.FS_MAGIC


def readable_here(path):
    """False on a remote or FUSE filesystem, where a getxattr for a view could block."""
    t = fs_type(path)
    return t is not None and t not in REMOTE_TYPES


def _unescape(field):
    """mountinfo escapes space, tab, newline and backslash as \\ooo."""
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), field)


def mounts(mountinfo="/proc/self/mountinfo"):
    """[(major, minor, root, mount point, superblock options)] of the moobfs_layer mounts, or
    None when the file cannot be read (a sandbox may deny it)."""
    try:
        with open(mountinfo, encoding="utf-8", errors="surrogateescape") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    out = []
    for line in lines:
        left, sep, right = line.partition(" - ")
        a, b = left.split(), right.split()
        if not sep or len(a) < 5 or len(b) < 3 or b[0] != "moobfs_layer":
            continue
        major, minor = (int(x) for x in a[2].split(":"))
        out.append((major, minor, _unescape(a[3]), _unescape(a[4]), b[2]))
    return out


def _depth(opts):
    """domain_depth from the superblock options: the kernel prints it only when it is not 1."""
    for o in opts.split(","):
        if o.startswith("domain_depth="):
            return int(o.split("=", 1)[1])
    return 1


def _parts(p):
    return [c for c in p.split("/") if c]


def locate(path, mountinfo="/proc/self/mountinfo"):
    """The Place of path, or None when path is not on a layer."""
    if not on_layer(path):
        return None
    real = os.path.realpath(path)
    st = os.stat(real)
    rows = mounts(mountinfo)
    if rows is None:
        return Place(None, None, None, None)
    best = None
    for major, minor, root, point, opts in rows:
        if os.makedev(major, minor) != st.st_dev:
            continue
        if real == point or real.startswith(point.rstrip("/") + "/"):
            if best is None or len(point) > len(best[1]):
                best = (root, point, opts)
    if best is None:
        return Place(None, None, None, None)
    root, point, opts = best
    depth = _depth(opts)
    rel = _parts(real[len(point):])
    full = _parts(root) + rel          # path from the layer's root, through a bind mount too
    if depth == 0 or len(full) < depth or len(_parts(root)) > depth:
        return Place(point, depth, None, None)
    keep = depth - len(_parts(root))   # components below the mount point up to the domain
    domain = os.path.join(point, *rel[:keep]) if keep else point
    return Place(point, depth, domain, "/".join(rel[keep:]))


def sanitize(text, limit=DISPLAY_MAX):
    """text safe to draw in one cell: control and format characters (newlines, bidirectional
    overrides, zero-width characters) shown as \\u escapes, and at most limit characters."""
    out = []
    for c in text:
        if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp"):
            out.append(f"\\u{ord(c):04x}")
        else:
            out.append(c)
    s = "".join(out)
    return s if len(s) <= limit else s[:limit - 1] + "…"


def format_value(v, limit=DISPLAY_MAX):
    """The text of a Value: a string as is (sanitized), integers in decimal, a double with the
    fewest digits that read back as the same value, true or false, a time in ISO 8601 UTC with
    its nanoseconds, a raw value by its size."""
    t = v.type
    if t == u.T_STRING:
        return sanitize(v.payload.decode(), limit)
    if t == u.T_INT64:
        return str(struct.unpack("<q", v.payload)[0])
    if t == u.T_DOUBLE:
        return repr(struct.unpack("<d", v.payload)[0])
    if t == u.T_BOOL:
        return "true" if v.payload[0] else "false"
    if t == u.T_TIME:
        ns = struct.unpack("<q", v.payload)[0]
        s, frac = divmod(ns, 10**9)
        try:
            base = datetime.fromtimestamp(s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        except (OverflowError, OSError, ValueError):
            return f"{ns} ns since the epoch"
        return base + (f".{frac:09d}".rstrip("0") if frac else "") + "Z"
    return f"<raw, {len(v.payload)} bytes>"


def file_attributes(path, follow_symlinks=True):
    """[Attr] of path sorted by name, raw ones included; [] when the caller may not read them
    or the file has none. Only what getxattr returns to this process is shown."""
    target = path
    if not follow_symlinks and os.path.islink(path):
        return []
    try:
        got = get_attrs(target, indexed_only=False)
    except OSError as err:
        if err.errno in (errno.EACCES, errno.EPERM, errno.ENOENT, errno.ENOTSUP, errno.ENODATA,
                         errno.ESTALE):
            return []
        raise
    return [Attr(n, TYPE_NAMES[v.type], format_value(v), v) for n, v in sorted(got.items())]


def plain_attributes(path):
    """[Attr] of the user.* attributes that are not user.moob.*, sorted, type "text": the value
    as UTF-8 text (sanitized), or its size when it is not text or longer than PLAIN_MAX."""
    out = []
    for full in sorted(os.listxattr(path)):
        if not full.startswith("user.") or full.startswith(u.PREFIX):
            continue
        try:
            raw = os.getxattr(path, full)
        except OSError:
            continue
        try:
            text = raw.decode("utf-8") if len(raw) <= PLAIN_MAX else None
        except UnicodeDecodeError:
            text = None
        shown = sanitize(text) if text is not None else f"<{len(raw)} bytes>"
        out.append(Attr(full, "text", shown, raw))
    return out


Info = namedtuple("Info", "layer typed plain tags comment rating error")
Info.__doc__ = """What a view shows for one file: layer (on a moobfs_layer), typed ([Attr] of
user.moob.*), plain ([Attr] of other user.*), tags (list of str from user.xdg.tags), comment
(str or None), rating (int 0 to 10 from user.baloo.rating, or None) and error (None, or a short
reason nothing was read: "remote filesystem", "permission denied", ...)."""

EMPTY = Info(False, [], [], [], None, None, None)


def _tags(raw):
    return [sanitize(t.strip()) for t in raw.decode("utf-8", "replace").split(",") if t.strip()]


def file_info(path):
    """Info of path. Never raises: a file manager calls it for every file of a view, and a
    failure shows as fewer attributes and a reason, not as an error."""
    try:
        t = fs_type(path)
        if t is None:
            os.stat(path)       # raises the reason: no such file, permission denied
            return EMPTY._replace(error="filesystem type unknown, not read")
        if t in REMOTE_TYPES:
            return EMPTY._replace(error="remote filesystem, not read")
        layer = t == u.FS_MAGIC
        typed = file_attributes(path)
        plain = plain_attributes(path)
    except PermissionError:
        return EMPTY._replace(error="permission denied")
    except OSError as err:
        if err.errno in (errno.ENOTSUP, errno.EOPNOTSUPP):
            return EMPTY._replace(error="no extended attributes here")
        return EMPTY._replace(error=os.strerror(err.errno) if err.errno else str(err))
    except Exception as err:    # a file manager must not see an exception from a view
        return EMPTY._replace(error=f"internal error: {type(err).__name__}")
    by = {a.name: a.value for a in plain}
    tags = _tags(by[XDG_TAGS]) if XDG_TAGS in by else []
    comment = None
    if XDG_COMMENT in by:
        comment = sanitize(by[XDG_COMMENT].decode("utf-8", "replace"), 2000)
    rating = None
    if BALOO_RATING in by:
        try:
            r = int(by[BALOO_RATING].decode("ascii").strip())
            rating = r if 0 <= r <= 10 else None
        except (UnicodeDecodeError, ValueError):
            rating = None
    return Info(layer, typed, plain, tags, comment, rating, None)


def set_tags(path, tags):
    """Write user.xdg.tags as KFileMetaData writes it: tags joined by commas (a comma inside a
    tag becomes a space); no tags removes the attribute."""
    clean = []
    for t in tags:
        t = t.replace(",", " ").strip()
        if t and t not in clean:
            clean.append(t)
    if clean:
        os.setxattr(path, XDG_TAGS, ",".join(clean).encode())
    else:
        try:
            os.removexattr(path, XDG_TAGS)
        except OSError as err:
            if err.errno != errno.ENODATA:
                raise


def set_comment(path, comment):
    """Write user.xdg.comment; an empty comment removes it."""
    if comment.strip():
        os.setxattr(path, XDG_COMMENT, comment.encode())
    else:
        try:
            os.removexattr(path, XDG_COMMENT)
        except OSError as err:
            if err.errno != errno.ENODATA:
                raise


def summary(attrs, limit=DISPLAY_MAX):
    """One line for a column: name=value, ..., raw values left out."""
    s = ", ".join(f"{a.name}={a.text}" for a in attrs if a.type != "raw")
    return s if len(s) <= limit else s[:limit - 1] + "…"


EDIT_TYPES = ("string", "int64", "double", "bool", "time")
_TRUE, _FALSE = ("true", "yes", "1", "on"), ("false", "no", "0", "off")


def parse_time(text):
    """A time from ISO 8601 text ("2026-12-18", "2026-12-18T15:00", "...Z", "...-03:00") or
    "now". Without a zone, the local zone of this process."""
    s = text.strip()
    if s.lower() == "now":
        return datetime.now(timezone.utc)
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f"not a time: {text!r} (use 2026-12-18 or 2026-12-18T15:00:00Z)")
    return d if d.tzinfo else d.astimezone()


def parse_value(type_name, text):
    """The Value of text read as type_name (one of EDIT_TYPES). Raises ValueError with a
    message for a person."""
    if type_name == "string":
        return Value.of(text)
    if type_name == "int64":
        try:
            return Value.of(int(text.strip(), 10))
        except ValueError:
            raise ValueError(f"not a whole number: {text!r}")
    if type_name == "double":
        try:
            f = float(text.strip())
        except ValueError:
            raise ValueError(f"not a number: {text!r}")
        if f != f:
            raise ValueError("NaN cannot be stored")
        return Value.of(f)
    if type_name == "bool":
        s = text.strip().lower()
        if s in _TRUE or s in _FALSE:
            return Value.of(s in _TRUE)
        raise ValueError(f"not true or false: {text!r}")
    if type_name == "time":
        return Value.of(parse_time(text))
    raise ValueError(f"type is one of {', '.join(EDIT_TYPES)}")


def set_attribute(path, name, type_name, text):
    """Set user.moob.<name> on path from text: the layer validates it again and may refuse it
    (EINVAL), or the caller may lack permission (EACCES, EPERM). Returns the Attr written."""
    check_name(name)
    v = parse_value(type_name, text)
    set_attr(path, name, v)
    return Attr(name, type_name, format_value(v), v)


def remove_attribute(path, name):
    check_name(name)
    remove_attr(path, name)


# Queries: "kind = note and score >= 3 and title ^= 'Draft' and due exists"
_OPS = {"=": "==", "==": "==", "<": "<", "<=": "<=", ">": ">", ">=": ">=", "^=": "prefix"}
_COND = re.compile(r"^([a-z0-9_.]+)\s*(==|=|<=|>=|<|>|\^=)(\?)?\s*(.*)$", re.S)
_INT = re.compile(r"^[+-]?\d+$")
_FLOAT = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$|^[+-]?(inf|infinity)$", re.I)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}([T ][0-9:.]+)?([zZ]|[+-]\d{2}:?\d{2})?$")
_TYPED = re.compile(r"^(string|int64|double|bool|time):(.*)$", re.S)


def infer_value(text):
    """The Value a person most likely meant: type:value when given (int64:3, string:42),
    'quoted' or "quoted" text a string, true/false a bool, a whole number an int64, a decimal a
    double, an ISO date or "now" a time, anything else a string. The kernel matches a term
    only against values of its type, so "42" finds int64 42 but not the string "42"."""
    t = text.strip()
    m = _TYPED.match(t)
    if m:
        body = m.group(2)
        if len(body) >= 2 and body[0] == body[-1] and body[0] in "'\"":
            body = body[1:-1]
        return parse_value(m.group(1), body)
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "'\"":
        return Value.of(t[1:-1])
    if t.lower() in ("true", "false"):
        return Value.of(t.lower() == "true")
    if _INT.match(t):
        return Value.of(int(t))
    if _FLOAT.match(t):
        return Value.of(float(t))
    if t.lower() == "now" or _DATE.match(t):
        return Value.of(parse_time(t))
    return Value.of(t)


def _split_conditions(text):
    """Split on ';' and on the word 'and', outside quotes."""
    lex = shlex.shlex(text, posix=False)
    lex.whitespace_split, lex.commenters = True, ""
    parts, cur = [], []
    for tok in lex:
        bits = tok.split(";")
        for i, b in enumerate(bits):
            if i:
                parts.append(cur)
                cur = []
            if b.lower() == "and":
                parts.append(cur)
                cur = []
            elif b:
                cur.append(b)
    parts.append(cur)
    return [" ".join(p) for p in parts if p]


def parse_query(text):
    """[Term] of a query typed by a person. Conditions are joined by "and" or ";":

        name = value   name < value   name <= value   name > value   name >= value
        name ^= text   (starts with)  name exists
        an operator followed by ? also matches files without the attribute: due >? now

    Values are read by infer_value. Raises ValueError with a message for a person."""
    terms = []
    for cond in _split_conditions(text):
        words = cond.split()
        if len(words) == 2 and words[1].lower() == "exists":
            terms.append(Term(words[0], "exists"))
            continue
        m = _COND.match(cond.strip())
        if not m or not m.group(4).strip():
            raise ValueError(f"cannot read {cond!r}: use name = value, name >= value, "
                             "name ^= text or name exists")
        name, op, missing, value = m.groups()
        v = infer_value(value)
        if op == "^=" and v.type != u.T_STRING:
            v = Value.of(value.strip().strip("'\""))
        terms.append(Term(name, _OPS[op], v, missing_ok=bool(missing)))
    if not terms:
        raise ValueError("an empty query: write at least one condition, as kind = note")
    return terms


def find(directory, text, limit=1000, mountinfo="/proc/self/mountinfo"):
    """Files under directory whose attributes satisfy the query text, as Found.

    On a layer with domains, the domain of directory is asked (QUERY2 or QUERY2_BATCH, more
    than four terms through moobfs.forms), as this process: the kernel checks search and read
    on the domain directory and answers only from files every user who may enter it can read.
    Answers outside directory and answers without a path are dropped. When the domain cannot be
    asked (domains off, the domain above a bind mount, not readable by the caller, or the
    module does not serve the query), directory itself is walked with the kernel's rules,
    reading only what this process may read (moobfs.scan)."""
    terms = parse_query(text)
    directory = os.path.realpath(directory)
    if not os.path.isdir(directory):
        raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), directory)
    place = locate(directory, mountinfo)
    paths, backend, scope = None, None, directory
    if place is not None and place.domain is not None:
        dom = Domain(place.domain, backend="kernel")
        try:
            page = dom.find(*terms)
        except (KernelUnavailable, QueryRefused, PermissionError):
            page = None
        if page is not None:
            prefix = place.inside + "/" if place.inside else ""
            paths = sorted(os.path.join(place.domain, r.path) for r in page.results
                           if r.path is not None and r.path.startswith(prefix))
            backend, scope = "kernel", place.domain
    if paths is None:
        dom = Domain(directory, backend="scan")
        page = dom.find(*terms)
        paths = sorted(os.path.join(directory, r.path) for r in page.results
                       if r.path is not None)
        backend = "scan"
    return Found(paths[:limit], backend, scope, len(paths) > limit)


def config_columns(config_home=None):
    """Attribute names the user asked to see as columns, from
    $XDG_CONFIG_HOME/moobfs/file-manager.conf, a line "columns = kind, score". Invalid names are
    skipped. [] when the file is absent."""
    base = config_home or os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    try:
        with open(os.path.join(base, "moobfs", "file-manager.conf"), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    names = []
    for line in lines:
        key, sep, val = line.partition("=")
        if sep and key.strip() == "columns":
            for n in val.split(","):
                n = n.strip()
                try:
                    check_name(n)
                except ValueError:
                    continue
                if n not in names:
                    names.append(n)
    return names
