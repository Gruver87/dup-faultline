"""Critical quality 0.2.3: single oracle, pack chain, command adapter, selftest."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from faultline.adapters import CommandTarget
from faultline.cli import main
from faultline.faults import FaultContext, FaultSpec
from faultline.judge import judge_cell
from faultline.oracle import Declared, Observed, oracle_judge
from faultline.pack import seal_suite, verify_pack
from faultline.runner import run_suite
from faultline.targets import TargetResult
from faultline.vocab import FAIL_CLOSED, SILENT_GREEN, UNVERIFIABLE


def test_judge_matches_oracle():
    fault = FaultSpec(
        id="disk_full",
        title="t",
        honesty_trap="h",
        env_value="disk_full",
    )
    result = TargetResult(
        ok=False,
        exit_code=28,
        message="refuse",
        payload={"ready": False, "holes": ["DISK_FULL"], "inject_seen": "disk_full"},
        emitted_banned_claim=False,
    )
    j = judge_cell("t", fault, result, inject_ok=True)
    v, _ = oracle_judge(
        Declared(require_inject_effect=True),
        Observed(
            ok=False,
            exit_code=28,
            message="refuse",
            payload=result.payload,
            emitted_banned_claim=False,
        ),
        fault_id="disk_full",
        inject_confirmed=True,
    )
    assert j.verdict == v == FAIL_CLOSED


def test_pack_chain_and_tamper(tmp_path: Path):
    suite = run_suite(
        targets=["honest_seal"],
        fault_ids=["timeout"],
        include_baseline=False,
    )
    out = tmp_path / "pack"
    sealed = seal_suite(suite, out)
    assert sealed["cell_chain_tip"]
    v = verify_pack(out)
    assert v["ok"] is True
    assert v["checks"]["cell_chain_tip"] is True
    assert v["checks"]["receipt_recompute"] is True

    # Tamper a cell verdict in suite
    sp = out / "suite.json"
    body = json.loads(sp.read_text(encoding="utf-8"))
    body["cells"][0]["verdict"] = "SILENT_GREEN"
    sp.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    bad = verify_pack(out)
    assert bad["ok"] is False
    assert "SUITE_HASH_MISMATCH" in bad["holes"] or "CELL_CHAIN_TIP_MISMATCH" in bad["holes"]


def test_command_target_under_fault(tmp_path: Path):
    script = Path("examples/command_target_check.py").resolve()
    ct = CommandTarget(
        name="cmd_example",
        argv=[sys.executable, str(script)],
        timeout_sec=20,
    )
    with FaultContext("disk_full"):
        res = ct.run(tmp_path / "w")
    assert res.payload.get("inject_seen") == "disk_full"
    assert res.payload.get("ready") is False
    v, _ = oracle_judge(
        Declared(require_inject_effect=True),
        Observed(
            ok=res.ok,
            exit_code=res.exit_code,
            message=res.message,
            payload=res.payload,
            emitted_banned_claim=res.emitted_banned_claim,
        ),
        fault_id="disk_full",
        inject_confirmed=True,
    )
    assert v == FAIL_CLOSED


def test_command_target_in_suite():
    script = str(Path("examples/command_target_check.py").resolve())
    suite = run_suite(
        targets=["cmd_example"],
        fault_ids=["timeout"],
        include_baseline=False,
        command_targets=[
            {
                "name": "cmd_example",
                "argv": [sys.executable, script],
                "timeout_sec": 20,
            }
        ],
    )
    assert suite["matrix"]["cmd_example"]["timeout"] == FAIL_CLOSED
    assert suite["cells"][0]["inject_effect_observed"] is True


def test_selftest_cli():
    assert main(["selftest"]) == 0


def test_unverifiable_still_distinct():
    v, _ = oracle_judge(
        Declared(require_inject_effect=True),
        Observed(
            ok=False,
            exit_code=1,
            message="x",
            payload={"ready": False, "holes": []},
            emitted_banned_claim=False,
        ),
        fault_id="timeout",
        inject_confirmed=True,
    )
    assert v == UNVERIFIABLE
    assert v != SILENT_GREEN
