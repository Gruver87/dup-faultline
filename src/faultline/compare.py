"""Compare two honesty signatures/suites — hole-delta, never % theatre."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Set, Union

from faultline.portrait import build_signature
from faultline.vocab import READY_ALWAYS_FALSE


def _as_suite_or_sig(obj: Union[Dict[str, Any], Path]) -> Dict[str, Any]:
    if isinstance(obj, Path):
        data = json.loads(Path(obj).read_text(encoding="utf-8"))
    else:
        data = dict(obj)
    if data.get("schema") == "faultline.signature.v1":
        return data
    # suite → signature
    if "cells" in data or data.get("schema") == "faultline.suite.v2":
        return build_signature(data)
    if "residual_holes" in data:
        return data
    raise ValueError("need suite.json or signature.json")


def compare_signatures(
    left: Union[Dict[str, Any], Path],
    right: Union[Dict[str, Any], Path],
    *,
    lang: str = "en",
) -> Dict[str, Any]:
    a = _as_suite_or_sig(left)
    b = _as_suite_or_sig(right)
    ha: Set[str] = set(a.get("residual_holes") or [])
    hb: Set[str] = set(b.get("residual_holes") or [])
    new_holes = sorted(hb - ha)
    gone_holes = sorted(ha - hb)
    stable = sorted(ha & hb)

    improved = len(gone_holes) > 0 and len(new_holes) == 0
    regressed = len(new_holes) > 0
    if lang.startswith("ru"):
        headline = (
            f"Дыры: было {len(ha)}, стало {len(hb)}. "
            f"Новые: {len(new_holes)}, ушли: {len(gone_holes)}, стабильные: {len(stable)}. "
            + (
                "Регресс по честности."
                if regressed
                else ("Улучшение (дыры ушли)." if improved else "Сдвиг смешанный / пусто.")
            )
            + " Никаких %. Это не PASS."
        )
    else:
        headline = (
            f"Holes: was {len(ha)}, now {len(hb)}. "
            f"new={len(new_holes)} gone={len(gone_holes)} stable={len(stable)}. "
            + (
                "Honesty regression."
                if regressed
                else ("Improvement (holes cleared)." if improved else "Mixed/empty delta.")
            )
            + " No percentages. Not PASS."
        )

    return {
        "schema": "faultline.compare.v1",
        "face": "hole_delta",
        "ready": READY_ALWAYS_FALSE,
        "headline": headline,
        "left": {
            "experiment_id": a.get("experiment_id"),
            "signature_sha256": a.get("signature_sha256"),
            "rupture_count": a.get("rupture_count"),
            "hole_count": len(ha),
        },
        "right": {
            "experiment_id": b.get("experiment_id"),
            "signature_sha256": b.get("signature_sha256"),
            "rupture_count": b.get("rupture_count"),
            "hole_count": len(hb),
        },
        "new_holes": new_holes,
        "gone_holes": gone_holes,
        "stable_holes": stable,
        "regressed": regressed,
        "improved": improved and not regressed,
        "does_not_prove": ["PASS", "overall quality score", "soak"],
        "note": "Hole-delta compare — refuse resilience % narratives.",
    }
