"""Tiny-profile (CPU) tests for stage 08 DPO."""
import json
import os
import subprocess
from pathlib import Path

import torch

from nanopipe.core import load_checkpoint
from nanopipe.stages.dpo import dpo_loss

ROOT = Path(__file__).resolve().parents[1]


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)},
                          text=True, capture_output=True)


def test_dpo_loss_zero_margin_is_ln2():
    policy = torch.zeros(3)
    ref = torch.zeros(3)
    loss, logits = dpo_loss(policy, policy, ref, ref, 0.1)
    assert abs(loss.item() - 0.6931471805599453) < 1e-6
    assert torch.allclose(logits, torch.zeros(3))


def test_dpo_loss_increases_with_margin():
    pc = torch.tensor([1.0, 1.0])
    pr = torch.tensor([0.0, 0.0])
    rc = torch.zeros(2)
    rr = torch.zeros(2)
    good, _ = dpo_loss(pc, pr, rc, rr, 0.1)
    bad, _ = dpo_loss(pr, pc, rc, rr, 0.1)
    assert good.item() < bad.item()
    assert good.item() < 0.6931471805599453 < bad.item()


def test_dpo_tiny_runs_and_records_metrics(tmp_path, monkeypatch):
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    result = invoke("bashy", "--bashsharp", "stages/08-dpo.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, (result.stdout, result.stderr)
    directory = tmp_path / "runs" / "tiny" / "08-dpo"
    assert (directory / "DONE").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    assert set(record) == {"stage", "profile", "seed", "input", "started", "finished",
                            "wall_s", "device", "torch", "peak_mem_bytes", "metrics"}
    assert record["stage"] == "dpo"
    assert record["device"] == "cpu"
    metrics = record["metrics"]
    assert metrics["beta"] == 0.1
    assert metrics["n_pairs"] >= 2
    assert metrics["n_train"] >= 1
    assert "fixture-degenerate" in metrics["pair_sources"]
    assert metrics["degenerate_pairs"] == metrics["n_pairs"]
    assert metrics["loss_initial"] is not None
    assert abs(metrics["loss_mean"] - 0.6931471805599453) < 0.05
    assert metrics["eval_rm_accuracy"] is not None
    assert 0.0 <= metrics["eval_rm_accuracy"] <= 1.0
    assert 0.0 <= metrics["rm_win_rate_vs_sft"] <= 1.0
    assert 0.0 <= metrics["verifier_win_rate_vs_sft"] <= 1.0
    assert 0.0 <= metrics["win_rate_vs_sft"] <= 1.0
    assert set(metrics["domain_pass_rates"]) == {"bash", "bashsharp", "todo_sprint", "code"}
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    loaded, _, _ = load_checkpoint("dpo", "tiny")
    sft, _, _ = load_checkpoint("sft", "tiny")
    # Degenerate fixture self-pairs carry no preference signal: weights unchanged.
    assert torch.equal(loaded.state_dict()["lm_head.weight"], sft.state_dict()["lm_head.weight"])


def test_dpo_refuses_without_input(tmp_path):
    result = invoke("bashy", "--bashsharp", "stages/08-dpo.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2, (result.stdout, result.stderr)
    assert result.stderr and not result.stdout
    assert not (tmp_path / "runs" / "tiny" / "08-dpo" / "DONE").exists()
