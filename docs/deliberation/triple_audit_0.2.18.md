# Triple-auditor — 0.2.18 (Qwen / DeepSeek / principal)

Peer gap: MCP Streamable HTTP reverse-GET + agentchaos ReverseGET / mcp-chaos SSE proxy.

## Close

| Item | Evidence |
|------|----------|
| GET Accept text/event-stream | `HttpMcpProxy.do_GET` |
| Proxy → real upstream GET | `UpstreamHttpMcp` + `--reverse-get` |
| Per-event fault on reverse | `fault_sse_event` |
| POST still works via upstream | `--with-upstream` |

## Refuse

- Non-loopback upstream (security)
- PASS / soak claims

## Verdict

P2 reverse-GET closed for loopback industrial labs. Not soak. Not PASS.
