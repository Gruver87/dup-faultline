# Qwen — documentation pass (Faultline 0.2.30 / Unreleased docs)

**Lens:** external reader + CI consumer. Never invent PASS/soak.

## Findings (ordered)

| # | Severity | Issue | Fix |
|---|----------|-------|-----|
| 1 | **P0 docs** | README Quick start: Exit `1` = SILENT_GREEN while Exit codes table + `faultline.exits` + HONESTY.md say Exit `3` | Change Quick start to `3`; list 0/1/2/3 |
| 2 | P1 | README MCP tools omit `portrait` / `catalog` / `audit` / `mcp_proxy_demo` / `correlate` | Sync list to `mcp_server.TOOLS` |
| 3 | P1 | START_HERE MCP snippet used bare `dup-faultline-mcp`; README/`server.json`/`init` prefer `uvx --from` | Align START_HERE to `uvx` primary |
| 4 | P1 | Glama recipe only a stub in START_HERE; no dedicated runbook | Add `docs/GLAMA.md` (claim + venv build + honesty) |
| 5 | P2 | No PyPI badge while package is published | Add shields.io PyPI badge |
| 6 | P2 | Glama listing URL 404 until claim/sync | Document recipe; **do not** ship a broken Glama badge |
| 7 | OK | HONESTY.md / exits.py / init README_SNIPPET already correct on exit 3 | Leave |
| 8 | OK | SECURITY.md loopback Streamable-HTTP honesty already fixed | Leave |

## Verdict

One real honesty break in the face page (exit 1 vs 3). Rest is alignment drift, not product epistemology failure. After fix: docs match code contract.
