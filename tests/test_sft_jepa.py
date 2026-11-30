"""Tiny CPU checks for stage 06 implementation `jepa` (Sprint 758, story J2)."""
import json
import os
import subprocess
from pathlib import Path

import pytest
import torch

from nanopipe.jepa.pairs import FILENAME

ROOT = Path(__file__).resolve().parents[1]
CLEARED = ("SFT_IMPL", "SFT_JEPA_LAMBDA", "SFT_JEPA_BATCH", "SFT_JEPA_K", "SFT_JEPA_DROPOUT",
           "NANOPIPE_SELECTED_STAGES", "NANOPIPE_RESOLVED_INPUT", "NANOPIPE_CURRENT_STAGE", "NANOPIPE_IMPL")


def invoke(*args: str, home: Path, **extra: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k not in CLEARED}
    env.update(NANOPIPE_HOME=str(home), **extra)
    return subprocess.run(args, cwd=ROOT, env=env, text=True, capture_output=True)


def fixture(home: Path) -> Path:
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=home)
    assert result.returncode == 0, result.stderr
    run_dir = home / "runs/tiny/06-sft"
    (run_dir / "DONE").unlink()
    return run_dir


def run_sft(home: Path, **extra: str) -> subprocess.CompletedProcess[str]:
    return invoke("./nanopipe", "run", "sft", "--profile", "tiny", "--seed", "42", home=home, **extra)


def weights(run_dir: Path) -> dict:
    return torch.load(run_dir / "ckpt/model_000000.pt", map_location="cpu")


def test_jepa_impl_runs_through_the_stage_runner(tmp_path):
    run_dir = fixture(tmp_path)
    result = run_sft(tmp_path, SFT_IMPL="jepa", SFT_JEPA_BATCH="2")
    assert result.returncode == 0, result.stderr
    assert (run_dir / "DONE").read_text() == "ok\n"
    assert (run_dir / "ckpt/model_000000.pt").is_file()
    assert json.loads((run_dir / "ckpt/meta_000000.json").read_text())["stage"] == "sft"
    pairs = [json.loads(line) for line in (run_dir / FILENAME).read_text().splitlines()]
    metrics = json.loads((run_dir / "metrics.json").read_text())["metrics"]
    assert metrics["impl"] == metrics["sft_impl"] == "jepa"
    assert metrics["jepa_lambda"] == 1.0 and metrics["jepa_k"] == 0 and metrics["jepa_batch"] == 2
    assert metrics["jepa_pairs_total"] == len(pairs) > 0
    for key in ("ce_loss_initial", "ce_loss_final", "jepa_loss_initial", "jepa_loss_final"):
        assert metrics[key] > 0, key
    assert 0 <= metrics["jepa_loss_final"] <= 2  # a cosine distance
    assert metrics["ce_loss_initial"] == metrics["train_loss_initial"]
    assert metrics["ce_wall_s_per_step"] > 0 and metrics["jepa_wall_s_per_step"] > 0
    assert metrics["steps"] == 2 and metrics["examples_general"] == 3


def test_lambda_zero_keeps_the_default_ce_path(tmp_path):
    default_dir = fixture(tmp_path / "default")
    assert run_sft(tmp_path / "default").returncode == 0
    zero_dir = fixture(tmp_path / "zero")
    result = run_sft(tmp_path / "zero", SFT_IMPL="jepa", SFT_JEPA_LAMBDA="0")
    assert result.returncode == 0, result.stderr
    one_dir = fixture(tmp_path / "one")
    assert run_sft(tmp_path / "one", SFT_IMPL="jepa", SFT_JEPA_LAMBDA="1").returncode == 0

    default = json.loads((default_dir / "metrics.json").read_text())["metrics"]
    zero = json.loads((zero_dir / "metrics.json").read_text())["metrics"]
    assert "sft_impl" not in default and "impl" not in default
    for key in ("train_loss_initial", "train_loss_final", "train_loss_min", "supervised_tokens", "steps"):
        assert zero[key] == default[key], key
    assert zero["jepa_lambda"] == 0.0 and zero["jepa_loss_initial"] > 0
    # Same seed, same CE batches, zero extra gradient: the trained weights are identical.
    base, same, moved = weights(default_dir), weights(zero_dir), weights(one_dir)
    assert all(torch.equal(base[k], same[k]) for k in base)
    assert any(not torch.equal(base[k], moved[k]) for k in base)


@pytest.mark.parametrize("key,value", [("SFT_JEPA_K", "1"), ("SFT_JEPA_DROPOUT", "0.5"),
                                       ("SFT_JEPA_LAMBDA", "-1"), ("SFT_JEPA_BATCH", "0")])
def test_refused_settings(tmp_path, key, value):
    run_dir = fixture(tmp_path)
    result = run_sft(tmp_path, SFT_IMPL="jepa", **{key: value})
    assert result.returncode == 2
    assert result.stderr.startswith("nanopipe:") and key in result.stderr
    if key in ("SFT_JEPA_K", "SFT_JEPA_DROPOUT"):
        assert "not in MVP" in result.stderr
    assert not result.stdout.strip()
    assert not (run_dir / "DONE").exists()


def test_zero_k_and_dropout_are_accepted():
    from nanopipe.stages.sft_jepa import settings

    assert settings({"SFT_JEPA_K": "0", "SFT_JEPA_DROPOUT": "0.0"}) == (1.0, None)
    assert settings({"SFT_JEPA_LAMBDA": "2", "SFT_JEPA_BATCH": "4"}) == (2.0, 4)
