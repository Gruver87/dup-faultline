# Independent audit — DeepSeek — Faultline post-0.2.23

Stance: независимый industrial auditor. Фокус: что купит / встроит security+platform команда.

---

## A. Internal

### Сильно

1. Анти-PASS epistemology — редкий продукт; peers продают green face.
2. Живой `mcp-proxy` + Streamable-HTTP reverse-GET (0.2.18) — не только demo server.
3. Correlated faults (`server_episode`, `burst_error`) + plan probability — paper-tier.
4. Integrity: pack receipts, seed stability, redaction, SARIF of SILENT_GREEN only.
5. Pressure probes capped (`disk-fill` / `memory-hog` / `cpu-hog`) — litmus spirit без cluster.
6. PyPI OIDC + CI green path — ship discipline industrial.

### Слабо / дыры

| Hole | Sev | Почему опасно | Proof |
|------|-----|---------------|-------|
| Transport disconnect vs message drop | P0 | Client SDK reconnect path не тестируется shim drop'ом | нет `disconnect` / broken-pipe inject |
| Session invalidation as fault | P0 | Hosted MCP (HTTP) — session death mid-flight | DELETE helper ≠ fault kind |
| Cancel → late response | P0 | Классический duplicate-write + orphan | `cancel_ignore` ≠ `response_after_cancellation` |
| Hang-until-budget | P0 | Отличие delay (finite) vs hang (until client gives up) | нет |
| Progress protocol lie | P1 | invalid progressId / total=0 / regressing % | нет `invalid_progress` |
| Completions / logging levels plane thin | P1 | `log_flood` есть; нет level-spoof / completions/complete poison | partial |
| Auth/OAuth handshake poison | P1 | Enterprise MCP OAuth mid-session | нет auth fault family (lab-only OK) |
| No «experiment record» schema | P1 | Company review wants versions+baseline+faulted+recover in one JSON | portrait/suite close but not named recovery record |
| Agent policy bench missing | P1 | mcpfault compares naive/retry/resilient | нет scripted agent policies → hole counts |
| Docs AUDIT.md header still says 0.2.5→0.2.8 | P2 | Diligence stale face | `docs/AUDIT.md` L3 |
| mcp_shim.py size / complexity | P2 | Maintenance risk; not honesty hole | ~1.7k LOC single module |

### Silent-green риски

- Effect gate bypass if fault_kind=`none` with plan that never arms — UNVERIFIABLE path must stay loud in CI.
- HTML portrait can look «complete» (all cells filled) while recover untested — need phase ribbon for recover.
- Selftest ok in publish notes misread as PASS — packaging must keep «not PASS» string (already).

### DX / enterprise CI

Platform teams buy: (1) one YAML plan, (2) exit 3 on rupture, (3) junit in PR, (4) **proof of recovery**, (5) duplicate-write gate. Items 1–3+5 mostly done; **4** is the diligence gap.

### Не предлагать

Cost dashboards, mandatory K8s, public mainnet language, float money, remote arbitrary upstream.

---

## B. Peers & companies

**Shopify Toxiproxy pattern companies copy:** named proxy, deterministic toxic, cleanup in `afterEach`, assert recover within grace. Faultline network-toxic ≈ Toxiproxy subset; missing **named recover assertion artifact**.

**Chaos Mesh pattern:** experiment CR + probe. We correctly refuse CRD-as-truth; should steal **probe phases** naming into suite (DECLARED already).

**MCP Lab:** scenario JSON + expect outcome/duration — closest to what QA writes. Steal hang/disconnect/session_loss/invalid_progress **without** their «Assertions: passed» chrome → our expect = hole absence / FAIL_CLOSED.

**mcpfault:** silent failure is the diligence killer. Companies fear `failed_silent` more than loud crash. Faultline must name **SILENT_TASK_FAIL** hole class explicitly at agent-task layer.

**ajinb mcp-chaos paper:** ETA/TCAF useful internally for research; product face must invert to hole ledger. Steal correlation insights (already partially), not SLI %.

**What diligence reviewers ask (2025–2026 AI infra):**

1. Can you break the tool plane deterministically? → yes  
2. Do you detect silent success? → yes (SILENT_GREEN)  
3. Do you prove recovery? → **weak**  
4. Do you measure agent wrong-answer under fault? → **weak** (cell-level, not task-level)  
5. Is evidence tamper-evident? → strong (pack/receipts)

---

## C. Ideas (ranked)

| ID | Title | Sev | Steal-from | DUP twist | Acceptance | Refuse-if |
|----|-------|-----|------------|-----------|------------|-----------|
| D1 | `disconnect` + receipt | P0 | MCP Lab / Toxiproxy | hole TRANSPORT_DEAD | proxy kill + test | multi-hop |
| D2 | `session_loss` fault kind | P0 | MCP Lab | HTTP session die mid-call | http_mcp+demo | non-loopback |
| D3 | `hang` capped | P0 | MCP Lab | hold until `hang_ms` or client gone | shim+cap | infinite |
| D4 | `response_after_cancellation` | P0 | MCP Lab | late ok after cancel = rupture trap | shim+obs | — |
| D5 | Experiment record v1 | P1 | Toxiproxy CI guide | steady/fault/recover samples in one JSON | `faultline record` extend | PASS field |
| D6 | Agent-task hole export | P1 | mcpfault | counts of silent/recovered/loud as holes | CLI `task-holes` | % columns |
| D7 | `invalid_progress` | P1 | MCP Lab | broken progress sequence | shim | — |
| D8 | Scripted agent policies (naive/retry) | P1 | mcpfault | policy × fault → hole matrix | lab script | LLM required |
| D9 | Refresh `docs/AUDIT.md` header to 0.2.23+ | P2 | honesty | stale version face | docs edit | — |
| D10 | Split mcp_shim handlers module | P2 | maintainability | no behavior change | refactor+tests | big-bang rewrite |

---

## D. What I refuse

%-ETA hero, K8s CRD green, soak from CI badge, OAuth production secrets in repo, unbounded resource hogs.
