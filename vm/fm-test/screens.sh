#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Screenshots of the file-manager integrations under Xvfb (vm/fm-test/guest.sh, journal 0357),
# run as the tester: screens.sh <folder on the layer> <plain file> <output directory>.
# Nautilus in list view with the extension's columns, its properties window, its context menu,
# the zenity and kdialog dialogs of moobfs-fm, and Dolphin with its context menu. Prints
# SCREEN: <file> per picture, and the lines in which Nautilus and Dolphin say what they loaded.
# A picture that could not be taken is reported (SCREEN_MISSING), not a failure: the checks
# with verdicts are in checks.py.
set -eu
dir=$1 plain=$2 out=$3
mkdir -p "$out"
cat >"$out/inner.sh" <<'INNER'
set -u
dir=$1 plain=$2 out=$3
export GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1 NO_AT_BRIDGE=1 MOOBFS_FM_DEBUG=1 \
	XDG_SESSION_TYPE=x11 GDK_BACKEND=x11 QT_QPA_PLATFORM=xcb LANG=C.UTF-8
# services the session bus starts (Nautilus for FileManager1) need the display too
dbus-update-activation-environment DISPLAY XAUTHORITY XDG_SESSION_TYPE GDK_BACKEND GSK_RENDERER \
	MOOBFS_FM_DEBUG LANG 2>/dev/null
shot() { sleep "${2:-3}"; import -window root "$out/$1.png" 2>/dev/null && echo "SCREEN: $1.png" || echo "SCREEN_MISSING: $1"; }
# waitwin <class>: until a window of that class is visible, at most 60 s
waitwin() { timeout 60 xdotool search --sync --onlyvisible --class "$1" >/dev/null 2>&1 || echo "WINDOW_MISSING: $1"; }
focus() { w=$(xdotool search --onlyvisible --class "$1" 2>/dev/null | tail -n 1); [ -n "$w" ] && xdotool windowfocus --sync "$w" 2>/dev/null; }
gsettings set org.gnome.nautilus.preferences default-folder-viewer 'list-view'
gsettings set org.gnome.nautilus.list-view default-visible-columns "['name', 'size', 'MoobFS::summary', 'MoobFS::tags', 'MoobFS::comment']"
gsettings set org.gnome.nautilus.list-view default-column-order "['name', 'MoobFS::summary', 'MoobFS::tags', 'MoobFS::comment', 'size']"
f=$dir/standup.md
# big <class>: the newest window of that class to most of the screen (there is no window manager)
big() { w=$(xdotool search --onlyvisible --class "$1" 2>/dev/null | tail -n 1); [ -n "$w" ] && xdotool windowsize "$w" 1360 800 windowmove "$w" 0 0 2>/dev/null; }
nautilus --new-window "$dir" >"$out/nautilus.log" 2>&1 &
waitwin nautilus
big nautilus
shot nautilus-list 8
# the row of standup.md: the third entry by name in both folders the test uses
xdotool mousemove 500 222 click 3
sleep 2
# the "MoobFS" entry of that menu, where Nautilus 48 places it for this row
xdotool mousemove 545 572 click 1
shot nautilus-menu 3
xdotool key Escape Escape
gdbus call --session --dest org.freedesktop.FileManager1 --object-path /org/freedesktop/FileManager1 \
	--method org.freedesktop.FileManager1.ShowItemProperties "['file://$f']" "" >/dev/null 2>&1
shot nautilus-properties 5
# the "User attributes" row of the properties window opens the extension's page
xdotool mousemove 240 695 click 1
shot nautilus-properties-attributes 3
nautilus -q 2>/dev/null; sleep 2
# Nemo in list view with the same extension: its columns, and whether it is still running
gsettings set org.nemo.preferences default-folder-viewer 'list-view' 2>/dev/null
gsettings set org.nemo.list-view default-visible-columns "['name', 'MoobFS::summary', 'MoobFS::tags', 'MoobFS::comment', 'size']" 2>/dev/null
gsettings set org.nemo.list-view default-column-order "['name', 'MoobFS::summary', 'MoobFS::tags', 'MoobFS::comment', 'size']" 2>/dev/null
# nemo-python reads /usr/share/nemo-python/extensions and the user's directory only
mkdir -p "$HOME/.local/share/nemo-python/extensions"
cp /usr/local/share/nemo-python/extensions/moobfs_extension.py "$HOME/.local/share/nemo-python/extensions/"
nemo --no-desktop "$dir" >"$out/nemo.log" 2>&1 &
waitwin nemo
big nemo
shot nemo-list 8
if pgrep -x nemo >/dev/null; then echo "NEMO_ALIVE: after listing the folder with the extension's columns"; else echo "NEMO_DIED: see nemo.log"; fi
nemo -q 2>/dev/null; sleep 2; pkill -x nemo
moobfs-fm --ui zenity show "$f" "$plain" & p=$!; shot zenity-show 4; kill $p 2>/dev/null; pkill -x zenity
moobfs-fm --ui zenity find "$(dirname "$dir")" "kind = note" & p=$!; shot zenity-find 4; kill $p 2>/dev/null; pkill -x zenity
moobfs-fm --ui zenity edit "$f" & p=$!; shot zenity-edit 4; kill $p 2>/dev/null; pkill -x zenity
dolphin "$dir" >"$out/dolphin.log" 2>&1 &
waitwin dolphin
big dolphin
shot dolphin 8
focus dolphin && xdotool type --delay 80 standup && xdotool key Menu
sleep 2
# "MoobFS" is the menu entry whose accelerator is b (Moo&bFS)
xdotool key b
shot dolphin-menu 3
xdotool key Escape Escape 2>/dev/null
moobfs-fm --ui kdialog show "$f" & p=$!; shot kdialog-show 4; kill $p 2>/dev/null; pkill -x kdialog
moobfs-fm --ui kdialog find "$(dirname "$dir")" "kind = note" & p=$!; shot kdialog-find 4; kill $p 2>/dev/null; pkill -x kdialog
pkill -x dolphin
grep -h -i 'moobfs\|double free\|abort' "$out/nautilus.log" "$out/nemo.log" "$out/dolphin.log" | sed 's/^/LOG: /' | head -n 20
INNER
xvfb-run -a -s "-screen 0 1366x820x24" dbus-run-session -- sh "$out/inner.sh" "$dir" "$plain" "$out"
rm -f "$out/inner.sh"
