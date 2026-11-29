"""Tiny-profile tests for stage 11 (distill/merge)."""
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)},
                          text=True, capture_output=True)


def test_distill_refuses_without_input(tmp_path):
    result = invoke("bashy", "--bashsharp", "stages/11-distill.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2
    assert result.stderr and not result.stdout


def test_distill_tiny_runs_and_records_winner(tmp_path):
    assert invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path).returncode == 0
    result = invoke("bashy", "--bashsharp", "stages/11-distill.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    directory = tmp_path / "runs" / "tiny" / "11-distill"
    assert (directory / "DONE").is_file()
    metrics = json.loads((directory / "metrics.json").read_text())
    assert metrics["stage"] == "distill"
    m = metrics["metrics"]
    assert m["method_winning"] in ("merge", "distill")
    assert "merge_heldout_loss" in m and "distill_heldout_loss" in m
    assert m["winner_heldout_loss"] == min(m["merge_heldout_loss"], m["distill_heldout_loss"])
    assert (directory / "ckpt" / "model_000000.pt").is_file()
