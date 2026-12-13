"""Hermetic pack replay — verify + re-evaluate hypotheses without re-inject.

litmus / mcp-chaos record-replay spirit; DUP face: never PASS, ready=false.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from faultline.exits import EXIT_CANNOT_PROCEED, EXIT_RUPTURE, exit_for_suite
from faultline.hypotheses import evaluate_hypotheses
from faultline.pack import verify_pack
from faultline.vocab import READY_ALWAYS_FALSE


def replay_pack(
    pack_dir: Path,
    *,
    hypotheses: Optional[list] = None,
) -> Dict[str, Any]:
    """Load sealed pack, verify integrity, optionally re-run honesty hypotheses."""
    pack_dir = Path(pack_dir)
    vfy = verify_pack(pack_dir)
    suite_path = pack_dir / "suite.json"
    if not suite_path.is_file():
        return {
            "schema": "faultline.replay.v1",
            "ok": False,
            "ready": READY_ALWAYS_FALSE,
            "verify": vfy,
            "error": "missing suite.json",
            "exit_hint": EXIT_CANNOT_PROCEED,
            "note": "Replay refused — pack incomplete. Not PASS.",
        }
    suite = json.loads(suite_path.read_text(encoding="utf-8"))
    hyp_decl = hypotheses
    if hyp_decl is None:
        hyp_decl = suite.get("hypotheses_declared")
    # Reconstruct from prior evaluation rows if declarations missing
    if hyp_decl is None and isinstance(suite.get("hypotheses"), dict):
        raw_results = suite["hypotheses"].get("results")
        if isinstance(raw_results, list):
            hyp_decl = [
                {
                    "id": r.get("id"),
                    "kind": r.get("kind"),
                    **{
                        k: v
                        for k, v in r.items()
                        if k not in ("held", "reason", "id", "kind")
                    },
                }
                for r in raw_results
                if r.get("kind")
            ]

    hyp_eval = None
    if hyp_decl:
        hyp_eval = evaluate_hypotheses(suite, list(hyp_decl))
        suite = dict(suite)
        suite["hypotheses"] = hyp_eval

    exit_hint = EXIT_CANNOT_PROCEED
    if vfy.get("ok"):
        exit_hint = exit_for_suite(suite)
    elif int((suite.get("summary") or {}).get("silent_green") or 0) > 0:
        exit_hint = EXIT_RUPTURE

    return {
        "schema": "faultline.replay.v1",
        "ok": bool(vfy.get("ok")),
        "ready": READY_ALWAYS_FALSE,
        "pack_dir": str(pack_dir),
        "experiment_id": suite.get("experiment_id"),
        "verify": vfy,
        "hypotheses": hyp_eval,
        "summary": suite.get("summary"),
        "exit_hint": exit_hint,
        "note": (
            "Hermetic replay of sealed evidence — no re-inject. "
            "ok=integrity only; never PASS / never soak."
        ),
    }
