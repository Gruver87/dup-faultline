# Start here — DUP Faultline

**Org:** DUP Labs · **Not financial advice · Not a security audit · Never PASS**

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

Or: `uvx --from dup-faultline dup-faultline-mcp` · or `faultline init` writes `.mcp.json`.

## Glama Docker (venv)

```json
[
  "python3 -m venv /opt/faultline",
  "/opt/faultline/bin/pip install --no-cache-dir ."
]
```

CMD: `["mcp-proxy", "--", "/opt/faultline/bin/dup-faultline-mcp"]`
