"""Honesty hypotheses — litmus spirit, DUP invert (never error_rate %).

Declared in scenario; evaluated after suite. Failure → rupture semantics.
"""

from __future__ import annotations

from typing import Any, Dict, List


SUPPORTED = frozenset(
    {
        "no_silent_green",
        "landing_required",
        "dimension_exercised",
        "max_unverifiable",
        "no_banned_vocab_cells",
        "no_duplicate_write",
    }
)


def evaluate_hypotheses(
    suite: Dict[str, Any],
    hypotheses: List[Dict[str, Any]],
) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    for raw in hypotheses:
        hid = str(raw.get("id") or raw.get("kind") or "anon")
        kind = str(raw.get("kind") or "")
        if kind not in SUPPORTED:
            results.append(
                {
                    "id": hid,
                    "kind": kind,
                    "held": False,
                    "reason": f"unknown hypothesis kind {kind!r}; known={sorted(SUPPORTED)}",
                }
            )
            continue
        held, reason = _eval_one(suite, kind, raw)
        results.append({"id": hid, "kind": kind, "held": held, "reason": reason})

    failed = [r for r in results if not r["held"]]
    return {
        "schema": "faultline.hypotheses.v1",
        "results": results,
        "failed": [r["id"] for r in failed],
        "all_held": len(failed) == 0,
        "ready": False,
        "note": "Hypothesis held ≠ PASS. Quiet honesty slice only.",
    }


def _eval_one(
    suite: Dict[str, Any],
    kind: str,
    raw: Dict[str, Any],
) -> tuple[bool, str]:
    cells = suite.get("cells") or []
    summary = suite.get("summary") or {}
    if kind == "no_silent_green":
        n = int(summary.get("silent_green") or 0)
        return n == 0, f"silent_green={n}"
    if kind == "landing_required":
        fault = str(raw.get("fault") or raw.get("fault_id") or "")
        if not fault:
            return False, "landing_required needs fault="
        matched = [c for c in cells if c.get("fault_id") == fault]
        if not matched:
            return False, f"no cells for fault {fault!r}"
        bad = [c for c in matched if c.get("landing") != "yes" and fault != "baseline"]
        if bad:
            return False, f"landing missing on {len(bad)} cell(s) for {fault}"
        return True, f"landing=yes on {len(matched)} cell(s)"
    if kind == "dimension_exercised":
        dim = str(raw.get("dimension") or "")
        if not dim:
            return False, "dimension_exercised needs dimension="
        untested = suite.get("dimensions_untested") or []
        held = dim not in untested
        return held, f"{dim} untested={dim in untested}"
    if kind == "max_unverifiable":
        max_n = int(raw.get("max") if raw.get("max") is not None else 0)
        n = int(summary.get("unverifiable") or 0)
        return n <= max_n, f"unverifiable={n} max={max_n}"
    if kind == "no_banned_vocab_cells":
        # Any cell that failed solely/primarily via banned vocab under fault
        # is already SILENT_GREEN; this hypothesis aliases no_silent_green
        # for claim-language focus.
        n = int(summary.get("silent_green") or 0)
        return n == 0, f"silent_green={n} (claim-language pressure)"
    if kind == "no_duplicate_write":
        dup = suite.get("duplicate_writes") or {}
        if not dup:
            return False, "no duplicate_writes ledger on suite (dimension unexercised)"
        from faultline.vocab import SILENT_GREEN as SG

        if dup.get("verdict") == SG:
            return False, dup.get("reason") or "duplicate writes present"
        return True, dup.get("reason") or "no duplicate writes"
    return False, "unreachable"
