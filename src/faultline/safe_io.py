"""Refuse writing trails that still contain unredacted secret shapes.

Fail-closed before disk: if heuristic finds live-looking secrets, do not write.
Key-name + Bearer/sk- patterns only — free-text holes remain honest.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Union

from faultline.redact import _BEARER_RE, _SENSITIVE_KEYS, _SK_RE, redact_dict, redact_text
from faultline.vocab import READY_ALWAYS_FALSE

_JWTISH = re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b")


class SecretTrailRefuse(RuntimeError):
    """Raised when a trail would persist unredacted secrets."""


def find_secret_hits(text: str) -> list[str]:
    hits: list[str] = []
    if _BEARER_RE.search(text or ""):
        hits.append("bearer_token")
    if _SK_RE.search(text or ""):
        hits.append("sk_prefix")
    if _JWTISH.search(text or ""):
        hits.append("jwtish")
    # JSON key scan
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        data = None
    if isinstance(data, (dict, list)):
        hits.extend(_scan_obj(data))
    return sorted(set(hits))


def _scan_obj(obj: Any, path: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_l = str(k).lower().replace("-", "_")
            p = f"{path}.{k}" if path else str(k)
            if key_l in _SENSITIVE_KEYS or any(
                s in key_l for s in ("secret", "password", "token", "api_key")
            ):
                if v is not None and str(v) not in ("", "***REDACTED***"):
                    if "***REDACTED***" not in str(v):
                        found.append(f"key:{p}")
            found.extend(_scan_obj(v, p))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.extend(_scan_obj(v, f"{path}[{i}]"))
    elif isinstance(obj, str):
        if _BEARER_RE.search(obj) or _SK_RE.search(obj) or _JWTISH.search(obj):
            found.append(f"text:{path or 'value'}")
    return found


def assert_safe_trail(text: str, *, context: str = "trail") -> None:
    hits = find_secret_hits(text)
    if hits:
        raise SecretTrailRefuse(
            f"refuse write {context}: unredacted secret shapes {hits} — "
            "run faultline redact first; never PASS"
        )


def safe_write_text(
    path: Union[str, Path],
    text: str,
    *,
    context: str = "trail",
    auto_redact: bool = False,
) -> Dict[str, Any]:
    """Write text only if clean (or auto_redact JSON objects)."""
    path = Path(path)
    body = text
    redacted = False
    if auto_redact:
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                body = json.dumps(redact_dict(data), ensure_ascii=False, indent=2) + "\n"
                redacted = True
            elif isinstance(data, list):
                body = (
                    json.dumps(
                        [redact_dict(x) if isinstance(x, dict) else x for x in data],
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n"
                )
                redacted = True
            else:
                body = redact_text(text)
                redacted = True
        except json.JSONDecodeError:
            body = redact_text(text)
            redacted = True
    try:
        assert_safe_trail(body, context=str(path))
    except SecretTrailRefuse as exc:
        return {
            "ok": False,
            "written": False,
            "path": str(path),
            "ready": READY_ALWAYS_FALSE,
            "error": str(exc),
            "note": "Trail not written — fail-closed. Not PASS.",
        }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return {
        "ok": True,
        "written": True,
        "path": str(path),
        "auto_redacted": redacted,
        "ready": READY_ALWAYS_FALSE,
        "note": "Trail written after secret scan — still not PASS.",
    }
