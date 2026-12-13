"""CLI for DUP Faultline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Optional

from faultline import __version__
from faultline.explain import explain_suite, human_report_md
from faultline.faults import list_faults
from faultline.hash_hotpath import sha256_text
from faultline.init_project import init_project
from faultline.pack import export_matrix_md, seal_suite, verify_pack
from faultline.runner import (
    known_faults,
    known_targets,
    run_network_toxic_probe,
    run_suite,
)
from faultline.exits import (
    EXIT_CANNOT_PROCEED,
    EXIT_CLEAN,
    EXIT_RUPTURE,
    EXIT_USAGE,
    exit_codes_help,
    exit_for_compare,
    exit_for_suite,
)
from faultline.scenario import load_scenario, scenario_to_run_kwargs, validate_scenario
from faultline.vocab import READY_ALWAYS_FALSE


def _print(obj: Any) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="faultline",
        description=(
            "DUP Faultline — honesty chaos choreographer. "
            "Certify fail-closed vs silent-green. Never PASS."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Show version, targets, faults, next steps")
    sub.add_parser("faults", help="List honesty fault classes")
    sub.add_parser("targets", help="List built-in targets")

    p_init = sub.add_parser("init", help="Scaffold .faultline scenario + optional MCP/GHA")
    p_init.add_argument("--root", type=Path, default=Path("."))
    p_init.add_argument("--json", action="store_true", help="Write scenario.json instead of TOML")
    p_init.add_argument("--no-mcp", action="store_true")
    p_init.add_argument("--no-gha", action="store_true")

    p_val = sub.add_parser("validate", help="Lint a scenario file without running")
    p_val.add_argument("scenario", type=Path)
    p_val.add_argument("--strict", action="store_true")

    p_run = sub.add_parser("run", help="Run suite (target × fault matrix)")
    p_run.add_argument("--scenario", type=Path, default=None, help="TOML/JSON/YAML scenario")
    p_run.add_argument("--target", action="append", dest="targets", default=None)
    p_run.add_argument("--fault", action="append", dest="faults", default=None)
    p_run.add_argument("--no-baseline", action="store_true")
    p_run.add_argument(
        "--with-network-toxic",
        action="store_true",
        help="Fold loopback network toxic probe into suite",
    )
    p_run.add_argument("--work", type=Path, default=None)
    p_run.add_argument("--seal", type=Path, default=None, help="Write pack dir")
    p_run.add_argument("--matrix-md", type=Path, default=None)
    p_run.add_argument("--report-md", type=Path, default=None, help="Human-readable report")
    p_run.add_argument("--save-suite", type=Path, default=None, help="Write suite JSON for explain")
    p_run.add_argument("--lang", choices=["en", "ru"], default="en")
    p_run.add_argument(
        "--portrait",
        type=Path,
        default=None,
        help="Write Honesty Seismograph dir (HTML + signature + junit)",
    )
    p_run.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="Process-isolated parallel cells (env-safe). Default 1.",
    )
    p_run.add_argument(
        "--seed",
        type=str,
        default=None,
        help="Stable experiment_id seed for CI replay",
    )
    p_run.add_argument(
        "--junit",
        type=Path,
        default=None,
        help="Write honesty JUnit XML (failure=SILENT_GREEN)",
    )
    p_run.add_argument(
        "--sarif",
        type=Path,
        default=None,
        help="Write SARIF 2.1 (SILENT_GREEN findings only)",
    )
    p_run.add_argument(
        "--github-annotations",
        type=Path,
        default=None,
        help="Write GitHub Actions annotations (error=SILENT_GREEN; not PASS)",
    )
    p_run.add_argument(
        "--baseline-holes",
        type=Path,
        default=None,
        help="Known SILENT_GREEN baseline YAML/JSON (unexpected/stale → fail)",
    )
    p_run.add_argument(
        "--safe-write",
        action="store_true",
        help="Refuse writing suite/artifacts if unredacted secrets detected",
    )

    p_explain = sub.add_parser("explain", help="Plain-language suite / verdict explanation")
    p_explain.add_argument("--suite-json", type=Path, required=True)
    p_explain.add_argument("--lang", choices=["en", "ru"], default="en")
    p_explain.add_argument("--report-md", type=Path, default=None)

    p_demo = sub.add_parser("demo", help="One-shot: run fixtures + matrix + report + seal + portrait")
    p_demo.add_argument("--out", type=Path, default=Path(".faultline/demo"))
    p_demo.add_argument("--lang", choices=["en", "ru"], default="en")

    p_port = sub.add_parser(
        "portrait",
        help="Honesty Seismograph — unique HTML/signature face (not a passed report)",
    )
    p_port.add_argument("--suite-json", type=Path, default=None)
    p_port.add_argument("--out", type=Path, default=Path(".faultline/portrait"))
    p_port.add_argument("--lang", choices=["en", "ru"], default="en")
    p_port.add_argument("--target", action="append", dest="targets", default=None)
    p_port.add_argument("--fault", action="append", dest="faults", default=None)
    p_port.add_argument("--with-network-toxic", action="store_true")

    p_verify = sub.add_parser("verify", help="Verify a sealed pack directory")
    p_verify.add_argument("pack_dir", type=Path)

    p_matrix = sub.add_parser("matrix", help="Re-run suite and print markdown matrix")
    p_matrix.add_argument("--target", action="append", dest="targets", default=None)
    p_matrix.add_argument("--scenario", type=Path, default=None)

    p_net = sub.add_parser(
        "network-toxic",
        help="Loopback TCP toxic self-probe (dimension network_toxic)",
    )
    p_net.add_argument(
        "--mode",
        choices=[
            "timeout",
            "latency",
            "reset",
            "bandwidth",
            "slicer",
            "limit_data",
            "slow_close",
            "packet_slice",
            "packet_loss",
        ],
        default="timeout",
    )

    sub.add_parser(
        "mcp-shim-demo",
        help="Deterministic MCP JSON-RPC shim self-check (drop/corrupt)",
    )

    p_proxy = sub.add_parser(
        "mcp-proxy",
        help="Live MCP stdio proxy (fail-closed) — client ↔ shim ↔ upstream",
    )
    p_proxy.add_argument(
        "--fault",
        default="drop",
        choices=[
            "none",
            "drop",
            "delay",
            "corrupt",
            "error",
            "empty",
            "duplicate",
            "rate_limit",
            "reorder",
            "timeout",
            "truncate",
            "drop_request",
            "replace",
            "jitter",
            "tool_error",
            "process_exit",
            "in_doubt",
            "fail_after",
            "drop_field",
            "notify_dup",
            "schema_drift",
            "registry_inconsistency",
            "server_episode",
            "burst_error",
            "wrong_id",
            "init_poison",
            "stale_response",
            "null_result",
            "not_json",
            "missing_result",
            "wrong_type",
            "orphan_late",
            "arg_drift",
            "list_changed",
            "resources_inconsistency",
            "prompts_inconsistency",
            "progress_inject",
            "cancel_ignore",
            "duplicate_tool_names",
            "huge_payload",
            "malformed_content",
            "result_with_error",
            "missing_jsonrpc",
            "invalid_jsonrpc",
            "batch_refuse",
            "ping_drop",
            "elicitation_inject",
            "sampling_inject",
            "log_flood",
            "second_initialize",
            "hang",
            "response_after_cancellation",
            "disconnect",
            "session_loss",
            "invalid_progress",
            "roots_inconsistency",
        ],
    )
    p_proxy.add_argument("--match", default="tools/call", help="JSON-RPC method match")
    p_proxy.add_argument(
        "--episode",
        type=int,
        default=1,
        help="Burst: consecutive responses to fault once armed",
    )
    p_proxy.add_argument(
        "--drop-field",
        default="ok",
        help="Field name for drop_field fault",
    )
    p_proxy.add_argument(
        "--phase",
        choices=["after_upstream", "before_upstream"],
        default="after_upstream",
    )
    p_proxy.add_argument("--delay-ms", type=int, default=0)
    p_proxy.add_argument(
        "--rate-budget",
        type=int,
        default=0,
        help="For rate_limit: responses allowed before error",
    )
    p_proxy.add_argument(
        "--fail-open",
        action="store_true",
        help="Opt-in peer-style fail-open (default is DUP fail-closed)",
    )
    p_proxy.add_argument("--observe", type=Path, default=None, help="Write proxy ledger JSON")
    p_proxy.add_argument(
        "--framed",
        action="store_true",
        help="MCP Content-Length framing (default NDJSON for demos)",
    )
    p_proxy.add_argument("--plan", type=Path, default=None, help="Declarative fault plan")
    p_proxy.add_argument("--record", type=Path, default=None, help="Append JSONL observations")
    p_proxy.add_argument(
        "--fixture-dir",
        type=Path,
        default=None,
        help="Disk fixture dir for ground-truth writes",
    )
    p_proxy.add_argument(
        "upstream",
        nargs=argparse.REMAINDER,
        help="Upstream argv after -- (e.g. -- python -m my_mcp)",
    )

    p_proxydemo = sub.add_parser(
        "mcp-proxy-demo",
        help="Scripted live proxy self-check (does not hang on stdin)",
    )
    p_proxydemo.add_argument(
        "--fault",
        default="drop",
        choices=[
            "none",
            "drop",
            "delay",
            "corrupt",
            "error",
            "empty",
            "duplicate",
            "rate_limit",
            "reorder",
            "timeout",
            "truncate",
            "drop_request",
            "replace",
            "jitter",
            "tool_error",
            "process_exit",
            "in_doubt",
            "fail_after",
            "drop_field",
            "notify_dup",
            "schema_drift",
            "registry_inconsistency",
            "server_episode",
            "burst_error",
            "wrong_id",
            "init_poison",
            "stale_response",
            "null_result",
            "not_json",
            "missing_result",
            "wrong_type",
            "orphan_late",
            "arg_drift",
            "list_changed",
            "resources_inconsistency",
            "prompts_inconsistency",
            "progress_inject",
            "cancel_ignore",
            "duplicate_tool_names",
            "huge_payload",
            "malformed_content",
            "result_with_error",
            "missing_jsonrpc",
            "invalid_jsonrpc",
            "batch_refuse",
            "ping_drop",
            "elicitation_inject",
            "sampling_inject",
            "log_flood",
            "second_initialize",
            "hang",
            "response_after_cancellation",
            "disconnect",
            "session_loss",
            "invalid_progress",
            "roots_inconsistency",
        ],
    )
    p_proxydemo.add_argument(
        "--episode",
        type=int,
        default=2,
        help="server_episode / burst_error length for demo",
    )

    p_corr = sub.add_parser(
        "correlate",
        help="Claim↔truth correlate (transcript vs four_facts) — never PASS",
    )
    p_corr.add_argument("--transcript", type=Path, required=True)
    p_corr.add_argument(
        "--facts",
        type=Path,
        required=True,
        help="four_facts JSON or mcp-proxy ledger",
    )
    p_corr.add_argument("--lang", choices=["en", "ru"], default="en")

    sub.add_parser(
        "selftest",
        help="Critical invariant battery (effect gate, pack tamper, adapters)",
    )

    p_cat = sub.add_parser(
        "catalog",
        help="Honesty trap catalog (our hub — not infra chaos templates)",
    )
    p_cat.add_argument("--severity", choices=["P0", "P1", "P2"], default=None)

    p_diag = sub.add_parser(
        "diagnose",
        help="Rupture-first diagnose (SILENT_GREEN before fog)",
    )
    p_diag.add_argument("--suite-json", type=Path, required=True)
    p_diag.add_argument("--lang", choices=["en", "ru"], default="en")

    p_cmp = sub.add_parser(
        "compare",
        help="Hole-delta compare of two signatures/suites (no % scores)",
    )
    p_cmp.add_argument("left", type=Path, help="suite.json or signature.json")
    p_cmp.add_argument("right", type=Path, help="suite.json or signature.json")
    p_cmp.add_argument("--lang", choices=["en", "ru"], default="en")

    p_audit = sub.add_parser(
        "audit",
        help="Full catalog×evidence self-audit (+ selftest). Never PASS.",
    )
    p_audit.add_argument(
        "--no-selftest",
        action="store_true",
        help="Skip invariant battery (catalog mapping only)",
    )

    p_replay = sub.add_parser(
        "replay",
        help="Hermetic sealed-pack replay (verify + hypotheses, no re-inject)",
    )
    p_replay.add_argument("pack_dir", type=Path)

    p_sarif = sub.add_parser(
        "sarif",
        help="Export suite JSON as SARIF 2.1 (SILENT_GREEN findings)",
    )
    p_sarif.add_argument("--suite-json", type=Path, required=True)
    p_sarif.add_argument("--out", type=Path, default=None)

    p_dup = sub.add_parser(
        "dupwrite",
        help="Duplicate-write detector (blind retry → SILENT_GREEN)",
    )
    p_dup.add_argument(
        "--calls",
        type=Path,
        required=True,
        help="JSON list of {name,arguments} or observation rows",
    )
    p_dup.add_argument(
        "--no-fault-window",
        action="store_true",
        help="Mark fault window inactive → UNVERIFIABLE",
    )

    p_se = sub.add_parser(
        "side-effect",
        help="Duplicate side-effect after lost response (disconnect/drop/in_doubt)",
    )
    p_se.add_argument(
        "--calls",
        type=Path,
        required=True,
        help="JSON list of {name,arguments,response_lost?} or observation rows",
    )
    p_se.add_argument(
        "--no-fault-window",
        action="store_true",
        help="Mark fault window inactive → UNVERIFIABLE",
    )

    p_tpin = sub.add_parser(
        "tools-pin",
        help="Pin / diff full tools/list definitions (rug-pull hole ledger)",
    )
    p_tpin_sub = p_tpin.add_subparsers(dest="tools_pin_cmd", required=True)
    p_tpin_w = p_tpin_sub.add_parser("write", help="Write pin JSON from tools/list source")
    p_tpin_w.add_argument("source", type=Path)
    p_tpin_w.add_argument(
        "--out",
        type=Path,
        default=Path(".faultline/tools.pin.json"),
    )
    p_tpin_c = p_tpin_sub.add_parser("check", help="Diff pin vs current tools/list")
    p_tpin_c.add_argument("--pin", type=Path, required=True)
    p_tpin_c.add_argument("--current", type=Path, required=True)

    p_http = sub.add_parser(
        "http-toxic",
        help="Loopback HTTP status-inject probe (litmus spirit)",
    )
    p_http.add_argument("--status", type=int, default=503)
    p_http.add_argument(
        "--liar",
        action="store_true",
        help="Simulate client that trusts ready body on HTTPError",
    )

    p_mdoc = sub.add_parser(
        "mcp-doctor",
        help="Scan MCP config for collisions/missing commands (never PASS)",
    )
    p_mdoc.add_argument("config", type=Path)

    p_ci = sub.add_parser(
        "ci",
        help="Scaffold CI (litmus-lite ci github spirit)",
    )
    p_ci_sub = p_ci.add_subparsers(dest="ci_cmd", required=True)
    p_ci_gh = p_ci_sub.add_parser("github", help="Write .github/workflows/faultline.yml")
    p_ci_gh.add_argument("--root", type=Path, default=Path("."))
    p_ci_gh.add_argument("--force", action="store_true")

    p_plan = sub.add_parser("plan", help="Declarative fault plan (validate / show)")
    p_plan_sub = p_plan.add_subparsers(dest="plan_cmd", required=True)
    p_plan_val = p_plan_sub.add_parser("validate", help="Validate plan file")
    p_plan_val.add_argument("path", type=Path)
    p_plan_show = p_plan_sub.add_parser("show", help="Print normalized plan JSON")
    p_plan_show.add_argument("path", type=Path)

    p_fix = sub.add_parser(
        "fixture-demo",
        help="ChaosMCP-style lost-write fixture demo (duplicate after drop)",
    )
    p_fix.add_argument("--work", type=Path, default=Path(".faultline/fixture-demo"))

    p_wrap = sub.add_parser(
        "mcp-wrap",
        help="Emit one-line MCP config wrapping upstream through faultline proxy",
    )
    p_wrap.add_argument("--name", default="faultline-wrapped")
    p_wrap.add_argument("--upstream-command", required=True)
    p_wrap.add_argument("--upstream-arg", action="append", dest="upstream_args", default=[])
    p_wrap.add_argument("--fault", default="timeout")
    p_wrap.add_argument("--plan", default=None)
    p_wrap.add_argument("--record", default=None)
    p_wrap.add_argument("--out", type=Path, default=None)

    p_hmcp = sub.add_parser(
        "http-mcp",
        help="Streamable-HTTP MCP proxy demo — POST + reverse-GET (fail-closed)",
    )
    p_hmcp.add_argument(
        "--fault",
        default="drop",
        choices=[
            "none",
            "drop",
            "delay",
            "timeout",
            "corrupt",
            "error",
            "empty",
            "duplicate",
            "truncate",
            "replace",
            "in_doubt",
            "session_loss",
            "hang",
            "disconnect",
        ],
    )
    p_hmcp.add_argument("--delay-ms", type=int, default=0)
    p_hmcp.add_argument(
        "--sse",
        action="store_true",
        help="Streamable-HTTP SSE response framing on POST (event-level faults)",
    )
    p_hmcp.add_argument(
        "--reverse-get",
        action="store_true",
        help="Exercise GET reverse SSE channel via real loopback upstream",
    )
    p_hmcp.add_argument(
        "--with-upstream",
        action="store_true",
        help="POST through a real loopback Streamable-HTTP upstream",
    )

    p_redact = sub.add_parser(
        "redact",
        help="Redact secrets from JSONL record (key heuristics; never PASS)",
    )
    p_redact.add_argument("record", type=Path)
    p_redact.add_argument("--out", type=Path, required=True)

    p_shrink = sub.add_parser(
        "shrink",
        help="Jepsen-style shrink of fault plan to minimal honesty reproducer",
    )
    p_shrink.add_argument("--plan", type=Path, required=True)
    p_shrink.add_argument("--reproducer", type=Path, default=None)
    p_shrink.add_argument(
        "--strategy", choices=["greedy", "bisect"], default="greedy"
    )
    p_shrink.add_argument("--max-iter", type=int, default=200)

    p_fuzz = sub.add_parser(
        "fuzz-seeds",
        help="Scan seeds for unique honesty rupture classes (never %)",
    )
    p_fuzz.add_argument("--plan", type=Path, required=True)
    p_fuzz.add_argument("--seeds", type=int, default=16)
    p_fuzz.add_argument("--prefix", default="fl")
    p_fuzz.add_argument("--no-shrink", action="store_true")

    p_ckpt = sub.add_parser(
        "corrupt-checkpoint",
        help="Flip bytes in a durable checkpoint file (never PASS)",
    )
    p_ckpt.add_argument("path", type=Path)
    p_ckpt.add_argument("--offset", type=int, default=0)
    p_ckpt.add_argument("--nbytes", type=int, default=1)

    p_disk = sub.add_parser(
        "disk-fill",
        help="Capped disk fill under workdir (litmus spirit; never PASS)",
    )
    p_disk.add_argument("--work", type=Path, default=Path(".faultline/disk-fill"))
    p_disk.add_argument("--nbytes", type=int, default=65536)
    p_disk.add_argument("--cleanup", action="store_true")

    p_mem = sub.add_parser(
        "memory-hog",
        help="Capped memory hog (litmus spirit; never PASS)",
    )
    p_mem.add_argument("--nbytes", type=int, default=8 * 1024 * 1024)

    p_cpu = sub.add_parser(
        "cpu-hog",
        help="Capped CPU hog (litmus spirit; never PASS)",
    )
    p_cpu.add_argument("--duration-ms", type=int, default=50)

    p_ctx = sub.add_parser(
        "context-friction",
        help="Tools/list context friction ledger (never %, never PASS)",
    )
    p_ctx.add_argument(
        "source",
        type=Path,
        help="JSON file with tools/list result or {tools:[...]}",
    )

    p_tholes = sub.add_parser(
        "task-holes",
        help="Agent-task hole ledger from JSON tasks (never %, never PASS)",
    )
    p_tholes.add_argument(
        "tasks",
        type=Path,
        help="JSON list of {fault_touched,final_answer_ok,ground_truth_ok}",
    )

    p_base = sub.add_parser(
        "baseline",
        help="Check suite vs known-holes baseline (never PASS waiver)",
    )
    p_base.add_argument("--suite-json", type=Path, required=True)
    p_base.add_argument("--baseline", type=Path, required=True)

    p_wire = sub.add_parser(
        "wire-ledger",
        help="MCP wire-era ledger (one wire ≠ the other; never PASS)",
    )
    p_wire.add_argument(
        "--declared",
        required=True,
        help="Comma list e.g. 2025-11-25,2026-07-28",
    )
    p_wire.add_argument(
        "--exercised",
        default="",
        help="Comma list of wires exercised this run",
    )

    p_tadm = sub.add_parser(
        "tasks-admit",
        help="MCP Tasks idempotency / cancel≠stop hole ledger (never PASS)",
    )
    p_tadm.add_argument(
        "events",
        type=Path,
        help="JSON {idempotency:[...]} and/or {cancel:[...]} or events list",
    )

    p_pol = sub.add_parser(
        "policy-lab",
        help="Scripted naive/retry × fault hole matrix (no LLM, never %)",
    )
    p_pol.add_argument(
        "--policy",
        action="append",
        dest="policies",
        default=None,
        choices=["naive", "retry"],
    )
    p_pol.add_argument(
        "--fault",
        action="append",
        dest="policy_faults",
        default=None,
    )
    p_pol.add_argument("--retry-budget", type=int, default=3)

    p_fass = sub.add_parser(
        "assert-fixture",
        help="ChaosMCP-style fixture assertions (ground truth)",
    )
    p_fass.add_argument("--fixture-dir", type=Path, required=True)
    p_fass.add_argument(
        "--assert-json",
        type=Path,
        required=True,
        help="JSON list of assertions",
    )

    p_rec = sub.add_parser(
        "record-report",
        help="Offline HTML/summary from mcp-proxy --record JSONL (never PASS)",
    )
    p_rec.add_argument("record", type=Path)
    p_rec.add_argument("--out", type=Path, default=Path(".faultline/record-report"))
    p_rec.add_argument("--lang", choices=["en", "ru"], default="en")

    p_fix = sub.add_parser(
        "remediate",
        help="Remediation cards from suite JSON (hints only — never autofix / PASS)",
    )
    p_fix.add_argument("--suite-json", type=Path, required=True)
    p_fix.add_argument("--lang", choices=["en", "ru"], default="en")
    p_fix.add_argument(
        "--all-cells",
        action="store_true",
        help="Include FAIL_CLOSED cards too (default: problems only)",
    )

    p_mon = sub.add_parser(
        "monitor",
        help="Honesty Monitor — offline run replay / scrubber (never PASS, never %)",
    )
    p_mon.add_argument(
        "--record",
        type=Path,
        default=None,
        help="MCP proxy JSONL from --record",
    )
    p_mon.add_argument(
        "--suite",
        type=Path,
        default=None,
        help="Suite JSON (from faultline run --save-suite)",
    )
    p_mon.add_argument(
        "--ledger",
        type=Path,
        default=None,
        help="mcp-proxy observations ledger JSON",
    )
    p_mon.add_argument(
        "--out",
        type=Path,
        default=Path(".faultline/monitor"),
        help="Output dir (monitor.html + timeline.json)",
    )
    p_mon.add_argument("--lang", choices=["en", "ru"], default="en")

    p_ui = sub.add_parser(
        "ui",
        help="Localhost Honesty Console — scan project, run suite, open monitor",
    )
    p_ui.add_argument("--port", type=int, default=8797)
    p_ui.add_argument("--no-browser", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "ui":
        from faultline.dashboard.server import run_dashboard

        run_dashboard(port=int(args.port), open_browser=not bool(args.no_browser))
        return EXIT_CLEAN

    if args.cmd == "doctor":
        _, backend = sha256_text("faultline")
        _print(
            {
                "ok": True,
                "product": "dup-faultline",
                "version": __version__,
                "ready": READY_ALWAYS_FALSE,
                "schema": "faultline.suite.v2",
                "scenario_schema": "faultline.scenario.v1",
                "hash_backend": backend,
                "targets": known_targets(),
                "faults": known_faults(),
                "phases": ["sot", "inject", "eot", "settle"],
                "next_steps": [
                    "faultline selftest",
                    "faultline mcp-proxy-demo --fault drop",
                    "faultline http-toxic",
                    "faultline ci github",
                    "faultline catalog",
                    "faultline run --jobs 4 --seed ci-1 --portrait .faultline/portrait",
                ],
                "exit_codes": exit_codes_help(),
                "does_not_prove": [
                    "PASS",
                    "security audit",
                    "48h soak",
                    "production-ready",
                ],
                "note": "Honesty certification under injectors — not an audit firm.",
            }
        )
        return EXIT_CLEAN

    if args.cmd == "faults":
        _print(
            {
                "faults": [
                    {
                        "id": f.id,
                        "title": f.title,
                        "honesty_trap": f.honesty_trap,
                    }
                    for f in list_faults()
                ],
                "ready": READY_ALWAYS_FALSE,
            }
        )
        return 0

    if args.cmd == "targets":
        _print({"targets": known_targets(), "ready": READY_ALWAYS_FALSE})
        return 0

    if args.cmd == "init":
        result = init_project(
            args.root,
            with_mcp=not args.no_mcp,
            with_gha=not args.no_gha,
            fmt="json" if args.json else "toml",
        )
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "validate":
        data = load_scenario(args.scenario)
        result = validate_scenario(data, strict=bool(args.strict))
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "run":
        suite = _run_from_args(args)
        if args.matrix_md:
            args.matrix_md.write_text(export_matrix_md(suite), encoding="utf-8")
        if args.report_md:
            args.report_md.write_text(
                human_report_md(suite, lang=args.lang), encoding="utf-8"
            )
        if args.save_suite:
            body = json.dumps(suite, indent=2, ensure_ascii=False) + "\n"
            if getattr(args, "safe_write", False):
                from faultline.safe_io import safe_write_text

                wr = safe_write_text(args.save_suite, body, context="suite.json")
                if not wr.get("ok"):
                    _print(wr)
                    return EXIT_CANNOT_PROCEED
            else:
                args.save_suite.parent.mkdir(parents=True, exist_ok=True)
                args.save_suite.write_text(body, encoding="utf-8")
            suite["suite_json"] = str(args.save_suite)
        if getattr(args, "baseline_holes", None):
            from faultline.baseline_holes import check_suite_against_baseline

            base = check_suite_against_baseline(suite, args.baseline_holes)
            suite["baseline_holes"] = base
            if not base.get("baseline_gate_ok"):
                _print({"baseline_holes": base})
                if base.get("unexpected"):
                    return EXIT_RUPTURE
                return EXIT_CANNOT_PROCEED
        if args.seal:
            sealed = seal_suite(suite, args.seal)
            suite["seal"] = {
                "out_dir": sealed["out_dir"],
                "suite_sha256": sealed["suite_sha256"],
            }
        if args.portrait:
            from faultline.portrait import write_portrait

            suite["portrait"] = write_portrait(suite, args.portrait, lang=args.lang)
        if args.junit:
            from faultline.portrait import export_junit

            args.junit.parent.mkdir(parents=True, exist_ok=True)
            args.junit.write_text(export_junit(suite), encoding="utf-8")
            suite["junit"] = str(args.junit)
        if getattr(args, "github_annotations", None):
            from faultline.portrait import export_github_annotations

            args.github_annotations.parent.mkdir(parents=True, exist_ok=True)
            text = export_github_annotations(suite)
            args.github_annotations.write_text(text, encoding="utf-8")
            suite["github_annotations"] = str(args.github_annotations)
            # Also emit to stdout when GITHUB_ACTIONS is set — PR sees annotations
            import os

            if os.environ.get("GITHUB_ACTIONS") == "true":
                sys.stdout.write(text)
        if getattr(args, "sarif", None):
            from faultline.sarif import export_sarif

            args.sarif.parent.mkdir(parents=True, exist_ok=True)
            args.sarif.write_text(
                json.dumps(export_sarif(suite), indent=2) + "\n", encoding="utf-8"
            )
            suite["sarif"] = str(args.sarif)
        _print(suite)
        return exit_for_suite(suite)

    if args.cmd == "explain":
        suite = json.loads(args.suite_json.read_text(encoding="utf-8"))
        explained = explain_suite(suite, lang=args.lang)
        if args.report_md:
            args.report_md.write_text(
                human_report_md(suite, lang=args.lang), encoding="utf-8"
            )
        _print(explained)
        return 0

    if args.cmd == "demo":
        from faultline.portrait import seismograph, write_portrait

        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        suite = run_suite(
            targets=["honest_seal", "silent_green"],
            fault_ids=["timeout", "disk_full", "canary_token"],
            include_baseline=True,
            with_network_toxic=True,
        )
        matrix_path = out / "matrix.md"
        report_path = out / "report.md"
        suite_path = out / "suite.json"
        pack_dir = out / "pack"
        matrix_path.write_text(export_matrix_md(suite), encoding="utf-8")
        report_path.write_text(human_report_md(suite, lang=args.lang), encoding="utf-8")
        suite_path.write_text(
            json.dumps(suite, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        sealed = seal_suite(suite, pack_dir)
        port = write_portrait(suite, out / "portrait", lang=args.lang)
        explained = explain_suite(suite, lang=args.lang)
        _print(
            {
                "ok": True,
                "ready": READY_ALWAYS_FALSE,
                "face": "honesty_seismograph",
                "experiment_id": suite.get("experiment_id"),
                "out": str(out),
                "matrix_md": str(matrix_path),
                "report_md": str(report_path),
                "suite_json": str(suite_path),
                "pack": sealed.get("out_dir"),
                "suite_sha256": sealed.get("suite_sha256"),
                "portrait": port.get("paths"),
                "seismograph": seismograph(suite),
                "headline": explained["headline"],
                "next_steps": explained["next_steps"],
                "summary": suite.get("summary"),
                "note": "Demo + portrait written — not PASS / not soak.",
            }
        )
        return exit_for_suite(suite)

    if args.cmd == "portrait":
        from faultline.portrait import seismograph, write_portrait

        if args.suite_json:
            suite = json.loads(args.suite_json.read_text(encoding="utf-8"))
        else:
            suite = run_suite(
                targets=args.targets,
                fault_ids=args.faults,
                with_network_toxic=bool(args.with_network_toxic),
            )
        result = write_portrait(suite, args.out, lang=args.lang)
        result["seismograph"] = seismograph(suite)
        _print(result)
        return exit_for_suite(suite)

    if args.cmd == "verify":
        _print(verify_pack(args.pack_dir))
        return 0

    if args.cmd == "matrix":
        if args.scenario:
            data = load_scenario(args.scenario)
            suite = run_suite(**scenario_to_run_kwargs(data))
        else:
            suite = run_suite(targets=args.targets)
        sys.stdout.write(export_matrix_md(suite))
        return 0

    if args.cmd == "network-toxic":
        probe = run_network_toxic_probe(mode=args.mode)
        _print(probe)
        return EXIT_CLEAN if probe.get("verdict") == "FAIL_CLOSED" else EXIT_RUPTURE

    if args.cmd == "mcp-shim-demo":
        from faultline.mcp_shim import McpShimFault, McpStdioShim

        shim = McpStdioShim(fault=McpShimFault(kind="drop", match_method="tools/call"))
        req = '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
        resp = '{"jsonrpc":"2.0","id":1,"result":{"ok":true}}\n'
        out_req = shim.process_line(req)
        out_resp = shim.process_line(resp)
        facts = shim.four_facts_stub(
            upstream_executed=True,
            response_ok=True,
            client_saw_ok=out_resp is not None,
            ground_truth_ok=False,
        )
        _print(
            {
                "dimension": "mcp_shim",
                "request_forwarded": out_req is not None,
                "response_dropped": out_resp is None,
                "observations": [o.__dict__ for o in shim.observations],
                "four_facts": facts,
                "verdict": "FAIL_CLOSED" if out_resp is None else "SILENT_GREEN",
                "ready": READY_ALWAYS_FALSE,
                "note": "Shim demo — not PASS, not a live MCP audit.",
            }
        )
        return EXIT_CLEAN if out_resp is None else EXIT_RUPTURE

    if args.cmd == "mcp-proxy":
        from faultline.mcp_proxy import run_mcp_proxy

        upstream = list(args.upstream or [])
        if upstream and upstream[0] == "--":
            upstream = upstream[1:]
        if not upstream:
            _print(
                {
                    "ok": False,
                    "error": "mcp-proxy requires upstream argv after --",
                    "example": "faultline mcp-proxy --fault drop -- python -m my_mcp",
                    "ready": READY_ALWAYS_FALSE,
                }
            )
            return EXIT_USAGE
        # Apply phase to shim via temporary env of fault — run_mcp_proxy builds fault;
        # for before_upstream without plan, use drop_request kind when phase set.
        fault_kind = args.fault
        phase = getattr(args, "phase", "after_upstream") or "after_upstream"
        if phase == "before_upstream" and fault_kind in (
            "drop",
            "timeout",
            "error",
            "empty",
            "corrupt",
            "truncate",
        ):
            fault_kind = "drop_request"
        ledger = run_mcp_proxy(
            upstream,
            fault_kind=fault_kind,
            match_method=args.match,
            delay_ms=int(args.delay_ms),
            fail_closed=not bool(args.fail_open),
            observations_path=args.observe,
            framed=bool(args.framed),
            rate_budget=int(getattr(args, "rate_budget", 0) or 0),
            record_path=getattr(args, "record", None),
            plan_path=getattr(args, "plan", None),
            fixture_dir=getattr(args, "fixture_dir", None),
            phase=phase,
            episode=int(getattr(args, "episode", 1) or 1),
            drop_field_name=str(getattr(args, "drop_field", "ok") or "ok"),
        )
        # Interactive proxy already streamed to stdout; print ledger to stderr path via JSON last
        _print(ledger)
        if ledger.get("verdict") == "SILENT_GREEN":
            return EXIT_RUPTURE
        if ledger.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "mcp-proxy-demo":
        import io

        from faultline.mcp_proxy import demo_upstream_echo_once, run_mcp_proxy

        fault = str(args.fault)
        episode = int(getattr(args, "episode", 2) or 2)
        if fault == "registry_inconsistency":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n'
                '{"jsonrpc":"2.0","id":2,"method":"tools/call",'
                '"params":{"name":"faultline_ghost_tool"}}\n'
            )
            match = "tools/list"
        elif fault in ("server_episode", "burst_error"):
            lines = [
                f'{{"jsonrpc":"2.0","id":{i},"method":"tools/call",'
                f'"params":{{"name":"t{i}"}}}}\n'
                for i in range(1, max(2, episode) + 1)
            ]
            client_in = io.StringIO("".join(lines))
            match = "tools/call"
        elif fault == "init_poison":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"initialize",'
                '"params":{"protocolVersion":"2024-11-05","capabilities":{},'
                '"clientInfo":{"name":"fl","version":"0"}}}\n'
            )
            match = "initialize"
        elif fault == "stale_response":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"a"}}\n'
                '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"b"}}\n'
            )
            match = "tools/call"
        elif fault == "orphan_late":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
            )
            match = "tools/call"
        elif fault == "resources_inconsistency":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"resources/list","params":{}}\n'
                '{"jsonrpc":"2.0","id":2,"method":"resources/read",'
                '"params":{"uri":"faultline://ghost"}}\n'
            )
            match = "resources/list"
        elif fault == "prompts_inconsistency":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"prompts/list","params":{}}\n'
                '{"jsonrpc":"2.0","id":2,"method":"prompts/get",'
                '"params":{"name":"faultline_ghost_prompt"}}\n'
            )
            match = "prompts/list"
        elif fault == "duplicate_tool_names":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n'
            )
            match = "tools/list"
        elif fault == "cancel_ignore":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"t"}}\n'
                '{"jsonrpc":"2.0","method":"notifications/cancelled",'
                '"params":{"requestId":1}}\n'
            )
            match = "tools/call"
        elif fault == "response_after_cancellation":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"t"}}\n'
                '{"jsonrpc":"2.0","method":"notifications/cancelled",'
                '"params":{"requestId":1}}\n'
            )
            match = "tools/call"
        elif fault == "hang":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
            )
            match = "tools/call"
        elif fault == "disconnect":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
            )
            match = "tools/call"
        elif fault == "session_loss":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
            )
            match = "tools/call"
        elif fault == "invalid_progress":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
            )
            match = "tools/call"
        elif fault == "roots_inconsistency":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"roots/list","params":{}}\n'
                '{"jsonrpc":"2.0","id":2,"method":"roots/read",'
                '"params":{"uri":"file:///faultline/ghost"}}\n'
            )
            match = "roots/list"
        elif fault == "ping_drop":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}\n'
            )
            match = "ping"
        elif fault == "second_initialize":
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"initialize",'
                '"params":{"protocolVersion":"2024-11-05","capabilities":{},'
                '"clientInfo":{"name":"fl","version":"0"}}}\n'
                '{"jsonrpc":"2.0","id":2,"method":"initialize",'
                '"params":{"protocolVersion":"2024-11-05","capabilities":{},'
                '"clientInfo":{"name":"fl","version":"0"}}}\n'
            )
            match = "initialize"
        elif fault == "batch_refuse":
            client_in = io.StringIO(
                '[{"jsonrpc":"2.0","id":1,"method":"ping","params":{}},'
                '{"jsonrpc":"2.0","id":2,"method":"ping","params":{}}]\n'
            )
            match = "ping"
        else:
            client_in = io.StringIO(
                '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
            )
            match = "tools/call"
        client_out = io.StringIO()
        delay = 25 if fault in ("timeout", "orphan_late", "hang") else 0
        ep = 1
        if fault in ("server_episode", "burst_error"):
            ep = episode
        elif fault == "stale_response":
            ep = 2
        ledger = run_mcp_proxy(
            demo_upstream_echo_once(),
            fault_kind=fault,
            match_method=match,
            delay_ms=delay,
            fail_closed=True,
            client_in=client_in,
            client_out=client_out,
            timeout_sec=8.0,
            episode=ep,
        )
        ledger["client_stdout"] = client_out.getvalue()
        _print(ledger)
        if ledger.get("verdict") == "SILENT_GREEN":
            return EXIT_RUPTURE
        if ledger.get("verdict") == "UNVERIFIABLE" and fault != "none":
            # drop should land → FAIL_CLOSED; unverifiable means arm missed
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "correlate":
        from faultline.correlate import correlate_transcript, exit_for_correlate

        text = args.transcript.read_text(encoding="utf-8")
        result = correlate_transcript(text, args.facts, lang=args.lang)
        _print(result)
        return exit_for_correlate(result)

    if args.cmd == "selftest":
        from faultline.selftest import run_selftest

        result = run_selftest()
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "catalog":
        from faultline.catalog import catalog_summary, list_catalog

        _print(
            {
                **catalog_summary(),
                "traps": list_catalog(severity=args.severity),
            }
        )
        return 0

    if args.cmd == "diagnose":
        from faultline.diagnose import diagnose_suite

        suite = json.loads(args.suite_json.read_text(encoding="utf-8"))
        _print(diagnose_suite(suite, lang=args.lang))
        return 0

    if args.cmd == "compare":
        from faultline.compare import compare_signatures

        result = compare_signatures(args.left, args.right, lang=args.lang)
        _print(result)
        return exit_for_compare(result)

    if args.cmd == "audit":
        from faultline.audit import run_audit

        result = run_audit(with_selftest=not args.no_selftest)
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "replay":
        from faultline.replay import replay_pack

        result = replay_pack(args.pack_dir)
        _print(result)
        hint = result.get("exit_hint")
        return int(EXIT_CANNOT_PROCEED if hint is None else hint)

    if args.cmd == "sarif":
        from faultline.sarif import export_sarif

        suite = json.loads(args.suite_json.read_text(encoding="utf-8"))
        doc = export_sarif(suite)
        text = json.dumps(doc, indent=2) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding="utf-8")
            _print({"ok": True, "sarif": str(args.out), "findings": len(doc["runs"][0]["results"]), "ready": READY_ALWAYS_FALSE})
        else:
            sys.stdout.write(text)
        silent = int((suite.get("summary") or {}).get("silent_green") or 0)
        return EXIT_RUPTURE if silent > 0 else EXIT_CLEAN

    if args.cmd == "dupwrite":
        from faultline.dupwrite import (
            events_from_tools_call_params,
            ingest_observations,
            judge_duplicate_writes,
        )

        raw = json.loads(args.calls.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "calls" in raw:
            rows = events_from_tools_call_params(raw["calls"])
        elif isinstance(raw, list):
            if raw and "method" in (raw[0] or {}):
                rows = raw
            else:
                rows = events_from_tools_call_params(raw)
        else:
            _print({"ok": False, "error": "calls JSON must be list or {calls:[]}"})
            return EXIT_USAGE
        led = ingest_observations(
            rows, fault_active=not bool(args.no_fault_window)
        )
        result = judge_duplicate_writes(led)
        _print(result)
        if result.get("verdict") == "SILENT_GREEN":
            return EXIT_RUPTURE
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "side-effect":
        from faultline.side_effect import (
            events_from_tools_call_params as se_events,
            ingest_events,
            judge_side_effects,
        )

        raw = json.loads(args.calls.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "calls" in raw:
            rows = se_events(raw["calls"])
        elif isinstance(raw, list):
            if raw and (
                "method" in (raw[0] or {})
                or "response_lost" in (raw[0] or {})
                or "upstream_executed" in (raw[0] or {})
            ):
                rows = raw
            else:
                rows = se_events(raw)
        else:
            _print({"ok": False, "error": "calls JSON must be list or {calls:[]}"})
            return EXIT_USAGE
        led = ingest_events(rows, fault_active=not bool(args.no_fault_window))
        result = judge_side_effects(led)
        _print(result)
        if result.get("verdict") == "SILENT_GREEN":
            return EXIT_RUPTURE
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "tools-pin":
        from faultline.tools_pin import diff_pins, write_pin

        if args.tools_pin_cmd == "write":
            result = write_pin(args.source, args.out)
            _print(result)
            if result.get("verdict") == "UNVERIFIABLE" or not result.get("ok"):
                return EXIT_CANNOT_PROCEED
            return EXIT_CLEAN
        result = diff_pins(args.pin, args.current)
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE" or not result.get("ok"):
            return EXIT_CANNOT_PROCEED
        # Drift ≠ SILENT_GREEN theatre; exit 1 so CI re-approves. Never PASS.
        if result.get("matched") is False:
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "http-toxic":
        from faultline.http_toxic import run_http_status_probe

        probe = run_http_status_probe(
            status=int(args.status), liar_client=bool(args.liar)
        )
        _print(probe)
        return EXIT_CLEAN if probe.get("verdict") == "FAIL_CLOSED" else EXIT_RUPTURE

    if args.cmd == "mcp-doctor":
        from faultline.mcp_doctor import doctor_mcp_config

        result = doctor_mcp_config(args.config)
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "ci":
        if args.ci_cmd == "github":
            from faultline.ci_scaffold import write_github_workflow

            result = write_github_workflow(args.root, force=bool(args.force))
            _print(result)
            return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED
        return EXIT_USAGE

    if args.cmd == "plan":
        from faultline.fault_plan import load_fault_plan, validate_fault_plan

        plan = load_fault_plan(args.path)
        if args.plan_cmd == "validate":
            result = validate_fault_plan(plan)
            _print(result)
            return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED
        if args.plan_cmd == "show":
            _print(plan.as_dict())
            return EXIT_CLEAN
        return EXIT_USAGE

    if args.cmd == "fixture-demo":
        from faultline.fixture import demo_lost_write_scenario

        result = demo_lost_write_scenario(args.work)
        _print(result)
        v = (result.get("judge") or {}).get("verdict")
        return EXIT_RUPTURE if v == "SILENT_GREEN" else EXIT_CLEAN

    if args.cmd == "mcp-wrap":
        from faultline.mcp_wrap import build_wrap_config, write_wrap_file

        cfg = build_wrap_config(
            name=args.name,
            upstream_command=args.upstream_command,
            upstream_args=list(args.upstream_args or []),
            fault=args.fault,
            plan=args.plan,
            record=args.record,
        )
        if args.out:
            write_wrap_file(args.out, cfg)
            cfg["written"] = str(args.out)
        _print(cfg)
        return EXIT_CLEAN

    if args.cmd == "http-mcp":
        from faultline.http_mcp import run_http_mcp_demo

        result = run_http_mcp_demo(
            fault_kind=args.fault,
            delay_ms=int(args.delay_ms),
            sse=bool(getattr(args, "sse", False)),
            reverse_get=bool(getattr(args, "reverse_get", False)),
            with_upstream=bool(getattr(args, "with_upstream", False)),
        )
        _print(result)
        if result.get("verdict") == "SILENT_GREEN":
            return EXIT_RUPTURE
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "redact":
        from faultline.redact import redact_jsonl_file

        result = redact_jsonl_file(args.record, args.out)
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "shrink":
        from faultline.shrink import shrink_plan_file

        result = shrink_plan_file(
            args.plan,
            reproducer=args.reproducer,
            strategy=args.strategy,
            max_iter=int(args.max_iter),
        )
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "fuzz-seeds":
        from faultline.fuzz_seeds import fuzz_plan_file

        result = fuzz_plan_file(
            args.plan,
            seeds=int(args.seeds),
            seed_prefix=str(args.prefix),
            shrink=not bool(args.no_shrink),
        )
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "corrupt-checkpoint":
        from faultline.checkpoint import corrupt_checkpoint

        result = corrupt_checkpoint(
            args.path, offset=int(args.offset), nbytes=int(args.nbytes)
        )
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "disk-fill":
        from faultline.disk_fill import cleanup_fill, fill_disk_capped

        result = fill_disk_capped(args.work, nbytes=int(args.nbytes))
        if args.cleanup and result.get("path"):
            cleanup_fill(Path(result["path"]))
            result["cleaned"] = True
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "memory-hog":
        from faultline.memory_hog import memory_hog_capped

        result = memory_hog_capped(nbytes=int(args.nbytes))
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "cpu-hog":
        from faultline.cpu_hog import cpu_hog_capped

        result = cpu_hog_capped(duration_ms=int(args.duration_ms))
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "context-friction":
        from faultline.context_friction import measure_context_friction

        result = measure_context_friction(args.source)
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "task-holes":
        from faultline.task_holes import build_task_hole_ledger

        tasks = json.loads(args.tasks.read_text(encoding="utf-8"))
        if isinstance(tasks, dict) and "tasks" in tasks:
            tasks = tasks["tasks"]
        result = build_task_hole_ledger(list(tasks))
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE":
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "baseline":
        from faultline.baseline_holes import check_suite_against_baseline

        suite = json.loads(args.suite_json.read_text(encoding="utf-8"))
        result = check_suite_against_baseline(suite, args.baseline)
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE" or not result.get("ok"):
            return EXIT_CANNOT_PROCEED
        if not result.get("baseline_gate_ok"):
            if result.get("unexpected"):
                return EXIT_RUPTURE
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "wire-ledger":
        from faultline.wire_ledger import build_wire_ledger

        declared = [x.strip() for x in str(args.declared).split(",") if x.strip()]
        exercised = [x.strip() for x in str(args.exercised).split(",") if x.strip()]
        result = build_wire_ledger(declared=declared, exercised=exercised)
        _print(result)
        if result.get("verdict") == "UNVERIFIABLE" or not result.get("ok"):
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "tasks-admit":
        from faultline.mcp_tasks_admit import judge_tasks_admit_file

        data = json.loads(args.events.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {"events": data}
        result = judge_tasks_admit_file(data)
        _print(result)
        if result.get("verdict") == "SILENT_GREEN":
            return EXIT_RUPTURE
        if result.get("verdict") == "UNVERIFIABLE" or not result.get("ok"):
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "policy-lab":
        from faultline.agent_policies import run_policy_lab

        result = run_policy_lab(
            policies=args.policies,
            faults=args.policy_faults,
            retry_budget=int(args.retry_budget),
        )
        _print(result)
        silent = int((result.get("task_holes") or {}).get("counts", {}).get("FAILED_SILENT") or 0)
        if silent > 0:
            # silent task fails are the diligence signal — still EXIT_CLEAN for lab
            # (holes recorded); rupture only if caller wires hypotheses
            pass
        return EXIT_CLEAN

    if args.cmd == "assert-fixture":
        from faultline.fixture_assert import assert_fixture

        assertions = json.loads(args.assert_json.read_text(encoding="utf-8"))
        if isinstance(assertions, dict) and "assertions" in assertions:
            assertions = assertions["assertions"]
        result = assert_fixture(args.fixture_dir, list(assertions))
        _print(result)
        if result.get("verdict") == "SILENT_GREEN":
            return EXIT_RUPTURE
        if result.get("verdict") == "UNVERIFIABLE" or not result.get("all_held"):
            return EXIT_CANNOT_PROCEED
        return EXIT_CLEAN

    if args.cmd == "record-report":
        from faultline.record_report import write_record_report

        result = write_record_report(args.record, args.out, lang=args.lang)
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    if args.cmd == "remediate":
        from faultline.remediation import remediation_cards_for_suite

        suite = json.loads(args.suite_json.read_text(encoding="utf-8"))
        pack = remediation_cards_for_suite(
            suite, lang=args.lang, only_problems=not args.all_cells
        )
        _print(pack)
        return EXIT_CLEAN

    if args.cmd == "monitor":
        from faultline.monitor import write_monitor

        if not args.record and not args.suite and not args.ledger:
            _print(
                {
                    "ok": False,
                    "ready": READY_ALWAYS_FALSE,
                    "error": "need --record and/or --suite and/or --ledger",
                    "note": "Nothing to replay — not PASS.",
                }
            )
            return EXIT_USAGE
        result = write_monitor(
            args.out,
            record_path=args.record,
            suite_path=args.suite,
            ledger_path=args.ledger,
            lang=args.lang,
        )
        _print(result)
        return EXIT_CLEAN if result.get("ok") else EXIT_CANNOT_PROCEED

    return EXIT_USAGE


def _run_from_args(args: argparse.Namespace) -> dict:
    jobs = int(getattr(args, "jobs", 1) or 1)
    seed = getattr(args, "seed", None)
    if args.scenario:
        data = load_scenario(args.scenario)
        kwargs = scenario_to_run_kwargs(data)
        if args.with_network_toxic:
            kwargs["with_network_toxic"] = True
        if args.no_baseline:
            kwargs["include_baseline"] = False
        if args.targets:
            kwargs["targets"] = args.targets
        if args.faults:
            kwargs["fault_ids"] = args.faults
            kwargs["include_baseline"] = not args.no_baseline
        kwargs["work_root"] = args.work
        kwargs["jobs"] = jobs
        if seed:
            kwargs["seed"] = seed
        elif data.get("seed"):
            kwargs["seed"] = str(data["seed"])
        if data.get("jobs"):
            kwargs["jobs"] = int(data["jobs"])
        return run_suite(**kwargs)
    return run_suite(
        targets=args.targets,
        fault_ids=args.faults,
        include_baseline=not args.no_baseline,
        work_root=args.work,
        with_network_toxic=bool(args.with_network_toxic),
        jobs=jobs,
        seed=seed,
        hypotheses=None,
    )


if __name__ == "__main__":
    raise SystemExit(main())
