#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The G6 calibration criterion fails charges that land in the wrong cgroup."""
import copy
import importlib.util
from pathlib import Path
import sys
import types
import unittest

CLIENT = Path(__file__).resolve().parents[1] / "bench/client"
# The mounted helpers need the VM's Python packages; the criterion does not.
for name, attrs in (("g1_mounted", ("ALICE", "ensure_users", "get_info", "mount_layer", "plant",
                                    "prepare_domains", "run", "umount")),
                    ("g4_mounted", ("load_module",)), ("g6_memcg", ("CgroupTree",))):
    stub = types.ModuleType(name)
    for attr in attrs:
        setattr(stub, attr, None)
    sys.modules.setdefault(name, stub)
SPEC = importlib.util.spec_from_file_location("g6_calibrate", CLIENT / "g6_calibrate.py")
cal = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cal)

# The observed run of journal 0314 (calibration.json of run cal1), reduced to what judge reads.
OBSERVED = [
    {"phase": "build-a", "index_growth": 3429981,
     "charged_growth": {"u1001-moob": 5256336, "u1001-plain": 0}},
    {"phase": "warm-b", "index_growth": 0,
     "charged_growth": {"u1001-moob": -2640, "u1001-plain": 3896}},
    {"phase": "build-b", "index_growth": 3429981,
     "charged_growth": {"u1001-moob": -2848, "u1001-plain": 5252072}},
]


class Criterion(unittest.TestCase):
    def test_observed_run_passes(self):
        self.assertEqual(cal.judge(OBSERVED), [])

    def test_charge_to_the_other_leaf_fails(self):
        phases = copy.deepcopy(OBSERVED)
        phases[0]["charged_growth"] = {"u1001-moob": 0, "u1001-plain": 5256336}
        problems = cal.judge(phases)
        self.assertTrue(any("u1001-moob charged 0 < 50 %" in p for p in problems))
        self.assertTrue(any("u1001-plain charged 5256336 >= 10 %" in p for p in problems))

    def test_uncharged_build_fails(self):
        phases = copy.deepcopy(OBSERVED)
        phases[2]["charged_growth"]["u1001-plain"] = 0
        self.assertTrue(any(p.startswith("build-b:") for p in cal.judge(phases)))

    def test_warm_query_that_builds_fails(self):
        phases = copy.deepcopy(OBSERVED)
        phases[1]["index_growth"] = 100
        self.assertTrue(any("a build ran" in p for p in cal.judge(phases)))

    def test_index_that_did_not_grow_fails(self):
        phases = copy.deepcopy(OBSERVED)
        phases[0]["index_growth"] = 0
        self.assertTrue(any("did not grow" in p for p in cal.judge(phases)))


if __name__ == "__main__":
    unittest.main()
