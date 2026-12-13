"""0.2.21: not_json, missing_result, wrong_type, orphan_late, arg_drift, list_changed, cpu, duration."""

from __future__ import annotations

import json
import time

from faultline.cli import main
from faultline.cpu_hog import MAX_MS, cpu_hog_capped
from faultline.exits import EXIT_CANNOT_PROCEED, EXIT_CLEAN
from faultline.fault_plan import FaultPlan, FaultRule, PlanArmer
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.vocab import FAIL_CLOSED, UNVERIFIABLE


def _call(s: McpStdioShim, rid: int = 1) -> str | None:
    s.process_line(
        f'{{"jsonrpc":"2.0","id":{rid},"method":"tools/call","params":{{"name":"t"}}}}'
    )
    return s.process_line(
        f'{{"jsonrpc":"2.0","id":{rid},"result":{{"ok":true}}}}'
    )


def test_not_json():
    s = McpStdioShim(fault=McpShimFault(kind="not_json", match_method="tools/call"))
    out = _call(s)
    assert out is not None and "__faultline_not_json" in out
    assert not out.strip().startswith("{") or "broken" in out


def test_missing_result():
    s = McpStdioShim(fault=McpShimFault(kind="missing_result", match_method="tools/call"))
    out = _call(s)
    body = json.loads(out or "{}")
    assert "result" not in body and "error" not in body
    assert body.get("id") == 1


def test_wrong_type():
    s = McpStdioShim(fault=McpShimFault(kind="wrong_type", match_method="tools/call"))
    out = _call(s)
    body = json.loads(out or "{}")
    assert isinstance(body.get("result"), list)


def test_orphan_late():
    s = McpStdioShim(
        fault=McpShimFault(kind="orphan_late", match_method="tools/call", delay_ms=20)
    )
    t0 = time.perf_counter()
    out = _call(s)
    assert (time.perf_counter() - t0) >= 0.015
    assert out is not None and "__faultline_orphan_late" in out


def test_arg_drift():
    s = McpStdioShim(fault=McpShimFault(kind="arg_drift", match_method="tools/call"))
    fwd = s.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call",'
        '"params":{"name":"write","arguments":{"path":"/a","data":"x"}}}'
    )
    assert fwd is not None
    body = json.loads(fwd)
    args = body["params"]["arguments"]
    assert "path_v2" in args and "path" not in args
    assert args["__faultline_arg_drift"] is True


def test_list_changed():
    s = McpStdioShim(fault=McpShimFault(kind="list_changed", match_method="tools/call"))
    out = _call(s)
    assert out is not None and out.startswith("__FAULTLINE_AFTER_NOTIFY__")
    assert "notifications/tools/list_changed" in out


def test_plan_max_duration_expires():
    plan = FaultPlan(
        seed="fl-021",
        max_duration_ms=1,
        rules=[FaultRule(name="a", tool="*", inject="error", occurrence=1)],
    )
    armer = PlanArmer(plan)
    time.sleep(0.02)
    assert armer.on_tools_call("x") is None
    assert armer.expired is True


def test_cpu_hog():
    r = cpu_hog_capped(duration_ms=30)
    assert r["verdict"] == FAIL_CLOSED
    assert r["elapsed_ms"] >= 20
    refuse = cpu_hog_capped(duration_ms=MAX_MS + 1)
    assert refuse["verdict"] == UNVERIFIABLE


def test_cli_demos():
    assert main(["mcp-proxy-demo", "--fault", "not_json"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "missing_result"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "wrong_type"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "orphan_late"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "arg_drift"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "list_changed"]) == EXIT_CLEAN
    assert main(["cpu-hog", "--duration-ms", "20"]) == EXIT_CLEAN
    assert main(["cpu-hog", "--duration-ms", str(MAX_MS + 1)]) == EXIT_CANNOT_PROCEED


def test_audit_covers_021():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in (
        "not_json",
        "missing_result",
        "wrong_type",
        "orphan_late",
        "arg_drift",
        "list_changed",
        "cpu_hog_capped",
        "plan_max_duration",
    ):
        assert need in ids
    assert r["covered"] == r["total"]
    assert r["ok"] is True
