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
        "in_doubt",
        "fail_after",
        "drop_field",
        "notify_dup",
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
    episode: int = 1  # burst: consecutive responses to fault once armed
    drop_field: str = "ok"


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


def _parse_plan_mapping(data: Dict[str, Any]) -> FaultPlan:
    # ChaosMCP / agentchaos nested inject: {type: drop_response, phase: ...}
    raw_rules = data.get("rules") or data.get("faults") or []
    if isinstance(data.get("spec"), dict):
        spec = data["spec"]
        raw_rules = spec.get("rules") or spec.get("faults") or raw_rules
        if data.get("seed") is None and spec.get("seed") is not None:
            data = {**data, "seed": spec.get("seed")}
        if data.get("max_faults") is None and isinstance(spec.get("limits"), dict):
            data = {**data, "max_faults": spec["limits"].get("max_faults")}
    rules: List[FaultRule] = []
    for i, r in enumerate(raw_rules):
        if not isinstance(r, dict):
            raise ValueError(f"rule {i} must be object")
        inj_raw = r.get("inject") or r.get("type") or r.get("kind") or r.get("action") or "drop"
        phase = str(r.get("phase") or "after_upstream")
        if isinstance(inj_raw, dict):
            phase = str(inj_raw.get("phase") or phase)
            inj = str(inj_raw.get("type") or inj_raw.get("kind") or "drop")
        else:
            inj = str(inj_raw)
        # Peer aliases → Faultline kinds
        aliases = {
            "drop_response": "drop",
            "drop_request": "drop_request",
            "truncate_result": "truncate",
            "replace_result": "replace",
            "rpc_error": "error",
            "kill_process": "process_exit",
            "in_doubt": "in_doubt",
            "fail_after": "fail_after",
        }
        inj = aliases.get(inj, inj)
        if inj not in ALLOWED_INJECT:
            raise ValueError(f"rule {i}: unknown inject {inj!r}; known={sorted(ALLOWED_INJECT)}")
        match = r.get("match") if isinstance(r.get("match"), dict) else {}
        tool = str(
            r.get("tool")
            or (match.get("tool") if match else None)
            or r.get("match")
            or "*"
        )
        if tool.startswith("{") or tool == "None":
            tool = "*"
        rules.append(
            FaultRule(
                name=str(r.get("name") or f"rule-{i}"),
                tool=tool if tool != "None" else "*",
                inject=inj,
                occurrence=int(r.get("occurrence") or match.get("occurrence") or 1),
                delay_ms=int(r.get("delay_ms") or r.get("delay") or 0),
                phase=phase,
                episode=int(r.get("episode") or r.get("burst") or r.get("count") or 1),
                drop_field=str(r.get("drop_field") or r.get("field") or "ok"),
            )
        )
    return FaultPlan(
        rules=rules,
        seed=str(data["seed"]) if data.get("seed") is not None else None,
        max_faults=int(data.get("max_faults") or 32),
    )


def load_fault_plan(path: Path) -> FaultPlan:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix in (".toml",):
        try:
            import tomllib
        except ImportError:  # pragma: no cover
            import tomli as tomllib  # type: ignore
        data = tomllib.loads(text)
    elif suffix in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise ValueError(
                "YAML fault plans need PyYAML: pip install pyyaml"
            ) from exc
        loaded = yaml.safe_load(text)
        if not isinstance(loaded, dict):
            raise ValueError("fault plan YAML root must be a mapping")
        data = loaded
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("fault plan root must be object")
    return _parse_plan_mapping(data)


def dump_fault_plan(plan: FaultPlan, path: Path) -> Path:
    """Write minimal TOML reproducer (never PASS)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f'seed = "{plan.seed or "repro"}"',
        f"max_faults = {int(plan.max_faults)}",
        "",
    ]
    for r in plan.rules:
        lines.extend(
            [
                "[[rules]]",
                f'name = "{r.name}"',
                f'tool = "{r.tool}"',
                f'inject = "{r.inject}"',
                f"occurrence = {int(r.occurrence)}",
                f"delay_ms = {int(r.delay_ms)}",
                f'phase = "{r.phase}"',
                "",
            ]
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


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
