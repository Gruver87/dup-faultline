# Triple-auditor — 0.2.16 (Qwen / DeepSeek / principal)

Peers: agentchaos (IN_DOUBT, shrink, checkpoint), havoc (fail_after), ChaosMCP (YAML aliases).

## Consensus gaps after 0.2.15

| Gap | Peer | Severity | 0.2.16 close |
|-----|------|----------|--------------|
| IN_DOUBT outcome | agentchaos | P0 | shim `in_doubt` |
| fail_after liar | havoc | P0 | shim `fail_after` |
| Multi-fault noise | agentchaos/havoc shrink | P1 | `faultline shrink` |
| Checkpoint flip | agentchaos | P1 | `corrupt-checkpoint` |
| Peer YAML inject names | ChaosMCP | P1 | aliases + YAML load |

## Verdict

Recovery-honesty surface closed without PASS. Not soak.
