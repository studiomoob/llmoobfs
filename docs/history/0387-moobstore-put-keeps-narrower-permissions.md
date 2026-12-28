# 0387 — Replacing a memory keeps a narrower mode, owner and ACL: `publish(..., replace=True)`, Python library 0.1.1

**Embargoed** until the repository's security advisory for this defect is published; this
journal stays on the branch `sec/ghsa-2vqw` until then and is not to be pushed or quoted before
disclosure. When the advisory is published, a dated note here records its identifier and link.

Started: 2026-12-28, 12:02 Brasília time. Ended: 2026-12-28, 12:14 Brasília time (read from
`TZ=America/Sao_Paulo date`). Status: **fixed locally, tested on Linux without the module, not
pushed, not released**. Branch `sec/ghsa-2vqw`, from `origin/main` at `c8cfa38a`. Written by
Claude Code (an AI assistant, a subagent of the maintainer's coordinating session); no human
reviewed the change yet. Estimated effort: S (hours). Recorded: calendar time of about 12
minutes in one session, which is also the labor time of the agent.

## Defect

Found on 2026-12-28 by the project's own memory-frameworks smoke test (journal 0386, embargoed
as well): a scenario made an item private and then updated it, and the update made the item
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

## Limitations

- Not exercised on a mounted MoobFS layer: no VM step was run. The change uses only `open`
  with `O_PATH`, `getxattr`, `setxattr`, `removexattr`, `fchmod` and `fchown`, which the layer
  is expected to pass to the lower file (not verified here), but a `kernel_equal.py`-style case with `replace=True` and an ACL
  on a mounted layer is still to be run in the VM harness.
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
- A VM case on a mounted layer as above.
