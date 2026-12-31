#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The grant sidecar of ADR-0064 option C for ai-memory (phase 3, journal 0398). Runs as root
beside an unchanged `ai-memory serve` whose wiki is a MoobFS mount (domain_depth=2: each
project directory is a domain), and keeps the files that ai-memory writes readable to exactly
the Unix users its grants name, so that agents can read and query them through moobfs.mcp as
their own uids:

- **space permissions.** Each project of the configured workspace maps to a Unix group (the
  space's group). Its directory and every directory below get that group and setgid, mode
  2750 (owner: ai-memory's user, who keeps writing); every page file gets the group and the
  space's file mode, 0640 (ai-memory writes pages through the `tempfile` crate, mode 0600, and
  renames them into place, so every write needs this again). The wiki and the workspace
  directory get o+x, so that agents can reach their projects. With the owner and group of the
  domain directory and no ACL, the files meet the homogeneity rule (docs/client-contract.md
  section 3, condition 2).
- **typed attributes.** Each page's front matter is copied into MoobFS attributes:
  `kind` -> `v.kind` (string), and every tag `name=value` -> `v.<name>` (a double when the
  value is a number, else a string). This is the adapter's convention, not ai-memory's.
- **grants.** It polls ai-memory's `GET /admin/projects/grants` every period. That route is
  root-only in 3.8.4 (`require_root`; its users are root or plain users, with no read-only
  tier), so the sidecar holds the root bearer: a limitation, recorded in journal 0398. An
  `open` project (`"open": true` in the configuration; the project listing does not carry the
  mode) reaches every user, so its group is its whole rule and it gets no ACL.
  A member of a project's group who holds no grant on it gets a deny entry `u:<uid>:---` on the
  project directory; a user granted beyond the group gets `u:<uid>:r-x` on the directory and
  `u:<uid>:r--` on each page (ACLs break the homogeneity rule: MoobFS leaves those files out of
  answers until they are gone). When the deny and allow sets are empty again the directory's
  ACL is removed (`setfacl -b`).
  With `"grant_source": "audit"` (journal 0409) each poll reads only the audit-log rows newer
  than the last one seen and, for each project a grant row names, that project's grants
  (AuditSource); the default, `"listing"`, reads every grant each poll. Both are root-only in
  3.8.4.

Its lag after each write and each grant is a window charged to MoobFS (ADR-0064 section 4).
Every action is logged as a JSON line with CLOCK_MONOTONIC and CLOCK_REALTIME stamps.

    aimemory_sidecar.py CONFIG.json LOG.jsonl

CONFIG: {"wiki", "workspace", "url", "token_file", "poll_ms", "file_mode", "dir_mode",
"users": {name: uid}, "projects": {name: {"gid": gid, "members": [uid...], "open": bool}},
"grant_source": "listing"|"audit"}

On start it waits until every configured project has its directory, mirrors everything once,
prints "SIDECAR ready" and then follows inotify events and the grants until SIGTERM. Linux,
root and setfacl only; standard library otherwise.
"""
import ctypes
import json
import os
import select
import signal
import stat
import struct
import subprocess
import sys
import threading
import time

IN_CLOSE_WRITE, IN_MOVED_TO, IN_CREATE, IN_ISDIR, IN_Q_OVERFLOW = 0x8, 0x80, 0x100, \
    0x40000000, 0x4000
T_STRING, T_DOUBLE = 1, 3
TMP_PREFIX = ".ai-memory-tmp."


# ---- pure functions (tested offline) ------------------------------------------------------------
def front_matter(text):
    """The YAML front matter's top-level scalars and lists of scalars, enough for ai-memory's
    pages (`kind: fact`, `tags:` followed by `- item` lines); nested maps are skipped."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out, key = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("- ") and key is not None and isinstance(out.get(key), list):
            out[key].append(_scalar(line[2:]))
            continue
        if line[:1] in (" ", "\t") or ":" not in line:
            key = None
            continue
        k, v = line.split(":", 1)
        key, v = k.strip(), v.strip()
        if v == "":
            out[key] = []
        elif v.startswith("[") and v.endswith("]"):
            out[key] = [_scalar(x) for x in v[1:-1].split(",") if x.strip()]
        else:
            out[key] = _scalar(v)
    return out


def _scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1]
    return v


def attrs_of(fm):
    """{attribute name: raw value} from a page's front matter: kind and the name=value tags."""
    out = {}
    if isinstance(fm.get("kind"), str) and fm["kind"]:
        out["v.kind"] = bytes([T_STRING]) + fm["kind"].encode()
    tags = fm.get("tags")
    for tag in tags if isinstance(tags, list) else []:
        if "=" not in tag:
            continue
        name, value = tag.split("=", 1)
        if not name or "." in name or "/" in name:
            continue
        try:
            num = float(value)
        except ValueError:
            out[f"v.{name}"] = bytes([T_STRING]) + value.encode()
        else:
            out[f"v.{name}"] = bytes([T_DOUBLE]) + struct.pack("<d", num)
    return out


def acl_plan(members, granted):
    """(deny, allow): the uids of the space's group without a grant, and the uids granted
    beyond the group."""
    return sorted(set(members) - set(granted)), sorted(set(granted) - set(members))


def base_acl(mode):
    def rwx(bits):
        return "".join(c if bits & b else "-" for c, b in (("r", 4), ("w", 2), ("x", 1)))
    return f"u::{rwx(mode >> 6 & 7)},g::{rwx(mode >> 3 & 7)},o::{rwx(mode & 7)}"


def granted_by_project(listing, workspace, users):
    """{project: {uid}} from GET /admin/projects/grants, for one workspace's project grants
    and workspace grants (a workspace grant covers every project)."""
    out, everywhere = {}, set()
    for g in listing.get("grants", []):
        if g.get("workspace") == workspace and g.get("username") in users:
            out.setdefault(g["project"], set()).add(users[g["username"]])
    for g in listing.get("workspace_grants", []):
        if g.get("workspace") == workspace and g.get("username") in users:
            everywhere.add(users[g["username"]])
    return out, everywhere


# ---- where the grants come from -----------------------------------------------------------------
GRANT_OPS = ("grant_access", "revoke_access", "set_project_access")
WORKSPACE_GRANT_OPS = ("grant_workspace_access", "revoke_workspace_access")
AUDIT_PAGE = 50                   # rows a request; ai-memory clamps to 1..200


class ListingSource:
    """Every poll reads the whole grant listing, GET /admin/projects/grants (journal 0398)."""

    name = "listing"

    def __init__(self, client, workspace, users):
        self.c, self.ws, self.users = client, workspace, users
        self.counts = {"listing_reads": 0}

    def read(self):
        """(granted {project: {uid}}, everywhere {uid}), or None when nothing changed."""
        self.counts["listing_reads"] += 1
        return granted_by_project(self.c.admin("GET", "/admin/projects/grants"), self.ws,
                                  self.users)


class AuditSource:
    """Every poll reads only what changed (the maintainer's decision of 2026-12-31, journal
    0409): the rows of ai-memory's audit log newer than the last one seen,
    GET /admin/audit-log?workspace=W (newest first, a before_id cursor; every grant, revocation
    and access change writes a row, crates/ai-memory-store/src/grants.rs), then the grants of
    each project that a grant row names (GET /admin/projects/grants?workspace=W&project=P); a
    workspace grant row, or the first poll, reads the whole listing. The rows carry the
    project's name but the user's id, not its name, which is why the project's grants are read
    again rather than applied from the row. Root-only, like the listing."""

    name = "audit"

    def __init__(self, client, workspace, users, page=AUDIT_PAGE):
        self.c, self.ws, self.users, self.page = client, workspace, users, page
        self.last = None                  # the newest audit row id applied
        self.granted, self.everywhere = {}, set()
        self.counts = {"listing_reads": 0, "audit_reads": 0, "audit_rows": 0,
                       "project_reads": 0}

    def _get(self, limit, before=None):
        q = f"/admin/audit-log?workspace={_q(self.ws)}&limit={limit}"
        if before is not None:
            q += f"&before_id={before}"
        self.counts["audit_reads"] += 1
        return self.c.admin("GET", q).get("events", [])

    def _rows_after(self, last):
        """The audit rows with id > last, newest first. An idle poll asks for the newest row
        only (limit=1) and stops when it is not new; a new one pages back with before_id, a
        page at a time, until a row it already applied (the maintainer's decision of
        2026-12-31, journal 0409)."""
        head = self._get(1)
        if not head or head[0]["id"] <= last:
            return []
        out = [head[0]]
        while True:
            rows = self._get(self.page, out[-1]["id"])
            new = [r for r in rows if r["id"] > last]
            out += new
            if len(new) < len(rows) or len(rows) < self.page:
                return out

    def read(self):
        if self.last is None:
            head = self._get(1)                     # the newest row before the listing
            self.counts["listing_reads"] += 1
            self.granted, self.everywhere = granted_by_project(
                self.c.admin("GET", "/admin/projects/grants"), self.ws, self.users)
            self.last = head[0]["id"] if head else 0
            return self.granted, self.everywhere
        rows = self._rows_after(self.last)
        if not rows:
            return None
        self.counts["audit_rows"] += len(rows)
        self.last = max(r["id"] for r in rows)
        ops = {r["op"] for r in rows}
        if ops & set(WORKSPACE_GRANT_OPS):
            self.counts["listing_reads"] += 1
            self.granted, self.everywhere = granted_by_project(
                self.c.admin("GET", "/admin/projects/grants"), self.ws, self.users)
            return self.granted, self.everywhere
        changed = sorted({r["project"] for r in rows
                          if r["op"] in GRANT_OPS and r.get("project")})
        if not changed:
            return None
        for project in changed:
            self.counts["project_reads"] += 1
            g, _ = granted_by_project(self.c.admin(
                "GET", f"/admin/projects/grants?workspace={_q(self.ws)}&project={_q(project)}"),
                self.ws, self.users)
            self.granted[project] = g.get(project, set())
        return self.granted, self.everywhere


def _q(v):
    import urllib.parse
    return urllib.parse.quote(v, safe="")


def grant_source(cfg, client):
    kind = cfg.get("grant_source", "listing")
    cls = {"listing": ListingSource, "audit": AuditSource}[kind]
    return cls(client, cfg["workspace"], cfg["users"])


# ---- the sidecar -------------------------------------------------------------------------------
class Sidecar:
    def __init__(self, cfg, log):
        self.cfg, self.logf = cfg, log
        self.wiki = os.path.realpath(cfg["wiki"])
        self.file_mode = int(str(cfg.get("file_mode", "0640")), 8)
        self.dir_mode = int(str(cfg.get("dir_mode", "02750")), 8)
        self.users = cfg["users"]
        self.projects = cfg["projects"]
        self.dirs = {}                 # project name -> directory
        self.applied = {}              # project name -> (deny, allow) in force
        self.lock = threading.Lock()   # the log and the ACLs, shared by both threads
        self.stop = False
        self.counts = {"pages": 0, "page_errors": 0, "acl_changes": 0, "polls": 0,
                       "poll_errors": 0, "overflow": 0}

    def log(self, **row):
        row.update(mono=time.clock_gettime_ns(time.CLOCK_MONOTONIC), real=time.time_ns())
        with self.lock:
            self.logf.write(json.dumps(row, sort_keys=True) + "\n")
            self.logf.flush()

    # -- discovery
    def ws_dir(self):
        for e in os.scandir(self.wiki):
            if e.is_dir(follow_symlinks=False) and not e.name.startswith("."):
                meta = front_matter(_read(os.path.join(e.path, "_meta.md")))
                if meta.get("workspace") == self.cfg["workspace"]:
                    return e.path
        return None

    def discover(self):
        ws = self.ws_dir()
        if ws is None:
            return None
        for e in os.scandir(ws):
            if e.is_dir(follow_symlinks=False):
                name = front_matter(_read(os.path.join(e.path, "_meta.md"))).get("project")
                if name in self.projects:
                    self.dirs[name] = e.path
        return ws

    def project_of(self, path):
        for name, d in self.dirs.items():
            if path == d or path.startswith(d + os.sep):
                return name
        return None

    # -- mirroring
    def fix_dir(self, project, d):
        gid = self.projects[project]["gid"]
        st = os.lstat(d)
        if st.st_gid != gid:
            os.chown(d, -1, gid)
        if stat.S_IMODE(st.st_mode) != self.dir_mode:
            os.chmod(d, self.dir_mode)

    def mirror_page(self, project, path):
        gid = self.projects[project]["gid"]
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                return
            if st.st_gid != gid:
                os.fchown(fd, -1, gid)
            if stat.S_IMODE(st.st_mode) != self.file_mode:
                os.fchmod(fd, self.file_mode)
            text = os.read(fd, 1 << 16).decode("utf-8", "replace")
            for name, value in attrs_of(front_matter(text)).items():
                os.setxattr(fd, "user.moob." + name, value)
            allow = self.applied.get(project, ((), ()))[1]
            if allow:
                _setfacl(["-m", ",".join(f"u:{u}:r--" for u in allow), path])
        finally:
            os.close(fd)
        self.counts["pages"] += 1
        self.log(what="page", project=project, path=os.path.relpath(path, self.wiki),
                 ino=st.st_ino, mtime_real=st.st_mtime_ns)

    def mirror_tree(self, project):
        d = self.dirs[project]
        self.fix_dir(project, d)
        for top, subdirs, files in os.walk(d):
            subdirs[:] = [s for s in subdirs if not s.startswith(".")]
            for s in subdirs:
                self.fix_dir(project, os.path.join(top, s))
            if top == d:
                continue                     # _meta.md and the like: not pages
            for f in files:
                if f.endswith(".md") and not f.startswith(TMP_PREFIX):
                    try:
                        self.mirror_page(project, os.path.join(top, f))
                    except OSError:
                        self.counts["page_errors"] += 1

    def apply_grants(self, granted, everywhere):
        for project, spec in sorted(self.projects.items()):
            d = self.dirs.get(project)
            if d is None:
                continue
            # an open project reaches every user: its group (`all`) is the whole rule
            want = (([], []) if spec.get("open") else
                    acl_plan(spec["members"], granted.get(project, set()) | everywhere))
            if self.applied.get(project) == (tuple(want[0]), tuple(want[1])):
                continue                # the first poll sets every project once
            deny, allow = want
            if not deny and not allow:
                _setfacl(["-b", d])
            else:
                entries = [f"u:{u}:---" for u in deny] + [f"u:{u}:r-x" for u in allow]
                mode = stat.S_IMODE(os.lstat(d).st_mode)
                _setfacl(["--set", base_acl(mode) + ",m::r-x," + ",".join(entries), d])
            for top, _, files in os.walk(d) if allow else ():
                for f in files:
                    if f.endswith(".md") and top != d:
                        _setfacl(["-m", ",".join(f"u:{u}:r--" for u in allow),
                                  os.path.join(top, f)])
            self.applied[project] = (tuple(deny), tuple(allow))
            self.counts["acl_changes"] += 1
            self.log(what="grants", project=project, deny=deny, allow=allow)

    def poll(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from aimemory_client import Client
        with open(self.cfg["token_file"]) as f:
            root = Client(self.cfg["url"], f.read().strip(), timeout=10)
        period = self.cfg.get("poll_ms", 50) / 1000.0
        self.source = grant_source(self.cfg, root)
        while not self.stop:
            t = time.monotonic()
            try:
                got = self.source.read()
                if got is not None:
                    self.apply_grants(*got)
                self.counts["polls"] += 1
            except Exception as e:      # counted and logged; the next poll retries
                self.counts["poll_errors"] += 1
                self.log(what="poll_error", error=repr(e)[:200])
            time.sleep(max(0.0, period - (time.monotonic() - t)))

    # -- the inotify loop
    def run(self):
        libc = ctypes.CDLL(None, use_errno=True)
        fd = libc.inotify_init1(os.O_CLOEXEC)
        if fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        watches = {}

        def watch(d):
            wd = libc.inotify_add_watch(fd, d.encode(), IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE)
            if wd >= 0:
                watches[wd] = d
            for e in os.scandir(d):
                if e.is_dir(follow_symlinks=False) and not e.name.startswith("."):
                    watch(e.path)

        deadline = time.monotonic() + 120
        while True:
            ws = self.discover()
            if ws and len(self.dirs) == len(self.projects):
                break
            if time.monotonic() > deadline:
                raise SystemExit(f"sidecar: projects not found: "
                                 f"{sorted(set(self.projects) - set(self.dirs))}")
            time.sleep(0.2)
        for d in (self.wiki, ws):
            os.chmod(d, stat.S_IMODE(os.lstat(d).st_mode) | 0o111)
        watch(ws)
        for project in sorted(self.dirs):
            self.mirror_tree(project)
        poller = threading.Thread(target=self.poll, daemon=True)
        poller.start()
        while not self.applied or len(self.applied) < len(self.dirs):
            time.sleep(0.05)                # the first poll has set every project's ACL
            if not poller.is_alive():
                raise SystemExit("sidecar: the grants poller stopped")
        print("SIDECAR ready", flush=True)
        while True:
            if not select.select([fd], [], [], 0.2)[0]:
                if self.stop:
                    break
                continue
            buf = os.read(fd, 1 << 16)
            off = 0
            while off < len(buf):
                wd, mask, _, n = struct.unpack_from("iIII", buf, off)
                name = buf[off + 16:off + 16 + n].split(b"\0", 1)[0].decode(errors="replace")
                off += 16 + n
                if mask & IN_Q_OVERFLOW:
                    self.counts["overflow"] += 1
                    continue
                d = watches.get(wd)
                if d is None or name.startswith("."):
                    continue
                path = os.path.join(d, name)
                project = self.project_of(path)
                try:
                    if mask & IN_ISDIR:
                        if mask & (IN_CREATE | IN_MOVED_TO):
                            if project is None:
                                self.discover()
                                project = self.project_of(path)
                            if project is not None:
                                self.fix_dir(project, path)
                            watch(path)
                        continue
                    if project is None or d == self.dirs[project] or \
                            not name.endswith(".md") or not mask & (IN_CLOSE_WRITE | IN_MOVED_TO):
                        continue
                    self.mirror_page(project, path)
                except OSError:
                    self.counts["page_errors"] += 1   # replaced or removed before we got to it
        self.stop = True
        poller.join(timeout=2)
        src = getattr(self, "source", None)
        if src is not None:
            self.counts.update(src.counts, grant_source=src.name)
        print("SIDECAR " + json.dumps(self.counts), flush=True)


def _read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read(4096)
    except OSError:
        return ""


def _setfacl(args):
    subprocess.run(["setfacl"] + args, check=True, capture_output=True)


def main():
    with open(sys.argv[1]) as f:
        cfg = json.load(f)
    with open(sys.argv[2], "a") as log:
        car = Sidecar(cfg, log)

        def handler(*_):
            car.stop = True
        signal.signal(signal.SIGTERM, handler)
        signal.signal(signal.SIGINT, handler)
        car.run()


if __name__ == "__main__":
    main()
