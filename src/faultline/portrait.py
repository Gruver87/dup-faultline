"""Honesty Seismograph / Portrait — Faultline's unique product face.

Peers ship green 'passed' HTML. We ship a residual-hole portrait:
seismograph of cells, signature of holes, never a PASS badge.
Self-contained HTML (litmus-report spirit, DUP invert).
"""

from __future__ import annotations

import html
import json
import time
from pathlib import Path
from typing import Any, Dict, List

from faultline import __version__
from faultline.hash_hotpath import sha256_canonical
from faultline.vocab import READY_ALWAYS_FALSE


GLYPH = {
    "FAIL_CLOSED": "▓",  # bedrock — held
    "SILENT_GREEN": "█",  # rupture — lie
    "UNVERIFIABLE": "░",  # fog
    "UNTESTED": "·",
    "INJECT_FAILED": "✕",
    "TARGET_CRASH": "⚡",
}


def phase_ribbon(suite: Dict[str, Any]) -> str:
    """Per-cell probe phase strip — sot·inject·eot·settle (our timeline face)."""
    lines = ["PHASE RIBBON (sot→inject→eot→settle)", ""]
    for c in suite.get("cells") or []:
        probes = c.get("probes") or {}
        marks = []
        for ph in ("sot", "inject", "eot", "settle"):
            if ph in probes and "error" not in (probes.get(ph) or {}):
                marks.append(ph[0].upper())  # S I E T
            elif ph in probes:
                marks.append("x")
            else:
                marks.append("-")
        ver = c.get("verdict") or "?"
        g = GLYPH.get(str(ver), "?")
        lines.append(
            f"{g} {c.get('target')}×{c.get('fault_id')}: "
            f"[{''.join(marks)}] {ver}"
        )
    lines.append("marks: S=sot I=inject E=eot T=settle -=missing x=error")
    return "\n".join(lines) + "\n"


def seismograph(suite: Dict[str, Any]) -> str:
    """ASCII honesty seismograph — unique glanceable face."""
    matrix: Dict[str, Dict[str, str]] = suite.get("matrix") or {}
    faults: List[str] = list(suite.get("faults") or [])
    if not faults and matrix:
        faults = sorted({f for row in matrix.values() for f in row})
    targets = sorted(matrix.keys())
    if not targets:
        return "(empty matrix — nothing to read)\n"

    # Header
    lines = [
        "FAULTLINE HONESTY SEISMOGRAPH",
        f"experiment {suite.get('experiment_id')}  ready={READY_ALWAYS_FALSE}",
        "legend: ▓ fail-closed  █ silent-green  ░ unverifiable  · untested",
        "",
    ]
    # Column labels (short)
    short = [_short(f, 6) for f in faults]
    pad_t = max((len(t) for t in targets), default=8)
    lines.append(" " * (pad_t + 1) + " ".join(f"{s:>6}" for s in short))
    for t in targets:
        row = matrix.get(t) or {}
        cells = []
        for f in faults:
            v = row.get(f, "UNTESTED")
            cells.append(f"{GLYPH.get(v, '?') * 2:>6}")
        lines.append(f"{t:<{pad_t}} " + " ".join(cells))
    lines.append("")
    silent = int((suite.get("summary") or {}).get("silent_green") or 0)
    lines.append(
        f"ruptures(SILENT_GREEN)={silent}  "
        f"untested_dims={suite.get('dimensions_untested')}  "
        "NEVER PASS"
    )
    lines.append("")
    lines.append(phase_ribbon(suite).rstrip())
    return "\n".join(lines) + "\n"


def build_signature(suite: Dict[str, Any]) -> Dict[str, Any]:
    """Compact machine signature of residual honesty posture — not a score %."""
    cells = suite.get("cells") or []
    ruptures = [
        {"target": c.get("target"), "fault_id": c.get("fault_id"), "verdict": c.get("verdict")}
        for c in cells
        if c.get("verdict") == "SILENT_GREEN"
    ]
    fog = [
        {"target": c.get("target"), "fault_id": c.get("fault_id"), "verdict": c.get("verdict")}
        for c in cells
        if c.get("verdict") in ("UNVERIFIABLE", "UNTESTED")
    ]
    residual_holes: List[str] = []
    for c in cells:
        if c.get("verdict") == "SILENT_GREEN":
            residual_holes.append(
                f"SILENT_GREEN:{c.get('target')}×{c.get('fault_id')}"
            )
    for d in suite.get("dimensions_untested") or []:
        residual_holes.append(f"UNTESTED_DIMENSION:{d}")

    body = {
        "schema": "faultline.signature.v1",
        "product": "dup-faultline",
        "face": "honesty_seismograph",
        "version": __version__,
        "experiment_id": suite.get("experiment_id"),
        "at_ms": int(time.time() * 1000),
        "ready": READY_ALWAYS_FALSE,
        "rupture_count": len(ruptures),
        "bedrock_count": sum(1 for c in cells if c.get("verdict") == "FAIL_CLOSED"),
        "fog_count": len(fog),
        "ruptures": ruptures,
        "residual_holes": residual_holes,
        "dimensions_untested": list(suite.get("dimensions_untested") or []),
        "does_not_prove": list(
            suite.get("does_not_prove")
            or ["PASS", "security audit", "soak", "production-ready"]
        ),
        "note": "Signature digests residual honesty holes — never a PASS score.",
    }
    tip, backend = sha256_canonical(
        {
            "experiment_id": body["experiment_id"],
            "residual_holes": body["residual_holes"],
            "rupture_count": body["rupture_count"],
            "ready": False,
        }
    )
    body["signature_sha256"] = tip
    body["hash_backend"] = backend
    return body


def export_junit(suite: Dict[str, Any]) -> str:
    """JUnit where SILENT_GREEN = failure (CI gate). Never names a test PASS."""
    cells = suite.get("cells") or []
    failures = [c for c in cells if c.get("verdict") == "SILENT_GREEN"]
    suite_name = html.escape(str(suite.get("experiment_id") or "faultline-honesty"))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<testsuite name="{suite_name}" tests="{len(cells)}" '
        f'failures="{len(failures)}" errors="0" '
        f'skipped="{sum(1 for c in cells if c.get("verdict") in ("UNTESTED", "UNVERIFIABLE"))}">',
    ]
    for c in cells:
        tname = html.escape(f"{c.get('target')}::{c.get('fault_id')}")
        verdict = c.get("verdict")
        lines.append(f'  <testcase classname="faultline" name="{tname}">')
        if verdict == "SILENT_GREEN":
            reasons = html.escape("; ".join(c.get("reasons") or ["silent green"]))
            lines.append(
                f'    <failure type="SILENT_GREEN" message="honesty rupture">{reasons}</failure>'
            )
        elif verdict in ("UNTESTED", "UNVERIFIABLE"):
            lines.append(
                f'    <skipped message="{html.escape(str(verdict))}" />'
            )
        lines.append("  </testcase>")
    lines.append("</testsuite>")
    lines.append("<!-- Faultline JUnit: failure=SILENT_GREEN. Not PASS. ready=false. -->")
    return "\n".join(lines) + "\n"


def _gh_escape(text: str) -> str:
    """Escape GitHub workflow command payload (%, \\r, \\n, :)."""
    return (
        (text or "")
        .replace("%", "%25")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
        .replace(":", "%3A")
    )


def export_github_annotations(suite: Dict[str, Any]) -> str:
    """GitHub Actions workflow commands for PR annotations.

    SILENT_GREEN → ::error, UNVERIFIABLE/UNTESTED → ::warning.
    Banner states this is not PASS. Exit code is still caller's job.
    """
    cells = suite.get("cells") or []
    silent = [c for c in cells if c.get("verdict") == "SILENT_GREEN"]
    fog = [
        c
        for c in cells
        if c.get("verdict") in ("UNVERIFIABLE", "UNTESTED", "INJECT_FAILED")
    ]
    exp = str(suite.get("experiment_id") or "faultline")
    lines: List[str] = [
        (
            f"::notice title=Faultline honesty seismograph::"
            f"experiment={_gh_escape(exp)} silent_green={len(silent)} "
            f"fog={len(fog)} — not PASS, not soak, ready=false"
        ),
    ]
    for c in silent:
        name = f"{c.get('target')}×{c.get('fault_id')}"
        reasons = "; ".join(c.get("reasons") or ["silent green"])
        lines.append(
            f"::error title=SILENT_GREEN {_gh_escape(name)}::"
            f"{_gh_escape(reasons)}"
        )
    for c in fog:
        name = f"{c.get('target')}×{c.get('fault_id')}"
        verdict = str(c.get("verdict") or "UNVERIFIABLE")
        reasons = "; ".join(c.get("reasons") or [verdict])
        lines.append(
            f"::warning title={_gh_escape(verdict)} {_gh_escape(name)}::"
            f"{_gh_escape(reasons)}"
        )
    lines.append(
        "# Faultline GitHub annotations: error=SILENT_GREEN. Not PASS. ready=false."
    )
    return "\n".join(lines) + "\n"


def export_portrait_html(suite: Dict[str, Any], *, lang: str = "en") -> str:
    """Self-contained HTML portrait — offline, no CDN, anti-green-as-truth."""
    sig = build_signature(suite)
    seismo = seismograph(suite)
    ribbon = phase_ribbon(suite)
    summary = suite.get("summary") or {}
    title = "Faultline · Honesty Seismograph"
    if lang.startswith("ru"):
        blurb = (
            "Это не отчёт «passed». Это портрет остаточных дыр честности. "
            "█ = silent-green (разрыв). ▓ = fail-closed (скала). ready всегда false."
        )
        holes_h = "Остаточные дыры"
        refuse_h = "Чего это НЕ доказывает"
    else:
        blurb = (
            "This is not a 'passed' report. It is a portrait of residual honesty holes. "
            "█ = silent-green (rupture). ▓ = fail-closed (bedrock). ready always false."
        )
        holes_h = "Residual holes"
        refuse_h = "What this does NOT prove"

    matrix = suite.get("matrix") or {}
    faults = list(suite.get("faults") or [])
    targets = sorted(matrix.keys())

    def cell_class(v: str) -> str:
        return {
            "FAIL_CLOSED": "bedrock",
            "SILENT_GREEN": "rupture",
            "UNVERIFIABLE": "fog",
            "UNTESTED": "void",
        }.get(v, "void")

    rows_html = []
    for t in targets:
        tds = [f"<th>{html.escape(t)}</th>"]
        for f in faults:
            v = (matrix.get(t) or {}).get(f, "UNTESTED")
            tds.append(
                f'<td class="{cell_class(v)}" title="{html.escape(v)}">'
                f"{html.escape(GLYPH.get(v, '?'))}</td>"
            )
        rows_html.append("<tr>" + "".join(tds) + "</tr>")

    fault_ths = "".join(f"<th>{html.escape(_short(f, 10))}</th>" for f in faults)
    holes_li = "".join(
        f"<li><code>{html.escape(h)}</code></li>" for h in sig["residual_holes"]
    ) or "<li><em>none listed this run — still not PASS</em></li>"
    refuse_li = "".join(
        f"<li>{html.escape(str(x))}</li>" for x in sig["does_not_prove"]
    )

    css = """
:root { --bg:#12141a; --fg:#e8e6e1; --muted:#8a8790; --bedrock:#3d5a4c;
        --rupture:#c45c26; --fog:#5c5a66; --void:#2a2c34; --line:#2e313a; }
html[data-theme="light"] { --bg:#f3efe6; --fg:#1b1d22; --muted:#5c5860; --bedrock:#0d7a4a;
        --rupture:#c42348; --fog:#8a6200; --void:#fffdf8; --line:#d8d2c6; }
* { box-sizing: border-box; }
body { margin:0; font:15px/1.45 "Segoe UI", system-ui, sans-serif;
       background:var(--bg); color:var(--fg); }
header { padding:2rem 1.5rem 1rem; border-bottom:1px solid var(--line);
         background: linear-gradient(180deg, #1a1d26 0%, var(--bg) 100%); }
header h1 { margin:0 0 .4rem; font-size:1.55rem; letter-spacing:.04em;
            font-weight:650; }
header .tag { color:var(--rupture); font-weight:600; font-size:.85rem; }
header p { color:var(--muted); max-width:42rem; margin:.75rem 0 0; }
main { padding:1.25rem 1.5rem 3rem; max-width:960px; }
.stats { display:flex; flex-wrap:wrap; gap:1rem; margin:1rem 0 1.5rem; }
.stat { background:var(--void); border:1px solid var(--line); padding:.75rem 1rem;
        min-width:7rem; }
.stat b { display:block; font-size:1.4rem; }
.stat.r b { color:var(--rupture); }
.stat.b b { color:#7dba9a; }
.stat span { color:var(--muted); font-size:.75rem; text-transform:uppercase; }
pre.seismo { background:#0c0e12; border:1px solid var(--line); padding:1rem;
             overflow:auto; font:12px/1.35 ui-monospace, Consolas, monospace;
             color:#c8c4bc; }
table.matrix { border-collapse:collapse; width:100%; margin:1rem 0; }
table.matrix th, table.matrix td { border:1px solid var(--line); padding:.45rem .55rem;
                                   text-align:center; }
table.matrix th { background:#1a1d26; font-weight:600; font-size:.8rem; }
td.bedrock { background:var(--bedrock); color:#d5efe3; font-size:1.1rem; }
td.rupture { background:var(--rupture); color:#fff5ef; font-size:1.1rem;
             animation: pulse 2.8s ease-in-out infinite; }
td.fog { background:var(--fog); color:#ddd; }
td.void { background:var(--void); color:var(--muted); }
@keyframes pulse { 0%,100%{filter:brightness(1)} 50%{filter:brightness(1.12)} }
section h2 { font-size:1rem; margin:1.75rem 0 .5rem; letter-spacing:.06em;
             text-transform:uppercase; color:var(--muted); }
footer { margin-top:2rem; padding-top:1rem; border-top:1px solid var(--line);
         color:var(--muted); font-size:.8rem; }
code { background:#0c0e12; padding:.1rem .35rem; border-radius:2px; }
ul { padding-left:1.2rem; }
"""

    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang[:2])}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<meta name="faultline-ready" content="false"/>
<meta name="faultline-never" content="PASS"/>
<title>{html.escape(title)}</title>
<style>{css}</style>
</head>
<body>
<header>
  <div class="tag">DUP LABS · NEVER PASS</div>
  <h1>{html.escape(title)}</h1>
  <p>{html.escape(blurb)}</p>
</header>
<main>
  <div class="stats">
    <div class="stat r"><b>{sig['rupture_count']}</b><span>ruptures</span></div>
    <div class="stat b"><b>{sig['bedrock_count']}</b><span>bedrock</span></div>
    <div class="stat"><b>{sig['fog_count']}</b><span>fog</span></div>
    <div class="stat"><b>{html.escape(str(summary.get('certification') or '—'))}</b><span>cert label</span></div>
  </div>

  <section>
    <h2>Seismograph</h2>
    <pre class="seismo">{html.escape(seismo)}</pre>
  </section>

  <section>
    <h2>Phase ribbon</h2>
    <pre class="seismo">{html.escape(ribbon)}</pre>
  </section>

  <section>
    <h2>Matrix</h2>
    <table class="matrix">
      <thead><tr><th>target</th>{fault_ths}</tr></thead>
      <tbody>
        {''.join(rows_html)}
      </tbody>
    </table>
  </section>

  <section>
    <h2>{html.escape(holes_h)}</h2>
    <ul>{holes_li}</ul>
  </section>

  <section>
    <h2>{html.escape(refuse_h)}</h2>
    <ul>{refuse_li}</ul>
  </section>

  <footer>
    experiment <code>{html.escape(str(sig.get('experiment_id')))}</code> ·
    signature <code>{html.escape(str(sig.get('signature_sha256', ''))[:16])}…</code> ·
    faultline {html.escape(__version__)} · ready=<code>false</code> ·
    offline HTML · no telemetry
  </footer>
</main>
<script>
(function(){{
  try {{
    var t = new URLSearchParams(location.search).get("theme");
    if (t === "light" || t === "dark") document.documentElement.setAttribute("data-theme", t);
  }} catch (e) {{}}
}})();
</script>
</body>
</html>
"""


def write_portrait(
    suite: Dict[str, Any],
    out_dir: Path,
    *,
    lang: str = "en",
    junit: bool = True,
) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sig = build_signature(suite)
    seismo = seismograph(suite)
    ribbon = phase_ribbon(suite)
    html_doc = export_portrait_html(suite, lang=lang)
    (out_dir / "signature.json").write_text(
        json.dumps(sig, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out_dir / "seismograph.txt").write_text(seismo, encoding="utf-8")
    (out_dir / "phase_ribbon.txt").write_text(ribbon, encoding="utf-8")
    (out_dir / "portrait.html").write_text(html_doc, encoding="utf-8")
    paths = {
        "signature": str(out_dir / "signature.json"),
        "seismograph": str(out_dir / "seismograph.txt"),
        "phase_ribbon": str(out_dir / "phase_ribbon.txt"),
        "portrait_html": str(out_dir / "portrait.html"),
    }
    if junit:
        (out_dir / "honesty.junit.xml").write_text(export_junit(suite), encoding="utf-8")
        paths["junit"] = str(out_dir / "honesty.junit.xml")
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "face": "honesty_seismograph",
        "out_dir": str(out_dir),
        "paths": paths,
        "signature_sha256": sig.get("signature_sha256"),
        "rupture_count": sig.get("rupture_count"),
        "residual_holes": sig.get("residual_holes"),
        "note": "Portrait written — not PASS, not soak, not audit.",
    }


def _short(s: str, n: int) -> str:
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"
