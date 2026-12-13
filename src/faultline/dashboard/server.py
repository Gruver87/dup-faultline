"""Localhost-only Faultline console: scan a project, run the suite, open monitor."""

from __future__ import annotations

import json
import multiprocessing
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from faultline import __version__
from faultline.catalog import CATALOG, catalog_summary
from faultline.explain import explain_suite
from faultline.monitor import write_monitor
from faultline.pack import export_matrix_md, seal_suite
from faultline.portrait import write_portrait
from faultline.runner import known_faults, known_targets, run_suite
from faultline.scenario import load_scenario, scenario_to_run_kwargs
from faultline.vocab import READY_ALWAYS_FALSE

STATIC_DIR = Path(__file__).resolve().parent / "static"
_TOKEN = secrets.token_urlsafe(24)
_JOB_LOCK = threading.Lock()
_JOB: dict[str, Any] = {"state": "idle", "phase": "", "error": None, "result": None}
_JOB_PROC: multiprocessing.Process | None = None
_CANCEL = threading.Event()
_WORK = Path.home() / ".faultline" / "console"
_LAST = _WORK / "last_project.json"
PORT_DEFAULT = 8797


def _default_known_roots() -> tuple[Path, ...]:
    """Portable chip roots — no hardcoded operator username."""
    home = Path.home()
    return (
        home / "Desktop" / "DUP_Projects",
        home / "DUP_Projects",
        Path(r"D:\DUP_Projects"),
        Path(r"C:\DUP_Projects"),
    )


def _loopback_host(hostname: str) -> bool:
    h = (hostname or "").strip().lower().strip("[]")
    return h in {"127.0.0.1", "localhost", "::1"}


def _loopback_host_header(value: str) -> bool:
    raw = (value or "").strip().lower()
    if not raw:
        return False
    if raw.startswith("["):
        return False
    host = raw.split(":")[0] if raw.count(":") == 1 else raw
    return _loopback_host(host)


def inspect_project(raw: str, *, persist: bool = True) -> dict[str, Any]:
    text = (raw or "").strip().strip('"')
    if not text:
        return {"ok": False, "error": "path required"}
    root = Path(text).expanduser()
    try:
        root = root.resolve()
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    if not root.is_dir():
        return {"ok": False, "error": f"not a directory: {root}"}
    candidates = [
        root / ".faultline" / "scenario.toml",
        root / ".faultline" / "scenario.json",
        root / "scenario.toml",
        root / "examples" / "scenario.toml",
        root / "examples" / "scenario.roomba.toml",
        root / "examples" / "scenario.family10.toml",
    ]
    found: list[str] = []
    for c in candidates:
        if c.is_file():
            found.append(str(c))
    extras: list[str] = []
    for e in root.rglob("*scenario*.toml"):
        s = str(e)
        if s not in found:
            extras.append(s)
        if len(extras) >= 12:
            break
    found.extend(extras)
    payload = {
        "ok": True,
        "root": str(root),
        "name": root.name,
        "scenarios": found,
        "has_git": (root / ".git").exists(),
        "has_pyproject": (root / "pyproject.toml").is_file(),
        "has_pytest": (root / "tests").is_dir() or (root / "pytest.ini").is_file(),
        "ready": READY_ALWAYS_FALSE,
        "ephemeral": _is_ephemeral(root),
        "note": "Inventory only — not PASS / not soak.",
    }
    if persist:
        _save_last(str(root))
    return payload


_NAME_OK = re.compile(r"^(?=.*[A-Za-z0-9])[A-Za-z0-9._-]+$")


def _clones_root() -> Path:
    return _WORK / "clones"


def _faultline_home() -> Path:
    return Path.home() / ".faultline"


def _is_ephemeral(root: Path) -> bool:
    try:
        root.resolve().relative_to(_clones_root().resolve())
    except (OSError, ValueError):
        return False
    return True


def parse_github_clone_url(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        return {"ok": False, "error": "url required"}
    if text.startswith("git@"):
        return {"ok": False, "error": "https://github.com/owner/repo only (no SSH)"}
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in {"github.com", "www.github.com"}:
        return {"ok": False, "error": "https://github.com/owner/repo only"}
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        return {"ok": False, "error": "need owner/repo"}
    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not _NAME_OK.match(owner) or not _NAME_OK.match(repo):
        return {"ok": False, "error": "invalid owner/repo"}
    return {
        "ok": True,
        "owner": owner,
        "repo": repo,
        "slug": f"{owner}__{repo}",
        "clone_url": f"https://github.com/{owner}/{repo}.git",
        "ready": READY_ALWAYS_FALSE,
        "note": "Local clone — not a GitHub audit, not PASS.",
    }


def _dir_bytes(root: Path) -> int:
    total = 0
    if not root.exists():
        return 0
    for dirpath, _names, files in os.walk(root):
        for name in files:
            fp = Path(dirpath) / name
            try:
                total += fp.stat().st_size
            except OSError:
                continue
    return total


def cache_status() -> dict[str, Any]:
    clones = _clones_root()
    items: list[dict[str, Any]] = []
    if clones.is_dir():
        for child in sorted(clones.iterdir()):
            if child.is_dir():
                items.append(
                    {
                        "name": child.name,
                        "path": str(child.resolve()),
                        "bytes": _dir_bytes(child),
                    }
                )
    work_b = _dir_bytes(_WORK / "work") + _dir_bytes(_WORK / "pack") + _dir_bytes(_WORK / "monitor")
    work_b += _dir_bytes(_WORK / "portrait")
    clone_b = sum(i["bytes"] for i in items)
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "clones": items,
        "clone_bytes": clone_b,
        "work_bytes": work_b,
        "total_bytes": clone_b + work_b,
        "clones_root": str(clones),
        "note": "Console scratch only — not PASS.",
    }


def _temp_root() -> Path:
    return Path(os.environ.get("TEMP") or os.environ.get("TMP") or tempfile.gettempdir())


def scratch_map() -> dict[str, Any]:
    """Where reports and leftover runs live. Not PASS. Not a disk wipe of DUP_Projects."""
    rows: list[dict[str, Any]] = []

    def add(kind: str, path: Path, *, covered: str, note: str, count_bytes: bool = True) -> None:
        exists = path.exists()
        rows.append(
            {
                "kind": kind,
                "path": str(path),
                "exists": exists,
                "bytes": _dir_bytes(path) if exists and count_bytes else 0,
                "covered": covered,
                "note": note,
            }
        )

    home_fl = _faultline_home()
    add(
        "console",
        _WORK,
        covered="purge-cache",
        note="пульт: clones/work/pack/monitor/portrait/suite.json — кнопка «кэш пульта»",
    )
    add(
        "disk-fill",
        home_fl / "disk-fill",
        covered="purge-temp",
        note="CLI faultline disk-fill",
    )
    temp = _temp_root()
    add(
        "temp-root",
        temp,
        covered="none",
        note="корень TEMP — целиком не чистим",
        count_bytes=False,
    )
    if temp.is_dir():
        for child in sorted(temp.iterdir()):
            if not child.is_dir():
                continue
            if child.name.startswith("faultline-"):
                add(
                    "temp-run",
                    child,
                    covered="purge-temp",
                    note="runner mkdtemp / CLI без --work",
                )
            elif child.name.startswith("pytest-of-"):
                add(
                    "pytest",
                    child,
                    covered="manual",
                    note="pytest leftover — не кнопка пульта",
                )
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "doc": "docs/SCRATCH.md",
        "rows": rows,
        "total_tracked_bytes": sum(int(r["bytes"]) for r in rows if r["covered"] != "none"),
        "never_delete": [
            r"D:\DUP_Projects",
            str(Path.home() / "Desktop"),
            str(Path.home() / ".agent-roomba"),
        ],
        "note": "Map of Faultline scratch — not PASS, not a full PC cleaner.",
    }


def purge_temp_leftovers(*, confirm: bool) -> dict[str, Any]:
    if confirm is not True:
        return {"ok": False, "error": "confirm=true required"}
    gone: list[str] = []
    temp = _temp_root()
    if temp.is_dir():
        for child in list(temp.iterdir()):
            if child.is_dir() and child.name.startswith("faultline-"):
                _safe_rmtree(child)
                gone.append(str(child))
    disk = _faultline_home() / "disk-fill"
    if disk.exists():
        _safe_rmtree(disk)
        gone.append(str(disk))
    return {
        "ok": True,
        "purged": gone,
        "ready": READY_ALWAYS_FALSE,
        "scratch": scratch_map(),
        "note": "Only %TEMP%\\faultline-* and ~/.faultline/disk-fill. Not DUP_Projects. Not PASS.",
    }


def git_clone(*, url: str, dest: Path, timeout: int = 180) -> dict[str, Any]:
    """Real `git clone --depth 1` (HTTPS or local). Not a mock."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "echo"}
    try:
        proc = subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--single-branch",
                str(url),
                str(dest),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=env,
        )
    except FileNotFoundError:
        return {"ok": False, "error": "git not on PATH"}
    except subprocess.TimeoutExpired:
        _safe_rmtree(dest)
        return {"ok": False, "error": "clone timed out"}
    if proc.returncode != 0:
        _safe_rmtree(dest)
        err = (proc.stderr or proc.stdout or "clone failed").strip()
        return {"ok": False, "error": err[:800]}
    return {"ok": True, "dest": str(dest), "ready": READY_ALWAYS_FALSE}


def clone_github(url: str) -> dict[str, Any]:
    parsed = parse_github_clone_url(url)
    if not parsed.get("ok"):
        return parsed
    dest = _clones_root() / str(parsed["slug"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_dir() and (dest / ".git").exists():
        inv = inspect_project(str(dest))
        inv["cloned"] = False
        inv["reused"] = True
        inv["clone_url"] = parsed["clone_url"]
        return inv
    if dest.exists():
        return {"ok": False, "error": f"blocked path exists: {dest}"}
    cloned = git_clone(url=str(parsed["clone_url"]), dest=dest)
    if not cloned.get("ok"):
        return cloned
    inv = inspect_project(str(dest))
    inv["cloned"] = True
    inv["reused"] = False
    inv["clone_url"] = parsed["clone_url"]
    return inv


def _safe_rmtree(path: Path) -> None:
    if not path.exists():
        return

    def _onerror(func: Any, p: str, _exc: Any) -> None:
        try:
            os.chmod(p, 0o700)
            func(p)
        except OSError:
            return

    shutil.rmtree(path, onerror=_onerror)


def _drop_recent(gone: str) -> None:
    if not _LAST.is_file():
        return
    try:
        data = json.loads(_LAST.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    recents = [str(x) for x in (data.get("recents") or []) if str(x) != gone]
    path = str(data.get("path") or "")
    if path == gone:
        path = recents[0] if recents else ""
    _LAST.write_text(
        json.dumps({"path": path, "recents": recents}, ensure_ascii=False),
        encoding="utf-8",
    )


def delete_ephemeral(raw: str, *, confirm: bool) -> dict[str, Any]:
    if confirm is not True:
        return {"ok": False, "error": "confirm=true required"}
    text = (raw or "").strip()
    if not text:
        return {"ok": False, "error": "path required"}
    root = Path(text).expanduser()
    try:
        root = root.resolve()
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    if not _is_ephemeral(root):
        return {
            "ok": False,
            "error": "refuse: only ~/.faultline/console/clones — will not delete other folders",
        }
    _safe_rmtree(root)
    _drop_recent(str(root))
    return {
        "ok": True,
        "deleted": str(root),
        "ready": READY_ALWAYS_FALSE,
        "cache": cache_status(),
        "note": "Ephemeral clone removed. Not PASS.",
    }


def purge_console_cache(*, confirm: bool) -> dict[str, Any]:
    if confirm is not True:
        return {"ok": False, "error": "confirm=true required"}
    gone: list[str] = []
    for name in ("clones", "work", "pack", "monitor", "portrait"):
        p = _WORK / name
        if p.exists():
            _safe_rmtree(p)
            gone.append(name)
    for name in ("suite.json", "matrix.md"):
        p = _WORK / name
        if p.is_file():
            p.unlink()
            gone.append(name)
    if _LAST.is_file():
        try:
            data = json.loads(_LAST.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        recents = [
            str(x)
            for x in (data.get("recents") or [])
            if x and not _is_ephemeral(Path(str(x)))
        ]
        path = str(data.get("path") or "")
        if path and _is_ephemeral(Path(path)):
            path = recents[0] if recents else ""
        _LAST.write_text(
            json.dumps({"path": path, "recents": recents}, ensure_ascii=False),
            encoding="utf-8",
        )
    return {
        "ok": True,
        "purged": gone,
        "ready": READY_ALWAYS_FALSE,
        "cache": cache_status(),
        "note": "Console scratch wiped. Project folders outside clones were not touched. Not PASS.",
    }


def _save_last(root: str) -> None:
    _WORK.mkdir(parents=True, exist_ok=True)
    recents: list[str] = []
    if _LAST.is_file():
        try:
            prev = json.loads(_LAST.read_text(encoding="utf-8"))
            recents = [str(x) for x in (prev.get("recents") or []) if x]
        except json.JSONDecodeError:
            recents = []
    if root in recents:
        recents.remove(root)
    recents.insert(0, root)
    recents = recents[:8]
    _LAST.write_text(
        json.dumps({"path": root, "recents": recents}, ensure_ascii=False),
        encoding="utf-8",
    )


def load_last() -> dict[str, Any]:
    if not _LAST.is_file():
        return {"ok": True, "path": "", "recents": [], "ready": READY_ALWAYS_FALSE}
    try:
        data = json.loads(_LAST.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"ok": True, "path": "", "recents": []}
    path = str(data.get("path") or "")
    recents = [str(x) for x in (data.get("recents") or []) if x]
    out: dict[str, Any] = {
        "ok": True,
        "path": path,
        "recents": recents,
        "ready": READY_ALWAYS_FALSE,
    }
    if path and Path(path).is_dir():
        inv = inspect_project(path, persist=False)
        out["inspect"] = inv
    return out


def validate_scenario_path(raw: str) -> dict[str, Any]:
    text = (raw or "").strip().strip('"')
    if not text:
        return {"ok": False, "error": "scenario required", "ready": READY_ALWAYS_FALSE}
    path = Path(text).expanduser()
    if not path.is_file():
        return {"ok": False, "error": f"not a file: {path}", "ready": READY_ALWAYS_FALSE}
    try:
        data = load_scenario(path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"ok": False, "error": str(exc), "ready": READY_ALWAYS_FALSE}
    from faultline.scenario import validate_scenario

    lint = validate_scenario(data)
    lint["path"] = str(path.resolve())
    lint["ready"] = READY_ALWAYS_FALSE
    return lint


def explain_last(*, lang: str) -> dict[str, Any]:
    suite_p = _WORK / "suite.json"
    if not suite_p.is_file():
        return {"ok": False, "error": "no suite yet — run first", "ready": READY_ALWAYS_FALSE}
    suite = json.loads(suite_p.read_text(encoding="utf-8"))
    explained = explain_suite(suite, lang=lang)
    explained["ok"] = True
    explained["ready"] = READY_ALWAYS_FALSE
    explained["experiment_id"] = suite.get("experiment_id")
    return explained


def list_artifacts() -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    mapping = {
        "suite.json": _WORK / "suite.json",
        "matrix.md": _WORK / "matrix.md",
        "monitor.html": _WORK / "monitor" / "monitor.html",
        "portrait.html": _WORK / "portrait" / "portrait.html",
    }
    for name, p in mapping.items():
        items.append({"name": name, "exists": p.is_file(), "bytes": p.stat().st_size if p.is_file() else 0})
    return {"ok": True, "artifacts": items, "ready": READY_ALWAYS_FALSE}


def _project_roots() -> tuple[Path, ...]:
    extra: list[Path] = []
    raw = os.environ.get("FAULTLINE_PROJECT_ROOTS") or ""
    for part in raw.split(";"):
        text = part.strip().strip('"')
        if text:
            extra.append(Path(text))
    return _default_known_roots() + tuple(extra)


def list_workspace_projects() -> dict[str, Any]:
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for root in _project_roots():
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            key = str(child.resolve())
            if key in seen:
                continue
            seen.add(key)
            items.append({"name": child.name, "path": key})
    return {
        "ok": True,
        "projects": items[:40],
        "ready": READY_ALWAYS_FALSE,
        "note": "Local folder list — not a scan result.",
    }


def browse_folder(initial: str = "") -> dict[str, Any]:
    """Native Windows folder dialog (STA). Cancel is not fatal."""
    import subprocess

    start = (initial or "").strip().replace("'", "")
    start_line = ""
    if start and Path(start).is_dir():
        start_line = f"$d.SelectedPath = '{start}'; "
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$owner = New-Object System.Windows.Forms.Form; "
        "$owner.TopMost = $true; "
        "$owner.ShowInTaskbar = $false; "
        "$owner.WindowState = 'Minimized'; "
        "$owner.Show(); "
        "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$d.Description = 'Faultline — project folder'; "
        "$d.ShowNewFolderButton = $false; "
        + start_line
        + "$r = $d.ShowDialog($owner); "
        "$owner.Dispose(); "
        "if ($r -eq [System.Windows.Forms.DialogResult]::OK) "
        "{ [Console]::Out.Write($d.SelectedPath) }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc)}
    chosen = (proc.stdout or "").strip()
    if not chosen:
        return {"ok": False, "cancelled": True, "error": "cancelled"}
    return inspect_project(chosen)


def _doctor() -> dict[str, Any]:
    return {
        "ok": True,
        "product": "dup-faultline",
        "version": __version__,
        "ready": READY_ALWAYS_FALSE,
        "targets": known_targets(),
        "faults": known_faults(),
        "face": "honesty_console",
        "does_not_prove": ["PASS", "security audit", "48h soak", "production-ready"],
        "note": "Local honesty console — inject faults, paint residual holes.",
    }


def _run_bundle(
    *,
    lang: str,
    project: str,
    scenario: str,
    mode: str,
    targets: list[str] | None = None,
    fault_ids: list[str] | None = None,
) -> dict[str, Any]:
    _WORK.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {
        "include_baseline": True,
        "work_root": _WORK / "work",
        "seed": "console-1",
    }
    used_scenario = ""
    if mode == "demo":
        kwargs["targets"] = ["honest_seal", "silent_green"]
        kwargs["fault_ids"] = ["timeout", "disk_full", "canary_token"]
        kwargs["with_network_toxic"] = True
    else:
        path = (scenario or "").strip()
        if not path and project.strip():
            inv = inspect_project(project)
            if not inv.get("ok"):
                raise ValueError(inv.get("error") or "inspect failed")
            scs = inv.get("scenarios") or []
            path = scs[0] if scs else ""
        if path:
            data = load_scenario(Path(path))
            kwargs.update(scenario_to_run_kwargs(data))
            used_scenario = str(Path(path).resolve())
        else:
            kwargs["targets"] = ["honest_seal", "silent_green"]
            kwargs["fault_ids"] = ["timeout", "disk_full"]
            kwargs["with_network_toxic"] = True
        if targets:
            kwargs["targets"] = [str(t) for t in targets if str(t).strip()]
        if fault_ids:
            kwargs["fault_ids"] = [str(f) for f in fault_ids if str(f).strip()]

    suite = run_suite(**kwargs)
    suite_path = _WORK / "suite.json"
    suite_path.write_text(json.dumps(suite, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (_WORK / "matrix.md").write_text(export_matrix_md(suite), encoding="utf-8")
    write_monitor(_WORK / "monitor", suite=suite, lang=lang)
    port = write_portrait(suite, _WORK / "portrait", lang=lang)
    sealed = seal_suite(suite, _WORK / "pack")
    explained = explain_suite(suite, lang=lang)
    summary = suite.get("summary") or {}
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "mode": mode,
        "scenario": used_scenario,
        "experiment_id": suite.get("experiment_id"),
        "summary": summary,
        "headline": explained.get("headline"),
        "next_steps": explained.get("next_steps"),
        "monitor_url": "/monitor.html",
        "portrait_url": "/portrait.html",
        "elapsed_ms": suite.get("elapsed_ms"),
        "pack": sealed.get("out_dir"),
        "suite_json": str(suite_path),
        "portrait": port.get("paths"),
        "note": "Observed matrix written — never PASS / never soak.",
    }


def _kill_job_proc() -> None:
    global _JOB_PROC
    with _JOB_LOCK:
        proc = _JOB_PROC
    if proc is None:
        return
    if proc.is_alive():
        proc.terminate()
        proc.join(5)
        if proc.is_alive():
            proc.kill()
            proc.join(2)


def _job_entry(kwargs: dict[str, Any], result_path: str) -> None:
    """Spawn target: isolated process so Stop can terminate run_suite."""
    probe = os.environ.get("FAULTLINE_TEST_JOB_SLEEP")
    if probe:
        time.sleep(float(probe))
        Path(result_path).write_text(
            json.dumps({"ok": True, "test_sleep": True, "ready": False}, ensure_ascii=False),
            encoding="utf-8",
        )
        return
    try:
        result = _run_bundle(**kwargs)
        Path(result_path).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 — surface in parent console
        Path(result_path).write_text(
            json.dumps({"ok": False, "error": str(exc), "ready": False}, ensure_ascii=False),
            encoding="utf-8",
        )


def request_cancel(*, confirm: bool) -> dict[str, Any]:
    if confirm is not True:
        return {"ok": False, "error": "confirm=true required"}
    with _JOB_LOCK:
        state = str(_JOB.get("state") or "")
        if state not in {"running", "cancelling"}:
            return {"ok": False, "error": "no running job", "job": dict(_JOB)}
        _CANCEL.set()
        _JOB.update({"state": "cancelling", "phase": "cancel"})
        job = dict(_JOB)
    _kill_job_proc()
    return {
        "ok": True,
        "ready": READY_ALWAYS_FALSE,
        "job": job,
        "note": "Cancel requested. Child suite process terminated. Partial artifacts may remain. Not PASS.",
    }


def _start_job(
    *,
    lang: str,
    project: str,
    scenario: str,
    mode: str,
    targets: list[str] | None = None,
    fault_ids: list[str] | None = None,
) -> dict[str, Any]:
    global _JOB_PROC
    with _JOB_LOCK:
        if _JOB.get("state") in {"running", "cancelling"}:
            return {"ok": False, "error": "job already running", "job": dict(_JOB)}
        _CANCEL.clear()
        _JOB.update({"state": "running", "phase": mode, "error": None, "result": None})

    _WORK.mkdir(parents=True, exist_ok=True)
    result_path = _WORK / "job-result.json"
    if result_path.is_file():
        result_path.unlink()
    kwargs = {
        "lang": lang,
        "project": project,
        "scenario": scenario,
        "mode": mode,
        "targets": targets,
        "fault_ids": fault_ids,
    }
    ctx = multiprocessing.get_context("spawn")
    proc = ctx.Process(
        target=_job_entry,
        args=(kwargs, str(result_path)),
        name="faultline-console-suite",
        daemon=True,
    )
    with _JOB_LOCK:
        _JOB_PROC = proc
    proc.start()

    def _work() -> None:
        try:
            while proc.is_alive():
                if _CANCEL.is_set():
                    _kill_job_proc()
                    break
                proc.join(timeout=0.25)
            if proc.is_alive():
                _kill_job_proc()
            result: dict[str, Any] | None = None
            if result_path.is_file():
                try:
                    loaded = json.loads(result_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        result = loaded
                except json.JSONDecodeError:
                    result = None
            with _JOB_LOCK:
                if _CANCEL.is_set():
                    _JOB.update(
                        {
                            "state": "cancelled",
                            "phase": "cancelled",
                            "result": result,
                            "error": "cancelled — child suite process terminated; partial artifacts may remain",
                        }
                    )
                elif result and result.get("ok"):
                    _JOB.update({"state": "done", "phase": "done", "result": result, "error": None})
                else:
                    err = (result or {}).get("error") if result else "suite process died without result"
                    _JOB.update(
                        {
                            "state": "error",
                            "phase": "error",
                            "error": str(err),
                            "result": result,
                        }
                    )
        except Exception as exc:  # noqa: BLE001 — surface in console
            with _JOB_LOCK:
                _JOB.update({"state": "error", "phase": "error", "error": str(exc), "result": None})

    threading.Thread(target=_work, name="faultline-console-job", daemon=True).start()
    return {
        "ok": True,
        "started": True,
        "ready": READY_ALWAYS_FALSE,
        "note_ru": "Прогон запущен в дочернем процессе. Стоп его завершает. Это не PASS.",
        "note_en": "Run started in a child process. Stop terminates it. Not PASS.",
    }


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict[str, Any]) -> None:
        raw = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        self._send(code, raw, "application/json; charset=utf-8")

    def _guard(self) -> bool:
        if not _loopback_host_header(self.headers.get("Host") or ""):
            self._json(403, {"ok": False, "error": "localhost only"})
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        if not self._guard():
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        lang = (qs.get("lang") or ["ru"])[0]
        if lang not in {"ru", "en"}:
            lang = "ru"
        if path in {"/", "/index.html"}:
            html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
            html = html.replace("__FAULTLINE_TOKEN__", _TOKEN)
            html = html.replace("__FAULTLINE_VERSION__", __version__)
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/doctor":
            self._json(200, _doctor())
            return
        if path == "/api/catalog":
            entries = [
                {
                    "id": e.id,
                    "title": e.title,
                    "severity": e.severity,
                    "implemented": e.implemented,
                }
                for e in CATALOG
            ]
            self._json(200, {**catalog_summary(), "traps": entries})
            return
        if path == "/api/job":
            with _JOB_LOCK:
                self._json(200, {"ok": True, "job": dict(_JOB), "ready": READY_ALWAYS_FALSE})
            return
        if path == "/api/session":
            self._json(200, load_last())
            return
        if path == "/api/projects":
            self._json(200, list_workspace_projects())
            return
        if path == "/api/diagnose":
            suite_p = _WORK / "suite.json"
            if not suite_p.is_file():
                self._json(404, {"ok": False, "error": "no suite yet — run first"})
                return
            suite = json.loads(suite_p.read_text(encoding="utf-8"))
            from faultline.diagnose import diagnose_suite
            from faultline.remediation import remediation_cards_for_suite

            self._json(
                200,
                {
                    "ok": True,
                    "ready": READY_ALWAYS_FALSE,
                    "diagnose": diagnose_suite(suite, lang=lang),
                    "remediate": remediation_cards_for_suite(suite, lang=lang),
                },
            )
            return
        if path == "/api/explain":
            self._json(200, explain_last(lang=lang))
            return
        if path == "/api/artifacts":
            self._json(200, list_artifacts())
            return
        if path == "/api/cache":
            self._json(200, cache_status())
            return
        if path == "/api/scratch":
            self._json(200, scratch_map())
            return
        if path == "/api/file":
            name = (qs.get("name") or [""])[0]
            mapping = {
                "suite.json": (_WORK / "suite.json", "application/json; charset=utf-8"),
                "matrix.md": (_WORK / "matrix.md", "text/markdown; charset=utf-8"),
            }
            hit = mapping.get(name)
            if not hit:
                self._json(400, {"ok": False, "error": "unknown artifact"})
                return
            fp, ctype = hit
            if not fp.is_file():
                self._json(404, {"ok": False, "error": "artifact not on disk — run first"})
                return
            self._send(200, fp.read_bytes(), ctype)
            return
        if path == "/monitor.html":
            p = _WORK / "monitor" / "monitor.html"
            if not p.is_file():
                self._json(404, {"ok": False, "error": "no monitor yet — run first"})
                return
            self._send(200, p.read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/portrait.html":
            p = _WORK / "portrait" / "portrait.html"
            if not p.is_file():
                self._json(404, {"ok": False, "error": "no portrait yet — run first"})
                return
            self._send(200, p.read_bytes(), "text/html; charset=utf-8")
            return
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard():
            return
        token = self.headers.get("X-Faultline-Token") or ""
        if token != _TOKEN:
            self._json(403, {"ok": False, "error": "bad token"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > 1_000_000:
            self._json(413, {"ok": False, "error": "body too large"})
            return
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._json(400, {"ok": False, "error": "invalid json"})
            return
        if not isinstance(body, dict):
            self._json(400, {"ok": False, "error": "object required"})
            return
        path = urlparse(self.path).path
        if path == "/api/inspect":
            self._json(200, inspect_project(str(body.get("path") or "")))
            return
        if path == "/api/browse":
            self._json(200, browse_folder(str(body.get("path") or "")))
            return
        if path == "/api/validate":
            self._json(200, validate_scenario_path(str(body.get("scenario") or "")))
            return
        if path == "/api/clone":
            if body.get("confirm") is not True:
                self._json(400, {"ok": False, "error": "confirm=true required"})
                return
            self._json(200, clone_github(str(body.get("url") or "")))
            return
        if path == "/api/purge-clone":
            self._json(
                200,
                delete_ephemeral(str(body.get("path") or ""), confirm=body.get("confirm") is True),
            )
            return
        if path == "/api/purge-cache":
            self._json(200, purge_console_cache(confirm=body.get("confirm") is True))
            return
        if path == "/api/purge-temp":
            self._json(200, purge_temp_leftovers(confirm=body.get("confirm") is True))
            return
        if path == "/api/cancel":
            self._json(200, request_cancel(confirm=body.get("confirm") is True))
            return
        if path == "/api/init":
            if body.get("confirm") is not True:
                self._json(400, {"ok": False, "error": "confirm=true required"})
                return
            root = Path(str(body.get("path") or "")).expanduser()
            if not root.is_dir():
                self._json(400, {"ok": False, "error": "project directory required"})
                return
            from faultline.init_project import init_project

            self._json(200, init_project(root, with_mcp=True, with_gha=True, fmt="toml"))
            return
        if path in {"/api/run", "/api/demo"}:
            if body.get("confirm") is not True:
                self._json(400, {"ok": False, "error": "confirm=true required"})
                return
            lang = str(body.get("lang") or "ru")
            if lang not in {"ru", "en"}:
                lang = "ru"
            mode = "demo" if path.endswith("demo") else "run"
            raw_t = body.get("targets")
            raw_f = body.get("faults")
            targets = [str(x) for x in raw_t] if isinstance(raw_t, list) else None
            faults = [str(x) for x in raw_f] if isinstance(raw_f, list) else None
            self._json(
                200,
                _start_job(
                    lang=lang,
                    project=str(body.get("path") or ""),
                    scenario=str(body.get("scenario") or ""),
                    mode=mode,
                    targets=targets,
                    fault_ids=faults,
                ),
            )
            return
        self._json(404, {"ok": False, "error": "not found"})


def run_dashboard(*, host: str = "127.0.0.1", port: int = PORT_DEFAULT, open_browser: bool = True) -> None:
    if not _loopback_host(host):
        raise ValueError("dashboard binds localhost only")
    httpd = ThreadingHTTPServer((host, port), _Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Faultline console {__version__}")
    print(url)
    print("localhost only · never PASS · not soak")
    if open_browser:
        webbrowser.open(url)
    httpd.serve_forever()


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(prog="faultline-ui")
    p.add_argument("--port", type=int, default=PORT_DEFAULT)
    p.add_argument("--no-browser", action="store_true")
    args = p.parse_args(argv)
    run_dashboard(port=int(args.port), open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
