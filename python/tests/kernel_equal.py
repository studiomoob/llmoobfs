#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library's two backends against each other on a mounted layer (ROADMAP C5).

Run as root on a dedicated test machine or VM, with moobfs_layer mounted at MNT over LOWER with
domain_depth=1:

    python3 python/tests/kernel_equal.py MNT LOWER

Builds a seeded random corpus in two domains through the mount (every type, missing and invalid
attributes, raw values, heterogeneous files, hard links, subdirectories, a directory with
attributes, written on the lower since the layer refuses them), then for random requests compares the kernel's answer (QUERY2 with small pages,
and QUERY2_BATCH) with the scan of the same directory through the mount and the scan of the
lower directory without the module. Unordered answers are compared as sets, ordered ones in
order. For a quarter of the requests, also asks up to four attributes' values (QUERY3, raw and
through Domain) and compares them with getxattr of the lower's files. Repeats a part as the
domain's owner, checks that another uid gets PermissionError
from both backends, and mounts a second layer over LOWER-refusal with index_build_work=1024 to
check a refused query. Then the scoped queries of roadmap E14 (spec-query-v2 section 4.7,
journal 0361), through moobfs.Scope and the MCP server's scoped mode: see scoped_checks().
Prints MOOBFS_PYLIB_SCOPED_PASS and MOOBFS_PYLIB_PASS, or MOOBFS_PYLIB_FAIL and the first
difference.
"""
import errno
import os
import random
import subprocess
import sys
from datetime import datetime, timezone

if not os.environ.get("MOOBFS_TEST_INSTALLED"):   # else test the installed package
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import moobfs  # noqa: E402
import moobfs.mcp as srv  # noqa: E402   (the Memory class; the MCP SDK is not needed)
from moobfs import Order, Term  # noqa: E402
from moobfs import query as q  # noqa: E402
from moobfs import scan  # noqa: E402
from moobfs import scope as sm  # noqa: E402

OWNER, OTHER, GROUP = 2001, 2002, 2100
SEED, FILES, REQUESTS, BATCHES = 1, 600, 400, 60
KINDS = ["note", "fact", "task", "nota", "é", "日本", ""]
NAMES = ["kind", "n", "score", "flag", "t", "tag"]


def value_for(rng, name):
    if name in ("kind", "tag"):
        base = rng.choice(KINDS)
        return base + (rng.choice(["", "-a", "-b", "x"]) if name == "tag" else "")
    if name == "n":
        return rng.choice([rng.randint(-50, 50), rng.choice([-2**63, 2**63 - 1, 0])])
    if name == "score":
        return rng.choice([rng.uniform(-10, 10), -0.0, 0.0, float("inf"), float("-inf"), 1.5])
    if name == "flag":
        return rng.random() < 0.5
    return datetime.fromtimestamp(rng.randint(-10**6, 2 * 10**9), timezone.utc)


def build(rng, mnt, lower, seen):
    dom = os.path.join(mnt, "alice")
    os.mkdir(dom, 0o700)
    os.chown(dom, OWNER, OWNER)
    os.mkdir(os.path.join(dom, "sub"), 0o700)
    os.chown(os.path.join(dom, "sub"), OWNER, OWNER)
    os.mkdir(os.path.join(dom, "sub", "deeper"), 0o700)
    os.chown(os.path.join(dom, "sub", "deeper"), OWNER, OWNER)
    team = os.path.join(mnt, "team")
    os.mkdir(team)
    os.chown(team, 0, GROUP)
    os.chmod(team, 0o2770)
    for d in (dom, team):
        for i in range(FILES // 2):
            where = d if d == team or i % 5 else os.path.join(d, rng.choice(["sub", "sub/deeper"]))
            attrs = {n: value_for(rng, n) for n in NAMES if rng.random() < 0.7}
            for k, v in attrs.items():
                seen.setdefault(k, []).append(v)
            if rng.random() < 0.1:
                attrs["blob"] = b"raw bytes"
            if not attrs:
                attrs = {"kind": "note"}
            p = moobfs.publish(where, f"m{i:04d}.json", b"{}", attrs, domain=d)
            r = rng.random()
            low = os.path.join(lower, os.path.relpath(p, mnt))   # the layer refuses these
            if r < 0.04:
                os.setxattr(low, "user.moob.n", b"\x02\x00")         # wrong size: not indexed
            elif r < 0.07:
                os.setxattr(low, "user.moob.kind", b"\x01\xff")      # not UTF-8
            elif r < 0.10:
                os.chmod(p, 0o200 if d == dom else 0o604)           # heterogeneous
            elif r < 0.12:
                os.link(p, os.path.join(d, f"link{i:04d}"))          # two names
    os.setxattr(os.path.join(dom, "sub"), "user.moob.kind", b"\x01note")   # a directory
    os.setxattr(dom, "user.moob.kind", b"\x01note")                     # the domain itself
    return [dom, team]


def random_term(rng, seen):
    name = rng.choice(NAMES) if rng.random() < 0.95 else "missing"
    op = rng.choice(["==", "==", "<", "<=", ">", ">=", "prefix", "exists"])
    if op == "exists":
        return Term(name, op)
    if op == "prefix":
        return Term(name, op, rng.choice(KINDS)[:1], missing_ok=rng.random() < 0.2)
    pool = seen.get(name)
    v = rng.choice(pool) if pool and rng.random() < 0.85 else value_for(rng, rng.choice(NAMES))
    if rng.random() < 0.05:
        v = rng.choice([1, 1.0, "1", True])                          # a type the name may not have
    return Term(name, op, v, missing_ok=rng.random() < 0.2)


def random_request(rng, seen):
    n = rng.choices([0, 1, 2, 3, 4], weights=[15, 45, 28, 8, 4])[0]
    terms = [random_term(rng, seen) for _ in range(n)]
    order = None
    if rng.random() < 0.4 or not terms:
        name, kind = rng.choice([("n", "int64"), ("score", "double"), ("t", "time"),
                                 ("kind", "string"), ("tag", "string")])
        if rng.random() < 0.15:
            kind = rng.choice(["int64", "double", "time", "string"])   # often a type it lacks
        order = Order(name, kind, rng.random() < 0.5)
    if order is None and all(t.missing_ok for t in terms):
        terms[0] = Term(terms[0].name, "exists")
    return terms, order


def norm(answers, order):
    pairs = [(m.path, m.ino) for m in answers]
    return pairs if order is not None else sorted(pairs)


def compare(dom, lower_dom, requests, page):
    fd = os.open(dom, os.O_RDONLY | os.O_DIRECTORY)
    try:
        mounted, lowered = scan.candidates(dom), scan.candidates(lower_dom)
        for terms, order in requests:
            k = norm(q.kernel_query(fd, terms, order, page=page), order)
            s = norm(scan.run(mounted, terms, order), order)
            lo = norm(scan.run(lowered, terms, order), order)
            if not k == s == lo:
                return f"{dom}: {q.describe(terms, order)}: kernel {k[:5]}... scan {s[:5]}... lower {lo[:5]}..."
    finally:
        os.close(fd)
    return None


def norm_values(answers, order):
    rows = [(m.path, m.ino, tuple(sorted(m.values.items()))) for m in answers]
    return rows if order is not None else sorted(rows)


def compare_values(dom, lower_dom, requests, page, rng):
    """QUERY3 (spec-query-v2 section 4.6): the kernel's values, raw and through Domain, equal
    getxattr of the same files read by the scan of the lower directory. Returns the difference,
    or None, and the number of QUERY3 calls."""
    calls = 0
    fd = os.open(dom, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for i, (terms, order) in enumerate(requests):
            if i % 4:
                continue
            names = rng.sample(NAMES + ["nobody"], rng.randint(1, 4))
            stats = {}
            raw = q.kernel_query3(fd, terms, names, order, page=page, stats=stats)
            calls += stats.get("query3_calls", 0)
            d = moobfs.Domain(dom, backend="kernel")
            k = norm_values(d.query(*terms, order=order, values=names), order)
            lo = norm_values(moobfs.Domain(lower_dom, backend="scan").query(
                *terms, order=order, values=names), order)
            plain = norm(q.kernel_query(fd, terms, order, page=page), order)
            if [(p, n) for p, n, _ in norm_values(raw, order)] != plain:
                return f"{dom}: {q.describe(terms, order)}: QUERY3 answers differ from QUERY2", calls
            if d.query3 is not True or k != lo:
                diff = next((a, b) for a, b in zip(k + [None], lo + [None]) if a != b)
                return (f"{dom}: {q.describe(terms, order)} values {names}: kernel {diff[0]} "
                        f"getxattr {diff[1]}"), calls
    finally:
        os.close(fd)
    return None, calls


def compare_batches(dom, lower_dom, batches):
    for reqs in batches:
        k = moobfs.Domain(dom, backend="kernel").batch(reqs)
        s = scan.scan_batch(lower_dom, reqs)
        for (terms, order), a, b in zip(reqs, k, s):
            if norm(a, order) != norm(b, order):
                return f"batch {dom}: {q.describe(terms, order)}"
    return None


def as_uid(uid, gids, fn):
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        msg = b"ok"
        try:
            os.setgroups(gids)
            os.setgid(gids[0])
            os.setuid(uid)
            msg = (fn() or "ok").encode()
        except BaseException as err:              # noqa: BLE001 - reported to the parent
            msg = f"error {type(err).__name__}: {err}".encode()
        os.write(w, msg[:4000])
        os._exit(0)
    os.close(w)
    out = os.read(r, 4096).decode()
    os.close(r)
    os.waitpid(pid, 0)
    return out


def refusal(mnt, lower):
    """A domain too large for index_build_work=1024 (the minimum, ADR-0020): QueryRefused by
    default, the scan's answer with on_refusal="scan"."""
    low, top = lower.rstrip("/") + "-refusal", mnt.rstrip("/") + "-refusal"
    big = os.path.join(low, "big")
    os.makedirs(big, 0o700)
    os.makedirs(top, exist_ok=True)
    for i in range(3000):
        moobfs.publish(big, f"f{i:05d}", b"", {"n": i % 10})
    subprocess.run(["mount", "-t", "moobfs_layer", "-o",
                    f"lower={low},domain_depth=1,index_build_work=1024", "none", top], check=True)
    try:
        t = Term("n", "==", 3)
        try:
            moobfs.Domain(os.path.join(top, "big")).query(t)
            return "the kernel answered; the domain was meant to exceed the build work"
        except moobfs.QueryRefused:
            pass
        d = moobfs.Domain(os.path.join(top, "big"), on_refusal="scan")
        got = sorted(m.path for m in d.query(t))
        if d.last_backend != "scan" or got != sorted(m.path for m in scan.scan_query(big, [t])) \
                or len(got) != 300:
            return f"on_refusal=scan gave {len(got)} answers from {d.last_backend}"
    finally:
        subprocess.run(["umount", top], check=False)
    return None


def rebase(answers, prefix):
    """The answers of the unscoped query on the domain that lie below prefix ("" for the domain
    itself), with paths relative to it: what a scoped query must return (spec-query-v2 4.7)."""
    out = []
    for m in answers:
        if m.path is None or not m.path.startswith(prefix):
            continue
        out.append(type(m)(m.path[len(prefix):], *m[1:]))
    return out


def expect_errno(fn, cls, code):
    try:
        fn()
    except cls as err:
        return None if err.errno == code else f"errno {err.errno}, not {code}"
    except Exception as err:          # noqa: BLE001 - reported
        return f"{type(err).__name__}: {err}"
    return f"no {cls.__name__}"


LIBRARY_READS = [0]      # results whose values the library read below a scope


def scoped_equal(dom, rel, requests, batches, rng):
    """Scope(dom/rel) against the unscoped kernel answer on dom filtered below rel: QUERY2
    with pages 7 and 4096, QUERY3 values, QUERY2_BATCH, and find paged by its cursor."""
    prefix = rel + "/" if rel else ""
    fd = os.open(dom, os.O_RDONLY | os.O_DIRECTORY)
    sc = moobfs.Scope(os.path.join(dom, rel) if rel else dom)
    calls = nonempty = 0
    reads = LIBRARY_READS
    try:
        for terms, order in requests:
            want = norm(rebase(q.kernel_query(fd, terms, order), prefix), order)
            nonempty += bool(want)
            for page in (7, 4096):
                got = norm(q.kernel_query(sc.fd, terms, order, page=page, scoped=True), order)
                calls += 1
                if got != want:
                    return (f"scope {rel!r} page {page}: {q.describe(terms, order)}: scoped "
                            f"{got[:5]} unscoped below it {want[:5]}"), calls, nonempty
            if sc.query(*terms, order=order) and sc.last_backend != "kernel":
                return f"scope {rel!r}: answered by {sc.last_backend}", calls, nonempty
        for i, (terms, order) in enumerate(requests[::8]):
            names = rng.sample(NAMES + ["nobody"], rng.randint(1, 4))
            want = norm_values(rebase(q.kernel_query3(fd, terms, names, order), prefix), order)
            got = norm_values(sc.query(*terms, order=order, values=names), order)
            if got != want or sc.query3 is not True:
                return f"scope {rel!r} values {names}: {q.describe(terms, order)}", calls, nonempty
            # the library's own read below the scope (openat2 where offered, device and inode
            # checked, review finding R5) gives the index's values for unchanged files
            for r in sc.query(*terms, order=order, values=names)[:5]:
                if r.incomplete:
                    continue
                mine = sc._read_values(r.path, r.ino, names)
                if mine.values != r.values:
                    return (f"scope {rel!r}: values read below the scope {mine.values} differ "
                            f"from QUERY3's {r.values} for {r.path}"), calls, nonempty
                reads[0] += 1
        for reqs in batches[:20]:
            want = q.kernel_batch(fd, reqs)
            got = sc.batch(reqs)
            for (terms, order), a, b in zip(reqs, got, want):
                if norm(a, order) != norm(rebase(b, prefix), order):
                    return f"scope {rel!r} batch: {q.describe(terms, order)}", calls, nonempty
        for terms, order in requests[:60]:
            if order is None:
                continue
            whole = sc.find(*terms, order=order)
            pages, cursor = [], None
            for _ in range(1000):
                pg = sc.find(*terms, order=order, limit=5, cursor=cursor)
                pages.extend(pg.results)
                cursor = pg.cursor
                if cursor is None:
                    break
            want = [(m.path, m.ino) for m in rebase(q.kernel_query(fd, terms, order), prefix)]
            if [(m.path, m.ino) for m in pages] != [(m.path, m.ino) for m in whole.results] \
                    or [(m.path, m.ino) for m in whole.results] != want:
                return f"scope {rel!r} find pages: {q.describe(terms, order)}", calls, nonempty
    finally:
        sc.close()
        os.close(fd)
    return None, calls, nonempty


def scoped_cursors(dom):
    """A kernel cursor is bound to its scope and to the flag (ESTALE elsewhere), and find's
    cursor to its Scope (ValueError on the domain)."""
    t = [Term("n", "exists")]
    sub, deeper = os.path.join(dom, "sub"), os.path.join(dom, "sub", "deeper")
    fd = os.open(dom, os.O_RDONLY | os.O_DIRECTORY)
    with moobfs.Scope(sub) as s1, moobfs.Scope(deeper) as s2:
        try:
            got, cur = q.kernel_page(s1.fd, t, limit=1, scoped=True)
            if cur is None:
                return "the scope's first page of one was the last: too few files below sub"
            for label, call in (
                    ("on the domain without the flag", lambda: q.kernel_page(fd, t, cursor=cur)),
                    ("on the domain with the flag",
                     lambda: q.kernel_page(fd, t, cursor=cur, scoped=True)),
                    ("on another scope", lambda: q.kernel_page(s2.fd, t, cursor=cur, scoped=True))):
                bad = expect_errno(call, OSError, errno.ESTALE)
                if bad:
                    return f"the scope's cursor {label}: {bad}"
            _, dcur = q.kernel_page(fd, t, limit=1)
            bad = expect_errno(lambda: q.kernel_page(s1.fd, t, cursor=dcur, scoped=True), OSError,
                               errno.ESTALE)
            if bad:
                return f"the domain's cursor on the scope: {bad}"
            pg = s1.find(*t, order=Order("n", "int64"), limit=1)
            if pg.cursor is None:
                return "find on the scope gave no cursor"
            try:
                moobfs.Domain(dom, backend="kernel").find(*t, order=Order("n", "int64"), limit=1,
                                                          cursor=pg.cursor)
                return "the scope's find cursor was accepted by the domain"
            except ValueError:
                pass
        finally:
            os.close(fd)
    return None


def scoped_errors(mnt, lower, dom):
    """ENOTTY on a directory a scoped query cannot be issued on, ENOENT on a removed scope;
    an older module (GET_INFO without the flag) refused before any query."""
    for path in (mnt, os.path.join(lower, os.path.basename(dom), "sub")):
        with moobfs.Scope(path) as sc:
            bad = expect_errno(lambda: sc.query(Term("kind", "exists")), moobfs.ScopeUnsupported,
                               errno.ENOTTY)
            if bad:
                return f"{path}: {bad}"
    gone = os.path.join(dom, "gone")
    os.mkdir(gone)
    with moobfs.Scope(gone) as sc:
        sc.check()
        os.rmdir(gone)
        bad = expect_errno(lambda: sc.query(Term("kind", "exists")), moobfs.ScopeRemoved,
                           errno.ENOENT)
        if bad:
            return f"a removed scope: {bad}"
    with moobfs.Scope(os.path.join(dom, "sub"), info={"flags": moobfs._uapi.FLAG_DOMAINS}) as sc:
        bad = expect_errno(lambda: sc.query(Term("kind", "exists")), moobfs.ScopeUnsupported,
                           errno.ENOTTY)
        if bad or sc.stats["query2_calls"]:
            return f"an older module's GET_INFO: {bad or 'a query was sent'}"
    return None


def scoped_tree(mnt):
    """A domain its owner lets others search but not list (0711), with notes/ (0755),
    mid/ (0711) holding inner/ (0755), and mine/ (0755) owned by OTHER: files in each."""
    d = os.path.join(mnt, "scoped")
    os.mkdir(d, 0o711)
    os.chown(d, OWNER, OWNER)
    os.chmod(d, 0o711)
    for rel, owner, mode in (("notes", OWNER, 0o755), ("mid", OWNER, 0o711),
                             ("mid/inner", OWNER, 0o755), ("mine", OTHER, 0o755)):
        p = os.path.join(d, rel)
        os.mkdir(p)
        os.chown(p, owner, owner)
        os.chmod(p, mode)
        for i in range(12):
            moobfs.publish(p, f"f{i:02d}.md", b"x", {"kind": "note", "n": i}, domain=d)
    return d


def scoped_permissions(d):
    """As OTHER: the domain cannot be listed (PermissionError unscoped); notes/ answers as root's
    scoped answer, detected by GET_INFO on the mount root, reached through the search-only
    domain (review finding R8, journal 0361), and by the probe once the mount root itself may
    not be read; inner/, below a directory OTHER may only search, EACCES (decision of
    2026-12-18); mine/, its own, EACCES once it takes read away from itself."""
    t = Term("kind", "exists")
    with moobfs.Scope(os.path.join(d, "notes")) as sc:
        want = sorted((m.path, m.ino) for m in sc.query(t))
    if len(want) != 12:
        return f"root's scoped answer on notes has {len(want)} files, not 12"

    def other():
        bad = expect_errno(lambda: moobfs.Domain(d, backend="kernel").query(t), PermissionError,
                           errno.EACCES)
        if bad:
            return f"unscoped on the domain: {bad}"
        with moobfs.Scope(os.path.join(d, "notes")) as sc:
            got = sorted((m.path, m.ino) for m in sc.query(t))
            if got != want or sc.detected != "get_info":
                return f"notes as another uid: {len(got)} answers, detected {sc.detected}"
        with moobfs.Scope(os.path.join(d, "mid", "inner")) as sc:
            bad = expect_errno(lambda: sc.query(t), PermissionError, errno.EACCES)
            if bad:
                return f"inner, below a search-only directory: {bad}"
        with moobfs.Scope(os.path.join(d, "mine")) as sc:
            if len(sc.query(t)) != 12:
                return "mine: not its 12 files"
            os.chmod(os.path.join(d, "mine"), 0o311)
            bad = expect_errno(lambda: sc.query(t), PermissionError, errno.EACCES)
            os.chmod(os.path.join(d, "mine"), 0o755)
            if bad:
                return f"mine without read: {bad}"
        return None
    got = as_uid(OTHER, [OTHER], other)
    if got != "ok":
        return got

    def other_probe():
        with moobfs.Scope(os.path.join(d, "notes")) as sc:
            got = sorted((m.path, m.ino) for m in sc.query(t))
            if got != want or sc.detected != "probe":
                return (f"notes as another uid, mount root not readable: {len(got)} answers, "
                        f"detected {sc.detected}")
        return None
    mnt = os.path.dirname(d)
    mode = os.stat(mnt).st_mode & 0o7777
    os.chmod(mnt, 0o711)
    try:
        got = as_uid(OTHER, [OTHER], other_probe)
    finally:
        os.chmod(mnt, mode)
    return None if got == "ok" else got


def scoped_mcp(mnt, d):
    """The MCP server's scoped mode (the Memory class, without the SDK): its answers are the
    Scope's; a rename after start does not move it; a scope through a link is refused."""
    t = [{"name": "kind", "op": "exists"}]
    m = srv.Memory(mnt, scope="scoped/notes")
    try:
        first = sorted(x["path"] for x in m.query(None, t, limit=4096)["matches"])
        if len(first) != 12 or m.read(None, first[0])["content"] != "x":
            return f"the scoped server answered {first}"
        os.rename(os.path.join(d, "notes"), os.path.join(d, "notes2"))
        os.mkdir(os.path.join(d, "notes"))
        moobfs.publish(os.path.join(d, "notes"), "decoy.md", b"y", {"kind": "note"}, domain=d)
        m.write(None, "after.md", "z", {"kind": "note"})
        again = sorted(x["path"] for x in m.query(None, t, limit=4096)["matches"])
        if again != sorted(first + ["after.md"]):
            return f"after the rename the server answered {again}"
        if not os.path.exists(os.path.join(d, "notes2", "after.md")):
            return "the write after the rename did not land in the renamed scope"
    finally:
        m.close()
    os.symlink("notes2", os.path.join(d, "ln"))
    try:
        srv.Memory(mnt, scope="scoped/ln")
        return "a scope through a symbolic link was accepted"
    except SystemExit:
        pass
    return None


def scoped_checks(mnt, lower, doms, requests, batches):
    """Roadmap E14 through the library (journal 0361): returns (difference or None, summary)."""
    if not moobfs.scope_supported(moobfs.get_info(mnt)):
        return "GET_INFO has no MOOB_FLAG_QUERY_SCOPED", ""
    calls = 0
    nonempty = {}
    for rel in ("sub", "sub/deeper", ""):
        diff, n, ne = scoped_equal(doms[0], rel, requests[:150], [], random.Random(SEED + 7))
        calls += n
        nonempty[rel or "."] = ne
        if diff:
            return diff, ""
    diff, n, _ = scoped_equal(doms[0], "sub", requests[150:200], batches, random.Random(SEED + 8))
    calls += n
    if diff:
        return diff, ""
    if LIBRARY_READS[0] < 10:
        return f"only {LIBRARY_READS[0]} results' values read below a scope: too weak", ""
    if nonempty["sub"] < 30:
        return f"only {nonempty['sub']} requests have answers below sub: too weak", ""
    for fn, args in ((scoped_cursors, (doms[0],)), (scoped_errors, (mnt, lower, doms[0]))):
        diff = fn(*args)
        if diff:
            return diff, ""
    d = scoped_tree(mnt)
    for fn in (scoped_permissions, lambda d_: scoped_mcp(mnt, d_)):
        diff = fn(d)
        if diff:
            return diff, ""
    return None, (f"{calls} scoped QUERY2 calls on sub, sub/deeper and the domain (requests with "
                  f"answers: {nonempty}) equal the unscoped answer below the scope, with values, "
                  "batches and find pages; cursors bound to the scope (ESTALE, ValueError); "
                  f"values of {LIBRARY_READS[0]} results read by the library below the scope "
                  f"(openat2 used: {sm._openat2_works}) equal QUERY3's; "
                  "ENOTTY, ENOENT and an older module's GET_INFO raise the typed errors; another "
                  "uid queries notes/ of a 0711 domain (detected by GET_INFO through the search-only "
                  "domain, and by the probe when the mount root may not be read), gets EACCES below a "
                  "search-only directory and on a scope without read; the MCP scoped server "
                  "follows its descriptor across a rename and refuses a scope through a link")


def main():
    mnt, lower = sys.argv[1], sys.argv[2]
    if os.geteuid() != 0 or not moobfs.layer_mounted(mnt):
        print(f"MOOBFS_PYLIB_FAIL: run as root with the layer mounted at {mnt}")
        return 1
    info = moobfs.get_info(mnt)
    if info["domain_depth"] != 1 or not moobfs.usable_info(info):
        print(f"MOOBFS_PYLIB_FAIL: needs domain_depth=1 and the index on (flags {info['flags']:#x})")
        return 1
    rng = random.Random(SEED)
    seen = {}
    doms = build(rng, mnt, lower, seen)
    lows = [os.path.join(lower, os.path.basename(d)) for d in doms]
    requests = [random_request(rng, seen) for _ in range(REQUESTS)]
    batches = [[random_request(rng, seen) for _ in range(rng.randint(1, 8))]
               for _ in range(BATCHES)]
    projected = 0
    for dom, low in zip(doms, lows):
        for page in (7, 4096):
            diff = compare(dom, low, requests, page)
            if diff:
                print(f"MOOBFS_PYLIB_FAIL: page {page}: {diff}")
                return 1
        for page in (7, 4096):
            diff, calls = compare_values(dom, low, requests, page, random.Random(SEED + page))
            projected += calls
            if diff:
                print(f"MOOBFS_PYLIB_FAIL: values, page {page}: {diff}")
                return 1
        diff = compare_batches(dom, low, batches)
        if diff:
            print(f"MOOBFS_PYLIB_FAIL: {diff}")
            return 1
    cands = scan.candidates(doms[0])
    nonempty = sum(1 for t, o in requests if scan.run(cands, t, o))
    if nonempty < REQUESTS // 2:
        print(f"MOOBFS_PYLIB_FAIL: only {nonempty} of {REQUESTS} requests have answers: too weak")
        return 1
    got = as_uid(OWNER, [OWNER], lambda: compare(doms[0], lows[0], requests[:100], 7))
    if got != "ok":
        print(f"MOOBFS_PYLIB_FAIL: as the owner: {got}")
        return 1
    got = as_uid(OWNER, [OWNER, GROUP], lambda: compare(doms[1], lows[1], requests[:100], 7))
    if got != "ok":
        print(f"MOOBFS_PYLIB_FAIL: as a team member: {got}")
        return 1

    def denied():
        seen = []
        for backend in ("kernel", "scan"):
            try:
                moobfs.Domain(doms[0], backend=backend).query(Term("kind", "exists"))
                seen.append(f"{backend} answered")
            except PermissionError:
                pass
        return "; ".join(seen) or None
    got = as_uid(OTHER, [OTHER], denied)
    if got != "ok":
        print(f"MOOBFS_PYLIB_FAIL: another uid: {got}")
        return 1
    got = refusal(mnt, lower)
    if got:
        print(f"MOOBFS_PYLIB_FAIL: refusal: {got}")
        return 1
    auto = moobfs.Domain(doms[0])
    auto.query(Term("kind", "exists"))
    if auto.last_backend != "kernel":
        print("MOOBFS_PYLIB_FAIL: auto did not use the kernel on the mount")
        return 1
    if projected < REQUESTS // 4:
        print(f"MOOBFS_PYLIB_FAIL: only {projected} QUERY3 calls: the values were not asked")
        return 1
    diff, summary = scoped_checks(mnt, lower, doms, requests, batches)
    if diff:
        print(f"MOOBFS_PYLIB_FAIL: scoped: {diff}")
        return 1
    print(f"MOOBFS_PYLIB_SCOPED_PASS: {summary}")
    print(f"MOOBFS_PYLIB_PASS: {REQUESTS} requests ({nonempty} with answers in alice) x 2 domains"
          f" x pages 7 and 4096, {BATCHES} batches: kernel = scan through the mount = scan of the"
          " lower; owner and team member agree; another uid refused by both; a refused query"
          f" raises QueryRefused or is answered by the scan; values of {projected} QUERY3 calls"
          " equal getxattr; scoped queries as MOOBFS_PYLIB_SCOPED_PASS says")
    return 0


if __name__ == "__main__":
    sys.exit(main())
