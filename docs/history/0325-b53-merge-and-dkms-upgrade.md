# 0325 — Batch b53 merged, the fuzzing snapshot moved, and the DKMS kernel-upgrade step

Started: 2026-12-11, about 13:55 Brasília time. Status: **in progress** on branch
`claudiofp/b54-dkms-matrix`. Written by Claude Code (an AI assistant) for the maintainer. Effort
recorded: calendar time.

## Batch b53 merged

Pull request #232 carried journals 0323 and 0324: the stage-3 audit, ADR-0049, the fix R1 to
`layer/index.c`, the four exceptions and S11. All 25 checks passed, including the four KASAN
legs (6.12, 7.0.14, 7.3.3 and 7.3.4) and the six `Native Linux VM` jobs. The maintainer
approved the merge. It entered `main` on 2026-12-11 at 13:54 BRT as merge commit `32057c0`.

## The fuzzing snapshot

R1 changed `layer/`, so by ADR-0049 item 1 the rounds on `main-982bea0` no longer count. A new
snapshot, `main-32057c0`, was prepared on the dedicated host with the same script as
`main-982bea0` (journal 0322): a source archive of `32057c0` (`git archive`), the syzkaller
kernel 6.12.116 built there, and the descriptions checked against the repository's.

On 2026-12-11 the preparation ran from 13:54 to 14:31 BRT and exited 0. The source files were
unchanged by it (`sha256sum` before and after), and the syzkaller descriptions it installed,
`moobfs.txt` and `moobfs.txt.const`, equal the repository's. A 600-second smoke run on a copy
of the snapshot ended at 14:49 with exit 0: corpus 354, coverage 10 756, 19 882 executions, no
crash. The scheduled round's script, `nightly-host.sh`, now points to `main-32057c0`; the
previous one is kept as `nightly-host-982bea0.sh`.

Journal 0323 said the count starts with the first weekly round on a snapshot that holds b53.
The snapshot was ready before the round of Sunday 2026-12-13, so that round can be the first
of the four, and the round of 2027-01-03 the fourth, if `layer/` does not change and no round
leaves an open report.

## Scope of this batch

Items 5 and 6 of journal 0323, with no change to `layer/`, so the count above is not restarted:

- item 5: the DKMS kernel-upgrade step in a VM;
- item 6: stage 2 repeated on Debian 14 (7.3) and Ubuntu 26.04 (7.0).
