# 0357 — File-manager integrations: Nautilus, Nemo, Dolphin and Thunar over one core (ADR-0058, proposed)

Started: 2026-12-18, 15:48 Brasília time. Ended: 2026-12-18, 17:51 Brasília time (handed back with the second VM run still queued) (read from `date`). Status:
**implemented locally on branch `claudiofp/b57-fm`, not pushed, nothing published; ADR-0058
proposed.** Written by Claude Code (an AI assistant, a subagent of the session) for the
maintainer. Effort recorded: calendar time. Estimated effort: M (ADR-0058).

*Note, 2026-12-21 (journal 0364):* merged in PR #247 (`dbf61eb1`, 2026-12-21 at 12:35 Brasília
time), with the packages of the ADR-0058 amendment. Status, which read "implemented locally on
branch `claudiofp/b57-fm`, not pushed, nothing published; ADR-0058 proposed": **merged; nothing
published** (no store page, the packages not in the apt repository); ADR-0058's status line is
unchanged by this note.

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
  and the store pages once published); `docs/references.md` §99; `CHANGELOG.md`.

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

*Note, 2026-12-18, 19:45 Brasília time: VM run 2 and the Nemo finding.* Run 2 (`make
fm-vm-test` with the seed fix; Debian 13, kernel 6.12.113, 2 vCPUs, 4 GB, KVM) ended with
`MOOBFS_FM_FAIL: checks.py` at 19:34. Every layer check before the failure printed `FM_OK`:
`locate` (`domain='/srv/mem/alice'`), `file_info` on the layer, bob's file showing nothing to
alice, find through the kernel (equality, range, prefix, five terms, `missing_ok`, below the
domain), find in bob's domain refused to alice, edits through the layer (the set seen by the next
query; an untyped value refused with `EINVAL`), the helper, and the extension under the real
`Nautilus 4.0` typelib. It failed at the Nemo probe: the probe process aborted with
`free(): double free detected in tcache 2`.

- **Cause, upstream.** Reproduced in a Debian 13 container without any MoobFS code:
  `import gi; gi.require_version('Nemo', '3.0'); from gi.repository import Nemo;
  c = Nemo.Column(name='a::b', attribute='x', label='L', description='D')` aborts the same way at
  exit (`Nemo.MenuItem` does not; `os._exit` before teardown does not). Nemo 6.4.5's
  `nemo_column_finalize()` calls `g_free (column->details)` on instance-private memory; the
  `master` branch no longer has that line (`docs/references.md` §99). Nemo itself keeps its
  columns, and a real Nemo 6.4.5 under Xvfb listed a folder with the extension's columns without
  the abort in its log.
- **What changed.** The probe of `checks.py` leaves with `os._exit(0)` after printing its result,
  so it does not finalize the columns; the Nemo checks (columns, values, GTK 3 property page, menu,
  launch) stay in the pass criterion. Nothing in the extension changed for it.
- **Second finding, ours.** The real Nemo did not load the extension from
  `/usr/local/share/nemo-python/extensions`: nemo-python 6.4.0 reads only
  `/usr/share/nemo-python/extensions` and the user's `~/.local/share/nemo-python/extensions`, not
  `$XDG_DATA_DIRS` (Nautilus does). `scripts/fm-install.sh` now says so when `PREFIX` is not
  `/usr`, `docs/tools.md` documents it, and `screens.sh` copies the file into the tester's
  directory before starting Nemo. In the container Nemo then logged `moobfs_extension: loaded in
  Nemo, library found` and showed the columns filled (`nemo-list.png`).
- **Run 3**, with both changes, was launched under `flock ~/hostvm.lock` (log `~/b57fm/vm3.log` on
  the test host) and had not ended when this note was written; its result is not recorded here.
  The on-layer screenshots come from that run (`build/fm-test/screens/`). The screenshots kept so
  far are from the container, off a layer (`MoobFS-local/fm-screens/container-no-layer/`,
  outside the repository), now including Nemo's list view.

## Note of 2026-12-19, about 07:15 Brasília time: VM runs 3 and 4

- **Run 3** (started 2026-12-18 19:44, ended 20:29 Brasília time, under `flock ~/hostvm.lock`,
  2 vCPUs, 4 GB, KVM) printed `FM_OK` for every check on the layer: locate, `file_info`, the
  second user's file hidden, find through the kernel, the second user's domain refused, edit
  through the layer, the helper, the extension under the real `Nautilus 4.0` and `Nemo 3.0`
  typelibs, the cost of the columns (2,000 files in 87 ms) and the plain directory. A real Nemo
  under Xvfb listed the folder with the extension's columns (`NEMO_ALIVE`), and 15 screenshots
  were taken on the layer. It then failed in the module-absent phase:
  `AssertionError: plain: Info(... tags=['home', 'tagged'] ...)`, `MOOBFS_FM_FAIL: checks.py
  --module-absent`.
- **Cause, the test's own.** The first `checks.py` run edits the plain file's tags to
  `home, tagged` through the helper, to show that editing works off a layer; the module-absent
  run, after `umount` and `rmmod`, starts from the same file and asserts the seeded `["home"]`,
  so the two phases depended on each other's state. Fixed without weakening the assertion: the
  edit check now ends by restoring the seeded tags through the helper and checking tags,
  comment and rating again, so each phase begins from the seed; the module-absent phase still
  asserts the seed exactly and still edits.
- **Run 4** (started 2026-12-19 06:09, ended 07:08 Brasília time, same lock and size; `ELAPSED:
  3489 s under KVM`, mostly the desktop packages' download and install): every check of run 3
  again (the columns: 2,000 files in 91 ms), `NEMO_ALIVE`, then `FM_OK: module absent`,
  `FM_CHECKS_PASS (module absent)` and `MOOBFS_FM_PASS`. Its 15 screenshots (and the three file
  managers' logs) are in `MoobFS-local/fm-screens/vm-on-layer/`, outside the repository; run 3's
  are kept on the test host in `~/b57fm/keep/fm-test-run3`.

## Note of 2026-12-19, 06:15 to 09:00 Brasília time (calendar time): Debian packages

- **Decision** (maintainer, 2026-12-19): ship the Python library and the integrations as Debian
  packages, so that the plugins install with `apt install`. Recorded as the amendment of
  2026-12-19 to ADR-0058, which replaces the packaging proposal of its §5.
- **Changes.** `packaging/debian/control` and `rules` build five more binary packages from the
  `moobfs` source: `python3-moobfs` (plain install into `/usr/lib/python3/dist-packages` with a
  minimal dist-info; `dh-sequence-python3`), `moobfs-file-manager` (`moobfs-fm`, the Thunar
  actions), `nautilus-moobfs`, `nemo-moobfs` (into `/usr/share/nemo-python/extensions`, which
  removes the Nemo directory issue for packaged installs) and `dolphin-moobfs` (service menus kept
  0755 after `dh_fixperms`, with a lintian override). The bindings and dialogs are Recommends,
  each in the package of its own file manager. `copyright` gained the LGPL-2.1+ stanza for
  `python/` and `integrations/`. `scripts/build-debs.sh` copies the library and integrations and
  checks for `dh_python3`; `dh-python` was added to `vm/install-test/Dockerfile` and to the
  containers of `scripts/repro-ko.sh`; `scripts/apt-debs.sh` installs it only for a tag whose
  control uses `dh-sequence-python3`. `scripts/fm-install.sh` refuses while
  `moobfs-file-manager` is installed. `vm/package-test/guest.sh` installs, upgrades, rolls back,
  reinstalls and purges the five with the other two and runs `fm_smoke`; `in-container.sh`
  changed only in its PASS sentence (another branch changes that file for RPM).
- **Alternative not taken:** one `moobfs-file-manager` package with every file. With the
  bindings as Recommends it would pull the other desktops' libraries on every host (a bare
  Debian 13 container: 158 packages for `nemo-python`, 475 for `kdialog`); with them as Suggests
  the GNOME extension would not load after `apt install`. Debian's `nextcloud-desktop` source
  splits its integrations the same way.
- **Evidence.**
  - Two builds of `scripts/build-debs.sh 0.5.0~fm1` in a `debian:trixie-slim` container (pinned
    digest) on the test host, the second with another path, `umask 077` and another time zone,
    `SOURCE_DATE_EPOCH` fixed: all seven packages byte-identical (`python3-moobfs` `1eb0c23a…`,
    `moobfs-file-manager` `67346fd1…`, `nautilus-moobfs` `d1050bd9…`, `nemo-moobfs` `bcd57a13…`,
    `dolphin-moobfs` `16064347…`). `dpkg-deb -I`/`-c` showed the relations and paths above;
    `python3-moobfs` got `Depends: python3:any`, and `moobfs-fm` the shebang `#! /usr/bin/python3`.
    `make repro-test` itself was not run.
  - lintian (Debian 13) on the seven: `executable-not-elf-or-script` for the service menus (now
    overridden), `no-manual-page` for `moobfs-fm`, and `copyright-without-copyright-notice` on
    every package including the two existing ones; the last two are open.
  - `make package-test` (Debian 13, Secure Boot, 2 vCPUs, 4 GB, KVM, under `flock
    ~/hostvm.lock`), first run 07:13 to 08:06: everything up to the smoke test passed (the five
    installed with their Recommends, `moobfs-fm show` and `find` through the kernel, the other
    user refused), then `MOOBFS_PACKAGE_FAIL: extension probe: ... Permission denied`: the probe
    script was written into the tester's 0700 home and run as another user. Error of the test,
    fixed (the script is written to `/srv`). Second run 08:07 to 08:58, `ELAPSED: 1708 s under
    KVM`: `FM_PACKAGES` (the extension loaded under Nautilus 4.0.1-2 with the packaged library),
    upgrade, roll back, purge, reinstall and the kernel upgrade as before, `MOOBFS_PACKAGE_PASS`.
    Only Debian 13; `MOOB_DISTRO=sid` and `ubuntu2604` were not run with the new packages.
  - `make lint`, `make fm-test`, `sh scripts/check-retired-claims.sh` and `git diff --check`
    passed on macOS.
- **What the release that publishes them needs** (not done; `site/apt/expected` and the index
  are unchanged): `scripts/apt-debs.sh` run twice on the tag, independently, each printing seven
  `MOOBFS_APT_DEB` lines that must agree; the seven hashes go into `site/apt/expected` and the
  signed index, with the tag's line in `site/apt/builds` (ADR-0055 §2). Because the deploy builds
  every published version again from its tag, the conditional `dh-python` keeps 0.6.2 and 0.7.0
  on their recorded toolchain and hashes. `docs/operations.md` would then gain the `apt install
  nautilus-moobfs` (or `nemo-moobfs`, `dolphin-moobfs`) line, and `make apt-test`, which installs
  only the two older packages, could install one of the new ones.
- **Limitations.** No manual page for `moobfs-fm`; the smoke test loads only the Nautilus
  extension (Nemo and Dolphin are covered by `make fm-vm-test` from `make fm-install`, not from
  the packages); the package test did not run on sid or Ubuntu.
