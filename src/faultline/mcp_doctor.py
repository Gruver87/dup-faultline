"""MCP config doctor (mcp-chaos doctor spirit) — honesty holes, never PASS.

Scans Claude/Cursor-style MCP JSON for launch collisions and missing commands.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Union

from faultline.vocab import READY_ALWAYS_FALSE


def _load_mcp_config(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "mcpServers" in data:
        return dict(data["mcpServers"] or {})
    if "servers" in data:
        return dict(data["servers"] or {})
    # bare map of name → config
    return dict(data)


def doctor_mcp_config(
    path: Union[str, Path],
    *,
    check_commands: bool = True,
) -> Dict[str, Any]:
    path = Path(path)
    holes: List[str] = []
    warnings: List[str] = []
    servers: Dict[str, Any] = {}
    if not path.is_file():
        return {
            "schema": "faultline.mcp_doctor.v1",
            "ok": False,
            "ready": READY_ALWAYS_FALSE,
            "path": str(path),
            "holes": ["MISSING_MCP_CONFIG"],
            "warnings": [],
            "servers": 0,
            "exit_hint": 1,
            "note": "MCP doctor — missing config. Never PASS.",
        }
    try:
        servers = _load_mcp_config(path)
    except (json.JSONDecodeError, OSError, TypeError) as exc:
        return {
            "schema": "faultline.mcp_doctor.v1",
            "ok": False,
            "ready": READY_ALWAYS_FALSE,
            "path": str(path),
            "holes": [f"INVALID_MCP_JSON:{type(exc).__name__}"],
            "warnings": [],
            "servers": 0,
            "exit_hint": 1,
            "note": "MCP doctor — invalid JSON. Never PASS.",
        }

    # Tool/command collision: same command+args fingerprint under two names
    fingerprints: Dict[str, List[str]] = {}
    for name, cfg in servers.items():
        if not isinstance(cfg, dict):
            holes.append(f"BAD_SERVER_SHAPE:{name}")
            continue
        cmd = cfg.get("command") or cfg.get("url") or ""
        args = cfg.get("args") or []
        if not cmd and not cfg.get("url"):
            holes.append(f"MISSING_COMMAND:{name}")
        fp = f"{cmd}|{' '.join(str(a) for a in args)}"
        fingerprints.setdefault(fp, []).append(str(name))
        if check_commands and cmd and not str(cmd).startswith(("http://", "https://")):
            # Only check basename presence on PATH for local commands
            base = str(cmd).split()[0] if cmd else ""
            if base and shutil.which(base) is None and not Path(base).exists():
                warnings.append(f"COMMAND_NOT_ON_PATH:{name}:{base}")

    for fp, names in fingerprints.items():
        if len(names) > 1 and fp not in ("|",):
            holes.append(f"SERVER_FINGERPRINT_COLLISION:{','.join(sorted(names))}")

    # Duplicate logical names (shouldn't happen in JSON object — but nested)
    if len(servers) == 0:
        warnings.append("EMPTY_MCP_SERVERS")

    ok = len(holes) == 0
    return {
        "schema": "faultline.mcp_doctor.v1",
        "ok": ok,
        "ready": READY_ALWAYS_FALSE,
        "path": str(path),
        "servers": len(servers),
        "server_names": sorted(servers.keys()),
        "holes": holes,
        "warnings": warnings,
        "exit_hint": 0 if ok else 1,
        "note": (
            "MCP doctor maps config collisions/missing cmds to holes — "
            "not a launch audit, never PASS / never soak."
        ),
    }
