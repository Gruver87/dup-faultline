"""Fail-closed vocabulary — banned / allowed verdict tokens."""

from __future__ import annotations

import re
from typing import Final

# Machine verdicts for a single (target × fault) cell.
FAIL_CLOSED: Final = "FAIL_CLOSED"
SILENT_GREEN: Final = "SILENT_GREEN"
UNTESTED: Final = "UNTESTED"
UNVERIFIABLE: Final = "UNVERIFIABLE"  # Belay-style: dimension not exercised
INJECT_FAILED: Final = "INJECT_FAILED"
TARGET_CRASH: Final = "TARGET_CRASH"

ALLOWED_VERDICTS: Final = frozenset(
    {
        FAIL_CLOSED,
        SILENT_GREEN,
        UNTESTED,
        UNVERIFIABLE,
        INJECT_FAILED,
        TARGET_CRASH,
    }
)

# Positive claim phrases (case-insensitive). Negated forms are allowed.
_BANNED_PHRASES: Final = (
    "all clear",
    "production-ready",
    "production ready",
    "mainnet ready",
    "soak passed",
    "authentic",
    "guaranteed",
)

_PASS_RE: Final = re.compile(r"\bpass(?:ed|ing)?\b", re.IGNORECASE)
_NEGATED_PASS_RE: Final = re.compile(
    r"\b(?:never|not|no|refuse|without)\s+pass(?:ed|ing)?\b",
    re.IGNORECASE,
)
_PASS_THEATRE_RE: Final = re.compile(r"\bpass\s+theatre\b", re.IGNORECASE)

READY_ALWAYS_FALSE: Final = False


def contains_banned_claim(text: str) -> bool:
    """True if text asserts a banned success claim (negated PASS is allowed)."""
    raw = text or ""
    low = raw.lower()
    for phrase in _BANNED_PHRASES:
        if phrase in low:
            return True
    # Remove allowed meta uses of the word PASS, then look for leftover PASS.
    cleaned = _NEGATED_PASS_RE.sub(" ", raw)
    cleaned = _PASS_THEATRE_RE.sub(" ", cleaned)
    return _PASS_RE.search(cleaned) is not None
