# Start here — DUP Faultline

**Org:** DUP Labs · **Not financial advice · Not a security audit · Never PASS**

Scratch / leftover reports: [`docs/SCRATCH.md`](SCRATCH.md) (console tab **Мусор**).  
Console how-to: [`docs/CONSOLE.md`](CONSOLE.md) (tab **Инструкция** in `faultline ui`).

## What this is

Faultline injects **honesty faults** into targets and builds a **certification matrix**: `FAIL_CLOSED` / `SILENT_GREEN` / `UNTESTED` / `UNVERIFIABLE`.

Green CI ≠ soak. Matrix observed ≠ security audit. `ready` is always `false`.

## 5-minute path (shelf-ready)

```powershell
pip install -e ".[dev]"
faultline audit
faultline catalog
faultline portrait --lang ru
faultline run --junit .faultline/honesty.xml --portrait .faultline/portrait
# exit 3 = SILENT_GREEN rupture (CI fail); exit 0 ≠ PASS
```

| Command | Why it exists |
|---------|----------------|
| `audit` | Catalog × evidence — full self-auditor |
| `portrait` | **Our face** — seismograph HTML, not “passed” |
| `catalog` | Honesty-trap hub (unique — not Litmus infra) |
| `diagnose` | Rupture-first findings |
| `compare` | Hole-delta between two runs (no %) |
| `run --junit/--jobs/--seed` | CI + parallel + replay |
| hypotheses in scenario | Honesty gates (not error_rate %) |
| `mcp-proxy` / `mcp-proxy-demo` | Live MCP stdio proxy (fail-closed) |
| `correlate` | Claim↔truth → SILENT_GREEN if transcript lies |
| `network-toxic --mode limit_data|packet_slice` | Cap bytes / chunk+delay (loopback) |
| `replay` | Hermetic sealed pack + hypotheses |
| `sarif` / `run --sarif` | SILENT_GREEN → SARIF 2.1 findings |
| `dupwrite` | Blind retry double-write → rupture |
| `http-toxic` | Loopback HTTP status-inject |
| `mcp-doctor` | MCP config collisions / missing cmds |
| `ci github` | Write honesty workflow (exit 3) |
| `baseline` / `run --baseline-holes` | Known-holes gate (unexpected + stale) |
| `wire-ledger` | MCP wire eras — one wire ≠ the other |
| `tasks-admit` | Tasks idempotency / cancel≠stop holes |
| `run --safe-write` | Refuse suite write if secrets leak |
| `fixture-demo` | Lost-write ground truth (ChaosMCP spirit) |
| `plan validate` | Declarative tool×occurrence faults |
| `mcp-wrap` | One-line MCP config through proxy |
| `http-mcp` | Loopback HTTP JSON-RPC MCP proxy |
| `assert-fixture` | Ground-truth fixture assertions |
| `record-report` | mcp-proxy JSONL → anti-PASS HTML |
| `redact` | Strip secrets from JSONL records |
| `http-mcp --sse` | Streamable-HTTP SSE event faults |
| `http-mcp --reverse-get` | GET reverse SSE via real loopback upstream |
| `shrink` | Jepsen-style minimal fault-plan reproducer |
| `fuzz-seeds` | Unique honesty rupture classes (no %) |
| `corrupt-checkpoint` | Flip bytes in durable checkpoint |
| `disk-fill` | Capped loopback disk pressure (never PASS) |
| `memory-hog` | Capped process memory pressure (never PASS) |
| `cpu-hog` | Capped process CPU pressure (never PASS) |
| `context-friction` | tools/list size/schema hole ledger (never %) |
| `mcp-proxy-demo --fault resources_inconsistency` | Ghost resource list≠read |
| `mcp-proxy-demo --fault prompts_inconsistency` | Ghost prompt list≠get |
| `mcp-proxy-demo --fault progress_inject` | Progress notifications mid-call |
| `mcp-proxy-demo --fault cancel_ignore` | Cancel swallowed, result lands |
| `mcp-proxy-demo --fault not_json` | Non-JSON wire garbage |
| `mcp-proxy-demo --fault orphan_late` | Late orphan after hold |
| `mcp-proxy-demo --fault arg_drift` | Request arg rename |
| `mcp-proxy-demo --fault server_episode` | Correlated multi-tool burst |
| `mcp-proxy-demo --fault burst_error` | Temporal error burst |
| `mcp-proxy-demo --fault wrong_id` | Response id mismatch |
| `mcp-proxy-demo --fault init_poison` | Initialize handshake lie |
| `mcp-proxy-demo --fault registry_inconsistency` | Ghost tool list≠call |
| `network-toxic --mode packet_loss` | Every-N drop (Toxiproxy spirit) |
| `init` / `demo` | Scaffold / one-shot artifacts |

Exit `3` = ≥1 `SILENT_GREEN` (honesty rupture). Exit `0` = no silent-green **this run** — still not PASS.

## 0.2.2 contract

- Effect gate: `FAIL_CLOSED` only with inject effect evidence; else `UNVERIFIABLE`.
- Phases: `sot` → `inject` → `eot` → `settle`.
- Human report always lists what is **not** proved.

## Dogfood — wrap *your* MCP (not only fixtures)

Built-in `honest_seal` / `silent_green` prove the engine — they do **not** certify your product.

```powershell
# 1) Point Cursor/Claude config through the proxy (stdio)
faultline mcp-wrap --help
# 2) Or live proxy demo against a local upstream command
faultline mcp-proxy --help
# 3) After a recorded run:
faultline monitor --record .faultline/record.jsonl --out .faultline/monitor --lang ru
# 4) Optional CI regression on known lies:
faultline run --scenario .faultline/scenario.toml --baseline-holes examples/baseline.known_holes.json
```

Exit `3` = new/unexpected `SILENT_GREEN`. Exit `0` ≠ PASS.

## MCP

Prefer `uvx` (matches `server.json` / `faultline init`):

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

Or after `pip install dup-faultline`: `"command": "dup-faultline-mcp"`.

Tools (stdio): `faultline_doctor`, `faultline_list_faults`, `faultline_run_suite`, `faultline_verify_pack`, `faultline_matrix_md`, `faultline_network_toxic`, `faultline_explain`, `faultline_portrait`, `faultline_catalog`, `faultline_audit`, `faultline_mcp_proxy_demo`, `faultline_correlate`.

## Glama

Listing: https://glama.ai/mcp/servers/Gruver87/dup-faultline · claim file `glama.json` · full recipe [`GLAMA.md`](GLAMA.md).

Docker build steps (Admin → Dockerfile; Glama wraps CMD with `mcp-proxy --`).  
Install `python3-venv` first — bare venv fails on Glama’s Debian image (`ensurepip` missing):

```json
[
  "apt-get update && apt-get install -y --no-install-recommends python3-venv python3-pip",
  "python3 -m venv /opt/faultline",
  "/opt/faultline/bin/pip install --no-cache-dir ."
]
```

CMD arguments: `["/opt/faultline/bin/dup-faultline-mcp"]` (без `mcp-proxy` в массиве).  
Effective: `mcp-proxy -- /opt/faultline/bin/dup-faultline-mcp`. Glama grade ≠ PASS / soak.
