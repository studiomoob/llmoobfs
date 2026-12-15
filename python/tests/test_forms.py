# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tests of moobfs.forms (journal 0341) that need neither Linux nor the module: normalization,
the choice of the four kernel terms, the cursor, and the union and ordered merge against a brute
force oracle over a fake kernel that pages by a cursor. The mounted test is
python/tests/forms_equal.py. python3 -m unittest discover -s python/tests"""
import errno
import os
import random
import struct
import sys
import unittest
from unittest import mock

if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, __file__.rsplit("/tests/", 1)[0] + "/src")

from moobfs import In, Not, Or, Order, Term, Value  # noqa: E402
from moobfs import _uapi as u  # noqa: E402
from moobfs import forms  # noqa: E402
from moobfs import query as qm  # noqa: E402
from moobfs.scan import run  # noqa: E402

KINDS = ["a", "b", "c", "d", "e"]


def corpus(rng, n=300):
    out = []
    for i in range(n):
        attrs = {}
        if rng.random() < 0.9:
            attrs["kind"] = Value.of(rng.choice(KINDS))
        if rng.random() < 0.8:
            attrs["t"] = Value.time_ns(rng.randint(0, 40) * 10**9)    # many ties
        if rng.random() < 0.7:
            attrs["n"] = Value.of(rng.randint(-5, 5))
        if rng.random() < 0.5:
            attrs["flag"] = Value.of(rng.random() < 0.5)
        if rng.random() < 0.6:
            attrs["s"] = Value.of(rng.choice(["x", "xy", "y", ""]))
        if rng.random() < 0.3:
            attrs["t"] = Value.of(rng.randint(0, 9))           # another type under t
        out.append((f"f{i:04d}".encode(), 1000 + rng.randrange(10**6), attrs))
    return out


class FakeKernel:
    """QUERY2, QUERY3 and QUERY2_BATCH over a candidate list, with the scan's rules (which
    kernel_equal.py shows equal to the kernel's) and an opaque cursor that is the offset in the
    answer, bound to the request. Counts calls; can refuse a cursor (ESTALE)."""

    def __init__(self, cands, query3=True):
        self.cands, self.query3 = cands, query3
        self.calls = 0
        self.epoch = 0             # a remount: cursors of an older epoch are refused
        self.byino = {c[1]: c for c in cands}

    def _answer(self, terms, order, cursor, limit):
        terms = list(terms)
        assert len(terms) <= u.MAX_TERMS
        qm.check_request(terms, order)
        self.calls += 1
        tag = bytes([self.epoch]) + qm.describe(terms, order).encode()[:100]
        start = 0
        if cursor:
            if cursor[8:8 + len(tag)] != tag:
                raise OSError(errno.ESTALE, "stale")
            start = struct.unpack_from("<Q", cursor)[0]
        got = run(self.cands, terms, order)
        page = got[start:start + limit]
        nxt = None
        if start + limit < len(got):
            nxt = (struct.pack("<Q", start + limit) + tag).ljust(u.CURSOR, b"\0")
        return page, nxt

    def page(self, fd, terms, order=None, cursor=None, limit=u.MAX_LIMIT, stats=None):
        return self._answer(terms, order, cursor, limit)

    def page3(self, fd, terms, names, order=None, cursor=None, limit=u.MAX_LIMIT, stats=None):
        if not self.query3:
            raise qm.Query3Unsupported()
        page, nxt = self._answer(terms, order, cursor, limit)
        return [qm.Valued(m.path, m.ino, {n: self.byino[m.ino][2].get(n) for n in names}, False)
                for m in page], nxt

    def batch(self, fd, requests, page=u.MAX_LIMIT, stats=None):
        assert 0 < len(requests) <= u.BATCH_MAX
        self.calls += 1
        return [run(self.cands, t, o) for t, o in requests]


class FakeDomain:
    def __init__(self, kernel):
        self.kernel, self.stats, self.query3 = kernel, {}, None

    def _read_values(self, path, ino, names):
        c = next(c for c in self.kernel.cands if c[0].decode() == path)
        return qm.Valued(path, c[1], {n: c[2].get(n) for n in names}, False)


def find(kernel, where, order=None, limit=None, values=None, page=None, max_pages=1000):
    """Every page of a kernel find, followed by its cursor: the concatenated results."""
    d = FakeDomain(kernel)
    conjs = forms.normalize(where, order)
    out, cursor = [], None
    with mock.patch.object(qm, "kernel_page", kernel.page), \
            mock.patch.object(qm, "kernel_page3", kernel.page3), \
            mock.patch.object(qm, "kernel_batch", kernel.batch):
        for _ in range(max_pages):
            p = forms.kernel_find(d, -1, conjs, order, limit, cursor, values, page)
            if limit is not None:
                assert len(p.results) <= limit
            out.extend(p.results)
            if p.cursor is None:
                return out
            cursor = p.cursor
    raise AssertionError("the cursor did not end")


def oracle(cands, conjs_terms, order):
    """Brute force: every candidate that satisfies some conjunction (a list of Term and Not),
    in (value, inode) order or inode order."""
    hits = [c for c in cands if any(all(t.matches(c[2].get(t.name)) for t in cj)
                                    for cj in conjs_terms)]
    if order is None:
        return [(c[0].decode(), c[1]) for c in sorted(hits, key=lambda c: c[1])]
    hits = [c for c in hits if c[2].get(order.name) is not None
            and c[2][order.name].type == order.type]
    hits.sort(key=lambda c: (qm.sort_key(c[2][order.name]), c[1]), reverse=order.descending)
    return [(c[0].decode(), c[1]) for c in hits]


def rand_term(rng):
    name = rng.choice(["kind", "t", "n", "flag", "s"])
    op = rng.choice(["==", "<", ">=", "exists", "prefix"] if name == "s" else ["==", "<", ">=", "exists"])
    if op == "exists":
        return Term(name, op)
    v = {"kind": lambda: rng.choice(KINDS), "t": lambda: Value.time_ns(rng.randint(0, 40) * 10**9),
         "n": lambda: rng.randint(-5, 5), "flag": lambda: rng.random() < 0.5,
         "s": lambda: rng.choice(["x", "y", ""])}[name]()
    return Term(name, op, v, missing_ok=rng.random() < 0.15)


def rand_conj(rng):
    """A conjunction (for find) and its expansion (for the oracle)."""
    parts = [rand_term(rng) for _ in range(rng.choice([1, 1, 2, 3, 5, 6]))]
    if rng.random() < 0.4:
        parts.append(In("kind", rng.sample(KINDS, rng.randint(1, 4))))
    if rng.random() < 0.25:
        parts.append(Not(rand_term(rng)))
    if all(isinstance(p, Term) and p.missing_ok for p in parts if isinstance(p, Term)):
        parts.append(Term("kind", "exists"))
    exp = [[]]
    for p in parts:
        if isinstance(p, In):
            exp = [e + [t] for e in exp for t in p.terms]
        else:
            exp = [e + [p] for e in exp]
    return parts, exp


class Normalize(unittest.TestCase):
    def test_in_expands_and_dedups(self):
        cs = forms.normalize([In("kind", ["a", "b", "a"]), Term("n", ">", 1)])
        self.assertEqual(len(cs), 2)
        self.assertEqual({c.kernel[0].value.python() for c in cs}, {"a", "b"})
        cs = forms.normalize([Or(Term("kind", "==", "a"), [Term("kind", "==", "a")])])
        self.assertEqual(len(cs), 1)
        cs = forms.normalize([In("kind", ["a", "b"]), In("s", ["x", "y", "z"])])
        self.assertEqual(len(cs), 6)

    def test_limits(self):
        with self.assertRaises(ValueError):
            In("kind", [])
        with self.assertRaises(ValueError):
            In("kind", range(forms.MAX_IN + 1))
        with self.assertRaises(ValueError):
            forms.normalize([In("kind", list(map(str, range(9)))), In("s", list(map(str, range(9))))])
        with self.assertRaises(ValueError):
            forms.normalize([Not(Term("kind", "exists"))])     # nothing for the kernel to run
        forms.normalize([Not(Term("kind", "exists"))], Order("t", "time"))   # the order runs
        with self.assertRaises(ValueError):
            forms.normalize([Term("n", ">", 1, missing_ok=True)])
        with self.assertRaises(ValueError):
            forms.normalize([Term("n", ">", 1), Or(Term("kind", "exists"))])
        with self.assertRaises(TypeError):
            Not(In("kind", ["a"]))
        with self.assertRaises(ValueError):
            forms.check_find(None, 5, None)
        with self.assertRaises(ValueError):          # review finding 6
            forms.check_find(None, None, None, "MQF1")
        forms.check_find(Order("t", "time"), None, None, "MQF1")

    def test_in_refuses_one_value(self):
        """In("kind", "rule") is not In("kind", ["r", "u", "l", "e"]) (review finding 3)."""
        for one in ("rule", b"rule", bytearray(b"r"), Value.of("rule")):
            with self.assertRaises(TypeError, msg=repr(one)):
                In("kind", one)
        self.assertEqual(len(In("kind", ("rule", "fact")).terms), 2)

    def test_four_terms_by_operator_class(self):
        ts = [Term("a", ">", 1, missing_ok=True), Term("b", "exists"), Term("c", "<", 3),
              Term("d", "prefix", "x"), Term("e", "==", 1), Term("f", ">=", 2), Term("g", "==", 2)]
        c = forms.normalize(ts + [Not(Term("h", "exists"))])[0]
        self.assertEqual([t.name for t in c.kernel], ["e", "g", "d", "c"])
        self.assertEqual([t.name for t in c.rest], ["f", "b", "a", "h"])


class Cursor(unittest.TestCase):
    def test_round_trip_and_refusals(self):
        dig = bytes(range(16))
        states = [b"", None, bytes(range(128))]
        text = forms.encode_cursor(dig, (u.T_STRING, "é".encode(), 77), states)
        S = u.T_STRING
        self.assertEqual(forms.decode_cursor(text, dig, 3, S),
                         ((u.T_STRING, "é".encode(), 77), states))
        with self.assertRaises(ValueError):
            forms.decode_cursor(text, bytes(16), 3, S)
        with self.assertRaises(ValueError):
            forms.decode_cursor(text, dig, 2, S)
        for bad in (text[:-8], text + "AAAA", "@@", ""):
            with self.assertRaises(ValueError, msg=bad):
                forms.decode_cursor(bad, dig, 3, S)
        self.assertEqual(forms.decode_cursor(forms.encode_cursor(dig, None, [None]), dig, 1, S),
                         (None, [None]))

    def test_crafted_last_value(self):
        """A cursor whose last value does not fit the order's type is a ValueError, not a
        struct.error from sort_key (review finding 8)."""
        order = Order("n", "int64")
        conjs = forms.normalize([Term("kind", "exists")], order)
        dig = forms.digest(conjs, order)
        good = forms.encode_cursor(dig, (u.T_INT64, struct.pack("<q", 3), 5), [b""])
        self.assertEqual(forms.decode_cursor(good, dig, 1, u.T_INT64)[0][2], 5)
        k = FakeKernel([(b"a", 1, {"kind": Value.of("x"), "n": Value.of(1)})])
        for last in ((u.T_INT64, b"\x01", 5), (u.T_STRING, b"x" * 8, 5),
                     (u.T_INT64, b"\x01" * 9, 5)):
            bad = forms.encode_cursor(dig, last, [b""])
            with self.assertRaises(ValueError, msg=last):
                forms.decode_cursor(bad, dig, 1, u.T_INT64)
            with mock.patch.object(qm, "kernel_page3", k.page3), self.assertRaises(ValueError):
                forms.kernel_find(FakeDomain(k), -1, conjs, order, 1, bad, None)
            with self.assertRaises(ValueError):
                forms.scan_find(None, k.cands, conjs, order, 1, bad, None)


class Merge(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(7)
        self.cands = corpus(self.rng)

    def test_settled_example(self):
        """first 5 by t DESC where kind in (a, c), paged: equal to the oracle, each file once."""
        k = FakeKernel(self.cands)
        order = Order("t", "time", True)
        got = find(k, [In("kind", ["a", "c"])], order, limit=5, page=3)
        want = oracle(self.cands, [[Term("kind", "==", "a")], [Term("kind", "==", "c")]], order)
        self.assertEqual([(m.path, m.ino) for m in got], want)
        self.assertGreater(len(want), 20)

    def test_random_against_oracle(self):
        checked = nonempty = 0
        for i in range(300):
            rng = random.Random(i)
            conjs = [rand_conj(rng) for _ in range(rng.choice([1, 1, 2, 3]))]
            where = [conjs[0][0]] if len(conjs) == 1 and rng.random() < 0.5 else \
                [Or(*[c[0] for c in conjs])]
            if len(conjs) == 1 and isinstance(where[0], list):
                where = where[0]
            exp = [e for c in conjs for e in c[1]]
            order = None
            if rng.random() < 0.7:
                order = rng.choice([Order("t", "time", True), Order("t", "time"),
                                    Order("n", "int64", rng.random() < 0.5),
                                    Order("s", "string", rng.random() < 0.5),
                                    Order("t", "int64", True)])
            limit = rng.choice([None, 1, 3, 10]) if order else None
            try:
                forms.normalize(where, order)
            except ValueError:
                continue
            k = FakeKernel(self.cands, query3=rng.random() < 0.8)
            got = find(k, where, order, limit, page=rng.choice([None, 2, 7]),
                       values=["kind", "n"] if rng.random() < 0.2 else None)
            pairs = [(m.path, m.ino) for m in got]
            if order is None:
                self.assertEqual(pairs, sorted(pairs, key=lambda p: p[1]))
            self.assertEqual(pairs, oracle(self.cands, exp, order), (where, order, limit))
            self.assertEqual(len(pairs), len({p[1] for p in pairs}))
            checked += 1
            nonempty += bool(pairs)
        self.assertGreater(checked, 200)
        self.assertGreater(nonempty, checked // 2)

    def test_stale_kernel_cursor_restarts_the_stream(self):
        k = FakeKernel(self.cands)
        order = Order("t", "time", True)
        d = FakeDomain(k)
        conjs = forms.normalize([In("kind", ["a", "b", "c"])], order)
        with mock.patch.object(qm, "kernel_page3", k.page3):
            first = forms.kernel_find(d, -1, conjs, order, 4, None, None, 2)
            k.epoch += 1                         # a remount: every kernel cursor refused
            rest = forms.kernel_find(d, -1, conjs, order, None, first.cursor, None, 2)
        want = oracle(self.cands, [[t] for t in conjs_terms(conjs)], order)
        self.assertEqual([(m.path, m.ino) for m in first.results + rest.results], want)

    def test_only_kernel_answers_are_returned(self):
        """The post-filter only removes: a fake kernel that leaves a file out of every answer
        never sees it in find's output, whatever the residual terms say."""
        hidden = self.cands[0][1]
        k = FakeKernel([c for c in self.cands if c[1] != hidden])
        got = find(k, [Term("kind", "exists"), Term("t", "exists"), Term("n", "exists"),
                       Term("flag", "exists"), Term("s", "exists"), Not(Term("n", "==", 99))],
                   Order("n", "int64"), limit=4)
        self.assertNotIn(hidden, [m.ino for m in got])
        self.assertTrue(got)

    def test_unordered_batches_by_eight(self):
        k = FakeKernel(self.cands)
        find(k, [In("n", list(range(-5, 6)))])
        self.assertEqual(k.calls, 2)            # 11 conjunctions: two QUERY2_BATCH calls


def conjs_terms(conjs):
    return [t for c in conjs for t in c.kernel]


if __name__ == "__main__":
    unittest.main()
