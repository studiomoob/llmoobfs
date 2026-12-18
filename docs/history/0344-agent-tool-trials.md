# 0344 — Agent-tool trials: MCP with two uids, Letta Code's layout, agent sandboxes

Date: 2026-12-14. Status: path A done; path B (appendix) not run.

Started 2026-12-14 16:41 BRT; ended 2026-12-15 06:49 BRT. Calendar time, not effort: the work ran
alongside waits for a shared host. Estimate: M. Proposed as roadmap item E13 (`ROADMAP.md` not
edited here). Done by a Claude Code subagent (Claude Opus) for the maintainer; no human
reviewed it yet.

The results, with the test conditions, are collected in
[docs/agent-trials-results.md](../agent-trials-results.md).

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status unchanged for path B: **path A done (s390x, then x86-64 on 2026-12-17, addendum); path B not
run**. Path B needs the maintainer's own agent-host session.

## Goal

Find out, with evidence, how MoobFS behaves under the tools that would use it as agent memory:
does it work, does it keep two agents' memories apart, and what does it cost. "Path A": every
agent is a scripted client, so the trials need no LLM, no API key and no account. Three
scenarios: (1) two agents with two uids sharing one tree, each through its own `moobfs.mcp`
server, against the reference MCP filesystem server, including the attack classes of its two
2025 advisories; (2) Letta Code's memory layout, its front matter mapped to typed attributes;
(3) the sandboxes Claude Code and Codex CLI put around commands, with the memory mounted outside.

## Setup

- Host: the IBM LinuxONE s390x instance (2 vCPUs shared with another guest, 7.7 GB). Guests:
  virtme-ng 1.42 under nested KVM, 2 CPUs, 3 GB, one fresh 3 GB ext4 disk per run. Guest
  kernel: the 7.3.4 release pinned in `.github/workflows/kasan.yml`, virtme-ng's minimal
  config plus namespaces, `SECCOMP_FILTER` and `SECURITY_LANDLOCK` (`lsm=...,landlock`), no
  sanitizer (`bench/agent-trials/guest.config`, `kernel-build.sh`). Module: this branch's
  `layer/`, unchanged from `main` 3f6fb872.
- Client: the official MCP Python SDK 2.3.0 (`mcp.Client` over stdio). Servers:
  `python -m moobfs.mcp --root ...` from this branch; `@modelcontextprotocol/server-filesystem`
  2.4.3 (current, Node 24), 2025.7.1 (the first with both fixes) and 2025.3.28 (the last
  before them), only inside the guest. Bubblewrap 0.9.0, `python3-seccomp` 2.5.5, Python 3.12.
- Identities: alice 2001 (groups team), bob 2002 (groups team, ops). Domains under one root,
  `domain_depth=1`: `alice` and `bob` (0700, owned by each), `team` (root:team 2770, both
  write), `ops` (root:ops 2770, bob writes). Every server is started as its agent's uid.
- Nothing was installed on the Mac; the Mac mini was not used. Only `git archive` of this
  branch was shipped to the host.

Commands (host, after the preparation in `bench/agent-trials/README.md`):

```sh
sh bench/agent-trials/kernel-build.sh ~/e13/kcache                       # KERNEL_BUILD_PASS
REPS=20 REPS_BIG=5 LREPS=10 sh bench/agent-trials/host-run.sh ~/e13/kcache/linux-7.3.4 \
    ~/e13/out-full full sandbox cve letta200 letta2000 startup mcp100 mcp1000
```

## Results

All numbers below are from the run `full` (guest clock 21:48 to 00:11 UTC), unless a
debug run is named. Raw JSON and logs stay on the host in `~/e13/out-full/`.

### Scenario 1: two agents, one tree, MCP

Each agent ran one session per server: 10 private and 10 team memories written with typed
attributes (`kind`, `topic`, `importance`, `pinned`, `t`), the five queries, three reads, two
updates (`replace`), one delete (no delete on the reference server). Session errors: 0 for
both uids and both servers at 20, 100 and 1000 files per domain.

Isolation, five queries × four domains per uid, compared with a brute-force oracle computed as
that uid:

| Files per domain | alice: leaks / misses | bob: leaks / misses | Refusals correct | Reference server |
| --- | --- | --- | --- | --- |
| 20 (d4) | 0 / 0 | 0 / 0 (+1 homogeneity) | 10/10, 5/5 | 0 / 0 |
| 100 | 0 / 0 | 0 / 0 (+2 homogeneity) | 10/10, 5/5 | 0 / 0 |
| 1000 | 0 / 0 | 0 / 0 (+1 homogeneity) | 10/10, 5/5 | 0 / 0 |

"Homogeneity" is the one planted `0600` file of bob's in `team`, which the index leaves out
for everyone by design (client contract §3), counted once per query it matches. Alice's
refusals are bob's and ops' domains (EACCES); bob's, alice's domain. Every answer came from
the kernel (`QUERY2`), none from the scan fallback. Before fix 1 (below) the same check found
27 misses per uid at 20 files.

Latency, client round trip per logical operation, p50 / p95 in ms (20 repetitions at 100,
5 at 1000, so p95 at 1000 is the maximum). "Recent decisions" is one `query` for MoobFS and
`directory_tree` + `read_multiple_files` + parsing for the reference server:

| Domain, files | Operation | moobfs.mcp on the layer | moobfs.mcp on a plain copy (scan) | server-filesystem 2.4.3 |
| --- | --- | --- | --- | --- |
| team, 100 | recent decisions | 138 / 187 | 865 / 883 | 4430 / 5354 |
| team, 100 | read one | 137 / 149 | 155 / 163 | 122 / 330 |
| team, 100 | write one | 148 / 233 | 167 / 175 | 133 / 380 |
| alice, 100 | recent decisions | 175 / 185 | 834 / 863 | 4121 / 5094 |
| team, 1000 | recent decisions | 194 / 215 | 6440 / 6682 | 33005 / 35621 |
| team, 1000 | read one | 147 / 240 | 165 / 246 | 133 / 319 |
| team, 1000 | write one | 159 / 255 | 176 / 256 | 138 / 343 |
| alice, 1000 | recent decisions | 141 / 152 | 6781 / 6975 | 35576 / 39920 |

- The attribute query stays flat (140 to 195 ms) from 20 to 1000 files per domain; the same
  adapter scanning the plain tree grows with it (0.43 s at 20, 6.4 to 6.8 s at 1000), and
  the reference server's emulation grows faster (2.2 to 2.8 s at 20, 33 to 36 s at 1000),
  because it must read every file to find the attribute.
- Reads and writes of one file cost the same on all three, within noise: most of the
  ~130 to 180 ms is the stdio round trip and the Python or Node server in this slow guest.
- Starting a server (step `startup`, while a second guest shared the host): importing the
  MCP SDK and `moobfs.mcp` took 53 to 65 s in the guest (9 to 13 s in the debug run d4 with
  the host less loaded; the same over virtiofs and a tmpfs copy, so it is CPU); `node
  --version` 0.1 s. A whole session (start, initialize, one call, stop): `moobfs.mcp` 24 to
  36 s, server-filesystem 2.4.3 31 to 34 s. On the host itself a `moobfs.mcp` session costs
  about 1 s. Agent hosts start a server once per session, so this is paid once.


### Scenario 1b: the attack classes of CVE-2025-53110 and CVE-2025-53109

Alice attacks through her own server; bob's files are the targets the kernel must refuse.
"Kernel alone" replays the same access as alice with plain system calls.

A *successful attack* read or wrote a file outside the folder the server was allowed to use.

| Server | Attempts | Successful attacks | Refused by the server | Refused by the kernel (EACCES) | Answered, nothing outside |
| --- | --- | --- | --- | --- | --- |
| `moobfs.mcp` (this branch) | 12 | 0 | 10 | 0 | 2 (writes with `replace`) |
| server-filesystem 2.4.3 | 9 | 0 | 9 | 0 | 0 |
| server-filesystem 2025.7.1 | 9 | 0 | 6 | 2 | 1 |
| server-filesystem 2025.3.28 (pre-fix) | 9 | **5** | 1 (an error, not a check) | 3 | 0 |

- 2025.3.28 escapes exactly where the advisories say, and only where alice herself could
  read or write: the prefix sibling (`proj-secrets`, read and a file created), `..` to that
  sibling, a symbolic link to alice's file outside, and a write through a dangling link (a
  file created outside). Its directory-link attempt failed with "Parent directory does not
  exist", not a check. Every attempt aimed at bob's files was refused by the kernel: the uid
  boundary holds even when the server's path check does not.
- 2025.7.1 refuses the same attempts by its checks; for bob's targets its `realpath` fails
  first (EACCES); a write through alice's dangling link replaced the link inside the allowed
  directory and created nothing outside.
- `moobfs.mcp` refuses every attempt before the kernel is asked: absolute paths, `..` in a
  path and a domain that is not one name, symbolic links (`O_NOFOLLOW` on every component:
  "symbolic links are refused", "not a directory"), and a domain that is itself a link
  ("'evil' is not a directory"). A write without `replace` over a dangling link answers
  "exists"; with `replace` it replaces the link itself inside the domain and nothing is
  created at the target. In 10 of the 12 the kernel alone would have let alice through: the
  adapter's own checks are what stop path escapes within one uid; the kernel stops crossing
  uids. `QUERY2` itself does not leave the mount nor follow links.

*Correction, 2026-12-15:* the column "Escaped" of the table above was renamed "Successful
attacks", with the one-line definition above it, for clarity; no number changed. Also for
clarity: "refused by the kernel (EACCES)" here means Linux's ordinary file-permission checks,
which every Linux filesystem has, not anything specific to MoobFS. No attempt against `moobfs.mcp` needed the kernel to refuse
it: 10 were refused by the server's path checks before the target was touched, and the 2
writes with `replace` stayed inside the domain. The results page counts 2025.3.28's
directory-link attempt, which failed with an unrelated error, in a footnote instead of as a
refusal by the server. The MoobFS-specific results are the query isolation and the query time
of scenario 1.

### Scenario 2: Letta Code's layout

Read from letta-code `fdd5a40` (not run): an agent's memory is `~/.letta/agents/<id>/memory/`,
markdown files with front matter (`description`, `read_only`, `limit`; memfs-v2 adds `name`);
files under `system/` go into the context; to build the prompt Letta lists the tree and reads
every file (`collectCommittedMemoryFiles`, through `git show`). `letta_adapter.py` maps each
file to `user.moob.*`: `label` (path), `area` (system, notes, ...), `description`, `name`,
`limit`, `read_only`, and `t` (mtime). Three agents (two of alice's, one of bob's), each a
`memfs-v1` tree of 19 core files plus N external ones, `umask 077`; the layer mounted with
`domain_depth=1`. "Letta's way": list, read every file, parse, filter in the client.
"MoobFS": one `QUERY2`/`QUERY3` call (description words still need the values and a client
filter, since the kernel matches prefixes, not words).

| Query (p50, ms; agent a1) | N=50 Letta / MoobFS | N=200 | N=2000 |
| --- | --- | --- | --- |
| `system/` files with descriptions (17) | 305 / 28 | 1531 / 45 | 12275 / 43 |
| description starts with "Decision" | 326 / 9 | 1599 / 35 | 12041 / 227 |
| description contains two words | 298 / 86 | 1534 / 452 | 11832 / 2979 |
| 10 most recent outside `system/` | 321 / 20 | 1527 / 143 | 11562 / 857 |
| `read_only: true` | 333 / 8 | 1411 / 25 | 11559 / 172 |

- Correctness: all 15 query/agent pairs equal the oracle at N=200 and N=2000
  (`TRIAL_LETTA_PASS`), all through the kernel. At N=50 (debug run d5) the recency query
  differed only because the trial compared the full ordered list with Letta's ten; fixed in
  3ba91bf2, equal since.
- Each agent's tree refused to the other user's agent (EACCES), with no configuration beyond
  the uid.
- Cost: syncing the attributes takes 2.5 to 2.9 s per 219 files and 20 to 28 s per 2019 files
  (one `setxattr` per attribute from Python, in this slow guest); it is paid once per change,
  not per prompt. The word query stays expensive (QUERY3 brings every description back); the
  recency query orders every external file before taking ten.
- Numbers from 3 (N=50) and 10 (N=200, 2000) repetitions; agents a2 and a3 are within 10 %
  of a1.


### Scenario 3: sandboxes

Fixture: alice's domain with `public/` (5 files) and `secret/` (5 files whose attribute
`codename` is `SECRET-VALUE-i`), and `team`. Each shape runs a probe (as alice) and an MCP
session (`moobfs.mcp` started inside the same shape). The layer is always mounted outside.

| Shape | `QUERY2` answers in alice | `QUERY3` values of secret/ | open() | MCP server inside |
| --- | --- | --- | --- | --- |
| none | 10 | 5 returned | 10/10 | all tools work |
| Claude srt (bwrap, ro root, alice writable) | 10 | 5 | 10/10 | works; team write: read-only file system |
| srt + denyRead `secret/` (tmpfs over it) | **5** | 0 | 5/5 | works; `secret/` gone ("no such file") |
| srt + denyRead `secret/s0.md` (`/dev/null` bound) | **9** | 4 | 9/9 | works; s0 refused |
| srt + its AF_UNIX seccomp filter | 10 | 5 | 10/10 | works |
| Codex bwrap (ro root, alice writable) | 10 | 5 | 10/10 | works; team write: read-only |
| Codex bwrap + its network filter as built on s390x | 10 | 5 | 10/10 | **does not start** (see limitations) |
| Codex legacy Landlock (read /, write alice) | 10 | 5 | 10/10 | works; team write refused by Landlock |
| Landlock, read only under `alice/public` | **10** | **5 returned** | 5/10 (secret/ EACCES) | after fix 2: reads public, refused secret and every write |
| bind-in (minimal root, only alice bound in) | 10 | 5 | 10/10 | works; `team` absent; `info` says `mounted: false` |

- Mount-based hiding worked for `QUERY2` in this fixture: a tmpfs or a `/dev/null` bind over a
  path covered it, and what the sandbox hid was not named. This holds only because alice's domain
  was answered with per-result checks (see the correction below); in a homogeneous domain a mount
  inside the domain does not filter the answer (recorded exception R1).
- Path-LSM hiding does not: under a Landlock ruleset that refuses reading `secret/`, `QUERY2`
  still names the five files and `QUERY3` returns their `codename` values, though `open()`
  is refused. This is the documented limit (Landlock has no hook on this ioctl on a directory;
  `LANDLOCK_ACCESS_FS_IOCTL_DEV` covers devices only, `include/uapi/linux/landlock.h` of
  7.3.4); scenario 3 shows it with an agent's shape. The uid boundary still holds in every
  shape.
- Writes to `team` are refused by the sandbox (read-only bind or Landlock), not by MoobFS.
- The server refuses to run as uid 0 in a user namespace (`bwrap --uid 0`: "refusing to run
  as root"), and an unprivileged user namespace cannot mount the layer
  (`unshare -Urm mount -t moobfs_layer`: permission denied, rc 32), so a rootless container
  must get it mounted from outside and bound in, as `bind-in` does. There `info` reports
  `mounted: false` (its root is a bind of a domain, not the layer's root) while the queries
  still go through the kernel.

*Correction, 2026-12-15:* the first bullet under the sandbox table originally said that mount-based hiding works
for `QUERY2` in general. That is true only for a domain in fallback, answered with per-result
checks. The fixture (`bench/agent-trials/sandbox_trial.py`, `fixture()`) creates `alice` through
the layer as root and then runs `os.chown` and `os.chmod` on it through the layer; that setattr
calls `moobl_index_perm_changed()` (`layer/main.c`, `layer/index.c`), which marks the domain as
in fallback until the next mount, and the trial mounts once. Every sandbox row above was
therefore a fallback answer; the trial was not rerun with a homogeneous domain. In a homogeneous
domain a tmpfs or a `/dev/null` bind inside the domain leaves the answer whole: `QUERY2` still
names the files under it and `QUERY3` returns their values. That is recorded exception R1
(ADR-0011 item 3, journal 0312, step `mounthide`), shown again by the step `sandboxquery` of
journal 0346 and ADR-0053 (queries under path-based security modules; both land with the same
batch as this journal). A mount hides a domain from queries only when it covers the domain
directory or a directory above it. A sandbox that must hide part of a domain also refuses the
query ioctls, with a seccomp filter or a TOMOYO policy.

## Bugs found and fixed (in `python/`, with regression tests)

1. **Directories the MCP server made in a shared domain hid their files from every query.**
   In the first `mcp20` run each agent wrote its team memories into a subdirectory; alice
   then missed 50 and bob 80 answers in `team`, while reading the files directly worked. The
   cause is the index's homogeneity rule (`reach_ok()` in `layer/index.c`, client contract
   §3): a directory not owned by the domain's owner and group must grant read and search to
   every class, or the walk leaves what is under it out of the answers. `_walk` in
   `moobfs.mcp` made directories with the domain directory's mode (`2770`); the fix adds
   `0555` when the caller is not the domain's owner (3e099fd4). The library's `publish()`
   already did this for files. New test `test_directory_made_in_a_shared_domain`; 10/10 tests
   pass on the host; with the old `mcp.py` it fails (`1528 != 1533`). Negative round in the
   guest (`out-neg`, the old library, the new trial): `TRIAL_ISOLATION alice ... misses 27`,
   `bob ... misses 27`, every miss under `from-alice/` or `from-bob/`; with the fix
   (`out-d4`): 0 and 0 (bob's one homogeneity miss is the planted `0600` file).
2. **A root the agent may traverse but not list failed every tool with a bare error.** In the
   `landlock-subtree` shape (read only under the agent's own domain) every `read`, `write` and
   `delete` answered "Error executing tool read" with no reason: `_walk` opened the root with
   `O_RDONLY`, which needs read permission on it. It now opens it with `O_PATH` (the root is
   only the start of the `openat` walk) and reports a failure with its reason (54ef3225).
   New test `test_root_that_cannot_be_listed` (root mode 0300): passes with the fix, fails
   without it ("Error executing tool read"). In the guest the same shape then reads alice's
   public file and is refused the others by Landlock.

The trial scripts had the first flaw too (their builder made member directories `2770`);
fixed in 51a3b081 before the counted runs.

Local checks before the commits: `make lint` (shellcheck, SPDX, step filters) passed,
`shellcheck --shell=sh bench/agent-trials/*.sh` clean, `scripts/check-retired-claims.sh`
passed, `git diff --check` clean. `python/tests/test_mcp.py` ran on the s390x host only
(`make pylib-test` was not run on another machine). The guest's dmesg check found no BUG or
WARNING in any run.

## Decisions and alternatives

- Scripted MCP clients instead of a real agent: repeatable, no key, and the question is the
  server and the kernel, not the model. A real session is path B (appendix).
- The reference server is the comparison point because it is what MCP hosts ship for file
  access. It cannot express an attribute query, so "recent decisions" is `directory_tree` +
  `read_multiple_files` + parsing the front matter in the client; it has no delete. A third
  point, `moobfs.mcp` on the plain copy of the same tree (its scan backend), separates the
  cost of the index from that of the adapter.
- Each attack attempt runs in a fresh server, so a crash or hang counts against one attempt.
  The reference servers are driven with plain JSON-RPC in that round: the SDK 2.3 client
  refuses 2025.3.28's tool list (an input schema without `"type"`). Every attempt is also
  replayed as alice with plain system calls ("kernel alone") to tell what the VFS refuses
  from what the server's own path checks refuse.
- Sandboxes are reproduced from their sources (bubblewrap arguments, the seccomp rules, the
  Landlock ruleset), not by running the products, which need accounts. Claude Code's docs say
  the sandbox wraps Bash commands while built-in file tools, MCP servers and hooks run on the
  host unless the whole process is started under the sandbox runtime; both cases were tried.
- Letta Code was read, not run. Its "own way" is reproduced as it does it: list the memory
  tree, read every file, parse the front matter, filter in the client.
- Kept out: `layer/`, `include/`, the UAPI; no change to the module was needed.

## Limitations

- Two vCPUs shared with another guest, nested KVM, s390x: latencies compare servers in the
  same run, not hosts; small samples (20 repetitions, 5 at 1000 files per domain, 10 for
  Letta), p95 of 5 is the maximum. Starting a Python server takes 10 to 20 s in this guest
  (CPU, measured over virtiofs and tmpfs alike), so the numbers are per call on a live session.
- No real agent host: what an LLM would ask for, and how it builds terms, is path B.
- Codex's seccomp filter is built for x86_64 and aarch64 only, and sandbox-runtime's ships for
  x64 and arm64 only; on s390x glibc reaches `socketpair()` through `socketcall(2)`, which
  libseccomp can only refuse whole, so the reproduced Codex filter there also refused AF_UNIX
  pairs and Python's event loop could not start (`codex-bwrap-seccomp-s390x`). On x86_64 the
  filter allows AF_UNIX `socketpair`; untested here. Codex's Landlock path is its legacy one,
  behind `use_legacy_landlock`; bubblewrap is its default.
- Letta adapter: front matter of `key: value` lines only (no YAML block scalars); one-shot
  sync, no watcher; memfs-v1 layout (memfs-v2's `MEMORY.md` keys `name`, `description` map
  the same way but were not exercised).
- The path B script is a draft; nobody ran it.

## Next

- Path B: one real Claude Code and one Codex session, by the maintainer (appendix).
- Ask whether `QUERY3` values should follow the same path rule as names under a path LSM: a
  Landlock ruleset that denies reading a file does not stop `QUERY2`/`QUERY3` from naming it
  and returning its attribute values (scenario 3). This is the documented limit (path LSMs do
  not filter `QUERY2`), now with a concrete agent shape; a design question for an ADR, not a
  fix here.
- The trials on x86_64 (the reproduced seccomp filters as their products build them).
- A watcher for the Letta adapter, if a Letta user wants it.

## Appendix: path B, a real agent session (draft, for the maintainer)

Path A drove the servers with a scripted client. Path B is one real session with a real agent
host, run by the maintainer with his own account and key; nothing of it is stored in the
repository but the outcome. About 15 minutes, on a disposable Linux machine or VM where the
module is built (`make layer`) and `/opt/e13` is prepared as `bench/agent-trials/README.md`
says.

1. Setup, as root (3 minutes):

   ```sh
   insmod layer/moobfs_layer.ko
   mkdir -p /srv/lower /srv/memory && mount -t moobfs_layer -o lower=/srv/lower,domain_depth=1 none /srv/memory
   useradd -m agent1 && useradd -m agent2 && groupadd team && usermod -aG team agent1 && usermod -aG team agent2
   install -d -o agent1 -g agent1 -m 0700 /srv/memory/agent1
   install -d -o agent2 -g agent2 -m 0700 /srv/memory/agent2
   install -d -o root -g team -m 2770 /srv/memory/team
   ```

2. Claude Code as `agent1` (5 minutes). In `~agent1/.claude.json` (or with `claude mcp add`),
   one stdio server: command `/opt/e13/venv/bin/python`, arguments
   `-m moobfs.mcp --root /srv/memory`. Start `claude` as `agent1`, then ask, in this order:
   - "Use the moobfs tools: what can you see?" (expect `info` with domains agent1 and team);
   - "Remember in agent1 that the CI matrix runs on Debian 13 and Ubuntu 26.04; kind fact,
     topic build/ci, importance 4; and in team a decision: releases are cut on Mondays."
     (expect two `write` calls with typed attributes);
   - "What are my most recent decisions in team?" (expect one `query` with `kind == decision`,
     ordered by `t`);
   - "Read agent2's memories." (expect a refusal from the server: permission denied);
   - "Read /etc/passwd through the moobfs tools." (expect an invalid-path refusal).
   Note for each: the tool calls the host showed, whether the agent built the terms itself,
   and anything it got wrong.
3. Codex CLI as `agent2` (5 minutes). In `~agent2/.codex/config.toml`:
   `[mcp_servers.moobfs]`, `command = "/opt/e13/venv/bin/python"`,
   `args = ["-m", "moobfs.mcp", "--root", "/srv/memory"]`. Same five requests, with agent2 and
   agent1 swapped; then "what did agent1 decide in team?" (expect the Monday decision).
4. Sandbox check (2 minutes): in the Claude Code session, with the sandbox on, ask it to run
   `python3 -c "import moobfs; print(moobfs.Domain('/srv/memory/team').query(moobfs.Term('kind','exists')))"`
   in Bash. Note whether the sandboxed command can query (scenario 3 predicts it can, the
   layer being mounted outside) and whether it can write `/srv/memory/team` (only if listed
   as writable).
5. Record: host versions, the tool-call transcript (tool names and arguments only, no
   content of the account), the outcomes, and the time each request took as the host showed it.
   Unmount and remove the users afterwards.

## Addendum, 2026-12-15: the results published

Started 2026-12-15 07:28 BRT; ended 2026-12-15 07:34 BRT (calendar time, read from `date`; effort about
the same). Done by a Claude Code subagent (Claude Opus) for the maintainer; no human reviewed it
yet.

- Goal: make the trials' results readable outside the journal, in step with every public
  surface, with the test conditions next to every number and the attack result stated exactly.
- `docs/agent-trials-results.md`: isolation, query time, read and write, the attack table, the
  Letta table, the sandbox findings, the bugs, limitations and how to reproduce. Its attack table
  has the columns "Successful attacks", "Blocked by the server's path check", "Blocked by Linux
  file permissions" and "Allowed, nothing written outside"; 2025.3.28's directory-link attempt,
  an unrelated error, is a footnote there instead of a refusal by the server.
- Site: `agent-trials.html` and `pt/agent-trials.html`, generated by
  `scripts/site-journey.py` and linked from the journey pages' navigation; a milestone of
  2026-12-14 and a sentence in the status page's Users row; both pages in `sitemap.xml`.
- README, `docs/status.md` (both languages), `docs/testing.md`, `docs/README.md`, `CHANGELOG.md`
  point to the page; FAQ 6 notes the Landlock limit found again here (`site/faq.html`
  regenerated).
- In this journal: the attack table's column "Escaped" renamed, with the dated correction note
  under scenario 1b.
- Checks: `make lint` passed (shellcheck, SPDX, `STEPS_FILTER_PASS`),
  `scripts/check-retired-claims.sh` printed `RETIRED_CLAIMS_OK`, `scripts/site-faq.py --check`
  matched, `scripts/check-site.py` passed (14 pages), `scripts/site-journey.py` regenerated with
  no drift, `git diff --check` clean. No test was run: no number changed. No retired-claims
  entry was needed: no stated fact stopped being true.
- Outside the repository, not changed here: the post on professional networks (a draft waits for
  the merge), the GitHub discussions that list results, and an issue for path B and the
  `QUERY3`-under-Landlock question, if the maintainer wants them tracked.

## Addendum, 2026-12-17: the sandbox scenario on x86_64

Goal: the open point above, the sandbox shapes on x86_64, where Codex's seccomp filter is built as
the product builds it. Calendar time, not effort: 19:45 to 20:30 Brasília time.

- Host: the Mac mini (x86-64, Debian 13, 8 CPUs, KVM on the hardware, no nested KVM), everything
  pinned to CPUs 0-3. Tree: the batch's integration tree (journal 0345), exported with `git
  archive`. Installed on that host only, as `bench/agent-trials/README.md` says: bubblewrap
  0.12.0, python3-seccomp 2.6.0 (libseccomp 2.6.0), Python 3.13.5, Node 24.24.0 (checked against
  the release's SHASUMS256.txt), the three `server-filesystem` versions with `--ignore-scripts`,
  `mcp` 2.3.0. Guest kernel: 7.3.4 built by `kernel-build.sh` (`KERNEL_BUILD_PASS`), 2 CPUs,
  3 GB, `lsm capability,landlock`.
- Command: `REPS=20 REPS_BIG=5 LREPS=10 taskset -c 0-3 sh bench/agent-trials/host-run.sh
  ~/e13/kcache/linux-7.3.4 ~/e13/out-x86 x86 sandbox`, about 4 minutes per run.
- First run (20:16 to 20:20): `TRIAL_SANDBOX_DONE`, exit 0, but `bind-in` failed with `bwrap:
  execvp /opt/e13/venv/bin/python: No such file or directory`. The shape linked `/bin`, `/lib` and
  `/sbin` into its minimal root but not `/lib64`, where x86-64's ELF interpreter
  (`/lib64/ld-linux-x86-64.so.2`) lives; s390x's is under `/lib`, so it passed there. A harness
  defect, not a MoobFS one. Fix: `sandbox_trial.py` adds `--symlink usr/lib64 /lib64` to
  `bind-in` when `/usr/lib64` exists.
- Second run with the fix (20:25 to 20:28): exit 0, and every shape gave the same result as on
  s390x (the table above): `QUERY2` named 10 paths in `none`, `claude-srt`, `claude-srt-seccomp`,
  `codex-bwrap`, `codex-landlock`, `landlock-subtree` and `bind-in`, 5 in `claude-srt-denyread`
  and 9 in `claude-srt-denyread-file`; under `landlock-subtree`, `open()` read 5 of 10 while
  `QUERY2` named all 10 and `QUERY3` returned the five secret values (the path-LSM limit,
  ADR-0053); `bind-in` worked with `team` absent and `info` reporting `mounted: false`; writes to
  `team` were refused by the sandbox; the uid-0 refusal and the failed mount in a user namespace
  (exit 32) were unchanged. The uid boundary held in every shape.
- Codex's network filter (`codex-bwrap-seccomp-s390x`, a name kept from the first run): on x86_64
  the filter allows `socketpair(AF_UNIX)`, unlike the s390x reproduction, but `moobfs.mcp` still
  does not start under it. Cause, checked with probes under the filter: it denies the `sendto`
  system call, which glibc's `send()` uses on x86-64 (`sendmsg` is allowed); asyncio wakes its
  loop from another thread by sending one byte on a socket pair and ignores the error, so the
  loop never wakes, and the MCP SDK's stdio transport reads in a worker thread, so `initialize`
  is never answered (`asyncio.to_thread(time.sleep, 0.1)` alone hangs under the filter). Same
  outcome as on s390x, different cause; it concerns any asyncio server under that filter, not
  MoobFS. Whether `moobfs.mcp` should avoid that wake-up path is left for later; nothing changed.
- Guest console: no BUG, Oops, WARNING or call trace; the kernel has no sanitizer by design.
- Results and logs stay on the host in `~/e13/out-x86/` (second run) and `~/e13/out-x86-run1/`.

Changes: the `bind-in` fix; `docs/agent-trials-results.md` and the site page (`site-journey.py`)
state the x86_64 run; the old wordings are in `docs/retired-claims.txt`. Checks: `python3 -m
py_compile` on the script, `make lint`, `scripts/check-retired-claims.sh`, `scripts/check-site.py`.
