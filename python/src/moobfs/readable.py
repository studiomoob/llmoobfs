# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which of these candidates may the caller read? Step 1 of ADR-0067 (roadmap E19, journal 0413):
the user-space check, with no kernel change, that Domain.readable() and Scope.readable() run.

A hybrid store (vectors in a database, the permission in the files) gets candidates from
outside the kernel and must keep only those the caller may read. For each candidate, a name
relative to the directory, the answer is one bit (ADR-0067 section 2 and its decision of
2026-12-31): True when the caller could open it for reading now, False otherwise, where False
covers a name that does not exist, a file the caller may not read, one below a directory it may
not search, anything that is not a regular file, a symbolic link anywhere on the way, a mount
crossing, a name that is absolute or has an empty, "." or ".." component, and a name longer than
PATH_MAX_BYTES. The bit never separates "exists but denied" from "absent", so it reveals less
than open(2)'s error codes.

"Readable" has open(2)'s semantics for the caller (ADR-0067, decision 2): search on every
directory from the starting one down, read on the file; unlike QUERY2, no read (listing) on the
directories between. method="open" (the default) is exactly that: each candidate is opened
with openat2(2) and RESOLVE_BENEATH | RESOLVE_NO_XDEV | RESOLVE_NO_SYMLINKS, O_RDONLY |
O_NONBLOCK | O_NOCTTY, then fstat'ed and closed, so the LSMs' file-open hook and path-based LSMs
(Landlock, AppArmor) decide as they would for the caller's own open. method="access" is the
faster variant of ADR-0067 section 6 for a caller who accepts the inode-permission answer:
fstatat(2) and faccessat2(2) with AT_EACCESS | AT_SYMLINK_NOFOLLOW on the candidate's parent
directory, itself opened beneath the starting one (O_PATH); it does not consult the file-open
hook or path-based LSMs, and the two calls are not one atomic check.

Where openat2(2) is not offered (a kernel before 5.6, a seccomp filter, a system other than
Linux), each directory on the way is opened with O_NOFOLLOW and its device compared with the
starting directory's, which sees another filesystem mounted on the way but not a bind mount of
the same one, and which also refuses a btrfs subvolume on the way (it has its own device
number); as moobfs.Scope does.

With terms (method "open" only), the bit is "readable and every term holds": each term's
attribute is read with fgetxattr(2) on the descriptor just opened, decoded as the index
decodes it (absent when missing, raw or invalid) and matched as the kernel matches
(Term.matches). An attribute the caller may not read makes the candidate False, whatever the
term, so that a match is reported only where the value could be read (ADR-0067 section 2).

Errors: TypeError for a single name instead of a list, a candidate that is not a str, bytes
or os.PathLike, or a term that is not a Term; ValueError for more than MAX_CANDIDATES
candidates, more than four terms, terms with method "access", or an unknown method. An error
that says nothing about one candidate (EIO, ENOMEM, EMFILE, ENFILE and any errno not in
NOT_READABLE) refuses the whole call with that OSError and no answer, as ADR-0065 refuses a
query on an operational error; the errors that do say something about one candidate make it
False.
"""
import errno
import itertools
import os
import stat

from . import _uapi as u
from . import scope as _scope
from .attrs import Value
from .query import Term

MAX_CANDIDATES = u.MAX_LIMIT        # 4096: the batch limit of ADR-0067's decision
PATH_MAX_BYTES = u.PATH_MAX - 1     # 255: a NUL-terminated path in a 256-byte field, as step 2
METHODS = ("open", "access")

# the errors that say something about one candidate: it is False
NOT_READABLE = frozenset((errno.ENOENT, errno.ENOTDIR, errno.EACCES, errno.EPERM, errno.ELOOP,
                          errno.EXDEV, errno.ENAMETOOLONG, errno.ENXIO, errno.ENODEV,
                          errno.EAGAIN, errno.EWOULDBLOCK, errno.ESTALE, errno.EISDIR,
                          errno.EOVERFLOW, errno.ETXTBSY))
# a term's attribute: absent (the index's rule) or not readable by the caller (False)
_ABSENT = frozenset((errno.ENODATA, errno.EOPNOTSUPP, errno.ENOTSUP))
_REFUSED = frozenset((errno.EACCES, errno.EPERM))

# O_PATH (Linux) and O_SEARCH (macOS, FreeBSD) need only search on a directory, as open(2)'s walk
_O_PATH = getattr(os, "O_PATH", getattr(os, "O_SEARCH", os.O_RDONLY))
DIR_FLAGS = _O_PATH | os.O_DIRECTORY | os.O_CLOEXEC         # the starting directory
_STEP_FLAGS = _O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_NOFOLLOW | os.O_CLOEXEC


def _name(cand):
    """The candidate as bytes, or None when its form alone makes it False."""
    if isinstance(cand, (bytes, str)):
        b = os.fsencode(cand)
    elif isinstance(cand, os.PathLike):
        b = os.fsencode(os.fspath(cand))
    else:
        raise TypeError(f"a candidate is a str, bytes or os.PathLike, not {type(cand).__name__}")
    if not b or len(b) > PATH_MAX_BYTES or b"\0" in b:
        return None
    if any(p in (b"", b".", b"..") for p in b.split(b"/")):
        return None         # absolute (a leading empty component), "a//b", "a/", ".", ".."
    return b


def check_request(paths, terms=(), method="open"):
    """(names, terms, method) after validation; names holds None for a candidate that is False
    by its form. Raises TypeError or ValueError (module docstring)."""
    if isinstance(paths, (str, bytes, os.PathLike)):
        raise TypeError("candidates are a list of names, not one name")
    if method not in METHODS:
        raise ValueError(f"method is one of {', '.join(METHODS)}")
    try:
        it = iter(paths)
    except TypeError:
        raise TypeError("candidates are an iterable of names") from None
    cands = list(itertools.islice(it, MAX_CANDIDATES + 1))
    if len(cands) > MAX_CANDIDATES:
        raise ValueError(f"at most {MAX_CANDIDATES} candidates in one call; split the list")
    if isinstance(terms, Term):
        raise TypeError("terms are a list of Terms, not one Term")
    terms = tuple(terms or ())
    if len(terms) > u.MAX_TERMS:
        raise ValueError(f"at most {u.MAX_TERMS} terms")
    for t in terms:
        if not isinstance(t, Term):
            raise TypeError(f"a term is a moobfs.Term, not {type(t).__name__}")
    if terms and method != "open":
        raise ValueError('terms need method="open": their values are read through the '
                         'descriptor the check opened')
    return [_name(c) for c in cands], terms, method


def _fail(err):
    """False for an error that concerns the candidate; otherwise the whole call is refused."""
    if err.errno in NOT_READABLE:
        return False
    raise err


def _open_beneath(dir_fd, dev, name, flags):
    """A descriptor of name below dir_fd, never through a symbolic link, never onto another
    mount: openat2(2) where offered, else one component at a time (module docstring)."""
    fd = _scope.openat2_beneath(dir_fd, name, flags)
    if fd is not None:
        return fd
    parts = name.split(b"/")
    cur, opened = dir_fd, []
    try:
        for part in parts[:-1]:
            cur = os.open(part, _STEP_FLAGS, dir_fd=cur)
            opened.append(cur)
            if os.fstat(cur).st_dev != dev:
                raise OSError(errno.EXDEV, os.strerror(errno.EXDEV), name)
        fd = os.open(parts[-1], flags | os.O_NOFOLLOW, dir_fd=cur)
        if os.fstat(fd).st_dev != dev:
            os.close(fd)
            raise OSError(errno.EXDEV, os.strerror(errno.EXDEV), name)
        return fd
    finally:
        for f in opened:
            os.close(f)


def _getxattr(fd, name):
    return os.getxattr(fd, name)


def _terms_hold(fd, terms):
    for t in terms:
        try:
            v = Value.decode(_getxattr(fd, u.PREFIX + t.name))
        except OSError as err:
            if err.errno in _REFUSED:
                return False
            if err.errno not in _ABSENT:
                raise
            v = None
        if v is not None and v.type == u.T_RAW:
            v = None
        if not t.matches(v):
            return False
    return True


def _check_open(dir_fd, dev, name, terms):
    try:
        fd = _open_beneath(dir_fd, dev, name, _FILE_FLAGS)
    except OSError as err:
        return _fail(err)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return False
        return _terms_hold(fd, terms) if terms else True
    finally:
        os.close(fd)


def _check_access(dir_fd, dev, name, parents):
    """fstatat and faccessat2 on the last component, relative to its parent opened beneath
    dir_fd (once per parent in a call: parents caches the descriptor, or None when it could not
    be reached)."""
    head, _, last = name.rpartition(b"/")
    if head:
        if head not in parents:
            try:
                pfd = _open_beneath(dir_fd, dev, head, _STEP_FLAGS)
            except OSError as err:
                _fail(err)
                pfd = None
            parents[head] = (pfd, None if pfd is None else os.fstat(pfd).st_dev)
        pfd, pdev = parents[head]
        if pfd is None:
            return False
    else:
        pfd, pdev = dir_fd, dev
    try:
        st = os.stat(last, dir_fd=pfd, follow_symlinks=False)
    except OSError as err:
        return _fail(err)
    # a regular file only, and on its parent's filesystem (another one mounted on the name);
    # compared with the parent, not the start, so a btrfs subvolume on the way is not refused
    if not stat.S_ISREG(st.st_mode) or st.st_dev != pdev:
        return False
    return os.access(last, os.R_OK, dir_fd=pfd, effective_ids=True, follow_symlinks=False)


def readable_at(dir_fd, names, terms=(), method="open"):
    """One bool per name (from check_request), in order, relative to the open directory
    dir_fd."""
    dev = os.fstat(dir_fd).st_dev
    if method == "open":
        return [n is not None and _check_open(dir_fd, dev, n, terms) for n in names]
    parents = {}
    try:
        return [n is not None and _check_access(dir_fd, dev, n, parents) for n in names]
    finally:
        for pfd, _ in parents.values():
            if pfd is not None:
                os.close(pfd)


def readable(directory, paths, terms=(), method="open"):
    """readable_at on directory, a path opened here (search on it is enough: O_PATH)."""
    names, terms, method = check_request(paths, terms, method)
    if not names:
        return []
    fd = os.open(directory, DIR_FLAGS)
    try:
        return readable_at(fd, names, terms, method)
    finally:
        os.close(fd)
