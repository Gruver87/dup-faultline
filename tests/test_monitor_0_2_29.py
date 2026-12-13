"""0.2.29: Incident-rail Honesty Monitor redesign."""

from __future__ import annotations

from faultline.monitor import _monitor_counts, export_monitor_html, timeline_from_suite
from faultline.runner import run_suite


def test_monitor_counts_never_percent():
    events = [
        {"kind": "inject", "verdict": ""},
        {"kind": "verdict", "verdict": "SILENT_GREEN"},
        {"kind": "verdict", "verdict": "FAIL_CLOSED"},
        {"kind": "verdict", "verdict": "UNVERIFIABLE"},
        {"kind": "inject", "verdict": ""},
    ]
    c = _monitor_counts(events)
    assert c["silent_green"] == 1
    assert c["fail_closed"] == 1
    assert c["fog"] == 1
    assert c["injects"] == 2
    assert "%" not in str(c)


def test_incident_rail_html_face():
    suite = run_suite(
        targets=["silent_green", "honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="mon-029",
    )
    tl = timeline_from_suite(suite, lang="en")
    doc = export_monitor_html(tl, lang="en")
    assert "incident-rail" in doc.lower() or 'id="rail"' in doc
    assert "tiles" in doc
    assert "SILENT_GREEN" in doc
    assert "FAIL_CLOSED" in doc
    assert "never PASS" in doc or "never pass" in doc.lower()
    assert "cdn" not in doc.lower() or "no CDN" in doc or "no cdn" in doc.lower()
    assert "ready=false" in doc
    assert "buildRail" in doc
    assert "resilience" not in doc.lower()
    assert "never PASS/%" in doc or "Never PASS/%" in doc
    assert 'html[data-theme="light"]' in doc
    assert 'get("theme")' in doc
