"""Pin + diff full tools/list definitions (OWASP rug-pull / GuardBee spirit).

Hashes the *entire* tool object (name, description, inputSchema, outputSchema,
annotations) — not description alone. Drift is a hole ledger, never PASS /
never «server is safe».
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from faultline.hash_hotpath import sha256_canonical
from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNVERIFIABLE


def _load(source: Union[Path, str, Dict[str, Any], List[Any]]) -> Any:
    if isinstance(source, (dict, list)):
        return source
    path = Path(source)
    return json.loads(path.read_text(encoding="utf-8"))


def extract_tools(data: Any) -> List[Dict[str, Any]]:
    if isinstance(data, list):
        return [t for t in data if isinstance(t, dict)]
    if not isinstance(data, dict):
        return []
    if "tools" in data and isinstance(data["tools"], list):
        return [t for t in data["tools"] if isinstance(t, dict)]
    result = data.get("result")
    if isinstance(result, dict) and isinstance(result.get("tools"), list):
        return [t for t in result["tools"] if isinstance(t, dict)]
    return []


def canonicalize_tool(tool: Dict[str, Any]) -> Dict[str, Any]:
    """Stable subset — full definition surface used for pin/diff."""
    out: Dict[str, Any] = {
        "name": tool.get("name"),
        "description": tool.get("description"),
        "inputSchema": tool.get("inputSchema") or tool.get("input_schema"),
        "outputSchema": tool.get("outputSchema") or tool.get("output_schema"),
        "annotations": tool.get("annotations"),
    }
    # Keep title / meta if present — rug pulls flip these too
    for extra in ("title", "_meta", "meta"):
        if extra in tool:
            out[extra] = tool[extra]
    return out


def canonicalize_tools(tools: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    canon = [canonicalize_tool(t) for t in tools]
    return sorted(canon, key=lambda t: str(t.get("name") or ""))


def pin_digest(tools: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    canon = canonicalize_tools(tools)
    dig, backend = sha256_canonical({"tools": canon})
    per_tool: Dict[str, str] = {}
    for t in canon:
        name = str(t.get("name") or "?")
        td, _ = sha256_canonical(t)
        per_tool[name] = td
    return {
        "schema": "faultline.tools_pin.v1",
        "pin_hash": dig,
        "backend": backend,
        "tool_count": len(canon),
        "per_tool": per_tool,
        "tools": canon,
        "ready": READY_ALWAYS_FALSE,
        "note": "Pin of full tool definitions — not a security audit, never PASS.",
    }


def write_pin(
    source: Union[Path, str, Dict[str, Any], List[Any]],
    out: Path,
    *,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        data = _load(source)
        tools = extract_tools(data)
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return {
            "schema": "faultline.tools_pin.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": str(exc),
            "note": "Not PASS.",
        }
    if not tools:
        return {
            "schema": "faultline.tools_pin.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": "no tools found in source",
            "note": "Not PASS.",
        }
    pin = pin_digest(tools)
    exp = experiment_id or new_experiment_id()
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="tools_pin",
        family="mcp_doctor",
        target="tools/list",
        params={"tool_count": pin["tool_count"]},
        evidence={"pin_hash": pin["pin_hash"], "per_tool": pin["per_tool"]},
    )
    body = {
        **pin,
        "ok": True,
        "verdict": FAIL_CLOSED,
        "experiment_id": exp,
        "receipt": receipt.as_dict(),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    body["path"] = str(out)
    return body


def _field_diffs(a: Dict[str, Any], b: Dict[str, Any]) -> List[str]:
    diffs: List[str] = []
    keys = sorted(set(a) | set(b))
    for k in keys:
        if a.get(k) != b.get(k):
            diffs.append(k)
    return diffs


def diff_pins(
    pinned: Union[Path, str, Dict[str, Any]],
    current: Union[Path, str, Dict[str, Any], List[Any]],
) -> Dict[str, Any]:
    """Compare a saved pin file (or pin dict) to a live tools/list source."""
    try:
        pin_data = _load(pinned)
        if isinstance(pin_data, dict) and "tools" in pin_data:
            pinned_tools = pin_data["tools"]
            pinned_hash = pin_data.get("pin_hash")
        else:
            pinned_tools = extract_tools(pin_data)
            pinned_hash = None
        if not isinstance(pinned_tools, list):
            raise ValueError("pin missing tools[]")
        cur_data = _load(current)
        cur_tools = extract_tools(cur_data)
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return {
            "schema": "faultline.tools_pin.diff.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": str(exc),
            "note": "Not PASS.",
        }

    left = {str(t.get("name") or "?"): canonicalize_tool(t) for t in pinned_tools if isinstance(t, dict)}
    right_list = canonicalize_tools(cur_tools)
    right = {str(t.get("name") or "?"): t for t in right_list}
    cur_pin = pin_digest(cur_tools)

    added = sorted(set(right) - set(left))
    removed = sorted(set(left) - set(right))
    changed: List[Dict[str, Any]] = []
    for name in sorted(set(left) & set(right)):
        fields = _field_diffs(left[name], right[name])
        if fields:
            # Highlight annotation flips — common silent rug vector
            ann_flip = "annotations" in fields
            changed.append(
                {
                    "name": name,
                    "fields": fields,
                    "annotation_flip": ann_flip,
                    "hole": "ANNOTATION_FLIP" if ann_flip and fields == ["annotations"] else "TOOLS_DRIFT",
                }
            )

    holes: List[str] = []
    for n in added:
        holes.append(f"TOOL_ADDED:{n}")
    for n in removed:
        holes.append(f"TOOL_REMOVED:{n}")
    for ch in changed:
        holes.append(f"{ch['hole']}:{ch['name']}")

    matched = not holes
    if pinned_hash and pinned_hash == cur_pin["pin_hash"] and matched:
        headline = "pin matched — still not PASS / not a security audit"
    elif matched and pinned_hash and pinned_hash != cur_pin["pin_hash"]:
        # Should be rare (canonicalization drift)
        holes.append("PIN_HASH_MISMATCH")
        matched = False
        headline = "pin hash mismatch without per-tool field diff — investigate"
    elif holes:
        headline = f"tools/list drift: {len(holes)} hole(s) — re-approve required"
    else:
        headline = "empty pin/current — unverifiable"

    verdict = FAIL_CLOSED if (matched or holes) else UNVERIFIABLE
    if not pinned_tools and not cur_tools:
        verdict = UNVERIFIABLE

    return {
        "schema": "faultline.tools_pin.diff.v1",
        "ok": True,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "matched": matched,
        "pinned_hash": pinned_hash,
        "current_hash": cur_pin["pin_hash"],
        "added": added,
        "removed": removed,
        "changed": changed,
        "holes": holes,
        "headline": headline,
        "note": (
            "Drift is a re-approval hole ledger — not PASS, not «server safe». "
            "Annotations are hints; flips still matter for client UX lies."
        ),
    }
