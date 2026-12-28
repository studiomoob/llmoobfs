#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""publish(..., replace=True) on a mounted layer never widens the file it replaces (journal 0387).

Run as root on a dedicated test machine or VM, with moobfs_layer mounted at MNT with
domain_depth=1 (the suite's pylib step runs it after kernel_equal.py and forms_equal.py):

    python3 python/tests/replace_mounted.py MNT

In a domain MNT/replace (root, 0755), through the mount:

(a) a file narrowed to 0600 and given to uid 2001 (group 2100), then replaced by root;
(b) a file given an access ACL that excludes uid 2002 (user:2002:---), then replaced;
(c) a moobfs.langgraph.MoobStore item in MNT/lg made private (0600) and then updated with
    put(), when langgraph can be imported (else reported as not run);

and an unnarrowed control file next to each. After each replacement, through the layer: the
content is the new one, the mode, owner, group and ACL are the old file's, uid 2002 cannot open
the narrowed file and QUERY2 (backend="kernel") as uid 2002 does not return it, while it opens
and gets the control. Every case runs; prints MOOBFS_REPLACE_PASS, or a MOOBFS_REPLACE_FAIL line
with the first difference of each case that failed.
"""
import os
import stat
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

import moobfs  # noqa: E402
from moobfs import Term  # noqa: E402
from kernel_equal import as_uid  # noqa: E402

OWNER, OTHER, GROUP = 2001, 2002, 2100
ACCESS = "system.posix_acl_access"
USER_OBJ, USER, GROUP_OBJ, MASK, OTHER_TAG = 0x01, 0x02, 0x04, 0x10, 0x20
UNDEF = 0xFFFFFFFF


def acl(*entries):
    """The xattr form of a POSIX ACL (include/uapi/linux/posix_acl_xattr.h)."""
    out = struct.pack("<I", 2)
    for tag, perm, ident in sorted(entries, key=lambda e: (e[0], e[2])):
        out += struct.pack("<HHI", tag, perm, ident)
    return out


def entries(raw):
    return sorted(struct.unpack_from("<HHI", raw, 4 + 8 * i) for i in range((len(raw) - 4) // 8))


def get_acl(path):
    try:
        return entries(os.getxattr(path, ACCESS, follow_symlinks=False))
    except OSError:
        return None


def state(path):
    """(mode in octal, uid, gid, access ACL entries or None)."""
    st = os.lstat(path)
    return (oct(stat.S_IMODE(st.st_mode)), st.st_uid, st.st_gid, get_acl(path))


def read(path):
    with open(path, "rb") as f:
        return f.read()


def seen_by(uid, gids, dom, term, narrowed, control):
    """As uid: (narrowed opens, control opens, narrowed in QUERY2, control in QUERY2)."""
    def look():
        out = []
        for p in (narrowed, control):
            try:
                read(p)
                out.append("1")
            except PermissionError:
                out.append("0")
        names = {os.path.basename(m.path) for m in moobfs.Domain(dom, backend="kernel").query(term)}
        out += ["1" if os.path.basename(p) in names else "0" for p in (narrowed, control)]
        return "".join(out)
    return as_uid(uid, gids, look)


def check(label, dom, term, narrowed, control, want_state, want_data, owner=None):
    """The checks after the replacement; None or the first difference."""
    got = state(narrowed)
    if got != want_state:
        return f"{label}: narrowed file after replace: {got}, want {want_state}"
    if read(narrowed) != want_data:
        return f"{label}: the narrowed file does not hold the new content"
    got = seen_by(OTHER, [OTHER], dom, term, narrowed, control)
    if got != "0101":
        return (f"{label}: as uid {OTHER} (open narrowed, open control, narrowed in QUERY2, "
                f"control in QUERY2) = {got}, want 0101")
    if owner is not None:
        got = as_uid(owner, [owner, GROUP], lambda: None if read(narrowed) == want_data else "other content")
        if got != "ok":
            return f"{label}: the kept owner {owner} cannot read the file: {got}"
    return None


def case_mode(dom):
    a, ctl = os.path.join(dom, "a.json"), os.path.join(dom, "a-ctl.json")
    for p in (a, ctl):
        moobfs.publish(dom, os.path.basename(p), b"v1", {"rp": "a"}, replace=True)
    os.chown(a, OWNER, GROUP)
    os.chmod(a, 0o600)
    before = state(a)
    if before != (oct(0o600), OWNER, GROUP, None):
        return f"(a): narrowing through the layer gave {before}"
    if seen_by(OTHER, [OTHER], dom, Term("rp", "==", "a"), a, ctl) != "0101":
        return "(a): before the replacement uid 2002 already sees the narrowed file"
    for p in (a, ctl):
        moobfs.publish(dom, os.path.basename(p), b"v2", {"rp": "a"}, replace=True)
    if state(ctl) != (oct(moobfs.file_mode_for(0o755)), 0, 0, None):
        return f"(a): control after replace: {state(ctl)}"
    return check("(a)", dom, Term("rp", "==", "a"), a, ctl, before, b"v2", owner=OWNER)


def case_acl(dom):
    b, ctl = os.path.join(dom, "b.json"), os.path.join(dom, "b-ctl.json")
    for p in (b, ctl):
        moobfs.publish(dom, os.path.basename(p), b"v1", {"rp": "b"}, replace=True)
    os.setxattr(b, ACCESS, acl((USER_OBJ, 6, UNDEF), (USER, 0, OTHER), (GROUP_OBJ, 4, UNDEF),
                               (MASK, 4, UNDEF), (OTHER_TAG, 4, UNDEF)))
    before = state(b)
    if before[0] != oct(0o644) or before[3] is None:
        return f"(b): the ACL through the layer gave {before}"
    if seen_by(OTHER, [OTHER], dom, Term("rp", "==", "b"), b, ctl) != "0101":
        return "(b): before the replacement uid 2002 already sees the file the ACL excludes"
    for p in (b, ctl):
        moobfs.publish(dom, os.path.basename(p), b"v2", {"rp": "b"}, replace=True)
    if state(ctl) != (oct(moobfs.file_mode_for(0o755)), 0, 0, None):
        return f"(b): control after replace: {state(ctl)}"
    return check("(b)", dom, Term("rp", "==", "b"), b, ctl, before, b"v2")


def case_store(mnt):
    try:
        from moobfs.langgraph import MoobStore
    except ImportError as err:
        return None, f"(c) not run: {err}"
    store = MoobStore(mnt, domain_depth=1)
    store.put(("lg",), "c", {"note": "v1"})
    dom = os.path.join(mnt, "lg")
    os.chmod(dom, 0o755)                      # a space others may read, as test_langgraph.py
    store.put(("lg",), "c", {"note": "v2"})
    store.put(("lg",), "c-ctl", {"note": "v2"})
    c, ctl = store._file(("lg",), "c"), store._file(("lg",), "c-ctl")
    os.chmod(c, 0o600)                        # the item made private
    before = state(c)
    term = Term("v.note", "exists")
    if seen_by(OTHER, [OTHER], dom, term, c, ctl) != "0101":
        return "(c): before the update uid 2002 already sees the private item", ""
    store.put(("lg",), "c", {"note": "v3"})
    store.put(("lg",), "c-ctl", {"note": "v3"})
    if store.get(("lg",), "c").value["note"] != "v3":
        return "(c): the update did not land", ""
    want = read(c)
    diff = check("(c)", dom, term, c, ctl, before, want)
    return diff, "(c) MoobStore.put of a private item: mode, owner and no ACL kept"


def main():
    mnt = sys.argv[1]
    if os.geteuid() != 0 or not moobfs.layer_mounted(mnt):
        print(f"MOOBFS_REPLACE_FAIL: run as root with the layer mounted at {mnt}")
        return 1
    dom = os.path.join(mnt, "replace")
    os.mkdir(dom, 0o755)
    os.chmod(dom, 0o755)
    diffs = [case_mode(dom), case_acl(dom)]   # every case runs: one line per failed case
    diff, note = case_store(mnt)
    diffs.append(diff)
    for diff in diffs:
        if diff:
            print(f"MOOBFS_REPLACE_FAIL: {diff}")
    if any(diffs):
        return 1
    print("MOOBFS_REPLACE_PASS: replace=True through the layer: (a) a file narrowed to 0600 and "
          "given to another owner keeps 0600 and its owner and group; (b) a file with an access "
          "ACL excluding a user keeps the ACL; " + note + "; uid 2002 cannot open the narrowed "
          "files and QUERY2 as uid 2002 does not return them, while it opens and gets each "
          "control; the kept owner reads (a)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
