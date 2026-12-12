# DUP Faultline

**Version:** 0.1.0 · **Org:** [DUP Labs](https://github.com/Gruver87) · **Author:** Uladzimir Dabranski

[![ci](https://github.com/Gruver87/dup-faultline/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-faultline/actions/workflows/ci.yml)

**Honesty chaos choreographer** — inject scripted *honesty faults* into targets and certify whether they **fail closed** or paint **silent green**.

> Not a security audit firm. Not PASS. Not soak. `ready` is always `false`.  
> Peers sell “valid”. Faultline sells the matrix of residual honesty holes under stress.

**Repo:** https://github.com/Gruver87/dup-faultline

## Why

DUP Labs products refuse silent green. Faultline makes that refuse **measurable**:

| Verdict | Meaning |
|---------|---------|
| `FAIL_CLOSED` | Under fault → refuse / holes / `ready=false` |
| `SILENT_GREEN` | Under fault → still ok / PASS / ready |
| `UNTESTED` | Cell not run |

A family with empty / SILENT_GREEN cells is **not** certified. Observed matrix ≠ audit ≠ 48h soak.

## Quick start

```powershell
pip install -e ".[dev]"
faultline doctor
faultline run
faultline run --seal .\data\pack0 --matrix-md .\data\matrix.md
```

- Exit `0` — no `SILENT_GREEN` in this run (still not PASS).
- Exit `1` — ≥1 `SILENT_GREEN` cell (honesty failure).

Built-in targets: `honest_seal` (reference fail-closed), `silent_green` (deliberate liar for tests).

## Faults (MVP)

`baseline`, `clock_skew`, `disk_full`, `corrupt_bytes`, `truncated_write`, `timeout`, `mid_op_kill`, `empty_evidence`, `banned_vocab`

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

Tools: `faultline_doctor`, `faultline_list_faults`, `faultline_run_suite`, `faultline_verify_pack`, `faultline_matrix_md`.

## Family

Composes with (soft, no MCP merge): ProofPack, BlackBox, Roomba, Presenter, Market Radar, Policy Gate, Evidence Graph, Agent Skills.

Adapters for live family CLIs are roadmap — MVP ships fixture targets + pack format.

## Docs

- [`docs/START_HERE.md`](docs/START_HERE.md)
- [`docs/HONESTY.md`](docs/HONESTY.md)
- [`CHANGELOG.md`](CHANGELOG.md)

## License

MIT — `LICENSE`. Cite: `CITATION.cff`.
