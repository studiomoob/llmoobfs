# SPDX-License-Identifier: GPL-2.0-only
"""bench/m4-batch-summary: the QUERY2_BATCH decision rule of ADR-0045 over a bench/m4-batch.sh run.

Usage: python3 m4-batch-summary.py OUT_DIR

Per repetition r, from OUT_DIR/one/rep<r>/v2-dom/w3.0.rec and OUT_DIR/batch/rep<r>/v2-dom/w3.0.rec:
  A_r = the sum over the single requests (shapes 1..n) of each shape's median duration;
  B_r = the median duration of the batch (shape n + 1), which carries the same n requests.
The unit of observation is the repetition (calls within one are not independent). Reported: the
median of A and B over repetitions, the median of the paired relative difference (B_r - A_r) / A_r
and its 95 % percentile bootstrap interval over repetitions (10 000 resamples, fixed seed), and
the rule's reading: kept if the interval includes or is below zero (the batch is no slower).
Also checks that each batch call's count equals the sum of the single requests' counts.
Standard library only.
"""
import os
import random
import statistics
import struct
import sys

REC = struct.Struct("<IIQQIi")  # bench_rec: workload, op, start_ns, dur_ns, proc, result


def read(path):
    by = {}
    with open(path, "rb") as f:
        data = f.read()
    for k in range(len(data) // REC.size):
        _w, op, _s, dur, _p, res = REC.unpack_from(data, k * REC.size)
        by.setdefault(op >> 8, []).append((dur, res))
    return by


def main():
    out = sys.argv[1]
    reps = sorted(int(d[3:]) for d in os.listdir(os.path.join(out, "one")) if d.startswith("rep"))
    a, b, rel = [], [], []
    for r in reps:
        one = read(os.path.join(out, "one", f"rep{r}", "v2-dom", "w3.0.rec"))
        bat = read(os.path.join(out, "batch", f"rep{r}", "v2-dom", "w3.0.rec"))
        n = len(one)
        if set(bat) != {n + 1}:
            print(f"EQUIV_FAIL rep {r}: batch shapes {sorted(bat)} for {n} single shapes")
            continue
        if any(res < 0 for v in list(one.values()) + list(bat.values()) for _d, res in v):
            print(f"EQUIV_FAIL rep {r}: an error was recorded")
            continue
        total = sum(one[s][0][1] for s in one)
        if any(res != total for _d, res in bat[n + 1]):
            print(f"EQUIV_FAIL rep {r}: batch count differs from {total}")
            continue
        ar = sum(statistics.median(d for d, _ in one[s]) for s in one)
        br = statistics.median(d for d, _ in bat[n + 1])
        a.append(ar); b.append(br); rel.append((br - ar) / ar)
    if not rel:
        print("no repetition to compare")
        return 1
    rng = random.Random(1)
    boots = sorted(statistics.median(rng.choice(rel) for _ in rel) for _ in range(10000))
    lo, hi = boots[249], boots[9749]
    print(f"repetitions: {len(rel)}")
    print(f"one by one, sum of medians: median {statistics.median(a) / 1000:.1f} us")
    print(f"batch, median: median {statistics.median(b) / 1000:.1f} us")
    print(f"paired difference (batch - one by one) / one by one: median {statistics.median(rel) * 100:+.1f} %,"
          f" 95 % interval {lo * 100:+.1f} .. {hi * 100:+.1f} %")
    if len(rel) < 30:
        print("note: fewer than 30 repetitions; the method asks for 30")
    print("rule (ADR-0045): " + ("KEEP: the batch is no slower (the interval includes or is below zero)" if lo <= 0
                                 else "the batch is slower: record the cost; the item stays as it is"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
