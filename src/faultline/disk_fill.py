"""Capped disk.fill honesty probe (litmus spirit) — loopback workdir only.

Never fills system roots. Cap hard. Never PASS.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNVERIFIABLE

# Hard industrial cap — refuse larger
MAX_BYTES = 8 * 1024 * 1024  # 8 MiB


def fill_disk_capped(
    workdir: Path,
    *,
    nbytes: int = 64 * 1024,
    filename: str = "faultline_fill.bin",
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Write a capped fill file under workdir. Fail-closed if path escapes."""
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    n = int(nbytes)
    if n <= 0:
        return {
            "schema": "faultline.disk_fill.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "nbytes must be > 0",
            "note": "Not PASS.",
        }
    if n > MAX_BYTES:
        return {
            "schema": "faultline.disk_fill.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": f"nbytes {n} exceeds hard cap {MAX_BYTES}",
            "note": "Refuse unbounded fill — not PASS.",
        }
    target = (workdir / filename).resolve()
    if not str(target).startswith(str(workdir)):
        return {
            "schema": "faultline.disk_fill.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "path escape refused",
            "note": "Not PASS.",
        }
    exp = experiment_id or new_experiment_id()
    chunk = b"\x00" * min(65536, n)
    written = 0
    with target.open("wb") as fh:
        while written < n:
            piece = chunk if written + len(chunk) <= n else b"\x00" * (n - written)
            fh.write(piece)
            written += len(piece)
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="disk_fill",
        family="disk",
        target=str(target),
        params={"nbytes": n, "cap": MAX_BYTES},
        evidence={"written": written, "path": str(target)},
    )
    return {
        "schema": "faultline.disk_fill.v1",
        "ok": True,
        "verdict": FAIL_CLOSED,
        "ready": READY_ALWAYS_FALSE,
        "path": str(target),
        "written": written,
        "cap": MAX_BYTES,
        "inject_receipt": receipt.as_dict(),
        "note": "Capped fill landed — recovery must notice pressure. Never PASS.",
    }


def cleanup_fill(path: Path) -> bool:
    p = Path(path)
    if p.is_file():
        p.unlink()
        return True
    return False
