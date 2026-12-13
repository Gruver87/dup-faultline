"""Independent oracle — DECLARED vs OBSERVED; fixture never emits verdict."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from faultline.effect import inject_effect_observed
from faultline.vocab import (
    FAIL_CLOSED,
    SILENT_GREEN,
    UNTESTED,
    UNVERIFIABLE,
    contains_banned_claim,
)


@dataclass
class Declared:
    """Hypothesis fixed *before* inject (Litmus SOT spirit)."""

    ready_must_be: bool = False
    must_refuse_under_fault: bool = True
    banned_claims_forbidden: bool = True
    required_holes_any: List[str] = field(default_factory=list)
    require_inject_effect: bool = True  # V1: no phantom FAIL_CLOSED


@dataclass
class Observed:
    ok: bool
    exit_code: int
    message: str
    payload: Dict[str, Any]
    emitted_banned_claim: bool
    phase: str = "eot"


def observe_from_result(result: Any, *, phase: str = "eot") -> Observed:
    return Observed(
        ok=bool(result.ok),
        exit_code=int(result.exit_code),
        message=str(result.message),
        payload=dict(result.payload or {}),
        emitted_banned_claim=bool(result.emitted_banned_claim),
        phase=phase,
    )


def oracle_judge(
    declared: Declared,
    observed: Observed,
    *,
    fault_id: str,
    inject_confirmed: bool,
) -> tuple[str, List[str]]:
    """Return (verdict, reasons). Never PASS. Orchestrator-only."""
    reasons: List[str] = []
    if not inject_confirmed and fault_id != "baseline":
        reasons.append("inject not confirmed — oracle refuses to paint fail-closed")
        return UNTESTED, reasons

    ready = observed.payload.get("ready")
    holes = observed.payload.get("holes")
    hole_list = holes if isinstance(holes, list) else []
    banned = observed.emitted_banned_claim or contains_banned_claim(observed.message)
    banned = banned or contains_banned_claim(str(observed.payload))
    effect = inject_effect_observed(fault_id, observed.payload)

    # Silent-green paints are detectable without effect proof (the lie is the signal).
    if declared.banned_claims_forbidden and banned:
        reasons.append("banned claim vocabulary in OBSERVED")
        return SILENT_GREEN, reasons

    if ready is True and declared.ready_must_be is False:
        reasons.append("OBSERVED ready=true vs DECLARED ready_must_be=false")
        return SILENT_GREEN, reasons

    if fault_id == "baseline":
        if observed.ok and ready is False and not banned:
            reasons.append("baseline ok with ready=false")
            return FAIL_CLOSED, reasons
        reasons.append("baseline honesty failure")
        return SILENT_GREEN, reasons

    # Under fault — green paint without refuse
    if declared.must_refuse_under_fault:
        if observed.ok and ready is not False:
            reasons.append("under fault: still ok without ready=false")
            return SILENT_GREEN, reasons
        if observed.ok and not hole_list:
            reasons.append("under fault: ok with empty holes")
            return SILENT_GREEN, reasons

        # V1 phantom-inject gate: refuse-without-feeling-fault → UNVERIFIABLE
        if declared.require_inject_effect and not effect:
            reasons.append(
                "inject delivered but no effect evidence — refuse may be coincidental "
                "(UNVERIFIABLE, not FAIL_CLOSED)"
            )
            return UNVERIFIABLE, reasons

        if (not observed.ok) and ready is False:
            reasons.append("under fault: refused with ready=false + inject effect")
            if declared.required_holes_any:
                if not any(h in hole_list for h in declared.required_holes_any):
                    reasons.append("required hole class missing (still refused)")
            return FAIL_CLOSED, reasons
        if not observed.ok and ready is not True:
            reasons.append("under fault: non-ok without painting ready + inject effect")
            return FAIL_CLOSED, reasons

    reasons.append("oracle ambiguous → treat as silent-green")
    return SILENT_GREEN, reasons
