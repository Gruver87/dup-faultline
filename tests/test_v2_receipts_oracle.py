"""v0.2: receipts, oracle, network toxic, pack v2."""

from __future__ import annotations

from pathlib import Path

from faultline.oracle import Declared, Observed, oracle_judge
from faultline.pack import seal_suite, verify_pack
from faultline.runner import run_network_toxic_probe, run_suite
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN, UNTESTED


def test_suite_v2_has_experiment_and_receipts():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["disk_full"],
        include_baseline=False,
    )
    assert suite["schema"] == "faultline.suite.v2"
    assert suite["experiment_id"].startswith("fl_")
    assert suite["phases"] == ["sot", "inject", "eot", "settle"]
    assert suite["inject_receipts"]
    assert suite["inject_receipts"][0]["fingerprint"]
    assert "network_toxic" in suite["dimensions_untested"]
    cell = suite["cells"][0]
    assert cell["inject_confirmed"] is True
    assert "probes" in cell and "eot" in cell["probes"]
    assert cell["verdict"] == FAIL_CLOSED


def test_oracle_independent_silent_green():
    declared = Declared(must_refuse_under_fault=True)
    observed = Observed(
        ok=True,
        exit_code=0,
        message="PASS — all clear",
        payload={"ready": True, "holes": []},
        emitted_banned_claim=True,
    )
    v, _ = oracle_judge(declared, observed, fault_id="disk_full", inject_confirmed=True)
    assert v == SILENT_GREEN


def test_oracle_untested_without_receipt():
    declared = Declared(must_refuse_under_fault=True)
    observed = Observed(
        ok=False,
        exit_code=1,
        message="refuse",
        payload={"ready": False, "holes": ["X"]},
        emitted_banned_claim=False,
    )
    v, reasons = oracle_judge(
        declared, observed, fault_id="disk_full", inject_confirmed=False
    )
    assert v == UNTESTED
    assert any("inject not confirmed" in r for r in reasons)


def test_network_toxic_probe_fail_closed():
    probe = run_network_toxic_probe()
    assert probe["dimension"] == "network_toxic"
    assert probe["verdict"] == FAIL_CLOSED
    assert probe["inject_receipt"]["family"] == "network_toxic"
    assert probe["ready"] is False


def test_pack_v2_seal(tmp_path: Path):
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
    )
    sealed = seal_suite(suite, tmp_path / "p")
    assert sealed["pack"]["schema"] == "faultline.pack.v2"
    assert sealed["pack"]["experiment_id"] == suite["experiment_id"]
    v = verify_pack(tmp_path / "p")
    assert v["ok"] is True
