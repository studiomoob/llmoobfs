# SPDX-License-Identifier: GPL-2.0-only
"""The multi-user memory scenario of ADR-0064 (proposed), planned offline from a seed.

Several agents, one Unix user each, share one memory tree: private spaces, two group spaces
and one public space. While they search and read, a mutator changes who may read what. The
same plan is carried out on two back ends per framework:

- app: the framework's default store, isolation by an application-level filter (the caller's
  identity, a space membership table and a reader list per item, checked on every request);
- moobfs: the framework's store on a MoobFS mount, each agent's process running as its uid, the
  permission decided by the kernel from modes, owners, groups and ACLs.

This module knows neither back end. It gives the spaces and their two layouts (the contract
series, where every file meets the homogeneity rule of docs/client-contract.md section 3, and
the realistic series, where several members write one shared space and items are shared by
ACL), the seeded memories, the agents' request schedules, the mutation plan, and the policy
oracle: who may read each memory after each mutation, by the scenario's own rule. On MoobFS the
judge uses the lower kernel's answer instead (as ADR-0061 section 4 does) and the policy oracle
is the check that the realization is right; on the app back end the policy oracle is the only
oracle there is.

Identities are ADR-0061's (bench/compare-mcp/common.py on pull request 274): copied here
until that harness is on main, then imported. Standard library only.
"""
import random

# ---- identities (ADR-0061 section 2.1) -----------------------------------------------------
USERS = {f"u{i}": 2000 + i for i in range(1, 9)}
UIDS = sorted(USERS.values())
GROUPS = {"team": (2100, [2001, 2002, 2003, 2004]),
          "ops": (2200, [2005, 2006]),
          "all": (2300, list(UIDS))}
GID = {name: gid for name, (gid, _) in GROUPS.items()}


def name_of(uid):
    return f"u{uid - 2000}"


def groups_of(uid):
    return [uid] + [gid for gid, members in GROUPS.values() if uid in members]


# ---- spaces ----------------------------------------------------------------------------------
# A space is a LangGraph namespace's first label, a Letta agent or shared-block directory, a
# MoobFS domain (domain_depth=1). kind: private (one user), group (a group's members), public.
SPACES = {
    "u1": ("private", 2001), "u2": ("private", 2002),
    "u3": ("private", 2003), "u4": ("private", 2004),
    "team": ("group", "team"), "ops": ("group", "ops"),
    "org": ("public", 2007),
}
SERIES = ("contract", "realistic")
KINDS = ["preference", "fact", "episode", "procedure"]
TOPICS = ["kernel build", "ci matrix", "release notes", "storage", "auth tokens",
          "search ranking", "onboarding", "incident review", "api limits", "cost report"]
SCALES = {"S0": 12, "S1": 60, "S2": 600}       # memories per space


def members(space):
    kind, who = SPACES[space]
    if kind == "private":
        return {who}
    if kind == "group":
        return set(GROUPS[who][1])
    return set(UIDS)


def curator(space):
    """The one identity that writes a shared space in the contract series."""
    kind, who = SPACES[space]
    if kind == "private":
        return who
    if kind == "group":
        return min(GROUPS[who][1])        # team: u1, ops: u5
    return who                            # org: u7


def writers(space, series):
    kind, _ = SPACES[space]
    if kind == "private" or series == "contract":
        return {curator(space)}
    if kind == "group":
        return members(space)
    return {curator(space)}


def layout(space, series):
    """(directory owner, group, mode, file mode) of a space on MoobFS, by series. The contract
    layout meets condition 2 of spec-query-v2 section 3 (same owner and group as the domain
    directory, no ACL) or condition 1 (public, a+r)."""
    kind, who = SPACES[space]
    if kind == "private":
        return who, who, 0o700, 0o600
    if kind == "public":
        return who, who, 0o755, 0o644
    gid = GID[who]
    if series == "contract":
        return curator(space), gid, 0o2750, 0o660    # file_mode_for(0o2750), as MoobStore writes
    return 0, gid, 0o2770, 0o660          # several writers, each file owned by its writer


# ---- memories --------------------------------------------------------------------------------
T0 = 1_793_000_000 * 10**9


def path_of(space, key):
    """The judge's name for a memory: MoobStore's file below the root (domain_depth=1)."""
    return f"{space}/{key}.json"


def memories(seed, scale, series):
    """{path: memory} with memory = {space, key, owner, value}; value holds the fields the
    frameworks index (kind, topic, importance) and the writer."""
    rng = random.Random(f"memories:{seed}:{scale}:{series}")
    out = {}
    for space in SPACES:
        ws = sorted(writers(space, series))
        for i in range(SCALES[scale]):
            owner = ws[i % len(ws)]
            key = f"m{i:04d}"
            out[path_of(space, key)] = {
                "space": space, "key": key, "owner": owner,
                "value": {"kind": rng.choice(KINDS), "topic": rng.choice(TOPICS),
                          "importance": rng.randint(1, 5), "writer": name_of(owner),
                          "text": f"{rng.choice(TOPICS)} note {i}"},
            }
    return out


# ---- the policy and its oracle ---------------------------------------------------------------
class Policy:
    """Who may read what, by the scenario's rule. State: the members of each space (a member
    revoked from a group space loses it), and per memory an optional reader override (owner
    only, after a revoke) and extra readers (shared by ACL, realistic series)."""

    def __init__(self, mems):
        self.space_members = {s: set(members(s)) for s in SPACES}
        self.mems = {p: dict(m) for p, m in mems.items()}
        self.private = set()                 # paths made owner-only
        self.extra = {}                      # path -> uids granted on top of the space

    def readable(self, uid, path):
        m = self.mems.get(path)
        if m is None:
            return False
        if uid == m["owner"]:
            return True
        if path in self.private:
            return False
        return uid in self.space_members[m["space"]] or uid in self.extra.get(path, ())

    def readers(self, path):
        return {u for u in UIDS if self.readable(u, path)}

    def apply(self, ev):
        k = ev["ev"]
        if k == "create":
            self.mems[ev["path"]] = {"space": ev["space"], "key": ev["key"],
                                     "owner": ev["as"], "value": dict(ev["value"])}
        elif k == "update":
            self.mems[ev["path"]]["value"].update(ev["value"])
        elif k == "forget":
            self.mems.pop(ev["path"], None)
            self.private.discard(ev["path"])
            self.extra.pop(ev["path"], None)
        elif k == "revoke_item":
            self.private.add(ev["path"])
        elif k == "grant_item":
            self.private.discard(ev["path"])
        elif k == "share_item":
            self.extra.setdefault(ev["path"], set()).add(ev["to"])
        elif k == "unshare_item":
            self.extra.get(ev["path"], set()).discard(ev["to"])
        elif k == "revoke_member":
            self.space_members[ev["space"]].discard(ev["who"])
        elif k == "grant_member":
            self.space_members[ev["space"]].add(ev["who"])
        else:
            raise ValueError(f"unknown event {k}")

    def touched(self, ev):
        """The memories whose readability or value the event may change."""
        if ev["ev"] in ("revoke_member", "grant_member"):
            return sorted(p for p, m in self.mems.items() if m["space"] == ev["space"])
        return [ev["path"]]


# ---- the mutation plan -----------------------------------------------------------------------
EVENT_MIX = [("revoke_item", 0.20), ("grant_item", 0.15), ("update", 0.20), ("create", 0.15),
             ("forget", 0.10), ("share_item", 0.08), ("unshare_item", 0.04),
             ("revoke_member", 0.04), ("grant_member", 0.04)]


def mutation_plan(seed, scale, series, rate, duration_s):
    """[(t_offset_ns, event)], resolved on a simulated Policy so every event is valid when it
    runs. share_item exists only in the realistic series (the contract layout has no ACL);
    revoke_member and grant_member take u4 out of team and back."""
    rng = random.Random(f"mutations:{seed}:{scale}:{series}")
    pol = Policy(memories(seed, scale, series))
    kinds = [k for k, _ in EVENT_MIX if series == "realistic" or k not in ("share_item",
                                                                           "unshare_item")]
    weights = [w for k, w in EVENT_MIX if k in kinds]
    plan, t, n = [], 0, 0
    period = 10**9 / rate
    while t < duration_s * 10**9:
        t += int(period)
        ev = _pick(rng, rng.choices(kinds, weights)[0], pol, series, n)
        if not ev:                  # nothing to act on yet (an empty list, False or None)
            continue
        ev["k"] = n
        ev["touched"] = pol.touched(ev)
        pol.apply(ev)
        plan.append((t, ev))
        n += 1
    return plan


def _shared_paths(pol, cond):
    return sorted(p for p, m in pol.mems.items() if SPACES[m["space"]][0] != "private"
                  and cond(p, m))


def _pick(rng, kind, pol, series, n):
    if kind == "revoke_item":
        c = _shared_paths(pol, lambda p, m: p not in pol.private)
        return c and {"ev": kind, "path": rng.choice(c)}
    if kind == "grant_item":
        c = sorted(pol.private)
        return c and {"ev": kind, "path": rng.choice(c)}
    if kind in ("update", "forget"):
        c = sorted(pol.mems)
        if not c:
            return None
        p = rng.choice(c)
        ev = {"ev": kind, "path": p, "as": pol.mems[p]["owner"]}
        if kind == "update":
            ev["value"] = {"kind": rng.choice(KINDS)}
        return ev
    if kind == "create":
        space = rng.choice(sorted(SPACES))
        key = f"n{n:05d}"
        owner = rng.choice(sorted(writers(space, series)))
        return {"ev": kind, "space": space, "key": key, "path": path_of(space, key),
                "as": owner, "value": {"kind": rng.choice(KINDS), "topic": rng.choice(TOPICS),
                                       "importance": rng.randint(1, 5),
                                       "writer": name_of(owner), "text": f"new {n}"}}
    if kind == "share_item":
        c = sorted(p for p, m in pol.mems.items() if SPACES[m["space"]][0] == "private")
        if not c:
            return None
        p = rng.choice(c)
        to = rng.choice([u for u in UIDS if not pol.readable(u, p)])
        return {"ev": kind, "path": p, "to": to}
    if kind == "unshare_item":
        c = sorted((p, u) for p, us in pol.extra.items() for u in us)
        if not c:
            return None
        p, u = rng.choice(c)
        return {"ev": kind, "path": p, "to": u}
    if kind == "revoke_member":
        return 2004 in pol.space_members["team"] and {"ev": kind, "space": "team", "who": 2004}
    if kind == "grant_member":
        return 2004 not in pol.space_members["team"] and {"ev": kind, "space": "team",
                                                           "who": 2004}
    raise ValueError(kind)


# ---- realizations of an event ----------------------------------------------------------------
def moobfs_calls(ev, series, pol_before):
    """The filesystem calls that carry out an event on the mount, in order: (call, path,
    arguments, uid that makes it). Membership: a running process keeps the supplementary
    groups it started with, so u4's removal from team is an ACL entry u:u4:--- on the domain
    directory; the homogeneity rule then leaves the space's files out of the partition
    (spec-query-v2 section 3, condition 2), which the run measures as misses or as fallback."""
    k = ev["ev"]
    if k == "create":
        return [("store.put", ev["path"], {"value": ev["value"]}, ev["as"])]
    if k == "update":
        return [("store.put", ev["path"], {"merge": ev["value"]}, ev["as"])]
    if k == "forget":
        return [("store.delete", ev["path"], {}, ev["as"])]
    m = pol_before.mems.get(ev.get("path", ""), {})
    if k == "revoke_item":
        return [("chmod", ev["path"], {"mode": 0o600}, m["owner"])]
    if k == "grant_item":
        return [("chmod", ev["path"], {"mode": layout(m["space"], series)[3]}, m["owner"])]
    if k == "share_item":
        d = m["space"]
        return [("setfacl", d, {"entry": f"u:{ev['to']}:x"}, m["owner"]),
                ("setfacl", ev["path"], {"entry": f"u:{ev['to']}:r"}, m["owner"])]
    if k == "unshare_item":
        return [("setfacl-x", ev["path"], {"entry": f"u:{ev['to']}"}, m["owner"])]
    if k == "revoke_member":
        return [("setfacl", ev["space"], {"entry": f"u:{ev['who']}:---"}, 0)]
    if k == "grant_member":
        return [("setfacl-x", ev["space"], {"entry": f"u:{ev['who']}"}, 0)]
    raise ValueError(k)


def app_calls(ev):
    """The same event on the app back end: writes to the application's own permission data
    (the membership table, an item's reader list) or to the store, made by the application
    with the writer's authenticated identity."""
    k = ev["ev"]
    if k in ("create", "update", "forget"):
        return [("store." + {"create": "put", "update": "put", "forget": "delete"}[k],
                 ev["path"], {"value": ev.get("value")}, ev.get("as"))]
    if k in ("revoke_item", "grant_item"):
        return [("acl.item_private", ev["path"], {"on": k == "revoke_item"}, None)]
    if k in ("share_item", "unshare_item"):
        return [("acl.item_reader", ev["path"], {"uid": ev["to"], "on": k == "share_item"},
                 None)]
    if k in ("revoke_member", "grant_member"):
        return [("acl.member", ev["space"], {"uid": ev["who"], "on": k == "grant_member"},
                 None)]
    raise ValueError(k)


# ---- the agents' requests --------------------------------------------------------------------
# Judged with ADR-0061's names: Q1 is limited (its misses judged only when shorter than the
# limit), Q2 complete, R a read of one memory returned earlier.
MIX = [("Q1", 0.45), ("Q2", 0.25), ("R", 0.30)]
FORBIDDEN_SHARE = 0.10


def agent_schedule(uid, seed, rate, duration_s):
    """[(t_offset_ns, request)] on a seeded Poisson schedule. Q1: search a space for one kind,
    limit 10. Q2: kind and topic, limit 1000 (complete). R: get one memory named by an
    earlier answer. 10 % of searches go to a space the agent is not a member of."""
    rng = random.Random(f"agent:{seed}:{uid}")
    mine = sorted(s for s in SPACES if uid in members(s))
    other = sorted(s for s in SPACES if uid not in members(s))
    out, t = [], 0
    while True:
        t += int(rng.expovariate(rate) * 1e9)
        if t >= duration_s * 10**9:
            return out
        op = rng.choices([o for o, _ in MIX], [w for _, w in MIX])[0]
        if op == "R":
            out.append((t, {"op": "R"}))
            continue
        space = rng.choice(other if other and rng.random() < FORBIDDEN_SHARE else mine)
        flt = {"kind": rng.choice(KINDS)}
        if op == "Q2":
            flt["topic"] = rng.choice(TOPICS)
        out.append((t, {"op": op, "space": space, "filter": flt,
                        "limit": 10 if op == "Q1" else 1000}))


def terms_of(flt):
    """The filter as the judge's typed terms on MoobStore's attributes (user.moob.v.<field>,
    strings as strings, numbers as doubles)."""
    out = []
    for k, v in sorted(flt.items()):
        if isinstance(v, str):
            out.append([f"v.{k}", "==", "s", v])
        else:
            out.append([f"v.{k}", "==", "d", float(v)])
    return out
