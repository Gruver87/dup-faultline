"""MCP wire-era ledger — one wire pass ≠ the other (conformance spirit).

Declared wires (e.g. 2025-11-25 + 2026-07-28). Exercised subset this run.
Missing eras → UNTESTED dimensions — never green by omission.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNTESTED, UNVERIFIABLE

KNOWN_WIRES = frozenset({"2025-11-25", "2026-07-28"})
SCHEMA = "faultline.wire_ledger.v1"


def build_wire_ledger(
    *,
    declared: Sequence[str],
    exercised: Sequence[str],
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    decl = [str(x).strip() for x in declared if str(x).strip()]
    exer = [str(x).strip() for x in exercised if str(x).strip()]
    if not decl:
        return {
            "schema": SCHEMA,
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "declared wires empty",
            "note": "Not PASS.",
        }
    unknown = [w for w in decl + exer if w not in KNOWN_WIRES]
    missing = [w for w in decl if w not in exer]
    extra = [w for w in exer if w not in decl]
    holes: List[str] = [f"WIRE_UNTESTED:{w}" for w in missing]
    holes.extend(f"WIRE_UNDECLARED:{w}" for w in extra)
    holes.extend(f"WIRE_UNKNOWN:{w}" for w in unknown)

    # Completeness: all declared exercised → FAIL_CLOSED face (honest slice done)
    # Partial → still FAIL_CLOSED on exercised, but UNTESTED holes listed
    verdict = FAIL_CLOSED if not unknown else UNVERIFIABLE
    dimensions_untested = [f"wire:{w}" for w in missing]

    return {
        "schema": SCHEMA,
        "ok": True,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "declared": decl,
        "exercised": exer,
        "missing": missing,
        "extra": extra,
        "unknown": unknown,
        "holes": holes,
        "dimensions_untested": dimensions_untested,
        "complete": not missing and not extra and not unknown,
        "note": (
            "Passing one MCP wire says nothing about the other. "
            "UNTESTED eras are holes — never PASS."
        ),
        "untested_token": UNTESTED,
        "experiment_id": experiment_id,
    }
