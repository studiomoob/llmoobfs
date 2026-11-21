# 0314 — G6: the gate launcher under virtme-ng (ADR-0044) and what the collector still lacks

Date: 2026-11-21. Work started at about 11:35 Brasília time. Status: **in progress.** Branch
`claudiofp/b42-g6`. Work done by Claude Code (an AI assistant) for the maintainer.

## Goal

The next step of journal 0311: decide the launcher of the formal G6 runs, then scope what is
left before the three gate runs of protocol section 15.

## Branch

`claudiofp/b42-g6` was rebased onto `main` at `8faeab7`. The only conflicts were the ends of
`docs/history/README.md` and `docs/retired-claims.txt`, where both sides had appended; both
sides were kept. Replaying the branch's own renumbering of journals 0254–0257 to 0307–0308 left
entries for files that no longer exist in the history index, and the G6 entries after 0313;
`b6b9df5` drops the missing ones and restores the numeric order.

## G5 assets on the test host

The test host was unreachable on 2026-11-19 and 2026-11-20 (no SSH, no ping) and came back on
2026-11-21 after the maintainer powered it on (uptime 47 min at 11:38).

`manifest.json` and `venv-packages.json`, kept outside the repository since journal 0308, were
copied to `/opt/g5-0197` on the test host. Their SHA-256 are the ones pinned in
`vm/g6-libvirt-guest.py` (`e97f0d1e…`, `74ffa9c2…`). Against them, on the test host: the
dataset hash matches; the 36 model files match by hash, and the directory holds no other file;
the venv's full package list equals `venv-packages.json`.

## Decision

[ADR-0044](../decisions/0044-g6-gate-runs-under-virtme-ng.md) (accepted by the maintainer on 2026-11-21): the gate runs are
launched with virtme-ng on the test host, the way every other VM test there runs, instead of in
a libvirt guest that does not exist there. Checks that depend on libvirt are replaced. The
hostname check becomes an exclusive-host check, and the dedicated data disk becomes a new
disposable image per run. The libvirt launcher stays in the tree but no longer launches the gate.

## What the gate checker reports on the smoke

`bench/client/g6_checks.py --evidence-dir … smoke.json` on the output of the smoke of journal
0311 (`G6_CHECK_FAIL`, as expected of an exploratory run). Beyond the smoke's smaller sample, it
names what the collector does not emit yet:

- `manifest`: the pinned dataset hash and the 110 ordered G5 question IDs;
- the full sample: 110 Q1, 110 Q2 and 100 Q3 queries in the publish stage (the smoke had 8, 8
  and 4);
- the raw inventory receipts per stage, caller and path, retained in the evidence directory
  (`g6-<stage>-<uid>-<path>-inventory.json`);
- `warm_seconds` (Q1 and Q3 samples per path), `cold_first_seconds` and `memory_peak_bytes` per
  path (the smoke records a cgroup peak for the query window, not yet in that shape);
- `live_freshness_seconds`, `recovery_seconds`, `relevance` (fusion, vector and lexical against
  G5), `access_leaks`, `partial_answers` and `readable_omitted`.

The smoke's publish stage became usable 4 622 s after the start, almost all of it embedding:
the full sample will take longer per run, which bounds how many runs fit in a day.

## Launcher (ADR-0044)

- `vm/g6_guest_checks.py`: the source, G5 Python and G5 asset checks moved out of
  `vm/g6-libvirt-guest.py`, which now calls them; its behaviour is unchanged. The source check
  names the one checkout as `safe.directory`, because the virtme-ng guest runs as root over a tree
  another user owns.
- `vm/g6-gate-host.sh RUN_ID COMMIT [calibrate]`: refuses another QEMU, virtme-ng, syzkaller or fio
  process (exact process names) and a 1-minute load average of 1.0 or more; checks the commit and a
  clean tree; builds the module; creates a new 16 GiB ext4 image labelled `moobg6gate`; runs the
  guest; records `host.txt` (times, load before and after, virtme-ng and QEMU versions). A run
  that finds one of those processes after the guest ends is marked void.
- `vm/g6-gate-guest.py`: in the guest, refuses a reused output, cgroup or mount path before any
  other check, then checks root in a VM, kernel headers, cgroup v2, the source, the G5 Python and
  assets, and the disk (label, not mounted, empty but `lost+found`); writes `preflight.json`.

Runs on the test host (fresh clones of the branch):

- `pf1` at `95bdd8c`, 11:54–11:55: `G6_GATE_PREFLIGHT_OK`, module SHA-256 `b0bea6d8…`.
- Negative round: a second `pf1` (run directory exists), a wrong commit, a tracked change: each
  refused with its own reason. The first attempt of the three was refused by the load check
  instead, 1.11 just after `pf1`'s VM; they were repeated once the load fell below 0.5.
- Guest-side negative: an image labelled `moobg6gate` holding one file: `G6_GATE_REFUSED:
  disposable disk is not new`, no `preflight.json`.
- `tests/test_g6_guest_checks.py`: a changed model file, an extra model file, a changed manifest
  and a changed dataset are refused; a reused output is refused before the guest or disk checks.

## Cgroup calibration (protocol section 15.3, "Memory")

`bench/client/g6_calibrate.py`, run by the launcher's `calibrate` mode on the run's own disk:
one domain of 8 000 files, then three phases, one query each by the domain's owner in a leaf of
a private cgroup v2 tree: `build-a` (after a remount, the query in leaf A builds the index),
`warm-b` (the same query in leaf B, index built) and `build-b` (after another remount, leaf B
builds). The module allocates its index with `GFP_KERNEL_ACCOUNT` from kmalloc caches, which
`memory.stat` reports as `slab_unreclaimable`. The criterion was written before the first run:
the building leaf's `slab_unreclaimable` + `vmalloc` growth is at least 50 % of the `index_used`
growth and the other leaf's under 10 %; the warm query builds nothing and charges under 10 %.

Run `cal1` at `3ab951f`, 12:00–12:19: `G6_CALIBRATION_PASS`.

| phase | `index_used` growth | leaf A charged | leaf B charged |
| --- | --- | --- | --- |
| build-a (A builds) | 3 429 981 | 5 256 336 | 0 |
| warm-b (B queries) | 0 | -2 640 | 3 896 |
| build-b (B builds) | 3 429 981 | -2 848 | 5 252 072 |

The build charges 1.53 times `index_used` to the building cgroup, and nothing to the other; the
first leaf's charge fell to about 4 KiB after the remount freed its index. The guest exposes
`memory.peak`, `memory.stat` (with `vmalloc`) and per-leaf accounting. Negative round, offline:
`tests/test_g6_calibrate.py` makes the criterion fail a charge in the other leaf, a build that
charged nothing, a warm query that built and an index that did not grow. Evidence:
`bench/results/2026-11-21-g6-calibration/`.

## Duration, and the oracle's vector memo (D6)

Each snapshot runs a fresh oracle per uid and a fresh inventory per uid and path. Each one
embedded every file again. In the smoke (3 022 files), a stage after the publication took 38 to
48 minutes. The full sample has about 54 000 files, and one G5 pass took about five hours
(`G5_BUILD` 17 860 to 18 037 s). One gate run would take about four days, the three runs about
twelve, all of it on the exclusive test host.

The maintainer chose, on 2026-11-21, a per-run memo of content vectors for the oracle and the
inventory: protocol section 15.6, D6 (accepted). Alternatives were running the protocol as
written, or measuring a reduced run first.
- `g5_retrieval.py --vector-memo` is accepted by the oracle and the inventory only; the search and
  watch commands refuse it.
- There is one SQLite file per uid, created by the run, keyed by the SHA-256 of the text and
  bound to the model path.
- The first 25 hits of each process, and every hit in one sixty-fourth of the key space, are
  encoded again and must be byte-identical (`G6_VECTOR_MEMO_MISMATCH` otherwise).
- `tests/test_g6_vector_memo.py` covers: a stored vector is returned, hits are only partly
  re-encoded, a forged stored vector stops the process, and another model's memo is refused.

## The collector (D7, proposed)

`bench/client/g6_gate.py` follows the smoke's seven stages with the full sample and emits every
field `g6_checks.py` reads. Section 15.6 records how each remaining field is measured (D7,
proposed to the maintainer before any gate run):
- warm Q1/Q3 from a `--timed` pass per uid and path;
- live freshness from 100 new `team` memories per path (`question_id` `g6-live`), read in uid
  1001's watcher log;
- recovery from the four watchers' restarts in the watcher-restart and remount stages;
- the cold query and the memory peak as in the smoke;
- leaks and partial answers counted over every answer the run receives;
- the raw inventory files copied to `evidence/` with their hashes checked.

While the watchers build, an oracle per uid fills that uid's memo. `--trial` runs the same code
on the smoke's six instances; the checker then fails on the sample size, as it must. The
launcher gained the modes `trial` and `gate`.

## Next step

The collector trial on the test host; then the maintainer's decision on D7; then the three gate runs.
