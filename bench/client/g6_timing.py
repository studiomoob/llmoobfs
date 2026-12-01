#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Monotonic acknowledgment-to-usable observations for one G6 episode."""
import time

STAGES = ("publish", "update", "revoke", "delete", "watcher_restart", "remount", "restore")
MUTATIONS = frozenset(("publish", "update", "revoke", "delete"))
PATHS = ("moob", "plain")


class TransitionClock:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.start = clock()
        self.data = {path: {} for path in PATHS}

    def _elapsed(self):
        elapsed = self.clock() - self.start
        if elapsed < 0:
            raise ValueError("monotonic clock moved backward")
        return elapsed

    def ack(self, stage, path):
        if stage not in MUTATIONS or path not in PATHS:
            raise ValueError("invalid acknowledgment stage or path")
        item = self.data[path].setdefault(stage, {})
        if item:
            raise ValueError("duplicate or late acknowledgment")
        item["ack_seconds"] = self._elapsed()

    def usable(self, stage, path):
        if stage not in STAGES or path not in PATHS:
            raise ValueError("invalid usable stage or path")
        data = self.data[path]
        index = STAGES.index(stage)
        if any(previous not in data or "usable_seconds" not in data[previous]
               for previous in STAGES[:index]):
            raise ValueError("prior stage has no usable observation")
        item = data.setdefault(stage, {})
        if "usable_seconds" in item:
            raise ValueError("duplicate usable observation")
        if stage in MUTATIONS and "ack_seconds" not in item:
            raise ValueError("usable context without publication acknowledgment")
        elapsed = self._elapsed()
        if stage in MUTATIONS and elapsed < item["ack_seconds"]:
            raise ValueError("usable context precedes acknowledgment")
        item["usable_seconds"] = elapsed

    def complete(self):
        if any(list(self.data[path]) != list(STAGES) or
               any("usable_seconds" not in self.data[path][stage] for stage in STAGES)
               for path in PATHS):
            raise ValueError("incomplete seven-stage episode")
        return self.partial()

    def partial(self):
        return {path: {stage: dict(values) for stage, values in stages.items()}
                for path, stages in self.data.items()}
