"""Tiny-profile test for stage 05 (longctx): curriculum + RoPE + masking."""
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


def test_longctx_extends_context_and_records_retrieval(tmp_path, monkeypatch):
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    # Longctx reads the midtrain checkpoint; run the real midtrain stage first.
    result = invoke("bashy", "--bashsharp", "stages/04-midtrain.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, (result.stdout, result.stderr)
    result = invoke("bashy", "--bashsharp", "stages/05-longctx.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, (result.stdout, result.stderr)

    directory = tmp_path / "runs" / "tiny" / "05-longctx"
    assert (directory / "DONE").is_file()
    assert (directory / "ckpt" / "model_000000.pt").is_file()
    record = json.loads((directory / "metrics.json").read_text())
    assert record["stage"] == "longctx"
    metrics = record["metrics"]

    # Stepwise curriculum 1x -> 2x -> 4x with a RoPE base change per length.
    assert [entry["seq_len"] for entry in metrics["curriculum"]] == [64, 128, 256]
    assert [entry["rope_base"] for entry in metrics["curriculum"]] == [100000.0, 200000.0, 400000.0]
    assert metrics["final_seq_len"] == 256
    assert metrics["rope_base_end"] == 400000.0
    assert sum(entry["steps"] for entry in metrics["curriculum"]) == metrics["trained_steps"] == 2
    assert metrics["tokens_trained"] > 0

    # Intra-document masking ran through both paths.
    assert "block-diagonal" in metrics["intra_doc_masking"]
    assert metrics["single_doc_sequences"] >= 1
    assert metrics["per_doc_forwards"] >= 1
    assert math.isfinite(metrics["train_loss_last"])

    # Retrieval probe at 4x/8x the base length, recorded before and after.
    probe = metrics["retrieval_probe"]
    assert probe["lengths"] == [256, 512]
    assert probe["depths"] == [0.25, 0.5, 0.75]
    for key in ("acc_before", "acc_after", "nll_before", "nll_after"):
        assert math.isfinite(probe[key]), key
    assert len(probe["before"]) == 2 and len(probe["after"]) == 2

    # The checkpoint carries the extended config and reloads cleanly.
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    model, tokenizer, meta = load_checkpoint("longctx", "tiny")
    assert meta["model_config"]["sequence_len"] == 256
    assert "longctx" in meta.get("stage_history", [])
    assert model.config.sequence_len == 256
    with torch.no_grad():
        output = model(torch.tensor([tokenizer.encode("a small test")[:4]]))
    assert output.shape[-1] == tokenizer.get_vocab_size()


def test_longctx_refuses_without_input(tmp_path):
    result = invoke("./nanopipe", "fixture", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 0, result.stderr
    # Fixture marks every stage DONE; remove the midtrain input to prove refusal.
    (tmp_path / "runs" / "tiny" / "04-midtrain" / "DONE").unlink()
    result = invoke("bashy", "--bashsharp", "stages/05-longctx.bsh", "--profile", "tiny", home=tmp_path)
    assert result.returncode == 2
    assert result.stderr and not result.stdout
