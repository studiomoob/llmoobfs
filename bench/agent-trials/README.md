# Agent-tool trials

Scripted trials of MoobFS with the kinds of tools it targets (journal
[0344](../../docs/history/0344-agent-tool-trials.md), proposed as roadmap item E13). No LLM, no
API key and no credential of anyone: each "agent" is a scripted sequence of MCP tool calls made
with the official MCP Python SDK client over stdio, and every server is started as the agent's
own uid. Everything runs as root inside a disposable virtme-ng guest; nothing here is meant
for a machine that matters.

| File | What it does |
| --- | --- |
| `guest.config`, `kernel-build.sh` | guest kernel: the 7.3.4 release pinned in `.github/workflows/kasan.yml`, virtme-ng's minimal config, namespaces, seccomp and Landlock on, no sanitizer (the trials measure latency) |
| `host-run.sh`, `guest.sh` | build the module, boot the guest with one fresh ext4 disk, run the steps |
| `trial_common.py` | identities, scripted MCP sessions, the corpus (markdown with front matter), the queries and the brute-force oracle |
| `mcp_trial.py` | scenario 1: two agents (uids 2001, 2002), four domains, the MoobFS MCP server and `@modelcontextprotocol/server-filesystem`: sessions, isolation against the oracle, latency |
| `cve_trial.py` | scenario 1b: the attack classes of CVE-2025-53110 and CVE-2025-53109 and a dangling link, against `moobfs.mcp` and three versions of the reference server |
| `letta_adapter.py`, `letta_trial.py` | scenario 2: Letta Code's memory layout, its front matter mapped to typed attributes, Letta's own selection against `QUERY2` |
| `sbx_exec.py`, `sbx_probe.py`, `sandbox_trial.py` | scenario 3: the MCP server and `QUERY2` inside bubblewrap, seccomp and Landlock shapes of Claude Code and Codex CLI |

## Preparing the host

On the test host (journal 0344 used the s390x LinuxONE instance), outside the repository:

```sh
sudo apt-get install nodejs npm bubblewrap python3-venv python3-dev libssl-dev python3-seccomp
sudo mkdir -p /opt/e13 && sudo chown "$USER" /opt/e13
# Node 24 (server-filesystem 2.x needs it): the official linux tarball, checked against SHASUMS256.txt
# into /opt/e13/node24
for v in 2.4.3 2025.7.1 2025.3.28; do
  mkdir -p /opt/e13/fs-$v && (cd /opt/e13/fs-$v && npm init -y >/dev/null &&
    PATH=/opt/e13/node24/bin:$PATH npm install --ignore-scripts @modelcontextprotocol/server-filesystem@$v)
done
python3 -m venv /opt/e13/venv && /opt/e13/venv/bin/pip install "mcp==2.3.0" ./python
chmod -R a+rX /opt/e13        # the test users start the servers from there
sh bench/agent-trials/kernel-build.sh ~/e13/kcache
```

`2025.3.28` is the last release before the fixes of both advisories (`2025.7.1`); its
`validatePath` compares with `startsWith` and, when `realpath` of a link's target fails its
check, falls back to the parent directory's check (read in `dist/index.js`).

## Running

```sh
REPS=20 REPS_BIG=5 LREPS=10 sh bench/agent-trials/host-run.sh ~/e13/kcache/linux-7.3.4 ~/e13/out full \
    sandbox cve letta200 letta2000 startup mcp100 mcp1000
```

`REPS` (default 60) and `REPS_BIG` (30, for 1000 files per domain) set the latency repetitions,
`LREPS` (20) those of scenario 2. Each step writes a JSON file in the output directory and
prints `TRIAL_*` lines; the console log is `console-TAG.log`.

## Reading the results

- Isolation: a *leak* is a path answered to a uid that cannot read it; a *miss* is a file the
  uid can read and that matches but was not answered. The one planted `0600` file in `team`
  is left out of `QUERY2` answers for everyone by the homogeneity rule (client contract §3); it
  is counted apart.
- Latency is the client-side round trip of one tool call over stdio, and for a logical
  operation the sum of its calls. The guest shares two host CPUs with other work: the numbers
  compare servers on the same run, not hosts.
- The attack round talks to the reference servers with plain JSON-RPC lines (`raw_call` in
  `trial_common.py`): the SDK 2.3 client refuses the tool list of `2025.3.28`, one of whose
  input schemas has no `"type"`.
- In the guest a Python server takes 10 to 20 s to start (nested KVM, two shared CPUs) and
  the Node server well under one: sessions are long-lived and latency is per call after start.
- The reference server has no attribute query and no delete tool. "Recent decisions" is
  emulated with `directory_tree` and `read_multiple_files`, the front matter parsed by the
  client.
