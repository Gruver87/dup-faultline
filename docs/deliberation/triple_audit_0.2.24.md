# Triple-auditor — 0.2.24 (Qwen / DeepSeek / principal)

Wave A from `triple_audit_0.2.24_plan.md` — MCP Lab timing/transport.

## Closed

| Fault | Notes |
|-------|-------|
| `hang` | `hang_ms` / `delay_ms`, hard cap 5 s |
| `response_after_cancellation` | cancel forwarded; late result ≠ `cancel_ignore` |
| `disconnect` | response drop + `disconnect_transport` pipe cut |
| `session_loss` | HTTP 404 mid-call + stdio JSON-RPC error |

## Refuse

- Unbounded hang
- Multi-hop upstream
- PASS / soak

## Verdict

0.2.24 closes MCP Lab timing/transport P0 cluster without PASS theatre.
