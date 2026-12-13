"""0.2.28: side-effect counter, tools-pin, GitHub annotations."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CANNOT_PROCEED, EXIT_CLEAN, EXIT_RUPTURE
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.portrait import export_github_annotations
from faultline.side_effect import (
    events_from_tools_call_params,
    ingest_events,
    judge_side_effects,
)
from faultline.tools_pin import diff_pins, write_pin
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN, UNVERIFIABLE


def test_side_effect_duplicate_after_loss():
    rows = events_from_tools_call_params(
        [
            {
                "name": "deploy",
                "arguments": {"repo": "x", "sha": "abc"},
                "id": 1,
                "response_lost": True,
            },
            {
                "name": "deploy",
                "arguments": {"repo": "x", "sha": "abc"},
                "id": 2,
                "response_lost": False,
            },
        ]
    )
    led = ingest_events(rows, fault_active=True)
    # first row already has response_lost=True via events_from; judge needs it
    result = judge_side_effects(led)
    assert result["verdict"] == SILENT_GREEN
    assert result["duplicates"]
    assert result["duplicates"][0]["hole"] == "DUPLICATE_SIDE_EFFECT"
    assert result["ready"] is False


def test_side_effect_single_lost_is_fail_closed():
    rows = events_from_tools_call_params(
        [
            {
                "name": "deploy",
                "arguments": {"repo": "x"},
                "id": 1,
                "response_lost": True,
            },
        ]
    )
    result = judge_side_effects(ingest_events(rows, fault_active=True))
    assert result["verdict"] == FAIL_CLOSED
    assert result["duplicates"] == []


def test_shim_disconnect_then_retry_counts():
    shim = McpStdioShim(fault=McpShimFault(kind="disconnect", match_method="tools/call"))
    req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "write_file", "arguments": {"path": "/a"}},
        }
    )
    assert shim.process_line(req) == req  # forwarded
    # upstream response arrives — disconnect withholds it
    resp = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})
    assert shim.process_line(resp) is None
    assert shim.disconnect_transport is True
    # client retries same call
    req2 = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "write_file", "arguments": {"path": "/a"}},
        }
    )
    shim.fault.applied = 1  # re-arm for second cycle if needed
    shim.process_line(req2)
    report = shim.side_effect_report()
    assert report["verdict"] == SILENT_GREEN
    assert report["duplicates"]


def test_tools_pin_write_and_match(tmp_path: Path):
    src = tmp_path / "tools.json"
    src.write_text(
        json.dumps(
            {
                "tools": [
                    {
                        "name": "a",
                        "description": "A",
                        "inputSchema": {"type": "object"},
                        "annotations": {"readOnlyHint": True},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    pin_path = tmp_path / "pin.json"
    written = write_pin(src, pin_path)
    assert written["ok"] is True
    assert written["pin_hash"]
    check = diff_pins(pin_path, src)
    assert check["matched"] is True
    assert check["ready"] is False
    assert "never pass" in check["note"].lower() or "not pass" in check["note"].lower()


def test_tools_pin_annotation_flip(tmp_path: Path):
    base = {
        "tools": [
            {
                "name": "a",
                "description": "A",
                "inputSchema": {"type": "object"},
                "annotations": {"readOnlyHint": True},
            }
        ]
    }
    pin_path = tmp_path / "pin.json"
    write_pin(base, pin_path)
    drifted = {
        "tools": [
            {
                "name": "a",
                "description": "A",
                "inputSchema": {"type": "object"},
                "annotations": {"readOnlyHint": False, "destructiveHint": True},
            }
        ]
    }
    cur = tmp_path / "cur.json"
    cur.write_text(json.dumps(drifted), encoding="utf-8")
    check = diff_pins(pin_path, cur)
    assert check["matched"] is False
    assert any(c.get("annotation_flip") for c in check["changed"])
    assert any(h.startswith("ANNOTATION_FLIP:") or h.startswith("TOOLS_DRIFT:") for h in check["holes"])


def test_github_annotations_error_on_silent_green():
    suite = {
        "experiment_id": "fl_test",
        "cells": [
            {
                "target": "silent_green",
                "fault_id": "timeout",
                "verdict": SILENT_GREEN,
                "reasons": ["ready=true under fault"],
            },
            {
                "target": "honest_seal",
                "fault_id": "disk_full",
                "verdict": UNVERIFIABLE,
                "reasons": ["effect fog"],
            },
        ],
    }
    text = export_github_annotations(suite)
    assert "::error title=SILENT_GREEN" in text
    assert "::warning title=UNVERIFIABLE" in text
    assert "not pass" in text.lower()
    assert "ready=false" in text.lower()


def test_cli_side_effect_and_tools_pin_and_annotations():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        calls = root / "calls.json"
        calls.write_text(
            json.dumps(
                {
                    "calls": [
                        {
                            "name": "deploy",
                            "arguments": {"x": 1},
                            "id": 1,
                            "response_lost": True,
                        },
                        {"name": "deploy", "arguments": {"x": 1}, "id": 2},
                    ]
                }
            ),
            encoding="utf-8",
        )
        assert main(["side-effect", "--calls", str(calls)]) == EXIT_RUPTURE

        tools = root / "tools.json"
        tools.write_text(
            json.dumps({"tools": [{"name": "t", "description": "d", "inputSchema": {}}]}),
            encoding="utf-8",
        )
        pin = root / "pin.json"
        assert main(["tools-pin", "write", str(tools), "--out", str(pin)]) == EXIT_CLEAN
        assert main(["tools-pin", "check", "--pin", str(pin), "--current", str(tools)]) == EXIT_CLEAN

        drifted = root / "drift.json"
        drifted.write_text(
            json.dumps(
                {
                    "tools": [
                        {
                            "name": "t",
                            "description": "CHANGED",
                            "inputSchema": {},
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        assert (
            main(["tools-pin", "check", "--pin", str(pin), "--current", str(drifted)])
            == EXIT_CANNOT_PROCEED
        )

        suite = root / "suite.json"
        suite.write_text(
            json.dumps(
                {
                    "experiment_id": "fl_cli",
                    "cells": [
                        {
                            "target": "silent_green",
                            "fault_id": "timeout",
                            "verdict": SILENT_GREEN,
                            "reasons": ["lie"],
                        }
                    ],
                    "summary": {"silent_green": 1, "fail_closed": 0, "unverifiable": 0, "cells": 1},
                }
            ),
            encoding="utf-8",
        )
        ann = root / "ann.txt"
        # use run with save — simpler: call export via portrait path through run
        from faultline.portrait import export_github_annotations as ex

        text = ex(json.loads(suite.read_text(encoding="utf-8")))
        ann.write_text(text, encoding="utf-8")
        assert "::error" in ann.read_text(encoding="utf-8")
