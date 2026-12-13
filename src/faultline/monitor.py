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


def export_monitor_html(timeline: Dict[str, Any], *, lang: str = "en") -> str:
    """Self-contained scrubber HTML — play/pause/scrub, no PASS chrome."""
    ru = lang.startswith("ru")
    title = "Faultline · Honesty Monitor" if not ru else "Faultline · Монитор честности"
    rem_h = "What to check" if not ru else "Что проверить"
    blurb = (
        "Offline run replay. Scrub injects and verdicts. Remediation cards = hints, not autofix. Never PASS/%."
        if not ru
        else "Офлайн-повтор. Листай инъекции и вердикты. Карточки = подсказки, не автофикс. Никогда PASS/%."
    )
    events = timeline.get("events") or []
    payload = json.dumps(events, ensure_ascii=False)
    # Escape for embedding in <script type="application/json">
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
<title>{html.escape(title)}</title>
<style>
:root {{
  --bg:#0b0f14; --panel:#121a24; --line:#243044; --text:#e8eef7; --muted:#8b9bb4;
  --fc:#3dffa8; --sg:#ff5c7a; --uv:#f0c14a; --inj:#6eb6ff; --ph:#c4b5fd;
}}
* {{ box-sizing:border-box; }}
body {{
  margin:0; font-family:ui-monospace,Consolas,Menlo,monospace;
  background:var(--bg); color:var(--text); min-height:100vh;
}}
header {{
  padding:1.25rem 1.5rem; border-bottom:1px solid var(--line);
  background:linear-gradient(180deg,#101820,var(--bg));
}}
h1 {{ margin:0 0 .35rem; font-size:1.25rem; font-weight:600; letter-spacing:.02em; }}
.muted {{ color:var(--muted); font-size:.85rem; }}
.badge {{
  display:inline-block; padding:.12rem .45rem; border-radius:4px;
  background:#3a1520; color:#ff8fa3; font-size:.75rem; margin-right:.35rem;
}}
.shell {{
  display:grid; grid-template-columns:minmax(280px,1fr) minmax(320px,1.2fr);
  gap:0; min-height:calc(100vh - 7rem);
}}
@media (max-width:900px) {{ .shell {{ grid-template-columns:1fr; }} }}
.panel {{ border-right:1px solid var(--line); padding:1rem 1.25rem; }}
.panel:last-child {{ border-right:none; }}
.controls {{
  display:flex; flex-wrap:wrap; gap:.5rem; align-items:center; margin:1rem 0;
}}
button {{
  background:#1a2738; color:var(--text); border:1px solid var(--line);
  border-radius:6px; padding:.4rem .75rem; cursor:pointer; font:inherit;
}}
button:hover {{ background:#223348; }}
button.active {{ border-color:var(--inj); }}
input[type=range] {{ width:min(100%, 420px); accent-color:var(--inj); }}
.stage {{
  background:var(--panel); border:1px solid var(--line); border-radius:10px;
  padding:1.25rem; min-height:12rem; margin-bottom:1rem;
}}
.rem {{
  background:#151c28; border:1px solid var(--line); border-radius:8px;
  padding:1rem; margin-top:1rem;
}}
.rem h3 {{ margin:0 0 .5rem; font-size:.95rem; color:var(--uv); }}
.rem.p0 h3 {{ color:var(--sg); }}
.rem.ok h3 {{ color:var(--fc); }}
.rem ul {{ margin:.35rem 0; padding-left:1.2rem; }}
.rem li {{ margin:.25rem 0; line-height:1.35; }}
.kind {{
  display:inline-block; font-size:.7rem; text-transform:uppercase;
  letter-spacing:.06em; padding:.15rem .4rem; border-radius:3px; margin-bottom:.5rem;
}}
.kind-inject {{ background:#0d2a4a; color:var(--inj); }}
.kind-phase {{ background:#241f45; color:var(--ph); }}
.kind-verdict {{ background:#1a2e24; color:var(--fc); }}
.kind-verdict.sg {{ background:#3a1520; color:var(--sg); }}
.kind-verdict.uv {{ background:#3a3010; color:var(--uv); }}
.kind-observation,.kind-summary {{ background:#1a2030; color:var(--muted); }}
.big {{ font-size:1.05rem; line-height:1.45; margin:.4rem 0; }}
.meter {{
  height:8px; background:#1a2030; border-radius:99px; overflow:hidden; margin:.75rem 0 0;
}}
.meter > i {{
  display:block; height:100%; width:0%; background:linear-gradient(90deg,var(--inj),var(--ph));
}}
.list {{
  max-height:calc(100vh - 10rem); overflow:auto; border:1px solid var(--line);
  border-radius:8px;
}}
.row {{
  padding:.55rem .7rem; border-bottom:1px solid var(--line); cursor:pointer;
  display:grid; grid-template-columns:2.5rem 1fr; gap:.5rem; align-items:start;
}}
.row:hover {{ background:#152033; }}
.row.cur {{ background:#1a2a3d; outline:1px solid #356; }}
.row .ix {{ color:var(--muted); }}
.dot {{
  display:inline-block; width:.55rem; height:.55rem; border-radius:50%;
  margin-right:.35rem; vertical-align:middle;
}}
.dot-fc {{ background:var(--fc); }} .dot-sg {{ background:var(--sg); }}
.dot-uv {{ background:var(--uv); }} .dot-inj {{ background:var(--inj); }}
.dot-ph {{ background:var(--ph); }}
footer {{ padding:1rem 1.5rem; border-top:1px solid var(--line); color:var(--muted); font-size:.8rem; }}
</style>
</head>
<body>
<header>
  <h1>{html.escape(title)}</h1>
  <p class="muted">{html.escape(blurb)}</p>
  <p>
    <span class="badge">ready=false</span>
    <span class="muted">events={n} · experiment <code>{exp or "—"}</code> · faultline {html.escape(__version__)}</span>
  </p>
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
    <input type="range" id="scrub" min="0" max="{max(0, n - 1)}" value="0" {'disabled' if n == 0 else ''}/>
    <div class="meter"><i id="meter"></i></div>
    <div class="stage" id="stage">
      <div class="muted">No events — nothing to replay.</div>
    </div>
    <p class="muted" id="hint">Keys: Space play/pause · ← → step · Home/End</p>
  </section>
  <section class="panel">
    <h2 class="muted" style="margin-top:0;font-size:.9rem;">Timeline</h2>
    <div class="list" id="list"></div>
  </section>
</div>
<footer>Honesty Monitor · offline HTML · no telemetry · never PASS · not soak</footer>
<script id="timeline-data" type="application/json">{payload_safe}</script>
<script>
(function () {{
  const events = JSON.parse(document.getElementById("timeline-data").textContent || "[]");
  const stage = document.getElementById("stage");
  const list = document.getElementById("list");
  const scrub = document.getElementById("scrub");
  const meter = document.getElementById("meter");
  const btnPlay = document.getElementById("btnPlay");
  const speedEl = document.getElementById("speed");
  let idx = 0;
  let playing = false;
  let timer = null;

  function verdictClass(v) {{
    if (v === "SILENT_GREEN") return "sg";
    if (v === "UNVERIFIABLE" || v === "UNTESTED") return "uv";
    return "";
  }}
  function dotClass(e) {{
    if (e.verdict === "SILENT_GREEN") return "dot-sg";
    if (e.verdict === "FAIL_CLOSED") return "dot-fc";
    if (e.verdict === "UNVERIFIABLE" || e.verdict === "UNTESTED") return "dot-uv";
    if (e.kind === "inject") return "dot-inj";
    if (e.kind === "phase") return "dot-ph";
    return "dot-inj";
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
    const pct = events.length <= 1 ? 100 : (idx / (events.length - 1)) * 100;
    meter.style.width = pct + "%";
    const e = events[idx];
    const vc = verdictClass(e.verdict || "");
    const kclass = "kind-" + (e.kind || "observation") + (e.kind === "verdict" && vc ? " " + vc : "");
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
      <div class="muted">t=${{e.t_ms}}ms · source=${{escapeHtml(e.source || "")}}
        ${{e.fault_kind ? " · fault=" + escapeHtml(e.fault_kind) : ""}}
        ${{e.verdict ? " · verdict=" + escapeHtml(e.verdict) : ""}}
        ${{e.target ? " · target=" + escapeHtml(e.target) : ""}}</div>
      <p>${{escapeHtml(e.detail || "")}}</p>
      ${{remHtml}}`;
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
  show(0);
}})();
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
