# SPDX-License-Identifier: LGPL-2.1-or-later
"""Publishing a memory (client contract section 6, spec-m2 section 6): write a temporary file in
the same directory, set every attribute on it, fsync it, rename it to the final name, fsync the
directory. A file under its final name then has all its content and attributes.

The file's mode and owner follow the homogeneity rule (spec-query-v2 section 3), so QUERY2 can
index it: by default the mode of file_mode_for(domain directory mode), and the domain's owner
and group where this process may set them.

Replacing a file never makes it more accessible than it was (journal 0387): the replacement's
mode is the computed one intersected with the replaced file's permission bits, and it keeps the
replaced file's owner, group and access ACL. A narrower file thus stays out of QUERY2 answers,
as the homogeneity rule already left it out; widen=True restores the computed mode and identity.
"""
import ctypes
import errno
import os
import stat

from ._libc import libc
from .attrs import Value, check_name, validate

_RENAME_NOREPLACE = 1
_AT_FDCWD = -100
_ACL_ACCESS = "system.posix_acl_access"
_NO_ACL = (errno.ENODATA, errno.EOPNOTSUPP, errno.ENOTSUP)
_RECHECKS = 3


def file_mode_for(directory_mode):
    """A mode not more private than the directory: each class that can enter it can read and
    write the file. Execute stays off and the setgid bit is not copied."""
    mode = stat.S_IMODE(directory_mode)
    out = 0
    for search, rw in ((0o100, 0o600), (0o010, 0o060), (0o001, 0o006)):
        if mode & search:
            out |= rw
    return out


def _rename_noreplace(src, dst, dir_fd=None):
    fn = getattr(libc(), "renameat2", None)
    if fn is None:
        raise OSError(errno.ENOSYS, "renameat2 is not available in this C library")
    at = _AT_FDCWD if dir_fd is None else dir_fd
    if fn(at, os.fsencode(src), at, os.fsencode(dst), _RENAME_NOREPLACE) != 0:
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e), dst)


def publish(directory, name, data, attrs=None, *, domain=None, mode=None, replace=False,
            widen=False, dir_fd=None, _step=None):
    """Write data (bytes) under directory/name with the typed attributes attrs ({name: value}).

    With dir_fd, an open descriptor of that directory, every step runs relative to it and
    directory only names the returned path, so a directory renamed or replaced by a symbolic
    link meanwhile is not followed. domain is the domain directory, or a descriptor of it,
    whose rule the file must meet (default: directory). mode
    overrides file_mode_for(domain's mode). An existing name is refused (FileExistsError) unless
    replace is true, in which case it is replaced in one rename. A replaced regular file is
    never made more accessible: the new file gets mode (or the computed mode) intersected with
    the old file's permission bits, the old file's owner and group, and its access ACL (or none
    if it had none); PermissionError, and the old file left as it was, when this process
    cannot give the new file that owner and group. A change to the old file while the new one
    is written is seen and followed before the rename. widen=True drops this and gives the
    replacement the computed mode, or mode, and identity, as before 0.1.1. Every attribute is
    checked before anything is written. Returns the final path. _step, for tests only, is
    called with the name of each completed step ("content", "attributes", "file_fsync",
    "rename", "dir_fsync"); an exception it raises before "rename" leaves the final name as it
    was.
    """
    step = _step or (lambda _name: None)
    if "/" in name or name in ("", ".", ".."):
        raise ValueError(f"invalid file name {name!r}")
    typed = []
    for k, v in (attrs or {}).items():
        check_name(k)
        raw = Value.of(v).encode()
        reason = validate(raw)
        if reason:
            raise ValueError(f"{k}: {reason}")
        typed.append((k, raw))
    def at(n):
        return n if dir_fd is not None else os.path.join(directory, n)

    final = os.path.join(directory, name)
    if not replace and _lexists(at(name), dir_fd):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), final)
    if domain is not None:
        dom = os.stat(domain)
    else:
        dom = os.stat(dir_fd) if dir_fd is not None else os.stat(directory)
    fmode = file_mode_for(dom.st_mode) if mode is None else mode
    keep = replace and not widen
    old = _existing(at(name), dir_fd) if keep else None
    tmp = at(f".tmp.{os.getpid()}.{os.urandom(8).hex()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=dir_fd)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        step("content")
        for k, raw in typed:
            os.setxattr(fd, "user.moob." + k, raw)
        step("attributes")
        if old is None:
            _identity(fd, fmode, dom)
        for _ in range(_RECHECKS):
            if old is not None:
                _keep(fd, _class_mode(fmode, dom), old, final)
            os.fsync(fd)
            now = _existing(at(name), dir_fd) if keep else None
            if now is None or now == old:
                break
            old = now                       # changed while we wrote: follow the new state
        else:
            raise OSError(errno.EAGAIN, "the file to replace kept changing", final)
        step("file_fsync")
    except BaseException:
        os.close(fd)
        _unlink_quiet(tmp, dir_fd)
        raise
    os.close(fd)
    try:
        if replace:
            os.rename(tmp, at(name), src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        else:
            _rename_noreplace(tmp, at(name), dir_fd)
    except BaseException:
        _unlink_quiet(tmp, dir_fd)
        raise
    step("rename")
    if dir_fd is not None:
        os.fsync(dir_fd)
    else:
        dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    step("dir_fsync")
    return final


def _class_mode(mode, dom):
    """The mode _identity gives: a publisher who does not own the domain adds read for all."""
    return mode if os.geteuid() in (0, dom.st_uid) else mode | 0o444


def _existing(path, dir_fd):
    """(dev, ino, mode, uid, gid, ctime_ns, access ACL or None) of the regular file at path,
    or None when there is none (missing, a symbolic link, anything else; a link is replaced,
    not followed, and has no mode of its own). Taken from one O_PATH descriptor opened without
    following links, so the ACL is that of the inode whose mode was read. Any change to mode,
    owner or ACL also moves ctime, so equal tuples mean an unchanged file."""
    try:
        pfd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=dir_fd)
    except FileNotFoundError:
        return None
    try:
        st = os.fstat(pfd)
        if not stat.S_ISREG(st.st_mode):
            return None
        # fgetxattr() may refuse an O_PATH descriptor (EBADF on the kernels tested); its
        # /proc/self/fd entry resolves to the same inode (Documentation/filesystems/proc.rst).
        try:
            acl = os.getxattr(f"/proc/self/fd/{pfd}", _ACL_ACCESS)
        except OSError as err:
            if err.errno not in _NO_ACL:
                raise
            acl = None
        return (st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_gid, st.st_ctime_ns, acl)
    finally:
        os.close(pfd)


def _keep(fd, mode, old, final):
    """Give the temporary file no more access than old: its access ACL (or none), then the
    mode intersected with old's permission bits, then old's owner and group.

    Order matters. The ACL goes first because chmod then rewrites its owner, mask (or group)
    and other entries from the mode (posix_acl_chmod() in fs/posix_acl.c): each of those
    becomes the intersected bits, no more than old's, and old's mode bits already were its
    owner, mask and other entries; named entries and the owning group are capped by the mask.
    So no class or named entry gets more than before. chown goes last because setting an ACL
    or a mode needs the file's owner, which this process stops being when old is someone
    else's (root may do all three). Without an ACL on old, an ACL the new file inherited from
    the directory's default ACL is removed: it could name someone old no longer lets in."""
    _dev, _ino, omode, uid, gid, _ctime, acl = old
    if acl is not None:
        os.setxattr(fd, _ACL_ACCESS, acl)
    else:
        try:
            os.removexattr(fd, _ACL_ACCESS)
        except OSError as err:
            if err.errno not in _NO_ACL:
                raise
    os.fchmod(fd, mode & omode & 0o777)
    st = os.fstat(fd)
    if (st.st_uid, st.st_gid) == (uid, gid):
        return
    try:
        os.fchown(fd, uid if st.st_uid != uid else -1, gid if st.st_gid != gid else -1)
    except PermissionError as err:
        raise PermissionError(err.errno, "cannot give the replacement the owner and group of "
                              "the file it replaces, and will not widen access", final) from None


def _identity(fd, mode, dom):
    """Mode and owner the homogeneity rule can index. The domain's owner (or root) gives the
    file the domain's owner and group, which condition 2 of the rule needs even when the
    domain grants its group nothing. A publisher who is not the owner cannot give the file to
    that owner, so the file gains read for every class instead; the group is still set when
    the domain has group access and this process may."""
    owns = os.geteuid() in (0, dom.st_uid)
    if not owns:
        mode |= 0o444
    os.fchmod(fd, mode)
    uid = dom.st_uid if owns else -1
    gid = dom.st_gid if owns or dom.st_mode & 0o070 else -1
    if uid == -1 and gid == -1:
        return
    try:
        os.fchown(fd, uid, gid)
    except PermissionError:
        if owns:
            raise


def _lexists(path, dir_fd):
    try:
        os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _unlink_quiet(path, dir_fd=None):
    try:
        os.unlink(path, dir_fd=dir_fd)
    except FileNotFoundError:
        pass
