# SPDX-License-Identifier: GPL-2.0-only
"""Starting and stopping E10's FUSE opponent for the harness (ADR-0061 sections 5 and 6 (b),
journal 0389), as root, inside the guest. The opponent, bench/e10/e10fs, is used unchanged,
with the configurations of docs/e10-fuse-comparison-plan.md section 3.3:

- fuse-kernel (E10's furing-kernel): one daemon as root, --authz kernel, --passthrough,
  io_uring, allow_other and default_permissions (e10fs's own mount options), on --mount.
- fuse-user (E10's fuser-uring): one daemon per user, as that user, --authz self, io_uring, no
  passthrough (a backing file needs CAP_SYS_ADMIN), no allow_other, on <mount>/<user>. E10's
  run.sh mounts such a daemon through fusermount3, the setuid helper of libfuse; the guest has
  none (the host's root file system, which has libfuse's library but not its fuse3 package),
  so the harness does what fusermount3 does: as root it opens /dev/fuse, mounts it with
  fd=N,rootmode=40000,user_id=U,group_id=G,default_permissions (no allow_other) and MS_NOSUID |
  MS_NODEV, and starts the daemon as the user with the descriptor and the mount point
  "/dev/fd/N", which libfuse >= 3.3 takes as an already mounted channel. The daemon itself runs
  without root and without capabilities, as with fusermount3.

The transport can be set to /dev/fuse for a host without io_uring (--fuse-transport dev).
"""
import ctypes
import ctypes.util
import os
import signal
import subprocess
import time

from common import groups_of, user_name

MS_NOSUID, MS_NODEV, MNT_DETACH = 0x2, 0x4, 0x2
URING_PARAM = "/sys/module/fuse/parameters/enable_uring"

_libc = ctypes.CDLL(ctypes.util.find_library("c") or None, use_errno=True)


def _mount(src, target, fstype, flags, data):
    if _libc.mount(src.encode(), target.encode(), fstype.encode(), ctypes.c_ulong(flags),
                   data.encode()) != 0:
        e = ctypes.get_errno()
        raise OSError(e, f"mount {target}: {os.strerror(e)}")


def _umount(target, flags=0):
    if _libc.umount2(target.encode(), flags) != 0:
        return ctypes.get_errno()
    return 0


def _mounted(target):
    with open("/proc/self/mounts") as f:
        return any(line.split()[1] == target for line in f)


def uring_param():
    try:
        with open(URING_PARAM) as f:
            return f.read().strip()
    except OSError:
        return "absent"


class Daemons:
    """start() mounts and waits until every daemon answered FUSE_INIT; stop() unmounts."""

    def __init__(self, system, e10fs, lower, mount, log_dir, uids, transport="uring",
                 say=print):
        self.system, self.e10fs, self.lower, self.mount = system, e10fs, lower, mount
        self.log_dir, self.uids, self.transport, self.say = log_dir, uids, transport, say
        self.procs = {}           # name -> (Popen, mount point, log path)
        self.env = {"PATH": "/usr/sbin:/sbin:/usr/bin:/bin",
                    "LD_LIBRARY_PATH": os.path.dirname(os.path.abspath(e10fs))}
        os.makedirs(log_dir, exist_ok=True)

    def _args(self, authz, passthrough):
        a = [self.e10fs, "--authz", authz]
        if passthrough:
            a.append("--passthrough")
        if self.transport == "uring":
            a.append("--uring")
        return a

    def start(self):
        if self.system == "fuse-kernel":
            log = os.path.join(self.log_dir, "e10fs-root.log")
            with open(log, "w") as lf:
                p = subprocess.Popen(self._args("kernel", True) + [self.lower, self.mount],
                                     stdout=lf, stderr=subprocess.STDOUT, env=self.env,
                                     stdin=subprocess.DEVNULL)
            self.procs["daemon-root"] = (p, self.mount, log)
        else:
            for uid in self.uids:
                self._start_user(uid)
        for name, (p, mp, log) in self.procs.items():
            self._wait(name, p, log)
        return {name: p.pid for name, (p, _, _) in self.procs.items()}

    def _start_user(self, uid):
        mp = os.path.join(self.mount, user_name(uid))
        os.mkdir(mp, 0o700)
        os.chown(mp, uid, uid)
        log = os.path.join(self.log_dir, f"e10fs-{user_name(uid)}.log")
        fd = os.open("/dev/fuse", os.O_RDWR | os.O_CLOEXEC)
        try:
            _mount("e10fs", mp, "fuse.e10", MS_NOSUID | MS_NODEV,
                   f"fd={fd},rootmode=40000,user_id={uid},group_id={uid},default_permissions")
            gids = groups_of(uid)
            with open(log, "w") as lf:
                p = subprocess.Popen(self._args("self", False) + [self.lower, f"/dev/fd/{fd}"],
                                     stdout=lf, stderr=subprocess.STDOUT, env=self.env,
                                     stdin=subprocess.DEVNULL, pass_fds=(fd,), user=uid,
                                     group=gids[0], extra_groups=gids)
        finally:
            os.close(fd)
        self.procs[f"daemon-{user_name(uid)}"] = (p, mp, log)

    def _wait(self, name, p, log, timeout=20.0):
        """Until the daemon printed E10FS_INIT (it answered the kernel's FUSE_INIT)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with open(log) as f:
                text = f.read()
            if "E10FS_INIT" in text:
                return
            if p.poll() is not None:
                break
            time.sleep(0.05)
        raise RuntimeError(f"{name} did not start: {text.strip()[-400:]}")

    def describe(self):
        """What each daemon printed at start, and its thread count (io_uring starts one queue
        thread per CPU, bench/e10/run.sh)."""
        out = {"transport": self.transport, "enable_uring": uring_param(),
               "e10fs": os.path.abspath(self.e10fs)}
        for name, (p, _, log) in self.procs.items():
            with open(log) as f:
                lines = [ln.strip() for ln in f if ln.startswith("E10FS_")]
            try:
                threads = len(os.listdir(f"/proc/{p.pid}/task"))
                with open(f"/proc/{p.pid}/maps") as f:     # which libfuse the loader chose
                    libs = sorted({ln.split()[-1] for ln in f if "libfuse3" in ln})
            except OSError:
                threads, libs = None, []
            out[name] = {"pid": p.pid, "lines": lines, "threads": threads, "libfuse": libs}
        return out

    def stop(self):
        for name, (p, mp, _) in self.procs.items():
            if self.system == "fuse-kernel" and p.poll() is None:
                p.send_signal(signal.SIGTERM)       # the daemon unmounts as root
            else:
                _umount(mp)                         # the per-user daemon then ends (ENODEV)
        for name, (p, mp, _) in self.procs.items():
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.say(f"{name} still running after the unmount; killed")
                p.kill()
                p.wait()
            if p.returncode == 1 and self.system == "fuse-kernel":
                # libfuse's signal handler stores the signal as the loop's error
                # (lib/fuse_signals.c), and e10fs exits 1 for any error
                self.say(f"{name} ended by SIGTERM (status 1)")
            elif p.returncode:
                self.say(f"{name} exited with status {p.returncode}")
            if _mounted(mp):
                err = _umount(mp, MNT_DETACH)
                self.say(f"{mp} still mounted after {name} ended; lazy unmount: "
                         f"{os.strerror(err) if err else 'done'}")
