# SPDX-License-Identifier: GPL-2.0-only
"""The readiness barrier of the framework systems (journal 0407 for mem0, made common to the
langgraph-*, letta-*, mem0-* and aimemory-* systems in journal 0412).

The load's clock starts only when every forked agent and prober has opened what it reads with
(its store, client, Memory or MCP server): each child writes one byte on a shared pipe once it
is ready, the driver waits for all of them (with a time limit), and only then picks t0 and
sends it to the agents on their own pipes. Without it a child that is slow to start (mem0's
imports read over the guest's shared filesystem took about 15 s, journal 0407) misses the first
seconds of its schedule and its late calls count as latency.

The limit is CMCP_READY_TIMEOUT_S (default 300 s; MEM0FW_READY_TIMEOUT_S, journal 0407's name,
is still read when the common one is not set). Past it the driver logs which count was ready
and, unless strict, runs the load without the rest (a child stuck or killed by the OOM killer
must not hold the run until the step's own timeout)."""
import os
import select

from common import now_ns

READY_TIMEOUT_S = int(os.environ.get("CMCP_READY_TIMEOUT_S",
                                     os.environ.get("MEM0FW_READY_TIMEOUT_S", "300")))


def signal_ready(ready_fd):
    """In a child: say it is ready (one byte), and close its end. A child later than the
    driver's limit finds the pipe closed, and goes on."""
    try:
        os.write(ready_fd, b"r")
    except BrokenPipeError:
        pass
    os.close(ready_fd)


def read_t0(t0_fd):
    """In an agent: block until the driver sends t0 (ns), then close the pipe."""
    t0 = int(os.read(t0_fd, 64).decode())
    os.close(t0_fd)
    return t0


def wait_ready(ready_r, want, timeout_s=None, say=None, strict=False):
    """In the driver, after closing its own write end: wait until want children said they are
    ready, every child that was not has ended, or timeout_s passed. Returns (ready count,
    seconds waited). strict raises RuntimeError instead of returning a short count."""
    timeout_s = READY_TIMEOUT_S if timeout_s is None else timeout_s
    t = now_ns()
    end = t + int(timeout_s * 10**9)
    got = 0
    why = None
    while got < want:
        left = (end - now_ns()) / 1e9
        if left <= 0 or not select.select([ready_r], [], [], left)[0]:
            why = f"children not ready after {timeout_s:g} s"
            break
        b = os.read(ready_r, want - got)
        if not b:
            why = "children ended before they were ready"
            break
        got += len(b)
    waited = (now_ns() - t) / 1e9
    if why:
        if strict:
            raise RuntimeError(f"{want - got} of {want} {why}")
        if say:
            say(why)
            say(f"only {got} of {want} children became ready; the load runs without the rest")
    return got, waited


def release(t0_pipes, t0):
    """In the driver: send t0 to every agent still there, and close the pipes."""
    for w in t0_pipes.values():
        try:
            os.write(w, str(t0).encode())
        except BrokenPipeError:            # that agent has ended
            pass
        os.close(w)
