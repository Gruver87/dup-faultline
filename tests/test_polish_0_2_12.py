"""0.2.12 critical: fixture four-facts, timeout, plan, http-mcp, mcp-wrap."""

from __future__ import annotations

import json
from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE
from faultline.fault_plan import PlanArmer, load_fault_plan, validate_fault_plan
from faultline.fixture import DiskFixture, demo_lost_write_scenario, judge_four_facts
from faultline.http_mcp import run_http_mcp_demo
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.mcp_wrap import build_wrap_config
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN, UNVERIFIABLE


def test_fixture_lost_write_demo(tmp_path: Path):
    demo = demo_lost_write_scenario(tmp_path)
    assert demo["judge"]["verdict"] == SILENT_GREEN
    assert demo["snapshot"]["writes"] == 2
    assert main(["fixture-demo", "--work", str(tmp_path / "cli")]) == EXIT_RUPTURE


def test_judge_four_facts_unverifiable_without_fixture():
    j = judge_four_facts(
        upstream_executed=True,
        response_ok=False,
        client_saw_ok=True,
        fixture_ok=None,
    )
    assert j["verdict"] == UNVERIFIABLE


def test_disk_fixture_counts(tmp_path: Path):
    fx = DiskFixture(tmp_path / "fx")
    fx.write_resource("a", "1")
    fx.write_resource("a", "2")
    assert fx.revisions("a") == 2
    assert fx.total_writes() == 2


def test_shim_timeout_short():
    shim = McpStdioShim(
        fault=McpShimFault(kind="timeout", match_method="tools/call", delay_ms=10)
    )
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    assert shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None


def test_fault_plan_armer():
    plan = load_fault_plan(Path("examples/plan.timeout.toml"))
    assert validate_fault_plan(plan)["ok"] is True
    armer = PlanArmer(plan)
    r1 = armer.on_tools_call("write_file")
    assert r1 is not None and r1.inject == "timeout"
    r2 = armer.on_tools_call("write_file")
    assert r2 is not None and r2.inject == "drop"
    assert main(["plan", "validate", "examples/plan.timeout.toml"]) == EXIT_CLEAN


def test_plan_arms_shim():
    plan = load_fault_plan(Path("examples/plan.timeout.toml"))
    shim = McpStdioShim(
        fault=McpShimFault(kind="none"),
        plan_armer=PlanArmer(plan),
    )
    # force short timeout via rule delay_ms=50 already in plan
    shim.fault.timeout_ms = 10
    req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "write_file"},
        }
    )
    shim.process_line(req)
    assert shim.fault.kind == "timeout"
    # override delay for speed
    shim.fault.delay_ms = 5
    assert shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None


def test_http_mcp_drop():
    r = run_http_mcp_demo(fault_kind="drop")
    assert r["verdict"] == FAIL_CLOSED
    assert main(["http-mcp", "--fault", "drop"]) == EXIT_CLEAN


def test_mcp_wrap(tmp_path: Path):
    cfg = build_wrap_config(
        upstream_command="npx",
        upstream_args=["-y", "server"],
        fault="timeout",
    )
    assert "faultline" in cfg["mcpServers"]["faultline-wrapped"]["command"]
    out = tmp_path / "wrap.json"
    assert (
        main(
            [
                "mcp-wrap",
                "--upstream-command",
                "python",
                "--upstream-arg",
                "myserver.py",
                "--out",
                str(out),
            ]
        )
        == EXIT_CLEAN
    )
    assert out.is_file()


def test_audit_new_traps():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "fixture_ground_truth" in ids
    assert "mcp_timeout" in ids
    assert "fault_plan" in ids
    assert "http_mcp_proxy" in ids
    assert r["covered"] == r["total"]
