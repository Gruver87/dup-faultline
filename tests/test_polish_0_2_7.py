"""0.2.7 triple-auditor polish: seed receipts, hypotheses, bandwidth, mcp pipe."""

from __future__ import annotations

from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.runner import run_network_toxic_probe, run_suite
from faultline.scenario import load_scenario, scenario_to_run_kwargs


def test_seed_stable_receipt_fingerprints():
    a = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout", "disk_full"],
        include_baseline=False,
        seed="repro-pack-1",
        jobs=1,
    )
    b = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout", "disk_full"],
        include_baseline=False,
        seed="repro-pack-1",
        jobs=1,
    )
    assert a["experiment_id"] == b["experiment_id"]
    fa = [r["fingerprint"] for r in a["inject_receipts"]]
    fb = [r["fingerprint"] for r in b["inject_receipts"]]
    assert fa == fb
    assert len(fa) == 2


def test_hypotheses_held_and_fail():
    good = run_suite(
        targets=["honest_seal"],
        fault_ids=["disk_full"],
        include_baseline=False,
        hypotheses=[
            {"id": "nr", "kind": "no_silent_green"},
            {"id": "land", "kind": "landing_required", "fault": "disk_full"},
        ],
    )
    assert good["hypotheses"]["all_held"] is True
    assert main(
        [
            "run",
            "--target",
            "honest_seal",
            "--fault",
            "disk_full",
            "--no-baseline",
        ]
    ) == EXIT_CLEAN

    bad = run_suite(
        targets=["silent_green"],
        fault_ids=["disk_full"],
        include_baseline=False,
        hypotheses=[{"id": "nr", "kind": "no_silent_green"}],
    )
    assert bad["hypotheses"]["all_held"] is False
    from faultline.exits import exit_for_suite

    assert exit_for_suite(bad) == EXIT_RUPTURE


def test_scenario_hypotheses_toml():
    data = load_scenario(__import__("pathlib").Path("examples/scenario.hypotheses.toml"))
    kwargs = scenario_to_run_kwargs(data)
    suite = run_suite(**kwargs)
    assert suite["hypotheses"]["all_held"] is True
    assert suite["seed"] == "hyp-demo"


def test_bandwidth_toxic():
    probe = run_network_toxic_probe(mode="bandwidth")
    assert probe["mode"] == "bandwidth"
    assert probe["verdict"] == "FAIL_CLOSED"


def test_mcp_pipe_lines():
    shim = McpStdioShim(fault=McpShimFault(kind="corrupt", match_method="tools/call"))
    out = shim.pipe_lines(
        [
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}',
            '{"jsonrpc":"2.0","id":1,"result":{"ok":true}}',
        ]
    )
    assert len(out) == 2
    assert "__faultline_corrupt" in out[1]
