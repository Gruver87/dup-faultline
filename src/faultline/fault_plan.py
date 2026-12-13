"""Declarative fault plan (ChaosMCP scenario / mcp-chaos faults.yaml spirit).

Rules match tool name + occurrence. Never PASS.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


ALLOWED_INJECT = frozenset(
    {
        "none",
        "drop",
        "drop_request",
        "delay",
        "corrupt",
        "error",
        "empty",
        "duplicate",
        "rate_limit",
        "reorder",
        "timeout",
        "truncate",
        "replace",
        "jitter",
        "tool_error",
        "process_exit",
    }
)


@dataclass
class FaultRule:
    name: str
    tool: str  # glob-ish: exact or "*" 
    inject: str
    occurrence: int = 1  # 1-based which matching call arms the fault
    delay_ms: int = 0
    phase: str = "after_upstream"  # after_upstream | before_upstream (honesty note)


@dataclass
class FaultPlan:
    rules: List[FaultRule]
    seed: Optional[str] = None
    max_faults: int = 32

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema": "faultline.plan.v1",
            "seed": self.seed,
            "max_faults": self.max_faults,
            "rules": [asdict(r) for r in self.rules],
            "ready": False,
            "note": "Declarative honesty faults — never PASS.",
        }


class PlanArmer:
    """Tracks occurrences and returns inject kind for the N-th matching tool call."""

    def __init__(self, plan: FaultPlan) -> None:
        self.plan = plan
        self._counts: Dict[str, int] = {}
        self._fired = 0

    def on_tools_call(self, tool_name: str) -> Optional[FaultRule]:
        """Increment every matching rule; return first whose occurrence hits now."""
        if self._fired >= self.plan.max_faults:
            return None
        tool_name = tool_name or ""
        hit: Optional[FaultRule] = None
        for rule in self.plan.rules:
            if rule.inject == "none":
                continue
            if rule.tool != "*" and rule.tool != tool_name and not tool_name.endswith(
                rule.tool
            ):
                if rule.tool not in tool_name:
                    continue
            if rule.inject not in ALLOWED_INJECT:
                raise ValueError(f"unknown inject {rule.inject!r}")
            key = f"{rule.name}:{rule.tool}"
            self._counts[key] = self._counts.get(key, 0) + 1
            if hit is None and self._counts[key] == int(rule.occurrence):
                hit = rule
        if hit is not None:
            self._fired += 1
        return hit


def load_fault_plan(path: Path) -> FaultPlan:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".toml",):
        try:
            import tomllib
        except ImportError:  # pragma: no cover
            import tomli as tomllib  # type: ignore
        data = tomllib.loads(text)
    else:
        data = json.loads(text)
    raw_rules = data.get("rules") or data.get("faults") or []
    rules: List[FaultRule] = []
    for i, r in enumerate(raw_rules):
        if not isinstance(r, dict):
            raise ValueError(f"rule {i} must be object")
        inj = str(r.get("inject") or r.get("type") or r.get("kind") or "drop")
        if inj not in ALLOWED_INJECT:
            raise ValueError(f"rule {i}: unknown inject {inj!r}; known={sorted(ALLOWED_INJECT)}")
        rules.append(
            FaultRule(
                name=str(r.get("name") or f"rule-{i}"),
                tool=str(r.get("tool") or r.get("match") or "*"),
                inject=inj,
                occurrence=int(r.get("occurrence") or 1),
                delay_ms=int(r.get("delay_ms") or r.get("delay") or 0),
                phase=str(r.get("phase") or "after_upstream"),
            )
        )
    return FaultPlan(
        rules=rules,
        seed=str(data["seed"]) if data.get("seed") is not None else None,
        max_faults=int(data.get("max_faults") or 32),
    )


def validate_fault_plan(plan: FaultPlan) -> Dict[str, Any]:
    holes: List[str] = []
    if not plan.rules:
        holes.append("EMPTY_RULES")
    for r in plan.rules:
        if r.inject not in ALLOWED_INJECT:
            holes.append(f"BAD_INJECT:{r.name}")
        if r.occurrence < 1:
            holes.append(f"BAD_OCCURRENCE:{r.name}")
        if r.phase not in ("after_upstream", "before_upstream"):
            holes.append(f"BAD_PHASE:{r.name}")
    return {
        "ok": len(holes) == 0,
        "holes": holes,
        "rules": len(plan.rules),
        "ready": False,
        "note": "Plan validate — not PASS.",
    }
