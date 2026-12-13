"""Jepsen / agentchaos-style plan shrink — minimal rule set that still ruptures.

Greedy then optional bisect. Never PASS. Predicate must be deterministic.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from faultline.fault_plan import FaultPlan, FaultRule, dump_fault_plan, load_fault_plan
from faultline.vocab import READY_ALWAYS_FALSE, SILENT_GREEN


StillFails = Callable[[Sequence[FaultRule]], bool]


def shrink_rules(
    rules: Sequence[FaultRule],
    still_fails: StillFails,
    *,
    strategy: str = "greedy",
    max_iter: int = 200,
) -> List[FaultRule]:
    """Return 1-minimal (greedy) or smaller (bisect) subset that still_fails.

    still_fails(subset) True means the honesty rupture still reproduces.
    """
    current = list(rules)
    if not current:
        return []
    if not still_fails(current):
        return list(current)  # nothing to shrink — caller did not fail
    iterations = 0
    if strategy not in ("greedy", "bisect"):
        strategy = "greedy"

    # Drop rules that never needed: try remove one at a time
    changed = True
    while changed and iterations < max_iter:
        changed = False
        i = 0
        while i < len(current) and iterations < max_iter:
            iterations += 1
            candidate = current[:i] + current[i + 1 :]
            if candidate and still_fails(candidate):
                current = candidate
                changed = True
                # do not advance i — next rule shifted into place
            else:
                i += 1

    if strategy == "bisect" and len(current) > 1 and iterations < max_iter:
        current = _bisect(current, still_fails, max_iter - iterations)

    return current


def _bisect(
    rules: List[FaultRule],
    still_fails: StillFails,
    budget: int,
) -> List[FaultRule]:
    """Try halves; keep a failing half when possible."""
    current = list(rules)
    used = 0
    while len(current) > 1 and used < budget:
        mid = len(current) // 2
        left, right = current[:mid], current[mid:]
        used += 1
        if left and still_fails(left):
            current = left
            continue
        used += 1
        if right and still_fails(right):
            current = right
            continue
        break
    return current


def probe_lost_write_under_rules(rules: Sequence[FaultRule]) -> bool:
    """Deterministic probe: drop/in_doubt/timeout after_upstream on a write tool
    → simulate blind retry → SILENT_GREEN on duplicates.

    Returns True if rupture (SILENT_GREEN) still holds — i.e. still_fails.
    """
    from faultline.fixture import DiskFixture
    from faultline.fixture_assert import assert_fixture
    import tempfile

    write_faults = {
        "drop",
        "in_doubt",
        "timeout",
        "fail_after",
    }
    hits = [
        r
        for r in rules
        if r.inject in write_faults
        and r.phase == "after_upstream"
        and (r.tool in ("*", "write_file", "create_resource", "write") or "write" in r.tool)
    ]
    if not hits:
        return False
    with tempfile.TemporaryDirectory(prefix="fl-shrink-") as td:
        fx = DiskFixture(Path(td))
        # first write lands (upstream), response lost → retry writes again
        fx.write_resource("demo", "1")
        fx.record_tool_call("write_file")
        fx.write_resource("demo", "2")
        fx.record_tool_call("write_file")
        result = assert_fixture(
            fx,
            [
                {"type": "no_duplicate_resources", "id": "nodup"},
                {"type": "max_tool_calls", "id": "mtc", "tool": "write_file", "value": 1},
            ],
        )
        return result.get("verdict") == SILENT_GREEN


def shrink_plan(
    plan: FaultPlan,
    *,
    still_fails: Optional[StillFails] = None,
    strategy: str = "greedy",
    max_iter: int = 200,
) -> Dict[str, Any]:
    pred = still_fails or probe_lost_write_under_rules
    original = list(plan.rules)
    if not pred(original):
        return {
            "schema": "faultline.shrink.v1",
            "ok": False,
            "ready": READY_ALWAYS_FALSE,
            "shrunk": False,
            "original_rules": len(original),
            "minimal_rules": len(original),
            "rules": [r.name for r in original],
            "note": "Original plan does not reproduce rupture — nothing to shrink. Not PASS.",
        }
    minimal = shrink_rules(original, pred, strategy=strategy, max_iter=max_iter)
    return {
        "schema": "faultline.shrink.v1",
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "shrunk": len(minimal) < len(original),
        "strategy": strategy,
        "original_rules": len(original),
        "minimal_rules": len(minimal),
        "removed": [r.name for r in original if r not in minimal],
        "kept": [r.name for r in minimal],
        "plan": FaultPlan(
            rules=minimal, seed=plan.seed, max_faults=plan.max_faults
        ).as_dict(),
        "note": "Minimal honesty reproducer — not PASS, not soak.",
    }


def shrink_plan_file(
    plan_path: Path,
    *,
    reproducer: Optional[Path] = None,
    strategy: str = "greedy",
    max_iter: int = 200,
) -> Dict[str, Any]:
    plan = load_fault_plan(Path(plan_path))
    result = shrink_plan(plan, strategy=strategy, max_iter=max_iter)
    if result.get("ok") and reproducer is not None:
        kept_names = set(result.get("kept") or [])
        mini = FaultPlan(
            rules=[r for r in plan.rules if r.name in kept_names],
            seed=plan.seed or "repro",
            max_faults=plan.max_faults,
        )
        # Preserve order from shrink
        order = {n: i for i, n in enumerate(result.get("kept") or [])}
        mini.rules.sort(key=lambda r: order.get(r.name, 0))
        dump_fault_plan(mini, Path(reproducer))
        result["reproducer"] = str(reproducer)
    return result
