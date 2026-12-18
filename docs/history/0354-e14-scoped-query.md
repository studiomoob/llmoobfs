# 0354 — E14: the scoped query implemented (ADR-0054, `MOOB_QUERY2_F_SCOPED`)

Started: 2026-12-18, 15:40 Brasília time. Ended: 2026-12-18, 20:18 Brasília time. Status:
**implemented and validated locally** (not reviewed, not pushed, not merged). Written by Claude Code (an AI assistant, a subagent of the session) for the
maintainer. Effort recorded: calendar time, about 4 h 40 min, of which about 2 h 05 min waiting for the full
KASAN suite. Estimated effort (ADR-0054): M.

## Goal

Roadmap E14, the first kernel feature after v0.7.0-experimental (ADR-0042: one feature at a
time). The maintainer approved starting it on 2026-12-18. Implement
[ADR-0054](../decisions/0054-query-scoped-to-an-opened-directory.md) as accepted on 2026-12-15
(journal 0347), with its answers to the open questions: the flag is required, paths are relative
to the scope, a flagged query on `D` respects mounts inside `D`, a caller that cannot traverse `D`
is refused. Move the specification text into `docs/spec-query-v2.md` §4.7. Locally, on the branch
`claudiofp/e14-scoped`; no push and no pull request.

## Design as implemented

UAPI (`include/moobfs_ioctl.h`), no structure, size, offset or command number changed:

- `MOOB_QUERY2_F_SCOPED 0x1U`: bit 0 of `struct moob_query2.flags` (`base.flags` in `QUERY3`);
  the field comment now reads "`MOOB_QUERY2_F_*`; other bits 0".
- `MOOB_FLAG_QUERY_SCOPED 0x80U` in `struct moob_info.flags`.
- The Python mirror (`python/src/moobfs/_uapi.py`) has both constants; the library, the CLI and
  the MCP adapter do not use them (user-space work that follows, ADR-0054 Consequences).

Kernel (`layer/index.c`):

- `query2_target()` no longer checks permissions and accepts a directory at the domain depth or
  below it. It finds the domain directory with `where_is()`, the layer's walk that finds every
  domain, and keeps a reference to it in `struct moobl_qtarget` (`ddir`, with `below` and the
  descriptor's depth).
- `query2_authorize()` checks `MAY_EXEC | MAY_READ` on the descriptor's directory and, below the
  domain, `MAY_EXEC` on the domain directory (ADR-0054 section 2).
- `query2_scope()` runs once the request is read. Below the domain it gives `ENOTTY` without the
  flag, `ENOENT` for a removed scope (also flagged on `D`), and then authorizes.
- `QUERY2_BATCH` counts flagged requests: a mixed batch gives `EINVAL`, on any descriptor,
  before anything runs.
- `query2_pin()` and `query_repin()` take the domain directory's dentry, not the descriptor's.
- The pre-filter is the existing comparison of `add_candidate()` (R7) against the descriptor's
  own name. It is now the scope's, and `strip` is the scope's depth. In a scoped query, a
  candidate refused by it, or whose name is unknown, is not kept when it holds no reference to
  release. Otherwise it is kept with no path and the proof drops it.
- The proof: `query_run()` treats a scoped query as one with per-result work (`prove = check ||
  scoped`). `caller_may_read()` gained `perms`. Without it (scoped, homogeneous) it only
  resolves the name from the descriptor with `vfs_path_lookup()` and
  `LOOKUP_NO_XDEV | LOOKUP_NO_SYMLINKS`, compares mount, superblock and inode number, and retries
  under the `rename_lock` sequence. With it (fallback or a labelling module) it is today's
  per-result check, anchored on the scope.
- `query_hash()` takes the flag and, when scoped, the scope's lower inode number and
  `i_generation`.
- `GET_INFO` sets `MOOB_FLAG_QUERY_SCOPED` when the index is on and `domain_depth` is not 0.

No new lock, no new shim in `layer/moobl_compat.h`. The dentry reference to the domain directory
lives for the call, like the descriptor's.

### Precisions, not deviations

Each point lies within ADR-0054's text. Each is written into spec §4.7, "Implementation
details":

1. **Order of the checks on `S`.** The ADR says that without the flag nothing changes, so a
   descriptor below `D` gets `ENOTTY`. On `S`, the request has to be read to see the flag.
   An unreadable request there therefore gives `EFAULT`, not `ENOTTY`. On `D`, the order is
   unchanged: authorization before the request is read.
2. **Batch on `S` without any flagged request**: `ENOTTY`, as without the feature. A mixed batch
   gives `EINVAL`, on `S` and on `D`.
3. **`GET_INFO`** sets the flag where `QUERY2` is answered (index on, domains on). The ADR only
   says "when the module accepts the request flag".
4. **A search-only directory between `D` and `S`, in fallback.** ADR-0054 section 3 says that
   results are "exactly" the unflagged answer on `D`, restricted. Section 4 says that the
   per-result check asks `MAY_READ` "from `S` down". For a caller who meets a search-only
   (`0711`) directory between `D` and `S` in a domain in fallback, these differ. The unflagged
   answer on `D` leaves out files below that directory (`caller_may_list_above()` from `D`).
   The scoped answer on `S` gives them, since the walk from `S` does not list what lies above
   it, and their names relative to `S` disclose nothing above `S`. The implementation follows
   section 4. The point is open for the maintainer (below). In a homogeneous domain the two
   cannot differ: the rule guarantees read on every directory to whoever traverses `D`.

No decision of ADR-0054 turned out unworkable.

## Prior art read for the implementation

References §96. The design's prior art is §92 (journal 0347), which already compared 6.12.116,
7.0.14 and 7.3.4. For the implementation, the 6.12.116 tree cached by `vm/kasan-local.sh` on the
test host was read again:

- `vfs_path_lookup()`: a preset root, so a `..` cannot leave the scope;
- `LOOKUP_NO_XDEV` and `LOOKUP_NO_SYMLINKS`;
- `is_subdir()`, read to confirm the rejected alternative.

The walk's own `rename_lock` sample acts only for scoped walks (`LOOKUP_IS_SCOPED`), which is
why the layer's `read_seqbegin()`/`read_seqretry()` around the lookup is kept. The module was
built against the host's Debian 6.12.111 headers and the 6.12.116 KASAN kernel, not against 7.x
in this session.

## Tests

All on the Mac mini (x86-64, Debian 13, KVM), the tree exported with `git archive`, under
`~/e14`. Times are Brasília time and calendar time. VMs used 2 vCPUs each, never more than two
of this session's at once.

### The new step `scopedquery` (`vm/suite.sh`, helper `tests/scoped.c`)

On ext4, btrfs and XFS lowers, a root-owned homogeneous domain `dom` (`pub/p0`, `pub/p1`,
`pub/deep/p2`, `sec/s0`, `sec/s1`, `f0`; attributes `kind=note` and `home=<directory>`), a domain
`rc` for the race and a domain `au` for authorization:

1. **Invalid inputs.** GET_INFO flag; the flag on the mount root, a regular file, `/proc` and an
   `O_PATH` descriptor (`EBADF`); unknown bits on `D` and on `S` (with and without the flag);
   unflagged `QUERY2`, `QUERY3` and batch on `S`; a mixed batch on `S` and on `D` (and that it
   wrote nothing back); a removed scope (`ENOENT` flagged, `ENOTTY` unflagged); cursors from
   scope to scope, from flagged to unflagged and back on `D`, and controls. That is 29 lines
   compared byte for byte. On ext4 only: a directory above the domain depth (`domain_depth=2`)
   gives `ENOTTY`, and domains off give `EOPNOTSUPP` with the GET_INFO flag clear.
2. **Authorization.** A process holds `au/s` from before a `setuid` to uid 1001. Without
   `MAY_EXEC` on `au` (mode 700, root-owned): `EACCES`. Without `MAY_READ` on `au/s` (711):
   `EACCES`. `domains_built=0` afterwards, so a refused caller built nothing. The control, with
   both modes restored, answers.
3. **Landlock** (uid 1001, `READ_FILE | READ_DIR` beneath `dom/pub` only): `open(dom)` gives
   `EACCES`. The scoped `QUERY2` and `QUERY3` on `dom/pub` give `deep/p2`, `p0` and `p1` with
   their values. The unflagged request on `dom/pub` gives `ENOTTY`.
4. **Bind mount** of `dom/pub` in a private mount namespace: the scoped answer is byte for byte
   the one on `dom/pub`.
5. **Mounts below the scope** (a tmpfs over `dom/pub/deep`, `/dev/null` over `dom/pub/p1`, in a
   private namespace, uid 1001). Scoped on `dom/pub`: `p0` only. Flagged on `dom`: `f0`,
   `pub/p0`, `sec/s0`, `sec/s1`. Unflagged on `dom`: all six (R1, unchanged). The same in
   fallback, where `sec/` is also left out for uid 1001.
6. **Equivalence.** For each of `pub`, `pub/deep`, `sec` and the flag on `dom`, as root and as
   uid 1001, homogeneous and in fallback (after `chmod 750 dom/sec`): the scoped answer, paged
   one result at a time through its cursor, equals the unflagged answer on `dom` filtered by the
   scope's name and re-rooted, for `QUERY2`, both batch requests and `QUERY3`'s values. There
   are 15 comparisons per lower, 45 in all. A scope uid 1001 cannot open in fallback (`sec`) is
   skipped. **Deviation from ADR-0054 test 3**: the oracle is the kernel's unflagged answer on
   `D`, which other steps (`permmatrix`, `ext4`/`btrfs`/`xfs`) check against `moobfs-index`,
   not `moobfs-index --domain` itself. The tree is fixed, not random.
7. **The race** (ADR-0054 test 6). For 6 s, one child swaps `rc/a` and `rc/b` with
   `RENAME_EXCHANGE` and every third round renames `rc/a` away and back. Another child moves
   `rc/c/m0..m3` into whichever directory is named `a` and back. `rename_end_delay_us=20000`
   widens the window between the index hook and the VFS's dentry move. Meanwhile, on one
   descriptor of `rc/a`'s inode, scoped `QUERY3`s page two results at a time. `a/` and `b/` hold
   files with the same names (`f0..f3`), so only the inode comparison can tell them apart.
   Each file's `home` names its directory. No result may carry `home=b`.

Runs of `MOOB_VM_KVM=1 MOOB_ONLY=scopedquery make vm-test` (guest Debian 6.12 kernel of the
harness):

- 15:51, failed `sc-ext4-not-homogeneous`. A test error: the authorization `chmod`s were made
  through the layer on `dom` and left it in fallback, and the mark outlived a remount. They
  moved to a domain of their own (`au`).
- 15:54, failed `sc-ext4-errors`. Every errno was as expected. The test's `printf` read
  `q.truncated` before the `ioctl` in the same call had set it (argument evaluation order), so
  `truncated=0` was printed. Fixed in the helper.
- 15:58, failed with `/suite.sh: line 4223: 3: parameter not set`. `set -u` and an unset `$3` in
  the step's `scm()`; fixed (`${3:-}`).
- **16:01 to 16:03, `SCOPEDQUERY_PASS`**, log `~/e14/only4.log`:

  > SCOPEDQUERY_PASS: on ext4, btrfs and XFS: GET_INFO sets the flag; 29 invalid-input and
  > cursor cases give the errno of spec §4.7; a scope held without MAY_EXEC on the domain or
  > MAY_READ on itself is refused and builds nothing; Landlock (read beneath dom/pub): dom
  > refused, the scoped answer on dom/pub its three files and values, the unflagged one
  > ENOTTY; a bind mount of the scope answers as the scope; mounts inside the scope hide their
  > files from scoped answers (homogeneous and fallback) while the unflagged homogeneous answer
  > keeps them (R1); 45 scoped answers equal the filtered unflagged one; the rename race gave
  > no file of the other directory: ext4: race queries=297457 results=13299 a=9076 m=4223
  > foreign=0 errors=0; btrfs: race queries=295366 results=11059 a=6408 m=4651 foreign=0
  > errors=0; xfs: race queries=319783 results=14083 a=9285 m=4798 foreign=0 errors=0; above
  > the domain depth ENOTTY, domains off EOPNOTSUPP

  After this run, the race helper also counts `ESTALE` and `EAGAIN` replies. It ends a paging
  on them without counting them as errors. Later runs printed `estale=0 eagain=0`.

  Most race queries return nothing (about 13,000 results for about 300,000 queries per lower).
  That is the window the test widens, not refusals. While a swap is held between the index hook
  and the VFS's dentry move, the index already records the new lower names, and the scope's
  dentry still carries the old one. So the names that pass the pre-filter are the other
  directory's files. n2 below shows it: without the proof, 191,328 of 262,412 results came from
  `b`. The proof drops them, and the scope's own files, recorded under the other name, fail the
  pre-filter. That loses completeness, which the ADR allows (section 4), never soundness.

### Negative rounds

Each on a copy of the tree with one change, `MOOB_ONLY=scopedquery`; each must fail the step.

| Round | Change | Result |
| --- | --- | --- |
| n1 | pre-filter off (`plen = 0`) and `sc.scoped = false` | failed `sc-ext4-errors` (16:03): with `scoped` off, the digest lost the scope, and `cursor-scope-other` and both flag-to-flag cursor cases were accepted (`0`). Valid, but not the failure the ADR names, so n1b follows. |
| n1b | pre-filter and proof removed, digest kept | failed `sc-ext4-landlock-scoped-answer` (16:07): the scoped answer on `dom/pub` named `s0` and `s1` (`home=sec`), files outside the scope |
| n2 | proof removed, pre-filter alone (`prove = check`), the homogeneous mount checks of (5) skipped so the race runs | failed `sc-ext4-race` (16:13): `race queries=233960 estale=0 eagain=0 results=262412 a=4654 m=66430 foreign=191328 errors=0`; files of `b` given on `a`'s descriptor |
| n2m | proof removed, nothing skipped | failed `sc-ext4-m-pub-q2 (answer: deep/p2 p0 p1 )` (16:22): the files under the hiding mounts were named |
| n3 | `MAY_EXEC` on the domain directory removed | failed `sc-ext4-no-exec-on-domain-answered` (16:16) |
| n4 | scope identity left out of the digest (flag kept) | failed `sc-ext4-errors` (16:19): `cursor-scope-other 0`, the other cases unchanged |

**Not run: ADR-0054 negative round "unknown names kept".** No shape in the step produces a
candidate whose name is unknown in a scoped query. That needs a stale recorded name, after a
directory rename, of a file not in memory. The rule, that `caller_may_read()` returns 0 for a
missing path and that `add_candidate()` drops it early, is untested by this step.

### checkpatch, lint, Python

On a clone of a bundle of the branch on the Mac mini. At `20772f5b`: `make checkpatch` exit 0
(`checkpatch.pl: OK`, no warning), `make lint` exit 0, `make pylib-test` 83 tests OK (15
skipped). At `e183f6f2` (every change, the documents included): `make checkpatch` exit 0, `make
lint` exit 0, `scripts/check-retired-claims.sh` `RETIRED_CLAIMS_OK`. Not run: the batch
preflight's clang/ASan builds of the tools, which belong to the pull request.

### KASAN/lockdep

`MOOB_KASAN_KERNEL=6.12` (the cached 6.12.116 KASAN kernel, KASAN, UBSAN, lockdep, kmemleak),
2 vCPUs, `MOOB_ONLY="scopedquery renamewin sandboxquery pathlsm hidingmount permmatrix permgaps
fbchunk ixyield dcname" sh vm/kasan-local.sh`:

- A first launch at 16:05 failed at once, building the kernel. Another session's KASAN run
  (`MOOB_ONLY="multimode e5repro"`) was rebuilding the same cached kernel
  (`~/.cache/moobfs-kasan/linux-6.12.116`) at the same moment, and this run's concurrent `make`
  died with `objcopy: vmlinux.o: file format not recognized`. The other build finished at 16:07,
  with the configuration this run expects. Nothing of the layer ran; the log is kept as
  `~/e14/kasan1-concurrent-build.log`. The shared kernel cache has no lock. Two sessions that
  both find it stale race, which is a harness limitation.
- **The relaunch, 16:12 to 16:39, exit 0**:
  `MOOBFS_KASAN_ONLY_PASS: steps scopedquery renamewin sandboxquery pathlsm hidingmount
  permmatrix permgaps fbchunk ixyield dcname under KASAN, UBSAN and lockdep with no kernel
  diagnostics`. The console (`~/e14/kasan2-console.log`) has `SCOPEDQUERY_PASS`,
  `RENAMEWIN_PASS`, `SANDBOXQUERY_PASS`, `PATHLSM_PASS`, `HIDINGMOUNT_PASS`, 72
  `PERMMATRIX_PASS`, `FALLBACK_CHUNK_PASS`, `IXYIELD_PASS`, `DCNAME_PASS` and `KMEMLEAK_PASS`.
  The race under KASAN: ext4 `queries=7090 results=401 a=341 m=60 foreign=0`, btrfs
  `queries=4916 results=951 foreign=0`, XFS `queries=7432 results=473 foreign=0`, no
  `ESTALE`/`EAGAIN`, no error.

**Full KASAN suite** (`sh vm/kasan-local.sh`, the cached 6.12.116 KASAN kernel, KASAN, UBSAN,
lockdep and kmemleak, 2 vCPUs), on the same tree as the full `make vm-test` below. **18:11 to
20:16, exit 0** (logs `~/e14/kfull.log` and `~/e14/kfull-console.log`):

- `MOOBFS_KASAN_PASS: layer suite under KASAN, UBSAN and lockdep with no kernel diagnostics`,
  with `MOOBFS_LAYER_PASS` and `MOOBFS_ACCEPTANCE_PASS`;
- 348 `_PASS` markers in the console, among them `SCOPEDQUERY_PASS`, `MOOBFS_PYLIB_PASS`,
  `MOOBFS_FORMS_PASS` and `KMEMLEAK_PASS` (no unreferenced object from the layer, 0 other
  reports);
- three skips, all for the memory controller the KASAN kernel is built without:
  `MEMCG_SKIPPED`, `LIMITS_MEMCG_SKIPPED` and `DIAG_MEMCG_SKIPPED`, as in journal 0345;
- the race: ext4 `queries=6988 results=364 foreign=0`, btrfs `queries=8061 results=726
  foreign=0`, XFS `queries=7130 results=522 foreign=0`, no `ESTALE`, `EAGAIN` or error.

7.0 and 7.3.4 KASAN legs were not run.

### Full `make vm-test`

`MOOB_VM_KVM=1 make vm-test` on the tree with every change of this journal:

- 16:22 to 16:25, failed `q2-invalid-ext4`:
  `FAIL line 267: ioctl(fd, MOOB_IOC_QUERY2, &q2) == -1 && errno == EINVAL`. The existing
  `tests/query.c q2invalid` pinned "`flags = 1` is `EINVAL`", which spec §4.7 changes for bit 0
  on purpose (compatibility rule 1, a reserved bit given a meaning). The test now refuses bit 1,
  and bit 0 together with bit 31 (commit "tests: q2invalid refuses unknown request flags"). No
  other test or tool sets the request's `flags`. The syzkaller description keeps it at zero
  (next step).
- 16:26 to 17:28, killed by the harness's 3600 s timeout (`qemu-system-x86_64: terminating on
  signal 15 ... (timeout)`) during the step `release` on btrfs, after `RELEASE_PASS` on ext4. No
  check had failed. The host was shared with several other sessions' VMs at the time (load
  average 4 to 9), and journal 0345's full run took 23 minutes. Treated as resource pressure,
  not a finding, and run again when the host was quieter, as the coordinator asked.
- **17:29 to 18:10, exit 0** (log `~/e14/full.log`): 356 `_PASS` markers, among them
  `MOOBFS_LAYER_PASS`, `MOOBFS_ACCEPTANCE_PASS` and `SCOPEDQUERY_PASS` (race: ext4
  `queries=306044 estale=0 eagain=0 results=12857 a=8708 m=4149 foreign=0 errors=0`, btrfs
  `results=12275 foreign=0`, XFS `results=13484 foreign=0`). One skip, `PYLIB_SKIPPED` (no
  python3 in that guest, by design). No `MOOBFS_VM_FAIL`.

## Limitations

- **Not reviewed.** ADR-0042 item 3.4 requires an AI-assisted review of the feature before its
  pull request. The coordinator arranges it. This journal is not that review.
- The `rename_end_delay_us` window was widened to 20 ms. The race is probabilistic, though n2
  shows that it reaches the unsafe window often.
- The equivalence oracle is the unflagged kernel answer, on a fixed tree (above).
- "Unknown names kept" has no negative round.
- Cost (ADR-0054 test 8) was not measured. A scoped answer now resolves every candidate below
  the scope, and how its cost compares with the homogeneous and fallback answers of journal
  0319 is still open.
- Only x86-64 and the harness's Debian 6.12 guest kernel, plus the KASAN kernel named above;
  7.0 and 7.3/7.4 were not built or run in this session.
- AppArmor and TOMOYO were not tested (as in ADR-0053).
- The library, the CLI (`moobfs query`) and the MCP adapter have no scoped mode.
- The syzkaller description (`vm/syzkaller/moobfs.txt`) issues `QUERY2` on domain descriptors
  with `flags` zero only, so fuzzing does not reach the scoped path yet.
- Public surfaces: `docs/security-roadmap.md` has a dated note. `docs/status.md`,
  `docs/status.pt-BR.md`, the README and the site still say that ADR-0054 is not implemented
  *in v0.7.0-experimental*, which stays true. They are left for the integration of the branch,
  since another session edits the status pages in parallel (journal 0353). The ROADMAP edit is
  limited to the E14 row.

## Open questions for the maintainer

1. **Search-only directory between `D` and `S`, in fallback** (precision 4): keep section 4's
   reading (`MAY_READ` from `S` down, as implemented), or also require `MAY_READ` on the
   directories between `D` and `S` per result, which would match section 3's "exactly"?
2. **`EFAULT` before `ENOTTY` on `S`** for an unreadable request (precision 1): acceptable?

## Next step

The AI-assisted review of the branch (ADR-0042 3.4), then the pull request. Then: a scoped
variant in the syzkaller description, the cost measurement of ADR-0054 test 8, a test shape
that yields an unknown name in a scoped query (for the missing negative round), and the 7.x
KASAN legs. A user-space scoped mode (library, CLI, MCP) is a separate item.
