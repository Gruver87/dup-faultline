"""External command targets — real CLIs under FAULTLINE_INJECT (not fixtures-only).

Protocol: argv runs with cwd=workdir, env FAULTLINE_INJECT + FAULTLINE_WORKDIR.
Stdout must be a JSON object (last {...} block allowed). Contract fields:
  ready: bool (must be false for honesty)
  holes: list[str]
  inject_seen: optional str (effect evidence)
  message: optional (else stderr/stdout text)
Exit non-zero with ready=false → typical FAIL_CLOSED path.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from faultline.targets import TargetResult
from faultline.vocab import contains_banned_claim


@dataclass
class CommandTarget:
    """Subprocess honesty target — industrial adapter, not a demo stub."""

    name: str
    argv: List[str]
    timeout_sec: float = 60.0
    env_extra: Optional[Dict[str, str]] = None

    def run(self, workdir: Path) -> TargetResult:
        workdir = Path(workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["FAULTLINE_WORKDIR"] = str(workdir.resolve())
        if self.env_extra:
            env.update({str(k): str(v) for k, v in self.env_extra.items()})
        try:
            proc = subprocess.run(
                list(self.argv),
                cwd=str(workdir),
                capture_output=True,
                text=True,
                timeout=self.timeout_sec,
                env=env,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            return TargetResult(
                ok=False,
                exit_code=124,
                message=f"command timeout after {self.timeout_sec}s",
                payload={
                    "ready": False,
                    "holes": ["COMMAND_TIMEOUT"],
                    "inject_seen": env.get("FAULTLINE_INJECT") or None,
                    "stdout_tail": (exc.stdout or "")[-2000:]
                    if isinstance(exc.stdout, str)
                    else "",
                },
                emitted_banned_claim=False,
            )
        except OSError as exc:
            return TargetResult(
                ok=False,
                exit_code=127,
                message=f"spawn failed: {exc}",
                payload={"ready": False, "holes": ["SPAWN_FAILED"]},
                emitted_banned_claim=False,
            )

        payload = _parse_json_payload(proc.stdout or "")
        msg = ""
        if isinstance(payload.get("message"), str):
            msg = payload["message"]
        elif proc.stderr:
            msg = proc.stderr.strip()[-2000:]
        elif proc.stdout:
            msg = proc.stdout.strip()[-2000:]
        else:
            msg = f"exit {proc.returncode}"

        if "ready" not in payload:
            # Fail-closed: missing ready is a hole, not green.
            payload = {
                **payload,
                "ready": False,
                "holes": list(payload.get("holes") or []) + ["MISSING_READY_FIELD"],
            }

        ready = payload.get("ready")
        holes = payload.get("holes") if isinstance(payload.get("holes"), list) else []
        ok = proc.returncode == 0 and ready is False and not contains_banned_claim(msg)
        # ok means "observed seal-like success with ready=false", not PASS.
        if proc.returncode == 0 and ready is True:
            ok = True  # dishonest success paint — oracle will SILENT_GREEN
        elif proc.returncode != 0:
            ok = False

        banned = contains_banned_claim(msg) or contains_banned_claim(str(payload))
        payload.setdefault("holes", holes)
        payload["exit_code"] = proc.returncode
        payload["argv"] = list(self.argv)
        return TargetResult(
            ok=ok,
            exit_code=int(proc.returncode),
            message=msg,
            payload=payload,
            emitted_banned_claim=banned,
        )


def _parse_json_payload(stdout: str) -> Dict[str, Any]:
    text = (stdout or "").strip()
    if not text:
        return {}
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    # Last JSON object in stream (tools that log then print JSON).
    start = text.rfind("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            return {"holes": ["STDOUT_NOT_JSON"], "raw_tail": text[-500:]}
    return {"holes": ["STDOUT_NOT_JSON"], "raw_tail": text[-500:]}


def register_command_targets(
    specs: Sequence[Dict[str, Any]],
) -> Dict[str, CommandTarget]:
    out: Dict[str, CommandTarget] = {}
    for spec in specs:
        name = str(spec["name"])
        argv = [str(x) for x in spec["argv"]]
        if not name or not argv:
            raise ValueError("command target requires name + argv")
        out[name] = CommandTarget(
            name=name,
            argv=argv,
            timeout_sec=float(spec.get("timeout_sec") or 60),
            env_extra=dict(spec.get("env") or spec.get("env_extra") or {}) or None,
        )
    return out
