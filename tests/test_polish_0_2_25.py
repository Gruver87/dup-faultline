"""0.2.25: invalid_progress, roots, phases, task-holes, policy-lab."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from faultline.agent_policies import run_policy_lab
from faultline.cli import main
from faultline.exits import EXIT_CLEAN
from faultline.experiment_record import apply_phase_gates
from faultline.hypotheses import evaluate_hypotheses
from faultline.mcp_fault_kinds import FAULT_KINDS
from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.runner import run_suite
from faultline.task_holes import build_task_hole_ledger, classify_task
from faultline.vocab import SILENT_GREEN


def test_kinds_registry():
    assert "invalid_progress" in FAULT_KINDS
    assert "roots_inconsistency" in FAULT_KINDS


def test_invalid_progress():
    s = McpStdioShim(
        fault=McpShimFault(kind="invalid_progress", match_method="tools/call")
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    out = s.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    assert out is not None
    assert "__faultline_invalid_progress" in out
    assert "notifications/progress" in out


def test_roots_inconsistency():
    s = McpStdioShim(
        fault=McpShimFault(kind="roots_inconsistency", match_method="roots/list")
    )
    s.process_line('{"jsonrpc":"2.0","id":1,"method":"roots/list","params":{}}')
    listed = s.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"roots":[{"uri":"file:///ok"}]}}'
    )
    assert listed and "file:///faultline/ghost" in listed
    ghost = s.process_line(
        '{"jsonrpc":"2.0","id":2,"method":"roots/read",'
        '"params":{"uri":"file:///faultline/ghost"}}'
    )
    assert ghost is not None and ghost.startswith("__FAULTLINE_TO_CLIENT__")
    assert "__faultline_roots_inconsistency" in ghost


def test_pre_fault_and_recover_gates():
    bad_steady = apply_phase_gates(
        {
            "fault_id": "timeout",
            "verdict": "FAIL_CLOSED",
            "reasons": [],
            "probes": {
                "sot": {"payload": {"ready": True}, "emitted_banned_claim": False},
                "eot": {"payload": {"ready": False}, "emitted_banned_claim": False},
                "settle": {"payload": {"ready": False}, "emitted_banned_claim": False},
            },
        }
    )
    assert bad_steady["pre_fault_ok"] is False
    assert bad_steady["verdict"] == SILENT_GREEN

    bad_recover = apply_phase_gates(
        {
            "fault_id": "timeout",
            "verdict": "FAIL_CLOSED",
            "reasons": [],
            "probes": {
                "sot": {"payload": {"ready": False}, "emitted_banned_claim": False},
                "eot": {"payload": {"ready": False}, "emitted_banned_claim": False},
                "settle": {"payload": {"ready": True}, "emitted_banned_claim": False},
            },
        }
    )
    assert bad_recover["recover_ok"] is False
    assert bad_recover["verdict"] == SILENT_GREEN


def test_suite_has_experiment_record():
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=True,
        seed="phase-025",
    )
    cells = suite["cells"]
    assert cells
    assert all("experiment_record" in c for c in cells)
    assert all(c.get("pre_fault_ok") for c in cells)
    hyp = evaluate_hypotheses(
        suite,
        [
            {"id": "pf", "kind": "pre_fault_steady"},
            {"id": "rc", "kind": "recover_ok"},
        ],
    )
    assert hyp["all_held"] is True


def test_task_holes_and_policy_lab():
    assert (
        classify_task(
            fault_touched=True, final_answer_ok=True, ground_truth_ok=False
        )
        == "FAILED_SILENT"
    )
    ledger = build_task_hole_ledger(
        [
            {
                "fault_touched": True,
                "final_answer_ok": False,
                "ground_truth_ok": False,
            }
        ]
    )
    assert "TASK_LOUD_FAIL:task0" in ledger["holes"]
    lab = run_policy_lab(policies=["naive", "retry"], faults=["drop"])
    assert lab["schema"] == "faultline.policy_lab.v1"
    assert len(lab["matrix"]) == 2


def test_cli_demos_and_labs():
    assert main(["mcp-proxy-demo", "--fault", "invalid_progress"]) == EXIT_CLEAN
    assert main(["mcp-proxy-demo", "--fault", "roots_inconsistency"]) == EXIT_CLEAN
    assert main(["policy-lab", "--policy", "naive", "--fault", "drop"]) == EXIT_CLEAN
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "tasks.json"
        p.write_text(
            json.dumps(
                [
                    {
                        "fault_touched": True,
                        "final_answer_ok": True,
                        "ground_truth_ok": False,
                    }
                ]
            ),
            encoding="utf-8",
        )
        assert main(["task-holes", str(p)]) == EXIT_CLEAN


def test_audit_covers_025():
    from faultline.audit import run_audit

    r = run_audit(with_selftest=False)
    ids = {row["id"] for row in r["rows"]}
    for need in (
        "invalid_progress",
        "roots_inconsistency",
        "experiment_phases",
        "task_hole_ledger",
    ):
        assert need in ids
    assert r["covered"] == r["total"]
    assert r["ok"] is True
