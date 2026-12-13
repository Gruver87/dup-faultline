# 0.2.30 — Finish honesty slice

Operator: «доведем до конца Faultline».

## Closed this release

| Item | Module / CLI |
|------|----------------|
| Known-holes baseline (unexpected + stale) | `baseline_holes` / `faultline baseline` / `run --baseline-holes` |
| Dual MCP wire eras | `wire_ledger` / `faultline wire-ledger` / scenario `wires`+`wire` |
| Tasks idempotency + cancel≠stop | `mcp_tasks_admit` / `faultline tasks-admit` |
| Secret refuse-before-write | `safe_io` / `run --safe-write` |
| Opt-in single-fault gate | scenario `single_fault=true` |
| Persistence label on receipt | `receipt.persistence` |

## Still refused by design

- Remote URL / multi-hop chaos
- SaaS dashboard, auto-fix PRs, PASS/% badges
- Live SSE monitor (P2 optional — not required for “done”)

## Done means

Honesty-trap catalog covered; local + CI gates speakable; never PASS / never soak.

Soak / PASS: **not** claimed.
