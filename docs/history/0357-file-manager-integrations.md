# 0357 — File-manager integrations: Nautilus, Nemo, Dolphin and Thunar over one core (ADR-0058, proposed)

Started: 2026-12-18, 15:48 Brasília time. Ended: 2026-12-18, 17:51 Brasília time (handed back with the second VM run still queued) (read from `date`). Status:
**implemented locally on branch `claudiofp/b57-fm`, not pushed, nothing published; ADR-0058
proposed.** Written by Claude Code (an AI assistant, a subagent of the session) for the
maintainer. Effort recorded: calendar time. Estimated effort: M (ADR-0058).

## Goal

The maintainer decided on 2026-12-18 to build file-manager plugins so that people see and use
the typed attributes from the desktop, to publish them in the stores later, and to use them to
reach existing communities. This journal designs them (ADR-0058) and implements them locally.
User space only: nothing under `layer/`, `include/` or the on-disk conventions changed.

## Decisions

- **One core in the Python library, thin adapters, one helper** (ADR-0058 §1):
  `moobfs.desktop` (no toolkit), the `moobfs-fm` helper (zenity, kdialog or text) for every
  dialog in a process of its own, and per file manager a few dozen lines: one Python extension
  for Nautilus 43+ (API 4.0) and Nemo (API 3.0), two Dolphin service menus, Thunar custom
  actions. Justification: Nautilus 43 no longer lets an extension build widgets for it and its
  migration guide points to a separate program; Dolphin and Thunar then share the same dialogs.
- **Dolphin: service menus, not a KFileMetaData plugin.** KFileMetaData's properties are a fixed
  enum chosen per MIME type, so an arbitrary `user.moob.<name>` cannot become a property; a
  service menu needs no code and has a KDE Store category. A KIO worker for a results folder and a
  dynamic-menu plugin are left for later (C++).
- **Thunar and Nemo came almost free**: Nemo runs the same extension file (the file list is the
  last argument; a GTK 3 property page instead of a properties model); Thunar has no column API,
  so it gets the helper as custom actions.
- **Useful without MoobFS, never in the way** (requirement from the connections research,
  received during this work): off a layer or with the module unloaded, the columns, the
  properties page and "Show attributes" show the plain `user.*` attributes and KDE's
  `user.xdg.tags`, `user.xdg.comment`, `user.baloo.rating`, and tags and comment are editable;
  the search entry appears only on a layer. `file_info` never raises; every provider method
  catches everything; remote and FUSE filesystems are not read for a view.
- **Security**: everything as the user; no privilege, no service of its own; only what
  `getxattr` and the query returned to that user is shown; values drawn as plain text with
  control and bidirectional characters escaped.
- **Packaging proposed, not done**: `python3-moobfs`, `moobfs-file-manager` and one small package
  per file manager; until then `make fm-install` (refuses to overwrite without `FORCE=1`).
- Alternatives and the upstream question (KDE bug 473808) are in ADR-0058.

## Changes

- `python/src/moobfs/desktop.py`: the core (`file_info`, `locate`, `find`, `parse_query`,
  `parse_value`, `set_attribute`, `remove_attribute`, `set_tags`, `set_comment`,
  `config_columns`, `format_value`, `sanitize`).
- `integrations/nautilus/moobfs_extension.py`, `integrations/dolphin/*.desktop`,
  `integrations/thunar/uca-moobfs.xml`, `integrations/helper/moobfs-fm`.
- Tests: `python/tests/test_desktop.py`, `integrations/tests/test_integrations.py`;
  `vm/fm-test/guest.sh`, `checks.py`, `screens.sh`; `MOOB_TEST=fm` in `vm/install-test/`, and
  `MOOB_SMP`/`MOOB_MEM` to size the guest on a shared host (default unchanged, 4 and 4096).
- `scripts/fm-install.sh`; Makefile targets `fm-test`, `fm-install`, `fm-uninstall`,
  `fm-vm-test`.
- Documentation: ADR-0058; `docs/tools.md` "moobfs-fm and the file-manager integrations";
  `docs/testing.md` (two rows); `python/README.md`; `docs/public-surfaces.md` (the integrations,
  and the store pages once published); `docs/references.md` §TBD-fm; `CHANGELOG.md`.

## Evidence

- `make fm-test` on macOS (Python 3.15): 20 core tests (2 Linux-only skipped) and 13 adapter
  tests pass. In a `debian:trixie` container on the test host: the same plus the Linux-only
  cases (real xattrs, the walk off a layer) pass; the full `python/tests` (103 tests) pass.
- `make lint`, `sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`), `git diff --check`:
  clean.
- Container with Debian 13's `nautilus 48.3-2`, `python3-nautilus 4.0.1-2`, `nemo 6.4.5-1`,
  `nemo-python 6.4.0-1`, `dolphin 25.04.3`, `kdialog 25.04.0`, `zenity 4.1.90` (no module, so
  the module-absent case): `make fm-install`, then `vm/fm-test/checks.py --module-absent`
  passed (`FM_CHECKS_PASS (module absent)`: plain tags, comment and rating shown and edited, no
  search, the extension loaded under the real `Nautilus 4.0` typelib with no search entry).
  Under Xvfb, Nautilus logged `moobfs_extension: loaded in Nautilus, library found`; its list
  view showed the "User attributes", "Tags" and "Comment" columns filled, its context menu the
  "MoobFS" entry, and its properties window the "User attributes" page with each typed value;
  Dolphin's context menu showed the "MoobFS" submenu from the service menu ("Edit
  attributes...", "Show attributes"); the zenity and kdialog dialogs rendered. The statfs magic
  numbers of `REMOTE_TYPES` were checked against `/usr/include/linux/magic.h` there.
- VM run 1 (`make fm-vm-test`, Debian 13, kernel 6.12.113, 2 vCPUs, 4 GB, KVM): packages
  installed, `make fm-install` and its refusal to overwrite passed (`FM_INSTALL_REFUSES_OVERWRITE`),
  then `MOOBFS_FM_FAIL: seeding bob`: the seed script was in the tester's private home, unreadable
  by the second user. Error of the test, fixed (the script now lives in `/srv`). VM run 2, with
  the fix, was queued behind other runs on the host lock when this journal was written; its
  result is not recorded here.
- Error found and fixed during the work: the first screenshots were blank because the session
  bus was started outside Xvfb, so the Nautilus that D-Bus activated for `FileManager1` had no
  display; `screens.sh` now starts Xvfb first and passes the display to the bus.

## Findings about the kernel interface

None blocks the work; nothing in the kernel was changed. Recorded in ADR-0058: a query runs on a
domain directory only, so a user who may read a subfolder but not its domain gets the walk (the
case of ADR-0054); results without a kept path are dropped from the list. Also found: the Python
library is in no Debian package (`moobfs-tools` holds only the C tools), so the integrations need
either `make fm-install` or the packages ADR-0058 proposes.

## Limitations

- **Not yet run on a mounted layer**: the kernel-backed checks of `checks.py` (search through
  `QUERY2`, bob's domain refused, edits seen by the next query, the extension under the Nemo
  typelib, the cost of 2 000 files) wait for VM run 2. Only the module-absent case and the
  adapters ran against the real file managers.
- No person clicked anything: no compositor, no GNOME, Cinnamon, KDE or Xfce session; xdotool
  coordinates were used for the screenshots. Thunar's custom actions were not run at all; Nemo's
  GTK 3 property page was not shown in a running Nemo.
- Dolphin's "Find files here where..." on the folder background, and the reveal through
  `FileManager1.ShowItems` in each file manager, were not exercised.
- Not packaged; not published; screenshots kept outside the repository.

## Next steps

- The maintainer reviews ADR-0058 (accept, amend or reject), then the packaging of §5 as its own
  step with `make package-test`.
- Publishing, by the maintainer, after acceptance: see "What the maintainer does to publish".
- A person runs the integrations in a real GNOME, Cinnamon, KDE and Xfce session and reports
  (the VM test has no compositor and no person clicking).

## What the maintainer does to publish

Nothing below has been done.

- **KDE Store** (account on store.kde.org, the KDE Identity login): after ADR-0058 is accepted
  and `moobfs-fm` is installable from the apt repository, create a product in the category
  "Dolphin Service Menus" (<https://store.kde.org/browse/cat/102/>), upload an archive with the
  two `.desktop` files and a README that says the helper and library come from the apt repository,
  with the screenshots; check that Dolphin's "Download New Services" installs it executable.
- **apt repository (ADR-0041, ADR-0055)**: first the packages of ADR-0058 §5 in
  `scripts/build-debs.sh`, tested by `make package-test`; then publish as for `moobfs-tools`.
- **GNOME and Nemo**: no store; announce with the apt instructions and the per-user copy into
  `~/.local/share/nautilus-python/extensions`. Debian packaging later needs a sponsor.
- **Thunar**: documentation only.
