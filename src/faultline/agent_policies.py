"""Scripted agent policies × MCP shim faults — hole matrix, no LLM, no %.

Policies:
- naive: one tools/call; accept whatever comes back
- retry: up to N attempts on drop/timeout/error; may create FAILED_SILENT
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.receipt import make_receipt
from faultline.task_holes import build_task_hole_ledger, classify_task
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE


POLICIES = frozenset({"naive", "retry"})
DEFAULT_FAULTS = ("drop", "error", "timeout", "stale_response", "none")


def _one_call(
    shim: McpStdioShim,
    rid: int,
) -> Optional[str]:
    shim.process_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": rid,
                "method": "tools/call",
                "params": {"name": "demo", "arguments": {}},
            }
        )
    )
    return shim.process_line(
        json.dumps({"jsonrpc": "2.0", "id": rid, "result": {"ok": True, "value": 1}})
    )


def _parse_ok(out: Optional[str]) -> bool:
    if out is None:
        return False
    if out.startswith("__FAULTLINE_"):
        # AFTER_NOTIFY still has result on last line
        out = out.split("\n")[-1]
    try:
        msg = json.loads(out)
    except json.JSONDecodeError:
        return False
    if "error" in msg and "result" not in msg:
        return False
    result = msg.get("result")
    if result is None:
        return False
    if isinstance(result, dict) and result.get("__faultline_stale_response"):
        # stale may look ok but ground truth disagrees
        return True
    return True


def run_policy_against_fault(
    policy: str,
    fault_kind: str,
    *,
    retry_budget: int = 3,
    hang_ms: int = 5,
) -> Dict[str, Any]:
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}; known={sorted(POLICIES)}")
    fault = McpShimFault(
        kind=fault_kind,
        match_method="tools/call",
        delay_ms=hang_ms if fault_kind in ("timeout", "hang", "orphan_late") else 0,
        hang_ms=hang_ms if fault_kind == "hang" else 0,
        episode=2 if fault_kind == "stale_response" else 1,
    )
    shim = McpStdioShim(fault=fault, fail_closed=True)
    attempts = 0
    final_out: Optional[str] = None
    budget = 1 if policy == "naive" else max(1, int(retry_budget))
    for attempt in range(budget):
        attempts += 1
        # re-arm applied for each attempt when previous consumed
        if attempt > 0 and fault_kind not in ("none",):
            if shim.fault.applied <= 0:
                shim.fault.applied = max(1, int(shim.fault.episode or 1))
        final_out = _one_call(shim, rid=attempt + 1)
        if _parse_ok(final_out):
            break
        if policy == "naive":
            break

    fault_touched = fault_kind != "none" and any(
        o.fault_kind == fault_kind for o in shim.observations
    )
    answer_ok = _parse_ok(final_out)
    # Ground truth: under drop/timeout/in_doubt response withheld → truth not ok for client
    if fault_kind in ("drop", "timeout", "in_doubt", "disconnect", "ping_drop"):
        ground_ok = False
    elif fault_kind == "stale_response":
        ground_ok = False  # stale ≠ current truth
    elif fault_kind == "none":
        ground_ok = True
    else:
        # error/corrupt etc. — upstream may have run; treat answer_ok vs corrupt markers
        ground_ok = answer_ok and final_out is not None and "__faultline_" not in (
            final_out or ""
        )

    outcome = classify_task(
        fault_touched=fault_touched or fault_kind != "none",
        final_answer_ok=answer_ok,
        ground_truth_ok=ground_ok,
        agent_crashed=False,
    )
    return {
        "policy": policy,
        "fault": fault_kind,
        "attempts": attempts,
        "outcome": outcome,
        "fault_touched": fault_touched or fault_kind != "none",
        "final_answer_ok": answer_ok,
        "ground_truth_ok": ground_ok,
        "client_stdout": (final_out or "")[:200],
    }


def run_policy_lab(
    *,
    policies: Optional[List[str]] = None,
    faults: Optional[List[str]] = None,
    retry_budget: int = 3,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    pols = list(policies) if policies else ["naive", "retry"]
    flts = list(faults) if faults else list(DEFAULT_FAULTS)
    tasks: List[Dict[str, Any]] = []
    matrix: List[Dict[str, Any]] = []
    for pol in pols:
        for flt in flts:
            row = run_policy_against_fault(
                pol, flt, retry_budget=retry_budget
            )
            matrix.append(row)
            tasks.append(
                {
                    "id": f"{pol}×{flt}",
                    "fault_touched": row["fault_touched"],
                    "final_answer_ok": row["final_answer_ok"],
                    "ground_truth_ok": row["ground_truth_ok"],
                }
            )
    ledger = build_task_hole_ledger(tasks, experiment_id=experiment_id)
    exp = experiment_id or ledger["experiment_id"]
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="policy_lab",
        family="agent_policy",
        target="policy×fault",
        params={"policies": pols, "faults": flts},
        evidence={"matrix_rows": len(matrix), "holes": ledger.get("holes", [])[:32]},
    )
    return {
        "schema": "faultline.policy_lab.v1",
        "experiment_id": exp,
        "ready": READY_ALWAYS_FALSE,
        "verdict": ledger.get("verdict") or FAIL_CLOSED,
        "matrix": matrix,
        "task_holes": ledger,
        "inject_receipt": receipt.as_dict(),
        "note": "Policy×fault hole matrix — never PASS, never % recovery.",
    }
