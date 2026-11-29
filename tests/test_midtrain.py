"""Tiny-profile test for stage 04 (midtrain): WSD decay on the domain mix."""
import json
import math
import os
import subprocess
from pathlib import Path

import torch

from nanopipe.core import load_checkpoint

ROOT = Path(__file__).resolve().parents[1]


def invoke(*args, home):
    return subprocess.run(args, cwd=ROOT, env={**os.environ, "NANOPIPE_HOME": str(home)}, text=True, capture_output=True)


def test_midtrain_trains_and_records_probes(tmp_path, monkeypatch):
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    result = invoke("bashy", "--bashsharp", "stages/04-midtrain.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, (result.stdout, result.stderr)

    directory = tmp_path / "runs" / "tiny" / "04-midtrain"
    assert (directory / "DONE").is_file()
    assert (directory / "ckpt" / "model_000000.pt").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    assert record["stage"] == "midtrain"
    metrics = record["metrics"]

    # Real training happened: steps ran, LR decayed, tokens counted.
    assert metrics["trained_steps"] == 2
    assert metrics["tokens_trained"] == 2 * metrics["batch_size"] * metrics["seq_len"] == 128
    assert metrics["lr_end"] == metrics["lr_start"] / 10
    assert metrics["schedule"] == "wsd-decay-linear"
    assert math.isfinite(metrics["train_loss_first"]) and math.isfinite(metrics["train_loss_last"])

    # The up-weighted mix is recorded and sums to one.
    assert abs(sum(metrics["mix_weights"].values()) - 1.0) < 1e-9
    assert set(metrics["mix_weights"]) == {"code", "bash", "bashsharp", "chat", "tool"}
    assert abs(sum(metrics["mix_realised"].values()) - 1.0) < 1e-9

    # CORE probe recorded before and after on held-out rows.
    probe = metrics["core_probe"]
    assert probe["heldout_docs"] >= 1
    for key in ("nll_before", "nll_after", "acc_before", "acc_after"):
        assert math.isfinite(probe[key]), key
    assert 0.0 <= probe["acc_before"] <= 1.0 and 0.0 <= probe["acc_after"] <= 1.0

    # The checkpoint is loadable through the standard manager.
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    model, tokenizer, meta = load_checkpoint("midtrain", "tiny")
    assert "midtrain" in meta.get("stage_history", [])
    with torch.no_grad():
        output = model(torch.tensor([tokenizer.encode("a small test")[:4]]))
    assert output.shape[-1] == tokenizer.get_vocab_size()


def test_midtrain_refuses_without_input(tmp_path):
    result = invoke("bashy", "--bashsharp", "stages/04-midtrain.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2
    assert result.stderr and not result.stdout
