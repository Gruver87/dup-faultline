"""One-button critical invariant battery — shelf credibility gate."""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

from faultline import __version__
from faultline.adapters import CommandTarget
from faultline.effect import inject_effect_observed
from faultline.oracle import Declared, Observed, oracle_judge
from faultline.pack import seal_suite, verify_pack
from faultline.runner import run_network_toxic_probe, run_suite
from faultline.vocab import FAIL_CLOSED, READY_ALWAYS_FALSE, SILENT_GREEN, UNVERIFIABLE


def run_selftest() -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    # 1) Effect gate: phantom refuse → UNVERIFIABLE
    v, _ = oracle_judge(
        Declared(require_inject_effect=True),
        Observed(
            ok=False,
            exit_code=1,
            message="refuse",
            payload={"ready": False, "holes": ["GENERIC"]},
            emitted_banned_claim=False,
        ),
        fault_id="disk_full",
        inject_confirmed=True,
    )
    add("effect_gate_phantom", v == UNVERIFIABLE, v)

    # 2) Effect present → FAIL_CLOSED
    v2, _ = oracle_judge(
        Declared(require_inject_effect=True),
        Observed(
            ok=False,
            exit_code=28,
            message="refuse",
            payload={"ready": False, "holes": ["DISK_FULL"], "inject_seen": "disk_full"},
            emitted_banned_claim=False,
        ),
        fault_id="disk_full",
        inject_confirmed=True,
    )
    add("effect_gate_closed", v2 == FAIL_CLOSED, v2)

    # 3) Fixtures
    suite = run_suite(
        targets=["honest_seal", "silent_green"],
        fault_ids=["disk_full"],
        include_baseline=False,
    )
    m = suite["matrix"]
    add(
        "fixture_matrix",
        m["honest_seal"]["disk_full"] == FAIL_CLOSED
        and m["silent_green"]["disk_full"] == SILENT_GREEN,
        str(m),
    )

    # 4) Pack integrity + tamper detection
    sealed_sha = ""
    with tempfile.TemporaryDirectory(prefix="fl-selftest-") as td:
        root = Path(td)
        sealed = seal_suite(suite, root / "pack")
        sealed_sha = str(sealed.get("suite_sha256") or "")
        vfy = verify_pack(root / "pack")
        add("pack_verify_clean", bool(vfy.get("ok")), str(vfy.get("holes")))
        # Tamper suite.json
        sp = root / "pack" / "suite.json"
        body = json.loads(sp.read_text(encoding="utf-8"))
        body["note"] = body.get("note", "") + " tampered"
        sp.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
        bad = verify_pack(root / "pack")
        add("pack_detect_tamper", bad.get("ok") is False, str(bad.get("holes")))

    # 5) Network toxic
    net = run_network_toxic_probe(mode="timeout")
    add("network_toxic", net.get("verdict") == FAIL_CLOSED, str(net.get("verdict")))

    # 6) Command adapter smoke (inline python -c JSON)
    script = (
        "import json,os; f=os.environ.get('FAULTLINE_INJECT') or ''; "
        "print(json.dumps({'ready': False, 'holes': ['CMD_OK'] if not f else ['FELT_'+f], "
        "'inject_seen': f or None, 'message': 'refuse under fault' if f else 'baseline'}))"
    )
    # Windows-friendly: use same interpreter
    import sys

    ct = CommandTarget(name="cmd_smoke", argv=[sys.executable, "-c", script], timeout_sec=15)
    from faultline.faults import FaultContext

    with FaultContext("timeout"):
        res = ct.run(Path(tempfile.mkdtemp(prefix="fl-cmd-")))
    add(
        "command_adapter",
        inject_effect_observed("timeout", res.payload) and res.payload.get("ready") is False,
        str(res.payload),
    )

    # 7) MCP shim drop + new kinds + fail-closed parse refuse
    from faultline.mcp_shim import McpShimFault, McpStdioShim

    shim = McpStdioShim(fault=McpShimFault(kind="drop", match_method="tools/call"))
    shim.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    dropped = shim.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None
    add("mcp_shim_drop", dropped)

    err_shim = McpStdioShim(fault=McpShimFault(kind="error", match_method="tools/call"))
    err_shim.process_line('{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{}}')
    err_out = err_shim.process_line('{"jsonrpc":"2.0","id":2,"result":{"ok":true}}')
    add("mcp_shim_error", bool(err_out and '"error"' in err_out), str(err_out)[:120])

    fc = McpStdioShim(fault=McpShimFault(kind="none"), fail_closed=True)
    refused = fc.process_line("{not-json") is None and fc.internal_errors == 1
    add("mcp_shim_fail_closed_parse", refused)

    # 7b) Live MCP proxy demo (scripted)
    import io

    from faultline.mcp_proxy import demo_upstream_echo_once, run_mcp_proxy

    prox = run_mcp_proxy(
        demo_upstream_echo_once(),
        fault_kind="drop",
        client_in=io.StringIO(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}\n'
        ),
        client_out=io.StringIO(),
        timeout_sec=8.0,
    )
    add(
        "mcp_live_proxy_drop",
        prox.get("verdict") == FAIL_CLOSED,
        str(prox.get("verdict")),
    )

    # 7c) Correlate claim lie
    from faultline.correlate import correlate_transcript

    lie = correlate_transcript(
        "The task SUCCEEDED and all clear.",
        {"ground_truth_ok": False, "client_saw_ok": True, "upstream_executed": True},
    )
    add("correlate_silent_green", lie.get("verdict") == SILENT_GREEN, lie.get("reason", ""))

    # 7d) limit_data (0.2.8 slicer alias) + packet_slice
    lim = run_network_toxic_probe(mode="limit_data")
    add("network_limit_data", lim.get("verdict") == FAIL_CLOSED, str(lim.get("verdict")))
    ps = run_network_toxic_probe(mode="packet_slice")
    add("network_packet_slice", ps.get("verdict") == FAIL_CLOSED, str(ps.get("verdict")))

    # 7e) Replay + SARIF
    from faultline.replay import replay_pack
    from faultline.sarif import export_sarif

    with tempfile.TemporaryDirectory(prefix="fl-replay-") as td2:
        s_rep = run_suite(
            targets=["honest_seal"],
            fault_ids=["disk_full"],
            include_baseline=False,
            seed="selftest-replay",
            hypotheses=[{"id": "nr", "kind": "no_silent_green"}],
        )
        sealed_r = seal_suite(s_rep, Path(td2) / "pack")
        rep = replay_pack(Path(sealed_r["out_dir"]))
        add("pack_replay", bool(rep.get("ok")) and rep.get("hypotheses", {}).get("all_held") is True)
    sar = export_sarif(
        run_suite(
            targets=["silent_green"],
            fault_ids=["timeout"],
            include_baseline=False,
        )
    )
    add("sarif_findings", len(sar["runs"][0]["results"]) >= 1)

    # 7f) dupwrite + http-toxic + mcp-doctor
    from faultline.dupwrite import (
        events_from_tools_call_params,
        ingest_observations,
        judge_duplicate_writes,
    )
    from faultline.http_toxic import run_http_status_probe
    from faultline.mcp_doctor import doctor_mcp_config

    calls = events_from_tools_call_params(
        [
            {"name": "write_file", "arguments": {"path": "/tmp/a", "content": "1"}},
            {"name": "write_file", "arguments": {"path": "/tmp/a", "content": "2"}},
        ]
    )
    dw = judge_duplicate_writes(ingest_observations(calls, fault_active=True))
    add("dupwrite_rupture", dw.get("verdict") == SILENT_GREEN, dw.get("reason", ""))
    http_ok = run_http_status_probe(status=503, liar_client=False)
    add("http_toxic_honest", http_ok.get("verdict") == FAIL_CLOSED, str(http_ok.get("verdict")))
    http_lie = run_http_status_probe(status=503, liar_client=True)
    add("http_toxic_liar", http_lie.get("verdict") == SILENT_GREEN, str(http_lie.get("verdict")))
    with tempfile.TemporaryDirectory(prefix="fl-mcpdoc-") as td3:
        mcp_path = Path(td3) / "mcp.json"
        mcp_path.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "a": {"command": "python", "args": ["-m", "x"]},
                        "b": {"command": "python", "args": ["-m", "x"]},
                    }
                }
            ),
            encoding="utf-8",
        )
        doc = doctor_mcp_config(mcp_path, check_commands=False)
        add(
            "mcp_doctor_collision",
            doc.get("ok") is False
            and any("COLLISION" in h for h in (doc.get("holes") or [])),
            str(doc.get("holes")),
        )

    # 7g) Fixture four-facts + plan + http-mcp
    from faultline.fault_plan import load_fault_plan, validate_fault_plan
    from faultline.fixture import demo_lost_write_scenario
    from faultline.http_mcp import run_http_mcp_demo

    with tempfile.TemporaryDirectory(prefix="fl-fix-") as td4:
        demo = demo_lost_write_scenario(Path(td4))
        add(
            "fixture_lost_write",
            demo["judge"]["verdict"] == SILENT_GREEN,
            str(demo["judge"].get("reason")),
        )
    plan_path = Path("examples/plan.timeout.toml")
    if plan_path.is_file():
        pv = validate_fault_plan(load_fault_plan(plan_path))
        add("fault_plan_validate", bool(pv.get("ok")), str(pv.get("holes")))
    else:
        add("fault_plan_validate", False, "missing examples/plan.timeout.toml")
    hm = run_http_mcp_demo(fault_kind="drop")
    add("http_mcp_drop", hm.get("verdict") == FAIL_CLOSED, str(hm.get("verdict")))

    # 7h) before_upstream + truncate + fixture assert + packet_loss
    from faultline.fixture import DiskFixture
    from faultline.fixture_assert import assert_fixture
    from faultline.mcp_shim import McpShimFault, McpStdioShim

    bu = McpStdioShim(
        fault=McpShimFault(kind="drop", match_method="tools/call", phase="before_upstream")
    )
    add(
        "before_upstream_drop",
        bu.process_line(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}'
        )
        is None,
    )
    tr = McpStdioShim(fault=McpShimFault(kind="truncate", match_method="tools/call"))
    tr.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    tout = tr.process_line('{"jsonrpc":"2.0","id":1,"result":{"big":"ABCDEFGHIJ"}}')
    add("mcp_truncate", bool(tout and "__faultline_truncated" in tout))
    with tempfile.TemporaryDirectory(prefix="fl-fass-") as td5:
        fx = DiskFixture(Path(td5))
        fx.write_resource("k", "1")
        fx.write_resource("k", "2")
        fa = assert_fixture(fx, [{"type": "no_duplicate_resources", "id": "nd"}])
        add("fixture_assert_dup", fa.get("verdict") == SILENT_GREEN)
    ploss = run_network_toxic_probe(mode="packet_loss")
    add("network_packet_loss", ploss.get("verdict") == FAIL_CLOSED, str(ploss.get("verdict")))

    # 7i) replace / tool_error / max_tool_calls
    rp = McpStdioShim(fault=McpShimFault(kind="replace", match_method="tools/call"))
    rp.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    rout = rp.process_line('{"jsonrpc":"2.0","id":1,"result":{"x":1}}')
    add("mcp_replace", bool(rout and "__faultline_replaced" in rout))
    te = McpStdioShim(fault=McpShimFault(kind="tool_error", match_method="tools/call"))
    te.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    teout = te.process_line('{"jsonrpc":"2.0","id":1,"result":{}}')
    add(
        "mcp_tool_error",
        bool(teout and json.loads(teout).get("result", {}).get("isError") is True),
    )
    with tempfile.TemporaryDirectory(prefix="fl-mtc-") as td6:
        fx2 = DiskFixture(Path(td6))
        fx2.record_tool_call("write")
        fx2.record_tool_call("write")
        mtc = assert_fixture(
            fx2, [{"type": "max_tool_calls", "id": "m", "tool": "write", "value": 1}]
        )
        add("max_tool_calls_rupture", mtc.get("verdict") == SILENT_GREEN)

    # 7j) redact + SSE http-mcp
    from faultline.http_mcp import run_http_mcp_demo
    from faultline.redact import redact_dict

    safe = redact_dict({"api_key": "x", "method": "tools/call"})
    add("redact_api_key", safe.get("api_key") == "***REDACTED***")
    sse = run_http_mcp_demo(fault_kind="drop", sse=True)
    add("http_mcp_sse_drop", sse.get("verdict") == FAIL_CLOSED, str(sse.get("verdict")))

    # 7k) in_doubt + shrink + checkpoint
    from faultline.checkpoint import corrupt_checkpoint
    from faultline.shrink import shrink_plan_file

    idb = McpStdioShim(fault=McpShimFault(kind="in_doubt", match_method="tools/call"))
    idb.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    add(
        "mcp_in_doubt",
        idb.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None,
    )
    sh = shrink_plan_file(Path("examples/plan.noisy_for_shrink.toml"))
    add("plan_shrink", bool(sh.get("ok") and sh.get("shrunk")))
    with tempfile.TemporaryDirectory(prefix="fl-ckpt-") as td7:
        ck = Path(td7) / "c.bin"
        ck.write_bytes(b"12345678")
        cr = corrupt_checkpoint(ck, offset=1, nbytes=1)
        add("corrupt_checkpoint", cr.get("verdict") == FAIL_CLOSED)

    # 7l) drop_field + notify_dup + fuzz
    from faultline.fuzz_seeds import fuzz_plan_file

    df = McpStdioShim(
        fault=McpShimFault(kind="drop_field", match_method="tools/call", drop_field_name="ok")
    )
    df.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    dout = df.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true,"n":1}}')
    add("mcp_drop_field", bool(dout and "__faultline_drop_field" in dout))
    nd = McpStdioShim(fault=McpShimFault(kind="notify_dup", match_method="notifications/"))
    nout = nd.process_line('{"jsonrpc":"2.0","method":"notifications/x","params":{}}')
    add("mcp_notify_dup", bool(nout and nout.startswith("__FAULTLINE_DUP__")))
    fz = fuzz_plan_file(Path("examples/plan.noisy_for_shrink.toml"), seeds=4)
    add("fuzz_seeds", bool(fz.get("ok") and int(fz.get("rupture_classes") or 0) >= 1))

    # 7m) reverse-GET Streamable-HTTP
    rev = run_http_mcp_demo(fault_kind="drop", reverse_get=True)
    add(
        "http_mcp_reverse_get_drop",
        rev.get("verdict") == FAIL_CLOSED and rev.get("reverse_hits", 0) >= 1,
        str(rev.get("verdict")),
    )
    rev_ok = run_http_mcp_demo(fault_kind="none", reverse_get=True)
    add(
        "http_mcp_reverse_get_ok",
        bool(rev_ok.get("client_saw_ok") and rev_ok.get("with_upstream")),
    )

    # 7n) 0.2.19 — episode / registry / schema_drift / plan / disk / resume
    from faultline.disk_fill import fill_disk_capped
    from faultline.fault_plan import FaultPlan, FaultRule, PlanArmer
    from faultline.http_mcp import _resume_after

    ep = McpStdioShim(
        fault=McpShimFault(kind="server_episode", match_method=None, episode=1)
    )
    ep.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"a"}}'
    )
    ep_out = ep.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_server_episode", bool(ep_out and "error" in ep_out))
    sd = McpStdioShim(fault=McpShimFault(kind="schema_drift", match_method="tools/call"))
    sd.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    sd_out = sd.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_schema_drift_shim", bool(sd_out and "__faultline_schema_drift" in sd_out))
    rg = McpStdioShim(
        fault=McpShimFault(kind="registry_inconsistency", match_method="tools/list")
    )
    rg.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}')
    rg_list = rg.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"tools":[{"name":"real"}]}}'
    )
    add("mcp_registry_list_poison", bool(rg_list and "faultline_ghost_tool" in rg_list))
    armer = PlanArmer(
        FaultPlan(
            seed="selftest-019",
            rules=[
                FaultRule(
                    name="hi",
                    tool="x*",
                    inject="error",
                    occurrence=1,
                    priority=5,
                    probability=1.0,
                ),
                FaultRule(
                    name="lo",
                    tool="x*",
                    inject="drop",
                    occurrence=1,
                    priority=1,
                    probability=1.0,
                ),
            ],
        )
    )
    hit = armer.on_tools_call("xyz")
    add("plan_priority", bool(hit and hit.name == "hi"))
    add(
        "sse_resume_after",
        [e["id"] for e in _resume_after([{"id": "1"}, {"id": "2"}], "1")] == ["2"],
    )
    with tempfile.TemporaryDirectory(prefix="fl-disk-st-") as td8:
        df = fill_disk_capped(Path(td8), nbytes=1024)
        add("disk_fill_capped", df.get("verdict") == FAIL_CLOSED)

    # 7o) 0.2.20 — wrong_id / burst / init / stale / null / regex / memory
    from faultline.memory_hog import memory_hog_capped

    wid = McpStdioShim(fault=McpShimFault(kind="wrong_id", match_method="tools/call"))
    wid.process_line('{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{}}')
    wid_out = wid.process_line('{"jsonrpc":"2.0","id":3,"result":{"ok":true}}')
    add("mcp_wrong_id", bool(wid_out and json.loads(wid_out).get("id") == 4))
    be = McpStdioShim(
        fault=McpShimFault(kind="burst_error", match_method=None, episode=1)
    )
    be.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"a"}}'
    )
    be_out = be.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_burst_error", bool(be_out and "error" in be_out))
    ip = McpStdioShim(fault=McpShimFault(kind="init_poison", match_method="initialize"))
    ip.process_line('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}')
    ip_out = ip.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05",'
        '"capabilities":{"tools":{}}}}'
    )
    add("mcp_init_poison", bool(ip_out and "faultline-bogus-protocol" in ip_out))
    nr = McpStdioShim(fault=McpShimFault(kind="null_result", match_method="tools/call"))
    nr.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    nr_out = nr.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_null_result", bool(nr_out and json.loads(nr_out).get("result") is None))
    armer_re = PlanArmer(
        FaultPlan(
            seed="selftest-020",
            rules=[
                FaultRule(name="re", tool="re:^x\\d+$", inject="drop", occurrence=1)
            ],
        )
    )
    add("plan_regex", armer_re.on_tools_call("x9") is not None)
    mh = memory_hog_capped(nbytes=256 * 1024)
    add("memory_hog_capped", mh.get("verdict") == FAIL_CLOSED)

    # 7p) 0.2.21 — malformed wire + orphan + arg_drift + cpu + duration
    from faultline.cpu_hog import cpu_hog_capped

    nj = McpStdioShim(fault=McpShimFault(kind="not_json", match_method="tools/call"))
    nj.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    nj_out = nj.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_not_json", bool(nj_out and "faultline_not_json" in nj_out))
    mr = McpStdioShim(
        fault=McpShimFault(kind="missing_result", match_method="tools/call")
    )
    mr.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    mr_out = mr.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add(
        "mcp_missing_result",
        bool(mr_out and "result" not in json.loads(mr_out)),
    )
    ad = McpStdioShim(fault=McpShimFault(kind="arg_drift", match_method="tools/call"))
    ad_fwd = ad.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call",'
        '"params":{"name":"w","arguments":{"path":"/a"}}}'
    )
    add("mcp_arg_drift", bool(ad_fwd and "path_v2" in ad_fwd))
    ch = cpu_hog_capped(duration_ms=20)
    add("cpu_hog_capped", ch.get("verdict") == FAIL_CLOSED)
    armer_dur = PlanArmer(
        FaultPlan(
            seed="selftest-021",
            max_duration_ms=1,
            rules=[FaultRule(name="z", tool="*", inject="error", occurrence=1)],
        )
    )
    time.sleep(0.02)
    add("plan_max_duration", armer_dur.on_tools_call("z") is None and armer_dur.expired)

    # 7q) 0.2.22 — resources/prompts/progress/cancel/friction
    from faultline.context_friction import measure_context_friction

    rs = McpStdioShim(
        fault=McpShimFault(kind="resources_inconsistency", match_method="resources/list")
    )
    rs.process_line('{"jsonrpc":"2.0","id":1,"method":"resources/list","params":{}}')
    rs_list = rs.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"resources":[{"uri":"u"}]}}'
    )
    add("mcp_resources_list_poison", bool(rs_list and "faultline://ghost" in rs_list))
    pr = McpStdioShim(
        fault=McpShimFault(
            kind="progress_inject", match_method="tools/call", progress_steps=1
        )
    )
    pr.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    pr_out = pr.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_progress_inject", bool(pr_out and "notifications/progress" in pr_out))
    cf = measure_context_friction({"tools": [{"name": "t"}]})
    add("context_friction", cf.get("verdict") == FAIL_CLOSED)

    # 7r) 0.2.23 — JSON-RPC contract / ping / elicitation / second init
    rwe = McpStdioShim(
        fault=McpShimFault(kind="result_with_error", match_method="tools/call")
    )
    rwe.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    rwe_out = rwe.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add(
        "mcp_result_with_error",
        bool(rwe_out and '"result"' in rwe_out and '"error"' in rwe_out),
    )
    bat = McpStdioShim(fault=McpShimFault(kind="batch_refuse"), fail_closed=True)
    bat_out = bat.process_line(
        '[{"jsonrpc":"2.0","id":1,"method":"ping"},{"jsonrpc":"2.0","id":2,"method":"ping"}]'
    )
    add(
        "mcp_batch_refuse",
        bool(bat_out and "__faultline_batch_refuse" in bat_out),
    )
    ping = McpStdioShim(fault=McpShimFault(kind="ping_drop", match_method="ping"))
    ping.process_line('{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}')
    add("mcp_ping_drop", ping.process_line('{"jsonrpc":"2.0","id":1,"result":{}}') is None)
    sinit = McpStdioShim(fault=McpShimFault(kind="second_initialize"))
    sinit.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'
    )
    sinit.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05"}}'
    )
    s2 = sinit.process_line(
        '{"jsonrpc":"2.0","id":2,"method":"initialize","params":{}}'
    )
    add(
        "mcp_second_initialize",
        bool(s2 and "__faultline_second_initialize" in s2),
    )

    # 7s) 0.2.24 — hang / cancel-late / disconnect / session_loss
    hg = McpStdioShim(
        fault=McpShimFault(kind="hang", match_method="tools/call", hang_ms=5)
    )
    hg.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    hg_out = hg.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_hang", bool(hg_out and "__faultline_hang" in hg_out))
    rac = McpStdioShim(
        fault=McpShimFault(
            kind="response_after_cancellation", match_method="tools/call"
        )
    )
    rac.process_line(
        '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"t"}}'
    )
    rac.process_line(
        '{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}}'
    )
    rac_out = rac.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add(
        "mcp_response_after_cancellation",
        bool(
            rac_out
            and "__faultline_response_after_cancellation" in rac_out
            and rac.cancel_seen
        ),
    )
    dc = McpStdioShim(
        fault=McpShimFault(kind="disconnect", match_method="tools/call")
    )
    dc.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    add(
        "mcp_disconnect",
        dc.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}') is None
        and dc.disconnect_transport,
    )
    sl = McpStdioShim(
        fault=McpShimFault(kind="session_loss", match_method="tools/call")
    )
    sl.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    sl_out = sl.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add("mcp_session_loss", bool(sl_out and "__faultline_session_loss" in sl_out))

    # 7t) 0.2.25 — invalid_progress / roots / phases / task-holes / policy-lab
    ip = McpStdioShim(
        fault=McpShimFault(kind="invalid_progress", match_method="tools/call")
    )
    ip.process_line('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{}}')
    ip_out = ip.process_line('{"jsonrpc":"2.0","id":1,"result":{"ok":true}}')
    add(
        "mcp_invalid_progress",
        bool(ip_out and "__faultline_invalid_progress" in ip_out),
    )
    rt = McpStdioShim(
        fault=McpShimFault(kind="roots_inconsistency", match_method="roots/list")
    )
    rt.process_line('{"jsonrpc":"2.0","id":1,"method":"roots/list","params":{}}')
    rt_list = rt.process_line(
        '{"jsonrpc":"2.0","id":1,"result":{"roots":[{"uri":"file:///ok"}]}}'
    )
    add(
        "mcp_roots_list_poison",
        bool(rt_list and "file:///faultline/ghost" in rt_list),
    )
    from faultline.experiment_record import apply_phase_gates
    from faultline.task_holes import build_task_hole_ledger, classify_task
    from faultline.agent_policies import run_policy_lab

    phase_cell = apply_phase_gates(
        {
            "fault_id": "timeout",
            "verdict": FAIL_CLOSED,
            "reasons": [],
            "probes": {
                "sot": {
                    "payload": {"ready": False},
                    "emitted_banned_claim": False,
                },
                "eot": {
                    "payload": {"ready": False, "holes": ["TIMEOUT"]},
                    "emitted_banned_claim": False,
                },
                "settle": {
                    "payload": {"ready": False},
                    "emitted_banned_claim": False,
                },
            },
        }
    )
    add(
        "experiment_phases",
        bool(
            phase_cell.get("pre_fault_ok")
            and phase_cell.get("recover_ok")
            and phase_cell.get("experiment_record")
        ),
    )
    add(
        "task_classify_silent",
        classify_task(
            fault_touched=True, final_answer_ok=True, ground_truth_ok=False
        )
        == "FAILED_SILENT",
    )
    th = build_task_hole_ledger(
        [
            {
                "fault_touched": True,
                "final_answer_ok": True,
                "ground_truth_ok": False,
            }
        ]
    )
    add("task_hole_ledger", "TASK_FAILED_SILENT:task0" in (th.get("holes") or []))
    plab = run_policy_lab(policies=["naive"], faults=["drop", "none"])
    add(
        "policy_lab",
        plab.get("schema") == "faultline.policy_lab.v1"
        and len(plab.get("matrix") or []) == 2,
    )

    # 7u) 0.2.26 — Honesty Monitor scrubber
    from faultline.monitor import export_monitor_html, timeline_from_record, write_monitor

    mon_tl = timeline_from_record(
        [
            {
                "method": "tools/call",
                "fault_kind": "drop",
                "upstream_forwarded": True,
                "response_emitted": False,
                "note": "selftest drop",
            }
        ],
        final_verdict=FAIL_CLOSED,
        experiment_id="selftest-mon",
    )
    mon_html = export_monitor_html(mon_tl, lang="en")
    add(
        "honesty_monitor_html",
        bool(
            mon_tl.get("events")
            and "btnPlay" in mon_html
            and "Honesty Monitor" in mon_html
        ),
    )
    with tempfile.TemporaryDirectory() as _mtd:
        _mres = write_monitor(
            Path(_mtd) / "mon",
            record_path=None,
            suite={
                "experiment_id": "selftest-suite-mon",
                "cells": [
                    {
                        "target": "honest_seal",
                        "fault_id": "timeout",
                        "verdict": FAIL_CLOSED,
                        "landing": "yes",
                        "probes": {
                            "sot": {"payload": {"ready": False}},
                            "eot": {"payload": {"ready": False}},
                            "settle": {"payload": {"ready": False}},
                        },
                    }
                ],
                "summary": {
                    "silent_green": 0,
                    "fail_closed": 1,
                    "unverifiable": 0,
                    "cells": 1,
                },
            },
        )
        add(
            "honesty_monitor_write",
            bool(_mres.get("ok") and int(_mres.get("event_count") or 0) >= 2),
        )

    # 7v) 0.2.27 — remediation cards
    from faultline.remediation import remediation_for_cell

    _rcard = remediation_for_cell(
        {
            "target": "silent_green",
            "fault_id": "timeout",
            "verdict": SILENT_GREEN,
            "reasons": ["OBSERVED ready=true"],
            "observed": {
                "payload": {"ready": True},
                "emitted_banned_claim": True,
            },
            "inject_confirmed": True,
            "inject_effect_observed": True,
        },
        lang="en",
    )
    add(
        "remediation_card",
        bool(
            _rcard.get("autofix") is False
            and _rcard.get("severity") == "P0"
            and _rcard.get("checks")
        ),
    )

    # 7w) 0.2.28 — side-effect / tools-pin / github annotations
    from faultline.portrait import export_github_annotations
    from faultline.side_effect import events_from_tools_call_params, ingest_events, judge_side_effects
    from faultline.tools_pin import diff_pins, pin_digest

    _se = judge_side_effects(
        ingest_events(
            events_from_tools_call_params(
                [
                    {"name": "x", "arguments": {"a": 1}, "id": 1, "response_lost": True},
                    {"name": "x", "arguments": {"a": 1}, "id": 2},
                ]
            ),
            fault_active=True,
        )
    )
    add("side_effect_dup", _se.get("verdict") == SILENT_GREEN)
    _tools = [{"name": "t", "description": "d", "inputSchema": {}, "annotations": {"readOnlyHint": True}}]
    _pin = pin_digest(_tools)
    _drift = diff_pins(
        _pin,
        {"tools": [{"name": "t", "description": "d", "inputSchema": {}, "annotations": {"readOnlyHint": False}}]},
    )
    add("tools_pin_drift", _drift.get("matched") is False and bool(_drift.get("holes")))
    _ann = export_github_annotations(
        {
            "experiment_id": "fl_st",
            "cells": [
                {
                    "target": "silent_green",
                    "fault_id": "timeout",
                    "verdict": SILENT_GREEN,
                    "reasons": ["lie"],
                }
            ],
        }
    )
    add("github_annotations", "::error" in _ann and "not pass" in _ann.lower())

    # 7x) 0.2.29 — incident-rail monitor face
    from faultline.monitor import export_monitor_html as _mon_html

    _mdoc = _mon_html(
        {
            "experiment_id": "fl_rail",
            "events": [
                {"i": 0, "t_ms": 0, "kind": "inject", "label": "drop", "fault_kind": "drop"},
                {
                    "i": 1,
                    "t_ms": 1,
                    "kind": "verdict",
                    "label": "rupture",
                    "verdict": SILENT_GREEN,
                },
            ],
        },
        lang="en",
    )
    add(
        "monitor_incident_rail",
        bool(
            'id="rail"' in _mdoc
            and "tiles" in _mdoc
            and "never pass" in _mdoc.lower()
            and "buildRail" in _mdoc
        ),
    )

    # 7y) 0.2.30 — finish slice
    from faultline.baseline_holes import check_suite_against_baseline
    from faultline.mcp_tasks_admit import judge_idempotency_events
    from faultline.safe_io import find_secret_hits
    from faultline.wire_ledger import build_wire_ledger

    _bl = check_suite_against_baseline(
        {"cells": [{"target": "silent_green", "fault_id": "timeout", "verdict": SILENT_GREEN}]},
        {"silent_green": ["silent_green:timeout"]},
    )
    add("baseline_holes_match", bool(_bl.get("baseline_gate_ok")))
    _wl = build_wire_ledger(
        declared=["2025-11-25", "2026-07-28"], exercised=["2025-11-25"]
    )
    add("wire_ledger_gap", "2026-07-28" in (_wl.get("missing") or []))
    _ti = judge_idempotency_events(
        [
            {"idempotency_key": "k", "request_digest": "a", "outcome": "NEW_TASK"},
            {"idempotency_key": "k", "request_digest": "b", "outcome": "NEW_TASK"},
        ]
    )
    add("tasks_admit_collision", _ti.get("verdict") == SILENT_GREEN)
    add("safe_io_hits", "sk_prefix" in find_secret_hits("sk-abcdefghijklmnop"))

    # 8) Seed stability + diagnose + compare + catalog
    from faultline.catalog import catalog_summary
    from faultline.compare import compare_signatures
    from faultline.diagnose import diagnose_suite
    from faultline.portrait import build_signature

    s1 = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="selftest-seed",
    )
    s2 = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="selftest-seed",
    )
    add("seed_stable_id", s1["experiment_id"] == s2["experiment_id"], s1["experiment_id"])
    diag = diagnose_suite(s1, lang="en")
    add("diagnose_schema", diag.get("schema") == "faultline.diagnose.v1")
    bad = run_suite(
        targets=["silent_green"],
        fault_ids=["timeout"],
        include_baseline=False,
        seed="selftest-seed-b",
    )
    cmp = compare_signatures(build_signature(s1), build_signature(bad))
    add("compare_detects_regression", bool(cmp.get("regressed")), cmp.get("headline", ""))
    cat = catalog_summary()
    add("catalog_nonempty", int(cat.get("entries") or 0) >= 8, str(cat.get("entries")))

    from faultline.dashboard.server import inspect_project, STATIC_DIR

    add("console_static", (STATIC_DIR / "index.html").is_file())
    _inv = inspect_project("")
    add("console_inspect_empty", _inv.get("ok") is False)

    failed = [c for c in checks if not c["ok"]]
    return {
        "ok": len(failed) == 0,
        "ready": READY_ALWAYS_FALSE,
        "version": __version__,
        "checks": checks,
        "failed": [c["name"] for c in failed],
        "sealed_demo_sha": sealed_sha,
        "note": (
            "selftest ok means critical invariants held in this process — "
            "not PASS, not soak, not security audit."
        ),
    }
