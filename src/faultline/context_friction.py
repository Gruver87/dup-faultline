"""Context-friction ledger (SmartAI efficiency spirit) — never PASS, never %.

Measures tools/list payload size, tool count, schema bytes. Emits holes when
thresholds trip. Ready always false.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, UNVERIFIABLE

# Soft industrial thresholds — holes, not PASS scores
MAX_TOOLS = 64
MAX_LIST_BYTES = 256 * 1024
MAX_SCHEMA_BYTES_PER_TOOL = 16 * 1024


def measure_context_friction(
    source: Union[Path, str, Dict[str, Any]],
    *,
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Judge tools/list-shaped JSON for context friction. Never %."""
    try:
        data = _load(source)
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return {
            "schema": "faultline.context_friction.v1",
            "ok": False,
            "verdict": UNVERIFIABLE,
            "ready": READY_ALWAYS_FALSE,
            "error": str(exc),
            "note": "Not PASS.",
        }
    tools = _extract_tools(data)
    list_bytes = len(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    schema_bytes = 0
    oversized_schemas: List[str] = []
    for t in tools:
        if not isinstance(t, dict):
            continue
        schema = t.get("inputSchema") or t.get("input_schema") or {}
        sb = len(json.dumps(schema, ensure_ascii=False).encode("utf-8"))
        schema_bytes += sb
        name = str(t.get("name") or "?")
        if sb > MAX_SCHEMA_BYTES_PER_TOOL:
            oversized_schemas.append(name)
    holes: List[str] = []
    if len(tools) > MAX_TOOLS:
        holes.append(f"TOO_MANY_TOOLS:{len(tools)}>{MAX_TOOLS}")
    if list_bytes > MAX_LIST_BYTES:
        holes.append(f"LIST_BYTES:{list_bytes}>{MAX_LIST_BYTES}")
    for name in oversized_schemas:
        holes.append(f"SCHEMA_BYTES:{name}")
    exp = experiment_id or new_experiment_id()
    receipt = make_receipt(
        experiment_id=exp,
        fault_id="context_friction",
        family="mcp_doctor",
        target="tools/list",
        params={
            "max_tools": MAX_TOOLS,
            "max_list_bytes": MAX_LIST_BYTES,
            "max_schema_bytes": MAX_SCHEMA_BYTES_PER_TOOL,
        },
        evidence={
            "tool_count": len(tools),
            "list_bytes": list_bytes,
            "schema_bytes_total": schema_bytes,
            "holes": holes,
        },
    )
    return {
        "schema": "faultline.context_friction.v1",
        "ok": True,
        "verdict": FAIL_CLOSED,
        "ready": READY_ALWAYS_FALSE,
        "tool_count": len(tools),
        "list_bytes": list_bytes,
        "schema_bytes_total": schema_bytes,
        "holes": holes,
        "friction": bool(holes),
        "inject_receipt": receipt.as_dict(),
        "note": (
            "Context friction ledger — holes only, never resilience %. Not PASS."
        ),
    }


def _load(source: Union[Path, str, Dict[str, Any]]) -> Dict[str, Any]:
    if isinstance(source, dict):
        return source
    if isinstance(source, Path) or (
        isinstance(source, str) and (source.endswith(".json") or "\\" in source or "/" in source)
    ):
        path = Path(source)
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    if isinstance(source, str):
        return json.loads(source)
    raise TypeError("source must be Path, JSON string, or dict")


def _extract_tools(data: Dict[str, Any]) -> List[Any]:
    if "tools" in data and isinstance(data["tools"], list):
        return list(data["tools"])
    result = data.get("result")
    if isinstance(result, dict) and isinstance(result.get("tools"), list):
        return list(result["tools"])
    return []
