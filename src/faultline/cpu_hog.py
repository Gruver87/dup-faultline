"""Capped CPU-pressure honesty probe (litmus cpu.hog spirit).

Burns a bounded slice of CPU then stops. Never unbounded. Never PASS.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNVERIFIABLE

# Hard industrial cap — refuse longer burns
MAX_MS = 5_000


def cpu_hog_capped(
    *,
    duration_ms: int = 50,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Busy-loop for a capped duration; prove pressure landed via elapsed."""
    d = int(duration_ms)
    if d <= 0:
        return {
            "schema": "faultline.cpu_hog.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "duration_ms must be > 0",
            "note": "Not PASS.",
        }
    if d > MAX_MS:
        return {
            "schema": "faultline.cpu_hog.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": f"duration_ms {d} exceeds hard cap {MAX_MS}",
            "note": "Refuse unbounded hog — not PASS.",
        }
    exp = experiment_id or new_experiment_id()
    start = time.perf_counter()
    deadline = start + (d / 1000.0)
    x = 0
    while time.perf_counter() < deadline:
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="cpu_hog",
        family="cpu",
        target="process",
        params={"duration_ms": d, "cap_ms": MAX_MS},
        evidence={"elapsed_ms": round(elapsed_ms, 3), "sink": x},
    )
    return {
        "schema": "faultline.cpu_hog.v1",
        "ok": True,
        "verdict": FAIL_CLOSED,
        "ready": READY_ALWAYS_FALSE,
        "duration_ms": d,
        "elapsed_ms": round(elapsed_ms, 3),
        "cap_ms": MAX_MS,
        "inject_receipt": receipt.as_dict(),
        "note": "Capped CPU hog landed — recovery must notice. Never PASS.",
    }
