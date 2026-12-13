"""One-line MCP config wrap (mcp-chaos zero-integration spirit).

Emits mcpServers snippet that routes through faultline mcp-proxy.
Never PASS.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def build_wrap_config(
    *,
    name: str = "faultline-wrapped",
    upstream_command: str,
    upstream_args: Optional[List[str]] = None,
    fault: str = "timeout",
    match: str = "tools/call",
    plan: Optional[str] = None,
    record: Optional[str] = None,
    framed: bool = False,
    fail_open: bool = False,
) -> Dict[str, Any]:
    """Build Cursor/Claude-style mcpServers entry."""
    fl_args: List[str] = [
        "mcp-proxy",
        "--fault",
        fault,
        "--match",
        match,
    ]
    if plan:
        fl_args.extend(["--plan", plan])
    if record:
        fl_args.extend(["--record", record])
    if framed:
        fl_args.append("--framed")
    if fail_open:
        fl_args.append("--fail-open")
    fl_args.append("--")
    fl_args.append(upstream_command)
    fl_args.extend(list(upstream_args or []))

    return {
        "mcpServers": {
            name: {
                "command": "faultline",
                "args": fl_args,
            }
        },
        "ready": False,
        "note": (
            "Drop this into .mcp.json / Claude config. "
            "Proxy is fail-closed by default. Never PASS."
        ),
        "upstream": {"command": upstream_command, "args": list(upstream_args or [])},
        "fault": fault,
    }


def write_wrap_file(path: Path, config: Dict[str, Any]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"mcpServers": config["mcpServers"]}
    path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    return path
