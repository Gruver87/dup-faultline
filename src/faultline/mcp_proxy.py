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
from typing import Any, Dict, List, Optional, Sequence, TextIO

from faultline.mcp_shim import McpShimFault, McpStdioShim
from faultline.receipt import make_receipt, new_experiment_id
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


def _pump_client_to_upstream(
    client_in: TextIO,
    upstream_in: TextIO,
    shim: McpStdioShim,
    stop: threading.Event,
) -> None:
    try:
        while not stop.is_set():
            line = client_in.readline()
            if line == "":
                break
            out = shim.process_line(line)
            if out is None:
                continue
            if out.startswith("__FAULTLINE_DUP__"):
                body = out[len("__FAULTLINE_DUP__") :]
                upstream_in.write(body if body.endswith("\n") else body + "\n")
            else:
                upstream_in.write(out if out.endswith("\n") else out + "\n")
            upstream_in.flush()
    except OSError:
        if shim.fail_closed:
            shim.internal_errors += 1
    finally:
        try:
            upstream_in.close()
        except OSError:
            pass


def _pump_upstream_to_client(
    upstream_out: TextIO,
    client_out: TextIO,
    shim: McpStdioShim,
    stop: threading.Event,
) -> None:
    try:
        while not stop.is_set():
            line = upstream_out.readline()
            if line == "":
                break
            out = shim.process_line(line)
            if out is None:
                continue
            if out.startswith("__FAULTLINE_DUP__"):
                body = out[len("__FAULTLINE_DUP__") :]
                body = body if body.endswith("\n") else body + "\n"
                client_out.write(body)
                client_out.write(body)
            else:
                client_out.write(out if out.endswith("\n") else out + "\n")
            client_out.flush()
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
) -> Dict[str, Any]:
    """Spawn upstream MCP server and proxy stdio through the honesty shim.

    Returns a ledger (four facts + observations + receipt). Exit code for CLI
    is derived separately — this dict never contains PASS.
    """
    if not upstream_argv:
        raise ValueError("upstream_argv required")
    exp = experiment_id or new_experiment_id()
    fault = McpShimFault(
        kind=fault_kind,
        delay_ms=delay_ms,
        match_method=match_method or None,
    )
    shim = McpStdioShim(fault=fault, fail_closed=fail_closed)
    receipt = make_receipt(
        experiment_id=exp,
        fault_id=fault_kind,
        family="mcp_proxy",
        target=" ".join(upstream_argv[:3]),
        params={
            "match_method": match_method,
            "fail_closed": fail_closed,
            "delay_ms": delay_ms,
        },
        evidence={"proxy": "stdio", "upstream": list(upstream_argv)},
    )

    cin = client_in if client_in is not None else sys.stdin
    cout = client_out if client_out is not None else sys.stdout

    proc = subprocess.Popen(
        list(upstream_argv),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    assert proc.stdin is not None and proc.stdout is not None
    stop = threading.Event()
    t_in = threading.Thread(
        target=_pump_client_to_upstream,
        args=(cin, proc.stdin, shim, stop),
        name="fl-mcp-in",
        daemon=True,
    )
    t_out = threading.Thread(
        target=_pump_upstream_to_client,
        args=(proc.stdout, cout, shim, stop),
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
                proc.kill()
                rc = proc.wait(timeout=2)
                shim.internal_errors += 1
                break
            if not t_in.is_alive() and not t_out.is_alive():
                # Client closed both directions; wait for upstream.
                try:
                    rc = proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    rc = proc.wait(timeout=2)
                break
            time.sleep(0.02)
    finally:
        stop.set()
        t_in.join(timeout=1.0)
        t_out.join(timeout=1.0)
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
            rc = proc.wait(timeout=2)

    stderr_tail = ""
    if proc.stderr is not None:
        try:
            stderr_tail = (proc.stderr.read() or "")[-2000:]
        except OSError:
            pass

    drops = sum(1 for o in shim.observations if o.fault_kind == "drop" and not o.response_emitted)
    faults_applied = sum(
        1
        for o in shim.observations
        if o.fault_kind in ("drop", "corrupt", "error", "empty", "duplicate", "delay")
        and o.method == "(response)"
    )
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
        "four_facts": facts,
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
    """Argv for a tiny NDJSON upstream used in selftests (one tools/call)."""
    code = (
        "import sys,json\n"
        "for line in sys.stdin:\n"
        "  line=line.strip()\n"
        "  if not line: continue\n"
        "  m=json.loads(line)\n"
        "  if m.get('method')=='tools/call':\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),'result':{'ok':True}}), flush=True)\n"
        "  else:\n"
        "    print(json.dumps({'jsonrpc':'2.0','id':m.get('id'),'result':{}}), flush=True)\n"
    )
    return [sys.executable, "-c", code]
