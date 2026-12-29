# SPDX-License-Identifier: LGPL-2.1-or-later
"""moobfs.Scope without the module (roadmap E14, ADR-0054, spec-query-v2 section 4.7): the
request flag, the detection of an older module, the errors, the descriptor held instead of the
path, the results' paths and find's cursor bound to the scope. The ioctl is a fake that records
each request and answers from a table; the real module is python/tests/kernel_equal.py."""
import ctypes
import errno
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, __file__.rsplit("/tests/", 1)[0] + "/src")

import moobfs  # noqa: E402
from moobfs import Order, Term, Value  # noqa: E402
from moobfs import _uapi as u  # noqa: E402
from moobfs import forms  # noqa: E402
from moobfs import query as qm  # noqa: E402
from moobfs import scope as sm  # noqa: E402

NEW = {"flags": u.FLAG_DOMAINS | u.FLAG_QUERY_SCOPED}
OLD = {"flags": u.FLAG_DOMAINS}


class FakeIoctl:
    """Records (fd, request, flags of each request) and answers QUERY2, QUERY2_BATCH and
    QUERY3 with the paths in answers (inodes from inos, else each its index + 1), or raises
    error; errors, a list, gives the error of each call in turn (None: answer)."""

    def __init__(self, answers=("a", "b/c"), error=None, query3=True, inos=None, errors=None,
                 hold=None):
        self.answers, self.error, self.query3 = list(answers), error, query3
        self.inos = list(inos) if inos else [i + 1 for i in range(len(self.answers))]
        self.errors = list(errors) if errors is not None else None
        self.hold = hold            # (started, release) events: the call waits for release
        self.calls = []

    def _fill(self, q, results, size):
        buf = (size * q.limit).from_address(results)
        n = min(len(self.answers), q.limit)
        for i, p in enumerate(self.answers[:n]):
            raw = p.encode()
            buf[i].ino, buf[i].path_len = self.inos[i], len(raw)
            buf[i].path = raw
        q.count, q.truncated = n, 0

    def __call__(self, fd, request, arg):
        if request == u.IOC_QUERY2:
            self.calls.append((fd, "QUERY2", [arg.flags]))
        elif request == u.IOC_QUERY2_BATCH:
            qs = (u.Query2 * arg.nqueries).from_address(arg.queries)
            self.calls.append((fd, "BATCH", [x.flags for x in qs]))
        elif request == u.IOC_QUERY3:
            self.calls.append((fd, "QUERY3", [arg.base.flags]))
            if not self.query3:
                raise OSError(errno.EINVAL, "no QUERY3")
        else:
            raise OSError(errno.ENOTTY, "not a query")
        if self.hold is not None:
            self.hold[0].set()
            self.hold[1].wait(10)
        err = self.errors.pop(0) if self.errors else self.error
        if err is not None:
            raise OSError(err, os.strerror(err))
        if request == u.IOC_QUERY2:
            self._fill(arg, arg.results, u.Result)
        elif request == u.IOC_QUERY2_BATCH:
            for x in qs:
                self._fill(x, x.results, u.Result)
        else:
            self._fill(arg.base, arg.base.results, u.Result3)
            arg.values_used = 0
            buf = (u.Result3 * arg.base.limit).from_address(arg.base.results)
            vals = (ctypes.c_uint8 * arg.values_size).from_address(arg.values)
            off = 0
            for r in buf[:arg.base.count]:      # every projected value absent
                r.values_off, r.values_len = off, 4 * arg.nproj
                for _ in range(arg.nproj):
                    vals[off] = u.VALUE_ABSENT
                    off += 4
            arg.values_used = off


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="moobfs-scope-")
        self.s = os.path.join(self.tmp, "dom", "notes")
        os.makedirs(os.path.join(self.s, "b"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_with(self, fake, fn, info_near=None):
        with mock.patch.object(qm.fcntl, "ioctl", fake), \
                mock.patch.object(sm, "info_near", return_value=info_near):
            return fn()


class Flag(Base):
    def test_every_request_is_flagged(self):
        fake = FakeIoctl()
        with moobfs.Scope(self.s, info=NEW) as sc:
            got = self.run_with(fake, lambda: sc.query(Term("kind", "==", "note")))
            self.assertEqual(got, [qm.Match("a", 1), qm.Match("b/c", 2)])
            self.run_with(fake, lambda: sc.batch([([Term("a", "exists")], None)] * 3))
            self.run_with(fake, lambda: sc.query(Term("a", "exists"), values=["a"]))
            self.run_with(fake, lambda: sc.find(Term("a", "exists"), order=Order("t", "time"),
                                                limit=1))
            fd = sc.fd
            self.assertEqual(sc.last_backend, "kernel")
            self.assertEqual(sc.detected, "get_info")
        kinds = {k for _, k, _ in fake.calls}
        self.assertEqual(kinds, {"QUERY2", "BATCH", "QUERY3"})
        for call_fd, _, flags in fake.calls:
            self.assertEqual(call_fd, fd)
            # MOOB_QUERY2_F_REPORT too, except on find()'s requests (ADR-0063 feature 1)
            self.assertTrue(flags and all(f & ~u.QUERY2_F_REPORT == u.QUERY2_F_SCOPED
                                          for f in flags), fake.calls)

    def test_a_domain_does_not_flag(self):
        fake = FakeIoctl()
        with mock.patch("moobfs.domain.layer_mounted", return_value=True):
            d = moobfs.Domain(self.s, backend="kernel")
        self.run_with(fake, lambda: d.query(Term("a", "exists")))
        self.run_with(fake, lambda: d.batch([([Term("a", "exists")], None)] * 2))
        self.assertTrue(all(f & ~u.QUERY2_F_REPORT == 0 for _, _, flags in fake.calls
                            for f in flags))

    def test_values_read_below_the_descriptor(self):
        """A value QUERY3 left out is read from the file found below the Scope's descriptor,
        not by the path the Scope was opened with."""
        open(os.path.join(self.s, "b", "c"), "w").close()
        fake = FakeIoctl(answers=["b/c"], query3=False,
                         inos=[os.stat(os.path.join(self.s, "b", "c")).st_ino])
        seen = []

        def getxattr(target, name, follow_symlinks=True):
            seen.append(target)
            self.assertIsInstance(target, int)
            return Value.of(7).encode()
        with moobfs.Scope(self.s, info=NEW) as sc, \
                mock.patch("moobfs.scope.os.getxattr", getxattr, create=True):
            got = self.run_with(fake, lambda: sc.query(Term("n", "exists"), values=["n"]))
        self.assertEqual(got, [qm.Valued("b/c", fake.inos[0], {"n": Value.of(7)}, False)])
        self.assertEqual(len(seen), 1)

    def test_values_of_another_file_are_not_read(self):
        """A name that now holds another inode, or another device, gives no value (R5)."""
        f = os.path.join(self.s, "b", "c")
        open(f, "w").close()
        ino = os.stat(f).st_ino
        fake = FakeIoctl(answers=["b/c"], query3=False, inos=[ino + 1000])
        with moobfs.Scope(self.s, info=NEW) as sc, \
                mock.patch("moobfs.domain.os.getxattr", create=True,
                           side_effect=AssertionError("read")):
            got = self.run_with(fake, lambda: sc.query(Term("n", "exists"), values=["n"]))
            self.assertEqual(got[0].values, {"n": None})
            sc._dev += 1
            self.assertIsNone(sc._file_values("b/c", ino, ["n"]))


class OlderModule(Base):
    def test_info_without_the_flag_raises_before_any_query(self):
        fake = FakeIoctl()
        with moobfs.Scope(self.s, info=OLD) as sc:
            for call in (lambda: sc.query(Term("a", "exists")),
                         lambda: sc.batch([([Term("a", "exists")], None)]),
                         lambda: sc.find(Term("a", "exists"))):
                with self.assertRaises(moobfs.ScopeUnsupported):
                    self.run_with(fake, call)
        self.assertEqual(fake.calls, [])

    def test_info_found_near_the_scope(self):
        fake = FakeIoctl()
        with moobfs.Scope(self.s) as sc:
            with self.assertRaises(moobfs.ScopeUnsupported):
                self.run_with(fake, lambda: sc.query(Term("a", "exists")), info_near=OLD)
        self.assertEqual(fake.calls, [])

    def test_probe_refused_as_an_unknown_flag(self):
        """Without GET_INFO: an older module refuses the flag on the domain directory with
        EINVAL, and on any other directory with ENOTTY. Both raise ScopeUnsupported."""
        for err in (errno.EINVAL, errno.ENOTTY):
            fake = FakeIoctl(error=err)
            with moobfs.Scope(self.s) as sc:
                with self.assertRaises(moobfs.ScopeUnsupported) as e:
                    self.run_with(fake, lambda: sc.query(Term("a", "exists")))
                self.assertIsNone(sc.detected)
            self.assertEqual(e.exception.errno, err)
            self.assertEqual(len(fake.calls), 1)        # the probe only
            self.assertEqual(fake.calls[0][2], [u.QUERY2_F_SCOPED])

    def test_probe_domains_off_or_changing(self):
        """Without GET_INFO (a confined client): domains or index off on the probe is
        ScopeUnsupported (R2); EAGAIN is retried, and when it lasts is QueryRefused."""
        for err in (errno.EOPNOTSUPP, errno.ENODEV):
            fake = FakeIoctl(error=err)
            with moobfs.Scope(self.s) as sc:
                with self.assertRaises(moobfs.ScopeUnsupported) as e:
                    self.run_with(fake, lambda: sc.query(Term("a", "exists")))
                self.assertIsNone(sc.detected)
            self.assertEqual(e.exception.errno, err)
        fake = FakeIoctl(errors=[errno.EAGAIN])
        with moobfs.Scope(self.s) as sc:
            self.run_with(fake, lambda: sc.query(Term("a", "exists")))
            self.assertEqual(sc.detected, "probe")
        fake = FakeIoctl(error=errno.EAGAIN)
        with moobfs.Scope(self.s) as sc:
            with self.assertRaises(moobfs.QueryRefused):
                self.run_with(fake, lambda: sc.query(Term("a", "exists")))
            self.assertIsNone(sc.detected)

    def test_probe_passes(self):
        fake = FakeIoctl()
        with moobfs.Scope(self.s) as sc:
            self.run_with(fake, lambda: sc.query(Term("a", "exists")))
            self.assertEqual(sc.detected, "probe")
            self.run_with(fake, lambda: sc.query(Term("a", "exists")))
        self.assertEqual(len(fake.calls), 3)            # the probe once, then the queries

    def test_never_the_domain_nor_a_walk(self):
        """Whatever the refusal, no scan runs and no descriptor other than the scope's is
        queried."""
        for err in (errno.ENOTTY, errno.EOPNOTSUPP, errno.ENODEV, errno.ENOMEM):
            fake = FakeIoctl(error=err)
            with moobfs.Scope(self.s, info=NEW) as sc, \
                    mock.patch("moobfs.scan.candidates", side_effect=AssertionError("walk")), \
                    mock.patch("moobfs.scan.scan_query", side_effect=AssertionError("walk")):
                with self.assertRaises(OSError) as e:
                    self.run_with(fake, lambda: sc.query(Term("a", "exists")))
                self.assertNotIsInstance(e.exception, AssertionError)
                self.assertEqual({fd for fd, _, _ in fake.calls}, {sc.fd})

    def test_scope_supported(self):
        self.assertTrue(moobfs.scope_supported(NEW))
        self.assertFalse(moobfs.scope_supported(OLD))


class Errors(Base):
    def check(self, err, cls):
        fake = FakeIoctl(error=err)
        with moobfs.Scope(self.s, info=NEW) as sc:
            with self.assertRaises(cls) as e:
                self.run_with(fake, lambda: sc.query(Term("a", "exists")))
        self.assertEqual(e.exception.errno, err)
        return e.exception

    def test_mapping(self):
        self.check(errno.ENOTTY, moobfs.ScopeUnsupported)       # not in a domain
        self.check(errno.ENOENT, moobfs.ScopeRemoved)
        self.assertIsInstance(self.check(errno.ENOENT, moobfs.ScopeRemoved), FileNotFoundError)
        self.check(errno.EACCES, PermissionError)
        self.check(errno.ENOMEM, moobfs.QueryRefused)
        for err in (errno.EOPNOTSUPP, errno.ENODEV, errno.ENOTTY):   # off, not a layer
            e = self.check(err, moobfs.ScopeUnsupported)
            self.assertNotIsInstance(e, moobfs.KernelUnavailable)   # R1
        e = self.check(errno.EINVAL, OSError)                   # after detection: raw
        self.assertNotIsInstance(e, moobfs.KernelUnavailable)
        e = self.check(errno.ESTALE, OSError)
        self.assertNotIsInstance(e, moobfs.KernelUnavailable)

    def test_eagain_retried_then_refused(self):
        """EAGAIN (directories renamed between chunks, spec 4.7) is sent again fresh, then is
        a QueryRefused, never answered by a walk (R3)."""
        fake = FakeIoctl(errors=[errno.EAGAIN, errno.EAGAIN])
        with moobfs.Scope(self.s, info=NEW) as sc:
            got = self.run_with(fake, lambda: sc.query(Term("a", "exists")))
            self.assertEqual(len(got), 2)
            self.assertEqual(len(fake.calls), 3)
            n = qm.SCOPED_EAGAIN_RETRIES + 1
            for call in (lambda: sc.query(Term("a", "exists")),
                         lambda: sc.batch([([Term("a", "exists")], None)]),
                         lambda: sc.query(Term("a", "exists"), values=["a"])):
                fake = FakeIoctl(error=errno.EAGAIN)
                with self.assertRaises(moobfs.QueryRefused) as e:
                    self.run_with(fake, call)
                self.assertEqual(e.exception.errno, errno.EAGAIN)
                self.assertEqual(len(fake.calls), n)

    def test_domain_fallback_idiom_does_not_catch_a_scope(self):
        """The idiom 'except KernelUnavailable: fall back' must not widen a scope (R1)."""
        fake = FakeIoctl(error=errno.ENOTTY)
        with moobfs.Scope(self.s, info=NEW) as sc:
            with self.assertRaises(moobfs.ScopeUnsupported):
                try:
                    self.run_with(fake, lambda: sc.query(Term("a", "exists")))
                except moobfs.KernelUnavailable:
                    self.fail("caught as KernelUnavailable: a caller would fall back")

    def test_query3_enotty_is_the_descriptor(self):
        """A module with scoped queries knows QUERY3: ENOTTY there is not 'no QUERY3'."""
        fake = FakeIoctl(error=errno.ENOTTY)
        with moobfs.Scope(self.s, info=NEW) as sc:
            with self.assertRaises(moobfs.ScopeUnsupported):
                self.run_with(fake, lambda: sc.query(Term("a", "exists"), values=["a"]))
        self.assertEqual([k for _, k, _ in fake.calls], ["QUERY3"])

    def test_closed(self):
        sc = moobfs.Scope(self.s, info=NEW)
        sc.close()
        sc.close()
        with self.assertRaises(ValueError):
            sc.query(Term("a", "exists"))

    def test_not_a_directory(self):
        f = os.path.join(self.s, "f")
        open(f, "w").close()
        with self.assertRaises(NotADirectoryError):
            moobfs.Scope(f)
        fd = os.open(f, os.O_RDONLY)
        try:
            with self.assertRaises(NotADirectoryError):
                moobfs.Scope(fd)
        finally:
            os.close(fd)
        with self.assertRaises(TypeError):
            moobfs.Scope(True)


class Descriptor(Base):
    def test_rename_does_not_move_the_scope(self):
        fake = FakeIoctl()
        with moobfs.Scope(self.s, info=NEW) as sc:
            ino = os.fstat(sc.fd).st_ino
            os.rename(self.s, self.s + "-moved")
            os.mkdir(self.s)                      # another directory under the old name
            self.run_with(fake, lambda: sc.query(Term("a", "exists")))
            self.assertEqual(os.fstat(fake.calls[0][0]).st_ino, ino)

    def test_a_descriptor_is_duplicated(self):
        fd = os.open(self.s, os.O_RDONLY | os.O_DIRECTORY)
        try:
            sc = moobfs.Scope(fd, info=NEW)
            self.assertNotEqual(sc.fd, fd)
            sc.close()
            os.fstat(fd)                          # the caller's is still open
        finally:
            os.close(fd)

    def test_results_opened_below_without_links(self):
        os.makedirs(os.path.join(self.s, "real"))
        open(os.path.join(self.s, "real", "f"), "w").close()
        os.symlink("real", os.path.join(self.s, "link"))
        with moobfs.Scope(self.s, info=NEW) as sc:
            fd = sc._open_result("real/f", os.O_RDONLY)
            os.close(fd)
            for bad in ("link/f", "../notes/real/f", "real/../real/f", "/real/f", "real//f"):
                with self.assertRaises(OSError, msg=bad):
                    os.close(sc._open_result(bad, os.O_RDONLY))
            self.assertIsNone(sc._file_values("link/f", 1, ["n"]))


class Threads(Base):
    def test_close_waits_for_a_query(self):
        """close() does not release the descriptor while a query uses it (R7)."""
        import threading
        started, release = threading.Event(), threading.Event()
        fake = FakeIoctl(hold=(started, release))
        sc = moobfs.Scope(self.s, info=NEW)
        fd = sc.fd
        out = []
        with mock.patch.object(qm.fcntl, "ioctl", fake):
            t = threading.Thread(target=lambda: out.append(sc.query(Term("a", "exists"))))
            t.start()
            self.assertTrue(started.wait(10))
            c = threading.Thread(target=sc.close)
            c.start()
            c.join(0.3)
            self.assertTrue(c.is_alive(), "close() did not wait for the query")
            os.fstat(fd)                  # still open
            release.set()
            t.join(10)
            c.join(10)
        self.assertEqual(len(out[0]), 2)
        self.assertEqual(sc.fd, -1)
        with self.assertRaises(ValueError):
            sc.query(Term("a", "exists"))


class Beneath(Base):
    def test_step_walk_refuses_another_device(self):
        """Without openat2, each step's device is checked (R5)."""
        os.makedirs(os.path.join(self.s, "x"))
        open(os.path.join(self.s, "x", "f"), "w").close()
        with moobfs.Scope(self.s, info=NEW) as sc, \
                mock.patch.object(sm, "_openat2_works", False):
            os.close(sc._open_result("x/f", os.O_RDONLY))
            sc._dev += 1
            with self.assertRaises(OSError) as e:
                sc._open_result("x/f", os.O_RDONLY)
            self.assertEqual(e.exception.errno, errno.EXDEV)

    @unittest.skipUnless(sys.platform.startswith("linux"), "openat2 is Linux's")
    def test_openat2_refuses_links_and_escapes(self):
        os.makedirs(os.path.join(self.s, "real"))
        open(os.path.join(self.s, "real", "f"), "w").close()
        os.symlink("real", os.path.join(self.s, "link"))
        os.symlink("/etc", os.path.join(self.s, "out"))
        with moobfs.Scope(self.s, info=NEW) as sc:
            fd = sm.openat2_beneath(sc.fd, "real/f", os.O_RDONLY)
            if fd is None:
                self.skipTest("openat2 not offered here")
            os.close(fd)
            for bad in ("link/f", "out/passwd"):
                with self.assertRaises(OSError, msg=bad) as e:
                    sm.openat2_beneath(sc.fd, bad, os.O_RDONLY)
                self.assertIn(e.exception.errno, (errno.ELOOP, errno.EXDEV))


class Cursor(Base):
    def test_find_cursor_bound_to_the_scope(self):
        conjs = forms.normalize([Term("a", "exists")], Order("t", "time"))
        order = Order("t", "time")
        with moobfs.Scope(self.s, info=NEW) as sc, moobfs.Scope(self.tmp, info=NEW) as other:
            mine = forms.digest(conjs, order, sc._cursor_scope)
            self.assertNotEqual(mine, forms.digest(conjs, order))
            self.assertNotEqual(mine, forms.digest(conjs, order, other._cursor_scope))
            again = moobfs.Scope(self.s, info=NEW)
            self.assertEqual(again._cursor_scope, sc._cursor_scope)   # the same directory
            again.close()
        text = forms.encode_cursor(mine, None, [b""])
        with self.assertRaises(ValueError):
            forms.decode_cursor(text, forms.digest(conjs, order), 1, u.T_TIME)
        forms.decode_cursor(text, mine, 1, u.T_TIME)


if __name__ == "__main__":
    unittest.main()
