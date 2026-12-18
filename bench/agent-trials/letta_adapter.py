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

Front matter here is flat "key: value" lines; Letta's own parser also takes YAML block scalars
(| and >), which this adapter does not (a limitation recorded in the journal).
"""
import os
import sys

import moobfs

MAX = 1024


def front_matter(text):
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    out = {}
    for line in text[4:end].split("\n"):
        k, sep, v = line.partition(":")
        if sep and k.strip():
            out[k.strip()] = v.strip()
    return out


def area_of(label):
    if label.startswith("system/"):
        return "system"
    if label.startswith("skills/"):
        return "skills"
    return "external"


def attrs_for(rel, text, mtime_ns):
    fm = front_matter(text)
    label = rel[:-3]
    a = {"label": label, "area": area_of(label), "t": moobfs.Value.time_ns(mtime_ns)}
    if fm.get("description"):
        a["description"] = fm["description"].encode()[:MAX].decode("utf-8", "ignore")
    if fm.get("name"):
        a["name"] = fm["name"].encode()[:MAX].decode("utf-8", "ignore")
    if fm.get("limit", "").lstrip("-").isdigit():
        a["limit"] = int(fm["limit"])
    if fm.get("read_only") in ("true", "false"):
        a["read_only"] = fm["read_only"] == "true"
    return a


def sync(memory_dir):
    """Set the attributes of every .md file under memory_dir; returns the number of files."""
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
