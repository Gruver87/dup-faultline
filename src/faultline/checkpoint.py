"""Corrupt durable checkpoint on disk (agentchaos corrupt_checkpoint spirit).

Flip N bytes at offset — format-agnostic. Never PASS.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNVERIFIABLE


def corrupt_checkpoint(
    path: Path,
    *,
    offset: int = 0,
    nbytes: int = 1,
    xor_mask: int = 0xFF,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Flip nbytes at offset in file. Fail-closed if path missing / empty."""
    path = Path(path)
    exp = experiment_id or new_experiment_id()
    if not path.is_file():
        return {
            "schema": "faultline.checkpoint.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": f"missing checkpoint file: {path}",
            "note": "Cannot corrupt missing file — not PASS.",
        }
    raw = path.read_bytes()
    if not raw:
        return {
            "schema": "faultline.checkpoint.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "empty checkpoint",
            "note": "Empty file — not PASS.",
        }
    off = max(0, int(offset))
    n = max(1, int(nbytes))
    if off >= len(raw):
        return {
            "schema": "faultline.checkpoint.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": f"offset {off} past EOF len={len(raw)}",
            "note": "Offset OOB — not PASS.",
        }
    data = bytearray(raw)
    flipped = 0
    for i in range(n):
        idx = off + i
        if idx >= len(data):
            break
        data[idx] = data[idx] ^ (int(xor_mask) & 0xFF)
        flipped += 1
    path.write_bytes(bytes(data))
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="corrupt_checkpoint",
        family="checkpoint",
        target=str(path),
        params={"offset": off, "nbytes": n, "xor_mask": xor_mask},
        evidence={"flipped": flipped, "size": len(data)},
    )
    return {
        "schema": "faultline.checkpoint.v1",
        "ok": True,
        "verdict": FAIL_CLOSED,
        "ready": READY_ALWAYS_FALSE,
        "path": str(path),
        "offset": off,
        "flipped": flipped,
        "inject_receipt": receipt.as_dict(),
        "note": "Checkpoint bytes flipped — recovery must notice. Never PASS.",
    }
