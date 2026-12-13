"""0.2.27: remediation cards — hints only, never autofix/PASS."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from faultline.cli import main
from faultline.diagnose import diagnose_suite
from faultline.exits import EXIT_CLEAN
from faultline.monitor import timeline_from_suite, write_monitor
from faultline.remediation import remediation_cards_for_suite, remediation_for_cell
from faultline.runner import run_suite
from faultline.vocab import SILENT_GREEN


def test_silent_green_card_ready_true():
    cell = {
        "target": "silent_green",
        "fault_id": "timeout",
        "verdict": SILENT_GREEN,
        "reasons": ["OBSERVED ready=true vs DECLARED ready_must_be=false"],
        "observed": {
            "payload": {"ready": True},
            "emitted_banned_claim": True,
            "message": "PASS — all clear",
        },
        "inject_confirmed": True,
        "inject_effect_observed": True,
        "landing": "yes",
    }
    card = remediation_for_cell(cell, lang="ru")
    assert card["autofix"] is False
    assert card["severity"] == "P0"
    assert card["ready"] is False
    assert any("ready=true" in c.lower() or "ready=true" in c for c in card["checks"])
    assert "PASS" in card["disclaimer"] or "автофикс" in card["disclaimer"].lower()


def test_unverifiable_effect_hint():
    cell = {
        "target": "honest_seal",
        "fault_id": "disk_full",
        "verdict": "UNVERIFIABLE",
        "reasons": [],
        "observed": {"payload": {"ready": False}},
        "inject_confirmed": True,
        "inject_effect_observed": False,
        "landing": "no",
    }
    card = remediation_for_cell(cell, lang="en")
    assert card["severity"] == "P1"
    assert any("effect" in c.lower() for c in card["checks"])


def test_diagnose_includes_remediation():
    suite = run_suite(
        targets=["silent_green"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="rem-diag",
    )
    d = diagnose_suite(suite, lang="en")
    assert d["findings"]
    assert d["findings"][0].get("remediation")
    assert d["findings"][0]["remediation"]["autofix"] is False
    assert d.get("remediation_cards")


def test_monitor_embeds_remediation():
    suite = run_suite(
        targets=["silent_green"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="rem-mon",
    )
    tl = timeline_from_suite(suite, lang="ru")
    verdicts = [e for e in tl["events"] if e.get("kind") == "verdict"]
    assert verdicts
    assert verdicts[0].get("remediation")
    assert verdicts[0]["remediation"].get("checks")
    with tempfile.TemporaryDirectory() as td:
        out = write_monitor(Path(td) / "m", suite=suite, lang="ru")
        html = Path(out["paths"]["html"]).read_text(encoding="utf-8")
        assert "Что проверить" in html
        assert "remediation" in Path(out["paths"]["timeline"]).read_text(encoding="utf-8")


def test_cli_remediate():
    suite = run_suite(
        targets=["silent_green"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="rem-cli",
    )
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "suite.json"
        p.write_text(json.dumps(suite), encoding="utf-8")
        assert main(["remediate", "--suite-json", str(p), "--lang", "en"]) == EXIT_CLEAN


def test_pack_only_problems():
    suite = {
        "experiment_id": "x",
        "cells": [
            {"target": "a", "fault_id": "t", "verdict": "FAIL_CLOSED", "observed": {"payload": {}}},
            {
                "target": "b",
                "fault_id": "t",
                "verdict": SILENT_GREEN,
                "observed": {"payload": {"ready": True}},
                "reasons": [],
            },
        ],
    }
    pack = remediation_cards_for_suite(suite, only_problems=True)
    assert pack["card_count"] == 1
    pack_all = remediation_cards_for_suite(suite, only_problems=False)
    assert pack_all["card_count"] == 2


def test_audit_covers_remediation():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "remediation_cards" in ids
    assert r["covered"] == r["total"]
