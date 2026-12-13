"""0.2.19: server_episode, registry_inconsistency, plan probability, Last-Event-ID, disk_fill."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from faultline.cli import main
from faultline.disk_fill import MAX_BYTES, cleanup_fill, fill_disk_capped
from faultline.exits import EXIT_CANNOT_PROCEED, EXIT_CLEAN
from faultline.fault_plan import FaultPlan, FaultRule, PlanArmer
from faultline.http_mcp import _resume_after, run_http_mcp_demo
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.vocab import FAIL_CLOSED, UNVERIFIABLE


def test_schema_drift_shim():
    s = McpStdioShim(fault=McpShimFault(kind="schema_drift", match_method="tools/call"))
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    assert out is not None
    assert "__faultline_schema_drift" in out
    body = json.loads(out)
    assert "ok" not in (body.get("result") or {})
    assert body["result"].get("ok_v2") is True


def test_server_episode_burst():
    s = McpStdioShim(
        fault=McpShimFault(kind="server_episode", match_method=None, episode=2)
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
    # third call after episode exhausted — pass-through ok
    assert outs[2] is not None and json.loads(outs[2]).get("result", {}).get("ok") is True


def test_registry_inconsistency_ghost():
    s = McpStdioShim(
        fault=McpShimFault(kind="registry_inconsistency", match_method="tools/list")
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}')
    listed = s.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"tools":[{"name":"real"}]}}'
    )
    assert listed is not None
    assert "faultline_ghost_tool" in listed
    ghost = s.process_line(
        '{"jsonrpc":"2.0","id":2,"method":"tools/call",'
        '"params":{"name":"faultline_ghost_tool"}}'
    )
    assert ghost is not None
    assert ghost.startswith("__FAULTLINE_TO_CLIENT__")
    err = json.loads(ghost[len("__FAULTLINE_TO_CLIENT__") :])
    assert err["error"]["data"]["__faultline_registry_inconsistency"] is True


def test_plan_probability_and_priority():
    plan = FaultPlan(
        seed="fl-019",
        rules=[
            FaultRule(
                name="low",
                tool="write*",
                inject="drop",
                occurrence=1,
                probability=1.0,
                priority=1,
            ),
            FaultRule(
                name="high",
                tool="write*",
                inject="error",
                occurrence=1,
                probability=1.0,
                priority=10,
            ),
            FaultRule(
                name="never",
                tool="read",
                inject="corrupt",
                occurrence=1,
                probability=0.0,
            ),
        ],
    )
    armer = PlanArmer(plan)
    hit = armer.on_tools_call("write_file")
    assert hit is not None and hit.name == "high" and hit.inject == "error"
    assert armer.on_tools_call("read") is None  # probability 0


def test_plan_fnmatch_glob():
    plan = FaultPlan(
        seed="fl-019",
        rules=[FaultRule(name="g", tool="db_*", inject="timeout", occurrence=1)],
    )
    armer = PlanArmer(plan)
    assert armer.on_tools_call("db_put") is not None
    assert armer.on_tools_call("other") is None


def test_resume_after_last_event_id():
    events = [
        {"id": "1", "data": "a"},
        {"id": "2", "data": "b"},
        {"id": "3", "data": "c"},
    ]
    assert [e["id"] for e in _resume_after(events, "1")] == ["2", "3"]
    assert [e["id"] for e in _resume_after(events, "")] == ["1", "2", "3"]
    # unknown id → full replay (honest cannot-resume)
    assert len(_resume_after(events, "99")) == 3


def test_disk_fill_capped_and_refuse():
    with tempfile.TemporaryDirectory(prefix="fl-disk-") as td:
        r = fill_disk_capped(Path(td), nbytes=4096)
        assert r["verdict"] == FAIL_CLOSED
        assert r["written"] == 4096
        assert Path(r["path"]).is_file()
        cleanup_fill(Path(r["path"]))
    refuse = fill_disk_capped(Path("."), nbytes=MAX_BYTES + 1)
    assert refuse["verdict"] == UNVERIFIABLE
    assert refuse["ok"] is False


def test_cli_disk_fill_and_demos():
    with tempfile.TemporaryDirectory(prefix="fl-cli-disk-") as td:
        assert main(["disk-fill", "--work", td, "--nbytes", "2048", "--cleanup"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "schema_drift"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "server_episode", "--episode", "2"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "registry_inconsistency"]) == EXIT_CLEAN
    assert main(["disk-fill", "--nbytes", str(MAX_BYTES + 1)]) == EXIT_CANNOT_PROCEED


def test_reverse_get_still_ok():
    r = run_http_mcp_demo(fault_kind="drop", reverse_get=True)
    assert r["verdict"] == FAIL_CLOSED
    assert r["reverse_hits"] >= 1


def test_audit_covers_019():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in (
        "server_episode",
        "registry_inconsistency",
        "mcp_schema_drift",
        "plan_probability",
        "sse_last_event_id",
        "disk_fill_capped",
    ):
        assert need in ids
    assert r["covered"] == r["total"]
    assert r["ok"] is True
