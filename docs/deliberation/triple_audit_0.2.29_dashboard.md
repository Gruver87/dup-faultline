# 0.2.29 — Dashboard design deliberation (Monitor)

Research: modern offline/observability dashboards 2025–2026.
Sources: agent self-contained HTML, realtime-monitoring tokens, Ballast/Harness chaos timeline, fin1te incident rail, Logfire legibility, artofstyleframe 2026 KPI strip.

## Qwen

Современный ops-дашборд = **status tiles first**, потом timeline; зелёный только для health, не для «успеха отчёта». Offline HTML обязан быть одним файлом без CDN. Для Faultline: KPI-% и sparkline «resilience» — яд. Нужен rail инъекций (purple hatch) vs organic rupture, scrub уже есть — усилить визуальный язык.

Отвергнуть: React SPA, live topology map, SaaS cards с %.

## DeepSeek

Peers (Harness Timeline, Ghosttrace, Ballast Chaos Lab) продают **temporal story**: inject → degrade → recover. Logfire: legibility > art. Faultline face уже seismograph — не ломать на dashboard-theatre. Толково: **rail + edge-status stage + counts**, zinc tokens, `prefers-reduced-motion`. Portrait можно слегка синхронизировать токенами позже.

Отвергнуть: blast-radius graph rewrite, dark-purple AI glow, Inter-from-Google-Fonts.

## Principal (выбор)

**Ship: Incident-rail Seismograph на Honesty Monitor only.**

1. Верхняя полоса status tiles: SILENT_GREEN / FAIL_CLOSED / fog / injects (не %)
2. Event rail под scrubber: тики по kind/verdict, inject-band
3. Stage с цветным status-edge; zinc tokens; offline, no CDN
4. Keyboard/play без ломки API

Portrait: только лёгкая синхронизация токенов, без второго big-bang.

Soak / PASS: **not** claimed.
