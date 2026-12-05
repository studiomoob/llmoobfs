# 0318 — Projection: `QUERY3` returns attribute values with the results (ADR-0014, ADR-0046)

Started: 2026-12-03, about 08:00 Brasília time. Ended: 2026-12-03, about 11:40 (calendar time,
for an estimate of M). Status: **done**, pending the pull request and the maintainer's merge. Branch
`claudiofp/b48-projection`. Written by Claude Code (an AI assistant) for the maintainer.
Effort recorded: calendar time. The estimate of ADR-0046 is M (one to three days).

## Goal

Build the projection that [ADR-0014](../decisions/0014-query-value-projection.md) designed and
that [ADR-0046](../decisions/0046-projection-resumes.md) made the next kernel feature, after M4
measured that reading the results' attributes costs 34 to 68 times the query (journal 0317).
The batch contains:

- the specification revision;
- the kernel;
- the tests ADR-0014 lists;
- the SQLite extension's use of `colUsed`;
- the batch's full VM suite and KASAN/lockdep run;
- the measurement of ADR-0046, decision 2.

Nothing else enters the kernel in this batch.

## Decisions

- **ADR-0047** (accepted by the maintainer on 2026-12-03). The command is
  `_IOWR('M', 5, struct moob_query3)`: it keeps the letter of the interface, for ADR-0026's
  reasons, which amends decision 4 of ADR-0014. There is no version 3 batch, and
  `QUERY2_BATCH` refuses version 3 requests.
- **Interface details**, settled in the specification revision (`docs/spec-query-v2.md` §4.6)
  where ADR-0014 left them open:
  - **Request.** `struct moob_query3` embeds a `struct moob_query2` as `base`, with version 3, so
    the validation, plans, authorization and cursors are QUERY2's. After the base come the
    values buffer (pointer, size up to 1 MiB, bytes used), `nproj`, and four 65-byte name slots.
    - Each name must be valid and given once. The rest of each slot and every unused slot are
      zero.
    - `pad`, `pad2` and `reserved` are zero.
    - Sizes: 4 976 bytes for the request and 280 for a result, with no implicit padding (checked
      by `BUILD_BUG_ON` and `-Wpadded`).
  - **Values.** Each value is a 4-byte head (`type`, `flags`, `len`) and its payload, packed in
    `proj` order with no alignment. An absent value has type 0. A record says where its values
    are (`values_off`, `values_len`).
  - **A buffer that is too small.** A result whose values do not fit ends the page, with a
    cursor. If the first result does not fit, the call returns `ERANGE`, as `getxattr` does.
    `MOOB_PROJ_RESULT_MAX` (4 112 bytes) always fits one result.
  - **`MOOB_RES_VALUES_INCOMPLETE`.** A result flag for values that may not really be absent.
    It is set in two cases:
    - the index's record of the file is not whole (F1 of journal 0266);
    - with an inode-labelling LSM, the caller may not read a projected attribute, which is then
      returned as absent.

    A result is never dropped because of its projection, so `QUERY3` returns QUERY2's results.
  - **Cursors.** The projection is not part of the query digest, so a cursor continues the same
    query under either version.

## Changes

- `include/moobfs_ioctl.h`: `MOOB_IOC_QUERY3` and its structures and constants.
- `layer/index.c`:
  - **Gathering the values.** `cand_values()` copies, under the index lock, the values of the
    projected names from the record's entries (`entry_find()`), the same entries the terms were
    tested on. It writes them into the chunk's arena, as the result's name is written.
  - **Authorization.** `caller_may_get_proj()` authorizes each projected name as `getxattr`
    would. It is called only where the terms are already authorized that way, with a labelling
    LSM (finding F6).
  - **Paging.** `put_result3()` and `vals_emit()` write the version 3 records and the values,
    and `query_run()` ends the page when the values do not fit.
  - **The command.** `query3_validate()` and `do_query3()` handle the request.
    `query2_validate()` takes the expected version, and `QUERY2_BATCH` asks for version 2. The
    records and values are copied to the caller only after `query_sem` is released (finding F7).
- `layer/main.c`, `layer/moobl.h`: the per-file query buffer (`moobl_qbuf_get`) is now sized in
  bytes. It holds a `QUERY3`'s records and values in one reused allocation, as it held the
  results (journal 0139).
- `tests/proj.c` and the suite step for each lower:
  - Every projected value is compared with `getxattr`: string, int64, double, bool and time;
    absent for an attribute the file lacks, for a raw attribute, and for a name no file carries.
  - `QUERY3` must return the same results as `QUERY2` on the plain, equality and ordered plans.
  - A small buffer must page.
  - Every case of the specification's list of invalid requests is checked, including `ERANGE`,
    `EFAULT` and a version 3 request sent to `QUERY2_BATCH`.
  - These checks run in a homogeneous domain and in a domain in fallback.
- `sqlite/moobfs_vtab.c`:
  - **Choosing the columns.** `xBestIndex` picks up to four columns the statement uses
    (`colUsed`). It leaves out raw columns and columns under an equality, and the plan shows
    them as `VALUES`.
  - **Reading them.** `xFilter` asks `QUERY3` for those columns, one request at a time.
    `xColumn` reads their values from the reply, and reads with `getxattr` any value marked
    uncertain.
  - **An older module.** If the module refuses `QUERY3` (`ENOTTY` or `EINVAL`), the table goes
    back to `QUERY2` and `getxattr`.
- `bench/readcost.c` `--proj` and `bench/m4-projection.sh` `--proj`: the measurement of
  ADR-0046, decision 2. It compares the query with values (`qproj`) with the query plus
  `getxattr` by path of the same names (`pnames`). In its first round it checks every value
  against `getxattr`.
- `vm/syzkaller/moobfs.txt`: `ioctl$MOOB_IOC_QUERY3`.
  - Its constant was added by hand: `_IOWR('M', 5, 4976)`, which is 3547352325.
  - `syz-extract` regenerates the constants file at the next round.

## Tests run

On the test host (Mac mini, Debian 13, kernel 6.12.111):

- `make layer` built without warnings, and `make checkpatch` printed OK.
- `tests/proj.c` built with gcc and clang under `-Wall -Wextra -Werror`.
- The SQLite extension and `tests/sqlq.c` built with gcc and clang under `-Wconversion
  -Wshadow -Werror`.
- `MOOB_ONLY=ext4 make vm-test` (KVM, Debian 6.12.111 guest):
  - The first run failed in `q3-invalid`. The test's own reset carried a nonzero
    `base.reserved` from the case before it into the `ERANGE` case, which then got `EINVAL`.
    That was a fault of the test, not of the kernel, and it was fixed.
  - The second run passed: `QUERY3_PROJ_PASS: ext4, homogeneous and in fallback` and
    `MOOBFS_ONLY_PASS`.

- `MOOB_ONLY="btrfs xfs sqlext"`:
  - `QUERY3_PROJ_PASS` on btrfs and on XFS. Each lower ran ten checks: five plans, homogeneous
    and in fallback. They compared 4 to 120 values each, absent ones included; `pages` took 7
    pages of a 300-byte buffer.
  - `sqlext` failed: `sqlq` aborted with "double free or corruption". The cause was a bug of
    this branch in the extension: `xFilter` allocated the single request of a statement
    without an `IN` list without zeroing it, and `mv_reqs_free()` then freed the new `q3`,
    `res3` and `vals` fields of that uninitialised memory. The request is now zeroed, as the
    `IN` path already did.
  - `MOOB_ONLY=sqlext` was rerun and passed: `SQLEXT_PASS: 33 statements equal to the ordinary
    table`. The plans show the projected columns, for example `kind EXISTS; VALUES
    kind,agent,created,score`.
- **Negative round** (`MOOB_ONLY=ext4`). The module was built with `cand_values()` flipping the
  last byte of every projected payload. The suite failed at its first check, as it should:
  `proj: FAIL: o1.md: kind is type 1 len 4, getxattr type 1 len 4`, then
  `MOOBFS_VM_FAIL: q3-plain-homogeneous-ext4`. The check is not vacuous.

- **Full `make vm-test`** (KVM, Debian 6.12.111 guest), 09:23 to 09:44 BRT, on the commit before
  `50dff11` plus the `sqlext` fix. It ended with `MOOBFS_VM_PASS`, `MOOBFS_LAYER_PASS` and
  `MOOBFS_ACCEPTANCE_PASS`, among them `QUERY3_PROJ_PASS` on ext4, btrfs and XFS and
  `SQLEXT_PASS`.
- **Local KASAN/lockdep suite** (`vm/kasan-local.sh`, its 6.12 leg), 09:44 to 10:58 BRT:
  `MOOBFS_KASAN_PASS: layer suite under KASAN, UBSAN and lockdep with no kernel diagnostics`.
- The other kernels of the CI matrix (6.12.113, 6.12.115, 7.0, 7.3.3, 7.3.4, and KASAN on 7.0,
  7.3.3 and 7.3.4) run on the pull request.

## Measurement (ADR-0046, decision 2)

**Setup.** `bench/m4-projection.sh --proj kind,created,score,pinned` ran on the test host, on
bare metal (6.12.111), with the CPU frequency held. It used the module and tools at `50dff11`
and the projection rule's shape and data set: profile 8, S6, `namespace AND agent` on `ns3`,
253 results of 7.3 attributes each, as uid 1001. It ran 30 repetitions, each with a fresh
`insmod`, after a discarded warm-up, with 50 rounds per repetition. The run lasted from 11:00
to 11:03 BRT. A one-repetition trial ran before it.

**Results.** Round medians, median over the repetitions. The intervals are 95 % bootstrap
intervals.

| Lower | `QUERY2` | `QUERY3`, 4 values | `QUERY2` + `getxattr` of the 4 by path | `QUERY3` / `QUERY2` | (`QUERY2` + reads) / `QUERY3` |
|---|---|---|---|---|---|
| ext4 | 157 µs | 256 µs | 4 687 µs | 1.63 (1.62 .. 1.64) | 18.3 (18.2 .. 18.4) |
| btrfs | 154 µs | 270 µs | 5 796 µs | 1.75 (1.74 .. 1.75) | 21.5 (21.4 .. 21.7) |
| XFS | 151 µs | 236 µs | 3 965 µs | 1.57 (1.56 .. 1.57) | 16.8 (16.7 .. 16.8) |

**Reading.** The outcome is the one ADR-0046 expected:

- The query with values costs a small multiple of the query, 1.6 to 1.75 times: about 85 to 115
  µs more for 253 results, or 0.3 to 0.5 µs per result for four values.
- Reading the same values with `getxattr` costs 16.8 to 21.5 times as much, about 15 to 22 µs
  per result.
- In the first round of every repetition, `readcost` checked each projected value against
  `getxattr`, and all of them matched.

**Other columns of the run.** The measures of M4 came out close to the journal 0316 run:

- the query took 151 to 157 µs (M4: 159 to 181);
- reading all attributes by path took 58 to 81 times the query (M4: 55 to 68).

btrfs's by-path reads were 12.5 ms against M4's 12.3 ms. The query was faster in this run
(154 against 181 µs), which raises the ratio. These are two runs of the same module code on
the read path, a day apart. Nothing was concluded from the difference.

Evidence: [`bench/results/2026-12-03-macmini-projection/`](../../bench/results/2026-12-03-macmini-projection/README.md).


## Pull request #227, first CI run

The first CI run had 23 checks passing and 2 failing.

- **Static analysis** (`make static`): two new findings in this batch's code.
  - **clang**, `unix.cstring.NullArg`: a path on which `vals_emit()` would copy from a null
    `c->vals`. A candidate of a `QUERY3` always has its values, because a failing
    `cand_values()` fails the query; the function now returns early under `WARN_ON_ONCE`.
  - **Coccinelle**, "alloc with no test": `do_query3()` tested its `kzalloc()` only through
    the buffer that followed; it now tests it at once.

  After the fix, `make static` on the test host printed `STATIC_OK tools=7 findings=6, all in
  the baseline`, and `make checkpatch` passed.
- **KASAN/lockdep on 7.0.14**: the kernel source download failed on the runner
  (`curl: (92) HTTP/2 stream 1 was not closed cleanly: PROTOCOL_ERROR`) before any test ran.
  It is a network failure, unrelated to the change; the job runs again on the next push.

## Public surfaces

A sub-agent of the same session updated the surfaces that said projection was "next" (commit
`9038bea`), and the old wordings went into `docs/retired-claims.txt`:

- README (EN/PT): the results' fields, a row in "What is implemented", and the next kernel work;
- ROADMAP, with a dated update and an ADR-0014 row;
- distribution strategy;
- FAQ (and `site/faq.html`);
- client contract §6;
- testing (the `QUERY3_PROJ_PASS` marker);
- site index, plan and journey (a 2026-12-03 milestone).

The G6 protocol keeps its sentence that projection was unimplemented when G6 ran, with a dated
note below it. The dated 2026-12-02 texts of ROADMAP and the journey stay as written.

## Limitations

- No version 3 batch (ADR-0047). The SQLite extension sends an `IN` list one request at a time
  when it projects.
- The values are the index's: a change made behind the layer reaches them at the next build
  (§4.6).
- The CLI (`moobfs`) and the Python library do not use `QUERY3` yet.

## Next step

The pull request of this batch, once the preflight on the test host (`make lint`, the clang
builds, ASan/UBSan tests) passes. Then, each in its own batch: the fallback chunk sized to the
results still missing (a correction, journal 0316), and an ADR on the index lock under mixed
load (journal 0317).

## Note, 2026-12-04

PR #227 was merged on 2026-12-04 at about 05:37 BRT (merge commit `255aa55`). Its second CI run
passed all 25 checks, including the VM suite and KASAN/lockdep on 6.12, 7.0 and 7.3; CodeQL
left no alert open on the pull request. Next: the fallback chunk correction, on branch
`claudiofp/b49-fallback-chunk`.
