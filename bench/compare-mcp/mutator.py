# SPDX-License-Identifier: GPL-2.0-only
"""The mutator and the oracle (ADR-0061 sections 3 and 4).

The oracle is the lower kernel, asked as each user: one helper process per user, which has
become that user, answers whether it can reach and read a file of the lower directory: every
directory on the way opened and listed, the file opened for reading and its user.moob.memory_id
read through the descriptor (what permmatrix churn and bench/e10/e10-oracle ask). Before the
load it also walks the whole lower, as e10-oracle walk does, for the initial readable sets.

The mutator (root) applies the planned operations at their times through the system under test
(the mount for moobfs, the tree for floor), logs the monotonic time at which each call started
and returned, asks the oracle about the files the operation touched before it and after it
returns (only the mutator changes permissions, so readability is constant between returns),
and tells each user's prober about every file whose readability, or matching attribute,
changed for that user.
"""
import errno
import json
import os
import stat

from common import UIDS, XATTR_PREFIX, JsonLines, become, encode, now_ns, sleep_until
from overlay import ACL_XATTR, acl_xattr

O_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def readable(lower, rel):
    """True when the calling user can reach and read rel below lower (module docstring)."""
    fds = []
    try:
        fds.append(os.open(lower, O_DIR))
        parts = rel.split("/")
        for part in parts[:-1]:
            os.listdir(fds[-1])
            fds.append(os.open(part, O_DIR, dir_fd=fds[-1]))
        os.listdir(fds[-1])
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=fds[-1])
        fds.append(fd)
        os.getxattr(fd, XATTR_PREFIX + "memory_id")
        return True
    except OSError:
        return False
    finally:
        for fd in fds:
            os.close(fd)


def walk_readable(lower):
    """Every file below lower the caller can reach and read (sorted relative paths)."""
    out = []

    def walk(dfd, rel):
        try:
            names = os.listdir(dfd)
        except OSError:
            return
        for n in sorted(names):
            p = f"{rel}/{n}" if rel else n
            try:
                fd = os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                             dir_fd=dfd)
            except OSError:
                continue
            try:
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    walk(fd, p)
                    continue
                try:
                    os.getxattr(fd, XATTR_PREFIX + "memory_id")
                    out.append(p)
                except OSError:
                    pass
            finally:
                os.close(fd)
    top = os.open(lower, O_DIR)
    try:
        walk(top, "")
    finally:
        os.close(top)
    return out


class Oracle:
    """One helper per user (forked from root); ask() sends a list of paths to every helper at
    once and returns {uid: [bool, ...]}."""

    def __init__(self, lower, uids=UIDS):
        self.lower, self.helpers = lower, {}
        for uid in uids:
            to_r, to_w = os.pipe()
            from_r, from_w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(to_w)
                os.close(from_r)
                # the earlier helpers' pipes: kept open here, a helper would never see the end
                # of its input and close() would wait for it forever
                for _, w, r in self.helpers.values():
                    w.close()
                    r.close()
                try:
                    become(uid)
                    self._serve(to_r, from_w)
                finally:
                    os._exit(0)
            os.close(to_r)
            os.close(from_w)
            self.helpers[uid] = (pid, os.fdopen(to_w, "w"), os.fdopen(from_r, "r"))

    def _serve(self, r, w):
        fin, fout = os.fdopen(r), os.fdopen(w, "w")
        for line in fin:
            msg = json.loads(line)
            if msg.get("walk"):
                ans = walk_readable(self.lower)
            else:
                ans = [readable(self.lower, p) for p in msg["paths"]]
            fout.write(json.dumps(ans) + "\n")
            fout.flush()

    def _all(self, msg):
        line = json.dumps(msg) + "\n"
        for _, w, _ in self.helpers.values():
            w.write(line)
            w.flush()
        return {uid: json.loads(r.readline()) for uid, (_, _, r) in self.helpers.items()}

    def ask(self, paths):
        return self._all({"paths": list(paths)})

    def walk(self):
        return self._all({"walk": True})

    def close(self):
        for pid, w, r in self.helpers.values():
            w.close()
            r.close()
            os.waitpid(pid, 0)


def apply(root, op):
    """One planned operation, as root, through root (the mount or the tree)."""
    p = os.path.join(root, op["path"])
    kind = op["op"]
    if kind == "chmod":
        os.chmod(p, op["mode"])
    elif kind == "setacl":
        acl = {int(u): v for u, v in op["acl"].items()}
        if acl:
            os.setxattr(p, ACL_XATTR, acl_xattr(op["mode"], acl), follow_symlinks=False)
        else:                                   # setfacl -x of the last named entry
            try:
                os.removexattr(p, ACL_XATTR, follow_symlinks=False)
            except OSError as e:
                if e.errno != errno.ENODATA:
                    raise
            os.chmod(p, op["mode"])
    elif kind == "chown":
        os.chown(p, op["uid"], op["gid"], follow_symlinks=False)
        os.chmod(p, op["mode"])
    elif kind == "rename":
        os.rename(p, os.path.join(root, op["to"]))
    elif kind == "unlink":
        os.unlink(p)
    elif kind == "create":
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
        try:
            os.write(fd, b"created by the compare-mcp mutator\n")
            for name, (t, v) in sorted(op["attrs"].items()):
                os.setxattr(fd, XATTR_PREFIX + name, encode(t, v))
            os.fchown(fd, op.get("uid", 0), op.get("gid", 0))
            os.fchmod(fd, op["mode"])
        finally:
            os.close(fd)
    elif kind == "setattr":
        os.setxattr(p, XATTR_PREFIX + op["name"], encode(op["type"], op["value"]),
                    follow_symlinks=False)
    else:
        raise ValueError(f"unknown operation {kind}")


def events(op, pre, post, ids):
    """[(uid, event)] for the probers: revoke (could read, cannot now), grant (could not, can
    now), fresh (could read before and after, and a matching attribute changed)."""
    out = []
    for uid in post:
        for i, path in enumerate(op["touched"]):
            a, b = pre[uid][i], post[uid][i]
            mid = ids.get(path)
            if mid is None:
                continue
            dom = path.split("/", 1)[0]
            base = {"path": path, "dom": dom, "terms": [["memory_id", "==", "s", mid]]}
            if a and not b:
                out.append((uid, dict(base, kind="revoke")))
            elif b and not a:
                out.append((uid, dict(base, kind="grant")))
            elif a and b and op["op"] == "setattr":
                out.append((uid, dict(base, kind="fresh",
                                      terms=base["terms"] + [[op["name"], "==", "s",
                                                              op["value"]]])))
    return out


def run_mutator(root, oracle, plan, ids, t0, log_path, notify, window_ns):
    """Apply plan [(t_offset_ns, op)] from t0; notify(uid, event) sends to a prober. ids maps
    every path to its memory_id and follows renames, creates and unlinks."""
    log = JsonLines(log_path)
    try:
        for t_off, op in plan:
            sched = t0 + t_off
            sleep_until(sched)
            touched = op["touched"]
            pre = oracle.ask(touched)
            ts = now_ns()
            err = None
            try:
                apply(root, op)
            except OSError as e:
                err = errno.errorcode.get(e.errno, str(e.errno))
            tr = now_ns()
            if not err:
                if op["op"] == "rename":
                    ids[op["to"]] = ids.get(op["path"])
                elif op["op"] == "create":
                    ids[op["path"]] = op["attrs"]["memory_id"][1]
            post = oracle.ask(touched)
            sampled = now_ns()
            evs = [] if err else events(op, pre, post, ids)
            for i, (uid, ev) in enumerate(evs):
                ev.update(ev=f"{op['k']}:{uid}:{i}", t0=tr, until=tr + window_ns, k=op["k"])
                notify(uid, ev)
            if not err and op["op"] in ("rename", "unlink"):
                ids.pop(op["path"], None)
            log.write({"k": op["k"], "op": op, "sched": sched, "ts": ts, "tr": tr,
                       "sampled": sampled, "err": err,
                       "pre": {str(u): v for u, v in pre.items()},
                       "post": {str(u): v for u, v in post.items()},
                       "events": [[uid, ev["ev"], ev["kind"], ev["path"]] for uid, ev in evs]})
    finally:
        log.close()
