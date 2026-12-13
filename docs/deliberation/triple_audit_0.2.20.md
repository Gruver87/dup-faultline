# Triple-auditor — 0.2.20 (Qwen / DeepSeek / principal)

Full post-0.2.19 scan vs mcp-chaos / ChaosMCP / mcpfault / chaos-mcp / litmus-lite / agentchaos.

## Internal weak spots

| Hole | Severity |
|------|----------|
| No JSON-RPC `wrong_id` (response id ≠ request) | P0 |
| No temporal `burst_error` (mcp-chaos correlated bursts ≠ server_episode) | P0 |
| `initialize` handshake never faulted (protocol/capabilities lie) | P0 |
| No `stale_response` replay of prior ok under inject | P1 |
| Plan tool match is fnmatch-only — no regex selectors | P1 |
| No capped memory-pressure honesty probe (litmus memory.hog spirit) | P1 |
| `null_result` / empty-shaped success not a first-class shim kind | P1 |

## Peer map

| Peer strength | DUP close (no %) |
|---------------|------------------|
| mcp-chaos `burst_error` / iid vs correlated | `burst_error` seed-stable window |
| mcpfault `wrong_id` / stale cache | shim `wrong_id` + `stale_response` |
| chaos-mcp init / capabilities lies | shim `init_poison` on `initialize` |
| ChaosMCP regex selectors | plan `re:` tool patterns |
| litmus-lite `memory.hog` | capped `memory-hog` + receipt |

## Refuse

- TCSR / ETA / blast_radius % dashboards
- Unbounded memory hog / non-loopback process kill without allow

## Implementation status (on disk)

| Item | Status |
|------|--------|
| `wrong_id` | shipped |
| `burst_error` | shipped |
| `init_poison` | shipped |
| `stale_response` | shipped |
| `null_result` | shipped |
| plan `re:`/`regex:` | shipped |
| `memory-hog` | shipped (64 MiB hard cap) |

## Verdict

0.2.20 closes protocol-correlation + handshake + pressure holes without PASS theatre.  
Soak / PASS: **not** claimed.
