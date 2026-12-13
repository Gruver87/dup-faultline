"""0.2.16: in_doubt, fail_after, shrink, corrupt-checkpoint, YAML plan."""

from __future__ import annotations

import json
from pathlib import Path

from faultline.checkpoint import corrupt_checkpoint
from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_CANNOT_PROCEED
from faultline.fault_plan import load_fault_plan
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.shrink import shrink_plan_file
from faultline.vocab import FAIL_CLOSED


def test_in_doubt_drops_after_upstream():
    shim = McpStdioShim(fault=McpShimFault(kind="in_doubt", match_method="tools/call"))
    assert (
        shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
        is not None
    )
    assert (
        shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None
    )
    assert shim.observations[-1].fault_kind == "in_doubt"
    assert "IN_DOUBT" in shim.observations[-1].note


def test_fail_after_liar_error():
    shim = McpStdioShim(fault=McpShimFault(kind="fail_after", match_method="tools/call"))
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    body = json.loads(out or "{}")
    assert "error" in body
    assert body["error"]["data"]["upstream_executed"] is True


def test_shrink_keeps_lost_write(tmp_path: Path):
    result = shrink_plan_file(
        Path("examples/plan.noisy_for_shrink.toml"),
        reproducer=tmp_path / "repro.toml",
        strategy="greedy",
    )
    assert result["ok"] is True
    assert result["shrunk"] is True
    assert "lost-write" in result["kept"]
    assert result["minimal_rules"] == 1
    assert (tmp_path / "repro.toml").is_file()
    repro = load_fault_plan(tmp_path / "repro.toml")
    assert len(repro.rules) == 1
    assert repro.rules[0].inject == "in_doubt"
    assert main(["shrink", "--plan", "examples/plan.noisy_for_shrink.toml"]) == EXIT_CLEAN


def test_corrupt_checkpoint(tmp_path: Path):
    p = tmp_path / "ckpt.bin"
    p.write_bytes(b"ABCDEFGH")
    result = corrupt_checkpoint(p, offset=2, nbytes=2)
    assert result["ok"] is True
    assert result["verdict"] == FAIL_CLOSED
    assert p.read_bytes() != b"ABCDEFGH"
    assert main(["corrupt-checkpoint", str(p), "--offset", "0"]) == EXIT_CLEAN
    missing = main(["corrupt-checkpoint", str(tmp_path / "nope.bin")])
    assert missing == EXIT_CANNOT_PROCEED


def test_yaml_plan_aliases(tmp_path: Path):
    yml = tmp_path / "plan.yaml"
    yml.write_text(
        """
seed: 7
rules:
  - name: lost
    match: {tool: create_resource, occurrence: 1}
    inject: {type: drop_response, phase: after_upstream}
""",
        encoding="utf-8",
    )
    try:
        plan = load_fault_plan(yml)
    except ValueError as exc:
        if "pyyaml" in str(exc).lower():
            return  # optional dep
        raise
    assert plan.rules[0].inject == "drop"
    assert plan.rules[0].tool == "create_resource"


def test_cli_in_doubt_fail_after():
    assert main(["mcp-proxy-demo", "--fault", "in_doubt"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "fail_after"]) == EXIT_CLEAN


def test_audit_covers_016():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in ("in_doubt", "fail_after", "plan_shrink", "corrupt_checkpoint"):
        assert need in ids
    assert r["covered"] == r["total"]
