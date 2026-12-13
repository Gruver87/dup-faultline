"""0.2.17: drop_field, notify_dup, episode, fuzz-seeds."""

from __future__ import annotations

import json

from faultline.cli import main
from faultline.exits import EXIT_CLEAN
from faultline.fuzz_seeds import fuzz_plan_file
from faultline.mcp_shim import McpShimFault, McpStdioShim
from pathlib import Path


def test_drop_field():
    shim = McpStdioShim(
        fault=McpShimFault(
            kind="drop_field", match_method="tools/call", drop_field_name="ok"
        )
    )
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true,"x":1}}')
    body = json.loads(out or "{}")
    assert "ok" not in body["result"]
    assert body["result"]["__faultline_drop_field"] == "ok"
    assert body["result"]["x"] == 1


def test_notify_dup():
    shim = McpStdioShim(
        fault=McpShimFault(kind="notify_dup", match_method="notifications/")
    )
    out = shim.process_line(
        '{"jsonrpc":"2.0","method":"notifications/message","params":{"a":1}}'
    )
    assert out is not None and out.startswith("__FAULTLINE_DUP__")


def test_episode_burst():
    shim = McpStdioShim(
        fault=McpShimFault(kind="drop", match_method="tools/call", episode=3)
    )
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    assert shim.fault.applied == 3
    assert shim.process_line('{"jsonrpc":"2.0","id":1,"result":{}}') is None
    assert shim.fault.applied == 2


def test_fuzz_seeds():
    result = fuzz_plan_file(
        Path("examples/plan.noisy_for_shrink.toml"), seeds=8, seed_prefix="t"
    )
    assert result["ok"] is True
    assert result["rupture_classes"] >= 1
    assert main(
        ["fuzz-seeds", "--plan", "examples/plan.noisy_for_shrink.toml", "--seeds", "4"]
    ) == EXIT_CLEAN


def test_cli_drop_field():
    assert main(["mcp-proxy-demo", "--fault", "drop_field"]) == EXIT_CLEAN


def test_audit_covers_017():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "drop_field" in ids
    assert "notify_dup" in ids
    assert "fuzz_seeds" in ids
    assert r["covered"] == r["total"]
