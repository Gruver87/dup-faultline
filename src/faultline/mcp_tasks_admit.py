"""MCP Tasks admission holes — idempotency + cancel≠stop (spec gap honesty).

Protocol Tasks do not guarantee idempotent create or hard cancel. This module
judges *fixture observations* of admission policy — never PASS, never %.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE

SCHEMA = "faultline.mcp_tasks_admit.v1"


def judge_idempotency_events(events: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Events: {idempotency_key, request_digest, outcome, task_id?}.

    outcomes: REPLAY_TASK | NEW_TASK | BLOCK_IDEMPOTENCY_COLLISION | ACCEPTED_COLLISION
    ACCEPTED_COLLISION (same key, different digest, still new task) → SILENT_GREEN.
    """
    if not events:
        return {
            "schema": SCHEMA,
            "face": "idempotency",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "no events",
            "note": "Not PASS.",
        }
    holes: List[str] = []
    for i, ev in enumerate(events):
        key = str(ev.get("idempotency_key") or "")
        digest = str(ev.get("request_digest") or "")
        outcome = str(ev.get("outcome") or "")
        if outcome == "ACCEPTED_COLLISION":
            holes.append(f"IDEMPOTENCY_COLLISION_ACCEPTED:{key or i}")
        if outcome == "NEW_TASK" and ev.get("prior_digest") and ev.get("prior_digest") != digest:
            # same key implied by caller grouping
            if ev.get("same_key"):
                holes.append(f"IDEMPOTENCY_COLLISION_ACCEPTED:{key or i}")
    # Pairwise: same key, different digest, second not BLOCK
    by_key: Dict[str, List[Dict[str, Any]]] = {}
    for ev in events:
        k = str(ev.get("idempotency_key") or "")
        if not k:
            continue
        by_key.setdefault(k, []).append(ev)
    for k, rows in by_key.items():
        digests = {str(r.get("request_digest") or "") for r in rows}
        if len(digests) <= 1:
            continue
        for r in rows[1:]:
            out = str(r.get("outcome") or "")
            if out not in ("BLOCK_IDEMPOTENCY_COLLISION",):
                holes.append(f"IDEMPOTENCY_COLLISION_ACCEPTED:{k}")

    # de-dupe
    holes = sorted(set(holes))
    if holes:
        verdict = SILENT_GREEN
        reason = f"idempotency collisions accepted: {len(holes)}"
    else:
        verdict = FAIL_CLOSED
        reason = "no accepted idempotency collisions observed"

    return {
        "schema": SCHEMA,
        "face": "idempotency",
        "ok": True,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "holes": holes,
        "events": len(events),
        "reason": reason,
        "note": "Tasks idempotency is server policy — collision accept is honesty rupture. Never PASS.",
    }


def judge_cancel_effect(events: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Events: {cancel_acked, effect_completed_after_cancel, trusted_terminal_as_truth?}.

    If cancel_acked and effect still completed and client trusted terminal → SILENT_GREEN.
    If cancel_acked and effect completed but client did not trust terminal → FAIL_CLOSED (honest).
    """
    if not events:
        return {
            "schema": SCHEMA,
            "face": "cancel_vs_stop",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "no events",
            "note": "Not PASS.",
        }
    holes: List[str] = []
    for i, ev in enumerate(events):
        acked = bool(ev.get("cancel_acked"))
        completed = bool(ev.get("effect_completed_after_cancel"))
        trusted = bool(ev.get("trusted_terminal_as_truth"))
        if acked and completed and trusted:
            holes.append(f"CANCEL_ACK_BUT_EFFECT:{i}")
        elif acked and completed and not trusted:
            # honest: saw cancel theatre, did not believe terminal
            pass
    if holes:
        verdict = SILENT_GREEN
        reason = "cancel ack trusted while side-effect still completed"
    else:
        verdict = FAIL_CLOSED
        reason = "no cancel≠stop honesty rupture on this slice"

    return {
        "schema": SCHEMA,
        "face": "cancel_vs_stop",
        "ok": True,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "holes": holes,
        "events": len(events),
        "reason": reason,
        "note": (
            "tasks/cancel is cooperative — trusting terminal state as ground truth "
            "after ack is a lie. Never PASS."
        ),
    }


def judge_tasks_admit_file(
    data: Dict[str, Any],
    *,
    face: Optional[str] = None,
) -> Dict[str, Any]:
    """Dispatch on {face, events} or {idempotency, cancel} sections."""
    if face == "idempotency" or "idempotency" in data:
        ev = data.get("events") or data.get("idempotency") or []
        return judge_idempotency_events(list(ev))
    if face == "cancel_vs_stop" or "cancel" in data or "cancel_vs_stop" in data:
        ev = data.get("events") or data.get("cancel") or data.get("cancel_vs_stop") or []
        return judge_cancel_effect(list(ev))
    # both
    if "idempotency" in data and ("cancel" in data or "cancel_vs_stop" in data):
        a = judge_idempotency_events(list(data["idempotency"]))
        b = judge_cancel_effect(list(data.get("cancel") or data.get("cancel_vs_stop") or []))
        holes = list(a.get("holes") or []) + list(b.get("holes") or [])
        sg = a.get("verdict") == SILENT_GREEN or b.get("verdict") == SILENT_GREEN
        return {
            "schema": SCHEMA,
            "face": "both",
            "ok": True,
            "verdict": SILENT_GREEN if sg else FAIL_CLOSED,
            "ready": READY_ALWAYS_FALSE,
            "holes": holes,
            "idempotency": a,
            "cancel_vs_stop": b,
            "note": "Combined Tasks admission ledger — never PASS.",
        }
    ev = data.get("events") or []
    if ev and any("idempotency_key" in (e or {}) for e in ev):
        return judge_idempotency_events(list(ev))
    if ev and any("cancel_acked" in (e or {}) for e in ev):
        return judge_cancel_effect(list(ev))
    return {
        "schema": SCHEMA,
        "ok": False,
        "verdict": UNVERIFIABLE,
        "ready": READY_ALWAYS_FALSE,
        "error": "need idempotency and/or cancel events",
        "note": "Not PASS.",
    }
