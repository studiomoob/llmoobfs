#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# The file-manager integrations (ADR-0058, journal 0357): sh scripts/fm-install.sh install|uninstall
# PREFIX (default /usr/local), DESTDIR (staging root), FORCE=1 (replace files that already
# exist). Installs a copy of the Python library where the adapters look for it
# ($PREFIX/share/moobfs/python), the moobfs-fm helper, the Nautilus/Nemo extension, the Dolphin
# service menus and the Thunar custom actions to merge by hand. User space only; no module.
set -eu
cd "$(dirname "$0")/.."
ACTION=${1:-install}
PREFIX=${PREFIX:-/usr/local}
DESTDIR=${DESTDIR:-}
D=$DESTDIR$PREFIX
die() { echo "fm-install: $*" >&2; exit 1; }
FILES="bin/moobfs-fm share/nautilus-python/extensions/moobfs_extension.py
share/nemo-python/extensions/moobfs_extension.py share/kio/servicemenus/moobfs-attributes.desktop
share/kio/servicemenus/moobfs-find.desktop share/moobfs/thunar/uca-moobfs.xml"
LIB=share/moobfs/python/moobfs
put() {	# put <mode> <source> <destination>: refuses to replace an existing entry without FORCE=1
	if [ "${FORCE:-}" != 1 ] && { [ -e "$3" ] || [ -L "$3" ]; }; then
		die "$3 exists; uninstall first, or FORCE=1 to replace it"
	fi
	install -d "$(dirname "$3")"
	install -m "$1" "$2" "$3"
}
case $ACTION in
install)
	[ -n "$DESTDIR" ] || [ "$(id -u)" -eq 0 ] || [ -w "$PREFIX" ] || die "run as root, or set DESTDIR or a writable PREFIX"
	# Nautilus reads /usr/local/share and /usr/share alike, so a second copy beside the packaged
	# one would add every column and menu twice (ADR-0058, amendment of 2026-12-19)
	if [ -z "$DESTDIR" ] && [ "${FORCE:-}" != 1 ] && command -v dpkg-query >/dev/null 2>&1 &&
		dpkg-query -W -f '${db:Status-Status}' moobfs-file-manager 2>/dev/null | grep -qx installed; then
		die "the moobfs-file-manager package is installed; remove it first, or FORCE=1"
	fi
	put 0755 integrations/helper/moobfs-fm "$D/bin/moobfs-fm"
	put 0644 integrations/nautilus/moobfs_extension.py "$D/share/nautilus-python/extensions/moobfs_extension.py"
	put 0644 integrations/nautilus/moobfs_extension.py "$D/share/nemo-python/extensions/moobfs_extension.py"
	# KF6 runs a service menu only when its file is executable
	put 0755 integrations/dolphin/moobfs-attributes.desktop "$D/share/kio/servicemenus/moobfs-attributes.desktop"
	put 0755 integrations/dolphin/moobfs-find.desktop "$D/share/kio/servicemenus/moobfs-find.desktop"
	put 0644 integrations/thunar/uca-moobfs.xml "$D/share/moobfs/thunar/uca-moobfs.xml"
	if [ "${FORCE:-}" != 1 ] && [ -e "$D/$LIB" ]; then
		die "$D/$LIB exists; uninstall first, or FORCE=1 to replace it"
	fi
	install -d "$D/$LIB"
	for f in python/src/moobfs/*.py; do
		install -m 0644 "$f" "$D/$LIB/$(basename "$f")"
	done
	echo "installed under $D; restart the file manager (nautilus -q, nemo -q, or log in again)"
	# nemo-python 6.4 reads only /usr/share/nemo-python/extensions and the user's
	# ~/.local/share/nemo-python/extensions, not $XDG_DATA_DIRS (journal 0357)
	[ "$PREFIX" = /usr ] || echo "Nemo: copy $PREFIX/share/nemo-python/extensions/moobfs_extension.py to ~/.local/share/nemo-python/extensions/"
	;;
uninstall)
	for f in $FILES; do
		rm -f "$D/$f"
	done
	rm -rf "${D:?}/$LIB"
	;;
*) die "usage: fm-install.sh install|uninstall" ;;
esac
