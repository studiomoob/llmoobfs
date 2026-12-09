# 0322 — Batch b51 merged, the weekly fuzzing moved to `main`, and `QUERY3` in the CLI and Python

Started: 2026-12-07, about 07:05 Brasília time; ended about 15:15. Status: **done** on branch
`claudiofp/b52-next`. Written by Claude Code (an AI assistant) for the maintainer. Effort
recorded: calendar time.

## Batch b51 merged

Pull request #230 (ADR-0048, journal 0321) passed its 25 checks and was merged with the
maintainer's approval on 2026-12-06 at 17:13 Brasília time, merge commit `982bea0`. CodeQL
alert 55 (`cpp/cleartext-storage-file` in `tools/workspace.h`, open since 2026-11-21) had been
dismissed before as a false positive with the maintainer's approval: the value it follows is a
user or group name from `getpwuid()`/`getgrgid()` written into the workspace's JSON, not a
secret.

## Evidence published

The raw archive of the W8 measurement, `2026-12-06-macmini-index-lock-raw.tgz` (91 871 433
bytes, SHA-256 `3c5187e3…940d9e` as in `bench/evidence-release.md`), went to its own
pre-release, `bench-evidence-2026-12-06-macmini-index-lock`, with
`scripts/bench-evidence-release.sh --apply --target <merge commit> campaign` (journal 0320).
Size and digest were checked through the API and again on a download from the public URL.

## `--target` takes an abbreviated commit

The first `--apply` passed `--target 982bea01`. GitHub refused the release:
`HTTP 422: Validation Failed … Release.target_commitish is invalid`. Nothing was created
(`gh release view` found no release, draft or not). The rerun with the full SHA succeeded.

The script now resolves a hexadecimal `--target` shorter than 40 characters with
`git rev-parse --verify "<ref>^{commit}"` before any call to GitHub, and stops with a message
when the clone does not know the commit. A branch name is passed through unchanged.

Tests (local, macOS `sh`): `sh -n` and `shellcheck` clean; the resolution block run alone with
`982bea01` gave the full SHA, `deadbee1` stopped with the message, `main` and a full SHA were
unchanged.

## Index

The entry of journal 0321 in `docs/history/README.md` still said "in progress"; it now says
what the journal says, done.

## The weekly fuzzing round of 2026-12-06, and the code it fuzzes

The scheduled round (`nightly-host.sh`, Sundays 23:00 on the test host) ran 23:00–04:39 with
every phase exiting 0: the permission phase, 15 929 s of fuzzing (corpus 1 048, coverage
16 380, 337 518 executions, `crash_dirs=0`) and the replay (1 065 programs, all replayed, none
failed). Manager handlers 681/811 (84.0 %), call sites 685/781 (87.7 %), in the range of the
rounds of 2026-11-08 (84.6 %), 11-15 (83.5 %) and 11-22 (83.7 %). There was no round on
2026-11-29: the host was off from 2026-11-24 to 11-30. It was found off again on the morning
of 2026-12-07, after this round had reported; the maintainer switched it on. The cause is not
known; the round's log ends normally.

The round fuzzed `9dce137` (2026-11-04), as every scheduled round since journal 0248: the
script points at the snapshot `corrected-9dce137`, prepared for the S18 campaigns. Journal 0270
noted that it differed from the head only in documents; that stopped being true. `main` is 442
commits ahead, with `QUERY3` (ADR-0047), the G6 work, the fallback chunk (journal 0319) and the
index lock yield (ADR-0048), none of which a scheduled round has fuzzed, and the syzkaller
description of `QUERY3`, whose constant was written by hand (journal 0318), was never
extracted on the host.

Decision (maintainer, 2026-12-07): the scheduled round moves to a snapshot of `main`. Coverage
figures from then on are not comparable with the rounds on `9dce137`, since the module and the
description change; the S3 series is read per snapshot.

### New snapshot `main-982bea0`

- Source: `git archive` of `982bea0` (the merge of pull request #230), SHA-256 of the archive
  `60fcd720…`, unpacked on the host as `~/b11night/main-982bea0/source`.
- Prepared 2026-12-07 09:28–10:04 with the steps of the earlier snapshot
  (`vm/syzkaller-local.sh 1 kernel module image descriptions`), exit 0. The syzkaller kernel is
  now upstream 6.12.116 with `vm/kasan.config` and `vm/syzkaller/kernel.config`, the version of
  the KASAN job; `9dce137` used 6.12.112. No source file changed during the preparation: the
  constants syzkaller extracted on the host are byte for byte those of
  `vm/syzkaller/moobfs.txt.const`, so the hand-written `MOOB_IOC_QUERY3 = amd64:3547352325`
  (journal 0318) is confirmed. Hashes: module `1928c70b…`, kernel `506bbf75…`, image
  `fde91556…`.
- `nightly-host.sh` now points at it; the earlier script is kept beside it as
  `nightly-host-9dce137.sh`.
- A 600 s smoke run in a copy of the snapshot (two VMs) exited 0: corpus 371, coverage 10 355,
  20 517 executions, `crash_dirs=0`. Its corpus has `QUERY`, `QUERY2`, `QUERY2_BATCH`,
  `QUERY2` with cursors and `GET_INFO` programs but no `QUERY3` one. The description's layout
  of `moob_query3` matches `struct moob_query3` in `include/moobfs_ioctl.h` field by field, so
  ten minutes is not read as a defect; the next scheduled round (2026-12-13) is where
  `QUERY3` reaching the projection code is checked.

## `QUERY3` in the `moobfs` CLI and the Python library

Journal 0318 left the projection to the SQLite extension; the CLI and the library still asked
`QUERY2` only (ROADMAP, ADR-0014 row). User space only: no kernel, UAPI or format change, so no
ADR (ADR-0042 asks one for a kernel change). The behaviour follows the SQLite extension's,
already reviewed in journal 0318.

- **CLI.** `moobfs query --values NAME[,NAME...]`: up to four distinct names, checked with the
  layer's name rules (`moob_attr_name_ok`, the reserved `format`) before any call, so an
  invalid name is a usage error (64) and never reaches the kernel. With names, the CLI asks
  `QUERY3` with a 1 MiB values buffer, which holds any one result's values
  (`MOOB_PROJ_RESULT_MAX`), so `ERANGE` cannot occur; each page's records and packed values are
  checked against the buffer and `nproj` before use (`EPROTO` otherwise). `ENOTTY` or `EINVAL`
  from `QUERY3` falls back to `QUERY2`, then to the mount-wide `QUERY` as before, and those
  values are read with `fgetxattr` through `openat(dirfd, path, O_NOFOLLOW)`, as the caller. A
  result flagged `MOOB_RES_VALUES_INCOMPLETE` has its absent values read the same way. A raw or
  invalid attribute is absent, as the index never holds one. Text output adds one
  tab-separated field per name (empty when absent); `--json` adds `"values"`, a typed object
  or `null` per name, and reports `"ioctl": "QUERY3"`. NaN and infinities, not JSON numbers,
  are printed as strings. Unordered results are still sorted by inode, now through an index
  array so each result keeps its values.
- **Python.** `Domain.query(*terms, order=None, values=None)`; with values, answers are
  `Valued(path, ino, values, incomplete)`. `query.kernel_query3()` parses the values and
  checks their bounds; `Query3Unsupported` (`ENOTTY`/`EINVAL`) makes `Domain` ask `QUERY2`, and
  only when `QUERY2` then answers is the module recorded as lacking `QUERY3`
  (`Domain.query3 = False`), so a request invalid for both is still raised. The scan backend
  and the fallback read the values with `os.getxattr(..., follow_symlinks=False)`.
  `_uapi.py` mirrors `moob_value_head`, `moob_query3_result` and `moob_query3`; `stats` counts
  `query3_calls`.

### Tests

- Local (macOS, Python 3.15): `tests.test_unit`, 27 tests, 1 skipped (the installed package),
  among them five new ones (names, value parsing in order, out-of-bounds records, the fallback
  of an old module, an uncertain absent value read from the file).
- Test host, Debian 13: the CLI builds with gcc and clang under `-Werror -Wconversion
  -Wshadow`; `tests.test_uapi` (layout and ioctl numbers against `include/moobfs_ioctl.h`,
  now including the three `QUERY3` structures; `IOC_QUERY3` = 3547352325, the constant
  syzkaller extracted) and `tests.test_unit` pass; `shellcheck vm/suite.sh` clean.
- `MOOB_ONLY="ext4 btrfs xfs" make vm-test` (KVM, started about 14:43; the KASAN run below
  ended at 15:02): every step passed, among them
  `QUERY3_PROJ_PASS: <fs>, homogeneous and in fallback; moobfs query --values equal to
  getxattr` on the three lowers and `CLI_PASS`. The new checks: `moobfs query --values` as uid
  1001 for two queries and two sets of names (one with a raw attribute, one with a name no file
  carries), paged one result per call and ordered by time, every field equal to `moobfs-attr
  get` on the lower; the `--json` form; a name twice and five names refused with 64; on a
  mount without domains, values read with `getxattr` after the mount-wide `QUERY`.
- `MOOB_ONLY=pylib vm/kasan-local.sh` (6.12.116, KASAN, UBSAN, lockdep):
  `MOOBFS_PYLIB_PASS: … values of 2684 QUERY3 calls equal getxattr` and
  `MOOBFS_KASAN_ONLY_PASS` with no kernel diagnostics.

### Limitations

- No negative round: nothing in the kernel changed, and AGENTS.md asks one for a kernel
  correction. The new comparisons fail on any differing field by construction (`cmp` of the
  whole output; the library's `!=` on every value).
- The fallback to `getxattr` on a module without `QUERY3` is tested with mocks in the library
  and through the mount-wide `QUERY` in the CLI, not against an older module.
- The CLI reads fallback values by opening the file, as the SQLite extension does, so a file
  the caller may search but not open shows them as absent; the library reads by path and does
  not have that limit.

### Preflight

On a clean clone of the branch on the test host: `make lint`, `make test` with gcc, with clang
and with clang under AddressSanitizer and UBSan, `make pylib-test` (the package installed in a
fresh venv), `make static` and `scripts/check-retired-claims.sh` exited 0. `make man-lint` could
not run there (no `mandoc`); `mandoc -Tlint -Wwarning man/*` on the maintainer's macOS
reported nothing.

## Effort and next step

Calendar time about 8 hours, most of it waiting: the host was off, then the snapshot's
preparation (36 minutes), the smoke run, the three-lower VM run and the KASAN run. The client
work was estimated S to M in the ROADMAP row; it took part of one day.

Next: the scheduled round of 2026-12-13 on `main-982bea0`, checking that `QUERY3` reaches the
projection code; the cleanup of the test host; an ADR for alternative G of ADR-0048 only if the
maintainer asks for it.

## Note of 2026-12-09: a build failure in CI on gcc 16

Pull request #231 failed three `Native Linux VM` jobs (Debian 7.3.3, Debian 7.3.4, Ubuntu 7.0.0-43).
Their containers build the tools with Debian sid's gcc 16.2, which the local preflight (gcc 14 and
clang) does not use. gcc 16 reported `-Wformat-truncation` on the `snprintf` that joins
`user.moob.` and the attribute name in `read_value()` (`tools/moobfs.c`). It cannot see that the
name is at most `MOOB_QUERY_NAME_MAX` bytes, and `-Werror` turns the warning into an error. The
other jobs passed: compiler warnings on gcc 12 and 14 and clang 16 and 18, tools and sanitizers,
lint, static analysis, CodeQL, the KASAN/lockdep suite on three kernels and three VM jobs.

Fix: `read_value()` now measures the name with `strnlen`, treats a name longer than the limit as
absent (`parse_values` already refuses such a name), and joins the two strings with `memcpy`.
Checked in a `debian:sid` container on the Mac mini with gcc 16.2.0:
- the old `tools/moobfs.c` reproduces the error at line 786;
- the fixed file compiles;
- every Linux target the VM job builds also compiles: `make tools`, `vm/build-tests.sh`,
  `make attr-tools` and `make bench-tools`, all with `-Werror`.

The behaviour does not change, so the VM suite was not rerun locally. The CI's VM jobs run it
again on the next push.
