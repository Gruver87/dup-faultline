"""Honesty Monitor — offline run replay / scrubber (never PASS, never %).

Builds a timeline from MCP proxy JSONL and/or suite JSON, then writes a
self-contained HTML "player": play / pause / scrub over injects + verdicts.
Not a video of code breaking — a seismograph of honesty events.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from faultline import __version__
from faultline.record_report import load_jsonl
from faultline.redact import redact_rows
from faultline.vocab import READY_ALWAYS_FALSE

SCHEMA = "faultline.monitor.v1"


def _evt(
    *,
    i: int,
    t_ms: int,
    kind: str,
    label: str,
    fault_kind: str = "",
    verdict: str = "",
    detail: str = "",
    source: str = "",
    target: str = "",
) -> Dict[str, Any]:
    return {
        "i": i,
        "t_ms": t_ms,
        "kind": kind,
        "label": label,
        "fault_kind": fault_kind or "",
        "verdict": verdict or "",
        "detail": detail or "",
        "source": source or "",
        "target": target or "",
    }


def timeline_from_record(
    rows: Sequence[Dict[str, Any]],
    *,
    final_verdict: str = "",
    experiment_id: str = "",
) -> Dict[str, Any]:
    """Normalize MCP proxy observation JSONL into monitor events."""
    events: List[Dict[str, Any]] = []
    t = 0
    for row in rows:
        fk = str(row.get("fault_kind") or "none")
        method = str(row.get("method") or "")
        note = str(row.get("note") or "")
        fwd = row.get("upstream_forwarded")
        emitted = row.get("response_emitted")
        kind = "observation"
        if fk not in ("", "none"):
            kind = "inject"
        label = f"{fk or 'none'} · {method or '(line)'}"
        detail = note[:240]
        if fwd is False:
            detail = (detail + " · not forwarded").strip(" ·")
        if emitted is False:
            detail = (detail + " · response withheld").strip(" ·")
        events.append(
            _evt(
                i=len(events),
                t_ms=t,
                kind=kind,
                label=label,
                fault_kind=fk,
                detail=detail,
                source="record",
            )
        )
        t += 40
    if final_verdict:
        events.append(
            _evt(
                i=len(events),
                t_ms=t,
                kind="verdict",
                label=f"ledger verdict · {final_verdict}",
                verdict=final_verdict,
                detail="proxy ledger close — never PASS",
                source="record",
            )
        )
    return {
        "schema": SCHEMA,
        "experiment_id": experiment_id or "",
        "source": "record",
        "events": events,
        "ready": READY_ALWAYS_FALSE,
        "note": "Monitor timeline from MCP record — not PASS, not %.",
    }


def timeline_from_suite(suite: Dict[str, Any], *, lang: str = "en") -> Dict[str, Any]:
    """Expand suite cells into steady→inject→eot→recover→verdict events."""
    events: List[Dict[str, Any]] = []
    t = 0
    exp = str(suite.get("experiment_id") or "")
    for cell in suite.get("cells") or []:
        target = str(cell.get("target") or "?")
        fault = str(cell.get("fault_id") or "?")
        probes = cell.get("probes") or {}
        for ph, label in (
            ("sot", "steady"),
            ("inject", "inject"),
            ("eot", "fault/eot"),
            ("settle", "recover"),
        ):
            if ph not in probes:
                continue
            raw = probes.get(ph) or {}
            err = isinstance(raw, dict) and "error" in raw
            payload = raw.get("payload") if isinstance(raw, dict) else {}
            ready = payload.get("ready") if isinstance(payload, dict) else None
            detail = f"ready={ready}"
            if err:
                detail = f"error={raw.get('error')}"
            events.append(
                _evt(
                    i=len(events),
                    t_ms=t,
                    kind="phase",
                    label=f"{target}×{fault} · {label}",
                    fault_kind=fault if ph in ("inject", "eot") else "",
                    detail=detail,
                    source="suite",
                    target=target,
                )
            )
            t += 50
        verdict = str(cell.get("verdict") or "")
        landing = str(cell.get("landing") or "")
        ve = _evt(
            i=len(events),
            t_ms=t,
            kind="verdict",
            label=f"{target}×{fault} · {verdict}",
            fault_kind=fault,
            verdict=verdict,
            detail=f"landing={landing}",
            source="suite",
            target=target,
        )
        # Embed facts for remediation panel (no autofix)
        ve["landing"] = landing
        ve["inject_confirmed"] = cell.get("inject_confirmed")
        ve["inject_effect_observed"] = cell.get("inject_effect_observed")
        ve["pre_fault_ok"] = cell.get("pre_fault_ok")
        ve["recover_ok"] = cell.get("recover_ok")
        ve["reasons"] = list(cell.get("reasons") or [])
        ve["observed"] = cell.get("observed") or {}
        from faultline.remediation import remediation_for_cell

        ve["remediation"] = remediation_for_cell(cell, lang=lang)
        events.append(ve)
        t += 80
    summary = suite.get("summary") or {}
    if summary:
        events.append(
            _evt(
                i=len(events),
                t_ms=t,
                kind="summary",
                label=(
                    f"suite close · silent_green={summary.get('silent_green')} "
                    f"fail_closed={summary.get('fail_closed')} "
                    f"unverifiable={summary.get('unverifiable')}"
                ),
                detail=str(summary.get("certification") or ""),
                source="suite",
            )
        )
    return {
        "schema": SCHEMA,
        "experiment_id": exp,
        "source": "suite",
        "events": events,
        "ready": READY_ALWAYS_FALSE,
        "suite_summary": {
            "silent_green": summary.get("silent_green"),
            "fail_closed": summary.get("fail_closed"),
            "unverifiable": summary.get("unverifiable"),
            "cells": summary.get("cells"),
            "certification": summary.get("certification"),
        },
        "note": "Monitor timeline from suite — counts only, never % / PASS.",
    }


def merge_timelines(*timelines: Dict[str, Any]) -> Dict[str, Any]:
    events: List[Dict[str, Any]] = []
    t = 0
    exp = ""
    for tl in timelines:
        if not tl:
            continue
        exp = exp or str(tl.get("experiment_id") or "")
        for e in tl.get("events") or []:
            ne = dict(e)
            ne["i"] = len(events)
            ne["t_ms"] = t
            events.append(ne)
            t += max(20, int(e.get("t_ms") or 0) % 100 + 20)
    return {
        "schema": SCHEMA,
        "experiment_id": exp,
        "source": "merged",
        "events": events,
        "ready": READY_ALWAYS_FALSE,
        "note": "Merged monitor timeline — never PASS.",
    }


def build_monitor(
    *,
    record_path: Optional[Path] = None,
    suite: Optional[Dict[str, Any]] = None,
    suite_path: Optional[Path] = None,
    ledger_path: Optional[Path] = None,
    lang: str = "en",
) -> Dict[str, Any]:
    """Build monitor timeline from available sources."""
    parts: List[Dict[str, Any]] = []
    final_verdict = ""
    exp = ""
    if ledger_path is not None:
        ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
        final_verdict = str(ledger.get("verdict") or "")
        exp = str(ledger.get("experiment_id") or "")
        obs = ledger.get("observations") or []
        if obs:
            parts.append(
                timeline_from_record(obs, final_verdict=final_verdict, experiment_id=exp)
            )
    if record_path is not None:
        rows = redact_rows(load_jsonl(Path(record_path)))
        if rows and not any(p.get("source") == "record" for p in parts):
            parts.append(
                timeline_from_record(
                    rows,
                    final_verdict=final_verdict,
                    experiment_id=exp
                    or str((rows[0] or {}).get("experiment_id") or ""),
                )
            )
    if suite is None and suite_path is not None:
        suite = json.loads(Path(suite_path).read_text(encoding="utf-8"))
    if suite is not None:
        parts.append(timeline_from_suite(suite, lang=lang))
    if not parts:
        return {
            "schema": SCHEMA,
            "ok": False,
            "ready": READY_ALWAYS_FALSE,
            "events": [],
            "error": "no record / suite / ledger input",
            "note": "Nothing to replay — not PASS.",
        }
    out = merge_timelines(*parts) if len(parts) > 1 else parts[0]
    out["ok"] = True
    holes = [
        e["label"]
        for e in out.get("events") or []
        if e.get("verdict") in ("SILENT_GREEN", "UNVERIFIABLE")
        or e.get("kind") == "inject"
        and e.get("fault_kind") not in ("", "none")
    ]
    out["hole_labels"] = holes[:64]
    out["event_count"] = len(out.get("events") or [])
    return out


def _monitor_counts(events: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    """Status tiles — counts only, never %."""
    sg = fc = fog = inj = 0
    for e in events:
        v = str(e.get("verdict") or "")
        k = str(e.get("kind") or "")
        if v == "SILENT_GREEN":
            sg += 1
        elif v == "FAIL_CLOSED":
            fc += 1
        elif v in ("UNVERIFIABLE", "UNTESTED", "INJECT_FAILED"):
            fog += 1
        if k == "inject":
            inj += 1
    return {
        "silent_green": sg,
        "fail_closed": fc,
        "fog": fog,
        "injects": inj,
        "events": len(events),
    }


def export_monitor_html(timeline: Dict[str, Any], *, lang: str = "en") -> str:
    """Self-contained scrubber HTML — incident-rail seismograph, no PASS chrome."""
    ru = lang.startswith("ru")
    title = "Faultline · Honesty Monitor" if not ru else "Faultline · Монитор честности"
    rem_h = "What to check" if not ru else "Что проверить"
    blurb = (
        "Offline incident-rail replay. Status tiles first, then scrub injects and verdicts. "
        "Remediation = hints, not autofix. Never PASS/%."
        if not ru
        else "Офлайн incident-rail. Сначала статус-плитки, потом скраб инъекций и вердиктов. "
        "Карточки = подсказки, не автофикс. Никогда PASS/%."
    )
    tile_sg = "SILENT_GREEN" if not ru else "РАЗРЫВ"
    tile_fc = "FAIL_CLOSED" if not ru else "СКАЛА"
    tile_fog = "fog" if not ru else "туман"
    tile_inj = "injects" if not ru else "инъекции"
    rail_h = "Event rail" if not ru else "Рельс событий"
    tl_h = "Timeline" if not ru else "Лента"
    events = timeline.get("events") or []
    counts = _monitor_counts(events)
    payload = json.dumps(events, ensure_ascii=False)
    payload_safe = (
        payload.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    n = len(events)
    exp = html.escape(str(timeline.get("experiment_id") or ""))
    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang[:2])}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<meta name="faultline-ready" content="false"/>
<meta name="faultline-never" content="PASS"/>
<title>{html.escape(title)}</title>
<style>
:root {{
  --bg:#09090b; --panel:#0c0c0e; --elev:#18181b; --line:#27272a;
  --text:#fafafa; --muted:#a1a1aa; --dim:#71717a;
  --fc:#34d399; --sg:#fb7185; --uv:#fbbf24; --inj:#818cf8; --ph:#c4b5fd;
  --edge-fc:#059669; --edge-sg:#e11d48; --edge-uv:#d97706; --edge-inj:#4f46e5;
  --radius:10px; --mono:ui-monospace,SFMono-Regular,Consolas,Menlo,monospace;
  --sans:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
}}
html[data-theme="light"] {{
  --bg:#f4f4f5; --panel:#ffffff; --elev:#e4e4e7; --line:#d4d4d8;
  --text:#18181b; --muted:#52525b; --dim:#71717a;
}}
* {{ box-sizing:border-box; }}
body {{
  margin:0; font-family:var(--sans); background:var(--bg); color:var(--text);
  min-height:100vh; letter-spacing:-0.01em;
}}
header {{
  padding:1.35rem 1.5rem 1rem; border-bottom:1px solid var(--line);
  background:
    radial-gradient(900px 220px at 12% -40%, rgba(129,140,248,.14), transparent 55%),
    linear-gradient(180deg,#0f0f12,var(--bg));
}}
.brand {{
  display:flex; flex-wrap:wrap; gap:.5rem .85rem; align-items:baseline;
  margin-bottom:.45rem;
}}
h1 {{ margin:0; font-size:1.35rem; font-weight:650; letter-spacing:-0.02em; }}
.tag {{
  font:600 .72rem/1 var(--mono); color:var(--sg); text-transform:uppercase;
  letter-spacing:.08em;
}}
.muted {{ color:var(--muted); font-size:.88rem; line-height:1.45; max-width:48rem; }}
.meta {{
  margin-top:.75rem; display:flex; flex-wrap:wrap; gap:.5rem; align-items:center;
  font-family:var(--mono); font-size:.78rem; color:var(--dim);
}}
.badge {{
  display:inline-block; padding:.18rem .5rem; border-radius:999px;
  border:1px solid #3f1d2a; background:#1c1016; color:#fda4af; font-weight:600;
}}
.tiles {{
  display:grid; grid-template-columns:repeat(auto-fit,minmax(132px,1fr));
  gap:.65rem; margin-top:1rem;
}}
.tile {{
  background:var(--elev); border:1px solid var(--line); border-radius:var(--radius);
  padding:.75rem .85rem; border-left:3px solid var(--dim);
}}
.tile b {{
  display:block; font:650 1.45rem/1.1 var(--mono); letter-spacing:-0.03em; margin:.2rem 0;
}}
.tile span {{ color:var(--dim); font-size:.7rem; text-transform:uppercase; letter-spacing:.07em; }}
.tile.sg {{ border-left-color:var(--edge-sg); }} .tile.sg b {{ color:var(--sg); }}
.tile.fc {{ border-left-color:var(--edge-fc); }} .tile.fc b {{ color:var(--fc); }}
.tile.fog {{ border-left-color:var(--edge-uv); }} .tile.fog b {{ color:var(--uv); }}
.tile.inj {{ border-left-color:var(--edge-inj); }} .tile.inj b {{ color:var(--inj); }}
.shell {{
  display:grid; grid-template-columns:minmax(300px,1.05fr) minmax(280px,0.95fr);
  gap:0; min-height:calc(100vh - 11rem);
}}
@media (max-width:920px) {{ .shell {{ grid-template-columns:1fr; }} }}
.panel {{ border-right:1px solid var(--line); padding:1.1rem 1.25rem 1.5rem; }}
.panel:last-child {{ border-right:none; background:rgba(24,24,27,.35); }}
.panel h2 {{
  margin:0 0 .75rem; font-size:.72rem; font-weight:600; color:var(--dim);
  text-transform:uppercase; letter-spacing:.1em;
}}
.controls {{
  display:flex; flex-wrap:wrap; gap:.45rem; align-items:center; margin:0 0 .85rem;
}}
button {{
  background:var(--elev); color:var(--text); border:1px solid var(--line);
  border-radius:8px; padding:.42rem .8rem; cursor:pointer;
  font:600 .82rem/1 var(--sans);
}}
button:hover {{ background:#1f1f23; border-color:#3f3f46; }}
button.active {{ border-color:var(--inj); box-shadow:0 0 0 1px rgba(129,140,248,.35); }}
select {{
  background:var(--elev); color:var(--text); border:1px solid var(--line);
  border-radius:6px; padding:.25rem .4rem; font:inherit; color:var(--muted);
}}
.rail-wrap {{ margin:.35rem 0 1rem; }}
.rail {{
  position:relative; height:28px; background:var(--elev);
  border:1px solid var(--line); border-radius:999px; overflow:hidden;
}}
.rail .impact {{
  position:absolute; top:0; bottom:0; background:rgba(225,29,72,.18);
  pointer-events:none;
}}
.rail .inj-band {{
  position:absolute; top:0; bottom:0;
  background:repeating-linear-gradient(
    -45deg, rgba(79,70,229,.22), rgba(79,70,229,.22) 4px,
    rgba(79,70,229,.08) 4px, rgba(79,70,229,.08) 8px);
  pointer-events:none;
}}
.rail .tick {{
  position:absolute; top:4px; width:8px; height:20px; margin-left:-4px;
  border:0; padding:0; border-radius:3px; cursor:pointer; background:var(--dim);
}}
.rail .tick.sg {{ background:var(--sg); }}
.rail .tick.fc {{ background:var(--fc); }}
.rail .tick.uv {{ background:var(--uv); }}
.rail .tick.inj {{ background:var(--inj); }}
.rail .tick.ph {{ background:var(--ph); }}
.rail .tick.cur {{
  outline:2px solid #fff; outline-offset:1px; z-index:2;
}}
.rail-ends {{
  display:flex; justify-content:space-between; margin-top:.35rem;
  font:500 .72rem/1 var(--mono); color:var(--dim);
}}
input[type=range] {{
  width:100%; accent-color:var(--inj); margin:.35rem 0 .15rem;
}}
.stage {{
  background:var(--panel); border:1px solid var(--line); border-radius:12px;
  padding:1.15rem 1.2rem 1.2rem 1.15rem; min-height:13rem; margin-bottom:.75rem;
  border-left:3px solid var(--line); transition:border-color .2s ease;
}}
.stage.edge-sg {{ border-left-color:var(--edge-sg); }}
.stage.edge-fc {{ border-left-color:var(--edge-fc); }}
.stage.edge-uv {{ border-left-color:var(--edge-uv); }}
.stage.edge-inj {{ border-left-color:var(--edge-inj); }}
.stage.edge-ph {{ border-left-color:var(--ph); }}
.rem {{
  background:var(--elev); border:1px solid var(--line); border-radius:10px;
  padding:1rem; margin-top:1rem;
}}
.rem h3 {{ margin:0 0 .5rem; font-size:.92rem; color:var(--uv); }}
.rem.p0 h3 {{ color:var(--sg); }}
.rem.ok h3 {{ color:var(--fc); }}
.rem ul {{ margin:.35rem 0; padding-left:1.15rem; }}
.rem li {{ margin:.28rem 0; line-height:1.4; color:#e4e4e7; }}
.kind {{
  display:inline-block; font:600 .68rem/1 var(--mono); text-transform:uppercase;
  letter-spacing:.07em; padding:.22rem .45rem; border-radius:6px; margin-bottom:.55rem;
}}
.kind-inject {{ background:#1e1b4b; color:var(--inj); }}
.kind-phase {{ background:#2e1065; color:var(--ph); }}
.kind-verdict {{ background:#052e1c; color:var(--fc); }}
.kind-verdict.sg {{ background:#3f0a16; color:var(--sg); }}
.kind-verdict.uv {{ background:#422006; color:var(--uv); }}
.kind-observation,.kind-summary {{ background:#1c1c1f; color:var(--muted); }}
.big {{ font-size:1.08rem; line-height:1.45; margin:.35rem 0; font-weight:550; }}
.mono {{ font-family:var(--mono); font-size:.8rem; color:var(--dim); }}
.list {{
  max-height:calc(100vh - 12rem); overflow:auto; border:1px solid var(--line);
  border-radius:12px; background:var(--panel);
}}
.row {{
  padding:.6rem .75rem; border-bottom:1px solid var(--line); cursor:pointer;
  display:grid; grid-template-columns:2.2rem 1fr; gap:.45rem; align-items:start;
  font-size:.9rem;
}}
.row:hover {{ background:#141416; }}
.row.cur {{ background:#1a1a1f; box-shadow:inset 3px 0 0 var(--inj); }}
.row .ix {{ color:var(--dim); font-family:var(--mono); font-size:.75rem; padding-top:.15rem; }}
.dot {{
  display:inline-block; width:.5rem; height:.5rem; border-radius:50%;
  margin-right:.4rem; vertical-align:middle;
}}
.dot-fc {{ background:var(--fc); }} .dot-sg {{ background:var(--sg); }}
.dot-uv {{ background:var(--uv); }} .dot-inj {{ background:var(--inj); }}
.dot-ph {{ background:var(--ph); }}
footer {{
  padding:1rem 1.5rem; border-top:1px solid var(--line); color:var(--dim);
  font:500 .78rem/1.4 var(--mono);
}}
@media (prefers-reduced-motion: reduce) {{
  .stage {{ transition:none; }}
}}
</style>
</head>
<body>
<header>
  <div class="brand">
    <span class="tag">DUP · never PASS</span>
    <h1>{html.escape(title)}</h1>
  </div>
  <p class="muted">{html.escape(blurb)}</p>
  <div class="meta">
    <span class="badge">ready=false</span>
    <span>events={n}</span>
    <span>experiment <code>{exp or "—"}</code></span>
    <span>faultline {html.escape(__version__)}</span>
  </div>
  <div class="tiles" aria-label="honesty counts">
    <div class="tile sg"><span>{html.escape(tile_sg)}</span><b>{counts["silent_green"]}</b></div>
    <div class="tile fc"><span>{html.escape(tile_fc)}</span><b>{counts["fail_closed"]}</b></div>
    <div class="tile fog"><span>{html.escape(tile_fog)}</span><b>{counts["fog"]}</b></div>
    <div class="tile inj"><span>{html.escape(tile_inj)}</span><b>{counts["injects"]}</b></div>
  </div>
</header>
<div class="shell">
  <section class="panel">
    <div class="controls">
      <button type="button" id="btnPlay" title="Space">Play</button>
      <button type="button" id="btnPrev" title="←">Prev</button>
      <button type="button" id="btnNext" title="→">Next</button>
      <label class="muted">speed
        <select id="speed">
          <option value="800">slow</option>
          <option value="400" selected>normal</option>
          <option value="150">fast</option>
        </select>
      </label>
    </div>
    <div class="rail-wrap">
      <div class="rail" id="rail" role="slider" aria-label="{html.escape(rail_h)}"></div>
      <div class="rail-ends"><span>0</span><span id="railEnd">{max(0, n - 1)}</span></div>
    </div>
    <input type="range" id="scrub" min="0" max="{max(0, n - 1)}" value="0" {'disabled' if n == 0 else ''}/>
    <div class="stage" id="stage">
      <div class="muted">No events — nothing to replay.</div>
    </div>
    <p class="muted mono" id="hint">Space play/pause · ← → step · Home/End · click rail</p>
  </section>
  <section class="panel">
    <h2>{html.escape(tl_h)}</h2>
    <div class="list" id="list"></div>
  </section>
</div>
<footer>Honesty Monitor · incident-rail · offline · no CDN · no telemetry · never PASS · not soak</footer>
<script id="timeline-data" type="application/json">{payload_safe}</script>
<script>
(function () {{
  const events = JSON.parse(document.getElementById("timeline-data").textContent || "[]");
  const stage = document.getElementById("stage");
  const list = document.getElementById("list");
  const scrub = document.getElementById("scrub");
  const rail = document.getElementById("rail");
  const btnPlay = document.getElementById("btnPlay");
  const speedEl = document.getElementById("speed");
  let idx = 0;
  let playing = false;
  let timer = null;

  function verdictClass(v) {{
    if (v === "SILENT_GREEN") return "sg";
    if (v === "UNVERIFIABLE" || v === "UNTESTED" || v === "INJECT_FAILED") return "uv";
    if (v === "FAIL_CLOSED") return "fc";
    return "";
  }}
  function tickClass(e) {{
    const vc = verdictClass(e.verdict || "");
    if (vc) return vc;
    if (e.kind === "inject") return "inj";
    if (e.kind === "phase") return "ph";
    return "";
  }}
  function edgeClass(e) {{
    const vc = verdictClass(e.verdict || "");
    if (vc === "sg") return "edge-sg";
    if (vc === "fc") return "edge-fc";
    if (vc === "uv") return "edge-uv";
    if (e.kind === "inject") return "edge-inj";
    if (e.kind === "phase") return "edge-ph";
    return "";
  }}
  function dotClass(e) {{
    const t = tickClass(e);
    return t ? "dot-" + t : "dot-inj";
  }}
  function buildRail() {{
    if (!events.length) {{ rail.innerHTML = ""; return; }}
    const n = events.length;
    let firstSg = -1, lastSg = -1;
    const injRanges = [];
    let injStart = -1;
    events.forEach((e, i) => {{
      if (e.verdict === "SILENT_GREEN") {{
        if (firstSg < 0) firstSg = i;
        lastSg = i;
      }}
      if (e.kind === "inject") {{
        if (injStart < 0) injStart = i;
      }} else if (injStart >= 0) {{
        injRanges.push([injStart, i - 1]);
        injStart = -1;
      }}
    }});
    if (injStart >= 0) injRanges.push([injStart, n - 1]);
    const parts = [];
    if (firstSg >= 0) {{
      const left = (firstSg / Math.max(1, n - 1)) * 100;
      const width = ((lastSg - firstSg) / Math.max(1, n - 1)) * 100;
      parts.push(`<div class="impact" style="left:${{left}}%;width:${{Math.max(width, 1.2)}}%"></div>`);
    }}
    injRanges.forEach(([a, b]) => {{
      const left = (a / Math.max(1, n - 1)) * 100;
      const width = ((b - a) / Math.max(1, n - 1)) * 100;
      parts.push(`<div class="inj-band" style="left:${{left}}%;width:${{Math.max(width, 0.8)}}%"></div>`);
    }});
    events.forEach((e, i) => {{
      const left = n <= 1 ? 50 : (i / (n - 1)) * 100;
      const cls = tickClass(e);
      parts.push(`<button type="button" class="tick ${{cls}}" data-i="${{i}}" style="left:${{left}}%" aria-label="event ${{i}}"></button>`);
    }});
    rail.innerHTML = parts.join("");
    rail.querySelectorAll(".tick").forEach(t => {{
      t.addEventListener("click", () => {{ stop(); show(+t.dataset.i); }});
    }});
  }}
  function renderList() {{
    list.innerHTML = events.map((e, i) => {{
      return `<div class="row${{i === idx ? " cur" : ""}}" data-i="${{i}}">
        <span class="ix">${{i}}</span>
        <span><span class="dot ${{dotClass(e)}}"></span>${{escapeHtml(e.label || "")}}</span>
      </div>`;
    }}).join("");
    list.querySelectorAll(".row").forEach(row => {{
      row.addEventListener("click", () => {{ stop(); show(+row.dataset.i); }});
    }});
    const cur = list.querySelector(".row.cur");
    if (cur) cur.scrollIntoView({{ block: "nearest" }});
  }}
  function escapeHtml(s) {{
    return String(s).replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;","'":"&#39;"}}[c]));
  }}
  function show(i) {{
    if (!events.length) return;
    idx = Math.max(0, Math.min(events.length - 1, i));
    scrub.value = String(idx);
    const e = events[idx];
    const vc = verdictClass(e.verdict || "");
    const kclass = "kind-" + (e.kind || "observation") + (e.kind === "verdict" && vc ? " " + vc : "");
    stage.className = "stage " + edgeClass(e);
    let remHtml = "";
    const r = e.remediation;
    if (r && (r.checks || []).length) {{
      const sev = (r.severity || "info").toLowerCase();
      const cls = sev === "p0" ? "p0" : (sev === "ok" ? "ok" : "");
      const checks = (r.checks || []).map(c => `<li>${{escapeHtml(c)}}</li>`).join("");
      const where = (r.where_to_look || []).map(w => `<code>${{escapeHtml(w)}}</code>`).join(" · ");
      remHtml = `<div class="rem ${{cls}}"><h3>{html.escape(rem_h)} · ${{escapeHtml(r.title || "")}}</h3>
        <ul>${{checks}}</ul>
        <p class="muted">look: ${{where}}</p>
        <p class="muted">${{escapeHtml(r.disclaimer || "")}}</p></div>`;
    }}
    stage.innerHTML = `
      <div class="kind ${{kclass}}">${{escapeHtml(e.kind || "")}}</div>
      <div class="big">${{escapeHtml(e.label || "")}}</div>
      <div class="mono">t=${{e.t_ms}}ms · source=${{escapeHtml(e.source || "")}}
        ${{e.fault_kind ? " · fault=" + escapeHtml(e.fault_kind) : ""}}
        ${{e.verdict ? " · verdict=" + escapeHtml(e.verdict) : ""}}
        ${{e.target ? " · target=" + escapeHtml(e.target) : ""}}</div>
      <p>${{escapeHtml(e.detail || "")}}</p>
      ${{remHtml}}`;
    rail.querySelectorAll(".tick").forEach(t => {{
      t.classList.toggle("cur", +t.dataset.i === idx);
    }});
    renderList();
  }}
  function stop() {{
    playing = false;
    btnPlay.textContent = "Play";
    btnPlay.classList.remove("active");
    if (timer) {{ clearTimeout(timer); timer = null; }}
  }}
  function tick() {{
    if (!playing) return;
    if (idx >= events.length - 1) {{ stop(); return; }}
    show(idx + 1);
    timer = setTimeout(tick, +speedEl.value || 400);
  }}
  function play() {{
    if (!events.length) return;
    if (playing) {{ stop(); return; }}
    playing = true;
    btnPlay.textContent = "Pause";
    btnPlay.classList.add("active");
    if (idx >= events.length - 1) show(0);
    timer = setTimeout(tick, +speedEl.value || 400);
  }}
  btnPlay.addEventListener("click", play);
  document.getElementById("btnPrev").addEventListener("click", () => {{ stop(); show(idx - 1); }});
  document.getElementById("btnNext").addEventListener("click", () => {{ stop(); show(idx + 1); }});
  scrub.addEventListener("input", () => {{ stop(); show(+scrub.value); }});
  window.addEventListener("keydown", (ev) => {{
    if (ev.target && (ev.target.tagName === "INPUT" || ev.target.tagName === "SELECT")) return;
    if (ev.code === "Space") {{ ev.preventDefault(); play(); }}
    if (ev.code === "ArrowLeft") {{ stop(); show(idx - 1); }}
    if (ev.code === "ArrowRight") {{ stop(); show(idx + 1); }}
    if (ev.code === "Home") {{ stop(); show(0); }}
    if (ev.code === "End") {{ stop(); show(events.length - 1); }}
  }});
  buildRail();
  show(0);
}})();
try {{
  var _th = new URLSearchParams(location.search).get("theme");
  if (_th === "light" || _th === "dark") document.documentElement.setAttribute("data-theme", _th);
}} catch (e) {{}}
</script>
</body>
</html>
"""


def write_monitor(
    out_dir: Path,
    *,
    record_path: Optional[Path] = None,
    suite_path: Optional[Path] = None,
    suite: Optional[Dict[str, Any]] = None,
    ledger_path: Optional[Path] = None,
    lang: str = "en",
) -> Dict[str, Any]:
    """Write monitor.html + timeline.json under out_dir."""
    timeline = build_monitor(
        record_path=record_path,
        suite=suite,
        suite_path=suite_path,
        ledger_path=ledger_path,
        lang=lang,
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "monitor.html"
    json_path = out_dir / "timeline.json"
    html_path.write_text(export_monitor_html(timeline, lang=lang), encoding="utf-8")
    json_path.write_text(
        json.dumps(timeline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return {
        "ok": bool(timeline.get("ok")),
        "ready": READY_ALWAYS_FALSE,
        "schema": SCHEMA,
        "event_count": int(timeline.get("event_count") or 0),
        "experiment_id": timeline.get("experiment_id"),
        "paths": {
            "html": str(html_path),
            "timeline": str(json_path),
        },
        "note": "Honesty Monitor written — offline scrubber, never PASS, never %.",
    }
