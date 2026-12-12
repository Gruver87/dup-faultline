from faultline.cli import main


def test_doctor_exit_0(capsys):
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "dup-faultline" in out
    assert '"ready": false' in out


def test_run_silent_green_exits_1():
    # silent_green under any fault → exit 1 (honesty fail), not PASS claim
    code = main(["run", "--target", "silent_green", "--fault", "disk_full"])
    assert code == 1


def test_run_honest_only_exit_0():
    # --no-baseline: only the injected fault cell (baseline is separate honesty check)
    code = main(
        ["run", "--target", "honest_seal", "--fault", "timeout", "--no-baseline"]
    )
    assert code == 0
