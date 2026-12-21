# SPDX-License-Identifier: LGPL-2.1-or-later
"""Query forms the kernel does not have, built from QUERY2, QUERY2_BATCH and QUERY3 (roadmap E11
step 2, journal 0341): "any of these values" (In), OR across whole conjunctions (Or), more than
four ANDed terms, and a negation of a term (Not) applied to results already returned.

The kernel still authorizes every result: each answer comes from a QUERY2, QUERY2_BATCH or QUERY3
call on the domain directory (or, for moobfs.Scope, a scoped call on its directory), and the
library only drops answers (a term the kernel was not sent, a duplicate, a result before the
cursor) or orders them. It never adds a file the kernel did not return.

- An expression is normalized to an OR of conjunctions (disjunctive normal form); an In is one
  conjunction per value, as Haiku's BFS iterates one index per OR leaf (src/system/kernel/fs/
  QueryParser.h, Query::Rewind). At most MAX_DISJUNCTS conjunctions.
- A conjunction sends at most four terms to the kernel, chosen by operator class: equalities
  first, then prefixes, ranges, exists, and terms with missing_ok last (stable within a class).
  The kernel's plan drives by its equality terms or by the first term without missing_ok
  (docs/spec-query-v2.md section 4.4), and every term kept in the kernel is one fewer result to
  copy and filter; without statistics the operator class is the selectivity estimate, as BFS's
  Equation::Score ranks equality above ranges. The other terms, and every Not, are checked on
  each result with the index's values exactly as QUERY3 returns them, which is what the kernel
  compares a term it was sent against, so the answer does not depend on which four terms were
  sent; an absent value flagged MOOB_RES_VALUES_INCOMPLETE is absent here too. A name beyond
  QUERY3's four, and every name on a module without QUERY3, is read from the file through a
  descriptor whose inode is checked against the kernel's (a path that now names another inode
  is a file changed since the answer, left out). A result without a path whose check needs
  such a value raises PathUnknown: the library never decides on a value it could not read.
  The values shown to the caller (values=) are QUERY3's, read from the file when absent and
  flagged incomplete, as in Domain.query.
- Without an order, the union of the conjunctions' answers, each inode once, in inode order;
  conjunctions without residual terms go eight to a QUERY2_BATCH call.
- With an order, a k-way merge of one ordered QUERY3 stream per conjunction (a heap of the
  streams' heads, Knuth TAOCP vol. 3 section 5.4.1), each stream paged by its own kernel cursor.
  The merge key is (value, inode), the kernel's order (layer/index.c value_cmp, ties by inode in
  the same direction), so one file reached by several conjunctions comes out once, adjacent.
  With a limit the answer is a page, and its cursor (FormCursor) continues it; the cursor is
  None exactly when nothing follows. A stream that starts again with answers already returned
  (a cursor made by the scan, an ESTALE restart) reads pages of MAX_LIMIT until past them.
- Without QUERY3 (an older module) the merge key is read from the file, not the index: a file
  changed behind the layer since the domain's build may then come out of the kernel's order,
  and the files between its two positions may be missed or repeated across pages. QUERY3
  removes this.

Not expressible as an index query, and not offered beyond Not: NOT/<> as a query of its own (it
would have to list every file the positive part does not), substring, counts. Not(term) is only
a filter on the results of the conjunction's positive terms (or of its order).
"""
import base64
import binascii
import errno
import hashlib
import heapq
import itertools
import os
import struct
from collections import namedtuple

from . import _uapi as u
from . import query as q
from .attrs import Value, check_name
from .query import Match, Order, Term, Valued, sort_key

MAX_IN = 64
MAX_DISJUNCTS = 64
MAX_RESTARTS = 2      # per stream and call, after ESTALE
_CURSOR_MAGIC = b"MQF1"
_CLASS = {"==": 0, "prefix": 1, "<": 2, "<=": 2, ">": 2, ">=": 2, "exists": 3}

Page = namedtuple("Page", "results cursor")
Page.__doc__ = """An answer of Domain.find: results, a list of Match (or Valued when values were
asked), and cursor, a str to pass back to continue, or None when nothing follows."""


class In:
    """name == any of values (1 to MAX_IN, duplicates dropped): one conjunction per value."""

    __slots__ = ("name", "terms")

    def __init__(self, name, values):
        check_name(name)
        if isinstance(values, (str, bytes, bytearray, memoryview, Value)):
            # a str is iterable, and In("kind", "rule") would be "r", "u", "l" or "e"
            raise TypeError("In takes a list of values, not one value")
        values = list(values)
        if not 0 < len(values) <= MAX_IN:
            raise ValueError(f"In takes 1 to {MAX_IN} values")
        terms, seen = [], set()
        for v in values:
            t = Term(name, "==", v)
            if (t.value.type, t.value.payload) not in seen:
                seen.add((t.value.type, t.value.payload))
                terms.append(t)
        self.name, self.terms = name, tuple(terms)

    def __repr__(self):
        return f"In({self.name!r}, {[t.value.python() for t in self.terms]!r})"


class Not:
    """The negation of one Term, checked on the results of the rest of its conjunction (or of
    the order): never sent to the kernel. Not(Term(n, "exists")) keeps the results without n."""

    __slots__ = ("term",)

    def __init__(self, term):
        if not isinstance(term, Term):
            raise TypeError("Not takes a Term")
        self.term = term

    @property
    def name(self):
        return self.term.name

    def matches(self, stored):
        return not self.term.matches(stored)

    def __repr__(self):
        return f"Not({self.term!r})"


class Or:
    """Any of several conjunctions; each is a Term, In or Not, or a list of them (all must
    hold). Or(a, b) with a and b terms is "a or b"; Or([a, b], [c]) is "(a and b) or c"."""

    __slots__ = ("conjunctions",)

    def __init__(self, *conjunctions):
        if not conjunctions:
            raise ValueError("Or takes at least one conjunction")
        out = []
        for c in conjunctions:
            c = list(c) if isinstance(c, (list, tuple)) else [c]
            for part in c:
                if not isinstance(part, (Term, In, Not)):
                    raise TypeError(f"a conjunction holds Term, In or Not, not {type(part).__name__}")
            out.append(c)
        self.conjunctions = out

    def __repr__(self):
        return f"Or({', '.join(map(repr, self.conjunctions))})"


def _term_key(t):
    if isinstance(t, Not):
        return ("not",) + _term_key(t.term)
    v = t.value
    return (t.name, t.op, -1 if v is None else v.type, b"" if v is None else v.payload,
            t.missing_ok)


def _rank(t):
    return 4 if t.missing_ok else _CLASS[t.op]


class Conj:
    """One conjunction after normalization: kernel, the terms sent to the kernel (at most
    four); rest, the terms and Nots checked on its results."""

    __slots__ = ("kernel", "rest")

    def __init__(self, parts, order):
        terms = sorted((p for p in parts if isinstance(p, Term)), key=_rank)
        self.kernel = tuple(terms[:u.MAX_TERMS])
        self.rest = tuple(terms[u.MAX_TERMS:]) + tuple(p for p in parts if isinstance(p, Not))
        if not self.kernel and order is None:
            raise ValueError("a conjunction needs a term the kernel can run, or an order")
        q.check_request(self.kernel, order)

    def accepts(self, values):
        return all(t.matches(values.get(t.name)) for t in self.rest)

    def all_terms(self):
        return self.kernel + self.rest

    def key(self):
        return tuple(_term_key(t) for t in self.all_terms())


def normalize(where, order=None):
    """The list of Conj of an expression: Terms, Ins and Nots ANDed, or one Or. In expands to
    one conjunction per value (the product of the Ins of a conjunction); identical conjunctions
    are kept once."""
    where = list(where)
    if len(where) == 1 and isinstance(where[0], Or):
        conjs = where[0].conjunctions
    else:
        for part in where:
            if isinstance(part, Or):
                raise ValueError("an Or is the whole expression: put the other terms in each of its conjunctions")
            if not isinstance(part, (Term, In, Not)):
                raise TypeError(f"find takes Term, In, Not or one Or, not {type(part).__name__}")
        if not where and order is None:
            raise ValueError("a query needs a term or an order")
        conjs = [where]
    out, seen = [], set()
    for parts in conjs:
        fixed = [p for p in parts if not isinstance(p, In)]
        choices = [p.terms for p in parts if isinstance(p, In)]
        count = 1
        for c in choices:
            count *= len(c)
        if count > MAX_DISJUNCTS:
            raise ValueError(f"more than {MAX_DISJUNCTS} conjunctions after expanding In")
        for pick in itertools.product(*choices):
            c = Conj(fixed + list(pick), order)
            if c.key() not in seen:
                seen.add(c.key())
                out.append(c)
                if len(out) > MAX_DISJUNCTS:
                    raise ValueError(f"more than {MAX_DISJUNCTS} conjunctions after expanding In")
    return out


def _scoped(domain):
    """Whether the domain object issues scoped queries (moobfs.Scope); any object with the
    attributes find uses will do."""
    return getattr(domain, "scoped", False)


def _scope_salt(domain):
    return getattr(domain, "_cursor_scope", b"")


def digest(conjs, order, scope=b""):
    """16 bytes naming the normalized query, carried in its cursor. scope names the directory
    of a scoped query (moobfs.Scope), so that its cursor is refused elsewhere; empty for a
    domain, whose cursors are unchanged."""
    h = hashlib.sha256()
    h.update(repr([c.key() for c in conjs]).encode())
    h.update(b"" if order is None else repr((order.name, order.type, order.descending)).encode())
    h.update(scope)
    return h.digest()[:16]


# A FormCursor: the last answer returned, (type, payload, inode) of the order value, and per
# conjunction where its stream stands: _START (from the beginning), _DONE (no more), or the
# kernel cursor of the page that holds its next answer. Resuming fetches each stream from there
# and drops what is not after the last answer, so the kernel cursors only save work: a stream
# whose cursor the kernel refuses (ESTALE: a remount, a fallback) starts again from the
# beginning, and the answer is the same. Encoded as URL-safe base64 of
#   "MQF1" digest[16] has_last:u8 [type:u8 len:u16 payload ino:u64] n:u16 n * (tag:u8 [cursor:128])
_START, _CUR, _DONE = 0, 1, 2


def encode_cursor(dig, last, streams):
    b = bytearray(_CURSOR_MAGIC + dig)
    if last is None:
        b.append(0)
    else:
        t, payload, ino = last
        b += struct.pack("<BBH", 1, t, len(payload)) + payload + struct.pack("<Q", ino)
    b += struct.pack("<H", len(streams))
    for s in streams:
        if s is None:
            b.append(_DONE)
        elif s == b"":
            b.append(_START)
        else:
            b.append(_CUR)
            b += s
    return base64.urlsafe_b64encode(bytes(b)).decode()


def decode_cursor(text, dig, n, order_type):
    """(last, streams) of a cursor from the same query, whose order has order_type; ValueError
    otherwise."""
    try:
        b = base64.urlsafe_b64decode(text.encode())
        # only the canonical text of these bytes: before Python 3.13 the decoder drops what
        # follows the padding, so a cursor with text appended would decode as the original
        if base64.urlsafe_b64encode(b).decode() != text:
            raise ValueError("a corrupt cursor")
        if b[:4] != _CURSOR_MAGIC or b[4:20] != dig:
            raise ValueError("a cursor of another query")
        pos, last = 21, None
        if b[20]:
            t, ln = struct.unpack_from("<BH", b, 21)
            pos = 24 + ln
            if ln > u.VALUE_MAX or len(b) < pos + 8 or b[20] != 1:
                raise ValueError("a corrupt cursor")
            # the last answer's value is the order's: its type, and 8 bytes unless a string
            # (sort_key unpacks it)
            if t != order_type or (t != u.T_STRING and ln != 8):
                raise ValueError("a corrupt cursor")
            last = (t, bytes(b[24:pos]), struct.unpack_from("<Q", b, pos)[0])
            pos += 8
        (count,) = struct.unpack_from("<H", b, pos)
        pos += 2
        if count != n:
            raise ValueError("a cursor of another query")
        streams = []
        for _ in range(count):
            tag = b[pos]
            pos += 1
            if tag == _DONE:
                streams.append(None)
            elif tag == _START:
                streams.append(b"")
            elif tag == _CUR:
                streams.append(bytes(b[pos:pos + u.CURSOR]))
                if len(streams[-1]) != u.CURSOR:
                    raise ValueError("a truncated cursor")
                pos += u.CURSOR
            else:
                raise ValueError("a corrupt cursor")
        if pos != len(b):
            raise ValueError("a corrupt cursor")
        return last, streams
    except (IndexError, struct.error, binascii.Error, UnicodeError) as err:
        raise ValueError("a corrupt cursor") from err


class _Desc:
    """A merge key in descending order, for heapq's min-heap."""

    __slots__ = ("k",)

    def __init__(self, k):
        self.k = k

    def __lt__(self, other):
        return other.k < self.k

    def __eq__(self, other):
        return self.k == other.k


def _after(key, last, descending):
    if last is None:
        return True
    return key < last if descending else key > last


def _last_key(last):
    """The merge key of a cursor's last answer."""
    if last is None:
        return None
    t, payload, ino = last
    return (sort_key(Value(t, payload)), ino)


class PathUnknown(q.QueryRefused):
    """A result the library must check has no path (the kernel had no name for its inode, or
    the name is longer than 256 bytes: MOOB_RES_PATH_UNKNOWN, MOOB_RES_PATH_TRUNCATED) and a
    value the check needs is not in QUERY3's projection (a fifth name, or a module without
    QUERY3), so that value cannot be read. find refuses rather than decide on a value it could
    not read; a QueryRefused, so on_refusal="scan" answers from the walk, which has every
    path."""


class Reader:
    """Values of a domain's results. The values a decision needs (the order and the residual
    terms and Nots) are the index's, from QUERY3, exactly as the kernel compares them; a name
    beyond the projection's four, and every name on a module without QUERY3, is read from the
    file. The values shown to the caller are QUERY3's, read from the file when absent and
    flagged MOOB_RES_VALUES_INCOMPLETE, as Domain.query(values=...) does."""

    def __init__(self, domain, fd):
        self.domain, self.fd = domain, fd

    def page(self, kernel, decide, show, order, cursor, limit):
        """One page of kernel's answers: ([(path, ino, vals, shown, unsure)], next). vals holds
        decide's values; shown, show's (None when show is None); unsure, a shown value could not
        be read. A result whose path no longer names its inode when the file must be read for
        a decision is left out, as a file changed after the kernel's answer."""
        d = self.domain
        decide = list(decide)
        names = decide + [n for n in show or () if n not in decide]
        proj = names[:u.PROJ_MAX]
        got = None
        if proj and d.query3 is not False:
            try:
                got, nxt = q.kernel_page3(self.fd, kernel, proj, order, cursor or None, limit,
                                          stats=d.stats, scoped=_scoped(d))
            except q.Query3Unsupported:
                d.query3 = False
            else:
                d.query3 = True
        if got is None:
            got, nxt = q.kernel_page(self.fd, kernel, order, cursor or None, limit, stats=d.stats,
                                     scoped=_scoped(d))
            got = [q.Valued(m.path, m.ino, {}, True) for m in got]
            proj = []
        rows = []
        for r in got:
            row = self._row(r, proj, decide, show)
            if row is not None:
                rows.append(row)
        return rows, nxt

    def _row(self, r, proj, decide, show):
        index = r.values
        need = [n for n in decide if n not in proj]
        extra = [n for n in show or () if n not in need
                 and (n not in proj or (index[n] is None and r.incomplete))]
        fresh = {}
        if need:
            if r.path is None:
                raise PathUnknown(errno.ENAMETOOLONG,
                                  f"result inode {r.ino} has no path, and the value of {need[0]!r} "
                                  "is not among QUERY3's (a fifth name, or a module without "
                                  "QUERY3): it cannot be read to check the result")
            fresh = self.domain._file_values(r.path, r.ino, need + extra)
            if fresh is None:
                return None
        elif extra:
            try:
                fresh = None if r.path is None else \
                    self.domain._file_values(r.path, r.ino, extra)
            except OSError:
                fresh = None
        vals = {n: index[n] if n in proj else fresh[n] for n in decide}
        if show is None:
            return r.path, r.ino, vals, None, False
        shown, unsure = {}, False
        for n in show:
            if n in proj and not (index[n] is None and r.incomplete):
                shown[n] = index[n]
            elif fresh is not None:
                shown[n] = fresh[n]
            else:
                shown[n], unsure = None, True
        return r.path, r.ino, vals, shown, unsure


def _decide(conj, order):
    """The names whose values decide a result: the order's, then the residual terms'."""
    names = [] if order is None else [order.name]
    for t in conj.rest:
        if t.name not in names:
            names.append(t.name)
    return names


def _result(path, ino, shown, unsure, values):
    if values is None:
        return Match(path, ino)
    return Valued(path, ino, {n: shown.get(n) for n in values}, unsure)


def kernel_find(domain, fd, conjs, order, limit, cursor, values, page=None):
    """find on the kernel: see the module docstring."""
    if order is None:
        return Page(_kernel_union(domain, fd, conjs, values), None)
    return _kernel_merge(domain, fd, conjs, order, limit, cursor, values, page)


def _kernel_union(domain, fd, conjs, values):
    found = {}
    reader = Reader(domain, fd)
    plain = [c for c in conjs if not c.rest and values is None]
    for i in range(0, len(plain), u.BATCH_MAX):
        chunk = plain[i:i + u.BATCH_MAX]
        for answers in q.kernel_batch(fd, [(c.kernel, None) for c in chunk], stats=domain.stats,
                                      scoped=_scoped(domain)):
            for m in answers:
                found.setdefault(m.ino, m)
    for c in conjs:
        if not c.rest and values is None:
            continue
        decide = _decide(c, None)
        cursor = None
        while True:
            rows, cursor = reader.page(c.kernel, decide, values, None, cursor, u.MAX_LIMIT)
            for path, ino, vals, shown, unsure in rows:
                if ino not in found and c.accepts(vals):
                    found[ino] = _result(path, ino, shown, unsure, values)
            if cursor is None:
                break
    return [found[i] for i in sorted(found)]


class _Stream:
    """One conjunction's ordered answers, a page at a time from its kernel cursor."""

    def __init__(self, conj, decide, show, state, last):
        self.conj, self.decide, self.show = conj, decide, show
        self.next = state         # b"" start, bytes kernel cursor, None done
        self.page_start = state   # the cursor that fetched the rows in buf
        self.restarts = 0
        self.buf = []
        self.pos = 0
        # from the start with answers already returned (a cursor made by the scan, or an
        # ESTALE restart): large pages until past them
        self.seeking = state == b"" and last is not None

    def head(self):
        return self.buf[self.pos] if self.pos < len(self.buf) else None

    def fill(self, reader, order, last, size):
        """Make head() an answer after last, or leave the stream done."""
        while self.head() is None and self.next is not None:
            start = self.next
            try:
                rows, nxt = reader.page(self.conj.kernel, self.decide, self.show, order, start,
                                        u.MAX_LIMIT if self.seeking else size)
            except OSError as err:
                # a kernel cursor refused (a remount, a domain gone to fallback): start the
                # stream again; the filter on last keeps the answer exact
                if err.errno != errno.ESTALE or not start or self.restarts >= MAX_RESTARTS:
                    raise
                self.restarts += 1
                self.next = b""
                self.seeking = last is not None
                continue
            self.page_start, self.next = start, nxt
            self.buf, self.pos = [], 0
            for path, ino, vals, shown, unsure in rows:
                v = vals.get(order.name)
                if v is None or v.type != order.type:
                    continue    # only without QUERY3: the file changed after the kernel's answer
                key = (sort_key(v), ino)
                if not _after(key, last, order.descending):
                    continue
                self.seeking = False
                if self.conj.accepts(vals):
                    self.buf.append((key, path, ino, shown, unsure, v))

    def state(self):
        """Where this stream resumes: the page holding its next answer, or the next page."""
        if self.head() is not None:
            return self.page_start
        return self.next


def _kernel_merge(domain, fd, conjs, order, limit, cursor, values, page):
    dig = digest(conjs, order, _scope_salt(domain))
    if cursor is None:
        last_raw, states = None, [b""] * len(conjs)
    else:
        last_raw, states = decode_cursor(cursor, dig, len(conjs), order.type)
    last = _last_key(last_raw)
    size = page or (u.MAX_LIMIT if limit is None else min(u.MAX_LIMIT, max(16, limit)))
    reader = Reader(domain, fd)
    streams = [_Stream(c, _decide(c, order), values, s, last) for c, s in zip(conjs, states)]
    wrap = _Desc if order.descending else (lambda k: k)
    heap = []
    for i, s in enumerate(streams):
        s.fill(reader, order, last, size)
        if s.head() is not None:
            heap.append((wrap(s.head()[0]), i))
    heapq.heapify(heap)
    out, last_val = [], None
    while heap and (limit is None or len(out) < limit):
        _, i = heapq.heappop(heap)
        s = streams[i]
        key, path, ino, shown, unsure, v = s.head()
        s.pos += 1
        if last is None or key != last:          # the same file from another conjunction
            out.append(_result(path, ino, shown, unsure, values))
            last, last_val = key, v
        s.fill(reader, order, last, size)
        if s.head() is not None:
            heapq.heappush(heap, (wrap(s.head()[0]), i))
    for s in streams:
        # the page is full: drop the last answer's copies in other conjunctions, so that the
        # cursor is None exactly when nothing follows
        while s.head() is not None and s.head()[0] == last:
            s.pos += 1
            s.fill(reader, order, last, size)
    states = [s.state() for s in streams]
    if all(st is None for st in states):
        return Page(out, None)
    if last_val is None:   # nothing returned, more may follow: the same cursor again
        return Page(out, cursor)
    return Page(out, encode_cursor(dig, (last_val.type, last_val.payload, last[1]), states))


def scan_find(domain, cands, conjs, order, limit, cursor, values):
    """find over the walk's candidates (moobfs.scan): the same answers with the scan's rules."""
    hits = [c for c in cands
            if any(all(t.matches(c[2].get(t.name)) for t in cj.all_terms()) for cj in conjs)]
    if order is None:
        hits.sort(key=lambda c: c[1])
        return Page([_scan_result(domain, c, values) for c in hits], None)
    dig = digest(conjs, order, _scope_salt(domain))
    last = None if cursor is None else \
        _last_key(decode_cursor(cursor, dig, len(conjs), order.type)[0])
    hits = [c for c in hits if c[2].get(order.name) is not None
            and c[2][order.name].type == order.type]
    hits.sort(key=lambda c: (sort_key(c[2][order.name]), c[1]), reverse=order.descending)
    hits = [c for c in hits if _after((sort_key(c[2][order.name]), c[1]), last, order.descending)]
    if limit is None or len(hits) <= limit:
        return Page([_scan_result(domain, c, values) for c in hits], None)
    hits = hits[:limit]
    v = hits[-1][2][order.name]
    states = [b""] * len(conjs)    # a scan holds no kernel cursor: the kernel restarts each
    return Page([_scan_result(domain, c, values) for c in hits],
                encode_cursor(dig, (v.type, v.payload, hits[-1][1]), states))


def _scan_result(domain, c, values):
    path = os.fsdecode(c[0])
    if values is None:
        return Match(path, c[1])
    return domain._read_values(path, c[1], values)


def check_find(order, limit, values, cursor=None):
    if order is not None and not isinstance(order, Order):
        raise TypeError("order is an Order")
    if cursor is not None and order is None:
        raise ValueError("a cursor needs an order: without one find returns every answer at once")
    if cursor is not None and not isinstance(cursor, str):
        raise TypeError("cursor is the str of a Page")
    if limit is not None and (not isinstance(limit, int) or limit < 1):
        raise ValueError("limit is a positive integer")
    if limit is not None and order is None:
        raise ValueError("a limit needs an order: without one the answers have no order to page")
    if values is not None:
        values = q.check_projection(values)
    return values
