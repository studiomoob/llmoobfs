# SPDX-License-Identifier: LGPL-2.1-or-later
"""MOOB_QUERY2_F_REPORT in the library and the MCP server, without the module (ADR-0063
feature 1, docs/spec-query-v2.md section 4.8): the flag sent, the reply bit read and ORed over
pages and requests, an older module detected by EINVAL and not asked again, the completion walk
("walk") as the caller, "ignore", a Scope, and the MCP server's reply. The ioctl is a fake; the
real module is python/tests/report_mounted.py (suite step pylib)."""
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
from moobfs import Term  # noqa: E402
from moobfs import _uapi as u  # noqa: E402
from moobfs import mcp  # noqa: E402
from moobfs import query as qm  # noqa: E402
from moobfs import scope as sm  # noqa: E402

NEW = {"flags": u.FLAG_DOMAINS | u.FLAG_QUERY_SCOPED | u.FLAG_QUERY_REPORT}


class Fake:
    """Answers QUERY2, QUERY2_BATCH and QUERY3 with one result "a" (inode 1), paging pages
    times; sets MOOB_QUERY2_OUT_UNEVALUATED on the replies whose index (in call order, one per
    request) is in bits; unreported: every flagged reply is MOOB_QUERY2_OUT_UNEVALUATED |
    MOOB_QUERY2_OUT_UNREPORTED, as to a scoped caller that may not list the domain directory;
    old: refuses MOOB_QUERY2_F_REPORT with EINVAL as an older module; einval: refuses every
    request. As the module does since review finding F3, out_flags is ignored on input and always
    written."""

    def __init__(self, bits=(), old=False, einval=False, pages=1, unreported=False):
        self.bits, self.old, self.einval, self.pages = set(bits), old, einval, pages
        self.unreported = unreported
        self.flags, self.replies, self.out_in = [], 0, []

    def _one(self, q, size, page):
        self.flags.append(q.flags)
        self.out_in.append(q.out_flags)
        if self.einval or (self.old and q.flags & u.QUERY2_F_REPORT):
            raise OSError(errno.EINVAL, "invalid")
        buf = (size * q.limit).from_address(q.results)
        buf[0].ino, buf[0].path_len, buf[0].path = 1 + page, 1, b"a"
        q.count, q.truncated = 1, int(page + 1 < self.pages)
        if q.truncated:
            q.cursor[0] = page + 1
        q.out_flags = 0
        if q.flags & u.QUERY2_F_REPORT and self.unreported:
            q.out_flags = u.QUERY2_OUT_UNEVALUATED | u.QUERY2_OUT_UNREPORTED
        elif q.flags & u.QUERY2_F_REPORT and self.replies in self.bits:
            q.out_flags = u.QUERY2_OUT_UNEVALUATED
        self.replies += 1

    def __call__(self, fd, request, arg):
        if request == u.IOC_QUERY2:
            self._one(arg, u.Result, arg.cursor[0])
        elif request == u.IOC_QUERY2_BATCH:
            for x in (u.Query2 * arg.nqueries).from_address(arg.queries):
                self._one(x, u.Result, x.cursor[0])
        elif request == u.IOC_QUERY3:
            self._one(arg.base, u.Result3, arg.base.cursor[0])
            buf = (u.Result3 * arg.base.limit).from_address(arg.base.results)
            buf[0].values_off, buf[0].values_len = 0, 0
            arg.values_used = 0
            arg.nproj and self._absent(arg, buf)
        else:
            raise OSError(errno.ENOTTY, "not a query")

    @staticmethod
    def _absent(arg, buf):
        import ctypes
        vals = (ctypes.c_uint8 * arg.values_size).from_address(arg.values)
        for i in range(4 * arg.nproj):
            vals[i] = 0
        buf[0].values_len = arg.values_used = 4 * arg.nproj


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="moobfs-report-")
        with mock.patch("moobfs.domain.layer_mounted", return_value=True):
            self.d = moobfs.Domain(self.tmp, backend="kernel")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_with(self, fake, fn):
        with mock.patch.object(qm.fcntl, "ioctl", fake):
            return fn()


class Report(Base):
    def test_flag_sent_and_bit_read(self):
        fake = Fake(bits={0})
        got = self.run_with(fake, lambda: self.d.query(Term("k", "exists")))
        self.assertEqual(got, [qm.Match("a", 1)])
        self.assertEqual(fake.flags, [u.QUERY2_F_REPORT])
        self.assertIs(self.d.last_unevaluated, True)
        self.assertEqual(self.d.last_backend, "kernel")
        self.run_with(Fake(), lambda: self.d.query(Term("k", "exists")))
        self.assertIs(self.d.last_unevaluated, False)
        self.assertIs(self.d.report, True)

    def test_bit_ored_over_pages_and_requests(self):
        fake = Fake(bits={1}, pages=3)
        self.run_with(fake, lambda: qm.kernel_query(0, [Term("k", "exists")], page=1))
        seen = {}
        got = self.run_with(Fake(bits={1}, pages=3),
                            lambda: qm.kernel_query(0, [Term("k", "exists")], page=1,
                                                    report=True, seen=seen))
        self.assertEqual(len(got), 3)
        self.assertIs(seen["unevaluated"], True)
        self.run_with(Fake(bits={2}), lambda: self.d.batch([([Term("k", "exists")], None)] * 3))
        self.assertIs(self.d.last_unevaluated, True)
        self.run_with(Fake(bits={0}), lambda: self.d.query(Term("k", "exists"), values=["k"]))
        self.assertIs(self.d.last_unevaluated, True)

    def test_older_module(self):
        fake = Fake(bits={0, 1, 2}, old=True)
        got = self.run_with(fake, lambda: self.d.query(Term("k", "exists")))
        self.assertEqual(got, [qm.Match("a", 1)])
        self.assertEqual(fake.flags, [u.QUERY2_F_REPORT, 0])
        self.assertIs(self.d.report, False)
        self.assertIsNone(self.d.last_unevaluated)
        self.run_with(fake, lambda: self.d.query(Term("k", "exists")))
        self.assertEqual(fake.flags, [u.QUERY2_F_REPORT, 0, 0])   # not asked again
        self.assertIsNone(self.d.last_unevaluated)

    def test_older_module_query3(self):
        fake = Fake(old=True)
        self.run_with(fake, lambda: self.d.query(Term("k", "exists"), values=["k"]))
        self.assertIs(self.d.report, False)
        self.assertIs(self.d.query3, True)

    def test_invalid_request_still_raises(self):
        fake = Fake(einval=True)
        with self.assertRaises(OSError) as cm:
            self.run_with(fake, lambda: self.d.query(Term("k", "exists")))
        self.assertEqual(cm.exception.errno, errno.EINVAL)
        self.assertIsNone(self.d.report)

    def test_ignore(self):
        with mock.patch("moobfs.domain.layer_mounted", return_value=True):
            d = moobfs.Domain(self.tmp, backend="kernel", unevaluated="ignore")
        fake = Fake(bits={0})
        self.run_with(fake, lambda: d.query(Term("k", "exists")))
        self.assertEqual(fake.flags, [0])
        self.assertIsNone(d.last_unevaluated)

    def test_find_does_not_ask(self):
        fake = Fake(bits={0, 1, 2, 3})
        self.run_with(fake, lambda: self.d.find(Term("k", "exists")))
        self.assertTrue(fake.flags and all(f == 0 for f in fake.flags))
        self.assertIsNone(self.d.last_unevaluated)

    def test_scan_backend_does_not_say(self):
        d = moobfs.Domain(self.tmp, backend="scan")
        with mock.patch("moobfs.scan.scan_query", return_value=[]):
            d.query(Term("k", "exists"))
        self.assertIsNone(d.last_unevaluated)

    def test_bad_option(self):
        with self.assertRaises(ValueError):
            moobfs.Domain(self.tmp, unevaluated="maybe")


class Walk(Base):
    def setUp(self):
        super().setUp()
        with mock.patch("moobfs.domain.layer_mounted", return_value=True):
            self.w = moobfs.Domain(self.tmp, backend="kernel", unevaluated="walk")

    def test_reported_answer_is_walked_as_the_caller(self):
        walked = [qm.Match("a", 1), qm.Match("team/b", 7)]
        with mock.patch("moobfs.scan.scan_query", return_value=walked) as sq:
            got = self.run_with(Fake(bits={0}), lambda: self.w.query(Term("k", "exists")))
        self.assertEqual(got, walked)
        self.assertEqual(sq.call_args.kwargs.get("rule"), False)
        self.assertEqual(self.w.last_backend, "walk")
        self.assertIs(self.w.last_unevaluated, True)
        self.assertEqual(self.w.stats["scans"], 1)

    def test_unreported_answer_is_kept(self):
        with mock.patch("moobfs.scan.scan_query") as sq:
            got = self.run_with(Fake(), lambda: self.w.query(Term("k", "exists")))
        sq.assert_not_called()
        self.assertEqual(got, [qm.Match("a", 1)])
        self.assertEqual(self.w.last_backend, "kernel")

    def test_batch_and_values(self):
        with mock.patch("moobfs.scan.scan_batch", return_value=[[], []]) as sb:
            got = self.run_with(Fake(bits={1}),
                                lambda: self.w.batch([([Term("k", "exists")], None)] * 2))
        self.assertEqual(got, [[], []])
        self.assertEqual(sb.call_args.kwargs.get("rule"), False)
        with mock.patch("moobfs.scan.scan_query", return_value=[]) as sq:
            got = self.run_with(Fake(bits={0}),
                                lambda: self.w.query(Term("k", "exists"), values=["k"]))
        self.assertEqual(got, [])
        self.assertEqual(sq.call_args.kwargs.get("rule"), False)

    def test_older_module_is_not_walked(self):
        with mock.patch("moobfs.scan.scan_query") as sq:
            self.run_with(Fake(old=True), lambda: self.w.query(Term("k", "exists")))
        sq.assert_not_called()
        self.assertIsNone(self.w.last_unevaluated)


class ScopeReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="moobfs-report-")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_scope_reports_and_never_walks(self):
        with self.assertRaises(ValueError):
            moobfs.Scope(self.tmp, info=NEW, unevaluated="walk")
        fake = Fake(bits={0})
        with moobfs.Scope(self.tmp, info=NEW) as sc, \
                mock.patch.object(qm.fcntl, "ioctl", fake), \
                mock.patch.object(sm, "info_near", return_value=NEW):
            sc.query(Term("k", "exists"))
            self.assertIs(sc.last_unevaluated, True)
        self.assertEqual(fake.flags, [u.QUERY2_F_SCOPED | u.QUERY2_F_REPORT])

    def test_unreported_is_unknown(self):
        """Review finding F2: a caller that may search the domain directory but not list it
        gets OUT_UNEVALUATED | OUT_UNREPORTED; the library says None (unknown), not True."""
        fake = Fake(unreported=True, pages=2)
        with moobfs.Scope(self.tmp, info=NEW) as sc, \
                mock.patch.object(qm.fcntl, "ioctl", fake), \
                mock.patch.object(sm, "info_near", return_value=NEW):
            got = sc.query(Term("k", "exists"))
            self.assertEqual(len(got), 2)
            self.assertIsNone(sc.last_unevaluated)
            self.assertIs(sc.report, True)
            sc.query(Term("k", "exists"), values=["k"])
            self.assertIsNone(sc.last_unevaluated)
        seen = {}
        with mock.patch.object(qm.fcntl, "ioctl", Fake(unreported=True)):
            qm.kernel_query(0, [Term("k", "exists")], report=True, seen=seen)
        self.assertEqual(seen, {"unevaluated": True, "unreported": True})


class Paging(Base):
    def test_library_sends_zero_out_flags(self):
        """The library builds a fresh request per page: out_flags is 0 on input, whatever the
        previous reply said (the module ignores it on input since review finding F3)."""
        fake = Fake(bits={0, 1, 2}, pages=3)
        self.run_with(fake, lambda: self.d.query(Term("k", "exists")))
        self.assertEqual(fake.out_in, [0, 0, 0])
        self.assertIs(self.d.last_unevaluated, True)


class FakeDomain:
    answer, unevaluated, backend = [qm.Match("a", 1)], True, "kernel"
    made = []

    def __init__(self, path, unevaluated="report"):
        self.mode, self.last_backend, self.last_unevaluated = unevaluated, None, None
        FakeDomain.made.append(self)

    def query(self, *terms, order=None):
        self.last_unevaluated = FakeDomain.unevaluated
        self.last_backend = "walk" if self.mode == "walk" and self.last_unevaluated else "kernel"
        return list(FakeDomain.answer)


class Server(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="moobfs-report-")
        os.mkdir(os.path.join(self.tmp, "dom"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def query(self, complete=False, unevaluated=True):
        FakeDomain.unevaluated = unevaluated
        m = mcp.Memory(self.tmp, complete=complete)
        with mock.patch.object(mcp, "Domain", FakeDomain), \
                mock.patch.object(mcp.Memory, "domain_dir",
                                  lambda self, d: os.path.join(self.root, d)):
            return m.query("dom", [{"name": "k", "op": "exists"}])

    def test_reply_says_unevaluated(self):
        out = self.query()
        self.assertIs(out["unevaluated"], True)
        self.assertIn("note", out)
        self.assertEqual(FakeDomain.made[-1].mode, "report")
        out = self.query(unevaluated=False)
        self.assertIs(out["unevaluated"], False)
        self.assertNotIn("note", out)
        out = self.query(unevaluated=None)
        self.assertIsNone(out["unevaluated"])
        self.assertNotIn("note", out)

    def test_complete_walks(self):
        out = self.query(complete=True)
        self.assertEqual(FakeDomain.made[-1].mode, "walk")
        self.assertEqual(out["backend"], "walk")
        self.assertNotIn("note", out)

    def test_domain_reused_per_directory(self):
        """Review finding F4: one Domain per domain directory for the server's life, so that
        an older module's refusal of the flag is learned once; a new one when the device under
        the directory changes (a mount there)."""
        FakeDomain.unevaluated = False
        os.mkdir(os.path.join(self.tmp, "other"))
        m = mcp.Memory(self.tmp)
        before = len(FakeDomain.made)
        with mock.patch.object(mcp, "Domain", FakeDomain), \
                mock.patch.object(mcp.Memory, "domain_dir",
                                  lambda self, d: os.path.join(self.root, d)):
            m.query("dom", [{"name": "k", "op": "exists"}])
            first = FakeDomain.made[-1]
            first.learned = True
            m.query("dom", [{"name": "k", "op": "exists"}])
            self.assertEqual(len(FakeDomain.made), before + 1)
            m.query("other", [{"name": "k", "op": "exists"}])
            self.assertEqual(len(FakeDomain.made), before + 2)
            m.query("dom", [{"name": "k", "op": "exists"}])
            self.assertEqual(len(FakeDomain.made), before + 2)
            real_stat = os.stat
            with mock.patch.object(mcp.os, "stat",
                                   lambda p, *a, **k: os.stat_result(
                                       tuple(real_stat(p))[:2] + (12345,)
                                       + tuple(real_stat(p))[3:])):
                m.query("dom", [{"name": "k", "op": "exists"}])
            self.assertEqual(len(FakeDomain.made), before + 3)
            self.assertIsNot(FakeDomain.made[-1], first)

    def test_reused_domain_keeps_the_older_module_memo(self):
        """With the real Domain and a fake ioctl: the flag is refused once, then not sent."""
        m = mcp.Memory(self.tmp)
        fake = Fake(old=True)
        with mock.patch("moobfs.domain.layer_mounted", return_value=True), \
                mock.patch.object(qm.fcntl, "ioctl", fake):
            for _ in range(3):
                out = m.query("dom", [{"name": "k", "op": "exists"}])
                self.assertIsNone(out["unevaluated"])
        self.assertEqual(fake.flags, [u.QUERY2_F_REPORT, 0, 0, 0])

    def test_complete_refused_with_a_scope(self):
        with self.assertRaises(SystemExit):
            mcp.Memory(self.tmp, scope="dom", complete=True)


if __name__ == "__main__":
    unittest.main()
