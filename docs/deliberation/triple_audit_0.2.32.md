# 0.2.32 — Full product triple audit (Qwen / DeepSeek / principal)

Scope: DUP Faultline **engine + Honesty Console** working tree `0.2.32` (unreleased console slice vs PyPI tag docs). **Not PASS. Not soak.** Mesh probe: **N/A** (not L1).

| Auditor | How obtained |
|---------|----------------|
| Qwen | Ollama `qwen2.5:14b` stream generate ~300s. DashScope `qwen-plus` **401** — cloud Qwen не состоялся |
| DeepSeek | `deepseek-chat` `api.deepseek.com` — полный текст |
| Principal | Re-run this turn + `server.py` cancel contract |

Packs: `qwen_full_audit_0.2.32.md`, `deepseek_full_audit_0.2.32.md`. Console-only pack remains `triple_audit_0.2.32_console.md`.

## Disk this turn (2026-12-13, this session)

| Gate | Result |
|------|--------|
| `pytest tests -q` | **241 passed** in 20.36s |
| `ruff check src tests --select F` | All checks passed |
| `python -m faultline.cli selftest` | `ok: true`, `failed: []`, `ready: false`, v0.2.32 |
| `python -m faultline.cli audit` | `covered: 95`, `total: 95`, `holes: []`, `ready` implied false via selftest |
| Console `http://127.0.0.1:8797/` | `GET /api/doctor` `ok: true` **`ready: false`**; HTML: Инструкция / Stop / Open |

Soak 48h: **not run**. Live network `git clone` from console: **not run this turn** (unit test mocks argv).

## Three voices

| | Qwen 14b | DeepSeek | Principal |
|--|----------|----------|-----------|
| Engine `ready=false` + 95/95 | implicit | Yes, honest | **Yes** |
| Console live | Yes | Yes | **Yes** |
| Declared job done? | **Да** (critical) — inconsistent with empty P0 table | **Нет** as *claimed quality* (§4) | **Yes for seismograph + local pulpit**; residuals are P1 engineering / honesty-of-UI |
| P0 left? | Claims Да, table has none | Labels High, not P0 | **No P0** |
| PASS / soak | Refuse | Refuse | **Refuse** |

## Principal (выбор)

**Declared job:** honesty seismograph (catalog traps, effect gate, `ready` always false, never PASS/% ) plus one-operator **localhost pulpit** (scan / suite / monitor / portrait / catalog / doctor / diagnose / Open path / ephemeral https clone / zonal purge / 5-lang chrome).

That job **holds on disk this turn**. Pytest/ruff/selftest/audit/live doctor agree. Console is not a hosted GitHub scanner.

Disagree with DeepSeek §4: cooperative Stop is **documented** (`note` on `/api/cancel`: in-flight suite may still write disk). That is fail-closed copy, not silent green. Missing **live** clone test is an **evidence gap**, not a proof that clone is fake. Soak absence is honesty, not a failed soak.

Disagree with Qwen closing **Да** as if P0: table is P1/P2 only; soak as P2 is the wrong severity for a *claim* (the claim is simply **not made**).

| Hole | Principal sev | Ship blocker for pulpit? |
|------|---------------|--------------------------|
| No live HTTP `git clone` in CI | P1 evidence | Нет, если не писать «clone proven on network» |
| Cancel = Event, does not kill `run_suite` | P1 honesty-of-UI | Нет: API/UI already say suite may write disk |
| Engine explain/monitor ru\|en only | P1 copy | Нет, если chrome несёт engine-note (уже) |
| `_KNOWN_ROOTS` hardcoded + `FAULTLINE_PROJECT_ROOTS` | P2 portability | Нет на этой машине |
| Working tree ahead of PyPI 0.2.32 docs | P1 release honesty | Да **только** если tag/PyPI без этого среза выдавать как «консоль в 0.2.32 на PyPI» |
| Monitor/portrait iframe own theme | P2 | Нет |
| 48h soak | — | **Not run.** Do not claim. |
| Mesh probe | — | N/A |

**Critical needed to ship the local pulpit?** **Нет.**  
**Critical needed to call PASS / soak / security audit / engine ES-PT-DE?** **Refuse — never.**

### Refuse

- PASS, soak, resiliency %, pentest, production-ready
- Engine coverage ES/PT/DE (chrome ≠ matrix)
- Live clone proven
- Cancel kills the suite process
- Cloud Qwen this turn (401)
- Mesh probe
- PyPI tag already contains this console slice (working tree unreleased)

### Optional next (не делать, пока не скажешь)

1. Один live clone против крошечного публичного https-репо **или** оставить mock и не врать в README.
2. Kill in-flight suite (process group) — only if operator wants Stop = SIGKILL.
3. Релизный bump, когда консоль должна совпасть с PyPI.

**Итог:** продукт **работает** на этом прогоне (241 / ruff / 95/95 / консоль живая, `ready=false`). Это **не** PASS и **не** soak.
