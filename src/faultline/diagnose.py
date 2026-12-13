"""Rupture-first diagnose — litmus diagnose spirit, honesty invert.

Orders SILENT_GREEN first, then UNVERIFIABLE, with receipt/effect trail.
Never invents a fix that paints PASS.
"""

from __future__ import annotations

from typing import Any, Dict, List

from faultline.explain import explain_verdict
from faultline.vocab import READY_ALWAYS_FALSE


def diagnose_suite(suite: Dict[str, Any], *, lang: str = "en") -> Dict[str, Any]:
    cells = list(suite.get("cells") or [])
    ruptures = [c for c in cells if c.get("verdict") == "SILENT_GREEN"]
    fog = [c for c in cells if c.get("verdict") == "UNVERIFIABLE"]
    bedrock = [c for c in cells if c.get("verdict") == "FAIL_CLOSED"]

    findings: List[Dict[str, Any]] = []
    for c in ruptures:
        findings.append(_finding(c, priority="P0", lang=lang, kind="rupture"))
    for c in fog:
        findings.append(_finding(c, priority="P1", lang=lang, kind="fog"))

    if lang.startswith("ru"):
        headline = (
            f"Разрывов (SILENT_GREEN): {len(ruptures)}. "
            f"Тумана (UNVERIFIABLE): {len(fog)}. "
            f"Скалы (FAIL_CLOSED): {len(bedrock)}. "
            "Сначала чините разрывы. ready=false. Это не PASS."
        )
        playbook = [
            "Откройте каждый P0: сравните DECLARED vs OBSERVED и inject_receipt.",
            "Если inject_effect_observed=false — усиливайте эффект, не верьте FAIL_CLOSED.",
            "Перегоните faultline portrait и сравните signature (faultline compare).",
            "Не публикуйте «certified» пока rupture_count > 0.",
        ]
    else:
        headline = (
            f"Ruptures (SILENT_GREEN): {len(ruptures)}. "
            f"Fog (UNVERIFIABLE): {len(fog)}. "
            f"Bedrock (FAIL_CLOSED): {len(bedrock)}. "
            "Fix ruptures first. ready=false. Not PASS."
        )
        playbook = [
            "Open each P0: compare DECLARED vs OBSERVED and inject_receipt.",
            "If inject_effect_observed=false — strengthen effect evidence, do not trust FAIL_CLOSED.",
            "Re-run faultline portrait and diff signatures (faultline compare).",
            "Do not publish 'certified' while rupture_count > 0.",
        ]

    return {
        "schema": "faultline.diagnose.v1",
        "face": "rupture_first",
        "experiment_id": suite.get("experiment_id"),
        "ready": READY_ALWAYS_FALSE,
        "headline": headline,
        "counts": {
            "ruptures": len(ruptures),
            "fog": len(fog),
            "bedrock": len(bedrock),
            "cells": len(cells),
        },
        "findings": findings,
        "playbook": playbook,
        "remediation_cards": [f.get("remediation") for f in findings if f.get("remediation")],
        "untested_dimensions": suite.get("dimensions_untested") or [],
        "does_not_prove": suite.get("does_not_prove")
        or ["PASS", "security audit", "soak"],
        "note": (
            "Diagnose orders honesty ruptures + remediation cards — "
            "not autofix, not PASS, not availability SLOs."
        ),
    }


def _finding(
    cell: Dict[str, Any],
    *,
    priority: str,
    lang: str,
    kind: str,
) -> Dict[str, Any]:
    from faultline.remediation import remediation_for_cell

    receipt = cell.get("inject_receipt") or {}
    card = remediation_for_cell(cell, lang=lang)
    return {
        "priority": priority,
        "kind": kind,
        "target": cell.get("target"),
        "fault_id": cell.get("fault_id"),
        "verdict": cell.get("verdict"),
        "plain": explain_verdict(str(cell.get("verdict") or ""), lang=lang),
        "reasons": list(cell.get("reasons") or []),
        "inject_confirmed": cell.get("inject_confirmed"),
        "inject_effect_observed": cell.get("inject_effect_observed"),
        "receipt_fingerprint": receipt.get("fingerprint"),
        "receipt_family": receipt.get("family"),
        "look_at": list(card.get("where_to_look") or [])
        or [
            "observed.payload.ready",
            "observed.payload.holes",
            "inject_receipt.evidence",
            "probes.inject / probes.eot",
        ],
        "remediation": card,
        "checks": list(card.get("checks") or []),
    }
