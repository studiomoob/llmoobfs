# 0362 — E14 in the C tool: `moobfs query --scoped`

Started: 2026-12-21, 09:24 Brasília time. Ended: 2026-12-21, 09:45 Brasília time. Status:
**implemented and tested locally** (not pushed, not merged), on the branch
`claudiofp/e14-cli`, made from `origin/main` at `00633fd9`. Written by Claude Code (an AI
assistant, a subagent of the session) for the maintainer. Effort recorded: calendar time, about
20 minutes. Estimated effort: S (part of ADR-0054's M; no estimate of its own was given).

*Note, 2026-12-21 (journal 0364):* pushed as PR #248, which enters `main` before journal 0364's
branch (its CI passed except the 7.x KASAN legs, still running when that journal was written).
Status, which read "implemented and tested locally (not pushed, not merged)": **done; PR 248**.
The text below is kept as written.

## Goal

Roadmap E14 (ADR-0054, spec-query-v2 §4.7, journal 0354) gives the kernel a scoped query; the
Python library and its MCP server use it (journal 0361). The C tool `moobfs query` was the last
E14 item without a scoped mode. This journal adds one, with the library's `Scope` as the model
of behaviour: paths relative to the scope, the cursor bound to it, typed errors, an older module
detected and never answered by something wider. No change to `layer/` or to the UAPI headers.

## Design

- **Surface: one option, `--scoped`.** `moobfs query --scoped [other options] <dir> [terms]`.
  `<dir>` keeps its place and meaning (the directory the query is issued on); the option only
  sets `MOOB_QUERY2_F_SCOPED` on every request (`QUERY2`, and `QUERY3`'s `base.flags` with
  `--values`). `<dir>` may then be the domain directory or any directory below it. Every other
  option works unchanged (`--order`, `--limit`, `--page`, `--values`, `--json`, `--ino`).
- **Opened once.** `<dir>` is opened `O_RDONLY | O_DIRECTORY | O_CLOEXEC` (following a link in
  the path at that moment, as the existing code and `Scope(path)` do); every call and every page
  uses that descriptor, so the cursor stays bound to the scope the kernel saw first.
- **No widening fallback.** The existing code falls back, on `ENOTTY`/`EOPNOTSUPP` from a mount
  without domains, to the mount-wide `QUERY`; with `--scoped` it never does, and never queries
  the domain directory instead. The `QUERY3` → `QUERY2` fallback stays, since both are scoped.
- **Errors (`scoped_error`).** On `ENOTTY` or `EINVAL`, `GET_INFO` on the mount root decides:
  without `MOOB_FLAG_QUERY_SCOPED` while index and domains are on, the module is older than E14
  (exit 69, "GET_INFO has no MOOB_FLAG_QUERY_SCOPED"). When the root cannot be read (an agent
  holding only its scope, a bind mount of a subdirectory), an `EINVAL` is checked with one
  scoped probe (`moobfs_scope_probe exists`, limit 1, the library's probe): refused `EINVAL`, the
  module is older (exit 69, "it refused MOOB_QUERY2_F_SCOPED as unknown"); answered, the terms
  were invalid (exit 65, as before). `ENOTTY` otherwise: not a domain directory or one below it
  (69). `EOPNOTSUPP`: index or domains off (69). `ENOENT`: the scope was removed (69).
  `EACCES`: 77, the message naming the scope, the directories between, and search on the
  domain. Other errnos keep the existing messages.
- **`EAGAIN`.** Tried five times (four retries, 50 ms apart) for a scoped query, three as before
  otherwise; the library's `SCOPED_EAGAIN_RETRIES` is 4.
- **Values read from the file.** With `--scoped`, a value the tool reads with `getxattr`
  (`MOOB_RES_VALUES_INCOMPLETE`, or a module without `QUERY3`) is read from the file opened by
  `openat2` with `RESOLVE_BENEATH | RESOLVE_NO_XDEV | RESOLVE_NO_SYMLINKS`, else one component
  at a time with `O_NOFOLLOW` and a device check, and only when `fstat` gives the result's
  inode number; otherwise the value is absent (journal 0361, review finding R5, for the
  library). Unscoped reads are unchanged.
- **Discoverability.** `--json` gains `"scoped": true|false` (after `"count"`); `moobfs info`
  prints `scoped queries:` and `"scoped_queries"` in `--json`; an unscoped query refused with
  `ENOTTY` on a module that serves scoped queries adds "a directory below a domain directory is
  queried with moobfs query --scoped".

## Alternatives considered

- **`--scope DIR`** (as the MCP server's `--scope`), replacing the positional `<dir>`: two ways
  to name the directory in one synopsis; the MCP option is relative to `--root`, which the CLI
  has no equivalent for. Not taken.
- **Scoping automatically** when `<dir>` is below the domain (`ENOTTY` then a scoped retry):
  smaller to type, but it changes what an existing command answers without the user asking,
  and on the domain directory a scoped answer differs from the unscoped one (it leaves out
  results without a name and files behind mounts). Kept explicit, as the library's `Scope`.
- **Detection before the query** (always `GET_INFO` first, as `Scope._check`): one more open
  and `ioctl` per run on the common path; the tool detects only after a refusal, which gives the
  same messages.
- **An inode check for unscoped value reads too**: correct but outside this item; left.

## Changes

- `tools/moobfs.c`: `--scoped`; `scoped_served()`, `scoped_probe_refused()`, `scoped_error()`;
  `open_beneath()` and the inode check in `read_value()`; `eagain_tries`; the guards on the
  mount-wide fallback; `info`'s line and JSON field; the hint; header comment and synopsis.
- `man/moobfs.1`, `docs/tools.md`: the option, its errors and exit statuses, `info`'s field.
- `tests/fake-query2.c`: modes `scoped`, `off`, `old-info`, `old-probe`, `invalid`, `removed`,
  `eagainN`; `tests/tools-scoped.sh` (new, `TOOLS_SCOPED_PASS`), run by `make hostile-test`.
- `vm/suite.sh`, step `scopedquery`: part (11), `sccli` (every scope of part (6), `--page 1
  --values home`, as root and uid 1001, homogeneous and fallback, against `moobfs query` on the
  domain filtered and re-rooted), the hint, `--scoped` above the domain depth and with domains
  off (exit 69, no mount-wide fallback, while the unscoped query on the root answers),
  `scoped_queries` true and false.
- Records: this journal and its index line; `CHANGELOG.md` (a new entry; the two E14 entries no
  longer say the C tool has no scoped mode); `ROADMAP.md` E14 row; `docs/testing.md`
  (`hostile-test` row, `SCOPEDQUERY_PASS` row); `docs/references.md` §100;
  `docs/retired-claims.txt`. Also, at the coordinator's request, dated notes in journal 0361
  (below) and the `make pylib-test` row of `docs/testing.md`.

## Tests

Local (macOS): `make lint` (shellcheck, SPDX, steps filter, requirements: passed),
`make checkpatch` (passed; no file under its scope changed), `make man-lint` (no output),
`sh scripts/check-retired-claims.sh` (`RETIRED_CLAIMS_OK`). The tools do not build on macOS.

IBM LinuxONE s390x host (Ubuntu 24.04, gcc 13, ordinary user, `TMPDIR` on ext4):

- `make attr-tools build/host/fake-query2.so`: built with `-Werror`.
- `sh tests/tools-scoped.sh build/host`: `TOOLS_SCOPED_PASS: --scoped sets the flag and prints the
  scoped answer ("scoped": true in --json); unscoped below a domain names --scoped; domains off:
  no mount-wide fallback; an older module told by GET_INFO and by the probe, an invalid query
  not taken for one; a removed scope; EAGAIN retried four times; a value read only beneath the
  scope and from the result's inode`; `tests/tools-uapi.sh`: `TOOLS_UAPI_PASS`.
- Negative rounds of `tools-scoped.sh`, each tool built from a mutated copy: both
  fallback guards removed, `TOOLS_SCOPED_FAIL: off scoped widened: exit 0, output 'WIDE'`;
  values read unscoped (`beneath` 0), `TOOLS_SCOPED_FAIL: value of another inode read`; three
  `EAGAIN` tries, `TOOLS_SCOPED_FAIL: EAGAIN four times: exit 75`. Removing only the mount-wide
  guard passed: without the mount record the depth stays unknown, so that guard needs the
  other one gone too to be reached offline; the VM round below reaches it.
- `make hostile-test BUILD=build/asan-hostile HOSTILE_SEEDS=10` with gcc and
  `-fsanitize=address,undefined -fno-sanitize-recover=all` (CI uses clang, not installed there):
  `HOSTILE_USER_PASS`, `TOOLS_JSON_PASS`, `TOOLS_WALK_PASS`, `TOOLS_UID_PASS`,
  `TOOLS_UAPI_PASS`, `TOOLS_SCOPED_PASS`, no sanitizer report. It needed
  `-Wno-format-truncation`: gcc 13 at `-O1` with the sanitizers reports a possible truncation in
  `tools/diag.h:131` (`diag_cgroup_path`), code this change does not touch.

VM, `MOOB_ONLY=scopedquery` through `~/runstep.sh` (`MOOB_ARCH=s390x MOOB_VM_KVM=1`; guest
kernel `6.12.111+deb13-s390x`, the tree of `6bc502ee` sent with `git archive`):

- With the change, 12:33:04Z to 12:34:03Z, rc 0: `SCOPEDQUERY_PASS: ... 54 scoped answers equal
  the filtered unflagged one, and 54 of moobfs query --scoped (values of home included) equal
  moobfs query's on the domain filtered (journal 0362), and a scope below a search-only directory
  was refused (3 times) ...; above the domain depth ENOTTY, domains off EOPNOTSUPP (moobfs query
  --scoped: exit 69 for both, no mount-wide fallback; moobfs info shows scoped_queries)`, then
  `MOOBFS_ONLY_PASS: steps scopedquery (not a complete run)`. Seeds ext4=42108 btrfs=4813
  xfs=45386; the races gave `foreign=0 errors=0` on the three lowers.
- Negative, `tools/moobfs.c` of `origin/main` with this branch's tests: `MOOBFS_VM_FAIL:
  sc-ext4-cli-info-flag` (rc 1).
- Negative, this branch without `q2.flags = MOOB_QUERY2_F_SCOPED`: `MOOBFS_VM_FAIL:
  sc-ext4-homogeneous-cli-root-pub (exit 69)`, the kernel refusing the unflagged request below
  the domain.
- Negative, this branch without the two fallback guards: `MOOBFS_VM_FAIL:
  sc-depth0-cli-scoped-widened (exit 0)`, the mount-wide `QUERY` printing files of every
  domain for `moobfs query --scoped` on the root of a mount with domains off.

- x86-64 (added by the main session, 2026-12-21): this branch's tree at `815f5cae` on the Mac
  mini test host, `flock ~/hostvm.lock env MOOB_ONLY=scopedquery sh vm/run.sh`, Debian's
  6.12.111+deb13-amd64 guest under KVM, 10:37 to 10:40 Brasília time, rc 0:
  `SCOPEDQUERY_PASS` with "54 of moobfs query --scoped (values of home included) equal moobfs
  query's on the domain filtered" and "moobfs query --scoped: exit 69 for both, no mount-wide
  fallback", then `MOOBFS_ONLY_PASS: steps scopedquery (not a complete run)`; no `BUG:`,
  `WARNING:` or `Oops` in the log. The negative rounds were not repeated on x86-64.

No kernel code changed, so KASAN/lockdep was not run.

## The MCP tests on LinuxONE (recorded here at the coordinator's request)

On 2026-12-21 another Claude Code subagent of the session ran `python/tests/test_mcp.py` for the
first time, on the IBM LinuxONE s390x VM (Ubuntu 24.04, Python 3.12.3, a throwaway venv with
`mcp==2.3.0`, `mcp-types` 2.3.0, `pydantic` 2.14.4; the library from `main` at `00633fd9`,
`pip install ./python[mcp]`; an ordinary user, ext4 temporary directory):
`MOOBFS_TEST_INSTALLED=1 python -m unittest -v test_mcp`, `Ran 11 tests`, `OK`, no skip (the
scoped tools' schema case included); `test_mcp_scope`, `Ran 10 tests`, `OK`; all of
`python/tests` installed, `Ran 118 tests`, `OK (skipped=5)` (four need `langgraph`, one root).
Not run: `mcp_mounted.py` (root and a mounted layer), other `mcp` versions. Journal 0361 has
dated notes at its limitation and next step; the `make pylib-test` row of `docs/testing.md`
says it.

## Limitations

- The VM step ran on Debian's 6.12.111 only, on s390x (the LinuxONE host) and x86-64 (the
  Mac mini), both under KVM; not on 7.x, not under KASAN, and not the full `make vm-test`
  (CI runs the suite on the other kernels).
- An older module was not loaded: that path is tested against the `LD_PRELOAD` stand-in only.
- The `O_NOFOLLOW` walk used where `openat2` is missing did not run: the host's kernel offers
  `openat2`. A removed scope (`ENOENT`) and `EAGAIN` are tested against the stand-in only.
- `make hostile-test` ran with gcc, not with CI's clang, and with `-Wno-format-truncation`.
- With `--scoped`, a link in `<dir>` itself is followed once, at open, as in the library.

## Next step

Review of the branch; a pull request when the maintainer decides; the full `make vm-test` and
the CI jobs with it. Left in E14: `mcp_mounted.py` with `--scope`.
