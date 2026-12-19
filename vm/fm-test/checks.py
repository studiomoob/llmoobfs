# SPDX-License-Identifier: GPL-2.0-only
"""Checks of the file-manager integrations in the fm VM test (vm/fm-test/guest.sh, ADR-0058,
journal 0357). Run as the tester (alice), uid 1000, after make fm-install:

    checks.py <layer mount> <plain directory>                 the layer mounted, module loaded
    checks.py --module-absent <old mount point> <plain dir>   after umount and rmmod

Prints FM_OK: <step> per check and FM_CHECKS_PASS at the end; any failure raises. The oracles
are the seeded values (guest.sh) and what getxattr and the kernel answer this user, not the
integration's own output."""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, "/usr/local/share/moobfs/python")
from moobfs import desktop  # noqa: E402

EXT = "/usr/local/share/nautilus-python/extensions/moobfs_extension.py"
HELPER = "/usr/local/bin/moobfs-fm"


def ok(step, detail=""):
    print(f"FM_OK: {step}" + (f" ({detail})" if detail else ""), flush=True)


def check(cond, what):
    if not cond:
        raise AssertionError(what)


def helper(*args, stdin=""):
    r = subprocess.run([HELPER, "--ui", "text", *args], input=stdin, capture_output=True,
                       text=True, timeout=60)
    return r.returncode, r.stdout + r.stderr


# The extension under each host's real typelib, in a process of its own (one GTK per process).
# A stub stands for the file object: Nautilus.FileInfo can only be made inside Nautilus.
EXT_PROBE = r'''
import importlib.util, json, os, sys, time, types
host, ver, files, folder, rec = sys.argv[1:6]
import gi
gi.require_version(host, ver)
from gi.repository import GLib
__import__("gi.repository." + host)
spec = importlib.util.spec_from_file_location("moobfs_extension", os.environ["EXT"])
ext = importlib.util.module_from_spec(spec); spec.loader.exec_module(ext)
class F:
    def __init__(s, p): s.p, s.a = p, {}
    def get_uri_scheme(s): return "file"
    def get_location(s): return types.SimpleNamespace(get_path=lambda: s.p)
    def add_string_attribute(s, k, v): s.a[k] = v
out = {"host": ext.HOST, "library": ext.desktop is not None}
cols = ext.MoobfsColumns().get_columns()
out["columns"] = [(c.props.name, c.props.attribute, c.props.label) for c in cols]
out["values"] = {}
for p in files.split(":"):
    f = F(p); ext.MoobfsColumns().update_file_info(f); out["values"][p] = f.a
if hasattr(ext, "MoobfsProperties"):
    ms = ext.MoobfsProperties().get_models([F(files.split(":")[0])])
    out["models"] = [(m.props.title, [(m.props.model.get_item(i).props.name,
                      m.props.model.get_item(i).props.value)
                      for i in range(m.props.model.get_n_items())]) for m in ms]
elif os.environ.get("DISPLAY"):
    pages = ext.MoobfsPropertyPage().get_property_pages([F(files.split(":")[0])])
    out["pages"] = [p.props.name for p in pages]
def menu(items):
    return [[(i.props.name, i.props.label) for i in it.props.menu.get_items()] for it in items]
args = (None,) if host == "Nemo" else ()
fi = ext.MoobfsMenu().get_file_items(*args, [F(folder)])
out["menu_folder"] = menu(fi)
out["menu_background"] = menu(ext.MoobfsMenu().get_background_items(*args, F(folder)))
if fi:
    find = [i for i in fi[0].props.menu.get_items() if i.props.name.endswith("::find")]
    if find:
        find[0].activate()
        for _ in range(50):
            if os.path.exists(rec): break
            GLib.MainContext.default().iteration(False); time.sleep(0.1)
        out["launched"] = open(rec).read().split("\n") if os.path.exists(rec) else None
print(json.dumps(out), flush=True)
# Nemo 6.4.5's nemo_column_finalize() frees its instance-private struct (g_free(details)), so
# the last unref of a Nemo.Column aborts with "free(): double free" at interpreter teardown;
# Nemo itself keeps its columns. Leave without finalizing (journal 0357, note of 2026-12-18).
os._exit(0)
'''


def probe(host, ver, files, folder, display=False):
    import json
    with tempfile.TemporaryDirectory() as d:
        rec = os.path.join(d, "argv")
        fake = os.path.join(d, "fake-helper")
        with open(fake, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$@" > {rec}\n')
        os.chmod(fake, 0o755)
        env = dict(os.environ, EXT=EXT, MOOBFS_FM_HELPER=fake)
        cmd = [sys.executable, "-c", EXT_PROBE, host, ver, ":".join(files), folder, rec]
        if display:
            cmd = ["xvfb-run", "-a"] + cmd
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=120)
        if r.returncode:
            raise AssertionError(f"{host} probe failed: {r.stderr[-2000:]}")
        return json.loads(r.stdout.strip().splitlines()[-1])


def layer_checks(mnt, plain):
    alice, bob = os.path.join(mnt, "alice"), os.path.join(mnt, "bob")
    a = os.path.join(alice, "notes/standup.md")
    check(desktop.on_layer(a) and not desktop.on_layer(plain), "on_layer")
    place = desktop.locate(a)
    check(place == desktop.Place(mnt, 1, alice, "notes/standup.md"), f"locate: {place}")
    ok("locate", f"{place}")

    info = desktop.file_info(a)
    typed = {x.name: (x.type, x.text) for x in info.typed}
    check(typed == {"kind": ("string", "note"), "score": ("int64", "3"),
                    "title": ("string", "Standup 18 Dec"),
                    "due": ("time", "2026-12-19T12:00:00Z")}, f"typed: {typed}")
    check((info.layer, info.tags, info.comment) == (True, ["work", "daily"], "kept by the team"),
          f"info: {info}")
    ok("file_info on the layer", desktop.summary(info.typed))

    secret = desktop.file_info(os.path.join(bob, "secret.md"))
    check(secret.typed == [] and secret.error == "permission denied", f"bob's file: {secret}")
    ok("bob's file shows nothing to alice", secret.error)

    f = desktop.find(alice, "kind = note")
    check((f.backend, [os.path.relpath(p, alice) for p in f.paths]) ==
          ("kernel", ["notes/drafts/idea.md", "notes/standup.md"]), f"find: {f}")
    f = desktop.find(os.path.join(alice, "notes/drafts"), "kind = note")
    check([os.path.basename(p) for p in f.paths] == ["idea.md"] and f.backend == "kernel",
          f"find below the domain: {f}")
    f = desktop.find(alice, "score >= 4")
    check([os.path.basename(p) for p in f.paths] == ["release.md", "todo.md"], f"range: {f}")
    f = desktop.find(alice, 'title ^= "Draft:" and ratio < 0.5')
    check([os.path.basename(p) for p in f.paths] == ["idea.md"], f"prefix: {f}")
    f = desktop.find(alice, "kind exists and score > 0 and score < 10 and title exists "
                     "and reviewed = true")
    check([os.path.basename(p) for p in f.paths] == ["release.md"], f"five terms: {f}")
    f = desktop.find(alice, "due >? 2026-12-01 and kind = note")
    check(len(f.paths) == 2, f"missing_ok: {f}")
    ok("find through the kernel", "equality, range, prefix, five terms, missing_ok, below the domain")

    try:
        desktop.find(bob, "kind = note")
    except PermissionError:
        ok("find in bob's domain refused to alice")
    else:
        raise AssertionError("alice queried bob's domain")

    todo = os.path.join(alice, "todo.md")
    desktop.set_attribute(todo, "score", "int64", "10")
    f = desktop.find(alice, "score >= 10")
    check([os.path.basename(p) for p in f.paths] == ["todo.md"], f"after edit: {f}")
    try:
        os.setxattr(todo, "user.moob.kind", b"plain text")
    except OSError as err:
        check(err.errno == 22, f"plain value: {err}")
    else:
        raise AssertionError("the layer accepted an untyped value")
    rc, out = helper("edit", todo, stdin="1\nscore\n2\nnot-a-number\n")
    check(rc == 1 and "not a whole number" in out, f"helper bad value: {rc} {out}")
    rc, out = helper("edit", todo, stdin="1\nreviewed\n4\nyes\n")
    check(rc == 0 and desktop.find(alice, "reviewed = true").paths ==
          [os.path.join(alice, "notes/release.md"), todo], f"helper set bool: {rc} {out}")
    ok("edit through the layer", "set seen by the next query; an untyped value refused with EINVAL")

    rc, out = helper("show", a, os.path.join(plain, "plain.txt"))
    check(rc == 0 and "kind (string) = note" in out and "not on a MoobFS layer" in out, out)
    rc, out = helper("find", alice, "kind = note")
    check(rc == 0 and "2 files match" in out and "answered by the kernel" in out
          and "notes/standup.md" in out, out)
    rc, out = helper("find", bob, "kind = note")
    check(rc == 1 and "Permission denied" in out, out)
    rc, out = helper("find", plain, "kind = note")
    check(rc == 1 and "needs a folder on a MoobFS layer" in out, out)
    ok("moobfs-fm helper", "show, find, refusals")

    files = [a, os.path.join(plain, "plain.txt")]
    n = probe("Nautilus", "4.0", files, alice)
    check(n["host"] == "Nautilus" and n["library"], f"nautilus host: {n}")
    check([c[2] for c in n["columns"]] == ["User attributes", "Tags", "Comment"], n["columns"])
    va = n["values"][a]
    check(va["moobfs_summary"] == "due=2026-12-19T12:00:00Z, kind=note, score=3, title=Standup 18 Dec"
          and va["moobfs_tags"] == "work, daily", va)
    check(n["values"][files[1]]["moobfs_tags"] == "home", n["values"])
    title, rows = n["models"][0]
    check(title == "User attributes" and ["MoobFS domain", alice] in rows
          and ["kind (string)", "note"] in rows, n["models"])
    check([x[1] for x in n["menu_folder"][0]] ==
          ["Show attributes", "Edit attributes…", "Find files here where…"], n)
    check(n["menu_background"] == [[["MoobFS::find", "Find files here where…"]]], n)
    check(n["launched"] == ["find", alice, ""], f"launched: {n.get('launched')}")
    ok("extension under the Nautilus 4.0 typelib", "columns, properties model, menu, launch")

    m = probe("Nemo", "3.0", files, alice, display=True)
    check(m["host"] == "Nemo" and m["pages"] == ["MoobFS::page"], m)
    check(m["values"][a]["moobfs_tags"] == "work, daily", m)
    check(m["launched"] == ["find", alice, ""], m)
    ok("extension under the Nemo 3.0 typelib", "columns, GTK 3 property page, menu, launch")

    # Cost of a view: the columns of 2 000 files of the layer, one process, warm cache
    big = os.path.join(alice, "many")
    os.makedirs(big, mode=0o700, exist_ok=True)
    for i in range(2000):
        p = os.path.join(big, f"f{i}.md")
        with open(p, "w"):
            pass
        os.chmod(p, 0o600)
        desktop.set_attribute(p, "n", "int64", str(i))
    t0 = time.perf_counter()
    for i in range(2000):
        desktop.summary(desktop.file_info(os.path.join(big, f"f{i}.md")).typed)
    ms = (time.perf_counter() - t0) * 1000
    ok("cost of the columns", f"2000 files in {ms:.0f} ms, {ms / 2000:.3f} ms per file")


def plain_checks(plain, mnt, absent):
    p = os.path.join(plain, "plain.txt")
    info = desktop.file_info(p)
    check((info.layer, info.tags, info.comment, info.rating, info.typed) ==
          (False, ["home"], "not on a layer", 6, []), f"plain: {info}")
    rc, out = helper("edit", p, stdin="1\nhome, tagged\n")
    check(rc == 0 and desktop.file_info(p).tags == ["home", "tagged"], f"{rc} {out}")
    rc, out = helper("find", plain, "kind = note")
    check(rc == 1 and "needs a folder on a MoobFS layer" in out, out)
    ok("plain directory", "tags, comment and rating shown and edited; no search")
    if absent:
        check(not any(line.split()[0] == "moobfs_layer" for line in open("/proc/modules")),
              "module loaded")
        check(desktop.locate(mnt) is None and not desktop.on_layer(mnt), "old mount point")
        rc, out = helper("find", mnt, "kind = note")
        check(rc == 1 and "needs a folder on a MoobFS layer" in out, out)
        n = probe("Nautilus", "4.0", [p], mnt)
        check(n["library"] and n["values"][p]["moobfs_tags"] == "home, tagged", n)
        check([x[1] for x in n["menu_folder"][0]] == ["Show attributes", "Edit attributes…"]
              and n["menu_background"] == [], n)
        ok("module absent", "extension loads, plain attributes shown, no search entry")
    # Leave the file as seeded, so the next phase (after umount and rmmod) checks the same
    # values: run 3 failed there on the tags this phase had edited (journal 0357)
    rc, out = helper("edit", p, stdin="1\nhome\n")
    after = desktop.file_info(p)
    check(rc == 0 and (after.tags, after.comment, after.rating) == (["home"], "not on a layer", 6),
          f"restore: {rc} {out} {after}")


def main():
    absent = sys.argv[1] == "--module-absent"
    args = sys.argv[2:] if absent else sys.argv[1:]
    mnt, plain = args
    if not absent:
        layer_checks(mnt, plain)
    plain_checks(plain, mnt, absent)
    print("FM_CHECKS_PASS" + (" (module absent)" if absent else ""), flush=True)


if __name__ == "__main__":
    main()
