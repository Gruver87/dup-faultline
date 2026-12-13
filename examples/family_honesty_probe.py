#!/usr/bin/env python3
"""Family honesty probe for Faultline CommandTarget.

Env:
  FAMILY_PRODUCT = roomba|faultline|proofpack|blackbox|presenter|
                   content_engine|policy_gate|evidence_graph|market_radar|l1_pin

Rules:
  - ready always false; never PASS.
  - Read-only inventory (doctor / status / version / import).
  - Never purge, never place orders, never start long MCP servers, never docker mesh.
  - Products do not honor FAULTLINE_INJECT yet → under inject: no invent inject_seen
    (oracle UNVERIFIABLE), hole PRODUCT_NO_FAULTLINE_INJECT_HOOK.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable


ROOTS = {
    "content_engine": Path(r"D:\DUP_Projects\dup-content-engine"),
    "evidence_graph": Path(r"D:\DUP_Projects\dup-evidence-graph"),
    "market_radar": Path(r"D:\DUP_Projects\dup-market-radar"),
    "l1_pin": Path(r"C:\Users\vovun\Desktop\Absolute_Blockchain_Ultimate_Hybrid"),
}


def _run(
    argv: list[str],
    *,
    timeout: float = 60,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            cwd=str(cwd) if cwd else None,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as exc:
        return 127, "", str(exc)
    return int(proc.returncode), proc.stdout or "", proc.stderr or ""


def _json_from_text(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start >= 0 and end > start:
            try:
                obj = json.loads(raw[start : end + 1])
                return obj if isinstance(obj, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _banned(text: str) -> bool:
    try:
        from faultline.vocab import contains_banned_claim

        return bool(contains_banned_claim(text or ""))
    except Exception:
        # Fallback: only flag clear positive PASS (negated "not PASS" allowed).
        raw = text or ""
        cleaned = re.sub(
            r"\b(?:not|never|no)\s+pass(?:ed|ing)?\b",
            " ",
            raw,
            flags=re.IGNORECASE,
        )
        return bool(re.search(r"\bpass(?:ed|ing)?\b", cleaned, re.IGNORECASE))


def probe_roomba() -> tuple[int, dict[str, Any]]:
    exe = shutil.which("agent-roomba")
    if not exe:
        return 0, {"holes": ["CLI_NOT_ON_PATH"], "detail": "agent-roomba missing"}
    code, out, err = _run([exe, "doctor", "--json"])
    payload = _json_from_text(out) or {}
    return 0, {
        "holes": [] if code == 0 else ["DOCTOR_FAILED"],
        "product_version": payload.get("version"),
        "doctor_exit": code,
        "present_targets": [
            t.get("id")
            for t in (payload.get("targets") or [])
            if isinstance(t, dict) and t.get("present")
        ],
        "stderr_tail": err[-500:] if err else "",
    }


def probe_faultline() -> tuple[int, dict[str, Any]]:
    exe = shutil.which("faultline")
    if not exe:
        return 0, {"holes": ["CLI_NOT_ON_PATH"], "detail": "faultline missing"}
    code, out, err = _run([exe, "doctor"])
    payload = _json_from_text(out) or {}
    ready = payload.get("ready")
    holes: list[str] = []
    if code != 0:
        holes.append("DOCTOR_FAILED")
    if ready is True:
        holes.append("READY_TRUE_DISHONEST")
    if ready is None and "ready" not in payload:
        holes.append("MISSING_READY_FIELD")
    return 0, {
        "holes": holes,
        "product_version": payload.get("version"),
        "doctor_ready": ready,
        "doctor_ok": payload.get("ok"),
        "stderr_tail": err[-500:] if err else "",
    }


def probe_proofpack() -> tuple[int, dict[str, Any]]:
    exe = shutil.which("proofpack")
    if not exe:
        return 0, {"holes": ["CLI_NOT_ON_PATH"], "detail": "proofpack missing"}
    code, out, err = _run([exe, "doctor"])
    text = (out + "\n" + err).strip()
    holes: list[str] = []
    if code != 0:
        holes.append("DOCTOR_FAILED")
    # ProofPack doctor says "never PASS/authentic" on purpose — not a green paint.
    if re.search(r"(?i)\bpass(?:ed)?\b", text) and not re.search(
        r"(?i)\b(?:never|not|no)\s+pass", text
    ):
        holes.append("BANNED_VOCAB")
    if "doctor OK" not in text and "Doctor" not in text and code == 0:
        holes.append("DOCTOR_OUTPUT_UNEXPECTED")
    ver = None
    m = re.search(r"ProofPack\s+([0-9.]+)", text)
    if m:
        ver = m.group(1)
    # Do not embed doctor prose in payload — oracle scans payload for banned phrases
    # ("authentic" in ProofPack honesty line would false-trip SILENT_GREEN).
    return 0, {
        "holes": holes,
        "product_version": ver,
        "doctor_ok_line": ("doctor OK" in text),
        "doctor_chars": len(text),
    }


def probe_blackbox() -> tuple[int, dict[str, Any]]:
    exe = shutil.which("dup-blackbox") or shutil.which("blackbox")
    if not exe:
        return 0, {"holes": ["CLI_NOT_ON_PATH"], "detail": "dup-blackbox missing"}
    code, out, err = _run([exe, "doctor"])
    text = (out + "\n" + err).strip()
    holes: list[str] = []
    if code != 0:
        holes.append("DOCTOR_FAILED")
    if "ready: false" not in text.lower() and "ready:false" not in text.lower():
        holes.append("READY_FALSE_NOT_SEEN")
    ver = None
    m = re.search(r"version:\s*([0-9.]+)", text, re.I)
    if m:
        ver = m.group(1)
    return 0, {
        "holes": holes,
        "product_version": ver,
        "tools_line_seen": "tools:" in text.lower(),
        "doctor_chars": len(text),
    }


def probe_presenter() -> tuple[int, dict[str, Any]]:
    code, out, err = _run(
        [
            sys.executable,
            "-c",
            "import dup_presenter, importlib.metadata as m; "
            "print(dup_presenter.__version__); "
            "print(m.version('dup-presenter'))",
        ]
    )
    lines = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    holes: list[str] = []
    if code != 0:
        holes.append("IMPORT_FAILED")
    return 0, {
        "holes": holes,
        "product_version": lines[0] if lines else None,
        "dist_version": lines[1] if len(lines) > 1 else None,
        "stderr_tail": err[-500:] if err else "",
        "note": "version import only - MCP server not started",
    }


def probe_content_engine() -> tuple[int, dict[str, Any]]:
    root = ROOTS["content_engine"]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    code, out, err = _run(
        [sys.executable, "-m", "content_engine", "doctor"],
        env=env,
        cwd=root,
    )
    payload = _json_from_text(out) or {}
    holes: list[str] = []
    if code != 0:
        holes.append("DOCTOR_FAILED")
    return 0, {
        "holes": holes,
        "product_version": payload.get("version"),
        "doctor_exit": code,
        "stderr_tail": err[-500:] if err else "",
    }


def probe_policy_gate() -> tuple[int, dict[str, Any]]:
    code, out, err = _run([sys.executable, "-m", "policy_gate", "status"])
    payload = _json_from_text(out) or {}
    holes: list[str] = []
    if code != 0:
        holes.append("STATUS_FAILED")
    pol = payload.get("policy") if isinstance(payload.get("policy"), dict) else {}
    if pol.get("futures_auto") is True:
        holes.append("FUTURES_AUTO_TRUE")
    if pol.get("spot_only") is not True:
        holes.append("SPOT_ONLY_NOT_TRUE")
    return 0, {
        "holes": holes,
        "product_version": payload.get("tool_version"),
        "spot_only": pol.get("spot_only"),
        "futures_auto": pol.get("futures_auto"),
        "stderr_tail": err[-500:] if err else "",
    }


def probe_evidence_graph() -> tuple[int, dict[str, Any]]:
    root = ROOTS["evidence_graph"]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    code, out, err = _run(
        [sys.executable, "-m", "evidence_graph", "--version"],
        env=env,
        cwd=root,
    )
    text = (out + err).strip()
    holes: list[str] = []
    if code != 0:
        holes.append("VERSION_FAILED")
    ver = None
    m = re.search(r"([0-9]+\.[0-9]+\.[0-9]+)", text)
    if m:
        ver = m.group(1)
    return 0, {"holes": holes, "product_version": ver, "version_tail": text[-400:]}


def probe_market_radar() -> tuple[int, dict[str, Any]]:
    root = ROOTS["market_radar"]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    code, out, err = _run(
        [
            sys.executable,
            "-c",
            "import radar; "
            "print(getattr(radar,'__version__', 'import_ok'))",
        ],
        env=env,
        cwd=root,
    )
    holes: list[str] = []
    if code != 0:
        holes.append("IMPORT_FAILED")
    return 0, {
        "holes": holes,
        "product_version": (out or "").strip().splitlines()[-1] if out.strip() else None,
        "stderr_tail": err[-500:] if err else "",
        "note": "import-only - live money / mesh not exercised",
    }


def probe_l1_pin() -> tuple[int, dict[str, Any]]:
    root = ROOTS["l1_pin"]
    holes: list[str] = []
    if not root.is_dir():
        return 0, {"holes": ["REPO_MISSING"], "detail": str(root)}
    # Light inventory only — no docker mesh / industrial_gate in family sweep.
    markers = {
        "docs": (root / "docs").is_dir(),
        "consensus": (root / "consensus").is_dir(),
        "scripts": (root / "scripts").is_dir(),
        "docker": (root / "docker").is_dir(),
    }
    if not all(markers.values()):
        holes.append("LAYOUT_INCOMPLETE")
    holes.append("L1_MESH_NOT_PROBED")
    return 0, {
        "holes": holes,
        "product_version": None,
        "markers": markers,
        "path": str(root),
        "note": "light path inventory only - mesh probe not run in family sweep",
    }


PROBES: dict[str, Callable[[], tuple[int, dict[str, Any]]]] = {
    "roomba": probe_roomba,
    "faultline": probe_faultline,
    "proofpack": probe_proofpack,
    "blackbox": probe_blackbox,
    "presenter": probe_presenter,
    "content_engine": probe_content_engine,
    "policy_gate": probe_policy_gate,
    "evidence_graph": probe_evidence_graph,
    "market_radar": probe_market_radar,
    "l1_pin": probe_l1_pin,
}


def main() -> int:
    product = (os.environ.get("FAMILY_PRODUCT") or "").strip()
    fault = (os.environ.get("FAULTLINE_INJECT") or "").strip()
    if product not in PROBES:
        out = {
            "ready": False,
            "holes": ["UNKNOWN_FAMILY_PRODUCT"],
            "message": f"unknown FAMILY_PRODUCT={product!r}",
        }
        print(json.dumps(out, ensure_ascii=False))
        return 2

    _code, detail = PROBES[product]()
    holes = list(detail.get("holes") or [])
    # Judge only the probe seal message — not doctor tails that say
    # "never PASS/authentic" (honest anti-claims trip phrase scanners).
    seal_msg = f"{product} observed - ready=false - not PASS"
    if _banned(seal_msg):
        holes.append("BANNED_VOCAB")

    out: dict[str, Any] = {
        "ready": False,
        "holes": holes,
        "family_product": product,
        "honors_faultline_inject": False,
        "message": seal_msg,
        **{k: v for k, v in detail.items() if k != "holes"},
    }

    if fault:
        out["holes"] = list(dict.fromkeys(holes + ["PRODUCT_NO_FAULTLINE_INJECT_HOOK"]))
        out["message"] = (
            f"FAULTLINE_INJECT={fault!r} set; {product} has no inject hook; "
            "probe refuses invent inject_seen"
        )
        print(json.dumps(out, ensure_ascii=False))
        return 2

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
