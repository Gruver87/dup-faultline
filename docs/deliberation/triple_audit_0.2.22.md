# Triple-auditor — 0.2.22 (Qwen / DeepSeek / principal)

Full post-0.2.21 scan vs mcpfault / ChaosMCP / chaos-mcp / MCP Test Kitchen / SmartAI mcp-chaos.

## Internal weak spots

| Hole | Severity |
|------|----------|
| Faults are tools/call-only — no `resources/*` plane | P0 |
| No `prompts/*` list≠get inconsistency | P0 |
| No `notifications/progress` inject under tools/call | P0 |
| No cancel-ignore (client cancelled, result still lands) | P1 |
| No `duplicate_tool_names` in tools/list | P1 |
| No capped `huge_payload` result | P1 |
| No `malformed_content` (content[] shape lie) | P1 |
| No context-friction ledger (SmartAI efficiency without %) | P1 |

## Peer map

| Peer strength | DUP close (no %) |
|---------------|------------------|
| mcpfault limitation: tools only | `resources_inconsistency` + `prompts_inconsistency` |
| MCP everything / progressToken | `progress_inject` |
| cancel semantics | `cancel_ignore` |
| chaos-mcp duplicate-tool-names / huge-payload | shim kinds (capped) |
| SmartAI efficiency profile | `context-friction` hole ledger (no %) |

## Refuse

- Token-cost % / blast-radius dashboards
- Unbounded huge payloads

## Implementation status (on disk)

| Item | Status |
|------|--------|
| `resources_inconsistency` | shipped |
| `prompts_inconsistency` | shipped |
| `progress_inject` | shipped |
| `cancel_ignore` | shipped |
| `duplicate_tool_names` / `huge_payload` / `malformed_content` | shipped |
| `context-friction` | shipped (never %) |

## Verdict

0.2.22 opens the non-tools MCP plane and progress/cancel honesty without PASS theatre.  
Soak / PASS: **not** claimed.
