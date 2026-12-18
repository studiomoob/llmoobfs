# 0341 — Query forms in the Python library: IN, OR, more than four terms, an ordered merge (roadmap E11, step 2)

Started: 2026-12-14, 16:05 Brasília time. Ended: 20:15. Effort estimate: M (one to three days).
Calendar time about 4 h 10 min; effort about 1 h 45 min of work, the rest waiting for the VM runs
(3 h 30 min for the positive round on a shared two-CPU host). Written by Claude Code (an AI assistant) for the maintainer; not reviewed by a person.
Branch `claudiofp/e11-library` from `main` at `3f6fb872`. No change to `layer/`, `include/` or the
UAPI.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status: **step 2 done**. The forms also passed on x86-64 under KASAN on 6.12.116 (journal 0345,
`MOOBFS_FORMS_PASS`) and in the pull request's four KASAN legs (`MOOBFS_PYLIB_PASS`, journal 0351).
Left: step 3 (measure against a kernel IN on one term) and the decision on a second sort key.

## Goal

E11 step 2 (journal 0337; the coverage matrix of journal 0340, on another branch, found IN/OR the
largest gap of the 32 client queries read, and a fifth term in 2): give the Python library
(`python/`, ADR-0023) the query forms the kernel does not have, built over `QUERY2`,
`QUERY2_BATCH` and `QUERY3`, with the kernel still authorizing every result:

1. IN on one attribute and OR across whole conjunctions;
2. with an order, an exact and pageable ordered merge ("first N by `updated_at` DESC where `kind`
   IN (a, b, c)");
3. more than four ANDed terms;
4. NOT only where it is a filter on results already returned.

## Prior art (`docs/references.md` §87)

- Haiku's BFS query (`QueryParser.h`, `Query.cpp`): an OR pushes both children, so each OR leaf is
  scanned through its own index; an AND keeps the child with the better score and checks every
  entry of that index against the rest of the expression. It neither removes an entry returned by
  two branches nor merges the branches into one order. `moobfs.forms` takes the same shape (one
  kernel run per disjunct, the rest checked per result) and adds both.
- Knuth, TAOCP vol. 3 §5.4.1: the k-way merge with the k heads in a priority queue (here
  `heapq`).
- Keyset pagination (Winand; `QUERY2`'s own cursor, spec-query-v2 §4.1): continue after the last
  (value, inode) returned.

## Decisions

- **API.** `Domain.find(*where, order=None, limit=None, cursor=None, values=None)` returns a
  `Page(results, cursor)`. `where` is `Term`s, `In(name, values)` and `Not(term)` ANDed, or one
  `Or(conjunction, ...)` whose conjunctions are a term or a list. `query()` and `batch()` are
  unchanged. New module `python/src/moobfs/forms.py`; `query.py` gains `kernel_page` and
  `kernel_page3` (one call from a cursor), which `kernel_query` and `kernel_query3` now loop over.
- **Normalization.** To disjunctive normal form: an `In` is one conjunction per value, two `In`s in
  one conjunction their product; identical conjunctions once; at most 64 (eight batch calls).
- **The four kernel terms.** By operator class, stable within a class: equality, prefix, range,
  `exists`, then any term with `missing_ok`. Reasons: the kernel's plan without an order measures
  the runs of its equality terms or scans the first term without `MISSING_OK` (spec-query-v2 §4.4),
  so equalities give it the cheapest plan; every condition kept in the kernel is fewer results to
  copy and to filter; a `missing_ok` term never drives the kernel and matches more. "The first four
  as written" was rejected: it depends on the caller's order and can leave the kernel with only
  `missing_ok` terms, which it refuses without an order. Without statistics the class is the
  selectivity estimate, as BFS ranks equality above ranges.
- **Post-filter.** The remaining terms and every `Not` are checked on each result with the
  index's values from `QUERY3`, which is what the kernel itself would have compared. A fifth
  distinct name and beyond (`QUERY3` projects four), an absent value flagged
  `MOOB_RES_VALUES_INCOMPLETE`, and every value on a module without `QUERY3` are read by
  `getxattr`. The filter only removes results: nothing the kernel did not return can appear.
- **NOT.** Not expressible as an index query: the index lists files that have a value; listing
  those that do not have one, or have another, is a walk of the whole domain. `Not(term)` is
  therefore only a filter on its conjunction's positive terms or order; a conjunction of `Not`s
  alone without an order is refused (`ValueError`). `Not(Term(n, "exists"))` gives "`IS NULL`"
  within a positive query (Graphiti row 25 of the matrix).
- **Without an order.** Conjunctions without a residual go eight to a `QUERY2_BATCH` call; the
  others are one `QUERY3` per conjunction. The union holds each inode once, in inode order. `limit`
  needs an order (there is no order to page by).
- **With an order.** One ordered `QUERY3` stream per conjunction, projecting the order attribute
  (and the residual names), merged by a heap on (value, inode). That key is the kernel's order
  (`layer/index.c` `value_cmp`, ties by inode in the same direction; `sort_key` already mirrors it),
  so a file reached by several conjunctions has the same key in each and comes out once, adjacent
  to itself. `QUERY3` is used because the merge needs the values and there is no version-3 batch;
  the alternative, `QUERY2_BATCH` and `getxattr` for the key, was rejected as default because a file
  changed behind the layer could then be ordered by a value the kernel did not order it by; it is
  the fallback on a module without `QUERY3` (a result whose file value no longer has the order's
  type is dropped there).
- **Composite cursor.** URL-safe base64 of: a magic, 16 bytes of SHA-256 of the normalized query
  and order, the last answer's (type, value, inode), and per conjunction START, DONE or the
  128-byte kernel cursor of the page that holds its next answer (or of the next page). Resuming
  fetches each stream from there and drops every answer not strictly after the last one. The
  kernel cursors only save work: the answer does not depend on them, so a refused one (`ESTALE`,
  after a remount or a fallback) restarts that stream from its start (at most twice per stream and
  call) with the same answer. It is keyset pagination over the merged stream, with the kernel's
  guarantee: files changed between pages may appear twice or not at all, the others exactly once.
  The cursor is neither secret nor authority; a cursor of another query is a `ValueError`. Kernel
  page size per stream: `max(16, limit)`, at most 4096.
- **Alternatives rejected for the cursor.** (a) Offsets (`start cursor + n consumed`): wrong when
  the domain changes between pages, and weaker than the kernel's own keyset rule. (b) Re-issuing
  each stream with `limit = consumed` to get an exact kernel cursor after the last consumed
  answer: one more call per stream and page, for nothing the keyset filter does not already give.
  (c) Adding a range term on the order attribute for the last value: spends one of the four term
  slots and still needs the inode tie filter.
- **Scan backend.** `find` on the walk (no module, `KernelUnavailable`, `on_refusal="scan"`)
  evaluates the same expression on the candidates with the kernel's rules and pages with the same
  cursor format (kernel cursors START, so a cursor moves between backends).

## Changes

- `python/src/moobfs/forms.py` (new), `domain.py` (`Domain.find`), `query.py` (`kernel_page`,
  `kernel_page3`), `__init__.py` (exports `In`, `Not`, `Or`, `Page`).
- `python/tests/test_forms.py` (new, offline): normalization and its limits, the choice of the four
  kernel terms, the cursor round trip and its refusals, and the union and the merge against a
  brute-force oracle over a fake kernel that pages by an opaque cursor (300 random expressions with
  `In`, `Or`, up to seven terms, `Not`, five orders including a type the attribute mostly lacks,
  limits 1 to 10, kernel pages of 2 and 7, with and without `QUERY3`); a stale kernel cursor; a file
  the kernel leaves out never appears; eleven values take two batch calls.
- `python/tests/forms_equal.py` (new, mounted) and `vm/suite.sh` step `pylib`: see Tests.
- `python/README.md` (usage), `docs/client-contract.md` §6 (one sentence), `docs/references.md`
  §87, `CHANGELOG.md`.

## Tests

All run on 2026-12-14.

- Local (macOS, Python 3.15, no install): `cd python && python3 -m unittest discover -s tests`:
  60 tests, OK, 25 skipped (Linux-only). `test_forms.py`: 9 tests; its random test checks 300
  seeds, more than 200 valid expressions, more than half with answers.
- Local negative round on `test_forms.py`, each change applied to `forms.py` and reverted: the
  post-filter accepting everything (`Conj.accepts` returns `True`): 1 failure; the descending merge
  ordered ascending (`wrap = (lambda k: k)`): 3 failures; the duplicate check removed (`if True:`):
  1 failure.
- `make lint`: shellcheck, SPDX and the step-filter check pass
  (`STEPS_FILTER_PASS: both workflows refuse 14 hostile values and accept 4 step lists ...`).
- Mounted, in a VM: the IBM LinuxONE s390x host (two CPUs, shared with another job; 40 % steal time
  during the run), `git archive` of this branch at `6ac8b0fc` unpacked in `~/e11/src`, Linux 7.3.4
  with KASAN, UBSAN and lockdep (the kernel build cache copied from an earlier session's):
  `MOOB_KASAN_KERNEL=7.3.4 KCACHE=~/e11/kcache-734 MOOB_ONLY=pylib sh vm/kasan-local.sh`.
  19:16 to 22:45 UTC. Results:
  - `MOOBFS_PYLIB_PASS: 400 requests (255 with answers in alice) x 2 domains x pages 7 and 4096, 60
    batches: kernel = scan through the mount = scan of the lower; ... values of 2684 QUERY3 calls
    equal getxattr` (`kernel_equal.py`, unchanged, over the refactored `kernel_query` and
    `kernel_query3`);
  - `MOOBFS_FORMS_PASS: 149 + 149 expressions (In, Or, up to 7 terms, Not; 106 + 106 with answers,
    5900 + 5816 results, 2549 + 2467 pages) x limits none, 1, 3, 10 and kernel pages of 3: kernel =
    scan of the lower = brute-force oracle, each file once, every result in the kernel's own
    answer; owner and team member agree; the member and another uid refused where they have no
    access`;
  - `MOOBFS_KASAN_ONLY_PASS: steps pylib under KASAN, UBSAN and lockdep with no kernel
    diagnostics (not a complete run)`.
- Negative rounds, same VM and command, on copies of the tree with one line of `forms.py`
  changed (and, to save time, `kernel_equal.py` replaced by an echo in that copy's `suite.sh`;
  `kernel_equal.py` is not what they test): each ends in `MOOBFS_VM_FAIL: pylib
  (python/tests/forms_equal.py)`:
  - post-filter off: `MOOBFS_FORMS_FAIL: as root: .../forms-a: [Term('project', 'exists'),
    Term('expires_at', 'exists'), Not(Term('n', '<', -4))] limit None: ... (31) oracle ... (29)`;
  - descending merge ordered ascending: `MOOBFS_FORMS_FAIL: ... order by updated_at time desc
    limit None: kernel [('sub/m0032', 48), ...] oracle [('m0171', 187), ...]`;
  - duplicate check removed: `MOOBFS_FORMS_FAIL: ... order by project string desc limit None:
    ... (32) oracle ... (29)`.
- After the VM runs, `Or` gained a `__repr__` (the failure messages printed
  `<moobfs.forms.Or object ...>`); no other change. Not run in the VM after that.
- An error in the run, fixed: the runner script was edited in place while `sh` was executing it
  (`sh` reads a script as it goes); the original bytes were written back through the running
  shell's descriptor before it read past the loop, and the negative rounds got a script of their
  own. The positive round's result is unaffected (its loop had already been read).
- Left on the host: `~/e11` (the archive, the run scripts, the logs and summary, and a 7.2 GB
  kernel build cache, `kcache-734`, kept for reruns; delete it when no longer needed).
- Not run: the full `make vm-test` (the `pylib` step needs python3 in the guest and runs only
  under the KASAN harness), x86_64, Linux 6.12.
- Cost of the new test: the `forms_equal.py` part took about 2 h 30 min of the run on this loaded
  host (`kernel_equal.py` about 56 min); most of it is the scan backend walking the lower again for
  every page and the limit-1 paging. To be shortened if the batch KASAN run finds it too long.

## Limitations

- Cost: one `QUERY3` call per conjunction per page; "first 10 of 30 values" is 30 calls, against
  one for a kernel IN. Not measured here (E11 step 3: measure the library against a kernel IN on
  one term before any ADR).
- The batch is not a snapshot (spec-query-v2 §4.3), and neither are the streams: a file changed
  during a query may be missed or, with no order, counted once though it changed. The guarantee is
  the kernel cursor's, applied to the merge.
- A second sort key (E11's step-2 list in journal 0337) is not done: the kernel orders by one
  attribute and ties by inode; a second key would need the client to sort whole groups of equal
  first keys, which breaks "first N" without fetching each group entirely. Left for a decision.
- `ROADMAP.md` on `main` has no E11 entry yet (it is on another branch, with journals 0337 to
  0340); this journal does not add it, so the roadmap's state is to be updated when those branches
  meet.
- Run only on s390x (big-endian) under KASAN on Linux 7.3.4; not on x86_64 in this round.

## Next

Measure the library forms against a kernel IN on one term (E11 step 3). Review of `forms.py` by
someone other than its author.

## Addendum, 2026-12-15: a reduced mode of the mounted test for sanitizer runs

Written by Claude Code (an AI assistant) during the batch integration of journal 0345; not
reviewed by a person.

The mounted test above added about 2 h 30 min to the `pylib` step under KASAN, against about
56 min for `kernel_equal.py`. `python/tests/forms_equal.py` now has two modes:

- `full`: unchanged (150 expressions, the first 60 again as the owner and as the team member,
  limits none, 1 for the first 40, 3 and 10, kernel pages of 3 for every ordered expression, the
  scan backend paged by 5);
- `reduced`: the first 40 of the same seeded expressions (the corpus and the expressions are drawn
  in the same order, so they are a prefix of the full run's), the first 15 as the owner and the
  member, limits none and 10, no limit 1, kernel pages of 3 for the first 10 ordered expressions,
  and one unpaged scan of the lower per expression. Every answer is still compared with the
  brute-force oracle, each file once, every result in the kernel's own answer; the member and
  another uid are still refused where they have no access; ordered expressions with more than 10
  answers are still paged by the library's cursor, as root and as both uids.

`MOOBFS_FORMS_MODE=full|reduced` chooses; without it the test reads `/proc/config.gz` and takes
`reduced` when the kernel enables KASAN, KMSAN or KCSAN. `vm/suite.sh` sets `reduced` when `SAN`
is set (the sanitizer harness, `vm/kasan-guest.sh`) unless the variable is already given, so
`MOOBFS_FORMS_MODE=full` keeps the whole run under KASAN. The markers are the same
(`MOOBFS_FORMS_PASS`, `MOOBFS_FORMS_FAIL`); the pass line now names the mode and the limits run.
`build()` now draws its corpus through `corpus_plan()`, in the same order as before, so the full
run's corpus and expressions are unchanged.

Unit-level check, new `python/tests/test_forms_equal.py` (no Linux, no module): the mode choice
(variable, invalid value, a gzip'd config with and without a sanitizer); that the reduced
expressions are a prefix of the full ones; and, over the same seeded corpus computed without a
filesystem, that the reduced run covers `Or`, `In`, `Not`, more than four terms and unordered
expressions in both domains, has ordered expressions paged at limit 10 (11 and 12 of 40 in the two
domains; 5 and 6 of the 15 run as the uids) and passes the test's own weakness gate (40 valid, 26
with answers). Counted the same way, the reduced run makes 110 walks of the lower by the scan
backend and about 560 library pages, against 2,304 and 11,130 for the full run, about a twentieth;
if time scales with these counts, the step's forms part would take under 10 minutes on the host
of the run above. That is an estimate, not a measurement.

Run on 2026-12-15, locally (macOS): `cd python && python3 -m unittest discover -s tests`: 68
tests, OK, 27 skipped (Linux-only); `make lint` and shellcheck of `vm/suite.sh` (see journal
0345). **The reduced mode has not been run in a VM yet**; its first run is the batch's full KASAN
run on the dedicated host (journal 0345). The roadmap's E11 row, missing on `main` when this
journal was written (Limitations above), is updated at the integration (journal 0345).

## Addendum, 2026-12-15: an independent review of `forms.py` and its fixes

Started: 2026-12-15, 08:07 Brasília time. Ended: 11:15. Effort about 1 h 30 min of work; calendar
time about 3 h 10 min, most of it waiting for the VM run.

**Who reviewed.** An independent reviewer: an AI assistant (Claude Code), a separate agent given
only the code and the specifications, not this journal's reasoning. Not a person. The fixes were
made by another Claude Code agent for the maintainer; not reviewed by a person.

**Findings and outcome.** Each fix has an offline test in `python/tests/test_forms.py` (class
`Review`, and `Normalize`/`Cursor` for 3, 6 and 8) that fails without it (negatives below).

1. *Bug: a result without a path* (`MOOB_RES_PATH_UNKNOWN`, or a path over 256 bytes) had every
   value read by `getxattr` as absent, so residual terms, `Not`s and the order key were decided on
   values never read: silently dropped (ordered, no `QUERY3`) or wrongly kept (`Not(j == 1)` with
   `j` past the projection). Fixed: values a decision needs come from `QUERY3` whenever they are
   in its projection (the order name and the residual names are projected first, the caller's
   `values=` after); when a deciding value is not there (a fifth name, a module without `QUERY3`)
   and the result has no path, `find` raises `forms.PathUnknown`, a `QueryRefused`, so
   `on_refusal="scan"` answers from the walk. Chosen over dropping (loses a true answer) and
   keeping (returns a false one): the library never decides on a value it could not read and
   still only removes results that truly fail. A value shown to the caller that cannot be read is
   `None` and the `Valued` is marked `incomplete`.
2. *Risk: residual terms on `getxattr` under `MOOB_RES_VALUES_INCOMPLETE`*, while the terms sent
   to the kernel are tested on the index, so the answer depended on which four terms were sent.
   Fixed: residual terms and `Not`s use `QUERY3`'s values exactly as returned (an absent value is
   absent, as for a term the kernel runs); `getxattr` only for names past the projection and for
   values shown to the caller (as `Domain.query(values=...)`). Docstrings, README and module text
   corrected.
3. *Bug: `In("kind", "rule")` split the string into characters.* Fixed: `str`, `bytes`,
   `bytearray`, `memoryview` and `Value` as `values` are a `TypeError`.
4. *Risk: an empty last page.* A full page whose last answer was also the head of another
   conjunction's stream returned a cursor, and the next page was empty with cursor `None`. Fixed:
   before encoding the cursor, the last answer's copies are dropped from every stream (which is
   refilled), so the cursor is `None` exactly when nothing follows. Tested on the reviewer's
   two-file `Or` and on 40 random expressions (no page of a paged answer is empty).
5. *Performance: a restart re-read from the start at `max(16, limit)` per call* (after `ESTALE`,
   or resuming a cursor made by the scan). Fixed: a stream that starts from its start with a last
   answer set reads pages of 4 096 until the first row after it, then its normal size. Tested by
   counting kernel calls (at most two per stream).
6. *Risk: a cursor without an order was ignored.* Fixed: `ValueError` in `check_find` (and
   `TypeError` for a cursor that is not a `str`).
7. *Risk, modules without `QUERY3`:* values read by path with inode 0, without checking that the
   path still names the kernel's inode; merge keys from `getxattr` can be out of the kernel's
   order. Fixed: `Domain._file_values` opens the path (`O_NOFOLLOW`), compares `fstat`'s inode
   with the kernel's and reads the values through that descriptor (`fgetxattr`); another inode,
   or a path gone, is a file changed since the answer and is left out when a decision needs it.
   An open error other than gone is raised, not read as absent. Not fixed, documented (README,
   module docstring): without `QUERY3` the order key is the file's, so a file changed behind the
   layer can come out of order and the files between its two positions can be missed or repeated
   across pages; enforcing monotonic keys per stream was tried and rejected, because it drops
   unchanged files after one that moved ahead. `QUERY3` removes the problem.
8. *Minor: a crafted cursor raised `struct.error`.* Fixed: `decode_cursor` takes the order's
   type and refuses a last value of another type, or not 8 bytes for a number or time
   (`ValueError`), checked through `kernel_find` and `scan_find` too.
9. *Test gaps.* `FakeKernel` gained a keyset cursor ((value, inode) of the last result, as the
   kernel's, spec-query-v2 Q2b; chosen at random in the 300-expression test), results without a
   path, `MOOB_RES_VALUES_INCOMPLETE`, and file values that differ from the index's. New tests:
   files changed between pages (20 seeds: every unchanged file exactly once and in order),
   `ESTALE` restart and `MAX_RESTARTS` exhaustion, `-0.0`/`0.0` (two values, `-0.0` first, a
   cursor between them), `values=` against the index with and without `QUERY3`, paths `None`, the
   empty trailing page. The corpus generator now gives each file its own inode (two files shared
   one by chance, which the keyset fake exposed).

`forms_equal.py` needed no change: it calls `kernel_find` with the same arguments, and never
passes a cursor without an order.

**Tests.**

- Local (macOS, Python 3.15): `cd python && python3 -m unittest discover -s tests`: 75 tests, OK,
  25 skipped (Linux-only); `test_forms.py` 24 tests.
- Negative round, each fix reverted alone in `forms.py` or `domain.py` and restored: path `None`
  decided as absent: `test_no_path_and_a_value_to_read_is_refused` fails; residual read by
  `getxattr` when incomplete: `test_values_incomplete_decided_on_the_index` fails; no drop of the
  last answer's copies: `test_no_empty_trailing_page` and `test_cursor_none_exactly_at_the_end`
  fail; no large pages when seeking: `test_resume_from_the_start_pages_large` fails; no inode
  check in `_file_values`: `test_file_values_checks_the_inode` fails; a replaced file read as
  absent instead of left out: `test_replaced_file_without_query3` fails; `In` accepting a string:
  `test_in_refuses_one_value` fails; cursor without order accepted: `test_limits` fails; the
  cursor's type and length check removed: `test_crafted_last_value` fails.
- `make lint`: passes (`STEPS_FILTER_PASS: ...`).
- Mounted: the IBM LinuxONE s390x host, `git archive` of this branch at `4d9dfbd1` (the code of
  this addendum; later commits change documents only) in `~/e11/src-r2`, Linux 7.3.4 with KASAN,
  UBSAN and lockdep: `MOOB_KASAN_KERNEL=7.3.4 KCACHE=~/e11/kcache-734 MOOB_ONLY=pylib sh
  vm/kasan-local.sh`. 11:16 to 14:12 UTC (08:16 to 11:12 Brasília time), exit 0. Results:
  `MOOBFS_PYLIB_PASS: 400 requests (255 with answers in alice) x 2 domains x pages 7 and 4096, 60
  batches: kernel = scan through the mount = scan of the lower; ...`; `MOOBFS_FORMS_PASS: 149 +
  149 expressions (In, Or, up to 7 terms, Not; 106 + 106 with answers, 5900 + 5816 results, 2549 +
  2467 pages) ...` (the same counts as on 2026-12-14); `MOOBFS_KASAN_ONLY_PASS: steps pylib under
  KASAN, UBSAN and lockdep with no kernel diagnostics (not a complete run)`. The one kernel line
  `building the index of a domain failed (-7)` is the expected one, also in the run of
  2026-12-14. No mounted negative round in this addendum (the negatives are the offline ones).

**Limitations.** As item 7: ordering on a module without `QUERY3` is exact only for files not
changed behind the layer. `PathUnknown` makes a query with a deep path and more than four deciding
names (or no `QUERY3`) fail rather than answer; `on_refusal="scan"` answers it. `_file_values` is
tested offline with a faked `getxattr`; on Linux only through `forms_equal.py` (a fifth deciding
name), not with a replaced file.

## Addendum, 2026-12-18: a cursor with text after its padding

The first CI run of the batch's pull request (#235) failed `make pylib-test` in "Tools and
sanitizers" (Ubuntu 24.04, Python 3.12): `test_forms.Cursor.test_round_trip_and_refusals`
expected a `ValueError` for a cursor with `AAAA` appended and got none. Before Python 3.13,
`base64.urlsafe_b64decode()` drops what follows the padding, so the longer text decoded to the
original bytes and was accepted; on 3.13 and later the extra bytes remain and the length check
refused them, which is why the local runs (3.13 on the Mac mini, 3.15 on the Mac) passed. Not a
leak: the decoded cursor is the caller's own, and its query digest is still checked. Fix:
`decode_cursor()` accepts only the canonical text of the decoded bytes (it re-encodes them and
compares), which works on every Python the package supports (3.9 and later). Checked in
`python:3.9-slim` and `python:3.12-slim` containers: the test fails without the fix and the whole
Python suite passes with it (16 skips that need Linux); `make pylib-test` passes on the Mac
(Python 3.15).
