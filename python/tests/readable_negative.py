#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Negative rounds of test_readable.py (ADR-0067 step 1, journal 0413): each round copies python/
to a temporary directory, removes one safety property from moobfs/readable.py, runs
test_readable there against the copy and prints which tests failed. Every round must fail; the
exit status is 1 when one passes. Standard library only:

    python3 -s -B python/tests/readable_negative.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

PY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # python/
FORM = 'if any(p in (b"", b".", b"..") for p in b.split(b"/")):'

# (label, text in readable.py, its replacement)
ROUNDS = [
    ("N1 '.' and '..' components accepted", FORM,
     'if any(p in (b"",) for p in b.split(b"/")):'),
    ("N2 absolute names and empty components accepted", FORM,
     'if any(p in (b".", b"..") for p in b.split(b"/")):'),
    ("N3 the walk follows symbolic links",
     "_STEP_FLAGS = _O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC",
     "_STEP_FLAGS = _O_PATH | os.O_DIRECTORY | os.O_CLOEXEC"),
    ("N4 the batch limit not enforced",
     "    if len(cands) > MAX_CANDIDATES:\n", "    if False:\n"),
    ("N5 one name accepted as the list",
     "    if isinstance(paths, (str, bytes, os.PathLike)):\n        raise",
     "    if False:\n        raise"),
    ("N6 not only regular files",
     "        if not stat.S_ISREG(os.fstat(fd).st_mode):\n            return False\n", ""),
    ("N7 an attribute the caller may not read taken as absent",
     "_REFUSED = frozenset((errno.EACCES, errno.EPERM))",
     "_REFUSED = frozenset()\n_ABSENT = _ABSENT | {errno.EACCES, errno.EPERM}"),
    ("N8 the walk does not compare the file's device",
     "        if os.fstat(fd).st_dev != dev:\n            os.close(fd)\n            raise",
     "        if False:\n            os.close(fd)\n            raise"),
    ("N9 operational errors taken as False",
     "errno.EOVERFLOW, errno.ETXTBSY))",
     "errno.EOVERFLOW, errno.ETXTBSY, errno.EIO, errno.EMFILE, errno.ENOMEM))"),
    ("N10 access: the name's device not compared with its parent's",
     "if not stat.S_ISREG(st.st_mode) or st.st_dev != pdev:",
     "if not stat.S_ISREG(st.st_mode):"),
]


def one_round(label, old, new, work):
    """True when test_readable failed with the property removed."""
    shutil.copytree(PY, work, ignore=shutil.ignore_patterns("__pycache__", "build",
                                                            "*.egg-info"))
    path = os.path.join(work, "src", "moobfs", "readable.py")
    with open(path) as f:
        src = f.read()
    if src.count(old) != 1:
        raise SystemExit(f"{label}: the text to replace is not in readable.py once")
    with open(path, "w") as f:
        f.write(src.replace(old, new))
    env = dict(os.environ, MOOBFS_TEST_INSTALLED="1", PYTHONPATH=os.path.join(work, "src"))
    r = subprocess.run([sys.executable, "-s", "-B", "-m", "unittest", "test_readable"],
                       cwd=os.path.join(work, "tests"), env=env, capture_output=True,
                       text=True)
    fails = re.findall(r"^(?:FAIL|ERROR): (\S+) \(test_readable\.(\S+?)\.\1\)", r.stderr, re.M)
    last = r.stderr.strip().splitlines()[-1]
    print(f"{label}: {last}; failed: " + ", ".join(f"{c}.{t}" for t, c in fails))
    return r.returncode != 0


def main():
    passed = 0
    for label, old, new in ROUNDS:
        tmp = tempfile.mkdtemp()
        try:
            passed += not one_round(label, old, new, os.path.join(tmp, "python"))
        finally:
            shutil.rmtree(tmp)
    if passed:
        print(f"{passed} round(s) passed: a property is not tested")
    return 1 if passed else 0


if __name__ == "__main__":
    sys.exit(main())
