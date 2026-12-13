# Full auditor analysis — Faultline vs peers (from zero)

**Date:** 2026-12-13 · **Product under audit:** dup-faultline 0.2.5→0.2.30  
**Stance:** fail-closed · never PASS · ready=false · not soak

---

## 0. Method

For every layer: (1) what we have, (2) what top peers do better and *why it works*, (3) our improvement line so they stay behind without copying their face.

Peers in scope: **litmus-lite**, **Toxiproxy**, **ChaosMCP / mcpfault**, **Chaos Mesh / LitmusChaos**, **Belay / Attest / Brydge**.

---

## 1. Product thesis & identity

| | Us | Peer better | Why peer works | Our line (ahead) |
|---|----|-------------|----------------|------------------|
| Hero metric | Residual holes / ruptures | litmus: hypotheses held / passed | Binary CI gate humans trust | Keep anti-PASS; add **exit 3 = rupture** (CI-native) without ever saying passed |
| Face | Honesty Seismograph | litmus offline HTML | Attachable artifact | Phase ribbon + landing proof already unique — stamp **warnings ledger** like their report warnings |
| Vocabulary | FAIL_CLOSED / SILENT_GREEN | availability / error_rate % | Ops already speak SLOs | Never adopt %; deepen hole-delta compare |

**Micro-finding:** Saying “exit 0 = no silent-green” while peers use exit 3 for hypothesis fail causes CI confusion. Fix: structured exit codes.

---

## 2. Scenario & DX (ease)

| Detail | Us 0.2.5 | Peer | Why better | Our fix |
|--------|----------|------|------------|---------|
| Typo keys | Ignored silently | litmus warns; `-strict` errors | `dealy` injecting nothing is classic false green | Strict **unknown-key** lint + closest-name hint |
| JUnit on run | Only via portrait | `run -junit` first-class | Native CI test tab | `run --junit PATH` |
| Init | Good (MCP+GHA) | litmus init+hub | Templates discoverable | catalog already; expose in doctor |
| Validate | targets/faults | + safety + unused keys | Prevents no-op chaos | Expand validate |
| Exit codes | 0/1 only | 0/1/2/3 | Distinguishes usage vs fail vs cannot-run | Adopt **0/1/2/3** honesty mapping |

---

## 3. Core honesty engine

| Detail | Us | Peer | Why better | Our fix |
|--------|----|------|------------|---------|
| Effect gate | ✅ UNVERIFIABLE | ChaosMCP INCONCLUSIVE | Missing evidence ≠ pass | Keep; surface as **landing** on every cell |
| Dual judge | Unified in 0.2.3 | n/a | — | Monitor drift tests |
| Stale/schema | ✅ faults | mcpfault bench rates | Quantifies silent fail | Keep in matrix; no % badge |
| Env inject parallel | `--jobs` process pool | often serial | Isolation | Keep; document Windows spawn |

**Micro-finding:** `inject_effect_observed` exists but matrix.md / default JSON glance misses “did fault land?”. Add `landing: true/false/na` per cell.

---

## 4. Integrity & pack

| Detail | Us | Peer | Gap | Our fix |
|--------|----|------|-----|---------|
| Suite hash + chain + receipts | ✅ 0.2.3 | litmus report unsigned | We ahead on tamper | Keep |
| Author identity | Explicitly not | rarely signed | — | Refuse theatre |
| hash_hotpath vs pack receipt recompute | hashlib in verify | — | Micro inconsistency | Use hash_hotpath for receipt recompute |

---

## 5. Network / MCP

| Detail | Us | Peer | Why better | Our fix |
|--------|----|------|------------|---------|
| Toxics | timeout/latency/reset | Toxiproxy full set | Bandwidth/slicer | P1 later; fix **latency probe honesty note** |
| MCP shim | demo drop/delay/corrupt | ChaosMCP live proxy | Real agent path | P1 live wrapper; MCP tool parity now |
| Four facts | stub | ChaosMCP core | Ground truth | Surface in diagnose landing |

---

## 6. Catalog / discoverability

| Detail | Us | Peer | Our edge |
|--------|----|------|----------|
| Hub | honesty traps | litmus infra kinds | Already unique |
| Self-audit | selftest invariants | — | **`faultline audit`** maps catalog→evidence on disk |

---

## 7. Ranked improvement line (0.2.6 P0)

1. Exit code contract 0/1/2/3 (rupture=3)
2. Scenario strict unknown keys + suggestions
3. Suite `warnings[]` + cell `landing`
4. `run --junit`
5. `faultline audit` (catalog × implementation evidence)
6. MCP tools: catalog, diagnose, compare, audit
7. Pack receipt recompute via hash_hotpath
8. Docs: this AUDIT.md + exit codes in HONESTY.md

P1 progress in 0.2.7: bandwidth toxic, seed-stable receipts, honesty hypotheses, MCP `pipe_lines`, py.typed packaged.  
P1 closed in 0.2.8: **live `mcp-proxy`** (fail-closed default), `correlate`, slicer→limit_data, MCP `error`/`empty`/`duplicate`.  
P1/P2 closed in 0.2.9: Content-Length `--framed`, `packet_slice`/`slow_close`, `replay`, SARIF.  
P0/P1 closed in 0.2.11: duplicate-write gate, MCP rate_limit/reorder, HTTP status-inject, mcp-doctor, `ci github`.  
P0 closed in 0.2.12: fixture four-facts, MCP timeout, fault plan, mcp-wrap, loopback HTTP MCP.  
P0/P1 closed in 0.2.13: before_upstream/drop_request, truncate, assert-fixture, record-report, packet_loss.  
P0/P1 closed in 0.2.14: replace, jitter, tool_error, process_exit, max_tool_calls.  
P1 closed in 0.2.15: record redaction, http-mcp SSE framing, graceful SIGTERM→kill.  
P0/P1 closed in 0.2.16: in_doubt, fail_after, plan shrink, corrupt-checkpoint, YAML plan aliases.  
P0/P1 closed in 0.2.17: drop_field, notify_dup, episode burst, fuzz-seeds, PyPI OIDC workflow.  
P0 closed in 0.2.18: reverse-GET Streamable-HTTP to real loopback upstream + event faults.  
P0/P1 closed in 0.2.19: server_episode, registry_inconsistency, plan probability/priority, Last-Event-ID + session DELETE, shim schema_drift, capped disk-fill.  
P0/P1 closed in 0.2.20: wrong_id, burst_error, init_poison, stale_response, null_result, plan regex, capped memory-hog.  
P0/P1 closed in 0.2.21: not_json/missing_result/wrong_type, orphan_late, arg_drift, list_changed, plan max_duration_ms, capped cpu-hog.  
P0/P1 closed in 0.2.22: resources/prompts inconsistency, progress_inject, cancel_ignore, duplicate/huge/malformed content, context-friction.  
P0/P1 closed in 0.2.23: result_with_error, missing/invalid_jsonrpc, batch_refuse, ping_drop, elicitation/sampling inject, log_flood, second_initialize.  
P0 closed in 0.2.24: hang, response_after_cancellation, disconnect, session_loss (MCP Lab timing/transport Wave A).  
P1 closed in 0.2.25: invalid_progress, roots_inconsistency, experiment_record phases, task-holes/policy-lab, mcp_fault_kinds split.  
P1 closed in 0.2.26: Honesty Monitor (`faultline monitor`) offline scrubber — inject/phase/verdict replay, never PASS/%.  
P1 closed in 0.2.27: remediation cards (`remediate` + diagnose + Monitor panel) — hints only, never autofix/PASS.  
P0/P1 closed in 0.2.28: duplicate side-effect ledger, tools-pin drift, GitHub annotations (not PASS).  
P1/P2 closed in 0.2.30: known-holes baseline, wire-era ledger, Tasks admit holes, secret trail refuse, single_fault gate, persistence label — **honesty slice finished**.  
Still open (P2 optional / refused): multi-hop non-loopback upstream (refused by design); optional further mcp_shim handler split; live SSE monitor (opt-in later, not required for done).

---

## 8. Refuse (stay behind them on purpose)

- Resilience % / passed HTML chrome  
- Mandatory K8s control plane  
- Green CRD as truth  
- Claiming soak/PASS from selftest or audit  

---

## 9. Verdict of this audit (historical 0.2.6)

Faultline already leads on **honesty epistemology** (effect gate, seismograph, hole-delta).  
Peers still lead on **CI ergonomics minutiae** (exit 3, strict typos, run-level junit, warning ledger).  
0.2.6 closes those minutiae **without** adopting their passed-face — so they stay behind on the axis that matters for DUP.

---

## 10. Full re-audit @ 0.2.30 (triple: Qwen / DeepSeek / principal)

**On-disk:** catalog **95/95** covered · selftest **ok** · 56 MCP shim kinds · Monitor incident-rail · finish-slice (baseline/wire/tasks-admit/safe-io) shipped.

| Voice | Verdict |
|-------|---------|
| Qwen | No P0 honesty blockers; dogfood/LLM-bench only if thesis expands |
| DeepSeek | Accept as finished seismograph for internal use; reject as audit firm / % bench |
| Principal | **Finished for declared job.** Residual = adoption + doc micro, not new chaos kinds |

**Critical needed?** No further protocol P0. Soft P1: SECURITY wording (fixed) + dogfood recipe in START_HERE (added). Docs micro closed in Unreleased: README Quick start exit `1→3` for SILENT_GREEN, PyPI/Glama badges, full MCP tools list, `docs/GLAMA.md`. P2 optional: portrait parity, persistence schedules, live SSE monitor, shim split.

**Refuse still:** PASS/%, soak, remote URL, SaaS, K8s CRD-as-truth.

Detail packs: `docs/deliberation/qwen_full_audit_0.2.30.md`, `deepseek_full_audit_0.2.30.md`, `principal_full_audit_0.2.30.md`.
