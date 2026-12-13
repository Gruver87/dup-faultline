import os
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from faultline.dashboard.server import (
    clone_github,
    delete_ephemeral,
    git_clone,
    inspect_project,
    load_last,
    parse_github_clone_url,
    purge_console_cache,
    purge_temp_leftovers,
    request_cancel,
    run_dashboard,
    scratch_map,
    validate_scenario_path,
    _default_known_roots,
    _doctor,
    _start_job,
)


@pytest.fixture(autouse=True)
def _isolate_last(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("faultline.dashboard.server._WORK", tmp_path)
    monkeypatch.setattr("faultline.dashboard.server._LAST", tmp_path / "last_project.json")
    import faultline.dashboard.server as dash

    with dash._JOB_LOCK:
        dash._JOB.update({"state": "idle", "phase": "", "error": None, "result": None})
        dash._JOB_PROC = None
        dash._CANCEL.clear()
    monkeypatch.delenv("FAULTLINE_TEST_JOB_SLEEP", raising=False)


def test_inspect_requires_path() -> None:
    r = inspect_project("")
    assert r.get("ok") is False


def test_inspect_dir(tmp_path: Path) -> None:
    (tmp_path / "examples").mkdir()
    (tmp_path / "examples" / "scenario.toml").write_text("[suite]\n", encoding="utf-8")
    r = inspect_project(str(tmp_path))
    assert r.get("ok") is True
    assert r.get("ready") is False
    assert any("scenario.toml" in s for s in (r.get("scenarios") or []))


def test_dashboard_refuses_non_loopback() -> None:
    with pytest.raises(ValueError, match="localhost"):
        run_dashboard(host="0.0.0.0", open_browser=False)


def test_inspect_persists_last(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("faultline.dashboard.server._WORK", tmp_path)
    monkeypatch.setattr("faultline.dashboard.server._LAST", tmp_path / "last_project.json")
    r = inspect_project(str(tmp_path))
    assert r.get("ok") is True
    ses = load_last()
    assert ses.get("path")
    assert Path(ses["path"]).resolve() == tmp_path.resolve()


def test_validate_requires_scenario() -> None:
    r = validate_scenario_path("")
    assert r.get("ok") is False


def test_parse_github_https() -> None:
    r = parse_github_clone_url("https://github.com/Gruver87/dup-faultline")
    assert r.get("ok") is True
    assert r.get("clone_url") == "https://github.com/Gruver87/dup-faultline.git"
    assert r.get("ready") is False


def test_parse_github_refuses_ssh_and_non_github() -> None:
    assert parse_github_clone_url("git@github.com:a/b.git").get("ok") is False
    assert parse_github_clone_url("https://gitlab.com/a/b").get("ok") is False
    assert parse_github_clone_url("https://github.com/../etc").get("ok") is False


def test_delete_refuses_outside_clones(tmp_path: Path) -> None:
    outsider = tmp_path / "real-project"
    outsider.mkdir()
    r = delete_ephemeral(str(outsider), confirm=True)
    assert r.get("ok") is False
    assert outsider.is_dir()


def test_delete_ephemeral_clone(tmp_path: Path) -> None:
    dest = tmp_path / "clones" / "owner__repo"
    dest.mkdir(parents=True)
    (dest / "readme.txt").write_text("x", encoding="utf-8")
    r = delete_ephemeral(str(dest), confirm=True)
    assert r.get("ok") is True
    assert not dest.exists()


def test_purge_cache_leaves_outside(tmp_path: Path) -> None:
    clone = tmp_path / "clones" / "a__b"
    clone.mkdir(parents=True)
    (clone / "f").write_text("1", encoding="utf-8")
    keep = tmp_path / "not-a-clone"
    keep.mkdir()
    (keep / "keep.txt").write_text("stay", encoding="utf-8")
    r = purge_console_cache(confirm=True)
    assert r.get("ok") is True
    assert not clone.exists()
    assert (keep / "keep.txt").is_file()


def test_clone_refuses_bad_url() -> None:
    r = clone_github("not-a-url")
    assert r.get("ok") is False


def test_scratch_map_and_purge_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temp = tmp_path / "temp"
    temp.mkdir()
    leftover = temp / "faultline-suite-abc"
    leftover.mkdir()
    (leftover / "x.txt").write_text("log", encoding="utf-8")
    keep = temp / "not-faultline"
    keep.mkdir()
    home_fl = tmp_path / "flhome"
    (home_fl / "disk-fill").mkdir(parents=True)
    monkeypatch.setenv("TEMP", str(temp))
    monkeypatch.setenv("TMP", str(temp))
    monkeypatch.setattr("faultline.dashboard.server._faultline_home", lambda: home_fl)
    m = scratch_map()
    kinds = {r["kind"] for r in m["rows"]}
    assert "console" in kinds
    assert "temp-run" in kinds
    assert m.get("ready") is False
    r = purge_temp_leftovers(confirm=True)
    assert r.get("ok") is True
    assert not leftover.exists()
    assert keep.is_dir()
    assert not (home_fl / "disk-fill").exists()


def test_inspect_persist_false_skips_last(tmp_path: Path) -> None:
    last = tmp_path / "last_project.json"
    r = inspect_project(str(tmp_path), persist=False)
    assert r.get("ok") is True
    assert not last.is_file()


def test_clone_github_uses_git_argv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> SimpleNamespace:
        seen.append(list(cmd))
        dest = Path(str(cmd[-1]))
        dest.mkdir(parents=True)
        (dest / ".git").mkdir()
        (dest / "examples").mkdir()
        (dest / "examples" / "scenario.toml").write_text("[suite]\n", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("faultline.dashboard.server.subprocess.run", fake_run)
    r = clone_github("https://github.com/Gruver87/dup-faultline")
    assert r.get("ok") is True
    assert r.get("cloned") is True
    assert r.get("ephemeral") is True
    assert seen and seen[0][0] == "git"
    assert "--depth" in seen[0]
    assert seen[0][1] == "clone"


def test_cancel_idle_refuses() -> None:
    r = request_cancel(confirm=True)
    assert r.get("ok") is False


def test_cancel_requires_confirm() -> None:
    r = request_cancel(confirm=False)
    assert r.get("ok") is False


def test_doctor_never_ready() -> None:
    d = _doctor()
    assert d.get("ok") is True
    assert d.get("ready") is False
    assert "PASS" in (d.get("does_not_prove") or [])


def test_default_known_roots_portable() -> None:
    import faultline.dashboard.server as dash

    src = Path(dash.__file__).read_text(encoding="utf-8")
    assert "vovun" not in src.lower()
    roots = _default_known_roots()
    assert any(p.name == "DUP_Projects" for p in roots)


def test_git_clone_live_local(tmp_path: Path) -> None:
    if not shutil.which("git"):
        pytest.skip("git not on PATH")
    origin = tmp_path / "origin"
    origin.mkdir()
    dest = tmp_path / "clone"
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "fl",
        "GIT_AUTHOR_EMAIL": "fl@example.test",
        "GIT_COMMITTER_NAME": "fl",
        "GIT_COMMITTER_EMAIL": "fl@example.test",
    }
    subprocess.run(["git", "init"], cwd=origin, check=True, capture_output=True, env=env)
    (origin / "README.md").write_text("faultline-live-clone\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=origin, check=True, capture_output=True, env=env)
    subprocess.run(
        ["git", "-c", "user.email=fl@example.test", "-c", "user.name=fl", "commit", "-m", "seed"],
        cwd=origin,
        check=True,
        capture_output=True,
        env=env,
    )
    r = git_clone(url=str(origin), dest=dest, timeout=60)
    assert r.get("ok") is True, r
    assert (dest / ".git").exists()
    assert (dest / "README.md").read_text(encoding="utf-8").startswith("faultline-live-clone")


def test_clone_github_https_live(tmp_path: Path) -> None:
    if not shutil.which("git"):
        pytest.skip("git not on PATH")
    r = clone_github("https://github.com/octocat/Hello-World")
    if not r.get("ok"):
        pytest.skip("github https clone unavailable: " + str(r.get("error") or "")[:240])
    dest = tmp_path / "clones" / "octocat__Hello-World"
    assert dest.is_dir()
    assert (dest / ".git").exists()
    assert r.get("ready") is False


def test_cancel_kills_child_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAULTLINE_TEST_JOB_SLEEP", "30")
    import faultline.dashboard.server as dash

    t0 = time.monotonic()
    started = _start_job(lang="en", project=str(tmp_path), scenario="", mode="demo")
    assert started.get("ok") is True
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        with dash._JOB_LOCK:
            proc = dash._JOB_PROC
            state = dash._JOB.get("state")
        if proc is not None and proc.is_alive() and state == "running":
            break
        time.sleep(0.05)
    else:
        pytest.fail("child suite process did not start")
    killed = request_cancel(confirm=True)
    assert killed.get("ok") is True
    while time.monotonic() < deadline:
        with dash._JOB_LOCK:
            state = dash._JOB.get("state")
            proc = dash._JOB_PROC
        alive = proc.is_alive() if proc is not None else False
        if state == "cancelled" and not alive:
            break
        time.sleep(0.05)
    else:
        pytest.fail("cancel did not terminate child")
    assert time.monotonic() - t0 < 12
    with dash._JOB_LOCK:
        assert dash._JOB.get("state") == "cancelled"
