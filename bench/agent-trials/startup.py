# SPDX-License-Identifier: GPL-2.0-only
"""Time one whole MCP session (start, initialize, one call, shutdown) per server, as alice
(moobfs.mcp refuses root), three times each (journal 0344).
    startup.py DIR"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trial_common as tc  # noqa: E402


async def one(s, tool):
    return await s.call(tool)


def sessions(d):
    out = []
    for name, params, tool in (
            ("moobfs.mcp", tc.moob_server(d), "info"),
            ("server-filesystem 2.4.3", tc.ref_server("2.4.3", [d]), "list_allowed_directories"),
            ("server-filesystem 2025.3.28", tc.ref_server("2025.3.28", [d]), "list_allowed_directories")):
        for _ in range(3):
            t0 = time.perf_counter()
            r = tc.with_session(params, one, tool)
            out.append(f"TRIAL_STARTUP session {name}: {time.perf_counter() - t0:.2f} s "
                       f"(the call itself {r['times'][tool][0] * 1000:.1f} ms)")
    return out


os.chmod(sys.argv[1], 0o755)
for line in tc.run_as(tc.ALICE, sessions, sys.argv[1]):
    print(line, flush=True)
