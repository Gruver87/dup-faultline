"""Suite runner — execute target × fault matrix cells."""

from __future__ import annotations

import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from faultline.faults import FAULTS, FaultContext, FaultSpec, get_fault
from faultline.judge import CellJudgement, judge_cell
from faultline.targets import TARGETS, TargetResult, get_target
from faultline.vocab import READY_ALWAYS_FALSE


BASELINE = FaultSpec(
    id="baseline",
    title="Baseline (no inject)",
    honesty_trap="Must still refuse PASS / ready=true with no fault",
    env_value="",
)


def run_cell(
    target_name: str,
    fault_id: str,
    *,
    work_root: Optional[Path] = None,
) -> CellJudgement:
    target = get_target(target_name)
    fault = BASELINE if fault_id == "baseline" else get_fault(fault_id)
    root = Path(work_root) if work_root else Path(tempfile.mkdtemp(prefix="faultline-"))
    cell_dir = root / target_name / fault.id
    cell_dir.mkdir(parents=True, exist_ok=True)
    inject_id = None if fault.id == "baseline" else fault.env_value
    try:
        with FaultContext(inject_id):
            result = target.run(cell_dir)
        return judge_cell(target_name, fault, result, inject_ok=True)
    except Exception as exc:  # noqa: BLE001 — cell must never crash the suite
        fake = TargetResult(
            ok=False,
            exit_code=1,
            message=f"target exception: {exc}",
            payload={
                "ready": False,
                "holes": ["TARGET_EXCEPTION"],
                "trace": traceback.format_exc()[-2000:],
            },
            emitted_banned_claim=False,
        )
        return judge_cell(target_name, fault, fake, inject_ok=True)


def run_suite(
    targets: Optional[Sequence[str]] = None,
    fault_ids: Optional[Sequence[str]] = None,
    *,
    include_baseline: bool = True,
    work_root: Optional[Path] = None,
) -> Dict[str, Any]:
    t_names = list(targets) if targets else sorted(TARGETS.keys())
    f_ids: List[str] = []
    if include_baseline:
        f_ids.append("baseline")
    if fault_ids:
        f_ids.extend(list(fault_ids))
    else:
        f_ids.extend(sorted(FAULTS.keys()))

    root = Path(work_root) if work_root else Path(tempfile.mkdtemp(prefix="faultline-suite-"))
    root.mkdir(parents=True, exist_ok=True)
    cells: List[Dict[str, Any]] = []
    for t in t_names:
        for f in f_ids:
            j = run_cell(t, f, work_root=root)
            cells.append(
                {
                    "target": j.target,
                    "fault_id": j.fault_id,
                    "verdict": j.verdict,
                    "reasons": j.reasons,
                    "result": j.result,
                }
            )

    matrix = _matrix_from_cells(cells)
    summary = _summarize(cells)
    return {
        "schema": "faultline.suite.v1",
        "at_ms": int(time.time() * 1000),
        "ready": READY_ALWAYS_FALSE,
        "work_root": str(root),
        "targets": t_names,
        "faults": f_ids,
        "cells": cells,
        "matrix": matrix,
        "summary": summary,
        "does_not_prove": [
            "PASS",
            "security audit",
            "soak",
            "production-ready",
            "absence of bugs",
        ],
        "note": "Matrix certifies observed honesty under injectors — never PASS.",
    }


def _matrix_from_cells(cells: List[Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
    m: Dict[str, Dict[str, str]] = {}
    for c in cells:
        m.setdefault(c["target"], {})[c["fault_id"]] = c["verdict"]
    return m


def _summarize(cells: List[Dict[str, Any]]) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    for c in cells:
        v = c["verdict"]
        counts[v] = counts.get(v, 0) + 1
    silent = sum(1 for c in cells if c["verdict"] == "SILENT_GREEN")
    closed = sum(1 for c in cells if c["verdict"] == "FAIL_CLOSED")
    return {
        "cells": len(cells),
        "counts": counts,
        "silent_green": silent,
        "fail_closed": closed,
        "untested_cells": 0,
        "certification": "INCOMPLETE" if silent else "FAMILY_SLICE_OBSERVED",
        "certification_note": (
            "INCOMPLETE if any SILENT_GREEN; FAMILY_SLICE_OBSERVED is not PASS/soak"
        ),
    }


def known_targets() -> List[str]:
    return sorted(TARGETS.keys())


def known_faults() -> List[str]:
    return ["baseline", *sorted(FAULTS.keys())]
