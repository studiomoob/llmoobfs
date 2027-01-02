# moobfs — Python client library

<!-- mcp-name: io.github.studiomoob/moobfs -->

A client library for [MoobFS](https://github.com/studiomoob/llmoobfs), a Linux kernel
filesystem that stacks on a directory and indexes typed extended attributes, so that a program
can ask "which files in this directory have `kind == note`, newest first" without reading every
file. The library writes those attributes, publishes files the way the index expects, and runs
the queries.

**Status: experimental, not for production.** Version 0.x: the API may change between minor
versions. The kernel module is a technical preview, tested in virtual machines, with no
independent human review of the kernel code yet, only automated tools and AI-assisted reviews
([status](https://github.com/studiomoob/llmoobfs/blob/main/docs/status.md)). Do not rely on
either for data you cannot rebuild.

- **Linux only** for anything that touches files; the encoding and matching code runs anywhere.
- **Works without the kernel module.** On a directory that is not on a mounted MoobFS layer,
  every query is answered by walking the directory with the kernel's own matching rules, so the
  answers are the same; it is slower (one `open`, `fstat`, `listxattr` and a `getxattr` per typed
  attribute of every file, for every query). The indexed queries need the module, installed from
  the project's [apt repository](https://github.com/studiomoob/llmoobfs/blob/main/docs/apt-repository.md)
  or built from source, and a mounted layer.
- **Module versions.** The library keeps its own version numbers (ADR-0059). This release was
  tested with the modules `0.7.0` (`v0.7.0-experimental`) and `0.8.0`
  (`v0.8.0-experimental`); on an older module it detects what the kernel lacks and falls back (to the walk without `QUERY2`, to reading the file without
  `QUERY3`), which is not tested on every release.
- Python 3.9 or later, standard library only. Extras: `moobfs[langgraph]` (LangGraph store) and
  `moobfs[mcp]` (MCP server over stdio).
- Licence LGPL-2.1-or-later; the rest of the MoobFS repository is GPL-2.0-only.

```sh
pip install moobfs                         # from PyPI (https://pypi.org/project/moobfs/)
pip install ./python                       # from a clone of the repository
```

```python
from datetime import datetime, timezone
from moobfs import Domain, Order, Term, publish

d = "/srv/memory/alice"                    # a directory you own
publish(d, "note-1.json", b"{}", {"kind": "note", "t": datetime.now(timezone.utc)})
for m in Domain(d).query(Term("kind", "==", "note"), order=Order("t", "time", True)):
    print(m.path)                          # QUERY2 on a mounted layer, the walk otherwise
```

Design and tests: roadmap item C5,
[ADR-0023](https://github.com/studiomoob/llmoobfs/blob/main/docs/decisions/0023-python-client-library.md);
the journals and ADRs named below are in the repository's `docs/`.

## What it does

- **Typed attributes**: `set_attr`, `get_attrs`, `Value`, with the validation of the layer, so
  what this library writes is what `QUERY2` indexes.
- **Publishing**: `publish(directory, name, data, attrs)` follows the write sequence of the
  [client contract](https://github.com/studiomoob/llmoobfs/blob/main/docs/client-contract.md) section 6 and the homogeneity rule, and refuses
  an existing name unless `replace=True`. A replacement never makes the file more accessible
  than the one it replaces (since 0.1.1): it keeps that file's owner, group and access ACL, and
  its mode is the computed one (or `mode`) limited to the old file's permission bits;
  `PermissionError` when the process cannot keep that owner and group. `widen=True` gives the
  replacement the computed mode and the domain's identity instead.
- **Queries**: `Domain(path).query(Term("kind", "==", "note"), order=Order("t", "time", True))`
  asks the kernel (`QUERY2`, every page followed) when the directory is on a mounted layer, and
  otherwise walks the directory with the kernel's matching and homogeneity rules. Both give the
  same answers (`python/tests/kernel_equal.py`). `Domain.batch` sends up to eight requests.
  `QueryRefused` means a resource limit; `on_refusal="scan"` answers it from the walk instead.
  `query(..., values=["title", "t"])` also returns up to four attributes' values with each
  answer (a `Valued`: `path`, `ino`, `values` as a dict, `None` when absent), from `QUERY3`.
  Those values are the index's; the walk, a module without `QUERY3` and a value the kernel is
  not sure of read the file with `getxattr` instead.
- **Forms the kernel does not have** (roadmap E11 step 2, journal 0341): `Domain.find` takes
  `In(name, values)` ("any of these values", up to 64), `Or(conjunction, ...)` (each a term or a
  list of terms), more than four ANDed terms and `Not(term)`, and returns a `Page` (`results`,
  `cursor`). Every result is one the kernel returned; the library only drops, deduplicates and
  orders (below).
- **Scoped queries** (roadmap E14, ADR-0054, spec-query-v2 §4.7): `Scope(directory)` queries
  only below a directory of a domain, with paths relative to it, for a client that holds only
  that directory (below).
- **Which of these candidates may the caller read** (roadmap E19 step 1, ADR-0067, since the
  next release): `Domain(path).readable(names)` answers one `bool` per name, with `open()`'s
  semantics for the calling process, for a hybrid store whose vector search returns candidates
  the kernel never judged (below). No module needed.
- **Detection**: `layer_mounted(path)`, `get_info(mount_root)`, `usable_info(info)`,
  `scope_supported(info)`.
- **LangGraph**: `moobfs.langgraph.MoobStore`, a `BaseStore` on the same files as the G1
  adapter, with filters pushed into `QUERY2` where they can be and checked again after the read.
  Optional: `pip install "./python[langgraph]"`. G1's mounted gate passed on it (journal 0207).
- **MCP**: `python -m moobfs.mcp --root /srv/memory` serves the tools `info`, `query`, `read`,
  `write` and `delete` to an agent over stdio (ADR-0024). It runs as the agent's own user and
  refuses root, setuid and capabilities, offers no network transport, and keeps every path inside the root,
  opening it one component at a time without following links;
  `--read-only` leaves out `write` and `delete`. Optional: `pip install "./python[mcp]"`. An
  agent host starts it like any stdio MCP server, under the agent's uid. A directory it makes
  in a domain the agent does not own (a shared `2770` domain) is group- and world-searchable
  and readable, since the index leaves out files under a directory that is not (homogeneity,
  journal 0344); the root itself need only be searchable. `--scope alice/notes` confines every
  tool to that directory (below).

- **File managers** (ADR-0058, accepted; journal 0357): `moobfs.desktop`, without any toolkit,
  is what the integrations under `integrations/` call: `file_info(path)` (typed and plain
  `user.*` attributes, freedesktop tags, comment and rating; never raises), `locate(path)` (the
  mount, `domain_depth` and domain directory), editing, and `find(directory, "kind = note and
  score >= 3")` through the domain's query, or a walk of the folder when the domain cannot be
  asked. Off a layer it still shows the plain attributes; search needs a layer.

```sh
python3 -m venv venv && venv/bin/pip install ./python       # from the repository root
make pylib-test                                             # the same, in build/, plus the tests
```

Without the module the walk costs one `open`, one `fstat`, one `listxattr` and a `getxattr` per
typed attribute of every file in the domain, for every query; `QUERY2` is the fast path. Below
the domain it never resolves a path and never follows a symbolic link: every entry is opened
relative to its directory's descriptor with `O_NOFOLLOW` and read through it, so a member of a
shared domain who swaps a name for a link during the walk cannot make it report a file outside
the domain (journal 0231). Full-text
and vector search stay in the client (contract section 8).

## Query forms: `Domain.find`

```python
from moobfs import Domain, In, Not, Or, Order, Term

d = Domain("/srv/memory/alice")
newest = Order("updated_at", "time", descending=True)
page = d.find(In("kind", ["rule", "decision", "fact"]), Term("project", "==", "p1"),
              order=newest, limit=20)
for m in page.results:                 # Match(path, ino), newest first
    ...
more = d.find(In("kind", ["rule", "decision", "fact"]), Term("project", "==", "p1"),
              order=newest, limit=20, cursor=page.cursor)    # cursor None: nothing follows
d.find(Or([Term("kind", "==", "task"), Term("state", "==", "open")],
          Term("pinned", "==", True)))                        # (task and open) or pinned
d.find(Term("a", "==", 1), Term("b", "==", 2), Term("c", ">", 0), Term("d", "exists"),
       Term("e", "<", 9), Not(Term("archived", "==", True)))  # six conditions
```

- The expression becomes an OR of conjunctions: an `In` is one conjunction per value (two `In`s
  in one conjunction, their product), at most 64. Without an order, conjunctions go eight to a
  `QUERY2_BATCH` call and the union holds each inode once, in inode order; `limit` needs an order.
- A conjunction sends at most four terms to the kernel: equalities first, then prefixes, ranges,
  `exists`, and terms with `missing_ok` last, in the caller's order within a class. The rest, and
  every `Not`, are checked on each result with the index's values exactly as `QUERY3` returns
  them, which is what the kernel compares a term it is sent against (an absent value flagged
  `MOOB_RES_VALUES_INCOMPLETE` is absent here too). A fifth attribute and beyond, and every
  attribute on a module without `QUERY3`, is read from the file through a descriptor whose inode
  is the kernel's; a path that now names another file is a changed file and is left out. A result
  the kernel gave no path for (no name known, or longer than 256 bytes) whose check needs such a
  value raises `forms.PathUnknown`, a `QueryRefused`, so `on_refusal="scan"` answers from the
  walk. A conjunction of `Not`s alone needs an order: `Not` filters results, it is not a query
  (the index cannot list what lacks a value). `In` takes a list: `In("kind", "rule")` is a
  `TypeError`.
- `values=` works as in `query()`: the index's values, read from the file when absent and
  flagged incomplete; a value that cannot be read (no path) is `None` and the result's
  `incomplete` is `True`.
- With an order: one ordered `QUERY3` stream per conjunction, merged by (value, inode), the
  kernel's own order, so a file reached by two conjunctions comes out once. "First N by
  `updated_at` where `kind` is one of a, b, c" is exact.
- The cursor is a string. It holds the last answer's (value, inode) and, per conjunction, the
  kernel cursor of the page that holds its next answer. Resuming drops what is not after the last
  answer, so it continues as the kernel's own keyset cursor does: files changed between pages may
  appear twice or not at all, the others exactly once. The cursor is `None` exactly when nothing
  follows, so no page after the first is empty. A kernel cursor refused (`ESTALE`: a remount, a
  domain gone to per-result checks) restarts that conjunction from its start, reading pages of
  4 096 until past the last answer, with the same answer at a higher cost. A cursor needs an
  order; a cursor of another expression, or a damaged one, raises `ValueError`. It is not
  secret and carries no authority: the kernel checks the caller on every call.
- On a module without `QUERY3` the order's value is read from the file, not the index: a file
  changed behind the layer since the domain's build can then come out of order, and files
  between its old and new positions can be missed or repeated across pages.
- The cost: one `QUERY3` call per conjunction for each page, so many values with a small `limit`
  cost many calls; a kernel `IN` on one term would make it one call (to be measured, E11 step 3).
- The scan backend gives the same answers from the walk.

## Scoped queries: `Scope`

A client given one directory of a domain, for example an agent given `notes/` and nothing else,
queries it with `Scope` (roadmap E14, journal 0361). The kernel answers with the results the same
query would give on the domain directory that lie below the scope and that it reaches by name
from the scope without crossing a mount or a symbolic link (spec-query-v2 §4.7).

```python
from moobfs import Order, Scope, Term

with Scope("/srv/memory/alice/notes") as notes:     # or Scope(fd), a descriptor you opened
    for m in notes.query(Term("kind", "==", "decision")):
        ...                                          # m.path is relative to notes/
    page = notes.find(Term("kind", "exists"), order=Order("t", "time", True), limit=20)
```

- **Paths are relative to the scope**, as the kernel re-roots them; a result the kernel cannot
  name below the scope is left out, so `path` is never `None` here. `query`, `batch`, `find` and
  `values=` work as on a `Domain`.
- **Permissions.** Read and search on the scope and on every directory between the domain
  directory and the scope, and search on the domain directory (`PermissionError` otherwise). The
  client need not be able to list the domain.
- **The descriptor names the scope.** A path is opened once, when the `Scope` is made (a symbolic
  link in it is followed then, as by any `open`); after that, a rename of the directory or of a
  parent, or a link or another directory put in place of its old name, does not move it. A
  directory cannot be renamed into another domain (`EXDEV`), so the scope stays in its domain. A
  scope removed raises `ScopeRemoved` (a `FileNotFoundError`, `ENOENT`). Close it with `close()`
  or a `with` block. A `Scope` may be shared between threads: `close()` waits for a query that
  is using the descriptor, and a query after it raises `ValueError`.
- **Never wider than asked.** A `Scope` uses the kernel only. When the module cannot serve the
  scoped query it raises `ScopeUnsupported`: a module older than E14, a directory that is not
  the domain directory or below it (`ENOTTY`, `ENODEV`), domains or the index off
  (`EOPNOTSUPP`). It never answers from the domain directory or from a walk instead. A client
  that confines an agent to a directory and fell back to the whole domain would hand the agent
  every answer of the domain: a widening of the scope, which is a privilege bug in that client.
  So `ScopeUnsupported` is an `OSError` and deliberately not a `KernelUnavailable`: the
  `Domain` idiom of catching `KernelUnavailable` to fall back does not catch it.
- **Detection.** `GET_INFO` sets `MOOB_FLAG_QUERY_SCOPED` (`scope_supported(info)`). `GET_INFO`
  is answered only on the mount root, which a confined client may not open: `Scope(dir,
  info=get_info(root))` uses what the caller read; without it the `Scope` reads `GET_INFO` from
  the layer's root when it can, and otherwise sends one scoped probe query (which may build the
  domain's index, as any first query does). An older module refuses that probe with `EINVAL`
  on the domain directory and `ENOTTY` below it; both raise `ScopeUnsupported`. `check()` runs
  the detection; `detected` says which way it went.
- **Cursors.** The kernel binds a cursor to the scope and the flag: one presented on another
  scope, or without the flag, is `ESTALE`. `find`'s cursor is bound to the scope too, by its
  inode number: one made on another directory raises `ValueError`. After a remount the kernel's
  cursor is `ESTALE` and `find` starts that stream again, as on a domain. Pages follow the same
  keyset rules as on a domain.
- **Values read by the library** (a value `QUERY3` did not give) come from the file reached
  below the scope as the kernel's proof reaches it: `openat2(2)` with `RESOLVE_BENEATH`,
  `RESOLVE_NO_XDEV` and `RESOLVE_NO_SYMLINKS` where the kernel has it, else one component at a
  time with `O_NOFOLLOW` and the device checked at each step (which does not see a bind mount
  of the same filesystem); and only when the file's device and inode are the result's. A name
  that now holds another file gives an absent value.
- **Errors**, as spec-query-v2 §4.7 lists them: `ENOTTY`, `ENODEV` and `EOPNOTSUPP` raise
  `ScopeUnsupported`, `ENOENT` `ScopeRemoved`, `EACCES` `PermissionError`, `ESTALE` an
  `OSError`; `ENOMEM` and the other resource limits `QueryRefused`, never answered by the walk.
  An error of the lower that the kernel reports while checking a result (an `EIO` on a scoped
  query in a homogeneous domain, ADR-0065, since the module after 0.8.0) is an `OSError` with
  that errno.
  `EAGAIN` (directories renamed between the call's chunks, more likely for a scoped call) is
  sent again, fresh, up to four times, then is a `QueryRefused`. The library flags every
  request of a batch, so the `EINVAL` of a mixed batch cannot come from it.

### The MCP server confined to a scope

```sh
python -m moobfs.mcp --root /srv/memory --scope alice/notes [--read-only]
```

The operator chooses the scope when starting the server; the model cannot change it. With
`--scope`, the tools take no `domain` argument and every path, given or returned, is relative
to the scope; no tool names a directory above it, and `info` lists nothing beside it. The
scope is opened once, at start, one component at a time relative to `--root` and never through
a symbolic link (a scope that is a link, or goes through one, is refused); the server then holds
that directory's descriptor, so a rename after start does not move it, and a scope removed makes
every tool fail with "the scope directory was removed". The server refuses to start when the
module does not serve scoped queries, rather than serve the whole domain. `read`, `write` and
`delete` walk from the scope as they walk from a domain; a directory `write` makes takes the
mode of the domain the scope was found in (the descriptor of that walk, not a later lookup of
its name), as without a scope. Every error reaches the model as a tool error with the errno's
name, never as a raw exception.
Like the rest of the server, this confines the tools, not the agent's user: a process of the
same uid can still open what the kernel lets that uid open. To confine the agent itself, run it
(and the server) under a path-based policy such as Landlock that grants only the scope; the
scoped query is what lets such a confined process query at all (ADR-0054 section 2).

## Which candidates may the caller read: `Domain.readable`

A hybrid store keeps vectors in a database (Qdrant, Chroma, pgvector) and the permission in
the files; its search returns candidates by similarity, with no notion of the caller's
permission. `readable()` keeps the ones the caller may read, in one call (roadmap E19 step 1,
[ADR-0067](https://github.com/studiomoob/llmoobfs/blob/main/docs/decisions/0067-batch-check-of-candidates.md),
journal 0413):

```python
from moobfs import Domain, Term

space = Domain("/srv/memory/team")
names = ["m0007.json", "m0002.json", "../alice/m0001.json"]     # from the vector search
space.readable(names)                                  # [True, False, False]
space.readable(names, [Term("kind", "==", "fact")])    # readable and kind == fact
```

- **One bit per candidate**, in order: `True` when the caller could open the file for reading
  now. `False` covers an absent name, a file the caller may not read, one below a directory it
  may not search, anything but a regular file, a symbolic link or a mount crossing on the way,
  and a name that is absolute, has an empty, `.` or `..` component or is longer than 255 bytes.
  It never separates "exists but denied" from "absent", so it tells the caller less than
  `open()`'s error codes would.
- **`open()`'s semantics** (the maintainer's decision on ADR-0067): search on each directory
  from this one down and read on the file, as the caller's own `open()`; unlike `query()`, no
  read (listing) on the directories between. The identity is the calling process's (its
  effective ids and groups).
- `method="open"` (the default) opens each candidate with `openat2()` and `RESOLVE_BENEATH |
  RESOLVE_NO_XDEV | RESOLVE_NO_SYMLINKS`, `O_RDONLY | O_NONBLOCK | O_NOCTTY`, checks that it
  is a regular file and closes it, so the LSMs decide as at the caller's open, path-based ones
  (Landlock, AppArmor) included. Where `openat2()` is not offered (a kernel before 5.6, a seccomp
  filter) it walks one component at a time without following links and compares each device
  with this directory's: that sees another filesystem mounted on the way but not a bind mount of
  the same one, and it also refuses a btrfs subvolume on the way.
  `method="access"` asks `faccessat2()` with `AT_EACCESS | AT_SYMLINK_NOFOLLOW` after an
  `fstatat()`, relative to the candidate's parent opened beneath this directory: the inode
  permission answer, without the file-open hook or path-based LSMs, and two calls rather than one
  atomic check. It takes no terms.
- **Terms** (up to four `Term`s, `method="open"`): `True` also needs every term to hold on the
  file's typed attributes, read with `getxattr` through the descriptor just opened and matched
  as the kernel matches (absent when missing, raw or invalid). An attribute the caller may not
  read makes the candidate `False`, whatever the term.
- **Limits and errors**: at most 4096 names in one call (`ValueError`: split the list); an empty
  list gives `[]` without opening the directory. `TypeError` for one name instead of a list, a
  name that is not a `str`, `bytes` or path-like, or a term that is not a `Term`; `ValueError`
  for more than four terms, terms with `method="access"`, or an unknown method. Opening this
  directory (which needs only search on it) raises its own `OSError`. An error that says nothing
  about one candidate (`EIO`, `ENOMEM`, `EMFILE`...) refuses the whole call with that `OSError`
  and no answer; the errors that do (`ENOENT`, `EACCES`, `ELOOP`, `EXDEV`...) make it `False`.
- Neither the module nor the index is asked: it works the same on any Linux directory, on a
  mounted layer or not, and `backend` plays no part. `Scope(directory).readable(names)` answers
  relative to the Scope's descriptor, without the module's support for scoped queries.
- **Measured: not yet.** This is the user-space baseline of ADR-0067; whether a kernel call
  (step 2) is worth writing depends on its cost in the mem0 series, which waits for the test
  host (journal 0413).
