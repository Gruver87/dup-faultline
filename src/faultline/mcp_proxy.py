"""Live MCP stdio proxy — client ↔ Faultline shim ↔ upstream subprocess.

Beats demo-only shims (ChaosMCP spirit) while keeping DUP fail-closed default:
internal proxy/shim errors do **not** silently forward traffic (invert of
mcp-chaos fail-open). Never emits PASS.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Optional, Sequence, TextIO, Union

from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE

AnyStream = Union[TextIO, BinaryIO]


def _graceful_kill(proc: subprocess.Popen[Any], *, grace_sec: float = 0.4) -> int:
    """SIGTERM (or terminate) then SIGKILL — ChaosMCP roadmap honesty."""
    if proc.poll() is not None:
        return int(proc.returncode or 0)
    try:
        proc.terminate()
    except OSError:
        pass
    try:
        return int(proc.wait(timeout=grace_sec))
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            return int(proc.wait(timeout=2))
        except subprocess.TimeoutExpired:
            return -9


def _emit(stream: AnyStream, body: str, *, framed: bool, binary: bool) -> None:
    from faultline.mcp_framed import write_framed_bytes, write_framed_message

    if framed and binary:
        write_framed_bytes(stream, body)  # type: ignore[arg-type]
    elif framed:
        write_framed_message(stream, body)  # type: ignore[arg-type]
    elif binary:
        data = body if body.endswith("\n") else body + "\n"
        stream.write(data.encode("utf-8"))  # type: ignore[arg-type]
        stream.flush()
    else:
        stream.write(body if body.endswith("\n") else body + "\n")  # type: ignore[arg-type]
        stream.flush()


def _read_msg(stream: AnyStream, *, framed: bool, binary: bool) -> Optional[str]:
    from faultline.mcp_framed import read_framed_bytes, read_framed_message

    if framed and binary:
        return read_framed_bytes(stream)  # type: ignore[arg-type]
    if framed:
        return read_framed_message(stream)  # type: ignore[arg-type]
    if binary:
        line = stream.readline()  # type: ignore[union-attr]
        if line == b"":
            return None
        return line.decode("utf-8", errors="replace")
    line = stream.readline()  # type: ignore[union-attr]
    if line == "":
        return None
    return line


def _pump_client_to_upstream(
    client_in: AnyStream,
    upstream_in: AnyStream,
    shim: McpStdioShim,
    stop: threading.Event,
    *,
    framed: bool = False,
    binary: bool = False,
    client_out: Optional[AnyStream] = None,
) -> None:
    try:
        while not stop.is_set():
            line = _read_msg(client_in, framed=framed, binary=False)
            # client side may be TextIO even when upstream pipes are binary
            if line is None and framed:
                break
            if line is None:
                break
            out = shim.process_line(line)
            if out is None:
                continue
            if out.startswith("__FAULTLINE_TO_CLIENT__"):
                # Short-circuit reply (ghost tool / before-upstream synthetic)
                body = out[len("__FAULTLINE_TO_CLIENT__") :]
                if client_out is not None:
                    _emit(client_out, body, framed=framed, binary=False)
                continue
            if out.startswith("__FAULTLINE_DUP__"):
                body = out[len("__FAULTLINE_DUP__") :]
                _emit(upstream_in, body, framed=framed, binary=binary)
            else:
                _emit(upstream_in, out, framed=framed, binary=binary)
    except OSError:
        if shim.fail_closed:
            shim.internal_errors += 1
    finally:
        try:
            upstream_in.close()
        except OSError:
            pass


def _pump_upstream_to_client(
    upstream_out: AnyStream,
    client_out: AnyStream,
    shim: McpStdioShim,
    stop: threading.Event,
    *,
    framed: bool = False,
    binary: bool = False,
) -> None:
    try:
        while not stop.is_set():
            line = _read_msg(upstream_out, framed=framed, binary=binary)
            if line is None:
                break
            out = shim.process_line(line)
            if out is None:
                continue
            if out.startswith("__FAULTLINE_AFTER_NOTIFY__"):
                rest = out[len("__FAULTLINE_AFTER_NOTIFY__") :]
                parts = [p for p in rest.split("\n") if p != ""]
                if not parts:
                    continue
                body = parts[-1]
                for notif in parts[:-1]:
                    _emit(client_out, notif, framed=framed, binary=False)
                _emit(client_out, body, framed=framed, binary=False)
                continue
            if out.startswith("__FAULTLINE_DUP__"):
                body = out[len("__FAULTLINE_DUP__") :]
                _emit(client_out, body, framed=framed, binary=False)
                _emit(client_out, body, framed=framed, binary=False)
            else:
                _emit(client_out, out, framed=framed, binary=False)
    except OSError:
        if shim.fail_closed:
            shim.internal_errors += 1


def run_mcp_proxy(
    upstream_argv: Sequence[str],
    *,
    fault_kind: str = "drop",
    match_method: str = "tools/call",
    delay_ms: int = 0,
    fail_closed: bool = True,
    observations_path: Optional[Path] = None,
    experiment_id: Optional[str] = None,
    client_in: Optional[TextIO] = None,
    client_out: Optional[TextIO] = None,
    timeout_sec: Optional[float] = None,
    framed: bool = False,
    rate_budget: int = 0,
    record_path: Optional[Path] = None,
    plan_path: Optional[Path] = None,
    fixture_dir: Optional[Path] = None,
    phase: str = "after_upstream",
    truncate_chars: int = 32,
    episode: int = 1,
    drop_field_name: str = "ok",
) -> Dict[str, Any]:
    """Spawn upstream MCP server and proxy stdio through the honesty shim.

    Returns a ledger (four facts + observations + receipt). Exit code for CLI
    is derived separately — this dict never contains PASS.

    framed=True uses MCP Content-Length framing; default NDJSON for demos.
    """
    if not upstream_argv:
        raise ValueError("upstream_argv required")
    exp = experiment_id or new_experiment_id()
    fault = McpShimFault(
        kind=fault_kind,
        delay_ms=delay_ms,
        match_method=match_method or None,
        rate_limit_remaining=int(rate_budget),
        phase=phase if phase in ("after_upstream", "before_upstream") else "after_upstream",
        truncate_chars=int(truncate_chars or 32),
        episode=max(1, int(episode or 1)),
        drop_field_name=str(drop_field_name or "ok"),
    )
    shim = McpStdioShim(fault=fault, fail_closed=fail_closed)
    if plan_path is not None:
        from faultline.fault_plan import PlanArmer, load_fault_plan

        shim.plan_armer = PlanArmer(load_fault_plan(Path(plan_path)))
    fixture_snap = None
    if fixture_dir is not None:
        from faultline.fixture import DiskFixture

        DiskFixture(Path(fixture_dir))  # ensure exists
        fixture_snap = str(fixture_dir)
    receipt = make_receipt(
        experiment_id=exp,
        fault_id=fault_kind,
        family="mcp_proxy",
        target=" ".join(upstream_argv[:3]),
        params={
            "match_method": match_method,
            "fail_closed": fail_closed,
            "delay_ms": delay_ms,
            "framed": framed,
        },
        evidence={"proxy": "stdio", "upstream": list(upstream_argv), "framed": framed},
    )

    cin: AnyStream = client_in if client_in is not None else sys.stdin
    cout: AnyStream = client_out if client_out is not None else sys.stdout
    # Framed MCP uses binary pipes so Windows text newline translation
    # cannot corrupt Content-Length.
    use_binary = bool(framed)
    proc = subprocess.Popen(
        list(upstream_argv),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=not use_binary,
        bufsize=0 if use_binary else 1,
    )
    assert proc.stdin is not None and proc.stdout is not None
    stop = threading.Event()
    t_in = threading.Thread(
        target=_pump_client_to_upstream,
        args=(cin, proc.stdin, shim, stop),
        kwargs={"framed": framed, "binary": use_binary, "client_out": cout},
        name="fl-mcp-in",
        daemon=True,
    )
    t_out = threading.Thread(
        target=_pump_upstream_to_client,
        args=(proc.stdout, cout, shim, stop),
        kwargs={"framed": framed, "binary": use_binary},
        name="fl-mcp-out",
        daemon=True,
    )
    t_in.start()
    t_out.start()
    started = time.monotonic()
    rc: Optional[int] = None
    try:
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            if timeout_sec is not None and (time.monotonic() - started) > timeout_sec:
                rc = _graceful_kill(proc)
                shim.internal_errors += 1
                break
            if getattr(shim, "kill_upstream", False) and proc.poll() is None:
                rc = _graceful_kill(proc)
                break
            if getattr(shim, "disconnect_transport", False):
                # Transport cut: close upstream stdin, stop pumps (client sees drop)
                stop.set()
                try:
                    if proc.stdin is not None:
                        proc.stdin.close()
                except OSError:
                    pass
                if proc.poll() is None:
                    rc = _graceful_kill(proc)
                break
            if not t_in.is_alive() and not t_out.is_alive():
                # Client closed both directions; wait for upstream.
                try:
                    rc = proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    rc = _graceful_kill(proc)
                break
            time.sleep(0.02)
    finally:
        stop.set()
        t_in.join(timeout=1.0)
        t_out.join(timeout=1.0)
        if proc.poll() is None:
            rc = _graceful_kill(proc)

    stderr_tail = ""
    if proc.stderr is not None:
        try:
            raw_err = proc.stderr.read() or b""
            if isinstance(raw_err, bytes):
                stderr_tail = raw_err.decode("utf-8", errors="replace")[-2000:]
            else:
                stderr_tail = str(raw_err)[-2000:]
        except OSError:
            pass

    drops = sum(1 for o in shim.observations if o.fault_kind == "drop" and not o.response_emitted)
    faults_applied = sum(
        1
        for o in shim.observations
        if o.fault_kind
        in (
            "drop",
            "corrupt",
            "error",
            "empty",
            "duplicate",
            "delay",
            "rate_limit",
            "reorder",
            "timeout",
            "truncate",
            "drop_request",
            "replace",
            "jitter",
            "tool_error",
            "process_exit",
            "in_doubt",
            "fail_after",
            "drop_field",
            "notify_dup",
            "schema_drift",
            "registry_inconsistency",
            "server_episode",
            "burst_error",
            "wrong_id",
            "init_poison",
            "stale_response",
            "null_result",
            "not_json",
            "missing_result",
            "wrong_type",
            "orphan_late",
            "list_changed",
            "resources_inconsistency",
            "prompts_inconsistency",
            "progress_inject",
            "cancel_ignore",
            "duplicate_tool_names",
            "huge_payload",
            "malformed_content",
            "result_with_error",
            "missing_jsonrpc",
            "invalid_jsonrpc",
            "ping_drop",
            "elicitation_inject",
            "sampling_inject",
            "log_flood",
            "hang",
            "response_after_cancellation",
            "disconnect",
            "session_loss",
            "invalid_progress",
            "roots_inconsistency",
        )
        and o.method == "(response)"
    )
    process_exits = sum(
        1
        for o in shim.observations
        if o.fault_kind == "process_exit" and o.method != "(response)"
    )
    if process_exits > 0:
        faults_applied += process_exits
    # Ghost-tool / request-path registry short-circuit (not a (response) obs)
    registry_hits = sum(
        1
        for o in shim.observations
        if o.fault_kind == "registry_inconsistency" and o.method != "(response)"
    )
    if registry_hits > 0:
        faults_applied += registry_hits
    # server_episode / burst_error arms on request; response may land as error
    episode_hits = sum(
        1
        for o in shim.observations
        if o.fault_kind in ("server_episode", "burst_error")
        and o.method != "(response)"
    )
    if episode_hits > 0:
        faults_applied += episode_hits
    arg_drift_hits = sum(
        1
        for o in shim.observations
        if o.fault_kind == "arg_drift" and o.method != "(response)"
    )
    if arg_drift_hits > 0:
        faults_applied += arg_drift_hits
    plane_ghost_hits = sum(
        1
        for o in shim.observations
        if o.fault_kind
        in (
            "resources_inconsistency",
            "roots_inconsistency",
            "prompts_inconsistency",
            "cancel_ignore",
            "response_after_cancellation",
            "second_initialize",
            "batch_refuse",
        )
        and o.method != "(response)"
        and (
            o.response_emitted
            or o.fault_kind
            in ("cancel_ignore", "response_after_cancellation")
        )
    )
    if plane_ghost_hits > 0:
        faults_applied += plane_ghost_hits
    before_drops = sum(
        1
        for o in shim.observations
        if o.upstream_forwarded is False
        and o.fault_kind
        in ("drop_request", "drop", "timeout", "truncate", "error", "process_exit")
    )
    if before_drops > 0:
        faults_applied += before_drops
    client_saw_ok = faults_applied == 0 and drops == 0 and shim.internal_errors == 0
    # Ground truth: if we injected a response fault, upstream truth is "not ok for client"
    ground_truth_ok = fault_kind == "none" or faults_applied == 0
    if fault_kind != "none" and faults_applied > 0:
        ground_truth_ok = False

    facts = shim.four_facts(
        upstream_executed=rc is not None,
        response_ok=faults_applied == 0,
        client_saw_ok=client_saw_ok,
        ground_truth_ok=ground_truth_ok,
    )

    if shim.internal_errors > 0 and fail_closed:
        verdict = UNVERIFIABLE
    elif fault_kind != "none" and faults_applied > 0 and not client_saw_ok:
        verdict = FAIL_CLOSED  # client did not paint success over fault
    elif fault_kind != "none" and faults_applied > 0 and client_saw_ok:
        verdict = SILENT_GREEN
    elif fault_kind != "none" and faults_applied == 0:
        verdict = UNVERIFIABLE  # armed but never landed
    else:
        verdict = FAIL_CLOSED

    obs = [asdict(o) for o in shim.observations]
    # Auto duplicate-write from tools/call observations that look like writes
    dup_judge = None
    try:
        from faultline.dupwrite import (
            ingest_observations,
            judge_duplicate_writes,
            looks_like_write,
        )

        write_rows = []
        for o in obs:
            note = str(o.get("note") or "")
            method = str(o.get("method") or "")
            if "tool=" in note:
                # plan note: tool='write_file'
                import re

                m = re.search(r"tool='([^']+)'", note)
                tool = m.group(1) if m else ""
            else:
                tool = method
            if looks_like_write(tool):
                write_rows.append(
                    {
                        "method": "tools/call",
                        "tool": tool,
                        "args": {"path": tool},
                        "request_id": o.get("request_id"),
                    }
                )
        if write_rows:
            dup_judge = judge_duplicate_writes(
                ingest_observations(write_rows, fault_active=fault_kind != "none")
            )
            if dup_judge.get("verdict") == SILENT_GREEN:
                verdict = SILENT_GREEN
    except (TypeError, ValueError, KeyError, ImportError):
        dup_judge = None

    if record_path is not None:
        from faultline.redact import redact_dict

        record_path = Path(record_path)
        record_path.parent.mkdir(parents=True, exist_ok=True)
        with record_path.open("a", encoding="utf-8") as fh:
            for row in obs:
                safe = redact_dict({"experiment_id": exp, **row})
                fh.write(json.dumps(safe, ensure_ascii=False) + "\n")

    ledger: Dict[str, Any] = {
        "schema": "faultline.mcp_proxy.v1",
        "experiment_id": exp,
        "verdict": verdict,
        "ready": READY_ALWAYS_FALSE,
        "upstream_argv": list(upstream_argv),
        "upstream_exit": rc,
        "fault_kind": fault_kind,
        "match_method": match_method,
        "fail_closed": fail_closed,
        "framed": framed,
        "plan": str(plan_path) if plan_path else None,
        "fixture_dir": fixture_snap,
        "record": str(record_path) if record_path else None,
        "four_facts": facts,
        "duplicate_writes": dup_judge,
        "observations": obs,
        "inject_receipt": receipt.as_dict(),
        "stderr_tail": stderr_tail,
        "note": (
            "Live MCP stdio proxy ledger — fail-closed default. "
            "Never PASS. Not a security audit."
        ),
    }
    if observations_path is not None:
        observations_path.parent.mkdir(parents=True, exist_ok=True)
        observations_path.write_text(
            json.dumps(ledger, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        ledger["observations_path"] = str(observations_path)
    return ledger


def demo_upstream_echo_once() -> List[str]:
    """Argv for a tiny NDJSON upstream used in selftests (tools/call + tools/list)."""
    code = (
        "import sys,json\n"
        "for line in sys.stdin:\n"
        "  line=line.strip()\n"
        "  if not line: continue\n"
        "  m=json.loads(line)\n"
        "  meth=m.get('method')\n"
        "  if meth=='tools/call':\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),"
        "'result':{'ok':True,'n':1}}), flush=True)\n"
        "  elif meth=='tools/list':\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),"
        "'result':{'tools':[{'name':'real','description':'r'}]}}), flush=True)\n"
        "  elif meth=='initialize':\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),"
        "'result':{'protocolVersion':'2024-11-05','capabilities':{'tools':{}},"
        "'serverInfo':{'name':'demo','version':'0'}}}), flush=True)\n"
        "  elif meth=='ping':\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),'result':{}}), flush=True)\n"
        "  elif meth=='resources/list':\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),"
        "'result':{'resources':[{'uri':'file://real','name':'real'}]}}), flush=True)\n"
        "  elif meth=='prompts/list':\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),"
        "'result':{'prompts':[{'name':'real'}]}}), flush=True)\n"
        "  else:\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),'result':{}}), flush=True)\n"
    )
    return [sys.executable, "-c", code]
