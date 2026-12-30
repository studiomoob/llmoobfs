# SPDX-License-Identifier: GPL-2.0-only
"""A minimal client of ai-memory's own server (ADR-0064 phase 3, journal 0398): MCP tool calls
over its streamable HTTP transport, and the root-only /admin routes that manage users, keys and
project grants (docs/users.md upstream). Standard library only.

ai-memory is run unchanged, as its documentation describes (`ai-memory serve --transport http`,
no LLM, embeddings off); this module only speaks its public interfaces:

    Client(url, token).tool(name, arguments) -> result dict   (raises ToolRefused on an error)
    Client(url, root_token).admin(method, path, body)       -> decoded JSON

Each call is one HTTP request. The server's MCP transport answers a tools/call without a prior
initialize (the stateless mode that bench/client/aimem-workload.py has used since journal
0063); when it asks for a session, the client initializes once and keeps the session id.
"""
import json
import threading
import urllib.error
import urllib.request


class ToolRefused(Exception):
    """The server refused a call: an HTTP status, a JSON-RPC error or a tool error."""

    def __init__(self, status, text):
        super().__init__(f"{status}: {text[:300]}")
        self.status, self.text = status, text

    @property
    def code(self):
        """The refusal as the judge's error name: EACCES for 401 and 403 (and a tool error
        that says forbidden or not authorized), ENOENT for 404 and "not found", else EIO."""
        t = self.text.lower()
        if self.status in (401, 403) or "forbidden" in t or "not authorized" in t or \
                "permission" in t or "access" in t and "denied" in t:
            return "EACCES"
        if self.status == 404 or "not found" in t or "no such" in t or "does not exist" in t:
            return "ENOENT"
        return "EIO"


def _decode(body):
    body = body.strip()
    if not body:
        return {}
    if body.startswith("{"):
        return json.loads(body)
    # server-sent events: the JSON-RPC message is on a "data:" line
    for line in body.splitlines():
        if line.startswith("data:") and line[5:].strip():
            return json.loads(line[5:])
    raise ValueError(f"unreadable answer: {body[:200]}")


class Client:
    def __init__(self, url, token, timeout=60):
        self.url, self.token, self.timeout = url.rstrip("/"), token, timeout
        self.session = None
        self.lock = threading.Lock()
        self._id = 0

    def _post(self, path, payload, headers=None, method="POST"):
        h = {"content-type": "application/json",
             "accept": "application/json, text/event-stream",
             "authorization": "Bearer " + self.token}
        h.update(headers or {})
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode(errors="replace")

    def _rpc(self, method, params):
        with self.lock:
            self._id += 1
            n = self._id
        extra = {"mcp-session-id": self.session} if self.session else {}
        st, hdr, body = self._post("/mcp", {"jsonrpc": "2.0", "id": n, "method": method,
                                            "params": params}, extra)
        return st, hdr, body

    def _initialize(self):
        st, hdr, body = self._rpc("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "moobfs-memfw", "version": "0"}})
        if st >= 400:
            raise ToolRefused(st, body)
        self.session = hdr.get("mcp-session-id")
        if self.session:
            self._post("/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"},
                       {"mcp-session-id": self.session})

    def tool(self, name, arguments):
        st, _, body = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if st == 400 and self.session is None and "session" in body.lower():
            self._initialize()
            st, _, body = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if st >= 400:
            raise ToolRefused(st, body)
        msg = _decode(body)
        if "error" in msg:
            raise ToolRefused(st, json.dumps(msg["error"]))
        res = msg.get("result", {})
        if res.get("isError"):
            raise ToolRefused(st, json.dumps(res.get("content", res)))
        if "structuredContent" in res:
            return res["structuredContent"]
        texts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
        if len(texts) == 1:
            try:
                return json.loads(texts[0])
            except ValueError:
                return {"text": texts[0]}
        return {"texts": texts}

    def admin(self, method, path, body=None):
        st, _, text = self._post(path, body, method=method)
        if st >= 400:
            raise ToolRefused(st, text)
        return json.loads(text) if text.strip() else {}
