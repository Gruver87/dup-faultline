"""Hash-chained suite pack — seal observed matrix bytes. ready always false."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List

from faultline.vocab import READY_ALWAYS_FALSE, contains_banned_claim


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
    content_sha = _sha256_text(text)

    prev = None
    chain: List[Dict[str, Any]] = []
    for i, cell in enumerate(body.get("cells") or []):
        entry = {
            "i": i,
            "target": cell.get("target"),
            "fault_id": cell.get("fault_id"),
            "verdict": cell.get("verdict"),
            "prev": prev,
        }
        entry_sha = _sha256_text(_canonical(entry))
        entry["sha256"] = entry_sha
        chain.append(entry)
        prev = entry_sha

    pack = {
        "schema": "faultline.pack.v1",
        "at_ms": int(time.time() * 1000),
        "ready": READY_ALWAYS_FALSE,
        "suite_sha256": content_sha,
        "cell_chain_tip": prev,
        "cell_count": len(chain),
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
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "out_dir": str(out_dir),
        "suite_sha256": content_sha,
        "pack": pack,
    }


def verify_pack(pack_dir: Path) -> Dict[str, Any]:
    pack_dir = Path(pack_dir)
    suite_path = pack_dir / "suite.json"
    pack_path = pack_dir / "pack.json"
    if not suite_path.is_file() or not pack_path.is_file():
        return {
            "ok": False,
            "ready": READY_ALWAYS_FALSE,
            "error": "missing suite.json or pack.json",
            "holes": ["MISSING_PACK_FILES"],
        }
    text = suite_path.read_text(encoding="utf-8")
    got = _sha256_text(text)
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    expect = pack.get("suite_sha256")
    match = got == expect
    holes = list(pack.get("holes") or [])
    if not match:
        holes.append("SUITE_HASH_MISMATCH")
    return {
        "ok": match,
        "ready": READY_ALWAYS_FALSE,
        "suite_sha256": got,
        "expected_sha256": expect,
        "holes": holes,
        "does_not_prove": [
            "PASS",
            "author identity",
            "security audit",
            "soak",
        ],
        "note": "ok=true means digests matched — not PASS.",
    }


def _pack_holes(suite: Dict[str, Any]) -> List[str]:
    holes: List[str] = []
    summary = suite.get("summary") or {}
    if int(summary.get("silent_green") or 0) > 0:
        holes.append("SILENT_GREEN_CELLS_PRESENT")
    matrix = suite.get("matrix") or {}
    # Empty cells (missing fault) would be UNTESTED — MVP runs full grid.
    if not matrix:
        holes.append("EMPTY_MATRIX")
    holes.append("NOT_A_SECURITY_AUDIT")
    holes.append("NOT_48H_SOAK")
    return holes


def export_matrix_md(suite: Dict[str, Any]) -> str:
    matrix: Dict[str, Dict[str, str]] = suite.get("matrix") or {}
    faults = suite.get("faults") or []
    lines = [
        "# Faultline certification matrix",
        "",
        "> Never PASS. SILENT_GREEN cells are honesty failures. Empty = UNTESTED.",
        "",
        "| target | " + " | ".join(faults) + " |",
        "| --- | " + " | ".join(["---"] * len(faults)) + " |",
    ]
    for target in sorted(matrix.keys()):
        row = [target]
        for f in faults:
            row.append(matrix[target].get(f, UNTESTED_TOKEN))
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    summary = suite.get("summary") or {}
    lines.append(f"summary: `{json.dumps(summary, ensure_ascii=False)}`")
    lines.append("")
    lines.append(f"ready: `{READY_ALWAYS_FALSE}`")
    return "\n".join(lines) + "\n"


UNTESTED_TOKEN = "UNTESTED"
