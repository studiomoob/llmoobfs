#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fetch, or check, the model files of mem0's ranking option (journal 0407): every file of
mem0-rank-models.txt, from its pinned revision, into a Hugging Face cache layout that fastembed
reads offline (FASTEMBED_CACHE_PATH, HF_HUB_OFFLINE=1):

    python3 -I bench/memory-frameworks/mem0_rank_fetch.py CACHE_DIR           (network)
    python3 -I bench/memory-frameworks/mem0_rank_fetch.py --check CACHE_DIR   (no network)

Files are fetched one by one from https://huggingface.co/<repo>/resolve/<revision>/<path>;
Hugging Face's listing API, which fastembed's own download calls and which answered 429 to the
test host on 2026-12-31, is not used. Each file is written to a temporary name, checked against
its SHA-256, then renamed. A file already in place is kept if its SHA-256 matches and refused
otherwise: nothing is overwritten. --check verifies every file and each repository's
refs/main without fetching anything. Standard library only.
"""
import argparse
import hashlib
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIST = os.path.join(HERE, "mem0-rank-models.txt")


def entries(path=LIST):
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                repo, rev, rel, sha = line.split()
                out.append((repo, rev, rel, sha))
    return out


def repo_dir(cache, repo):
    return os.path.join(cache, "models--" + repo.replace("/", "--"))


def target(cache, repo, rev, rel):
    return os.path.join(repo_dir(cache, repo), "snapshots", rev, *rel.split("/"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def check(cache, rows):
    bad = []
    for repo, rev, rel, sha in rows:
        p = target(cache, repo, rev, rel)
        if not os.path.isfile(p) or sha256(p) != sha:
            bad.append(f"{repo} {rel}")
    for repo, rev in sorted({(r[0], r[1]) for r in rows}):
        ref = os.path.join(repo_dir(cache, repo), "refs", "main")
        if not os.path.isfile(ref) or open(ref).read().strip() != rev:
            bad.append(f"{repo} refs/main")
    return bad


def fetch(cache, rows, opener=urllib.request.urlopen):
    got = kept = 0
    for repo, rev, rel, sha in rows:
        p = target(cache, repo, rev, rel)
        if os.path.exists(p):
            if sha256(p) != sha:
                raise SystemExit(f"{p} exists with another SHA-256; not overwritten")
            kept += 1
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".part"
        if os.path.exists(tmp):
            raise SystemExit(f"{tmp} exists; remove it first")
        url = f"https://huggingface.co/{repo}/resolve/{rev}/{rel}"
        with opener(url, timeout=120) as r, open(tmp, "xb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        if sha256(tmp) != sha:
            os.unlink(tmp)
            raise SystemExit(f"{url}: SHA-256 differs from mem0-rank-models.txt")
        os.rename(tmp, p)
        got += 1
    for repo, rev in sorted({(r[0], r[1]) for r in rows}):
        ref = os.path.join(repo_dir(cache, repo), "refs", "main")
        os.makedirs(os.path.dirname(ref), exist_ok=True)
        if os.path.exists(ref):
            if open(ref).read().strip() != rev:
                raise SystemExit(f"{ref} names another revision; not overwritten")
        else:
            with open(ref, "x") as f:
                f.write(rev)
    return got, kept


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="verify only, no network")
    ap.add_argument("cache")
    a = ap.parse_args(argv)
    rows = entries()
    if a.check:
        bad = check(a.cache, rows)
        print("MEM0_RANK_CACHE_OK" if not bad else "MEM0_RANK_CACHE_BAD: " + ", ".join(bad))
        return 1 if bad else 0
    got, kept = fetch(a.cache, rows)
    bad = check(a.cache, rows)
    print(f"fetched {got}, kept {kept}; " + ("MEM0_RANK_CACHE_OK" if not bad else
                                            "MEM0_RANK_CACHE_BAD: " + ", ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
