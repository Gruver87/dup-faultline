"""Known-holes baseline (conformance expected-failures spirit) — never a PASS waiver.

YAML/JSON lists known SILENT_GREEN cells as target:fault. Rules:
- unexpected SILENT_GREEN (not in baseline) → rupture
- listed hole that is no longer SILENT_GREEN → stale baseline (must remove)
- listed + still SILENT_GREEN → expected (exit clean for this gate; still not PASS)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set, Union

from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE

SCHEMA = "faultline.baseline_holes.v1"


def _cell_key(target: str, fault: str) -> str:
    return f"{target}:{fault}"


def load_baseline(source: Union[Path, str, Dict[str, Any]]) -> Dict[str, Any]:
    if isinstance(source, dict):
        data = source
    else:
        path = Path(source)
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() in (".yaml", ".yml"):
            try:
                import yaml  # type: ignore
            except ImportError as exc:
                raise RuntimeError(
                    "baseline YAML needs PyYAML (or use .json)"
                ) from exc
            data = yaml.safe_load(text)
        else:
            data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("baseline root must be a mapping")
    return data


def parse_known_silent(data: Dict[str, Any]) -> Set[str]:
    """Accept silent_green: ['t:f', ...] or [{target, fault}, ...] or {t: [faults]}."""
    raw = data.get("silent_green") or data.get("known_silent_green") or []
    out: Set[str] = set()
    if isinstance(raw, dict):
        for t, faults in raw.items():
            if isinstance(faults, list):
                for f in faults:
                    out.add(_cell_key(str(t), str(f)))
            else:
                out.add(_cell_key(str(t), str(faults)))
        return out
    if not isinstance(raw, list):
        raise ValueError("silent_green must be a list or mapping")
    for item in raw:
        if isinstance(item, str):
            if ":" not in item:
                raise ValueError(f"baseline entry {item!r} must be target:fault")
            t, f = item.split(":", 1)
            out.add(_cell_key(t.strip(), f.strip()))
        elif isinstance(item, dict):
            t = str(item.get("target") or "")
            f = str(item.get("fault") or item.get("fault_id") or "")
            if not t or not f:
                raise ValueError(f"baseline object needs target+fault: {item!r}")
            out.add(_cell_key(t, f))
        else:
            raise ValueError(f"bad baseline entry: {item!r}")
    return out


def check_suite_against_baseline(
    suite: Dict[str, Any],
    baseline: Union[Path, str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Judge suite SILENT_GREEN set vs known holes. Never PASS."""
    try:
        data = load_baseline(baseline) if not isinstance(baseline, dict) else baseline
        known = parse_known_silent(data)
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        return {
            "schema": SCHEMA,
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": str(exc),
            "note": "Baseline unreadable — not PASS.",
        }

    cells = suite.get("cells") or []
    observed: Set[str] = set()
    for c in cells:
        if c.get("verdict") == SILENT_GREEN:
            observed.add(_cell_key(str(c.get("target") or "?"), str(c.get("fault_id") or "?")))

    unexpected = sorted(observed - known)
    stale = sorted(known - observed)
    expected = sorted(observed & known)

    holes: List[str] = []
    for k in unexpected:
        holes.append(f"UNEXPECTED_SILENT_GREEN:{k}")
    for k in stale:
        holes.append(f"STALE_BASELINE:{k}")

    if unexpected:
        verdict = SILENT_GREEN  # new honesty rupture
        reason = f"unexpected SILENT_GREEN: {len(unexpected)}"
    elif stale:
        verdict = FAIL_CLOSED
        reason = f"stale baseline entries (remove them): {len(stale)}"
        # Stale is a diligence fail for the baseline file, not a target lie —
        # surface as cannot-proceed via ok=False below when gating.
    else:
        verdict = FAIL_CLOSED
        reason = (
            f"baseline matched ({len(expected)} expected hole(s)); "
            "still not PASS / not a waiver forever"
        )

    return {
        "schema": SCHEMA,
        "ok": True,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "known": sorted(known),
        "observed_silent_green": sorted(observed),
        "expected": expected,
        "unexpected": unexpected,
        "stale": stale,
        "holes": holes,
        "reason": reason,
        "baseline_gate_ok": not unexpected and not stale,
        "note": (
            "Known-holes baseline catches regressions and stale waivers. "
            "Listed holes are not PASS. Never soak."
        ),
    }
