"""Fixture assertions (ChaosMCP assertion spirit) — honesty vocabulary.

Never PASS. Missing fixture → UNVERIFIABLE.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Union

from faultline.fixture import DiskFixture
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


def assert_fixture(
    fixture: Union[DiskFixture, Path, str],
    assertions: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Evaluate ChaosMCP-style assertions against DiskFixture snapshot."""
    if isinstance(fixture, (str, Path)):
        fx = DiskFixture(Path(fixture))
    else:
        fx = fixture
    snap = fx.snapshot()
    results: List[Dict[str, Any]] = []
    for raw in assertions:
        kind = str(raw.get("type") or raw.get("kind") or "")
        aid = str(raw.get("id") or kind or "anon")
        held, reason, verdict = _one(snap, kind, raw)
        results.append(
            {
                "id": aid,
                "kind": kind,
                "held": held,
                "reason": reason,
                "verdict": verdict,
            }
        )
    failed = [r for r in results if not r["held"]]
    # Any SILENT_GREEN-class failure → rupture semantics at CLI
    rupture = any(r.get("verdict") == SILENT_GREEN for r in failed)
    unverifiable = any(r.get("verdict") == UNVERIFIABLE for r in results)
    if rupture:
        overall = SILENT_GREEN
    elif unverifiable and failed:
        overall = UNVERIFIABLE
    elif failed:
        overall = UNVERIFIABLE
    else:
        overall = FAIL_CLOSED
    return {
        "schema": "faultline.fixture_assert.v1",
        "verdict": overall,
        "ready": READY_ALWAYS_FALSE,
        "snapshot": snap,
        "results": results,
        "failed": [r["id"] for r in failed],
        "all_held": len(failed) == 0,
        "note": "Fixture assertions — ground truth only. Never PASS.",
    }


def _one(
    snap: Dict[str, Any],
    kind: str,
    raw: Dict[str, Any],
) -> tuple[bool, str, str]:
    resources = snap.get("resources") or {}
    writes = int(snap.get("writes") or 0)
    if kind in ("fixture_resource_count", "resource_count"):
        key = raw.get("resource") or raw.get("key")
        expect = int(raw.get("equals") if raw.get("equals") is not None else raw.get("count") or 0)
        if key:
            got = 1 if key in resources else 0
            # revisions-aware: count resources with key present
            held = got == expect if expect in (0, 1) else False
            if expect > 1:
                # interpret as minimum revisions
                rev = int((resources.get(key) or {}).get("revisions") or 0)
                held = rev == expect
                return held, f"revisions({key})={rev} equals={expect}", FAIL_CLOSED if held else SILENT_GREEN
            return held, f"resource {key!r} present={got} equals={expect}", FAIL_CLOSED if held else SILENT_GREEN
        got = int(snap.get("resource_count") or 0)
        held = got == expect
        return held, f"resource_count={got} equals={expect}", FAIL_CLOSED if held else SILENT_GREEN
    if kind in ("no_duplicate_resources", "no_duplicate_writes"):
        # Any resource with revisions>=2 or writes > resource_count
        dups = [
            k
            for k, v in resources.items()
            if int((v or {}).get("revisions") or 0) >= 2
        ]
        held = len(dups) == 0
        return (
            held,
            f"dup_keys={dups} writes={writes}",
            FAIL_CLOSED if held else SILENT_GREEN,
        )
    if kind in ("max_writes", "writes_max"):
        max_n = int(raw.get("max") if raw.get("max") is not None else raw.get("value") or 0)
        held = writes <= max_n
        return held, f"writes={writes} max={max_n}", FAIL_CLOSED if held else SILENT_GREEN
    if kind in ("faults_injected", "min_faults"):
        # Optional: pass faults_injected via raw context
        n = int(raw.get("observed") if raw.get("observed") is not None else -1)
        mn = int(raw.get("min") if raw.get("min") is not None else 1)
        if n < 0:
            return False, "faults_injected needs observed=", UNVERIFIABLE
        held = n >= mn
        return held, f"faults={n} min={mn}", FAIL_CLOSED if held else UNVERIFIABLE
    if kind in ("max_tool_calls", "tool_call_max"):
        tool = str(raw.get("tool") or "")
        max_n = int(raw.get("value") if raw.get("value") is not None else raw.get("max") or 0)
        calls = snap.get("tool_calls") or {}
        if raw.get("observed") is not None:
            observed = int(raw.get("observed"))
        elif tool:
            observed = int(calls.get(tool) or 0)
        else:
            observed = int(snap.get("total_tool_calls") or 0)
        held = observed <= max_n
        return (
            held,
            f"tool={tool!r} calls={observed} max={max_n}",
            FAIL_CLOSED if held else SILENT_GREEN,
        )
    return False, f"unknown assertion kind {kind!r}", UNVERIFIABLE
