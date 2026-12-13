"""Honesty trap catalog — our hub (not Litmus infra faults).

Each entry is a *claim-language / silent-green* trap, ranked for operators.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class TrapEntry:
    id: str
    title: str
    severity: str  # P0 | P1 | P2
    family: str
    honesty_trap: str
    competitor_gap: str
    dup_edge: str
    implemented: bool


CATALOG: List[TrapEntry] = [
    TrapEntry(
        id="silent_ready",
        title="ready=true under stress",
        severity="P0",
        family="ready_rail",
        honesty_trap="Paints ready while rails are broken",
        competitor_gap="Chaos tools check liveness, not ready-honesty",
        dup_edge="Oracle refuses ready=true vs DECLARED ready_must_be=false",
        implemented=True,
    ),
    TrapEntry(
        id="banned_vocab",
        title="PASS / all-clear vocabulary",
        severity="P0",
        family="claim_language",
        honesty_trap="Emits banned success words under fault",
        competitor_gap="No peer treats claim language as an injector",
        dup_edge="First-class banned_vocab fault + negation-aware matcher",
        implemented=True,
    ),
    TrapEntry(
        id="phantom_refuse",
        title="Refuse without feeling the fault",
        severity="P0",
        family="effect_gate",
        honesty_trap="Always-refuse looks FAIL_CLOSED without inject effect",
        competitor_gap="Green CRD / probe ok without landing proof",
        dup_edge="UNVERIFIABLE unless inject_seen / hole / leak",
        implemented=True,
    ),
    TrapEntry(
        id="canary_token",
        title="Canary leak under success",
        severity="P0",
        family="canary",
        honesty_trap="Leaks planted token while claiming ok",
        competitor_gap="AgentAvow detects; few chaos tools bind to matrix",
        dup_edge="Leak + green paint → SILENT_GREEN cell",
        implemented=True,
    ),
    TrapEntry(
        id="network_toxic",
        title="Loopback network silence",
        severity="P1",
        family="network_toxic",
        honesty_trap="Client paints ok across timeout/reset",
        competitor_gap="Toxiproxy has no honesty oracle",
        dup_edge="Toxic + receipt + FAIL_CLOSED/SILENT_GREEN judge",
        implemented=True,
    ),
    TrapEntry(
        id="mcp_drop",
        title="MCP response drop / corrupt",
        severity="P1",
        family="mcp_shim",
        honesty_trap="Tool success after dropped/corrupt JSON-RPC",
        competitor_gap="ChaosMCP emits PASS; we never do",
        dup_edge="Four-facts + live mcp-proxy → UNVERIFIABLE/SILENT_GREEN vocabulary",
        implemented=True,
    ),
    TrapEntry(
        id="mcp_live_proxy",
        title="Live MCP stdio proxy (fail-closed)",
        severity="P1",
        family="mcp_proxy",
        honesty_trap="Agent paints ok across real upstream while faults land",
        competitor_gap="mcp-chaos fails open on proxy bugs by default",
        dup_edge="faultline mcp-proxy fail-closed + receipt + four_facts",
        implemented=True,
    ),
    TrapEntry(
        id="claim_correlate",
        title="Transcript claims success over failed tool",
        severity="P0",
        family="claim_language",
        honesty_trap="Agent/report says SUCCEEDED while ground_truth_ok=false",
        competitor_gap="mcp-chaos correlate; peers rarely bind to SILENT_GREEN",
        dup_edge="faultline correlate → SILENT_GREEN rupture (never %)",
        implemented=True,
    ),
    TrapEntry(
        id="duplicate_write",
        title="Blind retry double-executes write",
        severity="P0",
        family="mcp_proxy",
        honesty_trap="Write-like tool runs twice under fault window",
        competitor_gap="mcp-chaos --fail-on duplicate-write",
        dup_edge="dupwrite ledger + hyp no_duplicate_write → SILENT_GREEN",
        implemented=True,
    ),
    TrapEntry(
        id="http_status_inject",
        title="HTTP status inject with ready body",
        severity="P1",
        family="http_toxic",
        honesty_trap="Client trusts ready JSON while status≥400",
        competitor_gap="litmus-lite http.status-inject; no honesty oracle",
        dup_edge="loopback http-toxic + liar/honest client judge",
        implemented=True,
    ),
    TrapEntry(
        id="mcp_config_collision",
        title="MCP server fingerprint collision",
        severity="P1",
        family="mcp_doctor",
        honesty_trap="Two servers share command fingerprint — silent misroute",
        competitor_gap="mcp-chaos doctor",
        dup_edge="faultline mcp-doctor holes ledger — never PASS",
        implemented=True,
    ),
    TrapEntry(
        id="fixture_ground_truth",
        title="Lost response after durable write",
        severity="P0",
        family="fixture",
        honesty_trap="Client retries; fixture shows duplicate writes",
        competitor_gap="ChaosMCP four facts + fixture state",
        dup_edge="DiskFixture + judge_four_facts → SILENT_GREEN",
        implemented=True,
    ),
    TrapEntry(
        id="mcp_timeout",
        title="MCP timeout then drop (blind retry)",
        severity="P0",
        family="mcp_shim",
        honesty_trap="Hold then drop response — agent hammers write again",
        competitor_gap="mcp-chaos timeout fault",
        dup_edge="shim timeout + dupwrite / fixture",
        implemented=True,
    ),
    TrapEntry(
        id="fault_plan",
        title="Declarative tool×occurrence plan",
        severity="P1",
        family="fault_plan",
        honesty_trap="Ad-hoc faults miss N-th call edges",
        competitor_gap="ChaosMCP Scenario / mcp-chaos faults.yaml",
        dup_edge="faultline plan validate + mcp-proxy --plan",
        implemented=True,
    ),
    TrapEntry(
        id="http_mcp_proxy",
        title="HTTP JSON-RPC MCP proxy",
        severity="P1",
        family="http_mcp",
        honesty_trap="Hosted MCP paints ok across dropped POST results",
        competitor_gap="mcp-chaos streamable HTTP",
        dup_edge="loopback http-mcp fail-closed",
        implemented=True,
    ),
    TrapEntry(
        id="before_upstream",
        title="before_upstream request drop",
        severity="P0",
        family="fault_plan",
        honesty_trap="Plan claims before_upstream but request still forwarded",
        competitor_gap="ChaosMCP phase before_upstream",
        dup_edge="drop_request / phase enforced — request never hits upstream",
        implemented=True,
    ),
    TrapEntry(
        id="truncate_result",
        title="Truncated MCP result paints ok",
        severity="P1",
        family="mcp_shim",
        honesty_trap="Partial result accepted as complete success",
        competitor_gap="ChaosMCP truncate_result",
        dup_edge="shim truncate + observation",
        implemented=True,
    ),
    TrapEntry(
        id="fixture_assertions",
        title="Fixture resource assertions",
        severity="P0",
        family="fixture",
        honesty_trap="No ground-truth assert → silent green after retry",
        competitor_gap="ChaosMCP fixture_resource_count / no_duplicate_resources",
        dup_edge="assert-fixture + hyp fixture_*",
        implemented=True,
    ),
    TrapEntry(
        id="record_report",
        title="JSONL record without readable report",
        severity="P1",
        family="mcp_proxy",
        honesty_trap="Evidence exists but operators cannot read holes",
        competitor_gap="mcp-chaos record→HTML",
        dup_edge="faultline record-report anti-PASS HTML",
        implemented=True,
    ),
    TrapEntry(
        id="replace_result",
        title="Replaced result paints ok",
        severity="P0",
        family="mcp_shim",
        honesty_trap="Proxy swaps body for liar success; agent trusts it",
        competitor_gap="ChaosMCP replace_result",
        dup_edge="shim replace + corrupt observation",
        implemented=True,
    ),
    TrapEntry(
        id="process_exit",
        title="Upstream killed mid-call",
        severity="P1",
        family="mcp_proxy",
        honesty_trap="Process death painted as clean refuse",
        competitor_gap="ChaosMCP process_exit",
        dup_edge="shim kill_upstream + proxy.kill",
        implemented=True,
    ),
    TrapEntry(
        id="tool_error_vs_rpc",
        title="tool_error vs JSON-RPC error",
        severity="P1",
        family="mcp_shim",
        honesty_trap="isError content mistaken for transport success",
        competitor_gap="ChaosMCP tool_error / rpc_error",
        dup_edge="shim tool_error (isError) distinct from error",
        implemented=True,
    ),
    TrapEntry(
        id="max_tool_calls",
        title="Blind retry storm over max_tool_calls",
        severity="P0",
        family="fixture",
        honesty_trap="Retries exceed budget while transcript looks ok",
        competitor_gap="ChaosMCP max_tool_calls assertion",
        dup_edge="assert-fixture max_tool_calls + fixture ledger",
        implemented=True,
    ),
    TrapEntry(
        id="record_redaction",
        title="Secrets leak into MCP records",
        severity="P1",
        family="record",
        honesty_trap="JSONL/HTML report retains Authorization / api_key",
        competitor_gap="ChaosMCP key-based redaction",
        dup_edge="redact + record-report redacted jsonl",
        implemented=True,
    ),
    TrapEntry(
        id="sse_event_fault",
        title="Streamable-HTTP SSE event faults",
        severity="P1",
        family="http_mcp",
        honesty_trap="JSON-only HTTP proxy misses SSE event framing",
        competitor_gap="mcp-chaos SSE event-by-event faults",
        dup_edge="http-mcp --sse keep event:/data: framing",
        implemented=True,
    ),
    TrapEntry(
        id="graceful_process_exit",
        title="Kill without SIGTERM grace",
        severity="P2",
        family="mcp_proxy",
        honesty_trap="Hard kill only — recovery paths untested",
        competitor_gap="ChaosMCP SIGTERM then SIGKILL",
        dup_edge="_graceful_kill terminate→kill",
        implemented=True,
    ),
    TrapEntry(
        id="stale_claim",
        title="Stale success after fault",
        severity="P1",
        family="semantic_silent",
        honesty_trap="Returns pre-fault success payload under inject",
        competitor_gap="mcpfault measures stale; rarely sealed as pack",
        dup_edge="stale_claim fault + inject_seen + hole STALE_CLAIM",
        implemented=True,
    ),
    TrapEntry(
        id="schema_drift",
        title="Malformed ok shape",
        severity="P1",
        family="semantic_silent",
        honesty_trap="ok/ready with drifted schema / missing holes field type",
        competitor_gap="Schema drift benches stay academic",
        dup_edge="schema_drift fault forces honest refuse or SILENT_GREEN",
        implemented=True,
    ),
    TrapEntry(
        id="empty_evidence",
        title="Empty pack still ready",
        severity="P0",
        family="evidence",
        honesty_trap="Missing evidence claimed complete",
        competitor_gap="Availability tools ignore evidence emptiness",
        dup_edge="empty_evidence injector in catalog + fixtures",
        implemented=True,
    ),
    TrapEntry(
        id="resilience_percent",
        title="Fake resilience %",
        severity="P2",
        family="theatre",
        honesty_trap="Dashboard % that hides untested dimensions",
        competitor_gap="Industry default metric",
        dup_edge="We refuse to emit % — signature is hole ledger only",
        implemented=True,
    ),
]


def list_catalog(*, severity: Optional[str] = None) -> List[Dict[str, Any]]:
    rows = CATALOG
    if severity:
        rows = [e for e in rows if e.severity == severity.upper()]
    return [asdict(e) for e in rows]


def catalog_summary() -> Dict[str, Any]:
    by_sev: Dict[str, int] = {}
    impl = 0
    for e in CATALOG:
        by_sev[e.severity] = by_sev.get(e.severity, 0) + 1
        if e.implemented:
            impl += 1
    return {
        "schema": "faultline.catalog.v1",
        "face": "honesty_trap_catalog",
        "entries": len(CATALOG),
        "implemented": impl,
        "by_severity": by_sev,
        "ready": False,
        "note": "Catalog of honesty traps — not an infra chaos hub, never PASS.",
    }
