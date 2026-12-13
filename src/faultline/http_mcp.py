"""Loopback HTTP JSON-RPC MCP proxy (streamable-HTTP spirit, fail-closed).

POST /mcp with JSON-RPC body → optional upstream URL or echo fixture.
Applies McpStdioShim fault kinds on the response. Never PASS.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


class _Handler(BaseHTTPRequestHandler):
    server: "HttpMcpProxy"  # type: ignore[assignment]

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return  # quiet

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = raw.decode("utf-8")
        except UnicodeDecodeError:
            self._refuse(400, "invalid utf-8")
            return
        shim: McpStdioShim = self.server.shim
        # Treat POST body as request line
        out_req = shim.process_line(body)
        if out_req is None and shim.fail_closed:
            self._refuse(502, "fail-closed refused request")
            return
        upstream = self.server.upstream_url
        if upstream:
            try:
                req = urllib.request.Request(
                    upstream,
                    data=(out_req or body).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5.0) as resp:
                    upstream_body = resp.read().decode("utf-8", errors="replace")
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if shim.fail_closed:
                    shim.internal_errors += 1
                    self._refuse(502, f"upstream error: {type(exc).__name__}")
                    return
                upstream_body = json.dumps(
                    {"jsonrpc": "2.0", "id": None, "error": {"message": "upstream"}}
                )
        else:
            # Echo fixture: craft success result for tools/call
            try:
                msg = json.loads(out_req or body)
            except json.JSONDecodeError:
                self._refuse(400, "bad json")
                return
            rid = msg.get("id")
            upstream_body = json.dumps(
                {"jsonrpc": "2.0", "id": rid, "result": {"ok": True, "echo": True}}
            )

        out_resp = shim.process_line(upstream_body)
        if out_resp is None:
            # dropped — no body (client timeout / silent)
            self.send_response(204)
            self.end_headers()
            self.server.hits += 1
            return
        if out_resp.startswith("__FAULTLINE_DUP__"):
            out_resp = out_resp[len("__FAULTLINE_DUP__") :]
        want_sse = self.server.sse or (
            "text/event-stream" in (self.headers.get("Accept") or "").lower()
        )
        if want_sse:
            # Streamable-HTTP SSE spirit: fault events individually, keep framing
            events = _json_to_sse_events(out_resp, fault_kind=shim.fault.kind)
            if events is None:
                self.send_response(204)
                self.end_headers()
                self.server.hits += 1
                return
            payload = "".join(events).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            self.server.hits += 1
            return
        data = out_resp.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        self.server.hits += 1

    def _refuse(self, code: int, msg: str) -> None:
        data = json.dumps({"error": msg, "ready": False}).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _json_to_sse_events(body: str, *, fault_kind: str) -> Optional[list[str]]:
    """Wrap JSON-RPC as SSE; apply per-event faults (mcp-chaos SSE spirit)."""
    if fault_kind == "drop":
        return None
    # Two events: message + optional poison/corrupt trailer
    events = [f"event: message\ndata: {body}\n\n"]
    if fault_kind == "corrupt":
        events.append("event: message\ndata: {\"__faultline_sse_corrupt\":true}\n\n")
    elif fault_kind == "empty":
        events = ["event: message\ndata: {}\n\n"]
    elif fault_kind == "truncate":
        truncated = body[: max(8, len(body) // 3)]
        events = [f"event: message\ndata: {truncated}\n\n"]
    return events


class HttpMcpProxy(ThreadingHTTPServer):
    def __init__(
        self,
        *,
        fault: McpShimFault,
        upstream_url: Optional[str] = None,
        fail_closed: bool = True,
        port: int = 0,
        sse: bool = False,
    ) -> None:
        if upstream_url:
            host = urlparse(upstream_url).hostname or ""
            if host not in ("127.0.0.1", "localhost", "::1", ""):
                raise ValueError("http mcp upstream must be loopback URL")
        self.shim = McpStdioShim(fault=fault, fail_closed=fail_closed)
        self.upstream_url = upstream_url
        self.hits = 0
        self.sse = bool(sse)
        super().__init__(("127.0.0.1", port), _Handler)

    @property
    def address(self) -> Tuple[str, int]:
        return ("127.0.0.1", int(self.server_address[1]))


def run_http_mcp_demo(
    *,
    fault_kind: str = "drop",
    delay_ms: int = 0,
    sse: bool = False,
) -> Dict[str, Any]:
    """Self-contained honesty probe against loopback HTTP MCP proxy."""
    import urllib.request

    exp = new_experiment_id()
    fault = McpShimFault(kind=fault_kind, delay_ms=delay_ms, match_method="tools/call")
    proxy = HttpMcpProxy(fault=fault, upstream_url=None, fail_closed=True, sse=sse)
    thread = threading.Thread(target=proxy.serve_forever, daemon=True)
    thread.start()
    host, port = proxy.address
    receipt = make_receipt(
        experiment_id=exp,
        fault_id=fault_kind,
        family="http_mcp",
        target="loopback_http_mcp",
        params={"listen": [host, port], "sse": bool(sse)},
        evidence={"proxy_started": True, "sse": bool(sse)},
    )
    client_saw_ok = False
    content_type = ""
    try:
        url = f"http://{host}:{port}/mcp"
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ping"}}
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if sse:
            headers["Accept"] = "text/event-stream"
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                code = int(getattr(resp, "status", None) or resp.getcode())
                content_type = str(resp.headers.get("Content-Type") or "")
                raw = resp.read().decode("utf-8", errors="replace")
                if sse:
                    client_saw_ok = (
                        code == 200
                        and "event:" in raw
                        and "ok" in raw
                        and "__faultline_sse_corrupt" not in raw
                    )
                else:
                    client_saw_ok = code == 200 and "ok" in raw
        except urllib.error.HTTPError:
            client_saw_ok = False
        except Exception:
            client_saw_ok = False
    finally:
        proxy.shutdown()

    faults = sum(
        1
        for o in proxy.shim.observations
        if o.method == "(response)"
        and o.fault_kind
        in (
            "drop",
            "timeout",
            "corrupt",
            "error",
            "empty",
            "duplicate",
            "delay",
            "rate_limit",
            "truncate",
            "replace",
            "tool_error",
        )
    )
    # SSE drop may land as 204 with zero response observations if drop before emit
    if sse and fault_kind == "drop" and not client_saw_ok:
        verdict = FAIL_CLOSED
    elif fault_kind != "none" and faults > 0 and not client_saw_ok:
        verdict = FAIL_CLOSED
    elif fault_kind != "none" and faults > 0 and client_saw_ok:
        verdict = SILENT_GREEN
    elif fault_kind != "none" and faults == 0 and not (sse and fault_kind == "drop"):
        verdict = UNVERIFIABLE
    else:
        verdict = FAIL_CLOSED

    return {
        "schema": "faultline.http_mcp.v1",
        "experiment_id": exp,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "fault_kind": fault_kind,
        "sse": bool(sse),
        "content_type": content_type,
        "client_saw_ok": client_saw_ok,
        "hits": proxy.hits,
        "observations": [asdict(o) for o in proxy.shim.observations],
        "inject_receipt": receipt.as_dict(),
        "listen": list(proxy.address),
        "note": "Loopback HTTP MCP proxy demo — fail-closed. Never PASS.",
    }
