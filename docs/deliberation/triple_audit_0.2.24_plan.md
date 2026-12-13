# Triple-auditor сходимость — план 0.2.24+ (Qwen · DeepSeek · principal)

**Входы:**  
- `independent_expert_brief_post_0.2.23.md`  
- `qwen_independent_audit_post_0.2.23.md`  
- `deepseek_independent_audit_post_0.2.23.md`  
**База:** Faultline **0.2.23** (CI+PyPI shipped). Soak/PASS: **не** заявлены.

---

## Согласие трёх (консенсус)

Все трое независимо сошлись:

1. **Protocol timing/transport gap (MCP Lab)** — главный незакрытый кластер: `hang`, `response_after_cancellation`, `disconnect`, `session_loss`, `invalid_progress`.
2. **Recovery proof** — компании на diligence хотят steady → fault → recover; у нас сильный fault inject, слабый явный recover gate.
3. **Agent-task silent failure** — mcpfault taxonomy (`failed_silent` / `recovered`) нужна как **hole ledger**, не как % таблица.
4. **Не копировать** peer face: ETA/TCSR/%, K8s CRD truth, PASS HTML, multi-hop upstream.
5. Identity Faultline остаётся сильнее peers на honesty epistemology; отставание — в **protocol timing + recovery + task-level silent holes**.

Расхождение (minor): DeepSeek сильнее давит на experiment-record schema и agent policies; Qwen — на roots plane и pre-fault steady hard-fail. Principal принимает **оба** как P1 после P0 protocol cluster.

---

## Что делать дальше (ранжировано)

### Wave A — 0.2.24 P0 (protocol timing / transport)

| # | Work | Owner thesis | Acceptance |
|---|------|--------------|------------|
| 1 | `hang` (capped `hang_ms`) | Q1=D3 | shim + demo + polish test; hard cap |
| 2 | `response_after_cancellation` | Q2=D4 | distinct obs from `cancel_ignore`; late result after cancel |
| 3 | `disconnect` (stdio/proxy pipe kill + receipt) | Q3=D1 | proxy + test; loopback only |
| 4 | `session_loss` HTTP fault inject | Q4=D2 | http_mcp mid-call session die → FAIL_CLOSED/hole |
| 5 | catalog + audit + selftest + CHANGELOG bump | principal | 76+ traps covered; no PASS language |

### Wave B — 0.2.25 P1 (progress / roots / recovery)

| # | Work | Owner thesis | Acceptance |
|---|------|--------------|------------|
| 6 | `invalid_progress` | Q5=D7 | bad progressId/total sequence |
| 7 | `roots_inconsistency` | Q6 | list≠read ghost pattern |
| 8 | Suite phases: steady → fault → recover | Q8=D5 | recover miss → rupture or UNVERIFIABLE; experiment record JSON |
| 9 | Pre-fault steady hard-fail | Q9 | baseline broken → exit 3 |
| 10 | Agent-task hole ledger (silent/recovered/loud) | Q7=D6 | CLI export holes only — **no %** |
| 11 | Scripted naive/retry policies (no LLM required) | D8 | lab matrix policy×fault → holes |

### Wave C — P2 hygiene (не блокирует)

| # | Work |
|---|------|
| 12 | Refresh `docs/AUDIT.md` version header to current |
| 13 | Optional: split `mcp_shim` handlers (behavior-identical) |
| 14 | Optional: agent-skill UX (SmartAI) — only if operator asks |

### Refuse (все трое)

- Resilience % / ETA-as-hero / passed chrome  
- Multi-hop non-loopback upstream  
- K8s CRD as truth  
- Soak/PASS from selftest, audit, or CI badge  
- Unbounded hang / log / memory  

---

## Principal verdict

**Следующий ship-цикл = Wave A → tag 0.2.24.**  
Не открывать Wave B параллельно, пока hang/cancel-late/disconnect/session_loss не на диске с тестами и audit rows.

Критерий готовности 0.2.24: ruff F + full pytest + selftest + audit covered + CI green + tag; soak **не** claim.
