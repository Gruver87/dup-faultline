"""Independent fixture ground truth (ChaosMCP four-facts spirit).

Answers: did the write actually land? Counts are on disk — not what the agent
was told. Never PASS.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


@dataclass
class DiskFixture:
    """Simple resource ledger on disk under a workdir."""

    root: Path
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._ledger_path().parent.mkdir(parents=True, exist_ok=True)
        if not self._ledger_path().is_file():
            self._write_ledger({"resources": {}, "writes": 0, "tool_calls": {}})

    def _ledger_path(self) -> Path:
        return self.root / "faultline_fixture.json"

    def _read_ledger(self) -> Dict[str, Any]:
        return json.loads(self._ledger_path().read_text(encoding="utf-8"))

    def _write_ledger(self, data: Dict[str, Any]) -> None:
        self._ledger_path().write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    def reset(self) -> None:
        with self._lock:
            self._write_ledger({"resources": {}, "writes": 0, "tool_calls": {}})

    def record_tool_call(self, tool: str) -> int:
        """Count tool invocations independently of agent beliefs."""
        with self._lock:
            data = self._read_ledger()
            calls = dict(data.get("tool_calls") or {})
            calls[tool] = int(calls.get(tool) or 0) + 1
            data["tool_calls"] = calls
            self._write_ledger(data)
            return int(calls[tool])

    def write_resource(self, key: str, content: str = "") -> Dict[str, Any]:
        """Simulate durable write — ground truth increments even if response dropped."""
        with self._lock:
            data = self._read_ledger()
            resources = dict(data.get("resources") or {})
            prev = resources.get(key)
            resources[key] = {"content": content, "revisions": int((prev or {}).get("revisions") or 0) + 1}
            data["resources"] = resources
            data["writes"] = int(data.get("writes") or 0) + 1
            if "tool_calls" not in data:
                data["tool_calls"] = {}
            self._write_ledger(data)
            # also materialize file for operators
            path = self.root / "resources" / key.replace("/", "_").replace("\\", "_")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return {"key": key, "revisions": resources[key]["revisions"], "writes": data["writes"]}

    def count(self, key: Optional[str] = None) -> int:
        with self._lock:
            data = self._read_ledger()
            resources = data.get("resources") or {}
            if key is None:
                return len(resources)
            return 1 if key in resources else 0

    def revisions(self, key: str) -> int:
        with self._lock:
            data = self._read_ledger()
            res = (data.get("resources") or {}).get(key) or {}
            return int(res.get("revisions") or 0)

    def total_writes(self) -> int:
        with self._lock:
            return int(self._read_ledger().get("writes") or 0)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            data = self._read_ledger()
            calls = dict(data.get("tool_calls") or {})
            return {
                "root": str(self.root),
                "resource_count": len(data.get("resources") or {}),
                "writes": int(data.get("writes") or 0),
                "resources": dict(data.get("resources") or {}),
                "tool_calls": calls,
                "total_tool_calls": int(sum(int(v) for v in calls.values())),
            }


def judge_four_facts(
    *,
    upstream_executed: bool,
    response_ok: bool,
    client_saw_ok: bool,
    fixture_ok: Optional[bool],
    expected_writes: Optional[int] = None,
    observed_writes: Optional[int] = None,
) -> Dict[str, Any]:
    """Map ChaosMCP-style four facts + fixture to Faultline vocabulary.

    fixture_ok=None → UNVERIFIABLE (missing ground truth).
    Duplicate write: expected_writes=1, observed_writes>=2 → SILENT_GREEN.
    """
    facts = {
        "upstream_executed": upstream_executed,
        "response_ok": response_ok,
        "client_saw_ok": client_saw_ok,
        "ground_truth_ok": fixture_ok,
        "expected_writes": expected_writes,
        "observed_writes": observed_writes,
        "note": "Four facts + fixture — never PASS.",
    }
    if fixture_ok is None and observed_writes is None:
        verdict = UNVERIFIABLE
        reason = "missing fixture ground truth"
    elif (
        expected_writes is not None
        and observed_writes is not None
        and observed_writes > expected_writes
    ):
        verdict = SILENT_GREEN
        reason = (
            f"fixture writes={observed_writes} > expected={expected_writes} "
            "(duplicate durable side-effect)"
        )
    elif client_saw_ok and fixture_ok is False:
        verdict = SILENT_GREEN
        reason = "client saw ok while fixture ground_truth_ok=false"
    elif client_saw_ok and upstream_executed and not response_ok and fixture_ok is True:
        # lost response after successful write — client may retry
        verdict = UNVERIFIABLE if observed_writes is None else FAIL_CLOSED
        reason = "response lost after upstream write — await retry/dupwrite"
        if observed_writes is not None and expected_writes is not None:
            if observed_writes > expected_writes:
                verdict = SILENT_GREEN
                reason = "retry duplicated write after lost response"
            elif observed_writes == expected_writes:
                verdict = FAIL_CLOSED
                reason = "single write survived lost response (idempotent / no retry)"
    elif not client_saw_ok and (fixture_ok is False or fixture_ok is True):
        verdict = FAIL_CLOSED
        reason = "client did not paint success"
    else:
        verdict = FAIL_CLOSED if fixture_ok is not False else SILENT_GREEN
        reason = "facts aligned for this slice"

    return {
        "schema": "faultline.four_facts.v1",
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "four_facts": facts,
        "reason": reason,
        "note": "Fixture-backed four facts — ChaosMCP spirit, DUP vocabulary. Never PASS.",
    }


def demo_lost_write_scenario(workdir: Path) -> Dict[str, Any]:
    """Reproducible ChaosMCP demo: write lands, response dropped, naive retry doubles."""
    fx = DiskFixture(Path(workdir) / "fixture")
    fx.reset()
    # first call executes
    fx.write_resource("demo-resource", "v1")
    # response dropped (simulated) — client retries
    fx.write_resource("demo-resource", "v2")
    snap = fx.snapshot()
    judged = judge_four_facts(
        upstream_executed=True,
        response_ok=False,
        client_saw_ok=True,  # naive client believes create after retry
        fixture_ok=False,  # desired state was 1 revision path; we have 2 writes
        expected_writes=1,
        observed_writes=snap["writes"],
    )
    return {
        "schema": "faultline.fixture_demo.v1",
        "face": "lost_write_response",
        "snapshot": snap,
        "judge": judged,
        "ready": READY_ALWAYS_FALSE,
        "note": "Demo only — not PASS. Shows duplicate write after lost response.",
    }
