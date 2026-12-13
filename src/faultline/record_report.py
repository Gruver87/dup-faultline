"""Offline report from MCP proxy JSONL (mcp-chaos record→report spirit).

Anti-PASS HTML: holes and fault kinds only. ready=false.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

from faultline import __version__
from faultline.vocab import READY_ALWAYS_FALSE


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rows.append(json.loads(line))
    return rows


def summarize_record(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    kinds = Counter(str(r.get("fault_kind") or "none") for r in rows)
    forwarded = sum(1 for r in rows if r.get("upstream_forwarded") is True)
    dropped = sum(
        1
        for r in rows
        if r.get("response_emitted") is False
        or str(r.get("fault_kind") or "") in ("drop", "timeout", "drop_request")
    )
    before = sum(1 for r in rows if "BEFORE_UPSTREAM" in str(r.get("note") or ""))
    return {
        "schema": "faultline.record_summary.v1",
        "events": len(rows),
        "by_fault_kind": dict(kinds),
        "forwarded": forwarded,
        "dropped_or_unemitted": dropped,
        "before_upstream": before,
        "ready": READY_ALWAYS_FALSE,
        "note": "Record summary — never PASS / never soak.",
    }


def export_record_html(rows: List[Dict[str, Any]], *, lang: str = "en") -> str:
    summary = summarize_record(rows)
    title = "Faultline · MCP record (not passed)"
    blurb = (
        "This is not a passed report. It is a ledger of injected honesty faults."
        if not lang.startswith("ru")
        else "Это не отчёт passed. Это журнал инъекций честности."
    )
    kind_rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>"
        for k, v in sorted(summary["by_fault_kind"].items())
    )
    event_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(r.get('method') or ''))}</td>"
        f"<td>{html.escape(str(r.get('fault_kind') or ''))}</td>"
        f"<td>{'Y' if r.get('upstream_forwarded') else 'N'}</td>"
        f"<td>{'Y' if r.get('response_emitted') else 'N'}</td>"
        f"<td>{html.escape(str(r.get('note') or '')[:120])}</td>"
        "</tr>"
        for r in rows[:500]
    )
    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang[:2])}">
<head>
<meta charset="utf-8"/>
<title>{html.escape(title)}</title>
<style>
body{{font-family:ui-monospace,Consolas,monospace;background:#0b0f14;color:#e8eef7;margin:2rem;}}
h1{{font-size:1.4rem;}} .muted{{color:#8b9bb4;}} table{{border-collapse:collapse;width:100%;margin:1rem 0;}}
td,th{{border:1px solid #243044;padding:.35rem .5rem;text-align:left;}} th{{background:#152033;}}
.badge{{display:inline-block;padding:.15rem .5rem;background:#3a1520;color:#ff8fa3;border-radius:4px;}}
</style>
</head>
<body>
<h1>{html.escape(title)}</h1>
<p class="muted">{html.escape(blurb)}</p>
<p><span class="badge">ready=false</span> · events={summary['events']} ·
dropped={summary['dropped_or_unemitted']} · before_upstream={summary['before_upstream']}</p>
<h2>Fault kinds</h2>
<table><tr><th>kind</th><th>count</th></tr>{kind_rows}</table>
<h2>Events (cap 500)</h2>
<table><tr><th>method</th><th>fault</th><th>fwd</th><th>emitted</th><th>note</th></tr>
{event_rows}
</table>
<p class="muted">faultline {html.escape(__version__)} · never PASS · not soak</p>
</body></html>
"""


def write_record_report(
    record_path: Path,
    out_dir: Path,
    *,
    lang: str = "en",
) -> Dict[str, Any]:
    from faultline.redact import redact_rows

    raw_rows = load_jsonl(record_path)
    rows = redact_rows(raw_rows)
    summary = summarize_record(rows)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "record.html"
    sum_path = out_dir / "summary.json"
    redacted_path = out_dir / "record.redacted.jsonl"
    html_path.write_text(export_record_html(rows, lang=lang), encoding="utf-8")
    sum_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    with redacted_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "events": len(rows),
        "paths": {
            "html": str(html_path),
            "summary": str(sum_path),
            "redacted_jsonl": str(redacted_path),
        },
        "summary": summary,
        "note": "Record report written — redacted. Not PASS.",
    }
