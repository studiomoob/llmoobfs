# SPDX-License-Identifier: LGPL-2.1-or-later
"""moobfs.mcp with --scope (roadmap E14, ADR-0054) on a plain Linux directory, through the
Memory class: the scope opened once at start and never through a link, the refusal to start
without scoped queries, paths relative to the scope, nothing above it reachable, and a scope
renamed or removed after start. Needs Linux (O_PATH), not the mcp package; the tools' schemas
through an MCP client are in test_mcp.py, the real module in kernel_equal.py."""
import errno
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))

import moobfs  # noqa: E402
from moobfs import query as qm  # noqa: E402
from moobfs import scope as sm  # noqa: E402
import moobfs.mcp as srv  # noqa: E402

sys.path.insert(0, HERE)
from test_scope import NEW, OLD, FakeIoctl  # noqa: E402


def xattrs_work(path):
    probe = os.path.join(path, ".probe")
    open(probe, "w").close()
    try:
        os.setxattr(probe, "user.moob.p", b"\x04\x01")
        return True
    except OSError:
        return False
    finally:
        os.unlink(probe)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class ScopedServer(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="moobfs-mcpscope-")
        if not xattrs_work(self.root):
            shutil.rmtree(self.root)
            self.skipTest("no user extended attributes here")
        self.dom = os.path.join(self.root, "alice")
        self.notes = os.path.join(self.dom, "notes")
        os.makedirs(self.notes)
        os.chmod(self.dom, 0o750)
        with open(os.path.join(self.dom, "secret.md"), "w") as f:
            f.write("outside the scope")

    def tearDown(self):
        shutil.rmtree(self.root)

    def memory(self, scope="alice/notes", info=NEW, **kw):
        real = sm.Scope.__init__

        def init(self_, directory, info_=None):
            real(self_, directory, info)
        with mock.patch.object(sm.Scope, "__init__", init):
            return srv.Memory(self.root, scope=scope, **kw)

    def test_refuses_to_start_without_scoped_queries(self):
        with self.assertRaises(SystemExit) as e:
            self.memory(info=OLD)
        self.assertIn("refusing to start", str(e.exception))
        # no GET_INFO and a real probe: a plain directory answers ENOTTY
        with mock.patch.object(sm, "info_near", return_value=None), \
                self.assertRaises(SystemExit):
            srv.Memory(self.root, scope="alice/notes")

    def test_bad_scopes_refused_at_start(self):
        os.symlink("notes", os.path.join(self.dom, "link"))
        os.symlink("alice", os.path.join(self.root, "dlink"))
        open(os.path.join(self.dom, "file"), "w").close()
        for bad in ("alice/link", "dlink/notes", "alice/../alice/notes", "/alice/notes", "",
                    "alice/missing", "alice/file", "..", "a\0b"):
            with self.assertRaises(SystemExit, msg=bad):
                self.memory(scope=bad)

    def test_tools_confined_to_the_scope(self):
        m = self.memory()
        self.assertEqual(m.scope_name, "alice/notes")
        info = m.info()
        self.assertEqual(info["scope"], "alice/notes")
        self.assertNotIn("domains", info)
        m.write(None, "a/one.md", "first", {"kind": "note"})
        self.assertTrue(os.path.exists(os.path.join(self.notes, "a", "one.md")))
        # a directory the server makes takes the domain's mode, as without a scope
        self.assertEqual(os.stat(os.path.join(self.notes, "a")).st_mode & 0o777, 0o750)
        self.assertEqual(m.read(None, "a/one.md")["content"], "first")
        for bad in ("../secret.md", "a/../../secret.md", "/etc/passwd", "", "a\0b"):
            with self.assertRaises(srv.ToolError, msg=bad):
                m.read(None, bad)
            with self.assertRaises(srv.ToolError, msg=bad):
                m.write(None, bad, "x")
        os.symlink(self.dom, os.path.join(self.notes, "up"))
        with self.assertRaises(srv.ToolError):
            m.read(None, "up/secret.md")
        with self.assertRaises(srv.ToolError):
            m.write(None, "up/new.md", "x")
        self.assertFalse(os.path.exists(os.path.join(self.dom, "new.md")))
        m.delete(None, "a/one.md")
        self.assertFalse(os.path.exists(os.path.join(self.notes, "a", "one.md")))

    def test_query_is_scoped(self):
        m = self.memory()
        fake = FakeIoctl(answers=["a/one.md"])
        with mock.patch.object(qm.fcntl, "ioctl", fake):
            out = m.query("ignored", [{"name": "kind", "op": "exists"}])
        self.assertEqual(out["matches"], [{"path": "a/one.md", "ino": 1}])
        self.assertEqual(out["backend"], "kernel")
        self.assertEqual({fd for fd, _, _ in fake.calls}, {m.scope.fd})
        # Scope's default unevaluated="report" asks for the signal (ADR-0063 feature 1)
        self.assertTrue(all(f == moobfs._uapi.QUERY2_F_SCOPED | moobfs._uapi.QUERY2_F_REPORT
                            for _, _, flags in fake.calls for f in flags))
        for err, text in ((errno.ENOENT, "removed"), (errno.EACCES, "permission denied"),
                          (errno.ENOTTY, "not served"), (errno.EOPNOTSUPP, "off"),
                          (errno.EAGAIN, "kept changing"), (errno.ESTALE, "ESTALE"),
                          (errno.EINVAL, "EINVAL")):
            with mock.patch.object(qm.fcntl, "ioctl", FakeIoctl(error=err)), \
                    self.assertRaises(srv.ToolError) as e:
                m.query(None, [{"name": "kind", "op": "exists"}])
            self.assertIn(text, str(e.exception))

    def test_read_and_write_after_the_scope_is_removed(self):
        m = self.memory()
        m.write(None, "a.md", "x")
        os.unlink(os.path.join(self.notes, "a.md"))
        os.rmdir(self.notes)
        os.mkdir(self.notes)              # a new directory under the old name
        for call in (lambda: m.read(None, "a.md"), lambda: m.write(None, "b.md", "y"),
                     lambda: m.delete(None, "a.md")):
            with self.assertRaises(srv.ToolError) as e:
                call()
            self.assertIn("the scope directory was removed", str(e.exception))
        self.assertEqual(os.listdir(self.notes), [])

    def test_domain_descriptor_is_the_walked_one(self):
        """The domain whose mode write follows is the one the scope was found in, even if its
        name is given to another directory later (review finding R4)."""
        m = self.memory()
        self.assertEqual(os.fstat(m._domain_fd).st_ino, os.stat(self.dom).st_ino)
        os.rename(self.dom, self.dom + "-old")
        os.mkdir(self.dom, 0o777)
        os.chmod(self.dom, 0o777)
        m.write(None, "sub/f.md", "x")
        made = os.path.join(self.dom + "-old", "notes", "sub")
        self.assertEqual(os.stat(made).st_mode & 0o777, 0o750)

    def test_refusal_closes_its_descriptors(self):
        closed = []
        real = srv.Memory.close

        def close(self_):
            closed.append(self_.scope is not None and self_._domain_fd >= 0)
            real(self_)
        with mock.patch.object(srv.Memory, "close", close), self.assertRaises(SystemExit):
            self.memory(info=OLD)
        self.assertEqual(closed, [True])

    def test_renamed_after_start(self):
        m = self.memory()
        os.rename(self.notes, os.path.join(self.dom, "moved"))
        os.mkdir(self.notes)              # a new directory under the old name
        m.write(None, "x.md", "after the rename")
        self.assertTrue(os.path.exists(os.path.join(self.dom, "moved", "x.md")))
        self.assertEqual(os.listdir(self.notes), [])

    def test_scope_on_the_domain(self):
        m = self.memory(scope="alice")
        self.assertEqual(m.read(None, "secret.md")["content"], "outside the scope")

    def test_unscoped_server_unchanged(self):
        m = srv.Memory(self.root)
        self.assertIsNone(m.scope)
        self.assertIn("domains", m.info())


if __name__ == "__main__":
    unittest.main()
