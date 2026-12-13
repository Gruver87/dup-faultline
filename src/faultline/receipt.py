"""Inject receipts — prove a fault actually fired (no phantom chaos)."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional

_lock = threading.Lock()
_seed: Optional[str] = None
_seq: int = 0


def new_experiment_id() -> str:
    return f"fl_{uuid.uuid4().hex[:16]}"


def experiment_id_from_seed(seed: str) -> str:
    """Stable experiment_id for CI replay — still not PASS."""
    raw = hashlib.sha256(f"faultline-seed:{seed}".encode("utf-8")).hexdigest()
    return f"fl_{raw[:16]}"


def set_receipt_seed(seed: Optional[str]) -> None:
    """When set, receipt_id + fired_at_ms become deterministic (CI pack replay)."""
    global _seed, _seq
    with _lock:
        _seed = seed
        _seq = 0


def _next_ids() -> tuple[int, str]:
    """Return (fired_at_ms, receipt_id)."""
    global _seq
    with _lock:
        if not _seed:
            return int(time.time() * 1000), uuid.uuid4().hex[:12]
        _seq += 1
        n = _seq
        base = f"{_seed}:{n}"
        fired = int(hashlib.sha256(f"{base}:t".encode()).hexdigest()[:13], 16) % (10**13)
        rid = hashlib.sha256(f"{base}:r".encode()).hexdigest()[:12]
        return fired, rid


# Persistence label — once ≠ always ≠ seeded intermittent (MCP-Injector spirit)
PERSISTENCE_ONCE = "once"
PERSISTENCE_ALWAYS = "always"
PERSISTENCE_SEEDED = "seeded_intermittent"
ALLOWED_PERSISTENCE = frozenset(
    {PERSISTENCE_ONCE, PERSISTENCE_ALWAYS, PERSISTENCE_SEEDED}
)


@dataclass
class InjectReceipt:
    experiment_id: str
    fault_id: str
    family: str
    target: str
    fired_at_ms: int
    params: Dict[str, Any] = field(default_factory=dict)
    evidence: Dict[str, Any] = field(default_factory=dict)
    receipt_id: str = ""
    persistence: str = PERSISTENCE_ONCE

    def fingerprint(self) -> str:
        body = {
            "experiment_id": self.experiment_id,
            "fault_id": self.fault_id,
            "family": self.family,
            "target": self.target,
            "fired_at_ms": self.fired_at_ms,
            "params": self.params,
            "evidence": self.evidence,
            "receipt_id": self.receipt_id,
            "persistence": self.persistence,
        }
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def as_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["fingerprint"] = self.fingerprint()
        return d


def make_receipt(
    *,
    experiment_id: str,
    fault_id: str,
    family: str,
    target: str,
    params: Optional[Dict[str, Any]] = None,
    evidence: Optional[Dict[str, Any]] = None,
    persistence: str = PERSISTENCE_ONCE,
) -> InjectReceipt:
    fired_at_ms, receipt_id = _next_ids()
    pers = str(persistence or PERSISTENCE_ONCE)
    if pers not in ALLOWED_PERSISTENCE:
        raise ValueError(
            f"persistence {pers!r} not in {sorted(ALLOWED_PERSISTENCE)}"
        )
    return InjectReceipt(
        experiment_id=experiment_id,
        fault_id=fault_id,
        family=family,
        target=target,
        fired_at_ms=fired_at_ms,
        params=dict(params or {}),
        evidence=dict(evidence or {}),
        receipt_id=receipt_id,
        persistence=pers,
    )
