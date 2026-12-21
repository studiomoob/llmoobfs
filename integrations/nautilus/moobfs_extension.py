# SPDX-License-Identifier: LGPL-2.1-or-later
"""MoobFS in GNOME Files (Nautilus 43 and later, extension API 4.0) and in Nemo (API 3.0)
(ADR-0058, journal 0357). The same file serves both: install it in
/usr/share/nautilus-python/extensions or /usr/share/nemo-python/extensions, or the per-user
~/.local/share/... directories, and restart the file manager.

- Columns (list view): "User attributes", a one-line summary of a file's typed user.moob.*
  attributes, "Tags" and "Comment" (freedesktop user.xdg.tags and user.xdg.comment), and one
  column per name listed in ~/.config/moobfs/file-manager.conf ("columns = kind, score").
- Properties (Nautilus): a "User attributes" page with every attribute the user may read.
- Menu: "Show attributes", "Edit attributes...", and on a folder of a MoobFS layer "Find files
  here where...". These start the moobfs-fm helper in its own process.

Every read is getxattr as the user running the file manager; the search is the kernel's QUERY
with that user's permissions. Nothing here needs or asks for privilege. Off a layer, or with
the module not loaded, the columns and the page still show the plain user.* attributes and the
search entry is not offered. Remote and FUSE folders are not read, so a slow server cannot
hang a view. Any error is caught: the file manager sees fewer attributes, never an exception.
"""
import os
import shutil
import sys

import gi

def _import_desktop():
    """moobfs.desktop from the Python path, else from the copy make fm-install puts in
    $(PREFIX)/share/moobfs/python; None when neither has it."""
    for extra in (None, "/usr/share/moobfs/python", "/usr/local/share/moobfs/python"):
        if extra is not None:
            if not os.path.isdir(extra) or extra in sys.path:
                continue
            sys.path.append(extra)
        try:
            from moobfs import desktop as mod
            return mod
        except ImportError:
            continue
    return None


desktop = _import_desktop()      # None: the library is missing; the extension shows nothing


def _host():
    """The file manager that loaded this file: its loader imported its namespace first."""
    for name in ("Nautilus", "Nemo"):
        if f"gi.repository.{name}" in sys.modules:
            return name
    for name, version in (("Nautilus", "4.0"), ("Nemo", "3.0")):
        try:
            gi.require_version(name, version)
            __import__("gi.repository." + name)
            return name
        except (ValueError, ImportError):
            continue
    raise ImportError("neither Nautilus nor Nemo is available")


HOST = _host()
FM = getattr(__import__("gi.repository", fromlist=[HOST]), HOST)
from gi.repository import GObject, Gio  # noqa: E402

if os.environ.get("MOOBFS_FM_DEBUG"):
    print(f"moobfs_extension: loaded in {HOST}, library "
          f"{'found' if desktop is not None else 'missing'}", file=sys.stderr, flush=True)

PREFIX = "MoobFS::"
SUMMARY, TAGS, COMMENT = "moobfs_summary", "moobfs_tags", "moobfs_comment"


def _attr_key(name):
    return "moobfs_attr_" + name.replace(".", "__")


def helper():
    """argv[0] of moobfs-fm: $MOOBFS_FM_HELPER, else PATH, else the packaged location."""
    env = os.environ.get("MOOBFS_FM_HELPER")
    if env:
        return env
    return shutil.which("moobfs-fm") or "/usr/libexec/moobfs/moobfs-fm"


def launch(argv):
    """Start argv in its own process; GLib reaps it. Never raises into the file manager."""
    try:
        Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE)
        return True
    except Exception:  # noqa: BLE001  (a missing helper must not break a menu)
        return False


def local_path(f):
    """The local path of a file-manager file object, or None (not file://, or no path)."""
    try:
        if f.get_uri_scheme() != "file":
            return None
        return f.get_location().get_path()
    except Exception:  # noqa: BLE001
        return None


def column_values(path, names):
    """{attribute key: text} for the columns of one file."""
    out = {SUMMARY: "", TAGS: "", COMMENT: ""}
    out.update({_attr_key(n): "" for n in names})
    if desktop is None or path is None:
        return out
    info = desktop.file_info(path)
    out[SUMMARY] = desktop.summary(info.typed)
    out[TAGS] = ", ".join(info.tags)
    out[COMMENT] = info.comment or ""
    by = {a.name: a.text for a in info.typed}
    for n in names:
        out[_attr_key(n)] = by.get(n, "")
    return out


def property_rows(path):
    """[(name, value)] for the properties page; [] when there is nothing to show."""
    if desktop is None or path is None:
        return []
    info = desktop.file_info(path)
    if info.error:
        return [("User attributes", info.error)]
    rows = []
    if info.layer:
        place = desktop.locate(path)
        if place is not None and place.domain is not None:
            rows.append(("MoobFS domain", place.domain))
    rows += [(f"{a.name} ({a.type})", a.text) for a in info.typed]
    if info.tags:
        rows.append(("Tags", ", ".join(info.tags)))
    if info.comment is not None:
        rows.append(("Comment", info.comment))
    if info.rating is not None:
        rows.append(("Rating", f"{info.rating}/10"))
    skip = (desktop.XDG_TAGS, desktop.XDG_COMMENT, desktop.BALOO_RATING)
    rows += [(a.name, a.text) for a in info.plain if a.name not in skip]
    if rows and info.layer and not info.typed:
        rows.append(("Typed attributes", "none"))
    return rows


def menu_entries(paths, background=False):
    """[(key, label, argv)] of the menu for the selected paths (or the open folder)."""
    if desktop is None or not paths or any(p is None for p in paths):
        return []
    h = helper()
    out = []
    if not background:
        out.append(("show", "Show attributes", [h, "show", *paths]))
        if len(paths) == 1:
            out.append(("edit", "Edit attributes…", [h, "edit", paths[0]]))
    if len(paths) == 1 and os.path.isdir(paths[0]) and desktop.on_layer(paths[0]):
        out.append(("find", "Find files here where…", [h, "find", paths[0]]))
    return out


def _menu(entries):
    if not entries:
        return []
    top = FM.MenuItem(name=PREFIX + "menu", label="MoobFS", tip="Typed attributes", icon="")
    sub = FM.Menu()
    top.set_submenu(sub)
    for key, label, argv in entries:
        item = FM.MenuItem(name=PREFIX + key, label=label, tip="", icon="")
        item.connect("activate", lambda _item, a=argv: launch(a))
        sub.append_item(item)
    return [top]


class MoobfsColumns(GObject.GObject, FM.ColumnProvider, FM.InfoProvider):
    def __init__(self):
        super().__init__()
        self.names = desktop.config_columns() if desktop else []

    def get_columns(self, *args):
        cols = [FM.Column(name=PREFIX + "summary", attribute=SUMMARY, label="User attributes",
                          description="Typed user.moob.* attributes (MoobFS)"),
                FM.Column(name=PREFIX + "tags", attribute=TAGS, label="Tags",
                          description="Freedesktop user.xdg.tags"),
                FM.Column(name=PREFIX + "comment", attribute=COMMENT, label="Comment",
                          description="Freedesktop user.xdg.comment")]
        cols += [FM.Column(name=PREFIX + "attr_" + n, attribute=_attr_key(n), label=n,
                           description=f"user.moob.{n}") for n in self.names]
        return cols

    def update_file_info(self, f):
        try:
            for key, text in column_values(local_path(f), self.names).items():
                f.add_string_attribute(key, text)
        except Exception:  # noqa: BLE001
            pass


class MoobfsMenu(GObject.GObject, FM.MenuProvider):
    def get_file_items(self, *args):
        try:
            return _menu(menu_entries([local_path(f) for f in args[-1]]))
        except Exception:  # noqa: BLE001
            return []

    def get_background_items(self, *args):
        try:
            return _menu(menu_entries([local_path(args[-1])], background=True))
        except Exception:  # noqa: BLE001
            return []


if hasattr(FM, "PropertiesModelProvider"):          # Nautilus 43 and later
    class MoobfsProperties(GObject.GObject, FM.PropertiesModelProvider):
        def get_models(self, files):
            try:
                if len(files) != 1:
                    return []
                rows = property_rows(local_path(files[0]))
                if not rows:
                    return []
                store = Gio.ListStore.new(item_type=FM.PropertiesItem)
                for name, value in rows:
                    store.append(FM.PropertiesItem(name=name, value=value))
                return [FM.PropertiesModel(title="User attributes", model=store)]
            except Exception:  # noqa: BLE001
                return []

elif hasattr(FM, "PropertyPageProvider"):           # Nemo: a GTK 3 page
    class MoobfsPropertyPage(GObject.GObject, FM.PropertyPageProvider):
        def get_property_pages(self, files):
            try:
                if len(files) != 1:
                    return []
                rows = property_rows(local_path(files[0]))
                if not rows:
                    return []
                gi.require_version("Gtk", "3.0")
                from gi.repository import Gtk
                grid = Gtk.Grid(column_spacing=12, row_spacing=4, margin=12)
                for i, (name, value) in enumerate(rows):
                    k = Gtk.Label(label=name, xalign=0, selectable=True)
                    v = Gtk.Label(label=value, xalign=0, selectable=True, wrap=True)
                    grid.attach(k, 0, i, 1, 1)
                    grid.attach(v, 1, i, 1, 1)
                grid.show_all()
                return [FM.PropertyPage(name=PREFIX + "page",
                                        label=Gtk.Label(label="User attributes"), page=grid)]
            except Exception:  # noqa: BLE001
                return []
