# SPDX-License-Identifier: LGPL-2.1-or-later
"""moobfs.desktop, the core of the file-manager integrations (ADR-0058, journal 0357).

Most cases fake the xattr calls and /proc/self/mountinfo, so they run on any system. The class
OnLinux uses real extended attributes on a temporary directory (not a layer: the module is
absent, which is one of the cases the integrations must handle) and is skipped elsewhere."""
import errno
import os
import struct
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from moobfs import Value, desktop  # noqa: E402
from moobfs import _uapi as u  # noqa: E402
from moobfs.forms import Page  # noqa: E402
from moobfs.query import KernelUnavailable, Match  # noqa: E402


class FakeXattrs:
    """os.listxattr / getxattr / setxattr / removexattr over a dict {path: {name: bytes}}."""

    def __init__(self, files):
        self.files = files

    def listxattr(self, path, *a, **k):
        if path not in self.files:
            raise FileNotFoundError(errno.ENOENT, "no such file", path)
        return list(self.files[path])

    def getxattr(self, path, name, *a, **k):
        try:
            return self.files[path][name]
        except KeyError:
            raise OSError(errno.ENODATA, "no data", path)

    def setxattr(self, path, name, value, *a, **k):
        self.files.setdefault(path, {})[name] = bytes(value)

    def removexattr(self, path, name, *a, **k):
        try:
            del self.files[path][name]
        except KeyError:
            raise OSError(errno.ENODATA, "no data", path)

    def patch(self, fs_type=0xEF53):
        ps = [mock.patch.object(os, n, getattr(self, n), create=True)
              for n in ("listxattr", "getxattr", "setxattr", "removexattr")]
        ps.append(mock.patch.object(desktop, "fs_type", lambda p: fs_type))
        return ps


def with_fake(test, files, fs_type=0xEF53):
    fake = FakeXattrs(files)
    for p in fake.patch(fs_type):
        p.start()
        test.addCleanup(p.stop)
    return fake


TYPED = {"user.moob.kind": b"\x01decision", "user.moob.score": b"\x02" + struct.pack("<q", 42),
         "user.moob.ratio": b"\x03" + struct.pack("<d", 0.1), "user.moob.done": b"\x04\x01",
         "user.moob.due": b"\x05" + struct.pack("<q", 1_766_000_000_123_000_000),
         "user.moob.blob": b"\x06abc", "user.moob.bad": b"\x01\xff",
         "user.xdg.tags": b"work, urgent,,", "user.xdg.comment": b"first draft",
         "user.baloo.rating": b"8", "user.other": b"\x00\x01", "trusted.x": b"no"}


class Display(unittest.TestCase):
    def test_format_each_type(self):
        f = desktop.format_value
        self.assertEqual(f(Value.of("a")), "a")
        self.assertEqual(f(Value.of(-7)), "-7")
        self.assertEqual(f(Value.of(0.1)), "0.1")
        self.assertEqual(f(Value.of(False)), "false")
        self.assertEqual(f(Value.time_ns(1_000_000_000)), "1970-01-01T00:00:01Z")
        self.assertEqual(f(Value.time_ns(1_000_000_500)), "1970-01-01T00:00:01.0000005Z")
        self.assertEqual(f(Value.of(b"xyz")), "<raw, 3 bytes>")
        self.assertEqual(f(Value.time_ns(2**63 - 1)), "2262-04-11T23:47:16.854775807Z")
        self.assertEqual(f(Value.time_ns(-1)), "1969-12-31T23:59:59.999999999Z")

    def test_sanitize_controls_and_bidi(self):
        s = desktop.sanitize("a\nb‮cba​")
        self.assertNotIn("\n", s)
        self.assertNotIn("‮", s)
        self.assertIn("\\u202e", s)
        self.assertEqual(len(desktop.sanitize("x" * 500, 10)), 10)


class FileInfo(unittest.TestCase):
    def test_off_layer_shows_plain_and_xdg(self):
        with_fake(self, {"/f": dict(TYPED)})
        info = desktop.file_info("/f")
        self.assertIsNone(info.error)
        self.assertFalse(info.layer)
        self.assertEqual(info.tags, ["work", "urgent"])
        self.assertEqual(info.comment, "first draft")
        self.assertEqual(info.rating, 8)
        names = [a.name for a in info.typed]
        self.assertEqual(names, ["blob", "done", "due", "kind", "ratio", "score"])  # bad skipped
        self.assertEqual({a.name: a.text for a in info.typed}["due"],
                         "2025-12-17T19:33:20.123Z")
        plain = {a.name: a.text for a in info.plain}
        self.assertEqual(plain["user.other"], "\\u0000\\u0001")
        self.assertNotIn("trusted.x", plain)
        self.assertFalse(any(n.startswith("user.moob.") for n in plain))
        self.assertEqual(desktop.summary(info.typed),
                         "done=true, due=2025-12-17T19:33:20.123Z, kind=decision, ratio=0.1, score=42")

    def test_on_layer_flag(self):
        with_fake(self, {"/f": {"user.moob.kind": b"\x01note"}}, fs_type=u.FS_MAGIC)
        info = desktop.file_info("/f")
        self.assertTrue(info.layer)
        self.assertEqual([a.text for a in info.typed], ["note"])

    def test_remote_not_read(self):
        fake = with_fake(self, {"/f": dict(TYPED)}, fs_type=0x65735546)   # FUSE
        fake.listxattr = mock.Mock(side_effect=AssertionError("read a remote file"))
        info = desktop.file_info("/f")
        self.assertEqual(info.error, "remote filesystem, not read")
        self.assertEqual((info.typed, info.plain, info.tags), ([], [], []))

    def test_never_raises(self):
        with_fake(self, {})
        self.assertEqual(desktop.file_info("/missing").error, os.strerror(errno.ENOENT))
        with mock.patch.object(os, "listxattr", side_effect=PermissionError(errno.EACCES, "no"),
                               create=True):
            self.assertEqual(desktop.file_info("/f").typed, [])
        with mock.patch.object(os, "listxattr", side_effect=OSError(errno.ENOTSUP, "no"),
                               create=True):
            self.assertEqual(desktop.file_info("/f").error, "no extended attributes here")
        with mock.patch.object(os, "listxattr", side_effect=OSError(errno.EIO, "io"),
                               create=True):
            self.assertEqual(desktop.file_info("/f").error, os.strerror(errno.EIO))
        # statfs failed: the reason comes from stat (a private directory above the file)
        with mock.patch.object(desktop, "fs_type", lambda p: None), \
                mock.patch.object(os, "stat", side_effect=PermissionError(errno.EACCES, "no")):
            self.assertEqual(desktop.file_info("/private/f").error, "permission denied")
        with mock.patch.object(desktop, "file_attributes", side_effect=RuntimeError("boom")):
            self.assertEqual(desktop.file_info("/f").error, "internal error: RuntimeError")

    def test_module_absent_is_not_a_layer(self):
        # statfs of a plain filesystem: not the layer's magic, whatever the path
        with mock.patch.object(desktop, "fs_type", lambda p: 0xEF53):
            self.assertFalse(desktop.on_layer("/anything"))
        with mock.patch.object(desktop, "fs_type", lambda p: None):
            self.assertFalse(desktop.on_layer("/anything"))
            self.assertFalse(desktop.readable_here("/anything"))
            self.assertIsNone(desktop.locate("/anything"))

    def test_tags_and_comment_write(self):
        fake = with_fake(self, {"/f": {}})
        desktop.set_tags("/f", ["a", " b ", "a", "c,d", ""])
        self.assertEqual(fake.files["/f"]["user.xdg.tags"], b"a,b,c d")
        desktop.set_tags("/f", [])
        self.assertNotIn("user.xdg.tags", fake.files["/f"])
        desktop.set_tags("/f", [])          # absent already: no error
        desktop.set_comment("/f", "hello")
        self.assertEqual(fake.files["/f"]["user.xdg.comment"], b"hello")
        desktop.set_comment("/f", "  ")
        self.assertNotIn("user.xdg.comment", fake.files["/f"])


class Editing(unittest.TestCase):
    def test_parse_value(self):
        p = desktop.parse_value
        self.assertEqual(p("string", " x "), Value.of(" x "))
        self.assertEqual(p("int64", " 12 "), Value.of(12))
        self.assertEqual(p("double", "1e3"), Value.of(1000.0))
        self.assertEqual(p("bool", "Yes"), Value.of(True))
        self.assertEqual(p("time", "2026-12-18T00:00:00Z"),
                         Value.of(datetime(2026, 12, 18, tzinfo=timezone.utc)))
        for t, text in (("int64", "1.5"), ("int64", str(2**63)), ("double", "nan"),
                        ("bool", "maybe"), ("time", "yesterday"), ("raw", "x"), ("int64", "")):
            with self.assertRaises(ValueError, msg=(t, text)):
                p(t, text)

    def test_set_and_remove(self):
        fake = with_fake(self, {"/f": {}})
        a = desktop.set_attribute("/f", "score", "int64", "5")
        self.assertEqual(a.text, "5")
        self.assertEqual(fake.files["/f"]["user.moob.score"], b"\x02" + struct.pack("<q", 5))
        desktop.remove_attribute("/f", "score")
        self.assertEqual(fake.files["/f"], {})
        for name in ("Bad", "format", "a..b", ""):
            with self.assertRaises(ValueError):
                desktop.set_attribute("/f", name, "string", "x")
        self.assertEqual(fake.files["/f"], {})


class Queries(unittest.TestCase):
    def test_infer(self):
        i = desktop.infer_value
        self.assertEqual(i("42"), Value.of(42))
        self.assertEqual(i("'42'"), Value.of("42"))
        self.assertEqual(i("string:42"), Value.of("42"))
        self.assertEqual(i("double:3"), Value.of(3.0))
        self.assertEqual(i("2.5"), Value.of(2.5))
        self.assertEqual(i("true"), Value.of(True))
        self.assertEqual(i("note"), Value.of("note"))
        self.assertEqual(i("2026-12-18T00:00:00Z").type, u.T_TIME)
        self.assertEqual(i("now").type, u.T_TIME)

    def test_parse(self):
        ts = desktop.parse_query('kind = note and score>=3; title ^= "Draft one" and due exists'
                                 ' and until >? 2026-01-01')
        self.assertEqual([(t.name, t.op, t.missing_ok) for t in ts],
                         [("kind", "==", False), ("score", ">=", False), ("title", "prefix", False),
                          ("due", "exists", False), ("until", ">", True)])
        self.assertEqual(ts[2].value, Value.of("Draft one"))
        self.assertEqual(desktop.parse_query("code ^= 12")[0].value, Value.of("12"))
        self.assertEqual(desktop.parse_query('note = "a and b"')[0].value, Value.of("a and b"))
        for bad in ("", "kind", "kind =", "Kind = x", "kind ~ x", "and"):
            with self.assertRaises(ValueError, msg=bad):
                desktop.parse_query(bad)


MOUNTINFO = """\
22 1 8:1 / / rw,relatime shared:1 - ext4 /dev/sda1 rw
40 22 0:50 / /srv/mem rw,relatime shared:2 - moobfs_layer none rw,lower=/srv/lower
41 22 0:51 / /srv/deep rw - moobfs_layer none rw,lower=/x,domain_depth=2
42 22 0:51 /alice /home/alice/mem rw - moobfs_layer none rw,lower=/x,domain_depth=2
43 22 0:51 /alice/proj/sub /mnt/bound rw - moobfs_layer none rw,lower=/x,domain_depth=2
44 22 0:52 / /srv/flat rw - moobfs_layer none rw,lower=/y,domain_depth=0
45 22 0:53 / /srv/with\\040space rw - moobfs_layer none rw,lower=/z
"""


class Locate(unittest.TestCase):
    def setUp(self):
        fd, self.mi = tempfile.mkstemp()
        with os.fdopen(fd, "w") as f:
            f.write(MOUNTINFO)
        self.addCleanup(os.unlink, self.mi)

    def at(self, path, dev):
        st = mock.Mock(st_dev=os.makedev(*dev))
        with mock.patch.object(desktop, "on_layer", lambda p: True), \
                mock.patch.object(os.path, "realpath", lambda p: p), \
                mock.patch.object(os, "stat", lambda p: st):
            return desktop.locate(path, self.mi)

    def test_depth_one(self):
        self.assertEqual(self.at("/srv/mem/alice/notes/a.md", (0, 50)),
                         desktop.Place("/srv/mem", 1, "/srv/mem/alice", "notes/a.md"))
        self.assertEqual(self.at("/srv/mem/alice", (0, 50)).inside, "")
        self.assertIsNone(self.at("/srv/mem", (0, 50)).domain)       # above every domain

    def test_depth_two_and_bind_mounts(self):
        self.assertEqual(self.at("/srv/deep/alice/proj/x", (0, 51)).domain, "/srv/deep/alice/proj")
        p = self.at("/home/alice/mem/proj/x/y", (0, 51))
        self.assertEqual((p.mount, p.domain, p.inside), ("/home/alice/mem", "/home/alice/mem/proj", "x/y"))
        p = self.at("/mnt/bound/z", (0, 51))       # mount root below the domain: not reachable
        self.assertEqual((p.mount, p.domain), ("/mnt/bound", None))

    def test_domains_off_escapes_and_unknown(self):
        self.assertIsNone(self.at("/srv/flat/a/b", (0, 52)).domain)
        self.assertEqual(self.at("/srv/with space/d/f", (0, 53)).domain, "/srv/with space/d")
        self.assertEqual(self.at("/elsewhere", (9, 9)), desktop.Place(None, None, None, None))
        st = mock.Mock(st_dev=1)
        with mock.patch.object(desktop, "on_layer", lambda p: True), \
                mock.patch.object(os, "stat", lambda p: st):
            self.assertEqual(desktop.locate("/x", "/nonexistent/mountinfo"),
                             desktop.Place(None, None, None, None))


class Find(unittest.TestCase):
    def test_kernel_answers_filtered_to_the_folder(self):
        place = desktop.Place("/srv/mem", 1, "/srv/mem/alice", "notes")
        page = Page([Match("notes/a.md", 1), Match("notes/sub/b.md", 2), Match("other/c.md", 3),
                     Match(None, 4), Match("notesX/d.md", 5)], None)
        with mock.patch.object(desktop, "locate", return_value=place), \
                mock.patch.object(os.path, "isdir", return_value=True), \
                mock.patch.object(os.path, "realpath", lambda p: p), \
                mock.patch("moobfs.domain.layer_mounted", return_value=True), \
                mock.patch("moobfs.domain.Domain.find", return_value=page) as find:
            got = desktop.find("/srv/mem/alice/notes", "kind = note")
        self.assertEqual(got.paths, ["/srv/mem/alice/notes/a.md", "/srv/mem/alice/notes/sub/b.md"])
        self.assertEqual((got.backend, got.scope, got.truncated), ("kernel", "/srv/mem/alice", False))
        self.assertEqual(find.call_args[0][0].name, "kind")

    def test_falls_back_to_scan_of_the_folder(self):
        place = desktop.Place("/srv/mem", 1, "/srv/mem/alice", "")
        calls = []

        def fake_find(self, *terms):
            calls.append(self.backend)
            if self.backend == "kernel":
                raise PermissionError(errno.EACCES, "denied")
            return Page([Match("x.md", 7)], None)

        with mock.patch.object(desktop, "locate", return_value=place), \
                mock.patch.object(os.path, "isdir", return_value=True), \
                mock.patch.object(os.path, "realpath", lambda p: p), \
                mock.patch("moobfs.domain.layer_mounted", return_value=True), \
                mock.patch("moobfs.domain.Domain.find", fake_find):
            got = desktop.find("/srv/mem/alice", "kind exists", limit=0)
        self.assertEqual(calls, ["kernel", "scan"])
        self.assertEqual((got.paths, got.backend, got.truncated), ([], "scan", True))

        with mock.patch.object(desktop, "locate", return_value=place), \
                mock.patch.object(os.path, "isdir", return_value=True), \
                mock.patch.object(os.path, "realpath", lambda p: p), \
                mock.patch("moobfs.domain.layer_mounted", return_value=True), \
                mock.patch("moobfs.domain.Domain.find",
                           side_effect=[KernelUnavailable(errno.ENOTTY, "no"), Page([], None)]):
            self.assertEqual(desktop.find("/srv/mem/alice", "a = 1").backend, "scan")

    def test_config_columns(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(desktop.config_columns(d), [])
            os.mkdir(os.path.join(d, "moobfs"))
            with open(os.path.join(d, "moobfs", "file-manager.conf"), "w") as f:
                f.write("# comment\ncolumns = kind, score, Bad, kind, format,due\n")
            self.assertEqual(desktop.config_columns(d), ["kind", "score", "due"])


@unittest.skipUnless(sys.platform.startswith("linux") and hasattr(os, "setxattr"), "Linux only")
class OnLinux(unittest.TestCase):
    """Real xattrs on a directory that is not a layer: the module-absent case."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=os.environ.get("MOOBFS_TEST_DIR"))
        self.f = os.path.join(self.dir, "a.md")
        open(self.f, "w").close()
        try:
            os.setxattr(self.f, "user.probe", b"1")
        except OSError:
            self.skipTest("no user xattrs here")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.dir)

    def test_round_trip_off_layer(self):
        self.assertFalse(desktop.on_layer(self.f))
        self.assertIsNone(desktop.locate(self.f))
        desktop.set_tags(self.f, ["x", "y"])
        desktop.set_comment(self.f, "c")
        desktop.set_attribute(self.f, "kind", "string", "note")
        info = desktop.file_info(self.f)
        self.assertEqual((info.layer, info.tags, info.comment, info.error),
                         (False, ["x", "y"], "c", None))
        self.assertEqual([(a.name, a.text) for a in info.typed], [("kind", "note")])
        self.assertIn("user.probe", [a.name for a in info.plain])

    def test_find_off_layer_scans_the_folder(self):
        desktop.set_attribute(self.f, "kind", "string", "note")
        g = os.path.join(self.dir, "b.md")
        open(g, "w").close()
        desktop.set_attribute(g, "kind", "string", "todo")
        os.chmod(self.dir, 0o755)
        got = desktop.find(self.dir, "kind = note")
        self.assertEqual((got.paths, got.backend), ([self.f], "scan"))


if __name__ == "__main__":
    unittest.main()
