#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library's query forms (moobfs.forms: In, Or, more than four terms, Not, the ordered merge
and its cursor; journal 0341) against a brute-force oracle on a mounted layer.

Run as root on a dedicated test machine or VM, with moobfs_layer mounted at MNT over LOWER with
domain_depth=1:

    python3 python/tests/forms_equal.py MNT LOWER

Builds a seeded corpus in two domains through the mount (an owner's, 0700, and a team's, 2770),
with ties on the order attribute, a second type under the same name, heterogeneous files and hard
links (which the kernel does not index). The oracle is independent of moobfs.forms: the walk of
the lower directory with the kernel's indexing rules (moobfs.scan.candidates) and, for each
random expression, every candidate that satisfies one of its conjunctions, sorted by (value,
inode) or by inode. For each expression, Domain.find on the kernel (every page followed by its
cursor, limits 1 to 10, kernel pages of 3 and of 4096 results) must equal the oracle, each file
once, and every result must be in the kernel's own answer to one of the conjunctions' first four
terms (the library only removes). The scan backend over the lower must agree too. Repeated as the
domain's owner, as a team member (who gets PermissionError on the owner's domain), and as another
uid (refused on both). Prints MOOBFS_FORMS_PASS, or MOOBFS_FORMS_FAIL and the first difference.

Two modes (journal 0341, addendum of 2026-12-15). "full" is the run above: 150 expressions, the
first 60 again as the owner and as the team member, limits none, 1 (first 40), 3 and 10, kernel
pages of 3 for every ordered expression, the scan backend paged by 5 (it walks the lower again
for every page). Under a sanitizer kernel that took about 2.5 hours. "reduced" keeps the oracle
comparison of every result, the uid refusals and paged ordered runs, and drops what multiplied
the time: 40 expressions, the first 15 as the owner and the member, limits none and 10 (no
limit 1), kernel pages of 3 for the first 10 ordered expressions, and one unpaged scan per
expression. MOOBFS_FORMS_MODE=full or reduced chooses; without it the mode is reduced when the
running kernel's /proc/config.gz enables KASAN, KMSAN or KCSAN, and full otherwise. vm/suite.sh
sets reduced under the sanitizer harness (vm/kasan-guest.sh) unless the variable is already set.
"""
import os
import random
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "src"))
sys.path.insert(0, HERE)

import moobfs  # noqa: E402
from moobfs import In, Not, Or, Order, Term, Value  # noqa: E402
from moobfs import forms  # noqa: E402
from moobfs import query as q  # noqa: E402
from moobfs import scan  # noqa: E402
from kernel_equal import as_uid  # noqa: E402

OWNER, MEMBER, OTHER, GROUP = 2001, 2003, 2002, 2100
SEED, FILES = 3, 500
# per mode: expressions as root, of which the first uid_exprs again as the owner and the member;
# limits of every ordered expression; limit 1 for the first limit1 of them; kernel pages of 3 for
# the first kpage3 ordered ones; the scan backend's page (None: one walk per expression)
PLANS = {
    "full": {"exprs": 150, "uid_exprs": 60, "limits": (None, 3, 10), "limit1": 40,
             "kpage3": 150, "scan_limit": 5},
    "reduced": {"exprs": 40, "uid_exprs": 15, "limits": (None, 10), "limit1": 0,
                "kpage3": 10, "scan_limit": None},
}
SANITIZERS = ("CONFIG_KASAN=y", "CONFIG_KMSAN=y", "CONFIG_KCSAN=y")


def sanitizer_kernel(config="/proc/config.gz"):
    """Whether the running kernel's configuration enables a sanitizer; False if unreadable."""
    import gzip
    try:
        with gzip.open(config, "rt") as f:
            return any(line.strip() in SANITIZERS for line in f)
    except OSError:
        return False


def mode(environ=os.environ, sanitized=sanitizer_kernel):
    """The run's mode: MOOBFS_FORMS_MODE if set, else reduced on a sanitizer kernel."""
    m = environ.get("MOOBFS_FORMS_MODE", "")
    if m:
        if m not in PLANS:
            raise ValueError(f"MOOBFS_FORMS_MODE must be one of {sorted(PLANS)}, not {m!r}")
        return m
    return "reduced" if sanitized() else "full"
KINDS = ["rule", "decision", "fact", "note", "task", "é"]


def attrs_for(rng):
    a = {}
    if rng.random() < 0.9:
        a["kind"] = rng.choice(KINDS)
    if rng.random() < 0.85:
        a["updated_at"] = Value.time_ns(rng.randint(0, 60) * 10**9)    # many ties
    if rng.random() < 0.1:
        a["updated_at"] = rng.randint(0, 9)                             # another type
    if rng.random() < 0.7:
        a["n"] = rng.randint(-5, 5)
    if rng.random() < 0.5:
        a["pinned"] = rng.random() < 0.5
    if rng.random() < 0.6:
        a["project"] = rng.choice(["p1", "p2", "p10", ""])
    if rng.random() < 0.3:
        a["expires_at"] = datetime.fromtimestamp(rng.randint(0, 100), timezone.utc)
    return a or {"kind": "note"}


def corpus_plan(rng):
    """What build makes, drawn from rng in build's order: (domain 0 or 1, i, attrs, action), the
    action None (an indexed file), "chmod" (heterogeneous) or "link" (a second name)."""
    for d in (0, 1):
        for i in range(FILES // 2):
            attrs = attrs_for(rng)
            r = rng.random()
            yield d, i, attrs, "chmod" if r < 0.04 else "link" if r < 0.07 else None


def build(rng, mnt):
    dom = os.path.join(mnt, "forms-a")
    os.mkdir(dom, 0o700)
    os.chown(dom, OWNER, OWNER)
    os.mkdir(os.path.join(dom, "sub"), 0o700)
    os.chown(os.path.join(dom, "sub"), OWNER, OWNER)
    team = os.path.join(mnt, "forms-t")
    os.mkdir(team)
    os.chown(team, 0, GROUP)
    os.chmod(team, 0o2770)
    for k, i, attrs, action in corpus_plan(rng):
        d = (dom, team)[k]
        where = os.path.join(d, "sub") if d == dom and i % 4 == 0 else d
        p = moobfs.publish(where, f"m{i:04d}", b"", attrs, domain=d)
        if action == "chmod":
            os.chmod(p, 0o200 if d == dom else 0o604)     # heterogeneous: not indexed
        elif action == "link":
            os.link(p, os.path.join(d, f"link{i:04d}"))    # two names: not indexed
    return [dom, team]


def rand_term(rng):
    name = rng.choice(["kind", "updated_at", "n", "pinned", "project", "expires_at"])
    ops = {"kind": ["==", "prefix", "exists", ">="], "project": ["==", "prefix", "exists"],
           "pinned": ["==", "exists"]}.get(name, ["==", "<", ">=", "exists"])
    op = rng.choice(ops)
    if op == "exists":
        return Term(name, op)
    v = {"kind": lambda: rng.choice(KINDS) if op != "prefix" else rng.choice(["r", "d", "n"]),
         "project": lambda: rng.choice(["p1", "p", ""]),
         "pinned": lambda: rng.random() < 0.5,
         "n": lambda: rng.randint(-5, 5),
         "updated_at": lambda: Value.time_ns(rng.randint(0, 60) * 10**9),
         "expires_at": lambda: datetime.fromtimestamp(rng.randint(0, 100), timezone.utc)}[name]()
    return Term(name, op, v, missing_ok=rng.random() < 0.15 and op != "prefix")


def rand_conj(rng):
    """One conjunction for find (Term, In, Not) and its expansion into plain conjunctions."""
    parts = [rand_term(rng) for _ in range(rng.choice([0, 1, 1, 2, 3, 5, 6]))]
    if rng.random() < 0.6 or not parts:
        parts.append(In("kind", rng.sample(KINDS, rng.randint(1, 5))))
    if rng.random() < 0.3:
        parts.append(Not(rand_term(rng)))
    exp = [[]]
    for p in parts:
        exp = [e + [t] for e in exp for t in p.terms] if isinstance(p, In) else [e + [p] for e in exp]
    return parts, exp


def rand_expression(rng):
    conjs = [rand_conj(rng) for _ in range(rng.choice([1, 1, 2, 3]))]
    where = conjs[0][0] if len(conjs) == 1 else [Or(*[c[0] for c in conjs])]
    order = None
    if rng.random() < 0.75:
        order = rng.choice([Order("updated_at", "time", True), Order("updated_at", "time"),
                            Order("n", "int64", rng.random() < 0.5),
                            Order("project", "string", rng.random() < 0.5),
                            Order("updated_at", "int64", True)])
    return where, [e for c in conjs for e in c[1]], order


def oracle(cands, exp, order):
    hits = [c for c in cands if any(all(t.matches(c[2].get(t.name)) for t in cj) for cj in exp)]
    if order is None:
        return [(os.fsdecode(c[0]), c[1]) for c in sorted(hits, key=lambda c: c[1])]
    hits = [c for c in hits if c[2].get(order.name) is not None
            and c[2][order.name].type == order.type]
    hits.sort(key=lambda c: (q.sort_key(c[2][order.name]), c[1]), reverse=order.descending)
    return [(os.fsdecode(c[0]), c[1]) for c in hits]


def follow(call, limit):
    """Every page of a find, by its cursor."""
    out, cursor = [], None
    for _ in range(10000):
        p = call(cursor)
        if limit is not None and len(p.results) > limit:
            raise AssertionError(f"a page of {len(p.results)} results for limit {limit}")
        out.extend((m.path, m.ino) for m in p.results)
        if p.cursor is None:
            return out
        cursor = p.cursor
    raise AssertionError("the cursor did not end")


def compare(dom, low, exprs, plan=PLANS["full"]):
    """None, or the first difference; also counts what was checked."""
    cands = scan.candidates(low)
    d = moobfs.Domain(dom, backend="kernel")
    s = moobfs.Domain(low, backend="scan")
    fd = os.open(dom, os.O_RDONLY | os.O_DIRECTORY)
    stats = {"exprs": 0, "nonempty": 0, "results": 0, "pages": 0}
    try:
        for i, (where, exp, order) in enumerate(exprs):
            try:
                conjs = forms.normalize(where, order)
            except ValueError:
                continue
            want = oracle(cands, exp, order)
            limits = [None] if order is None else \
                list(plan["limits"]) + ([1] if i < plan["limit1"] else [])
            for limit in limits:
                got = follow(lambda c: d.find(*where, order=order, limit=limit, cursor=c), limit)
                if got != want:
                    return f"{dom}: {where} {q.describe([], order) if order else ''} limit {limit}: " \
                           f"kernel {got[:4]}... ({len(got)}) oracle {want[:4]}... ({len(want)})", stats
                stats["pages"] += 1 if limit is None else max(1, -(-len(want) // limit))
            if order is not None and i < plan["kpage3"]:
                got = follow(lambda c: forms.kernel_find(d, fd, conjs, order, 4, c, None, 3), 4)
                if got != want:
                    return f"{dom}: {where} kernel pages of 3: {got[:4]} oracle {want[:4]}", stats
            scan_limit = None if order is None else plan["scan_limit"]
            got = follow(lambda c: s.find(*where, order=order, limit=scan_limit, cursor=c), None)
            if got != want:
                return f"{dom}: {where}: scan {got[:4]} oracle {want[:4]}", stats
            if len({ino for _, ino in want}) != len(want):
                return f"{dom}: {where}: a file twice in the oracle", stats
            kernel_inos = set()
            for c in conjs:
                kernel_inos.update(m.ino for m in q.kernel_query(fd, c.kernel, order))
            if not {ino for _, ino in want} <= kernel_inos:
                return f"{dom}: {where}: a result the kernel did not return", stats
            stats["exprs"] += 1
            stats["nonempty"] += bool(want)
            stats["results"] += len(want)
    finally:
        os.close(fd)
    return None, stats


def denied(doms):
    out = []
    for dom in doms:
        for backend in ("kernel", "scan"):
            try:
                moobfs.Domain(dom, backend=backend).find(In("kind", ["rule", "fact"]),
                                                         order=Order("updated_at", "time", True),
                                                         limit=3)
                out.append(f"{backend} answered on {dom}")
            except PermissionError:
                pass
    return "; ".join(out) or None


def main():
    mnt, lower = sys.argv[1], sys.argv[2]
    if os.geteuid() != 0 or not moobfs.layer_mounted(mnt):
        print(f"MOOBFS_FORMS_FAIL: run as root with the layer mounted at {mnt}")
        return 1
    try:
        name = mode()
    except ValueError as e:
        print(f"MOOBFS_FORMS_FAIL: {e}")
        return 1
    plan = PLANS[name]
    rng = random.Random(SEED)
    doms = build(rng, mnt)
    lows = [os.path.join(lower, os.path.basename(x)) for x in doms]
    exprs = [rand_expression(rng) for _ in range(plan["exprs"])]
    totals = []
    for dom, low in zip(doms, lows):
        diff, stats = compare(dom, low, exprs, plan)
        if diff:
            print(f"MOOBFS_FORMS_FAIL: as root: {diff}")
            return 1
        totals.append(stats)
    if totals[0]["exprs"] < plan["exprs"] * 2 // 3 or totals[0]["nonempty"] < totals[0]["exprs"] // 2:
        print(f"MOOBFS_FORMS_FAIL: too weak: {totals[0]}")
        return 1

    def as_owner():
        return compare(doms[0], lows[0], exprs[:plan["uid_exprs"]], plan)[0]

    def as_member():
        diff = compare(doms[1], lows[1], exprs[:plan["uid_exprs"]], plan)[0]
        return diff or denied(doms[:1])

    for who, uid, gids, fn in (("owner", OWNER, [OWNER], as_owner),
                               ("team member", MEMBER, [MEMBER, GROUP], as_member),
                               ("another uid", OTHER, [OTHER], lambda: denied(doms))):
        got = as_uid(uid, gids, fn)
        if got != "ok":
            print(f"MOOBFS_FORMS_FAIL: as {who}: {got}")
            return 1
    a, t = totals
    limits = ", ".join("none" if x is None else str(x)
                       for x in sorted(set(plan["limits"]) | ({1} if plan["limit1"] else set()),
                                       key=lambda x: -1 if x is None else x))
    print(f"MOOBFS_FORMS_PASS: {name} mode: {a['exprs']} + {t['exprs']} expressions (In, Or, up to"
          f" 7 terms, Not; {a['nonempty']} + {t['nonempty']} with answers, {a['results']} +"
          f" {t['results']} results, {a['pages']} + {t['pages']} pages) x limits {limits} and kernel"
          f" pages of 3 (first {min(plan['kpage3'], plan['exprs'])}): kernel = scan of the lower = brute-force oracle, each file once, every result in"
          " the kernel's own answer; owner and team member agree; the member and another uid"
          " refused where they have no access")
    return 0


if __name__ == "__main__":
    sys.exit(main())
