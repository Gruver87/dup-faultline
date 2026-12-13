# Independent audit — Qwen — Faultline post-0.2.23

Stance: внешний эксперт. Не сотрудник DUP. Не продаю PASS.

---

## A. Internal

### Сильно

1. **Effect gate / UNVERIFIABLE** — `effect.py` + runner: fault не сел → не green. Это rare among peers.
2. **Four-facts / fixture assert** — ChaosMCP spirit, но fail-closed default (`mcp_proxy`, `fixture_assert`).
3. **Catalog × audit × selftest** — 76/76 traps mapped; `faultline audit` is diligence-grade evidence map.
4. **MCP plane breadth after 0.2.19–0.2.23** — tools/resources/prompts + JSON-RPC contract + elicitation/sampling + ping.
5. **Exit 0/1/2/3 + JUnit + SARIF** — enterprise CI already speakable without «passed» face.
6. **Plan: probability / priority / regex / max_duration / shrink** — research-grade, seed-stable.

### Слабо / дыры

| Hole | Sev | Почему опасно | Proof |
|------|-----|---------------|-------|
| Нет `hang` (удержание без drop) | P0 | MCP Lab timing: agent timeout vs mid-hold — другой honesty trap, чем `timeout`/`delay` | нет kind в `FAULT_KINDS` |
| Нет `response_after_cancellation` | P0 | Late reply после cancel = orphan theatre; `cancel_ignore` — другая семантика (swallow cancel) | MCP Lab Timing group absent |
| Нет `disconnect` / mid-stream transport kill | P0 | Реальные агенты видят broken pipe; shim только message-level | нет transport-kill fault на stdio/HTTP proxy |
| Нет `session_loss` (HTTP MCP session invalidate) | P0 | Streamable-HTTP: session DELETE есть, но нет **inject** «убить session mid-call» как fault kind | `http_mcp` Last-Event-ID/DELETE ≠ fault inject |
| Нет `invalid_progress` | P1 | Broken progress token/sequence ≠ inject-before-result | только `progress_inject` |
| Нет `roots_*` plane | P1 | MCP roots/list vs roots/read inconsistency как resources/prompts | отсутствует |
| Нет agent-task outcome ledger | P1 | mcpfault: failed_silent / recovered; у нас matrix cells, но нет task-level recovery taxonomy | нет `agent_task` / bench outcomes module |
| Нет recovery-phase gate | P1 | Enterprise CI (Toxiproxy/Chaos Mesh guides): steady → fault → recover assert | suite = fault cells; нет явной recover window |
| Нет pre-fault steady-state fail | P1 | «Fail if baseline already broken» — company gate #1 | hypotheses частично; нет hard preflight cell |
| Native Rust hotpath thin | P2 | hash only; peers Go proxies faster — не блокирует honesty | `native/faultline_native` |

### Silent-green риски

- Demo upstream echo может рисовать FAIL_CLOSED без реального agent path — ок для demo, опасно если diligence путает с soak.
- `batch_refuse` / fail-closed parse: `internal_errors` → UNVERIFIABLE — правильно, но CI consumers must not treat exit 1 as «green enough».
- Catalog 100% covered ≠ product complete — audit honesty note already says so; keep that face.

### DX / enterprise CI

Нужно: one-command **recovery scenario**, GitHub Action consumer that fails on rupture **and** on missing recover, agent-task hole export (не %). Уже есть: junit/sarif/ci scaffold/doctor.

### Не предлагать

- Resilience % dashboards (mcp-chaos ETA as hero).
- K8s CRD control plane as truth.
- Multi-hop non-loopback upstream.
- Claiming soak from selftest.

---

## B. Peers & companies

| Peer | Как работает | Что хотят компании | Vs Faultline |
|------|--------------|--------------------|--------------|
| **ChaosMCP** | stdio proxy + fixture ground truth + assertions | reproducible four-facts, plan YAML | Мы: fail-closed default + portrait; они: fixture assertions first-class earlier |
| **ajinb mcp-chaos** | correlated bursts + blast-radius SLIs | paper metrics, ETA=A×C | Мы впереди на anti-% ; отстаём на **task blast ledger** (без %) |
| **mcpfault** | bench: silent vs recovered | agent policy comparison | Нужен **hole taxonomy** silent/recovered, не table % |
| **MCP Lab** | deterministic scenarios: hang, cancel-late, disconnect, session_loss, invalid_progress | focused failure paths + JUnit | **Largest remaining protocol gap set** |
| **SmartAI mcp-chaos** | agent skill, HTML report, duplicate-write | «chaos-test my MCP» UX | Мы: correlate/dupwrite есть; skill UX — optional P2 |
| **Toxiproxy** | TCP toxics, cleanup, recovery | PR-lane: inject + assert recover | Network toxic есть; **recovery assert phase** слабее |
| **Chaos Mesh / Litmus** | K8s experiment + probes | staging blast radius | Refuse K8s as core; keep litmus-spirit hypotheses |

**Company diligence wants:** deterministic seed, exit≠0 on honesty fail, artifact (junit/sarif/html), recovery proof, no silent green by omission, archived injector+app telemetry. Faultline covers most except **explicit recover phase** and **agent-task silent-failure ledger**.

---

## C. Ideas (ranked)

| ID | Title | Sev | Steal-from | DUP twist | Acceptance | Refuse-if |
|----|-------|-----|------------|-----------|------------|-----------|
| Q1 | `hang` — hold response until client timeout budget | P0 | MCP Lab | hole HANG_ORPHAN, never % | shim+demo+test | unbounded hang (cap) |
| Q2 | `response_after_cancellation` | P0 | MCP Lab | late result after cancel → SILENT_GREEN trap | shim+test | merge with cancel_ignore without new obs |
| Q3 | `disconnect` mid-stream | P0 | MCP Lab / Toxiproxy | kill pipe + receipt | proxy+test | remote multi-hop |
| Q4 | `session_loss` HTTP inject | P0 | MCP Lab | invalidate session mid-call → hole | http_mcp+test | non-loopback |
| Q5 | `invalid_progress` | P1 | MCP Lab | bad token/total sequence | shim+test | flood unbounded |
| Q6 | `roots_inconsistency` | P1 | resources/prompts pattern | list≠read | shim+catalog | — |
| Q7 | Agent-task hole ledger | P1 | mcpfault outcomes | failed_silent/recovered as **holes**, no % | new module+CLI | ETA/TCSR hero metrics |
| Q8 | Suite phases: steady→fault→recover | P1 | Toxiproxy CI gates | recover miss = rupture/unverifiable | runner+hypotheses | soak claim |
| Q9 | Pre-fault steady hard-fail | P1 | Chaos Mesh guide | baseline SILENT_GREEN → exit 3 | runner | — |

---

## D. What I refuse

%-faced blast radius, K8s CRD truth, PASS from audit, soak from pytest, unbounded hang/log bytes.
