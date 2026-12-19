#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Rewrites a source distribution (.tar.gz) so that two builds of the same tree give the same
bytes (ADR-0059, journal 0359).

setuptools writes the sdist with each file's own modification time, the builder's uid and gid,
and the current time in the gzip header, so two builds of one commit differ. This keeps every
member's name, type, content and permission bits, and sets: members sorted by name; mtime
SOURCE_DATE_EPOCH; uid and gid 0 with empty owner names; modes 0644 for files and 0755 for
directories and executable files; the gzip header's mtime SOURCE_DATE_EPOCH and no file name.
Only regular files and directories are accepted. The file is replaced in one rename.

Usage: SOURCE_DATE_EPOCH=<seconds> scripts/sdist-normalize.py dist/<name>-<version>.tar.gz
"""
import gzip
import io
import os
import sys
import tarfile


def normalize(path, epoch):
    with tarfile.open(path, "r:gz") as src:
        members = []
        for m in src.getmembers():
            if not (m.isfile() or m.isdir()):
                raise SystemExit(f"{path}: {m.name}: neither a file nor a directory")
            data = src.extractfile(m).read() if m.isfile() else None
            members.append((m, data))
    members.sort(key=lambda md: md[0].name)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as dst:
        for m, data in members:
            info = tarfile.TarInfo(m.name)
            info.type = m.type
            info.mtime = epoch
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o755 if m.isdir() or m.mode & 0o111 else 0o644
            if m.isfile():
                info.size = len(data)
                dst.addfile(info, io.BytesIO(data))
            else:
                dst.addfile(info)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=epoch, compresslevel=9) as gz:
            gz.write(raw.getvalue())
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def main(argv):
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if not epoch or not epoch.isdigit() or len(argv) < 2:
        print(__doc__.rsplit("Usage: ", 1)[1].strip(), file=sys.stderr)
        return 2
    for path in argv[1:]:
        if not path.endswith(".tar.gz"):
            print(f"{path}: not a .tar.gz", file=sys.stderr)
            return 2
        normalize(path, int(epoch))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
