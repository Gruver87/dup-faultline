"""Hash hotpath — pure Python default; optional Rust `faultline_native` if built.

Never silent-swap on unexpected native failure: only miss/import → hashlib.
If native is importable but returns garbage → raise (fail-closed).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Optional, Tuple


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _native_sha256_hex(text: str) -> Optional[str]:
    try:
        import faultline_native  # type: ignore
    except ImportError:
        return None
    dig = faultline_native.sha256_hex(text)
    if not isinstance(dig, str) or len(dig) != 64:
        raise RuntimeError(
            "faultline_native.sha256_hex returned invalid digest — refuse silent fallback"
        )
    return dig


def sha256_canonical(obj: Any) -> Tuple[str, str]:
    """Return (hex_digest, backend)."""
    text = _canonical(obj)
    native = _native_sha256_hex(text)
    if native is not None:
        return native, "faultline_native"
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), "python_hashlib"


def sha256_text(text: str) -> Tuple[str, str]:
    native = _native_sha256_hex(text)
    if native is not None:
        return native, "faultline_native"
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), "python_hashlib"


def chain_tip(entries: list) -> Tuple[str, str]:
    """Hash-chain tip over list of dicts; returns (tip, backend)."""
    prev = None
    backend = "python_hashlib"
    for i, e in enumerate(entries):
        body: Dict[str, Any] = {"i": i, "prev": prev, **dict(e)}
        dig, backend = sha256_canonical(body)
        prev = dig
    return str(prev or ""), backend
