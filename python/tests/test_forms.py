# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tests of moobfs.forms (journal 0341) that need neither Linux nor the module: normalization,
the choice of the four kernel terms, the cursor, and the union and ordered merge against a brute
force oracle over a fake kernel that pages by a cursor. The mounted test is
python/tests/forms_equal.py. python3 -m unittest discover -s python/tests"""
import errno
import hashlib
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
    out, used = [], set()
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
        ino = 1000 + rng.randrange(10**6)
        while ino in used:              # one inode, one file
            ino = 1000 + rng.randrange(10**6)
        used.add(ino)
        out.append((f"f{i:04d}".encode(), ino, attrs))
    return out


class FakeKernel:
    """QUERY2, QUERY3 and QUERY2_BATCH over a candidate list (the index), with the scan's rules
    (which kernel_equal.py shows equal to the kernel's). Its cursor is opaque and bound to the
    request: by default the offset in the answer; with keyset=True the last result's (value,
    inode), as the kernel's (spec-query-v2 section Q2b), so files changed between pages behave
    as on the kernel. Counts calls; can refuse a cursor (ESTALE: epoch, or stale_always); gives
    no path for the inodes in path_none (MOOB_RES_PATH_UNKNOWN or a path over 256 bytes) and
    flags MOOB_RES_VALUES_INCOMPLETE on those in incomplete."""

    def __init__(self, cands, query3=True, keyset=False, path_none=(), incomplete=()):
        self.cands, self.query3, self.keyset = cands, query3, keyset
        self.path_none, self.incomplete = set(path_none), set(incomplete)
        self.calls = 0
        self.epoch = 0             # a remount: cursors of an older epoch are refused
        self.stale_always = False
        self.flags_seen = set()    # the scoped argument of every call

    @property
    def byino(self):
        return {c[1]: c for c in self.cands}

    def _key(self, c, order):
        if order is None:
            return (c[1],)
        return (qm.sort_key(c[2][order.name]), c[1])

    def _answer(self, terms, order, cursor, limit):
        terms = list(terms)
        assert len(terms) <= u.MAX_TERMS
        qm.check_request(terms, order)
        self.calls += 1
        tag = bytes([self.epoch]) + hashlib.sha256(qm.describe(terms, order).encode()).digest()[:8]
        hits = [self.byino[m.ino] for m in run(self.cands, terms, order)]
        start = 0
        if cursor:
            if cursor[:9] != tag or self.stale_always:
                raise OSError(errno.ESTALE, "stale")
            if self.keyset:
                ino, t, ln = struct.unpack_from("<QBH", cursor, 9)
                lastkey = (ino,) if order is None else \
                    (qm.sort_key(Value(t, cursor[20:20 + ln])), ino)
                after = (lambda k: k < lastkey) if order is not None and order.descending \
                    else (lambda k: k > lastkey)
                hits = [c for c in hits if after(self._key(c, order))]
            else:
                start = struct.unpack_from("<Q", cursor, 9)[0]
        page = hits[start:start + limit]
        nxt = None
        if start + limit < len(hits):
            if self.keyset:
                c = page[-1]
                v = Value(0, b"") if order is None else c[2][order.name]
                body = struct.pack("<QBH", c[1], v.type, len(v.payload)) + v.payload
            else:
                body = struct.pack("<Q", start + limit)
            nxt = (tag + body).ljust(u.CURSOR, b"\0")
            assert len(nxt) == u.CURSOR
        return [qm.Match(None if c[1] in self.path_none else c[0].decode(), c[1])
                for c in page], nxt

    def page(self, fd, terms, order=None, cursor=None, limit=u.MAX_LIMIT, stats=None,
             scoped=False):
        self.flags_seen.add(scoped)
        return self._answer(terms, order, cursor, limit)

    def page3(self, fd, terms, names, order=None, cursor=None, limit=u.MAX_LIMIT, stats=None,
              scoped=False):
        self.flags_seen.add(scoped)
        if not self.query3:
            raise qm.Query3Unsupported()
        assert 0 < len(names) <= u.PROJ_MAX
        page, nxt = self._answer(terms, order, cursor, limit)
        byino = self.byino
        return [qm.Valued(m.path, m.ino, {n: byino[m.ino][2].get(n) for n in names},
                          m.ino in self.incomplete)
                for m in page], nxt

    def batch(self, fd, requests, page=u.MAX_LIMIT, stats=None, scoped=False):
        self.flags_seen.add(scoped)
        assert 0 < len(requests) <= u.BATCH_MAX
        self.calls += 1
        return [[qm.Match(None if m.ino in self.path_none else m.path, m.ino)
                 for m in run(self.cands, t, o)] for t, o in requests]


class FakeDomain:
    """The domain's files: by default what the index holds; files, {path: (ino, attrs)},
    makes them differ (a change behind the layer, a partial index record)."""

    def __init__(self, kernel, files=None):
        self.kernel, self.stats, self.query3 = kernel, {}, None
        self.files = files
        self.reads = 0

    def _file(self, path):
        if self.files is not None:
            return self.files.get(path)
        c = next((c for c in self.kernel.cands if c[0].decode() == path), None)
        return None if c is None else (c[1], c[2])

    def _file_values(self, path, ino, names):
        assert path is not None
        self.reads += 1
        f = self._file(path)
        if f is None or f[0] != ino:
            return None
        return {n: f[1].get(n) for n in names}

    def _read_values(self, path, ino, names):
        f = self._file(path)
        return qm.Valued(path, f[0], {n: f[1].get(n) for n in names}, False)


def find(kernel, where, order=None, limit=None, values=None, page=None, max_pages=1000,
         domain=None, pages=None):
    """Every page of a kernel find, followed by its cursor: the concatenated results. pages, a
    list, receives each Page."""
    d = domain or FakeDomain(kernel)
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
            if pages is not None:
                pages.append(p)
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
            k = FakeKernel(self.cands, query3=rng.random() < 0.8, keyset=rng.random() < 0.5)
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


def pairs(results):
    return [(m.path, m.ino) for m in results]


def kf(k, where, order, limit=None, cursor=None, values=None, page=None, domain=None):
    """One kernel_find call on the fake kernel."""
    d = domain or FakeDomain(k)
    conjs = forms.normalize(where, order)
    with mock.patch.object(qm, "kernel_page", k.page), \
            mock.patch.object(qm, "kernel_page3", k.page3), \
            mock.patch.object(qm, "kernel_batch", k.batch):
        return forms.kernel_find(d, -1, conjs, order, limit, cursor, values, page)


X, T = Value.of("x"), Value.of


class Review(unittest.TestCase):
    """The findings of the independent review of forms.py (journal 0341, 2026-12-15)."""

    def two(self):
        return [(b"a", 1, {"k": X, "t": T(1)}),
                (b"b", 2, {"k": X, "j": T(1), "t": T(2)})]

    def test_no_path_decided_on_the_index(self):
        """Finding 1: a result without a path is checked on QUERY3's values when the names
        fit the projection, and a Not on a value it has removes it."""
        k = FakeKernel(self.two(), path_none={2})
        order = Order("t", "int64")
        self.assertEqual(pairs(kf(k, [Term("k", "==", "x"), Not(Term("j", "==", 1))],
                                  order).results), [("a", 1)])
        self.assertEqual(pairs(kf(k, [Term("k", "==", "x"), Not(Term("j", "==", 2))],
                                  order).results), [("a", 1), (None, 2)])
        self.assertEqual(pairs(kf(k, [Term("k", "==", "x"), Not(Term("j", "==", 1))],
                                  None).results), [("a", 1)])

    def test_no_path_and_a_value_to_read_is_refused(self):
        """Finding 1: when a deciding value is not in QUERY3's projection (a fifth name, or no
        QUERY3) and the result has no path, find raises PathUnknown (a QueryRefused, so
        on_refusal="scan" answers from the walk) instead of dropping or keeping the file."""
        order = Order("t", "int64")
        five = [Term("k", "==", "x"), Not(Term("a", "exists")), Not(Term("b", "exists")),
                Not(Term("c", "exists")), Not(Term("j", "==", 1))]
        self.assertEqual(pairs(kf(FakeKernel(self.two()), five, order).results), [("a", 1)])
        cases = [(FakeKernel(self.two(), path_none={2}), five, order),
                 (FakeKernel(self.two(), query3=False, path_none={2}),
                  [Term("k", "==", "x")], order),
                 (FakeKernel(self.two(), query3=False, path_none={2}),
                  [Term("k", "==", "x"), Not(Term("j", "==", 1))], None)]
        for k, where, o in cases:
            with self.assertRaises(forms.PathUnknown, msg=(where, o)):
                kf(k, where, o)
            self.assertTrue(issubclass(forms.PathUnknown, qm.QueryRefused))
        # nothing to decide: the kernel's answer as it is
        k = FakeKernel(self.two(), query3=False, path_none={2})
        self.assertEqual(pairs(kf(k, [In("k", ["x", "y"])], None).results),
                         [("a", 1), (None, 2)])

    def test_no_path_values_shown(self):
        """A value shown to the caller that cannot be read (no path, beyond the projection) is
        None and the result is marked incomplete; the index's values are shown as they are."""
        cands = [(b"a", 1, {"k": X, "t": T(1), "b": T(5)}),
                 (b"b", 2, {"k": X, "j": T(1), "t": T(2), "b": T(6)})]
        k = FakeKernel(cands, path_none={2})
        got = kf(k, [Term("k", "==", "x")], Order("t", "int64"),
                 values=["k", "j", "a", "b"]).results
        self.assertEqual(got[0].values, {"k": X, "j": None, "a": None, "b": T(5)})
        self.assertFalse(got[0].incomplete)
        self.assertEqual(got[1].values, {"k": X, "j": T(1), "a": None, "b": None})
        self.assertTrue(got[1].incomplete)

    def test_values_incomplete_decided_on_the_index(self):
        """Finding 2: a residual term is checked on the index's value as QUERY3 returns it,
        even when MOOB_RES_VALUES_INCOMPLETE says getxattr may know more, so the answer does
        not depend on which four terms went to the kernel; the value shown is the file's."""
        attrs = {"k": X, "a": T(1), "b": T(1), "c": T(1), "t": T(2)}
        k = FakeKernel([(b"f", 7, attrs)], incomplete={7})       # the index lacks j
        d = FakeDomain(k, files={"f": (7, dict(attrs, j=T(1)))})  # the file has it
        rest = [Term("k", "==", "x"), Term("a", "==", 1), Term("b", "==", 1), Term("c", "==", 1)]
        j = Term("j", "==", 1)
        for order in (None, Order("t", "int64")):
            self.assertEqual(kf(k, rest + [j], order, domain=d).results, [], order)   # residual
            self.assertEqual(kf(k, [j] + rest, order, domain=d).results, [], order)   # pushed
            got = kf(k, [Term("k", "==", "x"), Not(Term("j", "exists"))], order, domain=d,
                     values=["j"]).results
            self.assertEqual(pairs(got), [("f", 7)])
            self.assertEqual(got[0].values, {"j": T(1)})

    def test_no_empty_trailing_page(self):
        """Finding 4: a full page whose last answer other conjunctions also hold ends with
        cursor None when nothing follows."""
        k = FakeKernel(self.two())
        order = Order("t", "int64")
        p = kf(k, [Or(Term("k", "==", "x"), Term("j", "==", 1))], order, limit=2)
        self.assertEqual(pairs(p.results), [("a", 1), ("b", 2)])
        self.assertIsNone(p.cursor)
        p = kf(k, [Or(Term("k", "==", "x"), Term("j", "==", 1))], order, limit=1)
        self.assertIsNotNone(p.cursor)

    def test_cursor_none_exactly_at_the_end(self):
        """Finding 4, at random: no page of a paged answer is empty, and the last has cursor
        None."""
        cands = corpus(random.Random(3), 120)
        for seed in range(40):
            rng = random.Random(seed)
            where = [Or(*[[Term("kind", "==", rng.choice(KINDS))] + rng.sample(
                [Term("n", ">=", rng.randint(-5, 5)), Term("flag", "exists")], rng.randint(0, 1))
                for _ in range(rng.randint(2, 4))])]
            order = rng.choice([Order("t", "time", True), Order("n", "int64")])
            got = []
            find(FakeKernel(cands, keyset=rng.random() < 0.5), where, order,
                 limit=rng.choice([1, 2, 5]), page=rng.choice([None, 2]), pages=got)
            for p in got if len(got) > 1 else ():
                self.assertTrue(p.results, (seed, where))
            self.assertIsNone(got[-1].cursor)

    def test_resume_from_the_start_pages_large(self):
        """Finding 5: a stream that starts again with answers already returned (a cursor made
        by the scan, or an ESTALE restart) fetches large pages until past them."""
        cands = corpus(random.Random(5), 300)
        order = Order("t", "time", True)
        where = [In("kind", ["a", "b"])]
        conjs = forms.normalize(where, order)
        want = oracle(cands, [[Term("kind", "==", "a")], [Term("kind", "==", "b")]], order)
        at = len(want) * 3 // 4
        self.assertGreater(at, 40)
        scan = forms.scan_find(None, cands, conjs, order, at, None, None)
        k = FakeKernel(cands, keyset=True)
        p = kf(k, where, order, limit=1, cursor=scan.cursor)
        self.assertEqual(pairs(p.results), want[at:at + 1])
        self.assertLessEqual(k.calls, 2)             # without: 16 rows a call
        k = FakeKernel(cands, keyset=True)
        first = kf(k, where, order, limit=at, page=4)
        k.epoch += 1
        k.calls = 0
        p = kf(k, where, order, limit=1, cursor=first.cursor, page=4)
        self.assertEqual(pairs(p.results), want[at:at + 1])
        self.assertLessEqual(k.calls, 4)             # one refused and one large, per stream

    def test_restarts_are_bounded(self):
        """MAX_RESTARTS ESTALE restarts per stream and call, then the error."""
        cands = corpus(random.Random(5), 300)
        k = FakeKernel(cands, keyset=True)
        k.stale_always = True
        with mock.patch.object(u, "MAX_LIMIT", 4), self.assertRaises(OSError) as cm:
            kf(k, [Term("kind", "==", "a")], Order("t", "time"), page=2)
        self.assertEqual(cm.exception.errno, errno.ESTALE)
        k.stale_always = False
        got = find(k, [Term("kind", "==", "a")], Order("t", "time"), page=2)
        self.assertEqual(pairs(got), oracle(cands, [[Term("kind", "==", "a")]],
                                            Order("t", "time")))

    def test_replaced_file_without_query3(self):
        """Finding 7: without QUERY3 the values are read from the file; a path that names
        another inode than the kernel's (renamed or replaced since) is a changed file and is
        left out, not checked on the other file's values."""
        k = FakeKernel(self.two(), query3=False)
        files = {"a": (1, {"k": X, "t": T(1)}), "b": (99, {"k": X, "t": T(2)})}
        d = FakeDomain(k, files=files)
        for order in (Order("t", "int64"), None):
            got = kf(k, [Term("k", "==", "x"), Not(Term("j", "exists"))], order, domain=d)
            self.assertEqual(pairs(got.results), [("a", 1)], order)

    def test_file_values_checks_the_inode(self):
        """Finding 7: Domain._file_values reads through a descriptor whose inode it checked:
        a path now naming another inode, or gone, gives None. (getxattr is faked: this runs
        on any system.)"""
        import tempfile
        from moobfs import Domain
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("a", "b"):
                with open(os.path.join(tmp, name), "w"):
                    pass
            ino = {n: os.stat(os.path.join(tmp, n)).st_ino for n in ("a", "b")}
            stored = {ino["a"]: {u.PREFIX + "k": Value.of("x").encode()}}

            def getxattr(fd, attr):
                try:
                    return stored[os.fstat(fd).st_ino][attr]
                except KeyError:
                    raise OSError(errno.ENODATA, "no data") from None

            d = Domain(tmp, backend="scan")
            with mock.patch.object(os, "getxattr", getxattr, create=True):
                self.assertEqual(d._file_values("a", ino["a"], ["k", "j"]), {"k": X, "j": None})
                self.assertIsNone(d._file_values("b", ino["a"], ["k"]))     # another inode
                self.assertIsNone(d._file_values("gone", ino["a"], ["k"]))

    def test_files_changed_between_pages(self):
        """The kernel's keyset guarantee carried by the merge: files changed between pages
        may be missed or repeated, every other file comes out exactly once, in order."""
        for seed in range(20):
            rng = random.Random(seed)
            cands = [list(c) for c in corpus(rng, 200)]
            k = FakeKernel(cands, keyset=True)
            order = rng.choice([Order("t", "time", True), Order("n", "int64")])
            where = [In("kind", ["a", "b", "c"])]
            exp = [[Term("kind", "==", v)] for v in "abc"]
            before = {ino for _, ino in oracle(cands, exp, order)}
            first = kf(k, where, order, limit=30, page=rng.choice([None, 4]))
            changed = set()
            for c in rng.sample(cands, 30):
                c[2] = dict(c[2])
                if rng.random() < 0.5:
                    c[2][order.name] = Value.time_ns(rng.randint(0, 40) * 10**9) \
                        if order.type == u.T_TIME else Value.of(rng.randint(-5, 5))
                else:
                    c[2]["kind"] = Value.of(rng.choice(KINDS))
                changed.add(c[1])
            after = oracle(cands, exp, order)
            out, cursor = list(first.results), first.cursor
            while cursor:
                p = kf(k, where, order, limit=rng.choice([1, 7]), cursor=cursor)
                out.extend(p.results)
                cursor = p.cursor
            got = [m.ino for m in out]
            stable = (before & {ino for _, ino in after}) - changed
            for ino in stable:
                self.assertEqual(got.count(ino), 1, (seed, ino))
            rank = {ino: i for i, (_, ino) in enumerate(after)}
            kept = [rank[i] for i in got if i in stable]
            self.assertEqual(kept, sorted(kept), seed)

    def test_double_zeroes(self):
        """-0.0 and 0.0 are two values (double_key): both kept apart by In, ordered -0.0
        first, and a cursor between them continues."""
        vals = [-1.0, -0.0, 0.0, -0.0, 0.0, 1.0, 0.0]
        cands = [(f"d{i}".encode(), 50 - i, {"d": Value.of(v), "k": X})
                 for i, v in enumerate(vals)]
        self.assertEqual(len(In("d", [0.0, -0.0, 0.0]).terms), 2)
        for desc in (False, True):
            order = Order("d", "double", desc)
            for where, exp in (([In("d", [0.0, -0.0])],
                                [[Term("d", "==", 0.0)], [Term("d", "==", -0.0)]]),
                               ([Term("k", "==", "x")], [[Term("k", "==", "x")]])):
                want = oracle(cands, exp, order)
                for keyset in (False, True):
                    got = find(FakeKernel(cands, keyset=keyset), where, order, limit=1)
                    self.assertEqual(pairs(got), want, (desc, where, keyset))
        got = find(FakeKernel(cands), [Term("d", "==", -0.0)], Order("d", "double"))
        self.assertEqual(sorted(m.ino for m in got), [47, 49])

    def test_values_projection(self):
        """values= gives each result its values, the index's (QUERY3) or the file's."""
        cands = corpus(random.Random(9), 150)
        byino = {c[1]: c[2] for c in cands}
        for query3 in (True, False):
            for order in (None, Order("t", "time", True)):
                got = find(FakeKernel(cands, query3=query3),
                           [In("kind", ["a", "b"]), Not(Term("flag", "==", True))], order,
                           limit=None if order is None else 7, values=["kind", "n", "s"])
                self.assertTrue(got)
                for m in got:
                    self.assertEqual(m.values, {n: byino[m.ino].get(n) for n in ("kind", "n", "s")})
                    self.assertFalse(m.incomplete)


def conjs_terms(conjs):
    return [t for c in conjs for t in c.kernel]


if __name__ == "__main__":
    unittest.main()
