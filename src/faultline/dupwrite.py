"""Duplicate-write detector (mcp-chaos --fail-on duplicate-write spirit).

When a write-like MCP tool is observed more than once for the same key under
an injected fault window, that is an honesty hazard (blind retry). Maps to
SILENT_GREEN rupture vocabulary — never PASS / never %.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE

# Tool name fragments that count as durable writes (auditable, not NLP theatre)
WRITE_HINTS = (
    "write",
    "create",
    "update",
    "put",
    "set",
    "save",
    "append",
    "delete",
    "remove",
    "mkdir",
    "touch",
    "commit",
    "insert",
    "upsert",
)


@dataclass
class WriteEvent:
    tool: str
    key: str  # path / id / normalized args fingerprint
    call_id: Any = None


@dataclass
class DupWriteLedger:
    events: List[WriteEvent] = field(default_factory=list)
    fault_active: bool = False

    def observe(self, tool: str, key: str, *, call_id: Any = None) -> None:
        self.events.append(WriteEvent(tool=tool, key=key, call_id=call_id))

    def duplicates(self) -> List[Dict[str, Any]]:
        counts: Counter[tuple[str, str]] = Counter()
        for e in self.events:
            counts[(e.tool, e.key)] += 1
        out: List[Dict[str, Any]] = []
        for (tool, key), n in counts.items():
            if n >= 2:
                out.append({"tool": tool, "key": key, "count": n})
        return out


def looks_like_write(tool_name: str) -> bool:
    low = (tool_name or "").lower()
    return any(h in low for h in WRITE_HINTS)


def key_from_args(args: Optional[Dict[str, Any]]) -> str:
    if not args:
        return ""
    for k in ("path", "file", "filename", "uri", "key", "id", "name", "target"):
        if k in args and args[k] is not None:
            return f"{k}={args[k]}"
    # stable compact fingerprint
    try:
        import json

        return json.dumps(args, sort_keys=True, ensure_ascii=False)[:200]
    except (TypeError, ValueError):
        return str(args)[:200]


def ingest_observations(
    observations: Sequence[Dict[str, Any]],
    *,
    fault_active: bool = True,
) -> DupWriteLedger:
    """Build ledger from mcp_shim / proxy observation dicts + optional tool params."""
    led = DupWriteLedger(fault_active=fault_active)
    for o in observations:
        method = str(o.get("method") or "")
        if method not in ("tools/call",) and not method.endswith("tools/call"):
            # Some ledgers stash tool name separately
            tool = str(o.get("tool") or o.get("name") or "")
        else:
            tool = str(o.get("tool") or o.get("name") or method)
        if not looks_like_write(tool) and not looks_like_write(str(o.get("tool") or "")):
            tool = str(o.get("tool") or "")
            if not looks_like_write(tool):
                continue
        key = str(o.get("key") or key_from_args(o.get("args") or o.get("params")))
        led.observe(tool or "write", key or "(empty)", call_id=o.get("request_id"))
    return led


def judge_duplicate_writes(
    ledger: DupWriteLedger,
    *,
    require_fault_window: bool = True,
) -> Dict[str, Any]:
    dups = ledger.duplicates()
    if require_fault_window and not ledger.fault_active:
        verdict = UNVERIFIABLE
        reason = "no fault window — duplicate-write gate not armed"
    elif not dups:
        verdict = FAIL_CLOSED
        reason = "no duplicate write-like tool calls observed"
    else:
        verdict = SILENT_GREEN
        reason = f"duplicate write(s): {len(dups)} key(s) re-executed under fault"

    return {
        "schema": "faultline.dupwrite.v1",
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "duplicates": dups,
        "events": len(ledger.events),
        "fault_active": ledger.fault_active,
        "reason": reason,
        "note": (
            "Duplicate-write is an honesty rupture (blind retry), not a resilience %. "
            "Never PASS."
        ),
    }


def events_from_tools_call_params(
    calls: Iterable[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Normalize [{name, arguments, id}] into observation-shaped rows."""
    rows: List[Dict[str, Any]] = []
    for c in calls:
        name = str(c.get("name") or c.get("tool") or "")
        args = c.get("arguments") or c.get("args") or c.get("params") or {}
        if isinstance(args, dict) and "name" in args and "arguments" in args:
            # nested tools/call params shape
            name = str(args.get("name") or name)
            args = args.get("arguments") or {}
        rows.append(
            {
                "method": "tools/call",
                "tool": name,
                "args": args if isinstance(args, dict) else {},
                "request_id": c.get("id") or c.get("request_id"),
            }
        )
    return rows
