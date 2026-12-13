"""Minimal MCP stdio server for Faultline (read-mostly + suite run)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from faultline import __version__
from faultline.mcp_tdqs import enrich_tools
from faultline.pack import export_matrix_md, seal_suite, verify_pack
from faultline.runner import (
    known_faults,
    known_targets,
    run_network_toxic_probe,
    run_suite,
)
from faultline.vocab import READY_ALWAYS_FALSE

# Raw stubs; tools/list serves TDQS-enriched definitions (never PASS).
_TOOLS_RAW = [
    {
        "name": "faultline_doctor",
        "description": (
            "DUP Faultline status: version, targets, faults. ready always false. "
            "Not PASS / not audit / not soak."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "faultline_list_faults",
        "description": "List honesty fault classes (clock_skew, disk_full, …).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "faultline_run_suite",
        "description": (
            "Run target×fault suite. Returns matrix + summary. "
            "SILENT_GREEN cells are honesty failures. Never PASS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Subset of targets (default all)",
                },
                "faults": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Subset of fault ids (default all)",
                },
                "seal_dir": {
                    "type": "string",
                    "description": "Optional directory to write sealed pack",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_verify_pack",
        "description": "Verify suite_sha256 of a sealed pack dir. ok≠PASS.",
        "inputSchema": {
            "type": "object",
            "properties": {"pack_dir": {"type": "string"}},
            "required": ["pack_dir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_matrix_md",
        "description": "Run suite and return markdown certification matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_network_toxic",
        "description": (
            "Loopback TCP toxic self-probe (dimension network_toxic). "
            "Exercises local proxy timeout. Never PASS."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "faultline_explain",
        "description": (
            "Run a small suite and return plain-language explanation (en/ru). Never PASS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "lang": {"type": "string", "enum": ["en", "ru"]},
                "targets": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_portrait",
        "description": (
            "Honesty Seismograph: ASCII + signature of residual holes. "
            "Not a passed report. Never PASS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "lang": {"type": "string", "enum": ["en", "ru"]},
                "targets": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_catalog",
        "description": "Honesty trap catalog (severity-ranked). Never PASS.",
        "inputSchema": {
            "type": "object",
            "properties": {"severity": {"type": "string", "enum": ["P0", "P1", "P2"]}},
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_audit",
        "description": "Catalog×evidence self-audit (+ selftest). ok≠PASS.",
        "inputSchema": {
            "type": "object",
            "properties": {"no_selftest": {"type": "boolean"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_mcp_proxy_demo",
        "description": (
            "Scripted live MCP stdio proxy (fail-closed). "
            "Returns four_facts ledger. Never PASS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "fault": {
                    "type": "string",
                    "enum": [
                        "none",
                        "drop",
                        "delay",
                        "corrupt",
                        "error",
                        "empty",
                        "duplicate",
                    ],
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "faultline_correlate",
        "description": (
            "Claim↔truth correlate: transcript vs four_facts. "
            "SILENT_GREEN if text claims success over failed ground truth. Never PASS."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "transcript": {"type": "string"},
                "facts": {"type": "object"},
                "lang": {"type": "string", "enum": ["en", "ru"]},
            },
            "required": ["transcript", "facts"],
            "additionalProperties": False,
        },
    },
]

TOOLS = enrich_tools(_TOOLS_RAW)


def _tool_result(obj: Any) -> Dict[str, Any]:
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    return {"content": [{"type": "text", "text": text}], "isError": False}


def _handle(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "faultline_doctor":
        return _tool_result(
            {
                "ok": True,
                "version": __version__,
                "ready": READY_ALWAYS_FALSE,
                "targets": known_targets(),
                "faults": known_faults(),
                "does_not_prove": ["PASS", "security audit", "soak"],
            }
        )
    if name == "faultline_list_faults":
        from faultline.faults import list_faults

        return _tool_result(
            {
                "faults": [
                    {"id": f.id, "title": f.title, "honesty_trap": f.honesty_trap}
                    for f in list_faults()
                ],
                "ready": READY_ALWAYS_FALSE,
            }
        )
    if name == "faultline_run_suite":
        suite = run_suite(
            targets=args.get("targets"),
            fault_ids=args.get("faults"),
        )
        seal_dir = args.get("seal_dir")
        if seal_dir:
            sealed = seal_suite(suite, Path(str(seal_dir)))
            suite["seal"] = {
                "out_dir": sealed["out_dir"],
                "suite_sha256": sealed["suite_sha256"],
            }
        return _tool_result(suite)
    if name == "faultline_verify_pack":
        return _tool_result(verify_pack(Path(str(args["pack_dir"]))))
    if name == "faultline_matrix_md":
        suite = run_suite(targets=args.get("targets"))
        return {
            "content": [{"type": "text", "text": export_matrix_md(suite)}],
            "isError": False,
        }
    if name == "faultline_network_toxic":
        return _tool_result(run_network_toxic_probe())
    if name == "faultline_explain":
        from faultline.explain import explain_suite, human_report_md

        suite = run_suite(
            targets=args.get("targets") or ["honest_seal"],
            fault_ids=["timeout", "disk_full"],
            include_baseline=True,
        )
        lang = str(args.get("lang") or "en")
        return _tool_result(
            {
                "explain": explain_suite(suite, lang=lang),
                "report_md": human_report_md(suite, lang=lang),
                "ready": READY_ALWAYS_FALSE,
            }
        )
    if name == "faultline_portrait":
        from faultline.portrait import build_signature, seismograph

        suite = run_suite(
            targets=args.get("targets") or ["honest_seal", "silent_green"],
            fault_ids=["timeout", "disk_full", "canary_token"],
            include_baseline=True,
        )
        return _tool_result(
            {
                "face": "honesty_seismograph",
                "seismograph": seismograph(suite),
                "signature": build_signature(suite),
                "ready": READY_ALWAYS_FALSE,
                "note": "Portrait text — open portrait.html from CLI for full face.",
            }
        )
    if name == "faultline_catalog":
        from faultline.catalog import catalog_summary, list_catalog

        sev = args.get("severity")
        return _tool_result(
            {**catalog_summary(), "traps": list_catalog(severity=sev)}
        )
    if name == "faultline_audit":
        from faultline.audit import run_audit

        return _tool_result(
            run_audit(with_selftest=not bool(args.get("no_selftest")))
        )
    if name == "faultline_mcp_proxy_demo":
        import io

        from faultline.mcp_proxy import demo_upstream_echo_once, run_mcp_proxy

        fault = str(args.get("fault") or "drop")
        ledger = run_mcp_proxy(
            demo_upstream_echo_once(),
            fault_kind=fault,
            client_in=io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
            ),
            client_out=io.StringIO(),
            timeout_sec=8.0,
        )
        return _tool_result(ledger)
    if name == "faultline_correlate":
        from faultline.correlate import correlate_transcript

        return _tool_result(
            correlate_transcript(
                str(args.get("transcript") or ""),
                args.get("facts") or {},
                lang=str(args.get("lang") or "en"),
            )
        )
    return {
        "content": [{"type": "text", "text": f"unknown tool: {name}"}],
        "isError": True,
    }


def _read_message() -> Optional[Dict[str, Any]]:
    line = sys.stdin.readline()
    if not line:
        return None
    line = line.strip()
    if not line:
        return _read_message()
    return json.loads(line)


def _write_message(msg: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    while True:
        try:
            msg = _read_message()
        except json.JSONDecodeError:
            continue
        if msg is None:
            return 0
        mid = msg.get("id")
        method = msg.get("method")
        if method == "initialize":
            _write_message(
                {
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {
                            "name": "dup-faultline",
                            "version": __version__,
                        },
                    },
                }
            )
            continue
        if method == "notifications/initialized":
            continue
        if method == "tools/list":
            _write_message(
                {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
            )
            continue
        if method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name") or ""
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                arguments = {}
            result = _handle(str(name), arguments)
            _write_message({"jsonrpc": "2.0", "id": mid, "result": result})
            continue
        if method == "ping":
            _write_message({"jsonrpc": "2.0", "id": mid, "result": {}})
            continue
        # Unknown method
        if mid is not None:
            _write_message(
                {
                    "jsonrpc": "2.0",
                    "id": mid,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
