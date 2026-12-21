# 0361 — E14 in user space: `moobfs.Scope` and the MCP server's `--scope`

Started: 2026-12-19, 06:37 Brasília time. Ended: 2026-12-19, 07:50 Brasília time; review
follow-up 2026-12-20, 13:01 to 14:25 Brasília time; Linux runs of the follow-up 2026-12-21,
06:03 to 07:51 Brasília time. Status: **implemented, reviewed (AI-assisted), its findings
addressed and validated locally** (not pushed, not merged), on the branch
`claudiofp/e14-lib`, made from the kernel branch `claudiofp/e14-scoped` at `e537d797` and
rebased on 2026-12-20 onto `origin/claudiofp/e14-scoped` (`b177705d`, pull request 245). Written
by Claude Code (an AI assistant, a subagent of the session) for the maintainer. Effort recorded:
calendar time, about 1 h 15 min, of which about 50 min between queueing the VM run on the shared host lock and its end. Estimated effort: S to M (ADR-0054 puts the user-space work under its
M); no estimate of its own was given.

*Note, 2026-12-21 (journal 0364):* merged in PR #246 (`00633fd9`, 2026-12-21 at 08:51 Brasília
time). Status, which read "implemented, reviewed (AI-assisted), its findings addressed and
validated locally (not pushed, not merged)": **done and merged**. The text below is kept as
written.

## Goal

Roadmap E14 (ADR-0054, spec-query-v2 §4.7, journal 0354) gives the kernel a scoped query: the
flag `MOOB_QUERY2_F_SCOPED` lets `QUERY2`, `QUERY2_BATCH` and `QUERY3` run on a directory `S`
below the domain directory `D` and answer only below it. The Python library, its command line
and the MCP adapter did not use it. This journal makes them use it, so that a client holding
only one directory of a domain (for example an agent given `notes/`) can query that subtree,
and so that an operator can confine an MCP server's tools to it. The library stays
client-neutral: nothing here is specific to one memory client.

The kernel contract followed is spec-query-v2 §4.7 on this branch's base, with the
maintainer's decision of 2026-12-18 that, in every domain, the kernel also checks read and
search on the directories strictly between `D` and `S` (journal 0354; implemented in
`7a1f19b6`, on this branch's base). The kernel agent may still change that branch; see
"Depends on the kernel branch".

## Design

### Library: `moobfs.Scope`

`Scope(directory, info=None)` (`python/src/moobfs/scope.py`), a subclass of `Domain`:

- `directory` is a path, opened once with `O_RDONLY | O_DIRECTORY`, or a descriptor, which is
  duplicated (the caller keeps and closes its own). Every query is issued on that descriptor;
  the path is never resolved again. `close()` and `with` release it.
- `query`, `batch`, `find` and `values=` are `Domain`'s, with `MOOB_QUERY2_F_SCOPED` set on every
  request (`query.py`: a `scoped` argument of `kernel_page`, `kernel_query`, `kernel_page3`,
  `kernel_query3`, `kernel_batch`, and of `_fill`, which writes `flags`). A batch is always
  flagged in every request, so the `EINVAL` of a mixed batch cannot come from the library.
- Paths are relative to `S`, as the kernel returns them. A value `QUERY3` did not give is read
  from the result found below the descriptor, one component at a time with `O_NOFOLLOW`
  (`_open_result`, `_getxattr`), not by joining a path to the scope's old name.
- Only the kernel answers. `Scope` has no backend choice: `_answer` never calls the scan, and a
  `QueryRefused` is raised, not answered by the walk.

### Feature detection, and the older module

- `scope_supported(info)` reads `MOOB_FLAG_QUERY_SCOPED` from `GET_INFO`.
- `GET_INFO` is answered only on the mount root (`moobl_root_ioctl()`, `ENOTTY` elsewhere), which a
  confined client may not open. So `Scope.check()`, run before the first query, uses, in order:
  the `info` the caller passed; `GET_INFO` on the mount root found by opening `..` from the scope
  until the device changes (`info_near`); and, when that root cannot be reached or does not
  answer, one scoped probe query (`exists` on an unused name, `limit` 1). `detected` records
  which (`"get_info"` or `"probe"`).
- *Dated note, 2026-12-20:* `ScopeUnsupported` is no longer a `KernelUnavailable` (review
  finding R1, section "Review"); the text below is as first written.
- An older module raises `ScopeUnsupported` (a `KernelUnavailable`): before any query when
  `GET_INFO` lacks the flag; from the probe when the module refuses the flag (`EINVAL` on `D`,
  `ENOTTY` below it: a request that is valid in every version but for the flag). The library
  never falls back to querying `D` or to a walk. That fallback would hand a client confined to
  `notes/` every answer of the domain: a widening of the scope, a privilege bug in whatever
  enforces the confinement. `python/README.md` says so, and that code which catches
  `KernelUnavailable` to fall back must not do it for a scope.

### Errors (spec-query-v2 §4.7)

| Kernel | Library |
| --- | --- |
| `ENOTTY` (not `D` nor below it, above the domain depth, not a layer, an older module) | `ScopeUnsupported` |
| `ENOENT` (the scope was removed) | `ScopeRemoved`, a `FileNotFoundError` |
| `EACCES` (no search on `D`, no read and search on `S` or on a directory between them) | `PermissionError`, as raised |
| `EINVAL` (a mixed batch, cannot come from the library; an unknown flag, only in the probe) | `OSError`, or `ScopeUnsupported` from the probe |
| `ESTALE` (a cursor of another scope or without the flag) | `OSError`, as for a domain |
| `EOPNOTSUPP` (domains or index off) | `KernelUnavailable`, never answered by the walk for a scope |
| `ENOMEM`, `E2BIG`, `ETIMEDOUT`, `EDQUOT` | `QueryRefused`, never answered by the walk for a scope |

*Dated note, 2026-12-20 (review findings R2, R3):* `EOPNOTSUPP` and `ENODEV` on a scoped call
now raise `ScopeUnsupported`; `EAGAIN` is retried for a scoped call and is a `QueryRefused` for
every call. The table above is as first written.

With the scoped flag, `ENOTTY` on `QUERY3` is the descriptor's, not "no `QUERY3`": a module that
serves scoped queries has `QUERY3` (`kernel_page3`).

### Cursors and pagination

The kernel binds its cursor to the flag and the scope. `find`'s cursor (a `FormCursor`, journal
0341) is a digest of the query plus the kernel cursors; the digest now also takes the scope's
`(st_dev, st_ino)` for a `Scope` (`forms.digest(..., scope)`), so a cursor made on one directory
raises `ValueError` on another or on the domain. A domain's cursors are unchanged (the extra
input is empty). Pages keep the keyset rules of journal 0341. *Dated note, 2026-12-20 (review
finding R6):* the salt is now the inode number alone.

### Command line

The Python package has no general command line; its one command is the MCP server's, which gets
`--scope`. The C tool `moobfs query` (`tools/`) is outside this task's files and has no scoped
mode yet (next step).

### MCP server: `--scope`

`python -m moobfs.mcp --root R --scope DOMAIN[/DIR...]`:

- The operator chooses the scope at start; the model cannot. With a scope the tools take no
  `domain` argument and every path, given or returned, is relative to the scope; `info` gives
  the scope and lists nothing beside it.
- The scope is opened once at start, relative to `--root`, one component at a time with
  `O_NOFOLLOW` (a scope that is a symbolic link, or goes through one, is refused, as the server
  already refuses links in paths). The server keeps the scope's descriptor (for the queries and
  for `read`, `write`, `delete`) and an `O_PATH` descriptor of the domain (for the mode of what
  `write` makes, as without a scope). A rename of the scope or of a parent after start does not
  move the server; a scope removed makes the tools fail with "the scope directory was removed".
- The server refuses to start (`SystemExit`) when the module does not serve scoped queries, or
  when the probe is refused, rather than serve the whole domain.
- As before, this confines the tools, not the agent's uid; `python/README.md` points to a
  path-based policy such as Landlock for confining the agent itself, which the scoped query is
  what makes usable (ADR-0054 section 2).

## Alternatives considered

- **A `scope=` argument of `Domain.query`.** Rejected: it needs the domain's path, which a
  confined client may not be able to open; it would resolve the scope by name on every call, so
  a rename or a link put in its place would move it; and one object issuing both scoped and
  unscoped calls makes it easy to drop the scope on one call. A separate type makes "never
  wider than asked" a property of the object.
- **`Domain(path, scoped=True)`.** Rejected for the same reason: `Domain`'s `auto` backend falls
  back to the walk on `KernelUnavailable`, which is exactly what a scope must not do.
- **Paths relative to the domain.** Rejected: the library cannot know the names between `D` and
  `S` without reading `D`, and the scoped answer does not disclose them (spec §4.7); re-rooting
  is the kernel's and is kept.
- **A walk of `S` when the module is older.** Rejected: the walk judges the homogeneity rule
  from the directory it starts at, so a walk of `S` does not give the kernel's scoped answer
  (the rule is `D`'s); a walk of `D` filtered below `S` needs read on `D` and is the widening the
  design forbids. The typed error is the answer.
- **Detection by `GET_INFO` alone.** Rejected: a client confined to `S` may not open the mount
  root. **By the probe alone:** rejected as the first choice, since it costs a query (it may
  build the domain's index) and reads an errno; it is the fallback.
- **The MCP scope as an absolute path, or followed through a link.** Rejected: relative to
  `--root` and opened without links keeps the server's rule that every path stays inside the
  root, and the operator can name the real directory.
- **A scope chosen per call by the model.** Rejected: the model could widen it.

## Changes

- `python/src/moobfs/scope.py` (new): `Scope`, `scope_supported`, `info_near`.
- `python/src/moobfs/query.py`: the `scoped` argument; `ScopeUnsupported`, `ScopeRemoved`; the
  errno mapping for scoped calls.
- `python/src/moobfs/domain.py`: `scoped` and `_cursor_scope` class attributes; the result
  helpers `_getxattr` and `_open_result`, overridden by `Scope`; `info_of_fd`.
- `python/src/moobfs/forms.py`: the flag passed to the kernel calls; the scope in the cursor's
  digest.
- `python/src/moobfs/mcp.py`: `--scope`, `Memory(..., scope=)`, the scoped tools, `close()`.
- `python/src/moobfs/__init__.py`, `_uapi.py` (comment).
- Tests: `python/tests/test_scope.py` and `test_mcp_scope.py` (new); `test_forms.py` (the fake
  kernel takes `scoped`); `test_mcp.py` (the scoped tools take no `domain`);
  `kernel_equal.py` (the scoped section, `MOOBFS_PYLIB_SCOPED_PASS`).
- Docs: `python/README.md` (section "Scoped queries"), `docs/testing.md`, `CHANGELOG.md`,
  `docs/references.md` (§98), `docs/history/README.md`.

## Tests

Commands and results; times are Brasília time.

- **This Mac (macOS, Python 3.15):** `python3 -m unittest discover -s python/tests`: 108 tests,
  OK, 35 skipped (Linux-only and `mcp` cases). `make pylib-test` (fresh venv in `build/`, the
  installed package): `Ran 108 tests`, `OK (skipped=34)`. `make lint`: exit 0 (its existing
  warning on markers claimed by no requirement is unchanged in kind).
  `sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`. `git diff --check`: clean.
- **Mac mini host (Debian 13, Python 3.13.5), as the ordinary user, nothing installed,** on a
  `git archive` of `61347582` in `~/e14lib` (file count and SHA-256 of two files compared with
  the local tree): `python3 -B -m unittest discover -s tests`: `Ran 108 tests`, `OK
  (skipped=17)`. Among them all 17 cases of `test_scope.py` and all 7 of `test_mcp_scope.py`,
  including the server's refusal to start on a plain ext4 directory, where the real probe gets
  `ENOTTY`.
- **Real module, Mac mini, KASAN harness:** `flock ~/hostvm.lock env MOOB_ONLY=pylib sh
  vm/kasan-local.sh` (Linux 6.12.116, the KASAN pin, with KASAN, UBSAN and lockdep; 2 vCPUs;
  the kernel cache's config equal to `vm/kasan.config`, so nothing was rebuilt there), queued
  06:52, ended 07:43, exit 0:
  - `MOOBFS_PYLIB_SCOPED_PASS: 1000 scoped QUERY2 calls on sub, sub/deeper and the domain
    (requests with answers: {'sub': 93, 'sub/deeper': 91, '.': 96}) equal the unscoped answer
    below the scope, with values, batches and find pages; cursors bound to the scope (ESTALE,
    ValueError); ENOTTY, ENOENT and an older module's GET_INFO raise the typed errors; another
    uid queries notes/ of a 0711 domain (detected by probe), gets EACCES below a search-only
    directory and on a scope without read; the MCP scoped server follows its descriptor across
    a rename and refuses a scope through a link`
  - `MOOBFS_PYLIB_PASS: 400 requests (255 with answers in alice) x 2 domains x pages 7 and 4096,
    60 batches: kernel = scan through the mount = scan of the lower; ...; values of 2684 QUERY3
    calls equal getxattr; scoped queries as MOOBFS_PYLIB_SCOPED_PASS says`
  - `MOOBFS_FORMS_PASS: reduced mode: ...` (unchanged step, the sanitizer harness's reduced mode)
  - `MOOBFS_KASAN_ONLY_PASS: steps pylib under KASAN, UBSAN and lockdep with no kernel
    diagnostics (not a complete run)`

  The first line of the console log shows the suite's expected `lower= is required` refusal
  (`vm/suite.sh` line 192) overlapping the start of the Python output; it is not a failure.
- A first attempt, `MOOB_VM_KVM=1 MOOB_ONLY=pylib make vm-test`, was cancelled (by its process
  id) while it waited for the lock: that guest has no `python3` and would only print
  `PYLIB_SKIPPED` (`docs/testing.md`).
- No negative round on the real module: this is user-space code, not a kernel correction. The
  unit tests check that every request carries the flag and that no refusal leads to a walk or to
  another descriptor; removing the flag in `_fill` makes the scoped section of `kernel_equal.py`
  fail by construction (the kernel answers `ENOTTY` below the domain), which was not run.

## Limitations

- The real-module tests ran on one kernel (the KASAN pin, Linux 6.12.116, Debian host's root in
  `vm/kasan-local.sh`), one lower (ext4, the `pylib` step's), as root, as the domain's owner and
  as another uid. The KVM `vm-test` initramfs has no `python3`, so `MOOB_ONLY=pylib make
  vm-test` prints `PYLIB_SKIPPED`; it was started and cancelled before it ran.
- An older module was not loaded: its behavior is tested with a fake `ioctl` (unit tests) and
  with a `GET_INFO` dict without the flag on the real module.
- `test_mcp.py`'s new case (the scoped tools' schemas through an MCP client) did not run: the
  `mcp` package is installed neither on this Mac nor on the Mac mini, and nothing was installed.
  `test_mcp_scope.py` covers the same `Memory` code without the SDK and ran on the Linux host;
  `mcp_mounted.py` (the stdio acceptance) was not extended.
  *Dated note, 2026-12-21 (recorded in journal 0362):* `test_mcp.py` has since run, for the
  first time, on the IBM LinuxONE s390x VM (Ubuntu 24.04, Python 3.12.3, a throwaway venv with
  `mcp==2.3.0`, `mcp-types` 2.3.0 and `pydantic` 2.14.4; the library installed from `main` at
  `00633fd9` with `pip install ./python[mcp]`; an ordinary user, ext4 temporary directory), run
  by another Claude Code subagent of the session: `MOOBFS_TEST_INSTALLED=1 python -m unittest -v
  test_mcp`, `Ran 11 tests`, `OK`, no skip (the scoped tools' schema case included);
  `test_mcp_scope`, `Ran 10 tests`, `OK`; all of `python/tests` installed, `Ran 118 tests`,
  `OK (skipped=5)` (four need `langgraph`, one root). Still not run: `mcp_mounted.py` (root and a
  mounted layer), and `mcp` versions other than 2.3.0.
- `forms_equal.py` (the brute-force oracle of `find`) does not run on scopes; `find` on a scope
  is compared with the unscoped kernel answer below the scope in `kernel_equal.py`.
- The probe may build the domain's index, as any first query would.
- `info_near` cannot reach the root through a bind mount of a subdirectory of the layer; the
  probe answers then.
- The C tool `moobfs query` has no scoped mode.
  *Dated note, 2026-12-21:* it has one now, `moobfs query --scoped` (journal 0362, local branch).

## Depends on the kernel branch

*Dated note, 2026-12-20:* rebased onto `origin/claudiofp/e14-scoped` (pull request 245). The
stale surfaces named in the last item below are now updated here (section "Review"). As first
written: this branch will be rebased onto the final `claudiofp/e14-scoped`. What it relies on:

- The errno contract of spec-query-v2 §4.7 (`ENOTTY`, `ENOENT`, `EACCES`, `EINVAL`, `ESTALE`)
  and `MOOB_FLAG_QUERY_SCOPED` = 0x80, `MOOB_QUERY2_F_SCOPED` = 0x1.
- The check of read and search on directories between `D` and `S` (decision of 2026-12-18):
  `kernel_equal.py` expects `EACCES` for a scope below a search-only directory, and
  `python/README.md` states the rule. If the kernel changes it, both change.
- Paths relative to `S` and no result without a name for a flagged request.
- Surfaces that the kernel branch owns and that this work makes stale, to update at
  integration: the CHANGELOG E14 entry ("The Python library mirrors the two constants and does
  not use them yet; the CLI and the MCP adapter have no scoped mode"), the ROADMAP E14 row ("the
  library, CLI and MCP scoped mode are separate user-space work"), and the corresponding
  `docs/retired-claims.txt` entries. They were not edited here, to avoid conflicts with the
  kernel agent's uncommitted changes to the same files.

## Review (2026-12-19) and follow-up (2026-12-20)

Reviewer: a Claude Code subagent (an AI assistant), started without the author's notes; the same
tool as the author (ADR-0049 item 7 note). Read the diff `e537d797..46bf1990`, the kernel
contract (spec-query-v2 §4.1, §4.7) and the kernel code on `claudiofp/e14-scoped`, and the
older module's flag validation on `main`; did not read this journal. Ran `make pylib-test` on
macOS only. Report kept outside the repository (local review notes of 2026-12-19). Verdict:
nothing answers a `Scope` from the domain, from a walk or unflagged; no critical or high
finding; three medium, four low, six informational.

Fixes by Claude Code (the author, same tool) on 2026-12-20, commit `32bcfd3e`:

| Id | Severity | Finding | Triage |
| --- | --- | --- | --- |
| R1 | medium | `ScopeUnsupported` subclassed `KernelUnavailable`, so the `Domain` idiom "catch `KernelUnavailable`, fall back" would catch it and widen a scope in client code | **Fixed.** It is an `OSError` only; test `test_domain_fallback_idiom_does_not_catch_a_scope` |
| R2 | medium | Docs said domains or index off raise `ScopeUnsupported`; on the probe path (every confined client) they raised `KernelUnavailable` | **Fixed in the code, the docs were right:** `EOPNOTSUPP` and `ENODEV` on a scoped call raise `ScopeUnsupported`, so one error means "this scope cannot be served". Tests on the probe path and after detection |
| R3 | medium | `EAGAIN` (spec §4.7, directories renamed between chunks) surfaced as a raw `BlockingIOError`; the MCP `query` tool let unmapped `OSError`s reach the SDK | **Fixed.** A scoped call refused with `EAGAIN` is rebuilt and sent again up to four times (nothing of the refused call is used, spec §4.3), then `QueryRefused`; `EAGAIN` is a `QueryRefused` for every call (a change for `Domain`, in `CHANGELOG.md`). `Memory.query` maps any other `OSError` to a tool error with the errno's name, and both servers' tool guards turn any `OSError` into a tool error. Tests: retry then success, retry exhausted for `QUERY2`, `QUERY3` and batch, on the probe; MCP `query` with `EAGAIN`, `ESTALE`, `EINVAL`, `EOPNOTSUPP` |
| R4 | low | The MCP domain descriptor was a second lookup of the domain's name, which a rename could point at a more permissive decoy whose mode `write` would copy | **Fixed.** `os.dup` of the descriptor the scope's walk went through. Test: the domain renamed and a 0777 directory put under its name; `write` still makes 0750 directories |
| R5 | low | Library reads of values below a scope did not refuse mount crossings, `_file_values` compared only `st_ino`, and `_getxattr` had no inode check | **Fixed.** `_open_result` uses `openat2(2)` with `RESOLVE_BENEATH \| RESOLVE_NO_XDEV \| RESOLVE_NO_SYMLINKS` (syscall 437, through `ctypes`) where the kernel offers it, else the component walk with the device checked at each step (it cannot see a bind mount of the same filesystem: documented). `Scope` reads every value through `_file_values`, which requires the result's device and inode. Tests: the fallback walk refuses another device; `openat2` refuses a link and an escape (Linux); a name that now holds another inode, or another device, gives no value; on the real module, values read below the scope equal `QUERY3`'s |
| R6 | low | The cursor salt `(st_dev, st_ino)` changes on remount (the layer's anonymous device), so a scoped `find` cursor was refused across a remount while a domain's restarts | **Decided and fixed:** the salt is the inode number alone, so a cursor across a remount takes the kernel's `ESTALE` restart as for a domain. The generation is not cheap: the layer serves no `FS_IOC_GETVERSION` on directories (`moobl_root_ioctl()` is its only directory ioctl). A reused number is caught by the kernel's own cursor (`ESTALE`), and the restart answers for the directory the `Scope` holds, which its holder may read: nothing widens. Documented in `scope.py` and `python/README.md` |
| R7 | low | `close()` was not safe against a concurrent query; a reused descriptor number could carry a scoped query to `D` | **Fixed.** One `RLock` around detection, each query and `close()`; a query after `close()` raises `ValueError`. Test: `close()` waits for a query blocked in the `ioctl` |
| R8 | info | `info_near` is safe; it could walk with `O_PATH` so a search-only ancestor does not force the probe | **Done:** `..` is opened with `O_PATH`, and only the root found is opened for reading |
| R9 | info | The probe decides correctly on old and new modules | No change |
| R10 | info | Scoped `info` hard-coded `layer_mounted: true` | **Fixed:** measured on the scope's descriptor (`/proc/self/fd/N`) |
| R11 | info | A refused start leaked the scope's and the domain's descriptors | **Fixed:** `Memory.close()` before `SystemExit`; test |
| R12 | info | No MCP tool argument reaches above the scope | No change |
| R13 | info | Client-neutral | No change |

Also asked and done: an MCP `read`, `write` and `delete` after the scope is removed now fail
with "the scope directory was removed" (a removed directory has no links; checked on the held
descriptor before each walk), test `test_read_and_write_after_the_scope_is_removed`.

Surfaces made stale by this work, now that the branch sits on the kernel branch: the CHANGELOG
E14 entry and the ROADMAP E14 row said that the library, the CLI and the MCP adapter have no
scoped mode. Both now name `Scope`, `--scope` and journal 0361, and that the C tool `moobfs
query` still has no scoped mode; the three old wordings are in `docs/retired-claims.txt`.

Not exercised, as the review lists and still true: a real pre-E14 module; a scoped `find`
cursor across a real remount; `info_near` on a bind mount of a subdirectory or an idmapped
mount; the race of R4 itself (the test replaces the name before `write`, not during start).

### Tests of the follow-up

Run on this Mac (macOS, Python 3.15) on `32bcfd3e` and the docs that follow it:
`python3 -m unittest discover -s python/tests`: 118 tests, OK, 39 skipped (Linux-only and `mcp`
cases); `make pylib-test`: `Ran 118 tests`, `OK (skipped=38)`; `make lint`: exit 0;
`sh scripts/check-retired-claims.sh`: `RETIRED_CLAIMS_OK`; `git diff --check`: clean.

**Not run:** the Linux unit tests on the Mac mini (among them `test_mcp_scope.py`'s new cases
and `test_scope.py`'s `openat2` case) and the `pylib` step under KASAN with the new
`kernel_equal.py` check of R5. From 13:15 to 14:20 Brasília time on 2026-12-20 the host did not
answer (ssh and ping timed out on every try, every 45 to 60 seconds). The results of
2026-12-19 above are of the code before the review's fixes and do not stand for it. This is
the first thing to run when the host answers:
`flock ~/hostvm.lock env PATH=$HOME/.venv-vng/bin:$PATH MOOB_ONLY=pylib sh vm/kasan-local.sh`
in `~/e14lib`, after the unit tests there.

Note of 2026-12-21: the host had restarted; its system journal of the previous boot ends on
2026-12-19 at 14:17 Brasília time, and it answered again on 2026-12-21 at 06:02. The branch was
rebased onto `main` after pull request 245 was merged (`0717003`), and the tree at `4af4f2ef`
was copied to `~/e14lib` (the main session, Claude Code). Results:

- Linux unit tests (`make pylib-test`, Debian 13, Python 3.13.5, as the ordinary user):
  `Ran 118 tests`, `OK (skipped=16)`; the skips are the cases that need root, `langgraph` or
  the `mcp` package. `test_mcp_scope.py`'s cases and `test_scope.py`'s `openat2` case and
  its fallback ran and passed.
- `pylib` under KASAN, first run (06:05 to 06:14): **failed**, `MOOBFS_PYLIB_FAIL: scoped: notes
  as another uid: 12 answers, detected get_info`, with no kernel diagnostic in the console. The
  answer was right; the test's expectation was stale. It expected the probe because the 0711
  domain kept the other uid from reading GET_INFO's root, but the fix of R8 walks up with
  `O_PATH`, which needs only search, so GET_INFO on the mount root is now reached through a
  search-only domain, as R8 asked. The check now expects `get_info` there, and a second case
  makes the mount root 0711 for the other uid and expects the probe, so the probe stays
  covered on a real module (`9c818d3b`).
- `pylib` under KASAN, second run with that test (07:41 to 07:51, Linux 6.12.116, exit 0):
  `MOOBFS_KASAN_ONLY_PASS: steps pylib under KASAN, UBSAN and lockdep with no kernel
  diagnostics`; `MOOBFS_PYLIB_SCOPED_PASS`: 1000 scoped `QUERY2` calls on `sub`,
  `sub/deeper` and the domain equal the unscoped answer below the scope; values of 212 results
  read by the library below the scope (`openat2` used: True) equal `QUERY3`'s; the other uid
  detected by GET_INFO through the search-only domain and by the probe when the mount root may
  not be read; `MOOBFS_FORMS_PASS` unchanged. No `BUG:`, `WARNING:`, `KASAN:`, `UBSAN:` or
  lockdep line in the console.

## Next step

Give the batch's pull request the maintainer's decision; add a scoped mode to the C tool
`moobfs query`; run `test_mcp.py` and extend `mcp_mounted.py` where the `mcp` package is
installed.

*Dated note, 2026-12-21:* the C tool's scoped mode is journal 0362's; `test_mcp.py` ran on the
LinuxONE s390x host (11 tests, OK; see the dated note under "Limitations"); left: extend and run
`mcp_mounted.py`.
