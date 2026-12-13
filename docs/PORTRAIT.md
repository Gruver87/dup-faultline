# Honesty Seismograph — the Faultline face

Peers (litmus-lite, chaos dashboards) sell **passed** and green charts.  
Faultline sells the **portrait of residual honesty holes**.

## Artifacts

| File | Role |
|------|------|
| `portrait.html` | Offline HTML face (no CDN, no telemetry) |
| `signature.json` | Machine signature of ruptures / holes — **not** a % score |
| `seismograph.txt` | Glanceable ASCII |
| `honesty.junit.xml` | CI: `failure` = `SILENT_GREEN` only |

## Legend

| Glyph | Verdict | Metaphor |
|-------|---------|----------|
| ▓ | `FAIL_CLOSED` | bedrock |
| █ | `SILENT_GREEN` | rupture |
| ░ | `UNVERIFIABLE` | fog |
| · | `UNTESTED` | void |

## Commands

```powershell
faultline portrait --lang ru
faultline run --portrait .faultline/portrait
faultline demo --lang ru   # includes portrait/
```

`ready` is always `false`. A quiet seismograph is **not** PASS.

Exit contract (same as CLI / [`HONESTY.md`](HONESTY.md)): `0` = no SILENT_GREEN this run; `3` = rupture. Never treat portrait HTML as PASS.
