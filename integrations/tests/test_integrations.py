# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless tests of the file-manager adapters (ADR-0058, journal 0357): the Nautilus/Nemo
extension loaded against a stub gi (no GTK, no display, no file manager), called with stub file
objects; the moobfs-fm helper with its text interface. Run from the repository root:

    python3 -m unittest discover -s integrations/tests -v

The xattr calls and the filesystem type are faked, so these run on any system; the real calls
are the core's, tested in python/tests/test_desktop.py and on Linux in the VM test."""
import errno
import importlib.util
import io
import os
import sys
import types
import unittest
from importlib.machinery import SourceFileLoader
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.environ.get("MOOBFS_TEST_INSTALLED"):
    sys.path.insert(0, os.path.join(ROOT, "python", "src"))
sys.path.insert(0, os.path.join(ROOT, "python", "tests"))

from moobfs import _uapi as u, desktop  # noqa: E402
from test_desktop import FakeXattrs  # noqa: E402

EXT = os.path.join(ROOT, "integrations", "nautilus", "moobfs_extension.py")
HELPER = os.path.join(ROOT, "integrations", "helper", "moobfs-fm")


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def stub_gi(host):
    """A gi package with GObject, Gio and the host's namespace, as plain Python classes."""
    gi = types.ModuleType("gi")
    gi.require_version = mock.Mock()
    repo = types.ModuleType("gi.repository")
    gi.repository = repo

    class MenuItem(_Obj):
        def __init__(self, **kw):
            super().__init__(**kw)
            self.handlers, self.submenu = [], None

        def connect(self, sig, cb):
            self.handlers.append((sig, cb))

        def set_submenu(self, m):
            self.submenu = m

        def activate(self):
            for _sig, cb in self.handlers:
                cb(self)

    class Menu:
        def __init__(self):
            self.items = []

        def append_item(self, it):
            self.items.append(it)

    fm = types.ModuleType("gi.repository." + host)
    fm.MenuItem, fm.Menu, fm.Column = MenuItem, Menu, _Obj
    for iface in ("ColumnProvider", "InfoProvider", "MenuProvider"):
        setattr(fm, iface, type(iface, (), {}))
    if host == "Nautilus":
        fm.PropertiesModelProvider = type("PropertiesModelProvider", (), {})
        fm.PropertiesItem, fm.PropertiesModel = _Obj, _Obj
    else:
        fm.PropertyPageProvider = type("PropertyPageProvider", (), {})
    gobject = types.ModuleType("gi.repository.GObject")
    gobject.GObject = type("GObject", (), {})
    gio = types.ModuleType("gi.repository.Gio")

    class ListStore(list):
        @classmethod
        def new(cls, item_type):
            return cls()

    gio.ListStore = ListStore
    gio.launched = []
    gio.Subprocess = types.SimpleNamespace(new=lambda argv, flags: gio.launched.append(argv))
    gio.SubprocessFlags = types.SimpleNamespace(NONE=0)
    repo.GObject, repo.Gio = gobject, gio
    setattr(repo, host, fm)
    return {"gi": gi, "gi.repository": repo, "gi.repository." + host: fm,
            "gi.repository.GObject": gobject, "gi.repository.Gio": gio}


def load_extension(test, host="Nautilus", library=True):
    mods = stub_gi(host)
    if not library:
        mods.update({"moobfs": None, "moobfs.desktop": None})   # import fails
    p = mock.patch.dict(sys.modules, mods)
    p.start()
    test.addCleanup(p.stop)
    with mock.patch.object(os.path, "isdir", return_value=False):   # no installed copy
        spec = importlib.util.spec_from_file_location("moobfs_extension_" + host, EXT)
        ext = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ext)
    return ext, mods["gi.repository.Gio"]


class StubFile:
    """The part of Nautilus.FileInfo / NemoFileInfo the extension uses."""

    def __init__(self, path, scheme="file"):
        self.path, self.scheme, self.attrs = path, scheme, {}

    def get_uri_scheme(self):
        return self.scheme

    def get_location(self):
        return types.SimpleNamespace(get_path=lambda: self.path)

    def add_string_attribute(self, key, value):
        self.attrs[key] = value


FILES = {"/l/dom/a.md": {"user.moob.kind": b"\x01note", "user.moob.score": b"\x02" + bytes(8),
                         "user.xdg.tags": b"red,blue", "user.xdg.comment": b"hi"},
         "/l/dom": {}, "/plain/b.txt": {"user.xdg.tags": b"t1", "user.foo": b"bar"},
         "/plain": {}}


def fake_fs(test, layer_prefix="/l"):
    fake = FakeXattrs({k: dict(v) for k, v in FILES.items()})
    for p in fake.patch():
        p.start()
        test.addCleanup(p.stop)
    p = mock.patch.object(desktop, "fs_type",
                          lambda path: u.FS_MAGIC if path.startswith(layer_prefix) else 0xEF53)
    p.start()
    test.addCleanup(p.stop)
    p = mock.patch.object(os.path, "isdir", lambda path: path in ("/l/dom", "/plain"))
    p.start()
    test.addCleanup(p.stop)
    p = mock.patch.object(desktop, "locate",
                          lambda path, *a: desktop.Place("/l", 1, "/l/dom", "a.md")
                          if path.startswith("/l/") else None)
    p.start()
    test.addCleanup(p.stop)
    return fake


class Nautilus(unittest.TestCase):
    def setUp(self):
        self.ext, self.gio = load_extension(self)
        fake_fs(self)
        os.environ["MOOBFS_FM_HELPER"] = "/opt/moobfs-fm"
        self.addCleanup(os.environ.pop, "MOOBFS_FM_HELPER", None)

    def test_columns_on_layer(self):
        cols = self.ext.MoobfsColumns()
        cols.names = ["kind", "v.x"]
        labels = [c.label for c in cols.get_columns()]
        self.assertEqual(labels, ["User attributes", "Tags", "Comment", "kind", "v.x"])
        f = StubFile("/l/dom/a.md")
        cols.update_file_info(f)
        self.assertEqual(f.attrs["moobfs_summary"], "kind=note, score=0")
        self.assertEqual((f.attrs["moobfs_tags"], f.attrs["moobfs_comment"]), ("red, blue", "hi"))
        self.assertEqual((f.attrs["moobfs_attr_kind"], f.attrs["moobfs_attr_v__x"]), ("note", ""))

    def test_columns_off_layer_and_remote_scheme(self):
        cols = self.ext.MoobfsColumns()
        f = StubFile("/plain/b.txt")
        cols.update_file_info(f)
        self.assertEqual((f.attrs["moobfs_summary"], f.attrs["moobfs_tags"]), ("", "t1"))
        g = StubFile("/l/dom/a.md", scheme="sftp")
        cols.update_file_info(g)
        self.assertEqual(set(g.attrs.values()), {""})

    def test_properties(self):
        prov = self.ext.MoobfsProperties()
        models = prov.get_models([StubFile("/l/dom/a.md")])
        self.assertEqual(models[0].title, "User attributes")
        rows = [(i.name, i.value) for i in models[0].model]
        self.assertEqual(rows[:3], [("MoobFS domain", "/l/dom"), ("kind (string)", "note"),
                                    ("score (int64)", "0")])
        self.assertIn(("Tags", "red, blue"), rows)
        off = prov.get_models([StubFile("/plain/b.txt")])[0]
        self.assertEqual([(i.name, i.value) for i in off.model],
                         [("Tags", "t1"), ("user.foo", "bar")])
        self.assertEqual(prov.get_models([StubFile("/plain/b.txt"), StubFile("/plain")]), [])
        self.assertEqual(prov.get_models([StubFile("/plain")]), [])     # nothing to show

    def entries(self, items):
        return [(i.name.split("::")[1], i) for i in items[0].submenu.items] if items else []

    def test_menu_on_layer(self):
        menu = self.ext.MoobfsMenu()
        names = [k for k, _ in self.entries(menu.get_file_items([StubFile("/l/dom/a.md")]))]
        self.assertEqual(names, ["show", "edit"])
        got = self.entries(menu.get_file_items([StubFile("/l/dom")]))
        self.assertEqual([k for k, _ in got], ["show", "edit", "find"])
        dict(got)["find"].activate()
        self.assertEqual(self.gio.launched, [["/opt/moobfs-fm", "find", "/l/dom"]])
        bg = self.entries(menu.get_background_items(StubFile("/l/dom")))
        self.assertEqual([k for k, _ in bg], ["find"])

    def test_menu_off_layer_has_no_search(self):
        menu = self.ext.MoobfsMenu()
        names = [k for k, _ in self.entries(menu.get_file_items([StubFile("/plain")]))]
        self.assertEqual(names, ["show", "edit"])
        self.assertEqual(menu.get_background_items(StubFile("/plain")), [])
        two = self.entries(menu.get_file_items([StubFile("/plain/b.txt"), StubFile("/plain")]))
        self.assertEqual([k for k, _ in two], ["show"])
        self.assertEqual(menu.get_file_items([StubFile("/x", scheme="smb")]), [])

    def test_errors_never_reach_the_file_manager(self):
        with mock.patch.object(desktop, "file_info", side_effect=RuntimeError("boom")):
            f = StubFile("/l/dom/a.md")
            self.ext.MoobfsColumns().update_file_info(f)
            self.assertEqual(self.ext.MoobfsProperties().get_models([f]), [])
        with mock.patch.object(desktop, "on_layer", side_effect=RuntimeError("boom")):
            self.assertEqual(self.ext.MoobfsMenu().get_file_items([StubFile("/l/dom")]), [])
        self.gio.Subprocess.new = mock.Mock(side_effect=OSError(errno.ENOENT, "no helper"))
        self.assertFalse(self.ext.launch(["/nope"]))


class Nemo(unittest.TestCase):
    def test_same_file_under_nemo(self):
        ext, gio = load_extension(self, host="Nemo")
        fake_fs(self)
        self.assertEqual(ext.HOST, "Nemo")
        self.assertFalse(hasattr(ext, "MoobfsProperties"))
        self.assertTrue(hasattr(ext, "MoobfsPropertyPage"))
        window = object()       # Nemo passes the window first
        items = ext.MoobfsMenu().get_file_items(window, [StubFile("/l/dom")])
        self.assertEqual([i.label for i in items[0].submenu.items][-1], "Find files here where…")
        self.assertEqual(ext.MoobfsMenu().get_background_items(window, StubFile("/plain")), [])


class LibraryMissing(unittest.TestCase):
    def test_loads_and_shows_nothing(self):
        ext, _ = load_extension(self, library=False)
        self.assertIsNone(ext.desktop)
        cols = ext.MoobfsColumns()
        self.assertEqual(len(cols.get_columns()), 3)
        f = StubFile("/l/dom/a.md")
        cols.update_file_info(f)
        self.assertEqual(set(f.attrs.values()), {""})
        self.assertEqual(ext.MoobfsMenu().get_file_items([f]), [])
        self.assertEqual(ext.MoobfsProperties().get_models([f]), [])


def load_helper():
    loader = SourceFileLoader("moobfs_fm_helper", HELPER)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


class Helper(unittest.TestCase):
    def setUp(self):
        self.h = load_helper()
        self.fake = fake_fs(self)

    def run_text(self, argv, answers=""):
        out = io.StringIO()
        ui = self.h.TextUI(io.StringIO(answers), out)
        with mock.patch.object(self.h, "make_ui", return_value=ui), \
                mock.patch("sys.stderr", io.StringIO()):
            rc = self.h.main(argv)
        return rc, out.getvalue()

    def test_show(self):
        rc, out = self.run_text(["show", "/l/dom/a.md", "/plain/b.txt"])
        self.assertEqual(rc, 0)
        self.assertIn("kind (string) = note", out)
        self.assertIn("not on a MoobFS layer", out)
        self.assertIn("user.foo = bar", out)

    def test_edit_tags_anywhere(self):
        rc, _ = self.run_text(["edit", "/plain/b.txt"], "1\nx, y\n")   # 1: Edit tags off a layer
        self.assertEqual(rc, 0)
        self.assertEqual(self.fake.files["/plain/b.txt"]["user.xdg.tags"], b"x,y")

    def test_edit_typed_on_layer(self):
        rc, _ = self.run_text(["edit", "/l/dom/a.md"], "1\nscore\n2\n7\n")  # set, int64
        self.assertEqual(rc, 0)
        self.assertEqual(self.fake.files["/l/dom/a.md"]["user.moob.score"], b"\x02\x07" + bytes(7))
        rc, out = self.run_text(["edit", "/l/dom/a.md"], "1\nscore\n2\nseven\n")
        self.assertEqual(rc, 1)
        self.assertIn("not a whole number", out)
        rc, _ = self.run_text(["edit", "/l/dom/a.md"], "2\n1\n")      # remove the first one
        self.assertNotIn("user.moob.kind", self.fake.files["/l/dom/a.md"])
        self.assertEqual(self.run_text(["edit", "/l/dom/a.md"], "")[0], 3)   # cancelled

    def test_find_only_on_a_layer(self):
        rc, out = self.run_text(["find", "/plain", "kind = note"])
        self.assertEqual(rc, 1)
        self.assertIn("needs a folder on a MoobFS layer", out)
        found = desktop.Found(["/l/dom/a.md"], "kernel", "/l/dom", False)
        with mock.patch.object(desktop, "find", return_value=found) as f:
            rc, out = self.run_text(["find", "/l/dom", "kind = note"])
        self.assertEqual(rc, 0)
        self.assertEqual(f.call_args[0], ("/l/dom", "kind = note"))
        self.assertIn("1 files match 'kind = note' (answered by the kernel)", out)
        self.assertIn("a.md", out)
        with mock.patch.object(desktop, "find", side_effect=ValueError("cannot read 'x'")):
            rc, out = self.run_text(["find", "/l/dom", "x"])
        self.assertEqual((rc, "cannot read" in out), (1, True))

    def test_ui_choice_and_reveal(self):
        with mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "KDE"}), \
                mock.patch("shutil.which", lambda n: "/usr/bin/" + n):
            self.assertIsInstance(self.h.make_ui("auto"), self.h.KDialogUI)
        with mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "GNOME"}), \
                mock.patch("shutil.which", lambda n: "/usr/bin/" + n):
            self.assertIsInstance(self.h.make_ui("auto"), self.h.ZenityUI)
        with mock.patch("shutil.which", lambda n: None):
            self.assertIsInstance(self.h.make_ui("auto"), self.h.TextUI)
            self.assertFalse(self.h.reveal(["/a"]))
        with mock.patch("shutil.which", lambda n: "/usr/bin/gdbus" if n == "gdbus" else None), \
                mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)) as run:
            self.assertTrue(self.h.reveal(["/a b/c'd"]))
        self.assertIn("['file:///a%20b/c%27d']", run.call_args[0][0])
        self.assertEqual(self.h._qt("<b>&x\ny"), "<qt>&lt;b&gt;&amp;x<br>y</qt>")


if __name__ == "__main__":
    unittest.main()
