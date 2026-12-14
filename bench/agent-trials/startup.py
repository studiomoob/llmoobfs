# SPDX-License-Identifier: GPL-2.0-only
"""Time one whole MCP session (start, initialize, one call, shutdown) per server (journal 0344).
    startup.py DIR"""
import sys
import time

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import trial_common as tc  # noqa: E402


async def one(s, tool):
    return await s.call(tool)


d = sys.argv[1]
for name, params, tool in (("moobfs.mcp", tc.moob_server(d), "info"),
                           ("server-filesystem 2.4.3", tc.ref_server("2.4.3", [d]), "list_allowed_directories"),
                           ("server-filesystem 2025.3.28", tc.ref_server("2025.3.28", [d]), "list_allowed_directories")):
    for i in range(3):
        t0 = time.perf_counter()
        r = tc.with_session(params, one, tool)
        print(f"TRIAL_STARTUP session {name}: {time.perf_counter() - t0:.2f} s "
              f"(call {r['times'][tool][0] * 1000:.1f} ms)", flush=True)
