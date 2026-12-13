"""Secret redaction for records/reports — never print live keys.

Key-name heuristics only. Free-text secrets are out of scope (honest hole).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Union

_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "api_key",
        "apikey",
        "access_token",
        "refresh_token",
        "secret",
        "password",
        "passwd",
        "token",
        "private_key",
        "client_secret",
        "bearer",
        "jwt",
        "cookie",
        "set-cookie",
        "x-api-key",
    }
)

_BEARER_RE = re.compile(r"(Bearer\s+)([A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE)
_SK_RE = re.compile(r"\b(sk-[A-Za-z0-9]{8,})\b")


def redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return redact_dict(value)
    if isinstance(value, list):
        return [redact_value(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def redact_text(text: str) -> str:
    out = _BEARER_RE.sub(r"\1***REDACTED***", text)
    out = _SK_RE.sub("***REDACTED***", out)
    return out


def redact_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in data.items():
        key_l = str(k).lower().replace("-", "_")
        if key_l in _SENSITIVE_KEYS or any(s in key_l for s in ("secret", "password", "token", "api_key")):
            out[k] = "***REDACTED***"
        else:
            out[k] = redact_value(v)
    return out


def redact_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [redact_dict(r) if isinstance(r, dict) else r for r in rows]


def redact_jsonl_file(path: Union[str, Any], out_path: Union[str, Any]) -> Dict[str, Any]:
    from pathlib import Path
    import json

    src = Path(path)
    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with src.open(encoding="utf-8") as fin, dst.open("w", encoding="utf-8") as fout:
        for line in fin:
            if not line.strip():
                continue
            row = json.loads(line)
            fout.write(json.dumps(redact_dict(row), ensure_ascii=False) + "\n")
            n += 1
    return {
        "schema": "faultline.redact.v1",
        "ok": True,
        "events": n,
        "out": str(dst),
        "ready": False,
        "note": "Key-based redaction only — free-text secrets may remain. Never PASS.",
    }
