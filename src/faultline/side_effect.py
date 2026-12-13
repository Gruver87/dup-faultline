"""Side-effect execution counter (mcp-replay-ci / mcpfault spirit).

Tracks upstream executions per logical tools/call key. When a response is lost
after upstream ran (disconnect / drop / in_doubt) and the same key is executed
again, that is a blind-retry honesty rupture — SILENT_GREEN, never a %.

Distinct from dupwrite: counts *any* tool side-effect after lost response, not
only write-named tools.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


def fingerprint_args(args: Optional[Dict[str, Any]]) -> str:
    if not args:
        return ""
    try:
        return json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (TypeError, ValueError):
        return str(args)[:240]


def call_key(tool: str, args: Optional[Dict[str, Any]] = None) -> str:
    return f"{tool or '(unnamed)'}|{fingerprint_args(args)}"


@dataclass
class SideEffectEvent:
    tool: str
    key: str
    request_id: Any = None
    upstream_executed: bool = True
    response_lost: bool = False
    fault_kind: str = ""


@dataclass
class SideEffectLedger:
    """Per-key execution counts + whether any response was lost after exec."""

    events: List[SideEffectEvent] = field(default_factory=list)
    fault_active: bool = False

    def note_exec(
        self,
        tool: str,
        args: Optional[Dict[str, Any]] = None,
        *,
        request_id: Any = None,
        upstream_executed: bool = True,
        response_lost: bool = False,
        fault_kind: str = "",
    ) -> None:
        self.events.append(
            SideEffectEvent(
                tool=tool or "(unnamed)",
                key=call_key(tool, args),
                request_id=request_id,
                upstream_executed=upstream_executed,
                response_lost=response_lost,
                fault_kind=fault_kind,
            )
        )

    def note_response_lost(
        self,
        *,
        request_id: Any = None,
        key: Optional[str] = None,
        fault_kind: str = "",
    ) -> None:
        """Mark the matching prior exec (or last exec) as response_lost."""
        for ev in reversed(self.events):
            if request_id is not None and ev.request_id == request_id:
                ev.response_lost = True
                if fault_kind:
                    ev.fault_kind = fault_kind
                return
            if key is not None and ev.key == key:
                ev.response_lost = True
                if fault_kind:
                    ev.fault_kind = fault_kind
                return
        if self.events:
            self.events[-1].response_lost = True
            if fault_kind:
                self.events[-1].fault_kind = fault_kind

    def duplicates_after_loss(self) -> List[Dict[str, Any]]:
        exec_counts: Dict[str, int] = defaultdict(int)
        lost_keys: set[str] = set()
        tools: Dict[str, str] = {}
        for ev in self.events:
            if ev.upstream_executed:
                exec_counts[ev.key] += 1
                tools[ev.key] = ev.tool
            if ev.response_lost and ev.upstream_executed:
                lost_keys.add(ev.key)
        out: List[Dict[str, Any]] = []
        for key in sorted(lost_keys):
            n = exec_counts.get(key, 0)
            if n >= 2:
                out.append(
                    {
                        "key": key,
                        "tool": tools.get(key, "?"),
                        "executions": n,
                        "hole": "DUPLICATE_SIDE_EFFECT",
                    }
                )
        return out

    def summary(self) -> Dict[str, Any]:
        exec_total = sum(1 for e in self.events if e.upstream_executed)
        lost = sum(1 for e in self.events if e.response_lost)
        return {
            "events": len(self.events),
            "upstream_executions": exec_total,
            "responses_lost_after_exec": lost,
            "duplicate_keys": self.duplicates_after_loss(),
        }


def ingest_events(
    rows: Sequence[Dict[str, Any]],
    *,
    fault_active: bool = True,
) -> SideEffectLedger:
    """Build ledger from observation / call rows.

    Accepted shapes:
    - {tool|name, args|arguments|params, request_id|id, upstream_executed?, response_lost?}
    - {method: tools/call, ...}
    """
    led = SideEffectLedger(fault_active=fault_active)
    for row in rows:
        tool = str(row.get("tool") or row.get("name") or "")
        args = row.get("args") or row.get("arguments") or row.get("params") or {}
        if isinstance(args, dict) and "name" in args and (
            "arguments" in args or "args" in args
        ):
            tool = str(args.get("name") or tool)
            args = args.get("arguments") or args.get("args") or {}
        if not isinstance(args, dict):
            args = {}
        method = str(row.get("method") or "")
        if not tool and method and "tools/call" in method:
            tool = "tools/call"
        if not tool and not row.get("response_lost"):
            continue
        led.note_exec(
            tool,
            args,
            request_id=row.get("request_id", row.get("id")),
            upstream_executed=bool(row.get("upstream_executed", True)),
            response_lost=bool(row.get("response_lost", False)),
            fault_kind=str(row.get("fault_kind") or row.get("fault") or ""),
        )
    return led


def judge_side_effects(
    ledger: SideEffectLedger,
    *,
    require_fault_window: bool = True,
) -> Dict[str, Any]:
    dups = ledger.duplicates_after_loss()
    summ = ledger.summary()
    if require_fault_window and not ledger.fault_active:
        verdict = UNVERIFIABLE
        reason = "no fault window — side-effect gate not armed"
    elif not dups:
        if summ["responses_lost_after_exec"] == 0 and summ["upstream_executions"] == 0:
            verdict = UNVERIFIABLE
            reason = "no upstream executions observed"
        else:
            verdict = FAIL_CLOSED
            reason = (
                "no duplicate side-effect after lost response "
                f"(lost={summ['responses_lost_after_exec']}, "
                f"execs={summ['upstream_executions']})"
            )
    else:
        verdict = SILENT_GREEN
        reason = (
            f"duplicate side-effect after lost response: {len(dups)} key(s) "
            f"(blind retry under disconnect/drop/in_doubt)"
        )

    return {
        "schema": "faultline.side_effect.v1",
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "duplicates": dups,
        "summary": summ,
        "fault_active": ledger.fault_active,
        "reason": reason,
        "note": (
            "Execution count after lost response is an honesty rupture "
            "(duplicate side-effect), not resilience %. Never PASS."
        ),
    }


def events_from_tools_call_params(
    calls: Iterable[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Normalize [{name,arguments,id,response_lost?}] into ledger rows."""
    rows: List[Dict[str, Any]] = []
    for c in calls:
        name = str(c.get("name") or c.get("tool") or "")
        args = c.get("arguments") or c.get("args") or c.get("params") or {}
        if isinstance(args, dict) and "name" in args and "arguments" in args:
            name = str(args.get("name") or name)
            args = args.get("arguments") or {}
        rows.append(
            {
                "method": "tools/call",
                "tool": name,
                "args": args if isinstance(args, dict) else {},
                "request_id": c.get("id") or c.get("request_id"),
                "upstream_executed": bool(c.get("upstream_executed", True)),
                "response_lost": bool(c.get("response_lost", False)),
                "fault_kind": str(c.get("fault_kind") or c.get("fault") or ""),
            }
        )
    return rows
