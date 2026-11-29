"""Stage 03 tiny CPU training contract."""
import json
import os
import subprocess
from pathlib import Path

from nanopipe.core import load_checkpoint
from nanopipe.stages.pretrain import warmup_stable_multiplier

ROOT = Path(__file__).resolve().parents[1]


def _invoke(home, *args):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)},
                          text=True, capture_output=True)


def test_tiny_pretrain_lowers_loss_and_saves_checkpoint(tmp_path, monkeypatch):
    missing = _invoke(tmp_path, "bashy", "--bashsharp", "stages/03-pretrain.bsh", "--profile", "tiny")
    assert missing.returncode == 2 and missing.stderr
    fixture = _invoke(tmp_path, "./nanopipe", "fixture", "--profile", "tiny")
    assert fixture.returncode == 0, fixture.stderr
    result = _invoke(tmp_path, "bashy", "--bashsharp", "stages/03-pretrain.bsh", "--profile", "tiny")
    assert result.returncode == 0, result.stderr
    directory = tmp_path / "runs/tiny/03-pretrain"
    assert (directory / "DONE").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    metrics = record["metrics"]
    assert metrics["steps"] == 8
    assert metrics["final_loss"] < metrics["initial_loss"]
    assert metrics["tokens_per_s"] > 0
    assert metrics["schedule_phase"] == "stable_end"
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    _, _, meta = load_checkpoint("pretrain", "tiny")
    assert meta["pretrain_step"] == 8
    assert meta["schedule_phase"] == "stable_end"


def test_warmup_ends_at_stable_lr():
    assert [warmup_stable_multiplier(i, 2) for i in range(5)] == [0.5, 1, 1, 1, 1]
