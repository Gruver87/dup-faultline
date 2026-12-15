<p align="center">
  <a href="https://github.com/Gruver87/dup-faultline">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-faultline.png" alt="dup-faultline — Fault injection for MCP honesty" width="880" />
  </a>
</p>

# DUP Faultline

[![ci](https://github.com/Gruver87/dup-faultline/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-faultline/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dup-faultline.svg)](https://pypi.org/project/dup-faultline/)
[![Glama](https://glama.ai/mcp/servers/Gruver87/dup-faultline/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-faultline)
[![Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-gruver87-dup-faultline?utm_source=badge)

**Инструмент инъекции сбоев (timeout, corrupt bytes, disk full, schema drift и др.) для проверки отказоустойчивости MCP-серверов и CLI: матрица `FAIL_CLOSED` vs `SILENT_GREEN`.**

## Что делает

- Крутит сценарии сбоев против целевого CLI/MCP.
- Фиксирует, отказался ли продукт под нагрузкой (`FAIL_CLOSED`) или продолжил «зелёный» ответ (`SILENT_GREEN`).
- Пишет portrait / monitor HTML для разбора прогона.
- Отдаёт тот же движок через MCP и localhost console.

## Установка

```bash
pip install dup-faultline
# contributors:
pip install -e ".[dev]"
```

## Быстрый старт

```powershell
faultline ui
# → http://127.0.0.1:8797/

faultline catalog
faultline run --jobs 4 --seed ci-1 --portrait .faultline/portrait
faultline demo --lang ru
```

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

Коды выхода: `0` — нет `SILENT_GREEN` в этом прогоне · `3` — есть `SILENT_GREEN` (удобно для CI).

## Faults

`baseline`, `clock_skew`, `disk_full`, `corrupt_bytes`, `truncated_write`, `timeout`, `mid_op_kill`, `empty_evidence`, `banned_vocab`, `canary_token`, `stale_claim`, `schema_drift`

Сеть / MCP: `faultline network-toxic`, `faultline mcp-shim-demo`, `faultline mcp-proxy-demo`.

## MCP

```json
{
  "mcpServers": {
    "dup-faultline": {
      "command": "dup-faultline-mcp"
    }
  }
}
```

Или `uvx --from dup-faultline dup-faultline-mcp`. Инструменты: doctor, list_faults, run_suite, verify_pack, matrix_md, network_toxic, explain, portrait, catalog, audit, mcp_proxy_demo, correlate.

## Документация

| Doc | Topic |
|-----|--------|
| [`docs/CONSOLE.md`](docs/CONSOLE.md) | UI |
| [`docs/GLAMA.md`](docs/GLAMA.md) | MCP listing |
| [`examples/github-action-consumer.yml`](examples/github-action-consumer.yml) | Consumer CI |

## License

MIT — [`LICENSE`](LICENSE).

Author: **Uladzimir Dabranski (D.U.P.)** · Org: **DUP Labs** · **v0.2.34**
