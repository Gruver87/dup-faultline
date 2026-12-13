"""Agent-task hole ledger (mcpfault spirit) — never %, never PASS.

Classifies task outcomes into hole tags: FAILED_SILENT, RECOVERED, LOUD_FAIL,
CLEAN. Export is a hole ledger only.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNVERIFIABLE


def classify_task(
    *,
    fault_touched: bool,
    final_answer_ok: bool,
    ground_truth_ok: bool,
    agent_crashed: bool = False,
) -> str:
    """Return one outcome class (not a score)."""
    if agent_crashed and not final_answer_ok:
        return "LOUD_FAIL"
    if fault_touched and final_answer_ok and ground_truth_ok:
        return "RECOVERED"
    if fault_touched and final_answer_ok and not ground_truth_ok:
        return "FAILED_SILENT"
    if fault_touched and not final_answer_ok:
        return "LOUD_FAIL"
    if not fault_touched and final_answer_ok and ground_truth_ok:
        return "CLEAN"
    if not final_answer_ok:
        return "LOUD_FAIL"
    return "FAILED_SILENT"


def outcome_to_holes(outcome: str) -> List[str]:
    if outcome == "FAILED_SILENT":
        return ["TASK_FAILED_SILENT"]
    if outcome == "LOUD_FAIL":
        return ["TASK_LOUD_FAIL"]
    if outcome == "RECOVERED":
        return ["TASK_RECOVERED"]  # hole of interest, not a % win
    return []


def build_task_hole_ledger(
    tasks: List[Dict[str, Any]],
    *,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Aggregate task outcomes into holes — never emit success rates."""
    rows: List[Dict[str, Any]] = []
    holes: List[str] = []
    counts = {
        "FAILED_SILENT": 0,
        "RECOVERED": 0,
        "LOUD_FAIL": 0,
        "CLEAN": 0,
    }
    for i, t in enumerate(tasks):
        outcome = classify_task(
            fault_touched=bool(t.get("fault_touched")),
            final_answer_ok=bool(t.get("final_answer_ok")),
            ground_truth_ok=bool(t.get("ground_truth_ok")),
            agent_crashed=bool(t.get("agent_crashed")),
        )
        counts[outcome] = counts.get(outcome, 0) + 1
        th = outcome_to_holes(outcome)
        holes.extend(f"{h}:task{i}" for h in th)
        rows.append(
            {
                "i": i,
                "id": t.get("id") or f"task-{i}",
                "outcome": outcome,
                "holes": th,
            }
        )
    exp = experiment_id or new_experiment_id()
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="task_holes",
        family="agent_task",
        target="task_hole_ledger",
        params={"tasks": len(tasks)},
        evidence={"counts": counts, "holes": holes[:64]},
    )
    verdict = FAIL_CLOSED
    if counts.get("FAILED_SILENT", 0) > 0:
        verdict = FAIL_CLOSED  # silent fails are the diligence signal
    if not tasks:
        verdict = UNVERIFIABLE
        holes.append("NO_TASKS")
    return {
        "schema": "faultline.task_holes.v1",
        "experiment_id": exp,
        "ready": READY_ALWAYS_FALSE,
        "verdict": verdict,
        "counts": counts,  # absolute counts only — never rates/%
        "holes": holes,
        "rows": rows,
        "inject_receipt": receipt.as_dict(),
        "note": "Hole ledger of agent-task outcomes — not PASS, not % recovery rate.",
    }
