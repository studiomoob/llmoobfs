# SPDX-License-Identifier: LGPL-2.1-or-later
"""Linux, without the module: publish(..., replace=True) never makes the file it replaces more
accessible (journal 0387). The replacement keeps the replaced file's mode bits as a ceiling, its
owner and group, and its access ACL. Some cases need root (a second uid) or a secondary group;
they are skipped otherwise. MOOBFS_TEST_DIR picks the directory (default: a temporary one)."""
import os
import shutil
import stat
import struct
import sys
import tempfile
import unittest

if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import moobfs  # noqa: E402

NOBODY = 65534
ACCESS = "system.posix_acl_access"
DEFAULT = "system.posix_acl_default"
USER_OBJ, USER, GROUP_OBJ, GROUP, MASK, OTHER = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
UNDEF = 0xFFFFFFFF


def acl(*entries):
    """The xattr form of a POSIX ACL (include/uapi/linux/posix_acl_xattr.h): version 2, then
    (tag, perm, id) in the kernel's order (tag, then id)."""
    out = struct.pack("<I", 2)
    for tag, perm, ident in sorted(entries, key=lambda e: (e[0], e[2])):
        out += struct.pack("<HHI", tag, perm, ident)
    return out


def entries(raw):
    return sorted(struct.unpack_from("<HHI", raw, 4 + 8 * i) for i in range((len(raw) - 4) // 8))


def mode(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def get_acl(path):
    try:
        return os.getxattr(path, ACCESS, follow_symlinks=False)
    except OSError:
        return None


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class Replace(unittest.TestCase):
    def setUp(self):
        base = os.environ.get("MOOBFS_TEST_DIR") or tempfile.gettempdir()
        self.root = tempfile.mkdtemp(prefix="moobfs-replace-", dir=base)
        os.chmod(self.root, 0o755)
        probe = os.path.join(self.root, ".probe")
        open(probe, "w").close()
        try:
            os.setxattr(probe, "user.moob.p", b"\x04\x01")
        except OSError:
            shutil.rmtree(self.root)
            self.skipTest("no user extended attributes here")
        try:
            os.setxattr(probe, ACCESS, acl((USER_OBJ, 6, UNDEF), (GROUP_OBJ, 0, UNDEF),
                                           (OTHER, 0, UNDEF)))
            self.acls = True
        except OSError:
            self.acls = False
        os.unlink(probe)
        self.dom = os.path.join(self.root, "space")
        os.mkdir(self.dom)
        os.chmod(self.dom, 0o755)                 # file_mode_for(0755) is 0666

    def tearDown(self):
        shutil.rmtree(self.root)

    def put(self, data, **kw):
        return moobfs.publish(self.dom, "item.json", data, {"kind": "note"}, replace=True, **kw)

    def test_mode_narrowed_by_chmod_is_kept(self):
        p = self.put(b"v1")
        self.assertEqual(mode(p), 0o666)
        os.chmod(p, 0o600)
        self.put(b"v2")
        self.assertEqual(read(p), b"v2")
        self.assertEqual(mode(p), 0o600)
        self.assertEqual(moobfs.get_attrs(p)["kind"].python(), "note")

    def test_mode_is_the_intersection(self):
        p = self.put(b"v1")
        os.chmod(p, 0o640)
        os.chmod(self.dom, 0o750)                 # now 0660: the group keeps read only
        self.put(b"v2")
        self.assertEqual(mode(p), 0o640 & 0o660)
        os.chmod(p, 0o4777)                       # a wider file: the computed mode wins,
        self.put(b"v3")                           # and setuid is never carried over
        self.assertEqual(mode(p), 0o660)

    def test_explicit_mode_does_not_widen(self):
        p = self.put(b"v1", mode=0o600)
        self.put(b"v2", mode=0o644)
        self.assertEqual(mode(p), 0o600)
        self.put(b"v3", mode=0o400)               # narrower is accepted
        self.assertEqual(mode(p), 0o400)

    def test_widen_opt_in(self):
        p = self.put(b"v1")
        os.chmod(p, 0o600)
        self.put(b"v2", mode=0o644, widen=True)
        self.assertEqual(mode(p), 0o644)
        self.put(b"v3", widen=True)
        self.assertEqual(mode(p), 0o666)

    def test_new_file_unchanged(self):
        p = self.put(b"v1")                       # nothing to replace: the computed mode
        self.assertEqual(mode(p), 0o666)
        self.assertEqual(os.lstat(p).st_uid, os.geteuid())

    def test_group_changed_is_kept(self):
        mine = [g for g in os.getgroups() if g != os.lstat(self.dom).st_gid]
        if not mine:
            self.skipTest("needs a secondary group")
        p = self.put(b"v1")
        os.chown(p, -1, mine[0])
        self.put(b"v2")
        self.assertEqual(os.lstat(p).st_gid, mine[0])

    def test_symlink_is_replaced_not_followed(self):
        target = os.path.join(self.root, "outside")
        with open(target, "wb") as f:
            f.write(b"keep")
        os.chmod(target, 0o600)
        p = os.path.join(self.dom, "item.json")
        os.symlink(target, p)
        self.put(b"v1")
        self.assertTrue(stat.S_ISREG(os.lstat(p).st_mode))
        self.assertEqual(mode(p), 0o666)          # a link has no mode to keep
        self.assertEqual(read(target), b"keep")
        self.assertEqual(mode(target), 0o600)

    def test_change_during_the_write_is_seen(self):
        p = self.put(b"v1")

        def narrow(step):
            if step == "attributes":
                os.chmod(p, 0o600)
        self.put(b"v2", _step=narrow)
        self.assertEqual(mode(p), 0o600)

    def test_access_acl_is_kept(self):
        if not self.acls:
            self.skipTest("no POSIX ACLs here")
        p = self.put(b"v1")
        narrow = acl((USER_OBJ, 6, UNDEF), (USER, 4, NOBODY), (GROUP_OBJ, 4, UNDEF),
                     (MASK, 4, UNDEF), (OTHER, 0, UNDEF))
        os.setxattr(p, ACCESS, narrow)
        self.assertEqual(mode(p), 0o640)
        self.put(b"v2")
        self.assertEqual(mode(p), 0o640)
        self.assertEqual(entries(get_acl(p)), entries(narrow))

    def test_acl_mask_follows_the_narrower_mode(self):
        if not self.acls:
            self.skipTest("no POSIX ACLs here")
        p = self.put(b"v1")
        os.setxattr(p, ACCESS, acl((USER_OBJ, 6, UNDEF), (USER, 6, NOBODY), (GROUP_OBJ, 6, UNDEF),
                                   (MASK, 6, UNDEF), (OTHER, 0, UNDEF)))
        os.chmod(self.dom, 0o700)                 # computed mode 0600: the group class gets
        self.put(b"v2")                           # nothing, so the mask is cleared
        self.assertEqual(mode(p), 0o600)
        got = dict(((t, i), perm) for t, perm, i in entries(get_acl(p)))
        self.assertEqual(got[(MASK, UNDEF)], 0)
        self.assertEqual(got[(USER, NOBODY)], 6)  # kept, but masked to nothing
        self.assertEqual(got[(OTHER, UNDEF)], 0)

    def test_inherited_acl_does_not_return(self):
        if not self.acls:
            self.skipTest("no POSIX ACLs here")
        os.setxattr(self.dom, DEFAULT, acl((USER_OBJ, 7, UNDEF), (USER, 6, NOBODY),
                                           (GROUP_OBJ, 5, UNDEF), (MASK, 7, UNDEF),
                                           (OTHER, 5, UNDEF)))
        p = self.put(b"v1")
        os.removexattr(p, ACCESS)                 # setfacl -b: the named entry is gone
        os.chmod(p, 0o600)
        self.put(b"v2")
        self.assertIsNone(get_acl(p))
        self.assertEqual(mode(p), 0o600)

    @unittest.skipUnless(hasattr(os, "geteuid") and os.geteuid() == 0, "needs root")
    def test_owner_is_kept(self):
        p = self.put(b"v1")
        os.chown(p, NOBODY, NOBODY)
        os.chmod(p, 0o600)
        self.put(b"v2")
        st = os.lstat(p)
        self.assertEqual((st.st_uid, st.st_gid, mode(p)), (NOBODY, NOBODY, 0o600))

    @unittest.skipUnless(hasattr(os, "geteuid") and os.geteuid() == 0, "needs root")
    def test_other_owner_cannot_take_the_file(self):
        os.chmod(self.dom, 0o777)                 # anyone may rename into it
        p = self.put(b"secret")
        os.chmod(p, 0o600)
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                os.setgid(NOBODY)
                os.setuid(NOBODY)
                try:
                    self.put(b"taken")
                except PermissionError:
                    code = 0
            finally:
                os._exit(code)
        self.assertEqual(os.waitpid(pid, 0)[1], 0)
        st = os.lstat(p)
        self.assertEqual((st.st_uid, mode(p), read(p)), (0, 0o600, b"secret"))
        self.assertEqual([n for n in os.listdir(self.dom) if n.startswith(".tmp.")], [])


if __name__ == "__main__":
    unittest.main()
