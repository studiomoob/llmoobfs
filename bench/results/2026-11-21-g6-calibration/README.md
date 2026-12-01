# G6 cgroup charge calibration, 2026-11-21 (journal 0314)

Run `cal1` on the test host: `sh vm/g6-gate-host.sh cal1 3ab951fd4512e37bf197c8e7ed5caebbf584966b calibrate`
(ADR-0044 launcher; virtme-ng 1.42, host kernel 6.12.111+deb13-amd64, 4 vCPUs, 8 GiB).

| file | content |
| --- | --- |
| `host.txt` | host-side record: commit, kernel, times, load before and after, virtme-ng and QEMU versions |
| `preflight.json` | guest preflight: module and G5 asset hashes, Python, disposable disk |
| `calibration.json` | the three phases of `bench/client/g6_calibrate.py`, their charges and the verdict |

Result: `G6_CALIBRATION_PASS`. With 8 000 files in one domain, the query that built the index charged
5 256 336 bytes of `slab_unreclaimable` to its own leaf for 3 429 981 bytes of `index_used` (1.53 times)
and nothing to the other leaf; the same query with the index built charged 3 896 bytes; after a
remount, the build in the other leaf charged it 5 252 072 bytes, and the first leaf's charge fell to
about 4 KiB as the old index was freed.
