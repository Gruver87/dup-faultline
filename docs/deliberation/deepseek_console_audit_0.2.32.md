# Independent console audit — DeepSeek — Faultline 0.2.32 (working tree)

**Runner (honest):** `deepseek-chat` via `https://api.deepseek.com/v1` (`DUP_LLM_MODEL`).  
**Not PASS. Not soak.**

---

# Аудит DUP Faultline Honesty Console 0.2.32 (working tree)

## 1. Позиция

Это локальная честная пульпа для одного оператора на loopback: заявленная задача узкая, и в этих рамках срез консоли в основном честен — он не притворяется песочницей, не прячет residual и fail-closed по умолчанию. Но «честность» здесь держится на дисциплине оператора и на том, что никто не трогает `_KNOWN_ROOTS`, `%TEMP%` и `~/.faultline` руками — это не изолированная система, а инструмент с явными границами, и границы эти местами держатся на честном слове.

## 2. Сильное

- **Fail-closed по умолчанию**: `ready always false`, вердикты только FAIL_CLOSED / SILENT_GREEN / UNVERIFIABLE — нет «зелёного» выхода, который можно случайно принять за успех.
- **Loopback + CSRF + Host-only**: ThreadingHTTPServer на 127.0.0.1:8797 с проверкой Host и CSRF-токеном — для локальной пульпы это адекватный минимум, не театр.
- **GitHub clone https-only, `GIT_TERMINAL_PROMPT=0`**: приватные репозитории падают закрыто, без интерактивного запроса креденшелов. Правильное решение.
- **Удаление эфемерного только под `clones/`**: проверка префикса пути перед удалением — единственный способ не снести чужое; сделано.
- **Purge разделён по зонам**: console cache отдельно от `DUP_Projects`, TEMP-очистка ограничена `faultline-*`.
- **Scratch map** (`GET /api/scratch` + `docs/SCRATCH.md` + вкладка Мусор).
- **Residual перечислен явно**.
- **13 тестов на dashboard** покрывают базовый контур.

## 3. Слабые места / residual

| Hole | Sev | Honesty-critical? | Why |
|---|---|---|---|
| Нет live HTTP clone-теста (только parse) | P1 | Да | Парсер URL ≠ работающий clone. |
| `inspect` glob `**/*scenario*.toml` на больших клонах | P1 | Да | Может выглядеть как зависание. |
| `load_last` переинспектирует и перезаписывает `last` | P2 | Да | Чтение мутирует состояние. |
| Нет cancel джобы | P1 | Да | Только kill → грязное состояние. |
| `_KNOWN_ROOTS` machine-specific | P2 | Да | На другой машине тихо пусто. |
| Purge TEMP по префиксу `faultline-*` | P2 | Да | Чужой префикс в TEMP уйдёт. |
| iframe monitor/portrait своя тёмная тема | P2 | Нет | Косметика. |
| Chrome 5 языков, engine ru\|en | P1 | Да | Тихое несоответствие UI vs движок. |
| Keyboard O/S/D/R вне input | P2 | Нет | UX. |
| CLI вне UI | P2 | Нет | Intentional. |
| Нет mesh/soak | — | — | Не заявлено. |

## 4. Нужен ли critical?

**Нет** для заявленной задачи (локальная честная пульпа). P1 — долг перед заявленным поведением, не провал модели угроз. Если консоль начнут использовать как доказательство для внешнего наблюдателя — P1 становятся блокерами.

## 5. Отказ

PASS, soak, security audit, ES/PT/DE на движке, сетевая проверенность clone, переносимость `_KNOWN_ROOTS`, атомарность purge, mesh/soak, CLI вне среза.
