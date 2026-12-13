# Triple-auditor — 0.2.21 (Qwen / DeepSeek / principal)

Full post-0.2.20 scan vs mcpfault / mcp-chaos / ChaosMCP / litmus-lite / SmartAI mcp-chaos.

## Internal weak spots

| Hole | Severity |
|------|----------|
| No `not_json` wire garbage (mcpfault malformed) | P0 |
| No `missing_result` (neither result nor error) | P0 |
| No `wrong_type` (result is string/array vs object) | P0 |
| No `orphan_late` (drop then late response after timeout) | P0 |
| No request-path `arg_drift` (rename params → -32602 / silent misroute) | P1 |
| schema_drift without `notifications/tools/list_changed` | P1 |
| No capped CPU pressure probe (litmus cpu.hog) | P1 |
| Plan lacks `max_duration_ms` wall-clock budget | P1 |

## Peer map

| Peer strength | DUP close (no %) |
|---------------|------------------|
| mcpfault malformed modes | `not_json` / `missing_result` / `wrong_type` |
| mcpfault orphan late after timeout | `orphan_late` |
| mcpfault drift_input / rename_args | `arg_drift` before_upstream |
| mcpfault schema_drift notify | `list_changed` notification |
| litmus-lite cpu.hog | capped `cpu-hog` |
| ChaosMCP max_duration_ms | plan wall-clock refuse |

## Refuse

- Success-rate / silent-failure % dashboards (mcpfault bench face)
- Unbounded CPU hog

## Implementation status (on disk)

| Item | Status |
|------|--------|
| `not_json` / `missing_result` / `wrong_type` | shipped |
| `orphan_late` | shipped |
| `arg_drift` | shipped |
| `list_changed` | shipped (`__FAULTLINE_AFTER_NOTIFY__`) |
| plan `max_duration_ms` | shipped |
| `cpu-hog` | shipped (5 s hard cap) |

## Verdict

0.2.21 closes malformed-wire + orphan-late + arg-drift + CPU pressure without PASS theatre.  
Soak / PASS: **not** claimed.
