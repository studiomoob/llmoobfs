#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline checks for G6 episode timing; no wall clock or VM needed."""
import importlib.util
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "bench/client/g6_timing.py"
SPEC = importlib.util.spec_from_file_location("g6_timing", SOURCE)
timing = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(timing)
CHECKS = SOURCE.with_name("g6_checks.py")
CHECK_SPEC = importlib.util.spec_from_file_location("g6_checks", CHECKS)
checks = importlib.util.module_from_spec(CHECK_SPEC)
CHECK_SPEC.loader.exec_module(checks)


class Clock:
    def __init__(self):
        self.value = 1000.0

    def __call__(self):
        return self.value

    def advance(self, seconds=0.1):
        self.value += seconds


class Transitions(unittest.TestCase):
    def test_complete_episode_uses_elapsed_time_not_epoch(self):
        now = Clock()
        recorder = timing.TransitionClock(now)
        for stage in timing.STAGES:
            for path in timing.PATHS:
                now.advance()
                if stage in timing.MUTATIONS:
                    recorder.ack(stage, path)
                now.advance()
                recorder.usable(stage, path)
        data = recorder.complete()
        self.assertLess(data["moob"]["publish"]["ack_seconds"], 1)
        self.assertGreater(data["plain"]["restore"]["usable_seconds"],
                           data["plain"]["remount"]["usable_seconds"])
        problems = []
        checks._transitions({"transitions": data}, problems)
        self.assertEqual(problems, [])

    def test_missing_ack_or_prior_stage_is_rejected(self):
        now = Clock()
        recorder = timing.TransitionClock(now)
        with self.assertRaisesRegex(ValueError, "without publication acknowledgment"):
            recorder.usable("publish", "moob")
        with self.assertRaisesRegex(ValueError, "prior stage"):
            recorder.usable("update", "plain")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            recorder.complete()

    def test_duplicate_and_reversed_clock_are_rejected(self):
        now = Clock()
        recorder = timing.TransitionClock(now)
        recorder.ack("publish", "moob")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            recorder.ack("publish", "moob")
        now.value -= 1
        with self.assertRaisesRegex(ValueError, "backward"):
            recorder.usable("publish", "moob")


if __name__ == "__main__":
    unittest.main()
