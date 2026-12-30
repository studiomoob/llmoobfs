# SPDX-License-Identifier: GPL-2.0-only
"""Letta Code's own memory selection (memfs-v2), read from the pinned release and ported to
Python for ADR-0064 phase 2 (journal 0399). Nothing here runs Letta Code; each function names
the TypeScript it follows, and PIN gives the release, the commit and the SHA-256 of every source
file read, so a later release can be compared before it is used.

What Letta Code selects, without an LLM:

- format: a memory directory with a root MEMORY.md is memfs-v2, otherwise memfs-v1
  (detectMemoryFormat; the prompt compiler looks for MEMORY.md in the committed tree);
- front matter: memfs-v2 files other than MEMORY.md must have exactly `name` and `description`,
  neither empty; MEMORY.md must have none (validateMemoryFileFrontmatter);
- the system prompt (compileLocalSystemPrompt, collectCommittedMemoryFiles): it reads the root
  files (core memory, rendered with their bodies on every turn), the root MEMORY.md, and each
  first-level <dir>/MEMORY.md whose directory is "projected" (every ancestor has a MEMORY.md, and
  not under skills/); those directories are listed as <deferred-memory>. Files deeper down are
  not read at all;
- the Memory(path) tool on a directory (renderDirectory): its MEMORY.md, then at most 10 entries
  (LIMITS.MEMORY_MAX_ENTRIES), hidden names and MEMORY.md left out, ordered by last edit time,
  newest first, ties by name; each with a description from its front matter (for a directory,
  from its MEMORY.md, or that index's first plain paragraph). The edit time is git's commit time
  of the entry when git answers, else the newest mtime below it (memoryEditTimes returns null
  outside a repository and latestMemoryMtime is used);
- finding a memory by its content is left to the agent (Grep, Read, Bash): an LLM's choice, not
  reproduced. The scenario's searches (search_dir) are what such an agent ends up doing
  deterministically: list the directory as Letta lists it, read every file, keep those whose
  description matches. That is "Letta's way" of ADR-0064 section 3.

Standard library only.
"""
import os
import re

PIN = {
    "package": "@letta-ai/letta-code",
    "release": "v0.34.130",
    "date": "2026-12-29",
    "commit": "02d303efe664c57042e80932614488447a5b8761",
    "npm_integrity": "sha512-YRTGWbFjR2heqEWiQtltsS1osHFm5Jr4HRQdOwYAOI+LV/+Q9WqskPoBSfNQ/"
                     "xIsz+30m59e77GyvuO0VFDrNA==",
    "licence": "Apache-2.0",
    "sources_sha256": {
        "src/agent/memory-format.ts":
            "d06c0d5eb4a206ac35a2f673910782ef3c846155405aa443d315dbaf3ef77a47",
        "src/memory-frontmatter.ts":
            "f8ba9e15b4880ebe927fcca796965aef724318876026ea1763308ab520a5dad9",
        "src/utils/frontmatter.ts":
            "ce5940a70851c7b6cc59ecc067aa97e44b310948c098f4d3d97d6e9b7ef31f87",
        "src/tools/impl/memory.ts":
            "eb6b18f7c70e8893f7b2d4456e744aacbd503f30b68a6f9613316e7b2236b994",
        "src/tools/impl/memory-last-edited.ts":
            "8faa44d38f7cb3e9dbe66fcbaf4f10a672079f0ddab648f4b614e353ff8bd622",
        "src/tools/impl/truncation.ts":
            "b31cb78b2d49d3288165e9af9fb21d1ccc715cb5a35d5cc2d6503e961b397894",
        "src/backend/local/system-prompt-compilation.ts":
            "1d1d16434f217acf93c7af1c4c1d8dc6c66b5ff1782260ffeddd947778474a78",
        "src/agent/memory-filesystem.ts":
            "dafd36c49ec70407b8d736695e8e578c498b2977c32449498153b3d29a490ce1",
        "src/skills/builtin/letta/managing-shared-memory/SKILL.md":
            "82b07b6b183e6b0c2cec1233aab4019b6a93e1dc5830ec0615d8768b9290b118",
        "src/permissions/cross-agent-guard.ts":
            "aa9e3c459e49faab70a472e64387cd3cf096769270544f61c2e0acec02131523",
    },
}

INDEX = "MEMORY.md"
MEMORY_MAX_ENTRIES = 10          # LIMITS.MEMORY_MAX_ENTRIES in src/tools/impl/truncation.ts


# ---- front matter (src/utils/frontmatter.ts, parseFrontmatter) -------------------------------
_FM = re.compile(r"^---\n(?:---|([\s\S]*?)\n---)(?:\n([\s\S]*))?$")


def _block_scalar(lines, style, chomping):
    indents = [len(x) - len(x.lstrip()) for x in lines if x.strip()]
    ind = min(indents) if indents else None
    ded = [x[ind:] if x.strip() and ind is not None else "" for x in lines]
    if style == "|":
        value = "\n".join(ded)
    else:
        value, breaks = "", 0
        for line in ded:
            if not line:
                breaks += 1
                continue
            if value:
                value += "\n" * breaks if breaks else " "
            elif breaks:
                value += "\n" * breaks
            value += line
            breaks = 0
        value += "\n" * breaks
    if chomping == "+":
        return value + "\n"
    stripped = value.rstrip("\n")
    return stripped if chomping == "-" else stripped + "\n"


def parse_frontmatter(content):
    """(front matter {key: str or [str]}, body) as Letta Code parses them."""
    text = content.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = _FM.match(text)
    if not m:
        return {}, text
    lines = (m.group(1) or "").split("\n")
    body = m.group(2) or ""
    fm, key, arr = {}, None, []
    i = 0
    while i < len(lines):
        line = lines[i]
        t = line.strip()
        indent = len(line) - len(line.lstrip())
        if indent > 0:
            if indent <= 2 and t.startswith("-") and key:
                arr.append(t[1:].strip())
            i += 1
            continue
        if key:
            fm[key] = arr if arr else ""
            key, arr = None, []
        c = line.find(":")
        if c > 0:
            k, v = line[:c].strip(), line[c + 1:].strip()
            bs = re.match(r"^([|>])([+-]?)$", v)
            if bs:
                j = i + 1
                block = []
                while j < len(lines):
                    b = lines[j]
                    if b.strip() and b == b.lstrip():
                        break
                    block.append(b)
                    j += 1
                fm[k] = _block_scalar(block, bs.group(1), bs.group(2))
                i = j
                continue
            if v:
                fm[k] = v
            else:
                key, arr = k, []
        i += 1
    if key:
        fm[key] = arr if arr else ""
    return fm, body.strip()


def validate_v2(path, content):
    """The memfs-v2 branch of validateMemoryFileFrontmatter (src/memory-frontmatter.ts): the
    errors Letta's pre-commit check would report for this file."""
    lines = content.split("\n")
    if path.split("/")[-1] == INDEX:
        return [f"{path}: MEMORY.md must not have frontmatter"] if lines[0] == "---" else []
    if lines[0] != "---":
        return [f"{path}: missing frontmatter (must start with ---)"]
    try:
        closing = lines.index("---", 1)
    except ValueError:
        return [f"{path}: frontmatter opened but never closed (missing closing ---)"]
    errors, seen = [], set()
    for line in lines[1:closing]:
        if not line:
            continue
        sep = line.find(":")
        key = (line if sep < 0 else line[:sep]).strip(" ")
        value = (line if sep < 0 else line[sep + 1:]).strip(" ")
        if key not in ("name", "description"):
            errors.append(f"{path}: unknown frontmatter key '{key}' (allowed: name description)")
            continue
        if key in seen:
            errors.append(f"{path}: duplicate frontmatter key '{key}'")
        seen.add(key)
        if not value or value in ('""', "''"):
            errors.append(f"{path}: '{key}' must not be empty")
    for key in ("name", "description"):
        if key not in seen:
            errors.append(f"{path}: missing required field '{key}'")
    return errors


# ---- layout (src/agent/memory-format.ts) -----------------------------------------------------
def detect_format(memory_dir):
    return "memfs-v2" if os.path.exists(os.path.join(memory_dir, INDEX)) else "memfs-v1"


def is_core_path(rel, fmt):
    rel = rel.replace("\\", "/")
    if not rel.endswith(".md"):
        return False
    return "/" not in rel if fmt == "memfs-v2" else rel.startswith("system/")


def is_projected_path(rel, all_paths, fmt):
    rel = rel.replace("\\", "/")
    if fmt == "memfs-v1":
        return True
    if rel == "skills" or rel.startswith("skills/"):
        return False
    if "/" not in rel:
        return True
    cur = ""
    for d in rel.split("/")[:-1]:
        cur = f"{cur}/{d}" if cur else d
        if f"{cur}/{INDEX}" not in all_paths:
            return False
    return True


def prompt_reads(paths):
    """(format, the .md paths whose content the system prompt compiler reads), from the list of
    paths in the committed tree (collectCommittedMemoryFiles)."""
    paths = [p for p in paths if p.endswith(".md")]
    fmt = "memfs-v2" if INDEX in paths else "memfs-v1"
    allp = set(paths)
    out = [p for p in paths if fmt == "memfs-v1" or is_core_path(p, fmt) or
           (re.match(r"^[^/]+/MEMORY\.md$", p) and is_projected_path(p, allp, fmt))]
    return fmt, sorted(out)


def projection_v2(paths):
    """The parts of renderRootMemoryProjection: core labels (root files but MEMORY.md, rendered
    with their bodies), whether the root index is rendered, and the <deferred-memory>
    directories (first-level indexes, projected, not skills/)."""
    paths = [p for p in paths if p.endswith(".md")]
    allp = set(paths)
    core = sorted(p[:-3] for p in paths if is_core_path(p, "memfs-v2") and p != INDEX)
    deferred = sorted(p[:-len("/MEMORY.md")] for p in paths
                      if re.match(r"^[^/]+/MEMORY\.md$", p) and not p.startswith("skills/")
                      and is_projected_path(p, allp, "memfs-v2"))
    return {"core": core, "root_index": INDEX in allp, "deferred": deferred}


# ---- the Memory(path) tool on a directory (src/tools/impl/memory.ts) -------------------------
def description(content, index=False):
    fm, body = parse_frontmatter(content)
    v = fm.get("description")
    if isinstance(v, str) and v.strip():
        return v.strip()
    if not index:
        return None
    for block in re.split(r"\n\s*\n", body):
        t = block.strip()
        if not t or re.match(r"^(#|[-*+] |\d+\. |\||```|<)", t):
            continue
        para = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"\s*\n\s*", " ", t))
        return para[:297] + "..." if len(para) > 300 else para
    return None


def latest_mtime(path):
    """latestMemoryMtime: the newest mtime of the files at or below path, hidden names skipped;
    entries that cannot be read are skipped, as Letta's catch does."""
    latest, pending = 0, [path]
    while pending:
        cur = pending.pop()
        try:
            st = os.lstat(cur)
        except OSError:
            continue
        if os.path.isfile(cur) and not os.path.islink(cur):
            latest = max(latest, st.st_mtime_ns)
        elif os.path.isdir(cur) and not os.path.islink(cur):
            try:
                pending += [os.path.join(cur, n) for n in os.listdir(cur) if not n.startswith(".")]
            except OSError:
                pass
    return latest


def _read(path, limit=1 << 20):
    with open(path, "rb") as f:
        return f.read(limit).decode("utf-8", "replace")


def listing(memory_dir, rel):
    """The entries Memory(rel) shows for a directory: [(kind, path, description)], at most
    MEMORY_MAX_ENTRIES, newest edit first, ties by name (renderDirectory). Outside a git
    repository, as here, the edit time is latest_mtime."""
    full = os.path.join(memory_dir, rel)
    shown = []
    for name in os.listdir(full):
        p = os.path.join(full, name)
        if name.startswith(".") or not (os.path.isdir(p) or (os.path.isfile(p) and name != INDEX)):
            continue
        shown.append((-latest_mtime(p), name))
    shown.sort()
    out = []
    for _, name in shown[:MEMORY_MAX_ENTRIES]:
        p = os.path.join(full, name)
        isdir = os.path.isdir(p)
        desc = None
        if isdir or name.endswith(".md"):
            try:
                desc = description(_read(os.path.join(p, INDEX) if isdir else p), isdir)
            except OSError:
                pass
        out.append(("directory" if isdir else "file", f"{rel}/{name}", desc))
    return out


# ---- the scenario's searches, done Letta's way -------------------------------------------------
def search_dir(space_dir, sub, prefix, limit):
    """List sub/ of a space as Memory(sub) does, read every memory file, parse its front matter
    and keep those whose description starts with prefix; newest first, ties by name (Letta's
    listing order), at most limit. Returns ([sub/<file>], err): a directory the caller cannot
    open answers EACCES; a file it cannot read is skipped, as Letta's catch skips it."""
    full = os.path.join(space_dir, sub)
    try:
        names = os.listdir(full)
    except OSError as e:
        return [], _code(e)
    hits = []
    for name in names:
        if name.startswith(".") or name == INDEX or not name.endswith(".md"):
            continue
        p = os.path.join(full, name)
        try:
            fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            st = os.fstat(fd)
            text = os.read(fd, 1 << 20).decode("utf-8", "replace")
        except OSError:
            continue
        finally:
            os.close(fd)
        d = description(text)
        if d is not None and d.startswith(prefix):
            hits.append((-st.st_mtime_ns, name))
    hits.sort()
    return [f"{sub}/{n}" for _, n in hits[:limit]], None


def _code(e):
    import errno
    return errno.errorcode.get(e.errno, str(e.errno))
