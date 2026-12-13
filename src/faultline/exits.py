"""Exit code contract — litmus-clarity, honesty mapping (never 'passed').

0  clean this run (no SILENT_GREEN) — still not PASS
1  could not proceed (validate/selftest/IO/invariant fail)
2  usage / argparse / refused unsafe input
3  honesty rupture: ≥1 SILENT_GREEN (CI gate, like litmus hypothesis fail)
"""

from __future__ import annotations

from typing import Any, Dict, Mapping

EXIT_CLEAN = 0
EXIT_CANNOT_PROCEED = 1
EXIT_USAGE = 2
EXIT_RUPTURE = 3  # SILENT_GREEN present


def exit_for_suite(suite: Mapping[str, Any]) -> int:
    silent = int((suite.get("summary") or {}).get("silent_green") or 0)
    if silent > 0:
        return EXIT_RUPTURE
    hyp = suite.get("hypotheses") or {}
    if hyp and hyp.get("all_held") is False:
        return EXIT_RUPTURE
    return EXIT_CLEAN


def exit_for_compare(result: Mapping[str, Any]) -> int:
    if result.get("regressed"):
        return EXIT_RUPTURE
    return EXIT_CLEAN


def exit_codes_help() -> Dict[str, str]:
    return {
        "0": "no SILENT_GREEN this run (not PASS)",
        "1": "could not proceed (validate/selftest/error)",
        "2": "usage / refused input",
        "3": "honesty rupture: SILENT_GREEN present (CI fail)",
    }
