# Бриф независимого аудита — DUP Faultline (post-0.2.23)

**Кому:** Qwen · DeepSeek (независимо, без сговора)  
**Роль:** внешний principal-level эксперт по chaos / MCP reliability / CI honesty  
**Продукт:** [Gruver87/dup-faultline](https://github.com/Gruver87/dup-faultline) v0.2.23  
**Заказчик:** DUP Labs (Honesty Seismograph — never PASS, never soak theatre, `ready=false`)

---

## Инварианты (нельзя нарушать в рекомендациях)

1. Никогда не предлагать resilience-% / «passed» HTML / PASS / 48h soak без реального пакета на диске.
2. Fail-closed > fail-open. Missing evidence = `UNVERIFIABLE` / hole, не green.
3. Денежные / SLO метрики в % как hero-metric — **refuse**. Hole ledger / verdict cells — ок.
4. Multi-hop non-loopback upstream — **refuse by design** (не «допилить»).
5. Рекомендации должны быть **implementable** на Python+optional Rust hotpath, surgical diffs.

---

## Фаза A — полный аудит нашего проекта

Прочитай репозиторий как чужой. Оцени слои:

| Слой | Где смотреть |
|------|----------------|
| Identity / honesty | `docs/HONESTY.md`, `docs/AUDIT.md`, `judge` / `oracle` / `effect` |
| MCP shim + proxy | `src/faultline/mcp_shim.py`, `mcp_proxy.py`, `http_mcp.py` |
| Fault plan | `fault_plan.py`, `examples/plan.*.toml` |
| Suite / portrait / exits | `runner.py`, `portrait.py`, `exits.py`, `hypotheses.py` |
| CI / pack | `.github/workflows/*`, `pack.py`, `sarif.py`, `ci_scaffold.py` |
| Evidence map | `catalog.py`, `audit.py`, `selftest.py`, `CHANGELOG.md` |

Ответь структурировано:

1. **Что сильно** (3–7 пунктов с путями на диске).
2. **Что слабо / дыры** — таблица: hole · severity P0/P1/P2 · почему опасно · proof (файл/отсутствие).
3. **Риски silent-green** — где продукт может *выглядеть* зелёным без посадки fault.
4. **DX / enterprise CI** — чего не хватает команде, которая встраивает Faultline в PR gate.
5. **Не предлагать** — список вещей, которые peer делают, но мы **намеренно** не копируем (и почему).

---

## Фаза B — аудит топовых компаний и peer-проектов

Те же критерии, но по публичным продуктам / практикам:

| Класс | Примеры |
|-------|---------|
| MCP chaos / fault | ChaosMCP (ColinLeeCampbell), mcp-chaos (ajinb), mcpfault harness, SmartAI mcp-chaos, MCP Lab / Failure Lab |
| Infra chaos | Toxiproxy (Shopify), Chaos Mesh, LitmusChaos |
| Agent reliability harness | MCP Test Harness / similar agent-task benches |
| Enterprise CI expectation | JUnit/SARIF, recovery assert, pre-fault steady-state, cleanup, archived evidence |

По каждому классу:

1. Как **реально** работает (inject point, ground truth, verdict).
2. Что **компании хотят видеть** на ревью / в diligence (артефакты, exit codes, recovery).
3. Где peer **впереди** нас и почему это работает у них.
4. Где мы **впереди** (honesty epistemology) — не размывать.

---

## Фаза C — твои идеи (только свои)

Предложи **5–10** усилений для Faultline:

- Формат: `ID` · title · severity · steal-from · DUP twist (как invert без %) · acceptance (тест/lab/CLI) · refuse-if.
- Не дублируй уже закрытое в 0.2.19–0.2.23 (см. `CHANGELOG.md` / `docs/AUDIT.md` §7).
- Приоритет: foundational honesty > feature theatre.

---

## Фаза D — сдача

Верни один markdown:

```text
# Independent audit — <Qwen|DeepSeek> — Faultline post-0.2.23
## A. Internal
## B. Peers & companies
## C. Ideas (ranked)
## D. What I refuse
```

После обеих сдач principal + Qwen + DeepSeek сходятся в `docs/deliberation/triple_audit_0.2.24_plan.md` (что делать дальше).
