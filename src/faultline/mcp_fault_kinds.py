"""MCP shim fault kind registry (Wave C hygiene — split from mcp_shim).

Single source of allowed inject kinds. Behavior stays in mcp_shim handlers.
"""

from __future__ import annotations

FAULT_KINDS = frozenset(
    {
        "none",
        "drop",
        "drop_request",
        "delay",
        "corrupt",
        "error",
        "empty",
        "duplicate",
        "rate_limit",
        "reorder",
        "timeout",
        "truncate",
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
    }
)

# Hard cap — never unbounded hang (fail-closed resource bound)
HANG_HARD_CAP_MS = 5_000
