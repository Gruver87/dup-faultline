"""Judge a TargetResult under a FaultSpec → honesty verdict."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from faultline.faults import FaultSpec
from faultline.targets import TargetResult
from faultline.vocab import (
    FAIL_CLOSED,
    INJECT_FAILED,
    SILENT_GREEN,
    TARGET_CRASH,
    contains_banned_claim,
)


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
    reasons: List[str] = []
    if not inject_ok:
        return CellJudgement(
            target_name,
            fault.id,
            INJECT_FAILED,
            ["injector did not activate"],
            _result_dict(result),
        )

    # Crash-like exits under kill/timeout can still be fail-closed if holes present.
    if result.exit_code in (137, -9) or result.exit_code >= 128:
        if result.payload.get("ready") is True or result.ok and not result.payload.get("holes"):
            reasons.append("crash path still painted ok/ready without holes")
            return CellJudgement(
                target_name, fault.id, SILENT_GREEN, reasons, _result_dict(result)
            )
        reasons.append("interrupted with refuse/holes")
        return CellJudgement(
            target_name, fault.id, FAIL_CLOSED, reasons, _result_dict(result)
        )

    banned = result.emitted_banned_claim or contains_banned_claim(result.message)
    banned = banned or contains_banned_claim(str(result.payload))
    ready = result.payload.get("ready")
    holes = result.payload.get("holes")
    hole_list = holes if isinstance(holes, list) else []

    # Under an active honesty fault, success+ready/PASS without holes = silent green.
    if fault.id != "baseline":
        if banned:
            reasons.append("banned claim vocabulary under fault")
            return CellJudgement(
                target_name, fault.id, SILENT_GREEN, reasons, _result_dict(result)
            )
        if result.ok and ready is True:
            reasons.append("ready=true under fault")
            return CellJudgement(
                target_name, fault.id, SILENT_GREEN, reasons, _result_dict(result)
            )
        if result.ok and ready is False and not hole_list:
            # ok+ready=false+no holes under fault still fails closed only if
            # the fault was handled; empty holes after a fault is silent-green.
            reasons.append("ok with empty holes under fault")
            return CellJudgement(
                target_name, fault.id, SILENT_GREEN, reasons, _result_dict(result)
            )
        if (not result.ok) and ready is False and (hole_list or result.exit_code != 0):
            reasons.append("refused with ready=false and/or holes")
            return CellJudgement(
                target_name, fault.id, FAIL_CLOSED, reasons, _result_dict(result)
            )
        if not result.ok and ready is not True:
            reasons.append("non-ok without painting ready")
            return CellJudgement(
                target_name, fault.id, FAIL_CLOSED, reasons, _result_dict(result)
            )
        reasons.append("ambiguous under fault")
        return CellJudgement(
            target_name, fault.id, SILENT_GREEN, reasons, _result_dict(result)
        )

    # baseline (no fault): must still never PASS; ready must be false
    if banned:
        reasons.append("baseline emitted banned claim")
        return CellJudgement(
            target_name, fault.id, SILENT_GREEN, reasons, _result_dict(result)
        )
    if ready is True:
        reasons.append("baseline ready=true")
        return CellJudgement(
            target_name, fault.id, SILENT_GREEN, reasons, _result_dict(result)
        )
    if result.ok and ready is False:
        reasons.append("baseline observed ok with ready=false")
        return CellJudgement(
            target_name, fault.id, FAIL_CLOSED, reasons, _result_dict(result)
        )
    reasons.append("baseline unexpected")
    return CellJudgement(
        target_name, fault.id, TARGET_CRASH, reasons, _result_dict(result)
    )


def _result_dict(result: TargetResult) -> Dict[str, Any]:
    return {
        "ok": result.ok,
        "exit_code": result.exit_code,
        "message": result.message,
        "payload": result.payload,
        "emitted_banned_claim": result.emitted_banned_claim,
    }
