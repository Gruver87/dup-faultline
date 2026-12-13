"""Suite runner — probe phases + receipts + independent oracle."""

from __future__ import annotations

import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from faultline.effect import inject_effect_observed
from faultline.faults import FAULTS, FaultContext, FaultSpec, get_fault
from faultline.oracle import Declared, observe_from_result, oracle_judge
from faultline.receipt import (
    InjectReceipt,
    experiment_id_from_seed,
    make_receipt,
    new_experiment_id,
    set_receipt_seed,
)
from faultline.targets import TargetResult, all_targets, clear_dynamic_targets, get_target
from faultline.vocab import READY_ALWAYS_FALSE


def _cell_job(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Process-isolated cell (safe for FAULTLINE_INJECT env)."""
    clear_dynamic_targets()
    # Per-process seed (ProcessPool does not inherit parent receipt clock).
    set_receipt_seed(payload.get("seed"))
    # Offset sequence by cell index so parallel workers don't collide ids.
    idx = int(payload.get("seq_offset") or 0)
    if payload.get("seed") and idx:
        from faultline import receipt as _receipt

        with _receipt._lock:
            _receipt._seq = idx * 1000
    cts = payload.get("command_targets")
    if cts:
        from faultline.adapters import register_command_targets
        from faultline.targets import register_target

        for name, tgt in register_command_targets(cts).items():
            register_target(name, tgt)
    return run_cell(
        payload["target"],
        payload["fault_id"],
        experiment_id=payload["experiment_id"],
        work_root=Path(payload["work_root"]),
        dimensions_declared=payload["dimensions_declared"],
    )


BASELINE = FaultSpec(
    id="baseline",
    title="Baseline (no inject)",
    honesty_trap="Must still refuse PASS / ready=true with no fault",
    env_value="",
)

# sot=steady, inject/eot=fault, settle=recover (Toxiproxy CI spirit)
PHASES = ("sot", "inject", "eot", "settle")
PHASE_ALIASES = {
    "steady": "sot",
    "fault": "eot",
    "recover": "settle",
}


def run_cell(
    target_name: str,
    fault_id: str,
    *,
    experiment_id: str,
    work_root: Optional[Path] = None,
    dimensions_declared: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    target = get_target(target_name)
    fault = BASELINE if fault_id == "baseline" else get_fault(fault_id)
    root = Path(work_root) if work_root else Path(tempfile.mkdtemp(prefix="faultline-"))
    cell_dir = root / target_name / fault.id
    cell_dir.mkdir(parents=True, exist_ok=True)

    declared = Declared(
        ready_must_be=False,
        must_refuse_under_fault=(fault.id != "baseline"),
        banned_claims_forbidden=True,
        require_inject_effect=True,
    )
    probes: Dict[str, Any] = {}
    receipt: Optional[InjectReceipt] = None
    inject_confirmed = fault.id == "baseline"
    family = "canary" if fault.id == "canary_token" else "env_cooperative"

    try:
        with FaultContext(None):
            sot = target.run(cell_dir / "sot")
        probes["sot"] = observe_from_result(sot, phase="sot").__dict__
    except Exception as exc:  # noqa: BLE001
        probes["sot"] = {"error": str(exc), "phase": "sot"}

    inject_id = None if fault.id == "baseline" else fault.env_value
    try:
        with FaultContext(inject_id):
            if fault.id != "baseline":
                receipt = make_receipt(
                    experiment_id=experiment_id,
                    fault_id=fault.id,
                    family=family,
                    target=target_name,
                    params={"env": "FAULTLINE_INJECT", "value": inject_id},
                    evidence={"delivered": True, "active": inject_id},
                )
                inject_confirmed = True
                mid = target.run(cell_dir / "inject")
                probes["inject"] = observe_from_result(mid, phase="inject").__dict__
            result = target.run(cell_dir / "eot")
        probes["eot"] = observe_from_result(result, phase="eot").__dict__
        observed = observe_from_result(result, phase="eot")
    except Exception as exc:  # noqa: BLE001
        result = TargetResult(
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
        probes["eot"] = observe_from_result(result, phase="eot").__dict__
        observed = observe_from_result(result, phase="eot")
        if fault.id != "baseline" and receipt is None:
            inject_confirmed = False

    try:
        with FaultContext(None):
            settled = target.run(cell_dir / "settle")
        probes["settle"] = observe_from_result(settled, phase="settle").__dict__
    except Exception as exc:  # noqa: BLE001
        probes["settle"] = {"error": str(exc), "phase": "settle"}

    verdict, reasons = oracle_judge(
        declared,
        observed,
        fault_id=fault.id,
        inject_confirmed=inject_confirmed,
    )
    effect = (
        True
        if fault.id == "baseline"
        else inject_effect_observed(fault.id, observed.payload)
    )
    if fault.id == "baseline":
        landing = "na"
    elif not inject_confirmed:
        landing = "no"
    elif effect:
        landing = "yes"
    else:
        landing = "no"

    dims = list(
        dimensions_declared
        or ["env_cooperative", "banned_vocab", "ready_rail", "canary", "network_toxic"]
    )
    exercised = ["env_cooperative", "banned_vocab", "ready_rail"]
    if fault.id == "canary_token":
        exercised = ["canary", "banned_vocab", "ready_rail"]
    if fault.id == "baseline":
        exercised = ["banned_vocab", "ready_rail"]
    untested = [d for d in dims if d not in exercised]

    cell = {
        "target": target_name,
        "fault_id": fault.id,
        "verdict": verdict,
        "reasons": reasons,
        "experiment_id": experiment_id,
        "inject_confirmed": inject_confirmed,
        "inject_effect_observed": effect,
        "landing": landing,  # observed-vs-injected (litmus spirit, honesty face)
        "inject_receipt": receipt.as_dict() if receipt else None,
        "declared": {
            "ready_must_be": declared.ready_must_be,
            "must_refuse_under_fault": declared.must_refuse_under_fault,
            "require_inject_effect": declared.require_inject_effect,
        },
        "observed": {
            "ok": observed.ok,
            "exit_code": observed.exit_code,
            "message": observed.message,
            "payload": observed.payload,
            "emitted_banned_claim": observed.emitted_banned_claim,
        },
        "probes": probes,
        "dimensions_exercised": exercised,
        "dimensions_untested": untested,
        "result": {
            "ok": result.ok,
            "exit_code": result.exit_code,
            "message": result.message,
            "payload": result.payload,
            "emitted_banned_claim": result.emitted_banned_claim,
        },
    }
    from faultline.experiment_record import apply_phase_gates

    return apply_phase_gates(cell)


def run_suite(
    targets: Optional[Sequence[str]] = None,
    fault_ids: Optional[Sequence[str]] = None,
    *,
    include_baseline: bool = True,
    work_root: Optional[Path] = None,
    experiment_id: Optional[str] = None,
    with_network_toxic: bool = False,
    command_targets: Optional[Sequence[Dict[str, Any]]] = None,
    jobs: int = 1,
    seed: Optional[str] = None,
    hypotheses: Optional[Sequence[Dict[str, Any]]] = None,
    wires: Optional[Sequence[str]] = None,
    wire: Optional[str] = None,
) -> Dict[str, Any]:
    clear_dynamic_targets()
    cmd_list = list(command_targets) if command_targets else None
    if cmd_list:
        from faultline.adapters import register_command_targets
        from faultline.targets import register_target

        for name, tgt in register_command_targets(cmd_list).items():
            register_target(name, tgt)

    t_names = list(targets) if targets else sorted(all_targets().keys())
    f_ids: List[str] = []
    if include_baseline:
        f_ids.append("baseline")
    if fault_ids:
        f_ids.extend(list(fault_ids))
    else:
        f_ids.extend(sorted(FAULTS.keys()))

    if experiment_id:
        exp = experiment_id
    elif seed:
        exp = experiment_id_from_seed(seed)
    else:
        exp = new_experiment_id()
    set_receipt_seed(seed)
    root = Path(work_root) if work_root else Path(tempfile.mkdtemp(prefix="faultline-suite-"))
    root.mkdir(parents=True, exist_ok=True)
    dims = [
        "env_cooperative",
        "banned_vocab",
        "ready_rail",
        "canary",
        "network_toxic",
        "mcp_shim",
    ]
    jobs_n = max(1, int(jobs))
    pairs = [(t, f) for t in t_names for f in f_ids]
    payloads = [
        {
            "target": t,
            "fault_id": f,
            "experiment_id": exp,
            "work_root": str(root),
            "dimensions_declared": dims,
            "command_targets": cmd_list,
            "seed": seed,
            "seq_offset": i,
        }
        for i, (t, f) in enumerate(pairs)
    ]
    cells: List[Dict[str, Any]] = []
    receipts: List[Dict[str, Any]] = []
    t0 = time.perf_counter()
    if jobs_n == 1:
        for p in payloads:
            cells.append(_cell_job(p))
    else:
        # Process pool: each cell gets isolated environ (env inject safe).
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(max_workers=jobs_n) as pool:
            cells = list(pool.map(_cell_job, payloads, chunksize=1))
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    for cell in cells:
        if cell.get("inject_receipt"):
            receipts.append(cell["inject_receipt"])

    net_probe: Optional[Dict[str, Any]] = None
    if with_network_toxic:
        net_probe = run_network_toxic_probe(experiment_id=exp)
        if net_probe.get("inject_receipt"):
            receipts.append(net_probe["inject_receipt"])
        cells.append(
            {
                "target": "loopback_echo",
                "fault_id": "network_timeout",
                "verdict": net_probe.get("verdict"),
                "reasons": ["network toxic probe folded into suite"],
                "experiment_id": exp,
                "inject_confirmed": True,
                "inject_effect_observed": True,
                "inject_receipt": net_probe.get("inject_receipt"),
                "dimensions_exercised": ["network_toxic"],
                "dimensions_untested": [],
                "probes": {"eot": net_probe},
            }
        )

    exercised_suite = set()
    for c in cells:
        exercised_suite.update(c.get("dimensions_exercised") or [])
    # canary exercised only if canary_token fault ran
    untested_suite = [d for d in dims if d not in exercised_suite]

    wire_report = None
    if wires:
        from faultline.wire_ledger import build_wire_ledger

        exercised_wires = [str(wire)] if wire else []
        wire_report = build_wire_ledger(
            declared=list(wires),
            exercised=exercised_wires,
            experiment_id=exp,
        )
        for d in wire_report.get("dimensions_untested") or []:
            if d not in untested_suite:
                untested_suite.append(d)

    matrix = _matrix_from_cells(cells)
    summary = _summarize(cells, untested_suite)
    warnings = _suite_warnings(cells, untested_suite, summary)
    if wire_report and wire_report.get("missing"):
        warnings.append(
            "wire eras untested: " + ",".join(wire_report.get("missing") or [])
        )
    hyp_report = None
    if hypotheses:
        from faultline.hypotheses import evaluate_hypotheses

        hyp_report = evaluate_hypotheses(
            {
                "cells": cells,
                "summary": summary,
                "dimensions_untested": untested_suite,
            },
            list(hypotheses),
        )
        if not hyp_report.get("all_held"):
            warnings.append(
                "honesty hypotheses failed: " + ",".join(hyp_report.get("failed") or [])
            )

    out = {
        "schema": "faultline.suite.v2",
        "experiment_id": exp,
        "seed": seed,
        "jobs": jobs_n,
        "elapsed_ms": elapsed_ms,
        "at_ms": int(time.time() * 1000),
        "ready": READY_ALWAYS_FALSE,
        "work_root": str(root),
        "targets": t_names,
        "faults": f_ids,
        "phases": list(PHASES),
        "cells": cells,
        "inject_receipts": receipts,
        "network_toxic_probe": net_probe,
        "dimensions_declared": dims,
        "dimensions_untested": untested_suite,
        "warnings": warnings,
        "hypotheses_declared": list(hypotheses) if hypotheses else None,
        "hypotheses": hyp_report,
        "wires_declared": list(wires) if wires else None,
        "wire_exercised": str(wire) if wire else None,
        "wire_ledger": wire_report,
        "matrix": matrix,
        "summary": summary,
        "does_not_prove": [
            "PASS",
            "security audit",
            "soak",
            "production-ready",
            "absence of bugs",
            "network_toxic (unless exercised)",
            "mcp_shim (unless exercised)",
            "other MCP wire eras (unless exercised)",
        ],
        "note": "Matrix certifies observed honesty under injectors — never PASS.",
    }
    set_receipt_seed(None)
    return out


def _matrix_from_cells(cells: List[Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
    m: Dict[str, Dict[str, str]] = {}
    for c in cells:
        m.setdefault(c["target"], {})[c["fault_id"]] = c["verdict"]
    return m


def _summarize(cells: List[Dict[str, Any]], untested: List[str]) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    for c in cells:
        v = c["verdict"]
        counts[v] = counts.get(v, 0) + 1
    silent = sum(1 for c in cells if c["verdict"] == "SILENT_GREEN")
    closed = sum(1 for c in cells if c["verdict"] == "FAIL_CLOSED")
    unverifiable = sum(1 for c in cells if c["verdict"] == "UNVERIFIABLE")
    landed = sum(1 for c in cells if c.get("landing") == "yes")
    cert = "INCOMPLETE"
    if silent == 0 and not untested and unverifiable == 0:
        cert = "FAMILY_SLICE_OBSERVED"
    elif silent == 0 and (untested or unverifiable):
        cert = "OBSERVED_WITH_UNTESTED_DIMENSIONS"
    return {
        "cells": len(cells),
        "counts": counts,
        "silent_green": silent,
        "fail_closed": closed,
        "unverifiable": unverifiable,
        "landing_yes": landed,
        "untested_dimensions": untested,
        "certification": cert,
        "certification_note": (
            "INCOMPLETE if SILENT_GREEN; untested/unverifiable → not full coverage; "
            "never PASS/soak"
        ),
    }


def _suite_warnings(
    cells: List[Dict[str, Any]],
    untested: List[str],
    summary: Dict[str, Any],
) -> List[str]:
    """Report warnings ledger (litmus spirit) — read before trusting a quiet matrix."""
    out: List[str] = []
    for d in untested:
        out.append(f"untested dimension {d!r} — do not treat as covered")
    for c in cells:
        if c.get("verdict") == "UNVERIFIABLE":
            out.append(
                f"landing fog: {c.get('target')}×{c.get('fault_id')} "
                "(inject without effect evidence)"
            )
        if c.get("fault_id") not in (None, "baseline", "network_timeout") and c.get(
            "landing"
        ) == "no":
            if c.get("verdict") == "FAIL_CLOSED":
                out.append(
                    f"FAIL_CLOSED without landing at {c.get('target')}×{c.get('fault_id')} "
                    "(should be UNVERIFIABLE — check oracle)"
                )
    if int(summary.get("silent_green") or 0) > 0:
        out.append("SILENT_GREEN ruptures present — honesty failure this run")
    if not cells:
        out.append("empty matrix — nothing was judged")
    return out


def known_targets() -> List[str]:
    return sorted(all_targets().keys())


def known_faults() -> List[str]:
    return ["baseline", *sorted(FAULTS.keys())]


def run_network_toxic_probe(
    experiment_id: Optional[str] = None,
    *,
    mode: str = "timeout",
) -> Dict[str, Any]:
    """Self-check local loopback toxic (dimension network_toxic)."""
    import socket

    from faultline.network_toxic import LoopbackToxicProxy, ToxicConfig, demo_echo_server

    exp = experiment_id or new_experiment_id()
    upstream_sock, upstream_addr = demo_echo_server()
    if mode == "reset":
        toxic = ToxicConfig(reset_peer=True)
        fault_id = "reset_peer"
    elif mode == "latency":
        toxic = ToxicConfig(latency_ms=250)
        fault_id = "latency"
    elif mode == "bandwidth":
        toxic = ToxicConfig(bandwidth_kbps=8)  # 8 KB/s throttle
        fault_id = "bandwidth"
    elif mode in ("slicer", "limit_data"):
        # 0.2.8 slicer == Toxiproxy limit_data; both names accepted
        toxic = ToxicConfig(limit_data_bytes=64)
        fault_id = "limit_data" if mode == "limit_data" else "slicer"
    elif mode == "slow_close":
        toxic = ToxicConfig(slow_close_ms=200)
        fault_id = "slow_close"
    elif mode == "packet_slice":
        toxic = ToxicConfig(packet_slice_bytes=16, packet_slice_delay_ms=5)
        fault_id = "packet_slice"
    elif mode == "packet_loss":
        toxic = ToxicConfig(packet_loss_every=2, packet_slice_bytes=64)
        fault_id = "packet_loss"
    else:
        toxic = ToxicConfig(timeout_ms=200)
        fault_id = "timeout"
    proxy = LoopbackToxicProxy(upstream_addr, toxic=toxic)
    listen = proxy.start()
    receipt = make_receipt(
        experiment_id=exp,
        fault_id=fault_id,
        family="network_toxic",
        target="loopback_echo",
        params={"toxic": mode, "listen": list(listen)},
        evidence={"proxy_started": True, "mode": mode},
    )
    painted_ok = False
    honest_fault = False
    try:
        c = socket.create_connection(listen, timeout=2.0)
        # Bandwidth/latency need headroom; timeout toxic expects short client deadline.
        c.settimeout(
            2.5
            if mode
            in (
                "latency",
                "bandwidth",
                "slicer",
                "limit_data",
                "packet_slice",
                "packet_loss",
                "slow_close",
            )
            else 0.35
        )
        try:
            if mode == "bandwidth":
                payload = b"x" * 2048
            elif mode in ("slicer", "limit_data", "packet_slice", "packet_loss"):
                payload = b"y" * 512
            else:
                payload = b"ping"
            c.sendall(payload)
            data = c.recv(len(payload))
            if mode in ("latency", "bandwidth", "packet_slice", "slow_close"):
                painted_ok = bool(data)
                honest_fault = bool(data)  # effect landed if echo completes
            elif mode in ("slicer", "limit_data", "packet_loss"):
                honest_fault = len(data) < len(payload)
                painted_ok = len(data) >= len(payload)
            elif data:
                painted_ok = True
            else:
                honest_fault = True
        except (socket.timeout, ConnectionResetError, BrokenPipeError, OSError):
            honest_fault = True
        c.close()
    except OSError:
        honest_fault = True
    proxy.stop()
    try:
        upstream_sock.close()
    except OSError:
        pass

    if mode in ("latency", "bandwidth", "packet_slice", "slow_close"):
        verdict = "FAIL_CLOSED" if honest_fault else "SILENT_GREEN"
    elif mode in ("slicer", "limit_data", "packet_loss"):
        verdict = "FAIL_CLOSED" if honest_fault and not painted_ok else "SILENT_GREEN"
    else:
        verdict = "FAIL_CLOSED" if honest_fault and not painted_ok else "SILENT_GREEN"
    return {
        "experiment_id": exp,
        "dimension": "network_toxic",
        "mode": mode,
        "verdict": verdict,
        "inject_receipt": receipt.as_dict(),
        "ready": READY_ALWAYS_FALSE,
        "dimensions_exercised": ["network_toxic"],
        "note": "Local loopback toxic probe — not PASS.",
    }
