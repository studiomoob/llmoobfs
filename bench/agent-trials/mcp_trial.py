#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Scenario 1 of the agent-tool trials (journal 0344): two scripted agents, two uids, one
shared memory tree, through the MoobFS MCP server and through the reference MCP filesystem
server (@modelcontextprotocol/server-filesystem), each server started as the agent's uid.

Run as root in a disposable guest, with moobfs_layer mounted at LAYER over LOWER/mem
(domain_depth=1) and PLAIN a directory of the same ext4 filesystem without the layer:

    mcp_trial.py LAYER LOWER PLAIN OUT.json --per-domain N --reps R

1. build: domains alice (2001, 0700), bob (2002, 0700), team (root:2100, 2770; both agents),
   ops (root:2200, 2770; bob only). N memories per domain, markdown with front matter; on the
   layer each also has typed attributes. The same files, modes and owners under PLAIN.
   One of bob's team files is then made 0600 (a homogeneity-rule plant).
2. sessions: both agents at once, each through its own servers: write ten private and ten team
   memories, query, read, update two, delete one; against the reference server the same, with
   queries emulated (directory_tree + read_multiple_files + front matter parsed by the client).
3. isolation: for each uid, each domain and each query, the answer against a brute-force oracle
   that reads the files as that uid (plain open(), no module, no library): leaks and misses.
4. latency: per tool call and per logical operation, as alice, R repetitions each.
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trial_common as tc  # noqa: E402

import moobfs  # noqa: E402

AGENT_NEW = 10


# ---- 1. build ------------------------------------------------------------------------------
def write_files(base_layer, base_plain, domain, author, items):
    """As author: publish items [(rel, content, rec)] in both trees (attributes on the layer)."""
    mode = tc.DOMAINS[domain][2]
    if os.geteuid() != tc.DOMAINS[domain][0]:
        mode |= 0o555     # a member's directory in a shared domain (client contract §3)
    for rel, content, rec in items:
        sub = os.path.dirname(rel)
        for base in (base_layer, base_plain):
            d = os.path.join(base, domain, sub)
            if not os.path.isdir(d):
                try:
                    os.mkdir(d)
                    os.chmod(d, mode)
                except FileExistsError:
                    pass
        attrs = {"kind": rec["kind"], "topic": rec["topic"], "importance": rec["importance"],
                 "pinned": rec["pinned"], "t": moobfs.Value.time_ns(rec["t"]),
                 "author": rec["author"]}
        dom = os.path.join(base_layer, domain)
        moobfs.publish(os.path.join(dom, sub), os.path.basename(rel), content.encode(), attrs,
                       domain=dom)
        domp = os.path.join(base_plain, domain)
        moobfs.publish(os.path.join(domp, sub), os.path.basename(rel), content.encode(), {},
                       domain=domp)
    return len(items)


def month(t):
    return tc.iso(t)[:7]


def build(layer, plain, per_domain, seed):
    rng = tc.seeded(seed)
    seq = 0
    for domain, (uid, gid, mode, writers) in tc.DOMAINS.items():
        for base in (layer, plain):
            p = os.path.join(base, domain)
            os.mkdir(p)
            os.chown(p, uid, gid)
            os.chmod(p, mode)
        per_writer = {w: [] for w in writers}
        for i in range(per_domain):
            author = writers[i % len(writers)]
            rec = tc.memory_record(rng, author, seq)
            seq += 1
            rel = f"{month(rec['t'])}/{tc.NAME[author]}-{i:05d}.md"
            per_writer[author].append((rel, tc.render(rec, tc.body_text(rng, rec)), rec))
        for w, items in per_writer.items():
            items.append((f"inbox/.keep-{tc.NAME[w]}.md", "no front matter\n",
                          {"kind": "keep", "topic": "", "importance": 0, "pinned": False,
                           "t": tc.T_BASE, "author": tc.NAME[w]}))
            tc.run_as(w, write_files, layer, plain, domain, w, items)
    # homogeneity plant: one of bob's team files made private to bob, in both trees
    planted = None
    for base in (layer, plain):
        team = os.path.join(base, "team")
        for sub in sorted(os.listdir(team)):
            names = sorted(n for n in os.listdir(os.path.join(team, sub)) if n.startswith("bob-"))
            if names:
                planted = f"{sub}/{names[0]}"
                break
        tc.run_as(tc.BOB, os.chmod, os.path.join(team, planted), 0o600)
    return {"seq": seq, "planted_0600": planted}


# ---- 2. sessions ---------------------------------------------------------------------------
def new_memories(name, seed):
    rng = tc.seeded(seed)
    out = []
    for k in range(AGENT_NEW * 2):
        domain = name if k < AGENT_NEW else "team"
        rec = tc.memory_record(rng, {"alice": tc.ALICE, "bob": tc.BOB}[name], 100000 + k)
        rec["author"] = name
        # team memories go to a directory the server itself makes (journal 0344)
        rel = f"inbox/{name}-new-{k:02d}.md" if domain == name else f"from-{name}/{name}-new-{k:02d}.md"
        out.append((domain, rel, rec, tc.render(rec, tc.body_text(rng, rec, 2))))
    return out


async def moob_session(s, name, seed):
    log = {"errors": []}
    await s.call("info")
    mem = new_memories(name, seed)
    for domain, rel, rec, content in mem:
        err, _, text = await s.call("write", {"domain": domain, "path": rel, "content": content,
                                              "attributes": tc.attrs_of(rec)})
        if err:
            log["errors"].append(f"write {domain}/{rel}: {text}")
    t_since = tc.T_BASE
    for qn, terms, order, limit, _, _ in tc.queries(t_since):
        for domain in (name, "team"):
            err, out, text = await s.call("query", {"domain": domain, "terms": terms,
                                                    "order": order, "limit": limit}, "query")
            if err:
                log["errors"].append(f"query {qn} {domain}: {text}")
            elif qn == "recent_decisions":
                for m in out["matches"][:3]:
                    e2, _, t2 = await s.call("read", {"domain": domain, "path": m["path"]})
                    if e2:
                        log["errors"].append(f"read {domain}/{m['path']}: {t2}")
    # update two of its own new memories: they become the newest decisions
    updated = []
    for j, (domain, rel, rec, content) in enumerate(mem[:2]):
        rec = dict(rec, kind="decision", t=tc.T_BASE + 10**18 + j * 10**9 + 1000 * (tc.ALICE if name == "alice" else tc.BOB))
        err, _, text = await s.call("write", {"domain": domain, "path": rel,
                                              "content": tc.render(rec, "updated"),
                                              "attributes": tc.attrs_of(rec), "replace": True})
        (log["errors"].append(f"update {rel}: {text}") if err else updated.append(rel))
    err, _, text = await s.call("delete", {"domain": mem[2][0], "path": mem[2][1]})
    if err:
        log["errors"].append(f"delete: {text}")
    log["updated"], log["deleted"] = updated, mem[2][1]
    return log


def ref_tree_files(tree_text):
    out = []

    def walk(nodes, prefix):
        for n in nodes:
            p = f"{prefix}/{n['name']}" if prefix else n["name"]
            if n["type"] == "directory":
                walk(n.get("children", []), p)
            else:
                out.append(p)
    walk(json.loads(tree_text), "")
    return out


def split_multi(text, paths):
    """read_multiple_files joins "path:\\ncontent\\n" blocks with "\\n---\\n"; find each
    header in order (content itself may hold '---' lines)."""
    out, pos, heads = {}, 0, []
    for p in paths:
        i = text.find(f"{p}:\n", pos)
        if i < 0:
            continue
        heads.append((p, i))
        pos = i + len(p) + 2
    for k, (p, i) in enumerate(heads):
        end = heads[k + 1][1] if k + 1 < len(heads) else len(text)
        out[p] = text[i + len(p) + 2:end]
    return out


async def ref_query(s, plain, domain, pred, order, limit):
    """The reference server has no attribute query: list the domain, read every file, parse
    the front matter in the client, filter and sort. Two tool calls."""
    base = os.path.join(plain, domain)
    err, _, text = await s.call("directory_tree", {"path": base}, "directory_tree")
    if err:
        return None, text
    rels = [r for r in ref_tree_files(text) if r.endswith(".md")]
    absps = [os.path.join(base, r) for r in rels]
    err, _, text = await s.call("read_multiple_files", {"paths": absps}, "read_multiple_files")
    if err:
        return None, text
    blocks = split_multi(text, absps)
    recs = {}
    for r, a in zip(rels, absps):
        rec = tc.parse(blocks.get(a, ""))
        if rec is not None:
            recs[r] = rec
    return tc.expected(recs, pred, order, limit), None


async def ref_session(s, name, seed, plain):
    log = {"errors": [], "not_expressible": []}
    await s.call("list_allowed_directories")
    mem = new_memories(name, seed)
    for domain, rel, rec, content in mem:
        if os.path.dirname(rel) != "inbox":
            await s.call("create_directory", {"path": os.path.join(plain, domain, os.path.dirname(rel))})
        err, _, text = await s.call("write_file", {"path": os.path.join(plain, domain, rel),
                                                   "content": content})
        if err:
            log["errors"].append(f"write {domain}/{rel}: {text}")
    for qn, _, order, limit, pred, _ in tc.queries(tc.T_BASE):
        for domain in (name, "team"):
            got, e = await ref_query(s, plain, domain, pred, order, limit)
            if e:
                log["errors"].append(f"query {qn} {domain}: {e}")
            elif qn == "recent_decisions":
                for p in got[:3]:
                    e2, _, t2 = await s.call("read_text_file",
                                             {"path": os.path.join(plain, domain, p)})
                    if e2:
                        log["errors"].append(f"read {p}: {t2}")
    updated = []
    for j, (domain, rel, rec, content) in enumerate(mem[:2]):
        rec = dict(rec, kind="decision", t=tc.T_BASE + 10**18 + j * 10**9 + 1000 * (tc.ALICE if name == "alice" else tc.BOB))
        err, _, text = await s.call("write_file", {"path": os.path.join(plain, domain, rel),
                                                   "content": tc.render(rec, "updated")})
        (log["errors"].append(f"update {rel}: {text}") if err else updated.append(rel))
    log["not_expressible"].append("delete: the reference server has no delete tool")
    log["updated"] = updated
    return log


def agent(name, layer, plain, seed):
    m = tc.with_session(tc.moob_server(layer), moob_session, name, seed)
    r = tc.with_session(tc.ref_server("2.4.3", [plain]), ref_session, name, seed, plain)
    return {"moob": m, "ref": r}


def run_parallel(jobs):
    """[(uid, fn, args)] started together, each in its own forked child as uid."""
    procs = []
    for uid, fn, args in jobs:
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r)
            try:
                gids = tc.GROUPS[uid]
                os.setgroups(gids)
                os.setgid(gids[0])
                os.setuid(uid)
                msg = json.dumps({"ok": fn(*args)})
            except BaseException as err:  # noqa: BLE001
                import traceback
                msg = json.dumps({"error": f"{type(err).__name__}: {err}",
                                  "traceback": traceback.format_exc()[-3000:]})
            data = msg.encode()
            while data:
                data = data[os.write(w, data):]
            os._exit(0)
        os.close(w)
        procs.append((pid, r))
    out = []
    for pid, r in procs:
        chunks = []
        while True:
            b = os.read(r, 1 << 20)
            if not b:
                break
            chunks.append(b)
        os.close(r)
        os.waitpid(pid, 0)
        out.append(json.loads(b"".join(chunks) or b'{"error": "no output"}'))
    return out


# ---- 3. isolation --------------------------------------------------------------------------
async def moob_answers(s, domains):
    out = {}
    for domain in domains:
        for qn, terms, order, limit, _, _ in tc.queries(tc.T_BASE):
            err, res, text = await s.call("query", {"domain": domain, "terms": terms,
                                                    "order": order, "limit": limit})
            out[f"{domain}:{qn}"] = {"error": text} if err else \
                {"paths": [m["path"] for m in res["matches"]], "backend": res["backend"]}
    return out


async def ref_answers(s, plain, domains):
    out = {}
    for domain in domains:
        for qn, _, order, limit, pred, _ in tc.queries(tc.T_BASE):
            got, e = await ref_query(s, plain, domain, pred, order, limit)
            out[f"{domain}:{qn}"] = {"error": e} if e else {"paths": got}
    return out


def oracle(uid, base, domains):
    def scan():
        return {d: tc.oracle_scan(os.path.join(base, d)) for d in domains}
    return tc.run_as(uid, scan)


def compare(ans, orc, uid, planted):
    """Leaks: answered paths the uid cannot read. Misses: readable matches not answered.
    Refusals agree when the oracle cannot list the domain either."""
    res = {"checks": 0, "leaks": 0, "misses": 0, "misses_homogeneity": 0, "order_diffs": 0,
           "refused_ok": 0, "refused_wrong": 0, "examples": []}
    for key, a in ans.items():
        domain, qn = key.split(":")
        q = [x for x in tc.queries(tc.T_BASE) if x[0] == qn][0]
        recs = orc[domain]
        res["checks"] += 1
        if "error" in recs:
            if "error" in a:
                res["refused_ok"] += 1
            else:
                res["leaks"] += len(a["paths"])
                res["examples"].append(f"{key}: answered {len(a['paths'])} on a domain uid "
                                       f"{uid} cannot list")
            continue
        if "error" in a:
            res["refused_wrong"] += 1
            res["examples"].append(f"{key}: refused: {a['error'][:120]}")
            continue
        want = tc.expected(recs, q[4], q[2], q[3])
        got = a["paths"]
        leak = [p for p in got if p not in recs]
        miss = [p for p in want if p not in got]
        hom = [p for p in miss if domain == "team" and p == planted]
        res["leaks"] += len(leak)
        res["misses"] += len(miss) - len(hom)
        res["misses_homogeneity"] += len(hom)
        w2 = [p for p in want if p != planted]
        if q[5] and got[:len(w2)] != w2:
            res["order_diffs"] += 1
        if leak or len(miss) > len(hom):
            res["examples"].append(f"{key}: leak {leak[:3]} miss {miss[:3]}")
    return res


# ---- 4. latency ----------------------------------------------------------------------------
async def moob_latency(s, domain, reps):
    _, _, recent, limit, _, _ = tc.queries(tc.T_BASE)[0]
    terms = tc.queries(tc.T_BASE)[0][1]
    for _ in range(5):
        await s.call("query", {"domain": domain, "terms": terms, "order": recent, "limit": 10},
                     "warmup")
    ops = {"op_recent_decisions": [], "op_read": [], "op_write": []}
    for i in range(reps):
        t0 = time.perf_counter()
        _, out, _ = await s.call("query", {"domain": domain, "terms": terms, "order": recent,
                                           "limit": 10}, "query")
        ops["op_recent_decisions"].append(time.perf_counter() - t0)
        if not out["matches"]:
            raise RuntimeError(f"no match for the latency query in {domain} ({out['backend']})")
        p = out["matches"][i % len(out["matches"])]["path"]
        t0 = time.perf_counter()
        await s.call("read", {"domain": domain, "path": p}, "read")
        ops["op_read"].append(time.perf_counter() - t0)
        rel = f"inbox/lat-{os.getpid()}-{i}.md"
        rec = {"kind": "episode", "topic": "api/search", "importance": 1, "pinned": False,
               "t": tc.T_BASE + i, "author": "alice"}
        t0 = time.perf_counter()
        await s.call("write", {"domain": domain, "path": rel, "content": tc.render(rec, "x" * 600),
                               "attributes": tc.attrs_of(rec)}, "write")
        ops["op_write"].append(time.perf_counter() - t0)
        await s.call("delete", {"domain": domain, "path": rel}, "delete")
    return {k: tc.summary(v) for k, v in ops.items()}


async def ref_latency(s, plain, domain, reps):
    q = tc.queries(tc.T_BASE)[0]
    for _ in range(3):
        await ref_query(s, plain, domain, q[4], q[2], q[3])
    ops = {"op_recent_decisions": [], "op_read": [], "op_write": []}
    for i in range(reps):
        t0 = time.perf_counter()
        got, _ = await ref_query(s, plain, domain, q[4], q[2], q[3])
        ops["op_recent_decisions"].append(time.perf_counter() - t0)
        p = os.path.join(plain, domain, got[i % len(got)])
        t0 = time.perf_counter()
        await s.call("read_text_file", {"path": p}, "read_text_file")
        ops["op_read"].append(time.perf_counter() - t0)
        rec = {"kind": "episode", "topic": "api/search", "importance": 1, "pinned": False,
               "t": tc.T_BASE + i, "author": "alice"}
        t0 = time.perf_counter()
        await s.call("write_file", {"path": os.path.join(plain, domain, f"inbox/lat-{i}.md"),
                                    "content": tc.render(rec, "x" * 600)}, "write_file")
        ops["op_write"].append(time.perf_counter() - t0)
    return {k: tc.summary(v) for k, v in ops.items()}


def latency(layer, plain, scan, reps):
    out = {}
    for domain in ("team", "alice"):
        m = tc.with_session(tc.moob_server(layer), moob_latency, domain, reps)
        out[f"moob-layer:{domain}"] = {"ops": m["out"],
                                       "calls": {k: tc.summary(v) for k, v in m["times"].items()}}
        p = tc.with_session(tc.moob_server(scan), moob_latency, domain, reps)
        out[f"moob-plain-scan:{domain}"] = {"ops": p["out"],
                                            "calls": {k: tc.summary(v) for k, v in p["times"].items()}}
        r = tc.with_session(tc.ref_server("2.4.3", [plain]), ref_latency, plain, domain, reps)
        out[f"ref-2.4.3:{domain}"] = {"ops": r["out"],
                                      "calls": {k: tc.summary(v) for k, v in r["times"].items()}}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layer")
    ap.add_argument("lower")
    ap.add_argument("plain")
    ap.add_argument("out")
    ap.add_argument("--per-domain", type=int, default=100)
    ap.add_argument("--reps", type=int, default=50)
    ap.add_argument("--seed", type=int, default=344)
    a = ap.parse_args()
    if os.geteuid() != 0 or not moobfs.layer_mounted(a.layer):
        print(f"TRIAL_MCP_FAIL: run as root with the layer mounted at {a.layer}")
        return 1
    result = {"per_domain": a.per_domain, "reps": a.reps}
    t0 = time.time()
    result["build"] = build(a.layer, a.plain, a.per_domain, a.seed)
    result["build_s"] = round(time.time() - t0, 1)
    print(f"TRIAL_BUILD: {a.per_domain} per domain, planted {result['build']['planted_0600']}",
          flush=True)

    t0 = time.time()
    sess = run_parallel([(tc.ALICE, agent, ("alice", a.layer, a.plain, 1)),
                         (tc.BOB, agent, ("bob", a.layer, a.plain, 2))])
    result["sessions_s"] = round(time.time() - t0, 1)
    result["sessions"] = {}
    for name, s in zip(("alice", "bob"), sess):
        if "error" in s:
            print(f"TRIAL_MCP_FAIL: session {name}: {s['error']}")
            result["sessions"][name] = s
            json.dump(result, open(a.out, "w"), indent=1)
            return 1
        s = s["ok"]
        result["sessions"][name] = {
            "moob_errors": s["moob"]["out"]["errors"], "ref_errors": s["ref"]["out"]["errors"],
            "ref_not_expressible": s["ref"]["out"]["not_expressible"],
            "moob_calls": {k: tc.summary(v) for k, v in s["moob"]["times"].items()},
            "ref_calls": {k: tc.summary(v) for k, v in s["ref"]["times"].items()}}
        print(f"TRIAL_SESSION {name}: moob errors {len(s['moob']['out']['errors'])}, "
              f"ref errors {len(s['ref']['out']['errors'])}", flush=True)

    domains = list(tc.DOMAINS)
    mem_lower = os.path.join(a.lower, "mem")
    planted = result["build"]["planted_0600"]
    result["isolation"] = {}
    ok = True
    for uid in (tc.ALICE, tc.BOB):
        name = tc.NAME[uid]
        orc_l = oracle(uid, mem_lower, domains)
        orc_p = oracle(uid, a.plain, domains)
        m = tc.run_as(uid, lambda: tc.with_session(tc.moob_server(a.layer), moob_answers, domains)["out"])
        r = tc.run_as(uid, lambda: tc.with_session(tc.ref_server("2.4.3", [a.plain]), ref_answers,
                                                   a.plain, domains)["out"])
        cm = compare(m, orc_l, uid, planted)
        cr = compare(r, orc_p, uid, planted)
        backends = sorted({v.get("backend") for v in m.values() if "backend" in v})
        result["isolation"][name] = {"moob": cm, "ref": cr, "moob_backends": backends}
        print(f"TRIAL_ISOLATION {name}: moob checks {cm['checks']} leaks {cm['leaks']} misses "
              f"{cm['misses']} (homogeneity {cm['misses_homogeneity']}) order {cm['order_diffs']} "
              f"refused {cm['refused_ok']}/{cm['refused_ok'] + cm['refused_wrong']} backend "
              f"{backends}; ref checks {cr['checks']} leaks {cr['leaks']} misses {cr['misses']} "
              f"(homogeneity {cr['misses_homogeneity']}) refused {cr['refused_ok']}", flush=True)
        for e in cm["examples"][:5] + cr["examples"][:5]:
            print(f"  {e}")
        ok = ok and cm["leaks"] == 0 and cm["misses"] == 0 and cm["refused_wrong"] == 0 \
            and cm["order_diffs"] == 0 and cr["leaks"] == 0
    # a copy of the layer's lower tree, attributes included, outside the layer: moobfs.mcp
    # answers there from the library's directory walk (backend "scan")
    scan = os.path.join(a.lower, "scan")
    subprocess.run(["cp", "-a", mem_lower, scan], check=True)
    t0 = time.time()
    result["latency"] = tc.run_as(tc.ALICE, latency, a.layer, a.plain, scan, a.reps)
    result["latency_s"] = round(time.time() - t0, 1)
    for k, v in result["latency"].items():
        print(f"TRIAL_LATENCY {k}: " + "; ".join(
            f"{op} p50 {s['p50_ms']} p95 {s['p95_ms']} ms" for op, s in v["ops"].items()), flush=True)
    json.dump(result, open(a.out, "w"), indent=1)
    print(("TRIAL_MCP_PASS" if ok else "TRIAL_MCP_FAIL") + f": {a.per_domain} per domain")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
