# Faultline scratch — куда складывается мусор и отчёты

**Не PASS. Не soak. Не чистка всего ПК.**

Живая карта в пульте: вкладка **Мусор** (`faultline ui` → `http://127.0.0.1:8797/`).

## Что сносит кнопка «Очистить кэш пульта»

Только `~\.faultline\console\`:

| путь | что это |
|------|---------|
| `C:\Users\<you>\.faultline\console\clones\` | временные `git clone` по GitHub URL |
| `...\console\work\` | ячейки suite из пульта |
| `...\console\pack\` `monitor\` `portrait\` | печать прогона |
| `...\console\suite.json` `matrix.md` | последний отчёт пульта |

Не трогает `D:\DUP_Projects\`, Desktop, `~\.agent-roomba`.

## Что сносит кнопка «Снести TEMP leftover»

| путь | что это |
|------|---------|
| `%TEMP%\faultline-*` | CLI / runner без `--work` (`mkdtemp`) |
| `~\.faultline\disk-fill\` | лаба `faultline disk-fill` |

**Не** сносит `%TEMP%` целиком и **не** сносит `pytest-of-*`.

## Руками, если надо

| путь | зачем |
|------|--------|
| `%TEMP%\pytest-of-<user>\` | leftover pytest |
| `<репо>\.faultline\` | если CLI гоняли **из папки проекта** (`portrait`, `honesty.xml`) |
| `~\.agent-roomba\` | логи Roomba — другой продукт |

Extra project roots for chips: env `FAULTLINE_PROJECT_ROOTS` (`;`-separated). Default still `D:\DUP_Projects`.

## CLI

```powershell
faultline ui
# вкладка Мусор — размеры и кнопки

# отчёты в репо (если так запускали):
# .\.faultline\portrait  .\.faultline\pack  .\faultline-matrix.md
```
