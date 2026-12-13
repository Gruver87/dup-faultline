# Glama listing — DUP Faultline

**Listing:** https://glama.ai/mcp/servers/Gruver87/dup-faultline  
**Claim file:** [`glama.json`](../glama.json) (maintainers only — no description fields)  
**MCP registry package:** [`server.json`](../server.json) (PyPI `dup-faultline` + `uvx` / `dup-faultline-mcp`)

Glama is a **directory + containerized release** surface. A Glama release is **not** a GitHub release and is **not** PASS / soak.

## In the repo (already on disk)

| File | Role |
|------|------|
| `glama.json` | Claim ownership: `$schema` + `maintainers: ["Gruver87"]` |
| `server.json` | Official MCP registry package metadata (PyPI + stdio) |
| this doc | Build-spec recipe for Admin → Dockerfile |

Do **not** invent extra keys in `glama.json` — Glama’s schema accepts only `maintainers` (plus `$schema`). Name, description, categories, env schema live in the Glama admin UI.

## Claim / sync

1. Sign in to Glama with GitHub (`Gruver87`).
2. Open `…/mcp/servers/Gruver87/dup-faultline/admin` (or `/score` → Claim).
3. If the mirror lags: **Sync Server**, leave pinned commit SHA empty.
4. Org repos need `glama.json` maintainers; personal-account repos can claim via GitHub auth alone — this repo keeps `glama.json` either way.

## Dockerfile admin (Python venv)

Glama clones into `/app` and wraps CMD with `mcp-proxy --`. Configure **Admin → Dockerfile**.

Glama’s Debian base often ships `python3` **without** `ensurepip` / `python3-venv` — a bare `python3 -m venv` fails. Install the venv package first.

**Build steps** (JSON array of shell commands):

```json
[
  "apt-get update && apt-get install -y --no-install-recommends python3-venv python3-pip",
  "python3 -m venv /opt/faultline",
  "/opt/faultline/bin/pip install --no-cache-dir ."
]
```

**CMD arguments** (Glama wraps with `mcp-proxy` — do **not** put `mcp-proxy` in this array):

```json
["/opt/faultline/bin/dup-faultline-mcp"]
```

Effective process: `mcp-proxy -- /opt/faultline/bin/dup-faultline-mcp` (stdio MCP).

Pinned commit SHA: leave **empty** after Sync (or pin a known good SHA).

**Environment variables schema** (no secrets required):

```json
{
  "type": "object",
  "properties": {},
  "required": []
}
```

**Placeholder parameters:** `{}`

## Release ritual

1. Sync Server → Deploy (build test must start stdio + answer `initialize` / `tools/list`).
2. Make Release → version = package version on disk (`0.2.31` today) → publish.
3. Security scan / quality grade are Glama’s — still **not** a DUP soak claim.

## Local MCP (same binary Glama runs)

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

## Honesty

- Glama A-grade ≠ audit ≠ 48h soak ≠ PASS.
- `ready` stays `false` in Faultline machine output.
- Do not paste secrets into Glama placeholder parameters — Faultline needs none.
