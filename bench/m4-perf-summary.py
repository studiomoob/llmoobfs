# SPDX-License-Identifier: GPL-2.0-only
"""bench/m4-perf-summary: M4-W of ADR-0045, the bytes written to the device during W1 and W4.

Usage: python3 m4-perf-summary.py OUT_DIR

Per repetition r of a bench/m4-perf.sh run, from OUT_DIR/rep<r>/{layer,plain}/diskstats.*:
the sectors written (field 10 of /proc/diskstats, 512-byte units) between before-w1 and
after-w1, and between before-w4 and after-w4; each snapshot follows a sync, so the delta
includes the writeback the workload caused. Reported per workload: the median MiB written by
each system over repetitions, and the median of the paired ratio layer / plain with its 95 %
percentile bootstrap interval over repetitions (10 000 resamples, fixed seed). Standard library
only.
"""
import os
import random
import statistics
import sys


def sectors(path):
    with open(path) as f:
        return int(f.read().split()[9])


def main():
    out = sys.argv[1]
    reps = sorted(int(d[3:]) for d in os.listdir(out) if d.startswith("rep") and d[3:].isdigit())
    for w in ("w1", "w4"):
        mib = {"layer": [], "plain": []}
        ratio = []
        for r in reps:
            v = {}
            for s in mib:
                d = os.path.join(out, f"rep{r}", s)
                v[s] = (sectors(os.path.join(d, f"diskstats.after-{w}")) -
                        sectors(os.path.join(d, f"diskstats.before-{w}"))) * 512 / 2**20
                mib[s].append(v[s])
            if v["plain"] > 0:
                ratio.append(v["layer"] / v["plain"])
        if not ratio:
            print(f"{w.upper()}: no repetition with bytes written")
            continue
        rng = random.Random(1)
        boots = sorted(statistics.median(rng.choice(ratio) for _ in ratio) for _ in range(10000))
        print(f"{w.upper()}: repetitions {len(ratio)}; written, median: plain {statistics.median(mib['plain']):.1f} MiB,"
              f" layer {statistics.median(mib['layer']):.1f} MiB; layer / plain median {statistics.median(ratio):.3f}"
              f" (95 % interval {boots[249]:.3f} .. {boots[9749]:.3f})")
    if len(reps) < 30:
        print("note: fewer than 30 repetitions; the method asks for 30")
    return 0


if __name__ == "__main__":
    sys.exit(main())
