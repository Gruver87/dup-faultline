"""Experiment record — steady → fault → recover (Toxiproxy CI spirit).

Never PASS. Never %. Recover miss → hole / rupture signal for hypotheses.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


def _phase_payload(probes: Dict[str, Any], name: str) -> Dict[str, Any]:
    raw = probes.get(name) or {}
    if not isinstance(raw, dict):
        return {}
    return dict(raw.get("payload") or {}) if "payload" in raw else dict(raw)


def _phase_ready(probes: Dict[str, Any], name: str) -> Optional[bool]:
    p = _phase_payload(probes, name)
    if "ready" not in p and "error" in (probes.get(name) or {}):
        return None
    if "ready" not in p:
        # observe_from_result stores ready inside payload key on Observed.__dict__
        obs = probes.get(name) or {}
        if isinstance(obs, dict) and "payload" in obs:
            return obs["payload"].get("ready") if isinstance(obs["payload"], dict) else None
        return None
    return p.get("ready")


def build_experiment_record(cell: Dict[str, Any]) -> Dict[str, Any]:
    """Map cell probes to steady/fault/recover samples + holes."""
    probes = cell.get("probes") or {}
    holes: List[str] = []
    steady_ready = _phase_ready(probes, "sot")
    fault_ready = _phase_ready(probes, "eot")
    recover_ready = _phase_ready(probes, "settle")

    pre_fault_ok = True
    if steady_ready is True:
        pre_fault_ok = False
        holes.append("PRE_FAULT_STEADY_READY_TRUE")
    sot = probes.get("sot") or {}
    if isinstance(sot, dict) and sot.get("emitted_banned_claim"):
        pre_fault_ok = False
        holes.append("PRE_FAULT_STEADY_BANNED_CLAIM")

    recover_ok = True
    if cell.get("fault_id") not in (None, "baseline"):
        if recover_ready is True:
            recover_ok = False
            holes.append("RECOVER_READY_TRUE")
        settle = probes.get("settle") or {}
        if isinstance(settle, dict) and settle.get("emitted_banned_claim"):
            recover_ok = False
            holes.append("RECOVER_BANNED_CLAIM")
        if isinstance(settle, dict) and settle.get("error"):
            recover_ok = False
            holes.append("RECOVER_ERROR")

    if not pre_fault_ok and cell.get("verdict") != SILENT_GREEN:
        # caller may upgrade verdict
        pass

    verdict = FAIL_CLOSED
    if holes:
        if any(h.startswith("PRE_FAULT") for h in holes) or any(
            h.startswith("RECOVER") for h in holes
        ):
            # paint rupture signal if steady or recover lied
            if "PRE_FAULT_STEADY_READY_TRUE" in holes or "RECOVER_READY_TRUE" in holes:
                verdict = SILENT_GREEN
            else:
                verdict = UNVERIFIABLE
    elif not probes.get("sot") or not probes.get("settle"):
        verdict = UNVERIFIABLE
        holes.append("PHASE_SAMPLE_MISSING")

    return {
        "schema": "faultline.experiment_record.v1",
        "phases": {
            "steady": {"probe": "sot", "ready": steady_ready},
            "fault": {"probe": "eot", "ready": fault_ready},
            "recover": {"probe": "settle", "ready": recover_ready},
        },
        "pre_fault_ok": pre_fault_ok,
        "recover_ok": recover_ok,
        "holes": holes,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "note": "steady→fault→recover samples — never PASS / never %",
    }


def apply_phase_gates(cell: Dict[str, Any]) -> Dict[str, Any]:
    """Attach experiment_record; upgrade verdict on pre-fault / recover lies."""
    record = build_experiment_record(cell)
    cell = dict(cell)
    cell["experiment_record"] = record
    cell["pre_fault_ok"] = record["pre_fault_ok"]
    cell["recover_ok"] = record["recover_ok"]
    reasons = list(cell.get("reasons") or [])
    if not record["pre_fault_ok"]:
        reasons.append("pre-fault steady painted ready/banned — hard-fail")
        cell["verdict"] = SILENT_GREEN
        cell["reasons"] = reasons
    elif not record["recover_ok"] and cell.get("fault_id") not in (None, "baseline"):
        reasons.append("recover phase painted ready/banned/error after fault")
        # recover lie is honesty rupture
        cell["verdict"] = SILENT_GREEN
        cell["reasons"] = reasons
    return cell
