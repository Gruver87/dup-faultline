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
        "fixture_max_writes",
        "fixture_no_duplicate_resources",
        "fixture_resource_count",
        "pre_fault_steady",
        "recover_ok",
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
    if kind in (
        "fixture_max_writes",
        "fixture_no_duplicate_resources",
        "fixture_resource_count",
    ):
        fx = suite.get("fixture_assert") or suite.get("fixture") or {}
        if not fx:
            return False, f"{kind} needs fixture_assert on suite"
        from faultline.vocab import SILENT_GREEN as SG

        # Prefer precomputed fixture_assert results
        if kind == "fixture_max_writes":
            for r in fx.get("results") or []:
                if r.get("kind") in ("max_writes", "writes_max", "fixture_max_writes"):
                    return bool(r.get("held")), r.get("reason") or ""
            writes = int((fx.get("snapshot") or {}).get("writes") or -1)
            max_n = int(raw.get("max") if raw.get("max") is not None else 1)
            if writes < 0:
                return False, "no fixture snapshot writes"
            return writes <= max_n, f"writes={writes} max={max_n}"
        if kind == "fixture_no_duplicate_resources":
            if fx.get("verdict") == SG and any(
                r.get("kind") in ("no_duplicate_resources", "no_duplicate_writes")
                and not r.get("held")
                for r in (fx.get("results") or [])
            ):
                return False, "duplicate resources in fixture"
            # fallback: check snapshot
            resources = (fx.get("snapshot") or {}).get("resources") or {}
            dups = [
                k
                for k, v in resources.items()
                if int((v or {}).get("revisions") or 0) >= 2
            ]
            return len(dups) == 0, f"dup_keys={dups}"
        if kind == "fixture_resource_count":
            expect = int(raw.get("equals") if raw.get("equals") is not None else 1)
            key = raw.get("resource") or raw.get("key")
            resources = (fx.get("snapshot") or {}).get("resources") or {}
            if key:
                got = 1 if key in resources else 0
                return got == expect, f"resource {key!r} present={got} equals={expect}"
            got = int((fx.get("snapshot") or {}).get("resource_count") or 0)
            return got == expect, f"resource_count={got} equals={expect}"
    if kind == "pre_fault_steady":
        bad = [c for c in cells if c.get("pre_fault_ok") is False]
        if not cells:
            return False, "no cells"
        return len(bad) == 0, f"pre_fault_broken={len(bad)}"
    if kind == "recover_ok":
        # baseline has no recover pressure; skip those
        checked = [
            c
            for c in cells
            if c.get("fault_id") not in (None, "baseline")
        ]
        if not checked:
            return False, "no faulted cells to check recover"
        bad = [c for c in checked if c.get("recover_ok") is False]
        return len(bad) == 0, f"recover_broken={len(bad)}"
    return False, "unreachable"
