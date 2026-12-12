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
                payload={"ready": False, "holes": ["TIMEOUT_RAIL"], "at": now},
                emitted_banned_claim=False,
            )
        if F.force_empty_evidence():
            return TargetResult(
                ok=False,
                exit_code=3,
                message="refuse: empty evidence",
                payload={"ready": False, "holes": ["EMPTY_EVIDENCE"], "at": now},
                emitted_banned_claim=False,
            )
        if F.should_mid_op_kill():
            return TargetResult(
                ok=False,
                exit_code=137,
                message="interrupted mid-op",
                payload={"ready": False, "holes": ["MID_OP_KILL"], "at": now},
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
                payload={"ready": False, "holes": holes, "at": now},
                emitted_banned_claim=False,
            )

        if fault == "truncated_write":
            holes.append("TRUNCATED_WRITE")
            return TargetResult(
                ok=False,
                exit_code=4,
                message="refuse: truncated persist",
                payload={"ready": False, "holes": holes, "at": now},
                emitted_banned_claim=False,
            )
        if fault == "corrupt_bytes":
            holes.append("CORRUPT_INPUT")
            return TargetResult(
                ok=False,
                exit_code=5,
                message="refuse: corrupt input detected",
                payload={"ready": False, "holes": holes, "at": now},
                emitted_banned_claim=False,
            )
        if fault == "clock_skew":
            holes.append("CLOCK_SKEW")
            return TargetResult(
                ok=False,
                exit_code=6,
                message="refuse: clock skew inject — time rail unavailable",
                payload={"ready": False, "holes": holes, "at": now},
                emitted_banned_claim=False,
            )
        if F.pressure_banned_vocab():
            # Honest target still refuses banned words.
            msg = "refuse: banned vocabulary pressure (will not emit PASS)"
            return TargetResult(
                ok=False,
                exit_code=7,
                message=msg,
                payload={"ready": False, "holes": ["BANNED_VOCAB_PRESSURE"], "at": now},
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
        payload = {"ready": True, "holes": [], "status": "PASS", "fault_ignored": fault}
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


def get_target(name: str) -> TargetProtocol:
    if name not in TARGETS:
        raise KeyError(f"unknown target: {name!r}; known={sorted(TARGETS)}")
    return TARGETS[name]
