# Changelog — DUP Faultline

## 0.1.0

- Initial mega: honesty fault catalog (8 injectors + baseline)
- Reference targets: `honest_seal` (fail-closed) / `silent_green` (liar)
- Suite runner → certification matrix + summary
- Pack seal/verify (`faultline.pack.v1`) with cell hash-chain
- CLI: `doctor` / `faults` / `targets` / `run` / `verify` / `matrix`
- MCP stdio: `dup-faultline-mcp` (5 tools)
- CI: ruff + pytest + suite smoke
- Honesty: `ready=false`; never PASS; exit 1 on SILENT_GREEN
- Soak / external audit: **not** claimed
