#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Typed attributes for a Letta Code memory tree (journal 0344, scenario 2).

Letta Code keeps an agent's memory as markdown files with front matter under
~/.letta/agents/<agent-id>/memory/ (src/agent/memory-filesystem.ts). In the memfs-v1 layout the
files under system/ are rendered into the system prompt and the others are listed as an
external tree; front matter keys are description, limit and read_only (memfs-v1) or name and
description (memfs-v2), as src/memory-frontmatter.ts validates them. Letta selects by path
prefix and reads every file to get the descriptions (collectCommittedMemoryFiles in
src/backend/local/system-prompt-compilation.ts, through `git show`).

This adapter does not change Letta: it reads each file's front matter and sets typed
attributes on it, so that a mounted MoobFS layer can answer by attribute:

    label        string  path below memory/ without ".md" (Letta's label)
    area         string  "system", "skills" or "external" (Letta's prefix selection)
    description  string  front matter description, first 1024 bytes
    name         string  front matter name (memfs-v2)
    limit        int64   front matter limit
    read_only    bool    front matter read_only
    t            time    the file's modification time

    letta_adapter.py MEMORY_DIR          # sync one agent's memory directory

memfs-v2 (ADR-0064 phase 2, journal 0399; read at letta-code v0.34.130): a memory directory
with a root MEMORY.md. Its root files are core memory (in the system prompt every turn), each
<dir>/MEMORY.md is a directory index without front matter, the other files carry name and
description only. In that layout `area` is "core", "index", "deferred" (below a directory,
read on demand through Letta's Memory tool) or "skills", and sync_file() updates one file for a
watcher (bench/memory-frameworks/letta_watch.py): it does not touch the mtime (setxattr leaves
it alone) and removes the attributes whose front matter key went away.

Front matter is parsed as Letta Code parses it (parseFrontmatter, ported in
bench/memory-frameworks/letta_select.py): flat keys, lists, and YAML block scalars (| and >) with
their chomping. Only string values become attributes, and name and description are trimmed, as
Letta trims a description before showing it. Until 2026-12-30 this adapter read flat
"key: value" lines only (journal 0344); the maintainer decided to follow Letta's parser
(journal 0399).
"""
import os
import sys

import moobfs

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                                "memory-frameworks"))
import letta_select  # noqa: E402

MAX = 1024


def front_matter(text):
    """{key: string} of the front matter, by Letta Code's parser; list values are left out."""
    fm, _ = letta_select.parse_frontmatter(text)
    return {k: v.strip() if k in ("name", "description") else v
            for k, v in fm.items() if isinstance(v, str)}


def area_of(label):
    if label.startswith("system/"):
        return "system"
    if label.startswith("skills/"):
        return "skills"
    return "external"


def detect_format(memory_dir):
    """letta-code's detectMemoryFormat: a root MEMORY.md makes the directory memfs-v2."""
    return "memfs-v2" if os.path.exists(os.path.join(memory_dir, "MEMORY.md")) else "memfs-v1"


def area_v2(rel):
    if rel == "MEMORY.md" or rel.endswith("/MEMORY.md"):
        return "index"
    if rel.startswith("skills/"):
        return "skills"
    return "core" if "/" not in rel else "deferred"


def attrs_for(rel, text, mtime_ns, fmt="memfs-v1"):
    fm = front_matter(text)
    label = rel[:-3]
    area = area_v2(rel) if fmt == "memfs-v2" else area_of(label)
    a = {"label": label, "area": area, "t": moobfs.Value.time_ns(mtime_ns)}
    if fm.get("description"):
        a["description"] = fm["description"].encode()[:MAX].decode("utf-8", "ignore")
    if fm.get("name"):
        a["name"] = fm["name"].encode()[:MAX].decode("utf-8", "ignore")
    if fm.get("limit", "").lstrip("-").isdigit():
        a["limit"] = int(fm["limit"])
    if fm.get("read_only") in ("true", "false"):
        a["read_only"] = fm["read_only"] == "true"
    return a


MANAGED = ("description", "name", "limit", "read_only")


def sync_file(memory_dir, rel, fmt):
    """Set the attributes of one .md file (rel below memory_dir) from its current content and
    remove the managed ones its front matter no longer has. Returns the attributes set."""
    fd = os.open(os.path.join(memory_dir, rel), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        text = os.read(fd, 1 << 20).decode("utf-8", "replace")
        a = attrs_for(rel, text, st.st_mtime_ns, fmt)
        for k, v in a.items():
            moobfs.set_attr(fd, k, v)
        for k in MANAGED:
            if k not in a:
                try:
                    moobfs.remove_attr(fd, k)
                except OSError:
                    pass                    # ENODATA: it was not there
        return a
    finally:
        os.close(fd)


def sync(memory_dir):
    """Set the attributes of every .md file under memory_dir; returns the number of files."""
    if detect_format(memory_dir) == "memfs-v2":
        n = 0
        for dirpath, dirnames, filenames in os.walk(memory_dir):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for f in filenames:
                if f.endswith(".md"):
                    sync_file(memory_dir, os.path.relpath(os.path.join(dirpath, f), memory_dir),
                              "memfs-v2")
                    n += 1
        return n
    n = 0
    for dirpath, dirnames, filenames in os.walk(memory_dir):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for f in filenames:
            if not f.endswith(".md"):
                continue
            p = os.path.join(dirpath, f)
            fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                st = os.fstat(fd)
                text = os.read(fd, 1 << 20).decode("utf-8", "replace")
                for k, v in attrs_for(os.path.relpath(p, memory_dir), text, st.st_mtime_ns).items():
                    moobfs.set_attr(fd, k, v)
                # setxattr does not change the mtime; keep it anyway if a filesystem does
                os.utime(fd, ns=(st.st_atime_ns, st.st_mtime_ns))
            finally:
                os.close(fd)
            n += 1
    return n


if __name__ == "__main__":
    print(sync(sys.argv[1]))
