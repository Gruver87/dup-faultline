"""0.2.14: replace, jitter, tool_error, process_exit, max_tool_calls."""

from __future__ import annotations

import io
import json
from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CLEAN
from faultline.fixture import DiskFixture
from faultline.fixture_assert import assert_fixture
from faultline.mcp_proxy import demo_upstream_echo_once, run_mcp_proxy
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN


def test_replace_result():
    shim = McpStdioShim(fault=McpShimFault(kind="replace", match_method="tools/call"))
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"real":true}}')
    assert out is not None
    body = json.loads(out)
    assert body["result"].get("__faultline_replaced") is True
    assert body["result"].get("ok") is True


def test_jitter_seed_stable():
    a = McpStdioShim(
        fault=McpShimFault(kind="jitter", match_method="tools/call", delay_ms=5)
    )
    b = McpStdioShim(
        fault=McpShimFault(kind="jitter", match_method="tools/call", delay_ms=5)
    )
    for shim in (a, b):
        shim.process_line('{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{}}')
        shim.process_line('{"jsonrpc":"2.0","id":7,"result":{"ok":true}}')
    note_a = [o.note for o in a.observations if o.fault_kind == "jitter"][0]
    note_b = [o.note for o in b.observations if o.fault_kind == "jitter"][0]
    assert note_a == note_b


def test_tool_error_iserror():
    shim = McpStdioShim(fault=McpShimFault(kind="tool_error", match_method="tools/call"))
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    body = json.loads(out or "{}")
    assert body["result"].get("isError") is True
    assert "error" not in body


def test_process_exit_kills_upstream():
    client_in = io.StringIO(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
    )
    client_out = io.StringIO()
    ledger = run_mcp_proxy(
        demo_upstream_echo_once(),
        fault_kind="process_exit",
        match_method="tools/call",
        client_in=client_in,
        client_out=client_out,
        timeout_sec=8.0,
    )
    assert any(o["fault_kind"] == "process_exit" for o in ledger["observations"])
    assert ledger["verdict"] == FAIL_CLOSED


def test_max_tool_calls_assert(tmp_path: Path):
    fx = DiskFixture(tmp_path / "fx")
    fx.record_tool_call("create_resource")
    fx.record_tool_call("create_resource")
    fx.record_tool_call("create_resource")
    result = assert_fixture(
        fx,
        [{"type": "max_tool_calls", "id": "mtc", "tool": "create_resource", "value": 2}],
    )
    assert result["verdict"] == SILENT_GREEN
    assert result["all_held"] is False
    ok = assert_fixture(
        fx,
        [{"type": "max_tool_calls", "id": "mtc2", "tool": "create_resource", "value": 3}],
    )
    assert ok["all_held"] is True
    assert ok["verdict"] == FAIL_CLOSED


def test_cli_replace_and_tool_error():
    assert main(["mcp-proxy-demo", "--fault", "replace"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "tool_error"]) == EXIT_CLEAN


def test_audit_covers_014():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "replace_result" in ids
    assert "process_exit" in ids
    assert "tool_error_vs_rpc" in ids
    assert "max_tool_calls" in ids
    assert r["covered"] == r["total"]
    assert main(["audit", "--no-selftest"]) == EXIT_CLEAN
