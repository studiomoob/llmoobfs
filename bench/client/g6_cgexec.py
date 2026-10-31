#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Enter a G6 cgroup before loading the watcher/searcher, then drop identity.

Run only as root in the dedicated VM. The parent supplies a fresh cgroup path,
uid, primary gid, supplementary team gid and the exact command after `--`.
No output is printed; a failed join or credential change fails the process.
"""
import argparse
import os
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cgroup")
    ap.add_argument("uid", type=int)
    ap.add_argument("gid", type=int)
    ap.add_argument("team_gid", type=int)
    ap.add_argument("command", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    cmd = args.command[1:] if args.command[:1] == ["--"] else args.command
    if (sys.platform != "linux" or os.geteuid() != 0 or not cmd or
            min(args.uid, args.gid, args.team_gid) <= 0):
        raise SystemExit("G6_CGEXEC_REFUSED")
    fd = os.open(os.path.join(args.cgroup, "cgroup.procs"), os.O_WRONLY | os.O_CLOEXEC)
    try:
        pid = str(os.getpid()).encode()
        if os.write(fd, pid) != len(pid):
            raise OSError("G6_CGEXEC_REFUSED: incomplete cgroup join")
    finally:
        os.close(fd)
    os.setgroups([args.team_gid])
    os.setresgid(args.gid, args.gid, args.gid)
    os.setresuid(args.uid, args.uid, args.uid)
    os.execvpe(cmd[0], cmd, os.environ)


if __name__ == "__main__":
    main()
