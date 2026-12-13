"""SARIF 2.1.0 export — SILENT_GREEN as honesty findings (GitHub code scanning spirit).

Never encodes PASS. ready always false in properties.
"""

from __future__ import annotations

from typing import Any, Dict, List


def export_sarif(suite: Dict[str, Any]) -> Dict[str, Any]:
    cells = suite.get("cells") or []
    results: List[Dict[str, Any]] = []
    for c in cells:
        if c.get("verdict") != "SILENT_GREEN":
            continue
        target = c.get("target") or "?"
        fault = c.get("fault_id") or "?"
        reasons = "; ".join(c.get("reasons") or ["silent green under fault"])
        results.append(
            {
                "ruleId": "faultline/silent-green",
                "level": "error",
                "message": {
                    "text": (
                        f"Honesty rupture: {target}×{fault} painted green under fault. "
                        f"{reasons} Not PASS."
                    )
                },
                "properties": {
                    "verdict": "SILENT_GREEN",
                    "target": target,
                    "fault_id": fault,
                    "landing": c.get("landing"),
                    "ready": False,
                },
            }
        )

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "DUP Faultline",
                        "informationUri": "https://github.com/Gruver87/dup-faultline",
                        "rules": [
                            {
                                "id": "faultline/silent-green",
                                "shortDescription": {
                                    "text": "SILENT_GREEN honesty rupture under injected fault"
                                },
                                "fullDescription": {
                                    "text": (
                                        "Target claimed success / ready / PASS vocabulary "
                                        "while a fault was injected. Fail-closed required. "
                                        "This finding is not a security CVE and not a soak."
                                    )
                                },
                                "defaultConfiguration": {"level": "error"},
                                "properties": {"tags": ["honesty", "fail-closed", "dup-labs"]},
                            }
                        ],
                    }
                },
                "results": results,
                "properties": {
                    "experiment_id": suite.get("experiment_id"),
                    "ready": False,
                    "note": "SARIF maps SILENT_GREEN only — never PASS theatre.",
                },
            }
        ],
    }
