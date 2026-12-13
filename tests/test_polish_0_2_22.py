"""0.2.22: resources/prompts plane, progress, cancel, huge, friction."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from faultline.cli import main
from faultline.context_friction import measure_context_friction
from faultline.exits import EXIT_CLEAN
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.vocab import FAIL_CLOSED


def test_resources_inconsistency():
    s = McpStdioShim(
        fault=McpShimFault(kind="resources_inconsistency", match_method="resources/list")
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"resources/list","params":{}}')
    listed = s.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"resources":[{"uri":"file://r"}]}}'
    )
    assert listed is not None and "faultline://ghost" in listed
    ghost = s.process_line(
        '{"jsonrpc":"2.0","id":2,"method":"resources/read",'
        '"params":{"uri":"faultline://ghost"}}'
    )
    assert ghost is not None and ghost.startswith("__FAULTLINE_TO_CLIENT__")
    assert "__faultline_resources_inconsistency" in ghost


def test_prompts_inconsistency():
    s = McpStdioShim(
        fault=McpShimFault(kind="prompts_inconsistency", match_method="prompts/list")
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"prompts/list","params":{}}')
    listed = s.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"prompts":[{"name":"real"}]}}'
    )
    assert listed is not None and "faultline_ghost_prompt" in listed
    ghost = s.process_line(
        '{"jsonrpc":"2.0","id":2,"method":"prompts/get",'
        '"params":{"name":"faultline_ghost_prompt"}}'
    )
    assert ghost is not None and "__faultline_prompts_inconsistency" in ghost


def test_progress_inject():
    s = McpStdioShim(
        fault=McpShimFault(kind="progress_inject", match_method="tools/call", progress_steps=2)
    )
    s.process_line('{"jsonrpc":"2.0","id":9,"method":"tools/call","params":{}}')
    out = s.process_line('{"jsonrpc":"2.0","id":9,"result":{"ok":true}}')
    assert out is not None and out.startswith("__FAULTLINE_AFTER_NOTIFY__")
    assert out.count("notifications/progress") == 2


def test_cancel_ignore():
    s = McpStdioShim(fault=McpShimFault(kind="cancel_ignore", match_method="tools/call"))
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"t"}}')
    assert (
        s.process_line(
            '{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}}'
        )
        is None
    )
    assert s.cancel_seen is True
    out = s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    body = json.loads(out or "{}")
    assert body["result"]["__faultline_cancel_ignore"] is True
    assert body["result"]["cancel_seen"] is True


def test_duplicate_huge_malformed():
    d = McpStdioShim(
        fault=McpShimFault(kind="duplicate_tool_names", match_method="tools/list")
    )
    d.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}')
    dout = d.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"tools":[{"name":"a","description":"1"}]}}'
    )
    tools = json.loads(dout or "{}")["result"]["tools"]
    assert len(tools) == 2 and tools[0]["name"] == tools[1]["name"]

    h = McpStdioShim(
        fault=McpShimFault(kind="huge_payload", match_method="tools/call", huge_chars=128)
    )
    h.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    hout = h.process_line('{"jsonrpc":"2.0","id":1,"result":{}}')
    text = json.loads(hout or "{}")["result"]["content"][0]["text"]
    assert len(text) == 128

    m = McpStdioShim(
        fault=McpShimFault(kind="malformed_content", match_method="tools/call")
    )
    m.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    mout = m.process_line('{"jsonrpc":"2.0","id":1,"result":{}}')
    item = json.loads(mout or "{}")["result"]["content"][0]
    assert "type" not in item and "text" in item


def test_context_friction():
    r = measure_context_friction({"tools": [{"name": "a", "inputSchema": {"type": "object"}}]})
    assert r["verdict"] == FAIL_CLOSED
    assert r["tool_count"] == 1
    assert r["friction"] is False


def test_cli_demos():
    assert main(["mcp-proxy-demo", "--fault", "resources_inconsistency"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "prompts_inconsistency"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "progress_inject"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "cancel_ignore"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "duplicate_tool_names"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "huge_payload"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "malformed_content"]) == EXIT_CLEAN
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "tools.json"
        p.write_text(json.dumps({"tools": [{"name": "x"}]}), encoding="utf-8")
        assert main(["context-friction", str(p)]) == EXIT_CLEAN


def test_audit_covers_022():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in (
        "resources_inconsistency",
        "prompts_inconsistency",
        "progress_inject",
        "cancel_ignore",
        "duplicate_tool_names",
        "huge_payload",
        "malformed_content",
        "context_friction",
    ):
        assert need in ids
    assert r["covered"] == r["total"]
    assert r["ok"] is True
