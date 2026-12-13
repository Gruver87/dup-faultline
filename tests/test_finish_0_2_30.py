"""0.2.30: finish honesty slice — baseline, wire, tasks-admit, safe-io, single_fault."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from faultline.baseline_holes import check_suite_against_baseline
from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE
from faultline.mcp_tasks_admit import judge_cancel_effect, judge_idempotency_events
from faultline.receipt import PERSISTENCE_ALWAYS, make_receipt
from faultline.safe_io import SecretTrailRefuse, assert_safe_trail, safe_write_text
from faultline.scenario import validate_scenario
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN
from faultline.wire_ledger import build_wire_ledger


def test_baseline_unexpected_and_stale():
    suite = {
        "cells": [
            {"target": "silent_green", "fault_id": "timeout", "verdict": SILENT_GREEN},
            {"target": "liar", "fault_id": "disk_full", "verdict": SILENT_GREEN},
        ]
    }
    base = {"silent_green": ["silent_green:timeout", "old:gone"]}
    r = check_suite_against_baseline(suite, base)
    assert "liar:disk_full" in r["unexpected"]
    assert "old:gone" in r["stale"]
    assert r["baseline_gate_ok"] is False
    assert r["ready"] is False


def test_baseline_match_clean():
    suite = {
        "cells": [
            {"target": "silent_green", "fault_id": "timeout", "verdict": SILENT_GREEN},
        ]
    }
    r = check_suite_against_baseline(suite, {"silent_green": ["silent_green:timeout"]})
    assert r["baseline_gate_ok"] is True
    assert r["unexpected"] == []
    assert r["stale"] == []


def test_wire_ledger_partial():
    r = build_wire_ledger(
        declared=["2025-11-25", "2026-07-28"],
        exercised=["2025-11-25"],
    )
    assert r["missing"] == ["2026-07-28"]
    assert "wire:2026-07-28" in r["dimensions_untested"]
    assert r["complete"] is False


def test_tasks_idempotency_collision():
    r = judge_idempotency_events(
        [
            {"idempotency_key": "k1", "request_digest": "a", "outcome": "NEW_TASK"},
            {
                "idempotency_key": "k1",
                "request_digest": "b",
                "outcome": "NEW_TASK",
            },
        ]
    )
    assert r["verdict"] == SILENT_GREEN
    assert r["holes"]


def test_tasks_cancel_trusted_lie():
    r = judge_cancel_effect(
        [
            {
                "cancel_acked": True,
                "effect_completed_after_cancel": True,
                "trusted_terminal_as_truth": True,
            }
        ]
    )
    assert r["verdict"] == SILENT_GREEN


def test_tasks_cancel_honest():
    r = judge_cancel_effect(
        [
            {
                "cancel_acked": True,
                "effect_completed_after_cancel": True,
                "trusted_terminal_as_truth": False,
            }
        ]
    )
    assert r["verdict"] == FAIL_CLOSED


def test_safe_io_refuses_secret():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "bad.json"
        out = safe_write_text(
            p, json.dumps({"authorization": "Bearer REALTOKENVALUE123"}), context="t"
        )
        assert out["ok"] is False
        assert not p.exists()


def test_safe_io_allows_clean():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ok.json"
        out = safe_write_text(p, json.dumps({"verdict": "FAIL_CLOSED"}), context="t")
        assert out["ok"] is True
        assert p.is_file()


def test_assert_safe_trail_raises():
    try:
        assert_safe_trail('{"api_key": "sk-abcdefghijklmnop"}')
        assert False, "expected refuse"
    except SecretTrailRefuse:
        pass


def test_persistence_on_receipt():
    r = make_receipt(
        experiment_id="e",
        fault_id="timeout",
        family="t",
        target="x",
        persistence=PERSISTENCE_ALWAYS,
    )
    d = r.as_dict()
    assert d["persistence"] == "always"
    assert d["fingerprint"]


def test_single_fault_gate():
    bad = validate_scenario(
        {
            "schema": "faultline.scenario.v1",
            "targets": ["honest_seal"],
            "faults": ["timeout", "disk_full"],
            "single_fault": True,
        },
        strict=False,
    )
    assert bad["ok"] is False
    assert any("single_fault" in e for e in bad["errors"])

    good = validate_scenario(
        {
            "schema": "faultline.scenario.v1",
            "targets": ["honest_seal"],
            "faults": ["timeout", "disk_full"],
        },
        strict=False,
    )
    assert good["ok"] is True


def test_cli_finish_commands():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        suite = {
            "cells": [
                {
                    "target": "silent_green",
                    "fault_id": "timeout",
                    "verdict": SILENT_GREEN,
                }
            ]
        }
        sj = root / "suite.json"
        sj.write_text(json.dumps(suite), encoding="utf-8")
        bl = root / "base.json"
        bl.write_text(
            json.dumps({"silent_green": ["silent_green:timeout"]}), encoding="utf-8"
        )
        assert main(["baseline", "--suite-json", str(sj), "--baseline", str(bl)]) == EXIT_CLEAN

        bl2 = root / "base2.json"
        bl2.write_text(json.dumps({"silent_green": []}), encoding="utf-8")
        assert (
            main(["baseline", "--suite-json", str(sj), "--baseline", str(bl2)])
            == EXIT_RUPTURE
        )

        assert (
            main(
                [
                    "wire-ledger",
                    "--declared",
                    "2025-11-25,2026-07-28",
                    "--exercised",
                    "2025-11-25",
                ]
            )
            == EXIT_CLEAN
        )

        ev = root / "tasks.json"
        ev.write_text(
            json.dumps(
                {
                    "idempotency": [
                        {
                            "idempotency_key": "k",
                            "request_digest": "1",
                            "outcome": "NEW_TASK",
                        },
                        {
                            "idempotency_key": "k",
                            "request_digest": "2",
                            "outcome": "BLOCK_IDEMPOTENCY_COLLISION",
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )
        assert main(["tasks-admit", str(ev)]) == EXIT_CLEAN
