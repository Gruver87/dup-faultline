# Independent full audit — Qwen — Faultline 0.2.30

Stance: внешний эксперт. Не продаю PASS. Disk + peers 2026.

## Evidence on disk

- Version **0.2.30**; `faultline audit` **95/95** covered; selftest **ok**; holes `[]`
- ~63 Python modules; 56 MCP shim kinds; 33 test modules; exit 0/1/2/3; PyPI OIDC
- Face: effect gate, portrait, Monitor incident-rail, remediation hints, baseline/wire/tasks-admit/safe-io

## Strong

1. Honesty epistemology (FAIL_CLOSED / SILENT_GREEN / UNVERIFIABLE / effect gate) — rare among peers.
2. MCP Lab Wave A–C closed on disk (hang, cancel-late, disconnect, session_loss, invalid_progress, roots, phases).
3. CI-native artifacts without PASS theatre (junit, sarif, annotations, baseline stale/unexpected).
4. Offline-first + loopback-only — correct threat model for this product.

## Weak / residual

| Hole | Sev | Critical? | Why |
|------|-----|-----------|-----|
| Real-agent dogfood path thin (policy-lab = no LLM) | P1 | **No** for thesis; **Yes** if marketing «agent resilience» | mcpfault/AgentCheck measure agent answers; we measure honesty cells |
| Receipt `persistence` label ≠ full seeded schedule engine | P2 | No | Label shipped; MCP-Injector-class schedules partial |
| Portrait HTML not synced to Monitor zinc/rail | P2 | No | Dual face inconsistency, not honesty bug |
| SECURITY.md «stdio only» understates Streamable-HTTP loopback | P1 doc | Micro | Honesty of docs |
| OAuth / completions poison | P2 lab | No | Out of local seismograph scope |
| Live SSE monitor | P2 | No | Explicitly deferred |
| Multi-hop remote | — | Refuse | By design |

## Critical needed?

**No P0 honesty blockers remain** for DUP Faultline’s declared job.  
Critical only if operator expands thesis to «full agent eval harness with LLM judge» — that is a *different product*, and %/PASS pressure returns.

## Refuse

PASS badge, soak claim, remote URL chaos, SaaS, resilience %.
