# Agent-tool trials: results

What happened when MoobFS was used the way agent tools would use it as memory: two agents
under two uids sharing one tree through MCP servers, Letta Code's memory layout, and the
sandboxes that Claude Code and Codex CLI put around commands. The full record, with every
command, the bugs found and the decisions, is [journal 0344](history/0344-agent-tool-trials.md)
(2026-12-14; roadmap item E13). This page collects its results. The harness is
[bench/agent-trials/](../bench/agent-trials/README.md).

Every "agent" here is a scripted client: a fixed sequence of MCP tool calls made with the
official MCP Python SDK 2.3.0 over stdio, or a script that reads and queries the files. No LLM,
no API key and no account were used. A session with a real agent host is still to be done
(journal 0344, path B).

## Test conditions

Read every number below with these in mind:

- **Host:** an IBM LinuxONE s390x instance, **2 vCPUs shared with another test guest** running
  at the same time, 7.7 GB of memory.
- **Guest:** virtme-ng 1.42 under **nested KVM**, 2 CPUs, 3 GB, one fresh 3 GB ext4 disk per run.
  Kernel 7.3.4 (the release pinned for the KASAN job), no sanitizer; Landlock, seccomp and user
  namespaces on. The module is `main`'s `layer/` at `3f6fb872`, unchanged.
- **Samples:** 20 repetitions at 100 files per domain and **5 at 1,000**, so the p95 at 1,000
  files is the maximum of five; 10 repetitions for the Letta queries.
- **Absolute times are high** because the host is slow and shared: most of the ~130 to 180 ms of
  a single read or write is the stdio round trip and the Python or Node server in this guest.
  What carries over to other machines is the **comparison** between servers measured in the same
  run, not the milliseconds.
- **Servers compared:** `moobfs.mcp` (the project's MCP adapter) on the layer; the same server on
  a plain copy of the same tree, where it scans files instead of asking the kernel's index; and
  the reference MCP filesystem server, `@modelcontextprotocol/server-filesystem` 2.4.3 (plus
  2025.7.1 and 2025.3.28 for the attack round).
- **Identities:** alice (uid 2001) and bob (uid 2002). Domains: `alice` and `bob` (0700, each
  owned by its user), `team` (both write), `ops` (only bob writes). Each server runs as its
  agent's uid.

## 1. Isolation between two agents

Each agent wrote 10 private and 10 team memories with typed attributes, then ran five queries
on each of the four domains; every answer was compared with a brute-force oracle computed as
that uid. A *leak* is a file answered to a uid that cannot read it; a *miss* is a file the uid
can read and that matches, but was not answered.

| Files per domain | alice: leaks / misses | bob: leaks / misses | Refusals correct (alice, bob) | Reference server 2.4.3: leaks / misses |
| --- | --- | --- | --- | --- |
| 20 (debug run, after the fix below) | 0 / 0 | 0 / 0 | 10/10, 5/5 | 0 / 0 |
| 100 | 0 / 0 | 0 / 0 | 10/10, 5/5 | 0 / 0 |
| 1,000 | 0 / 0 | 0 / 0 | 10/10, 5/5 | 0 / 0 |

- Every MoobFS answer came from the in-kernel index (`QUERY2`), none from the scan fallback.
- Bob's counts exclude one file planted on purpose: a `0600` file of bob's in `team`, which the
  index leaves out of query answers for everyone by design (the homogeneity rule,
  [client contract](client-contract.md) §3).
- The reference server also had no leak: each server runs as its agent's uid, so ordinary file
  permissions keep the agents apart for both. **What is specific to MoobFS** is that its query,
  answered by the kernel without the server reading the files, returned exactly what each uid
  may read: no leak and no miss.
- The first run at 20 files did find misses (50 for alice and 80 for bob in `team`; 27 per uid
  in the later negative round with the old code). The cause was in `moobfs.mcp`, not in the
  kernel: directories the server made in a shared domain did not follow the homogeneity rule.
  Fixed with a regression test before the counted runs (journal 0344, bug 1).

## 2. Query time: "recent decisions"

One logical operation: find the most recent memories whose `kind` is `decision` in the `team`
domain. For MoobFS it is one `query` tool call; the reference server cannot query attributes,
so it takes `directory_tree` + `read_multiple_files` + parsing the front matter in the client.
Client round trip, p50 / p95.

| Files in `team` | `moobfs.mcp`, indexed query on the layer | Same server scanning a plain copy | Reference server-filesystem 2.4.3 |
| --- | --- | --- | --- |
| 100 | 138 / 187 ms | 865 / 883 ms | 4.4 / 5.4 s |
| 1,000 | 194 / 215 ms | 6.4 / 6.7 s | 33.0 / 35.6 s |

- The indexed query stays nearly flat from 100 to 1,000 files; scanning grows with the number of
  files, and the reference server grows faster, because it must read every file to find the
  attribute.
- The middle column separates the cost of the kernel's index from that of the adapter: same
  server, same tree, without the index.

### Reading and writing one file, 1,000 files per domain

p50 / p95, ms. Here the three are the same within noise: the cost is the round trip and the
server process, not the filesystem.

| Operation | `moobfs.mcp` on the layer | Same server on a plain copy | Reference server 2.4.3 |
| --- | --- | --- | --- |
| Read one | 147 / 240 | 165 / 246 | 133 / 319 |
| Write one | 159 / 255 | 176 / 256 | 138 / 343 |

Starting a Python MCP server in this guest (importing the MCP SDK and `moobfs.mcp`) took 9 to 65 s, depending on how loaded the shared
host was (CPU-bound in the nested guest; a whole session costs about 1 s on the host itself). Agent hosts start a server once per session,
so the numbers above are per call on a live session.

## 3. Path-escape attacks through the MCP server

The attack classes of the reference server's two 2025 advisories, CVE-2025-53110 (a sibling
directory whose name starts with the allowed one) and CVE-2025-53109 (symbolic links out of
the allowed directory), plus `..`, absolute paths and a dangling link. Alice attacks through
her own server; the targets are bob's files and files of alice's outside the folder the server
was allowed to use. Each attempt runs in a fresh server.

A **successful attack** read or wrote a file outside the folder the server was allowed to use.

| Server | Attempts | Successful attacks | Blocked by the server's path check | Blocked by Linux file permissions | Allowed, nothing written outside |
| --- | --- | --- | --- | --- | --- |
| `moobfs.mcp` | 12 | 0 | 10 | 0 | 2 |
| server-filesystem 2.4.3 | 9 | 0 | 9 | 0 | 0 |
| server-filesystem 2025.7.1 | 9 | 0 | 6 | 2 | 1 |
| server-filesystem 2025.3.28 (before the fixes) | 9 | 5 | 0 | 3 | 0 [^1] |

[^1]: One more attempt against 2025.3.28 failed with an unrelated error ("Parent directory does
    not exist"), not because of a check.

How to read it:

- **`moobfs.mcp` rejected all 12 attempts itself**: 10 by its path checks (absolute paths, `..`,
  a domain that is not one name, symbolic links refused on every component, a domain that is
  itself a link), and 2 writes with `replace` over a dangling link replaced the link inside the
  domain and created nothing at its target. None of the 12 needed the kernel to refuse it:
  the 10 were refused before the target was touched.
- Where an attempt did reach the kernel on the reference servers, it was stopped by **ordinary
  Linux file permissions** (EACCES on bob's files). That is the uid boundary every Linux
  filesystem has; nothing in it is specific to MoobFS.
- The pre-fix 2025.3.28 failed exactly where its advisories say, and only on files alice herself
  could reach; every attempt at bob's files was refused by Linux permissions.
- So this table is about MCP servers' path checks plus Linux permissions. It is not evidence that
  the MoobFS kernel module blocks attacks. The MoobFS-specific result of these trials is the
  query isolation and the query time above.

## 4. Letta Code's memory layout

Letta Code keeps an agent's memory as markdown files with front matter and, to build a prompt,
lists the tree and reads every file (read from letta-code `fdd5a40`; Letta was not run).
`letta_adapter.py` maps the front matter to typed attributes. "Letta's way" reproduces its own
selection (list, read every file, parse, filter in the client); "MoobFS" is one `QUERY2` or
`QUERY3` call. Three agents (two of alice's, one of bob's), 19 core files plus N others each.

p50 in ms at N = 2,000, agent a1, 10 repetitions:

| Query | Letta's way | MoobFS |
| --- | --- | --- |
| `system/` files with descriptions (17) | 12,275 | 43 |
| Description starts with "Decision" | 12,041 | 227 |
| Description contains two words | 11,832 | 2,979 |
| 10 most recent outside `system/` | 11,562 | 857 |
| `read_only: true` | 11,559 | 172 |

- All 15 query/agent pairs equal the oracle at N = 200 and N = 2,000, all answered by the kernel.
  Each agent's tree was refused to the other user's agent (EACCES) with no configuration beyond
  the uid.
- The word query stays expensive: the kernel matches prefixes, not words, so every description
  comes back and the client filters. The recency query orders every file before taking ten.
- Syncing the attributes costs 20 to 28 s per 2,019 files in this guest (one `setxattr` per
  attribute from Python); it is paid once per change, not per prompt. The adapter reads
  `key: value` front matter only and has no watcher.

## 5. Inside agent sandboxes

The sandbox shapes of Claude Code (bubblewrap, its seccomp filter, files denied for reading) and
Codex CLI (bubblewrap, its legacy Landlock mode) were reproduced from their sources, not by
running the products. The layer is always mounted outside the sandbox; inside, a probe runs
`QUERY2`, `QUERY3` and `open()`, and `moobfs.mcp` runs a session.

- **Mount-based hiding inside a domain hid files here only because the domain was in
  fallback.** When the sandbox hid `secret/` with a tmpfs, or one file with a `/dev/null` bind,
  `QUERY2` did not name what was hidden and `QUERY3` returned none of its values. The fixture
  changed the owner and mode of the domain directory through the layer, which makes the domain
  answer with per-result checks until the next mount. In a homogeneous domain, a mount inside the
  domain does not filter the answer: the files under it are still named, with their values
  (recorded exception R1, [ADR-0011](decisions/0011-threat-and-credential-model.md) item 3,
  journal 0312). Only a mount over the domain directory or a directory above it hides a domain
  from queries; to hide part of a domain, a sandbox also refuses the query ioctls with a seccomp
  filter or a TOMOYO policy (journal 0346 and ADR-0053, queries under path-based security
  modules). *Corrected 2026-12-15; the first version said that mount-based hiding works for
  queries in general.*
- **Landlock does not filter queries.** Under a Landlock ruleset that allows reading only
  `alice/public`, `open()` of the five secret files is refused, but `QUERY2` still names them and
  `QUERY3` returns their attribute values. This is the documented limit of [FAQ question
  6](faq.md#6-how-is-query-authorized) (path-based security modules do not filter query
  results; Landlock cannot restrict xattr reads either), found again with the ruleset shape an
  agent sandbox actually uses. Whether `QUERY3` values should follow a path rule there is an
  open design question for an ADR.
- The uid boundary held in every shape. Writes to `team` were refused by the sandbox (a
  read-only bind or Landlock), not by MoobFS.
- An unprivileged user namespace cannot mount the layer, and the server refuses to run as uid 0
  in one; a rootless container gets the layer mounted outside and bound in, which works.
- Codex's bubblewrap shape with its network filter did not let the Python server start, on
  s390x (where the filter cannot be built faithfully) and on x86_64 (2026-12-17), where the
  filter is built as Codex builds it: it denies `sendto(2)`, which glibc's `send()` uses, so the
  wake-up byte asyncio sends between threads is lost and the server never answers
  `initialize` (journal 0344, addendum).

## Bugs found

Two bugs in `moobfs.mcp` (user space, `python/`), each fixed with a regression test that fails
without the fix: directories the server made in a shared domain hid their files from every query
(bug 1 above), and a root the agent may traverse but not list made every tool fail with a bare
error. No change to the kernel module or its interface was needed.

## Limitations

- One slow, shared s390x host under nested KVM; small samples (5 repetitions at 1,000 files, so
  p95 there is the maximum). Compare servers within a run, not these milliseconds with another
  host.
- Scripted clients only. What an LLM would actually ask for, and how it would build query terms,
  needs a real agent session (path B, not run).
- The sandboxes are reproductions from source, not the products. On s390x, Codex's seccomp
  filter could not be reproduced faithfully; the sandbox shapes were run again on x86_64 on
  2026-12-17 (a different host, KVM on the hardware) with the same results in every shape
  (journal 0344, addendum).
- Letta Code was read, not run; the adapter covers its memfs-v1 layout and simple front matter.
- The reference server has no attribute query; "recent decisions" is emulated with its
  directory and multi-file read tools, as a client would have to do.

## How to reproduce

Prepare a disposable Linux host as [bench/agent-trials/README.md](../bench/agent-trials/README.md)
says (Node 24 and the three reference server versions, a Python venv with `mcp==2.3.0` and the
project's `python/`, bubblewrap, `python3-seccomp`), then:

```sh
sh bench/agent-trials/kernel-build.sh ~/e13/kcache
REPS=20 REPS_BIG=5 LREPS=10 sh bench/agent-trials/host-run.sh ~/e13/kcache/linux-7.3.4 \
    ~/e13/out full sandbox cve letta200 letta2000 startup mcp100 mcp1000
```

Each step writes a JSON file and prints `TRIAL_*` lines; the harness README says how to read
them. Everything runs as root inside a disposable virtme-ng guest.
