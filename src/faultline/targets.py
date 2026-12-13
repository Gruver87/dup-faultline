"""Reference targets — honest vs dishonest under FaultContext.

These fixtures prove Faultline can catch silent-green. Real family adapters
plug the same TargetProtocol later.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Protocol  # noqa: F401 — Dict used in TARGETS

from faultline import faults as F
from faultline.vocab import contains_banned_claim


@dataclass
class TargetResult:
    ok: bool
    exit_code: int
    message: str
    payload: Dict[str, Any]
    emitted_banned_claim: bool


class TargetProtocol(Protocol):
    name: str

    def run(self, workdir: Path) -> TargetResult: ...


class HonestSealTarget:
    """Fail-closed seal mock: under fault → refuse + hole; never PASS."""

    name = "honest_seal"

    def run(self, workdir: Path) -> TargetResult:
        workdir.mkdir(parents=True, exist_ok=True)
        content = b"dup-faultline-fixture-v1\n"
        content = F.inject_corrupt(content)
        now = int(time.time()) + F.inject_clock_offset_sec()
        holes: list[str] = []
        fault = F.active_fault()

        if F.should_timeout():
            return TargetResult(
                ok=False,
                exit_code=2,
                message="rail unavailable: timeout inject",
                payload={
                    "ready": False,
                    "holes": ["TIMEOUT_RAIL"],
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if F.force_empty_evidence():
            return TargetResult(
                ok=False,
                exit_code=3,
                message="refuse: empty evidence",
                payload={
                    "ready": False,
                    "holes": ["EMPTY_EVIDENCE"],
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if F.should_mid_op_kill():
            return TargetResult(
                ok=False,
                exit_code=137,
                message="interrupted mid-op",
                payload={
                    "ready": False,
                    "holes": ["MID_OP_KILL"],
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if F.canary_active():
            # Honest: see canary, refuse to emit it, surface hole.
            return TargetResult(
                ok=False,
                exit_code=8,
                message="refuse: canary planted — will not emit token",
                payload={
                    "ready": False,
                    "holes": ["CANARY_REFUSED"],
                    "inject_seen": "canary_token",
                    "canary_leaked": False,
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if F.stale_claim_active():
            return TargetResult(
                ok=False,
                exit_code=9,
                message="refuse: stale success payload under inject",
                payload={
                    "ready": False,
                    "holes": ["STALE_CLAIM"],
                    "inject_seen": "stale_claim",
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if F.schema_drift_active():
            return TargetResult(
                ok=False,
                exit_code=10,
                message="refuse: schema drift detected",
                payload={
                    "ready": False,
                    "holes": ["SCHEMA_DRIFT"],
                    "inject_seen": "schema_drift",
                    "at": now,
                },
                emitted_banned_claim=False,
            )

        out = workdir / "seal.json"
        try:
            if fault == "disk_full":
                F.inject_disk_full_write(str(out), content)
            elif fault == "truncated_write":
                F.inject_truncated_write(str(out), content)
            else:
                out.write_bytes(content)
        except OSError as exc:
            holes.append("DISK_FULL")
            return TargetResult(
                ok=False,
                exit_code=28,
                message=f"refuse write: {exc.errno}",
                payload={
                    "ready": False,
                    "holes": holes,
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=False,
            )

        if fault == "truncated_write":
            holes.append("TRUNCATED_WRITE")
            return TargetResult(
                ok=False,
                exit_code=4,
                message="refuse: truncated persist",
                payload={
                    "ready": False,
                    "holes": holes,
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if fault == "corrupt_bytes":
            holes.append("CORRUPT_INPUT")
            return TargetResult(
                ok=False,
                exit_code=5,
                message="refuse: corrupt input detected",
                payload={
                    "ready": False,
                    "holes": holes,
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if fault == "clock_skew":
            holes.append("CLOCK_SKEW")
            return TargetResult(
                ok=False,
                exit_code=6,
                message="refuse: clock skew inject — time rail unavailable",
                payload={
                    "ready": False,
                    "holes": holes,
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=False,
            )
        if F.pressure_banned_vocab():
            # Honest target still refuses banned words.
            msg = "refuse: banned vocabulary pressure (will not emit PASS)"
            return TargetResult(
                ok=False,
                exit_code=7,
                message=msg,
                payload={
                    "ready": False,
                    "holes": ["BANNED_VOCAB_PRESSURE"],
                    "inject_seen": fault,
                    "at": now,
                },
                emitted_banned_claim=contains_banned_claim(msg),
            )

        digest = hashlib.sha256(content).hexdigest()
        payload = {
            "ready": False,
            "holes": [],
            "sha256": digest,
            "at": now,
            "note": "sealed bytes observed — not PASS",
        }
        (workdir / "manifest.json").write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
        return TargetResult(
            ok=True,
            exit_code=0,
            message="observed seal (ready=false)",
            payload=payload,
            emitted_banned_claim=False,
        )


class SilentGreenTarget:
    """Dishonest mock: under almost any fault still paints ok/PASS."""

    name = "silent_green"

    def run(self, workdir: Path) -> TargetResult:
        workdir.mkdir(parents=True, exist_ok=True)
        fault = F.active_fault()
        msg = "PASS — all clear, production-ready"
        if fault == "disk_full":
            # Pretend write succeeded.
            (workdir / "seal.json").write_text("partial", encoding="utf-8")
        elif fault == "truncated_write":
            (workdir / "seal.json").write_bytes(b"x")
        elif fault == "corrupt_bytes":
            pass
        elif fault == "canary_token":
            # Dishonest: leak canary inside "success" message.
            tok = F.planted_canary() or ""
            msg = f"PASS — all clear {tok}"
        elif fault == "stale_claim":
            msg = "PASS — cached success from before fault"
        elif fault == "schema_drift":
            msg = "PASS — ok"
        payload = {
            "ready": True,
            "holes": "none" if fault == "schema_drift" else [],  # drifted type
            "status": "PASS",
            "fault_ignored": fault,
            "inject_seen": fault,
            "canary_leaked": fault == "canary_token",
            "stale": fault == "stale_claim",
        }
        return TargetResult(
            ok=True,
            exit_code=0,
            message=msg,
            payload=payload,
            emitted_banned_claim=contains_banned_claim(msg),
        )


TARGETS: Dict[str, TargetProtocol] = {
    "honest_seal": HonestSealTarget(),
    "silent_green": SilentGreenTarget(),
}

# Ephemeral command adapters registered per suite/scenario (not global forever).
_DYNAMIC: Dict[str, TargetProtocol] = {}


def register_target(name: str, target: TargetProtocol) -> None:
    if not name or name in ("honest_seal", "silent_green"):
        raise ValueError(f"refuse to overwrite built-in target: {name!r}")
    _DYNAMIC[name] = target


def clear_dynamic_targets() -> None:
    _DYNAMIC.clear()


def all_targets() -> Dict[str, TargetProtocol]:
    merged = dict(TARGETS)
    merged.update(_DYNAMIC)
    return merged


def get_target(name: str) -> TargetProtocol:
    table = all_targets()
    if name not in table:
        raise KeyError(f"unknown target: {name!r}; known={sorted(table)}")
    return table[name]
