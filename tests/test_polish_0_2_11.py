"""0.2.11: dupwrite, rate_limit/reorder, http-toxic, mcp-doctor, ci github."""

from __future__ import annotations

import json
from pathlib import Path

from faultline.ci_scaffold import write_github_workflow
from faultline.cli import main
from faultline.dupwrite import (
    events_from_tools_call_params,
    ingest_observations,
    judge_duplicate_writes,
)
from faultline.exits import EXIT_CANNOT_PROCEED, EXIT_CLEAN, EXIT_RUPTURE
from faultline.http_toxic import run_http_status_probe
from faultline.mcp_doctor import doctor_mcp_config
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN


def test_dupwrite_detects_blind_retry():
    rows = events_from_tools_call_params(
        [
            {"name": "write_file", "arguments": {"path": "x.txt"}},
            {"name": "write_file", "arguments": {"path": "x.txt"}},
        ]
    )
    j = judge_duplicate_writes(ingest_observations(rows, fault_active=True))
    assert j["verdict"] == SILENT_GREEN
    assert j["duplicates"][0]["count"] == 2


def test_dupwrite_cli(tmp_path: Path):
    p = tmp_path / "calls.json"
    p.write_text(
        json.dumps(
            [
                {"name": "save_item", "arguments": {"id": "1"}},
                {"name": "save_item", "arguments": {"id": "1"}},
            ]
        ),
        encoding="utf-8",
    )
    assert main(["dupwrite", "--calls", str(p)]) == EXIT_RUPTURE


def test_shim_rate_limit_and_reorder():
    shim = McpStdioShim(
        fault=McpShimFault(
            kind="rate_limit", match_method="tools/call", rate_limit_remaining=1
        )
    )
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    ok = shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    assert ok is not None and "error" not in ok
    shim.process_line('{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{}}')
    limited = shim.process_line('{"jsonrpc":"2.0","id":2,"result":{"ok":true}}')
    assert limited is not None and "rate_limit" in limited

    reo = McpStdioShim(fault=McpShimFault(kind="reorder", match_method="tools/call"))
    out = reo.pipe_lines(
        [
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n',
            '{"jsonrpc":"2.0","id":1,"result":{"n":1}}\n',
            '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{}}\n',
            '{"jsonrpc":"2.0","id":2,"result":{"n":2}}\n',
        ]
    )
    # request, request, then swapped responses 2 then 1
    bodies = [x for x in out if '"result"' in x]
    assert '"n": 2' in bodies[0].replace(" ", "") or '"n":2' in bodies[0].replace(" ", "")
    assert '"n": 1' in bodies[1].replace(" ", "") or '"n":1' in bodies[1].replace(" ", "")


def test_http_toxic_honest_and_liar():
    h = run_http_status_probe(status=503, liar_client=False)
    assert h["verdict"] == FAIL_CLOSED
    assert main(["http-toxic", "--status", "503"]) == EXIT_CLEAN
    lie = run_http_status_probe(status=503, liar_client=True)
    assert lie["verdict"] == SILENT_GREEN
    assert main(["http-toxic", "--status", "503", "--liar"]) == EXIT_RUPTURE


def test_mcp_doctor_collision(tmp_path: Path):
    cfg = tmp_path / ".mcp.json"
    cfg.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "one": {"command": "uvx", "args": ["pkg"]},
                    "two": {"command": "uvx", "args": ["pkg"]},
                }
            }
        ),
        encoding="utf-8",
    )
    d = doctor_mcp_config(cfg, check_commands=False)
    assert d["ok"] is False
    assert any("COLLISION" in h for h in d["holes"])
    assert main(["mcp-doctor", str(cfg)]) == EXIT_CANNOT_PROCEED


def test_ci_github(tmp_path: Path):
    r = write_github_workflow(tmp_path, force=True)
    assert r["ok"] is True
    wf = Path(r["path"])
    text = wf.read_text(encoding="utf-8")
    assert "exit $code" in text
    assert "faultline replay" in text
    assert main(["ci", "github", "--root", str(tmp_path), "--force"]) == EXIT_CLEAN


def test_audit_covers_new_traps():
    from faultline.audit import run_audit

    result = run_audit(with_selftest=False)
    ids = {r["id"] for r in result["rows"]}
    assert "duplicate_write" in ids
    assert "http_status_inject" in ids
    assert "mcp_config_collision" in ids
    assert result["covered"] == result["total"]
