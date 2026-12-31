# SPDX-License-Identifier: LGPL-2.1-or-later
"""An MCP server for one agent's memories (roadmap C7, ADR-0024, journal 0208).

    python -m moobfs.mcp --root /srv/memory [--scope DOMAIN[/DIR...]] [--read-only]

The agent's host starts it as a subprocess and talks MCP over its stdin and stdout. It runs
with the agent's own credentials and no others: it refuses to start as root or setuid, offers
no network transport and cannot switch users, so every permission decision is the kernel's,
made for the agent. Every path is a domain under --root and a path relative to it; absolute
paths, "..", NUL and symbolic links are refused, so the tools stay inside the root. That is a
scope guard, not a boundary against the agent itself, which can open with its own uid whatever
the kernel lets it.

Tools: info, query, read, write, delete (the last two absent with --read-only). Needs the
optional dependency: pip install "./python[mcp]".

Files that fail the homogeneity rule (docs/spec-query-v2.md section 3: a team domain, a 0600
file, an extended ACL, a second hard link) are in no kernel answer. query asks the kernel
whether the domain holds any (MOOB_QUERY2_F_REPORT, ADR-0063 feature 1) and says so in its
reply: "unevaluated" is true, with a "note", when the answer may lack files this user could
read, false when the kernel says none, null when it did not say (an older module, no layer, or
a --scope whose user may search the domain directory but not list it, to whom the kernel does
not report the domain).
With --complete, such an answer is replaced by a walk of the domain as this user (moobfs.Domain
with unevaluated="walk"; "backend": "walk"); not with --scope, whose answers come from the
kernel only.

With --scope (roadmap E14, ADR-0054), the operator confines every tool to one directory: a
domain, or a directory below one, named relative to --root. The tools then take no domain, and
every path, given or returned, is relative to the scope. Queries are scoped queries
(moobfs.Scope, spec-query-v2 section 4.7): the kernel answers only with files below the scope.
The model cannot widen the scope: no tool names a directory above it. The scope is opened once,
at start, one component at a time without following a symbolic link (a scope that is or goes
through a link is refused); from then on the server holds that directory's descriptor, so a
rename of it or of its parents, or a link put in place of its old name, does not move the
server, and a scope removed makes every tool fail. The server refuses to start when the module
does not serve scoped queries: it never falls back to querying the whole domain.
"""
import argparse
import base64
import contextlib
import errno
import os
import stat
import struct
import sys
import threading
from datetime import datetime
from typing import Any

from . import _uapi as u
from .attrs import Value, get_attrs
from .domain import Domain, layer_mounted
from .publish import publish
from .query import ORDER_TYPES, Order, QueryRefused, ScopeRemoved, ScopeUnsupported, Term
from .scope import Scope

TYPES = {"string": u.T_STRING, "int64": u.T_INT64, "double": u.T_DOUBLE, "bool": u.T_BOOL,
         "time": u.T_TIME}
READ_MAX = 1 << 20
UNEVALUATED_NOTE = ("the domain holds files that fail the homogeneity rule, which the kernel's "
                    "answer does not evaluate: files this user can read may be missing; "
                    "read them by path, or ask the operator for --complete")


class ToolError(Exception):
    """A refusal the agent sees as the tool's error, with no partial result."""


def _effective_capabilities():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("CapEff:"):
                    return int(line.split()[1], 16)
    except OSError:
        pass
    return 0


def check_identity():
    """Refuse to be a deputy: not root, not setuid or setgid, no capability (ADR-0024
    decision 3). A capability such as CAP_DAC_READ_SEARCH would let the kernel's checks pass for
    files the agent's uid cannot read, and a saved uid of 0 lets a process become root again."""
    ruid, euid, suid = os.getresuid()
    rgid, egid, sgid = os.getresgid()
    if 0 in (ruid, euid, suid):
        raise SystemExit("moobfs.mcp: refusing to run as root; start it as the agent's user")
    if len({ruid, euid, suid}) > 1 or len({rgid, egid, sgid}) > 1:
        raise SystemExit("moobfs.mcp: refusing to run setuid or setgid")
    if _effective_capabilities():
        raise SystemExit("moobfs.mcp: refusing to run with capabilities; start it as the agent's "
                         "user without any")


# ---- JSON values -------------------------------------------------------------------------
def to_value(value, type_=None):
    """The Value of a JSON value; an explicit type wins (ADR-0024 decision 5)."""
    if type_ is None:
        if isinstance(value, bool):
            return Value(u.T_BOOL, bytes([value]))
        if isinstance(value, int):
            return Value.of(value)
        if isinstance(value, float):
            return Value.of(value)
        if isinstance(value, str):
            return Value.of(value)
        raise ToolError(f"no attribute type for {type(value).__name__}; give a type")
    if type_ not in TYPES:
        raise ToolError(f"type is one of {', '.join(TYPES)}")
    try:
        if type_ == "string":
            if not isinstance(value, str):
                raise TypeError
            return Value.of(value)
        if type_ == "int64":
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError
            return Value(u.T_INT64, struct.pack("<q", value))
        if type_ == "double":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError
            return Value(u.T_DOUBLE, struct.pack("<d", float(value)))
        if type_ == "bool":
            if not isinstance(value, bool):
                raise TypeError
            return Value(u.T_BOOL, bytes([value]))
        if isinstance(value, bool):
            raise TypeError
        if isinstance(value, int):
            return Value.time_ns(value)
        if isinstance(value, str):
            t = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if t.tzinfo is None:
                raise ToolError("a time needs a time zone, for instance 2026-10-27T12:00:00Z")
            return Value.of(t)
        raise TypeError
    except (TypeError, struct.error, OverflowError):
        raise ToolError(f"{value!r} is not a valid {type_}") from None
    except ValueError as err:
        raise ToolError(str(err)) from None


def from_value(v):
    """{type, value} of a stored Value, as JSON."""
    name = {code: n for n, code in TYPES.items()}.get(v.type, "raw")
    py = v.python()
    if v.type == u.T_TIME:
        py = py.isoformat()
    elif v.type == u.T_RAW:
        py = base64.b64encode(py).decode()
    return {"type": name, "value": py}


# ---- paths -------------------------------------------------------------------------------
_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_NOFOLLOW | os.O_CLOEXEC


def _file_error(domain, path, err):
    if err.errno == errno.ELOOP:
        return ToolError(f"{domain}/{path}: symbolic links are refused")
    if err.errno in (errno.EACCES, errno.EPERM):
        return ToolError(f"{domain}/{path}: permission denied")
    return ToolError(f"{domain}/{path}: {os.strerror(err.errno)}")


def _os_error(err):
    """A stable tool error text for an OSError no tool mapped (review finding R3)."""
    name = errno.errorcode.get(err.errno, str(err.errno)) if err.errno else type(err).__name__
    return f"{name}: {err.strerror or err}"


class Memory:
    def __init__(self, root, read_only=False, scope=None, complete=False):
        self.root = os.path.realpath(root)
        if not os.path.isdir(self.root):
            raise SystemExit(f"moobfs.mcp: {root} is not a directory")
        if complete and scope is not None:
            raise SystemExit("moobfs.mcp: --complete walks the domain; a --scope server answers "
                             "from the kernel only")
        self.read_only, self.complete = read_only, complete
        self.scope = self.scope_name = None
        self._domain_fd = -1
        # One Domain per domain directory for the server's life, so that what it learned of the
        # module (an older one that refuses MOOB_QUERY2_F_REPORT or QUERY3) is not asked again at
        # every query (review finding F4, journal 0393); each with a lock, held while a query
        # runs and its last_* fields are read, since tool calls may run in threads.
        self._domains, self._domains_lock = {}, threading.Lock()
        self._scope_lock = threading.Lock()
        if scope is not None:
            self._open_scope(scope)

    def _open_scope(self, scope):
        """Open the operator's scope once: the domain (kept as O_PATH, for the mode of the
        directories and files write makes) and the scope below it, each component relative to
        the one before and never through a symbolic link. Then establish that the kernel serves
        scoped queries there, or refuse to start."""
        if not isinstance(scope, str) or "\0" in scope or scope.startswith("/"):
            raise SystemExit(f"moobfs.mcp: --scope {scope!r} is a path relative to --root")
        parts = [p for p in scope.split("/") if p not in ("", ".")]
        if not parts or ".." in parts:
            raise SystemExit(f"moobfs.mcp: --scope {scope!r}: a domain, or a directory below "
                             "one, with no '..'")
        fds = []
        try:
            fds.append(os.open(self.root, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC))
            for i, part in enumerate(parts):
                last = i == len(parts) - 1
                flags = _DIR_FLAGS if last else os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | \
                    os.O_CLOEXEC
                fds.append(os.open(part, flags, dir_fd=fds[-1]))
            # the domain's descriptor is the one the walk went through, not a second lookup of
            # its name, which a rename could point elsewhere (review finding R4)
            self._domain_fd = os.dup(fds[1])
            self.scope = Scope(fds[-1])
        except OSError as err:
            what = "a symbolic link is refused" if err.errno == errno.ELOOP else \
                os.strerror(err.errno)
            raise SystemExit(f"moobfs.mcp: --scope {scope!r}: {what}") from None
        finally:
            for fd in fds:
                os.close(fd)
        self.scope_name = "/".join(parts)
        try:
            self.scope.check()
        except ScopeUnsupported as err:
            self.close()
            raise SystemExit(f"moobfs.mcp: --scope {scope!r}: {err.strerror}; refusing to start "
                             "rather than serve the whole domain") from None
        except OSError as err:
            self.close()
            raise SystemExit(f"moobfs.mcp: --scope {scope!r}: the scoped query was refused: "
                             f"{os.strerror(err.errno)}") from None

    def _domain(self, base):
        """The Domain of the directory base, and its lock: made at the first query on it, and
        again when the device under base changed (a mount or an unmount there, which may bring
        another module, or none)."""
        try:
            dev = os.stat(base).st_dev
        except OSError:
            dev = None
        with self._domains_lock:
            entry = self._domains.get(base)
            if entry is None or entry[0] != dev:
                entry = (dev, Domain(base, unevaluated="walk" if self.complete else "report"),
                         threading.Lock())
                self._domains[base] = entry
            return entry[1], entry[2]

    def domain_dir(self, domain):
        if (not isinstance(domain, str) or not domain or "/" in domain or "\0" in domain
                or domain in (".", "..")):
            raise ToolError(f"invalid domain {domain!r}: one directory name under the root")
        path = os.path.join(self.root, domain)
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            raise ToolError(f"no domain {domain!r}") from None
        if not stat.S_ISDIR(st.st_mode):
            raise ToolError(f"{domain!r} is not a directory")
        return path

    def _parts(self, domain, path):
        if not isinstance(path, str) or not path or "\0" in path or path.startswith("/"):
            raise ToolError(f"invalid path {path!r}: relative to the domain")
        parts = [p for p in path.split("/") if p not in ("", ".")]
        if not parts or ".." in parts:
            raise ToolError(f"invalid path {path!r}: no '..'")
        return parts

    def _open_dir(self, name, dir_fd, what):
        """A directory under dir_fd, never through a symbolic link."""
        try:
            return os.open(name, _DIR_FLAGS, dir_fd=dir_fd)
        except FileNotFoundError:
            raise ToolError(f"{what}: no such directory") from None
        except PermissionError:
            raise ToolError(f"{what}: permission denied") from None
        except OSError as err:
            if err.errno == errno.ELOOP:
                raise ToolError(f"{what}: symbolic links are refused") from None
            if err.errno == errno.ENOTDIR:
                raise ToolError(f"{what}: not a directory") from None
            raise ToolError(f"{what}: {os.strerror(err.errno)}") from None

    def _base(self, stack, domain):
        """(descriptor to walk from, descriptor of the domain): the operator's scope when
        there is one (domain is then unused), else the domain under the root."""
        if self.scope is not None:
            if os.fstat(self.scope.fd).st_nlink == 0:
                raise ToolError(f"{self.scope_name}: the scope directory was removed")
            return self.scope.fd, self._domain_fd
        self.domain_dir(domain)
        # O_PATH: the root is only a starting point for the domain's openat, which needs no
        # read permission on it. Opened for reading, a root the agent may traverse but not
        # list (mode 0711, or a Landlock ruleset that grants only the domain) failed every
        # read, write and delete with a bare PermissionError and no reason (journal 0344).
        try:
            root = os.open(self.root, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError as err:
            raise ToolError(f"{self.root}: {os.strerror(err.errno)}") from None
        stack.callback(os.close, root)
        dom = self._open_dir(domain, root, repr(domain))
        stack.callback(os.close, dom)
        return dom, dom

    def _walk(self, stack, domain, path, create=False):
        """Descriptors of the domain and of the directory that holds path, and its last name;
        with a scope, path starts at the scope's descriptor.
        Each component is opened relative to the one before with O_NOFOLLOW, so a component
        that someone sharing the domain swaps for a symbolic link is refused, not followed.
        With create, missing directories are made with the domain's mode, setgid included;
        made by someone other than the domain's owner (a member of a shared domain), they also
        get read and search for every class, as publish() gives such a file read for every
        class: the homogeneity rule takes a directory of another owner only when it grants
        read and search to owner, group and others (reach_ok() in layer/index.c), and without
        that every file below it is left out of QUERY2 answers, for everyone (journal 0344)."""
        parts = self._parts(domain, path)
        start, dom = self._base(stack, domain)
        dst = os.fstat(dom)
        mode = stat.S_IMODE(dst.st_mode)
        if os.geteuid() not in (0, dst.st_uid):
            mode |= 0o555
        cur = start
        for part in parts[:-1]:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=cur)
                    made = True
                except FileExistsError:
                    made = False
                except PermissionError:
                    raise ToolError(f"{domain}/{path}: permission denied") from None
            nxt = self._open_dir(part, cur, f"{domain}/{path}")
            stack.callback(os.close, nxt)
            if create and made:
                os.fchmod(nxt, mode)
            cur = nxt
        return dom, cur, parts

    # ---- tools ---------------------------------------------------------------------------
    def info(self):
        if self.scope is not None:
            # no listing of the root: the agent is told its scope and nothing beside it
            return {"root": self.root, "scope": self.scope_name,
                    "layer_mounted": layer_mounted(f"/proc/self/fd/{self.scope.fd}"),
                    "uid": os.getuid(), "gid": os.getgid(), "read_only": self.read_only}
        domains = []
        try:
            entries = sorted(os.scandir(self.root), key=lambda e: e.name)
        except PermissionError:
            entries = []
        for e in entries:
            if e.is_dir(follow_symlinks=False) and os.access(e.path, os.R_OK | os.X_OK):
                domains.append(e.name)
        return {"root": self.root, "layer_mounted": layer_mounted(self.root), "uid": os.getuid(),
                "gid": os.getgid(), "read_only": self.read_only, "domains": domains}

    def query(self, domain, terms=None, order=None, limit=100):
        if self.scope is not None:
            target, label = self.scope, self.scope_name
        else:
            target, label = None, domain
            base = self.domain_dir(domain)
        built = []
        for t in terms or []:
            if not isinstance(t, dict) or "name" not in t or "op" not in t:
                raise ToolError("a term is {name, op, value, type?, missing_ok?}")
            try:
                value = None if t["op"] == "exists" else to_value(t.get("value"), t.get("type"))
                built.append(Term(t["name"], t["op"], value, missing_ok=bool(t.get("missing_ok"))))
            except ValueError as err:
                raise ToolError(f"term {t}: {err}") from None
        ordering = None
        if order:
            if not isinstance(order, dict) or order.get("type") not in ORDER_TYPES:
                raise ToolError(f"order is {{name, type: {'|'.join(ORDER_TYPES)}, descending?}}")
            try:
                ordering = Order(order.get("name", ""), order["type"], bool(order.get("descending")))
            except ValueError as err:
                raise ToolError(str(err)) from None
        if not isinstance(limit, int) or limit < 1:
            raise ToolError("limit is a positive integer")
        d, lock = (target, self._scope_lock) if target is not None else self._domain(base)
        with lock:
            return self._run_query(d, label, built, ordering, limit)

    def _run_query(self, d, label, built, ordering, limit):
        """d.query() and the reply from it, with d's lock held by the caller."""
        try:
            found = d.query(*built, order=ordering)
        except ValueError as err:
            raise ToolError(str(err)) from None
        except QueryRefused as err:
            raise ToolError(f"query refused: {errno.errorcode.get(err.errno, err.errno)} "
                            "(a resource limit, or the domain kept changing; nothing returned)") \
                from None
        except PermissionError:
            raise ToolError(f"{label}: permission denied") from None
        except ScopeRemoved:
            raise ToolError(f"{label}: the scope directory was removed") from None
        except ScopeUnsupported as err:
            raise ToolError(f"{label}: {err.strerror}") from None
        except OSError as err:     # ESTALE, EINVAL, ...: a stable message, not a raw exception
            raise ToolError(f"{label}: query failed: "
                            f"{errno.errorcode.get(err.errno, err.errno)} "
                            f"({os.strerror(err.errno) if err.errno else err})") from None
        out = {"backend": d.last_backend, "count": len(found), "truncated": len(found) > limit,
               "unevaluated": d.last_unevaluated,
               "matches": [{"path": m.path, "ino": m.ino} for m in found[:limit]]}
        if d.last_unevaluated and d.last_backend != "walk":
            out["note"] = UNEVALUATED_NOTE
        return out

    def _label(self, domain):
        """The name in messages and in write's returned path: with a scope, the scope's (the
        domain argument is unused); else the domain."""
        return self.scope_name if self.scope is not None else domain

    def close(self):
        if self.scope is not None:
            self.scope.close()
        if self._domain_fd >= 0:
            os.close(self._domain_fd)
            self._domain_fd = -1

    def read(self, domain, path, max_bytes=65536):
        domain = self._label(domain)
        if not isinstance(max_bytes, int) or not 0 < max_bytes <= READ_MAX:
            raise ToolError(f"max_bytes is 1 to {READ_MAX}")
        with contextlib.ExitStack() as stack:
            _, parent, parts = self._walk(stack, domain, path)
            try:
                # O_NONBLOCK: a FIFO someone else put there must not hold the server forever
                fd = os.open(parts[-1], _FILE_FLAGS | os.O_RDONLY | os.O_NONBLOCK, dir_fd=parent)
            except FileNotFoundError:
                raise ToolError(f"{domain}/{path}: no such file") from None
            except OSError as err:
                raise _file_error(domain, path, err) from None
            stack.callback(os.close, fd)
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise ToolError(f"{domain}/{path}: not a regular file")
            data = os.read(fd, max_bytes + 1)
            attrs = get_attrs(fd, indexed_only=False)
        return {"path": path, "size": st.st_size, "truncated": len(data) > max_bytes,
                "content": data[:max_bytes].decode("utf-8", "replace"),
                "attributes": {k: from_value(v) for k, v in sorted(attrs.items())}}

    def write(self, domain, path, content, attributes=None, replace=False):
        domain = self._label(domain)
        if self.read_only:
            raise ToolError("read-only server")
        self._parts(domain, path)
        if not isinstance(content, str):
            raise ToolError("content is a string")
        attrs = {}
        for name, spec in (attributes or {}).items():
            if isinstance(spec, dict) and "value" in spec:
                attrs[name] = to_value(spec["value"], spec.get("type"))
            else:
                attrs[name] = to_value(spec)
        with contextlib.ExitStack() as stack:
            dom, parent, parts = self._walk(stack, domain, path, create=True)
            where = os.path.join(self.root, domain, *parts[:-1])
            try:
                publish(where, parts[-1], content.encode(), attrs, domain=dom,
                        replace=bool(replace), dir_fd=parent)
            except FileExistsError:
                raise ToolError(f"{domain}/{path} exists; pass replace to replace it") from None
            except ValueError as err:
                raise ToolError(str(err)) from None
            except OSError as err:
                raise _file_error(domain, path, err) from None
        return {"path": path, "replaced": bool(replace)}

    def delete(self, domain, path):
        domain = self._label(domain)
        if self.read_only:
            raise ToolError("read-only server")
        with contextlib.ExitStack() as stack:
            _, parent, parts = self._walk(stack, domain, path)
            try:
                st = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                raise ToolError(f"{domain}/{path}: no such file") from None
            if not stat.S_ISREG(st.st_mode):
                raise ToolError(f"{domain}/{path}: not a regular file")
            try:
                os.unlink(parts[-1], dir_fd=parent)
            except OSError as err:
                raise _file_error(domain, path, err) from None
        return {"path": path, "deleted": True}


def build_server(memory):
    """The MCPServer with the tools of ADR-0024 bound to memory; with a scope, the same tools
    without a domain argument, every path relative to the scope (roadmap E14)."""
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError as SDKToolError

    if memory.scope is not None:
        return _build_scoped(memory, MCPServer, SDKToolError)

    server = MCPServer("moobfs", instructions=(
        "Memories are files under one root, grouped in domain directories. query finds files by "
        "typed attributes; read returns content and attributes; write publishes a memory. Every "
        "access uses this process's own user, so the kernel decides what it may see."))

    def guard(fn, *args):
        try:
            return fn(*args)
        except ToolError as err:
            raise SDKToolError(str(err)) from None     # the agent sees it as the tool's error
        except OSError as err:
            raise SDKToolError(_os_error(err)) from None

    @server.tool()
    def info() -> dict[str, Any]:
        """The root, whether the MoobFS layer is mounted there, this server's uid and gid, and
        the domains this user can enter."""
        return guard(memory.info)

    @server.tool()
    def query(domain: str, terms: list[dict[str, Any]] | None = None,
              order: dict[str, Any] | None = None, limit: int = 100) -> dict[str, Any]:
        """Files of one domain whose typed attributes match every term. A term is
        {"name": ..., "op": "==|<|<=|>|>=|prefix|exists", "value": ..., "type":
        "string|int64|double|bool|time" (optional), "missing_ok": bool (optional)}; at most
        four. order is {"name", "type": "string|int64|double|time", "descending"}. Without
        order the order is unspecified. "unevaluated": true means the domain holds files the
        kernel's answer did not evaluate, so files you can read may be missing (see "note");
        false, none; null, not known."""
        return guard(memory.query, domain, terms, order, limit)

    @server.tool()
    def read(domain: str, path: str, max_bytes: int = 65536) -> dict[str, Any]:
        """Content (UTF-8) and typed attributes of one file, path relative to the domain."""
        return guard(memory.read, domain, path, max_bytes)

    if not memory.read_only:
        @server.tool()
        def write(domain: str, path: str, content: str,
                  attributes: dict[str, Any] | None = None, replace: bool = False) -> dict[str, Any]:
            """Publish one memory: content and typed attributes ({name: value} or
            {name: {"value", "type"}}) written in one sequence; an existing path is refused
            unless replace is true. A replacement keeps the replaced file's owner,
            group and access ACL, and never a wider mode."""
            return guard(memory.write, domain, path, content, attributes, replace)

        @server.tool()
        def delete(domain: str, path: str) -> dict[str, Any]:
            """Remove one file, path relative to the domain."""
            return guard(memory.delete, domain, path)

    return server


def _build_scoped(memory, MCPServer, SDKToolError):
    """The tools of a server confined to the operator's scope: no tool takes a domain or a
    directory above the scope, so the model has nothing to widen it with."""
    label = memory.scope_name
    server = MCPServer("moobfs", instructions=(
        "Memories are files in one directory, this server's scope. query finds files in it by "
        "typed attributes; read returns content and attributes; write publishes a memory. Every "
        "path is relative to the scope. Every access uses this process's own user, so the "
        "kernel decides what it may see."))

    def guard(fn, *args):
        try:
            return fn(*args)
        except ToolError as err:
            raise SDKToolError(str(err)) from None
        except OSError as err:
            raise SDKToolError(_os_error(err)) from None

    @server.tool()
    def info() -> dict[str, Any]:
        """This server's scope (relative to its root), this server's uid and gid, and whether it
        is read-only."""
        return guard(memory.info)

    @server.tool()
    def query(terms: list[dict[str, Any]] | None = None,
              order: dict[str, Any] | None = None, limit: int = 100) -> dict[str, Any]:
        """Files below this server's scope whose typed attributes match every term; paths are
        relative to the scope. A term is {"name": ..., "op": "==|<|<=|>|>=|prefix|exists",
        "value": ..., "type": "string|int64|double|bool|time" (optional), "missing_ok": bool
        (optional)}; at most four. order is {"name", "type": "string|int64|double|time",
        "descending"}. Without order the order is unspecified. "unevaluated": true means the
        domain holds files the kernel's answer did not evaluate, so files you can read may be
        missing (see "note"); false, none; null, not known."""
        return guard(memory.query, label, terms, order, limit)

    @server.tool()
    def read(path: str, max_bytes: int = 65536) -> dict[str, Any]:
        """Content (UTF-8) and typed attributes of one file, path relative to the scope."""
        return guard(memory.read, label, path, max_bytes)

    if not memory.read_only:
        @server.tool()
        def write(path: str, content: str, attributes: dict[str, Any] | None = None,
                  replace: bool = False) -> dict[str, Any]:
            """Publish one memory below the scope: content and typed attributes ({name: value}
            or {name: {"value", "type"}}) written in one sequence; an existing path is refused
            unless replace is true. A replacement keeps the replaced file's owner,
            group and access ACL, and never a wider mode."""
            return guard(memory.write, label, path, content, attributes, replace)

        @server.tool()
        def delete(path: str) -> dict[str, Any]:
            """Remove one file, path relative to the scope."""
            return guard(memory.delete, label, path)

    return server


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m moobfs.mcp",
                                 description="MCP server for one agent's MoobFS memories (stdio)")
    ap.add_argument("--root", required=True, help="the memory root; domains are its directories")
    ap.add_argument("--scope", metavar="DOMAIN[/DIR...]",
                    help="confine every tool to this directory, relative to the root: a domain "
                    "or a directory below one; opened once at start, never through a symbolic "
                    "link; queries are scoped queries, and the server refuses to start when the "
                    "module does not serve them")
    ap.add_argument("--read-only", action="store_true", help="leave out write and delete")
    ap.add_argument("--complete", action="store_true",
                    help="when the kernel reports files its answer did not evaluate (ADR-0063), "
                    "answer from a walk of the domain as this user instead; not with --scope")
    args = ap.parse_args(argv)
    check_identity()
    build_server(Memory(args.root, args.read_only, args.scope, args.complete)).run("stdio")


if __name__ == "__main__":
    main(sys.argv[1:])
