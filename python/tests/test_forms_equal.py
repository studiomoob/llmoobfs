# SPDX-License-Identifier: LGPL-2.1-or-later
"""Checks of python/tests/forms_equal.py's two modes that need neither Linux nor the module
(journal 0341, addendum of 2026-12-15): the choice of the mode, and that the reduced mode's
expressions, over the same seeded corpus, still cover In, Or, Not, more than four terms, both
orders and paged ordered answers, for root and for the uids. python3 -m unittest discover -s
python/tests"""
import gzip
import os
import random
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
sys.path.insert(0, HERE)

import forms_equal as fe  # noqa: E402
from moobfs import In, Not, Or, Value  # noqa: E402
from moobfs import forms  # noqa: E402


def draw(name):
    """The corpus (two domains of indexed candidates, as the oracle takes them) and the
    expressions a run in mode name draws, in main's order."""
    rng = random.Random(fe.SEED)
    doms = ([], [])
    for d, i, attrs, action in fe.corpus_plan(rng):
        if action is None:
            doms[d].append((f"m{i:04d}".encode(), len(doms[d]) + 1,
                            {k: Value.of(v) for k, v in attrs.items()}))
    return doms, [fe.rand_expression(rng) for _ in range(fe.PLANS[name]["exprs"])]


def key(expression):
    where, exp, order = expression
    return repr(where), repr(exp), order and (order.name, order.type, order.descending)


class Mode(unittest.TestCase):
    def test_variable_wins(self):
        self.assertEqual(fe.mode({"MOOBFS_FORMS_MODE": "full"}, lambda: True), "full")
        self.assertEqual(fe.mode({"MOOBFS_FORMS_MODE": "reduced"}, lambda: False), "reduced")
        with self.assertRaises(ValueError):
            fe.mode({"MOOBFS_FORMS_MODE": "fast"}, lambda: False)

    def test_sanitizer_kernel_chooses_reduced(self):
        self.assertEqual(fe.mode({}, lambda: True), "reduced")
        self.assertEqual(fe.mode({}, lambda: False), "full")

    def test_config_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.gz")
            for text, want in (("CONFIG_EXT4_FS=y\nCONFIG_KASAN=y\n", True),
                               ("CONFIG_KMSAN=y\n", True), ("CONFIG_KCSAN=y\n", True),
                               ("# CONFIG_KASAN is not set\nCONFIG_KASAN_STACK=y\n", False)):
                with gzip.open(path, "wt") as f:
                    f.write(text)
                self.assertEqual(fe.sanitizer_kernel(path), want, text)
            self.assertFalse(fe.sanitizer_kernel(os.path.join(tmp, "absent.gz")))


class ReducedCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = fe.PLANS["reduced"]
        cls.doms, cls.exprs = draw("reduced")

    def test_reduced_is_a_prefix_of_full(self):
        _, full = draw("full")
        self.assertEqual([key(e) for e in full[:len(self.exprs)]], [key(e) for e in self.exprs])
        for k in ("exprs", "uid_exprs", "kpage3"):
            self.assertLess(self.plan[k], fe.PLANS["full"][k])
        self.assertNotIn(1, self.plan["limits"])
        self.assertEqual(self.plan["limit1"], 0)
        self.assertIsNone(self.plan["scan_limit"])

    def survey(self, exprs, cands):
        seen = {"valid": 0, "nonempty": 0, "or": 0, "in": 0, "not": 0, "over4": 0,
                "unordered": 0, "paged": 0, "paged_kpage3": 0}
        ordered = 0
        for where, exp, order in exprs:
            try:
                forms.normalize(where, order)
            except ValueError:
                continue
            seen["valid"] += 1
            want = fe.oracle(cands, exp, order)
            seen["nonempty"] += bool(want)
            parts = where[0].conjunctions if len(where) == 1 and isinstance(where[0], Or) else [where]
            seen["or"] += len(parts) > 1
            seen["in"] += any(isinstance(p, In) for c in parts for p in c)
            seen["not"] += any(isinstance(p, Not) for c in parts for p in c)
            seen["over4"] += any(len(c) > 4 for c in exp)
            if order is None:
                seen["unordered"] += 1
                continue
            paged = len(want) > max(x for x in self.plan["limits"] if x is not None)
            seen["paged"] += paged
            seen["paged_kpage3"] += paged and ordered < self.plan["kpage3"]
            ordered += 1
        return seen

    def test_root_run_covers_every_form(self):
        for d, cands in enumerate(self.doms):
            seen = self.survey(self.exprs, cands)
            for k in ("or", "in", "not", "over4", "unordered", "paged", "paged_kpage3"):
                self.assertGreater(seen[k], 0, (d, k, seen))
        seen = self.survey(self.exprs, self.doms[0])
        # main's weakness gate, predicted on the plan's corpus
        self.assertGreaterEqual(seen["valid"], self.plan["exprs"] * 2 // 3, seen)
        self.assertGreaterEqual(seen["nonempty"], seen["valid"] // 2, seen)

    def test_uid_runs_page(self):
        for cands in self.doms:
            seen = self.survey(self.exprs[:self.plan["uid_exprs"]], cands)
            self.assertGreater(seen["paged"], 0, seen)
            self.assertGreater(seen["or"] + seen["in"], 0, seen)


if __name__ == "__main__":
    unittest.main()
