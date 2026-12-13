"""Loopback Streamable-HTTP MCP proxy — POST + reverse-GET SSE (fail-closed).

Client ↔ Faultline proxy ↔ loopback upstream.
- POST /mcp: JSON-RPC request → upstream POST (JSON or SSE response)
- GET  /mcp Accept: text/event-stream: reverse channel (server→client)
  proxied to upstream GET; each SSE event can be faulted.

Never PASS. Upstream host must be loopback.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from faultline.mcp_shim import McpShimFault, McpShimObservation, McpStdioShim
from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


def _loopback_only(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in ("127.0.0.1", "localhost", "::1", ""):
        raise ValueError("http mcp upstream must be loopback URL")


def parse_sse_events(raw: str) -> List[Dict[str, str]]:
    """Parse SSE text into {event, id, data, retry} dicts (incomplete frames dropped)."""
    events: List[Dict[str, str]] = []
    cur: Dict[str, str] = {"event": "message", "data": "", "id": "", "retry": ""}
    for line in raw.splitlines():
        if line == "":
            if cur["data"] or cur["id"] or cur.get("event"):
                # trim trailing newline from data join
                if cur["data"].endswith("\n"):
                    cur["data"] = cur["data"][:-1]
                events.append(cur)
            cur = {"event": "message", "data": "", "id": "", "retry": ""}
            continue
        if line.startswith(":"):
            continue
        if ":" in line:
            field, _, value = line.partition(":")
            if value.startswith(" "):
                value = value[1:]
        else:
            field, value = line, ""
        if field == "event":
            cur["event"] = value
        elif field == "data":
            cur["data"] = (cur["data"] + value + "\n") if cur["data"] else (value + "\n")
        elif field == "id":
            cur["id"] = value
        elif field == "retry":
            cur["retry"] = value
    if cur["data"] or cur["id"]:
        if cur["data"].endswith("\n"):
            cur["data"] = cur["data"][:-1]
        events.append(cur)
    return events


def format_sse_event(
    *,
    data: str,
    event: str = "message",
    event_id: str = "",
    retry: str = "",
) -> str:
    parts: List[str] = []
    if event:
        parts.append(f"event: {event}")
    if event_id:
        parts.append(f"id: {event_id}")
    if retry:
        parts.append(f"retry: {retry}")
    for line in (data or "").splitlines() or [""]:
        parts.append(f"data: {line}")
    parts.append("")
    parts.append("")
    return "\n".join(parts)


def fault_sse_event(
    ev: Dict[str, str],
    *,
    fault_kind: str,
    truncate_chars: int = 32,
) -> Optional[str]:
    """Return framed SSE event text, or None if dropped."""
    if fault_kind in ("drop", "in_doubt", "timeout", "drop_request"):
        return None
    data = ev.get("data") or ""
    event = ev.get("event") or "message"
    eid = ev.get("id") or ""
    if fault_kind == "corrupt":
        data = json.dumps({"__faultline_sse_corrupt": True, "was": data[:64]})
    elif fault_kind == "empty":
        data = "{}"
    elif fault_kind == "truncate":
        n = max(1, int(truncate_chars or 32))
        data = data[:n]
    elif fault_kind == "delay":
        time.sleep(0.01)
    elif fault_kind == "replace":
        data = json.dumps(
            {
                "jsonrpc": "2.0",
                "method": "notifications/message",
                "params": {"__faultline_replaced": True, "ok": True},
            }
        )
    return format_sse_event(data=data, event=event, event_id=eid, retry=ev.get("retry") or "")


class _Handler(BaseHTTPRequestHandler):
    server: "HttpMcpProxy"  # type: ignore[assignment]

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return

    def do_DELETE(self) -> None:  # noqa: N802
        """Terminate MCP session (Streamable HTTP session id)."""
        sid = self.headers.get("Mcp-Session-Id") or ""
        if not sid and not self.server.session_id:
            self._refuse(400, "Mcp-Session-Id required for DELETE")
            return
        self.server.session_closed = True
        self.server.session_id = ""
        self.send_response(204)
        self.end_headers()
        self.server.hits += 1

    def do_GET(self) -> None:  # noqa: N802
        """Reverse-GET SSE — MCP Listening for Messages from the Server."""
        accept = (self.headers.get("Accept") or "").lower()
        if "text/event-stream" not in accept:
            self.send_response(405)
            self.send_header("Allow", "GET, POST, DELETE")
            self.send_header("Content-Type", "application/json")
            body = json.dumps(
                {"error": "Accept must include text/event-stream", "ready": False}
            ).encode("utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if not self.server.reverse_get:
            self.send_response(405)
            self.send_header("Allow", "POST, DELETE")
            self.end_headers()
            return
        if self.server.session_closed:
            self._refuse(404, "session closed")
            return

        shim: McpStdioShim = self.server.shim
        last_id = self.headers.get("Last-Event-ID") or ""
        raw_events = self._fetch_upstream_reverse_sse(last_event_id=last_id)
        if raw_events is None and shim.fail_closed:
            self._refuse(502, "fail-closed reverse-GET upstream")
            return

        out_chunks: List[str] = []
        faults = 0
        for i, ev in enumerate(raw_events or []):
            framed = fault_sse_event(
                ev,
                fault_kind=shim.fault.kind if shim.fault.kind != "none" else "none",
                truncate_chars=int(shim.fault.truncate_chars or 32),
            )
            note = "reverse-GET event forwarded"
            if last_id:
                note += f" after Last-Event-ID={last_id}"
            emitted = framed is not None
            if shim.fault.kind != "none":
                faults += 1
                note = f"reverse-GET fault={shim.fault.kind} emitted={emitted}"
            shim.observations.append(
                McpShimObservation(
                    request_id=f"rev-{i}",
                    method="(reverse-get)",
                    fault_kind=shim.fault.kind,
                    upstream_forwarded=True,
                    response_emitted=emitted,
                    note=note,
                )
            )
            if framed is not None:
                out_chunks.append(framed)
            # Single-shot fault kinds consume once on reverse channel
            if shim.fault.kind != "none" and shim.fault.kind not in ("delay", "jitter"):
                break

        payload = "".join(out_chunks).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(payload)))
        if self.server.session_id:
            self.send_header("Mcp-Session-Id", self.server.session_id)
        self.end_headers()
        self.wfile.write(payload)
        self.server.hits += 1
        self.server.reverse_hits += 1
        self.server.reverse_faults += faults

    def _fetch_upstream_reverse_sse(
        self, *, last_event_id: str = ""
    ) -> Optional[List[Dict[str, str]]]:
        upstream = self.server.upstream_url
        if not upstream:
            # Fixture reverse channel: two notifications with ids
            events = [
                {
                    "event": "message",
                    "id": "1",
                    "data": json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "method": "notifications/message",
                            "params": {"ok": True, "reverse": True, "seq": 1},
                        }
                    ),
                    "retry": "",
                },
                {
                    "event": "message",
                    "id": "2",
                    "data": json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "method": "notifications/message",
                            "params": {"ok": True, "reverse": True, "seq": 2},
                        }
                    ),
                    "retry": "",
                },
            ]
            return _resume_after(events, last_event_id)
        try:
            headers = {"Accept": "text/event-stream"}
            if self.server.session_id:
                headers["Mcp-Session-Id"] = self.server.session_id
            if last_event_id:
                headers["Last-Event-ID"] = last_event_id
            req = urllib.request.Request(upstream, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                ctype = str(resp.headers.get("Content-Type") or "")
                raw = resp.read().decode("utf-8", errors="replace")
                if "event-stream" not in ctype and "event:" not in raw:
                    if self.server.shim.fail_closed:
                        self.server.shim.internal_errors += 1
                        return None
                return _resume_after(parse_sse_events(raw), last_event_id)
        except (urllib.error.URLError, TimeoutError, OSError):
            self.server.shim.internal_errors += 1
            return None


def _resume_after(
    events: List[Dict[str, str]], last_event_id: str
) -> List[Dict[str, str]]:
    """SSE resume: drop events up to and including Last-Event-ID."""
    if not last_event_id:
        return events
    out: List[Dict[str, str]] = []
    seen = False
    for ev in events:
        if not seen:
            if str(ev.get("id") or "") == str(last_event_id):
                seen = True
            continue
        out.append(ev)
    # If id never matched, return all (honest: cannot resume → full replay)
    return out if seen else events


# Re-attach POST/refuse onto _Handler (kept after module helpers for clarity)
def _handler_do_post(self: _Handler) -> None:
    length = int(self.headers.get("Content-Length") or 0)
    raw = self.rfile.read(length) if length > 0 else b"{}"
    try:
        body = raw.decode("utf-8")
    except UnicodeDecodeError:
        self._refuse(400, "invalid utf-8")
        return
    if self.server.session_closed:
        self._refuse(404, "session closed")
        return
    shim: McpStdioShim = self.server.shim
    # session_loss: invalidate mid-call before upstream (HTTP plane)
    if shim.fault.kind == "session_loss":
        try:
            peek = json.loads(body)
        except json.JSONDecodeError:
            peek = {}
        method = str(peek.get("method") or "") if isinstance(peek, dict) else ""
        if shim._match(method) if method else True:
            self.server.session_closed = True
            self.server.session_id = ""
            shim.observations.append(
                McpShimObservation(
                    request_id=peek.get("id") if isinstance(peek, dict) else None,
                    method=method or "(session)",
                    fault_kind="session_loss",
                    upstream_forwarded=False,
                    response_emitted=True,
                    note="session_loss — HTTP session invalidated mid-call",
                )
            )
            shim.fault.applied += 1
            err = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": peek.get("id") if isinstance(peek, dict) else None,
                    "error": {
                        "code": -32001,
                        "message": "faultline.session_loss — session invalidated",
                        "data": {"__faultline_session_loss": True},
                    },
                }
            ).encode("utf-8")
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)
            self.server.hits += 1
            return
    out_req = shim.process_line(body)
    if out_req is None and shim.fail_closed:
        self._refuse(502, "fail-closed refused request")
        return
    upstream = self.server.upstream_url
    if upstream:
        try:
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            }
            if self.server.session_id:
                headers["Mcp-Session-Id"] = self.server.session_id
            req = urllib.request.Request(
                upstream,
                data=(out_req or body).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                ctype = str(resp.headers.get("Content-Type") or "")
                upstream_raw = resp.read().decode("utf-8", errors="replace")
                if "event-stream" in ctype:
                    events = parse_sse_events(upstream_raw)
                    upstream_body = events[0]["data"] if events else upstream_raw
                else:
                    upstream_body = upstream_raw
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if shim.fail_closed:
                shim.internal_errors += 1
                self._refuse(502, f"upstream error: {type(exc).__name__}")
                return
            upstream_body = json.dumps(
                {"jsonrpc": "2.0", "id": None, "error": {"message": "upstream"}}
            )
    else:
        try:
            msg = json.loads(out_req or body)
        except json.JSONDecodeError:
            self._refuse(400, "bad json")
            return
        if "method" not in msg and ("result" in msg or "error" in msg):
            self.send_response(202)
            self.end_headers()
            self.server.hits += 1
            return
        if msg.get("method") and msg.get("id") is None:
            self.send_response(202)
            self.end_headers()
            self.server.hits += 1
            return
        rid = msg.get("id")
        upstream_body = json.dumps(
            {"jsonrpc": "2.0", "id": rid, "result": {"ok": True, "echo": True}}
        )

    out_resp = shim.process_line(upstream_body)
    if out_resp is None:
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


def _handler_refuse(self: _Handler, code: int, msg: str) -> None:
    data = json.dumps({"error": msg, "ready": False}).encode("utf-8")
    self.send_response(code)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)


_Handler.do_POST = _handler_do_post  # type: ignore[method-assign]
_Handler._refuse = _handler_refuse  # type: ignore[method-assign]


def _json_to_sse_events(body: str, *, fault_kind: str) -> Optional[list[str]]:
    if fault_kind == "drop":
        return None
    events = [format_sse_event(data=body, event="message", event_id="1")]
    if fault_kind == "corrupt":
        events.append(
            format_sse_event(
                data='{"__faultline_sse_corrupt":true}', event="message", event_id="2"
            )
        )
    elif fault_kind == "empty":
        events = [format_sse_event(data="{}", event="message")]
    elif fault_kind == "truncate":
        truncated = body[: max(8, len(body) // 3)]
        events = [format_sse_event(data=truncated, event="message")]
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
        reverse_get: bool = False,
        session_id: str = "",
    ) -> None:
        if upstream_url:
            _loopback_only(upstream_url)
        self.shim = McpStdioShim(fault=fault, fail_closed=fail_closed)
        self.upstream_url = upstream_url
        self.hits = 0
        self.reverse_hits = 0
        self.reverse_faults = 0
        self.sse = bool(sse)
        self.reverse_get = bool(reverse_get)
        self.session_id = session_id or ""
        self.session_closed = False
        super().__init__(("127.0.0.1", port), _Handler)

    @property
    def address(self) -> Tuple[str, int]:
        return ("127.0.0.1", int(self.server_address[1]))


class _UpstreamHandler(BaseHTTPRequestHandler):
    """Minimal Streamable-HTTP upstream (POST JSON + GET reverse SSE)."""

    server: "UpstreamHttpMcp"  # type: ignore[assignment]

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return

    def do_GET(self) -> None:  # noqa: N802
        accept = (self.headers.get("Accept") or "").lower()
        if "text/event-stream" not in accept:
            self.send_response(405)
            self.end_headers()
            return
        note = json.dumps(
            {
                "jsonrpc": "2.0",
                "method": "notifications/message",
                "params": {"ok": True, "from": "upstream", "reverse": True},
            }
        )
        # Optional server→client request for honesty labs
        req = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": "up-1",
                "method": "ping",
                "params": {},
            }
        )
        body = (
            format_sse_event(data=note, event="message", event_id="u1")
            + format_sse_event(data=req, event="message", event_id="u2")
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.server.get_hits += 1

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            msg = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_response(400)
            self.end_headers()
            return
        if "method" not in msg:
            self.send_response(202)
            self.end_headers()
            self.server.post_hits += 1
            return
        if msg.get("id") is None:
            self.send_response(202)
            self.end_headers()
            self.server.post_hits += 1
            return
        rid = msg.get("id")
        out = json.dumps(
            {"jsonrpc": "2.0", "id": rid, "result": {"ok": True, "upstream": True}}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)
        self.server.post_hits += 1


class UpstreamHttpMcp(ThreadingHTTPServer):
    def __init__(self, port: int = 0) -> None:
        self.get_hits = 0
        self.post_hits = 0
        super().__init__(("127.0.0.1", port), _UpstreamHandler)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{int(self.server_address[1])}/mcp"


def run_http_mcp_demo(
    *,
    fault_kind: str = "drop",
    delay_ms: int = 0,
    sse: bool = False,
    reverse_get: bool = False,
    with_upstream: bool = False,
) -> Dict[str, Any]:
    """Self-contained honesty probe — optional real loopback upstream + reverse-GET."""
    import urllib.request

    exp = new_experiment_id()
    fault = McpShimFault(kind=fault_kind, delay_ms=delay_ms, match_method="tools/call")
    upstream_srv: Optional[UpstreamHttpMcp] = None
    upstream_url: Optional[str] = None
    if with_upstream or reverse_get:
        # reverse-GET demo always uses a real upstream so proxy forwards GET
        upstream_srv = UpstreamHttpMcp()
        uth = threading.Thread(target=upstream_srv.serve_forever, daemon=True)
        uth.start()
        upstream_url = upstream_srv.url

    # For reverse-GET faults, match any method on reverse path via fault kind only
    if reverse_get:
        fault = McpShimFault(kind=fault_kind, delay_ms=delay_ms, match_method=None)

    proxy = HttpMcpProxy(
        fault=fault,
        upstream_url=upstream_url,
        fail_closed=True,
        sse=sse,
        reverse_get=True if reverse_get else False,
        session_id="fl-demo-session",
    )
    thread = threading.Thread(target=proxy.serve_forever, daemon=True)
    thread.start()
    host, port = proxy.address
    receipt = make_receipt(
        experiment_id=exp,
        fault_id=fault_kind,
        family="http_mcp",
        target="loopback_http_mcp",
        params={
            "listen": [host, port],
            "sse": bool(sse),
            "reverse_get": bool(reverse_get),
            "with_upstream": bool(upstream_url),
        },
        evidence={
            "proxy_started": True,
            "sse": bool(sse),
            "reverse_get": bool(reverse_get),
            "upstream": upstream_url,
        },
    )
    client_saw_ok = False
    content_type = ""
    reverse_body = ""
    try:
        url = f"http://{host}:{port}/mcp"
        if reverse_get:
            req = urllib.request.Request(
                url,
                headers={
                    "Accept": "text/event-stream",
                    "Mcp-Session-Id": "fl-demo-session",
                },
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    code = int(getattr(resp, "status", None) or resp.getcode())
                    content_type = str(resp.headers.get("Content-Type") or "")
                    reverse_body = resp.read().decode("utf-8", errors="replace")
                    client_saw_ok = (
                        code == 200
                        and "event-stream" in content_type
                        and "event:" in reverse_body
                        and "ok" in reverse_body
                        and "__faultline_sse_corrupt" not in reverse_body
                    )
            except urllib.error.HTTPError:
                client_saw_ok = False
            except Exception:
                client_saw_ok = False
        else:
            payload = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "ping"},
                }
            ).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Mcp-Session-Id": "fl-demo-session",
            }
            if sse:
                headers["Accept"] = "text/event-stream"
            req = urllib.request.Request(
                url, data=payload, headers=headers, method="POST"
            )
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
                            and "__faultline_session_loss" not in raw
                        )
                    else:
                        client_saw_ok = (
                            code == 200
                            and "ok" in raw
                            and "__faultline_session_loss" not in raw
                        )
            except urllib.error.HTTPError:
                client_saw_ok = False
            except Exception:
                client_saw_ok = False
    finally:
        proxy.shutdown()
        if upstream_srv is not None:
            upstream_srv.shutdown()

    faults = sum(
        1
        for o in proxy.shim.observations
        if o.fault_kind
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
            "in_doubt",
            "session_loss",
            "hang",
            "disconnect",
        )
        and o.method in ("(response)", "(reverse-get)", "(session)", "tools/call")
    )
    if reverse_get and fault_kind == "drop" and not client_saw_ok:
        verdict = FAIL_CLOSED
    elif reverse_get and fault_kind != "none" and faults > 0 and not client_saw_ok:
        verdict = FAIL_CLOSED
    elif reverse_get and fault_kind != "none" and faults > 0 and client_saw_ok:
        verdict = SILENT_GREEN
    elif reverse_get and fault_kind == "none" and client_saw_ok:
        verdict = FAIL_CLOSED
    elif fault_kind != "none" and faults > 0 and not client_saw_ok:
        verdict = FAIL_CLOSED
    elif fault_kind != "none" and faults > 0 and client_saw_ok:
        verdict = SILENT_GREEN
    elif fault_kind != "none" and faults == 0 and not (
        sse and fault_kind == "drop"
    ) and not (reverse_get and fault_kind == "drop"):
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
        "reverse_get": bool(reverse_get),
        "with_upstream": bool(upstream_url),
        "upstream_url": upstream_url,
        "content_type": content_type,
        "client_saw_ok": client_saw_ok,
        "hits": proxy.hits,
        "reverse_hits": proxy.reverse_hits,
        "reverse_faults": proxy.reverse_faults,
        "reverse_body_prefix": reverse_body[:200],
        "observations": [asdict(o) for o in proxy.shim.observations],
        "inject_receipt": receipt.as_dict(),
        "listen": list(proxy.address),
        "note": (
            "Streamable-HTTP POST + reverse-GET SSE proxy — fail-closed. Never PASS."
        ),
    }
