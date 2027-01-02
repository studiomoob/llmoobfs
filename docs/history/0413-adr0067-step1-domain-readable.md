# 0413 — ADR-0067 step 1: `Domain.readable()`, which of these candidates the caller may read

Started: 2027-01-02, 09:08 Brasília time. Ended: 2027-01-02, 09:58 Brasília time (both read
from `TZ=America/Sao_Paulo date`). Recorded: calendar time of one subagent session, about
50 min; that is calendar time, not effort. Estimate (ADR-0067): S (hours) for step 1, the
library's check and its measurement; the measurement is not part of this session.

Status: **implemented on a local branch, not pushed, no pull request; not measured.** Branch
`claudiofp/adr0067-step1`, from `origin/main` `30b581c5`. Offline tests only, on macOS; no VM
and no Linux run (the test host was unreachable from the network the session ran on).

Written with Claude Code (an AI assistant, subagent of the maintainer's coordinating session);
no person reviewed the code or this record.

## Goal

Step 1 of [ADR-0067](../decisions/0067-batch-check-of-candidates.md), accepted on 2026-12-31:
`Domain.readable()` in the Python library, the user-space check of candidates, with the
semantics the decision fixes ("readable" as `open()` decides it for the caller, one bit per
candidate, at most 4096 candidates), and the mem0 series prepared to measure it against `post`
and `pre`. No kernel change; `layer/`, `include/` and the UAPI untouched. Question 5 of the ADR
(paths as the candidates' names) stays open.

## Prior art read first

- **The library.** `moobfs.scope.openat2_beneath()` (journal 0361) already calls `openat2()`
  with `RESOLVE_BENEATH | RESOLVE_NO_XDEV | RESOLVE_NO_SYMLINKS` and reports when the kernel or a
  seccomp filter does not offer it; `Scope._open_result()` falls back to a walk of one component
  at a time with `O_NOFOLLOW` and the device compared at each step, and refuses empty, `.` and
  `..` components. `moobfs.scan` opens every name relative to its directory without following
  links (journal 0231) and uses `os.access(..., effective_ids=...)` for the domain's check.
  `Term.matches()` and `Value.decode()` are the kernel's matching. `readable()` reuses all of
  them rather than adding a second `openat2()` wrapper.
- **The mem0 hybrid's `post` path** (`bench/memory-frameworks/mem0_helper.py`, journal 0401):
  mem0 searches the whole space (`top_k` 10 000), then each candidate's JSON file is opened,
  read and parsed as the caller, its metadata compared with the filter, until `limit` match.
  `pre` asks `QUERY2` with the filter as typed terms on the attributes `publish()` wrote.
- **The kernel's calls** (ADR-0067 §3, references §136): `faccessat2()` with `AT_EACCESS`
  answers by `inode_permission()` and does not call the file-open hook; it follows intermediate
  links and `..`, so a caller-supplied path is confined only by the caller. `openat2()` with the
  three `RESOLVE_*` flags is a real open confined to the starting directory. `O_PATH` opens a
  directory with search permission only, as `open()`'s walk needs; macOS's `O_SEARCH` does the
  same, which lets the offline tests see the search-only rule.
- Cited in `docs/references.md` §142.

## Decisions

Within what ADR-0067 and its decision fix; none changes them.

- **API**: `Domain.readable(paths, terms=(), method="open")` returns a list of `bool`, one per
  name, in order; `Scope.readable` answers relative to the Scope's descriptor, under its lock,
  without `check()` (it is not a query, so the module's support for scoped queries is not
  needed). The work is in a new module, `python/src/moobfs/readable.py`, which imports
  `moobfs.scope`; `Domain.readable` imports it when called, since `moobfs.scope` imports
  `moobfs.domain`.
- **Names that are "not" by their form, before any system call**: absolute, an empty, `.` or
  `..` component (so also `a//b` and `f/`), a NUL byte, or more than 255 bytes (a NUL-terminated
  path in the 256-byte field `MOOB_QUERY_PATH_MAX` of ADR-0067 §4 B). ADR-0067 §2 lists "a path
  that escapes" and "a path too long" among the "not" answers; the fixed rule makes both
  methods, the `openat2()` path and the fallback walk, and a later step 2 give the same bit.
  `sub/../f`, which stays inside, is also "not": simpler than proving it stays inside, and no
  hybrid names its files that way.
- **Errors**: argument errors are `TypeError` (one name instead of a list, a name that is not a
  `str`, `bytes` or path-like, one `Term` instead of a list, a term that is not a `Term`)
  or `ValueError` (more than 4096
  names, checked without draining an endless iterable; more than four terms; terms with
  `method="access"`; an unknown method). Opening the starting directory raises its own
  `OSError`. Per candidate, the errors that concern it (`ENOENT`, `ENOTDIR`, `EACCES`, `EPERM`,
  `ELOOP`, `EXDEV`, `ENAMETOOLONG`, `ENXIO`, `ENODEV`, `EAGAIN`, `ESTALE`, `EISDIR`,
  `EOVERFLOW`, `ETXTBSY`) make it "not"; any other (`EIO`, `ENOMEM`, `EMFILE`, `ENFILE`...)
  refuses the whole call with no answer, the user-space counterpart of ADR-0065's rule that an
  operational error refuses a query. An empty list gives `[]` without opening the directory.
- **`method="open"`** opens with `O_RDONLY | O_NONBLOCK | O_NOCTTY | O_NOFOLLOW | O_CLOEXEC`
  (a FIFO does not block, a terminal is not acquired), `fstat`s for a regular file and closes:
  one `openat2()`, one `fstat()`, one `close()` per candidate. With `openat2()` the file's device
  is not compared (`RESOLVE_NO_XDEV` already refuses a mount crossing, and a btrfs subvolume is
  not one); on the fallback walk it is, at each directory and at the file.
- **`method="access"`** (ADR-0067 §6's faster variant): the candidate's parent opened beneath
  the starting directory with `O_PATH` (once per parent in a call), then `fstatat()` without
  following the name (a regular file, on its parent's device) and `faccessat2()` with
  `AT_EACCESS | AT_SYMLINK_NOFOLLOW`. It does not consult the file-open hook or path-based LSMs
  (ADR-0067 H5) and the two calls are not atomic; both stated in the docstring and README.
- **Terms**: up to four `Term`s, with `method="open"` only, read with `fgetxattr()` on the
  descriptor just opened (so the values are the checked file's); absent when missing, raw or not
  decodable, as the index; an attribute refused with `EACCES`/`EPERM` makes the candidate "not"
  whatever the term, including `missing_ok` (ADR-0067 §2: a match only where the value could be
  read). `method="access"` refuses terms: reading the values would need an open, which is the
  other method.
- **The mem0 hybrid's `check` read path** (the task allowed switching `post` only with no
  behaviour change; `post` matches the JSON, `check` the attributes, so `post` was left as it is
  and a third path added, which step 1's measurement needs anyway: `post` on the check, `post`
  as today, `pre`): mem0's candidates in its order, deduplicated, asked of
  `Domain(space, backend="scan").readable(names, terms)` (the filter as the same typed terms as
  `pre`; `backend="scan"` only spares the constructor's `statfs`) in chunks that start at the
  limit and double up to 4096, until `limit` are readable and match. Plumbed as
  `mem0_run.py --hybrid check`, the harness system `mem0-moobfs-check` (`mem0sys.py`) and
  `MEM0FW_SYSTEMS` in `mem0-guest-smoke.sh`/`mem0-host-smoke.sh` (default `app post pre`, so the
  existing runs are unchanged). `post` and `pre` unchanged; the default is still `post`.

## Changes

- `python/src/moobfs/readable.py` (new): the check, its limits, its errors.
- `python/src/moobfs/domain.py`: `Domain.readable`. `python/src/moobfs/scope.py`:
  `Scope.readable`. Nothing else in the library changed; no new export (it is a method).
- `python/tests/test_readable.py` (new): 34 tests. `python/tests/readable_negative.py` (new):
  the negative rounds below, reproducible.
- `python/README.md`: a bullet under "What it does" and the section "Which candidates may the
  caller read: `Domain.readable`".
- `bench/memory-frameworks/mem0_helper.py`, `mem0_run.py`, `mem0-guest-smoke.sh` (also `"$sys"`
  quoted, which shellcheck asks for now that the list comes from a variable),
  `mem0-host-smoke.sh`, `test_mem0.py`; `bench/compare-mcp/mem0sys.py`, `harness.py` (its
  docstring).
- `docs/decisions/0067-batch-check-of-candidates.md`: a dated note, "step 1 implemented, not yet
  measured". `ROADMAP.md`: the E19 row only. `CHANGELOG.md`, `docs/references.md` §142, this
  journal and its index row.

## Evidence

All on the developer machine (macOS, Darwin 25.6.0, Python 3.15.2), standard library only,
nothing installed. `openat2()`, `O_PATH` and user extended attributes do not exist there, so the
fallback walk (with `O_SEARCH`) answered every `method="open"` case and the terms were read
through a stub of `fgetxattr`.

- `python3 -s -B -m unittest test_readable` from `python/tests/`: 34 tests, OK, 4 skipped (the
  `Linux` class: `openat2()` in use with a `..` link, equality with an `open()` oracle over a
  small tree, and the same names as uid 65534 after `fork()` and `setuid()`, which needs root;
  and `test_real_attributes`). Covered here: readable, absent, denied (`chmod 000`), a directory
  without search, a directory with search only (`0311`: readable, `open()`'s rule), a FIFO and a
  directory as candidates, links (to a file, through a directory, `..`, absolute), the names
  "not" by form, the 255-byte edge, order and duplicates, `bytes` and path-like names, a
  generator, the 4096 limit and an endless iterable, one name instead of a list, bad candidates
  and terms, the starting directory's errors, operational errors refusing the call (`EIO`,
  `EMFILE`, `ENOMEM`, both methods), candidate errors giving "not", the walk's device check at a
  directory and at the file, the walk equal to the expected answers, the `access` method's device
  check on the name and one parent opened once, terms (match, mismatch, absent, `missing_ok`,
  raw, refused, `EIO`), a Scope answering from its descriptor after a rename and refusing after
  `close()`, and no descriptor left open.
- `python3 -s -B -m unittest` from `python/tests/` (the whole library suite): 187 tests, OK,
  60 skipped.
- **Negative rounds**, `python3 -s -B python/tests/readable_negative.py` (each round copies
  `python/`, removes one property from `readable.py`, runs `test_readable` on the copy): all ten
  failed, as they must.

  | Round: property removed | Tests that failed |
  | --- | --- |
  | N1: `.` and `..` components accepted | `Bits.test_escape_by_dotdot`, `Bits.test_form_rule`, `Bits.test_names_false_by_form`, `OnAScope.test_relative_to_the_descriptor`, `Walk.test_walk_answers_like_openat2` |
  | N2: absolute names and empty components accepted | `Bits.test_form_rule` only: on the walk an absolute name's empty first component already fails with `ENOENT`, and on Linux `RESOLVE_BENEATH` refuses it with `EXDEV`, so the form rule is a second guard there; the unit test of the rule is what sees it |
  | N3: the walk follows symbolic links | `Bits.test_symbolic_links_are_false`, `Walk.test_walk_answers_like_openat2` |
  | N4: the 4096 limit not enforced | `Arguments.test_limit`, `Arguments.test_limit_does_not_drain_an_endless_iterable` |
  | N5: one name accepted as the list | `Arguments.test_one_name_instead_of_a_list` |
  | N6: not only regular files | `Bits.test_not_a_regular_file`, `Bits.test_no_descriptor_left_open`, `Walk.test_walk_answers_like_openat2` |
  | N7: an attribute the caller may not read taken as absent | `Terms.test_refused_attribute_is_false_even_if_missing_is_ok` |
  | N8: the walk does not compare the file's device | `Walk.test_device_checked_at_each_step_and_at_the_file` |
  | N9: operational errors taken as "not" | `Arguments.test_operational_error_refuses_the_call` |
  | N10: `access` does not compare the name's device with its parent's | `AccessMethod.test_name_on_another_device_is_false` |

  A first run had N2 and N10 pass: the absolute-name case was masked by the walk, and nothing
  tested `access`'s device comparison. `Bits.test_form_rule` and
  `AccessMethod.test_name_on_another_device_is_false` were added for them, and a first N7
  (the refused branch deleted) gave an error rather than a failure, so it now moves `EACCES`
  into the absent set, which is the mistake it stands for.
- `python3 -s -B -m unittest test_mem0` from `bench/memory-frameworks/`: 14 tests, OK, 3
  skipped (the hybrid on real attributes and on Qdrant need Linux and mem0). `check` runs in
  every read-path test of `TwoStepRecovery` on plain files (a vector without a file after a
  crashed create or forget, a file without a vector, a retried create, two points for one file)
  and `CheckReadPath` compares it with `post` for four filters and limits on 40 memories with
  one denied, and checks the chunk sizes (3, 6, 12 for limit 3; one chunk of 40 for limit 100).
  Two negative rounds by hand on a copy: `check` keeping every candidate of a chunk failed
  `CheckReadPath` and two `TwoStepRecovery` tests; chunks growing fourfold failed `CheckReadPath`.
  The whole directory: 67 tests, OK, 5 skipped. `python3 -s -B -m unittest test_mem0sys` from
  `bench/compare-mcp/`: 8 tests, OK.
- `make lint` (shellcheck, SPDX, the test-steps filter, requirements, sign-off check: no agent
  marker): clean, before the last two commits; after them `sh scripts/check-signoff.sh
  origin/main..HEAD` and `sh scripts/check-spdx.sh` again, clean. `sh
  scripts/check-retired-claims.sh`: clean. `git diff --check origin/main HEAD`: clean. `shellcheck --shell=sh` of the two mem0
  smoke scripts: clean.

## Limitations

- **Not measured.** The acceptance of step 1, and the input of ADR-0067's rule for step 2, is
  the mem0 series with `check` against `post` and `pre`; it was not run (no test host today).
  Nothing here says whether the check is cheaper than `post`'s read and parse, or how close it
  comes to `pre`.
- **No Linux run.** The `openat2()` path, the `open()` oracle, the second uid, real attributes
  and the `check` path on real attributes were written but skipped on macOS. The fallback walk
  was exercised with `O_SEARCH`, which is not Linux's `O_PATH`.
- `method="access"` is two calls (`fstatat`, `faccessat2`): a name swapped between them can get
  the other file's answer; and on a kernel before 5.8 glibc emulates `AT_EACCESS` from the mode
  bits (no ACL, no LSM), which the library does not detect. `method="open"` has neither issue.
- `method="open"` opens the candidate: a device node the caller may open is opened (non-blocking,
  without acquiring a terminal) before `fstat` sees it is not a regular file, as `post` and the
  library's walk open their files today. On a mounted layer an open is the layer's open of the
  lower file; its cost is what the measurement will show.
- The fallback walk refuses a btrfs subvolume on the way (its own device number) and does not
  see a bind mount of the same filesystem, as `Scope`'s walk.
- The bit is a point in time: a file can change between `readable()` and the caller's own open.
- The ROADMAP row "E19 to E25" in the 2027 horizon table still says ADR-0067 is proposed; it is
  not this item's row, so it was left for the maintainer's session.

## Measurement, when the test host is back

From a checkout of this branch on the test host, inside its shared VM lock and on CPUs 0 to 3
as the other guest runs, with the mem0 venv and the pinned Qdrant binary of journal 0401
(`~/mem0fw/`), S1 and then S2 (the largest scale of `scenario.py`), both series:

```sh
cd ~/e19/src        # a fresh copy of the branch
for scale in S1 S2; do
  flock ~/hostvm.lock taskset -c 0-3 env MEM0FW_PY=$HOME/mem0fw/venv/bin/python \
    MEM0FW_QDRANT=$HOME/mem0fw/qdrant MEM0FW_SYSTEMS="post check pre" \
    MEM0FW_ARGS="--scale $scale" \
    sh bench/memory-frameworks/mem0-host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/e19/$scale \
    contract realistic
done
```

The venv and binary paths are those journal 0401 left in `~/mem0fw/` and must be checked before
the run; `MEM0FW_TIMEOUT` may need raising at S2. This is exploratory (one repetition), not
ADR-0061 §7's method; the campaign's form is `harness.py run --system mem0-moobfs-check` beside
`mem0-moobfs-post` and `mem0-moobfs-pre`. Then ADR-0067 §6's rule: step 2 only if, at S2,
`check`'s Q2 latency minus `pre`'s is more than half of `post`'s minus `pre`'s, and a profile
(for example `perf record` in the guest during a `check` run) shows that share is per-call
transitions or user-space work that a kernel call removes, not the path walks it would also do.

## Next steps

- The measurement above, its results under `bench/results/`, and the rule's outcome recorded
  in ADR-0067 (step 2 proposed, or E19 closed with step 1).
- The Linux tests of `test_readable.py` (and `test_mem0.py`'s hybrid classes, now with `check`)
  run on the test host, as root for the second uid.
- The maintainer's review of the branch, then the sign-off and the pull request.
- Question 5 of ADR-0067 after the measurement.
