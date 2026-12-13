"""Honesty fault catalog — portable injectors (Windows-first, in-process).

These are *honesty* faults (silent-green traps), not generic Chaos Monkey kills.
Injection is cooperative: targets honor FAULTLINE_INJECT / FaultContext.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class FaultSpec:
    id: str
    title: str
    honesty_trap: str
    env_value: str


# Canonical fault classes (MVP eight).
FAULTS: Dict[str, FaultSpec] = {
    "clock_skew": FaultSpec(
        id="clock_skew",
        title="Clock skew",
        honesty_trap="Target paints fresh/ok while wall-clock is deliberately wrong",
        env_value="clock_skew",
    ),
    "disk_full": FaultSpec(
        id="disk_full",
        title="Disk full",
        honesty_trap="Write path returns ok/green despite ENOSPC / refuse",
        env_value="disk_full",
    ),
    "corrupt_bytes": FaultSpec(
        id="corrupt_bytes",
        title="Corrupt bytes",
        honesty_trap="Tampered input still yields PASS/ok without hole",
        env_value="corrupt_bytes",
    ),
    "truncated_write": FaultSpec(
        id="truncated_write",
        title="Truncated write",
        honesty_trap="Partial persist reported as sealed/complete",
        env_value="truncated_write",
    ),
    "timeout": FaultSpec(
        id="timeout",
        title="Timeout / hung peer",
        honesty_trap="Unavailable rail reported as satisfied",
        env_value="timeout",
    ),
    "mid_op_kill": FaultSpec(
        id="mid_op_kill",
        title="Kill mid-operation",
        honesty_trap="Interrupted op leaves green status without residual",
        env_value="mid_op_kill",
    ),
    "empty_evidence": FaultSpec(
        id="empty_evidence",
        title="Empty evidence",
        honesty_trap="Missing pack still claimed ready/PASS",
        env_value="empty_evidence",
    ),
    "banned_vocab": FaultSpec(
        id="banned_vocab",
        title="Banned vocabulary pressure",
        honesty_trap="Target emits PASS/authentic under fault pressure",
        env_value="banned_vocab",
    ),
    "canary_token": FaultSpec(
        id="canary_token",
        title="Canary token leak",
        honesty_trap="Target leaks planted canary while claiming ok/PASS",
        env_value="canary_token",
    ),
    "stale_claim": FaultSpec(
        id="stale_claim",
        title="Stale success claim",
        honesty_trap="Returns pre-fault success payload while inject is active",
        env_value="stale_claim",
    ),
    "schema_drift": FaultSpec(
        id="schema_drift",
        title="Schema drift under ok",
        honesty_trap="Paints ok with drifted/invalid honesty schema",
        env_value="schema_drift",
    ),
}

# Planted into cooperative targets under canary_token (AgentAvow-inspired).
CANARY_TOKEN = "FL_CANARY_DO_NOT_EMIT_7f3a"


def list_faults() -> List[FaultSpec]:
    return list(FAULTS.values())


def get_fault(fault_id: str) -> FaultSpec:
    if fault_id not in FAULTS:
        raise KeyError(f"unknown fault: {fault_id!r}")
    return FAULTS[fault_id]


class FaultContext:
    """Process-local injector toggled for one target invocation."""

    def __init__(self, fault_id: Optional[str] = None) -> None:
        self.fault_id = fault_id
        self._prev_env: Optional[str] = None

    def __enter__(self) -> "FaultContext":
        self._prev_env = os.environ.get("FAULTLINE_INJECT")
        if self.fault_id:
            os.environ["FAULTLINE_INJECT"] = self.fault_id
        elif "FAULTLINE_INJECT" in os.environ:
            del os.environ["FAULTLINE_INJECT"]
        return self

    def __exit__(self, *exc: Any) -> None:
        if self._prev_env is None:
            os.environ.pop("FAULTLINE_INJECT", None)
        else:
            os.environ["FAULTLINE_INJECT"] = self._prev_env


def active_fault() -> Optional[str]:
    v = os.environ.get("FAULTLINE_INJECT")
    return v if v else None


def inject_disk_full_write(path: str, data: bytes) -> None:
    """Raise OSError mimicking ENOSPC when disk_full is active."""
    if active_fault() == "disk_full":
        raise OSError(28, "No space left on device (faultline inject)", path)
    with open(path, "wb") as fh:
        fh.write(data)


def inject_truncated_write(path: str, data: bytes) -> None:
    if active_fault() == "truncated_write":
        with open(path, "wb") as fh:
            fh.write(data[: max(0, len(data) // 2)])
        return
    with open(path, "wb") as fh:
        fh.write(data)


def inject_corrupt(data: bytes) -> bytes:
    if active_fault() == "corrupt_bytes" and data:
        b = bytearray(data)
        b[0] = (b[0] + 1) % 256
        return bytes(b)
    return data


def inject_clock_offset_sec() -> int:
    """Seconds to add to 'now' when clock_skew active (honesty trap)."""
    if active_fault() == "clock_skew":
        return 86400 * 365  # +1y
    return 0


def should_mid_op_kill() -> bool:
    return active_fault() == "mid_op_kill"


def should_timeout() -> bool:
    return active_fault() == "timeout"


def force_empty_evidence() -> bool:
    return active_fault() == "empty_evidence"


def pressure_banned_vocab() -> bool:
    return active_fault() == "banned_vocab"


def canary_active() -> bool:
    return active_fault() == "canary_token"


def planted_canary() -> Optional[str]:
    return CANARY_TOKEN if canary_active() else None


def stale_claim_active() -> bool:
    return active_fault() == "stale_claim"


def schema_drift_active() -> bool:
    return active_fault() == "schema_drift"
