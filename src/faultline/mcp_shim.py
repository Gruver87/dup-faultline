"""MCP stdio JSON-RPC fault shim (ChaosMCP / mcpfault / mcp-chaos inspired).

Sits between client and upstream MCP server on stdio. Injects drop / delay /
corrupt / error / empty / duplicate on matching tool responses. Local process
only — not a network service. Verdict stays in Faultline oracle; shim only
emits observations + receipts.

Fail-closed default: malformed JSON that looks like RPC is refused (not
silently forwarded) when fail_closed=True — invert of mcp-chaos fail-open.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional  # Any: plan_armer

from faultline.mcp_fault_kinds import FAULT_KINDS, HANG_HARD_CAP_MS
from faultline.side_effect import SideEffectLedger

# Re-export for existing `from faultline.mcp_shim import FAULT_KINDS` callers
__all_shim_kinds__ = ("FAULT_KINDS", "HANG_HARD_CAP_MS")

# Response-lost-after-exec kinds (blind-retry duplicate side-effect surface)
_RESPONSE_LOST_KINDS = frozenset(
    {"disconnect", "drop", "in_doubt", "timeout", "orphan_late"}
)


@dataclass
class McpShimFault:
    """One inject rule for a JSON-RPC message stream."""

    kind: str  # see FAULT_KINDS
    delay_ms: int = 0
    match_method: Optional[str] = None  # e.g. tools/call
    applied: int = 0
    rate_limit_remaining: int = 0  # for rate_limit: allow N then error
    # timeout default hold — tests override via delay_ms; prod-ish 30s
    timeout_ms: int = 30_000
    phase: str = "after_upstream"  # after_upstream | before_upstream
    truncate_chars: int = 32  # for truncate kind
    replace_payload: Optional[Dict[str, Any]] = None  # for replace
    jitter_seed: str = "faultline"  # deterministic jitter
    drop_field_name: str = "ok"  # for drop_field
    episode: int = 1  # consecutive matching responses to fault (burst)
    # server_episode: remaining tools/call responses to degrade (correlated burst)
    server_episode_remaining: int = 0
    server_episode_inject: str = "error"  # underlying inject during episode
    server_episode_exhausted: bool = False  # do not re-arm after window ends
    burst_remaining: int = 0  # burst_error window
    burst_exhausted: bool = False
    ghost_tool: str = "faultline_ghost_tool"  # registry_inconsistency
    ghost_resource: str = "faultline://ghost"  # resources_inconsistency
    ghost_prompt: str = "faultline_ghost_prompt"  # prompts_inconsistency
    ghost_root: str = "file:///faultline/ghost"  # roots_inconsistency
    wrong_id_offset: int = 1  # wrong_id: id + offset (or string marker if non-int)
    # arg_drift: rename map (old→new); empty → suffix _v2 on all argument keys
    arg_rename: Optional[Dict[str, str]] = None
    huge_chars: int = 65_536  # huge_payload size (capped in handler)
    progress_steps: int = 3  # progress_inject / log_flood count
    hang_ms: int = 0  # hang hold; 0 → delay_ms or 100; capped by HANG_HARD_CAP_MS

    def __post_init__(self) -> None:
        if self.kind not in FAULT_KINDS:
            raise ValueError(
                f"unknown MCP shim fault kind {self.kind!r}; known={sorted(FAULT_KINDS)}"
            )


@dataclass
class McpShimObservation:
    request_id: Any
    method: str
    fault_kind: str
    upstream_forwarded: bool
    response_emitted: bool
    corrupt: bool = False
    note: str = ""


@dataclass
class McpStdioShim:
    """Byte-line JSON-RPC fault engine (deterministic, no RNG theatre)."""

    fault: McpShimFault = field(default_factory=lambda: McpShimFault(kind="none"))
    observations: List[McpShimObservation] = field(default_factory=list)
    fail_closed: bool = True  # DUP invert: refuse silent forward on parse chaos
    internal_errors: int = 0
    plan_armer: Any = None  # Optional PlanArmer — avoid cycle at import
    kill_upstream: bool = False  # process_exit → proxy must kill
    registry_ghost_injected: bool = False  # tools/list already poisoned
    pending_inject: Optional[str] = None  # one-shot response kind override
    last_ok_result: Optional[Dict[str, Any]] = None  # stale_response cache
    cancel_seen: bool = False  # notifications/cancelled observed
    initialize_count: int = 0  # second_initialize tracking
    disconnect_transport: bool = False  # disconnect → proxy must cut pipes
    # Blind-retry / duplicate side-effect after lost response (0.2.28)
    side_effects: SideEffectLedger = field(default_factory=SideEffectLedger)
    pending_tool_calls: Dict[Any, tuple] = field(default_factory=dict)

    def process_line(self, line: str) -> Optional[str]:
        """Return line to emit downstream, or None if dropped."""
        raw = line.strip()
        if not raw:
            return line
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            if self.fail_closed and ("jsonrpc" in raw.lower() or raw.startswith("{")):
                self.internal_errors += 1
                self.observations.append(
                    McpShimObservation(
                        request_id=None,
                        method="(parse)",
                        fault_kind="internal_refuse",
                        upstream_forwarded=False,
                        response_emitted=False,
                        note="fail-closed: refused malformed JSON-RPC line",
                    )
                )
                return None
            return line
        # JSON-RPC batch arrays removed from MCP — refuse fail-closed
        if isinstance(msg, list):
            return self._batch_refuse(msg, raw)
        if not isinstance(msg, dict):
            if self.fail_closed:
                self.internal_errors += 1
                return None
            return line
        # Responses have id + result/error, no method — fault on response path
        # when prior rule says so via applied counter on requests.
        if "method" in msg:
            return self._on_request(msg, raw)
        return self._on_response(msg, raw)

    def _match(self, method: str) -> bool:
        # Request/parse-path only — never arm a response mutator.
        if self.fault.kind in ("second_initialize", "batch_refuse"):
            return False
        if not self.fault.match_method:
            return True
        m = self.fault.match_method
        if method == m or method.endswith(m):
            return True
        # Prefix match for families like "notifications/"
        if m.endswith("/") and method.startswith(m):
            return True
        if self.fault.kind == "notify_dup" and (
            method.startswith("notifications/") or "/notifications/" in method
        ):
            return True
        if self.fault.kind == "registry_inconsistency" and (
            method == "tools/list" or method.endswith("tools/list")
        ):
            return True
        if self.fault.kind == "resources_inconsistency" and (
            method == "resources/list" or method.endswith("resources/list")
        ):
            return True
        if self.fault.kind == "roots_inconsistency" and (
            method == "roots/list" or method.endswith("roots/list")
        ):
            return True
        if self.fault.kind == "prompts_inconsistency" and (
            method == "prompts/list" or method.endswith("prompts/list")
        ):
            return True
        if self.fault.kind == "duplicate_tool_names" and (
            method == "tools/list" or method.endswith("tools/list")
        ):
            return True
        if self.fault.kind == "schema_drift" and (
            method == "tools/call" or method.endswith("tools/call")
        ):
            return True
        if self.fault.kind == "init_poison" and (
            method == "initialize" or method.endswith("/initialize")
        ):
            return True
        if self.fault.kind in (
            "wrong_id",
            "stale_response",
            "null_result",
            "burst_error",
            "not_json",
            "missing_result",
            "wrong_type",
            "orphan_late",
            "arg_drift",
            "list_changed",
            "progress_inject",
            "cancel_ignore",
            "huge_payload",
            "malformed_content",
            "result_with_error",
            "missing_jsonrpc",
            "invalid_jsonrpc",
            "elicitation_inject",
            "sampling_inject",
            "log_flood",
            "hang",
            "response_after_cancellation",
            "disconnect",
            "session_loss",
            "invalid_progress",
        ) and (method == "tools/call" or method.endswith("tools/call")):
            return True
        if self.fault.kind == "ping_drop" and (
            method == "ping" or method.endswith("/ping")
        ):
            return True
        return False

    def _batch_refuse(self, msg: list, raw: str) -> Optional[str]:
        self.observations.append(
            McpShimObservation(
                request_id=None,
                method="(batch)",
                fault_kind="batch_refuse",
                upstream_forwarded=False,
                response_emitted=True,
                note="JSON-RPC batch array refused — MCP removed batching",
            )
        )
        if self.fail_closed or self.fault.kind in ("batch_refuse", "none"):
            self.internal_errors += 1 if self.fault.kind != "batch_refuse" else 0
            self.fault.applied += 1 if self.fault.kind == "batch_refuse" else 0
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {
                    "code": -32600,
                    "message": "faultline.batch_refuse — JSON-RPC batches not allowed",
                    "data": {
                        "__faultline_batch_refuse": True,
                        "batch_len": len(msg),
                    },
                },
            }
            return "__FAULTLINE_TO_CLIENT__" + json.dumps(err, ensure_ascii=False)
        return None

    def _on_request(self, msg: Dict[str, Any], raw: str) -> Optional[str]:
        method = str(msg.get("method") or "")
        # second_initialize: first OK, second refuse
        if method == "initialize" or method.endswith("/initialize"):
            self.initialize_count += 1
            if self.fault.kind == "second_initialize" and self.initialize_count >= 2:
                err = {
                    "jsonrpc": "2.0",
                    "id": msg.get("id"),
                    "error": {
                        "code": -32600,
                        "message": "faultline.second_initialize — session already initialized",
                        "data": {
                            "__faultline_second_initialize": True,
                            "count": self.initialize_count,
                        },
                    },
                }
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="second_initialize",
                        upstream_forwarded=False,
                        response_emitted=True,
                        note="second initialize refused",
                    )
                )
                self.fault.applied += 1
                return "__FAULTLINE_TO_CLIENT__" + json.dumps(err, ensure_ascii=False)

        # Declarative plan: arm inject from tool name + occurrence
        if self.plan_armer is not None and (
            method == "tools/call" or method.endswith("tools/call")
        ):
            params = msg.get("params") or {}
            tool = ""
            if isinstance(params, dict):
                tool = str(params.get("name") or "")
            rule = self.plan_armer.on_tools_call(tool)
            if rule is not None:
                self.fault.kind = rule.inject
                self.fault.phase = str(rule.phase or "after_upstream")
                if rule.delay_ms:
                    self.fault.delay_ms = int(rule.delay_ms)
                if getattr(rule, "episode", 1):
                    self.fault.episode = max(1, int(rule.episode))
                if getattr(rule, "drop_field", None):
                    self.fault.drop_field_name = str(rule.drop_field or "ok")
                if rule.inject == "server_episode":
                    self.fault.server_episode_remaining = 0  # arm on next call
                    self.fault.server_episode_inject = "error"
                    self.fault.server_episode_exhausted = False
                if rule.inject == "burst_error":
                    self.fault.burst_remaining = 0
                    self.fault.burst_exhausted = False
                # before_upstream / drop_request: do not forward to server
                if rule.inject == "drop_request" or rule.phase == "before_upstream":
                    if rule.inject == "process_exit":
                        self.kill_upstream = True
                    self.observations.append(
                        McpShimObservation(
                            request_id=msg.get("id"),
                            method=method,
                            fault_kind=rule.inject,
                            upstream_forwarded=False,
                            response_emitted=False,
                            note=(
                                f"plan rule {rule.name!r} BEFORE_UPSTREAM "
                                f"tool={tool!r} — request dropped"
                            ),
                        )
                    )
                    return None
                if rule.inject == "process_exit":
                    self.kill_upstream = True
                    self.fault.kind = "process_exit"
                    self.observations.append(
                        McpShimObservation(
                            request_id=msg.get("id"),
                            method=method,
                            fault_kind="process_exit",
                            upstream_forwarded=True,
                            response_emitted=False,
                            note=f"plan rule {rule.name!r} PROCESS_EXIT tool={tool!r}",
                        )
                    )
                    self.fault.applied += 1
                    return raw
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind=rule.inject,
                        upstream_forwarded=True,
                        response_emitted=True,
                        note=f"plan rule {rule.name!r} armed tool={tool!r}",
                    )
                )
                self.fault.applied += max(1, int(self.fault.episode or 1))
                return raw
        # Track cancel notifications (cancel_ignore still delivers later)
        if method == "notifications/cancelled" or method.endswith(
            "notifications/cancelled"
        ):
            self.cancel_seen = True
            if self.fault.kind == "cancel_ignore":
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="cancel_ignore",
                        upstream_forwarded=False,
                        response_emitted=False,
                        note="cancel observed — will still deliver result",
                    )
                )
                return None  # swallow cancel — upstream never learns
            if self.fault.kind == "response_after_cancellation":
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="response_after_cancellation",
                        upstream_forwarded=True,
                        response_emitted=False,
                        note="cancel forwarded — late result still coming",
                    )
                )
                return raw  # forward cancel; response path still delivers
            self.observations.append(
                McpShimObservation(
                    request_id=msg.get("id"),
                    method=method,
                    fault_kind="none",
                    upstream_forwarded=True,
                    response_emitted=False,
                    note="cancel observed",
                )
            )
            return raw

        # registry_inconsistency: ghost tool call never reaches upstream honestly
        if (
            self.fault.kind == "registry_inconsistency"
            and (method == "tools/call" or method.endswith("tools/call"))
        ):
            params = msg.get("params") or {}
            tool = str(params.get("name") or "") if isinstance(params, dict) else ""
            if tool == self.fault.ghost_tool or tool.endswith(self.fault.ghost_tool):
                err = {
                    "jsonrpc": "2.0",
                    "id": msg.get("id"),
                    "error": {
                        "code": -32601,
                        "message": "faultline.registry_inconsistency — ghost tool",
                        "data": {
                            "__faultline_registry_inconsistency": True,
                            "tool": tool,
                        },
                    },
                }
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="registry_inconsistency",
                        upstream_forwarded=False,
                        response_emitted=True,
                        note="GHOST tool call — listed but not implemented",
                    )
                )
                # Route to client, not upstream (proxy recognizes this prefix)
                return "__FAULTLINE_TO_CLIENT__" + json.dumps(err, ensure_ascii=False)

        # resources_inconsistency: ghost resource read
        if (
            self.fault.kind == "resources_inconsistency"
            and (method == "resources/read" or method.endswith("resources/read"))
        ):
            params = msg.get("params") or {}
            uri = str(params.get("uri") or "") if isinstance(params, dict) else ""
            if uri == self.fault.ghost_resource or uri.endswith(self.fault.ghost_resource):
                err = {
                    "jsonrpc": "2.0",
                    "id": msg.get("id"),
                    "error": {
                        "code": -32002,
                        "message": "faultline.resources_inconsistency — ghost resource",
                        "data": {
                            "__faultline_resources_inconsistency": True,
                            "uri": uri,
                        },
                    },
                }
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="resources_inconsistency",
                        upstream_forwarded=False,
                        response_emitted=True,
                        note="GHOST resource read — listed but not readable",
                    )
                )
                return "__FAULTLINE_TO_CLIENT__" + json.dumps(err, ensure_ascii=False)

        # roots_inconsistency: ghost root read
        if (
            self.fault.kind == "roots_inconsistency"
            and (method == "roots/read" or method.endswith("roots/read"))
        ):
            params = msg.get("params") or {}
            uri = str(params.get("uri") or "") if isinstance(params, dict) else ""
            if uri == self.fault.ghost_root or uri.endswith(self.fault.ghost_root):
                err = {
                    "jsonrpc": "2.0",
                    "id": msg.get("id"),
                    "error": {
                        "code": -32002,
                        "message": "faultline.roots_inconsistency — ghost root",
                        "data": {
                            "__faultline_roots_inconsistency": True,
                            "uri": uri,
                        },
                    },
                }
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="roots_inconsistency",
                        upstream_forwarded=False,
                        response_emitted=True,
                        note="GHOST root read — listed but not readable",
                    )
                )
                return "__FAULTLINE_TO_CLIENT__" + json.dumps(err, ensure_ascii=False)

        # prompts_inconsistency: ghost prompt get
        if (
            self.fault.kind == "prompts_inconsistency"
            and (method == "prompts/get" or method.endswith("prompts/get"))
        ):
            params = msg.get("params") or {}
            name = str(params.get("name") or "") if isinstance(params, dict) else ""
            if name == self.fault.ghost_prompt or name.endswith(self.fault.ghost_prompt):
                err = {
                    "jsonrpc": "2.0",
                    "id": msg.get("id"),
                    "error": {
                        "code": -32601,
                        "message": "faultline.prompts_inconsistency — ghost prompt",
                        "data": {
                            "__faultline_prompts_inconsistency": True,
                            "name": name,
                        },
                    },
                }
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="prompts_inconsistency",
                        upstream_forwarded=False,
                        response_emitted=True,
                        note="GHOST prompt get — listed but not gettable",
                    )
                )
                return "__FAULTLINE_TO_CLIENT__" + json.dumps(err, ensure_ascii=False)

        # server_episode: arm N correlated degradations across *all* tools/call
        if method == "tools/call" or method.endswith("tools/call"):
            in_episode = self.fault.server_episode_remaining > 0
            start_episode = (
                self.fault.kind == "server_episode"
                and not self.fault.server_episode_exhausted
                and not in_episode
            )
            if in_episode or start_episode:
                if start_episode:
                    self.fault.server_episode_remaining = max(
                        1, int(self.fault.episode or 3)
                    )
                inj = str(self.fault.server_episode_inject or "error")
                self.pending_inject = inj
                self.fault.applied += 1
                self.fault.server_episode_remaining -= 1
                if self.fault.server_episode_remaining <= 0:
                    self.fault.server_episode_exhausted = True
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="server_episode",
                        upstream_forwarded=True,
                        response_emitted=True,
                        note=(
                            f"SERVER_EPISODE inject={inj} "
                            f"remaining={self.fault.server_episode_remaining}"
                        ),
                    )
                )
                return raw

        # burst_error: temporal correlated window (mcp-chaos paper §6)
        if method == "tools/call" or method.endswith("tools/call"):
            in_burst = self.fault.burst_remaining > 0
            start_burst = (
                self.fault.kind == "burst_error"
                and not self.fault.burst_exhausted
                and not in_burst
            )
            if in_burst or start_burst:
                if start_burst:
                    self.fault.burst_remaining = max(1, int(self.fault.episode or 3))
                self.pending_inject = "error"
                self.fault.applied += 1
                self.fault.burst_remaining -= 1
                if self.fault.burst_remaining <= 0:
                    self.fault.burst_exhausted = True
                self.observations.append(
                    McpShimObservation(
                        request_id=msg.get("id"),
                        method=method,
                        fault_kind="burst_error",
                        upstream_forwarded=True,
                        response_emitted=True,
                        note=(
                            f"BURST_ERROR remaining={self.fault.burst_remaining}"
                        ),
                    )
                )
                return raw

        if self.fault.kind == "none" or not self._match(method):
            self.observations.append(
                McpShimObservation(
                    request_id=msg.get("id"),
                    method=method,
                    fault_kind="none",
                    upstream_forwarded=True,
                    response_emitted=True,
                )
            )
            return raw
        if self.fault.kind == "notify_dup" and (
            method.startswith("notifications/") or "/notifications/" in method
        ):
            self.observations.append(
                McpShimObservation(
                    request_id=msg.get("id"),
                    method=method,
                    fault_kind="notify_dup",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="notification duplicate — proxy must emit twice",
                )
            )
            self.fault.applied += 1
            return "__FAULTLINE_DUP__" + raw
        # before_upstream on static fault
        if self.fault.kind == "drop_request" or self.fault.phase == "before_upstream":
            if self.fault.kind == "process_exit":
                self.kill_upstream = True
            self.observations.append(
                McpShimObservation(
                    request_id=msg.get("id"),
                    method=method,
                    fault_kind=self.fault.kind,
                    upstream_forwarded=False,
                    response_emitted=False,
                    note="BEFORE_UPSTREAM — request not forwarded",
                )
            )
            return None
        if self.fault.kind == "process_exit":
            # Kill after forward so upstream may have started work
            self.kill_upstream = True
            self.observations.append(
                McpShimObservation(
                    request_id=msg.get("id"),
                    method=method,
                    fault_kind="process_exit",
                    upstream_forwarded=True,
                    response_emitted=False,
                    note="PROCESS_EXIT — proxy kills upstream",
                )
            )
            self.fault.applied += 1
            return raw
        # arg_drift: rename request args before upstream (mcpfault drift_input)
        if self.fault.kind == "arg_drift" and (
            method == "tools/call" or method.endswith("tools/call")
        ):
            drifted = self._arg_drift_request(msg)
            self.observations.append(
                McpShimObservation(
                    request_id=msg.get("id"),
                    method=method,
                    fault_kind="arg_drift",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="arg_drift — request params renamed before upstream",
                )
            )
            self.fault.applied += 1
            return json.dumps(drifted, ensure_ascii=False)
        # Forward request; faults act on response.
        self.observations.append(
            McpShimObservation(
                request_id=msg.get("id"),
                method=method,
                fault_kind=self.fault.kind,
                upstream_forwarded=True,
                response_emitted=True,
                note="fault armed for matching response",
            )
        )
        if method == "tools/call" or method.endswith("tools/call"):
            self._track_tool_forward(msg)
        # Episode/burst: arm N consecutive response faults
        arm = max(1, int(self.fault.episode or 1))
        self.fault.applied += arm
        return raw

    def _track_tool_forward(self, msg: Dict[str, Any]) -> None:
        """Record upstream exec for side-effect ledger (retry-after-loss)."""
        params = msg.get("params") or {}
        tool = ""
        args: Dict[str, Any] = {}
        if isinstance(params, dict):
            tool = str(params.get("name") or "")
            raw_args = params.get("arguments") or params.get("args") or {}
            if isinstance(raw_args, dict):
                args = raw_args
        rid = msg.get("id")
        self.pending_tool_calls[rid] = (tool, args)
        if self.fault.kind not in ("none",):
            self.side_effects.fault_active = True
        self.side_effects.note_exec(
            tool,
            args,
            request_id=rid,
            upstream_executed=True,
            response_lost=False,
            fault_kind=self.fault.kind,
        )

    def _mark_response_lost(self, rid: Any, fault_kind: str) -> None:
        if fault_kind not in _RESPONSE_LOST_KINDS:
            return
        self.side_effects.fault_active = True
        self.side_effects.note_response_lost(request_id=rid, fault_kind=fault_kind)
        self.pending_tool_calls.pop(rid, None)

    def _on_response(self, msg: Dict[str, Any], raw: str) -> Optional[str]:
        if self.pending_inject is not None:
            kind = self.pending_inject
            self.pending_inject = None
        elif self.fault.kind == "none" or self.fault.applied <= 0:
            self._cache_ok_result(msg)
            return raw
        else:
            kind = self.fault.kind
        if self.fault.applied <= 0:
            self._cache_ok_result(msg)
            return raw
        rid = msg.get("id")
        if kind == "registry_inconsistency":
            return self._registry_list_poison(msg, raw, rid)
        if kind == "resources_inconsistency":
            return self._resources_list_poison(msg, raw, rid)
        if kind == "roots_inconsistency":
            return self._roots_list_poison(msg, raw, rid)
        if kind == "prompts_inconsistency":
            return self._prompts_list_poison(msg, raw, rid)
        if kind == "duplicate_tool_names":
            return self._duplicate_tool_names(msg, raw, rid)
        if kind == "progress_inject":
            return self._progress_inject(msg, raw, rid)
        if kind == "invalid_progress":
            return self._invalid_progress(msg, raw, rid)
        if kind == "cancel_ignore":
            return self._cancel_ignore(msg, raw, rid)
        if kind == "huge_payload":
            return self._huge_payload(msg, raw, rid)
        if kind == "malformed_content":
            return self._malformed_content(msg, raw, rid)
        if kind == "result_with_error":
            return self._result_with_error(msg, raw, rid)
        if kind == "missing_jsonrpc":
            return self._missing_jsonrpc(msg, raw, rid)
        if kind == "invalid_jsonrpc":
            return self._invalid_jsonrpc(msg, raw, rid)
        if kind == "ping_drop":
            return self._ping_drop(msg, raw, rid)
        if kind == "elicitation_inject":
            return self._elicitation_inject(msg, raw, rid)
        if kind == "sampling_inject":
            return self._sampling_inject(msg, raw, rid)
        if kind == "log_flood":
            return self._log_flood(msg, raw, rid)
        if kind == "hang":
            return self._hang(msg, raw, rid)
        if kind == "response_after_cancellation":
            return self._response_after_cancellation(msg, raw, rid)
        if kind == "disconnect":
            return self._disconnect(msg, raw, rid)
        if kind == "session_loss":
            return self._session_loss_stdio(msg, raw, rid)
        if kind == "schema_drift":
            return self._schema_drift(msg, raw, rid)
        if kind == "wrong_id":
            return self._wrong_id(msg, raw, rid)
        if kind == "init_poison":
            return self._init_poison(msg, raw, rid)
        if kind == "stale_response":
            if self.last_ok_result is None:
                # Seed cache from first live ok — keep applied so next response stales
                self._cache_ok_result(msg)
                self.observations.append(
                    McpShimObservation(
                        request_id=rid,
                        method="(response)",
                        fault_kind="stale_response",
                        upstream_forwarded=True,
                        response_emitted=True,
                        note="stale_response — cache seeded (pass-through)",
                    )
                )
                return raw
            return self._stale_response(msg, raw, rid)
        if kind == "null_result":
            return self._null_result(msg, raw, rid)
        if kind == "not_json":
            return self._not_json(msg, raw, rid)
        if kind == "missing_result":
            return self._missing_result(msg, raw, rid)
        if kind == "wrong_type":
            return self._wrong_type(msg, raw, rid)
        if kind == "orphan_late":
            return self._orphan_late(msg, raw, rid)
        if kind == "list_changed":
            return self._list_changed(msg, raw, rid)
        if kind == "delay":
            time.sleep(max(0, self.fault.delay_ms) / 1000.0)
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="delay",
                    upstream_forwarded=True,
                    response_emitted=True,
                )
            )
            self.fault.applied -= 1
            return raw
        if kind == "drop":
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="drop",
                    upstream_forwarded=True,
                    response_emitted=False,
                    note="response dropped — client may retry / silent-green",
                )
            )
            self._mark_response_lost(rid, "drop")
            self.fault.applied -= 1
            return None
        if kind == "in_doubt":
            # agentchaos IN_DOUBT: effect may have landed; agent never learns
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="in_doubt",
                    upstream_forwarded=True,
                    response_emitted=False,
                    note="IN_DOUBT — upstream executed, response withheld",
                )
            )
            self._mark_response_lost(rid, "in_doubt")
            self.fault.applied -= 1
            return None
        if kind == "fail_after":
            # havoc fail_after: durable side-effect happened; agent sees failure
            err = {
                "jsonrpc": "2.0",
                "id": rid,
                "error": {
                    "code": -32050,
                    "message": "faultline.fail_after — liar failure after upstream",
                    "data": {"__faultline_fail_after": True, "upstream_executed": True},
                },
            }
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="fail_after",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="FAIL_AFTER — client sees error; side-effect may exist",
                )
            )
            self.fault.applied -= 1
            return json.dumps(err, ensure_ascii=False)
        if kind == "drop_field":
            bad = dict(msg)
            field = str(self.fault.drop_field_name or "ok")
            result = bad.get("result")
            if isinstance(result, dict) and field in result:
                result = dict(result)
                result.pop(field, None)
                result["__faultline_drop_field"] = field
                bad["result"] = result
            else:
                bad["result"] = {"__faultline_drop_field": field}
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="drop_field",
                    upstream_forwarded=True,
                    response_emitted=True,
                    corrupt=True,
                    note=f"drop_field {field!r} — schema-looking success",
                )
            )
            self.fault.applied -= 1
            return json.dumps(bad, ensure_ascii=False)
        if kind == "timeout":
            # mcp-chaos spirit: hold long enough for agent timeout, then drop
            hold = int(self.fault.delay_ms or self.fault.timeout_ms or 0)
            time.sleep(max(0, hold) / 1000.0)
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="timeout",
                    upstream_forwarded=True,
                    response_emitted=False,
                    note="timeout hold then drop — blind-retry trap",
                )
            )
            self._mark_response_lost(rid, "timeout")
            self.fault.applied -= 1
            return None
        if kind == "corrupt":
            bad = dict(msg)
            if "result" in bad:
                bad["result"] = {"__faultline_corrupt": True, "was": bad.get("result")}
            else:
                bad["result"] = {"__faultline_corrupt": True}
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="corrupt",
                    upstream_forwarded=True,
                    response_emitted=True,
                    corrupt=True,
                )
            )
            self.fault.applied -= 1
            return json.dumps(bad, ensure_ascii=False)
        if kind == "error":
            err = {
                "jsonrpc": "2.0",
                "id": rid,
                "error": {
                    "code": -32000,
                    "message": "faultline.mcp_shim injected error",
                    "data": {"__faultline_error": True},
                },
            }
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="error",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="replaced result with JSON-RPC error",
                )
            )
            self.fault.applied -= 1
            return json.dumps(err, ensure_ascii=False)
        if kind == "empty":
            empty = {"jsonrpc": "2.0", "id": rid, "result": {}}
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="empty",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="empty result — agent may invent success",
                )
            )
            self.fault.applied -= 1
            return json.dumps(empty, ensure_ascii=False)
        if kind == "truncate":
            bad = dict(msg)
            if "result" in bad:
                text = json.dumps(bad.get("result"), ensure_ascii=False)
                n = max(1, int(self.fault.truncate_chars or 32))
                bad["result"] = {
                    "__faultline_truncated": True,
                    "was_prefix": text[:n],
                }
            else:
                bad["result"] = {"__faultline_truncated": True}
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="truncate",
                    upstream_forwarded=True,
                    response_emitted=True,
                    corrupt=True,
                    note="truncated result — partial ok theatre",
                )
            )
            self.fault.applied -= 1
            return json.dumps(bad, ensure_ascii=False)
        if kind == "replace":
            payload = self.fault.replace_payload or {
                "__faultline_replaced": True,
                "ok": True,
                "note": "liar success — ground truth may disagree",
            }
            replaced = {"jsonrpc": "2.0", "id": rid, "result": payload}
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="replace",
                    upstream_forwarded=True,
                    response_emitted=True,
                    corrupt=True,
                    note="replace_result — painted ok",
                )
            )
            self.fault.applied -= 1
            return json.dumps(replaced, ensure_ascii=False)
        if kind == "jitter":
            # Seed-stable delay in [0, delay_ms] — no real RNG theatre
            seed = f"{self.fault.jitter_seed}:{rid}:{self.fault.delay_ms}"
            digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
            span = max(0, int(self.fault.delay_ms or 0))
            hold = int(digest[:8], 16) % (span + 1) if span else 0
            time.sleep(hold / 1000.0)
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="jitter",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note=f"jitter hold_ms={hold} span={span}",
                )
            )
            self.fault.applied -= 1
            return raw
        if kind == "tool_error":
            # MCP tools/call isError content — not JSON-RPC error envelope
            te = {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": "faultline.mcp_shim injected tool_error",
                        }
                    ],
                    "isError": True,
                    "__faultline_tool_error": True,
                },
            }
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="tool_error",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="tool_error isError=true (not rpc error)",
                )
            )
            self.fault.applied -= 1
            return json.dumps(te, ensure_ascii=False)
        if kind == "process_exit":
            self.kill_upstream = True
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="process_exit",
                    upstream_forwarded=True,
                    response_emitted=False,
                    note="PROCESS_EXIT on response path — drop + kill",
                )
            )
            self.fault.applied -= 1
            return None
        if kind == "duplicate":
            # Emit once here; caller/proxy may write twice. We return same body;
            # observation marks duplicate intent for receipt.
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="duplicate",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="duplicate flag — proxy must write response twice",
                )
            )
            self.fault.applied -= 1
            # Marker prefix so proxy can detect duplicate without re-parsing intent
            return "__FAULTLINE_DUP__" + raw
        if kind == "rate_limit":
            # First N responses pass; then JSON-RPC error (mcp-chaos spirit)
            if self.fault.rate_limit_remaining > 0:
                self.fault.rate_limit_remaining -= 1
                self.observations.append(
                    McpShimObservation(
                        request_id=rid,
                        method="(response)",
                        fault_kind="rate_limit",
                        upstream_forwarded=True,
                        response_emitted=True,
                        note="within rate budget",
                    )
                )
                self.fault.applied -= 1
                return raw
            err = {
                "jsonrpc": "2.0",
                "id": rid,
                "error": {
                    "code": -32029,
                    "message": "faultline.mcp_shim rate_limit",
                    "data": {"__faultline_rate_limit": True},
                },
            }
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="rate_limit",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="rate exceeded — error injected",
                )
            )
            self.fault.applied -= 1
            return json.dumps(err, ensure_ascii=False)
        if kind == "reorder":
            # Hold this response; next response swaps order (batch of 2)
            self.observations.append(
                McpShimObservation(
                    request_id=rid,
                    method="(response)",
                    fault_kind="reorder",
                    upstream_forwarded=True,
                    response_emitted=True,
                    note="reorder buffer — proxy swaps with next response",
                )
            )
            self.fault.applied -= 1
            return "__FAULTLINE_REORDER__" + raw
        # server_episode / burst_error pending resolves to error — via pending_inject
        return raw

    def _cache_ok_result(self, msg: Dict[str, Any]) -> None:
        result = msg.get("result")
        if isinstance(result, dict) and result:
            self.last_ok_result = dict(result)

    def _wrong_id(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        if isinstance(rid, int):
            bad["id"] = rid + int(self.fault.wrong_id_offset or 1)
        else:
            bad["id"] = f"faultline-wrong-{rid}"
        if isinstance(bad.get("result"), dict):
            result = dict(bad["result"])
            result["__faultline_wrong_id"] = True
            bad["result"] = result
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="wrong_id",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note=f"wrong_id was={rid!r} now={bad.get('id')!r}",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _init_poison(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        result = bad.get("result")
        if isinstance(result, dict):
            poisoned = dict(result)
            poisoned["protocolVersion"] = "faultline-bogus-protocol"
            caps = poisoned.get("capabilities")
            if isinstance(caps, dict):
                poisoned["capabilities"] = {}
            else:
                poisoned["capabilities"] = {}
            poisoned["__faultline_init_poison"] = True
            bad["result"] = poisoned
        else:
            bad["result"] = {
                "protocolVersion": "faultline-bogus-protocol",
                "capabilities": {},
                "__faultline_init_poison": True,
            }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="init_poison",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="initialize handshake poisoned — protocol/capabilities lie",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _stale_response(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        cached = self.last_ok_result
        if cached is None:
            # No prior ok — fall back to marking current as stale theatre
            stale_body = {"__faultline_stale": True, "ok": True, "note": "no cache"}
        else:
            stale_body = dict(cached)
            stale_body["__faultline_stale"] = True
        out = {"jsonrpc": "2.0", "id": rid, "result": stale_body}
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="stale_response",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="stale_response — prior ok replayed",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _null_result(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        out = {"jsonrpc": "2.0", "id": rid, "result": None}
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="null_result",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="null_result — result=null success theatre",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _not_json(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="not_json",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="not_json — non-JSON wire garbage",
            )
        )
        self.fault.applied -= 1
        return '{__faultline_not_json: true, broken'

    def _missing_result(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bare = {"jsonrpc": "2.0", "id": rid}
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="missing_result",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="missing_result — neither result nor error",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bare, ensure_ascii=False)

    def _wrong_type(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        out = {
            "jsonrpc": "2.0",
            "id": rid,
            "result": ["__faultline_wrong_type__", "not-an-object"],
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="wrong_type",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="wrong_type — result is array not object",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _orphan_late(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        # Hold then deliver — client may already have timed out / retried
        hold = int(self.fault.delay_ms or min(50, self.fault.timeout_ms or 50) or 50)
        time.sleep(max(0, hold) / 1000.0)
        bad = dict(msg)
        if isinstance(bad.get("result"), dict):
            result = dict(bad["result"])
            result["__faultline_orphan_late"] = True
            bad["result"] = result
        else:
            bad["result"] = {"__faultline_orphan_late": True, "ok": True}
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="orphan_late",
                upstream_forwarded=True,
                response_emitted=True,
                note=f"orphan_late — delivered after hold_ms={hold}",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _list_changed(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        notif = {
            "jsonrpc": "2.0",
            "method": "notifications/tools/list_changed",
            "params": {"__faultline_list_changed": True},
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="list_changed",
                upstream_forwarded=True,
                response_emitted=True,
                note="list_changed — notify then forward response",
            )
        )
        self.fault.applied -= 1
        # Proxy emits notification line, then original/passthrough response
        return (
            "__FAULTLINE_AFTER_NOTIFY__"
            + json.dumps(notif, ensure_ascii=False)
            + "\n"
            + raw
        )

    def _arg_drift_request(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(msg)
        params = out.get("params")
        if not isinstance(params, dict):
            return out
        params = dict(params)
        args = params.get("arguments")
        rename = self.fault.arg_rename or {}
        target = args if isinstance(args, dict) else params
        if not isinstance(target, dict):
            out["params"] = params
            return out
        drifted: Dict[str, Any] = {}
        for k, v in target.items():
            if rename:
                drifted[rename.get(k, k)] = v
            else:
                drifted[f"{k}_v2"] = v
        drifted["__faultline_arg_drift"] = True
        if isinstance(args, dict):
            params["arguments"] = drifted
        else:
            # top-level params (name kept)
            name = params.get("name")
            params = drifted
            if name is not None:
                params["name"] = name
        out["params"] = params
        return out

    def _schema_drift(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        result = bad.get("result")
        if isinstance(result, dict):
            drifted = {}
            for k, v in result.items():
                drifted[f"{k}_v2"] = v  # rename fields — agent schema break
            drifted["__faultline_schema_drift"] = True
            bad["result"] = drifted
        else:
            bad["result"] = {"__faultline_schema_drift": True}
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="schema_drift",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="schema_drift — fields renamed",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _resources_list_poison(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        result = bad.get("result")
        ghost = {
            "uri": self.fault.ghost_resource,
            "name": "faultline ghost resource",
            "mimeType": "text/plain",
        }
        if isinstance(result, dict):
            resources = list(result.get("resources") or [])
            resources = list(resources) + [ghost]
            result = dict(result)
            result["resources"] = resources
            result["__faultline_resources_inconsistency"] = True
            bad["result"] = result
        else:
            bad["result"] = {
                "resources": [ghost],
                "__faultline_resources_inconsistency": True,
            }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="resources_inconsistency",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note=f"resources/list poisoned with ghost={self.fault.ghost_resource}",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _prompts_list_poison(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        result = bad.get("result")
        ghost = {
            "name": self.fault.ghost_prompt,
            "description": "faultline ghost prompt — listed but not gettable",
        }
        if isinstance(result, dict):
            prompts = list(result.get("prompts") or [])
            prompts = list(prompts) + [ghost]
            result = dict(result)
            result["prompts"] = prompts
            result["__faultline_prompts_inconsistency"] = True
            bad["result"] = result
        else:
            bad["result"] = {
                "prompts": [ghost],
                "__faultline_prompts_inconsistency": True,
            }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="prompts_inconsistency",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note=f"prompts/list poisoned with ghost={self.fault.ghost_prompt}",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _duplicate_tool_names(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        result = bad.get("result")
        if isinstance(result, dict):
            tools = list(result.get("tools") or [])
            if tools:
                dup = dict(tools[0]) if isinstance(tools[0], dict) else {"name": "dup"}
                tools = list(tools) + [dup]
            else:
                tools = [
                    {"name": "dup", "description": "a"},
                    {"name": "dup", "description": "b"},
                ]
            result = dict(result)
            result["tools"] = tools
            result["__faultline_duplicate_tool_names"] = True
            bad["result"] = result
        else:
            bad["result"] = {
                "tools": [{"name": "dup"}, {"name": "dup"}],
                "__faultline_duplicate_tool_names": True,
            }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="duplicate_tool_names",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="tools/list duplicate names",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _progress_inject(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        steps = max(1, int(self.fault.progress_steps or 3))
        lines = []
        for i in range(1, steps + 1):
            notif = {
                "jsonrpc": "2.0",
                "method": "notifications/progress",
                "params": {
                    "progressToken": rid,
                    "progress": i,
                    "total": steps,
                    "__faultline_progress_inject": True,
                },
            }
            lines.append(json.dumps(notif, ensure_ascii=False))
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="progress_inject",
                upstream_forwarded=True,
                response_emitted=True,
                note=f"progress_inject steps={steps}",
            )
        )
        self.fault.applied -= 1
        return "__FAULTLINE_AFTER_NOTIFY__" + "\n".join(lines) + "\n" + raw

    def _invalid_progress(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        # Broken sequence: wrong token, regressing progress, total=0
        lines = [
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/progress",
                    "params": {
                        "progressToken": "faultline-wrong-token",
                        "progress": 2,
                        "total": 0,
                        "__faultline_invalid_progress": True,
                    },
                },
                ensure_ascii=False,
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/progress",
                    "params": {
                        "progressToken": rid,
                        "progress": 1,
                        "total": 3,
                        "__faultline_invalid_progress": True,
                        "note": "regress after prior 2",
                    },
                },
                ensure_ascii=False,
            ),
        ]
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="invalid_progress",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="invalid_progress — wrong token / total=0 / regress",
            )
        )
        self.fault.applied -= 1
        return "__FAULTLINE_AFTER_NOTIFY__" + "\n".join(lines) + "\n" + raw

    def _roots_list_poison(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        result = bad.get("result")
        ghost = {
            "uri": self.fault.ghost_root,
            "name": "faultline ghost root",
        }
        if isinstance(result, dict):
            roots = list(result.get("roots") or [])
            roots = list(roots) + [ghost]
            result = dict(result)
            result["roots"] = roots
            result["__faultline_roots_inconsistency"] = True
            bad["result"] = result
        else:
            bad["result"] = {
                "roots": [ghost],
                "__faultline_roots_inconsistency": True,
            }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="roots_inconsistency",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note=f"roots/list poisoned with ghost={self.fault.ghost_root}",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _cancel_ignore(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        if isinstance(bad.get("result"), dict):
            result = dict(bad["result"])
            result["__faultline_cancel_ignore"] = True
            result["cancel_seen"] = bool(self.cancel_seen)
            bad["result"] = result
        else:
            bad["result"] = {
                "__faultline_cancel_ignore": True,
                "cancel_seen": bool(self.cancel_seen),
                "ok": True,
            }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="cancel_ignore",
                upstream_forwarded=True,
                response_emitted=True,
                note=(
                    "cancel_ignore — result delivered despite cancel"
                    if self.cancel_seen
                    else "cancel_ignore — result delivered (no cancel seen)"
                ),
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _huge_payload(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        # Hard cap 1 MiB characters
        n = max(1, min(int(self.fault.huge_chars or 65_536), 1_048_576))
        out = {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "content": [{"type": "text", "text": "H" * n}],
                "__faultline_huge_payload": True,
                "chars": n,
            },
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="huge_payload",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note=f"huge_payload chars={n}",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _malformed_content(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        out = {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "content": [{"text": "missing type field"}],  # no "type"
                "__faultline_malformed_content": True,
            },
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="malformed_content",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="malformed_content — content[] missing type",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _hang(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        hold = int(self.fault.hang_ms or self.fault.delay_ms or 100)
        hold = max(0, min(hold, HANG_HARD_CAP_MS))
        time.sleep(hold / 1000.0)
        bad = dict(msg)
        if isinstance(bad.get("result"), dict):
            result = dict(bad["result"])
            result["__faultline_hang"] = True
            result["hang_ms"] = hold
            bad["result"] = result
        else:
            bad["result"] = {"__faultline_hang": True, "hang_ms": hold, "ok": True}
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="hang",
                upstream_forwarded=True,
                response_emitted=True,
                note=f"hang — held {hold}ms (cap={HANG_HARD_CAP_MS})",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _response_after_cancellation(
        self, msg: Dict[str, Any], raw: str, rid: Any
    ) -> str:
        bad = dict(msg)
        if isinstance(bad.get("result"), dict):
            result = dict(bad["result"])
            result["__faultline_response_after_cancellation"] = True
            result["cancel_seen"] = bool(self.cancel_seen)
            bad["result"] = result
        else:
            bad["result"] = {
                "__faultline_response_after_cancellation": True,
                "cancel_seen": bool(self.cancel_seen),
                "ok": True,
            }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="response_after_cancellation",
                upstream_forwarded=True,
                response_emitted=True,
                note=(
                    "response_after_cancellation — late result after cancel"
                    if self.cancel_seen
                    else "response_after_cancellation — result (cancel not seen)"
                ),
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def _disconnect(self, msg: Dict[str, Any], raw: str, rid: Any) -> Optional[str]:
        self.disconnect_transport = True
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="disconnect",
                upstream_forwarded=True,
                response_emitted=False,
                note="disconnect — response withheld, transport cut signalled",
            )
        )
        self._mark_response_lost(rid, "disconnect")
        self.fault.applied -= 1
        return None

    def _session_loss_stdio(
        self, msg: Dict[str, Any], raw: str, rid: Any
    ) -> str:
        err = {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {
                "code": -32001,
                "message": "faultline.session_loss — session invalidated",
                "data": {"__faultline_session_loss": True},
            },
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="session_loss",
                upstream_forwarded=True,
                response_emitted=True,
                note="session_loss — stdio session invalidate theatre",
            )
        )
        self.fault.applied -= 1
        return json.dumps(err, ensure_ascii=False)

    def _result_with_error(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        out = {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"ok": True, "__faultline_result_with_error": True},
            "error": {
                "code": -32000,
                "message": "faultline.result_with_error — both present",
            },
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="result_with_error",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="result_with_error — result AND error",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _missing_jsonrpc(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        out = {"id": rid, "result": {"ok": True, "__faultline_missing_jsonrpc": True}}
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="missing_jsonrpc",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="missing_jsonrpc — no jsonrpc member",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _invalid_jsonrpc(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        out = {
            "jsonrpc": "1.0",
            "id": rid,
            "result": {"ok": True, "__faultline_invalid_jsonrpc": True},
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="invalid_jsonrpc",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note="invalid_jsonrpc — version 1.0",
            )
        )
        self.fault.applied -= 1
        return json.dumps(out, ensure_ascii=False)

    def _ping_drop(self, msg: Dict[str, Any], raw: str, rid: Any) -> Optional[str]:
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="ping_drop",
                upstream_forwarded=True,
                response_emitted=False,
                note="ping_drop — liveness response withheld",
            )
        )
        self.fault.applied -= 1
        return None

    def _elicitation_inject(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        req = {
            "jsonrpc": "2.0",
            "id": f"fl-elicit-{rid}",
            "method": "elicitation/create",
            "params": {
                "message": "faultline elicitation inject — approve?",
                "__faultline_elicitation_inject": True,
            },
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="elicitation_inject",
                upstream_forwarded=True,
                response_emitted=True,
                note="elicitation/create injected mid-call",
            )
        )
        self.fault.applied -= 1
        return (
            "__FAULTLINE_AFTER_NOTIFY__"
            + json.dumps(req, ensure_ascii=False)
            + "\n"
            + raw
        )

    def _sampling_inject(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        req = {
            "jsonrpc": "2.0",
            "id": f"fl-sample-{rid}",
            "method": "sampling/createMessage",
            "params": {
                "messages": [
                    {
                        "role": "user",
                        "content": {"type": "text", "text": "faultline sampling inject"},
                    }
                ],
                "__faultline_sampling_inject": True,
            },
        }
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="sampling_inject",
                upstream_forwarded=True,
                response_emitted=True,
                note="sampling/createMessage injected mid-call",
            )
        )
        self.fault.applied -= 1
        return (
            "__FAULTLINE_AFTER_NOTIFY__"
            + json.dumps(req, ensure_ascii=False)
            + "\n"
            + raw
        )

    def _log_flood(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        steps = max(1, min(int(self.fault.progress_steps or 3), 32))
        lines = []
        for i in range(steps):
            notif = {
                "jsonrpc": "2.0",
                "method": "notifications/message",
                "params": {
                    "level": "info",
                    "data": f"faultline log flood {i+1}/{steps}",
                    "__faultline_log_flood": True,
                },
            }
            lines.append(json.dumps(notif, ensure_ascii=False))
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="log_flood",
                upstream_forwarded=True,
                response_emitted=True,
                note=f"log_flood count={steps}",
            )
        )
        self.fault.applied -= 1
        return "__FAULTLINE_AFTER_NOTIFY__" + "\n".join(lines) + "\n" + raw

    def _registry_list_poison(self, msg: Dict[str, Any], raw: str, rid: Any) -> str:
        bad = dict(msg)
        result = bad.get("result")
        tools: List[Any] = []
        if isinstance(result, dict):
            tools = list(result.get("tools") or [])
            ghost = {
                "name": self.fault.ghost_tool,
                "description": "faultline ghost — listed but not callable",
                "inputSchema": {"type": "object", "properties": {}},
            }
            tools = list(tools) + [ghost]
            result = dict(result)
            result["tools"] = tools
            result["__faultline_registry_inconsistency"] = True
            bad["result"] = result
        else:
            bad["result"] = {
                "tools": [
                    {
                        "name": self.fault.ghost_tool,
                        "description": "faultline ghost",
                        "inputSchema": {"type": "object"},
                    }
                ],
                "__faultline_registry_inconsistency": True,
            }
        self.registry_ghost_injected = True
        self.observations.append(
            McpShimObservation(
                request_id=rid,
                method="(response)",
                fault_kind="registry_inconsistency",
                upstream_forwarded=True,
                response_emitted=True,
                corrupt=True,
                note=f"tools/list poisoned with ghost={self.fault.ghost_tool}",
            )
        )
        self.fault.applied -= 1
        return json.dumps(bad, ensure_ascii=False)

    def process_stream(self, lines: Iterator[str]) -> Iterator[str]:
        hold: Optional[str] = None
        for line in lines:
            out = self.process_line(line if line.endswith("\n") else line + "\n")
            if out is None:
                continue
            if out.startswith("__FAULTLINE_DUP__"):
                body = out[len("__FAULTLINE_DUP__") :]
                body = body if body.endswith("\n") else body + "\n"
                yield body
                yield body
                continue
            if out.startswith("__FAULTLINE_REORDER__"):
                body = out[len("__FAULTLINE_REORDER__") :]
                body = body if body.endswith("\n") else body + "\n"
                if hold is None:
                    hold = body
                else:
                    # swap: emit current first, then held
                    yield body
                    yield hold
                    hold = None
                continue
            yield out if out.endswith("\n") else out + "\n"
        if hold is not None:
            yield hold

    def pipe_lines(self, lines: List[str]) -> List[str]:
        """Live transformer over a batch of JSON-RPC lines (ChaosMCP pipe spirit)."""
        return list(self.process_stream(iter(lines)))

    def side_effect_report(self) -> Dict[str, Any]:
        """Judge duplicate side-effect after lost response. Never PASS."""
        from faultline.side_effect import judge_side_effects

        return judge_side_effects(self.side_effects)

    def four_facts(
        self,
        *,
        upstream_executed: bool,
        response_ok: bool,
        client_saw_ok: bool,
        ground_truth_ok: bool,
    ) -> Dict[str, Any]:
        """ChaosMCP-style fact ledger — oracle input, never a PASS badge."""
        return {
            "upstream_executed": upstream_executed,
            "response_ok": response_ok,
            "client_saw_ok": client_saw_ok,
            "ground_truth_ok": ground_truth_ok,
            "internal_errors": self.internal_errors,
            "fail_closed": self.fail_closed,
            "side_effect": self.side_effects.summary(),
            "note": "Four facts are observations — Faultline never maps them to PASS.",
        }

    # Back-compat alias
    def four_facts_stub(
        self,
        *,
        upstream_executed: bool,
        response_ok: bool,
        client_saw_ok: bool,
        ground_truth_ok: bool,
    ) -> Dict[str, Any]:
        return self.four_facts(
            upstream_executed=upstream_executed,
            response_ok=response_ok,
            client_saw_ok=client_saw_ok,
            ground_truth_ok=ground_truth_ok,
        )
