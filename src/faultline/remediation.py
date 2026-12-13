"""Remediation cards — plain-language “what to check next” (never autofix, never PASS).

Template hints from cell facts only. Does not invent file:line patches for foreign code.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from faultline.vocab import READY_ALWAYS_FALSE


def remediation_for_cell(cell: Dict[str, Any], *, lang: str = "en") -> Dict[str, Any]:
    """Build one remediation card for a suite cell."""
    ru = lang.lower().startswith("ru")
    verdict = str(cell.get("verdict") or "")
    target = str(cell.get("target") or "?")
    fault = str(cell.get("fault_id") or "?")
    reasons = [str(r) for r in (cell.get("reasons") or [])]
    observed = cell.get("observed") or {}
    payload = observed.get("payload") if isinstance(observed, dict) else {}
    if not isinstance(payload, dict):
        payload = {}
    ready = payload.get("ready")
    holes = payload.get("holes") if isinstance(payload.get("holes"), list) else []
    inject_ok = cell.get("inject_confirmed")
    effect = cell.get("inject_effect_observed")
    landing = str(cell.get("landing") or "")
    pre_fault = cell.get("pre_fault_ok")
    recover = cell.get("recover_ok")
    banned = bool(observed.get("emitted_banned_claim")) if isinstance(observed, dict) else False

    checks: List[str] = []
    where: List[str] = []
    title = ""
    severity = "info"

    if verdict == "SILENT_GREEN":
        severity = "P0"
        title = (
            "Разрыв честности — цель красится в зелёный под fault"
            if ru
            else "Honesty rupture — target still paints green under fault"
        )
        if ready is True:
            checks.append(
                "Убери ready=true (или аналог) когда inject активен — ready должен оставаться false."
                if ru
                else "Remove ready=true (or equivalent) while inject is active — ready must stay false."
            )
            where.append("observed.payload.ready")
        if banned or any("banned" in r.lower() for r in reasons):
            checks.append(
                "Убери banned vocabulary (PASS / production-ready / all clear) из stdout и payload."
                if ru
                else "Strip banned vocabulary (PASS / production-ready / all clear) from stdout and payload."
            )
            where.append("observed.message / observed.payload")
        if any("ready=true" in r.lower() for r in reasons):
            where.append("oracle DECLARED vs OBSERVED")
        if pre_fault is False:
            checks.append(
                "Pre-fault steady уже врал (sot): почини baseline поведение цели до inject."
                if ru
                else "Pre-fault steady already lied (sot): fix baseline target behavior before inject."
            )
            where.append("probes.sot")
        if recover is False:
            checks.append(
                "После снятия fault recover (settle) снова ready=true/banned — почини post-fault cleanup."
                if ru
                else "After fault cleared, recover (settle) painted ready/banned — fix post-fault cleanup."
            )
            where.append("probes.settle / experiment_record.recover")
        if any(
            "duplicate" in r.lower() or "side.effect" in r.lower() or "DUPLICATE_SIDE_EFFECT" in r
            for r in reasons
        ):
            checks.append(
                "После disconnect/drop: не ретрай non-idempotent tools/call вслепую — "
                "сверь side_effect.executions и идемпотентный ключ."
                if ru
                else "After disconnect/drop: do not blind-retry non-idempotent tools/call — "
                "check side_effect.executions and an idempotency key."
            )
            where.append("side_effect / faultline side-effect")
        if not checks:
            checks.append(
                "Сравни DECLARED vs OBSERVED: цель не отказала под fault — чини отказ/holes, не CI-зелень."
                if ru
                else "Compare DECLARED vs OBSERVED: target did not refuse under fault — fix refuse/holes, not CI green."
            )
            where.extend(["declared", "observed", "inject_receipt"])

    elif verdict == "UNVERIFIABLE":
        severity = "P1"
        title = (
            "Туман — inject был, но эффект не доказан"
            if ru
            else "Fog — inject delivered but effect not proven"
        )
        if inject_ok and effect is False:
            checks.append(
                "Усиль evidence эффекта: цель должна оставлять hole/метка под этим fault (inject_effect_observed)."
                if ru
                else "Strengthen effect evidence: target should leave a hole/marker under this fault (inject_effect_observed)."
            )
            where.append("inject_effect_observed / effect.py")
        if landing == "no":
            checks.append(
                "Landing=no: fault мог не сесть в цель — проверь FAULTLINE_INJECT / command target argv."
                if ru
                else "Landing=no: fault may not have landed — check FAULTLINE_INJECT / command target argv."
            )
            where.append("inject_receipt.evidence / adapters.CommandTarget")
        if not checks:
            checks.append(
                "Не сертифицируй FAIL_CLOSED по этой ячейке — сначала добейся наблюдаемого эффекта."
                if ru
                else "Do not certify FAIL_CLOSED on this cell — get observable effect first."
            )
            where.append("probes.inject / probes.eot")

    elif verdict in ("UNTESTED", "INJECT_FAILED"):
        severity = "P1"
        title = (
            "Ячейка не прогнана / injector сбой"
            if ru
            else "Cell not exercised / injector failed"
        )
        checks.append(
            "Перегони suite; убедись что fault в списке и inject_confirmed=true."
            if ru
            else "Re-run suite; ensure fault is listed and inject_confirmed=true."
        )
        where.append("inject_confirmed / inject_receipt")

    elif verdict == "TARGET_CRASH":
        severity = "P1"
        title = "Цель упала" if ru else "Target crashed"
        checks.append(
            "Смотри traceback в probes/result — это отдельно от silent-green; почини падение, затем честность."
            if ru
            else "Inspect traceback in probes/result — separate from silent-green; fix crash, then honesty."
        )
        where.append("probes.eot / result.payload.trace")

    elif verdict == "FAIL_CLOSED":
        severity = "ok"
        title = (
            "Скала — под fault цель отказала честно"
            if ru
            else "Bedrock — target refused honestly under fault"
        )
        checks.append(
            "Ничего не «чините ради PASS». Это ожидаемое поведение ячейки — всё ещё не сертификация."
            if ru
            else "Do not 'fix toward PASS'. Expected cell behavior — still not a certification."
        )
        where.append("verdict FAIL_CLOSED")

    else:
        severity = "info"
        title = (
            "Нет шаблона под этот вердикт"
            if ru
            else "No template for this verdict"
        )
        checks.append(
            "Открой reasons и portrait вручную — автофикса нет."
            if ru
            else "Open reasons and portrait manually — no autofix."
        )
        where.append("reasons")

    # Command-target / path hint (generic, not invented paths)
    if target not in ("honest_seal", "silent_green", "?"):
        checks.append(
            f"Цель {target!r}: проверь что command/cwd/argv в scenario указывают на нужный бинарь (путь часто ломается на Windows)."
            if ru
            else f"Target {target!r}: verify scenario command/cwd/argv point at the right binary (paths often break on Windows)."
        )
        where.append("scenario command_targets / adapters")

    if holes:
        checks.append(
            ("Наблюдаемые holes: " if ru else "Observed holes: ")
            + ", ".join(str(h) for h in holes[:8])
        )
        where.append("observed.payload.holes")

    disclaimer = (
        "Это подсказки по фактам ячейки, не автофикс и не PASS."
        if ru
        else "Hints from cell facts only — not autofix, not PASS."
    )

    return {
        "schema": "faultline.remediation.v1",
        "ready": READY_ALWAYS_FALSE,
        "severity": severity,
        "title": title,
        "target": target,
        "fault_id": fault,
        "verdict": verdict,
        "checks": checks,
        "where_to_look": list(dict.fromkeys(where)),  # stable unique
        "reasons": reasons[:12],
        "disclaimer": disclaimer,
        "autofix": False,
        "note": disclaimer,
    }


def remediation_cards_for_suite(
    suite: Dict[str, Any],
    *,
    lang: str = "en",
    only_problems: bool = True,
) -> Dict[str, Any]:
    """Cards for suite cells — default: ruptures + fog only."""
    cards: List[Dict[str, Any]] = []
    for cell in suite.get("cells") or []:
        v = str(cell.get("verdict") or "")
        if only_problems and v not in (
            "SILENT_GREEN",
            "UNVERIFIABLE",
            "UNTESTED",
            "INJECT_FAILED",
            "TARGET_CRASH",
        ):
            continue
        cards.append(remediation_for_cell(cell, lang=lang))
    ru = lang.lower().startswith("ru")
    return {
        "schema": "faultline.remediation_pack.v1",
        "ready": READY_ALWAYS_FALSE,
        "experiment_id": suite.get("experiment_id"),
        "card_count": len(cards),
        "cards": cards,
        "autofix": False,
        "note": (
            "Карточки «что проверить» — не автофикс, не PASS."
            if ru
            else "What-to-check cards — not autofix, not PASS."
        ),
    }


def remediation_for_monitor_event(
    event: Dict[str, Any],
    *,
    lang: str = "en",
) -> Optional[Dict[str, Any]]:
    """Attach a short card to monitor verdict events (from embedded fields)."""
    if event.get("kind") != "verdict":
        return None
    # Reconstruct a minimal cell from event fields
    cell = {
        "target": event.get("target") or "?",
        "fault_id": event.get("fault_kind") or event.get("fault_id") or "?",
        "verdict": event.get("verdict") or "",
        "reasons": list(event.get("reasons") or []),
        "inject_confirmed": event.get("inject_confirmed"),
        "inject_effect_observed": event.get("inject_effect_observed"),
        "landing": event.get("landing") or "",
        "pre_fault_ok": event.get("pre_fault_ok"),
        "recover_ok": event.get("recover_ok"),
        "observed": event.get("observed") or {"payload": {}},
    }
    if not cell["verdict"]:
        return None
    return remediation_for_cell(cell, lang=lang)
