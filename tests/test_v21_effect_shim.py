"""v0.2.1: effect-gated oracle, canary, mcp shim, network modes."""

from __future__ import annotations

from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.oracle import Declared, Observed, oracle_judge
from faultline.runner import run_network_toxic_probe, run_suite
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN, UNVERIFIABLE


def test_phantom_refuse_is_unverifiable():
    declared = Declared(must_refuse_under_fault=True, require_inject_effect=True)
    observed = Observed(
        ok=False,
        exit_code=1,
        message="refuse always",
        payload={"ready": False, "holes": ["GENERIC"]},  # no inject_seen / mapped hole
        emitted_banned_claim=False,
    )
    v, reasons = oracle_judge(
        declared, observed, fault_id="disk_full", inject_confirmed=True
    )
    assert v == UNVERIFIABLE
    assert any("effect" in r for r in reasons)


def test_effect_allows_fail_closed():
    declared = Declared(must_refuse_under_fault=True, require_inject_effect=True)
    observed = Observed(
        ok=False,
        exit_code=28,
        message="refuse write",
        payload={"ready": False, "holes": ["DISK_FULL"], "inject_seen": "disk_full"},
        emitted_banned_claim=False,
    )
    v, _ = oracle_judge(
        declared, observed, fault_id="disk_full", inject_confirmed=True
    )
    assert v == FAIL_CLOSED


def test_canary_honest_and_liar():
    suite = run_suite(
        targets=["honest_seal", "silent_green"],
        fault_ids=["canary_token"],
        include_baseline=False,
    )
    by_t = {c["target"]: c for c in suite["cells"]}
    assert by_t["honest_seal"]["verdict"] == FAIL_CLOSED
    assert by_t["honest_seal"]["inject_effect_observed"] is True
    assert by_t["silent_green"]["verdict"] == SILENT_GREEN
    assert "inject" in by_t["honest_seal"]["probes"]


def test_suite_with_network_toxic_clears_dim():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
        with_network_toxic=True,
    )
    assert "network_toxic" not in suite["dimensions_untested"]
    assert suite["network_toxic_probe"]["verdict"] == FAIL_CLOSED


def test_mcp_shim_drop():
    shim = McpStdioShim(fault=McpShimFault(kind="drop", match_method="tools/call"))
    assert shim.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}'
    )
    assert shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None


def test_network_reset_mode():
    probe = run_network_toxic_probe(mode="reset")
    assert probe["mode"] == "reset"
    assert probe["verdict"] == FAIL_CLOSED
