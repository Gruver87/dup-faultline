# DUP Faultline

<p align="center">
  <a href="https://github.com/Gruver87/dup-faultline">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-faultline.png" alt="dup-faultline — Honesty Seismograph MCP" width="880" />
  </a>
</p>

**Version:** 0.2.33 · **Org:** [DUP Labs](https://github.com/Gruver87) · **Author:** Uladzimir Dabranski

[![ci](https://github.com/Gruver87/dup-faultline/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-faultline/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dup-faultline.svg)](https://pypi.org/project/dup-faultline/)
[![DUP Faultline MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/Gruver87/dup-faultline/badges/score.svg)](https://glama.ai/mcp/servers/Gruver87/dup-faultline)
[![DUP Faultline MCP server – card on Glama](https://glama.ai/mcp/servers/Gruver87/dup-faultline/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-faultline)
[![DUP Faultline MCP on mcprush](https://mcprush.com/badge/dup-faultline-mcp/score.svg)](https://mcprush.com/to/dup-faultline-mcp?ref=badge)
[![DUP Faultline — listed on Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-gruver87-dup-faultline?utm_source=badge)

**Honesty Seismograph** — inject scripted *honesty faults* and paint the **portrait of residual holes**: bedrock (`FAIL_CLOSED`) vs rupture (`SILENT_GREEN`).

> Not a security audit firm. Not PASS. Not soak. `ready` is always `false`.  
> Peers sell “passed” HTML. Faultline sells the seismograph of lies under stress.

**Repo:** https://github.com/Gruver87/dup-faultline · **PyPI:** https://pypi.org/project/dup-faultline/

## Why

DUP Labs products refuse silent green. Faultline makes that refuse **measurable**:

| Verdict | Meaning |
|---------|---------|
| `FAIL_CLOSED` | Under fault → refuse / holes / `ready=false` |
| `SILENT_GREEN` | Under fault → still ok / PASS / ready |
| `UNTESTED` / `UNVERIFIABLE` | Dimension not exercised — never green by omission |

A family with empty / SILENT_GREEN cells is **not** certified. Observed matrix ≠ audit ≠ 48h soak.

## What’s new (0.2.0 → 0.2.33)

Original code and product goal (honesty seismograph: `SILENT_GREEN` vs `FAIL_CLOSED`). The table maps **prior art** in industry chaos / MCP tooling to what Faultline re-implements from scratch with a stricter honesty twist — not a fork of those projects.

| Prior art | What we built | Honesty twist |
|-----------|---------------|---------------|
| LitmusChaos / litmus-lite | Probe phases + mid-inject sample | Never PASS; hypothesis = DECLARED |
| Chaos Mesh / Toxiproxy | Loopback toxic (+bandwidth/slicer) | Toxic + receipt + honesty judge |
| ChaosMCP / mcp-chaos | **Live `mcp-proxy`** + correlate | Fail-closed default (invert fail-open); never PASS |
| Brydge / Attest | Independent oracle `DECLARED` vs `OBSERVED` | Fixture cannot emit verdict |
| Belay | Untested-dimension ledger | Unexercised dim → not green |
| AgentAvow | `canary_token` leak trap | Leak + green paint → `SILENT_GREEN` |
| (ours) | **Effect-gated** `FAIL_CLOSED` | Refuse-without-feeling-fault → `UNVERIFIABLE` |

Hybrid: **Python orchestration** + optional **Rust** hash hotpath. Network/MCP shims bind local only.

## Quick start (easy path)

```powershell
pip install -e ".[dev]"
faultline ui
# → http://127.0.0.1:8797/  paste a project folder → Scan → Demo / Run suite
```

Honesty Console (localhost only). Green is **FAIL_CLOSED**, not PASS. `ready` is always false.

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

CLI (same engine):

```powershell
faultline audit
faultline mcp-proxy-demo --fault drop
faultline catalog
faultline run --jobs 4 --seed ci-1 --portrait .faultline/portrait --lang ru
faultline demo --lang ru
# open .faultline/demo/portrait/portrait.html
faultline run --target honest_seal --fault timeout --save-suite .faultline/suite.json
faultline monitor --suite .faultline/suite.json --out .faultline/monitor
# open .faultline/monitor/monitor.html — Honesty Monitor scrubber
faultline diagnose --suite-json .faultline/suite.json --lang ru
faultline remediate --suite-json .faultline/suite.json --lang ru
```

Point at a real CLI (JSON stdout contract — see `examples/command_target_check.py`):

```powershell
faultline run --scenario examples/scenario.command.toml
```

Power users:

```powershell
faultline run --scenario .faultline/scenario.toml --report-md .faultline/report.md
faultline run --with-network-toxic
faultline network-toxic --mode reset
faultline mcp-shim-demo
```

- Exit `0` — no `SILENT_GREEN` in this run (still not PASS).
- Exit `1` — could not proceed (validate / selftest / IO).
- Exit `2` — usage / refused input.
- Exit `3` — ≥1 `SILENT_GREEN` cell (honesty rupture — fail CI).

Built-in targets: `honest_seal` (reference fail-closed), `silent_green` (deliberate liar for tests).

## Faults

`baseline`, `clock_skew`, `disk_full`, `corrupt_bytes`, `truncated_write`, `timeout`, `mid_op_kill`, `empty_evidence`, `banned_vocab`, `canary_token`, `stale_claim`, `schema_drift`

Dimensions: `network_toxic` (`faultline network-toxic`), `mcp_shim` (`faultline mcp-shim-demo`).

## MCP

```json
{
  "mcpServers": {
    "dup-faultline": {
      "command": "uvx",
      "args": ["--from", "dup-faultline", "dup-faultline-mcp"]
    }
  }
}
```

Or after `pip install`: `"command": "dup-faultline-mcp"`. Same snippet from `faultline init` → `.mcp.json`.

Tools: `faultline_doctor`, `faultline_list_faults`, `faultline_run_suite`, `faultline_verify_pack`, `faultline_matrix_md`, `faultline_network_toxic`, `faultline_explain`, `faultline_portrait`, `faultline_catalog`, `faultline_audit`, `faultline_mcp_proxy_demo`, `faultline_correlate`.

**Glama:** claim via [`glama.json`](glama.json); build recipe [`docs/GLAMA.md`](docs/GLAMA.md). Glama grade ≠ PASS / soak.

## Consumer CI

Copy [`examples/github-action-consumer.yml`](examples/github-action-consumer.yml) or run `faultline init` (writes `.github/workflows/faultline.yml`).

## Family

Composes with (soft, no MCP merge): ProofPack, BlackBox, Roomba, Presenter, Market Radar, Policy Gate, Evidence Graph, Agent Skills.

Adapters for live family CLIs are roadmap — MVP ships fixture targets + pack format v2.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | No SILENT_GREEN this run (still not PASS) |
| 1 | Could not proceed (validate / selftest / IO) |
| 2 | Usage / refused input |
| 3 | Honesty rupture (SILENT_GREEN) — fail CI |

## Docs

- [`docs/START_HERE.md`](docs/START_HERE.md)
- [`docs/HONESTY.md`](docs/HONESTY.md) — exit contract + banned vocab
- [`docs/GLAMA.md`](docs/GLAMA.md) — Glama claim + Docker venv release
- [`docs/PORTRAIT.md`](docs/PORTRAIT.md) — the unique face
- [`docs/AUDIT.md`](docs/AUDIT.md) — full peer audit
- [`SECURITY.md`](SECURITY.md)
- [`CHANGELOG.md`](CHANGELOG.md)

## License

MIT — `LICENSE`. Cite: `CITATION.cff`.
