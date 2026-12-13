# Triple-auditor — 0.2.13 (Qwen / DeepSeek / principal)

Peers: ChaosMCP (phase + truncate + fixture assert), mcp-chaos (record HTML), Toxiproxy (packet_loss).

## Consensus gaps after 0.2.12

| Gap | Peer | Severity | 0.2.13 close |
|-----|------|----------|--------------|
| Phase declared, not enforced | ChaosMCP `before_upstream` | P0 | `drop_request` + phase on shim/plan |
| Partial result paints ok | ChaosMCP `truncate_result` | P1 | shim `truncate` |
| No ground-truth assert CLI | ChaosMCP assertions | P0 | `assert-fixture` |
| Record JSONL unread | mcp-chaos HTML | P1 | `record-report` |
| Missing every-N loss | Toxiproxy | P1 | `packet_loss` toxic |

## Refuse (stay behind on purpose)

- Resilience % dashboards
- Fail-open proxy default
- Claiming soak/PASS from selftest

## Verdict

0.2.13 closes the P0 honesty holes named by all three auditors. Not soak. Not PASS.
