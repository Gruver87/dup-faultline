"""0.2.6 audit findings: exit codes, strict keys, landing, warnings, audit cmd."""

from __future__ import annotations

from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE
from faultline.runner import run_suite
from faultline.scenario import validate_scenario


def test_exit_rupture_is_3():
    assert main(["run", "--target", "silent_green", "--fault", "disk_full"]) == EXIT_RUPTURE


def test_exit_clean_is_0():
    assert (
        main(
            [
                "run",
                "--target",
                "honest_seal",
                "--fault",
                "timeout",
                "--no-baseline",
            ]
        )
        == EXIT_CLEAN
    )


def test_strict_unknown_scenario_key():
    v = validate_scenario(
        {
            "schema": "faultline.scenario.v1",
            "targets": ["honest_seal"],
            "faults": ["timeout"],
            "dealy": 800,  # typo — nothing reads it
        },
        strict=True,
    )
    assert v["ok"] is False
    assert any("unknown key" in e for e in v["errors"])


def test_landing_and_warnings():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["disk_full"],
        include_baseline=False,
    )
    cell = suite["cells"][0]
    assert cell["landing"] == "yes"
    assert isinstance(suite.get("warnings"), list)


def test_run_junit(tmp_path: Path):
    junit = tmp_path / "h.xml"
    code = main(
        [
            "run",
            "--target",
            "honest_seal",
            "--fault",
            "timeout",
            "--no-baseline",
            "--junit",
            str(junit),
        ]
    )
    assert code == EXIT_CLEAN
    assert junit.is_file()
    assert "SILENT_GREEN" in junit.read_text(encoding="utf-8") or "testcase" in junit.read_text(
        encoding="utf-8"
    )


def test_audit_cli():
    assert main(["audit", "--no-selftest"]) == EXIT_CLEAN
