# Triple-auditor — 0.2.14 (Qwen / DeepSeek / principal)

Peers: ChaosMCP MVP fault set (10 types), mcp-chaos, Toxiproxy.

## Consensus gaps after 0.2.13

| Gap | Peer | Severity | 0.2.14 close |
|-----|------|----------|--------------|
| replace_result liar ok | ChaosMCP | P0 | shim `replace` |
| process_exit mid-call | ChaosMCP | P1 | kill_upstream + proxy.kill |
| tool_error ≠ rpc error | ChaosMCP | P1 | shim `tool_error` isError |
| jitter delay | ChaosMCP | P1 | seed-stable `jitter` |
| max_tool_calls assert | ChaosMCP | P0 | fixture ledger + assert |

## Refuse

- PASS / resilience % / OTLP-as-truth
- Claiming soak from selftest

## Verdict

ChaosMCP MVP fault surface mirrored with DUP honesty vocabulary. Not soak. Not PASS.
