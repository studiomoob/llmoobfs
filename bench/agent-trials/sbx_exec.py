#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Confine this process the way an agent sandbox does, then exec a command (journal 0344).

    sbx_exec.py seccomp-unix -- CMD...
        Claude Code's sandbox-runtime filter: socket(AF_UNIX, ...) fails with EPERM
        (vendor/seccomp-src in anthropic-experimental/sandbox-runtime; shipped for x64 and
        arm64 only, reproduced here with libseccomp's Python binding).
    sbx_exec.py seccomp-net -- CMD...
        Codex CLI's network filter (codex-rs/linux-sandbox/src/seccomp.rs): connect, accept,
        accept4, bind, listen, getpeername, getsockname, shutdown, sendto, sendmmsg, recvmmsg,
        getsockopt, setsockopt, ptrace, process_vm_readv/writev and io_uring_* fail with EPERM,
        socket and socketpair only for AF_UNIX.
    sbx_exec.py landlock-codex WRITABLE... -- CMD...
        Codex's legacy Landlock rules (install_filesystem_landlock_rules_on_current_thread):
        ABI 5, every filesystem access handled, read on /, read and write on /dev/null and on
        each writable root, no_new_privs.
    sbx_exec.py landlock-subtree LISTABLE READABLE RUNTIME... -- CMD...
        A stricter ruleset: read on the runtime directories, directory listing (no file reads)
        beneath LISTABLE, file reads beneath READABLE only.

Runs with the system Python (python3-seccomp); needs no privilege.
"""
import ctypes
import errno
import os
import socket
import struct
import sys

EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
ALL_V5 = (1 << 16) - 1
READ = EXECUTE | READ_FILE | READ_DIR
FILE_RIGHTS = EXECUTE | WRITE_FILE | READ_FILE | (1 << 14) | (1 << 15)   # + TRUNCATE, IOCTL_DEV
SYS_CREATE, SYS_ADD, SYS_RESTRICT = 444, 445, 446                      # same on every arch
PR_SET_NO_NEW_PRIVS = 38

libc = ctypes.CDLL(None, use_errno=True)
libc.syscall.restype = ctypes.c_long


def _sys(*args):
    r = libc.syscall(*[ctypes.c_long(a) if isinstance(a, int) else a for a in args])
    if r < 0:
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e))
    return r


def landlock(rules, handled=ALL_V5):
    attr = struct.pack("=Q", handled)
    buf = ctypes.create_string_buffer(attr, len(attr))
    fd = _sys(SYS_CREATE, buf, len(attr), 0)
    for path, access in rules:
        pfd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        if not os.path.isdir(path):
            access &= FILE_RIGHTS
        b = struct.pack("=Qi", access & handled, pfd)
        pb = ctypes.create_string_buffer(b, len(b))
        _sys(SYS_ADD, fd, 1, pb, 0)               # LANDLOCK_RULE_PATH_BENEATH
        os.close(pfd)
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl")
    _sys(SYS_RESTRICT, fd, 0)
    os.close(fd)


def seccomp_filter(kind):
    import seccomp
    f = seccomp.SyscallFilter(seccomp.ALLOW)
    eperm = seccomp.ERRNO(errno.EPERM)
    if kind == "unix":
        f.add_rule(eperm, "socket", seccomp.Arg(0, seccomp.EQ, socket.AF_UNIX))
    else:
        for name in ("connect", "accept", "accept4", "bind", "listen", "getpeername",
                     "getsockname", "shutdown", "sendto", "sendmmsg", "recvmmsg", "getsockopt",
                     "setsockopt", "ptrace", "process_vm_readv", "process_vm_writev",
                     "io_uring_setup", "io_uring_enter", "io_uring_register"):
            f.add_rule(eperm, name)
        for name in ("socket", "socketpair"):
            f.add_rule(eperm, name, seccomp.Arg(0, seccomp.NE, socket.AF_UNIX))
    f.load()


def main():
    args = sys.argv[1:]
    sep = args.index("--")
    mode, params, cmd = args[0], args[1:sep], args[sep + 1:]
    if mode == "seccomp-unix":
        seccomp_filter("unix")
    elif mode == "seccomp-net":
        seccomp_filter("net")
    elif mode == "landlock-codex":
        landlock([("/", READ), ("/dev/null", ALL_V5)] + [(p, ALL_V5) for p in params])
    elif mode == "landlock-subtree":
        listable, readable, runtime = params[0], params[1], params[2:]
        landlock([(p, READ) for p in runtime] + [(listable, READ_DIR), (readable, READ)])
    else:
        sys.exit(f"sbx_exec: unknown mode {mode}")
    os.execvp(cmd[0], cmd)


if __name__ == "__main__":
    main()
