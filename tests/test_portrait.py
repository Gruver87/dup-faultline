"""Honesty Seismograph / portrait face."""

from __future__ import annotations

from pathlib import Path

from faultline.cli import main
from faultline.portrait import (
    build_signature,
    export_junit,
    export_portrait_html,
    seismograph,
    write_portrait,
)
from faultline.runner import run_suite


def test_seismograph_shows_rupture_and_bedrock():
    suite = run_suite(
        targets=["honest_seal", "silent_green"],
        fault_ids=["disk_full"],
        include_baseline=False,
    )
    text = seismograph(suite)
    assert "SEISMOGRAPH" in text
    assert "█" in text  # silent green
    assert "▓" in text  # fail closed
    assert "NEVER PASS" in text


def test_signature_not_a_score():
    suite = run_suite(
        targets=["silent_green"],
        fault_ids=["timeout"],
        include_baseline=False,
    )
    sig = build_signature(suite)
    assert sig["schema"] == "faultline.signature.v1"
    assert sig["ready"] is False
    assert sig["rupture_count"] >= 1
    assert any(h.startswith("SILENT_GREEN:") for h in sig["residual_holes"])
    assert "PASS" in sig["does_not_prove"]
    assert "score" not in sig
    assert "percent" not in str(sig).lower()


def test_html_offline_and_anti_pass(tmp_path: Path):
    suite = run_suite(
        targets=["honest_seal", "silent_green"],
        fault_ids=["canary_token"],
        include_baseline=False,
    )
    doc = export_portrait_html(suite, lang="ru")
    assert "cdn." not in doc.lower()
    assert "http://" not in doc.split("<style>")[0]  # no remote before style
    assert "NEVER PASS" in doc
    assert "ready" in doc
    assert "rupture" in doc
    out = write_portrait(suite, tmp_path / "p", lang="en")
    assert Path(out["paths"]["portrait_html"]).is_file()
    assert Path(out["paths"]["signature"]).is_file()
    junit = export_junit(suite)
    assert "SILENT_GREEN" in junit
    assert 'failures="' in junit


def test_cli_portrait(tmp_path: Path):
    code = main(
        [
            "portrait",
            "--out",
            str(tmp_path / "face"),
            "--target",
            "honest_seal",
            "--fault",
            "timeout",
            "--lang",
            "en",
        ]
    )
    assert code == 0
    assert (tmp_path / "face" / "portrait.html").is_file()
