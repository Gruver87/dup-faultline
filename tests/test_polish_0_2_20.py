"""0.2.20: wrong_id, burst_error, init_poison, stale, null, plan regex, memory_hog."""

from __future__ import annotations

import json

from faultline.cli import main
from faultline.exits import EXIT_CANNOT_PROCEED, EXIT_CLEAN
from faultline.fault_plan import FaultPlan, FaultRule, PlanArmer
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.memory_hog import MAX_BYTES, memory_hog_capped
from faultline.vocab import FAIL_CLOSED, UNVERIFIABLE


def test_wrong_id():
    s = McpStdioShim(fault=McpShimFault(kind="wrong_id", match_method="tools/call"))
    s.process_line('{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{}}')
    out = s.process_line('{"jsonrpc":"2.0","id":7,"result":{"ok":true}}')
    assert out is not None
    body = json.loads(out)
    assert body["id"] == 8
    assert body["result"]["__faultline_wrong_id"] is True


def test_burst_error_window():
    s = McpStdioShim(
        fault=McpShimFault(kind="burst_error", match_method=None, episode=2)
    )
    outs = []
    for i in range(3):
        s.process_line(
            f'{{"jsonrpc":"2.0","id":{i},"method":"tools/call","params":{{"name":"t{i}"}}}}'
        )
        outs.append(
            s.process_line(f'{{"jsonrpc":"2.0","id":{i},"result":{{"ok":true}}}}')
        )
    assert outs[0] is not None and "error" in json.loads(outs[0])
    assert outs[1] is not None and "error" in json.loads(outs[1])
    assert outs[2] is not None and json.loads(outs[2]).get("result", {}).get("ok") is True


def test_init_poison():
    s = McpStdioShim(fault=McpShimFault(kind="init_poison", match_method="initialize"))
    s.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"initialize",'
        '"params":{"protocolVersion":"2024-11-05","capabilities":{}}}'
    )
    out = s.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05",'
        '"capabilities":{"tools":{}},"serverInfo":{"name":"x","version":"1"}}}'
    )
    assert out is not None
    body = json.loads(out)
    assert body["result"]["protocolVersion"] == "faultline-bogus-protocol"
    assert body["result"]["capabilities"] == {}
    assert body["result"]["__faultline_init_poison"] is True


def test_stale_response():
    s = McpStdioShim(fault=McpShimFault(kind="stale_response", match_method="tools/call"))
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"a"}}')
    first = s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true,"n":1}}')
    assert first is not None and "__faultline_stale" not in first
    s.process_line('{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"b"}}')
    second = s.process_line('{"jsonrpc":"2.0","id":2,"result":{"ok":true,"n":99}}')
    assert second is not None
    body = json.loads(second)
    assert body["result"]["__faultline_stale"] is True
    assert body["result"]["n"] == 1  # prior cache, not 99


def test_null_result():
    s = McpStdioShim(fault=McpShimFault(kind="null_result", match_method="tools/call"))
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    assert out is not None
    assert json.loads(out)["result"] is None


def test_plan_regex():
    plan = FaultPlan(
        seed="fl-020",
        rules=[FaultRule(name="r", tool="re:^db_\\d+$", inject="error", occurrence=1)],
    )
    armer = PlanArmer(plan)
    assert armer.on_tools_call("db_12") is not None
    assert armer.on_tools_call("db_x") is None
    assert armer.on_tools_call("other") is None


def test_memory_hog():
    r = memory_hog_capped(nbytes=1024 * 1024)
    assert r["verdict"] == FAIL_CLOSED
    assert r["released"] is True
    refuse = memory_hog_capped(nbytes=MAX_BYTES + 1)
    assert refuse["verdict"] == UNVERIFIABLE


def test_cli_demos_and_memory():
    assert main(["mcp-proxy-demo", "--fault", "wrong_id"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "burst_error", "--episode", "2"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "init_poison"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "stale_response"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "null_result"]) == EXIT_CLEAN
    assert main(["memory-hog", "--nbytes", "1048576"]) == EXIT_CLEAN
    assert main(["memory-hog", "--nbytes", str(MAX_BYTES + 1)]) == EXIT_CANNOT_PROCEED


def test_audit_covers_020():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in (
        "wrong_id",
        "burst_error",
        "init_poison",
        "stale_response",
        "null_result",
        "plan_regex",
        "memory_hog_capped",
    ):
        assert need in ids
    assert r["covered"] == r["total"]
    assert r["ok"] is True
