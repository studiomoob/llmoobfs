# SPDX-License-Identifier: GPL-2.0-only
"""Checks shared by the G6 guest launchers (libvirt and virtme-ng, ADR-0044).

Each check raises RuntimeError with the caller's refusal prefix; none writes anything.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess


ASSETS = Path("/opt/g5-0197")
EXPECTED = {
    "data/longmemeval_s_cleaned.json":
        "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442",
    "model/model.safetensors":
        "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
}
MANIFEST_SHA256 = "e97f0d1e87ce9a484fa8259b964e7212e3cafb89a925e30479379cf4fcb497a0"
VENV_PACKAGES_SHA256 = "74ffa9c22ba445941c9cb07cadbc56351995a1a568ae6d23d78b41615b6e05ab"
PYTHON_VERSION = "Python 3.13.5"
PACKAGES = {
    "torch": "2.14.1+cpu", "sentence-transformers": "6.2.0",
    "transformers": "5.20.2", "tokenizers": "0.23.3",
    "numpy": "2.5.4", "huggingface_hub": "2.3.0",
}


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_source(repo, commit, refused):
    """The checkout is exactly COMMIT with no tracked change."""
    # The guest runs as root over a checkout another user owns (a virtme-ng guest shares the
    # host's tree), so name this one checkout as safe instead of failing on its ownership.
    git = ("git", "-c", f"safe.directory={repo}", "-C", str(repo))
    if output(*git, "rev-parse", "HEAD") != commit:
        raise RuntimeError(f"{refused}: source commit mismatch")
    for args in (("diff", "--quiet", "--"), ("diff", "--cached", "--quiet", "--")):
        if subprocess.run([*git, *args], check=False).returncode:
            raise RuntimeError(f"{refused}: tracked source modified")


def check_python(refused, assets=ASSETS):
    """The pinned G5 interpreter and its complete package list; returns its path."""
    python = assets / "venv/bin/python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise RuntimeError(f"{refused}: pinned G5 Python unavailable")
    if output(str(python), "--version") != PYTHON_VERSION:
        raise RuntimeError(f"{refused}: G5 Python version changed")
    version_code = ("import json, importlib.metadata as m; "
                    "print(json.dumps({n: m.version(n) for n in "
                    + repr(list(PACKAGES)) + "}))")
    if json.loads(output(str(python), "-c", version_code)) != PACKAGES:
        raise RuntimeError(f"{refused}: G5 package versions changed")
    packages_path = assets / "venv-packages.json"
    if not packages_path.is_file() or digest(packages_path) != VENV_PACKAGES_SHA256:
        raise RuntimeError(f"{refused}: G5 package manifest missing or changed")
    full_version_code = ("import json, importlib.metadata as m; "
                         "print(json.dumps(sorted([{'name': d.metadata['Name'], "
                         "'version': d.version} for d in m.distributions()], "
                         "key=lambda x: x['name'].lower())))")
    if json.loads(output(str(python), "-c", full_version_code)) != \
            json.loads(packages_path.read_text()):
        raise RuntimeError(f"{refused}: G5 package environment changed")
    return python


def check_assets(refused, assets=ASSETS, manifest_sha256=MANIFEST_SHA256, expected=EXPECTED):
    """The dataset, the weights and the whole model file set; returns their hashes."""
    manifest_path = assets / "manifest.json"
    if not manifest_path.is_file() or digest(manifest_path) != manifest_sha256:
        raise RuntimeError(f"{refused}: G5 asset manifest missing or changed")
    manifest = json.loads(manifest_path.read_text())
    if manifest["dataset"]["sha256"] != expected["data/longmemeval_s_cleaned.json"] or \
            manifest["model_files"]["model.safetensors"]["sha256"] != \
            expected["model/model.safetensors"]:
        raise RuntimeError(f"{refused}: G5 manifest pins differ")
    hashes = {}
    for rel, want in expected.items():
        path = assets / rel
        if not path.is_file():
            raise RuntimeError(f"{refused}: pinned G5 asset missing: {rel}")
        hashes[rel] = digest(path)
        if hashes[rel] != want:
            raise RuntimeError(f"{refused}: pinned G5 asset changed: {rel}")
    model = assets / "model"
    entries = list(model.rglob("*"))
    if any(p.is_symlink() for p in entries):
        raise RuntimeError(f"{refused}: unexpected G5 model symlink")
    files = {str(p.relative_to(model)) for p in entries if p.is_file()}
    if files != set(manifest["model_files"]):
        raise RuntimeError(f"{refused}: G5 model file set changed")
    for rel, record in manifest["model_files"].items():
        if digest(model / rel) != record["sha256"]:
            raise RuntimeError(f"{refused}: G5 model file changed: {rel}")
    return hashes
