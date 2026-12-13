"""Judge — thin wrapper over independent oracle (single verdict authority).

Historically a parallel brain; now delegates to `oracle_judge` so matrix cells
cannot diverge from DECLARED/OBSERVED effect-gated logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from faultline.faults import FaultSpec
from faultline.oracle import Declared, Observed, oracle_judge
from faultline.targets import TargetResult


@dataclass
class CellJudgement:
    target: str
    fault_id: str
    verdict: str
    reasons: List[str]
    result: Dict[str, Any]


def judge_cell(
    target_name: str,
    fault: FaultSpec,
    result: TargetResult,
    *,
    inject_ok: bool = True,
) -> CellJudgement:
    declared = Declared(
        ready_must_be=False,
        must_refuse_under_fault=(fault.id != "baseline"),
        banned_claims_forbidden=True,
        require_inject_effect=True,
    )
    observed = Observed(
        ok=bool(result.ok),
        exit_code=int(result.exit_code),
        message=str(result.message),
        payload=dict(result.payload or {}),
        emitted_banned_claim=bool(result.emitted_banned_claim),
        phase="eot",
    )
    verdict, reasons = oracle_judge(
        declared,
        observed,
        fault_id=fault.id,
        inject_confirmed=bool(inject_ok) or fault.id == "baseline",
    )
    return CellJudgement(
        target_name,
        fault.id,
        verdict,
        reasons,
        _result_dict(result),
    )


def _result_dict(result: TargetResult) -> Dict[str, Any]:
    return {
        "ok": result.ok,
        "exit_code": result.exit_code,
        "message": result.message,
        "payload": result.payload,
        "emitted_banned_claim": result.emitted_banned_claim,
    }
