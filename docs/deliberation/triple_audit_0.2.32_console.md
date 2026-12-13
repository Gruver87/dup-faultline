# 0.2.32 — Honesty Console triple audit (Qwen / DeepSeek / principal)

Scope: localhost pulpit (`faultline ui`), not MCP lab 0.2.30. **Not PASS. Not soak.**

| Auditor | How obtained |
|---------|----------------|
| Qwen | Ollama `qwen2.5:14b` local generate (~260s). DashScope `qwen-plus` **401** — cloud Qwen не состоялся |
| DeepSeek | `deepseek-chat` `api.deepseek.com` — полный текст |
| Principal | Disk: `server.py` / `index.html` / `tests/test_dashboard.py` (13 passed) / `docs/SCRATCH.md` |

## Qwen (local 14b)

Сильное: fail-closed, CSRF, HTTPS clone, чистка кэша.  
Таблица — **всё P2**. Закрытие «есть P0/P1» **противоречит таблице** — не принимать как P0.  
Полезное: glob, mutate-on-read last, no cancel, default-branch clone, no live clone test.

## DeepSeek

Сильное: loopback+CSRF, https-only clone + `GIT_TERMINAL_PROMPT=0`, ephemeral delete только под `clones/`, зональный purge, scratch map.  
P1: нет live HTTP clone-теста; glob; нет cancel; UI 5 языков vs engine ru\|en.  
Critical for declared job: **нет**.

## Principal (выбор)

**Declared job:** один оператор, loopback, честный скан/прогон, видимый путь, уборка следов. В этих рамках консоль **достаточна**. Не security audit, не multi-user, не GitHub-as-a-service.

Согласен с DeepSeek по сути, не с Qwen-закрытием про «немедленные P0».

| Hole | Principal sev | Ship blocker? |
|------|---------------|---------------|
| Нет live `git clone` теста | P1 engineering | Нет для pulpit; да если клоун в README как proven |
| Chrome ES/PT/DE ≠ engine lang | P1 honesty-of-UI | Нет, если не врать в копирайте (уже в Kit) |
| Нет job cancel | P1 UX | Нет |
| `load_last` пишет last | P2 | Нет |
| `_KNOWN_ROOTS` hardcoded | P2 portability | Нет на этой машине |
| glob `**/*scenario*` | P2 perf | Нет |
| iframe тема | P2 | Нет |
| TEMP prefix `faultline-*` | P2 | Приемлемо, задокументировано |

**Critical needed? Нет** для локального пульта.

### Refuse

PASS, soak, пентест, изоляция клонов как sandbox, полный перевод матрицы на ES/PT/DE, «clone проверен по сети тестом», переносимость чипов без правки `_KNOWN_ROOTS`.

### Optional next (не делать, пока не скажешь)

1. Один live clone-тест на публичный tiny repo **или** mock subprocess — чтобы P1 parse≠clone закрыть честно.  
2. `engineLang()` уже ru\|en; в хроме подпись «матрица только RU/EN» когда lang∉{ru,en}.  
3. Cancel job (flag + refuse new) — если долгие suite бесят.

Packs: `qwen_console_audit_0.2.32.md`, `deepseek_console_audit_0.2.32.md`.
