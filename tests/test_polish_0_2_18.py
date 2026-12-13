"""0.2.18: reverse-GET Streamable-HTTP to real loopback upstream."""

from __future__ import annotations

from faultline.cli import main
from faultline.exits import EXIT_CLEAN
from faultline.http_mcp import (
    UpstreamHttpMcp,
    fault_sse_event,
    format_sse_event,
    parse_sse_events,
    run_http_mcp_demo,
)
from faultline.vocab import FAIL_CLOSED
import threading


def test_parse_and_format_sse():
    raw = format_sse_event(data='{"a":1}', event="message", event_id="9")
    raw += format_sse_event(data='{"b":2}', event="message", event_id="10")
    events = parse_sse_events(raw)
    assert len(events) == 2
    assert events[0]["id"] == "9"
    assert '"a":1' in events[0]["data"]


def test_fault_sse_drop():
    ev = {"event": "message", "id": "1", "data": '{"ok":true}', "retry": ""}
    assert fault_sse_event(ev, fault_kind="drop") is None
    framed = fault_sse_event(ev, fault_kind="corrupt")
    assert framed is not None and "__faultline_sse_corrupt" in framed


def test_reverse_get_none_through_upstream():
    result = run_http_mcp_demo(fault_kind="none", reverse_get=True)
    assert result["reverse_get"] is True
    assert result["with_upstream"] is True
    assert result["upstream_url"]
    assert result["client_saw_ok"] is True
    assert result["reverse_hits"] >= 1
    assert result["verdict"] == FAIL_CLOSED
    assert any(o["method"] == "(reverse-get)" for o in result["observations"])


def test_reverse_get_drop():
    result = run_http_mcp_demo(fault_kind="drop", reverse_get=True)
    assert result["client_saw_ok"] is False
    assert result["verdict"] == FAIL_CLOSED
    assert result["reverse_hits"] >= 1


def test_reverse_get_corrupt():
    result = run_http_mcp_demo(fault_kind="corrupt", reverse_get=True)
    assert result["verdict"] == FAIL_CLOSED
    assert result["client_saw_ok"] is False


def test_post_with_real_upstream():
    result = run_http_mcp_demo(fault_kind="none", with_upstream=True)
    assert result["with_upstream"] is True
    assert result["client_saw_ok"] is True
    assert result["verdict"] == FAIL_CLOSED


def test_upstream_server_get_post():
    import urllib.request

    srv = UpstreamHttpMcp()
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        req = urllib.request.Request(
            srv.url, headers={"Accept": "text/event-stream"}, method="GET"
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            body = resp.read().decode("utf-8")
            assert "event:" in body
            assert "notifications/message" in body
        assert srv.get_hits >= 1
    finally:
        srv.shutdown()


def test_cli_reverse_get():
    assert main(["http-mcp", "--reverse-get", "--fault", "drop"]) == EXIT_CLEAN
    assert main(["http-mcp", "--with-upstream", "--fault", "none"]) == EXIT_CLEAN


def test_audit_covers_018():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "reverse_get_sse" in ids
    assert r["covered"] == r["total"]
