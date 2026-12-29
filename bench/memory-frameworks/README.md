# Agent memory frameworks on two back ends (ADR-0064, accepted 2026-12-29): phase 0

This is the prototype series of [ADR-0064](../../docs/decisions/0064-memory-frameworks-on-two-back-ends.md),
recorded in journal [0386](../../docs/history/0386-memory-frameworks-two-back-ends.md). It runs
the same multi-user memory scenario on two back ends of one framework:

- **app**: the framework's default store, where isolation is an application filter;
- **moobfs**: the framework's store on a MoobFS mount, where the kernel decides permission.

It writes [ADR-0061](../../docs/decisions/0061-use-driven-comparison-harness.md)'s run-directory
format, so that harness's judge counts leaks, misses, windows and latency. Once pull request 274
is on `main`, the series moves into `bench/compare-mcp/` (ADR-0064 §6). Every result here is
exploratory.

| File | What it does |
| --- | --- |
| `scenario.py` | Identities (ADR-0061's), spaces and their two layouts (contract and realistic), seeded memories, agents' schedules, the mutation plan, the policy oracle, and each event's realization on both back ends. |
| `lg_backends.py` | The LangGraph store's back ends. `AppBackend`: any `BaseStore`, with an authorization function checked on every call. `MoobBackend`: `MoobStore` through one helper per uid. `DictStore`: a stand-in for the offline tests only. |
| `helper.py` | One helper process per uid for `MoobBackend`: store calls on the mount, permission changes, and the lower-kernel oracle. |
| `memfw.py` | `plan --dry-run`, `run` (sequential in phase 0), `repolicy` (judge a run against the scenario's policy), `letta-plan`. |
| `letta_layout.py` | Letta Code's MemFS layout for several users, Letta's own selection (walk, read, parse), and the attributes an adapter would set. |
| `test_memfw.py` | Offline tests. When `CMCP_DIR` or `../compare-mcp` holds ADR-0061's `judge.py`, the exported run is also judged by it. |
| `host-smoke.sh`, `guest-smoke.sh` | A smoke of the MoobFS back end in a virtme-ng guest. |
| `config-langgraph.md` | The LangGraph configuration page: versions, and the document behind each choice. |

## Running

Offline, anywhere:

```sh
python3 -I bench/memory-frameworks/test_memfw.py
python3 -I bench/memory-frameworks/memfw.py plan --series realistic --dry-run
python3 -I bench/memory-frameworks/memfw.py run --fast /tmp/memfw-app      # stand-in store
```

The app back end with LangGraph needs a venv that has `langgraph` and
`langgraph-checkpoint-sqlite`:

```sh
python bench/memory-frameworks/memfw.py run --store inmemory --scale S1 --duration 20 OUT
python bench/memory-frameworks/memfw.py run --store sqlite --series realistic --scale S1 --duration 20 OUT
```

The MoobFS back end needs a guest, from the repository root on a host with KVM, virtme-ng and
the guest kernel of `bench/agent-trials/kernel-build.sh`. Do not use the host's shared VM lock
or CPUs without the host's rules:

```sh
MEMFW_PY=$HOME/memfw/venv/bin/python MEMFW_ARGS="--scale S1 --duration 20 --agents 8" \
    sh bench/memory-frameworks/host-smoke.sh ~/e13/kcache/linux-7.3.4 ~/memfw/smoke1
python3 -I bench/memory-frameworks/memfw.py repolicy ~/memfw/smoke1/run-contract ~/memfw/smoke1/policy-contract
```

Then judge each run directory with ADR-0061's judge:

```sh
python3 -I -c 'import sys; sys.path.insert(0, "bench/compare-mcp"); import judge; print(judge.judge(sys.argv[1]))' RUN
```

## Reading the results

- **Oracle.** On the app back end, the oracle is the scenario's policy. On MoobFS it is the
  lower kernel, and `repolicy` gives a second judgement against the policy. That second
  judgement is what counts the events MoobFS cannot express: an item restriction lost on
  update, or a member's own files lost with the member.
- **Sequential runs.** Phase 0's runs are sequential, so no request overlaps a mutation.
  Windows are therefore not measured (no probers), and latencies include each back end's own
  plumbing.
