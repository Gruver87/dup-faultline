from faultline.cli import main
from faultline.exits import EXIT_CLEAN, EXIT_RUPTURE


def test_doctor_exit_0(capsys):
    assert main(["doctor"]) == EXIT_CLEAN
    out = capsys.readouterr().out
    assert "dup-faultline" in out
    assert '"ready": false' in out


def test_run_silent_green_exits_3():
    # silent_green → exit 3 honesty rupture (litmus-clarity, never PASS)
    code = main(["run", "--target", "silent_green", "--fault", "disk_full"])
    assert code == EXIT_RUPTURE


def test_run_honest_only_exit_0():
    code = main(
        ["run", "--target", "honest_seal", "--fault", "timeout", "--no-baseline"]
    )
    assert code == EXIT_CLEAN
