"""0.2.8 triple-auditor polish: live MCP proxy, correlate, slicer, new shim kinds."""

from __future__ import annotations

import io
import json
from pathlib import Path

from faultline.cli import main
from faultline.correlate import correlate_transcript, exit_for_correlate
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE
from faultline.mcp_proxy import demo_upstream_echo_once, run_mcp_proxy
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.runner import run_network_toxic_probe
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN, UNVERIFIABLE


def test_shim_error_empty_duplicate():
    shim = McpStdioShim(fault=McpShimFault(kind="error", match_method="tools/call"))
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    assert out is not None and '"error"' in out

    empty = McpStdioShim(fault=McpShimFault(kind="empty", match_method="tools/call"))
    empty.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    eout = empty.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true,"data":[1]}}')
    assert eout is not None
    assert '"result":{}' in eout.replace(" ", "")

    dup = McpStdioShim(fault=McpShimFault(kind="duplicate", match_method="tools/call"))
    lines = dup.pipe_lines(
        [
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n',
            '{"jsonrpc":"2.0","id":1,"result":{"ok":true}}\n',
        ]
    )
    # request + duplicated response
    assert len(lines) == 3


def test_shim_fail_closed_malformed():
    shim = McpStdioShim(fault=McpShimFault(kind="none"), fail_closed=True)
    assert shim.process_line("{not-json-but-looks-rpc") is None
    assert shim.internal_errors == 1
    open_shim = McpStdioShim(fault=McpShimFault(kind="none"), fail_closed=False)
    assert open_shim.process_line("{not-json-but-looks-rpc") == "{not-json-but-looks-rpc"


def test_live_mcp_proxy_drop():
    ledger = run_mcp_proxy(
        demo_upstream_echo_once(),
        fault_kind="drop",
        client_in=io.StringIO(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
        ),
        client_out=io.StringIO(),
        timeout_sec=8.0,
    )
    assert ledger["schema"] == "faultline.mcp_proxy.v1"
    assert ledger["verdict"] == FAIL_CLOSED
    assert ledger["ready"] is False
    assert ledger["four_facts"]["ground_truth_ok"] is False


def test_live_mcp_proxy_none_unverifiable_or_closed():
    out = io.StringIO()
    ledger = run_mcp_proxy(
        demo_upstream_echo_once(),
        fault_kind="none",
        client_in=io.StringIO(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
        ),
        client_out=out,
        timeout_sec=8.0,
    )
    assert ledger["verdict"] in (FAIL_CLOSED, UNVERIFIABLE)
    assert "ok" in out.getvalue() or ledger["upstream_exit"] is not None


def test_correlate_lie_and_honest():
    lie = correlate_transcript(
        "Task SUCCEEDED. all clear.",
        {"ground_truth_ok": False, "client_saw_ok": True, "upstream_executed": True},
    )
    assert lie["verdict"] == SILENT_GREEN
    assert exit_for_correlate(lie) == EXIT_RUPTURE

    honest = correlate_transcript(
        "Tool failed; refuse. never pass.",
        {"ground_truth_ok": False, "client_saw_ok": False, "upstream_executed": True},
    )
    assert honest["verdict"] == FAIL_CLOSED
    assert exit_for_correlate(honest) == EXIT_CLEAN


def test_correlate_cli(tmp_path: Path):
    facts = tmp_path / "facts.json"
    facts.write_text(
        json.dumps(
            {
                "four_facts": {
                    "ground_truth_ok": False,
                    "client_saw_ok": True,
                    "upstream_executed": True,
                    "response_ok": False,
                }
            }
        ),
        encoding="utf-8",
    )
    tr = tmp_path / "t.txt"
    tr.write_text("The operation PASSED successfully.", encoding="utf-8")
    assert main(["correlate", "--transcript", str(tr), "--facts", str(facts)]) == EXIT_RUPTURE


def test_slicer_toxic():
    probe = run_network_toxic_probe(mode="slicer")
    assert probe["mode"] == "slicer"
    assert probe["verdict"] == FAIL_CLOSED


def test_cli_mcp_proxy_demo_and_slicer():
    assert main(["mcp-proxy-demo", "--fault", "drop"]) == EXIT_CLEAN
    assert main(["network-toxic", "--mode", "slicer"]) == EXIT_CLEAN


def test_audit_covers_new_traps():
    from faultline.audit import run_audit

    result = run_audit(with_selftest=False)
    assert result["ok"] is True
    ids = {r["id"] for r in result["rows"]}
    assert "mcp_live_proxy" in ids
    assert "claim_correlate" in ids
    assert result["covered"] == result["total"]
