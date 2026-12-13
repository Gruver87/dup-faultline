# Triple-auditor — 0.2.23 (Qwen / DeepSeek / principal)

Full post-0.2.22 scan vs MCP Lab Failure Lab / chaos-mcp / MCP SEPs / SmartAI mcp-chaos.

## Internal weak spots

| Hole | Severity |
|------|----------|
| No `result_with_error` (result+error together) | P0 |
| No `missing_jsonrpc` / `invalid_jsonrpc` version | P0 |
| JSON-RPC **batch arrays** not fail-closed refused | P0 |
| No protocol `ping` drop/poison (liveness) | P0 |
| No mid-call `elicitation/create` inject | P1 |
| No mid-call `sampling/createMessage` inject | P1 |
| No `log_flood` (`notifications/message`) | P1 |
| No second-`initialize` refuse on session | P1 |

## Peer map

| Peer strength | DUP close (no %) |
|---------------|------------------|
| MCP Lab malformed_message variants | `result_with_error` / `missing_jsonrpc` / `invalid_jsonrpc` |
| MCP 2025+ batch removed | `batch_refuse` fail-closed |
| MCP Lab protocol_ping_liveness | `ping_drop` |
| MCP Test Kitchen elicitation | `elicitation_inject` |
| SEP sampling (still on wire) | `sampling_inject` |
| chaos-mcp / logging surface | `log_flood` |

## Refuse

- Cost/$ runaway dashboards (SmartAI face)
- Unbounded log flood bytes

## Verdict

0.2.23 closes JSON-RPC contract + ping/elicitation/sampling honesty without PASS theatre.  
Shipped: shim handlers + catalog/audit + `test_polish_0_2_23` + selftest 7r.  
Soak / PASS: **not** claimed.
