"""0.2.23: JSON-RPC contract, ping, elicitation/sampling, log flood, second init."""

from __future__ import annotations

import json

from faultline.cli import main
from faultline.exits import EXIT_CLEAN
from faultline.mcp_shim import McpShimFault, McpStdioShim


def _call(s: McpStdioShim, rid: int = 1) -> str | None:
    s.process_line(
        f'{{"jsonrpc":"2.0","id":{rid},"method":"tools/call","params":{{}}}}'
    )
    return s.process_line(f'{{"jsonrpc":"2.0","id":{rid},"result":{{"ok":true}}}}')


def test_result_with_error():
    s = McpStdioShim(fault=McpShimFault(kind="result_with_error", match_method="tools/call"))
    out = json.loads(_call(s) or "{}")
    assert "result" in out and "error" in out


def test_missing_and_invalid_jsonrpc():
    m = McpStdioShim(fault=McpShimFault(kind="missing_jsonrpc", match_method="tools/call"))
    mout = json.loads(_call(m) or "{}")
    assert "jsonrpc" not in mout and mout.get("result", {}).get("__faultline_missing_jsonrpc")

    i = McpStdioShim(fault=McpShimFault(kind="invalid_jsonrpc", match_method="tools/call"))
    iout = json.loads(_call(i) or "{}")
    assert iout.get("jsonrpc") == "1.0"


def test_batch_refuse():
    s = McpStdioShim(fault=McpShimFault(kind="batch_refuse"), fail_closed=True)
    out = s.process_line(
        '[{"jsonrpc":"2.0","id":1,"method":"ping"},{"jsonrpc":"2.0","id":2,"method":"ping"}]'
    )
    assert out is not None and out.startswith("__FAULTLINE_TO_CLIENT__")
    assert "__faultline_batch_refuse" in out


def test_ping_drop():
    s = McpStdioShim(fault=McpShimFault(kind="ping_drop", match_method="ping"))
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}')
    assert s.process_line('{"jsonrpc":"2.0","id":1,"result":{}}') is None


def test_elicitation_sampling_log():
    e = McpStdioShim(fault=McpShimFault(kind="elicitation_inject", match_method="tools/call"))
    eout = _call(e)
    assert eout is not None and "elicitation/create" in eout

    sm = McpStdioShim(fault=McpShimFault(kind="sampling_inject", match_method="tools/call"))
    sout = _call(sm)
    assert sout is not None and "sampling/createMessage" in sout

    lg = McpStdioShim(
        fault=McpShimFault(kind="log_flood", match_method="tools/call", progress_steps=2)
    )
    lout = _call(lg)
    assert lout is not None and lout.count("notifications/message") == 2


def test_second_initialize():
    s = McpStdioShim(fault=McpShimFault(kind="second_initialize"))
    first = s.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'
    )
    assert first is not None and not first.startswith("__FAULTLINE_TO_CLIENT__")
    # pass through response for first
    assert s.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05"}}'
    )
    second = s.process_line(
        '{"jsonrpc":"2.0","id":2,"method":"initialize","params":{}}'
    )
    assert second is not None and "__faultline_second_initialize" in second


def test_cli_demos():
    for fault in (
        "result_with_error",
        "missing_jsonrpc",
        "invalid_jsonrpc",
        "batch_refuse",
        "ping_drop",
        "elicitation_inject",
        "sampling_inject",
        "log_flood",
        "second_initialize",
    ):
        assert main(["mcp-proxy-demo", "--fault", fault]) == EXIT_CLEAN, fault


def test_audit_covers_023():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in (
        "result_with_error",
        "missing_jsonrpc",
        "invalid_jsonrpc",
        "batch_refuse",
        "ping_drop",
        "elicitation_inject",
        "sampling_inject",
        "log_flood",
        "second_initialize",
    ):
        assert need in ids
    assert r["covered"] == r["total"]
    assert r["ok"] is True
