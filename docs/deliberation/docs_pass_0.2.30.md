# Principal synthesis — docs pass @ 0.2.30 (Unreleased)

Inputs: Qwen + DeepSeek docs notes; on-disk `exits.py` / HONESTY / README / START_HERE / glama.json / server.json; live fetch of Glama listing → **404** (not claimed/synced yet).

## What was wrong

1. **Honesty face bug:** README Quick start said Exit `1` for SILENT_GREEN. Code + Exit codes table + HONESTY use Exit `3`. That is a silent-green-of-docs — CI readers would mis-wire gates.
2. **MCP surface drift:** README tools list incomplete vs `mcp_server.TOOLS`.
3. **Install drift:** START_HERE bare command vs README/`server.json`/`init` `uvx`.
4. **Glama:** recipe buried; no durable runbook; badge would be dishonest while listing 404.

## What we shipped (docs only)

| Change | Why |
|--------|-----|
| README Quick start 0/1/2/3 | Match `EXIT_*` |
| PyPI badge | Published package signal |
| Full MCP tools + uvx note | Match code + registry |
| `docs/GLAMA.md` + START_HERE Glama section | Claim + venv CMD; no fake badge |
| CHANGELOG Unreleased + AUDIT §10 + PORTRAIT exit pointer | Traceability |
| Qwen/DeepSeek notes | Evidence of dual pass |

## Still operator-owned (not inventable in repo)

- Claim/sync Glama listing → then optional Glama badge.
- Make Release on Glama after Deploy green.
- `git` ship when operator says «залей».

## Final

**Docs honesty restored.** Product code exit contract was already correct; the face page lied. Glama is documented the short way (maintainers file + venv CMD + mcp-proxy wrap). No PASS/soak claimed.
