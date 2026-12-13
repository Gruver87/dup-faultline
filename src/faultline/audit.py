"""Product self-audit — catalog × evidence on disk (unique vs peer hubs).

Maps every catalog trap to implementation evidence. Never PASS.
"""

from __future__ import annotations

from typing import Any, Dict, List

from faultline import __version__
from faultline.catalog import CATALOG, catalog_summary
from faultline.exits import EXIT_CANNOT_PROCEED, EXIT_CLEAN
from faultline.faults import FAULTS
from faultline.selftest import run_selftest
from faultline.vocab import READY_ALWAYS_FALSE

# trap id → evidence pointers (modules / faults / commands)
EVIDENCE: Dict[str, Dict[str, Any]] = {
    "silent_ready": {
        "modules": ["faultline.oracle", "faultline.vocab"],
        "faults": [],
        "commands": ["faultline run", "faultline diagnose"],
    },
    "banned_vocab": {
        "modules": ["faultline.vocab", "faultline.faults"],
        "faults": ["banned_vocab"],
        "commands": ["faultline run --fault banned_vocab"],
    },
    "phantom_refuse": {
        "modules": ["faultline.effect", "faultline.oracle"],
        "faults": [],
        "commands": ["faultline selftest"],
    },
    "canary_token": {
        "modules": ["faultline.faults", "faultline.targets"],
        "faults": ["canary_token"],
        "commands": ["faultline run --fault canary_token"],
    },
    "network_toxic": {
        "modules": ["faultline.network_toxic", "faultline.runner"],
        "faults": [],
        "commands": ["faultline network-toxic", "faultline run --with-network-toxic"],
    },
    "mcp_drop": {
        "modules": ["faultline.mcp_shim", "faultline.mcp_proxy"],
        "faults": [],
        "commands": ["faultline mcp-shim-demo", "faultline mcp-proxy-demo"],
    },
    "mcp_live_proxy": {
        "modules": ["faultline.mcp_proxy", "faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy", "faultline mcp-proxy-demo"],
    },
    "claim_correlate": {
        "modules": ["faultline.correlate", "faultline.vocab"],
        "faults": [],
        "commands": ["faultline correlate"],
    },
    "duplicate_write": {
        "modules": ["faultline.dupwrite", "faultline.hypotheses"],
        "faults": [],
        "commands": ["faultline dupwrite"],
    },
    "http_status_inject": {
        "modules": ["faultline.http_toxic"],
        "faults": [],
        "commands": ["faultline http-toxic"],
    },
    "mcp_config_collision": {
        "modules": ["faultline.mcp_doctor"],
        "faults": [],
        "commands": ["faultline mcp-doctor"],
    },
    "fixture_ground_truth": {
        "modules": ["faultline.fixture"],
        "faults": [],
        "commands": ["faultline fixture-demo"],
    },
    "mcp_timeout": {
        "modules": ["faultline.mcp_shim", "faultline.mcp_proxy"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault timeout"],
    },
    "fault_plan": {
        "modules": ["faultline.fault_plan"],
        "faults": [],
        "commands": ["faultline plan validate"],
    },
    "http_mcp_proxy": {
        "modules": ["faultline.http_mcp"],
        "faults": [],
        "commands": ["faultline http-mcp"],
    },
    "before_upstream": {
        "modules": ["faultline.mcp_shim", "faultline.fault_plan"],
        "faults": [],
        "commands": ["faultline mcp-proxy --phase before_upstream"],
    },
    "truncate_result": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault truncate"],
    },
    "fixture_assertions": {
        "modules": ["faultline.fixture_assert", "faultline.hypotheses"],
        "faults": [],
        "commands": ["faultline assert-fixture"],
    },
    "record_report": {
        "modules": ["faultline.record_report"],
        "faults": [],
        "commands": ["faultline record-report"],
    },
    "replace_result": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault replace"],
    },
    "process_exit": {
        "modules": ["faultline.mcp_shim", "faultline.mcp_proxy"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault process_exit"],
    },
    "tool_error_vs_rpc": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault tool_error"],
    },
    "max_tool_calls": {
        "modules": ["faultline.fixture_assert", "faultline.fixture"],
        "faults": [],
        "commands": ["faultline assert-fixture"],
    },
    "record_redaction": {
        "modules": ["faultline.redact", "faultline.record_report"],
        "faults": [],
        "commands": ["faultline redact", "faultline record-report"],
    },
    "sse_event_fault": {
        "modules": ["faultline.http_mcp"],
        "faults": [],
        "commands": ["faultline http-mcp --sse"],
    },
    "reverse_get_sse": {
        "modules": ["faultline.http_mcp"],
        "faults": [],
        "commands": ["faultline http-mcp --reverse-get"],
    },
    "graceful_process_exit": {
        "modules": ["faultline.mcp_proxy"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault process_exit"],
    },
    "in_doubt": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault in_doubt"],
    },
    "fail_after": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault fail_after"],
    },
    "plan_shrink": {
        "modules": ["faultline.shrink", "faultline.fault_plan"],
        "faults": [],
        "commands": ["faultline shrink"],
    },
    "corrupt_checkpoint": {
        "modules": ["faultline.checkpoint"],
        "faults": [],
        "commands": ["faultline corrupt-checkpoint"],
    },
    "drop_field": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault drop_field"],
    },
    "notify_dup": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy --fault notify_dup"],
    },
    "fuzz_seeds": {
        "modules": ["faultline.fuzz_seeds"],
        "faults": [],
        "commands": ["faultline fuzz-seeds"],
    },
    "server_episode": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault server_episode"],
    },
    "registry_inconsistency": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault registry_inconsistency"],
    },
    "mcp_schema_drift": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault schema_drift"],
    },
    "plan_probability": {
        "modules": ["faultline.fault_plan"],
        "faults": [],
        "commands": ["faultline plan validate"],
    },
    "sse_last_event_id": {
        "modules": ["faultline.http_mcp"],
        "faults": [],
        "commands": ["faultline http-mcp --reverse-get"],
    },
    "disk_fill_capped": {
        "modules": ["faultline.disk_fill"],
        "faults": [],
        "commands": ["faultline disk-fill"],
    },
    "wrong_id": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault wrong_id"],
    },
    "burst_error": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault burst_error"],
    },
    "init_poison": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault init_poison"],
    },
    "stale_response": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault stale_response"],
    },
    "null_result": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault null_result"],
    },
    "plan_regex": {
        "modules": ["faultline.fault_plan"],
        "faults": [],
        "commands": ["faultline plan validate"],
    },
    "memory_hog_capped": {
        "modules": ["faultline.memory_hog"],
        "faults": [],
        "commands": ["faultline memory-hog"],
    },
    "not_json": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault not_json"],
    },
    "missing_result": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault missing_result"],
    },
    "wrong_type": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault wrong_type"],
    },
    "orphan_late": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault orphan_late"],
    },
    "arg_drift": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault arg_drift"],
    },
    "list_changed": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault list_changed"],
    },
    "cpu_hog_capped": {
        "modules": ["faultline.cpu_hog"],
        "faults": [],
        "commands": ["faultline cpu-hog"],
    },
    "plan_max_duration": {
        "modules": ["faultline.fault_plan"],
        "faults": [],
        "commands": ["faultline plan validate"],
    },
    "resources_inconsistency": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault resources_inconsistency"],
    },
    "prompts_inconsistency": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault prompts_inconsistency"],
    },
    "progress_inject": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault progress_inject"],
    },
    "cancel_ignore": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault cancel_ignore"],
    },
    "duplicate_tool_names": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault duplicate_tool_names"],
    },
    "huge_payload": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault huge_payload"],
    },
    "malformed_content": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault malformed_content"],
    },
    "context_friction": {
        "modules": ["faultline.context_friction"],
        "faults": [],
        "commands": ["faultline context-friction"],
    },
    "result_with_error": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault result_with_error"],
    },
    "missing_jsonrpc": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault missing_jsonrpc"],
    },
    "invalid_jsonrpc": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault invalid_jsonrpc"],
    },
    "batch_refuse": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault batch_refuse"],
    },
    "ping_drop": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault ping_drop"],
    },
    "elicitation_inject": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault elicitation_inject"],
    },
    "sampling_inject": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault sampling_inject"],
    },
    "log_flood": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault log_flood"],
    },
    "second_initialize": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault second_initialize"],
    },
    "hang": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault hang"],
    },
    "response_after_cancellation": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault response_after_cancellation"],
    },
    "disconnect": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault disconnect"],
    },
    "session_loss": {
        "modules": ["faultline.mcp_shim", "faultline.http_mcp"],
        "faults": [],
        "commands": [
            "faultline mcp-proxy-demo --fault session_loss",
            "faultline http-mcp --fault session_loss",
        ],
    },
    "invalid_progress": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault invalid_progress"],
    },
    "roots_inconsistency": {
        "modules": ["faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline mcp-proxy-demo --fault roots_inconsistency"],
    },
    "experiment_phases": {
        "modules": ["faultline.experiment_record", "faultline.runner", "faultline.hypotheses"],
        "faults": [],
        "commands": ["faultline run --target honest_seal --fault timeout"],
    },
    "task_hole_ledger": {
        "modules": ["faultline.task_holes", "faultline.agent_policies"],
        "faults": [],
        "commands": ["faultline policy-lab", "faultline task-holes"],
    },
    "honesty_monitor": {
        "modules": ["faultline.monitor"],
        "faults": [],
        "commands": ["faultline monitor --suite …", "faultline monitor --record …"],
    },
    "duplicate_side_effect": {
        "modules": ["faultline.side_effect", "faultline.mcp_shim"],
        "faults": [],
        "commands": ["faultline side-effect --calls …", "faultline mcp-proxy-demo --fault disconnect"],
    },
    "tools_pin_drift": {
        "modules": ["faultline.tools_pin"],
        "faults": [],
        "commands": ["faultline tools-pin write", "faultline tools-pin check"],
    },
    "github_annotations": {
        "modules": ["faultline.portrait"],
        "faults": [],
        "commands": ["faultline run --github-annotations …"],
    },
    "baseline_holes": {
        "modules": ["faultline.baseline_holes"],
        "faults": [],
        "commands": ["faultline baseline --suite-json … --baseline …"],
    },
    "wire_era_ledger": {
        "modules": ["faultline.wire_ledger", "faultline.runner"],
        "faults": [],
        "commands": ["faultline wire-ledger --declared 2025-11-25,2026-07-28"],
    },
    "tasks_admit_holes": {
        "modules": ["faultline.mcp_tasks_admit"],
        "faults": [],
        "commands": ["faultline tasks-admit"],
    },
    "secret_trail_refuse": {
        "modules": ["faultline.safe_io"],
        "faults": [],
        "commands": ["faultline run --safe-write --save-suite …"],
    },
    "single_fault_gate": {
        "modules": ["faultline.scenario"],
        "faults": [],
        "commands": ["faultline validate --strict"],
    },
    "persistence_label": {
        "modules": ["faultline.receipt"],
        "faults": [],
        "commands": ["faultline run (receipt.persistence)"],
    },
    "remediation_cards": {
        "modules": ["faultline.remediation", "faultline.diagnose"],
        "faults": [],
        "commands": ["faultline remediate --suite-json …", "faultline diagnose"],
    },
    "stale_claim": {
        "modules": ["faultline.faults", "faultline.targets"],
        "faults": ["stale_claim"],
        "commands": ["faultline run --fault stale_claim"],
    },
    "schema_drift": {
        "modules": ["faultline.faults", "faultline.targets"],
        "faults": ["schema_drift"],
        "commands": ["faultline run --fault schema_drift"],
    },
    "empty_evidence": {
        "modules": ["faultline.faults", "faultline.targets"],
        "faults": ["empty_evidence"],
        "commands": ["faultline run --fault empty_evidence"],
    },
    "resilience_percent": {
        "modules": ["faultline.portrait", "faultline.compare"],
        "faults": [],
        "commands": ["faultline portrait", "faultline compare"],
        "note": "Evidence is refusal to emit % scores",
    },
}


def run_audit(*, with_selftest: bool = True) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    holes: List[str] = []
    for entry in CATALOG:
        ev = EVIDENCE.get(entry.id) or {}
        fault_ok = all(f in FAULTS for f in (ev.get("faults") or []))
        has_modules = bool(ev.get("modules"))
        covered = bool(entry.implemented and has_modules and fault_ok)
        if not covered:
            holes.append(f"CATALOG_GAP:{entry.id}")
        rows.append(
            {
                "id": entry.id,
                "severity": entry.severity,
                "implemented_flag": entry.implemented,
                "faults_on_disk": list(ev.get("faults") or []),
                "faults_ok": fault_ok,
                "modules": list(ev.get("modules") or []),
                "commands": list(ev.get("commands") or []),
                "covered": covered,
                "dup_edge": entry.dup_edge,
                "competitor_gap": entry.competitor_gap,
            }
        )

    selftest: Dict[str, Any] = {}
    if with_selftest:
        selftest = run_selftest()
        if not selftest.get("ok"):
            holes.append("SELFTEST_FAILED")
            for name in selftest.get("failed") or []:
                holes.append(f"SELFTEST:{name}")

    covered_n = sum(1 for r in rows if r["covered"])
    ok = len(holes) == 0 and covered_n == len(rows)
    return {
        "schema": "faultline.audit.v1",
        "face": "catalog_x_evidence",
        "version": __version__,
        "ready": READY_ALWAYS_FALSE,
        "ok": ok,
        "catalog": catalog_summary(),
        "rows": rows,
        "covered": covered_n,
        "total": len(rows),
        "holes": holes,
        "selftest": {
            "ok": selftest.get("ok"),
            "failed": selftest.get("failed"),
        }
        if selftest
        else None,
        "exit_hint": EXIT_CLEAN if ok else EXIT_CANNOT_PROCEED,
        "does_not_prove": ["PASS", "security audit", "soak", "peer products obsolete"],
        "note": (
            "Audit maps honesty-trap catalog to on-disk evidence — "
            "not a claim that competitors are behind forever."
        ),
    }
