# Start here — DUP Faultline

**Org:** DUP Labs · **Not financial advice · Not a security audit · Never PASS**

## What this is

Faultline injects **honesty faults** (disk full, clock skew, corrupt bytes, …) into targets and builds a **certification matrix**: each cell is `FAIL_CLOSED` or `SILENT_GREEN` (or other non-PASS verdicts).

Green CI ≠ soak. Matrix observed ≠ security audit. `ready` is always `false`.

## 3 commands

```powershell
pip install -e ".[dev]"
faultline doctor
faultline run
faultline run --seal .\data\pack0 --matrix-md .\data\matrix.md
```

Exit code `1` if any `SILENT_GREEN` cell — that is an honesty failure, not a grade.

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

Or: `uvx --from dup-faultline dup-faultline-mcp`

## Glama Docker (venv)

Build steps:
```json
[
  "python3 -m venv /opt/faultline",
  "/opt/faultline/bin/pip install --no-cache-dir ."
]
```

CMD:
```json
["mcp-proxy", "--", "/opt/faultline/bin/dup-faultline-mcp"]
```
