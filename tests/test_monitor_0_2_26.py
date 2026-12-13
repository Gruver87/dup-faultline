"""0.2.26: Honesty Monitor — timeline + HTML scrubber."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_USAGE
from faultline.monitor import (
    build_monitor,
    export_monitor_html,
    timeline_from_record,
    timeline_from_suite,
    write_monitor,
)
from faultline.runner import run_suite


def test_timeline_from_record():
    rows = [
        {
            "method": "tools/call",
            "fault_kind": "drop",
            "upstream_forwarded": True,
            "response_emitted": False,
            "note": "dropped",
        },
        {
            "method": "(response)",
            "fault_kind": "none",
            "upstream_forwarded": True,
            "response_emitted": True,
        },
    ]
    tl = timeline_from_record(rows, final_verdict="FAIL_CLOSED", experiment_id="e1")
    assert tl["schema"] == "faultline.monitor.v1"
    assert tl["ready"] is False
    assert any(e["kind"] == "inject" for e in tl["events"])
    assert tl["events"][-1]["kind"] == "verdict"
    assert tl["events"][-1]["verdict"] == "FAIL_CLOSED"


def test_timeline_from_suite_and_html():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=True,
        seed="mon-026",
    )
    tl = timeline_from_suite(suite)
    assert any(e["kind"] == "phase" for e in tl["events"])
    assert any(e["kind"] == "verdict" for e in tl["events"])
    doc = export_monitor_html(tl, lang="en")
    assert "Honesty Monitor" in doc
    assert "never pass" in doc.lower()
    assert "timeline-data" in doc
    assert "btnPlay" in doc
    assert "remediation" in doc.lower() or "What to check" in doc or "checks" in doc


def test_write_monitor_cli():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["disk_full"],
        include_baseline=False,
        seed="mon-cli",
    )
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        suite_path = root / "suite.json"
        suite_path.write_text(json.dumps(suite), encoding="utf-8")
        record_path = root / "rec.jsonl"
        record_path.write_text(
            json.dumps(
                {
                    "method": "tools/call",
                    "fault_kind": "error",
                    "upstream_forwarded": True,
                    "response_emitted": True,
                    "note": "injected",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        out = root / "monitor"
        result = write_monitor(
            out, suite_path=suite_path, record_path=record_path, lang="ru"
        )
        assert result["ok"] is True
        assert result["event_count"] >= 2
        html = (out / "monitor.html").read_text(encoding="utf-8")
        assert "Монитор честности" in html
        assert (out / "timeline.json").is_file()
        assert main(["monitor", "--suite", str(suite_path), "--out", str(out / "b")]) == EXIT_CLEAN
        assert main(["monitor"]) == EXIT_USAGE


def test_build_monitor_empty():
    m = build_monitor()
    assert m.get("ok") is False
    assert m.get("events") == []


def test_audit_covers_monitor():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "honesty_monitor" in ids
    assert r["covered"] == r["total"]
