#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs as root inside the disposable Debian 13 guest of `make fm-vm-test` (ADR-0058, journal
# 0357): the file-manager integrations against a mounted layer. One phase; prints markers.
#   1. make install (module and tools), the distribution's Nautilus, Nemo, Dolphin, kdialog,
#      zenity and Xvfb, then make fm-install;
#   2. a layer at depth 1 with two private domains, alice's (the tester) and bob's;
#   3. vm/fm-test/checks.py as the tester: the core and the extension loaded against the real
#      Nautilus 4.0 and Nemo 3.0 typelibs, the helper, a plain directory (not a layer) and a
#      session where the module is unloaded;
#   4. vm/fm-test/screens.sh: Nautilus, Dolphin and the dialogs under Xvfb, screenshots, and the
#      log line that says Nautilus loaded the extension.
set -eu
cd /home/tester
SRC=/home/tester/llmoobfs
KVER=6.12.113+deb13-amd64   # the kernel of the 2026-10-21 cloud image (journal 0206)
M=/srv/mem
mark() { echo "$*"; }
fail() { echo "MOOBFS_FM_FAIL: $*"; exit 1; }
as() { u=$1; shift; runuser -u "$u" -- "$@"; }

setup() {
	[ "$(uname -r)" = "$KVER" ] || fail "the image booted $(uname -r), not $KVER"
	export DEBIAN_FRONTEND=noninteractive
	# Debian's mirrors dropped 6.12.113 on 2026-12-22; trixie-security's snapshot of 2026-12-15 has it (journal 0366)
	echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261215T000000Z/ trixie-security main' >/etc/apt/sources.list.d/moob-snapshot.list
	apt-get update -q >/dev/null
	apt-get install -y -q build-essential attr python3 "linux-headers-$KVER" >/dev/null
	apt-get install -y -q --no-install-recommends nautilus python3-nautilus nemo nemo-python \
		dolphin kdialog zenity xvfb xauth dbus-x11 dbus-user-session imagemagick xdotool \
		libglib2.0-bin python3-gi gir1.2-nautilus-4.0 dconf-gsettings-backend dconf-service adwaita-icon-theme breeze-icon-theme \
		fonts-dejavu-core >apt.log 2>&1 || { tail -n 30 apt.log; fail "apt-get install of the file managers"; }
	mark "PACKAGES: $(dpkg-query -W -f '${Package} ${Version}; ' nautilus python3-nautilus nemo nemo-python dolphin kdialog zenity)"
	mkdir -p "$SRC" && tar -xf src.tar -C "$SRC" && chown -R tester:tester "$SRC"
	(cd "$SRC" && make install >install.log 2>&1) || { tail -n 20 "$SRC/install.log"; fail "make install"; }
	(cd "$SRC" && make fm-install >fm-install.log 2>&1) || { cat "$SRC/fm-install.log"; fail "make fm-install"; }
	(cd "$SRC" && make fm-install >again.log 2>&1) && fail "a second fm-install replaced files without FORCE=1"
	grep -q 'exists; uninstall first' "$SRC/again.log" || fail "second fm-install: $(cat "$SRC/again.log")"
	mark "FM_INSTALLED: $(cd /usr/local && find bin/moobfs-fm share/nautilus-python share/nemo-python share/kio share/moobfs/thunar share/moobfs/python -type f | sort | tr '\n' ' ')"
	mark "FM_INSTALL_REFUSES_OVERWRITE"
}

layer() {
	modprobe moobfs_layer
	id bob >/dev/null 2>&1 || useradd -m bob
	install -d -m 0700 /srv/moobfs
	install -d -m 0755 /srv/moobfs/lower "$M"
	moobfs mount /srv/moobfs/lower "$M" --domain-depth 1 >mount.log 2>&1 || { cat mount.log; fail "moobfs mount"; }
	install -d -m 0700 -o tester -g tester "$M/alice"
	install -d -m 0700 -o bob -g bob "$M/bob"
	install -d -m 0755 /srv/plain
	chown tester:tester /srv/plain
	cat >/srv/fm-seed.py <<'PY'
import os, sys
sys.path.insert(0, "/usr/local/share/moobfs/python")
from datetime import datetime, timezone
from moobfs import set_attr, Value
from moobfs.desktop import set_tags, set_comment
base = sys.argv[1]
def f(rel, **attrs):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    with open(p, "w") as fh:
        fh.write(rel + "\n")
    os.chmod(p, 0o600)
    for k, v in attrs.items():
        set_attr(p, k, v)
    return p
if base.endswith("alice"):
    a = f("notes/standup.md", kind="note", score=3, title="Standup 18 Dec",
          due=datetime(2026, 12, 19, 12, tzinfo=timezone.utc))
    set_tags(a, ["work", "daily"]); set_comment(a, "kept by the team")
    f("notes/release.md", kind="decision", score=5, title="Ship 0.8", reviewed=True)
    f("notes/drafts/idea.md", kind="note", score=1, title="Draft: query UI", ratio=0.25)
    f("todo.md", kind="task", score=4, title="Write the ADR")
elif base.endswith("bob"):
    f("secret.md", kind="note", score=9, title="bob only")
else:
    p = f("plain.txt")
    set_tags(p, ["home"]); set_comment(p, "not on a layer")
    os.setxattr(p, "user.baloo.rating", b"6")
PY
	chmod 0644 /srv/fm-seed.py	# /home/tester is private; bob runs it too
	as tester python3 /srv/fm-seed.py "$M/alice" || fail "seeding alice"
	as bob python3 /srv/fm-seed.py "$M/bob" || fail "seeding bob"
	as tester python3 /srv/fm-seed.py /srv/plain || fail "seeding the plain directory"
	mark "LAYER: $(findmnt -n -o FSTYPE,OPTIONS "$M"); alice 4 files, bob 1, /srv/plain 1"
}

phase0() {
	setup
	layer
	as tester env MOOBFS_FM_HELPER=/usr/local/bin/moobfs-fm python3 "$SRC/vm/fm-test/checks.py" "$M" /srv/plain \
		|| fail "checks.py"
	as tester sh "$SRC/vm/fm-test/screens.sh" "$M/alice/notes" /srv/plain/plain.txt /home/tester/screens \
		|| fail "screens.sh"
	tar -C /home/tester -cf /home/tester/screens.tar screens
	# The module absent: unmount and unload; the same checks of a plain file must still pass
	umount "$M"
	rmmod moobfs_layer
	grep -q '^moobfs_layer ' /proc/modules && fail "module still loaded"
	as tester env MOOBFS_FM_HELPER=/usr/local/bin/moobfs-fm python3 "$SRC/vm/fm-test/checks.py" --module-absent "$M" /srv/plain \
		|| fail "checks.py --module-absent"
	dmesg | grep -E 'BUG:|Oops:|WARNING:|Kernel panic' && fail "kernel diagnostic in dmesg"
	mark "PHASE_DONE: 0"
}

case ${1:-} in
0) phase0 ;;
*) fail "usage: guest.sh 0" ;;
esac
