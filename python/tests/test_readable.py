# SPDX-License-Identifier: LGPL-2.1-or-later
"""moobfs.Domain.readable and Scope.readable (ADR-0067 step 1, journal 0413) on a plain
directory, without the module: one bit per candidate with open(2)'s semantics, the names that
are False by their form, the batch limit, the argument errors, the operational errors that
refuse the call, and terms read through the opened descriptor. Runs where the library runs;
openat2(2), user extended attributes and a second uid are Linux's (the last one needs root) and
are skipped elsewhere, where the component walk answers. The module's own behaviour is not
involved: readable() never asks the kernel's index."""
import errno
import os
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, __file__.rsplit("/tests/", 1)[0] + "/src")

import moobfs  # noqa: E402
from moobfs import Domain, Term, Value  # noqa: E402
from moobfs import _uapi as u  # noqa: E402
from moobfs import readable as rd  # noqa: E402
from moobfs import scope as sm  # noqa: E402

LINUX = sys.platform.startswith("linux")
ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
METHODS = ("open", "access")
NOBODY = 65534


def write(path, data=b"x", mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, mode)


def open_fds():
    for d in ("/proc/self/fd", "/dev/fd"):
        if os.path.isdir(d):
            return len(os.listdir(d))
    return None


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.d = os.path.join(self.tmp, "dom")
        write(os.path.join(self.d, "f"))
        write(os.path.join(self.d, "sub", "g"))
        write(os.path.join(self.tmp, "outside"))
        self.dom = Domain(self.d, backend="scan")

    def tearDown(self):
        for root, dirs, _ in os.walk(self.tmp):
            for x in dirs:
                os.chmod(os.path.join(root, x), 0o755)
        shutil.rmtree(self.tmp)

    def both(self, names, **kw):
        """readable() by both methods, which must agree; the answer."""
        got = [self.dom.readable(names, method=m, **kw) for m in METHODS]
        self.assertEqual(got[0], got[1], names)
        return got[0]


class Bits(Base):
    def test_readable_absent_and_order(self):
        self.assertEqual(self.both(["f", "nope", "sub/g", "f", "sub/nope", "nodir/x"]),
                         [True, False, True, True, False, False])

    def test_empty_list_touches_nothing(self):
        self.assertEqual(Domain(os.path.join(self.tmp, "gone"), backend="scan").readable([]), [])

    def test_names_as_bytes_and_pathlike(self):
        import pathlib
        self.assertEqual(self.both([b"f", pathlib.PurePosixPath("sub/g")]), [True, True])

    def test_generator_accepted(self):
        self.assertEqual(self.dom.readable(n for n in ("f", "x")), [True, False])

    @unittest.skipIf(ROOT, "root reads every file")
    def test_denied_file_is_false_like_absent(self):
        os.chmod(os.path.join(self.d, "f"), 0o000)
        self.assertEqual(self.both(["f", "nope"]), [False, False])

    @unittest.skipIf(ROOT, "root searches every directory")
    def test_unsearchable_directory(self):
        os.chmod(os.path.join(self.d, "sub"), 0o600)
        self.assertEqual(self.both(["sub/g"]), [False])

    @unittest.skipIf(ROOT, "root lists every directory")
    def test_search_only_directory_is_enough(self):
        """open(2)'s semantics (ADR-0067 decision 2): search, not read, on the directories."""
        os.chmod(os.path.join(self.d, "sub"), 0o311)
        self.assertEqual(self.both(["sub/g"]), [True])

    def test_not_a_regular_file(self):
        os.mkfifo(os.path.join(self.d, "fifo"))
        self.assertEqual(self.both(["sub", "fifo", "."]), [False, False, False])

    def test_symbolic_links_are_false(self):
        os.symlink("f", os.path.join(self.d, "lf"))
        os.symlink("sub", os.path.join(self.d, "ld"))
        os.symlink("..", os.path.join(self.d, "up"))
        os.symlink(os.path.join(self.tmp, "outside"), os.path.join(self.d, "abs"))
        self.assertEqual(self.both(["lf", "ld/g", "up/outside", "abs"]),
                         [False, False, False, False])

    def test_names_false_by_form(self):
        """Absolute, empty, ".", ".." and empty components, NUL, too long: False even when
        they would name a readable file."""
        long = "a" * (rd.PATH_MAX_BYTES + 1)
        names = [os.path.join(self.tmp, "outside"), "../outside", "sub/../f", "./f", "f/",
                 "sub//g", "", "f\0", long]
        self.assertEqual(self.both(names), [False] * len(names))

    def test_form_rule(self):
        """The rule on names alone, before any system call: on Linux RESOLVE_BENEATH and on the
        component walk an empty first component (ENOENT) would also refuse most of these."""
        for bad in ("/etc/passwd", os.path.join(self.tmp, "outside"), "../x", "a/../b", "./f",
                    ".", "..", "f/", "a//b", "", "f\0", "n" * (rd.PATH_MAX_BYTES + 1)):
            self.assertIsNone(rd._name(bad), repr(bad))
        for good in ("f", "sub/g", "a.b/..c/...", b"\xff", "n" * rd.PATH_MAX_BYTES):
            self.assertIsNotNone(rd._name(good), repr(good))

    def test_escape_by_dotdot(self):
        self.assertEqual(self.both(["../outside"]), [False])

    def test_absolute_path_is_false(self):
        self.assertEqual(self.both([os.path.join(self.tmp, "outside")]), [False])

    def test_longest_name_allowed(self):
        name = "n" * rd.PATH_MAX_BYTES
        self.assertEqual(self.both([name]), [False])      # absent, but not refused by form
        self.assertIsNotNone(rd._name(name))
        self.assertIsNone(rd._name(name + "n"))

    def test_no_descriptor_left_open(self):
        before = open_fds()
        if before is None:
            self.skipTest("no descriptor list here")
        self.both(["f", "sub/g", "sub/x", "nodir/x", "nodir/y", "sub"])
        self.assertEqual(open_fds(), before)


class Arguments(Base):
    def test_limit(self):
        self.assertEqual(len(self.dom.readable(["x"] * rd.MAX_CANDIDATES)), rd.MAX_CANDIDATES)
        self.assertEqual(rd.MAX_CANDIDATES, 4096)
        with self.assertRaises(ValueError):
            self.dom.readable(["x"] * (rd.MAX_CANDIDATES + 1))

    def test_limit_does_not_drain_an_endless_iterable(self):
        import itertools
        with self.assertRaises(ValueError):
            self.dom.readable(itertools.repeat("x"))

    def test_one_name_instead_of_a_list(self):
        for one in ("f", b"f", __import__("pathlib").PurePosixPath("f")):
            with self.assertRaises(TypeError, msg=repr(one)):
                self.dom.readable(one)

    def test_bad_candidates_and_terms(self):
        for bad in ([1], [None], ["f", 2.0], None, 5):
            with self.assertRaises(TypeError, msg=repr(bad)):
                self.dom.readable(bad)
        with self.assertRaises(TypeError):
            self.dom.readable(["f"], terms=["kind == a"])
        with self.assertRaises(TypeError):
            self.dom.readable(["f"], terms=Term("a", "exists"))
        with self.assertRaises(ValueError):
            self.dom.readable(["f"], terms=[Term("a", "exists")] * 5)
        with self.assertRaises(ValueError):
            self.dom.readable(["f"], terms=[Term("a", "exists")], method="access")
        with self.assertRaises(ValueError):
            self.dom.readable(["f"], method="faccessat")

    def test_domain_directory_errors_raise(self):
        with self.assertRaises(FileNotFoundError):
            Domain(os.path.join(self.tmp, "gone"), backend="scan").readable(["f"])
        with self.assertRaises(NotADirectoryError):
            Domain(os.path.join(self.tmp, "outside"), backend="scan").readable(["f"])

    def test_operational_error_refuses_the_call(self):
        for e in (errno.EIO, errno.EMFILE, errno.ENOMEM):
            with mock.patch.object(rd, "_open_beneath", side_effect=OSError(e, "x")):
                with self.assertRaises(OSError) as cm:
                    self.dom.readable(["f", "sub/g"])
                self.assertEqual(cm.exception.errno, e)
            with mock.patch.object(rd.os, "stat", side_effect=OSError(e, "x")):
                with self.assertRaises(OSError) as cm:
                    self.dom.readable(["f"], method="access")
                self.assertEqual(cm.exception.errno, e)

    def test_candidate_errors_are_false(self):
        for e in (errno.ENOENT, errno.EACCES, errno.ELOOP, errno.EXDEV, errno.ESTALE):
            with mock.patch.object(rd, "_open_beneath", side_effect=OSError(e, "x")):
                self.assertEqual(self.dom.readable(["f"]), [False], errno.errorcode[e])


class AccessMethod(Base):
    def test_name_on_another_device_is_false(self):
        """Something mounted on the name itself (a device number other than its parent's)."""
        real = os.stat

        def moved(path, *a, **kw):
            st = real(path, *a, **kw)
            if path == b"f":
                st = os.stat_result((st[0], st[1], st[2] + 1) + tuple(st[3:]))
            return st
        self.assertEqual(self.dom.readable(["f"], method="access"), [True])
        with mock.patch.object(rd.os, "stat", side_effect=moved):
            self.assertEqual(self.dom.readable(["f", "sub/g"], method="access"), [False, True])

    @unittest.skipIf(ROOT, "root searches every directory")
    def test_parent_reached_once_and_unreachable_parent(self):
        os.chmod(os.path.join(self.d, "sub"), 0o600)
        with mock.patch.object(rd, "_open_beneath", wraps=rd._open_beneath) as ob:
            self.assertEqual(self.dom.readable(["sub/g", "sub/h", "f"], method="access"),
                             [False, False, True])
        self.assertEqual(ob.call_count, 1)


class Walk(Base):
    """The component walk used where openat2(2) is not offered."""

    def test_device_checked_at_each_step_and_at_the_file(self):
        fd = os.open(self.d, rd.DIR_FLAGS)
        try:
            dev = os.fstat(fd).st_dev
            with mock.patch.object(sm, "_openat2_works", False):
                for name in (b"f", b"sub/g"):
                    os.close(rd._open_beneath(fd, dev, name, rd._FILE_FLAGS))
                    with self.assertRaises(OSError, msg=name) as cm:
                        rd._open_beneath(fd, dev + 1, name, rd._FILE_FLAGS)
                    self.assertEqual(cm.exception.errno, errno.EXDEV)
        finally:
            os.close(fd)

    def test_walk_answers_like_openat2(self):
        os.symlink("sub", os.path.join(self.d, "ld"))
        names = ["f", "sub/g", "ld/g", "../outside", "sub", "nope"]
        with mock.patch.object(sm, "_openat2_works", False):
            self.assertEqual(self.both(names), [True, True, False, False, False, False])


class Terms(Base):
    """Terms read with fgetxattr through the opened descriptor (stubbed where the platform has
    no user extended attributes)."""

    def attrs(self, table):
        def get(fd, name):
            got = table.get(name)
            if isinstance(got, int):
                raise OSError(got, os.strerror(got))
            if got is None:
                raise OSError(errno.ENODATA, "no data")
            return got
        return mock.patch.object(rd, "_getxattr", side_effect=get)

    def test_match_mismatch_absent_raw(self):
        kind = u.PREFIX + "kind"
        with self.attrs({kind: Value.of("fact").encode()}):
            self.assertEqual(self.dom.readable(["f", "nope"], [Term("kind", "==", "fact")]),
                             [True, False])
            self.assertEqual(self.dom.readable(["f"], [Term("kind", "==", "episode")]), [False])
            self.assertEqual(self.dom.readable(["f"], [Term("topic", "exists")]), [False])
            self.assertEqual(self.dom.readable(["f"], [Term("topic", "==", "x",
                                                            missing_ok=True)]), [True])
        with self.attrs({kind: Value.of(b"fact").encode()}):
            self.assertEqual(self.dom.readable(["f"], [Term("kind", "exists")]), [False])

    def test_refused_attribute_is_false_even_if_missing_is_ok(self):
        """A match only where the value could be read (ADR-0067 section 2)."""
        with self.attrs({u.PREFIX + "kind": errno.EACCES}):
            self.assertEqual(self.dom.readable(["f"], [Term("kind", "==", "a",
                                                            missing_ok=True)]), [False])

    def test_attribute_io_error_refuses_the_call(self):
        with self.attrs({u.PREFIX + "kind": errno.EIO}):
            with self.assertRaises(OSError):
                self.dom.readable(["f"], [Term("kind", "exists")])

    @unittest.skipUnless(hasattr(os, "setxattr"), "user extended attributes are Linux's")
    def test_real_attributes(self):
        try:
            moobfs.set_attr(os.path.join(self.d, "f"), "kind", "fact")
        except OSError:
            self.skipTest("no user extended attributes on this filesystem")
        self.assertEqual(self.dom.readable(["f", "sub/g"], [Term("kind", "==", "fact")]),
                         [True, False])


class OnAScope(Base):
    def test_relative_to_the_descriptor(self):
        sc = moobfs.Scope(os.path.join(self.d, "sub"), info={"flags": u.FLAG_DOMAINS})
        try:
            os.rename(os.path.join(self.d, "sub"), os.path.join(self.d, "moved"))
            self.assertEqual(sc.readable(["g", "../f", "nope"]), [True, False, False])
            self.assertEqual(sc.readable(["g"], method="access"), [True])
            self.assertIsNone(sc.detected)        # no check(): not a query
        finally:
            sc.close()
        with self.assertRaises(ValueError):
            sc.readable(["g"])


@unittest.skipUnless(LINUX, "openat2(2) and O_PATH are Linux's")
class Linux(Base):
    def test_openat2_in_use(self):
        fd = os.open(self.d, rd.DIR_FLAGS)
        try:
            got = sm.openat2_beneath(fd, "f", os.O_RDONLY)
            if got is None:
                self.skipTest("openat2 not offered here")
            os.close(got)
        finally:
            os.close(fd)
        os.symlink("..", os.path.join(self.d, "up"))
        self.assertEqual(self.both(["up/outside", "../outside", "f"]), [False, False, True])

    def test_equal_to_an_open_oracle(self):
        """Every name of a small tree, opened by the test itself with O_NOFOLLOW below the
        directory; the oracle applies the name rules and the regular-file rule."""
        os.symlink("f", os.path.join(self.d, "lf"))
        os.mkdir(os.path.join(self.d, "closed"), 0o700)
        write(os.path.join(self.d, "closed", "h"), mode=0o600)
        names = ["f", "lf", "sub", "sub/g", "closed/h", "nope", "sub/nope"]
        want = []
        for n in names:
            try:
                fd = os.open(os.path.join(self.d, n), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except OSError:
                want.append(False)
                continue
            want.append(stat.S_ISREG(os.fstat(fd).st_mode))
            os.close(fd)
        self.assertEqual(self.both(names), want)

    @unittest.skipUnless(ROOT, "needs root to become another uid")
    def test_as_another_uid(self):
        """The bit is the calling process's: nobody reads the world-readable file only, and
        not the one whose directory it may only list."""
        os.chmod(self.tmp, 0o755)
        write(os.path.join(self.d, "private"), mode=0o600)
        os.chmod(os.path.join(self.d, "sub"), 0o744)            # list, no search for others
        names = ["f", "private", "sub/g"]
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r)
            try:
                os.setgroups([])
                os.setgid(NOBODY)
                os.setuid(NOBODY)
                out = [Domain(self.d, backend="scan").readable(names, method=m)
                       for m in METHODS]
                os.write(w, repr(out).encode())
            finally:
                os._exit(0)
        os.close(w)
        got = os.read(r, 4096).decode()
        os.close(r)
        os.waitpid(pid, 0)
        self.assertEqual(got, repr([[True, False, False]] * 2))
        self.assertEqual(self.both(names), [True, True, True])   # root


if __name__ == "__main__":
    unittest.main()
