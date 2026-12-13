# Independent full audit — DeepSeek — Faultline 0.2.30

Stance: company diligence reviewer. Ask: what would make me reject / accept for internal use?

## Accept for internal use when

- Need fail-closed honesty under inject for CLI/MCP adapters
- Need CI exit 3 on SILENT_GREEN + sealed packs
- Need offline Monitor scrub without green HTML lies

**0.2.30 meets that bar.** Catalog evidence map is diligence-grade.

## Reject / hold if buyer wanted

| Want | Status | Note |
|------|--------|------|
| Calibrated ecosystem fault rates (MCP-Injector paper) | Missing | We have kinds + persistence *label*, not mined schedule priors |
| Live multi-server topology blast | Refused | Correct refuse |
| OAuth AS / mid-session auth poison | Absent | Lab-only OK for this product |
| One-click «point at prod URL» | Absent | Correct refuse |
| LLM-as-judge agent scores | Absent by design | task-holes need caller ground truth |

## Residual risks (honest)

1. **Demo targets ≠ customer MCP** — diligence must run `mcp-proxy` against *their* server; fixtures alone ≠ certification of a product.
2. **Compound fault plans** — powerful; `single_fault` opt-in is right; default matrix multi-fault can confuse cell attribution if operators ignore docs.
3. **shim monolith size** — maintenance risk, not customer honesty risk.
4. **Doc drift** — SECURITY/README must stay aligned with http-mcp loopback reality.

## Critical needed for «ship as DUP Labs finished tool»?

| Item | Critical? |
|------|-----------|
| Dogfood recipe: wrap *one* real DUP MCP / command target in README | **P1 DX** — not a code hole, adoption hole |
| Fix SECURITY.md Streamable-HTTP wording | **P1 doc** |
| Portrait visual parity with Monitor | P2 |
| Persistence schedule engine | P2 research |
| Live SSE monitor | P2 optional |

**No further P0 protocol holes** vs MCP Lab checklist we accepted in 0.2.24–25.

## Verdict

**Accept as finished honesty seismograph.**  
Do not accept as «security audit firm» or «agent resilience % bench» — and product correctly refuses those claims.
