"""0.2.9: limit_data honesty, packet_slice, slow_close, framed MCP, replay, SARIF."""

from __future__ import annotations

import io
import json
from pathlib import Path

from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE
from faultline.mcp_framed import read_framed_message, write_framed_message
from faultline.mcp_proxy import run_mcp_proxy
from faultline.pack import seal_suite
from faultline.replay import replay_pack
from faultline.runner import run_network_toxic_probe, run_suite
from faultline.sarif import export_sarif
from faultline.vocab import FAIL_CLOSED


def test_limit_data_and_packet_slice_and_slow_close():
    assert run_network_toxic_probe(mode="limit_data")["verdict"] == FAIL_CLOSED
    assert run_network_toxic_probe(mode="slicer")["verdict"] == FAIL_CLOSED  # alias
    assert run_network_toxic_probe(mode="packet_slice")["verdict"] == FAIL_CLOSED
    assert run_network_toxic_probe(mode="slow_close")["verdict"] == FAIL_CLOSED


def test_mcp_framed_roundtrip():
    buf = io.StringIO()
    write_framed_message(buf, '{"jsonrpc":"2.0","id":1,"method":"ping"}')
    buf.seek(0)
    body = read_framed_message(buf)
    assert body is not None
    assert '"method":"ping"' in body.replace(" ", "")


def test_mcp_proxy_framed_drop():
    # Framed echo upstream on binary stdio (Windows Content-Length safe)
    code = (
        "import sys,json\n"
        "def rf(s):\n"
        " h={}\n"
        " while True:\n"
        "  line=s.readline()\n"
        "  if line==b'': return None\n"
        "  if line in (b'\\r\\n',b'\\n'): break\n"
        "  if b':' not in line: return line.decode().strip() or None\n"
        "  k,_,v=line.partition(b':'); h[k.decode().strip().lower()]=v.decode().strip()\n"
        " return s.read(int(h.get('content-length','0'))).decode()\n"
        "def wf(s,body):\n"
        " body=body[:-1] if body.endswith('\\n') else body\n"
        " b=body.encode(); s.write(f'Content-Length: {len(b)}\\r\\n\\r\\n'.encode()); s.write(b); s.flush()\n"
        "sys.stdin=sys.stdin.buffer; sys.stdout=sys.stdout.buffer\n"
        "while True:\n"
        " body=rf(sys.stdin)\n"
        " if body is None: break\n"
        " m=json.loads(body)\n"
        " wf(sys.stdout, json.dumps({'jsonrpc':'2.0','id':m.get('id'),'result':{'ok':True}}))\n"
    )
    import sys

    client_in = io.StringIO()
    write_framed_message(
        client_in, '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}'
    )
    client_in.seek(0)
    out = io.StringIO()
    ledger = run_mcp_proxy(
        [sys.executable, "-c", code],
        fault_kind="drop",
        framed=True,
        client_in=client_in,
        client_out=out,
        timeout_sec=8.0,
    )
    assert ledger["framed"] is True
    assert ledger["verdict"] == FAIL_CLOSED
    assert out.getvalue() == ""


def test_replay_and_sarif(tmp_path: Path):
    suite = run_suite(
        targets=["silent_green", "honest_seal"],
        fault_ids=["disk_full"],
        include_baseline=False,
        seed="replay-1",
        hypotheses=[{"id": "nr", "kind": "no_silent_green"}],
    )
    sealed = seal_suite(suite, tmp_path / "pack")
    rep = replay_pack(Path(sealed["out_dir"]))
    assert rep["ok"] is True
    assert rep["hypotheses"]["all_held"] is False
    assert rep["exit_hint"] == EXIT_RUPTURE

    sarif = export_sarif(suite)
    assert sarif["version"] == "2.1.0"
    assert len(sarif["runs"][0]["results"]) >= 1
    assert main(["replay", str(sealed["out_dir"])]) == EXIT_RUPTURE

    # Clean pack must exit 0 (not swallowed by `hint or DEFAULT`)
    clean = run_suite(
        targets=["honest_seal"],
        fault_ids=["disk_full"],
        include_baseline=False,
        seed="replay-clean",
    )
    sealed_c = seal_suite(clean, tmp_path / "pack-clean")
    assert main(["replay", str(sealed_c["out_dir"])]) == EXIT_CLEAN


def test_cli_sarif_and_limit_data(tmp_path: Path):
    suite_path = tmp_path / "suite.json"
    suite = run_suite(
        targets=["silent_green"],
        fault_ids=["timeout"],
        include_baseline=False,
    )
    suite_path.write_text(json.dumps(suite), encoding="utf-8")
    out = tmp_path / "h.sarif.json"
    assert main(["sarif", "--suite-json", str(suite_path), "--out", str(out)]) == EXIT_RUPTURE
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["runs"][0]["results"]
    assert main(["network-toxic", "--mode", "limit_data"]) == EXIT_CLEAN
