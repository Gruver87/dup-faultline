"""Seed-scan for unique honesty rupture classes (agentchaos fuzz spirit).

Deterministic probe over seed strings. Never PASS / never %.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List

from faultline.fault_plan import FaultPlan, FaultRule, load_fault_plan
from faultline.shrink import probe_lost_write_under_rules, shrink_rules
from faultline.vocab import READY_ALWAYS_FALSE


def _seed_pick(rules: List[FaultRule], seed: str) -> List[FaultRule]:
    """Deterministically subset rules from seed (at least one write-ish if present)."""
    if not rules:
        return []
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    n = 1 + (int(digest[:4], 16) % max(1, len(rules)))
    order = sorted(
        range(len(rules)),
        key=lambda i: hashlib.sha256(f"{seed}:{i}".encode()).hexdigest(),
    )
    picked = [rules[i] for i in order[:n]]
    return picked


def fuzz_seeds(
    plan: FaultPlan,
    *,
    seeds: int = 16,
    seed_prefix: str = "fl",
    shrink: bool = True,
) -> Dict[str, Any]:
    classes: Dict[str, Dict[str, Any]] = {}
    for i in range(max(1, int(seeds))):
        s = f"{seed_prefix}-{i}"
        subset = _seed_pick(list(plan.rules), s)
        ruptures = probe_lost_write_under_rules(subset)
        key = ",".join(sorted(r.inject for r in subset)) or "(empty)"
        if not ruptures:
            continue
        kept = (
            shrink_rules(subset, probe_lost_write_under_rules, strategy="greedy")
            if shrink
            else subset
        )
        class_key = ",".join(sorted(r.inject for r in kept)) or key
        entry = classes.setdefault(
            class_key,
            {
                "injects": class_key.split(","),
                "seeds": [],
                "minimal_rules": [r.name for r in kept],
            },
        )
        entry["seeds"].append(s)

    return {
        "schema": "faultline.fuzz_seeds.v1",
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "seeds_tried": int(seeds),
        "rupture_classes": len(classes),
        "classes": list(classes.values()),
        "note": "Unique honesty rupture classes — not PASS, not soak, no %.",
    }


def fuzz_plan_file(
    plan_path: Path,
    *,
    seeds: int = 16,
    seed_prefix: str = "fl",
    shrink: bool = True,
) -> Dict[str, Any]:
    plan = load_fault_plan(Path(plan_path))
    return fuzz_seeds(plan, seeds=seeds, seed_prefix=seed_prefix, shrink=shrink)
