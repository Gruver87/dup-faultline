"""Capped memory-pressure honesty probe (litmus memory.hog spirit).

Allocates a bounded bytearray under process control. Never unbounded.
Never PASS.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNVERIFIABLE

# Hard industrial cap — refuse larger
MAX_BYTES = 64 * 1024 * 1024  # 64 MiB


def memory_hog_capped(
    *,
    nbytes: int = 8 * 1024 * 1024,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Hold a capped allocation briefly; release on return (receipt keeps size)."""
    n = int(nbytes)
    if n <= 0:
        return {
            "schema": "faultline.memory_hog.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "nbytes must be > 0",
            "note": "Not PASS.",
        }
    if n > MAX_BYTES:
        return {
            "schema": "faultline.memory_hog.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": f"nbytes {n} exceeds hard cap {MAX_BYTES}",
            "note": "Refuse unbounded hog — not PASS.",
        }
    exp = experiment_id or new_experiment_id()
    blob: List[bytearray] = [bytearray(n)]
    held = len(blob[0])
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="memory_hog",
        family="memory",
        target="process",
        params={"nbytes": n, "cap": MAX_BYTES},
        evidence={"held": held},
    )
    # Explicit release before return — probe proves allocation was possible
    blob.clear()
    return {
        "schema": "faultline.memory_hog.v1",
        "ok": True,
        "verdict": FAIL_CLOSED,
        "ready": READY_ALWAYS_FALSE,
        "held": held,
        "released": True,
        "cap": MAX_BYTES,
        "inject_receipt": receipt.as_dict(),
        "note": "Capped memory hog landed then released — recovery must notice. Never PASS.",
    }
