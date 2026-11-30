"""An unexpected exception in a stage is reported with its traceback and exit 1 (S758 P1 failure, 2026-11-30)."""
import subprocess

from nanopipe import core


def test_unexpected_exception_exits_1_with_traceback(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setattr(core, "stage_handler", lambda name: (lambda **kw: (_ for _ in ()).throw(AssertionError("T > 1"))))
    assert core.run_stage("data", "tiny") == 1
    err = capsys.readouterr().err
    assert "Traceback" in err and "nanopipe: data: unexpected AssertionError: T > 1" in err


def test_known_errors_still_exit_2(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    monkeypatch.setattr(core, "stage_handler", lambda name: (lambda **kw: (_ for _ in ()).throw(RuntimeError("known"))))
    assert core.run_stage("data", "tiny") == 2
    assert capsys.readouterr().err.strip().endswith("nanopipe: known")
