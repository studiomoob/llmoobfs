# 0387 — Replacing a memory keeps a narrower mode, owner and ACL: `publish(..., replace=True)`, Python library 0.1.1

**Disclosed on 2026-12-28** with the repository's security advisory
[GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj)
(medium, no CVE). Until then this journal stayed on a branch of the advisory's private fork.

Started: 2026-12-28, 12:02 Brasília time. Ended: 2026-12-28, 12:14 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **fixed, tested on Linux without the module and on a
mounted layer in a VM, pushed only to the advisory's private fork, not released**. Branch `sec/ghsa-2vqw`, from `origin/main` at `c8cfa38a`. Written by
Claude Code (an AI assistant, a subagent of the maintainer's coordinating session); no human
reviewed the change yet. Estimated effort: S (hours). Recorded: calendar time of about 12
minutes in one session, which is also the labor time of the agent. The test on a mounted layer
(below) was added in a second session the same day, from 12:19 to 13:25 Brasília time, about 66
minutes of calendar time, most of it waiting on the VM runs (about 11 to 18 minutes each).

## Defect

Found on 2026-12-28 by the project's own memory-frameworks smoke test (journal 0386, held back
with this one until the advisory): a scenario made an item private and then updated it, and the update made the item
readable again by the users the scenario's permission policy excluded.

Cause: `moobfs.publish.publish(..., replace=True)` wrote every replacement with
`file_mode_for(<domain directory mode>)` (or the caller's `mode`) and the domain's owner and
group (`_identity`), whatever the file it replaced had. A file narrowed after it was written
(`chmod 0600` in a `0755` space, another owner or group, an access ACL that excludes someone)
was therefore widened again by the next replacement. Callers: `moobfs.langgraph.MoobStore.put`
(every update of an existing item) and the MCP `write` tool with `replace`. The kernel module is
not affected: it enforces the mode the file has. CWE-732.

## Fix

`publish` with `replace=True` first looks at the name it will replace, through one `O_PATH |
O_NOFOLLOW` descriptor opened relative to `dir_fd` when given (`_existing`). When that is a
regular file, the temporary file gets, before the rename (`_keep`):

1. the old file's access ACL (`system.posix_acl_access`), or no access ACL when the old file had
   none, which also removes an ACL the temporary file inherited from the directory's default
   ACL;
2. the mode computed as before (including the read for every class that a publisher who does
   not own the domain adds) intersected with the old file's permission bits (`S_IMODE & 0777`:
   setuid, setgid and sticky never carried);
3. the old file's owner and group (`fchown`), and `PermissionError` with the old file left as
   it was when this process may not set them.

The order is required. Setting an ACL or a mode needs the file's owner, which this process stops
being after `fchown` to someone else, so `fchown` is last (root may do all three). The ACL goes
before `chmod` because `chmod` rewrites the ACL's owner, mask (or owning group) and other entries
from the mode (`__posix_acl_chmod()` in `fs/posix_acl.c`). Each of those then holds the
intersected bits, which are no more than the old file's mode bits, and those already were the
old file's owner, mask and other entries; named entries and the owning group stay under the
mask. No class or named entry gets more than it had. Python's `shutil.copystat` uses the same
order (extended attributes, then `chmod`).

Races: after the temporary file is `fsync`ed the old file is looked at again; if its inode,
mode, owner, group, ctime or ACL changed (any change of mode, owner or ACL moves ctime), the new
state is applied and checked again, up to three times, then `EAGAIN`. A change between that last
look and `rename` is not seen; no rename-based tool closes that window (sed `-i`, rsync and
editors have the same one).

A symbolic link, a missing name or anything else that is not a regular file keeps the earlier
behavior: the link is replaced, not followed, and has no mode of its own to keep.

The ACL is read through `/proc/self/fd/<O_PATH descriptor>` because `fgetxattr` on an `O_PATH`
descriptor returned `EBADF` on the test host (Linux 6.12.111); without `/proc` the call fails
rather than guess.

## Decisions

- **An explicit `mode` does not widen either.** `publish(..., mode=0o644, replace=True)` over a
  `0600` file gives `0600`. A caller's `mode` is usually a constant for every write, not a
  statement about this file, and an adapter passing one would bring the defect back. The new
  keyword `widen=True` opts out and restores the 0.1.0 behavior (computed or explicit mode, the
  domain's identity, no ACL copied). Nothing in the repository passes it. Confirmed by the
  maintainer on 2026-12-28, with the name `widen` and the opt-out kept.
- **Refuse rather than change the owner.** When the old file belongs to someone else and this
  process may not give the new file that owner (or group), `publish` raises `PermissionError`.
  The alternative, GNU sed's, keeps the group only and lets the file change owner; a new owner
  can read the file and change its mode, which is wider. Consequence: in a shared domain, a
  member (not root) can no longer replace another member's file; the MCP server reports
  `permission denied`. Deleting and writing it again still works where the directory allows it. Confirmed by the
  maintainer on 2026-12-28.
- **The homogeneity rule is not bent.** A file kept narrower than its domain stays out of
  `QUERY2` answers, as it already was before the replacement; making it homogeneous again would
  be the widening this fixes.
- ADR-0023 item 5 gains a dated note pointing here rather than a new ADR; no format, UAPI or
  kernel change.
- Version: the library goes to `0.1.1` (`python/pyproject.toml`, `moobfs.__version__`). The
  `python3-moobfs` Debian package takes its version from `pyproject.toml`, so the next build of
  it carries `0.1.1`. PyPI still has `0.1.0`; `docs/status.md`, `docs/status.pt-BR.md`,
  `docs/security-operations.md` and `docs/public-surfaces.md` keep saying `0.1.0` until `0.1.1`
  is published, which is the true state.

Changed: `python/src/moobfs/publish.py`, the MCP `write` tool's descriptions
(`python/src/moobfs/mcp.py`), `python/README.md` (publishing), `docs/client-contract.md` §6
(the convention for any client that replaces a file by rename),
`docs/decisions/0023-python-client-library.md` (dated note), `CHANGELOG.md` (neutral wording),
`docs/references.md` §118 (GNU sed `-i`, `shutil.copystat`, rsync, Vim `'backupcopy'`,
`fs/posix_acl.c`, `proc.rst`).

## Tests

New `python/tests/test_replace.py` (13 cases: mode narrowed by `chmod`; intersection with a
changed domain mode and no setuid carried; explicit mode; `widen=True`; a new file unchanged;
secondary group kept; a symbolic link replaced, not followed; a `chmod` during the write seen;
access ACL kept; ACL mask cleared by a narrower mode with the named entry kept; an ACL inherited
from a default ACL not brought back; owner kept (root); another user refused with the old file,
its mode and content untouched and no temporary file left (root)). ACLs are set by writing the
`system.posix_acl_access` xattr directly, no `setfacl` needed. One case each through the callers:
`test_langgraph.py` `test_put_keeps_a_narrower_mode` (`MoobStore.put`) and `test_mcp.py`
`test_replace_keeps_a_narrower_mode` (the `write` tool).

All on the Linux test host (Debian 13, kernel 6.12.111, ext4 with ACLs, Python 3.13.5), in a
plain directory, without the module, in a venv with `langgraph` 1.3.6 and `mcp` 2.4.1 installed
from PyPI for the run (unpinned, test only); as the unprivileged user and with `sudo`, the
whole library suite (`python -m unittest discover -s python/tests -v`, 153 tests):

| Tree | User | Root |
|---|---|---|
| `origin/main`'s `publish.py`, new tests (negative round) | FAILED (failures=9, errors=2, skipped=4) | FAILED (failures=10, errors=2, skipped=3) |
| fixed | OK (skipped=4) | OK (skipped=3) |

In the negative round every new case fails except the three that check unchanged behavior (new
file, symbolic link) and, as the user, the two root-only ones (skipped); as root, the
secondary-group case is skipped (root has no secondary group under `sudo`). The errors are
`test_widen_opt_in` (no such keyword before) and `test_acl_mask_follows_the_narrower_mode` (no
ACL at all on the replacement). The remaining skips are the root-only cases as the user, the
`0300`-directory case as root and the installed-package check.

`make pylib-test` (the library installed with pip in a fresh venv, as the `pypi.yml` workflow
does) on the test host: `Ran 153 tests`, `OK (skipped=20)`; the extra skips are the `langgraph`
and `mcp` tests, whose packages that venv does not have, as in CI.

Here: `make lint` passed, `sh scripts/check-retired-claims.sh` printed `RETIRED_CLAIMS_OK`,
`git diff --check origin/main HEAD` reported nothing.

### On a mounted layer (added 2026-12-28, second session)

New `python/tests/replace_mounted.py`, run by the suite's `pylib` step (`vm/suite.sh`) after
`kernel_equal.py` and `forms_equal.py`, on the same `moobfs_layer` mount over ext4 with
`domain_depth=1`. As root, through the mount, in a domain `replace` (root, `0755`):

- (a) a file narrowed to `0600` and given to uid 2001, group 2100, then replaced with
  `publish(..., replace=True)`;
- (b) a file given an access ACL with `user:2002:---` (mode `0644`), then replaced;
- (c) a `MoobStore` item in the domain `lg` made private (`chmod 0600`) and then updated with
  `put()`;

each next to an unnarrowed control replaced the same way. After the replacement it checks,
through the layer: the new content; the mode, owner, group and ACL equal to the narrowed file's
before; as uid 2002, the narrowed file does not open and `QUERY2` (`backend="kernel"`) does not
return it, while the control opens and is returned; for (a), uid 2001 still reads it. Every
case runs and each failed case prints its own `MOOBFS_REPLACE_FAIL` line.

The `MoobStore` case needs `langgraph`, which the KASAN guest's interpreter (the host's
`python3`) does not have: `MOOB_PYTHON` names another interpreter for this script, and
`vm/kasan-local.sh` passes it into the guest; without one, (c) is reported as not run and (a)
and (b) still decide the step. `make vm-test` still skips `pylib` (no `python3` in its guest).

Run on the test host (Debian 13, host kernel 6.12.111) under the KASAN harness, whose guest runs
the pinned Linux 6.12.116 with KASAN, UBSAN and lockdep and boots the host's root (Python 3.13.5,
`langgraph` 1.3.6 in a venv for the run, unpinned, test only), one VM at a time:

    flock ~/hostvm.lock taskset -c 0-3 env PATH=$HOME/.cache/moobfs-kasan/venv/bin:$PATH \
        MOOB_ONLY=pylib MOOB_PYTHON=<venv>/bin/python sh vm/kasan-local.sh

| Tree | Result |
|---|---|
| this branch | `MOOBFS_REPLACE_PASS` (all three cases), `MOOBFS_KASAN_ONLY_PASS`, no kernel diagnostics; `kernel_equal.py` and `forms_equal.py` pass as before |
| this branch with `origin/main`'s `publish.py` (negative round) | `MOOBFS_VM_FAIL: pylib (python/tests/replace_mounted.py)`, one line per case: (a) `('0o666', 0, 0, None)`, want `('0o600', 2001, 2100, None)`; (b) `('0o666', 0, 0, None)`, want `0o644` with the ACL's five entries; (c) `('0o666', 0, 0, None)`, want `('0o600', 0, 0, None)` |

So the replacement widened each narrowed file to the domain's computed `0666` and root's
identity before the fix, and keeps it after. The negative round stops each case at that first
difference, so the open and `QUERY2` checks were seen to pass on the fixed tree only; on the
unfixed one the file is `0666` and homogeneous, which uid 2002 may open. A first version of the
script stopped at the first failed case; its negative round showed only (a), and the script was
changed to run every case before both rounds were run again (the table above is the second
pair; the first fixed round passed as well).

The step changes only Python test code and the harness's environment, not the module, so the
full KASAN suite and `make vm-test` were not run for it (the KASAN run above is the harness in
which `pylib` runs, with one step).

## Limitations

- On a mounted layer only over ext4, as root replacing, under the KASAN harness; not on btrfs
  or XFS lowers, and not with a non-root publisher in a shared domain (covered without the
  module by `test_replace.py`).
- The window between the last look at the old file and `rename` remains (see Races).
- Without `/proc` mounted, `publish(..., replace=True)` over an existing file fails.
- Only the access ACL is carried; other extended attributes of the old file are not (the
  replacement's typed attributes are the ones given, as before), and neither are file
  capabilities or security labels.

## Next steps

- Maintainer: review (the two decisions above were confirmed on 2026-12-28); then the coordinated disclosure: publish the advisory, merge, tag
  `py-v0.1.1`, update the PyPI surfaces (`docs/status.md` and `status.pt-BR.md`,
  `docs/security-operations.md`, `docs/public-surfaces.md`) and complete the `CHANGELOG.md`
  entry with the advisory link; a dated note here with the advisory's identifier.

## Disclosure (2026-12-28, added the same day)

The maintainer chose to disclose the same day (no outside reporter to agree a date with): the
fix merges to `main`, the advisory GHSA-2vqw-7crr-7mqj is published without a CVE, as the
earlier advisories were (SECURITY.md), and the tag `py-v0.1.1` publishes the library to PyPI
through Trusted Publishing. The pages that name the library's version are updated once 0.1.1 is
on PyPI, in a separate pull request.

## Published (2026-12-28, added after the merge)

Pull request 280 merged at `eaf702b1` with every check passing; the optional Tumbleweed job had
failed once on `PT_READAHEAD`, the known flaky test of issue #262, which this change does not
touch, and passed on a rerun. The advisory was published at 18:42 UTC with severity medium,
affected `moobfs <= 0.1.0`, patched `0.1.1`. The annotated tag `py-v0.1.1` on `eaf702b1` ran
`pypi.yml` (run 52360814734): both jobs passed and PyPI lists `moobfs-0.1.1-py3-none-any.whl`
(sha256 `167b68c8…8ea03`) and `moobfs-0.1.1.tar.gz` (sha256 `1061ec26…43646`). In a clean
`python:3.12-slim` container on the test host, `pip download moobfs==0.1.1` gave a wheel with the
same hash, and the installed library reports `0.1.1` and has the `widen` parameter. The status
pages (both languages) and `docs/security-operations.md` gained dated notes; the earlier notes on
0.1.0 stay as they were.
