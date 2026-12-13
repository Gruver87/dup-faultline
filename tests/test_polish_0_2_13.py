"""0.2.13: before_upstream, truncate, fixture assert, record-report, packet_loss."""

from __future__ import annotations

import json
from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE
from faultline.fault_plan import PlanArmer, load_fault_plan
from faultline.fixture import DiskFixture
from faultline.fixture_assert import assert_fixture
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.record_report import write_record_report
from faultline.runner import run_network_toxic_probe
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN


def test_before_upstream_drops_request():
    shim = McpStdioShim(
        fault=McpShimFault(
            kind="drop", match_method="tools/call", phase="before_upstream"
        )
    )
    out = shim.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"x"}}'
    )
    assert out is None
    assert shim.observations[-1].upstream_forwarded is False


def test_plan_before_upstream():
    plan = load_fault_plan(Path("examples/plan.before_upstream.toml"))
    shim = McpStdioShim(fault=McpShimFault(kind="none"), plan_armer=PlanArmer(plan))
    out = shim.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"write_file"}}'
    )
    assert out is None


def test_truncate_result():
    shim = McpStdioShim(
        fault=McpShimFault(kind="truncate", match_method="tools/call", truncate_chars=8)
    )
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = shim.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"ok":true,"payload":"ABCDEFGHIJKLMNOP"}}'
    )
    assert out is not None and "__faultline_truncated" in out


def test_assert_fixture_duplicate(tmp_path: Path):
    fx = DiskFixture(tmp_path / "fx")
    fx.write_resource("demo", "a")
    fx.write_resource("demo", "b")
    result = assert_fixture(
        fx,
        [
            {"type": "no_duplicate_resources", "id": "nodup"},
            {"type": "max_writes", "id": "mw", "max": 1},
        ],
    )
    assert result["verdict"] == SILENT_GREEN
    assert result["all_held"] is False
    aj = tmp_path / "a.json"
    aj.write_text(
        json.dumps([{"type": "no_duplicate_resources", "id": "nodup"}]),
        encoding="utf-8",
    )
    assert (
        main(["assert-fixture", "--fixture-dir", str(fx.root), "--assert-json", str(aj)])
        == EXIT_RUPTURE
    )


def test_assert_fixture_clean(tmp_path: Path):
    fx = DiskFixture(tmp_path / "fx2")
    fx.write_resource("only", "1")
    result = assert_fixture(
        fx,
        [
            {"type": "no_duplicate_resources", "id": "nodup"},
            {"type": "fixture_resource_count", "id": "rc", "resource": "only", "equals": 1},
            {"type": "max_writes", "id": "mw", "max": 1},
        ],
    )
    assert result["all_held"] is True
    assert result["verdict"] == FAIL_CLOSED


def test_record_report(tmp_path: Path):
    rec = tmp_path / "r.jsonl"
    rec.write_text(
        json.dumps(
            {
                "method": "tools/call",
                "fault_kind": "drop",
                "upstream_forwarded": True,
                "response_emitted": False,
                "note": "dropped",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "rep"
    result = write_record_report(rec, out)
    assert result["ok"] is True
    assert (out / "record.html").is_file()
    assert main(["record-report", str(rec), "--out", str(out / "cli")]) == EXIT_CLEAN


def test_packet_loss_toxic():
    probe = run_network_toxic_probe(mode="packet_loss")
    assert probe["mode"] == "packet_loss"
    assert probe["verdict"] == FAIL_CLOSED
    assert main(["network-toxic", "--mode", "packet_loss"]) == EXIT_CLEAN


def test_audit_covers_013():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "before_upstream" in ids
    assert "truncate_result" in ids
    assert "fixture_assertions" in ids
    assert "record_report" in ids
    assert r["covered"] == r["total"]
