# Independent full audit — DeepSeek — Faultline 0.2.32 (working tree)

**Runner (honest):** `deepseek-chat` at `https://api.deepseek.com/v1`.  
**Not PASS. Not soak.** Brief: `%TEMP%\fl_full_audit_brief.md`. Raw: `%TEMP%\fl_deepseek_full_audit.md`.

Disk evidence this turn (not invented by the model): pytest **241 passed**; ruff F green; `faultline selftest` ok `failed=[]` `ready=false`; `faultline audit` **95/95** `holes=[]`; live console `GET /api/doctor` `ready=false`; HTML contains Инструкция / Stop / Open.

Raw model output (unedited):

# Независимый аудит DUP Faultline 0.2.32 (рабочее дерево)

## 1. Позиция

**ENGINE:** движок честно заявляет `ready=false` при `ok=true`, каталог 95/95 реализован, selftest ограничен инвариантами процесса — это корректная самопозиция, но она не является ни PASS, ни soak, ни аудитом безопасности. **CONSOLE:** живой сервер отвечает (`/api/doctor`, `/api/scratch`, HTML с Инструкцией и Stop), срез с тега 0.2.32 содержит заявленные фичи, но live HTTP git clone в CI не проверен (только mocked argv), а cancel не убивает in-flight `run_suite` — это остаётся открытым риском, а не закрытым пунктом.

## 2. Сильные стороны

- **Честная семантика готовности:** `ready=false` при `ok=true` и явная приписка «invariants in this process — not PASS/soak/security audit» — правильный fail-closed сигнал, не маскирующий отсутствие soak.
- **Каталог полон по заявлению:** 95 entries / 95 implemented в `faultline audit` — согласованность каталога и реализации проверяема.
- **Selftest покрывает консоль статически:** `console_static` + `console_inspect_empty` в selftest — консоль не «висит в воздухе» вне проверок.
- **Тесты и линт зелёные на этом прогоне:** 241 passed, ruff F — All checks passed (F841 `mon=` в dashboard server исправлен в этом же прогоне).
- **Живой срез консоли подтверждён:** GET `/api/doctor` (ok, ready=false), `/api/scratch` ok, HTML содержит Инструкцию и Stop — не только юнит-моки.
- **Срез фич с тега 0.2.32 задокументирован** (Open path, chips, clone в `~/.faultline/console/clones`, purge, scratch map, RU/EN/ES/PT/DE chrome, world clocks, help, job cancel, engine-note для ES/PT/DE, inspect rglob cap, `load_last persist=false`, mocked git clone test).

## 3. Слабые места

| Hole | Sev | Honesty-critical? | Why |
|---|---|---|---|
| Нет live HTTP git clone в CI (только mocked argv) | High | Да | Заявленный «GitHub clone to ~/.faultline/console/clones» не доказан на реальной сети; mocked argv не ловит сетевые/прокси/TLS-регрессии. |
| Cancel не убивает in-flight `run_suite`; возможна запись на диск после отмены | High | Да | Пользователь видит «cancel», но работа продолжается и пишет — это расхождение между UI-обещанием и поведением, т.е. вопрос честности. |
| 48h soak не запускался | High | Да | Отсутствие soak — не «пройдено», а «не проверено»; нельзя выводить устойчивость. |
| `_KNOWN_ROOTS` захардкожен; расширение только через `FAULTLINE_PROJECT_ROOTS` | Med | Частично | Ограничение видимости проектов может тихо скрывать цели аудита — риск ложного «чисто». |
| Engine explain/monitor только ru\|en | Med | Да | Заявлен chrome RU/EN/ES/PT/DE, но engine-note для ES/PT/DE — не покрытие движка; смешение уровней легко читается как «ES/PT/DE поддержаны движком». |
| Monitor/portrait iframe с собственной тёмной темой | Low | Нет | Косметика/консистентность, не влияет на честность сигнала. |
| Рабочее дерево нерелизнуто относительно PyPI-тега 0.2.32 (docs) | Med | Да | Расхождение «что в дереве» vs «что в теге» — источник ложных заявлений о версии. |
| Mesh probe: N/A (не L1) | — | Нет | Корректно исключено из области; не выдаётся за проверенное. |

## 4. Критично ли для заявленной задачи (сейсмограф честности + локальная кафедра)?

**Нет — в текущем виде задача не выполнена как заявленная.** Сейсмограф честности требует, чтобы сигналы «cancel», «clone», «ready» соответствовали реальному поведению; сейчас cancel не останавливает `run_suite`, live clone не доказан, soak отсутствует. Локальная кафедра (pulpit) работает как интерфейс, но её честность ограничена перечисленными дырами. Это не блокер навсегда, но блокер на *заявленное* качество.

## 5. Список отказов (что я отказываюсь утверждать)

- Отказываюсь называть прогон **PASS**.
- Отказываюсь называть прогон **soak** (48h не запускался).
- Отказываюсь утверждать **покрытие движка ES/PT/DE** (engine explain/monitor — только ru|en; chrome ≠ движок).
- Отказываюсь утверждать, что **live git clone доказан** (в CI только mocked argv).
- Отказываюсь утверждать, что **cancel останавливает работу** (in-flight `run_suite` может продолжать писать на диск).
- Отказываюсь рекомендовать **процент устойчивости/resiliency** — метрика не обоснована.
- Отказываюсь выводить **security-аудит** из selftest/audit (они этого не заявляют).
- Отказываюсь считать **mesh probe** проверенным (N/A, не L1).

## 6. Итог

Состояние: **fail-closed, не PASS, не soak.** Движок и консоль демонстрируют корректную самопозицию (`ready=false`, явные оговорки), каталог согласован (95/95), тесты и линт зелёные на этом прогоне, живой срез консоли подтверждён. Открытые дыры — live clone, cancel vs `run_suite`, отсутствие soak, хардкод `_KNOWN_ROOTS`, узкий язык engine-note, расхождение дерева и тега — остаются **открытыми** и должны быть закрыты доказательствами, а не формулировками.

## Principal note on this pass

Refuse list (§5) is **accepted**. §4 mixes two jobs: (1) seismograph = catalog + `ready=false` + never PASS — that job **is** on disk; (2) pulpit UI honesty = Stop is cooperative, clone is mocked in tests. API already returns `Cancel requested. In-flight suite may still write disk.` — not a silent green. Do not promote §4 «задача не выполнена» to a product P0.
