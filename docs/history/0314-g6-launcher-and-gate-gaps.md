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

[ADR-0044](../decisions/0044-g6-gate-runs-under-virtme-ng.md) (proposed): the gate runs are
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

## Next step

With the maintainer: accept or change ADR-0044. Then the launcher pair and its preflight, the
cgroup calibration, the collector's missing fields, and the three gate runs.
