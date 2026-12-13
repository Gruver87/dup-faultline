# Security

- Primary MCP path is **stdio** (no remote bind).
- Optional **Streamable-HTTP** demos (`faultline http-mcp`) bind **loopback only** (`127.0.0.1`) for short-lived probes — never a public/cluster listener.
- **Loopback-only** network toxic (`127.0.0.1`) may open a short-lived local listener for probes — never a public/cluster chaos daemon.
- No secrets required. Do not put API keys in this repo. Prefer `faultline redact` / `run --safe-write` before committing trails.
- Fault injectors are cooperative / in-process or local subprocess — not a privilege escalation toolkit.
- `CommandTarget` runs `shell=False` with caller-supplied argv; treat argv as a trust boundary (same as any CI script).
- Pack verify checks suite digest + cell-chain tip + receipt fingerprints — integrity of observed bytes, **not** author identity.
- Faultline is **not** a substitute for a professional security audit.
- Report issues via GitHub Security Advisories on `Gruver87/dup-faultline`.
