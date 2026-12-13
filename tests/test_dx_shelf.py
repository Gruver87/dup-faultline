"""Shelf-ready DX: init / validate / explain / scenario."""

from __future__ import annotations

from pathlib import Path

from faultline.cli import main
from faultline.explain import explain_verdict, human_report_md
from faultline.init_project import init_project
from faultline.runner import run_suite
from faultline.scenario import load_scenario, validate_scenario


def test_validate_example_toml():
    data = load_scenario(Path("examples/scenario.quick.toml"))
    v = validate_scenario(data, strict=True)
    assert v["ok"] is True
    assert v["targets"] == ["honest_seal"]


def test_validate_unknown_target_fails():
    v = validate_scenario(
        {"targets": ["nope"], "faults": ["timeout"]},
        strict=True,
    )
    assert v["ok"] is False
    assert any("unknown target" in e for e in v["errors"])


def test_init_scaffold(tmp_path: Path):
    result = init_project(tmp_path, with_mcp=True, with_gha=True, fmt="toml")
    assert result["ok"] is True
    assert (tmp_path / ".faultline" / "scenario.toml").is_file()
    assert (tmp_path / ".mcp.json").is_file() or (
        tmp_path / ".faultline" / "mcp.snippet.json"
    ).is_file()
    assert main(["validate", "--strict", str(tmp_path / ".faultline" / "scenario.toml")]) == 0


def test_explain_ru():
    text = explain_verdict("SILENT_GREEN", lang="ru")
    assert "честности" in text or "PASS" in text


def test_human_report_md():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
    )
    md = human_report_md(suite, lang="en")
    assert "does NOT prove" in md or "What this does NOT prove" in md
    assert "ready:" in md


def test_cli_run_scenario(tmp_path: Path):
    scen = Path("examples/scenario.quick.toml")
    code = main(
        [
            "run",
            "--scenario",
            str(scen),
            "--matrix-md",
            str(tmp_path / "m.md"),
            "--report-md",
            str(tmp_path / "r.md"),
            "--save-suite",
            str(tmp_path / "s.json"),
        ]
    )
    assert code == 0
    assert (tmp_path / "m.md").is_file()
    assert (tmp_path / "r.md").is_file()
    assert main(["explain", "--suite-json", str(tmp_path / "s.json"), "--lang", "ru"]) == 0


def test_demo_writes_artifacts(tmp_path: Path):
    code = main(["demo", "--out", str(tmp_path / "demo"), "--lang", "en"])
    # silent_green in demo → exit 3 (honesty failure expected)
    assert code == 3
    assert (tmp_path / "demo" / "matrix.md").is_file()
    assert (tmp_path / "demo" / "report.md").is_file()
    assert (tmp_path / "demo" / "pack" / "pack.json").is_file()
