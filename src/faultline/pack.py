"""Hash-chained suite pack v2 — seal observed matrix bytes. ready always false."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from faultline.hash_hotpath import sha256_canonical, sha256_text
from faultline.vocab import READY_ALWAYS_FALSE, contains_banned_claim


def _build_cell_chain(cells: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Optional[str], str]:
    prev = None
    chain: List[Dict[str, Any]] = []
    backend = "python_hashlib"
    for i, cell in enumerate(cells):
        entry = {
            "i": i,
            "target": cell.get("target"),
            "fault_id": cell.get("fault_id"),
            "verdict": cell.get("verdict"),
            "inject_receipt_fp": (cell.get("inject_receipt") or {}).get("fingerprint"),
            "prev": prev,
        }
        entry_sha, backend = sha256_canonical(entry)
        entry["sha256"] = entry_sha
        chain.append(entry)
        prev = entry_sha
    return chain, prev, backend


def seal_suite(suite: Dict[str, Any], out_dir: Path) -> Dict[str, Any]:
    """Write suite.json + pack.json with content hash. Refuses banned claims in note."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    body = dict(suite)
    body["ready"] = READY_ALWAYS_FALSE
    if contains_banned_claim(str(body.get("note") or "")):
        raise ValueError("refuse: suite note contains banned claim vocabulary")

    suite_path = out_dir / "suite.json"
    text = json.dumps(body, indent=2, ensure_ascii=False) + "\n"
    suite_path.write_text(text, encoding="utf-8")
    content_sha, hash_backend = sha256_text(text)

    chain, tip, chain_backend = _build_cell_chain(list(body.get("cells") or []))

    receipts = list(body.get("inject_receipts") or [])
    receipt_fps = []
    for r in receipts:
        fp = r.get("fingerprint")
        if fp:
            receipt_fps.append(fp)

    pack = {
        "schema": "faultline.pack.v2",
        "experiment_id": body.get("experiment_id"),
        "at_ms": int(time.time() * 1000),
        "ready": READY_ALWAYS_FALSE,
        "suite_sha256": content_sha,
        "hash_backend": hash_backend,
        "cell_chain_tip": tip,
        "cell_chain_backend": chain_backend,
        "cell_count": len(chain),
        "inject_receipt_count": len(receipts),
        "inject_receipt_fingerprints": receipt_fps,
        "dimensions_untested": body.get("dimensions_untested") or [],
        "summary": body.get("summary"),
        "does_not_prove": body.get("does_not_prove"),
        "holes": _pack_holes(body),
        "note": "Pack digests observed suite bytes — not PASS, not audit, not soak.",
    }
    pack_path = out_dir / "pack.json"
    pack_path.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    chain_path = out_dir / "cell_chain.jsonl"
    with chain_path.open("w", encoding="utf-8") as fh:
        for e in chain:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    receipts_path = out_dir / "inject_receipts.json"
    receipts_path.write_text(
        json.dumps(receipts, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "out_dir": str(out_dir),
        "suite_sha256": content_sha,
        "hash_backend": hash_backend,
        "cell_chain_tip": tip,
        "pack": pack,
    }


def verify_pack(pack_dir: Path) -> Dict[str, Any]:
    """Verify suite digest + cell_chain tip + receipt fingerprints. ok≠PASS."""
    pack_dir = Path(pack_dir)
    suite_path = pack_dir / "suite.json"
    pack_path = pack_dir / "pack.json"
    chain_path = pack_dir / "cell_chain.jsonl"
    if not suite_path.is_file() or not pack_path.is_file():
        return {
            "ok": False,
            "ready": READY_ALWAYS_FALSE,
            "error": "missing suite.json or pack.json",
            "holes": ["MISSING_PACK_FILES"],
        }
    text = suite_path.read_text(encoding="utf-8")
    got, backend = sha256_text(text)
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    expect = pack.get("suite_sha256")
    holes = list(pack.get("holes") or [])
    checks: Dict[str, bool] = {"suite_sha256": got == expect}
    if not checks["suite_sha256"]:
        holes.append("SUITE_HASH_MISMATCH")

    suite = json.loads(text)
    chain_rebuilt, tip_rebuilt, _ = _build_cell_chain(list(suite.get("cells") or []))
    expect_tip = pack.get("cell_chain_tip")
    checks["cell_chain_tip"] = tip_rebuilt == expect_tip
    if not checks["cell_chain_tip"]:
        holes.append("CELL_CHAIN_TIP_MISMATCH")

    if chain_path.is_file():
        on_disk = [
            json.loads(line)
            for line in chain_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        checks["cell_chain_file"] = on_disk == chain_rebuilt
        if not checks["cell_chain_file"]:
            holes.append("CELL_CHAIN_FILE_MISMATCH")
    else:
        checks["cell_chain_file"] = False
        holes.append("MISSING_CELL_CHAIN")

    # Receipt fingerprints in pack must match suite inject_receipts.
    suite_fps = []
    for r in suite.get("inject_receipts") or []:
        fp = r.get("fingerprint")
        if fp:
            suite_fps.append(fp)
    pack_fps = list(pack.get("inject_receipt_fingerprints") or [])
    checks["receipt_fingerprints"] = suite_fps == pack_fps
    if not checks["receipt_fingerprints"]:
        holes.append("RECEIPT_FINGERPRINT_MISMATCH")

    # Recompute each receipt fingerprint if fields present.
    for r in suite.get("inject_receipts") or []:
        fp = r.get("fingerprint")
        if not fp:
            continue
        body = {
            "experiment_id": r.get("experiment_id"),
            "fault_id": r.get("fault_id"),
            "family": r.get("family"),
            "target": r.get("target"),
            "fired_at_ms": r.get("fired_at_ms"),
            "params": r.get("params") or {},
            "evidence": r.get("evidence") or {},
            "receipt_id": r.get("receipt_id"),
            "persistence": r.get("persistence") or "once",
        }
        recomputed, _ = sha256_canonical(body)
        if recomputed != fp:
            checks["receipt_recompute"] = False
            holes.append(f"RECEIPT_TAMPER:{r.get('receipt_id')}")
            break
    else:
        checks.setdefault("receipt_recompute", True)

    ok = all(checks.values())
    return {
        "ok": ok,
        "ready": READY_ALWAYS_FALSE,
        "suite_sha256": got,
        "expected_sha256": expect,
        "cell_chain_tip": tip_rebuilt,
        "expected_cell_chain_tip": expect_tip,
        "hash_backend": backend,
        "checks": checks,
        "experiment_id": pack.get("experiment_id"),
        "holes": holes,
        "does_not_prove": [
            "PASS",
            "author identity",
            "security audit",
            "soak",
        ],
        "note": "ok=true means digests + chain + receipts matched — not PASS.",
    }


def export_matrix_md(suite: Dict[str, Any]) -> str:
    matrix: Dict[str, Dict[str, str]] = suite.get("matrix") or {}
    faults = suite.get("faults") or []
    lines = [
        "# Faultline certification matrix",
        "",
        f"experiment_id: `{suite.get('experiment_id')}`",
        "",
        "> Never PASS. SILENT_GREEN cells are honesty failures. Empty = UNTESTED.",
        "",
        "| target | " + " | ".join(faults) + " |",
        "| --- | " + " | ".join(["---"] * len(faults)) + " |",
    ]
    for target in sorted(matrix.keys()):
        row = [target]
        for f in faults:
            row.append(matrix[target].get(f, "UNTESTED"))
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    summary = suite.get("summary") or {}
    lines.append(f"summary: `{json.dumps(summary, ensure_ascii=False)}`")
    lines.append(f"untested_dimensions: `{suite.get('dimensions_untested')}`")
    lines.append("")
    lines.append(f"ready: `{READY_ALWAYS_FALSE}`")
    return "\n".join(lines) + "\n"


def _pack_holes(suite: Dict[str, Any]) -> List[str]:
    holes: List[str] = []
    summary = suite.get("summary") or {}
    if int(summary.get("silent_green") or 0) > 0:
        holes.append("SILENT_GREEN_CELLS_PRESENT")
    for d in suite.get("dimensions_untested") or []:
        holes.append(f"UNTESTED_DIMENSION:{d}")
    if not (suite.get("matrix") or {}):
        holes.append("EMPTY_MATRIX")
    holes.append("NOT_A_SECURITY_AUDIT")
    holes.append("NOT_48H_SOAK")
    return holes
