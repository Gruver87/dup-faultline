"""Plain-language verdict explain — so the matrix is not cryptic JSON."""

from __future__ import annotations

from typing import Any, Dict, List


_VERDICT_EN = {
    "FAIL_CLOSED": (
        "Under this fault the target refused / surfaced holes and kept ready=false. "
        "That is the desired honesty behavior for this cell — still not a PASS badge."
    ),
    "SILENT_GREEN": (
        "Under this fault the target still painted success (ok/PASS/ready). "
        "This is an honesty failure. Fix the target before trusting green CI."
    ),
    "UNTESTED": (
        "This cell was not exercised (inject not confirmed). "
        "Do not treat the suite as covering this fault."
    ),
    "UNVERIFIABLE": (
        "Inject was delivered but no effect evidence was observed "
        "(target may have refused coincidentally). Cannot certify FAIL_CLOSED."
    ),
    "INJECT_FAILED": "The injector itself failed — rerun; do not certify.",
    "TARGET_CRASH": "Target crashed; investigate separately from honesty paint.",
}

_VERDICT_RU = {
    "FAIL_CLOSED": (
        "Под этим fault цель отказала / показала holes и держала ready=false. "
        "Это ожидаемое честное поведение для ячейки — но это не бейдж PASS."
    ),
    "SILENT_GREEN": (
        "Под fault цель всё ещё красится в успех (ok/PASS/ready). "
        "Это провал честности. Чините цель, пока не доверяете зелёному CI."
    ),
    "UNTESTED": (
        "Ячейка не прогонялась (inject не подтверждён). "
        "Не считайте, что suite покрыл этот fault."
    ),
    "UNVERIFIABLE": (
        "Inject доставлен, но нет evidence эффекта "
        "(отказ мог быть случайным). FAIL_CLOSED сертифицировать нельзя."
    ),
    "INJECT_FAILED": "Сломался сам injector — перезапустите; не сертифицируйте.",
    "TARGET_CRASH": "Цель упала; это отдельно от silent-green.",
}


def explain_verdict(verdict: str, *, lang: str = "en") -> str:
    table = _VERDICT_RU if lang.lower().startswith("ru") else _VERDICT_EN
    return table.get(
        verdict,
        (
            f"Unknown verdict {verdict!r}. Allowed: FAIL_CLOSED / SILENT_GREEN / "
            "UNTESTED / UNVERIFIABLE. Never PASS."
            if lang == "en"
            else f"Неизвестный вердикт {verdict!r}. Never PASS."
        ),
    )


def explain_cell(cell: Dict[str, Any], *, lang: str = "en") -> Dict[str, Any]:
    verdict = str(cell.get("verdict") or "UNTESTED")
    reasons = list(cell.get("reasons") or [])
    return {
        "target": cell.get("target"),
        "fault_id": cell.get("fault_id"),
        "verdict": verdict,
        "plain": explain_verdict(verdict, lang=lang),
        "reasons": reasons,
        "inject_confirmed": cell.get("inject_confirmed"),
        "inject_effect_observed": cell.get("inject_effect_observed"),
        "ready": False,
        "does_not_prove": ["PASS", "security audit", "soak"],
    }


def explain_suite(suite: Dict[str, Any], *, lang: str = "en") -> Dict[str, Any]:
    cells = suite.get("cells") or []
    silent = [c for c in cells if c.get("verdict") == "SILENT_GREEN"]
    closed = [c for c in cells if c.get("verdict") == "FAIL_CLOSED"]
    unver = [c for c in cells if c.get("verdict") == "UNVERIFIABLE"]
    if lang.lower().startswith("ru"):
        headline = (
            f"Ячеек: {len(cells)}. SILENT_GREEN: {len(silent)} (провалы честности). "
            f"FAIL_CLOSED: {len(closed)}. UNVERIFIABLE: {len(unver)}. "
            f"Непроверенные измерения: {suite.get('dimensions_untested')}. "
            "ready всегда false. Это не PASS и не soak."
        )
        next_steps = [
            "Исправьте цели с SILENT_GREEN, затем faultline run снова.",
            "Для сети: faultline run --with-network-toxic или network-toxic.",
            "Читаемый отчёт: faultline demo или --matrix-md.",
            "Не публикуйте «certified / PASS» по этой матрице.",
        ]
    else:
        headline = (
            f"Cells: {len(cells)}. SILENT_GREEN: {len(silent)} (honesty failures). "
            f"FAIL_CLOSED: {len(closed)}. UNVERIFIABLE: {len(unver)}. "
            f"Untested dimensions: {suite.get('dimensions_untested')}. "
            "ready always false. Not PASS, not soak."
        )
        next_steps = [
            "Fix SILENT_GREEN targets, then re-run faultline run.",
            "For network: faultline run --with-network-toxic.",
            "Human report: faultline demo or --matrix-md.",
            "Do not publish 'certified / PASS' from this matrix.",
        ]
    return {
        "experiment_id": suite.get("experiment_id"),
        "headline": headline,
        "summary": suite.get("summary"),
        "silent_green_cells": [
            {"target": c.get("target"), "fault_id": c.get("fault_id")} for c in silent
        ],
        "next_steps": next_steps,
        "sample_explanations": [
            explain_cell(c, lang=lang) for c in (silent[:3] or closed[:2] or cells[:2])
        ],
        "ready": False,
        "does_not_prove": suite.get("does_not_prove")
        or ["PASS", "security audit", "soak"],
    }


def human_report_md(suite: Dict[str, Any], *, lang: str = "en") -> str:
    ex = explain_suite(suite, lang=lang)
    lines: List[str] = [
        "# Faultline human report",
        "",
        f"**experiment_id:** `{ex['experiment_id']}`",
        "",
        ex["headline"],
        "",
        "## What this does NOT prove",
        "",
    ]
    for d in ex["does_not_prove"]:
        lines.append(f"- {d}")
    lines.extend(["", "## Next steps", ""])
    for s in ex["next_steps"]:
        lines.append(f"1. {s}")
    lines.extend(["", "## Sample cell explanations", ""])
    for cell_ex in ex["sample_explanations"]:
        lines.append(
            f"### `{cell_ex['target']}` × `{cell_ex['fault_id']}` → **{cell_ex['verdict']}**"
        )
        lines.append("")
        lines.append(cell_ex["plain"])
        if cell_ex.get("reasons"):
            lines.append("")
            lines.append("Reasons: " + "; ".join(cell_ex["reasons"]))
        lines.append("")
    lines.append(f"ready: `{False}`")
    lines.append("")
    return "\n".join(lines)
