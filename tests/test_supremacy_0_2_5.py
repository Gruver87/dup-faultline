"""0.2.5 supremacy: catalog, diagnose, compare, seed, jobs, new faults."""

from __future__ import annotations

import json
from pathlib import Path

from faultline.catalog import list_catalog
from faultline.cli import main
from faultline.compare import compare_signatures
from faultline.diagnose import diagnose_suite
from faultline.portrait import build_signature, phase_ribbon
from faultline.runner import run_suite
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN


def test_stale_and_schema_faults():
    suite = run_suite(
        targets=["honest_seal", "silent_green"],
        fault_ids=["stale_claim", "schema_drift"],
        include_baseline=False,
    )
    m = suite["matrix"]
    assert m["honest_seal"]["stale_claim"] == FAIL_CLOSED
    assert m["honest_seal"]["schema_drift"] == FAIL_CLOSED
    assert m["silent_green"]["stale_claim"] == SILENT_GREEN
    assert m["silent_green"]["schema_drift"] == SILENT_GREEN


def test_seed_stable_experiment_id():
    a = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="unit-seed-1",
    )
    b = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="unit-seed-1",
    )
    assert a["experiment_id"] == b["experiment_id"]
    assert a["experiment_id"].startswith("fl_")


def test_jobs_parallel_matches_serial():
    kwargs = dict(
        targets=["honest_seal"],
        fault_ids=["timeout", "disk_full"],
        include_baseline=False,
        seed="jobs-seed",
    )
    serial = run_suite(**kwargs, jobs=1)
    parallel = run_suite(**kwargs, jobs=2)
    assert serial["matrix"] == parallel["matrix"]
    assert serial["experiment_id"] == parallel["experiment_id"]
    assert parallel["jobs"] == 2
    assert parallel["elapsed_ms"] >= 0


def test_diagnose_orders_ruptures(tmp_path: Path):
    suite = run_suite(
        targets=["honest_seal", "silent_green"],
        fault_ids=["disk_full"],
        include_baseline=False,
    )
    d = diagnose_suite(suite, lang="ru")
    assert d["counts"]["ruptures"] >= 1
    assert d["findings"][0]["kind"] == "rupture"
    assert d["findings"][0]["priority"] == "P0"
    path = tmp_path / "suite.json"
    path.write_text(json.dumps(suite), encoding="utf-8")
    assert main(["diagnose", "--suite-json", str(path), "--lang", "en"]) == 0


def test_compare_hole_delta(tmp_path: Path):
    good = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="cmp-a",
    )
    bad = run_suite(
        targets=["silent_green"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="cmp-b",
    )
    left = tmp_path / "a.json"
    right = tmp_path / "b.json"
    left.write_text(json.dumps(build_signature(good)), encoding="utf-8")
    right.write_text(json.dumps(build_signature(bad)), encoding="utf-8")
    cmp = compare_signatures(left, right)
    assert cmp["regressed"] is True
    assert cmp["schema"] == "faultline.compare.v1"
    assert main(["compare", str(left), str(right)]) == 3


def test_catalog_and_phase_ribbon():
    traps = list_catalog(severity="P0")
    assert any(t["id"] == "banned_vocab" for t in traps)
    assert main(["catalog"]) == 0
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
    )
    ribbon = phase_ribbon(suite)
    assert "PHASE RIBBON" in ribbon
    assert "SIET" in ribbon or "[SIET]" in ribbon or "S" in ribbon
