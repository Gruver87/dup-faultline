# Triple-auditor — 0.2.15 (Qwen / DeepSeek / principal)

Peers: mcp-chaos (SSE), ChaosMCP (redaction / SIGTERM), Toxiproxy.

## Consensus gaps after 0.2.14

| Gap | Peer | Severity | 0.2.15 close |
|-----|------|----------|--------------|
| SSE event framing | mcp-chaos Streamable HTTP | P1 | `http-mcp --sse` |
| Secrets in records | ChaosMCP redaction | P1 | `redact` + report |
| Hard kill only | ChaosMCP SIGTERM→KILL | P2 | `_graceful_kill` |

## Still open

- Full reverse-GET SSE upstream proxy (not loopback demo)
- PyPI OIDC · Jepsen shrink

## Verdict

Transport/report honesty holes closed without PASS theatre. Not soak.
