# DeepSeek — documentation pass (Faultline 0.2.30 / Unreleased docs)

**Lens:** CI gate + Glama directory + MCP registry consistency.

## Cross-check matrix

| Surface | Exit 0 | Exit 1 | Exit 3 | MCP install | Glama |
|---------|--------|--------|--------|-------------|-------|
| `faultline.exits` | clean | cannot proceed | SILENT_GREEN | n/a | n/a |
| HONESTY.md | ✓ | ✓ | ✓ | n/a | n/a |
| README Exit codes table | ✓ | ✓ | ✓ | uvx | missing runbook |
| README Quick start (before) | ✓ | **WRONG (said SILENT_GREEN)** | missing | uvx | stub only |
| START_HERE | ✓ | — | ✓ | bare cmd drift | stub |
| init_project README_SNIPPET | ✓ | — | ✓ | uvx | — |
| server.json | n/a | n/a | n/a | uvx + dup-faultline-mcp | separate from glama.json |
| glama.json | n/a | n/a | n/a | n/a | maintainers only ✓ |

## Glama (how to do it shorter)

1. Keep `glama.json` = maintainers only (`Gruver87`).
2. Admin Dockerfile: venv install `.` → CMD `/opt/faultline/bin/dup-faultline-mcp` (Glama adds `mcp-proxy --`).
3. Deploy → Make Release = package version. Grade ≠ soak.
4. Do not put description/categories in `glama.json` — UI only.

## Verdict

Accept docs after: (1) Quick start exit fix, (2) tools list complete, (3) GLAMA.md + START_HERE/uvx align, (4) PyPI badge only (no fake Glama badge while listing 404). Reject any claim that Glama A or PyPI version = PASS.
