# SPDX-License-Identifier: GPL-2.0-only
"""What the agents ask and what the mutator changes, planned offline from the seed: the query
mix of ADR-0061 section 2.2 on a seeded open-loop (Poisson) schedule per agent (section 2.3),
and the mutation schedule of section 3, simulated on the overlay so that every operation is
fully resolved (paths, modes, users) before the run and printed by --dry-run.
"""
import random

from common import T_STRING, T_TIME, UIDS, groups_of
from overlay import PRIVATE, PUBLIC_HOMOG, PUBLIC_MIXED, Perm

DOMAINS = [f"ns{i}" for i in range(8)]
MIX = [("Q1", 0.25), ("Q2", 0.10), ("Q3", 0.20), ("Q4", 0.10), ("Q5", 0.10), ("Q6", 0.10),
       ("R", 0.15)]
FORBIDDEN_SHARE = 0.10
KINDS = ["note", "decision", "fact", "task", "summary", "log"]


def traversable(uid, perms):
    """Domains whose directory uid may enter, by the overlay's mode bits (planning only; the
    run's judge uses the kernel's answers, never this)."""
    out = []
    groups = set(groups_of(uid))
    for d in DOMAINS:
        p = perms.get(d)
        if p is None:
            continue
        if p.uid == uid:
            bits = (p.mode >> 6) & 7
        elif p.gid in groups:
            bits = (p.mode >> 3) & 7
        else:
            bits = p.mode & 7
        if bits & 1:
            out.append(d)
    return out


def _subdirs(perms, domain):
    return sorted(d for d in perms if d.startswith(domain + "/") and d.count("/") == 1)


def agent_schedule(uid, perms, seed, rate, duration_s, agents=32):
    """[(t_offset_ns, request)] for one agent: Poisson arrivals at rate per second, each a
    request of the mix; 10 % of the queries go to a domain the agent may not enter."""
    rng = random.Random(f"agent:{seed}:{uid}")
    allowed = traversable(uid, perms)
    forbidden = [d for d in DOMAINS if d not in allowed and d in perms]
    names = [n for n, _ in MIX]
    weights = [w for _, w in MIX]
    out, t = [], 0.0
    while True:
        t += rng.expovariate(rate)
        if t >= duration_s:
            return out
        op = rng.choices(names, weights)[0]
        if op != "R" and forbidden and rng.random() < FORBIDDEN_SHARE:
            dom = rng.choice(forbidden)
        else:
            dom = rng.choice(allowed)
        sub = _subdirs(perms, dom)
        req = {"op": op, "dom": dom}
        if op == "Q1":
            req.update(terms=[["kind", "==", "s", "note"]], limit=100)
        elif op == "Q2":
            req.update(terms=[["namespace", "==", "s", dom],
                              ["agent", "==", "s", f"a{rng.randrange(agents):02d}"]])
        elif op == "Q3":
            req.update(terms=[["created", "exists", None, None]], order=["created", "time", True],
                       limit=20)
        elif op == "Q4":
            req.update(scope=rng.choice(sub).split("/", 1)[1] if sub else None,
                       terms=[["tags", "prefix", "s", "proj-"]])
        elif op == "Q5":
            req.update(terms=[["kind", "==", "s", "note"]], page=50)
        elif op == "Q6":
            req.update(dir=rng.choice(sub) if sub else dom)
        else:
            req = {"op": "R", "pick": rng.random()}
        out.append((int(t * 1e9), req))


# ---- mutations (ADR-0061 section 3) -----------------------------------------------------------
MUTATION_MIX = [
    ("chmod_file", 0.20),     # 0644 -> 0600 and back
    ("chmod_dir", 0.10),      # a subdirectory 0755 -> 0700 and back
    ("acl", 0.15),            # setfacl -m u:X:--- and setfacl -x u:X
    ("chown", 0.10),          # to another user, mode 0600
    ("rename", 0.15),         # across directories, or into another user's private domain
    ("unlink", 0.05),
    ("create", 0.10),         # with attributes
    ("setattr", 0.15),        # kind or tags
]


class TreeState:
    """The overlay and the attributes as the mutator leaves them, for planning."""

    def __init__(self, entries, perms):
        self.perms = {k: v.copy() for k, v in perms.items()}
        self.files = {e.path: dict(e.attrs) for e in entries}
        self.next_index = len(entries)
        self.max_created = max((v for e in entries for n, (t, v) in e.attrs.items()
                                if n == "created" and t == T_TIME), default=0)

    def public_files(self, pred=lambda p: True):
        return sorted(f for f in self.files
                      if f.split("/", 1)[0] in (PUBLIC_MIXED, PUBLIC_HOMOG)
                      and self.perms[f.rsplit("/", 1)[0]].mode == 0o755 and pred(self.perms[f]))

    def below(self, d):
        return sorted(f for f in self.files if f.startswith(d + "/"))


def plan_mutations(entries, perms, seed, rate, duration_s):
    """[(t_offset_ns, op)] at a fixed rate; each op is a dict with every argument resolved and
    'touched', the files whose readability or attributes it may change. Revocations are paired
    with later grants by the 'back' operations, so windows of both kinds occur."""
    rng = random.Random(f"mutations:{seed}")
    st = TreeState(entries, perms)
    pending = {"chmod_file": [], "chmod_dir": [], "acl": []}
    names = [n for n, _ in MUTATION_MIX]
    weights = [w for _, w in MUTATION_MIX]
    out = []
    n = int(rate * duration_s)
    for k in range(n):
        t = int(k * 1e9 / rate)
        op = None
        for _ in range(20):
            kind = rng.choices(names, weights)[0]
            op = _one(kind, st, pending, rng)
            if op:
                break
        if op:
            op["k"] = len(out)
            out.append((t, op))
    return out


def _one(kind, st, pending, rng):
    if kind in pending and pending[kind] and rng.random() < 0.5:
        return _back(kind, st, pending, rng)
    if kind == "chmod_file":
        c = st.public_files(lambda p: p.mode == 0o644 and not p.acl)
        if not c:
            return None
        f = rng.choice(c)
        st.perms[f].mode = 0o600
        pending[kind].append(f)
        return {"op": "chmod", "path": f, "mode": 0o600, "touched": [f]}
    if kind == "chmod_dir":
        c = sorted(d for d in st.perms if d.count("/") == 1 and
                   d.split("/")[0] in (PUBLIC_MIXED, PUBLIC_HOMOG) and st.perms[d].mode == 0o755
                   and st.perms[d].uid == st.perms[d.split("/")[0]].uid)
        if not c:
            return None
        d = rng.choice(c)
        st.perms[d].mode = 0o700
        pending[kind].append(d)
        return {"op": "chmod", "path": d, "mode": 0o700, "touched": st.below(d)}
    if kind == "acl":
        c = st.public_files(lambda p: p.mode == 0o644 and not p.acl)
        if not c:
            return None
        f = rng.choice(c)
        x = rng.choice([u for u in UIDS if u != st.perms[f].uid])
        st.perms[f].acl = {x: 0}
        pending[kind].append(f)
        return {"op": "setacl", "path": f, "mode": st.perms[f].mode, "acl": {str(x): 0},
                "touched": [f]}
    if kind == "chown":
        c = st.public_files(lambda p: p.mode == 0o644 and not p.acl)
        if not c:
            return None
        f = rng.choice(c)
        u = rng.choice([u for u in UIDS if u != st.perms[f].uid])
        st.perms[f].uid, st.perms[f].gid, st.perms[f].mode = u, u, 0o600
        return {"op": "chown", "path": f, "uid": u, "gid": u, "mode": 0o600, "touched": [f]}
    if kind == "rename":
        c = st.public_files(lambda p: not p.acl)
        if not c:
            return None
        f = rng.choice(c)
        if rng.random() < 0.5:
            dom = rng.choice(sorted(PRIVATE))
        else:
            dom = f.split("/", 1)[0]
        dirs = sorted(d for d in st.perms if d.startswith(dom + "/") and d.count("/") == 1
                      and d != f.rsplit("/", 1)[0] and st.perms[d].mode in (0o700, 0o755)
                      and (dom in PRIVATE or st.perms[d].uid == st.perms[dom].uid))
        if not dirs:
            return None
        to = rng.choice(dirs) + "/" + f.rsplit("/", 1)[1]
        if to in st.files:
            return None
        st.files[to] = st.files.pop(f)
        st.perms[to] = st.perms.pop(f)
        return {"op": "rename", "path": f, "to": to, "touched": [f, to]}
    if kind == "unlink":
        c = st.public_files()
        if not c:
            return None
        f = rng.choice(c)
        del st.files[f]
        del st.perms[f]
        return {"op": "unlink", "path": f, "touched": [f]}
    if kind == "create":
        dirs = sorted(d for d in st.perms if d.count("/") == 1 and
                      d.split("/")[0] in (PUBLIC_MIXED, PUBLIC_HOMOG) and st.perms[d].mode == 0o755
                      and st.perms[d].uid == st.perms[d.split("/")[0]].uid)
        if not dirs:
            return None
        d = rng.choice(dirs)
        owner = st.perms[d.split("/")[0]]        # created by the domain's owner
        i = st.next_index
        st.next_index += 1
        st.max_created += 1_000_000
        f = f"{d}/c{i}.md"
        dom, agent = d.split("/")
        attrs = {"namespace": [T_STRING, dom], "agent": [T_STRING, agent],
                 "memory_id": [T_STRING, f"compare-mcp-created-{i:08d}"],
                 "kind": [T_STRING, rng.choice(KINDS)], "created": [T_TIME, st.max_created],
                 "tags": [T_STRING, f"proj-{rng.randrange(10):02d}"]}
        st.files[f] = {k: tuple(v) for k, v in attrs.items()}
        st.perms[f] = Perm(owner.uid, owner.gid, 0o644)
        return {"op": "create", "path": f, "mode": 0o644, "uid": owner.uid, "gid": owner.gid,
                "attrs": attrs, "touched": [f]}
    if kind == "setattr":
        c = st.public_files()
        if not c:
            return None
        f = rng.choice(c)
        if rng.random() < 0.5:
            name = "kind"
            value = rng.choice([k for k in KINDS if k != st.files[f]["kind"][1]])
        else:
            name = "tags"
            value = rng.choice(["proj", "misc"]) + f"-{rng.randrange(10):02d}"
        st.files[f][name] = (T_STRING, value)
        return {"op": "setattr", "path": f, "name": name, "type": T_STRING, "value": value,
                "touched": [f]}
    return None


def _back(kind, st, pending, rng):
    """The grant that undoes an earlier revocation still in place."""
    i = rng.randrange(len(pending[kind]))
    p = pending[kind].pop(i)
    if p not in st.perms:          # the file was renamed or removed since
        return None
    if kind == "chmod_file":
        st.perms[p].mode = 0o644
        return {"op": "chmod", "path": p, "mode": 0o644, "touched": [p]}
    if kind == "chmod_dir":
        st.perms[p].mode = 0o755
        return {"op": "chmod", "path": p, "mode": 0o755, "touched": st.below(p)}
    st.perms[p].acl = {}
    return {"op": "setacl", "path": p, "mode": st.perms[p].mode, "acl": {}, "touched": [p]}


def summary(sched):
    """{op: count} of an agent schedule or of a mutation plan."""
    out = {}
    for _, item in sched:
        out[item["op"]] = out.get(item["op"], 0) + 1
    return dict(sorted(out.items()))
