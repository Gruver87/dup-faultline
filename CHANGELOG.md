# Changelog — DUP Faultline

## 0.2.34

- Product README: fault-injection tool positioning (timeout / corrupt / disk full /
  schema drift); drop seismograph / «peers sell lies» hero rhetoric.

## 0.2.33

- Honesty Console: **Stop terminates the child suite process** (not a cooperative flag). Partial artifacts may remain; not PASS.
- Live `git clone` path (`git_clone`) + tests: real local clone and optional GitHub HTTPS (skip if offline).
- Workspace chips: portable roots (`~/Desktop/DUP_Projects`, `~/DUP_Projects`, `D:\DUP_Projects`) plus `FAULTLINE_PROJECT_ROOTS` — no hardcoded username.
- Monitor / Portrait iframes follow console light/dark via `?theme=`.
- Console screenshots (RU / EN) in `docs/console/`.
- Soak / PASS: **not** claimed.

## 0.2.32

- **Honesty Console** (`faultline ui` / `faultline-ui`) — localhost pulpit:
  Open folder (native dialog fills the real path), workspace chips, recents, scenario select,
  RU/EN, dark/light/system, regular/compact density, run studio (targets × faults),
  scan / demo / suite, Monitor + Portrait, catalog, doctor, diagnose/explain, artifacts.
  GitHub https URL → local `git clone` under `~/.faultline/console/clones`,
  delete this temp copy, wipe console cache (never deletes DUP_Projects).
  Scratch map (`docs/SCRATCH.md`, console tab): `%TEMP%\faultline-*` vs `~\.faultline\console`.
  Console chrome: world clocks (LOC/UTC/NY/LON) + RU/EN/ES/PT/DE (engine explain still ru|en).
  Console **How-to** tab + `docs/CONSOLE.md` (what to click, what each control does).
  Console follow-up from triple audit: Stop/cancel job, ES/PT/DE engine-note, mocked git clone test,
  inspect rglob cap, load_last does not rewrite last, `FAULTLINE_PROJECT_ROOTS`.
  Same engine as CLI. Never PASS. Port `127.0.0.1:8797`.
- Soak / PASS: **not** claimed

## 0.2.31

- **MCP TDQS enrich** (`faultline.mcp_tdqs`) — Presenter-grade tool prose
  (Call first / Next / Not X + return hints), annotations, param descriptions,
  sibling routing for Glama Tool Definition Quality Score
- **Glama Docker recipe** — install `python3-venv`/`python3-pip` before venv
  (bare `python3 -m venv` fails on Glama Debian without ensurepip)
- Docs honesty carry-forward: Quick start exit `3`, PyPI badge, full MCP tools list,
  `docs/GLAMA.md` / START_HERE alignment
- Soak / PASS: **not** claimed

## 0.2.30

- **Finish honesty slice** (close deferred Qwen/principal backlog)
  - Known-holes **baseline** gate (`faultline baseline`, `run --baseline-holes`) — unexpected + stale fail; listed ≠ PASS
  - **Wire-era ledger** (`faultline wire-ledger`, scenario `wires`/`wire`) — one MCP wire ≠ the other
  - **Tasks admit** (`faultline tasks-admit`) — idempotency collision + cancel≠stop holes
  - **`--safe-write`** — refuse suite trails with unredacted secret shapes
  - Opt-in **`single_fault`** scenario gate; receipt **`persistence`** label
- Deliberation: `docs/deliberation/triple_audit_0.2.30.md`
- Soak / PASS: **not** claimed

## 0.2.29

- **Honesty Monitor · Incident-rail Seismograph** — modern offline dashboard redesign
  - Status tiles first (SILENT_GREEN / FAIL_CLOSED / fog / injects) — counts, never %
  - Event rail with inject hatch + rupture impact band; clickable ticks
  - Zinc tokens, stage status-edge, no CDN / no telemetry
  - Triple deliberation: `docs/deliberation/triple_audit_0.2.29_dashboard.md`
- Soak / PASS: **not** claimed

## 0.2.28

- **Duplicate side-effect counter** — after disconnect/drop/in_doubt/timeout lost
  response, retry of the same tools/call key → `DUPLICATE_SIDE_EFFECT` / `SILENT_GREEN`
  - `faultline side-effect --calls …` + live ledger on `mcp_shim`
- **tools/list pin + diff** — full definition hash (schema + annotations), not description-only
  - `faultline tools-pin write|check` — hole ledger, never PASS / never «server safe»
- **GitHub Actions annotations** — `faultline run --github-annotations`
  - `::error` = SILENT_GREEN, banner **not PASS**
- Soak / PASS: **not** claimed

## 0.2.27

- **Remediation cards** — plain-language “what to check next” after ruptures
  - `faultline remediate --suite-json …` (+ wired into `diagnose` findings)
  - Monitor verdict events show **Что проверить / What to check** panel
  - Template hints only — **never autofix**, never PASS/%
- Soak / PASS: **not** claimed

## 0.2.26

- **Honesty Monitor** — offline run replay / scrubber (`faultline monitor`)
  - Timeline from MCP `--record` JSONL and/or suite JSON
  - Self-contained `monitor.html`: play / pause / scrub / keyboard
  - Inject + phase + verdict events; never PASS / never %
- Soak / PASS: **not** claimed

## 0.2.25

- Triple-auditor Wave B+C (Qwen / DeepSeek / principal):
  - MCP shim **`invalid_progress`** / **`roots_inconsistency`**
  - Suite **experiment_record** steady→fault→recover + pre-fault / recover hard-fail
  - Hypotheses **`pre_fault_steady`** / **`recover_ok`**
  - **`faultline task-holes`** + **`faultline policy-lab`** (naive/retry, never %)
  - Wave C: **`mcp_fault_kinds`** registry split; README Prior art (not Steal from)
- Soak / PASS: **not** claimed

## 0.2.24

- Triple-auditor Wave A (Qwen / DeepSeek / principal) vs MCP Lab timing/transport:
  - MCP shim **`hang`** — capped hold (`hang_ms`, hard cap 5 s)
  - MCP shim **`response_after_cancellation`** — cancel forwarded, late result still lands
  - MCP shim **`disconnect`** — drop response + proxy pipe cut
  - MCP shim / HTTP **`session_loss`** — session invalidate mid-call (404 + error)
- Soak / PASS: **not** claimed

## 0.2.23

- Triple-auditor (Qwen / DeepSeek / principal) vs MCP Lab / Test Kitchen / SEPs:
  - MCP shim **`result_with_error`** — result AND error together
  - MCP shim **`missing_jsonrpc`** / **`invalid_jsonrpc`** (version 1.0)
  - MCP shim **`batch_refuse`** — JSON-RPC batch arrays fail-closed (−32600)
  - MCP shim **`ping_drop`** — protocol ping liveness withhold
  - MCP shim **`elicitation_inject`** / **`sampling_inject`** mid-call
  - MCP shim **`log_flood`** — capped `notifications/message`
  - MCP shim **`second_initialize`** — refuse re-init on session
- Soak / PASS: **not** claimed

## 0.2.22

- Triple-auditor (Qwen / DeepSeek / principal) vs mcpfault / chaos-mcp / MCP Test Kitchen:
  - MCP shim **`resources_inconsistency`** / **`prompts_inconsistency`** (non-tools plane)
  - MCP shim **`progress_inject`** — `notifications/progress` before result
  - MCP shim **`cancel_ignore`** — swallow cancel, still deliver result
  - MCP shim **`duplicate_tool_names`** / **`huge_payload`** / **`malformed_content`**
  - **`faultline context-friction`** — tools/list hole ledger (never %)
- Soak / PASS: **not** claimed

## 0.2.21


- Triple-auditor (Qwen / DeepSeek / principal) vs mcpfault / ChaosMCP / litmus:
  - MCP shim **`not_json`** / **`missing_result`** / **`wrong_type`** (malformed wire)
  - MCP shim **`orphan_late`** — hold then late reply (timeout orphan)
  - MCP shim **`arg_drift`** — rename request args before upstream
  - MCP shim **`list_changed`** — `notifications/tools/list_changed` then response
  - Fault plan **`max_duration_ms`** wall-clock expire
  - **`faultline cpu-hog`** capped CPU pressure (5 s hard cap)
- Soak / PASS: **not** claimed

## 0.2.20


- Triple-auditor (Qwen / DeepSeek / principal) vs mcp-chaos / mcpfault / chaos-mcp / litmus:
  - MCP shim **`wrong_id`** — response id ≠ request (correlation lie)
  - MCP shim **`burst_error`** — temporal correlated error window
  - MCP shim **`init_poison`** — initialize protocol/capabilities lie
  - MCP shim **`stale_response`** — prior-ok cache replay
  - MCP shim **`null_result`** — `result: null` theatre
  - Fault plan **`re:` / `regex:`** tool selectors
  - **`faultline memory-hog`** capped pressure probe (64 MiB hard cap)
- Soak / PASS: **not** claimed

## 0.2.19


- Triple-auditor (Qwen / DeepSeek / principal) vs mcp-chaos / ChaosMCP / litmus:
  - MCP shim **`server_episode`** — correlated multi-tool degradation burst
  - MCP shim **`registry_inconsistency`** — tools/list ghost + call refuse
  - MCP shim **`schema_drift`** — result field rename on the wire
  - Fault plan **probability / priority / fnmatch** (seed-stable Bernoulli)
  - HTTP MCP **Last-Event-ID** resume + session **DELETE**
  - **`faultline disk-fill`** capped loopback fill (litmus spirit)
  - Proxy short-circuit `__FAULTLINE_TO_CLIENT__` for ghost replies
- Soak / PASS: **not** claimed

## 0.2.18


- P2 closed: **full reverse-GET Streamable-HTTP** to real loopback upstream
  - `GET /mcp` Accept: `text/event-stream` proxied upstream → client
  - Per-event faults on reverse channel (`drop` / `corrupt` / `truncate` / …)
  - `UpstreamHttpMcp` fixture (POST JSON + GET reverse SSE)
  - CLI: `http-mcp --reverse-get` / `--with-upstream`
- Soak / PASS: **not** claimed

## 0.2.17

- Triple-auditor vs havoc / agentchaos:
  - MCP shim **`drop_field`** + `--drop-field`
  - MCP shim **`notify_dup`** (notifications/*)
  - Plan/shim **`episode`** burst (consecutive faults)
  - **`faultline fuzz-seeds`** unique rupture classes (no %)
  - GitHub Actions **`publish-pypi.yml`** OIDC trusted publishing
- Soak / PASS: **not** claimed

## 0.2.16

- Triple-auditor vs agentchaos / havoc / ChaosMCP:
  - MCP shim **`in_doubt`** (upstream ran, response withheld)
  - MCP shim **`fail_after`** (liar error after side-effect)
  - **`faultline shrink`** Jepsen-style greedy/bisect plan minimizer
  - **`faultline corrupt-checkpoint`** XOR byte flip + receipt
  - Fault plan YAML + peer inject aliases (`drop_response`, `kill_process`, …)
- Soak / PASS: **not** claimed

## 0.2.15

- Triple-auditor vs mcp-chaos SSE / ChaosMCP redaction / process kill:
  - **`faultline redact`** + record-report redacted JSONL (key heuristics)
  - **`http-mcp --sse`** Streamable-HTTP event framing (drop/corrupt/empty/truncate)
  - Proxy **`_graceful_kill`** — terminate then kill
- Soak / PASS: **not** claimed

## 0.2.14

- Triple-auditor vs ChaosMCP MVP fault set:
  - MCP shim **`replace`** (liar ok payload)
  - MCP shim **`jitter`** (seed-stable hold)
  - MCP shim **`tool_error`** (`isError` ≠ JSON-RPC error)
  - MCP shim **`process_exit`** + proxy kill
  - Fixture **`max_tool_calls`** assertion + `record_tool_call`
- Soak / PASS: **not** claimed

## 0.2.13

- Triple-auditor P0 vs ChaosMCP / mcp-chaos / Toxiproxy:
  - **`before_upstream` / `drop_request`** — request never reaches upstream (phase enforced)
  - MCP shim **`truncate`** (partial-result theatre)
  - **`faultline assert-fixture`** — ChaosMCP-style ground-truth assertions
  - **`faultline record-report`** — JSONL → anti-PASS HTML
  - Network toxic **`packet_loss`** (every-N drop)
  - Plan example `examples/plan.before_upstream.toml`
- Soak / PASS: **not** claimed

## 0.2.12

- Critical triple-auditor cut (ChaosMCP / mcp-chaos / litmus-lite):
  - **`DiskFixture` + `judge_four_facts`** — ground truth writes (lost-response → dup)
  - **`faultline fixture-demo`** — ChaosMCP lost-write reproducibility
  - MCP shim **`timeout`** (hold then drop)
  - Declarative **`faultline plan`** + `mcp-proxy --plan` / `--record` / `--fixture-dir`
  - **`faultline mcp-wrap`** one-line MCP config drop-in
  - **`faultline http-mcp`** loopback HTTP JSON-RPC proxy (fail-closed)
- Soak / PASS: **not** claimed

## 0.2.11

- Triple-auditor vs Toxiproxy / litmus-lite / mcp-chaos / agentchaos / Chaos Mesh:
  - **`faultline dupwrite`** + hyp `no_duplicate_write` (blind retry → SILENT_GREEN)
  - MCP shim **`rate_limit`** / **`reorder`**
  - **`faultline http-toxic`** loopback status-inject (+ `--liar` client)
  - **`faultline mcp-doctor`** config collision / missing command holes
  - **`faultline ci github`** workflow scaffold (exit 3 rupture gate)
  - Init GHA docs aligned to exit **3**
- Soak / PASS: **not** claimed

## 0.2.10

- Fix: `faultline replay` exit `0` was swallowed by `hint or DEFAULT` (CI smoke red).
- Regression test: clean pack replay → exit 0.
- Soak / PASS: **not** claimed

## 0.2.9

- Triple-auditor polish vs Toxiproxy / litmus / mcp-chaos CI face:
  - Honesty rename: `limit_data` (+ `slicer` alias) vs real **`packet_slice`** + **`slow_close`**
  - MCP proxy **`--framed`** Content-Length transport
  - **`faultline replay`** hermetic pack verify + hypotheses (no re-inject)
  - **`faultline sarif`** / `run --sarif` — SILENT_GREEN as SARIF 2.1 findings
- Soak / PASS: **not** claimed

## 0.2.8

- Triple-auditor supremacy vs mcp-chaos / Toxiproxy / agentchaos:
  - **`faultline mcp-proxy`** — live stdio client↔shim↔upstream (scripted `mcp-proxy-demo`)
  - **Fail-closed by default** on proxy/shim internal errors (invert mcp-chaos fail-open); `--fail-open` opt-in
  - MCP fault kinds: `error` / `empty` / `duplicate` (+ prior drop/delay/corrupt)
  - **`faultline correlate`** — transcript claim vs four_facts → SILENT_GREEN rupture
  - Network toxic **slicer** (truncate after N bytes, loopback + receipt)
  - Catalog traps: `mcp_live_proxy`, `claim_correlate`
- Soak / PASS: **not** claimed

## 0.2.7

- Triple-auditor polish (Qwen/DeepSeek/principal consensus):
  - **Seed-stable receipts** (`fired_at_ms` + `receipt_id`) for reproducible packs
  - Honesty **hypotheses** in scenario (`no_silent_green`, `landing_required`, `dimension_exercised`, `max_unverifiable`, …)
  - Network toxic **bandwidth** mode (KB/s throttle, loopback)
  - MCP shim `pipe_lines()` live batch transformer
  - `examples/scenario.hypotheses.toml`; package-data `py.typed`
- Soak / PASS: **not** claimed

## 0.2.6

- Full auditor pass (`docs/AUDIT.md`) — minutiae vs litmus/Toxiproxy/ChaosMCP
- **Exit codes 0/1/2/3** — `3` = SILENT_GREEN rupture (CI-native, never “passed”)
- Scenario **strict unknown keys** + closest-name hint (`dealy` → caught)
- Suite `warnings[]` ledger + per-cell `landing` (observed-vs-injected)
- `run --junit PATH` first-class
- `faultline audit` — catalog × on-disk evidence (+ selftest)
- MCP: `faultline_catalog`, `faultline_audit`
- `py.typed`; pack receipt recompute via `hash_hotpath`
- Soak / PASS: **not** claimed

## 0.2.5

- Technical supremacy layer (peer strengths inverted, our face kept):
  - `faultline catalog` — honesty-trap hub (not infra chaos templates)
  - `faultline diagnose` — rupture-first (SILENT_GREEN > UNVERIFIABLE)
  - `faultline compare` — hole-delta between signatures (refuse %)
  - `run --jobs N` — process-isolated parallel cells (env-safe)
  - `run --seed` — stable experiment_id for CI replay
  - Faults: `stale_claim`, `schema_drift` (mcpfault silent modes > our matrix)
  - Portrait **phase ribbon** (sot>inject>eot>settle)
- Soak / PASS: **not** claimed

## 0.2.4

- **Product face:** Honesty Seismograph (invert litmus/chaos “passed” reports)
  - `faultline portrait` > `portrait.html` + `signature.json` + `seismograph.txt` + JUnit
  - Hero metric = residual holes / ruptures — **refuse % scores**
  - Offline HTML, no CDN/telemetry; SILENT_GREEN pulses as rupture
  - `run --portrait`, `demo` embeds portrait; MCP `faultline_portrait`
- Docs: `docs/PORTRAIT.md`
- Soak / PASS: **not** claimed

## 0.2.3

- Critical quality hardeners (single verdict authority, pack integrity, real adapters):
  - `judge.py` > wraps `oracle` only (no dual brain)
  - `verify_pack` recomputes **cell_chain tip** + receipt fingerprints; detects tamper
  - `CommandTarget` subprocess adapter + `command_targets` in scenario TOML
  - `faultline selftest` — effect gate, fixtures, pack tamper, network, MCP shim, CLI adapter
  - `hash_hotpath`: no silent fallback if native returns garbage
  - SECURITY.md honest about loopback listeners
- Examples: `command_target_check.py`, `scenario.command.toml`
- Soak / PASS: **not** claimed

## 0.2.2

- Shelf-ready DX (litmus-lite / Toxiproxy / registry patterns):
  - `faultline init` — scenario + optional `.mcp.json` + consumer GHA
  - `faultline validate [--strict]` — lint scenario without run
  - `faultline explain` — plain-language en/ru (+ human `report.md`)
  - `faultline demo` — one-shot matrix + report + seal
  - `faultline run --scenario` — TOML/JSON (YAML if PyYAML)
- Examples: `examples/scenario.quick.toml`, `examples/github-action-consumer.yml`
- Doctor shows copy-paste next steps; MCP tool `faultline_explain`
- Soak / PASS: **not** claimed

## 0.2.1

- Round-2 peers: ChaosMCP, mcpfault, litmus-lite (+ prior set)
- **V1 phantom-inject fix:** `FAIL_CLOSED` requires inject **effect** evidence; else `UNVERIFIABLE`
- Mid-inject probe sample (`probes.inject`) under fault window
- `canary_token` fault; honest refuses, liar leaks
- Network toxic modes: `timeout` | `latency` | `reset`; suite `--with-network-toxic`
- MCP stdio JSON-RPC shim + `faultline mcp-shim-demo`
- Fault family adapter protocol (`families.py`)
- Soak / PASS / external audit: **not** claimed

## 0.2.0

- Competitive upgrade (Qwen + DeepSeek + principal): steal peers, keep DUP twist
- **experiment_id** + **inject_receipt** fingerprint (no phantom chaos)
- Probe phases: `sot` > `inject` > `eot` > `settle`
- Independent **oracle** (DECLARED vs OBSERVED) — fixture never emits verdict
- Untested-dimension ledger (`network_toxic` until exercised)
- Local **network toxic** loopback proxy (`faultline network-toxic`)
- Pack schema **v2** + hash hotpath (`python_hashlib` / optional `faultline_native` Rust)
- Optional Rust crate: `native/faultline_native` (maturin; not required for CI)
- Soak / external audit / PASS: **not** claimed

## 0.1.0

- Initial mega: honesty fault catalog (8 injectors + baseline)
- Reference targets: `honest_seal` / `silent_green`
- Suite runner > certification matrix + summary
- Pack seal/verify + cell hash-chain
- CLI + MCP stdio
- CI: ruff + pytest + suite smoke
