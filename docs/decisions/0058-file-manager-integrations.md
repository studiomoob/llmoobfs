# ADR-0058 — File-manager integrations: a core in the Python library, thin adapters per file manager

Date: 2026-12-18. Status: **accepted** on 2026-12-22 by the maintainer (journal 0365), after the
implementation entered `main` with pull request 247; proposed on 2026-12-18 (journal 0357). The maintainer decided on 2026-12-18 to
build file-manager plugins, to publish them in the stores later and to use them to reach people;
this ADR records how. User space only: nothing under `layer/`, `include/` (the UAPI) or the
on-disk conventions changes. Estimated effort: M (one to three days) for the core, the adapters,
their tests and the VM test; S (hours) more per store or distribution package when publishing.
Estimates, not labor time.

Numbering: `main` ends at ADR-0055 and other branches of this batch hold 0056 and 0057, so this
proposal takes 0058. The number is confirmed when the batch is integrated.

Follows the client-neutral rule of `AGENTS.md`: a file manager is a client like any other, so
its behavior lives in an adapter and the kernel interface is used as it is. It builds on the
client contract (`docs/client-contract.md` §2 to §4 and §7), `docs/spec-query-v2.md` §2 to §4,
the Python library (ADR-0022, ADR-0023; journal 0341 for `Domain.find`) and the
interoperability findings of journal 0140 and journal 0296. It replaces none of them.

## Context

- People see files through a file manager. A typed attribute (`user.moob.kind`, a `string`;
  `user.moob.score`, an `int64`) is invisible there today: GNOME Files shows no extended
  attributes, and the tools that read them (`getfattr`, KFileMetaData, fselect) show the type
  byte and the little-endian payload (journal 0140: `\x01decision`).
- The layer answers "files of this domain where ..." in the kernel (`QUERY2`, `QUERY2_BATCH`,
  `QUERY3`), with the caller's permission checked on the domain directory (spec §4.2). A file
  manager is a natural place for that question, asked of the folder the user is in.
- Prior art read for this decision (`docs/references.md` §99):
  - **GNOME Files (Nautilus) 43 and later, API 4.0.** Extensions in Python through
    nautilus-python 4 (Debian 13: `nautilus 48.3`, `python3-nautilus 4.0.1`, typelib
    `Nautilus-4.0`). Providers: `ColumnProvider` (`get_columns` returns `Nautilus.Column`s
    declared once), `InfoProvider` (`update_file_info(file)`, `file.add_string_attribute`),
    `MenuProvider` (`get_file_items(files)`, `get_background_items(folder)`, no window argument
    since 4.0) and `PropertiesModelProvider` (`get_models(files)` returns `PropertiesModel`s of
    `PropertiesItem` name/value pairs). Since Nautilus 43 an extension may no longer build GTK
    widgets for Nautilus: `PropertyPageProvider` and `LocationWidgetProvider` are gone, and the
    migration guide says to move dialogs to a separate program or to GTK 4. Extensions are
    Python files in `/usr/share/nautilus-python/extensions` or
    `~/.local/share/nautilus-python/extensions` (any `$XDG_DATA_DIRS` entry).
  - **Nemo** (Cinnamon), nemo-python 6.4: the Nautilus 3 API (`ColumnProvider`, `InfoProvider`,
    `MenuProvider` with a window argument first, and a GTK 3 `PropertyPageProvider`). The same
    Python file serves both when it reads the file list as the last argument.
  - **Caja** (MATE), python3-caja 1.26: the same family; not done here.
  - **Thunar** (Xfce), thunarx-python 0.5.2: `MenuProvider` (`get_file_menu_items`,
    `get_folder_menu_items`), `PropertyPageProvider`, `PreferencesProvider`,
    `RenamerProvider`; **no column or info provider**. Thunar's custom actions (`uca.xml`) run
    a command on the selection without code.
  - **Dolphin** (KDE). Its Information panel and its columns come from Baloo and
    KFileMetaData. KFileMetaData's extractor plugins are chosen by MIME type and return values of
    a fixed enum (`KFileMetaData::Property::Property`); an arbitrary attribute name cannot become
    a property without changing that header. `KFileMetaData::UserMetaData` reads tags, rating,
    comment and the origin attributes, and since 6.2 any `attribute(name)` as a string; journal
    0140 observed `attribute(moob.kind) = \x01decision`, the stored bytes. Service menus
    (`.desktop` files in `/usr/share/kio/servicemenus` or `~/.local/share/kio/servicemenus`,
    executable, with `X-KDE-Submenu`, `X-KDE-Protocols`, `%f`/`%F`) add actions with no code.
    A dynamic menu needs a C++ `KAbstractFileItemActionPlugin`; a folder of query results needs
    a C++ KIO worker (like `baloosearch:/`).
  - **Common extended attributes**: freedesktop.org's page defines `user.xdg.comment` and
    `user.xdg.origin.url`; the comma-separated `user.xdg.tags` and `user.baloo.rating` (0 to 10)
    are KDE's usage, written by KFileMetaData. Recoll and KFileMetaData read them (journals 0140,
    0296).
- Channels: the KDE Store (store.kde.org) has a "Dolphin Service Menus" category that Dolphin's
  "Download New Services" installs from. `extensions.gnome.org` hosts GNOME **Shell** extensions
  only (its about page); there is no store for Nautilus, Nemo or Thunar extensions, which reach
  users through distribution packages or a copy in the user's data directory.

## Decision (proposed)

### 1. Architecture: one core, thin adapters, one helper

- **Core, in the Python library: `moobfs.desktop`.** No toolkit. `file_info(path)` returns what
  a view shows for one file and **never raises**: the typed `user.moob.*` attributes as text, the
  other `user.*` attributes as text (or their size), and the freedesktop tags, comment and
  rating. `locate(path)` finds the layer mount, its `domain_depth` and the domain directory from
  `/proc/self/mountinfo`, bind mounts included. `parse_value`, `set_attribute`,
  `remove_attribute`, `set_tags`, `set_comment` edit. `parse_query` reads "kind = note and score
  >= 3 and title ^= Draft and due exists" (an operator followed by `?` also matches files without
  the attribute) into `Term`s, and `find(directory, text)` answers it.
- **Helper: `moobfs-fm`** (`show`, `edit`, `find`), a separate program with zenity, kdialog or
  a text interface. Every dialog runs in its own process, as the Nautilus migration guide
  advises, so a dialog cannot block or crash a file manager, and Nautilus, Nemo, Dolphin and
  Thunar share one set of dialogs. Search results are listed and the chosen ones revealed through
  `org.freedesktop.FileManager1.ShowItems` (the specification lists Nautilus and Dolphin; Nemo,
  Thunar and Caja are said to serve it too, not checked); when nothing answers, the list is shown
  as text.
- **Adapters**, each a few dozen lines over the core:
  - Nautilus and Nemo: one Python extension (`integrations/nautilus/moobfs_extension.py`) with
    columns, a properties page (Nautilus: a `PropertiesModel`; Nemo: a GTK 3 page) and a
    "MoobFS" submenu that starts the helper.
  - Dolphin: two service menus (`integrations/dolphin/`) that start the helper with kdialog.
  - Thunar: custom actions to merge into `uca.xml` (`integrations/thunar/`).

### 2. What each shows

| | Nautilus | Nemo | Dolphin | Thunar |
| --- | --- | --- | --- | --- |
| Columns: typed summary, tags, comment, configured names | yes | yes | no (Baloo only) | no (no API) |
| Properties: every readable `user.*`, typed and plain | page | page | "Show attributes" | "Show attributes" |
| Edit: typed attribute (on a layer), tags, comment | menu | menu | menu | menu |
| "Find files here where ..." (on a layer only) | menu, background menu | menu, background menu | menu on a folder | action on a folder |

- Columns: "User attributes" (`kind=note, score=3`, raw values left out), "Tags", "Comment",
  and one column per name in `~/.config/moobfs/file-manager.conf` (`columns = kind, score`).
  Columns are declared once at start, so a name must be listed there; the kernel gives names no
  meaning, and the integration ships none.
- Values are shown as the library decodes them: decimal integers, the shortest double that reads
  back, `true`/`false`, times in ISO 8601 UTC with nanoseconds, a raw value by its size. Control
  and format characters (newlines, bidirectional overrides, zero-width characters) are shown as
  `\uXXXX`, so a value cannot disguise itself or another column.
- Editing goes through the layer, which validates again: an untyped value written by another tool
  is refused with `EINVAL` and the helper says so. Typed attributes are offered only on a layer
  (elsewhere nothing would index them); tags and comment are offered everywhere.
- Search: on a domain, `find` asks the domain (`Domain.find`, `QUERY2` or `QUERY2_BATCH`, more
  than four terms through `moobfs.forms`), keeps the answers below the browsed folder and drops
  answers without a path. When the domain cannot be asked by this user (domains off, the domain
  above a bind mount's root, the domain directory not readable, or the module does not serve the
  query), it walks the browsed folder with the kernel's rules (`moobfs.scan`), reading only what
  the user may read. If the user may not read the folder, the search fails with the error.

### 3. Without MoobFS: useful, and never in the way

Requirement from the connections research (journal 0357): the integrations must be useful where
there is no layer and must never error or hang a file manager.

- Off a layer, or with the module not loaded, the columns, the properties page and "Show
  attributes" show the plain `user.*` attributes, and the freedesktop tags, comment and rating;
  tags and comment are editable. The search entry is not offered (`find` refuses with a
  sentence: "Search by attributes needs a folder on a MoobFS layer").
- Whether a file is on a layer is one `statfs` per device (`f_type 0x4d4f4f42`), cached;
  `/proc/self/mountinfo` is read only for search and the properties page, and its absence (a
  sandbox) only disables search.
- Remote and FUSE filesystems (NFS, SMB, CIFS, FUSE, Ceph, 9p, AFS, Coda, NCP) are not read for
  a view, so a slow server cannot stall a list; non-`file://` locations are skipped.
- Every provider method catches every exception and returns empty; the extension loads and shows
  empty columns when the library is missing. A failure shows as fewer attributes or a reason on
  the properties page, never as a dialog or a traceback in the file manager.

### 4. Security

- Everything runs as the user who runs the file manager: `getxattr`/`setxattr` and the query
  ioctls with that user's credentials. No setuid helper, no polkit action, no D-Bus service of
  its own, no daemon, no cache shared between users.
- Never show what the kernel would refuse: the integration shows only what `getxattr` returned to
  this process and what the query returned to it. The kernel checks search and read on the domain
  directory and answers only from files every process that may enter the domain can read (spec
  §3, §4.2); the walk reads as the user. A file whose attributes cannot be read shows nothing.
- What it does reveal is what the kernel already reveals to that user (client contract §3,
  "Sandboxed agents"): a query on a domain the user may open names the domain's matching files,
  including folders other than the browsed one. The integration narrows the list to the browsed
  folder for presentation; it is not a boundary.
- The helper takes paths and query text as arguments and never passes them through a shell;
  values are drawn as plain text (zenity `--no-markup`, kdialog text escaped as HTML).

### 5. Packaging

- The Python library is not in any Debian package today (`moobfs-tools` holds the C tools). The
  proposal: three new binary packages from the same source, built by `scripts/build-debs.sh` and
  tested by `make package-test` before any upload:
  - `python3-moobfs`: the library (`/usr/lib/python3/dist-packages/moobfs`);
  - `moobfs-file-manager`: `moobfs-fm`, the Thunar actions; `Depends: python3-moobfs,
    zenity | kdialog`;
  - `nautilus-moobfs` (`Depends: python3-nautilus`, `Enhances: nautilus`), `nemo-moobfs`
    (`Depends: nemo-python`) and `dolphin-moobfs` (`Enhances: dolphin`), each one file, so a
    user installs only the file manager's part, as Debian ships `nautilus-nextcloud` and its
    siblings. A single package with all files is the alternative; it was not taken because its
    Depends would pull every file manager's Python bindings.
- Until then, `make fm-install` (PREFIX, DESTDIR; refuses to replace an existing file without
  `FORCE=1`) puts a copy of the library in `$PREFIX/share/moobfs/python`, where the adapters look
  when `import moobfs` fails.

### 6. Publication channels

- **KDE Store**, category "Dolphin Service Menus": the two `.desktop` files and a short README;
  Dolphin's "Download New Services" installs them into the user's
  `~/.local/share/kio/servicemenus` and marks them executable. They need `moobfs-fm` and the
  library on the host, which the store cannot install: the store page says so and links the apt
  repository.
- **GNOME**: no store exists for Nautilus extensions (`extensions.gnome.org` is for GNOME Shell
  extensions). Channels: the project's apt repository (ADR-0041, ADR-0055), then Debian and
  other distributions' packages; the extension can also be copied into
  `~/.local/share/nautilus-python/extensions`.
- **Nemo**: the same as GNOME; Cinnamon's Spices site lists Nemo *actions*, which could carry the
  helper's actions later.
- **Thunar**: documentation only (the actions are merged into the user's `uca.xml`).
- Nothing is published by this ADR; each channel is a later step for the maintainer.

### 7. Languages

Python for the core, the helper and the Nautilus/Nemo extension (the bindings are Python and the
library is Python). Service menus and Thunar actions are data files. A C++/Qt KFileMetaData
plugin is **not** needed and would not help: KFileMetaData cannot carry arbitrary names (§Context).
C++ would be needed only for a Dolphin results folder (a KIO worker) or a dynamic Dolphin menu;
both are left for later (alternatives 3 and 4).

### 8. Upstream: Dolphin and the XDG attributes

KDE bug 473808 asks Dolphin to show more `user.xdg.*` attributes. The service menus here are
MoobFS-specific packaging around a generic helper; the part useful without MoobFS is "show and
edit `user.xdg.tags`, `user.xdg.comment` and the other `user.*` attributes", which `moobfs-fm show`
and `edit` already do off a layer. An upstream contribution would rather be C++ in
baloo-widgets (the Information panel's `FileMetaDataProvider`) or `KFileMetaData::UserMetaData`
listing the attributes it does not name, which this work can inform (the display and sanitizing
rules of §2) but not supply. Nothing is opened upstream by this ADR.

## Alternatives considered

1. **GTK 4 dialogs inside Nautilus.** Allowed since 4.0 if the extension uses GTK 4, but a bug or
   a slow query would freeze or crash the file manager, and Dolphin and Thunar could not share
   them. Not taken: a helper process.
2. **A KFileMetaData extractor plugin for Dolphin.** Not possible for arbitrary names (fixed
   property enum); it would also run per MIME type on every file Baloo indexes. Not taken.
3. **A KIO worker `moobfs:/` showing query results as a folder in Dolphin.** The best Dolphin
   experience for search, at the cost of C++, KF6 build dependencies and a worker process per
   query. Left for later, once the service menus have users.
4. **A `KAbstractFileItemActionPlugin`** to show the MoobFS menu only on a layer. C++ for a menu
   that the helper already answers with a sentence off a layer. Left for later.
5. **A virtual "saved search" folder of links** for Nautilus results. Links would outlive their
   targets' permissions and clutter the user's tree. Not taken.
6. **A new kernel interface** (for example a query on any directory, ADR-0054). Not needed for
   this ADR: the walk covers the cases where the domain cannot be asked, and ADR-0054 is the place
   for that feature.

## Consequences

- One code path (`moobfs.desktop`) decides what every file manager shows; its tests run headless
  (`make fm-test`), and `make fm-vm-test` loads the extension under the real Nautilus 4.0 and Nemo
  3.0 typelibs against a mounted layer.
- A new public surface: the integrations themselves and their install target
  (`docs/public-surfaces.md`). Store pages, when published, become surfaces too.
- The adapters must follow API changes of four file managers; the last break of the Nautilus API
  was 4.0 (Nautilus 43), which the extension targets.

## Findings about the kernel interface

None that blocks this work. Two limits are recorded for later, not changed here:

- A query runs on a domain directory only, so a user who may read a subfolder but not its domain
  directory gets the walk, not the index (the case ADR-0054 designs).
- Results whose path the kernel did not keep (`MOOB_RES_PATH_UNKNOWN`, longer than 256 bytes) have
  no name to show and are dropped from the file manager's list.

## Amendment, 2026-12-19: the library and the integrations as Debian packages (journal 0357)

The maintainer decided on 2026-12-19 to ship the Python library and the integrations as Debian
packages, so that the plugins install with `apt install`. This replaces the packaging proposal of
§5 (kept above); the rest of the ADR is unchanged. Estimated effort: S (hours) for the packaging
and its test; S more at the first release that publishes them. Estimates, not labor time.

- **Five binary packages from the same source package** (`moobfs`), built by
  `scripts/build-debs.sh` with the other two and at the same version:

  | Package | Contents | Relations |
  |---|---|---|
  | `python3-moobfs` | `/usr/lib/python3/dist-packages/moobfs/*.py`, a `moobfs-0.1.0.dist-info` with `METADATA` and `INSTALLER` (no `RECORD`, so pip sees it and will not remove it) | `Depends: ${python3:Depends}` (the standard library only); `Suggests: moobfs-dkms, moobfs-tools` |
  | `moobfs-file-manager` | `/usr/bin/moobfs-fm`; the Thunar actions in `/usr/share/moobfs/thunar/uca-moobfs.xml` | `Depends: python3-moobfs (= same version)`; `Recommends: zenity \| kdialog`; `Suggests` the three below and `thunar`; `Enhances: thunar` |
  | `nautilus-moobfs` | `/usr/share/nautilus-python/extensions/moobfs_extension.py` | `Depends: moobfs-file-manager (=)`; `Recommends: python3-nautilus`; `Enhances: nautilus` |
  | `nemo-moobfs` | `/usr/share/nemo-python/extensions/moobfs_extension.py` | `Depends: moobfs-file-manager (=)`; `Recommends: nemo-python`; `Enhances: nemo` |
  | `dolphin-moobfs` | `/usr/share/kio/servicemenus/moobfs-{attributes,find}.desktop`, mode 0755 | `Depends: moobfs-file-manager (=)`; `Recommends: kdialog`; `Enhances: dolphin` |

- **Split per file manager**, as §5 proposed and as Debian ships `nautilus-nextcloud`,
  `nemo-nextcloud` and `dolphin-nextcloud` from one source: each binding is recommended only by
  the package of its own file manager. One package recommending `python3-nautilus`,
  `nemo-python` and `kdialog` would put the other desktops' libraries on every host, since apt
  installs Recommends by default (in a bare Debian 13 container `apt-get install -s` counts 158
  packages for `nemo-python`, its GTK 3 and Nemo extension libraries, and 475 for `kdialog`, its
  Qt 6 and KF6 libraries; none of the three bindings pulls the file manager itself); with
  Suggests instead, `apt install` on GNOME would put an
  extension in place that never loads until the user finds `python3-nautilus`. Thunar needs no
  binding (its custom actions are native), so its file stays in `moobfs-file-manager`.
- **Recommends, not Depends, on the bindings and dialogs.** Each is installed by default, which
  is what a user of that file manager needs, but none is required for the package to be
  correct: without the binding the extension file is inert and the file manager runs as before;
  without zenity or kdialog `moobfs-fm` falls back to its text interface (§1), which a terminal
  can still use; `--no-install-recommends` (servers, the test's minimal images) stays possible.
  `zenity | kdialog` takes either dialog program; `dolphin-moobfs` recommends `kdialog` because
  its service menus call `moobfs-fm --ui kdialog`.
- **The Nemo directory issue is gone for the package**: `nemo-moobfs` installs into
  `/usr/share/nemo-python/extensions`, the system directory nemo-python 6.4 reads.
  `make fm-install` stays for builds from the tree and now refuses to run while
  `moobfs-file-manager` is installed (without `FORCE=1`), because Nautilus reads
  `/usr/local/share` and `/usr/share` alike and would show every column and menu twice.
- **Plain install, not pybuild.** The library has no compiled part, no console script and no
  dependency outside the standard library, so `debian/rules` installs the files and
  `dh_python3` (`dh-sequence-python3`, `Build-Depends: python3:any`) computes the interpreter
  dependency, rewrites `moobfs-fm`'s `#!/usr/bin/env python3` to `#! /usr/bin/python3` and
  byte-compiles at install time, so no `.pyc` is shipped and the build stays reproducible. The
  `moobfs.mcp` and `moobfs.langgraph` modules ship too; they need the `mcp` and `langgraph`
  distributions, which Debian does not package; without them their import fails with
  `ImportError` and the rest of the library is unaffected.
- **Reproducible**: two builds with different paths, umask and time zone give identical bytes
  for all seven packages (journal 0357); `make repro-test` compares every package
  `build-debs.sh` makes, so it covers the new ones.
- **Tested** by `make package-test` (`vm/package-test/guest.sh`, `fm_smoke`): the five packages
  are installed, upgraded, rolled back and purged with the other two; apt installed each
  Recommends; `moobfs-fm` showed and found through the kernel and refused another user's
  domain; the extension loaded under the distribution's Nautilus 4.0 typelib with the packaged
  library. The full integration test stays `make fm-vm-test`.
- **Publication is a release step, not done here.** `site/apt/expected` and the index are not
  changed. At the next release `scripts/apt-debs.sh` builds the tag twice, and each build now
  prints seven `MOOBFS_APT_DEB` lines; the seven hashes go into `site/apt/expected` and the
  index (ADR-0055 §2). `apt-debs.sh` installs `dh-python` only for a tag whose `control` uses
  `dh-sequence-python3`, so the versions already published are rebuilt at deploy with the
  toolchain they were built with and keep their hashes.
