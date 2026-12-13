"""0.2.24: hang, response_after_cancellation, disconnect, session_loss."""

from __future__ import annotations

import json

from faultline.cli import main
from faultline.exits import EXIT_CLEAN
from faultline.http_mcp import run_http_mcp_demo
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.vocab import FAIL_CLOSED


def test_hang_capped():
    s = McpStdioShim(
        fault=McpShimFault(kind="hang", match_method="tools/call", hang_ms=5)
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = json.loads(
        s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') or "{}"
    )
    assert out["result"]["__faultline_hang"] is True
    assert out["result"]["hang_ms"] == 5


def test_response_after_cancellation():
    s = McpStdioShim(
        fault=McpShimFault(
            kind="response_after_cancellation", match_method="tools/call"
        )
    )
    s.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"t"}}'
    )
    cancel = s.process_line(
        '{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}}'
    )
    assert cancel is not None  # forwarded (unlike cancel_ignore)
    out = json.loads(
        s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') or "{}"
    )
    assert out["result"]["__faultline_response_after_cancellation"] is True
    assert out["result"]["cancel_seen"] is True


def test_disconnect():
    s = McpStdioShim(
        fault=McpShimFault(kind="disconnect", match_method="tools/call")
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    assert s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None
    assert s.disconnect_transport is True


def test_session_loss_stdio():
    s = McpStdioShim(
        fault=McpShimFault(kind="session_loss", match_method="tools/call")
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = json.loads(
        s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') or "{}"
    )
    assert out["error"]["data"]["__faultline_session_loss"] is True


def test_session_loss_http():
    r = run_http_mcp_demo(fault_kind="session_loss")
    assert r["verdict"] == FAIL_CLOSED
    assert r["client_saw_ok"] is False
    kinds = {o["fault_kind"] for o in r["observations"]}
    assert "session_loss" in kinds


def test_cli_demos():
    for fault in (
        "hang",
        "response_after_cancellation",
        "disconnect",
        "session_loss",
    ):
        assert main(["mcp-proxy-demo", "--fault", fault]) == EXIT_CLEAN, fault


def test_audit_covers_024():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in (
        "hang",
        "response_after_cancellation",
        "disconnect",
        "session_loss",
    ):
        assert need in ids
    assert r["covered"] == r["total"]
    assert r["ok"] is True
