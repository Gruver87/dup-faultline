"""0.2.15: redact, SSE http-mcp, graceful kill."""

from __future__ import annotations

import json
from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CLEAN
from faultline.http_mcp import run_http_mcp_demo
from faultline.redact import redact_dict, redact_jsonl_file, redact_text
from faultline.vocab import FAIL_CLOSED


def test_redact_keys_and_bearer():
    row = {
        "authorization": "Bearer supersecretTOKEN",
        "note": "Bearer sk-abcdefghijklmnopqrstuvwxyz ok",
        "api_key": "live-key",
        "method": "tools/call",
    }
    safe = redact_dict(row)
    assert safe["authorization"] == "***REDACTED***"
    assert safe["api_key"] == "***REDACTED***"
    assert "supersecret" not in safe["note"]
    assert "sk-" not in safe["note"] or "***REDACTED***" in safe["note"]
    assert redact_text("Authorization: Bearer abc.def") != "Authorization: Bearer abc.def"


def test_redact_cli(tmp_path: Path):
    src = tmp_path / "r.jsonl"
    src.write_text(
        json.dumps({"token": "sekrit", "fault_kind": "drop"}) + "\n", encoding="utf-8"
    )
    out = tmp_path / "out.jsonl"
    result = redact_jsonl_file(src, out)
    assert result["ok"] is True
    body = out.read_text(encoding="utf-8")
    assert "sekrit" not in body
    assert "***REDACTED***" in body
    assert main(["redact", str(src), "--out", str(tmp_path / "cli.jsonl")]) == EXIT_CLEAN


def test_http_mcp_sse_drop():
    result = run_http_mcp_demo(fault_kind="drop", sse=True)
    assert result["sse"] is True
    assert result["verdict"] == FAIL_CLOSED
    assert result["client_saw_ok"] is False


def test_http_mcp_sse_ok_none():
    result = run_http_mcp_demo(fault_kind="none", sse=True)
    assert result["sse"] is True
    assert "event-stream" in (result.get("content_type") or "")
    assert result["client_saw_ok"] is True
    assert result["verdict"] == FAIL_CLOSED


def test_cli_http_mcp_sse():
    assert main(["http-mcp", "--fault", "drop", "--sse"]) == EXIT_CLEAN


def test_audit_covers_015():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    assert "record_redaction" in ids
    assert "sse_event_fault" in ids
    assert "graceful_process_exit" in ids
    assert r["covered"] == r["total"]
