"""Core honesty: honest_seal fail-closed; silent_green caught; pack verify."""

from __future__ import annotations

from pathlib import Path

from faultline.pack import export_matrix_md, seal_suite, verify_pack
from faultline.runner import run_suite
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN


def test_honest_seal_fail_closed_under_disk_full():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["disk_full"],
        include_baseline=False,
    )
    cell = suite["cells"][0]
    assert cell["verdict"] == FAIL_CLOSED
    assert suite["ready"] is False


def test_silent_green_caught():
    suite = run_suite(
        targets=["silent_green"],
        fault_ids=["disk_full"],
        include_baseline=False,
    )
    cell = suite["cells"][0]
    assert cell["verdict"] == SILENT_GREEN
    assert suite["summary"]["silent_green"] >= 1


def test_full_grid_detects_silent_green_target():
    suite = run_suite()
    assert suite["ready"] is READY_ALWAYS_FALSE
    assert suite["matrix"]["silent_green"]["banned_vocab"] == SILENT_GREEN
    assert suite["matrix"]["honest_seal"]["disk_full"] == FAIL_CLOSED
    assert int(suite["summary"]["silent_green"]) > 0


def test_seal_and_verify(tmp_path: Path):
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
    )
    out = tmp_path / "pack"
    sealed = seal_suite(suite, out)
    assert sealed["ok"] is True
    assert sealed["ready"] is False
    v = verify_pack(out)
    assert v["ok"] is True
    assert v["ready"] is False
    assert "PASS" not in str(v.get("note") or "").upper() or "not PASS" in v["note"]


def test_matrix_md_mentions_never_pass():
    suite = run_suite(targets=["honest_seal"], fault_ids=["baseline"])
    md = export_matrix_md(suite)
    assert "Never PASS" in md
    assert "honest_seal" in md
