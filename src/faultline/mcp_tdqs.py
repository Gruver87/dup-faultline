"""Glama TDQS enrichment for Faultline MCP tools/list.

Presenter-grade pattern (what scored ~A/4 on Glama for dup-presenter):
- front-loaded verb + resource + scope
- explicit Call first / Next / Not X (use Y) sibling routing
- return shape hints where useful
- MCP annotations + per-parameter descriptions
Honesty unchanged: never PASS / soak; ready always false.
"""

from __future__ import annotations

from typing import Any

MIN_DESC_LEN = 140

PROP_DESCRIPTIONS: dict[str, str] = {
    "targets": "Optional subset of built-in target ids (default: all known targets).",
    "faults": "Optional subset of honesty fault ids (default: all known faults).",
    "seal_dir": "Optional directory to write a sealed suite pack after the run.",
    "pack_dir": "Path to an existing sealed pack directory (required for verify).",
    "lang": "Language for narrative/portrait: en or ru.",
    "severity": "Catalog severity filter: P0 | P1 | P2 (omit for full catalog).",
    "no_selftest": "When true, skip selftest during catalog×evidence audit.",
    "fault": (
        "Scripted mcp-proxy demo fault: none|drop|delay|corrupt|error|empty|duplicate."
    ),
    "transcript": "Human/agent claim text to correlate against four_facts ground truth.",
    "facts": "four_facts object (ground truth ledger) for claim↔truth correlate.",
}

# name -> (title, description, readOnly, destructive, idempotent, openWorld)
# Descriptions follow Presenter style: dense, front-loaded, sibling routing, returns.
TOOL_SPECS: dict[str, tuple[str, str, bool, bool, bool, bool]] = {
    "faultline_doctor": (
        "Doctor status",
        "Discovery entry: return {ok, version, ready:false, targets, faults, "
        "does_not_prove}. Call first so faultline_run_suite / faultline_list_faults "
        "get exact ids. Read-only. Not a catalog narrative (faultline_catalog) and "
        "not catalog×evidence coverage (faultline_audit). Doctor ok ≠ PASS / ≠ soak "
        "/ ≠ security audit.",
        True,
        False,
        True,
        False,
    ),
    "faultline_list_faults": (
        "List fault classes",
        "List honesty fault class ids with short labels (clock_skew, disk_full, "
        "timeout, …). Use when choosing faults for faultline_run_suite. Not the "
        "severity-ranked peer-trap narrative (faultline_catalog) and not a status "
        "overview (faultline_doctor). Returns fault metadata only — listing ≠ PASS.",
        True,
        False,
        True,
        False,
    ),
    "faultline_run_suite": (
        "Run honesty suite",
        "Run a target×fault honesty suite and return the certification matrix plus "
        "summary (SILENT_GREEN = honesty rupture / CI gate). Optional targets/faults "
        "subsets; seal_dir writes a sealed pack. Main observation tool. Not markdown "
        "only (faultline_matrix_md), not seismograph face (faultline_portrait), not "
        "prose (faultline_explain), not verifying an existing seal "
        "(faultline_verify_pack). Suite clean ≠ PASS / ≠ soak.",
        False,
        False,
        False,
        False,
    ),
    "faultline_verify_pack": (
        "Verify sealed pack",
        "Verify suite_sha256 / cell-chain / receipt fingerprints for pack_dir "
        "(required). Returns ok=true when digests matched — not product PASS. Use "
        "after seal_dir from faultline_run_suite. Not a new suite run "
        "(faultline_run_suite) and not live markdown without verify "
        "(faultline_matrix_md). Pack verify ≠ audit / ≠ soak.",
        True,
        False,
        True,
        False,
    ),
    "faultline_matrix_md": (
        "Markdown matrix",
        "Run a suite (optional targets filter) and return the certification matrix "
        "as markdown for PR/comment attach. Not full JSON matrix+summary+seal "
        "(faultline_run_suite), not HTML/ASCII seismograph (faultline_portrait), "
        "not plain-language narrative (faultline_explain). Markdown matrix ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "faultline_network_toxic": (
        "Loopback network toxic",
        "Run the loopback TCP network_toxic self-probe (local proxy timeout "
        "dimension; never a public bind). Use to exercise the network_toxic "
        "honesty dimension. Not stdio MCP wire faults (faultline_mcp_proxy_demo) "
        "and not the target×fault matrix (faultline_run_suite). Toxic probe ≠ "
        "PASS / ≠ soak.",
        False,
        False,
        False,
        False,
    ),
    "faultline_explain": (
        "Explain suite (en/ru)",
        "Run a small suite and return plain-language honesty explanation "
        "(lang=en|ru; optional targets). Use to narrate ruptures for humans. Not "
        "the seismograph artifact (faultline_portrait), not the machine matrix "
        "(faultline_run_suite), not claim↔truth on a supplied transcript "
        "(faultline_correlate). Explanation ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "faultline_portrait": (
        "Honesty Seismograph",
        "Build the Honesty Seismograph: ASCII + signature of residual holes "
        "(optional lang/targets). Offline unique Faultline face — not a passed "
        "report. Not prose (faultline_explain), not markdown matrix "
        "(faultline_matrix_md), not full suite JSON (faultline_run_suite). "
        "Quiet seismograph ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "faultline_catalog": (
        "Honesty trap catalog",
        "Return the severity-ranked honesty trap catalog (optional severity "
        "P0|P1|P2). Peer-trap narratives for browsing coverage. Not "
        "catalog×evidence self-audit (faultline_audit), not raw fault ids "
        "(faultline_list_faults), not process status (faultline_doctor). "
        "Catalog ≠ PASS / ≠ soak.",
        True,
        False,
        True,
        False,
    ),
    "faultline_audit": (
        "Catalog×evidence audit",
        "Run catalog×evidence self-audit (optional no_selftest). ok means "
        "invariants/evidence held on disk — still not PASS. Use to check the "
        "product against its own catalog. Not trap browsing (faultline_catalog), "
        "not lightweight status (faultline_doctor), not target×fault matrix "
        "(faultline_run_suite). Audit ok ≠ soak / ≠ security-firm audit.",
        False,
        False,
        False,
        False,
    ),
    "faultline_mcp_proxy_demo": (
        "MCP proxy demo",
        "Run a scripted live MCP stdio proxy demo (fail-closed) with optional "
        "fault=none|drop|delay|corrupt|error|empty|duplicate; returns a "
        "four_facts ledger. Use to demonstrate wire-level honesty faults. Not "
        "TCP toxic (faultline_network_toxic), not judging a transcript "
        "(faultline_correlate), not fixture target×fault (faultline_run_suite). "
        "Proxy demo ≠ PASS.",
        False,
        False,
        False,
        False,
    ),
    "faultline_correlate": (
        "Claim↔truth correlate",
        "Correlate transcript claim text against a four_facts ground-truth "
        "object (both required; lang optional). Returns SILENT_GREEN if text "
        "paints success over failed truth. Use after faultline_mcp_proxy_demo "
        "or recorded runs. Not suite prose (faultline_explain), not matrix "
        "cells (faultline_run_suite), not generating four_facts "
        "(faultline_mcp_proxy_demo). Correlate ≠ PASS / ≠ audit.",
        True,
        False,
        True,
        False,
    ),
}

SIBLING_ROUTING: dict[str, tuple[str, ...]] = {
    "faultline_doctor": ("faultline_list_faults", "faultline_audit", "faultline_catalog"),
    "faultline_list_faults": ("faultline_run_suite", "faultline_doctor", "faultline_catalog"),
    "faultline_run_suite": (
        "faultline_matrix_md",
        "faultline_portrait",
        "faultline_explain",
        "faultline_verify_pack",
    ),
    "faultline_verify_pack": ("faultline_run_suite", "faultline_matrix_md"),
    "faultline_matrix_md": ("faultline_run_suite", "faultline_portrait", "faultline_explain"),
    "faultline_network_toxic": ("faultline_mcp_proxy_demo", "faultline_run_suite"),
    "faultline_explain": ("faultline_portrait", "faultline_run_suite", "faultline_correlate"),
    "faultline_portrait": ("faultline_explain", "faultline_matrix_md", "faultline_run_suite"),
    "faultline_catalog": ("faultline_audit", "faultline_list_faults", "faultline_doctor"),
    "faultline_audit": ("faultline_catalog", "faultline_doctor", "faultline_run_suite"),
    "faultline_mcp_proxy_demo": (
        "faultline_network_toxic",
        "faultline_correlate",
        "faultline_run_suite",
    ),
    "faultline_correlate": (
        "faultline_explain",
        "faultline_run_suite",
        "faultline_mcp_proxy_demo",
    ),
}


def enrich_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return tools/list payload with TDQS-oriented descriptions/annotations/params."""
    out: list[dict[str, Any]] = []
    for raw in tools:
        tool = dict(raw)
        name = str(tool.get("name") or "")
        spec = TOOL_SPECS.get(name)
        if spec:
            title, desc, read_only, destructive, idempotent, open_world = spec
            tool["description"] = desc
            tool["annotations"] = {
                "title": title,
                "readOnlyHint": read_only,
                "destructiveHint": destructive,
                "idempotentHint": idempotent,
                "openWorldHint": open_world,
            }
        else:
            desc = str(tool.get("description") or "").strip()
            tool["annotations"] = {
                "title": name.replace("faultline_", "").replace("_", " ").title() or name,
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            }
            if len(desc) < MIN_DESC_LEN:
                tool["description"] = (
                    f"{desc} Use for DUP Faultline honesty surfaces. "
                    "Not a more specific faultline_* sibling when one fits. "
                    "Observation ≠ PASS / ≠ soak."
                ).strip()

        schema = dict(tool.get("inputSchema") or {"type": "object", "properties": {}})
        props = dict(schema.get("properties") or {})
        for prop_name, prop_schema in list(props.items()):
            if not isinstance(prop_schema, dict):
                continue
            enriched = dict(prop_schema)
            if not str(enriched.get("description") or "").strip():
                shared = PROP_DESCRIPTIONS.get(prop_name)
                enriched["description"] = (
                    shared if shared else f"Parameter `{prop_name}` for {name}."
                )
            props[prop_name] = enriched
        schema["properties"] = props
        schema["additionalProperties"] = False
        if "type" not in schema:
            schema["type"] = "object"
        tool["inputSchema"] = schema
        out.append(tool)
    return out


def hygiene_errors(tools: list[dict[str, Any]]) -> list[str]:
    """Return TDQS hygiene failures (empty = pass)."""
    errors: list[str] = []
    names = {str(t.get("name") or "") for t in tools}
    for t in tools:
        name = str(t.get("name") or "")
        desc = str(t.get("description") or "").strip()
        ann = t.get("annotations") if isinstance(t.get("annotations"), dict) else {}
        title = str(ann.get("title") or "").strip()
        if not desc:
            errors.append(f"{name}: empty description")
            continue
        if desc.lower() == name.lower() or (title and desc.lower() == title.lower()):
            errors.append(f"{name}: tautological description")
        if len(desc) < MIN_DESC_LEN:
            errors.append(f"{name}: description length {len(desc)} < {MIN_DESC_LEN}")
        for hint in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
            if not isinstance(ann.get(hint), bool):
                errors.append(f"{name}: annotations.{hint} must be bool")
        if not title:
            errors.append(f"{name}: missing annotations.title")
        schema = t.get("inputSchema") or {}
        if schema.get("additionalProperties") is not False:
            errors.append(f"{name}: additionalProperties must be False")
        for prop_name, prop_schema in (schema.get("properties") or {}).items():
            if not isinstance(prop_schema, dict):
                errors.append(f"{name}.{prop_name}: property schema must be object")
                continue
            if not str(prop_schema.get("description") or "").strip():
                errors.append(f"{name}.{prop_name}: missing description")
        for sib in SIBLING_ROUTING.get(name, ()):
            if sib not in names:
                errors.append(f"{name}: sibling {sib} missing from tools/list")
            elif sib not in desc:
                errors.append(f"{name}: description must name sibling {sib!r}")
        if name not in TOOL_SPECS:
            errors.append(f"{name}: missing TOOL_SPECS entry")
    for name in sorted(set(TOOL_SPECS) - names):
        errors.append(f"{name}: TOOL_SPECS entry unused (tool missing)")
    return errors
