# Triple-auditor — 0.2.19 (Qwen / DeepSeek / principal)

Full post-0.2.18 scan vs ChaosMCP / mcp-chaos / agentchaos / litmus-lite / Toxiproxy.

## Internal weak spots

| Hole | Severity |
|------|----------|
| No server-scoped degradation episode (all tools for a window) | P0 |
| No registry_inconsistency (list ≠ call) | P0 |
| Plan lacks seed-stable probability / priority / glob | P1 |
| Reverse-GET ignores Last-Event-ID resume | P1 |
| No MCP session DELETE / session mint honesty | P1 |
| schema_drift only suite-fault, not MCP shim | P1 |
| No capped disk.fill honesty probe | P1 |

## Peer map

| Peer strength | DUP close (no %) |
|---------------|------------------|
| mcp-chaos correlated burst / server episode | `server_episode` |
| mcp-chaos registry_inconsistency | shim + proxy |
| ChaosMCP probability/priority | plan rules seed-stable |
| MCP Last-Event-ID | reverse-GET resume |
| Streamable HTTP DELETE session | http-mcp DELETE |
| litmus disk.fill | capped loopback fill |

## Refuse

- TCSR / blast-radius % dashboards
- Non-loopback disk.fill without explicit allow

## Implementation status (on disk)

| Item | Status |
|------|--------|
| `server_episode` | shipped (`mcp_shim` + proxy-demo) |
| `registry_inconsistency` | shipped (list poison + `__FAULTLINE_TO_CLIENT__` ghost) |
| plan probability/priority/fnmatch | shipped (`fault_plan.PlanArmer`) |
| Last-Event-ID + DELETE | shipped (`http_mcp`) |
| shim `schema_drift` | shipped |
| `disk-fill` | shipped (`faultline disk-fill`, 8 MiB hard cap) |

## Verdict

0.2.19 closes industrial MCP plane holes without PASS theatre.  
Soak / PASS: **not** claimed.
